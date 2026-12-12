"""Operate only the DrCloudy project on the verified EU host."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time
from tempfile import NamedTemporaryFile
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from scripts.deploy_mcp_probe import (
    has_bearer_metadata, oauth_origin_ready, require_oauth_metadata, stateless_protocol_ready,
)
from scripts.drcloudy_release import DOCKER, IMAGE_ID, RELEASE_ROOT, SHA, Target, host_for_origin
from scripts.drcloudy_start import proxy_ipv4
from scripts.drcloudy_state import ReleaseBusy, ReleaseState, StateStore

PROJECT = "drcloudy"
PROFILE = "drcloudy"
SERVICES = {"postgres", "redis", "migrate", "mcp", "availability-probe", "prometheus"}
LOCAL_ENV = {"PATH": os.defpath}
DB_FIELDS = ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")


def execute(words, *, env=LOCAL_ENV, timeout=180) -> str:
    completed = subprocess.run(words, check=True, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, env=env, timeout=timeout)
    return completed.stdout.strip()


def readiness(seconds: int = 90) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with opener.open("http://127.0.0.1:8000/readyz", timeout=2) as response:
                if json.load(response).get("probe") == "readiness":
                    return
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(1)
    raise TimeoutError("DrCloudy worker did not become ready")


def verify_postgres_dns(network: dict, expected: str) -> None:
    endpoints = network.get("Containers") or {}
    if expected not in endpoints:
        raise RuntimeError("DrCloudy PostgreSQL DNS target is not attached")
    containers = json.loads(execute([*DOCKER, "inspect", *endpoints]))
    matches = set()
    for container in containers:
        settings = container["NetworkSettings"]["Networks"].get(network["Name"], {})
        names = {container["Name"].lstrip("/"), *(settings.get("Aliases") or []),
                 *(settings.get("DNSNames") or [])}
        if any(name.rstrip(".").casefold() == "postgres" for name in names):
            matches.add(container["Id"])
    if matches != {expected}:
        raise RuntimeError("DrCloudy PostgreSQL DNS must resolve to one approved container")


class LocalRelease:
    def __init__(self, root: Path, sha: str, origin: str) -> None:
        if not SHA.fullmatch(sha):
            raise ValueError("A full staged DrCloudy commit is required")
        self.root, self.sha, self.origin = root, sha, origin
        self.directory = root / "releases" / sha
        self.image = (self.directory / ".drcloudy-image-id").read_text().strip()
        if not IMAGE_ID.fullmatch(self.image):
            raise ValueError("A pinned DrCloudy image ID is required")
        label = execute([*DOCKER, "image", "inspect", "-f",
                         '{{index .Config.Labels "org.opencontainers.image.revision"}}', self.image])
        if label != sha:
            raise RuntimeError("DrCloudy image does not identify the staged commit")
        self.environment = dict(LOCAL_ENV, MCP_IMAGE=self.image, DRCLOUDY_CONTROL_DIR=str(root / "control"))
        settings = self.root / ".env.drcloudy"
        metadata = settings.lstat()
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.geteuid() or
                metadata.st_mode & 0o077):
            raise RuntimeError("DrCloudy private env file is required")
        self.settings = settings.read_bytes()
        self.pg_environment: dict[str, str] = {}
        self.pg_container: str | None = None

    @contextmanager
    def env_file(self):
        with NamedTemporaryFile(prefix="drcloudy-env-") as snapshot:
            snapshot.write(self.settings)
            snapshot.flush()
            yield snapshot.name

    def compose(self, *args: str, timeout=180) -> str:
        with self.env_file() as snapshot:
            return execute([*DOCKER, "compose", "--env-file", snapshot,
                            "--project-name", PROJECT, "--profile", PROFILE,
                            "-f", str(self.directory / "docker-compose.yml"),
                            "-f", str(self.directory / "docker-compose.drcloudy.yml"), *args],
                           env=self.environment, timeout=timeout)

    def verify_model(self) -> None:
        config = json.loads(self.compose("config", "--format", "json"))
        if config["name"] != PROJECT or set(config["services"]) != SERVICES:
            raise RuntimeError("Unexpected DrCloudy service set")
        services = config["services"]
        app, migration, postgres = (services[name] for name in ("mcp", "migrate", "postgres"))
        app_env, migration_env, pg_env = (service["environment"] for service in (app, migration, postgres))
        db = urlsplit(app_env["DATABASE_URL"])
        if (app["image"] != self.image or migration["image"] != self.image or
                app_env["SITE_BASE_URL"] != self.origin or
                migration_env["DATABASE_URL"] != app_env["DATABASE_URL"] or
                db.scheme != "postgresql+asyncpg" or db.hostname != "postgres" or db.port != 5432 or
                db.path != "/vetmanager" or pg_env["POSTGRES_DB"] != "vetmanager" or
                db.username != pg_env["POSTGRES_USER"] or db.password != pg_env["POSTGRES_PASSWORD"] or
                not re.fullmatch(r"[A-Za-z0-9_-]+", db.password or "")):
            raise RuntimeError("DrCloudy image, origin, or local database binding differs")
        networks = config["networks"]
        if (set(networks) != {"default"} or networks["default"]["name"] != f"{PROJECT}_default" or
                networks["default"].get("external") or networks["default"].get("driver_opts") or
                networks["default"].get("driver") not in {None, "bridge"} or
                any(set(service.get("networks", {})) != {"default"} or service.get("network_mode")
                    for service in services.values())):
            raise RuntimeError("DrCloudy services must use the dedicated Compose network")
        volumes = config["volumes"]
        pg_volume = postgres.get("volumes", [])
        if (len(pg_volume) != 1 or pg_volume[0]["type"] != "volume" or
                pg_volume[0]["source"] != "drcloudy-postgres-data" or
                pg_volume[0]["target"] != "/var/lib/postgresql/data" or postgres.get("ports")):
            raise RuntimeError("DrCloudy PostgreSQL must have its dedicated unpublished volume")
        allowed_binds = {
            "mcp": {str(self.root / "control")},
            "prometheus": {str(self.directory / "ops/prometheus/prometheus.drcloudy.yml")},
        }
        if any({mount["source"] for mount in service.get("volumes", []) if mount["type"] == "bind"}
               != allowed_binds.get(name, set()) for name, service in services.items()):
            raise RuntimeError("DrCloudy Compose would bind an unexpected host path")
        if any(volume["name"] != f"{PROJECT}_{key}" or volume.get("external") or
               volume.get("driver") not in {None, "local"} or volume.get("driver_opts")
               for key, volume in volumes.items()):
            raise RuntimeError("DrCloudy volume would use shared or external storage")

        self.pg_environment = {key: pg_env[key] for key in DB_FIELDS}

    def verify_database(self) -> str:
        if not self.pg_environment:
            raise RuntimeError("DrCloudy database configuration was not approved")
        container = self.compose("ps", "-q", "postgres")
        if not re.fullmatch(r"[a-f0-9]{12}(?:[a-f0-9]{52})?", container):
            raise RuntimeError("Expected one running DrCloudy database container")
        live, = json.loads(execute([*DOCKER, "inspect", container]))
        settings = live["Config"]
        labels = settings["Labels"]
        env = dict(item.split("=", 1) for item in settings["Env"])
        network_name = f"{PROJECT}_default"
        networks = live["NetworkSettings"]["Networks"]
        network, = json.loads(execute([*DOCKER, "network", "inspect", network_name]))
        network_labels = network["Labels"]
        mounts = live["Mounts"]
        volume_name = f"{PROJECT}_drcloudy-postgres-data"
        volume, = json.loads(execute([*DOCKER, "volume", "inspect", volume_name]))
        volume_labels = volume["Labels"] or {}
        if (volume["Driver"] != "local" or volume.get("Options") or
                volume_labels.get("com.docker.compose.project") != PROJECT or
                volume_labels.get("com.docker.compose.volume") != "drcloudy-postgres-data" or
                labels.get("com.docker.compose.project") != PROJECT or
                labels.get("com.docker.compose.service") != "postgres" or
                any(env.get(key) != value for key, value in self.pg_environment.items()) or
                set(networks) != {network_name} or networks[network_name]["NetworkID"] != network["Id"] or
                network["Driver"] != "bridge" or network_labels.get("com.docker.compose.project") != PROJECT or
                network_labels.get("com.docker.compose.network") != "default" or
                len(mounts) != 1 or mounts[0]["Type"] != "volume" or
                mounts[0]["Name"] != volume_name or
                mounts[0]["Destination"] != "/var/lib/postgresql/data" or
                (self.pg_container is not None and self.pg_container != live["Id"])):
            raise RuntimeError("Running DrCloudy PostgreSQL differs from the approved Compose model")
        verify_postgres_dns(network, live["Id"])
        self.pg_container = live["Id"]
        return self.pg_container

    def initialize_dependencies(self) -> None:
        self.compose("up", "-d", "--wait", "postgres", "redis")
        gateway = execute([*DOCKER, "network", "inspect",
                           "--format", '{{(index .IPAM.Config 0).Gateway}}', f"{PROJECT}_default"])
        self.environment["DRCLOUDY_PROXY_IPV4"] = proxy_ipv4(gateway)
        self.verify_database()

    def query(self, sql: str) -> str:
        return execute([*DOCKER, "exec", self.verify_database(), "sh", "-c",
                        'exec psql -v ON_ERROR_STOP=1 -At -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"',
                        "sh", sql])

    def revision(self) -> list[str]:
        if not self.query("SELECT to_regclass('alembic_version')"):
            return []
        return self.query("SELECT version_num FROM alembic_version ORDER BY version_num").splitlines()

    def declared_revisions(self) -> list[str]:
        rows = self.compose("run", "-T", "--rm", "--no-deps", "migrate", "alembic", "heads").splitlines()
        revisions = sorted(row.split()[0] for row in rows if re.fullmatch(r"[a-z0-9_]+ \(head\)", row))
        if not revisions or len(revisions) != len(rows):
            raise RuntimeError("DrCloudy candidate does not declare valid Alembic heads")
        return revisions

    def empty_database(self) -> bool:
        return self.query("""
            SELECT NOT EXISTS (
                SELECT 1 FROM pg_namespace
                  WHERE nspname NOT IN ('information_schema', 'public') AND nspname !~ '^pg_'
                UNION ALL SELECT 1 FROM pg_depend
                  WHERE refclassid = 'pg_namespace'::regclass
                    AND refobjid = to_regnamespace('public')
                UNION ALL SELECT 1 FROM pg_extension WHERE extname <> 'plpgsql'
                UNION ALL SELECT 1 WHERE to_regnamespace('public') IS NULL
            )
        """) == "t"

    def prepare_migration(self) -> str:
        self.compose("up", "--no-start", "--no-deps", "--no-build", "--force-recreate", "migrate")
        container = self.compose("ps", "--all", "-q", "migrate")
        if not re.fullmatch(r"[a-f0-9]{64}", container):
            if not re.fullmatch(r"[a-f0-9]{12}", container):
                raise RuntimeError("Expected one prepared DrCloudy migration container")
            container = execute([*DOCKER, "inspect", "-f", "{{.Id}}", container])
        if execute([*DOCKER, "inspect", "-f", "{{.Image}}", container]) != self.image:
            raise RuntimeError("DrCloudy migration container image changed")
        return container

    def run_migration(self, container: str) -> None:
        execute([*DOCKER, "start", "-a", container], timeout=300)

    def backup(self) -> None:
        container = self.verify_database()
        with self.env_file() as snapshot:
            execute([str(self.directory / "scripts/backup_drcloudy_postgres.sh"),
                     snapshot, str(self.root / "backups"), container],
                    env=self.environment, timeout=300)

    def start_worker(self) -> None:
        self.compose("up", "-d", "--no-deps", "--no-build", "--force-recreate", "mcp")
        self.verify_worker()
        self.compose("up", "-d", "--no-deps", "--no-build", "availability-probe", "prometheus")

    def verify_worker(self) -> None:
        container = self.compose("ps", "-q", "mcp")
        if not container or execute([*DOCKER, "inspect", "-f", "{{.Image}}", container]) != self.image:
            raise RuntimeError("Running DrCloudy worker does not match approved image")
        readiness()
        oauth_origin_ready(8000, self.origin)
        stateless_protocol_ready(8000)


def running_workers() -> list[str]:
    return execute([*DOCKER, "ps", "-q",
                    "--filter", f"label=com.docker.compose.project={PROJECT}",
                    "--filter", "label=com.docker.compose.service=mcp"]).splitlines()


def running_worker() -> str | None:
    running = running_workers()
    if len(running) > 1:
        raise RuntimeError("Unexpected number of running DrCloudy workers")
    return running[0] if running else None


def verify_current_worker(store: StateStore, state: ReleaseState) -> None:
    try:
        worker = running_worker()
        if not worker or (state.current and
                          execute([*DOCKER, "inspect", "-f", "{{.Image}}", worker]) == state.current["image"]):
            return
    except (RuntimeError, subprocess.SubprocessError):
        store.request_stop()
        store.close_ingress()
        raise
    store.request_stop()
    store.close_ingress()
    stop_worker()
    raise RuntimeError("Running DrCloudy worker differs from release state")


def stop_worker() -> None:
    workers = running_workers()
    if workers:
        execute([*DOCKER, "stop", "--time", "25", *workers], timeout=60)


def migration_workers(*flags: str) -> list[str]:
    return execute([*DOCKER, "ps", "--no-trunc", "-q", *flags,
                    "--filter", f"label=com.docker.compose.project={PROJECT}",
                    "--filter", "label=com.docker.compose.service=migrate"]).splitlines()


def fence_migrations() -> None:
    for container in migration_workers("--all"):
        if not re.fullmatch(r"[a-f0-9]{64}", container):
            raise RuntimeError("Invalid owned DrCloudy migration container")
        execute([*DOCKER, "rm", "-f", container], timeout=60)


def reject_untracked_release(store: StateStore, state: ReleaseState) -> None:
    migrations = migration_workers("--all")
    if not (store.ingress.exists() or running_workers() or migrations):
        return
    store.request_stop()
    store.close_ingress()
    if migrations:
        state = replace(state, generation=state.generation + 1, phase="blocked",
                        candidate={"untracked_migrations": migrations})
        store.write(state)
    stop_release_processes()
    raise RuntimeError("DrCloudy has live state without an approved release record")


def stop_release_processes() -> None:
    try:
        stop_worker()
    finally:
        fence_migrations()


def recover_pre_migration(store: StateStore, state: ReleaseState) -> None:
    active_migrations = migration_workers()
    if state.current or active_migrations:
        store.request_stop()
    if active_migrations:
        candidate = dict(state.candidate or {}, untracked_migrations=active_migrations)
        store.write(replace(state, phase="blocked", candidate=candidate))
    stop_release_processes()
    if active_migrations:
        raise RuntimeError("DrCloudy migration was already running during preparation")
    store.write(replace(state, phase="stopped" if store.stopped.exists() else "new", candidate=None))


def deploy(store: StateStore, state: ReleaseState, release: LocalRelease) -> None:
    if store.stopped.exists() or state.phase not in {"new", "local_ready", "public"}:
        raise RuntimeError("DrCloudy needs explicit recovery or resume")
    release.verify_model()
    if state.phase == "new":
        reject_untracked_release(store, state)
    verify_current_worker(store, state)
    if state.current and state.current["sha"] == release.sha:
        if state.current["image"] != release.image:
            raise RuntimeError("Existing DrCloudy commit has a different approved image")
        if release.revision() != state.current["revisions"]:
            raise RuntimeError("Existing DrCloudy release has unexpected PostgreSQL revisions")
        release.verify_worker()
        return
    candidate = {"sha": release.sha, "image": release.image}
    progress = store.write(replace(state, generation=state.generation + 1,
                                   phase="preparing", candidate=candidate))
    try:
        store.close_ingress()
        stop_worker()
        release.initialize_dependencies()
        before = release.revision()
        if state.current is None:
            if before or not release.empty_database():
                raise RuntimeError("Initial DrCloudy PostgreSQL database is not empty")
        else:
            if before != state.current.get("revisions"):
                raise RuntimeError("DrCloudy schema and release-state disagree")
            release.backup()
        wanted = release.declared_revisions()
        if store.stopped.exists():
            raise RuntimeError("DrCloudy was stopped during release preparation")
        if before != wanted:
            container = release.prepare_migration()
            progress = store.write(replace(progress, phase="migrating",
                                           candidate=dict(candidate, migration=container)))
            release.run_migration(container)
        after = release.revision()
        if after != wanted:
            raise RuntimeError("DrCloudy schema did not reach the candidate Alembic heads")
        if store.stopped.exists():
            raise RuntimeError("DrCloudy was stopped during release")
        release.start_worker()
        store.write(replace(progress, phase="local_ready", candidate=None,
                            current=dict(candidate, revisions=after), previous=state.current))
    except BaseException:
        store.close_ingress()
        if progress.phase == "preparing":
            recover_pre_migration(store, progress)
        else:
            store.write(replace(progress, phase="blocked"))
            stop_release_processes()
        raise


def resume_empty_pilot(store: StateStore, state: ReleaseState, release: LocalRelease, *,
                       requests: tuple[Path, ...] | None = None) -> None:
    if (state.phase != "stopped" or state.current or state.previous or state.candidate or
            not store.stopped.is_dir()):
        raise RuntimeError("Only a stopped DrCloudy pilot without a release can be reset")
    if requests is None:
        requests = store.stop_requests()
    reject_untracked_release(store, state)
    release.verify_model()
    verify_current_worker(store, state)
    release.initialize_dependencies()
    if release.revision() or not release.empty_database():
        raise RuntimeError("A stopped DrCloudy pilot can only reset an empty PostgreSQL database")
    store.close_ingress()
    store.clear_stop(requests)
    store.write(replace(state, generation=state.generation + 1, phase="new"))


def restart_approved(store: StateStore, state: ReleaseState, *, rollback: bool, origin: str,
                     requests: tuple[Path, ...] | None = None) -> None:
    approval = state.previous if rollback else state.current
    if (not approval or state.candidate is not None or
            state.phase in {"migrating", "publishing", "preparing"}):
        raise RuntimeError("No compatible checked DrCloudy release can be started")
    if rollback and (store.stopped.exists() or state.phase not in {"local_ready", "public"}):
        raise RuntimeError("DrCloudy rollback requires a known running release")
    if not rollback and (not store.stopped.exists() or state.phase not in {"stopped", "blocked"}):
        raise RuntimeError("DrCloudy resume requires a stopped pilot")
    if requests is None:
        requests = store.stop_requests()
    release = LocalRelease(store.root, approval["sha"], origin)
    release.verify_model()
    verify_current_worker(store, state)
    progress = store.write(replace(state, generation=state.generation + 1, phase="preparing"))
    try:
        store.close_ingress()
        stop_worker()
        release.initialize_dependencies()
        if release.image != approval["image"] or release.revision() != approval["revisions"]:
            raise RuntimeError("DrCloudy rollback does not match the live PostgreSQL revisions")
        if not rollback:
            store.clear_stop(requests)
        if store.stopped.exists():
            raise RuntimeError("DrCloudy received a new stop request")
        release.start_worker()
        store.write(replace(progress, phase="local_ready", candidate=None,
                            current=approval, previous=state.current if rollback else state.previous))
    except BaseException:
        store.close_ingress()
        atomic_stop = store.start_stop()
        store.write(replace(atomic_stop, phase="blocked"))
        stop_worker()
        raise


def verify_public_endpoint(origin: str, host: str, ipv4: str) -> None:
    curl = ["curl", "--noproxy", "*", "--proto", "=https", "--max-time", "12",
            "--silent", "--show-error", "--resolve", f"{host}:443:{ipv4}"]
    readiness = json.loads(execute([*curl, "--fail", f"{origin}/readyz"]))
    if readiness.get("probe") != "readiness":
        raise RuntimeError("DrCloudy public readiness contract is missing")
    metadata = "/.well-known/oauth-protected-resource/mcp"
    issuer = json.loads(execute([*curl, "--fail", f"{origin}/.well-known/oauth-authorization-server"]))
    resource = json.loads(execute([*curl, "--fail", f"{origin}{metadata}"]))
    require_oauth_metadata(issuer, resource, origin)
    challenge = execute([*curl, "--dump-header", "-", "--output", "/dev/null", "--write-out", "\n%{http_code}",
                         "--header", "Authorization: Bearer drcloudy-preflight-invalid-token", f"{origin}/mcp"])
    challenges = [value for header in challenge.splitlines()
                  for name, _, value in [header.partition(":")]
                  if name.casefold() == "www-authenticate"]
    if not challenge.endswith("\n401") or len(challenges) != 1 or not has_bearer_metadata(
        challenges[0], origin + metadata
    ):
        raise RuntimeError("DrCloudy public bearer challenge is missing its own metadata")


def publish(store: StateStore, generation: int, origin: str, ipv4: str) -> None:
    host = host_for_origin(origin)
    Target(origin, ipv4, f"root@{ipv4}").verify(origin)
    approved = store.read()
    approved.check_generation(generation)
    if not approved.current:
        raise RuntimeError("DrCloudy release cannot be published without a current image")
    release = LocalRelease(store.root, approved.current["sha"], origin)
    release.verify_model()
    if release.image != approved.current["image"] or release.revision() != approved.current["revisions"]:
        raise RuntimeError("DrCloudy release image or PostgreSQL revisions changed before publication")
    release.verify_worker()
    if store.stopped.exists():
        raise RuntimeError("DrCloudy received a new stop request")
    pending = store.start_publish(generation)
    try:
        verify_public_endpoint(origin, host, ipv4)
        if store.stopped.exists():
            raise RuntimeError("DrCloudy received a new stop request")
        store.write(replace(pending, phase="public"))
    except BaseException:
        store.close_ingress()
        store.request_stop()
        store.write(replace(pending, phase="stopped"))
        stop_worker()
        raise


def read_release_or_fence(store: StateStore) -> ReleaseState:
    try:
        return store.read()
    except RuntimeError:
        store.request_stop()
        store.close_ingress()
        stop_release_processes()
        raise


def reconcile(store: StateStore) -> None:
    state = read_release_or_fence(store)
    if state.phase == "new":
        reject_untracked_release(store, state)
    if state.phase != "public" and store.ingress.exists():
        store.close_ingress()
    if state.phase == "preparing":
        recover_pre_migration(store, state)
    elif store.stopped.exists():
        store.close_ingress()
        stop_release_processes()
        if state.phase != "stopped":
            store.write(replace(state, generation=state.generation + 1, phase="stopped"))
    elif state.phase in {"migrating", "publishing"}:
        store.close_ingress()
        stop_release_processes()
        store.write(replace(state, phase="blocked", generation=state.generation + 1))
    elif state.phase == "blocked":
        store.close_ingress()
        stop_release_processes()
    elif state.phase == "public" and not store.ingress_matches(state.generation):
        store.close_ingress()
        store.write(replace(state, phase="local_ready", generation=state.generation + 1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("status", "deploy", "publish", "stop", "resume", "rollback", "reconcile"))
    parser.add_argument("--generation", type=int)
    parser.add_argument("--sha")
    parser.add_argument("--origin")
    parser.add_argument("--ipv4")
    args = parser.parse_args()
    store = StateStore(Path(RELEASE_ROOT))
    if args.operation == "status":
        state = store.read()
        print(json.dumps(asdict(state)))
        return
    requests = store.stop_requests() if args.operation == "resume" else ()
    if args.operation == "stop":
        store.request_stop()
    try:
        with store.locked():
            operate(args, store, requests)
    except ReleaseBusy:
        if args.operation == "stop":
            print("DrCloudy ingress closed; worker stop queued for reconciliation")
        elif args.operation != "reconcile":
            raise


def operate(args, store: StateStore, requests: tuple[Path, ...]) -> None:
    if args.operation == "reconcile":
        reconcile(store)
        return
    if args.operation == "stop":
        state = read_release_or_fence(store)
        if state.phase == "new":
            reject_untracked_release(store, state)
        pending = store.start_stop()
        if state.phase == "preparing":
            recover_pre_migration(store, pending)
        else:
            stop_release_processes()
            store.write(replace(pending, phase="stopped"))
        return
    state = read_release_or_fence(store)
    state.check_generation(args.generation)
    origin = args.origin or ""
    host_for_origin(origin)
    if args.operation == "deploy":
        deploy(store, state, LocalRelease(store.root, args.sha or "", origin))
    elif args.operation == "publish":
        publish(store, args.generation, origin, args.ipv4 or "")
    elif args.operation == "resume" and not state.current:
        resume_empty_pilot(store, state, LocalRelease(store.root, args.sha or "", origin), requests=requests)
    else:
        restart_approved(store, state, rollback=args.operation == "rollback", origin=origin, requests=requests)


if __name__ == "__main__":
    main()
