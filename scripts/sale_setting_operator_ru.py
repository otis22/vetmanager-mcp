"""Manual operation on the same already published three-slot RU release."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from scripts import drcloudy_cutover as controller
from scripts import stage385_deploy as deployment
from scripts.sale_setting_operation_lock import operation_lock, require_operation_owner
from scripts.sale_setting_operator import OperatorBlocked, PublishedEU, SOURCE, command
from scripts.sale_setting_operator_runtime import GUARD_FILES, IMAGE_PROBE, REVISION, files_digest, stopped_workers
from scripts.sale_setting_ru_history import fresh_history
from scripts.sale_setting_host_proof import no_legacy_launchers

RU_FILES = ("scripts/stage385_deploy.py", "scripts/stage385_release.py",
            "scripts/sale_setting_operation_lock.py", "scripts/quiesce_mcp_slot.py",
            "scripts/deploy_mcp_probe.py", "scripts/sale_setting_operator_ru.py",
            "scripts/sale_setting_ru_history.py", "scripts/sale_setting_operator.py",
            "scripts/sale_setting_operator_runtime.py", "scripts/sale_setting_host_proof.py")


def fingerprint(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class RURelease:
    """Resolve existing published configuration and independently bind its database."""

    def __init__(self, root: Path, origin: str, run):
        self.root, self.run = root, run
        self.state_path = root / "release-state/current.json"
        self.state_bytes = self.state_path.read_bytes()
        self.state = json.loads(self.state_bytes)
        self.directory = Path(self.state["release"])
        self.sha, self.image = self.directory.name, self.state["image"]
        if (not re.fullmatch(r"[0-9a-f]{40}", self.sha) or self.directory.is_symlink()
                or self.directory.parent != root / "releases" or not self.directory.is_dir()
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", self.image)):
            raise OperatorBlocked("recorded_ru_release_unconfirmed")
        settings = root / ".env"
        if settings.is_symlink() or settings.stat().st_uid != os.geteuid() or settings.stat().st_mode & 0o077:
            raise OperatorBlocked("private_ru_settings_required")
        self.settings = settings.read_bytes()
        ids = run([*controller.DOCKER, "ps", "-aq", "--no-trunc", "--filter",
                   "label=com.docker.compose.service=mcp", "--filter",
                   "label=com.docker.compose.project.working_dir=" + str(self.directory)]).splitlines()
        items = json.loads(run([*controller.DOCKER, "inspect", *ids])) if ids else []
        primaries = [item for item in items if (item.get("Config", {}).get("Labels") or {}).get(
            "com.docker.compose.oneoff") in {"False", "false"}]
        if len(primaries) != 1:
            raise OperatorBlocked("ru_primary_writer_identity_unconfirmed")
        self.project = primaries[0]["Config"]["Labels"]["com.docker.compose.project"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", self.project):
            raise OperatorBlocked("ru_project_identity_unconfirmed")
        self.environment = dict(PATH=os.defpath, MCP_IMAGE=self.image, GIT_SHA=self.sha,
            UID=str(os.getuid() or 1000), GID=str(os.getgid() or 1000), SITE_BASE_URL=origin,
            REDIS_URL="redis://redis:6379/0", RATE_LIMIT_REQUIRE_REDIS="1", STREAMABLE_HTTP_DRAIN_ENABLED="1")
        self.model = json.loads(self.compose("config", "--format", "json"))
        self.services = set(self.model["services"])
        for service in deployment.SLOTS:
            model = self.model["services"][service]
            if (model.get("image") != self.image or model.get("restart") != "unless-stopped"
                    or model.get("environment", {}).get("SITE_BASE_URL") != origin
                    or any(mount.get("type") == "bind" and mount.get("target", "").startswith("/app")
                           for mount in model.get("volumes", []))):
                raise OperatorBlocked("ru_writer_model_unconfirmed")
        if self.revision() != [REVISION]:
            raise OperatorBlocked("published_ru_schema_36_required")

    @contextmanager
    def env_file(self):
        with NamedTemporaryFile(prefix="sale-setting-ru-env-") as stream:
            stream.write(self.settings)
            stream.flush()
            yield stream.name

    def compose(self, *arguments, timeout=120):
        with self.env_file() as snapshot:
            return self.run([*controller.DOCKER, "compose", "--env-file", snapshot,
                "-p", self.project, "--profile", "production", "-f", str(self.directory / "docker-compose.yml"),
                *arguments], env=self.environment, timeout=timeout, cwd=self.directory)

    def database(self):
        identities = self.compose("ps", "-q", "postgres").splitlines()
        if len(identities) != 1:
            raise OperatorBlocked("ru_database_identity_unconfirmed")
        item, = json.loads(self.run([*controller.DOCKER, "inspect", identities[0]]))
        labels = item["Config"].get("Labels") or {}
        environment = dict(value.split("=", 1) for value in item["Config"]["Env"])
        pg_model = self.model["services"]["postgres"]
        expected = pg_model["environment"]
        db = urlsplit(self.model["services"]["mcp"]["environment"]["DATABASE_URL"])
        mounts = item.get("Mounts", [])
        wanted = pg_model["volumes"]
        network_name = self.project + "_default"
        network, = json.loads(self.run([*controller.DOCKER, "network", "inspect", network_name]))
        if (labels.get("com.docker.compose.project") != self.project
                or labels.get("com.docker.compose.service") != "postgres"
                or item["State"].get("Running") is not True
                or any(environment.get(key) != expected[key] for key in ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"))
                or db.scheme != "postgresql+asyncpg" or db.hostname != "postgres" or db.port != 5432
                or db.path != "/vetmanager" or unquote(db.username or "") != expected["POSTGRES_USER"]
                or unquote(db.password or "") != expected["POSTGRES_PASSWORD"]
                or len(mounts) != 1 or len(wanted) != 1 or mounts[0].get("RW") is not True
                or mounts[0].get("Type") != wanted[0]["type"] or mounts[0].get("Source") != wanted[0]["source"]
                or mounts[0].get("Destination") != wanted[0]["target"]
                or set(item["NetworkSettings"]["Networks"]) != {network_name}
                or item["NetworkSettings"]["Networks"][network_name]["NetworkID"] != network["Id"]):
            raise OperatorBlocked("ru_live_database_binding_changed")
        controller.verify_postgres_dns(network, item["Id"])
        return item["Id"]

    def query(self, sql):
        if not sql.startswith("SELECT "):
            raise OperatorBlocked("ru_metadata_query_must_be_read_only")
        return self.run([*controller.DOCKER, "exec", self.database(), "sh", "-c",
            'exec psql -v ON_ERROR_STOP=1 -At -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"', "sh", sql])

    def revision(self):
        return self.query("SELECT version_num FROM alembic_version ORDER BY version_num").splitlines()


class PublishedRU(PublishedEU):
    """Fence all three existing slots and resume only the same published image."""

    slots = tuple(deployment.SLOTS)

    def __init__(self, root: Path, origin: str, *, history, run=command, site=deployment.SITE):
        super().__init__(root, origin, run=run)
        self.history, self.site = history, site
        self.store = SimpleNamespace(locked=lambda: operation_lock(self.root))

    def _release(self, _state=None):
        release = RURelease(self.root, self.origin, self.run)
        self.project = release.project
        return release

    def _inventory(self, current):
        expected = files_digest(SOURCE, GUARD_FILES)
        if files_digest(current.directory, RU_FILES) != files_digest(SOURCE, RU_FILES):
            raise OperatorBlocked("published_ru_host_launcher_identity_changed")
        tags = {}
        for line in self.run([*controller.DOCKER, "image", "ls", "--no-trunc", "--format", "{{json .}}"] ).splitlines():
            item = json.loads(line)
            if item.get("Repository") == "vetmanager-mcp" and re.fullmatch(r"[0-9a-f]{40}", item.get("Tag", "")):
                tags[item["Tag"]] = item["ID"]
        tags[current.sha] = current.image
        inventory = {}
        for directory in sorted((self.root / "releases").iterdir()):
            if not re.fullmatch(r"[0-9a-f]{40}", directory.name):
                continue
            if directory.is_symlink() or not directory.is_dir():
                raise OperatorBlocked("ru_staged_directory_identity_unknown")
            if directory.name not in tags:
                inventory[directory.name] = {"image": None}
                continue
            image = tags[directory.name]
            probe = json.loads(self.run([*controller.DOCKER, "run", "--rm", "--network", "none", "--read-only",
                "--cap-drop=ALL", "--security-opt=no-new-privileges", "--env", "PYTHONDONTWRITEBYTECODE=1",
                "--entrypoint", "python", image, "-c", IMAGE_PROBE, json.dumps(GUARD_FILES)]))
            if not isinstance(probe.get("revisions"), list) or not probe["revisions"]:
                raise OperatorBlocked("ru_staged_schema_inventory_unknown")
            if REVISION in probe["revisions"] and (
                probe.get("guard_digest") != expected
                or files_digest(directory, RU_FILES) != files_digest(SOURCE, RU_FILES)
            ):
                raise OperatorBlocked("compatible_ru_writer_or_launcher_not_guarded")
            inventory[directory.name] = {"image": image, **probe}
        if inventory[current.sha].get("guard_digest") != expected:
            raise OperatorBlocked("published_ru_guard_unconfirmed")
        return inventory

    def _compose_client(self, release, arguments, *, timeout=120):
        return release.compose(*arguments, timeout=timeout)

    def _bound(self, record):
        require_operation_owner(self.root, record["id"])
        release = self._release()
        if (fingerprint(release.state_bytes) != record["state_digest"]
                or fingerprint(release.settings) != record["settings_digest"]
                or release.image != record["image"] or release.project != record["project"]):
            raise OperatorBlocked("published_ru_binding_changed")
        return release

    def _proof(self, record):
        release = self._bound(record)
        if fingerprint(self.site.read_bytes()) != record["maintenance_digest"]:
            raise OperatorBlocked("ru_maintenance_not_confirmed")
        stopped_workers(self._workers(release), record["worker_ids"], self.project, services=self.slots)
        if self._inventory(release) != record["inventory"]:
            raise OperatorBlocked("ru_available_release_inventory_changed")
        audit = fresh_history(self.history, self.root, release.sha)
        if audit["staged"] != record["history"]["staged"]:
            raise OperatorBlocked("legacy_ru_admission_changed")
        no_legacy_launchers(self.root)
        return release

    def _resume_proof(self, record):
        release = self._bound(record)
        if fingerprint(self.site.read_bytes()) != record["maintenance_digest"]:
            raise OperatorBlocked("ru_maintenance_not_confirmed")
        stopped_workers(self._workers(release), record["worker_ids"], self.project, services=self.slots)
        for sha, expected in record["history"]["staged"].items():
            directory = self.root / "releases" / sha
            if (directory.is_symlink() or not directory.is_dir()
                    or directory.stat().st_dev != expected["device"] or directory.stat().st_ino != expected["inode"]):
                raise OperatorBlocked("legacy_ru_target_directory_changed")
        if files_digest(release.directory, RU_FILES) != files_digest(SOURCE, RU_FILES):
            raise OperatorBlocked("ru_resume_source_changed")
        probe = json.loads(self.run([*controller.DOCKER, "run", "--rm", "--network", "none", "--read-only",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--env", "PYTHONDONTWRITEBYTECODE=1",
            "--entrypoint", "python", release.image, "-c", IMAGE_PROBE, json.dumps(GUARD_FILES)]))
        if probe.get("guard_digest") != files_digest(SOURCE, GUARD_FILES) or REVISION not in probe.get("revisions", []):
            raise OperatorBlocked("ru_resume_image_guard_unconfirmed")
        no_legacy_launchers(self.root)
        return release

    def _stop(self, release, identities, record=None):
        workers = self._workers(release)
        if {item["Id"] for item in workers} != set(identities):
            raise OperatorBlocked("ru_writer_identities_changed")
        for item in workers:
            self.run([*controller.DOCKER, "update", "--restart=no", item["Id"]])
            if any(item["State"].get(name) is not False for name in ("Restarting", "Paused", "Dead")):
                raise OperatorBlocked("ru_writer_termination_state_ambiguous")
        def confirm_drain(item):
            identity = item["Id"]
            if record is None:
                return
            if identity not in record["fenced_ids"] or item["State"].get("ExitCode") != 0:
                raise OperatorBlocked("ru_previous_live_drain_unconfirmed")
            logs = self.run([*controller.DOCKER, "logs", "--since", record["capture_since"], identity],
                            combine_output=True)
            if not deployment._drain_finished(logs) or "write_drain_timeout" in logs or "Cancel " in logs:
                raise OperatorBlocked("ru_previous_live_drain_unconfirmed")
            if identity not in record["drained_ids"]:
                record["drained_ids"].append(identity)
                self._save(record)
        for item in workers:
            if (record is not None and item["Id"] in record["capture_running_ids"]
                    and item["State"].get("Running") is False):
                confirm_drain(item)
        running = [item for item in workers if item["State"].get("Running") is True]
        for item in running:
            self.run([*controller.DOCKER, "kill", "--signal=USR1", item["Id"]])
        for item in running:
            service = item["Config"]["Labels"]["com.docker.compose.service"]
            deployment._wait_write_fence(deployment.SLOTS[service], seconds=60)
            if record is not None and item["Id"] not in record["fenced_ids"]:
                record["fenced_ids"].append(item["Id"])
                self._save(record)
        for item in running:
            since = record["capture_since"] if record is not None else datetime.now(timezone.utc).isoformat()
            self.run([*controller.DOCKER, "kill", "--signal=TERM", item["Id"]])
            if self.run([*controller.DOCKER, "wait", item["Id"]], timeout=50) != "0":
                raise OperatorBlocked("ru_live_writer_did_not_finish_gracefully")
            logs = self.run([*controller.DOCKER, "logs", "--since", since, item["Id"]], combine_output=True)
            if not deployment._drain_finished(logs) or "write_drain_timeout" in logs or "Cancel " in logs:
                raise OperatorBlocked("ru_live_writer_drain_not_confirmed")
            if record is not None:
                record["drained_ids"].append(item["Id"])
                self._save(record)
        stopped_workers(self._workers(release), identities, self.project, services=self.slots)

    def prepare(self):
        with self.store.locked():
            require_operation_owner(self.root)
            release = self._release()
            base = (self.root / "release-state/base-nginx.conf").read_text()
            privacy = release.state.get("registration_privacy", False)
            if type(privacy) is not bool:
                raise OperatorBlocked("ru_published_privacy_state_unknown")
            guest_gate = deployment.guest_gate_for_state(self.root, release.state)
            active = deployment.render_nginx_site(base, "active", registration_privacy=privacy,
                                                  guest_gate=guest_gate)
            maintenance = deployment.render_nginx_site(base, "maintenance", guest_gate=guest_gate)
            if self.site.read_text() != active:
                raise OperatorBlocked("ru_published_ingress_not_confirmed")
            workers = self._workers(release)
            if any(item["HostConfig"].get("RestartPolicy", {}).get("Name") != "unless-stopped" for item in workers):
                raise OperatorBlocked("ru_published_restart_policy_changed")
            record = {"id": str(uuid4()), "root": str(self.root), "phase": "preparing", "project": self.project,
                "image": release.image, "state_digest": fingerprint(release.state_bytes),
                "settings_digest": fingerprint(release.settings), "active_site": active, "maintenance_site": maintenance,
                "maintenance_digest": fingerprint(maintenance.encode()), "worker_ids": [item["Id"] for item in workers],
                "history": fresh_history(self.history, self.root, release.sha), "inventory": self._inventory(release),
                "capture_running_ids": [item["Id"] for item in workers if item["State"].get("Running") is True],
                "capture_since": datetime.now(timezone.utc).isoformat(), "fenced_ids": [], "drained_ids": []}
            self._save(record)
            no_legacy_launchers(self.root)
            deployment._write_site(maintenance, self.site)
            self._stop(release, record["worker_ids"], record)
            record["phase"] = "prepared"
            self._save(record)
            return {"status": "prepared", "record": record["id"], "next": "show_or_inspect_exact_attempt"}

    def finish_prepare(self, identity):
        with self.store.locked():
            record = self._load(identity)
            if record.get("phase") != "preparing":
                raise OperatorBlocked("ru_prepare_is_not_pending")
            release = self._bound(record)
            if self.site.read_text() not in {record["active_site"], record["maintenance_site"]}:
                raise OperatorBlocked("ru_ingress_changed_during_prepare")
            no_legacy_launchers(self.root)
            deployment._write_site(record["maintenance_site"], self.site)
            self._stop(release, record["worker_ids"], record)
            self._resume_proof(record)
            record["phase"] = "prepared"
            self._save(record)
            return {"status": "prepared", "record": record["id"]}

    def reconcile_sql(self, identity):
        with self.store.locked():
            record = self._load(identity)
            if record.get("phase") not in {"sql_started", "sql_unknown"}:
                raise OperatorBlocked("record_has_no_unknown_sql")
            release = self._bound(record)
            self._remove_client(record["sql_client"], release.image, record["id"])
            return self._settle_sql(self._proof(record), record)

    def resume(self, identity):
        with self.store.locked():
            record = self._load(identity)
            if record.get("phase") not in {"prepared", "completed", "retained", "resuming", "resume_failed"}:
                raise OperatorBlocked("ru_sql_or_prepare_outcome_not_settled")
            release = self._bound(record)
            if record["phase"] in {"resuming", "resume_failed"}:
                if self.site.read_text() not in {record["active_site"], record["maintenance_site"]}:
                    raise OperatorBlocked("ru_ingress_changed_during_resume")
                deployment._write_site(record["maintenance_site"], self.site)
                self._stop(release, record["worker_ids"])
            self._resume_proof(record)
            record["phase"] = "resuming"
            self._save(record)
            try:
                for identity in record["worker_ids"]:
                    self.run([*controller.DOCKER, "start", identity])
                for port in deployment.SLOTS.values():
                    deployment._ready(port)
                    deployment._stateless_protocol_ready(port)
                workers = self._workers(release)
                if ({item["Id"] for item in workers} != set(record["worker_ids"])
                        or any(item["State"].get("Running") is not True or item["State"].get("Restarting") is not False
                               or item["State"].get("Paused") is not False or item["State"].get("Dead") is not False
                               for item in workers)):
                    raise OperatorBlocked("ru_resumed_worker_identity_unconfirmed")
                for identity in record["worker_ids"]:
                    self.run([*controller.DOCKER, "update", "--restart=unless-stopped", identity])
                deployment._write_site(record["active_site"], self.site)
                host = re.search(r"server_name\s+([a-z0-9.-]+)\s*;", record["active_site"])
                if not host:
                    raise OperatorBlocked("ru_public_host_unconfirmed")
                deployment._nginx_local_smoke(host.group(1))
                token = release.model["services"]["mcp"]["environment"]["METRICS_AUTH_TOKEN"]
                self.run(["bash", "scripts/post_deploy_smoke_checks.sh", "http://127.0.0.1:8000"],
                    cwd=release.directory, env=dict(release.environment, METRICS_AUTH_TOKEN=token), timeout=180)
            except BaseException:
                deployment._write_site(record["maintenance_site"], self.site)
                self._stop(release, record["worker_ids"])
                record["phase"] = "resume_failed"
                self._save(record)
                raise
            record["phase"] = "resumed"
            self._save(record)
            return {"status": "resumed", "record": record["id"], "published_image_unchanged": True}
