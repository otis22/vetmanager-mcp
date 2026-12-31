#!/usr/bin/env python3
"""Run repository test contours in a fresh, disposable Docker Compose project."""

import argparse
import base64
from contextlib import ExitStack
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import uuid
import hashlib
import hmac
import fcntl
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.real_group_gate import (MANIFEST, digest_files, manifest_hash, runtime_files,
                                     test_files, validate_aggregate, validate_manifest, load_latest_attempts,
                                     latest_attempt_directories, validate_shard, configured_manifest)
from scripts.isolated_run_state import real_lease, write_record

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.test_recovery_supervisor import (
    owned_container, supervise, validate_focus_result, validate_recovery_result,
    validate_real_junit_results,
)

ROOT = Path(__file__).resolve().parents[1]

POSTGRES_COMMAND = r"""
pg_step() {
    step=$1
    shift
    "$@" || {
        code=$?
        (printf '%s %s\n' "$step" "$code" > /evidence/postgres-failure) 2>/dev/null || :
        return "$code"
    }
}
pg_step fingerprint python scripts/offline_gate_manifest.py postgres --write-fingerprint /evidence/postgres.start &&
pg_step pytest python -W error -m pytest -q -m postgres --junitxml=/evidence/postgres.xml &&
pg_step results python scripts/check_stage424_postgres_results.py /evidence/postgres.xml &&
pg_step gate python scripts/offline_gate_manifest.py postgres --junit /evidence/postgres.xml \
    --output /evidence/postgres-gate.json --starting-fingerprint-file /evidence/postgres.start
"""


def _config_only_environment():
    env = dict(os.environ, TEST_POSTGRES_PASSWORD="config-only-synthetic",
               TEST_STORAGE_ENCRYPTION_KEY="config-only-synthetic",
               TEST_WEB_SESSION_SECRET="config-only-synthetic")
    return env


def resolved_group_environment(paths):
    """Resolve Compose precedence without printing or persisting credentials."""
    paths = paths or ([str(ROOT / ".env")] if (ROOT / ".env").exists() else [])
    command = ["docker", "compose", "--profile", "test",
               *(item for path in paths for item in ("--env-file", str(Path(path).resolve()))),
               "-f", str(ROOT / "docker-compose.test.yml"), "config", "--format", "json"]
    result = subprocess.run(command, cwd=ROOT, env=_config_only_environment(), capture_output=True, text=True)
    if result.returncode:
        raise ValueError("cannot resolve test auth configuration")
    try:
        return json.loads(result.stdout)["services"]["test"]["environment"]
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("invalid test auth configuration") from exc


def required_auth_flags(suite, group):
    if group or suite == "recovery":
        return ["--require-api"]
    return ["--require-all"] if suite in ("real", "all") else []


def contour_hmac(key, paths):
    configured = {name: value for name, value in os.environ.items()
                  if name.startswith(("TEST_", "STAGE385_", "STAGE400_", "STAGE408_", "RUN_REAL_"))}
    material = b"".join(Path(path).read_bytes() for path in paths) + json.dumps(configured, sort_keys=True).encode()
    return hmac.new(key, material, hashlib.sha256).hexdigest()


def resolve_test_image_id(compose, env=None):
    """Inspect the image Compose actually configured for its test service."""
    configuration = json.loads(subprocess.check_output(
        [*compose, "config", "--format", "json"], text=True, env=env))
    image = configuration["services"]["test"]["image"]
    if not isinstance(image, str) or not image:
        raise ValueError("test image is not configured")
    image_id = subprocess.check_output(
        ["docker", "image", "inspect", image, "--format", "{{.Id}}"], text=True).strip()
    if not image_id.startswith("sha256:"):
        raise ValueError("test image ID is missing")
    return image_id


def current_real_image_evidence(compose, env):
    """Read current image and installed dependencies, never shard-supplied values."""
    image_id = resolve_test_image_id(compose, env)
    frozen = subprocess.check_output(
        ["docker", "run", "--rm", "--entrypoint", "python", image_id,
         "-m", "pip", "freeze"], text=True)
    return {"image_id": image_id,
            "dependency_fingerprint": hashlib.sha256(frozen.encode()).hexdigest()}


