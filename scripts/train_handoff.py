"""Verify a train handoff from exact, sealed records without running its gates."""

from __future__ import annotations

import argparse
import ast
from datetime import datetime
from functools import cache
from importlib.util import find_spec
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from scripts.capture_train_handoff import _git_tree, compare_input_details, tracked_input_details
from scripts.offline_gate_manifest import CONTOURS, MARKERS, inventory, junit_nodes, test_imports
from scripts.real_group_gate import configured_manifest
from scripts.schedule_release_probe import PAGES, live_pages, validate_receipt as validate_schedule_get_receipt
from scripts.train_handoff_core import (
    ArtifactStore, EvidenceError, ManualRequired, applicable_gates, changed_paths,
    container_command, git_blob, git_output, json_object, relative_artifact_path, run_git, sha256, verify_version,
)
from scripts.train_handoff_results import check_junit, check_offline, check_real, read_failed_real, require_success
from scripts.train_handoff_reviews import check_review_history

if find_spec("playwright"):
    from scripts.capture_visual_matrix import validate_matrix
else:
    validate_matrix = None


RUNNERS = {
    "default": ["python", "scripts/run_default_test_suite.py"],
    "postgres": ["python3", "scripts/run_isolated_test_suite.py", "--suite", "postgres"],
    "real": ["python3", "scripts/run_isolated_test_suite.py", "--aggregate"],
    "focused": ["python", "-W", "error", "-m", "pytest"],
    "owning": ["python", "-W", "error", "-m", "pytest"],
    "fast": ["python", "scripts/run_fast_test_suite.py"],
    "browser": ["python", "scripts/run_default_test_suite.py"],
    "visual": ["python", "scripts/capture_visual_matrix.py"],
    "live": ["mcp", "tools/call"],
    "shell": ["shellcheck:v0.9.0", "bash -n"],
}


def check_invocation(gate: str, record: dict) -> None:
    runner = record.get("runner")
    if gate == "real" and runner == ["python3", "scripts/run_isolated_test_suite.py", "--group"] and record.get("contour") == gate:
        return
    if gate not in RUNNERS or runner != RUNNERS[gate] or record.get("contour") != gate:
        raise EvidenceError("wrong runner invocation for required gate")


def check_snapshot(snapshot: dict, generation: int, tree: str, started: str, sealed: str | None = None) -> dict:
    try:
        at = datetime.fromisoformat(snapshot["captured_at"])
        lower = datetime.fromisoformat(started)
        if (snapshot["generation"] != generation or snapshot["tree"] != tree or at < lower
                or (sealed is not None and at > datetime.fromisoformat(sealed))
                or not isinstance(snapshot["contours"], dict)):
            raise EvidenceError("current environment snapshot does not match the candidate")
    except (KeyError, ValueError, TypeError) as exc:
        raise EvidenceError("missing, invalid or foreign environment snapshot") from exc
    return snapshot["contours"]


def _json_file(store: ArtifactStore, hashes: dict, name: str) -> dict:
    return store.json(name, hashes.get(name))


def _file(store: ArtifactStore, hashes: dict, name: str) -> Path:
    store.read(name, hashes.get(name))
    return store.path(name)


def _observation_paths(receipt: str, digests: dict) -> dict:
    """Rebase producer names from the directory that holds its sealed receipt."""
    if not isinstance(digests, dict):
        raise EvidenceError("observed artifacts must map relative names to digests")
    root = Path(receipt).parent
    paths = {}
    for name, digest in digests.items():
        path = (root / relative_artifact_path(name)).as_posix()
        if path in (receipt, receipt + ".log"):
            raise EvidenceError("observed artifact conflicts with the execution receipt or log")
        paths[path] = digest
    return paths


def _observed(store: ArtifactStore, hashes: dict, filename: str, *, role: str | None = None,
              repo: Path | None = None, tree: str | None = None, inputs: dict | None = None,
              stdin_digest: str | None = None) -> dict:
    record = _json_file(store, hashes, filename)
    if record.get("schema_version") != 1 or (role is not None and record.get("role") != role):
        raise EvidenceError("wrong execution receipt schema or role")
    argv = record.get("argv")
    if not isinstance(argv, list) or not argv or not all(isinstance(item, str) for item in argv):
        raise EvidenceError("missing observed execution arguments")
    if sha256(json.dumps(argv).encode()) != record.get("invocation_sha256"):
        raise EvidenceError("observed execution arguments disagree")
    started = datetime.fromisoformat(record["started"])
    finished = datetime.fromisoformat(record["finished"])
    if started > finished or started.tzinfo is None or finished.tzinfo is None:
        raise EvidenceError("invalid observed execution interval")
    if type(record.get("exit")) is not int:
        raise EvidenceError("missing observed process exit")
    _file(store, hashes, filename + ".log")
    if record.get("log_sha256") != hashes.get(filename + ".log"):
        raise EvidenceError("observed process log disagrees")
    if repo is not None:
        checkout = record.get("checkout", {})
        if (not isinstance(checkout, dict) or checkout != record.get("ending_checkout")
                or checkout.get("tree") != tree or checkout.get("cwd") != str(repo)):
            raise EvidenceError("observed execution checkout or tree differs")
        if not record.get("effective") or record["effective"] != record.get("ending_effective"):
            raise EvidenceError("observed effective command or mount layout differs")
    if inputs is not None and (record.get("starting_inputs") != inputs or record.get("ending_inputs") != inputs):
        raise EvidenceError("observed initial and final input fingerprints differ")
    if stdin_digest is not None and record.get("stdin_sha256") != stdin_digest:
        raise EvidenceError("observed execution consumed a different input")
    record["outputs"] = _observation_paths(filename, record["outputs"])
    record["outputs"][filename + ".log"] = record["log_sha256"]
    if "consumed_artifacts" in record:
        record["consumed_artifacts"] = _observation_paths(filename, record["consumed_artifacts"])
    return record


def _inner_argv(argv: list[str]) -> list[str]:
    _, inside = container_command(argv)
    if argv[:2] == ["docker", "compose"]:
        service = ["run", "--rm", "test"]
        inside = []
        for i in range(2, len(argv) - len(service) + 1):
            if argv[i:i + len(service)] == service:
                inside = argv[i + len(service):]
                break
    return inside


def _argv_includes(argv: list[str], runner: list[str]) -> bool:
    inside = _inner_argv(argv)
    if not inside or not runner:
        return False
    if runner[0] in ("python", "python3") and re.fullmatch(r"python(?:3(?:\.\d+)?)?", Path(inside[0]).name):
        inside = [runner[0], *inside[1:]]
    return inside[:len(runner)] == runner


