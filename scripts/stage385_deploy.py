#!/usr/bin/env python3
"""Fail-closed maintenance cutover for first and later three-slot releases."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request

import yaml

from scripts.deploy_mcp_probe import stateless_protocol_ready as _stateless_protocol_ready
from scripts.drcloudy_state import durable_unlink, sync_directory
from scripts.stage385_release import (
    IMAGE_ID, SHA, SENTRY_DSN_VARIABLES, make_rollback_manifest, write_rollback_manifest,
)
from scripts.report_contact_release_guard import image_protects_report_contacts
from scripts.quiesce_mcp_slot import _drain_finished, _wait_write_fence
from scripts.update_env_secret import update_env_secret
from scripts.availability_probe import _service_health_url
from scripts.sale_setting_operation_lock import operation_lock, require_operation_owner
from oauth_metadata import DEFAULT_SITE_BASE_URL
from guest_support_protocol import GUEST_PATHS, GUEST_SUBMIT_PATH


SITE = Path("/etc/nginx/sites-available/vetmanager-mcp.conf")
SLOTS = {"mcp": 8000, "mcp2": 8001, "mcp3": 8002}
GUEST_ENV = ("FEEDBACK_GUEST_MODE", "FEEDBACK_GUEST_RELEASE_SHA", "FEEDBACK_GUEST_SECRET")
UPSTREAMS = """upstream mcp_backend {
    server 127.0.0.1:8000;
    server 127.0.0.1:8001;
    server 127.0.0.1:8002;
    keepalive 32;
}
upstream mcp_session_backend {
    hash $http_authorization consistent;
    server 127.0.0.1:8000;
    server 127.0.0.1:8001;
    server 127.0.0.1:8002;
    keepalive 32;
}
"""
ACTIVE_LOCATIONS = """    location = /metrics {
        allow 127.0.0.1;
        allow ::1;
        deny all;
        proxy_pass http://mcp_backend;
        proxy_set_header Authorization $http_authorization;
    }
    location /mcp {
        proxy_pass http://mcp_session_backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Authorization $http_authorization;
        proxy_buffering off;
        proxy_read_timeout 3600s;
    }
    location / {
        proxy_pass http://mcp_backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
"""

REGISTRATION_PRIVACY_LOCATION = """    location = /register/clinic-address {
        access_log off;
        error_log /dev/null;
        client_max_body_size 4k;
        add_header Cache-Control "no-store" always;
        add_header Referrer-Policy "no-referrer" always;
        proxy_pass http://mcp_backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
"""

GUEST_PATH_PATTERN = "(?:" + "|".join(GUEST_PATHS) + ")"
GUEST_PRIVATE = """        access_log off;
        error_log /dev/null;
        add_header Cache-Control "no-store" always;
        add_header Referrer-Policy "no-referrer" always;
"""
GUEST_PROXY = """        proxy_hide_header Cache-Control;
        proxy_hide_header Referrer-Policy;
        proxy_pass http://mcp_backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
"""


def _guest_gate(live: Path, sha: str) -> Path:
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise ValueError("Invalid RU guest release identity")
    return live / "guest-ingress" / sha


def guest_gate_for_state(live: Path, state: dict) -> Path | None:
    if "guest_ingress_release" not in state:
        return None
    sha = state["guest_ingress_release"]
    if sha != Path(state["release"]).name:
        raise ValueError("RU guest ingress is bound to a different release")
    return _guest_gate(live, sha)


def _require_guest_gate_closed(gate: Path | None) -> None:
    if gate is not None and any(os.path.lexists(gate / name) for name in ("read-open", "write-open")):
        raise RuntimeError("RU guest ingress must be closed during cutover")


def _guest_tls_locations(gate: Path, *, active: bool) -> str:
    if not re.fullmatch(r"/[A-Za-z0-9_./-]+", str(gate)) or ".." in gate.parts:
        raise ValueError("Invalid RU guest ingress path")
    locations = []
    for path in GUEST_PATHS:
        location = f"    location = {path} {{\n" + GUEST_PRIVATE
        if active:
            location += (
                "        open_file_cache off;\n"
                "        client_max_body_size 8k;\n"
                "        client_body_buffer_size 8k;\n"
                f"        if (!-f {gate}/read-open) {{ return 404; }}\n"
            )
            if path == GUEST_SUBMIT_PATH:
                location += f"        if (!-f {gate}/write-open) {{ return 503; }}\n"
            location += GUEST_PROXY
        else:
            location += "        return 404;\n"
        locations.append(location + "    }\n")
    locations.append(
        f'    location ~ "^{GUEST_PATH_PATTERN}/+$" {{\n'
        + GUEST_PRIVATE + "        return 404;\n    }\n"
    )
    return "".join(locations)


def _guest_http_refusal() -> str:
    return (
        "\n    error_page 418 = @mcp_guest_https_required;\n"
        f'    if ($uri ~ "^{GUEST_PATH_PATTERN}/*$") {{ return 418; }}\n'
        "    location @mcp_guest_https_required {\n"
        + GUEST_PRIVATE + "        return 404;\n    }\n"
    )


def _run(*args: str, cwd: Path | None = None, env: dict | None = None,
         timeout: int = 120) -> str:
    return subprocess.run(args, cwd=cwd, env=env, timeout=timeout,
                          check=True, capture_output=True, text=True).stdout.strip()


def render_nginx_site(base: str, mode: str, *, registration_privacy: bool = True,
                      guest_gate: Path | None = None) -> str:
    """Transform the observed TLS site, preserving its Certbot directives."""
    if mode not in {"maintenance", "active"}:
        raise ValueError("Unknown nginx mode")
    if base.count("server {") != 2 or "ssl_certificate " not in base:
        raise ValueError("Unexpected production nginx site layout")
    if "proxy_pass http://127.0.0.1:8000;" not in base:
        raise ValueError("Base nginx site is not the observed single-slot site")
    first = base.index("server {")
    start = base.index("{", first)
    depth = 0
    end = None
    for offset in range(start, len(base)):
        if base[offset] == "{":
            depth += 1
        elif base[offset] == "}":
            depth -= 1
            if depth == 0:
                end = offset
                break
    if end is None:
        raise ValueError("Unbalanced nginx server block")
    body = base[start + 1:end]
    locations = list(re.finditer(r"(?m)^\s*location\s+[^{}]+\{[^{}]*\}\s*", body))
    if len(locations) != 1 or "location /" not in locations[0].group():
        raise ValueError("Unexpected base nginx locations")
    replacement = "    location / { return 503; }\n" if mode == "maintenance" else ACTIVE_LOCATIONS
    if mode == "active" and registration_privacy:
        replacement += REGISTRATION_PRIVACY_LOCATION
    body = body[:locations[0].start()] + "\n" + replacement + body[locations[0].end():]
    tail = base[end:]
    if guest_gate is not None:
        body = "\n" + _guest_tls_locations(guest_gate, active=mode == "active") + body
        http_start = tail.index("server {") + len("server {")
        tail = tail[:http_start] + _guest_http_refusal() + tail[http_start:]
    result = base[:start + 1] + body + tail
    return (UPSTREAMS + result) if mode == "active" else result


def _write_site(candidate: str, site: Path = SITE) -> None:
    old = site.read_text()
    mode = site.stat().st_mode & 0o777
    with tempfile.NamedTemporaryFile("w", dir=site.parent, prefix=".stage385-", delete=False) as handle:
        temp = Path(handle.name)
        handle.write(candidate)
    try:
        os.chmod(temp, mode)
        os.replace(temp, site)
        try:
            _run("nginx", "-t")
            _run("systemctl", "reload", "nginx")
        except Exception:
            site.write_text(old)
            _run("nginx", "-t")
            _run("systemctl", "reload", "nginx")
            raise
    finally:
        temp.unlink(missing_ok=True)


def _container(project: str, service: str) -> str:
    ids = _run("docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={project}",
               "--filter", f"label=com.docker.compose.service={service}").splitlines()
    if len(ids) != 1:
        raise RuntimeError(f"Expected one running {service} container, got {len(ids)}")
    return ids[0]


def _project_and_image() -> tuple[str, str]:
    ids = _run("docker", "ps", "-q", "--filter", "publish=8000").splitlines()
    if len(ids) != 1:
        raise RuntimeError("Expected one current MCP on port 8000")
    cid = ids[0]
    project = _run("docker", "inspect", "-f", '{{index .Config.Labels "com.docker.compose.project"}}', cid)
    service = _run("docker", "inspect", "-f", '{{index .Config.Labels "com.docker.compose.service"}}', cid)
    image = _run("docker", "inspect", "-f", "{{.Image}}", cid)
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project) or service != "mcp" or not IMAGE_ID.fullmatch(image):
        raise RuntimeError("Current port 8000 is not a pinned Compose MCP container")
    return project, image


def _compose(path: Path, project: str, image: str, *args: str, timeout: int = 120,
             site_base_url: str | None = None) -> str:
    env = dict(os.environ, MCP_IMAGE=image, GIT_SHA=path.parent.name,
               UID=str(os.getuid() or 1000), GID=str(os.getgid() or 1000),
               REDIS_URL="redis://redis:6379/0", RATE_LIMIT_REQUIRE_REDIS="1",
               STREAMABLE_HTTP_DRAIN_ENABLED="1")
    for name in GUEST_ENV:
        env.pop(name, None)
    if site_base_url is not None:
        env["SITE_BASE_URL"] = site_base_url
    return _run("docker", "compose", "--env-file", str(path.parent / ".env"),
                "-p", project, "-f", str(path), "--profile", "production", *args,
                cwd=path.parent, env=env, timeout=timeout)


def _guest_environment(services: dict, sha: str) -> dict:
    app = services["mcp"]["environment"]
    expected = {key: app.get(key) or "" for key in GUEST_ENV}
    mode, release, secret = (expected[key] for key in GUEST_ENV)
    if mode:
        origin = app.get("SITE_BASE_URL") or ""
        if (mode not in {"enabled", "read-only"} or release != sha or
                not re.fullmatch(r"[a-f0-9]{64}", secret) or origin.removesuffix("/") != DEFAULT_SITE_BASE_URL):
            raise RuntimeError("RU guest environment disagrees with the staged release")
        expected["SITE_BASE_URL"] = origin
    for slot in SLOTS:
        environment = services[slot]["environment"]
        if any((environment.get(key) or "") != value for key, value in expected.items()):
            raise RuntimeError(f"RU guest environment differs in {slot}")
    return expected


def _require_guest_worker_env(project: str, expected: dict, sha: str) -> None:
    for slot in SLOTS:
        values = json.loads(_run("docker", "inspect", "-f", "{{json .Config.Env}}", _container(project, slot)))
        environment = dict(item.split("=", 1) for item in values if "=" in item)
        if (any((environment.get(key) or "") != value for key, value in expected.items())
                or environment.get("ERROR_TRACKING_RELEASE") != sha):
            raise RuntimeError(f"RU guest runtime environment differs in {slot}")


def _site_base_url_override(env_file: Path) -> str | None:
    """Supply the application's canonical origin only when no explicit value exists."""
    if "SITE_BASE_URL" in os.environ or any(
        re.match(r"^\s*(?:export\s+)?SITE_BASE_URL(?:\s*[:=]|\s*$)", line)
        for line in env_file.read_text().splitlines()
    ):
        return None
    _service_health_url(DEFAULT_SITE_BASE_URL)
    return DEFAULT_SITE_BASE_URL


def _ready(port: int, seconds: int = 90) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with opener.open(f"http://127.0.0.1:{port}/readyz", timeout=2) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        time.sleep(1)
    raise TimeoutError(f"slot {port} did not become ready")


def _nginx_local_smoke(hostname: str, *, port: int = 443, seconds: int = 10) -> None:
    """Check the selected TLS site through loopback, without external DNS."""
    if not re.fullmatch(r"[a-z0-9.-]+", hostname):
        raise ValueError("Invalid nginx hostname")
    class NoRedirects(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, request, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ssl._create_unverified_context()),
        NoRedirects(),
    )
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            def fetch(path: str) -> tuple[int, bytes]:
                request = urllib.request.Request(f"https://127.0.0.1:{port}{path}",
                                                 headers={"Host": hostname})
                try:
                    with opener.open(request, timeout=2) as response:
                        return response.status, response.read(1024) if path == "/healthz" else b""
                except urllib.error.HTTPError as exc:
                    return exc.code, exc.read(1024)

            health_status, health_body = fetch("/healthz")
            mcp_status, _ = fetch("/mcp")
            if (health_status == 200 and json.loads(health_body).get("status") == "ok"
                    and (200 <= mcp_status < 300 or 400 <= mcp_status < 500)
                    and mcp_status != 404):
                return
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, AttributeError):
            pass
        time.sleep(0.2)
    raise TimeoutError("local nginx healthz did not become ready")


