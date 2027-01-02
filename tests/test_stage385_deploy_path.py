"""The canonical deploy must stage, pin rollback, drain, and cut over all slots."""

from pathlib import Path
import json
import io
import re
import secrets
import subprocess
import sys
import tarfile
import urllib.error

import pytest
import yaml

from scripts.stage385_release import make_rollback_manifest
from scripts import stage385_deploy
from scripts.stage385_deploy import render_nginx_site
from oauth_metadata import DEFAULT_SITE_BASE_URL


ROOT = Path(__file__).resolve().parents[1]


def test_workflow_uses_staged_release_only():
    workflow = (ROOT / ".github/workflows/deploy-prod.yml").read_text()
    assert "scripts.stage385_release stage" in workflow
    assert "scripts.stage385_deploy" in workflow
    assert "rsync -az --delete" not in workflow
    assert "./scripts/deploy_server.sh" not in workflow
    steps = yaml.safe_load(workflow)["jobs"]["deploy"]["steps"]
    public = next(step for step in steps if step.get("id") == "public_smoke")
    alert = next(step for step in steps if step.get("name") == "Alert on public smoke failure")
    assert public["continue-on-error"] is True
    assert "server_name" not in public["run"]
    assert "python scripts/post_deploy_mcp_tool_smoke.py" in public["run"]
    assert "public_smoke.outcome == 'failure'" in alert["if"]


def test_legacy_deploy_fails_closed():
    source = (ROOT / "scripts/deploy_server.sh").read_text()
    assert "Legacy single-slot deploy is disabled" in source
    assert "docker build" not in source


def test_rollback_manifest_pins_all_previous_slots():
    import yaml

    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    image = "sha256:" + "b" * 64
    manifest = make_rollback_manifest(compose, image, "vetmanager-mcp", slot_count=3)
    assert {"mcp", "mcp2", "mcp3"} <= manifest["services"].keys()
    for name in ("mcp", "mcp2", "mcp3"):
        assert manifest["services"][name]["image"] == image
        assert "build" not in manifest["services"][name]
        assert "MCP_WORKER_SLOTS=3" in manifest["services"][name]["environment"]


PROD_SITE = """server {
    server_name old.example;
    location / {
        proxy_pass http://127.0.0.1:8000;
    }
    listen 443 ssl;
    ssl_certificate /etc/letsencrypt/live/old.example/fullchain.pem;
}
server {
    listen 80;
    return 301 https://$host$request_uri;
}
"""


def test_nginx_candidate_preserves_tls_and_gates_all_routes():
    maintenance = render_nginx_site(PROD_SITE, "maintenance")
    active = render_nginx_site(PROD_SITE, "active")
    assert "return 503" in maintenance
    assert "proxy_pass" not in maintenance
    assert "old.example/fullchain.pem" in active
    assert "hash $http_authorization consistent;" in active
    assert all(f"server 127.0.0.1:{port};" in active for port in (8000, 8001, 8002))
    assert "location /mcp" in active
    assert "old.example/fullchain.pem" in maintenance
    with pytest.raises(ValueError):
        render_nginx_site("server { location / { return 200; } }", "active")


def test_guest_nginx_uses_private_exact_routes_with_independent_cutoffs(tmp_path):
    gate = tmp_path / "guest-ingress" / ("a" * 40)
    active = render_nginx_site(PROD_SITE, "active", guest_gate=gate)
    maintenance = render_nginx_site(PROD_SITE, "maintenance", guest_gate=gate)
    for rendered in (active, maintenance):
        http = rendered.rsplit("server {", 1)[1]
        assert http.index("return 418;") < http.index("return 301 https://$host$request_uri;")
        alias = re.search(r'location ~ "(.+)" \{', rendered)[1]
        assert re.fullmatch(alias, "/help/tickets/read//")
        assert not any(re.fullmatch(alias, path) for path in ("/login/", "/mcp/", "/help/other/"))
        for path in ("/help", "/help/tickets", "/help/tickets/read"):
            location = rendered.split(f"location = {path} {{", 1)[1].split("\n    }", 1)[0]
            assert 'add_header Cache-Control "no-store" always;' in location
            assert "access_log off;" in location and "error_log /dev/null;" in location
            if rendered == active:
                assert f"if (!-f {gate}/read-open) {{ return 404; }}" in location
                assert ("write-open) { return 503; }" in location) == (path == "/help/tickets")
                assert "client_max_body_size 8k;" in location
                assert "proxy_pass http://mcp_backend;" in location
            else:
                assert "return 404;" in location and "proxy_pass" not in location
        assert "location @mcp_guest_https_required {" in http
    assert stage385_deploy.ACTIVE_LOCATIONS in active
    assert stage385_deploy.REGISTRATION_PRIVACY_LOCATION in active
    stage385_deploy._require_guest_gate_closed(gate)
    gate.mkdir(parents=True)
    (gate / "write-open").touch()
    with pytest.raises(RuntimeError, match="RU guest ingress must be closed"):
        stage385_deploy._require_guest_gate_closed(gate)