def _bind_observation(store, hashes, gate, run, inputs, repo) -> dict:
    sample = inputs if gate in ("default", "postgres", "focused", "owning", "fast", "browser", "visual") else None
    producer = "default" if gate == "browser" else gate
    observed = _observed(store, hashes, run["execution"], role=f"run.{producer}", repo=repo, tree=run["tree"], inputs=sample)
    runner = run["runner"]
    default_compose = gate in ("default", "browser") and observed["argv"] == [
        "docker", "compose", "--profile", "test", "run", "--rm", "test",
    ]
    if observed["exit"] != 0 or not (_argv_includes(observed["argv"], runner) or default_compose):
        raise EvidenceError("authenticated runner did not complete successfully")
    if gate not in ("real", "live", "shell", "postgres"):
        image = inputs.get("image_id")
        if not isinstance(image, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
            raise EvidenceError("current test image identity is missing")
        if any(observed.get(name) != image for name in ("image_id", "ending_image_id")):
            raise EvidenceError("captured producer used a different test image")
    external = {"red", "collection", "attempts", "sanitization"}
    for label, item in run["files"].items():
        if label in external:
            continue
        if item not in hashes or observed["outputs"].get(item) != hashes[item]:
            raise EvidenceError("report is not a fresh output of the authenticated execution")
        store.read(item, hashes[item])
    if gate in ("default", "browser", "fast"):
        labels = ("junit",) if gate == "fast" else ("junit", "coverage", "manifest")
        paths = {str(store.path(run["files"][label])) for label in labels}
        if set(observed["effective"].get("outputs", {}).values()) != paths:
            raise EvidenceError("report does not match the effective producer output bindings")
    return observed


def _independent_collect(store, hashes, snapshot, gate, expected, inputs, repo, tree) -> None:
    source = snapshot.get("collections", {}).get(gate)
    if not isinstance(source, dict):
        raise EvidenceError(f"missing independent {gate} collection")
    recorded = _observed(store, hashes, source["execution"], role=f"collect.{gate}", repo=repo, tree=tree, inputs=inputs)
    if gate == "browser" and recorded["effective"].get("pytest_selection") != "unfiltered":
        raise EvidenceError("browser collection lacks verified effective pytest selection")
    filename = source["output"]
    image = inputs["image_id"]
    if (recorded["exit"] != 0 or recorded.get("image_id") != image
            or recorded.get("ending_image_id") != image or recorded["outputs"].get(filename) != hashes.get(filename)):
        raise EvidenceError("independent collection execution differs from the current inputs")
    if gate == "fast":
        runner = ["python", "-m", "scripts.capture_train_handoff", "collect-fast"]
    else:
        owners = sorted({node.split("::", 1)[0] for node in expected})
        marker = MARKERS["default"]
        if gate == "browser":
            marker = "browser and " + marker
            owners = ["tests/"]
        runner = ["python", "-W", "error", "-m", "pytest", "--collect-only", "-q", "-m", marker, *owners]
        if gate == "owning":
            versioned = json_object(git_blob(repo, tree, "scripts/default_node_inventory.json"))
            if inventory(expected) != {owner: versioned.get(owner) for owner in owners}:
                raise EvidenceError("owning collection does not cover the full versioned suites")
    if not _argv_includes(recorded["argv"], runner) or len(_inner_argv(recorded["argv"])) != len(runner):
        raise EvidenceError("independent collection invocation has a different or filtered selection")
    raw = store.read(filename, hashes.get(filename)).decode()
    nodes = json.loads(raw) if gate == "fast" else [line.strip() for line in raw.splitlines()
                                                   if line.startswith("tests/") and "::" in line]
    if not isinstance(nodes, list) or len(set(nodes)) != len(nodes) or sorted(nodes) != sorted(expected):
        raise EvidenceError("required nodes differ from the independently collected selection")


def _run_binding(run: dict, inputs: dict, tree: str, gate: str, *, passing: bool = True) -> None:
    check_invocation(gate, run)
    if run.get("tree") != tree and (gate not in {"default", "postgres", "real"} or run.get("reuse_for") != tree):
        raise EvidenceError("test result belongs to a different tree")
    if not inputs or run.get("inputs") != inputs or run.get("starting_inputs") != inputs:
        raise EvidenceError("missing, stale or mixed gate input fingerprints")
    if passing:
        require_success(run.get("exits"), "test")


def _browser_result(store, hashes, repo, tree, files, expected) -> int:
    inventory = json_object(git_blob(repo, tree, "scripts/default_node_inventory.json"))
    observed = junit_nodes(_file(store, hashes, files["junit"]), set(inventory))
    if not set(expected) <= set(observed):
        raise EvidenceError("browser JUnit omitted required nodes")
    return len(expected)


def _visual_result(store, hashes, files, run, snapshot) -> int:
    if validate_matrix is None:
        raise ManualRequired("visual validator requires the test environment")
    manifest_path = _file(store, hashes, files["manifest"])
    records = json.loads(manifest_path.read_bytes())
    if not isinstance(records, list) or not records or run.get("sanitized") is not True or not files.get("sanitization"):
        raise ManualRequired("visual evidence requires the complete sanitized image matrix")
    images = []
    for record in records:
        path = Path(record["path"])
        if not path.is_absolute():
            path = manifest_path.parent / path
        if not path.is_relative_to(store.root):
            raise EvidenceError("visual screenshot is outside private evidence")
        name = path.relative_to(store.root).as_posix()
        _file(store, hashes, name)
        images.append(record["sha256"])
    if (sorted(images) != sorted(snapshot.get("visual_attachments", []))
            or snapshot.get("visual_target") != hashes.get(files["manifest"])):
        raise EvidenceError("visual review attachments differ from the evidence matrix")
    sanitization = _json_file(store, hashes, files["sanitization"])
    if sanitization.get("manifest_sha256") != hashes[files["manifest"]] or sorted(sanitization.get("image_sha256", [])) != sorted(images):
        raise EvidenceError("sanitization evidence applies to a different visual matrix")
    if sanitization.get("pii_removed") is not True or not sanitization.get("reviewer"):
        raise ManualRequired("visual evidence needs a confirmed privacy check")
    validate_matrix(records, manifest_path.parent)
    return len(records)


def _live_result(store, hashes, files, snapshot, observed) -> int:
    record = _json_file(store, hashes, files["calls"])
    selected = snapshot["expected"].get("live")
    stand = snapshot.get("live_stand")
    if not selected or stand not in ("api-key", "bearer") or record.get("stand") != stand:
        raise ManualRequired("live evidence lacks the preselected stand or tool scope")
    tools = record.get("tools")
    if not isinstance(tools, dict) or set(tools) != set(selected):
        raise ManualRequired("live evidence omitted a changed MCP tool")
    argv = _inner_argv(observed["argv"])
    stands = [value for flag, value in zip(argv, argv[1:]) if flag == "--stand"]
    observed_tools = [value for flag, value in zip(argv, argv[1:]) if flag == "--tool"]
    if stands != [stand] or sorted(observed_tools) != sorted(selected):
        raise ManualRequired("live execution does not authenticate the stand and exact call selection")
    for tool in tools.values():
        status = tool.get("status")
        if type(status) is not int or not 100 <= status <= 599:
            raise ManualRequired("live evidence lacks an HTTP response code")
        body = tool.get("body")
        if not body or observed["outputs"].get(body) != hashes.get(body) or not store.read(body, hashes.get(body)):
            raise ManualRequired("live evidence lacks the recorded HTTP response body")
    return len(tools)


def _focused_red(store, hashes, run, snapshot, observed, inputs) -> None:
    plan = _json_file(store, hashes, snapshot["focused_plan"])
    pinned = _observed(store, hashes, snapshot["focus_plan_execution"], role="plan.focused")
    cases = plan["controls"]
    references = run["files"].get("red", {})
    if not isinstance(references, dict) or set(references) != set(cases):
        raise EvidenceError("focused red receipts omit an independently planned control")
    for control, case in cases.items():
        expected = set(case["nodes"])
        all_failed = set()
        for name in references[control]:
            red = _observed(store, hashes, name, role="run.focused-red", repo=Path(case["red_cwd"]),
                            tree=case["red_tree"], inputs=case["red_inputs"])
            raw = store.read(name + ".log", hashes.get(name + ".log")).decode()
            errors = {node: reason for line in raw.splitlines() if line.startswith("FAILED ")
                      for node, _, reason in (line.removeprefix("FAILED ").partition(" - "),)}
            failed = set(errors)
            if (red["exit"] != 1 or not _argv_includes(red["argv"], RUNNERS["focused"]) or not failed
                    or not failed <= expected or all_failed & failed or red.get("image_id") != inputs["image_id"]
                    or red.get("ending_image_id") != inputs["image_id"]
                    or datetime.fromisoformat(pinned["finished"]) > datetime.fromisoformat(red["started"])
                    or datetime.fromisoformat(red["finished"]) > datetime.fromisoformat(observed["started"])
                    or any(not case["reasons"].get(node) or case["reasons"][node] not in errors[node] for node in failed)):
                raise EvidenceError("focused red differs from its planned failures, version or run order")
            all_failed.update(failed)
        if all_failed != expected:
            raise EvidenceError("focused red receipts did not fail all nodes assigned to their control")


def _accept_upstream_offline(store, hashes, repo, tree, snapshot, live_result, proof, current_started,
                             incident_error) -> None:
    if not isinstance(proof, dict):
        raise EvidenceError("failed live group lacks a verified upstream disposition")
    link = proof.get("bug_report")
    if not isinstance(link, str):
        raise EvidenceError("upstream failure lacks a valid bug report link")
    url = urlsplit(link)
    if (url.scheme != "https" or not url.hostname or url.username is not None
            or url.query or url.fragment or not url.path.strip("/")
            or any(char.isspace() for char in link)):
        raise EvidenceError("upstream failure lacks a valid bug report link")
    live_result["bug_report"] = link
    if incident_error is not None:
        raise incident_error
    if live_result.get("execution_error_nodes"):
        raise EvidenceError("pytest setup or teardown errors cannot receive offline acceptance")
    if proof.get("outcome") != "upstream_failure_verified":
        raise EvidenceError("failed live group lacks a verified upstream disposition")
    live_result["cause"] = proof["outcome"]
    if (proof.get("write") not in {"not_applicable", "not_started", "no_effect_verified"}
            and (proof.get("write"), proof.get("restoration")) != ("effect_verified", "verified")):
        raise EvidenceError("upstream failure lacks a safe write and restoration outcome")
    failed = proof.get("failed_nodes")
    if not isinstance(failed, list) or sorted(failed) != live_result["failed_nodes"]:
        raise EvidenceError("approved upstream failure differs from the observed failed nodes")
    labels = ("upstream_receipt", "contract", "error_handling", "safety", "offline_execution", "offline_junit")
    names = {proof[label] for label in labels}
    approved = proof["artifacts"]
    if (len(names) != len(labels) or set(approved) != names
            or any(hashes.get(name) != approved[name] or not store.read(name, hashes[name]).strip() for name in names)):
        raise EvidenceError("offline acceptance has missing or substituted supporting evidence")
    nodes = proof["offline_nodes"]
    if (not isinstance(nodes, list) or not nodes
            or any(not isinstance(node, str) or not node.startswith("tests/") or "::" not in node for node in nodes)
            or len(set(nodes)) != len(nodes)):
        raise EvidenceError("offline acceptance lacks an exact local node selection")
    _check_environment_observations(store, hashes, snapshot, {"default"}, current_started)
    inputs = snapshot["contours"]["default"]
    image = inputs["image_id"]
    filename = proof["offline_junit"]
    junit = _file(store, hashes, filename)
    observed = _observed(store, hashes, proof["offline_execution"], role="run.upstream-offline",
                         repo=repo, tree=tree, inputs=inputs)
    runner = ["python", "-W", "error", "-m", "pytest", "-q", "-m", MARKERS["default"],
              f"--junitxml=/evidence/{junit.name}", *nodes]
    argv = ["docker", "run", "--rm", "--network", "none", "-v", f"{repo}:/app:ro",
            "-v", f"{junit.parent}:/evidence", "-w", "/app", image, *runner]
    if (observed["exit"] != 0 or observed["outputs"].get(filename) != hashes[filename]
            or observed.get("image_id") != image or observed.get("ending_image_id") != image
            or observed["argv"] != argv):
        raise EvidenceError("offline acceptance execution is unsuccessful or unbound")
    check_junit(junit, nodes, strict=True)
    live_result["offline_acceptance"] = "verified"


def _verify_upstream_groups(store, hashes, repo, tree, snapshot, upstream, live_outcomes,
                            current_started, incident_error) -> None:
    failures = []
    for result in live_outcomes:
        if result["live_outcome"] != "failed":
            continue
        try:
            _accept_upstream_offline(store, hashes, repo, tree, snapshot, result,
                                     upstream.get(result["group"]), current_started, incident_error)
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            failure = exc if isinstance(exc, EvidenceError) else EvidenceError(
                "upstream offline acceptance evidence is incomplete or invalid"
            )
            result["offline_reason"] = str(failure)
            failures.append(failure)
    if incident_error is not None:
        raise incident_error
    if failures:
        raise next((failure for failure in failures if not isinstance(failure, ManualRequired)), failures[0])


def _observed_real_group(store, hashes, repo, run, group, attempts_root, directory, active_args, scoped_real):
    entry = run.get("group_executions", {}).get(group)
    if not entry or directory is None:
        raise EvidenceError("missing authenticated real group invocation")
    process = _observed(store, hashes, entry, role="run.real-group", repo=repo, tree=run["tree"])
    runner = ["python3", "scripts/run_isolated_test_suite.py", "--group", group]
    attempt = attempts_root / directory
    children = [(attempt / name).as_posix() for name in (
        "shard.json", "summary.json", "cleanup.log", f"{group}.xml", f"{group}.outcome.json",
    )]
    if (process["exit"] not in ((0, 1) if scoped_real else (0,))
            or not _argv_includes(process["argv"], runner)
            or _inner_argv(process["argv"])[len(runner):] != active_args
            or any(name not in hashes or process["outputs"].get(name) != hashes[name] for name in children)):
        raise EvidenceError("observed real group does not bind the exact latest shard and its results")
    return process["exit"], {name: hashes[name] for name in children}


def _verify_test_result(store, hashes, repo, gate, run, snapshot, tree, *, scoped_real=False,
                        upstream=None, live_outcomes=None, current_started=None, incident_error=None) -> int:
    inputs = snapshot["contours"].get(gate if gate in ("default", "postgres", "real") else "default")
    _run_binding(run, inputs, tree, gate, passing=not scoped_real)
    if scoped_real and run["runner"] != ["python3", "scripts/run_isolated_test_suite.py", "--group"]:
        raise EvidenceError("release real requires scoped group receipts")
    partial_real = gate == "real" and (scoped_real or set(snapshot["real_groups"]) != set(inputs["groups"]))
    observed = _bind_observation(store, hashes, gate, run, inputs, repo) if gate != "shell" and not partial_real else None
    files = run["files"]
    if gate in ("default", "postgres"):
        inventory = json_object(git_blob(repo, tree, f"scripts/{gate}_node_inventory.json"))
        if gate == "postgres":
            require_success(run["exits"], "cleanup")
            summary = _json_file(store, hashes, files["summary"])
            if summary.get("test_image_id") != inputs.get("image_id") or not inputs.get("image_id"):
                raise EvidenceError("native PostgreSQL execution used a different image")
        else:
            summary = None
        return check_offline(
            gate, inventory, _json_file(store, hashes, files["manifest"]),
            _file(store, hashes, files["junit"]), inputs["fingerprint"],
            coverage=_file(store, hashes, files["coverage"]) if gate == "default" else None,
            summary=summary,
            cleanup=_file(store, hashes, files["cleanup"]) if gate == "postgres" else None,
        )
    if gate == "real":
        require_success(run["exits"], "collection", "cleanup")
        manifest = json_object(git_blob(repo, tree, "scripts/real_group_manifest.json"))
        if snapshot.get("real_attempts") != files["attempts"]:
            raise EvidenceError("real aggregate is not linked to the scope's current attempt journal")
        if inputs.get("attempt_index_sha256") != hashes.get(files["attempts"]):
            raise EvidenceError("real aggregate points to an earlier attempt index")
        active_root = store.path(files["attempts"]).parent
        active_args = [*snapshot["real_config_args"], "--evidence-dir", str(active_root)]
        collected = _observed(store, hashes, run["collection_execution"], role="collect.real", repo=repo, tree=tree)
        collector = ["python3", "scripts/run_isolated_test_suite.py", "--validate-manifest"]
        expected_args = [*snapshot["real_config_args"], "--evidence-dir", str(store.path(files["collection"]).parent)]
        if (collected["exit"] != 0 or not _argv_includes(collected["argv"], collector)
                or _inner_argv(collected["argv"])[len(collector):] != expected_args):
            raise EvidenceError("real manifest lacks authenticated collection")
        if collected["outputs"].get(files["collection"]) != hashes.get(files["collection"]):
            raise EvidenceError("real collection differs from the observed output")
        groups = snapshot.get("real_groups")
        journal = store.read(files["attempts"], hashes.get(files["attempts"])).splitlines()
        latest = {item["group"]: item["directory"] for line in journal if (item := json.loads(line))}
        consumed = {files["attempts"]: hashes[files["attempts"]]}
        references = {"attempts_path": files["attempts"], "collection_path": files["collection"]}
        count = 0
        failed_groups = []
        group_error = None
        for group in groups:
            try:
                process_exit, outputs = _observed_real_group(
                    store, hashes, repo, run, group, Path(files["attempts"]).parent,
                    latest.get(group), active_args, scoped_real,
                )
                if not scoped_real:
                    consumed.update(outputs)
                elif process_exit == 1:
                    failed_groups.append(group)
                    live_outcomes.append(read_failed_real(store, hashes, manifest, inputs["groups"], inputs["auth"],
                                                          **references, group=group))
                else:
                    count += check_real(store, hashes, manifest, inputs["groups"], inputs["auth"], None,
                                        **references, required_group=group)
                    live_outcomes.append({"group": group, "live_outcome": "passed", "live_exit": 0, "failed_nodes": []})
            except (KeyError, TypeError, AttributeError, ValueError, OSError) as exc:
                if not scoped_real:
                    raise
                if group_error is None:
                    reason = str(exc) if isinstance(exc, EvidenceError) else "missing or invalid scoped real group evidence"
                    group_error = EvidenceError(f"{group}: {reason}")
        if partial_real:
            if scoped_real:
                declared_exit = run["exits"].get("test")
                if group_error is None and (type(declared_exit) is not int or declared_exit != int(bool(failed_groups))):
                    raise EvidenceError("real run exit differs from the observed group exits")
                if not isinstance(upstream, dict):
                    upstream = {}
                    incident_error = incident_error or EvidenceError("invalid upstream decisions by group")
                if set(upstream) - set(groups):
                    incident_error = incident_error or EvidenceError("upstream decisions do not match the affected scope")
                _verify_upstream_groups(store, hashes, repo, tree, snapshot, upstream, live_outcomes,
                                        current_started, incident_error)
                if group_error is not None:
                    raise group_error
                return count + sum(len(manifest["groups"][group]) for group in failed_groups)
            return sum(check_real(store, hashes, manifest, inputs["groups"], inputs["auth"], None,
                                  **references, required_group=group) for group in groups)
        if not _argv_includes(observed["argv"], RUNNERS["real"]) or _inner_argv(observed["argv"])[len(RUNNERS["real"]):] != active_args:
            raise EvidenceError("real aggregate invocation used a different configured evidence root")
        if observed.get("consumed_artifacts") != consumed:
            raise EvidenceError("real aggregate did not consume the authenticated latest shard results")
        return check_real(store, hashes, manifest, inputs["groups"], inputs["auth"], files["aggregate"],
                          attempts_path=files["attempts"], collection_path=files["collection"])
    if gate == "shell":
        require_success(run["exits"], "shellcheck", "bash")
        if run.get("selection") != snapshot["expected"].get(gate) or not run.get("selection"):
            raise EvidenceError("ShellCheck and syntax suite differ from the expected files")
        checked = {"shellcheck": [], "bash": []}
        for step in checked:
            for name in files[step]:
                receipt = _observed(store, hashes, name, role=f"run.shell.{step}", repo=repo, tree=tree)
                if receipt["exit"] != 0 or receipt.get("checkout", {}).get("tree") != tree:
                    raise EvidenceError("wrong authenticated shell check invocation")
                if step == "shellcheck":
                    image, inner = container_command(receipt["argv"])
                    if image != "koalaman/shellcheck:v0.9.0" or inner[:1] != ["--severity=warning"]:
                        raise EvidenceError("wrong ShellCheck image or mode")
                    checked[step].extend(inner[1:])
                elif receipt["argv"][:2] == ["bash", "-n"] and len(receipt["argv"]) == 3:
                    checked[step].append(receipt["argv"][2])
                else:
                    raise EvidenceError("wrong Bash syntax invocation")
        if any(sorted(scripts) != sorted(run["selection"]) for scripts in checked.values()):
            raise EvidenceError("observed shell checks omitted required files")
        return len(run["selection"])
    if gate == "visual":
        return _visual_result(store, hashes, files, run, snapshot)
    if gate == "live":
        return _live_result(store, hashes, files, snapshot, observed)
    expected = snapshot["expected"].get(gate)
    if not isinstance(expected, list) or not expected or any(not isinstance(node, str) for node in expected):
        raise ManualRequired(f"missing authoritative {gate} node selection")
    if gate == "browser":
        _independent_collect(store, hashes, snapshot, gate, expected, inputs, repo, tree)
        if files.get("collection") != snapshot["collections"][gate]["output"]:
            raise EvidenceError("browser report is not linked to its independent collection")
        return _browser_result(store, hashes, repo, tree, files, expected)
    if gate in ("focused", "owning") and run.get("selection") != expected:
        raise EvidenceError("recorded invocation omitted required nodes")
    if gate == "focused":
        _focused_red(store, hashes, run, snapshot, observed, inputs)
    else:
        _independent_collect(store, hashes, snapshot, gate, expected, inputs, repo, tree)
    return check_junit(_file(store, hashes, files["junit"]), expected)


def _tracked_paths(details) -> dict:
    reasons, _ = details
    return {contour: sorted(reasons[contour]) for contour in CONTOURS}


def _check_stage_boundaries(repo, windows, stages, base, head, tree, store, hashes, details) -> None:
    if [window.get("stage") for window in windows] != stages or len(stages) != len(set(stages)):
        raise EvidenceError("stage boundaries omit, repeat or reorder an expected stage")
    lower = base
    previous_inputs = None
    for window in windows:
        if window.get("base") != lower or not re.fullmatch(r"[0-9a-f]{40}", window.get("tree", "")):
            raise EvidenceError("stage boundary base or tree disagrees")
        if previous_inputs is not None and window.get("before") != previous_inputs:
            raise EvidenceError("adjacent stages disagree on their shared input boundary")
        previous_inputs = window.get("after")
        base_tree = git_output(repo, "rev-parse", f"{lower}^{{tree}}")
        for side, identity in (("before", base_tree), ("after", window["tree"])):
            entry = window[f"boundary_{side}"]
            receipt = _observed(store, hashes, entry, role="inputs.boundary")
            observer = ["python", "-m", "scripts.capture_train_handoff", "boundary-inputs"]
            if receipt["exit"] != 0 or not _argv_includes(receipt["argv"], observer) or receipt["argv"][-1] != identity:
                raise EvidenceError("Git boundary membership was not independently captured")
            proof = _json_file(store, hashes, entry + ".log")
            if (proof.get("tree") != identity or proof.get("paths") != window.get(side)
                    or proof["paths"] != _tracked_paths(details(identity))):
                raise EvidenceError("contour membership proof disagrees with stage Git boundary")
        upper = window.get("head")
        if upper is None:
            if window is not windows[-1] or head is not None:
                raise EvidenceError("unfinished stage in candidate history")
            break
        if not isinstance(upper, str) or not re.fullmatch(r"[0-9a-f]{40}", upper) or upper == lower:
            raise EvidenceError("invalid or empty stage range")
        git_output(repo, "merge-base", "--is-ancestor", lower, upper)
        if git_output(repo, "rev-parse", f"{upper}^{{tree}}") != window["tree"]:
            raise EvidenceError("stage commit does not contain its verified tree")
        if head is not None:
            git_output(repo, "merge-base", "--is-ancestor", upper, head)
        lower = upper
    if not windows or windows[-1]["tree"] != tree or windows[-1].get("head") != head:
        raise EvidenceError("stage chain does not end at the candidate")


def _review_content(repo, kind: str, target: dict, base: str, tree: str) -> list[str]:
    if kind == "prd":
        path = target["path"]
        content = git_blob(repo, tree, path)
        if target["target"] != sha256(content) or target["files"] != [path]:
            raise EvidenceError("PRD review is for another document version")
        return [f"=== {path} ===\n" + content.decode()]
    if kind == "visual":
        return []
    paths = sorted(changed_paths(repo, base, tree))
    if sorted(target["files"]) != paths:
        raise EvidenceError("reviewed file list does not cover the complete Git range")
    fragments = []
    for path in paths:
        diff = run_git(repo, "--no-replace-objects", "-c", "core.quotepath=false", "diff", "--no-ext-diff",
                       "--no-textconv", "--binary", "--no-full-index", base, tree, "--", path)
        if diff.returncode or not diff.stdout:
            raise EvidenceError("Git could not reproduce the reviewed material")
        fragments.append(f"=== {path} ===\n" + diff.stdout)
    return fragments


def _check_committed_prompt(repo, base, head, prompt) -> None:
    if not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head):
        raise EvidenceError("invalid reviewed commit identity")
    if git_output(repo, "--no-replace-objects", "rev-parse", "--verify", f"{head}^{{commit}}") != head:
        raise EvidenceError("reviewed object is not the expected commit")
    git_output(repo, "--no-replace-objects", "merge-base", "--is-ancestor", base, head)
    tree = git_output(repo, "--no-replace-objects", "rev-parse", f"{head}^{{tree}}")
    subject = f"Exact committed candidate {head}, tree {tree}, trusted base {base}."
    if [line for line in prompt.splitlines() if line.startswith("Exact committed candidate ")] != [subject]:
        raise EvidenceError("delivered committed range differs from the review identity")


