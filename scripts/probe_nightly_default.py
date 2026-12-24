"""Reproduce the isolated default contour and publish fixed diagnostic fields."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree as ET

from scripts.nightly_regression import ROOT, expected_cases, run_command, same_image
from scripts.offline_gate_manifest import inventory


def first_verified_failure(junit, allowed):
    try:
        root = ET.parse(junit).getroot()
    except (OSError, ValueError, LookupError, ET.ParseError):
        return "unavailable"
    if root.tag not in {"testsuite", "testsuites"}:
        return "unavailable"
    first = "unavailable"
    seen = set()
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    for suite in suites:
        for case in suite.findall("testcase"):
            node = allowed.get((case.get("classname"), case.get("name")))
            if node is None:
                continue
            failed = case.find("failure") is not None or case.find("error") is not None
            if node in seen or (failed and case.find("skipped") is not None):
                return "unavailable"
            seen.add(node)
            if failed and first == "unavailable":
                first = node
    return first


def default_failure(directory):
    try:
        results = json.loads((directory / "summary.json").read_text())["results"]
        if results.get("cleanup") not in (0, None):
            return "cleanup_failed"
        if results.get("startup") not in (0, None):
            return "startup_failed"
        log = (directory / "default.log").read_text(errors="replace")
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return "contour_exit_nonzero"
    markers = re.findall(r"^Default (pytest|coverage|manifest): exit ([0-9]+)(?: [^\r\n]*)?$", log, re.M)
    for name in ("pytest", "coverage", "manifest"):
        exits = [code for phase, code in markers if phase == name]
        if len(exits) == 1 and exits[0] != "0":
            return f"{name}_failed"
    return "contour_exit_nonzero"


def reproduce(expected, private, report):
    commands = {}
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if actual != expected or subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT
    ):
        report["reason"] = "subject_unverified"
        return 1
    os.environ.update(UID=str(os.getuid()), GID=str(os.getgid()))
    image = "vetmanager-mcp-test"
    report["reason"] = "build_failed"
    code = run_command("build", ["docker", "build", "--target", "test",
        "--build-arg", f"UID={os.getuid()}", "--build-arg", f"GID={os.getgid()}",
        "-t", image, "."], private, commands)
    if code:
        return code
    image_id = subprocess.check_output(
        ["docker", "image", "inspect", image, "--format", "{{.Id}}"], text=True
    ).strip()
    report["reason"] = "inventory_failed"
    code = run_command("inventory", ["docker", "run", "--rm",
        "-v", f"{ROOT}:/app", "-v", f"{private}:/evidence",
        "-u", f"{os.getuid()}:{os.getgid()}", image_id, "python",
        "scripts/offline_gate_manifest.py", "default", "--check-inventory",
        "--output-nodes", "/evidence/default-nodes.json"], private, commands)
    if code:
        return code
    committed = json.loads(subprocess.check_output(
        ["git", "show", f"{expected}:scripts/default_node_inventory.json"], cwd=ROOT
    ))
    nodes = json.loads((private / "default-nodes.json").read_text())
    if not isinstance(nodes, list) or not all(isinstance(node, str) for node in nodes):
        return 1
    if len(set(nodes)) != len(nodes) or inventory(nodes) != committed:
        return 1
    allowed = expected_cases(set(nodes))
    report["reason"] = "image_unverified"
    if not same_image(image_id):
        return 1
    directory = private / "default"
    code = run_command("default", [sys.executable, "scripts/run_isolated_test_suite.py",
        "--suite", "default", "--evidence-dir", str(directory)], private, commands)
    report["exit"] = code
    if code:
        report["reason"] = default_failure(directory)
        report["failed_node_id"] = first_verified_failure(directory / "default.xml", allowed)
    elif not same_image(image_id):
        report["reason"] = "image_unverified"
        return 1
    else:
        report["reason"] = "passed"
    return code


def main():
    expected, output = sys.argv[1:]
    if not re.fullmatch(r"[a-f0-9]{40}", expected):
        return 1
    os.umask(0o077)
    evidence = Path(output).resolve()
    if evidence == ROOT or ROOT in evidence.parents:
        return 1
    evidence.mkdir(mode=0o700)
    private = evidence / "private"
    private.mkdir(mode=0o700)
    report = {"sha": expected, "exit": 1, "reason": "contour_exit_nonzero",
              "failed_node_id": "unavailable"}
    try:
        report["exit"] = reproduce(expected, private, report)
    except (OSError, ValueError, subprocess.SubprocessError):
        report["exit"] = report["exit"] or 1
    try:
        (evidence / "result.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    except OSError:
        return report["exit"] or 1
    return report["exit"]


if __name__ == "__main__":
    raise SystemExit(main())