def test_local_nginx_smoke_rejects_missing_mcp_and_redirect(monkeypatch):
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self, size):
            return b'{"status":"ok"}'

    class Opener:
        def __init__(self, mcp_status):
            self.mcp_status = mcp_status
            self.urls = []

        def open(self, request, timeout):
            self.urls.append(request.full_url)
            if request.full_url.endswith("/mcp"):
                raise urllib.error.HTTPError(request.full_url, self.mcp_status,
                                             "failed", {}, io.BytesIO())
            return Response()

    for status in (302, 404):
        opener = Opener(status)
        handlers = []

        def build_opener(*args):
            handlers.extend(args)
            return opener

        monkeypatch.setattr(stage385_deploy.urllib.request, "build_opener", build_opener)
        with pytest.raises(TimeoutError, match="local nginx healthz"):
            stage385_deploy._nginx_local_smoke("old.example", seconds=0.1)
        assert opener.urls == ["https://127.0.0.1:443/healthz",
                               "https://127.0.0.1:443/mcp"]
        redirects = [handler for handler in handlers
                     if isinstance(handler, stage385_deploy.urllib.request.HTTPRedirectHandler)]
        assert len(redirects) == 1
        assert redirects[0].redirect_request(None, None, 302, "", {}, "https://elsewhere") is None