def _review_transcript(store, hashes, attempt, prompt, result) -> datetime | None:
    metadata = store.read(attempt["metadata"], hashes.get(attempt["metadata"])).decode()
    fields = dict(line.split("=", 1) for line in metadata.splitlines() if "=" in line)
    if (fields.get("model") != attempt["model"] or fields.get("exit") != str(attempt["exit"])
            or fields.get("validator_exit") != str(attempt["validator_exit"])):
        raise EvidenceError("review launcher metadata differs from the journal")
    execution, validation = attempt.get("execution"), attempt.get("validation_execution")
    process = None
    if execution:
        process = _observed(store, hashes, execution, role=f"review.{attempt['role']}", stdin_digest=sha256(prompt.encode()))
        argv = process["argv"]
        if (argv[:2] != ["codex", "exec"] or "-m" not in argv or argv[argv.index("-m") + 1] != attempt["model"]
                or attempt["transcript"] != execution + ".log" or process["exit"] != attempt["exit"]
                or any(datetime.fromisoformat(process[field]) != datetime.fromisoformat(attempt[field])
                       for field in ("started", "finished"))):
            raise EvidenceError("review process does not authenticate the journal invocation, exit and times")
        target = attempt.get("result_file")
        if target and process["outputs"].get(target) != hashes.get(target):
            raise EvidenceError("review process does not authenticate the result")
        native = store.read(attempt["transcript"], hashes.get(attempt["transcript"])).decode()
        session = re.search(r"^session id: (.*)$", native.partition("\nuser\n")[0], re.M)
        actual_session = session[1] if session else "execution:" + hashes[execution]
        if attempt.get("session") != actual_session:
            raise EvidenceError("review session differs from the observed transcript")
    if attempt["exit"]:
        return datetime.fromisoformat(process["finished"]) if process and not validation and attempt["validator_exit"] else None
    verified = None
    if process is not None and validation:
        result_file = attempt.get("result_file")
        validator_input = attempt.get("validator_input", result_file)
        verified = _observed(store, hashes, validation, role=f"validate.{attempt['role']}", stdin_digest=hashes[validator_input])
        expected = ["python3", "scripts/validate_review_result.py", "--plain"]
        if (not _argv_includes(verified["argv"], expected) or len(_inner_argv(verified["argv"])) != len(expected)
                or verified["exit"] != attempt["validator_exit"] or attempt["validation"] != validation + ".log"
                or datetime.fromisoformat(verified["started"]) < datetime.fromisoformat(process["finished"])):
            raise EvidenceError("validator invocation, exit or time differs from the review evidence")
        if attempt["role"] == "astra":
            if hashes[validator_input] != hashes.get(result_file):
                raise EvidenceError("validator consumed a different Astra result")
        else:
            delivered = result if result is not None else _json_file(store, hashes, result_file)
            paired = _json_file(store, hashes, validator_input)
            if "findings" not in delivered or paired != {"findings": delivered["findings"]}:
                raise EvidenceError("validator consumed different findings")
    if attempt["validator_exit"]:
        return datetime.fromisoformat(verified["finished"]) if verified else None
    transcript = store.read(attempt["transcript"], hashes.get(attempt["transcript"])).decode()
    header, separator, body = transcript.partition("\nuser\n")
    if (not separator or f"OpenAI Codex v{attempt['cli']}" not in header.splitlines()
            or f"model: {attempt['model']}" not in header.splitlines()
            or f"session id: {attempt['session']}" not in header.splitlines()
            or not body.startswith(prompt.rstrip("\n") + "\n")):
        raise EvidenceError("review transcript does not authenticate the reviewer or delivered prompt")
    if attempt["role"] != "astra" and "reasoning effort: low" not in header.splitlines():
        raise EvidenceError("review transcript does not authenticate Spark reasoning mode")
    try:
        final = body.rsplit("\ncodex\n", 1)[1].split("\ntokens used\n", 1)[0].strip()
        if json.loads(final) != result:
            raise ValueError("different result")
    except (IndexError, ValueError) as exc:
        raise EvidenceError("review transcript does not authenticate the final verdict") from exc
    validated = _json_file(store, hashes, attempt["validation"])
    if validated != {"findings": result["findings"]}:
        raise EvidenceError("recorded validator output differs from the verdict")
    if verified is None:
        return None
    return datetime.fromisoformat(verified["finished"])


