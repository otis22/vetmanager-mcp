#!/usr/bin/env python3
"""Run nightly contours sequentially and export only allowlisted triage data."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import time
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.real_group_gate import configured_manifest, latest_attempt_directories
from scripts.run_isolated_test_suite import resolved_group_environment
from scripts.offline_gate_manifest import inventory

MANIFEST = ROOT / "scripts/real_group_manifest.json"
COUNTS = ("passed", "failed", "skipped-not-configured", "skipped-error")
SETUP_STEPS = ("build", "startup", "create-stage385", "create-stage400", "create-stage408")
READ_STEPS = (*SETUP_STEPS, "collect", "auth", "real-group", "cleanup")
PUBLIC_NODE = re.compile(r"tests/(?:[A-Za-z0-9_]+/)*test_[A-Za-z0-9_]+\.py"
                         r"(?:::[A-Za-z_][A-Za-z0-9_]*)*::test_[A-Za-z0-9_]+")


def preflight_errors(env, image_id):
    errors = [name for name in ("TEST_DOMAIN", "TEST_API_KEY") if not env.get(name)]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
        errors.append("test image")
    return errors


def blocks_upstream(group: str, exit_code: int, summary: dict | None,
                    *, evidence_complete: bool = True, observations: list | None = None) -> bool:
    """A failed write or unverified cleanup makes later live work unsafe."""
    if (not evidence_complete or not isinstance(summary, dict)
            or not isinstance(summary.get("results"), dict)):
        if observations is not None:
            reason = ("summary_unavailable" if not isinstance(summary, dict) else
                      "results_invalid" if not isinstance(summary.get("results"), dict) else
                      "evidence_incomplete")
            observations.append([group, reason])
            if isinstance(summary, dict) and isinstance(summary.get("results"), dict):
                observed_results = summary["results"]
                if "cleanup" not in observed_results:
                    observations.append([group, "cleanup_result_missing"])
                elif type(observed_results["cleanup"]) is int and observed_results["cleanup"] != 0:
                    observations.append([group, "cleanup_failed"])
                real_group_exit = observed_results.get("real-group")
                if group == "write-restore" and type(real_group_exit) is int and real_group_exit != 0:
                    observations.append([group, "write_failed"])
        return True
    results = summary["results"]
    if results.get("cleanup") != 0:
        if observations is not None:
            observations.append([group, "cleanup_failed" if "cleanup" in results else "cleanup_result_missing"])
        return True
    blocked = group == "write-restore" and exit_code != 0
    if blocked and observations is not None:
        observations.append([group, "write_failed"])
    return blocked


def final_exit(results: dict[str, int], *, aggregate: int,
               required: set[str] | None = None) -> int:
    return int(aggregate != 0 or not results or
               (required is not None and not required <= results.keys()) or
               any(code != 0 for code in results.values()))


def same_image(expected: str, *, observations: list | None = None, phase: str = "offline") -> bool:
    try:
        current = subprocess.run(["docker", "image", "inspect", "vetmanager-mcp-test",
                                  "--format", "{{.Id}}"], capture_output=True, text=True)
    except OSError:
        if observations is not None:
            observations.append([phase, "image_inspection_unavailable"])
        return False
    verified = current.returncode == 0 and current.stdout.strip() == expected
    if not verified and observations is not None:
        observations.append([phase, "image_inspection_failed" if current.returncode else "image_changed"])
    return verified


def group_from_evidence(directory: str, groups: dict) -> str | None:
    return max((name for name in groups if directory.startswith(name + "-")),
               key=len, default=None)


def group_artifact_source(root: Path, group: str, groups: dict) -> Path | None:
    matches = [entry for entry in root.iterdir() if entry.is_dir()
               and group_from_evidence(entry.name, groups) == group]
    return matches[0] if len(matches) == 1 else None


def offline_cleanup_ok(directory: Path, *, diagnostics: dict | None = None) -> bool:
    if diagnostics is not None:
        diagnostics["cleanup"][directory.name] = "unverified"
    try:
        summary = json.loads((directory / "summary.json").read_text())
        verified = (summary.get("results", {}).get("cleanup") == 0
                    and (directory / "cleanup.log").is_file())
    except (OSError, ValueError, AttributeError):
        if diagnostics is not None:
            diagnostics["reasons"].append([directory.name, "cleanup_unreadable"])
        return False
    except RecursionError:
        if diagnostics is not None:
            diagnostics["reasons"].append([directory.name, "cleanup_unreadable"])
        raise
    if diagnostics is not None:
        diagnostics["cleanup"][directory.name] = "verified" if verified else "unverified"
        if not verified:
            diagnostics["reasons"].append([directory.name, "cleanup_unverified"])
    return verified


def expected_cases(allowed: set[str]) -> dict[tuple[str, str], str]:
    expected = {}
    for node in allowed:
        file, sep, rest = node.partition("::")
        if not sep or not file.startswith("tests/") or not file.endswith(".py"):
            raise ValueError("invalid allowed node")
        base, bracket, parameter = rest.partition("[")
        parts = base.split("::")
        classname = file[:-3].replace("/", ".")
        if len(parts) > 1:
            classname += "." + ".".join(parts[:-1])
        name = parts[-1] + (bracket + parameter if bracket else "")
        expected[(classname, name)] = node
    if len(expected) != len(allowed):
        raise ValueError("ambiguous allowed node")
    return expected


def sanitize_junit(source: Path, target: Path, allowed: set[str]) -> set[str]:
    """Keep static node ID and status; discard all arbitrary upstream text."""
    tree = ET.parse(source)
    cases = list(tree.getroot().iter("testcase"))
    if not cases:
        raise ValueError("empty JUnit")
    safe_root = ET.Element("testsuites")
    suite = ET.SubElement(safe_root, "testsuite")
    expected = expected_cases(allowed)
    seen = set()
    failed = set()
    for case in cases:
        identity = (case.get("classname", ""), case.get("name", ""))
        name = expected.get(identity)
        if name is None or name in seen:
            raise ValueError("unknown or duplicate JUnit node")
        seen.add(name)
        safe = ET.SubElement(suite, "testcase", classname=identity[0], name=identity[1])
        for tag in ("failure", "error", "skipped"):
            if case.find(tag) is not None:
                ET.SubElement(safe, tag)
                if tag != "skipped":
                    failed.add(name)
    if seen != allowed:
        raise ValueError("incomplete JUnit")
    ET.ElementTree(safe_root).write(target, encoding="unicode")
    return failed


def sanitize_offline(contour: str, raw: Path, nodes_file: Path,
                     gate: Path | None, target: Path) -> tuple[list[str], set[str]]:
    allowed = json.loads(nodes_file.read_text())
    if not isinstance(allowed, list) or len(allowed) != len(set(allowed)):
        raise ValueError("invalid offline manifest nodes")
    if gate is not None:
        record = json.loads(gate.read_text())
        if (record.get("contour") != contour or record.get("complete") is not True
                or set(record.get("nodes", [])) != set(allowed)):
            raise ValueError("offline manifest missing or incomplete")
    return allowed, sanitize_junit(raw, target, set(allowed))


def sanitize_outcome(source: Path, target: Path, allowed: set[str]) -> None:
    raw = json.loads(source.read_text())
    nodes = raw.get("nodes")
    counts = raw.get("counts")
    if (not isinstance(nodes, dict) or set(nodes) != allowed
            or any(value not in {"passed", "failed", "skipped-not-configured", "skipped-error"}
                   for value in nodes.values())
            or not isinstance(counts, dict) or any(type(counts.get(key)) is not int
                                                    or counts[key] < 0 for key in COUNTS)
            or raw.get("collected") != len(allowed)):
        raise ValueError("invalid outcome")
    target.write_text(json.dumps({"collected": raw["collected"],
                                  "counts": {key: counts[key] for key in COUNTS},
                                  "nodes": nodes}, sort_keys=True) + "\n")


def group_evidence_complete(directory: Path, group: str, allowed: set[str],
                            image_id: str, exit_code: int) -> bool:
    """Only a complete ordinary test failure is safe to continue past."""
    try:
        shard = json.loads((directory / "shard.json").read_text())
        outcome = json.loads((directory / f"{group}.outcome.json").read_text())
        cases = list(ET.parse(directory / f"{group}.xml").getroot().iter("testcase"))
        expected = expected_cases(allowed)
        identities = [(case.get("classname"), case.get("name")) for case in cases]
        junit_status = {expected[identity]: ("failed" if case.find("failure") is not None
                         or case.find("error") is not None else "passed")
                        for identity, case in zip(identities, cases) if identity in expected}
        counts = outcome["counts"]
        return (shard.get("group") == group and set(shard.get("nodes", [])) == allowed
                and len(shard["nodes"]) == len(allowed) and shard.get("image_id") == image_id
                and shard.get("results", {}).get("cleanup") == 0
                and (shard["results"].get("test") == 0) == (exit_code == 0)
                and outcome.get("collected") == len(allowed)
                and set(outcome.get("nodes", {})) == allowed
                and set(outcome["nodes"].values()) <= {"passed", "failed"}
                and all(type(counts.get(key)) is int and counts[key] >= 0 for key in COUNTS)
                and counts["skipped-not-configured"] == counts["skipped-error"] == 0
                and (exit_code == 0 or counts["failed"] > 0)
                and sum(counts[key] for key in COUNTS) == len(allowed)
                and len(identities) == len(allowed) and set(identities) == set(expected)
                and all(case.find("skipped") is None for case in cases)
                and junit_status == outcome["nodes"]
                and counts["passed"] == sum(status == "passed" for status in junit_status.values())
                and counts["failed"] == sum(status == "failed" for status in junit_status.values()))
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError):
        return False


def observed_report(path, read):
    try:
        if path.parent.is_symlink() or path.is_symlink():
            return "invalid", None
        if path.is_file() and path.stat().st_size <= 16 * 1024**2:
            return "verified", read(path)
        return ("invalid" if path.exists() else "missing"), None
    except FileNotFoundError:
        return "missing", None
    except (OSError, ValueError, LookupError, TypeError, AttributeError, RecursionError, ET.ParseError):
        return "invalid", None


def confirmed_step_exit(summary, step):
    if not isinstance(summary, dict):
        return None
    results, steps = summary.get("results"), summary.get("steps")
    if not isinstance(results, dict) or not isinstance(steps, dict):
        return None
    code = results.get(step)
    if type(code) is int and -255 <= code <= 255 and type(steps.get(step)) is int and steps[step] == code:
        return code
    return None


def current_summary(path, checkout=None):
    if checkout is None:
        checkout = os.environ.get("NIGHTLY_CHECKOUT", "")

    def checked(summary_path):
        summary = json.loads(summary_path.read_bytes())
        if not re.fullmatch(r"[0-9a-f]{40}", checkout) or summary["sha"] != checkout:
            raise ValueError("unverified isolated status")
        return summary

    return observed_report(path, checked)[1]


def failed_steps(summary, steps):
    return {step: code for step in steps if (code := confirmed_step_exit(summary, step))}


def observed_marker(path, pattern):
    def checked(marker):
        with marker.open("rb") as stream:
            return re.fullmatch(pattern, stream.read(80))

    return observed_report(path, checked)[1]


def postgres_substep(directory, code):
    if not code:
        return None
    match = observed_marker(directory / "postgres-failure", rb"(fingerprint|pytest|results|gate) ([1-9][0-9]{0,2})\n")
    if match is not None and int(match[2]) == code:
        return [match[1].decode("ascii"), code]
    return None


def read_failure(directory):
    summary = current_summary(directory / "summary.json")
    failures = failed_steps(summary, READ_STEPS)
    first = next(iter(failures), None)
    detail = {} if first is None else {"failed_step": [first, failures[first]]}
    if first == "auth":
        match = (observed_marker(directory / "auth-failure", rb"(configuration|host_resolution|token_exchange)\n")
                 if failures[first] == 1 and "real-group" not in summary["steps"] else None)
        detail["auth_failure"] = match[1].decode("ascii") if match else "unconfirmed"
    elif first in (None, "cleanup") and isinstance(summary, dict):
        steps, results = summary.get("steps"), summary.get("results")
        if (isinstance(steps, dict) and isinstance(results, dict) and steps.get("auth", False) is None
                and "auth" not in results and "real-group" not in steps and "real-group" not in results):
            detail["auth_failure"] = "launch_failed" if summary.get("auth_launch_failed") is True else "unconfirmed"
    return detail


def public_failed_node(failed):
    return min((node for node in failed if len(node) <= 240 and PUBLIC_NODE.fullmatch(node)), default=None)


def public_offline_failure(contour, allowed, failed):
    if not failed:
        return None

    def checked_inventory(path):
        return json.loads(path.read_bytes()) == inventory(allowed)

    verified = observed_report(ROOT / f"scripts/{contour}_node_inventory.json", checked_inventory)[1]
    if verified:
        return public_failed_node(failed)
    return None


def observe_read_reports(directory, allowed, code):
    def junit_status(path):
        expected = expected_cases(allowed)
        cases = list(ET.parse(path).getroot().iter("testcase"))
        nodes = {}
        for case in cases:
            node = expected[(case.get("classname"), case.get("name"))]
            if node in nodes or case.find("skipped") is not None:
                raise ValueError("invalid read JUnit")
            nodes[node] = "failed" if case.find("failure") is not None or case.find("error") is not None else "passed"
        if nodes.keys() != allowed:
            raise ValueError("incomplete read JUnit")
        return nodes

    def outcome_status(path):
        outcome = json.loads(path.read_bytes())
        nodes, counts = outcome["nodes"], outcome["counts"]
        if (outcome["collected"] != len(allowed) or nodes.keys() != allowed
                or not set(nodes.values()) <= {"passed", "failed"}
                or any(type(counts.get(key)) is not int or counts[key] != sum(value == key for value in nodes.values())
                       for key in COUNTS) or (code != 0 and not counts["failed"])):
            raise ValueError("invalid read outcome")
        return nodes

    junit, from_junit = observed_report(directory / "read.xml", junit_status)
    outcome, from_outcome = observed_report(directory / "read.outcome.json", outcome_status)
    agreement = "not_checked" if junit != "verified" or outcome != "verified" else (
        "verified" if from_junit == from_outcome else "mismatch")
    return {"junit": junit, "outcome": outcome, "agreement": agreement}, (
        from_junit if agreement == "verified" else {})


def observe_read_evidence(directory, allowed, image_id, code):
    def shard_status(path):
        shard = json.loads(path.read_bytes())
        test, cleanup = shard["results"]["test"], shard["results"]["cleanup"]
        if (shard["group"] != "read" or len(shard["nodes"]) != len(allowed) or set(shard["nodes"]) != allowed
                or shard["image_id"] != image_id or type(cleanup) is not int or cleanup != 0
                or type(test) is not int or (test == 0) != (code == 0)):
            raise ValueError("invalid read shard")

    shard = observed_report(directory / "shard.json", shard_status)[0]
    reports, _ = observe_read_reports(directory, allowed, code)
    return {"shard": shard, **reports}


def verified_read_failed_node(private, allowed, checkout, code):
    if not code or private.is_symlink():
        return None
    real = private / "real"
    _, name = observed_report(real / "attempts.jsonl", lambda path: latest_attempt_directories(path.parent)["read"])
    if name is None or not re.fullmatch(r"read-[0-9a-f]{12}", name):
        return None
    directory = real / name
    summary = current_summary(directory / "summary.json", checkout)
    if confirmed_step_exit(summary, "real-group") != code:
        return None
    _, nodes = observe_read_reports(directory, allowed, code)
    return public_failed_node(node for node, status in nodes.items() if status == "failed")


def run_command(label: str, command: list[str], private: Path, results: dict) -> int:
    started = time.monotonic()
    with (private / f"{label}.log").open("w") as log:
        completed = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                   check=False)
    results[label] = {"exit": completed.returncode, "seconds": round(time.monotonic() - started)}
    print(f"{label}: exit {completed.returncode}; {results[label]['seconds']}s", flush=True)
    return completed.returncode


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-dir", type=Path, required=True)
    args = parser.parse_args()
    private = args.evidence_dir.resolve()
    if private == ROOT or ROOT in private.parents or private.exists():
        parser.error("evidence must be a new directory outside checkout")
    private.mkdir(mode=0o700, parents=True)
    results = {}
    diagnostics = {"offline_reports_failed": [], "offline_stop": None, "reasons": [],
                   "cleanup": {"default": "not_checked", "postgres": "not_checked"},
                   "default": {"junit": "not_checked", "failed_steps": {}, "failed_node": None},
                   "postgres": {"junit": "not_checked", "failed_steps": {}, "failed_node": None, "substep": None},
                   "read": {field: "not_checked" for field in ("shard", "junit", "outcome", "agreement")},
                   "read_cleanup_exit": None,
                   "read_sanitize_failed": []}
    outcome = None
    try:
        outcome = run_regression(private, results, diagnostics)
        return outcome
    finally:
        save_observation(results, diagnostics, outcome)


def save_observation(results: dict, diagnostics: dict, outcome: int | None) -> None:
    """Emit the small, private step output after dispatch has ended."""
    target = os.environ.get("GITHUB_OUTPUT")
    checkout = os.environ.get("NIGHTLY_CHECKOUT", "")
    run = os.environ.get("GITHUB_RUN_ID", "")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "")
    if (not target or not re.fullmatch(r"[0-9a-f]{40}", checkout)
            or not all(re.fullmatch(r"[0-9]{1,20}", item) for item in (run, attempt))):
        return
    commands = {name: results.get(name, {}).get("exit")
                for name in ("inventory", "default", "postgres", "aggregate")}
    record = {"checkout": checkout, "run": run, "attempt": attempt, "exit": outcome,
              "commands": commands, "offline_reports_failed": diagnostics["offline_reports_failed"],
              "offline_stop": diagnostics["offline_stop"]}
    read = results.get("read", {})
    details = {"observation": record, "read": None if read.get("status") == "blocked" else read.get("exit"),
               "blocked": [name for name, result in results.items() if result.get("status") == "blocked"],
               "reasons": diagnostics["reasons"], "cleanup": diagnostics["cleanup"]}
    extension = {"observation": record, "default": diagnostics["default"], "postgres": diagnostics["postgres"],
                 "read": {**diagnostics["read"], "cleanup_exit": diagnostics["read_cleanup_exit"],
                          "sanitize_failed": diagnostics["read_sanitize_failed"]}}
    try:
        with Path(target).open("a", encoding="utf-8") as stream:
            stream.write("observation=" + json.dumps(record, separators=(",", ":")) + "\n")
            stream.write("diagnostics=" + json.dumps(details, separators=(",", ":")) + "\n")
            stream.write("evidence_diagnostics=" + json.dumps(extension, separators=(",", ":")) + "\n")
    except OSError:
        pass


def run_regression(private: Path, results: dict, diagnostics: dict) -> int:
    public = private / "artifact"
    public.mkdir(mode=0o700)
    codes = {}
    aggregate = 1
    manifest = json.loads(MANIFEST.read_text())
    groups = manifest["groups"]
    group_root = private / "real"
    group_root.mkdir(mode=0o700)
    try:
        image = subprocess.run(["docker", "image", "inspect", "vetmanager-mcp-test",
                                "--format", "{{.Id}}"], capture_output=True, text=True)
        image_id = image.stdout.strip() if image.returncode == 0 else ""
    except OSError:
        image_id = ""
    not_configured = {}
    try:
        env = resolved_group_environment([])
        missing = preflight_errors(env, image_id)
        manifest, not_configured = configured_manifest(manifest, env)
        groups = manifest["groups"]
    except (OSError, ValueError):
        missing = ["invalid test auth configuration"]
    if missing:
        print("nightly preflight: " + ", ".join(missing), file=sys.stderr)
        results["preflight"] = {"exit": 1, "status": "failed"}
        codes["preflight"] = 1
    else:
        os.environ["UID"] = str(os.getuid())
        os.environ["GID"] = str(os.getgid())
        (group_root / "test-image.id").write_text(image_id + "\n")
        base = [sys.executable, "scripts/run_isolated_test_suite.py"]
        codes["inventory"] = run_command("inventory", ["docker", "run", "--rm",
            "-v", f"{ROOT}:/app", "-v", f"{private}:/evidence",
            "-u", f"{os.getuid()}:{os.getgid()}", "vetmanager-mcp-test",
            "sh", "-c", "python scripts/offline_gate_manifest.py default --check-inventory "
            "--output-nodes /evidence/default-nodes.json && "
            "python scripts/offline_gate_manifest.py postgres --check-inventory "
            "--output-nodes /evidence/postgres-nodes.json"], private, results)
        if codes["inventory"] == 0:
            codes["default"] = run_command("default", [*base, "--suite", "default",
                "--evidence-dir", str(private / "default")], private, results)
            if codes["default"] != 0:
                diagnostics["default"]["failed_steps"] = failed_steps(
                    current_summary(private / "default/summary.json"), (*SETUP_STEPS, "default", "cleanup"))
            codes["postgres"] = run_command("postgres", [*base, "--suite", "postgres",
                "--evidence-dir", str(private / "postgres")], private, results)
            if codes["postgres"] != 0:
                postgres = diagnostics["postgres"]
                postgres["failed_steps"] = failed_steps(
                    current_summary(private / "postgres/summary.json"), (*SETUP_STEPS, "postgres", "cleanup"))
                postgres["substep"] = postgres_substep(private / "postgres", postgres["failed_steps"].get("postgres"))
            if not same_image(image_id, observations=diagnostics["reasons"]):
                codes["image"] = 1
            for contour in ("default", "postgres"):
                report = diagnostics[contour]
                raw = private / contour / f"{contour}.xml"
                if raw.exists():
                    try:
                        gate = (ROOT / ".stage465-default-gate.json" if contour == "default"
                                else private / "postgres/postgres-gate.json")
                        allowed, failed = sanitize_offline(contour, raw, private / f"{contour}-nodes.json",
                                                           gate if codes[contour] == 0 else None,
                                                           public / f"{contour}.xml")
                    except (OSError, ValueError, ET.ParseError):
                        diagnostics["offline_reports_failed"].append(contour)
                        codes["artifact"] = 1
                        report["junit"] = "invalid"
                    except (AttributeError, RecursionError, TypeError):
                        diagnostics["offline_reports_failed"].append(contour)
                        report["junit"] = "invalid"
                        raise
                    else:
                        report["junit"] = "verified"
                        if contour == "postgres" and observed_report(raw, lambda _: True)[0] != "verified":
                            report["junit"] = "unverified"
                        current_failure = contour == "default" or "postgres" in report["failed_steps"]
                        if codes[contour] != 0 and current_failure and report["junit"] == "verified":
                            report["failed_node"] = public_offline_failure(contour, allowed, failed)
                else:
                    report["junit"] = "missing"
            image_unsafe = codes.get("image") == 1
            default_unsafe = False
            unsafe = (image_unsafe
                      or (default_unsafe := not offline_cleanup_ok(private / "default", diagnostics=diagnostics))
                      or not offline_cleanup_ok(private / "postgres", diagnostics=diagnostics))
            if image_unsafe:
                diagnostics["offline_stop"] = "image"
            elif default_unsafe:
                diagnostics["offline_stop"] = "default_cleanup"
            elif unsafe:
                diagnostics["offline_stop"] = "postgres_cleanup"
            for group in groups:
                if unsafe:
                    codes[group] = 1
                    results[group] = {"exit": 1, "status": "blocked"}
                    continue
                code = run_command(group, [*base, "--suite", "real", "--group", group,
                    "--evidence-dir", str(group_root)], private, results)
                codes[group] = code
                index = group_root / "attempts.jsonl"
                evidence = None
                try:
                    latest = [json.loads(line) for line in index.read_text().splitlines()][-1]
                    evidence = group_root / latest["directory"]
                    summary = json.loads((evidence / "summary.json").read_text())
                    complete = group_evidence_complete(evidence, group, set(groups[group]),
                                                       image_id, code)
                except (OSError, ValueError, KeyError, IndexError):
                    summary = None
                    complete = False
                unsafe = blocks_upstream(group, code, summary, evidence_complete=complete,
                                         observations=diagnostics["reasons"])
                if not same_image(image_id, observations=diagnostics["reasons"], phase=group):
                    codes["image"] = 1
                    unsafe = True
                if group == "read":
                    diagnostics["read_cleanup_exit"] = confirmed_step_exit(summary, "cleanup")
                    if evidence is not None and evidence.parent == group_root and evidence.name.startswith("read-"):
                        allowed = set(groups[group])
                        read = observe_read_evidence(evidence, allowed, image_id, code)
                        if (code != 0 and latest.get("group") == "read" and not index.is_symlink()
                                and re.fullmatch(r"read-[0-9a-f]{12}", latest["directory"])):
                            read.update(read_failure(evidence))
                            if read.get("failed_step", [None])[0] == "real-group":
                                read["failed_node"] = verified_read_failed_node(
                                    private, allowed, os.environ.get("NIGHTLY_CHECKOUT", ""), read["failed_step"][1])
                        diagnostics["read"] = read
            aggregate = run_command("aggregate", [*base, "--aggregate", "--evidence-dir",
                str(group_root)], private, results)
            codes["aggregate"] = aggregate
            for group in groups:
                if results.get(group, {}).get("status") == "blocked":
                    continue
                entry = group_artifact_source(group_root, group, groups)
                if entry is None:
                    diagnostics["reasons"].append([group, "artifact_source_unverified"])
                    codes["artifact"] = 1
                    continue
                allowed = set(groups[group])
                for suffix, sanitizer in (("xml", sanitize_junit), ("outcome.json", sanitize_outcome)):
                    source = entry / f"{group}.{suffix}"
                    try:
                        sanitizer(source, public / f"{group}.{suffix}", allowed)
                    except (OSError, ValueError, ET.ParseError):
                        diagnostics["reasons"].append([group, "artifact_sanitize_failed"])
                        codes["artifact"] = 1
                        if group == "read":
                            diagnostics["read_sanitize_failed"].append("junit" if suffix == "xml" else "outcome")
    outcome = final_exit(codes, aggregate=aggregate,
                         required={"inventory", "default", "postgres", *groups})
    summary = {"groups": results, "result": "failed" if outcome else "passed",
               "configured_nodes": sum(map(len, groups.values())),
               "not_configured": not_configured}
    lines = ["## Nightly regression", "", "| Contour | Exit | Seconds | Status |", "| --- | ---: | ---: | --- |"]
    for name, item in results.items():
        lines.append(f"| {name} | {item['exit']} | {item.get('seconds', '-')} | {item.get('status', 'completed')} |")
    lines.append(f"\nConfigured real/browser nodes: {summary['configured_nodes']}; "
                 f"not configured (optional auth): {len(not_configured)}. "
                 "Result covers configured nodes; absent auth coverage is listed below.")
    for node, reason in not_configured.items():
        lines.append(f"- Not configured ({reason}): `{node}`")
    lines.append(f"\nResult: **{summary['result']}**")
    (private / "summary.md").write_text("\n".join(lines) + "\n")
    if codes.get("artifact") == 1:
        shutil.rmtree(public)
    else:
        (public / "summary.json").write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
        (public / "summary.md").write_text("\n".join(lines) + "\n")
    print(f"Nightly result: {summary['result']}; artifact ready: {public.is_dir()}", flush=True)
    return outcome


if __name__ == "__main__":
    raise SystemExit(main())