def _simulate_cutover(monkeypatch, tmp_path, *, fail_ready=False, fail_smoke=False,
                      fail_nginx=False, repeat=False, partial_new=False, fail_preflight=False,
                      fail_probe=False, site_base_url="https://example.org",
                      site_env_style="equals", previous_privacy=False, site_privacy=None,
                      card_rollback_state="clear", protected=False, resume=False,
                      corrupt_bundle=False, mixed=False, refuse_candidate=False, ingress_check=None,
                      rollback_dsn_slot=None, guest_mode="", guest_drift_slot=None,
                      previous_guest=False, legacy_bundle=False, guest_env_extras=()):
    monkeypatch.delenv("SITE_BASE_URL", raising=False)
    live = tmp_path / "live"
    release = live / "releases" / ("a" * 40)
    release.mkdir(parents=True)
    (live / "docker-compose.yml").write_text((ROOT / "docker-compose.yml").read_text())
    (release / "docker-compose.yml").write_text((ROOT / "docker-compose.yml").read_text())
    (live / ".env").write_text(
        "FEEDBACK_FINGERPRINT_PEPPER=old\n"
        f"GRAFANA_ADMIN_PASSWORD={secrets.token_hex(24)}\n"
        f"METRICS_AUTH_TOKEN={secrets.token_hex(24)}\n"
        + (f"SITE_BASE_URL{'=' if site_env_style == 'equals' else ': '}{site_base_url}\n"
           if site_base_url is not None else ""))
    site = tmp_path / "site.conf"
    if site_privacy is None:
        site_privacy = previous_privacy
    previous_gate = live / "guest-ingress" / ("d" * 40) if previous_guest else None
    site.write_text(
        render_nginx_site(PROD_SITE, "active", registration_privacy=site_privacy, guest_gate=previous_gate)
        if repeat else PROD_SITE,
    )
    old_image = "sha256:" + "b" * 64
    new_image = "sha256:" + "c" * 64
    if repeat:
        previous = live / "releases" / ("d" * 40)
        previous.mkdir()
        (previous / "docker-compose.yml").write_text((ROOT / "docker-compose.yml").read_text())
        state_dir = live / "release-state"
        state_dir.mkdir()
        (state_dir / "base-nginx.conf").write_text(PROD_SITE)
        previous_state = {"release": str(previous), "image": old_image}
        if previous_privacy:
            previous_state["registration_privacy"] = True
        if previous_guest:
            previous_state["guest_ingress_release"] = previous.name
        (state_dir / "current.json").write_text(json.dumps(previous_state))
    events = []
    running_image = old_image
    serving = True
    fail_once = fail_smoke
    guest_env = {
        "FEEDBACK_GUEST_MODE": guest_mode,
        "FEEDBACK_GUEST_RELEASE_SHA": release.name if guest_mode else "",
        "FEEDBACK_GUEST_SECRET": "e" * 64 if guest_mode else "",
        "SITE_BASE_URL": site_base_url or DEFAULT_SITE_BASE_URL,
    }

    def current_worker():
        if not serving:
            raise RuntimeError("No working slot at port 8000")
        return "probe", old_image

    monkeypatch.setattr(stage385_deploy, "_project_and_image", current_worker)

    def run(*args, **kw):
        nonlocal fail_once
        events.append(("run", args))
        if args[:2] == ("bash", "scripts/post_deploy_smoke_checks.sh"):
            events.append(("smoke_token", bool(kw["env"].get("METRICS_AUTH_TOKEN"))))
            assert args[2:] == ("http://127.0.0.1:8000",)
            if fail_once:
                fail_once = False
                raise RuntimeError("injected internal smoke failure")
        if args[:3] == ("docker", "image", "inspect"):
            return new_image
        if args[:2] == ("docker", "run"):
            if new_image in args:
                return "" if refuse_candidate else "protected"
            assert old_image in args
            return "" if protected else "protected"
        if args[:2] == ("docker", "inspect"):
            if args[3] == "{{json .Config.Env}}":
                slot = args[-1]
                events.append(("guest_worker_env", slot))
                baked = "d" * 40 if slot == guest_drift_slot else release.name
                return json.dumps([f"{key}={value}" for key, value in guest_env.items()]
                                  + [f"ERROR_TRACKING_RELEASE={baked}", *guest_env_extras])
            return old_image if mixed and args[-1] == "mcp3" else running_image
        return ""

    monkeypatch.setattr(stage385_deploy, "_run", run)
    monkeypatch.setattr(stage385_deploy, "_container", lambda project, service: service)
    def compose(path, project, image, *args, **kw):
        nonlocal running_image, serving
        events.append(("compose", path.name, image, args))
        events.append(("compose_dir", path.parent, args))
        if path == release / "docker-compose.yml":
            events.append(("release_compose_origin", args, kw.get("site_base_url")))
        elif "availability-probe" in args and "up" in args:
            events.append(("rollback_probe_origin", kw.get("site_base_url")))
        if fail_probe and image == new_image and "availability-probe" in args and "up" in args:
            raise RuntimeError("injected availability probe startup failure")
        if path.name == "rollback.yml" and "up" in args:
            manifest = yaml.safe_load(path.read_text())
            for service in (("mcp", "mcp2", "mcp3") if repeat else ("mcp",)):
                assert any(isinstance(volume, dict) and volume.get("target") == "/app/.env"
                           and volume.get("source") == "./.env"
                           for volume in manifest["services"][service]["volumes"])
            assert (path.parent / ".env").resolve() == live / ".env"
        if "up" in args and "--force-recreate" in args:
            running_image = image
            serving = True
        if path.name == "rollback.yml" and args[:2] == ("exec", "-T"):
            _, _, slot, _, _, code, *names = args
            events.append(("rollback_dsn_verified", slot))
            env = dict.fromkeys(names, "")
            if slot == rollback_dsn_slot:
                env["SENTRY_DSN"] = "synthetic"
            subprocess.run([sys.executable, "-c", code, *names], env=env, check=True)
        if args[:7] == ("run", "-T", "--rm", "--no-deps", "mcp", "python", "-c"):
            events.append(("card_rollback_state",))
            assert path == release / "docker-compose.yml" and image == new_image
            if card_rollback_state == "read-failed":
                raise subprocess.CalledProcessError(1, args[:7])
            return card_rollback_state
        if args == ("config", "--format", "json"):
            token = secrets.token_hex(24)
            services = {slot: {"environment": guest_env | {"METRICS_AUTH_TOKEN": token}}
                        for slot in stage385_deploy.SLOTS}
            services["availability-probe"] = {"environment": {
                "METRICS_AUTH_TOKEN": token, "SITE_BASE_URL":
                kw.get("site_base_url") if kw.get("site_base_url") is not None else
                (site_base_url if site_base_url is not None else "")}}
            return json.dumps({"services": services})
        return ""

    monkeypatch.setattr(stage385_deploy, "_compose", compose)
    monkeypatch.setattr(stage385_deploy, "_backup_pg", lambda project, bundle: (
        events.append(("backup",)) or bundle / "backup"))
    monkeypatch.setattr(stage385_deploy, "_write_site", lambda candidate, path: (
        events.append(("nginx", "active" if "mcp_session_backend" in candidate else
                       "maintenance" if "return 503" in candidate else "old")) or
        path.write_text(candidate)))
    def expect_fenced_workers(project, slots):
        assert project == "probe" and slots == tuple(stage385_deploy.SLOTS) and not serving
        events.append(("fenced_slots",))

    monkeypatch.setattr(stage385_deploy, "_require_stopped_slots", expect_fenced_workers)
    def stop_old(project, slots, **kwargs):
        nonlocal serving
        events.append(("stop_old",))
        events.append(("stop_slots", slots, kwargs.get("fence", False)))
        serving = False

    monkeypatch.setattr(stage385_deploy, "_stop_old", stop_old)
    monkeypatch.setattr(stage385_deploy, "_running_new_slots", lambda project, image: (
        ("mcp",) if partial_new else tuple(stage385_deploy.SLOTS)))

    def ready(port):
        events.append(("ready", port))
        if fail_ready and port == 8001:
            raise TimeoutError("slot failed")

    monkeypatch.setattr(stage385_deploy, "_ready", ready)
    def preflight(port):
        events.append(("protocol", port))
        if fail_preflight and port == 8001:
            raise RuntimeError("slot is not stateless")

    monkeypatch.setattr(stage385_deploy, "_stateless_protocol_ready", preflight)
    def nginx_smoke(hostname):
        events.append(("nginx_smoke", hostname))
        if ingress_check is not None:
            ingress_check()
        if fail_nginx:
            raise TimeoutError("local nginx route failed")

    monkeypatch.setattr(stage385_deploy, "_nginx_local_smoke", nginx_smoke)
    if refuse_candidate:
        with pytest.raises(RuntimeError, match="did not prove Report AI response protection"):
            stage385_deploy.deploy(release, live, release.name, site=site, pepper="new")
        assert not (live / "release-state" / "rollback" / release.name).exists()
        assert not any(event[0] in {"nginx", "stop_old", "backup"} for event in events)
        return events, site, old_image
    if guest_drift_slot:
        with pytest.raises(RuntimeError, match=f"RU guest runtime environment differs in {guest_drift_slot}"):
            stage385_deploy.deploy(release, live, release.name, site=site, pepper="new")
    elif fail_ready or fail_smoke or fail_nginx or fail_preflight or fail_probe or mixed:
        with pytest.raises((TimeoutError, RuntimeError),
                           match="slot failed|slot is not stateless|injected internal smoke failure|local nginx route failed|injected availability probe startup failure|mcp3 image disagrees"):
            stage385_deploy.deploy(release, live, release.name, site=site, pepper="new")
    else:
        stage385_deploy.deploy(release, live, release.name, site=site, pepper="new")
    bundle = live / "release-state" / "rollback" / release.name
    if resume:
        def bundle_contents():
            return {path.name: path.read_bytes() for path in bundle.iterdir() if not path.is_symlink()}

        assert "return 503" in site.read_text()
        assert not serving
        if legacy_bundle:
            metadata = bundle / "metadata.json"
            legacy = json.loads(metadata.read_text())
            del legacy["guest_ingress_release"]
            metadata.write_text(json.dumps(legacy, indent=2))
            site.write_text(render_nginx_site(PROD_SITE, "maintenance"))
        initial = bundle_contents()
        if corrupt_bundle:
            (bundle / "nginx-before.conf").write_text("unexpected candidate")
            with pytest.raises(RuntimeError, match="recovery bundle disagrees"):
                stage385_deploy.deploy(release, live, release.name, site=site, pepper="new",
                                       recover_protected=True)
            assert "return 503" in site.read_text()
        else:
            stage385_deploy.deploy(release, live, release.name, site=site, pepper="new",
                                   recover_protected=True)
            assert bundle_contents() == initial
            assert json.loads((live / "release-state" / "current.json").read_text())["image"] == new_image
    manifest = yaml.safe_load((bundle / "rollback.yml").read_text())
    assert manifest["services"]["mcp"]["image"] == old_image
    if repeat:
        assert all(manifest["services"][name]["image"] == old_image for name in ("mcp2", "mcp3"))
    assert bundle.is_relative_to(live) and not bundle.is_relative_to(release)
    if not repeat:
        with tarfile.open(bundle / "old-source.tar.gz") as archive:
            assert "docker-compose.yml" in archive.getnames()
            assert ".env" not in archive.getnames()
    assert events.index(("backup",)) < events.index(("nginx", "maintenance"))
    assert events.index(("nginx", "maintenance")) < events.index(("stop_old",))
    assert events.index(("stop_old",)) < events.index(("ready", 8000))
    return events, site, old_image