def _review_attachments(store, hashes, attempt, target, prompt) -> None:
    if not attempt.get("execution"):
        raise ManualRequired("visual review lacks an observed attachment delivery")
    process = _observed(store, hashes, attempt["execution"], role=f"review.{attempt['role']}")
    argv = process["argv"]
    if (argv[:2] != ["codex", "exec"] or "-m" not in argv or argv[argv.index("-m") + 1] != attempt["model"]
            or process.get("stdin_sha256") != sha256(prompt.encode())):
        raise EvidenceError("visual review invocation differs from its recorded subject")
    attachments = []
    for option, value in zip(argv, argv[1:]):
        if option not in ("-i", "--image"):
            continue
        for selected in value.split(","):
            path = Path(selected)
            if not path.is_absolute() or not path.is_relative_to(store.root):
                raise EvidenceError("visual attachment is outside authenticated evidence")
            name = path.relative_to(store.root).as_posix()
            _file(store, hashes, name)
            if process.get("attachments", {}).get(selected) != hashes[name]:
                raise EvidenceError("reviewer received different attachment bytes")
            attachments.append(hashes[name])
    if sorted(attachments) != sorted(target["attachments"]):
        raise EvidenceError("observed reviewer attachment set differs from the visual matrix")


def _check_reviews(repo, store, checkpoint, targets, prefix, required, base, tree) -> list:
    hashes = checkpoint["files"]
    verdicts = []
    for kind in sorted(required):
        target = targets.get(kind)
        if not isinstance(target, dict):
            raise EvidenceError(f"missing {kind} reviewed object")
        material = _review_content(repo, kind, target, base, tree)
        exception = target.get("spark_exception")
        if exception and (not isinstance(exception, str) or exception not in git_blob(repo, tree, "AssumptionLog.md").decode()):
            raise EvidenceError("Spark budget exception lacks the logged rationale")
        closure = target.get("approved_closure")
        retained = closure.get("retained_astra_target") if isinstance(closure, dict) else None
        history = []
        report_attempts = []
        proof = []
        executed = set()
        for attempt in checkpoint["review_journal"].get(f"{prefix}:{kind}", []):
            for name in (attempt.get("execution"), attempt.get("validation_execution")):
                if name:
                    digest = hashes[name]
                    if digest in executed:
                        raise EvidenceError("one observed review execution is counted more than once")
                    executed.add(digest)
            prompt = store.read(attempt["prompt"], hashes.get(attempt["prompt"])).decode()
            if any(f"=== {path} ===" not in prompt for path in attempt["files"]):
                raise EvidenceError("review prompt lacks the stated object files")
            if kind == "committed":
                _check_committed_prompt(repo, base, attempt.get("target"), prompt)
            if attempt.get("target") == target["target"]:
                if any(fragment not in prompt for fragment in material):
                    raise EvidenceError("review prompt differs from the complete reviewed material")
                if kind == "visual" and attempt.get("role") in ("astra", "closure"):
                    _review_attachments(store, hashes, attempt, target, prompt)
            elif kind == "committed":
                historical = _review_content(repo, kind, attempt, base, attempt["target"])
                if any(fragment not in prompt for fragment in historical):
                    raise EvidenceError("historical commit review differs from the complete reviewed material")
            elif retained and attempt.get("target") == retained and attempt.get("role") == "astra":
                historical = {**target, "target": retained, "files": attempt["files"]}
                version = attempt.get("object_tree")
                if not isinstance(version, str) or not re.fullmatch(r"[0-9a-f]{40}", version):
                    raise EvidenceError("retained review lacks its historical Git tree")
                if kind == "working" and version != retained:
                    raise EvidenceError("retained working verdict points to a different historical tree")
                if any(fragment not in prompt for fragment in _review_content(repo, kind, historical, base, version)):
                    raise EvidenceError("retained verdict did not review its complete historical material")
            result_path = attempt.get("result_file")
            result = _json_file(store, hashes, result_path) if result_path and not attempt["validator_exit"] else None
            if result_path and attempt["validator_exit"]:
                store.read(result_path, hashes.get(result_path))
            observed = _review_transcript(store, hashes, attempt, prompt, result)
            proof.append(observed is not None)
            if attempt["role"] == "astra":
                report_attempts.append({"ordinal": attempt["ordinal"], "target": attempt["target"],
                                        "exit": attempt["exit"], "validator_exit": attempt["validator_exit"],
                                        "findings": None if result is None else result["findings"]})
            history.append({**attempt, "result": result, "accepted_at": observed.isoformat() if observed else None})
        if closure is not None:
            if (kind == "committed" or not closure.get("rationale")
                    or closure["rationale"] not in git_blob(repo, tree, "AssumptionLog.md").decode()):
                raise EvidenceError("closure has no applicable logged rationale")
            retained_target = closure["retained_astra_target"]
        else:
            retained_target = None
        findings = check_review_history(kind, history, target, retained_target=retained_target)
        disposition = target.get("dispositions", {})
        if any(finding["severity"] in ("critical", "high") for item in report_attempts for finding in (item["findings"] or ())):
            recorded = set(git_blob(repo, tree, "AssumptionLog.md").decode().splitlines())
            for item in report_attempts:
                for finding in item["findings"] or ():
                    if finding["severity"] not in ("critical", "high"):
                        continue
                    identity = sha256(json.dumps([item["ordinal"], item["target"], finding], sort_keys=True).encode())
                    note = disposition.get(identity)
                    if not isinstance(note, str) or not note.strip() or f"- Review finding {identity} — {note}" not in recorded:
                        proof.append(False)
        public_attempts = [{"ordinal": item["ordinal"], "target": item["target"], "exit": item["exit"],
                            "validator_exit": item["validator_exit"],
                            "finding_count": None if item["findings"] is None else len(item["findings"])}
                           for item in report_attempts]
        verdicts.append({"gate": f"{prefix}:{kind}", "findings": len(findings), "astra_attempts": public_attempts,
                         "status": "verified" if proof and all(proof) else "manual-required"})
        if retained_target:
            verdicts[-1]["retained_astra_target"] = retained_target
    return verdicts


