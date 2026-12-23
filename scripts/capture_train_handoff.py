"""Maintain the lead's private evidence checkpoint and capture current inputs."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from scripts.offline_gate_manifest import CONTOURS, contour_input_paths, contour_input_reasons, source_fingerprint
from scripts.real_group_gate import MANIFEST, configured_manifest
from scripts.run_isolated_test_suite import real_input_snapshot, resolve_test_image_id, resolved_group_environment
from scripts.isolated_run_state import real_lease
from scripts.run_opt_in_real_test_suite import append_profile_attempt, profile_command
from scripts.split_default_gate import collected_fast_nodes
from scripts.train_handoff_core import (
    ArtifactStore, EvidenceError, applicable_gates, changed_paths, container_command, git_output,
    json_object, sha256, verify_version,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _writer(root: Path):
    ArtifactStore(root)
    fd = os.open(root / "checkpoint.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _publish(root: Path, payload: dict) -> str:
    raw = (json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n").encode()
    fd, path = tempfile.mkstemp(prefix=".checkpoint-", dir=root)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(path, root / "checkpoint.json")
        directory = os.open(root, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(path).unlink(missing_ok=True)
    return sha256(raw)


def begin(root: Path, generation: int, previous: str | None) -> str:
    with _writer(root):
        if type(generation) is not int or generation < 1:
            raise EvidenceError("invalid checkpoint generation")
        current = root / "checkpoint.json"
        if generation == 1:
            if previous is not None or current.exists() or current.is_symlink():
                raise EvidenceError("checkpoint already exists")
        else:
            store = ArtifactStore(root)
            store.checkpoint(generation - 1, previous)
            raw = store.read("checkpoint.json", previous)
            history = root / f"checkpoint-{generation - 1}.json"
            try:
                with history.open("xb") as output:
                    output.write(raw)
            except FileExistsError:
                if history.is_symlink() or not history.is_file() or history.read_bytes() != raw:
                    raise EvidenceError("checkpoint history conflicts with its current generation")
        return _publish(root, {"generation": generation, "state": "running", "started": _now(),
                               "previous_sha256": previous})


def seal(root: Path, generation: int, record: dict, artifacts: list[str]) -> str:
    with _writer(root):
        store = ArtifactStore(root)
        current = json_object(store.path("checkpoint.json").read_bytes())
        if current.get("generation") != generation or current.get("state") != "running":
            raise EvidenceError("checkpoint generation is not active")
        if set(record) & (set(current) | {"files", "sealed"}) or len(set(artifacts)) != len(artifacts):
            raise EvidenceError("capture plan redefines checkpoint fields or repeats artifacts")
        if generation > 1:
            previous = store.json(f"checkpoint-{generation - 1}.json", current["previous_sha256"])
            old_journal = previous.get("review_journal", {})
            journal = record.get("review_journal", {})
            if any(journal.get(key, [])[:len(attempts)] != attempts for key, attempts in old_journal.items()):
                raise EvidenceError("current review journal discarded previous attempts")
        if any(Path(name).name.startswith("checkpoint") for name in artifacts):
            raise EvidenceError("checkpoint files are not primary artifacts")
        files = {name: sha256(store.path(name).read_bytes()) for name in artifacts}
        return _publish(root, {**current, **record, "state": "sealed", "files": files, "sealed": _now()})


def fresh_outputs(directory: Path, names: list[str]) -> None:
    if not names or len(set(names)) != len(names) or any(Path(name).name != name or name in ("", ".", "..") for name in names):
        raise EvidenceError("outputs must have distinct simple names")
    try:
        directory.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise EvidenceError("output directory already exists") from exc
    for name in names:
        with (directory / name).open("xb"):
            pass


def image_id(image: str) -> str:
    actual = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", image], text=True).strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", actual):
        raise EvidenceError("invalid actual test image ID")
    return actual


def _execution_image(argv: list[str], image: str | None) -> str | None:
    container, _ = container_command(argv)
    declared = image_id(image) if image else None
    if container is not None:
        actual = image_id(container)
    elif argv[:2] == ["docker", "compose"] and "run" in argv:
        actual = resolve_test_image_id(argv[:argv.index("run")])
    else:
        if declared is not None:
            raise EvidenceError("host invocation cannot declare a Docker image")
        actual = None
    if declared is not None and actual != declared:
        raise EvidenceError("observed invocation selected a different image")
    return actual


def _checkout(cwd: Path, tree: str | None) -> dict:
    if tree is None:
        return {}
    current = git_output(cwd, "rev-parse", "HEAD")
    verify_version(cwd, current, tree, None, "prepare")
    return {"cwd": str(cwd.resolve()), "tree": tree, "head": current}


def _check_bound_checkout(cwd: Path, argv: list[str], tree: str | None,
                          watched: dict | None = None, role: str = "execution") -> dict:
    if tree is None:
        return {}
    target = str(cwd.resolve())
    destination = "/app"
    watched = watched or {}
    command = None
    if argv[:2] == ["docker", "compose"] and "run" in argv:
        config = json_object(subprocess.check_output([*argv[:argv.index("run")], "config", "--format", "json"], cwd=cwd))
        service = config["services"]["test"]
        if any(item.get("type") != "bind" for item in service["volumes"]):
            raise EvidenceError("test service has an unsupported mount type")
        volumes = [(item["source"], item["target"]) for item in service["volumes"]]
        image = service["image"]
        workdirs = [service["working_dir"]] if service.get("working_dir") else []
        if any(service.get(key) for key in ("entrypoint", "volumes_from", "tmpfs", "configs", "secrets", "devices")):
            raise EvidenceError("test service overrides the native entrypoint or mount layout")
        suffix = argv[argv.index("run"):]
        command = service.get("command") if suffix == ["run", "--rm", "test"] else suffix[3:]
        environment = service.get("environment", {})
    elif argv[:2] == ["docker", "run"]:
        image, command = container_command(argv)
        destination = "/mnt" if image == "koalaman/shellcheck:v0.9.0" else "/app"
        image_position = argv.index(image, 2) if image is not None else 2
        flags = argv[2:image_position]
        mounts = [value for flag, value in zip(flags, flags[1:]) if flag in ("-v", "--volume")]
        mounts.extend(flag.removeprefix("--volume=") for flag in flags if flag.startswith("--volume="))
        volumes = [(parts[0], parts[1]) for mount in mounts if len(parts := mount.split(":")) >= 2]
        workdirs = [value for flag, value in zip(flags, flags[1:]) if flag in ("-w", "--workdir")]
        workdirs.extend(flag.removeprefix("--workdir=") for flag in flags if flag.startswith("--workdir="))
        environment = {}
    else:
        return {"cwd": target, "command": argv}
    sources = [host for host, guest in volumes if guest == destination]
    if not workdirs and image:
        actual = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Config.WorkingDir}}", image], text=True)
        workdirs = [actual.strip()]
    if sources != [target] or workdirs != [destination]:
        raise EvidenceError("observed process did not run from the verified mounted checkout")
    if destination == "/app" and image:
        entrypoint = subprocess.check_output(["docker", "image", "inspect", "--format", "{{json .Config.Entrypoint}}", image])
        if json.loads(entrypoint):
            raise EvidenceError("test image overrides the observed producer entrypoint")
    mounted = dict((guest, host) for host, guest in volumes)
    allowed = {destination, "/evidence"}
    fixed = {"/app/coverage.xml": "coverage.xml", "/app/.stage465-default-gate.json": "default-gate.json"}
    destinations = {}
    if role in ("run.default", "run.browser"):
        if command != ["sh", "-c", "python scripts/run_default_test_suite.py"] or environment.get("PYTEST_ADDOPTS"):
            raise EvidenceError("effective default producer is not the standard unfiltered command")
        allowed.update(fixed)
        for guest, filename in fixed.items():
            matching = [path for path in watched.values() if path.name == filename]
            if len(matching) != 1 or mounted.get(guest) != str(matching[0].resolve()):
                raise EvidenceError("fixed default output mount differs from the watched fresh file")
            destinations[guest] = str(matching[0].resolve())
        junit = environment.get("DEFAULT_JUNIT_XML", "")
    elif role == "run.fast":
        if command != ["python", "scripts/run_fast_test_suite.py"]:
            raise EvidenceError("effective fast producer differs from the standard command")
        options = environment.get("PYTEST_ADDOPTS", "")
        if not re.fullmatch(r"--junitxml=/evidence/[^\s]+", options):
            raise EvidenceError("fast environment does not give one exact JUnit destination")
        junit = options.split("=", 1)[1]
    else:
        junit = None
    if len(mounted) != len(volumes) or not set(mounted) <= allowed:
        raise EvidenceError("unexpected mount overlays the effective checkout or execution inputs")
    if junit is not None:
        if not isinstance(junit, str) or not junit.startswith("/evidence/") or "/evidence" not in mounted:
            raise EvidenceError("container JUnit destination is not the expected closed mount")
        output = (Path(mounted["/evidence"]) / junit.removeprefix("/evidence/")).resolve()
        if output not in {path.resolve() for path in watched.values()}:
            raise EvidenceError("effective JUnit destination differs from the watched fresh file")
        destinations[junit] = str(output)
    effective = {"cwd": destination, "command": command, "mounts": mounted, "outputs": destinations}
    if role == "collect.browser":
        if argv[:2] == ["docker", "run"] and any(
                flag in ("-e", "--env") or flag.startswith("--env=") for flag in flags):
            raise EvidenceError("browser collection overrides effective pytest selection inputs")
        image_environment = json.loads(subprocess.check_output(
            ["docker", "image", "inspect", "--format", "{{json .Config.Env}}", image])) or []
        effective_environment = dict(item.split("=", 1) for item in image_environment)
        effective_environment.update(environment)
        if any(value for name, value in effective_environment.items()
               if name.startswith("PYTEST_") or name in ("PYTHONHOME", "PYTHONPATH")):
            raise EvidenceError("browser collection overrides effective pytest selection inputs")
        effective["pytest_selection"] = "unfiltered"
    return effective


def _sample_inputs(cwd: Path, image: str | None, contour: str | None) -> dict:
    if contour is None:
        return {}
    if image is None or contour not in {"default", "postgres"}:
        raise EvidenceError("offline input sampling requires the actual Docker image")
    argv = ["docker", "run", "--rm", "--network", "none", "-v", f"{cwd.resolve()}:/app:ro", "-w", "/app", image,
            "python", "-m", "scripts.capture_train_handoff", "offline-inputs", "/app", contour, "--image-id", image]
    return json_object(subprocess.check_output(argv))[contour]


def _fresh_real_outputs(root: Path, argv: list[str], log: bytes, start_ns: int) -> dict:
    if len(argv) < 3 or argv[1] != "scripts/run_isolated_test_suite.py" or argv[2] not in ("--group", "--aggregate"):
        return {}
    lines = log.decode().splitlines()
    if argv[2] == "--aggregate":
        selected = [Path(line.removeprefix("aggregate evidence: ")) for line in lines if line.startswith("aggregate evidence: ")]
    else:
        parents = {Path(line.split("; evidence: ", 1)[1]).parent for line in lines
                   if line.startswith("Running ") and "; evidence: " in line}
        if len(parents) != 1:
            raise EvidenceError("real group did not identify one fresh attempt directory")
        attempt = parents.pop()
        group = argv[3]
        selected = [attempt / name for name in ("shard.json", "summary.json", "cleanup.log", f"{group}.xml", f"{group}.outcome.json")]
    if not selected:
        raise EvidenceError("real runner did not identify its output")
    store = ArtifactStore(root)
    result = {}
    for path in selected:
        if not path.is_relative_to(store.root):
            raise EvidenceError("real output is outside the private run directory")
        name = path.relative_to(store.root).as_posix()
        path = store.path(name)
        if not path.stat().st_size or path.stat().st_mtime_ns < start_ns:
            raise EvidenceError("real output predates the observed invocation")
        result[name] = sha256(path.read_bytes())
    return result


def _native_postgres_inputs(root: Path, cwd: Path, outputs: dict) -> tuple[dict, dict]:
    manifests = [name for name in outputs if name.endswith("/postgres-gate.json")]
    if len(manifests) != 1:
        raise EvidenceError("observed PostgreSQL run lacks its native manifest")
    directory = (root / manifests[0]).parent
    if (directory / "postgres.start").relative_to(root).as_posix() not in outputs:
        raise EvidenceError("observed PostgreSQL run lacks its fresh starting fingerprint")
    manifest = json_object((directory / "postgres-gate.json").read_bytes())
    summary = json_object((directory / "summary.json").read_bytes())
    paths = [path.relative_to(cwd).as_posix() for path in contour_input_paths(cwd, "postgres")]
    common = {"image_id": summary.get("test_image_id"), "paths": paths}
    return ({**common, "fingerprint": (directory / "postgres.start").read_text().strip()},
            {**common, "fingerprint": manifest.get("fingerprint")})


def _aggregate_children(root: Path, argv: list[str]) -> dict:
    active = Path(argv[argv.index("--evidence-dir") + 1]).resolve()
    store = ArtifactStore(root)
    if not active.is_relative_to(store.root):
        raise EvidenceError("aggregate reads an evidence root outside the closed capture")
    journal = (active / "attempts.jsonl").relative_to(store.root).as_posix()
    raw = store.path(journal).read_bytes()
    latest = {}
    for line in raw.splitlines():
        entry = json.loads(line)
        group, directory = entry["group"], entry["directory"]
        if not re.fullmatch(r"[a-z0-9-]+", group) or not re.fullmatch(rf"{re.escape(group)}-[0-9a-f]{{12}}", directory):
            raise EvidenceError("aggregate attempt index contains an invalid latest path")
        latest[group] = directory
    files = {journal: sha256(raw)}
    for group, directory in latest.items():
        for name in ("shard.json", "summary.json", "cleanup.log", f"{group}.xml", f"{group}.outcome.json"):
            relative = (active / directory / name).relative_to(store.root).as_posix()
            files[relative] = sha256(store.path(relative).read_bytes())
    return files


def _attachment_digests(argv: list[str]) -> dict:
    if argv[:2] != ["codex", "exec"]:
        return {}
    names = [name for option, value in zip(argv, argv[1:]) if option in ("-i", "--image") for name in value.split(",")]
    if len(names) != len(set(names)) or any(not Path(name).is_absolute() for name in names):
        raise EvidenceError("review attachments must be exact distinct files")
    return {name: sha256(Path(name).read_bytes()) for name in names}


def _register_profile_observation(argv, root, watched):
    options = profile_command(argv)
    attempt = options["--attempt"]
    evidence = Path(options["--evidence-dir"]).resolve()
    expected_files = {evidence / attempt / name for name in ("operations.json", "profile.xml", "result.json")}
    if not evidence.is_relative_to(root.resolve()) or {path.resolve() for path in watched.values()} != expected_files:
        raise EvidenceError("release profile observation does not bind the fresh outputs")
    with real_lease(recovery=True):
        append_profile_attempt(evidence, attempt)
    return options


def _sample_profile_inputs(cwd, argv, identity, options):
    if (identity.get("tree") != options["--tree"]
            or ("--head" in options and identity.get("head") != options["--head"])):
        raise EvidenceError("release profile observation does not bind the checkout")
    output = subprocess.check_output([*argv, "--profile-inputs"], cwd=cwd)
    return json_object(output)


def observe(root: Path, cwd: Path, argv: list[str], outputs: list[str], receipt: str, image: str | None = None,
            *, tree: str | None = None, contour: str | None = None, stdin: Path | None = None,
            role: str = "execution") -> int:
    ArtifactStore(root)
    if not argv or len(outputs) != len(set(outputs)):
        raise EvidenceError("observation requires one invocation and distinct output files")
    if Path(receipt).name != receipt or not receipt.endswith(".json") or receipt.startswith("checkpoint"):
        raise EvidenceError("invalid execution receipt name")
    watched = {}
    for name in outputs:
        relative = Path(name)
        path = root / relative
        if (relative.is_absolute() or "." in name.split("/") or ".." in relative.parts or path.is_symlink()
                or not path.resolve().is_relative_to(root.resolve()) or name in (receipt, receipt + ".log")):
            raise EvidenceError("invalid observed output path")
        if path.exists() and (not path.is_file() or path.stat().st_size != 0):
            raise EvidenceError("pre-existing nonempty observed output")
        watched[name] = path
    target = root / receipt
    with target.open("x", encoding="utf-8") as evidence, (root / (receipt + ".log")).open("xb") as log:
        profile_options = _register_profile_observation(argv, root, watched) if role == "run.real-profile" else None
        before_image = _execution_image(argv, image)
        identity = _checkout(cwd, tree)
        effective = _check_bound_checkout(cwd, argv, tree, watched, role)
        before_inputs = (_sample_profile_inputs(cwd, argv, identity, profile_options) if profile_options is not None
                         else _sample_inputs(cwd, before_image, contour))
        input_bytes = stdin.read_bytes() if stdin is not None else None
        attachments = _attachment_digests(argv)
        consumed = _aggregate_children(root, argv) if role == "run.real" and "--aggregate" in argv else {}
        started = _now()
        start_ns = time.time_ns()
        completed = subprocess.run(argv, cwd=cwd, input=input_bytes, stdout=log, stderr=subprocess.STDOUT, check=False)
        log.flush()
        finished = _now()
        after_image = _execution_image(argv, image)
        after_identity = _checkout(cwd, tree)
        after_effective = _check_bound_checkout(cwd, argv, tree, watched, role)
        after_inputs = (_sample_profile_inputs(cwd, argv, after_identity, profile_options) if profile_options is not None
                        else _sample_inputs(cwd, after_image, contour))
        digests = {name: sha256(path.read_bytes()) for name, path in watched.items()
                   if path.is_file() and not path.is_symlink() and path.stat().st_size
                   and path.stat().st_mtime_ns >= start_ns}
        run_log = (root / (receipt + ".log")).read_bytes()
        if completed.returncode == 0:
            digests.update(_fresh_real_outputs(root, argv, run_log, start_ns))
            if role == "run.postgres":
                before_inputs, after_inputs = _native_postgres_inputs(root, cwd, digests)
        if (before_image != after_image or identity != after_identity or before_inputs != after_inputs
                or effective != after_effective or attachments != _attachment_digests(argv)
                or (consumed and consumed != _aggregate_children(root, argv))):
            raise EvidenceError("execution image, checkout or inputs changed during observation")
        if completed.returncode == 0 and not set(outputs) <= set(digests):
            raise EvidenceError("successful invocation did not create its fresh outputs")
        payload = {
            "schema_version": 1, "role": role, "argv": argv, "invocation_sha256": sha256(json.dumps(argv).encode()),
            "started": started, "finished": finished, "exit": completed.returncode, "outputs": digests,
            "log_sha256": sha256(run_log), "image_id": before_image,
            "ending_image_id": after_image, "checkout": identity, "ending_checkout": after_identity,
            "starting_inputs": before_inputs, "ending_inputs": after_inputs,
            "stdin_sha256": sha256(input_bytes) if input_bytes is not None else None, "attachments": attachments,
            "effective": effective, "ending_effective": after_effective, "consumed_artifacts": consumed,
        }
        evidence.write(json.dumps(payload, sort_keys=True) + "\n")
        evidence.flush()
        os.fsync(evidence.fileno())
    return completed.returncode


def offline_inputs(root: Path, contours: list[str], actual_image: str | None = None) -> dict:
    if not set(contours) <= CONTOURS:
        raise EvidenceError("unknown test contour")
    return {contour: {"paths": [path.relative_to(root).as_posix() for path in contour_input_paths(root, contour)],
                      "image_id": actual_image, "fingerprint": source_fingerprint(root, contour=contour)}
            for contour in contours}


def _git_tree_entries(git: list[str], tree: str) -> dict[Path, tuple[bytes, bytes]]:
    raw = subprocess.check_output([*git, "ls-tree", "-r", "--full-tree", "-z", tree], stderr=subprocess.PIPE)
    records = raw.split(b"\0")
    if records.pop():
        raise EvidenceError("invalid Git tree listing")
    entries = {}
    for record in records:
        descriptor, _, name = record.partition(b"\t")
        blob = re.fullmatch(rb"(100644|100755|120000) blob ([a-f0-9]{40})", descriptor)
        if blob is None:
            raise EvidenceError("unsupported Git tree entry type")
        if any(part.lower() in (b"", b".", b"..", b".git") for part in name.split(b"/")) or b"\\" in name:
            raise EvidenceError("unsafe Git tree path")
        path = Path(os.fsdecode(name))
        if path in entries:
            raise EvidenceError("duplicate Git tree path")
        entries[path] = blob.groups()
    return entries


def _git_blob_bytes(git: list[str], objects: list[bytes]) -> dict[bytes, bytes]:
    request = b"".join(oid + b"\n" for oid in objects)
    raw = subprocess.check_output([*git, "cat-file", "--batch"], input=request, stderr=subprocess.PIPE)
    stream = io.BytesIO(raw)
    contents = {}
    for oid in objects:
        header = re.fullmatch(rb"([a-f0-9]{40}) blob ([0-9]+)\n", stream.readline())
        if header is None or header[1] != oid:
            raise EvidenceError("Git did not return the requested blob")
        size = int(header[2])
        data = stream.read(size)
        if len(data) != size or stream.read(1) != b"\n":
            raise EvidenceError("incomplete Git blob")
        contents[oid] = data
    if stream.read(1):
        raise EvidenceError("unexpected Git blob data")
    return contents


def _materialize_tree(root: Path, entries: dict[Path, tuple[bytes, bytes]], blobs: dict[bytes, bytes]) -> None:
    links = []
    for path, (mode, oid) in entries.items():
        target = root / path
        if any(parent.is_symlink() for parent in target.parents if parent.is_relative_to(root)):
            raise EvidenceError("Git tree path crosses a symbolic link")
        target.parent.mkdir(parents=True, exist_ok=True)
        if mode == b"120000":
            link = os.fsdecode(blobs[oid])
            if Path(link).is_absolute():
                raise EvidenceError("Git tree link escapes the snapshot")
            target.symlink_to(link)
            links.append(target)
        else:
            with target.open("xb") as output:
                output.write(blobs[oid])
            target.chmod(0o700 if mode == b"100755" else 0o600)
    for link in links:
        try:
            resolved = link.resolve()
        except RuntimeError as exc:
            raise EvidenceError("Git tree contains a symbolic link loop") from exc
        if not resolved.is_relative_to(root):
            raise EvidenceError("Git tree link escapes the snapshot")


@contextmanager
def _git_tree(repo: Path, tree: str):
    if not re.fullmatch(r"[0-9a-f]{40}", tree):
        raise EvidenceError("boundary requires a full Git tree ID")
    git = ["git", "--no-replace-objects", "-C", str(repo)]
    exact = subprocess.check_output([*git, "rev-parse", f"{tree}^{{tree}}"], stderr=subprocess.PIPE, text=True).strip()
    if exact != tree:
        raise EvidenceError("boundary is not a Git tree")
    entries = _git_tree_entries(git, tree)
    blobs = _git_blob_bytes(git, list(dict.fromkeys(oid for _, oid in entries.values())))
    with tempfile.TemporaryDirectory(prefix="train-boundary-") as temp:
        root = Path(temp).resolve()
        _materialize_tree(root, entries, blobs)
        yield root


def boundary_inputs(repo: Path, tree: str) -> dict:
    with _git_tree(repo, tree) as root:
        return {"tree": tree, "paths": {contour: sorted(path.relative_to(root).as_posix()
                                                        for path in contour_input_paths(root, contour))
                                        for contour in CONTOURS}}


def _relative_input_reasons(root: Path) -> tuple[dict, dict[str, tuple[str, str]]]:
    root = root.resolve()
    result = {}
    contents = {}
    for contour, inputs in contour_input_reasons(root).items():
        records = {}
        for path, (kind, chain) in inputs.items():
            name = path.relative_to(root).as_posix()
            if name not in contents:
                if not path.is_file():
                    raise EvidenceError(f"missing fingerprint input: {name}")
                contents[name] = (path.resolve().relative_to(root).as_posix(), sha256(path.read_bytes()))
            resolved, _ = contents[name]
            record = {"kind": kind, "chain": [item.relative_to(root).as_posix() for item in chain]}
            if resolved != name:
                record["resolved_input"] = resolved
            records[name] = record
        result[contour] = records
    return result, contents


def contour_input_changes(before_root: Path, after_root: Path, changed: set[str]) -> dict:
    """Explain changed tracked inputs without serializing source bytes."""
    return compare_input_details(_relative_input_reasons(before_root), _relative_input_reasons(after_root), changed)


def tracked_input_details(repo: Path, tree: str) -> tuple[dict, dict[str, tuple[str, str]]]:
    """Read tracked memberships and effective input bytes from one Git tree."""
    with _git_tree(repo, tree) as root:
        return _relative_input_reasons(root)


def compare_input_details(previous: tuple, candidate: tuple, changed: set[str]) -> dict:
    """Compare tracked memberships and content, including unchanged aliases."""
    before, before_contents = previous
    after, after_contents = candidate
    affected = changed | {path for path in before_contents.keys() & after_contents.keys()
                          if before_contents[path][1] != after_contents[path][1]}
    deltas = {}
    for contour, old in before.items():
        new = after[contour]
        relevant = old.keys() | new.keys()
        paths = (affected & relevant) | (old.keys() ^ new.keys())
        deltas[contour] = {path: {"before": old.get(path), "after": new.get(path)} for path in sorted(paths)}
    gaps = []
    applicable_gates(changed, before, after, "local", gaps, changes=deltas)
    return {"contours": {name: deltas[name] for name in sorted(CONTOURS)},
            "real_runtime": deltas["real_runtime"], "unclassified_paths": sorted(gaps)}


def explain_inputs(repo: Path, before: str, after: str) -> dict:
    """Explain one exact tree comparison, independently of the checkout."""
    result = compare_input_details(tracked_input_details(repo, before), tracked_input_details(repo, after),
                                   changed_paths(repo, before, after))
    return {"scope": "tracked-git-inputs", "base_tree": before, "tree": after, **result}


def real_inputs(root: Path, environment_paths: list[str]) -> dict:
    ArtifactStore(root)
    config = resolved_group_environment(environment_paths)
    credentials = ("TEST_USER_LOGIN", "TEST_USER_PASSWORD", "TEST_USER_TOKEN_BASE_URL", "TEST_USER_TOKEN")
    shape = {name: bool(config.get(name)) for name in credentials}
    selected, _ = configured_manifest(json_object(MANIFEST.read_bytes()), shape)
    journal = ArtifactStore(root).path("attempts.jsonl")
    journal_before = sha256(journal.read_bytes())
    groups = real_input_snapshot(root, selected, environment_paths)
    if sha256(journal.read_bytes()) != journal_before:
        raise EvidenceError("real attempt journal changed while sampling inputs")
    return {"groups": groups, "auth": shape, "attempt_index_sha256": journal_before}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    begin_parser = commands.add_parser("begin")
    begin_parser.add_argument("root", type=Path)
    begin_parser.add_argument("generation", type=int)
    begin_parser.add_argument("--previous")
    seal_parser = commands.add_parser("seal")
    seal_parser.add_argument("root", type=Path)
    seal_parser.add_argument("generation", type=int)
    seal_parser.add_argument("plan", type=Path)
    fresh_parser = commands.add_parser("fresh")
    fresh_parser.add_argument("directory", type=Path)
    fresh_parser.add_argument("names", nargs="+")
    inputs_parser = commands.add_parser("offline-inputs")
    inputs_parser.add_argument("root", type=Path)
    inputs_parser.add_argument("contours", nargs="+")
    inputs_parser.add_argument("--image-id")
    boundary = commands.add_parser("boundary-inputs")
    boundary.add_argument("repo", type=Path)
    boundary.add_argument("tree")
    explain = commands.add_parser("explain-inputs")
    explain.add_argument("repo", type=Path)
    explain.add_argument("base_tree")
    explain.add_argument("tree")
    commands.add_parser("collect-fast")
    focus = commands.add_parser("focused-plan")
    focus.add_argument("plan", type=Path)
    real_parser = commands.add_parser("real-inputs")
    real_parser.add_argument("root", type=Path)
    real_parser.add_argument("--env-file", action="append", default=[])
    observer = commands.add_parser("observe")
    observer.add_argument("root", type=Path)
    observer.add_argument("cwd", type=Path)
    observer.add_argument("receipt")
    observer.add_argument("--output", action="append", default=[])
    observer.add_argument("--argv-json", type=Path, required=True)
    observer.add_argument("--image")
    observer.add_argument("--tree")
    observer.add_argument("--contour", choices=("default", "postgres"))
    observer.add_argument("--stdin", type=Path)
    observer.add_argument("--role", default="execution")
    args = parser.parse_args()
    try:
        if args.action == "begin":
            print(begin(args.root, args.generation, args.previous))
        elif args.action == "seal":
            plan = json_object(args.plan.read_bytes())
            print(seal(args.root, args.generation, plan["record"], plan["artifacts"]))
        elif args.action == "fresh":
            fresh_outputs(args.directory, args.names)
        elif args.action == "offline-inputs":
            print(json.dumps(offline_inputs(args.root.resolve(), args.contours, args.image_id), sort_keys=True))
        elif args.action == "boundary-inputs":
            print(json.dumps(boundary_inputs(args.repo.resolve(), args.tree), sort_keys=True))
        elif args.action == "explain-inputs":
            print(json.dumps(explain_inputs(args.repo.resolve(), args.base_tree, args.tree), sort_keys=True))
        elif args.action == "collect-fast":
            print(json.dumps(collected_fast_nodes()))
        elif args.action == "focused-plan":
            print(json.dumps(json_object(args.plan.read_bytes()), sort_keys=True))
        elif args.action == "observe":
            argv = json.loads(args.argv_json.read_bytes())
            if not isinstance(argv, list) or not all(isinstance(item, str) for item in argv):
                raise EvidenceError("invocation must be an argument array")
            return observe(args.root, args.cwd, argv, args.output, args.receipt, args.image,
                           tree=args.tree, contour=args.contour, stdin=args.stdin, role=args.role)
        else:
            env = args.env_file
            default_env = Path(__file__).resolve().parents[1] / ".env"
            if not env and default_env.is_file():
                env = [str(default_env)]
            print(json.dumps(real_inputs(args.root.resolve(), env), sort_keys=True))
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        print(str(exc) if isinstance(exc, EvidenceError) else "cannot capture handoff evidence")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