@pytest.mark.parametrize("failure", ["fail_ready", "fail_smoke", "mixed"])
def test_protected_cutover_never_reopens_the_previous_image(monkeypatch, tmp_path, failure):
    events, site, _ = _simulate_cutover(monkeypatch, tmp_path, repeat=True, protected=True,
                                        **{failure: True})
    assert events.count(("nginx", "active")) == (1 if failure == "fail_smoke" else 0)
    assert not any(event[0:2] == ("compose", "rollback.yml") and "up" in event[3]
                   for event in events)
    assert "return 503" in site.read_text()


def test_protected_recovery_reuses_bundle_and_checks_unknown_writes(monkeypatch, tmp_path):
    events, site, _ = _simulate_cutover(monkeypatch, tmp_path, repeat=True, protected=True,
                                        fail_smoke=True, resume=True)
    assert events.count(("backup",)) == 1
    assert events.count(("card_rollback_state",)) == 2
    assert events.count(("fenced_slots",)) == 2
    assert events.count(("nginx", "active")) == 2
    assert stage385_deploy.ACTIVE_LOCATIONS in site.read_text()


def test_protected_recovery_rejects_changed_bundle(monkeypatch, tmp_path):
    events, _, _ = _simulate_cutover(monkeypatch, tmp_path, repeat=True, protected=True,
                                     fail_smoke=True, resume=True, corrupt_bundle=True)
    assert events.count(("nginx", "active")) == 1
    assert events.count(("card_rollback_state",)) == 1