def _check_environment_observations(store, hashes, snapshot, gates, current_started) -> None:
    contours = gates & {"default", "postgres", "real"}
    if gates - {"postgres", "real"}:
        contours.add("default")
    for contour in contours:
        receipt = snapshot.get("observations", {}).get(contour)
        if not receipt:
            raise EvidenceError("missing authenticated current environment observation")
        record = _observed(store, hashes, receipt, role=f"inputs.{contour}")
        command = "real-inputs" if contour == "real" else "offline-inputs"
        observer = ["python", "-m", "scripts.capture_train_handoff", command]
        if (record["exit"] != 0 or not _argv_includes(record["argv"], observer)
                or datetime.fromisoformat(record["finished"]) > datetime.fromisoformat(snapshot["captured_at"])):
            raise EvidenceError("environment observation did not establish the current inputs")
        if current_started and datetime.fromisoformat(record["started"]) < datetime.fromisoformat(current_started):
            raise EvidenceError("environment observation predates the current checkpoint")
        if record.get("checkout", {}).get("tree") != snapshot["tree"] or record["checkout"] != record.get("ending_checkout"):
            raise EvidenceError("environment observation was taken from another tree")
        captured = _json_file(store, hashes, receipt + ".log")
        expected = snapshot["contours"].get(contour)
        if contour == "real":
            attempts = store.path(snapshot["real_attempts"])
            if Path(_inner_argv(record["argv"])[4]).resolve() != attempts.parent:
                raise EvidenceError("real inputs were sampled from a different active root")
            if _inner_argv(record["argv"])[5:] != snapshot["real_config_args"]:
                raise EvidenceError("real inputs used a different configuration selection")
        if contour != "real":
            captured = captured.get(contour)
            if (not isinstance(captured, dict) or captured.get("image_id") != record.get("image_id")
                    or record.get("image_id") != record.get("ending_image_id")):
                raise EvidenceError("sampled offline inputs came from another image")
        if captured != expected:
            raise EvidenceError("snapshot inputs differ from the observed environment")