def _backup_pg(project: str, bundle: Path) -> Path:
    cid = _container(project, "postgres")
    dest = bundle / "pre-deploy.dump"
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            result = subprocess.run(["docker", "exec", cid, "sh", "-c",
                                     'pg_dump -Fc --exclude-table-data=public.report_ai_job_ratings '
                                     '-U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
                                    stdout=handle, stderr=subprocess.PIPE, timeout=300)
        if result.returncode != 0 or dest.stat().st_size < 100:
            raise RuntimeError(f"PostgreSQL backup failed (exit {result.returncode})")
        with dest.open("rb") as handle:
            if handle.read(5) != b"PGDMP":
                raise RuntimeError("PostgreSQL backup has an invalid custom format header")
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return dest


def _check_observability_secrets(env_file: Path) -> None:
    values = {}
    for line in env_file.read_text().splitlines():
        if line.startswith(("GRAFANA_ADMIN_PASSWORD=", "METRICS_AUTH_TOKEN=")):
            key, value = line.split("=", 1)
            values[key] = value.strip().strip('"\'')
    if values.get("GRAFANA_ADMIN_PASSWORD", "").lower() in {"", "admin", "password", "changeme"}:
        raise RuntimeError("GRAFANA_ADMIN_PASSWORD must be set to a non-default secret value")
    if not values.get("METRICS_AUTH_TOKEN"):
        raise RuntimeError("METRICS_AUTH_TOKEN must be set before production deploy")


def _save_pre385_source(live: Path, bundle: Path) -> None:
    """Freeze the bind-mounted old checkout without credentials or runtime data."""
    excluded_dirs = {".git", ".venv", "data", "logs", "releases", "release-state",
                     "__pycache__", ".pytest_cache", ".cursor", ".codex", ".claude"}
    output = bundle / "old-source.tar.gz"
    with tarfile.open(output, "x:gz") as archive:
        for root, dirs, files in os.walk(live, followlinks=False):
            dirs[:] = [name for name in dirs if name not in excluded_dirs]
            for name in files:
                if (name.startswith((".env", ".feedback_fingerprint_pepper"))
                        or name.endswith((".key", ".pem"))):
                    continue
                path = Path(root) / name
                if path.is_symlink() or not path.is_file():
                    continue
                archive.add(path, arcname=str(path.relative_to(live)), recursive=False)
    os.chmod(output, 0o400)


def _running_new_slots(project: str, image: str) -> tuple[str, ...]:
    """Find only new containers; an exited new slot leaves its writes unresolved."""
    running = []
    for service in SLOTS:
        ids = _run("docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={project}",
                   "--filter", f"label=com.docker.compose.service={service}").splitlines()
        matched = [cid for cid in ids if _run("docker", "inspect", "-f", "{{.Image}}", cid) == image]
        if len(matched) > 1:
            raise RuntimeError(f"Multiple new {service} containers; reconcile writes")
        if matched:
            if _run("docker", "inspect", "-f", "{{.State.Running}}", matched[0]) != "true":
                raise RuntimeError(f"New {service} exited without proven drain; reconcile writes")
            running.append(service)
    return tuple(running)


def _stop_old(project: str, slots: tuple[str, ...], *, fence: bool = False) -> None:
    if len(slots) == 3 or fence:
        for service in slots:
            _run("docker", "kill", "--signal=USR1", _container(project, service))
        for service in slots:
            _wait_write_fence(SLOTS[service], seconds=60)
    for service in slots:
        cid = _container(project, service)
        since = datetime.now(timezone.utc).isoformat()
        _run("docker", "update", "--restart=no", cid)
        _run("docker", "kill", "--signal=TERM", cid)
        _run("docker", "wait", cid, timeout=50)
        exit_code = _run("docker", "inspect", "-f", "{{.State.ExitCode}}", cid)
        running = _run("docker", "inspect", "-f", "{{.State.Running}}", cid)
        logs = subprocess.run(["docker", "logs", "--since", since, cid],
                              check=True, capture_output=True, text=True)
        combined = logs.stdout + logs.stderr
        if (exit_code != "0" or running != "false" or not _drain_finished(combined)
                or "write_drain_timeout" in combined or "Cancel " in combined):
            raise RuntimeError(f"{service} did not prove graceful drain; reconcile writes before proceeding")


_CARD_ROLLBACK_CHECK = """
import asyncio
from sqlalchemy import exists, select, text
from storage import get_database_url, get_engine, shutdown_storage
from storage_models import SaleSettingAttempt


async def check():
    if not get_database_url().startswith("postgresql+asyncpg://"):
        raise RuntimeError("RU rollback requires the configured PostgreSQL database")
    query = select(exists().where(
        SaleSettingAttempt.kind.in_(("good_flag", "good_edit")),
        SaleSettingAttempt.dispatched.is_(True),
    ))
    try:
        async with get_engine().connect() as connection:
            await connection.execute(text("SET TRANSACTION READ ONLY"))
            pending = await connection.scalar(query)
    finally:
        await shutdown_storage()
    if type(pending) is not bool:
        raise RuntimeError("Card attempt status is unconfirmed")
    print("pending" if pending else "clear")


asyncio.run(check())
"""


def _require_card_rollback_clear(release_compose) -> None:
    try:
        outcome = release_compose("run", "-T", "--rm", "--no-deps", "mcp",
                                  "python", "-c", _CARD_ROLLBACK_CHECK, timeout=30)
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("Could not verify outstanding card writes before rollback") from None
    if outcome == "pending":
        raise RuntimeError("Unresolved card writes require reconciliation before rollback")
    if outcome != "clear":
        raise RuntimeError("Could not verify outstanding card writes before rollback")


def _require_worker_images(project: str, slots: tuple[str, ...], image: str) -> None:
    for service in slots:
        running = _run("docker", "inspect", "-f", "{{.Image}}", _container(project, service))
        if running != image:
            raise RuntimeError(f"{service} image disagrees with release state")


def _require_stopped_slots(project: str, slots: tuple[str, ...]) -> None:
    for service in slots:
        containers = _run("docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={project}",
                          "--filter", f"label=com.docker.compose.service={service}").splitlines()
        if len(containers) > 1:
            raise RuntimeError(f"{service} has ambiguous container state")
        for container in containers:
            lifecycle = _run("docker", "inspect", "-f",
                             "{{.State.Running}} {{.State.Restarting}} {{.HostConfig.RestartPolicy.Name}}", container)
            if lifecycle != "false false no":
                raise RuntimeError(f"{service} is not stopped and fenced")


def _require_recovery_bundle(bundle: Path, live: Path, *, metadata: dict,
                             rollback: dict, base: str, before: str) -> None:
    expected = {
        "metadata.json": json.dumps(metadata, indent=2),
        "rollback.yml": yaml.safe_dump(rollback, sort_keys=False, allow_unicode=True),
        "base-nginx.conf": base,
        "nginx-before.conf": before,
    }
    if (bundle.is_symlink() or not bundle.is_dir()
            or any((bundle / name).is_symlink() or (bundle / name).read_text() != contents
                   for name, contents in expected.items())
            or not (bundle / ".env").is_symlink()
            or (bundle / ".env").resolve() != (live / ".env").resolve()):
        raise RuntimeError("Protected recovery bundle disagrees with release state")


def deploy(release: Path, live: Path, sha: str, *, site: Path = SITE, pepper: str,
           recover_protected: bool = False) -> None:
    with operation_lock(live):
        require_operation_owner(live)
        _deploy_locked(release, live, sha, site=site, pepper=pepper,
                       recover_protected=recover_protected)


def _deploy_locked(release: Path, live: Path, sha: str, *, site: Path = SITE, pepper: str,
                   recover_protected: bool = False) -> None:
    if not SHA.fullmatch(sha) or release.name != sha or not (release / "docker-compose.yml").is_file():
        raise ValueError("Release directory/SHA mismatch")
    if not pepper or "\n" in pepper or "\r" in pepper:
        raise ValueError("Invalid fingerprint pepper")
    if not (live / ".env").is_file():
        raise RuntimeError("Live .env missing")
    _check_observability_secrets(live / ".env")
    state_dir = live / "release-state"
    state_dir.mkdir(mode=0o700, exist_ok=True)
    state_file = state_dir / "current.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else None
    next_gate = _guest_gate(live, sha)
    maintenance_gate = next_gate
    previous_gate = guest_gate_for_state(live, state) if state else None
    _require_guest_gate_closed(previous_gate)
    _require_guest_gate_closed(next_gate)
    bundle = state_dir / "rollback" / sha
    recovery_ready = state_dir / f"recover-protected-{sha}"
    if recover_protected:
        if (not state or recovery_ready.is_symlink() or not recovery_ready.is_file()
                or not recovery_ready.samefile(bundle / "metadata.json")):
            raise RuntimeError("Protected recovery has no verified shutdown receipt")
        receipt = json.loads((bundle / "metadata.json").read_text())
        if "guest_ingress_release" not in receipt:
            maintenance_gate = None
        elif receipt["guest_ingress_release"] != sha:
            raise RuntimeError("Protected recovery has a different RU guest ingress release")
        project = receipt["project"]
        old_image = state["image"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project) or not IMAGE_ID.fullmatch(old_image):
            raise RuntimeError("Protected recovery has an invalid rollback identity")
    else:
        project, old_image = _project_and_image()
    before = site.read_text()
    if state:
        base = (state_dir / "base-nginx.conf").read_text()
        previous = Path(state["release"])
        if not previous.is_relative_to(live / "releases") or not previous.is_dir():
            raise RuntimeError("Recorded previous release is unsafe")
        old_compose = previous / "docker-compose.yml"
        slots = tuple(SLOTS)
        if state["image"] != old_image:
            raise RuntimeError("Running image disagrees with release state")
        registration_privacy = state.get("registration_privacy", False)
        if type(registration_privacy) is not bool:
            raise RuntimeError("Invalid active nginx registration privacy state")
        active_before = render_nginx_site(base, "active", registration_privacy=registration_privacy,
                                          guest_gate=previous_gate)
        expected_site = (
            render_nginx_site(base, "maintenance", guest_gate=maintenance_gate)
            if recover_protected else active_before
        )
        if before != expected_site:
            mode = "Maintenance" if recover_protected else "Active"
            raise RuntimeError(f"{mode} nginx site disagrees with release state")
        before = active_before
        if not recover_protected:
            _require_worker_images(project, ("mcp2", "mcp3"), old_image)
    else:
        base = before
        old_compose = live / "docker-compose.yml"
        slots = ("mcp",)
    maintenance = render_nginx_site(base, "maintenance", guest_gate=maintenance_gate)
    active = render_nginx_site(base, "active", guest_gate=next_gate)
    host_match = re.search(r"(?m)^\s*server_name\s+([a-z0-9.-]+);", base)
    if host_match is None:
        raise RuntimeError("Base nginx hostname is missing")
    hostname = host_match.group(1)
    if not recover_protected:
        _run("docker", "build", "--target", "production", "--build-arg", f"UID={os.getuid() or 1000}",
             "--build-arg", f"GID={os.getgid() or 1000}", "--build-arg", f"ERROR_TRACKING_RELEASE={sha}",
             "-t", f"vetmanager-mcp:{sha}", ".", cwd=release, timeout=900)
    new_image = _run("docker", "image", "inspect", "-f", "{{.Id}}", f"vetmanager-mcp:{sha}")
    if not image_protects_report_contacts(new_image, _run):
        raise RuntimeError("Staged image did not prove Report AI response protection")
    rollback_file = bundle / "rollback.yml"
    rollback = make_rollback_manifest(yaml.safe_load(old_compose.read_text()),
                                      old_image, project, slot_count=len(slots))
    metadata = {"old_image": old_image, "project": project, "old_slots": list(slots),
                "old_release": str(old_compose.parent), "protected_image": new_image}
    if maintenance_gate is not None:
        metadata["guest_ingress_release"] = sha
    if recover_protected:
        _require_recovery_bundle(bundle, live, metadata=metadata, rollback=rollback,
                                 base=base, before=before)
        _require_stopped_slots(project, tuple(SLOTS))
    else:
        bundle.parent.mkdir(mode=0o700, exist_ok=True)
        bundle.mkdir(mode=0o700)
        (bundle / "nginx-before.conf").write_text(before)
        (bundle / "base-nginx.conf").write_text(base)
        (bundle / ".env").symlink_to(live / ".env")
        write_rollback_manifest(rollback_file, rollback)
        (bundle / "metadata.json").write_text(json.dumps(metadata, indent=2))
    _compose(rollback_file, project, old_image, "config", "--quiet")
    if not state:
        _save_pre385_source(live, bundle)
    if not recover_protected:
        (release / ".env").symlink_to(live / ".env")
    elif not (release / ".env").is_symlink() or (release / ".env").resolve() != (live / ".env").resolve():
        raise RuntimeError("Protected recovery settings binding changed")
    site_base_url = _site_base_url_override(release / ".env")
    if not recover_protected:
        with tempfile.NamedTemporaryFile("w", dir=state_dir, prefix=".pepper-", delete=False) as handle:
            secret = Path(handle.name)
            handle.write(pepper)
        try:
            os.chmod(secret, 0o600)
            update_env_secret(live / ".env", "FEEDBACK_FINGERPRINT_PEPPER", secret)
        finally:
            secret.unlink(missing_ok=True)
        _backup_pg(project, bundle)
        _run("docker", "tag", old_image, f"vetmanager-mcp:rollback-{sha}")
    def release_compose(*args: str, timeout: int = 120) -> str:
        return _compose(release / "docker-compose.yml", project, new_image, *args,
                        timeout=timeout, site_base_url=site_base_url)

    release_compose("config", "--quiet")
    if recover_protected:
        _require_card_rollback_clear(release_compose)
    resolved = json.loads(release_compose("config", "--format", "json"))
    guest_environment = _guest_environment(resolved["services"], sha)
    metrics_token = resolved["services"]["mcp"]["environment"].get("METRICS_AUTH_TOKEN")
    if not metrics_token:
        raise RuntimeError("MCP metrics token did not reach the new Compose service")
    probe_env = resolved["services"]["availability-probe"]["environment"]
    if probe_env.get("METRICS_AUTH_TOKEN") != metrics_token:
        raise RuntimeError("Availability probe metrics token does not match MCP")
    _service_health_url(probe_env.get("SITE_BASE_URL") or "")
    maintenance_entered = False
    old_stopped = False
    new_launch_attempted = False
    new_ingress_attempted = False
    try:
        _write_site(maintenance, site)
        maintenance_entered = True
        if recover_protected:
            durable_unlink(recovery_ready)
        else:
            _stop_old(project, slots)
        old_stopped = True
        release_compose("up", "-d", "redis")
        release_compose("run", "-T", "--rm", "mcp",
                        "alembic", "upgrade", "head", timeout=300)
        new_launch_attempted = True
        release_compose("up", "-d", "--no-build", "--force-recreate", *SLOTS, timeout=300)
        for port in SLOTS.values():
            _ready(port)
            _stateless_protocol_ready(port)
        _require_worker_images(project, tuple(SLOTS), new_image)
        _require_guest_worker_env(project, guest_environment, sha)
        _require_guest_gate_closed(next_gate)
        new_ingress_attempted = True
        _write_site(active, site)
        _nginx_local_smoke(hostname)
        _run("bash", "scripts/post_deploy_smoke_checks.sh", "http://127.0.0.1:8000",
             cwd=release, env=dict(os.environ, METRICS_AUTH_TOKEN=metrics_token),
             timeout=180)
        if not state:
            (state_dir / "base-nginx.conf").write_text(base)
        release_compose("up", "-d", "--no-build", "availability-probe", timeout=180)
        try:
            release_compose("up", "-d", "--no-build", "prometheus", "grafana", timeout=180)
        except Exception as exc:
            print(f"observability restart failed after app cutover: {exc}", file=sys.stderr)
        state_file.write_text(json.dumps({
            "release": str(release), "image": new_image, "registration_privacy": True,
            "guest_ingress_release": sha,
        }, indent=2))
        print(f"cutover complete: {sha}; slots=3; rollback={rollback_file}")
    except Exception:
        if maintenance_entered and old_stopped:
            try:
                _write_site(maintenance, site)
                if new_launch_attempted:
                    new_slots = _running_new_slots(project, new_image)
                    if new_slots:
                        _stop_old(project, new_slots, fence=True)
                    if new_ingress_attempted:
                        if new_slots != tuple(SLOTS):
                            raise RuntimeError("New writers did not prove complete drain before rollback")
                        _require_card_rollback_clear(release_compose)
                if image_protects_report_contacts(old_image, _run):
                    _compose(rollback_file, project, old_image, "up", "-d", "--no-build",
                             "--force-recreate", *slots, timeout=300)
                    try:
                        old_services = yaml.safe_load(old_compose.read_text())["services"]
                        if "availability-probe" in old_services:
                            _compose(old_compose, project, old_image, "up", "-d", "--no-build", "--no-deps",
                                     "availability-probe", "prometheus", "grafana", timeout=180,
                                     site_base_url=site_base_url)
                        else:
                            release_compose("stop", "availability-probe", timeout=60)
                    except Exception as monitoring_error:
                        print(f"observability rollback failed after workers restored: {monitoring_error}",
                              file=sys.stderr)
                    for service in slots:
                        _ready(SLOTS[service])
                    _require_worker_images(project, slots, old_image)
                    for service in slots:
                        _compose(rollback_file, project, old_image, "exec", "-T", service,
                                 "python", "-c",
                                 "import os, sys; sys.exit(any(os.environ.get(key) != '' for key in sys.argv[1:]))",
                                 *SENTRY_DSN_VARIABLES)
                    _require_guest_gate_closed(previous_gate)
                    _write_site(before, site)
                    print(f"rolled back to exact image {old_image}", file=sys.stderr)
                else:
                    _require_stopped_slots(project, tuple(SLOTS))
                    os.link(bundle / "metadata.json", recovery_ready, follow_symlinks=False)
                    sync_directory(state_dir)
                    print("Previous image not approved; maintenance retained for protected recovery",
                          file=sys.stderr)
            except Exception as rollback_error:
                print(f"rollback failed; maintenance retained: {rollback_error}", file=sys.stderr)
                _write_site(maintenance, site)
        elif maintenance_entered:
            print("old write outcome may be unknown; maintenance retained", file=sys.stderr)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("release", type=Path)
    parser.add_argument("live", type=Path)
    parser.add_argument("sha")
    parser.add_argument("--recover-protected", action="store_true")
    args = parser.parse_args()
    deploy(args.release.resolve(), args.live.resolve(), args.sha, pepper=sys.stdin.read(),
           recover_protected=args.recover_protected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
