"""Manual completion for a proven stopped, previously published EU release."""

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import signal
import subprocess
from types import SimpleNamespace
from uuid import UUID, uuid4
from urllib.parse import urlsplit

from sale_setting_receipts import completion_sql
from scripts.sale_setting_host_proof import no_legacy_launchers
from scripts.sale_setting_ru_history import DeploymentHistory
from scripts import drcloudy_cutover as controller
from scripts.drcloudy_state import StateStore, atomic_write
from scripts.sale_setting_operator_runtime import (
    CONTROLLER_FILES, GUARD_FILES, IMAGE_PROBE, REVISION, SQL_CLIENT,
    files_digest, stopped_state, stopped_workers,
)

SOURCE = Path(__file__).resolve().parents[1]


class OperatorBlocked(ValueError):
    """Keep maintenance and the existing reservation when evidence is incomplete."""


def command(argv, *, env=None, timeout=120, cwd=None, combine_output=False):
    """Wait for a complete owned CLI process group, including Docker plugins."""
    process = subprocess.Popen(argv, env=env, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, start_new_session=True)
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except BaseException:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.communicate()
        raise
    if process.returncode:
        raise OperatorBlocked("host_command_unconfirmed")
    return (stdout + stderr if combine_output else stdout).strip()


def _normalized_model(model: dict, directory: Path) -> str:
    def clean(value, key=""):
        if isinstance(value, dict):
            return {k: clean(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [clean(v, key) for v in value]
        if key == "image" and isinstance(value, str) and value.startswith("sha256:"):
            return "__pinned_mcp_image__"
        if isinstance(value, str):
            return value.replace(str(directory), "__release_directory__")
        return value
    return json.dumps(clean(model), sort_keys=True)


class PublishedEU:
    """Use unchanged controller primitives under their existing operation lock."""

    project = "drcloudy"
    slots = ("mcp",)

    def __init__(self, root: Path, origin: str, *, run=command):
        if root.is_symlink():
            raise OperatorBlocked("release_root_is_not_canonical")
        self.root = root.resolve()
        self.origin = origin
        self.run = run
        self.store = StateStore(self.root)
        self.records = self.root / "sale-setting-operations"

    def _controller(self) -> str:
        pin = (self.root / "controller").resolve(strict=True)
        if not pin.is_relative_to(self.root / "releases"):
            raise OperatorBlocked("controller_binding_unconfirmed")
        fingerprint = files_digest(pin, CONTROLLER_FILES)
        if fingerprint != files_digest(SOURCE, CONTROLLER_FILES):
            raise OperatorBlocked("existing_controller_compatibility_unconfirmed")
        return fingerprint

    def _release(self, state):
        approval = state.current
        if (state.candidate is not None or not isinstance(approval, dict)
                or approval.get("revisions") != [REVISION]):
            raise OperatorBlocked("published_revision_36_required_no_candidate")
        release = controller.LocalRelease(self.root, approval["sha"], self.origin)
        release.verify_model()
        if release.image != approval["image"] or release.revision() != approval["revisions"]:
            raise OperatorBlocked("image_or_database_revision_changed")
        release.verify_database()
        return release

    def _workers(self, release) -> list[dict]:
        all_ids = self.run([*controller.DOCKER, "ps", "-aq", "--no-trunc"]).splitlines()
        if not all_ids:
            raise OperatorBlocked("writer_inventory_missing")
        all_items = json.loads(self.run([*controller.DOCKER, "inspect", *all_ids]))
        if (len(all_items) != len(all_ids) or {item.get("Id") for item in all_items} != set(all_ids)
                or any(not re.fullmatch(r"[0-9a-f]{64}", identity) for identity in all_ids)):
            raise OperatorBlocked("complete_host_container_inventory_unconfirmed")
        items = [item for item in all_items if item.get("Config", {}).get("Labels", {}).get(
            "com.docker.compose.project") == self.project]
        project_ids = [item["Id"] for item in items]
        workers = []
        for item in items:
            labels = item.get("Config", {}).get("Labels", {})
            service = labels.get("com.docker.compose.service")
            if service not in getattr(release, "services", controller.SERVICES):
                raise OperatorBlocked("unknown_project_writer_or_service")
            if service == "migrate" and item.get("State", {}).get("Running") is not False:
                raise OperatorBlocked("migration_is_not_finished")
            if service in self.slots:
                if (item.get("Image") != release.image
                        or labels.get("com.docker.compose.project.working_dir") != str(release.directory)):
                    raise OperatorBlocked("writer_image_or_release_binding_changed")
                workers.append(item)
        service_names = [item["Config"]["Labels"]["com.docker.compose.service"] for item in workers]
        if len(workers) != len(self.slots) or set(service_names) != set(self.slots):
            raise OperatorBlocked("complete_writer_set_not_proven")
        network = json.loads(self.run([*controller.DOCKER, "network", "inspect", self.project + "_default"]))
        if len(network) != 1 or set((network[0].get("Containers") or {})) - set(project_ids):
            raise OperatorBlocked("untracked_database_network_writer")
        network_name = self.project + "_default"
        for item in workers:
            attached = item.get("NetworkSettings", {}).get("Networks", {})
            if (item.get("HostConfig", {}).get("NetworkMode") != network_name
                    or set(attached) != {network_name}
                    or item["State"].get("Running") is True
                    and attached[network_name].get("NetworkID") != network[0].get("Id")):
                raise OperatorBlocked("writer_network_binding_changed")
        model = json.loads(release.compose("config", "--format", "json"))
        expected = model["services"]["mcp"]["environment"]
        for item in workers:
            actual = dict(value.split("=", 1) for value in item["Config"].get("Env", []))
            service = item["Config"]["Labels"]["com.docker.compose.service"]
            service_expected = model["services"][service]["environment"]
            for key in ("DATABASE_URL", "STORAGE_ENCRYPTION_KEY", "WEB_SESSION_SECRET"):
                if not expected.get(key) or actual.get(key) != expected[key] or service_expected.get(key) != expected[key]:
                    raise OperatorBlocked("writer_storage_configuration_changed")
        volumes = [m for m in workers[0].get("Mounts", []) if m.get("Destination") == "/app/data"]
        wanted = model["volumes"]["mcp-data"]["name"]
        if len(volumes) != 1 or volumes[0].get("Name") != wanted:
            raise OperatorBlocked("writer_data_volume_changed")
        if any(len([m for m in item.get("Mounts", []) if m.get("Destination") == "/app/data"
                    and m.get("Name") == wanted and m.get("Type") == "volume" and m.get("RW") is True]) != 1
               for item in workers):
            raise OperatorBlocked("writers_do_not_share_the_approved_data_volume")
        for item in all_items:
            if item["Id"] in project_ids:
                continue
            mounts = item.get("Mounts", [])
            mode = item.get("HostConfig", {}).get("NetworkMode", "")
            environment = dict(value.split("=", 1) for value in item.get("Config", {}).get("Env", []))
            database = environment.get("DATABASE_URL", "")
            same_database = database and urlsplit(database).path == urlsplit(expected["DATABASE_URL"]).path
            same_volume = any(mount.get("Name") == wanted or (
                volumes[0].get("Source") and mount.get("Source") == volumes[0]["Source"]
            ) for mount in mounts)
            if same_volume or same_database or mode == "host" or mode.startswith("container:"):
                raise OperatorBlocked("foreign_or_ambiguous_host_writer")
        return workers

    def _inventory(self, current) -> dict:
        expected_controller = files_digest(SOURCE, CONTROLLER_FILES)
        expected_guard = files_digest(SOURCE, GUARD_FILES)
        current_model = _normalized_model(json.loads(current.compose("config", "--format", "json")),
                                          current.directory)
        inventory = {}
        for directory in sorted((self.root / "releases").iterdir()):
            if not re.fullmatch(r"[0-9a-f]{40}", directory.name):
                continue
            if (directory.is_symlink() or not directory.is_dir()
                    or files_digest(directory, CONTROLLER_FILES) != expected_controller):
                raise OperatorBlocked("staged_host_launcher_coverage_unknown")
            if not (directory / ".drcloudy-image-id").is_file():
                inventory[directory.name] = {"startable": False, "reason": "required_image_marker_absent"}
                continue
            staged = controller.LocalRelease(self.root, directory.name, self.origin)
            staged.verify_model()
            model = json.loads(staged.compose("config", "--format", "json"))
            if _normalized_model(model, directory) != current_model:
                raise OperatorBlocked("staged_resolved_model_not_verified")
            probe = json.loads(self.run([
                *controller.DOCKER, "run", "--rm", "--network", "none", "--read-only", "--no-healthcheck",
                "--cap-drop=ALL", "--security-opt=no-new-privileges",
                "--env", "PYTHONDONTWRITEBYTECODE=1", "--entrypoint", "python", staged.image,
                "-c", IMAGE_PROBE, json.dumps(GUARD_FILES),
            ]))
            if (not isinstance(probe.get("revisions"), list) or not probe["revisions"]
                    or REVISION in probe["revisions"] and probe.get("guard_digest") != expected_guard):
                raise OperatorBlocked("compatible_staged_worker_protection_unconfirmed")
            inventory[directory.name] = {"image": staged.image, **probe}
        if current.sha not in inventory or inventory[current.sha].get("guard_digest") != expected_guard:
            raise OperatorBlocked("published_guard_identity_unconfirmed")
        return inventory

    def _save(self, record):
        self.records.mkdir(mode=0o700, exist_ok=True)
        if self.records.is_symlink() or self.records.stat().st_mode & 0o077:
            raise OperatorBlocked("private_operator_record_directory_required")
        atomic_write(self.records / (record["id"] + ".json"), json.dumps(record, sort_keys=True) + "\n")

    def _load(self, identity: str) -> dict:
        if str(UUID(identity)) != identity:
            raise OperatorBlocked("invalid_operator_record_identity")
        path = self.records / (identity + ".json")
        if path.is_symlink() or path.stat().st_uid != os.geteuid() or path.stat().st_mode & 0o077:
            raise OperatorBlocked("private_operator_record_required")
        record = json.loads(path.read_text())
        if record.get("id") != identity or record.get("root") != str(self.root):
            raise OperatorBlocked("operator_record_binding_changed")
        return record

    def prepare(self) -> dict:
        """Manually stop one published contour using the unchanged pinned stop body."""
        with self.store.locked():
            controller_digest = self._controller()
            state = self.store.read()
            if (state.phase != "public" or self.store.stop_requests()
                    or not self.store.ingress_matches(state.generation)):
                raise OperatorBlocked("published_state_and_ingress_required")
            release = self._release(state)
            workers = self._workers(release)
            record = {"id": str(uuid4()), "root": str(self.root), "phase": "preparing",
                      "before": asdict(state), "worker_ids": [item["Id"] for item in workers],
                      "controller_digest": controller_digest, "inventory": self._inventory(release)}
            self._save(record)
            controller.operate(SimpleNamespace(operation="stop"), self.store, ())
            requests = sorted(item.name for item in self.store.stop_requests())
            stopped_state(record["before"], asdict(self.store.read()), requests)
            if self.store.ingress.exists():
                raise OperatorBlocked("ingress_not_closed")
            for identity in record["worker_ids"]:
                self.run([*controller.DOCKER, "update", "--restart=no", identity])
            stopped_workers(self._workers(release), record["worker_ids"], self.project, services=self.slots)
            record.update(phase="prepared", stop_request=requests[0])
            self._save(record)
            return {"status": "prepared", "record": record["id"], "next": "show_or_inspect_exact_attempt"}

    def _proof(self, record):
        state = self.store.read()
        requests = sorted(item.name for item in self.store.stop_requests())
        stopped_state(record["before"], asdict(state), requests, record.get("stop_request"))
        if self.store.ingress.exists() or self._controller() != record["controller_digest"]:
            raise OperatorBlocked("ingress_or_controller_changed")
        release = self._release(state)
        stopped_workers(self._workers(release), record["worker_ids"], self.project, services=self.slots)
        if self._inventory(release) != record["inventory"]:
            raise OperatorBlocked("available_release_inventory_changed")
        return release

    def _compose_client(self, release, arguments, *, timeout=120):
        with release.env_file() as snapshot:
            argv = [*controller.DOCKER, "compose", "-p", "drcloudy", "--env-file", snapshot,
                    "--profile", "drcloudy", "-f", str(release.directory / "docker-compose.yml"),
                    "-f", str(release.directory / "docker-compose.drcloudy.yml"), *arguments]
            return self.run(argv, env=release.environment, timeout=timeout)

    def _remove_client(self, name, image, operation_id=None):
        ids = self.run([*controller.DOCKER, "ps", "-aq", "--no-trunc", "--filter", f"name=^/{name}$"]).splitlines()
        if not ids:
            return
        if len(ids) != 1:
            raise OperatorBlocked("temporary_client_identity_unknown")
        item = json.loads(self.run([*controller.DOCKER, "inspect", ids[0]]))[0]
        labels = item.get("Config", {}).get("Labels", {})
        if (item.get("Image") != image or item.get("Name") != "/" + name
                or labels.get("com.docker.compose.project") != self.project
                or labels.get("com.docker.compose.service") != "mcp"
                or labels.get("com.docker.compose.oneoff") not in {"True", "true"}):
            raise OperatorBlocked("temporary_client_ownership_unconfirmed")
        identities = [value for value in item.get("Config", {}).get("Env", [])
                      if value.startswith("SALE_SETTING_OPERATION_ID=")]
        if operation_id is not None and identities != ["SALE_SETTING_OPERATION_ID=" + operation_id]:
            raise OperatorBlocked("temporary_client_operation_identity_changed")
        self.run([*controller.DOCKER, "rm", "-f", ids[0]])

    def _read(self, release, operation, selectors, refresh):
        name = "sale-setting-reader-" + uuid4().hex
        args = ["run", "-T", "--rm", "--no-deps", "--name", name, "mcp", "python", "-m",
                "scripts.sale_setting_recovery_reader", operation]
        for key, value in selectors.items():
            args.extend(["--" + key.replace("_", "-"), str(value)])
        if refresh:
            args.append("--refresh-cache")
        try:
            return json.loads(self._compose_client(release, args))
        finally:
            self._remove_client(name, release.image)

    def _settle_sql(self, release, record):
        self._remove_client(record["sql_client"], release.image, record["id"])
        active = release.query("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                               "AND application_name='mcp-sale-" + record["id"] + "'")
        if active != "0":
            raise OperatorBlocked("original_sql_transaction_not_ended_keep_maintenance")
        row = release.query("SELECT attempt_id FROM sale_setting_attempts WHERE resource_digest='" +
                            record["resource_digest"] + "'")
        record["phase"] = "completed" if not row else "retained"
        self._save(record)
        return {"status": record["phase"], "record": record["id"], "sql_acknowledged": False,
                "attempt_absent": not row,
                "replacement_present": bool(row and record.get("attempt_id") and row != record["attempt_id"]),
                "next": "keep_existing_attempt_or_use_existing_resume_after_observation"}

    def inspect(self, identity: str, selectors: dict, *, apply: bool = False) -> dict:
        """Verify twice under the shared lock and conditionally finish exactly one attempt."""
        with self.store.locked():
            record = self._load(identity)
            if record.get("phase") != "prepared":
                raise OperatorBlocked("operator_record_requires_reconciliation")
            release = self._proof(record)
            operation = "verify" if "attempt_id" in selectors else "show"
            if apply and operation != "verify":
                raise OperatorBlocked("apply_requires_exact_attempt")
            verdict = self._read(release, operation, selectors, apply)
            if not apply:
                return verdict
            for field in ("sale_param_id", "good_id", "clinic_id"):
                if verdict.get(field) != selectors.get(field):
                    raise OperatorBlocked("reader_returned_another_identity")
            if verdict.get("attempt", {}).get("attempt_id") != selectors.get("attempt_id"):
                raise OperatorBlocked("reader_returned_another_attempt")
            query = completion_sql(verdict)
            self._proof(record)
            name = "sale-setting-sql-" + uuid4().hex
            record.update(phase="sql_started", sql_client=name,
                          resource_digest=verdict["attempt"]["resource_digest"],
                          attempt_id=verdict["attempt"]["attempt_id"])
            self._save(record)
            args = ["run", "-T", "--rm", "--no-deps", "--name", name, "--env",
                    "SALE_SETTING_OPERATION_ID=" + record["id"], "mcp", "python", "-c", SQL_CLIENT, query]
            try:
                result = json.loads(self._compose_client(release, args, timeout=45))
                self._remove_client(name, release.image, record["id"])
                if result.get("sql_acknowledged") is not True:
                    raise OperatorBlocked("sql_receipt_unconfirmed")
                if result.get("attempt_ids") != [record["attempt_id"]]:
                    record["phase"] = "retained"
                    self._save(record)
                    raise OperatorBlocked("attempt_changed_before_compare_and_delete")
            except BaseException:
                if record["phase"] == "retained":
                    raise
                record["phase"] = "sql_unknown"
                self._save(record)
                return self._settle_sql(release, record)
            record["phase"] = "completed"
            self._save(record)
            return {"status": "completed", "record": record["id"], "attempt_id": record["attempt_id"],
                    "sql_acknowledged": True, "next": "use_existing_resume_and_publish"}

    def reconcile_sql(self, identity: str) -> dict:
        """Observe an ended original transaction; never issue a second DELETE."""
        with self.store.locked():
            record = self._load(identity)
            if record.get("phase") not in {"sql_started", "sql_unknown"}:
                raise OperatorBlocked("record_has_no_unknown_sql")
            state = self.store.read()
            if (state.current != record["before"]["current"] or state.candidate is not None
                    or self._controller() != record["controller_digest"]):
                raise OperatorBlocked("original_published_release_binding_changed")
            release = self._release(state)
            self._remove_client(record["sql_client"], release.image, record["id"])
            if self._inventory(release) != record["inventory"]:
                raise OperatorBlocked("available_release_inventory_changed")
            return self._settle_sql(release, record)


def main(argv=None) -> int:
    """Run an explicit local operator action, never a public MCP tool."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "show", "inspect", "apply", "reconcile-sql", "finish-prepare", "resume", "check-host"))
    parser.add_argument("--contour", choices=("eu", "ru"), required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--record")
    parser.add_argument("--connection-id", type=int)
    parser.add_argument("--sale-param-id", type=int)
    parser.add_argument("--good-id", type=int)
    parser.add_argument("--clinic-id", type=int)
    parser.add_argument("--attempt-id")
    args = parser.parse_args(argv)
    if args.contour == "eu" and args.operation in {"finish-prepare", "resume", "check-host"}:
        parser.error("EU uses its unchanged existing controller stop/resume flow")
    if args.operation not in {"prepare", "check-host"} and not args.record:
        parser.error("The exact operator record is required")
    try:
        if args.operation == "check-host":
            no_legacy_launchers(args.root.resolve())
            print(json.dumps({"status": "host_verified", "service_operations": 0}))
            return 0
        if args.contour == "ru":
            from scripts.sale_setting_operator_ru import PublishedRU

            history = None if args.operation in {"resume", "finish-prepare"} else DeploymentHistory(os.environ.get("GITHUB_TOKEN", ""))
            operator = PublishedRU(args.root, args.origin, history=history)
        else:
            operator = PublishedEU(args.root, args.origin)
        if args.operation == "prepare":
            result = operator.prepare()
        elif args.operation == "reconcile-sql":
            result = operator.reconcile_sql(args.record)
        elif args.operation == "finish-prepare":
            result = operator.finish_prepare(args.record)
        elif args.operation == "resume":
            result = operator.resume(args.record)
        else:
            selectors = {key: getattr(args, key) for key in
                         ("connection_id", "sale_param_id", "good_id", "clinic_id", "attempt_id")
                         if getattr(args, key) is not None}
            if not all(selectors.get(key) for key in ("connection_id", "sale_param_id")):
                parser.error("Connection and sale IDs are required")
            if args.operation != "show" and not all(selectors.get(key) for key in
                                                     ("good_id", "clinic_id", "attempt_id")):
                parser.error("Exact good, clinic and attempt IDs are required")
            result = operator.inspect(args.record, selectors, apply=args.operation == "apply")
    except Exception:
        print(json.dumps({"status": "blocked", "reason": "operator_evidence_or_outcome_unconfirmed"}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0 if result.get("status") in {"prepared", "pending", "verified", "completed", "resumed"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