def _changed_tool_names(repo: Path, base: str, tree: str, paths: set) -> set[str]:
    names = set()
    for path in sorted(path for path in paths if path.startswith("tools/") and path.endswith(".py")):
        try:
            source = ast.parse(git_blob(repo, tree, path))
        except (EvidenceError, SyntaxError) as exc:
            raise ManualRequired("live tool scope requires the existing change review") from exc
        selection = run_git(repo, "diff", "--unified=0", base, tree, "--", path)
        hunks = re.findall(r"^@@ [^ ]+ \+(\d+)(?:,(\d+))? @@", selection.stdout, re.M)
        if not hunks:
            raise ManualRequired("live scope includes indirect changes and needs a manual selection")
        tools = []
        for node in ast.walk(source):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decor in node.decorator_list:
                decorator = decor.func if isinstance(decor, ast.Call) else decor
                if isinstance(decorator, ast.Attribute) and decorator.attr == "tool":
                    tools.append((decor.lineno, node.end_lineno, node.name))
        for start, count in hunks:
            last = int(start) + max(0, int(count or 1) - 1)
            matched = {name for low, high, name in tools if low <= int(start) <= last <= high}
            if not matched:
                raise ManualRequired("live scope includes shared or removed code and needs a manual selection")
            names.update(matched)
    return names


def check_need_deploy(repo: Path, base: str, tree: str, intent: bool) -> bool:
    classifier = git_blob(repo, base, "scripts/deploy_scope_check.sh")
    paths = changed_paths(repo, base, tree)
    selected = subprocess.run(
        ["bash", "--noprofile", "--norc", "-c", classifier.decode()],
        input=b"".join(path.encode() + b"\0" for path in sorted(paths)),
        env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}, capture_output=True, check=False,
    )
    if selected.returncode != 0 or selected.stdout not in (b"true\n", b"false\n"):
        raise EvidenceError("trusted deployment classifier did not return a decision")
    result = selected.stdout == b"true\n"
    if type(intent) is not bool or intent != result:
        raise EvidenceError("need_deploy differs from the trusted candidate diff classifier")
    return result


def _real_group_paths(repo, identity, manifest) -> dict[str, set[str]]:
    with _git_tree(repo, identity) as root:
        result = {}
        for group, nodes in manifest["groups"].items():
            paths = {root / node.split("::", 1)[0] for node in nodes}
            paths.update(root / name for name in manifest["shared_helpers"])
            pending = list(paths)
            while pending:
                path = pending.pop()
                if not path.is_file() or not path.resolve().is_relative_to(root):
                    raise EvidenceError("real group has an unverified input")
                dependencies = test_imports(root, path) - paths if path.suffix == ".py" else set()
                pending.extend(dependencies)
                paths.update(dependencies)
            result[group] = {path.relative_to(root).as_posix() for path in paths}
        return result


def release_real_groups(repo, base_tree, tree, changes) -> list[str]:
    path = "scripts/real_group_manifest.json"
    previous = json_object(git_blob(repo, base_tree, path))
    candidate = json_object(git_blob(repo, tree, path))
    groups = candidate["groups"]
    if previous["groups"].keys() - groups.keys() or any(
        set(nodes) - set(groups[group]) for group, nodes in previous["groups"].items()
    ):
        raise EvidenceError("release real inventory removed previously required nodes")
    if previous != candidate or changes["real_runtime"]:
        return sorted(groups)
    affected = set(changes["real"])
    if not affected:
        return []
    before = _real_group_paths(repo, base_tree, previous)
    after = _real_group_paths(repo, tree, candidate)
    inputs = {group: before[group] | after[group] for group in groups}
    unclassified = affected - set().union(*inputs.values())
    if unclassified:
        raise EvidenceError("release real impact includes unclassified dependencies")
    return sorted(group for group in inputs if inputs[group] & affected)

def release_real_scope(groups: list[str], incidents: dict, independent: dict) -> list[str]:
    for identifier, incident in incidents.items():
        state = incident.get("write")
        if state not in {"unknown", "not_applicable", "not_started", "no_effect_verified", "effect_verified"}:
            raise EvidenceError("missing or invalid incident write outcome")
        if state == "unknown":
            allowed = set(independent.get(identifier, ())) - {incident.get("group", identifier)}
            if set(groups) - allowed:
                raise EvidenceError("unknown write outcome intersects the required real scope")
    return groups


def _check_release_incidents(
    store, hashes, final, base, head, tree, groups, trusted_digest,
) -> tuple[object, EvidenceError | None]:
    if not groups:
        return {}, None
    name = final.get("real_assessment")
    if not trusted_digest or not name:
        raise ManualRequired("current real incident and resource assessment requires curator confirmation")
    if hashes.get(name) != trusted_digest:
        raise EvidenceError("real assessment differs from the independently confirmed digest")
    assessment = _json_file(store, hashes, name)
    if (assessment.get("base"), assessment.get("head"), assessment.get("tree")) != (base, head, tree):
        raise EvidenceError("real assessment belongs to another base or candidate")
    snapshot = _json_file(store, hashes, final["snapshot"])
    if assessment.get("inputs") != snapshot["contours"].get("real") or not assessment.get("inputs"):
        raise EvidenceError("real assessment differs from the verified scope inputs")
    upstream = assessment.get("upstream", {})
    try:
        _check_incident_safety(store, hashes, assessment, groups)
    except EvidenceError as exc:
        return upstream, exc
    except (AttributeError, KeyError, TypeError, ValueError):
        return upstream, EvidenceError("invalid real incident and resource assessment")
    return upstream, None


def _check_incident_safety(store, hashes, assessment, groups) -> None:
    approved_artifacts = assessment["artifacts"]
    names = {assessment["incident_register"]}
    incidents = assessment["incidents"]
    independent = {}
    for identifier, incident in incidents.items():
        for label in ("group", "outcome"):
            if not isinstance(incident[label], str) or not incident[label].strip():
                raise EvidenceError("incomplete external incident")
        names.add(incident["receipt"])
        independent[identifier] = set(incident.get("independent", {}))
        names.update(incident.get("independent", {}).values())
    if set(approved_artifacts) != names or any(hashes.get(name) != approved_artifacts[name] for name in names):
        raise EvidenceError("real assessment has missing or substituted supporting evidence")
    for name in names:
        if not store.read(name, hashes[name]).strip():
            raise EvidenceError("real assessment contains empty supporting evidence")
    release_real_scope(groups, incidents, independent)