def real_input_snapshot(root, manifest, env_paths, *, compose_env=None):
    """Independently read the current image, group inputs and contour identity."""
    key_path = root / "contour.key"
    if not key_path.is_file():
        raise ValueError("missing contour key")
    contour = contour_hmac(key_path.read_bytes(), env_paths)
    compose = ["docker", "compose", "--profile", "test",
               *(item for path in env_paths for item in ("--env-file", str(Path(path).resolve()))),
               "-f", str(ROOT / "docker-compose.test.yml")]
    image = current_real_image_evidence(compose, _config_only_environment() if compose_env is None else compose_env)
    runtime = digest_files(runtime_files())
    selected_manifest = manifest_hash(manifest)
    return {name: {"manifest_hash": selected_manifest, "runtime_fingerprint": runtime,
                   "test_fingerprint": digest_files(test_files(manifest, name)),
                   "contour_identity": contour, **image} for name in manifest["groups"]}


def group_image_build_required(root, *, requested):
    """Build once per real evidence root so every shard uses the same image."""
    if (root / "test-image.id").is_file():
        if requested:
            raise ValueError("real group rebuild would invalidate previous shards")
        return False
    return True


def pin_group_image(root, image_id):
    """Reject an external image replacement before a later group starts."""
    marker = root / "test-image.id"
    if marker.is_file():
        if marker.read_text().strip() != image_id:
            raise ValueError("real group test image changed between shards")
    else:
        marker.write_text(image_id + "\n")