def test_ordinary_automatic_entry_requires_positive_image_proof(monkeypatch, tmp_path):
    _simulate_cutover(monkeypatch, tmp_path, repeat=True, refuse_candidate=True)


def test_missing_site_origin_reaches_probe_compose_up(monkeypatch, tmp_path):
    events, _, _ = _simulate_cutover(monkeypatch, tmp_path, site_base_url=None)
    origin = DEFAULT_SITE_BASE_URL
    assert ("release_compose_origin", ("config", "--format", "json"), origin) in events
    assert ("release_compose_origin",
            ("up", "-d", "--no-build", "availability-probe"), origin) in events


def test_missing_site_origin_uses_canonical_default_not_nginx_server_name(monkeypatch, tmp_path):
    events, _, _ = _simulate_cutover(monkeypatch, tmp_path, site_base_url=None)
    assert DEFAULT_SITE_BASE_URL != "https://old.example"
    assert ("release_compose_origin", ("config", "--format", "json"),
            DEFAULT_SITE_BASE_URL) in events
    assert ("release_compose_origin",
            ("up", "-d", "--no-build", "availability-probe"),
            DEFAULT_SITE_BASE_URL) in events


def test_compose_up_passes_site_origin_to_subprocess_environment(monkeypatch, tmp_path):
    release = tmp_path / "release"
    release.mkdir()
    (release / ".env").write_text("METRICS_AUTH_TOKEN=synthetic\n")
    for key in stage385_deploy.GUEST_ENV:
        monkeypatch.setenv(key, "synthetic-shell-value")
    seen = {}

    def run(*args, **kwargs):
        seen["args"] = args
        seen["environment"] = kwargs["env"]
        return ""

    monkeypatch.setattr(stage385_deploy, "_run", run)
    stage385_deploy._compose(release / "docker-compose.yml", "test", "sha256:" + "a" * 64,
                             "up", "-d", "--no-build", "availability-probe",
                             site_base_url="https://old.example")
    assert seen["args"][-4:] == ("up", "-d", "--no-build", "availability-probe")
    assert set(stage385_deploy.GUEST_ENV).isdisjoint(seen["environment"])
    assert seen["environment"]["SITE_BASE_URL"] == "https://old.example"


def test_explicit_invalid_site_origin_still_fails_closed(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="SITE_BASE_URL must be an HTTPS origin"):
        _simulate_cutover(monkeypatch, tmp_path, site_base_url="http://old.example")


def test_colon_assignment_invalid_site_origin_fails_closed(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="SITE_BASE_URL must be an HTTPS origin"):
        _simulate_cutover(monkeypatch, tmp_path, site_base_url="http://old.example",
                          site_env_style="colon")