def _verify_schedule_get(repo, store, checkpoint, final, assessment_digest):
    hashes = checkpoint["files"]
    profile = final["schedule_get"]
    receipt = profile["execution"]
    mode = profile["mode"]
    if mode not in ("synthetic", "live"):
        raise EvidenceError("unknown schedule GET execution mode")
    if receipt != f"schedule-get/{mode}.json":
        raise EvidenceError("schedule GET execution must use the current profile receipt")
    fixture_digest = None
    network = "none"
    pages = PAGES
    mounts = ["-v", f"{repo}:/app:ro"]
    authorization = []
    assessment = None
    if mode == "live":
        name = final.get("real_assessment")
        if not assessment_digest or hashes.get(name) != assessment_digest:
            raise ManualRequired("schedule GET needs an independently confirmed resource assessment")
        assessment = _json_file(store, hashes, name)
        if any(assessment.get(key) != final[key] for key in ("base", "head", "tree")):
            raise EvidenceError("schedule GET assessment belongs to another candidate")
        _check_incident_safety(store, hashes, assessment, ["schedule-get"])
        fixture_digest = assessment.get("schedule_get_fixture_sha256")
        if not isinstance(fixture_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", fixture_digest):
            raise ManualRequired("schedule GET fixture lacks independent confirmation")
        shape = assessment["schedule_get_fixture_shape"]
        pages = live_pages(shape["rows"], shape["seam"])
        network = "bridge"
        mounts.extend(("-v", f"{store.root}:/evidence:ro"))
        authorization = ["--assessment", name, "--assessment-sha256", assessment_digest]
    snapshot = _json_file(store, hashes, final["snapshot"])
    check_snapshot(snapshot, checkpoint["generation"], final["tree"], checkpoint["started"], checkpoint["sealed"])
    _check_environment_observations(store, hashes, snapshot, {"default"}, checkpoint["started"])
    inputs = snapshot["contours"]["default"]
    image = inputs["image_id"]
    if assessment is not None and assessment["schedule_get_input_fingerprint"] != inputs["fingerprint"]:
        raise EvidenceError("schedule GET assessment belongs to different test inputs")
    observed = _observed(store, hashes, receipt, role="run.schedule-get", repo=repo, tree=final["tree"],
                         stdin_digest=fixture_digest)
    if not isinstance(image, str) or not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise EvidenceError("schedule GET requires an immutable test image")
    if observed["image_id"] != image or observed["ending_image_id"] != image:
        raise EvidenceError("schedule GET requires the independently observed image")
    runner = ["docker", "run", "--rm", "-i", "--network", network, *mounts, "-w", "/app", image,
              "python", "-B", "-W", "error", "-m", "scripts.schedule_release_probe", mode, *authorization]
    if (observed["exit"] != 0 or observed["argv"] != runner
            or observed.get("stdin_sha256") != fixture_digest or observed["checkout"].get("head") != final["head"]
            or datetime.fromisoformat(observed["started"]) < datetime.fromisoformat(checkpoint["started"])
            or datetime.fromisoformat(observed["finished"]) > datetime.fromisoformat(checkpoint["sealed"])):
        raise EvidenceError("schedule GET did not complete on the authenticated candidate")
    validate_schedule_get_receipt(_json_file(store, hashes, receipt + ".log"), mode, pages)
    return {"scope": "release", "gate": "schedule-get", "status": "verified", "mode": mode,
            "full_real": "not_evaluated"}


def _verify_window(repo, store, checkpoint, index, window, scope, gates, current, paths, changes,
                   *, release_groups=None, upstream=None, incident_error=None) -> list:
    snapshot = _json_file(store, checkpoint["files"], window["snapshot"])
    if current:
        check_snapshot(snapshot, checkpoint["generation"], window["tree"], checkpoint["started"], checkpoint["sealed"])
    elif snapshot.get("tree") != window["tree"]:
        raise EvidenceError("saved stage snapshot belongs to a different tree")
    current_started = checkpoint["started"] if current else None
    _check_environment_observations(store, checkpoint["files"], snapshot, gates, current_started)
    if "owning" in gates:
        inventory = json_object(git_blob(repo, window["tree"], "scripts/default_node_inventory.json"))
        owners = (paths | changes["default"].keys()) & inventory.keys()
        observed_owners = {node.split("::", 1)[0] for node in snapshot.get("expected", {}).get("owning", ())}
        if not owners <= observed_owners:
            raise EvidenceError("owning selection omitted a changed default suite")
    if "focused" in gates:
        expected = snapshot.get("expected", {})
        if not expected.get("focused") or not set(expected["focused"]) <= set(expected.get("owning", ())):
            raise EvidenceError("focused selection is missing or outside the owning controls")
        plan = _json_file(store, checkpoint["files"], snapshot["focused_plan"])
        execution = snapshot["focus_plan_execution"]
        plan_tree = _json_file(store, checkpoint["files"], execution)["checkout"].get("tree")
        if not isinstance(plan_tree, str) or not re.fullmatch(r"[0-9a-f]{40}", plan_tree):
            raise EvidenceError("focused plan lacks its observed Git tree")
        planned = _observed(store, checkpoint["files"], execution, role="plan.focused", repo=repo, tree=plan_tree)
        runner = ["python3", "-m", "scripts.capture_train_handoff", "focused-plan"]
        if (planned["exit"] != 0 or not _argv_includes(planned["argv"], runner)
                or snapshot["focused_plan"] != execution + ".log"):
            raise EvidenceError("focused plan was not independently pinned before execution")
        target = window.get("reviews", {}).get("prd", {})
        prd = git_blob(repo, window["tree"], target["path"])
        if sha256(prd) != target.get("target") or git_blob(repo, plan_tree, target["path"]) != prd:
            raise EvidenceError("focused plan tree does not contain the reviewed PRD")
        content = prd.decode()
        section = content.partition("## Независимые контрольные сценарии")[2]
        if section:
            required = set(re.findall(r"^\|\s+(\d+\.\d+[a-z]?)\s", section, re.M))
        else:
            required = set(re.findall(r"^### (\d+\.\d+)\s", content, re.M))
        assigned = [node for case in plan["controls"].values() for node in case["nodes"]]
        if (plan.get("prd_sha256") != target.get("target") or not plan.get("controls")
                or not required or set(plan["controls"]) != required
                or any(not case["nodes"] for case in plan["controls"].values()) or len(assigned) != len(set(assigned))
                or set(assigned) != set(expected["focused"])):
            raise EvidenceError("focused tests differ from the independently pinned PRD controls")
    summary = []
    if "shell" in gates:
        listed = git_output(repo, "ls-tree", "-r", "--name-only", window["tree"], "--", "scripts")
        shell = sorted(path for path in listed.splitlines() if path.endswith(".sh"))
        if snapshot.get("expected", {}).get("shell") != shell:
            raise EvidenceError("required shell file list differs from the candidate Git tree")
    if "live" in gates:
        try:
            names = _changed_tool_names(repo, window["base"], window["tree"], paths.union(*changes.values()))
            if not names or set(snapshot.get("expected", {}).get("live", ())) != names:
                raise ManualRequired("live tool selection requires the existing § 6.1 confirmation")
        except ManualRequired as exc:
            summary.append({"scope": scope, "gate": "live", "status": "manual-required", "reason": str(exc)})
            gates = gates - {"live"}
    if "real" in gates:
        active = checkpoint.get("real_roots", {}).get(scope)
        if not active or snapshot.get("real_attempts") != (Path(active) / "attempts.jsonl").as_posix():
            raise EvidenceError("real evidence is not tied to the active scope root")
        manifest = json_object(git_blob(repo, window["tree"], "scripts/real_group_manifest.json"))
        selected, exclusions = configured_manifest(manifest, snapshot["contours"]["real"]["auth"])
        group_paths = {group: {node.split("::", 1)[0] for node in nodes} for group, nodes in selected["groups"].items()}
        known = {node.split("::", 1)[0] for nodes in manifest["groups"].values() for node in nodes}
        real_paths = set(changes["real"])
        if release_groups is not None:
            groups = release_groups
            if set(groups) - set(group_paths) or any(
                node in exclusions for group in groups for node in manifest["groups"][group]
            ):
                raise EvidenceError("current auth configuration omits affected real nodes")
        elif changes["real_runtime"] or real_paths - known or not real_paths:
            groups = sorted(group_paths)
        else:
            groups = sorted(group for group, members in group_paths.items() if members & real_paths)
        if snapshot.get("real_groups") != groups:
            raise EvidenceError("requested real group scope differs from the changed inputs")
        if not groups and exclusions:
            summary.append({"scope": scope, "gate": "real", "status": "manual-required",
                            "reason": "auth configuration excludes the changed real nodes", "excluded_nodes": sorted(exclusions)})
            gates = gates - {"real"}
    for gate in sorted(gates, key=lambda name: (name == "browser", name)):
        live_outcomes = []
        try:
            selected = index.get(scope, {}).get(gate)
            if selected is None:
                if gate in ("live", "visual", "browser"):
                    raise ManualRequired(f"missing authoritative {gate} evidence")
                raise EvidenceError(f"missing {gate} result")
            run = _json_file(store, checkpoint["files"], selected)
            if gate == "browser":
                if not any(item["gate"] == "default" and item["status"] == "verified" for item in summary):
                    raise EvidenceError("browser requires a verified default run")
                default_run = _json_file(store, checkpoint["files"], index[scope]["default"])
                if (run["execution"] != default_run["execution"] or run["tree"] != default_run["tree"]
                        or any(run["files"][name] != default_run["files"][name]
                               for name in ("junit", "manifest", "coverage"))):
                    raise EvidenceError("browser report is not the verified default output")
            kwargs = {}
            if gate == "real" and release_groups is not None:
                kwargs = {"scoped_real": True, "upstream": upstream, "live_outcomes": live_outcomes,
                          "current_started": current_started, "incident_error": incident_error}
            count = _verify_test_result(repo=repo, store=store, hashes=checkpoint["files"],
                                        gate=gate, run=run, snapshot=snapshot, tree=window["tree"], **kwargs)
            row = {"scope": scope, "gate": gate, "status": "verified", "count": count}
            if gate == "real" and release_groups is not None:
                row.update(groups=release_groups, full_real="not_evaluated")
        except ManualRequired as exc:
            row = {"scope": scope, "gate": gate, "status": "manual-required", "reason": str(exc)}
        except (EvidenceError, KeyError) as exc:
            reason = str(exc) if isinstance(exc, EvidenceError) else "missing required result field"
            row = {"scope": scope, "gate": gate, "status": "blocked", "reason": reason}
        if live_outcomes:
            row.update(live_outcomes=live_outcomes, full_real="not_evaluated")
        summary.append(row)
    return summary


def verify(repo, store, index_name, generation, checkpoint_hash, base, tree, head, purpose, stages,
           real_assessment_sha256=None) -> dict:
    checkpoint = store.checkpoint(generation, checkpoint_hash)
    store.verify_history(checkpoint)
    state = verify_version(repo, base, tree, head, purpose)
    if (checkpoint.get("schema_version") != 1 or checkpoint.get("base") != base
            or checkpoint.get("tree") != tree or checkpoint.get("head") != head or checkpoint.get("stages") != stages):
        raise EvidenceError("checkpoint identity differs from requested candidate")
    index = json_object(store.path(index_name).read_bytes())
    if index.get("schema_version") != 1 or not isinstance(index.get("runs"), dict):
        raise EvidenceError("invalid result selection index")

    @cache
    def details(identity):
        return tracked_input_details(repo, identity)

    windows = checkpoint["windows"]
    _check_stage_boundaries(repo, windows, stages, base, head, tree, store, checkpoint["files"], details)
    allowed_keys = {f"{stage}:{kind}" for stage in stages for kind in ("prd", "working", "visual")}
    allowed_keys |= {"release:committed", "release:visual"}
    if not set(checkpoint.get("review_journal", {})) <= allowed_keys:
        raise EvidenceError("unknown or split budget key in complete review journal")
    summary = []
    reviews = []
    base_tree = git_output(repo, "rev-parse", f"{base}^{{tree}}")
    previous_tree = base_tree
    for window in windows:
        scope = str(window["stage"])
        paths = changed_paths(repo, window["base"], window.get("head") or window["tree"])
        comparison = compare_input_details(details(previous_tree), details(window["tree"]), paths)
        changes = {**comparison["contours"], "real_runtime": comparison["real_runtime"]}
        previous_tree = window["tree"]
        gaps = []
        gates = applicable_gates(paths, window["before"], window["after"], "local", gaps, changes=changes)
        if gaps:
            summary.append({"scope": scope, "gate": "applicability", "status": "manual-required", "tree": window["tree"],
                            "reason": "unclassified changed paths", "paths": sorted(gaps)})
        window_gates = gates - {"real"} if purpose == "release" else gates
        window_checks = _verify_window(repo, store, checkpoint, index["runs"], window, scope, window_gates,
                                       window is windows[-1], paths, changes)
        summary.extend(window_checks)
        required = {"prd", "working"} if gates else set()
        targets = window.get("reviews", {})
        if required:
            checked_prd = targets.get("prd", {})
            prd = checked_prd.get("path", "")
            if not prd.startswith(f"PRD/этап-{scope}-") or prd.count("/") != 1 or not prd.endswith(".md"):
                raise EvidenceError("PRD review points to an unexpected stage document")
            content = git_blob(repo, window["tree"], prd)
            if checked_prd.get("target") != sha256(content) or targets.get("working", {}).get("target") != window["tree"]:
                raise EvidenceError("PRD or working review is for another version")
        reviews.extend(_check_reviews(repo, store, checkpoint, targets, scope, required, window["base"], window["tree"]))
        visual = next((item for item in window_checks if item["gate"] == "visual" and item["status"] == "verified"), None)
        if visual is not None:
            snapshot = _json_file(store, checkpoint["files"], window["snapshot"])
            target = targets.get("visual", {})
            if not target or not checkpoint.get("review_journal", {}).get(f"{scope}:visual"):
                visual.update(status="manual-required", reason="missing authenticated visual review")
                visual.pop("count", None)
            elif target.get("target") != snapshot.get("visual_target") or target.get("attachments") != snapshot.get("visual_attachments"):
                raise EvidenceError("visual verdict subject differs from the validated matrix")
            else:
                try:
                    checked = _check_reviews(repo, store, checkpoint, targets, scope, {"visual"}, window["base"], window["tree"])
                    reviews.extend(checked)
                    if checked[0]["status"] != "verified":
                        visual.update(status="manual-required", reason="visual review lacks observed process provenance")
                except ManualRequired as exc:
                    visual.update(status="manual-required", reason=str(exc))
                if visual["status"] == "manual-required":
                    visual.pop("count", None)
    if purpose == "release":
        final = checkpoint.get("release")
        if not isinstance(final, dict):
            raise EvidenceError("missing authenticated release record")
        if final.get("tree") != tree or final.get("head") != head or final.get("after") != _tracked_paths(details(tree)):
            raise EvidenceError("release record differs from the outgoing commit")
        need_deploy = check_need_deploy(repo, base, tree, final.get("need_deploy"))
        paths = changed_paths(repo, base, head)
        comparison = compare_input_details(details(base_tree), details(tree), paths)
        changes = {**comparison["contours"], "real_runtime": comparison["real_runtime"]}
        gaps = []
        gates = applicable_gates(paths, windows[0]["before"], final["after"], purpose, gaps, changes=changes)
        if gaps:
            summary.append({"scope": "release", "gate": "applicability", "status": "manual-required", "tree": tree,
                            "reason": "unclassified changed paths", "paths": sorted(gaps)})
        gates &= {"default", "postgres", "real", "browser", "visual", "live", "shell"}
        final = {**final, "base": base}
        if "schedule_get" in final or "scripts/schedule_release_probe.py" in paths:
            try:
                row = _verify_schedule_get(repo, store, checkpoint, final, real_assessment_sha256)
            except ManualRequired as exc:
                row = {"scope": "release", "gate": "schedule-get", "status": "manual-required", "reason": str(exc)}
            except (KeyError, TypeError, ValueError) as exc:
                reason = str(exc) if isinstance(exc, EvidenceError) else "missing or invalid schedule GET evidence"
                row = {"scope": "release", "gate": "schedule-get", "status": "blocked", "reason": reason}
            summary.append(row)
        groups = release_real_groups(repo, base_tree, tree, changes)
        manifest = json_object(git_blob(repo, tree, "scripts/real_group_manifest.json"))
        if not gaps:
            for group in sorted(manifest["groups"].keys() - set(groups)):
                summary.append({"scope": "release", "gate": "real", "group": group, "status": "not-applicable",
                                "reason": "unchanged transitive inputs", "full_real": "not_evaluated"})
        try:
            upstream, incident_error = _check_release_incidents(store, checkpoint["files"], final, base, head, tree,
                                                                groups, real_assessment_sha256)
        except EvidenceError as exc:
            upstream, incident_error = {}, exc
        except (AttributeError, KeyError, TypeError, ValueError):
            upstream, incident_error = {}, EvidenceError("invalid real incident and resource assessment")
        final_checks = _verify_window(repo, store, checkpoint, index["runs"], final, "release", gates, True, paths,
                                      changes, release_groups=groups, upstream=upstream, incident_error=incident_error)
        if incident_error is not None and "real" not in gates:
            status = "manual-required" if isinstance(incident_error, ManualRequired) else "blocked"
            final_checks.append({"scope": "release", "gate": "real", "status": status, "reason": str(incident_error)})
        summary.extend(final_checks)
        target = final["reviews"].get("committed", {})
        if target.get("target") != head:
            raise EvidenceError("committed review is for another SHA")
        reviews.extend(_check_reviews(repo, store, checkpoint, final["reviews"], "release", {"committed"}, base, head))
        visual = next((item for item in final_checks if item["gate"] == "visual" and item["status"] == "verified"), None)
        if visual is not None:
            snapshot = _json_file(store, checkpoint["files"], final["snapshot"])
            reviewed = final["reviews"].get("visual")
            if not reviewed or not checkpoint.get("review_journal", {}).get("release:visual"):
                visual.update(status="manual-required", reason="missing authenticated release visual review")
            elif reviewed.get("target") != snapshot.get("visual_target") or reviewed.get("attachments") != snapshot.get("visual_attachments"):
                raise EvidenceError("release visual review is for a different matrix")
            else:
                try:
                    result = _check_reviews(repo, store, checkpoint, final["reviews"], "release", {"visual"}, base, head)
                    reviews.extend(result)
                    if result[0]["status"] != "verified":
                        visual.update(status="manual-required", reason="release visual review lacks process provenance")
                except ManualRequired as exc:
                    visual.update(status="manual-required", reason=str(exc))
            if visual["status"] == "manual-required":
                visual.pop("count", None)
    store.checkpoint(generation, checkpoint_hash)
    verify_version(repo, base, tree, head, purpose)
    if any(item["status"] == "blocked" for item in summary):
        state = "blocked"
    elif any(item["status"] == "manual-required" for item in [*summary, *reviews]):
        state = "manual-required"
    report = {"status": state, "tree": tree, "head": head, "checks": summary, "reviews": reviews,
              "manual_decisions": ["resolve review findings", "accept residual risk", "apply publication workflow"]}
    if purpose == "release":
        report.update(base=base, need_deploy=need_deploy)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--index", required=True)
    parser.add_argument("--generation", required=True, type=int)
    parser.add_argument("--checkpoint-sha256", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--real-assessment-sha256")
    parser.add_argument("--tree", required=True)
    parser.add_argument("--head")
    parser.add_argument("--purpose", choices=("prepare", "local", "release"), required=True)
    parser.add_argument("--stages", required=True, type=int, nargs="+")
    args = parser.parse_args(argv)
    try:
        report = verify(args.repo.resolve(), ArtifactStore(args.evidence), args.index, args.generation, args.checkpoint_sha256,
                        args.base, args.tree, args.head, args.purpose, args.stages, args.real_assessment_sha256)
    except ManualRequired as exc:
        report = {"status": "manual-required", "reason": str(exc)}
    except EvidenceError as exc:
        report = {"status": "blocked", "reason": str(exc)}
    except (KeyError, TypeError, AttributeError, ValueError, ET.ParseError):
        report = {"status": "blocked", "reason": "missing or invalid structured evidence field"}
    except (OSError, UnicodeError) as exc:
        report = {"status": "verifier-error", "reason": type(exc).__name__}
    except Exception:
        report = {"status": "verifier-error", "reason": "unexpected handoff verifier failure"}
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return {"verified": 0, "blocked": 1, "manual-required": 2, "provisional": 2, "verifier-error": 3}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