def create_private_auth_file(path):
    """Refuse an existing file before a test token can be written to it."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", action="append", default=[])
    parser.add_argument("--evidence-dir", type=Path)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--suite", choices=("all", "default", "real", "postgres", "recovery", "focus"), default="all")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--group")
    mode.add_argument("--list-groups", action="store_true")
    mode.add_argument("--validate-manifest", action="store_true")
    mode.add_argument("--aggregate", action="store_true")
    mode.add_argument("--reconcile-real", type=Path)
    parser.add_argument("tests", nargs="*")
    args = parser.parse_args()
    if args.reconcile_real is not None:
        with real_lease(recovery=True) as lease:
            lease.reconcile(json.loads(args.reconcile_real.read_text()))
        return 0
    with ExitStack() as lifetime:
        lease = None
        if args.group or (not (args.list_groups or args.aggregate or args.validate_manifest)
                          and args.suite in ("all", "real", "recovery", "focus")):
            lease = lifetime.enter_context(real_lease())
        return run_isolated(args, parser, lifetime, lease)


def _check_group_retry(root, latest, group, *, preparation_reconciled=False):
    if group not in latest:
        return
    try:
        path = root / latest[group] / "summary.json"
        if preparation_reconciled and not path.exists():
            return
        summary = json.loads(path.read_text())
        steps = summary["steps"]
        if (not isinstance(steps, dict) or {"auth", "real-group"} & steps.keys()
                or not (preparation_reconciled or summary["results"]["cleanup"] == 0)):
            raise ValueError("incomplete preparation or external step")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError("Previous group attempt cannot be repeated from its saved state") from exc


def _publish_group_cleanup(manifest, evidence):
    path = evidence / "shard.json"
    shard = json.loads(path.read_text())
    shard["results"]["cleanup"] = 0
    expected = {key: shard[key] for key in (
        "manifest_hash", "runtime_fingerprint", "test_fingerprint", "dependency_fingerprint", "contour_identity")}
    validate_shard(manifest, shard, evidence, expected)
    write_record(path, shard)


def run_isolated(args, parser, lifetime, lease=None):
    manifest = json.loads(MANIFEST.read_text())
    if args.list_groups:
        for name, nodes in manifest["groups"].items():
            print(f"{name}: {len(nodes)} nodes")
        return 0
    original_manifest = manifest
    not_configured = {}
    if args.group or args.aggregate:
        manifest, not_configured = configured_manifest(manifest, resolved_group_environment(args.env_file))
    if args.aggregate:
        if args.evidence_dir is None:
            raise ValueError("aggregate requires --evidence-dir")
        root = args.evidence_dir.resolve()
        if root == ROOT or ROOT in root.parents or not root.is_dir() or root.stat().st_mode & 0o077:
            raise ValueError("aggregate evidence root must be private and outside repository")
        lock = lifetime.enter_context((root / "run.lock").open("a"))
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("group run is still active") from exc
        validation = root / ("aggregate-collect-" + uuid.uuid4().hex[:12])
        subprocess.run([sys.executable, str(Path(__file__)), "--validate-manifest",
                        "--evidence-dir", str(validation),
                        *(item for path in args.env_file for item in ("--env-file", path))],
                       cwd=ROOT, check=True)
        attempts = load_latest_attempts(root)
        env_paths = args.env_file or ([str(ROOT / ".env")] if (ROOT / ".env").exists() else [])
        environment = dict(os.environ)
        environment.update(TEST_POSTGRES_PASSWORD="stage469-synthetic",
                           TEST_STORAGE_ENCRYPTION_KEY="stage469-synthetic",
                           TEST_WEB_SESSION_SECRET="stage469-synthetic")
        expected = real_input_snapshot(root, manifest, env_paths, compose_env=environment)
        validate_aggregate(manifest, attempts, root, expected)
        aggregate_evidence = {
            "status": "passed",
            "not_configured": not_configured,
            "groups": {name: {
                "nodes": attempts[name][-1]["nodes"],
                "test_exit": attempts[name][-1]["results"]["test"],
                "cleanup_exit": attempts[name][-1]["results"]["cleanup"],
                "runtime_fingerprint": attempts[name][-1]["runtime_fingerprint"],
                "test_fingerprint": attempts[name][-1]["test_fingerprint"],
                "outcome": json.loads((Path(attempts[name][-1]["evidence_dir"]) /
                                       f"{name}.outcome.json").read_text())["counts"],
                "evidence_dir": attempts[name][-1]["evidence_dir"],
            } for name in manifest["groups"]},
        }
        result_path = root / f"aggregate-result-{uuid.uuid4().hex[:12]}.json"
        with result_path.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(aggregate_evidence, indent=2, ensure_ascii=False) + "\n")
        print(f"aggregate evidence: {result_path}")
        print(f"aggregate: {aggregate_evidence['status']}; not-configured auth nodes: {len(not_configured)}")
        for node, reason in not_configured.items():
            print(f"not-configured ({reason}): {node}")
        return 0
    if args.group and args.group not in manifest["groups"]:
        parser.error("unknown real group")
    if args.group and args.evidence_dir is None:
        raise ValueError("group requires --evidence-dir")
    live_fingerprint = digest_files(runtime_files()) if lease is not None else None
    if lease is not None:
        lease.check_scope(live_fingerprint, args.group or "*")
    evidence_root = args.evidence_dir.resolve() if args.group else None
    if args.group:
        if evidence_root == ROOT or ROOT in evidence_root.parents:
            raise ValueError("evidence must be outside repository")
        evidence_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        initial_runtime = live_fingerprint
        initial_tests = digest_files(test_files(manifest, args.group))
        if evidence_root.stat().st_mode & 0o077:
            raise ValueError("evidence root is accessible to other users")
        run_lock = lifetime.enter_context((evidence_root / "run.lock").open("a"))
        try:
            fcntl.flock(run_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("another group is using this upstream guard") from exc
        index_path = evidence_root / "attempts.jsonl"
        args.build = group_image_build_required(evidence_root, requested=args.build)
        latest = latest_attempt_directories(evidence_root) if index_path.exists() else {}
        preparation_reconciled = args.group in latest and lease.was_reconciled(
            evidence_root / latest[args.group], args.group, "preparation")
        _check_group_retry(evidence_root, latest, args.group, preparation_reconciled=preparation_reconciled)
        if args.group != "write-restore" and "write-restore" in latest:
            attempt = evidence_root / latest["write-restore"]
            path = attempt / "shard.json"
            resolved = lease.was_reconciled(attempt, "write-restore", "live")
            if not resolved and (not path.is_file() or json.loads(path.read_text()).get("results") != {"test": 0, "cleanup": 0}):
                raise ValueError("unfinished write/restore group blocks later groups")
        evidence = evidence_root / (args.group + "-" + uuid.uuid4().hex[:12])
    else:
        evidence = (args.evidence_dir or Path(tempfile.mkdtemp(prefix="vetmanager-tests-"))).resolve()
    if evidence == ROOT or ROOT in evidence.parents:
        raise ValueError("Evidence and generated credentials must be outside the repository")
    evidence.mkdir(parents=True, exist_ok=True, mode=0o700)
    if evidence.stat().st_mode & 0o077:
        raise ValueError("Evidence directory must be private")
    if (evidence / "summary.json").exists():
        parser.error("Use a new evidence directory for each run")
    hook = evidence / "pg-hook"
    hook.mkdir(exist_ok=True)
    if any(hook.iterdir()):
        parser.error("Recovery hook directory must be empty")
    project = "vm-test-" + uuid.uuid4().hex[:12]
    runtime = evidence / "runtime.env"
    generated = {
        "TEST_POSTGRES_PASSWORD": secrets.token_urlsafe(24),
        "TEST_STORAGE_ENCRYPTION_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(),
        "TEST_WEB_SESSION_SECRET": secrets.token_urlsafe(32),
    }
    fd = os.open(runtime, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write("".join(f"{key}={value}\n" for key, value in generated.items()))
    auth = evidence / "auth.env"
    create_private_auth_file(auth)
    volumes = [f"{evidence}:/evidence"]
    docker = shutil.which("docker")
    plugin = next((p for p in (
        Path("/usr/libexec/docker/cli-plugins/docker-compose"),
        Path("/usr/lib/docker/cli-plugins/docker-compose"),
        Path("/usr/local/lib/docker/cli-plugins/docker-compose"),
    ) if p.is_file()), None)
    if docker and plugin:
        volumes += [f"{Path(docker).resolve()}:/usr/bin/docker:ro",
                    f"{plugin}:/usr/libexec/docker/cli-plugins/docker-compose:ro"]
    override = evidence / "mounts.json"
    override.write_text(json.dumps({"services": {"test": {"volumes": volumes}}}))
    compose = ["docker", "compose", "-p", project, "--profile", "test"]
    for path in args.env_file or ([str(ROOT / ".env")] if (ROOT / ".env").exists() else []):
        compose += ["--env-file", str(Path(path).resolve())]
    compose += ["--env-file", str(runtime), "--env-file", str(auth),
                "-f", str(ROOT / "docker-compose.test.yml"), "-f", str(override)]
    summary = {"project": project, "sha": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(), "results": {}, "steps": {}}
    pass_fds = lease.pass_fds if lease is not None else ()

    def persist():
        write_record(evidence / "summary.json", summary)

    def run(name, command, recovery=False):
        if lease is not None and name in ("auth", "real-group", "real", "focus"):
            lease.mark_live()
        summary["steps"][name] = None
        persist()
        print(f"Running {name}; evidence: {evidence / (name + '.log')}", flush=True)
        if recovery:
            code = supervise(command, compose, project, hook, evidence / (name + ".log"), pass_fds=pass_fds)
        else:
            with (evidence / (name + ".log")).open("w") as log:
                try:
                    process = subprocess.Popen(command, cwd=ROOT, stdout=log,
                                               stderr=subprocess.STDOUT, start_new_session=True, pass_fds=pass_fds)
                except OSError:
                    if name == "auth":
                        summary["auth_launch_failed"] = True
                    raise
                try:
                    code = process.wait()
                except BaseException:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(timeout=5)
                    raise
        summary["results"][name] = code
        summary["steps"][name] = code
        persist()
        print(f"{name}: exit {code}", flush=True)
        return code

    def test_command(*command, real=False, real_junit=False):
        grace = ["-e", "VM_HTTP_CLIENT_CLOSE_GRACE_SECONDS=0.5"] if real else []
        if real_junit:
            grace += ["-e", "REAL_JUNIT_DIR=/evidence"]
        if args.suite == "default":
            grace += ["-e", "DEFAULT_JUNIT_XML=/evidence/default.xml"]
        return [*compose, "run", "--rm", "-T", *grace, "test", *command]

    def terminate(_sig, _frame):
        raise KeyboardInterrupt

    live_verified = False
    if lease is not None:
        lease.claim(project, live_fingerprint, args.group or "*", evidence)
    prior = signal.signal(signal.SIGTERM, terminate)
    try:
        if args.group:
            persist()
            with index_path.open("a") as stream:
                fcntl.flock(stream, fcntl.LOCK_EX)
                stream.write(json.dumps({"group": args.group, "directory": evidence.name}) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
        if args.build and run("build", [*compose, "build", "test"]):
            return 1
        summary["test_image_id"] = resolve_test_image_id(compose)
        if args.group:
            pin_group_image(evidence_root, summary["test_image_id"])
        if run("startup", [*compose, "up", "-d", "--wait", "pg", "redis"]):
            return 1
        for database in ("stage385", "stage400", "stage408"):
            if run("create-" + database, [*compose, "exec", "-T", "pg", "createdb", "-U", "vetmanager", database]):
                return 1
        if args.group or args.validate_manifest:
            collect_command = test_command("python", "-m", "pytest", "--collect-only", "-q", "-m",
                                           manifest["marker_expression"], "tests/")
            if run("collect", collect_command):
                return 1
            collected = [line.strip() for line in (evidence / "collect.log").read_text().splitlines()
                         if line.startswith("tests/") and "::" in line]
            validate_manifest(original_manifest, collected)
            if args.validate_manifest and not args.group:
                return 0
        if args.group or args.suite in ("real", "all", "focus", "recovery"):
            required_auth = required_auth_flags(args.suite, args.group)
            if run("auth", test_command("python", "scripts/prepare_real_test_auth.py", "/evidence/auth.env", *required_auth)):
                return 1
        if args.group:
            before = initial_runtime
            tests_before = initial_tests
            if before != digest_files(runtime_files()) or tests_before != digest_files(test_files(manifest, args.group)):
                raise ValueError("sources changed during group build or auth")
            nodes_file = evidence / "nodes.json"
            nodes_file.write_text(json.dumps(manifest["groups"][args.group]))
            run("real-group", test_command("python", "scripts/run_opt_in_real_test_suite.py",
                                            "--group-nodes-file", "/evidence/nodes.json",
                                            real=True, real_junit=True), recovery=True)
            (evidence / "group.xml").rename(evidence / f"{args.group}.xml") if (evidence / "group.xml").exists() else None
            (evidence / "group.outcome.json").rename(evidence / f"{args.group}.outcome.json") if (evidence / "group.outcome.json").exists() else None
            image_id = resolve_test_image_id(compose)
            dependency = subprocess.check_output([*compose, "run", "--rm", "-T", "test", "python", "-m", "pip", "freeze"], text=True)
            env_paths = args.env_file or ([str(ROOT / ".env")] if (ROOT / ".env").exists() else [])
            key_path = evidence_root / "contour.key"
            if not key_path.exists():
                fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(os.urandom(32))
            contour = contour_hmac(key_path.read_bytes(), env_paths)
            shard = {"group": args.group, "nodes": manifest["groups"][args.group],
                     "created_at": time.time(),
                     "manifest_hash": manifest_hash(manifest), "runtime_fingerprint": before,
                     "test_fingerprint": tests_before, "dependency_fingerprint": hashlib.sha256(dependency.encode()).hexdigest(),
                     "contour_identity": contour, "image_id": image_id,
                     "results": {"test": summary["results"]["real-group"], "cleanup": 1}}
            write_record(evidence / "shard.json", shard)
            if before != digest_files(runtime_files()) or tests_before != digest_files(test_files(manifest, args.group)):
                raise ValueError("sources changed during group run")
            live_verified = shard["results"]["test"] == 0
            return int(not live_verified)
        if args.suite in ("default", "all"):
            run("default", test_command("python", "scripts/run_default_test_suite.py"))
        if args.suite in ("postgres", "all"):
            run("postgres", test_command("sh", "-c", POSTGRES_COMMAND))
        if args.suite in ("real", "all"):
            real_code = run("real", test_command("python", "scripts/run_opt_in_real_test_suite.py",
                                                real=True, real_junit=True), recovery=True)
            try:
                validate_real_junit_results(
                    evidence / "real-group-1.xml", evidence / "real-group-2.xml",
                    evidence / "real-group-1.outcome.json", evidence / "real-group-2.outcome.json")
                real_junit_code = 0
            except (OSError, ValueError):
                real_junit_code = 1
            summary["results"]["real-junit-result"] = real_junit_code
            persist()
            live_verified = real_code == real_junit_code == 0
        if args.suite in ("focus", "recovery"):
            nodes = args.tests or (["tests/test_stage385_pg_recovery_live.py"] if args.suite == "recovery" else [])
            if not nodes:
                raise ValueError("focus requires explicit pytest node IDs")
            run("focus", test_command("python", "-W", "error", "-m", "pytest", "-v", "-rs",
                "--junitxml=/evidence/focus.xml", *nodes, real=True), recovery=True)
            try:
                validate_focus_result(evidence / "focus.xml", nodes)
                focus_code = 0
            except (OSError, ValueError):
                focus_code = 1
            summary["results"]["focus-result"] = focus_code
            persist()
            if args.suite == "recovery":
                try:
                    validate_recovery_result(evidence / "focus.xml")
                    code = 0
                except (OSError, ValueError):
                    code = 1
                summary["results"]["recovery-result"] = code
                persist()
            live_verified = not any(summary["results"].values())
        return int(any(summary["results"].values()))
    finally:
        signal.signal(signal.SIGTERM, prior)
        ids = subprocess.check_output([*compose, "ps", "-a", "-q"], text=True).split()
        for container in ids:
            owned_container(container, project, service=None)
        if run("cleanup", [*compose, "down", "-v", "--remove-orphans"]):
            raise RuntimeError("Isolated test cleanup failed")
        if lease is not None and (live_verified or lease.owner["phase"] == "preparation"):
            publish = None
            if args.group and live_verified:
                publish = lambda: _publish_group_cleanup(manifest, evidence)
            lease.complete(publish=publish)


if __name__ == "__main__":
    raise SystemExit(main())