def test_missing_site_origin_is_injected_for_rollback_probe(monkeypatch, tmp_path):
    events, _, _ = _simulate_cutover(monkeypatch, tmp_path, site_base_url=None,
                                     repeat=True, fail_probe=True)
    assert ("rollback_probe_origin", DEFAULT_SITE_BASE_URL) in events


def test_fallback_decision_reads_release_env_file(monkeypatch, tmp_path):
    original = stage385_deploy._site_base_url_override
    checked = []

    def capture(env_file):
        checked.append(env_file)
        return original(env_file)

    monkeypatch.setattr(stage385_deploy, "_site_base_url_override", capture)
    _simulate_cutover(monkeypatch, tmp_path, site_base_url=None)
    release_env = tmp_path / "live/releases" / ("a" * 40) / ".env"
    assert checked == [release_env]
    assert release_env.resolve() == tmp_path / "live/.env"


def test_cutover_waits_for_three_slots_before_nginx(monkeypatch, tmp_path):
    events, site, _ = _simulate_cutover(monkeypatch, tmp_path)
    assert events.index(("ready", 8002)) < events.index(("protocol", 8002))
    assert events.index(("protocol", 8002)) < events.index(("nginx", "active"))
    assert events.index(("nginx", "active")) < events.index(("nginx_smoke", "old.example"))
    assert ("smoke_token", True) in events
    assert "mcp_session_backend" in site.read_text()


def test_failed_cutover_rolls_back_pinned_image(monkeypatch, tmp_path):
    events, site, old_image = _simulate_cutover(monkeypatch, tmp_path, fail_ready=True)
    assert events.count(("stop_old",)) == 2
    rollback_index = next(i for i, e in enumerate(events)
                          if e[:3] == ("compose", "rollback.yml", old_image) and "up" in e[3])
    assert [i for i, e in enumerate(events) if e == ("stop_old",)][1] < rollback_index
    assert any(e[:3] == ("compose", "rollback.yml", old_image) and "up" in e[3] for e in events)
    assert events[-1] == ("nginx", "old")
    assert site.read_text() == PROD_SITE


@pytest.mark.parametrize("card_state, can_restore", [
    ("clear", True),
    ("pending", False),
    ("read-failed", False),
    ("unrecognized", False),
])
def test_ru_rollback_requires_clear_card_attempts_after_drain(
    monkeypatch, tmp_path, card_state, can_restore,
):
    events, site, old_image = _simulate_cutover(
        monkeypatch, tmp_path, repeat=True, fail_smoke=True, card_rollback_state=card_state,
    )
    latest_maintenance = max(i for i, event in enumerate(events) if event == ("nginx", "maintenance")
                             and i < events.index(("stop_slots", tuple(stage385_deploy.SLOTS), True)))
    drained = events.index(("stop_slots", tuple(stage385_deploy.SLOTS), True))
    checked = events.index(("card_rollback_state",))
    assert latest_maintenance < drained < checked
    restores = [i for i, event in enumerate(events)
                if event[:3] == ("compose", "rollback.yml", old_image) and "up" in event[3]]
    if can_restore:
        assert len(restores) == 1 and checked < restores[0]
        assert events[-1] == ("nginx", "active")
    else:
        assert not restores
        assert events[-1] == ("nginx", "maintenance")
        assert "return 503" in site.read_text()


def test_ru_rollback_requires_complete_drain_after_admission(monkeypatch, tmp_path):
    events, site, old_image = _simulate_cutover(
        monkeypatch, tmp_path, repeat=True, fail_smoke=True, partial_new=True,
    )
    assert ("card_rollback_state",) not in events
    assert not any(event[:3] == ("compose", "rollback.yml", old_image) and "up" in event[3]
                   for event in events)
    assert ("stop_slots", ("mcp",), True) in events
    assert events[-1] == ("nginx", "maintenance")
    assert "return 503" in site.read_text()


def test_failed_smoke_automatically_restores_manifest_and_nginx(monkeypatch, tmp_path):
    events, site, old_image = _simulate_cutover(monkeypatch, tmp_path, fail_smoke=True)
    assert ("smoke_token", True) in events
    assert any(e[:3] == ("compose", "rollback.yml", old_image) and "up" in e[3]
               for e in events)
    assert events[-1] == ("nginx", "old")
    assert site.read_text() == PROD_SITE


def test_failed_probe_start_restores_release_state_and_old_monitoring(monkeypatch, tmp_path):
    events, site, old_image = _simulate_cutover(monkeypatch, tmp_path, repeat=True,
                                                fail_probe=True)
    state = json.loads((tmp_path / "live/release-state/current.json").read_text())
    previous = tmp_path / "live/releases" / ("d" * 40)
    assert state == {"release": str(previous), "image": old_image}
    assert any(event[0] == "compose_dir" and event[1] == previous
               and "prometheus" in event[2] for event in events)
    assert site.read_text() == render_nginx_site(PROD_SITE, "active", registration_privacy=False)


def test_rollback_monitoring_cannot_recreate_workers_with_original_dsn(monkeypatch, tmp_path):
    events, _, old_image = _simulate_cutover(monkeypatch, tmp_path, repeat=True, fail_probe=True)
    monitoring, = [event for event in events
                   if event[:3] == ("compose", "docker-compose.yml", old_image)
                   and "up" in event[3] and "availability-probe" in event[3]]
    assert "--no-deps" in monitoring[3]
    checks = [("rollback_dsn_verified", slot) for slot in stage385_deploy.SLOTS]
    assert events.index(monitoring) < min(events.index(check) for check in checks)
    assert max(events.index(check) for check in checks) < events.index(("nginx", "active"), events.index(monitoring))
    manifest, = (tmp_path / "live/release-state/rollback").glob("*/rollback.yml")
    services = yaml.safe_load(manifest.read_text())["services"]
    for service in stage385_deploy.SLOTS:
        environment = services[service]["environment"]
        for key in ("ERROR_TRACKING_DSN", "SENTRY_DSN"):
            assert [entry for entry in environment if entry.split("=", 1)[0] == key] == [f"{key}="]


def test_rollback_stays_in_maintenance_when_effective_dsn_is_present(monkeypatch, tmp_path):
    events, site, _ = _simulate_cutover(
        monkeypatch, tmp_path, repeat=True, fail_probe=True, rollback_dsn_slot="mcp2",
    )
    assert ("rollback_dsn_verified", "mcp2") in events
    assert "return 503" in site.read_text()


def test_failed_local_nginx_route_automatically_rolls_back(monkeypatch, tmp_path):
    events, site, old_image = _simulate_cutover(monkeypatch, tmp_path, fail_nginx=True)
    assert ("nginx_smoke", "old.example") in events
    assert any(e[:3] == ("compose", "rollback.yml", old_image) and "up" in e[3]
               for e in events)
    assert site.read_text() == PROD_SITE


def test_repeat_release_keeps_three_slot_rollback(monkeypatch, tmp_path):
    events, site, old_image = _simulate_cutover(monkeypatch, tmp_path, repeat=True)
    assert "mcp_session_backend" in site.read_text()
    assert any(e == ("compose", "rollback.yml", old_image, ("config", "--quiet")) for e in events)


def test_partial_start_rolls_back_after_fencing_running_new_slot(monkeypatch, tmp_path):
    events, site, old_image = _simulate_cutover(monkeypatch, tmp_path, fail_ready=True,
                                                partial_new=True)
    fence = events.index(("stop_slots", ("mcp",), True))
    restore = next(i for i, e in enumerate(events)
                   if e[:3] == ("compose", "rollback.yml", old_image) and "up" in e[3])
    assert fence < restore
    assert site.read_text() == PROD_SITE


def test_partial_new_fleet_only_drains_started_slots(monkeypatch):
    image = "sha256:" + "c" * 64
    old = "sha256:" + "b" * 64
    calls = []

    def run(*args, **kwargs):
        calls.append(args)
        if args[:3] == ("docker", "ps", "-aq"):
            return {"mcp": "new-mcp", "mcp2": "old-mcp2", "mcp3": ""}[args[-1].split("=")[-1]]
        if args[:3] == ("docker", "inspect", "-f"):
            if args[3] == "{{.State.Running}}":
                return "true"
            return {"new-mcp": image, "old-mcp2": old}[args[-1]]
        return ""

    monkeypatch.setattr(stage385_deploy, "_run", run)
    assert stage385_deploy._running_new_slots("probe", image) == ("mcp",)
    assert not any(call[:3] == ("docker", "kill", "--signal=USR1") for call in calls)

    def exited(*args, **kwargs):
        if args[:3] == ("docker", "ps", "-aq"):
            return "new-mcp" if args[-1].endswith("=mcp") else ""
        if args[3] == "{{.State.Running}}":
            return "false"
        return image

    monkeypatch.setattr(stage385_deploy, "_run", exited)
    with pytest.raises(RuntimeError, match="without proven drain"):
        stage385_deploy._running_new_slots("probe", image)


def test_failed_stateless_preflight_keeps_maintenance_until_rollback(monkeypatch, tmp_path):
    events, site, _ = _simulate_cutover(monkeypatch, tmp_path, repeat=True,
                                        fail_preflight=True)
    assert ("protocol", 8000) in events and ("protocol", 8001) in events
    rollback = next(index for index, event in enumerate(events)
                    if event[0] == "compose" and event[1] == "rollback.yml"
                    and "up" in event[3])
    assert events.index(("protocol", 8001)) < rollback < events.index(("nginx", "active"))
    assert ("card_rollback_state",) not in events
    assert events.count(("stop_old",)) == 2
    assert "mcp_session_backend" in site.read_text()


def test_both_release_ingresses_keep_address_lookup_out_of_nginx_logs():
    active = render_nginx_site(PROD_SITE, "active")
    eu = (ROOT / "ops/nginx/drcloudy-location.conf").read_text()
    for tls_config, upstream in ((active, "mcp_backend"), (eu, "127.0.0.1:8000")):
        (_, location) = tls_config.split("location = /register/clinic-address {", 1)
        directives = location.split("}", 1)[0]
        assert "access_log off;" in directives
        assert "error_log /dev/null;" in directives
        assert "client_max_body_size 4k;" in directives
        assert 'add_header Cache-Control "no-store" always;' in directives
        assert 'add_header Referrer-Policy "no-referrer" always;' in directives
        assert f"proxy_pass http://{upstream};" in directives


@pytest.mark.parametrize("previous_privacy", [False, True])
def test_ru_cutover_persists_privacy_version_after_accepting_expected_nginx(monkeypatch, tmp_path, previous_privacy):
    _, site, _ = _simulate_cutover(monkeypatch, tmp_path, repeat=True, previous_privacy=previous_privacy)
    state = json.loads((tmp_path / "live/release-state/current.json").read_text())
    assert state["registration_privacy"] is True
    assert state["guest_ingress_release"] == "a" * 40
    assert site.read_text() == render_nginx_site(PROD_SITE, "active",
                                              guest_gate=tmp_path / "live/guest-ingress" / ("a" * 40))


def test_ru_cutover_rejects_legacy_nginx_after_privacy_was_deployed(monkeypatch, tmp_path):
    with pytest.raises(RuntimeError, match="disagrees with release state"):
        _simulate_cutover(monkeypatch, tmp_path, repeat=True, previous_privacy=True, site_privacy=False)


def test_ru_guest_environment_checked_on_all_slots_before_ingress(monkeypatch, tmp_path):
    events, _, _ = _simulate_cutover(
        monkeypatch, tmp_path, guest_mode="enabled", site_base_url=DEFAULT_SITE_BASE_URL,
        guest_env_extras=("ERROR_TRACKING_DSN",),
    )
    active = events.index(("nginx", "active"))
    assert all(events.index(("guest_worker_env", slot)) < active for slot in stage385_deploy.SLOTS)


def test_ru_guest_release_mismatch_keeps_maintenance_until_legacy_rollback(monkeypatch, tmp_path):
    events, site, _ = _simulate_cutover(
        monkeypatch, tmp_path, guest_mode="enabled", site_base_url=DEFAULT_SITE_BASE_URL,
        guest_drift_slot="mcp3",
    )
    assert ("nginx", "active") not in events
    assert site.read_text() == PROD_SITE


def test_ru_guest_rollback_restores_previously_rendered_active_site(monkeypatch, tmp_path):
    _, site, _ = _simulate_cutover(
        monkeypatch, tmp_path, repeat=True, previous_privacy=True, previous_guest=True, fail_smoke=True,
    )
    gate = tmp_path / "live/guest-ingress" / ("d" * 40)
    assert site.read_text() == render_nginx_site(PROD_SITE, "active", guest_gate=gate)
    assert not (gate / "read-open").exists() and not (gate / "write-open").exists()


def test_ru_guest_recovers_from_a_legacy_maintenance_receipt(monkeypatch, tmp_path):
    _, site, _ = _simulate_cutover(
        monkeypatch, tmp_path, repeat=True, fail_smoke=True, protected=True, resume=True, legacy_bundle=True,
    )
    assert site.read_text() == render_nginx_site(
        PROD_SITE, "active", guest_gate=tmp_path / "live/guest-ingress" / ("a" * 40),
    )
