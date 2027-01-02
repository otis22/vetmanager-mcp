"""Nightly CI must fail closed and publish only static, sanitized evidence."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import runpy
from shutil import copytree
import subprocess
from subprocess import CompletedProcess
from types import SimpleNamespace
from unittest.mock import Mock
from xml.etree import ElementTree as ET

import pytest
import yaml

from scripts import nightly_regression as nightly
from scripts import run_isolated_test_suite as isolated
from scripts.run_isolated_test_suite import group_image_build_required


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("missing", [None, "TEST_DOMAIN", "TEST_API_KEY", "image"])
def test_api_key_only_nightly_preflight(missing):
    env = {"TEST_DOMAIN": "synthetic", "TEST_API_KEY": "synthetic"}
    image = "sha256:" + "a" * 64
    if missing == "image":
        image = ""
    elif missing:
        env.pop(missing)
    assert bool(nightly.preflight_errors(env, image)) == (missing is not None)


def test_auth_plan_accounts_for_optional_nodes_without_dropping_api_groups():
    from scripts.real_group_gate import configured_manifest
    manifest = json.loads((ROOT / "scripts/real_group_manifest.json").read_text())
    selected, unavailable = configured_manifest(manifest, {})
    assert set(selected["groups"]) == set(manifest["groups"])
    assert selected["groups"]["write-restore"] == manifest["groups"]["write-restore"]
    assert len(unavailable) == 6
    configured = {node for nodes in selected["groups"].values() for node in nodes}
    original = {node for nodes in manifest["groups"].values() for node in nodes}
    assert configured.isdisjoint(unavailable)
    assert configured | set(unavailable) == original
    full, unavailable = configured_manifest(manifest, {"TEST_USER_LOGIN": "synthetic",
                                                      "TEST_USER_PASSWORD": "synthetic"})
    assert full["groups"] == manifest["groups"] and unavailable == {}


def test_auth_plan_rejects_partial_login_and_untrusted_exclusions():
    from scripts.real_group_gate import configured_manifest
    manifest = json.loads((ROOT / "scripts/real_group_manifest.json").read_text())
    with pytest.raises(ValueError):
        configured_manifest(manifest, {"TEST_USER_LOGIN": "synthetic"})
    node = manifest["required_nodes"][0]
    manifest.setdefault("auth_requirements", {})[node] = "login-password"
    with pytest.raises(ValueError):
        configured_manifest(manifest, {})


@pytest.mark.parametrize("token", ["", "synthetic-configured-token"])
def test_workflow_empty_optional_token_does_not_override_generated_auth(tmp_path, token):
    workflow = yaml.safe_load((ROOT / ".github/workflows/nightly.yml").read_text())
    step = next(step for step in workflow["jobs"]["nightly"]["steps"]
                if step.get("name") == "Full regression")
    probe = tmp_path / "python3"
    probe.write_text('#!/bin/sh\nif [ "$EXPECT_TOKEN" = absent ]; then\n'
                     '  test "${TEST_USER_TOKEN+x}" != x\nelse\n'
                     '  test "$TEST_USER_TOKEN" = "$EXPECT_TOKEN"\nfi\n')
    probe.chmod(0o700)
    env = dict(os.environ, TEST_USER_TOKEN=token, EXPECT_TOKEN=token or "absent",
               PATH=str(tmp_path) + os.pathsep + os.environ["PATH"],
               RUNNER_TEMP=str(tmp_path), GITHUB_RUN_ID="1", GITHUB_RUN_ATTEMPT="1")
    result = subprocess.run(["bash", "-e", "-c", step["run"]], env=env, capture_output=True)
    assert result.returncode == 0


def test_workflow_schedule_main_serialization_and_single_build():
    workflow = yaml.safe_load((ROOT / ".github/workflows/nightly.yml").read_text())
    triggers = workflow.get("on", workflow.get(True))
    assert triggers["schedule"] == [{"cron": "17 23 * * *"}]
    assert "workflow_dispatch" in triggers
    job = workflow["jobs"]["nightly"]
    assert "refs/heads/main" in job["if"]
    assert "ref-check" in job["needs"]
    assert "exit 1" in workflow["jobs"]["ref-check"]["steps"][0]["run"]
    assert workflow["concurrency"]["group"] == "devtr6-real"
    assert workflow["concurrency"]["cancel-in-progress"] is False
    assert yaml.safe_load((ROOT / ".github/workflows/test-real.yml").read_text())["concurrency"]["group"] == "devtr6-real"
    steps = job["steps"]
    builds = [step for step in steps if "docker build " in step.get("run", "")]
    assert len(builds) == 1
    assert any(step.get("uses", "").startswith("actions/upload-artifact@")
               and step.get("if") == "${{ always() && steps.triage.outputs.artifact_ready == 'true' }}" for step in steps)


def test_failed_write_or_cleanup_blocks_later_upstream():
    assert nightly.blocks_upstream("write-restore", 1, {"results": {"real-group": 1, "cleanup": 0}})
    assert nightly.blocks_upstream("read", 1, {"results": {"real-group": 1, "cleanup": 1}})
    assert nightly.blocks_upstream("read", 0, None)
    assert nightly.blocks_upstream("read", 1, {"results": {"real-group": 1, "cleanup": 0}},
                                   evidence_complete=False)
    assert not nightly.blocks_upstream("read", 1, {"results": {"real-group": 1, "cleanup": 0}})
    for real_exit, cleanup_exit, reason in ((0, 1, "cleanup_failed"), (1, 0, "write_failed")):
        results = {"real-group": real_exit, "cleanup": cleanup_exit}
        summary = {"results": results, "steps": dict(results)}
        observations = []
        assert nightly.blocks_upstream("write-restore", 1, summary, evidence_complete=False,
                                       observations=observations)
        assert observations == [["write-restore", "evidence_incomplete"], ["write-restore", reason]]


def test_prebuilt_image_marker_prevents_second_build(tmp_path):
    (tmp_path / "test-image.id").write_text("sha256:" + "a" * 64 + "\n")
    assert group_image_build_required(tmp_path, requested=False) is False


def test_image_id_change_is_rejected(monkeypatch):
    monkeypatch.setattr(nightly.subprocess, "run", lambda *a, **k: CompletedProcess(a, 0, "sha256:new\n"))
    assert not nightly.same_image("sha256:old")
    assert nightly.same_image("sha256:new")


def test_evidence_name_uses_longest_group_prefix():
    assert nightly.group_from_evidence("report-ai-420-abc", {"report-ai": [], "report-ai-420": []}) == "report-ai-420"


def test_aggregate_cannot_mask_failed_required_group():
    assert nightly.final_exit({"default": 0, "postgres": 0, "read": 1}, aggregate=0) == 1
    assert nightly.final_exit({"default": 0, "postgres": 0, "read": 0}, aggregate=1) == 1
    assert nightly.final_exit({"default": 0, "postgres": 0, "read": 0}, aggregate=0) == 0
    assert nightly.final_exit({"default": 0, "postgres": 0}, aggregate=0,
                              required={"default", "postgres", "read"}) == 1


def test_sanitized_junit_discards_sensitive_output_and_rejects_unknown_node(tmp_path):
    source = tmp_path / "raw.xml"
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite")
    case = ET.SubElement(suite, "testcase", classname="tests.test_example", name="test_a")
    ET.SubElement(case, "failure", message="clinic secret").text = "patient name"
    ET.SubElement(case, "system-out").text = "test token"
    ET.ElementTree(root).write(source)
    output = tmp_path / "safe.xml"
    nightly.sanitize_junit(source, output, {"tests/test_example.py::test_a"})
    safe = output.read_text()
    assert "clinic secret" not in safe and "patient name" not in safe and "test token" not in safe
    assert "test_a" in safe and "failure" in safe
    with pytest.raises(ValueError):
        nightly.sanitize_junit(source, output, {"tests/test_other.py::test_a"})
    with pytest.raises(ValueError):
        nightly.sanitize_junit(source, output, {"tests/test_example.py::test_a",
                                                "tests/test_example.py::test_b"})
    ET.SubElement(suite, "testcase", classname="tests.test_example", name="test_b")
    ET.ElementTree(root).write(source)
    with pytest.raises(ValueError):
        nightly.sanitize_junit(source, output, {"tests/test_example.py::test_a"})


def test_parametrized_ipv6_node_keeps_colons_inside_parameter(tmp_path):
    source = tmp_path / "raw.xml"
    root = ET.Element("testsuite")
    ET.SubElement(root, "testcase", classname="tests.test_example", name="test_host[::1]")
    ET.ElementTree(root).write(source)
    nightly.sanitize_junit(source, tmp_path / "safe.xml", {"tests/test_example.py::test_host[::1]"})


def test_sanitized_outcome_rejects_unlisted_node_and_strips_extra(tmp_path):
    raw = tmp_path / "raw.json"
    raw.write_text(json.dumps({"collected": 1, "counts": {"passed": 1, "failed": 0,
        "skipped-not-configured": 0, "skipped-error": 0},
        "nodes": {"tests/test_example.py::test_a": "passed"}, "secret": "token"}))
    target = tmp_path / "safe.json"
    nightly.sanitize_outcome(raw, target, {"tests/test_example.py::test_a"})
    assert "token" not in target.read_text()
    with pytest.raises(ValueError):
        nightly.sanitize_outcome(raw, target, {"tests/test_other.py::test_a"})


def test_truncated_group_evidence_blocks_later_upstream(tmp_path):
    node = "tests/test_example.py::test_a"
    (tmp_path / "shard.json").write_text(json.dumps({"group": "read", "nodes": [node],
        "image_id": "sha256:old", "results": {"test": 1, "cleanup": 0}}))
    (tmp_path / "read.outcome.json").write_text(json.dumps({"collected": 1,
        "nodes": {node: "failed"}, "counts": {"passed": 0, "failed": 1,
        "skipped-not-configured": 0, "skipped-error": 0}}))
    (tmp_path / "read.xml").write_text("<truncated>")
    assert not nightly.group_evidence_complete(tmp_path, "read", {node}, "sha256:old", 1)


def test_group_outcome_must_match_junit_failure(tmp_path):
    node = "tests/test_example.py::test_a"
    (tmp_path / "shard.json").write_text(json.dumps({"group": "read", "nodes": [node],
        "image_id": "sha256:old", "results": {"test": 1, "cleanup": 0}}))
    (tmp_path / "read.outcome.json").write_text(json.dumps({"collected": 1,
        "nodes": {node: "failed"}, "counts": {"passed": 0, "failed": 1,
        "skipped-not-configured": 0, "skipped-error": 0}}))
    (tmp_path / "read.xml").write_text('<testsuite><testcase classname="tests.test_example" name="test_a"/></testsuite>')
    assert not nightly.group_evidence_complete(tmp_path, "read", {node}, "sha256:old", 1)


def test_offline_cleanup_must_be_confirmed_before_live(tmp_path):
    (tmp_path / "summary.json").write_text(json.dumps({"results": {"default": 0, "cleanup": 1}}))
    (tmp_path / "cleanup.log").write_text("cleanup failed")
    assert not nightly.offline_cleanup_ok(tmp_path)
    (tmp_path / "summary.json").write_text(json.dumps({"results": {"default": 1, "cleanup": 0}}))
    assert nightly.offline_cleanup_ok(tmp_path)


def test_successful_group_requires_artifact_evidence_directory(tmp_path):
    groups = {"read": [], "read-extra": []}
    assert not nightly.group_artifact_source(tmp_path, "read", groups)
    (tmp_path / "read-abc").mkdir()
    assert nightly.group_artifact_source(tmp_path, "read", groups) == tmp_path / "read-abc"
    (tmp_path / "read-extra-abc").mkdir()
    assert nightly.group_artifact_source(tmp_path, "read", groups) == tmp_path / "read-abc"
    (tmp_path / "read-def").mkdir()
    assert not nightly.group_artifact_source(tmp_path, "read", groups)


def test_auth_map_matches_existing_user_auth_guards():
    """New user-auth skips must be explicitly accounted for, not silently lost."""
    import ast
    expected = {}
    decorators = {"skip_if_no_user_login_flow": "login-password",
                  "skip_if_no_real_user_token_flow": "login-password",
                  "skip_if_no_user_token": "user-token"}
    for file in ("tests/test_e2e_real.py", "tests/test_browser_real_opt_in.py"):
        tree = ast.parse((ROOT / file).read_text())
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for decorator in node.decorator_list:
                    if isinstance(decorator, ast.Name) and decorator.id in decorators:
                        expected[f"{file}::{node.name}"] = decorators[decorator.id]
    manifest = json.loads((ROOT / "scripts/real_group_manifest.json").read_text())
    assert manifest.get("auth_requirements") == expected


def test_group_auth_preparation_keeps_nongroup_contract():
    from scripts.run_isolated_test_suite import required_auth_flags
    assert required_auth_flags("real", "auth-web") == ["--require-api"]
    assert required_auth_flags("real", None) == ["--require-all"]
    assert required_auth_flags("all", None) == ["--require-all"]
    assert required_auth_flags("recovery", None) == ["--require-api"]


def test_group_auth_selection_uses_compose_effective_environment(monkeypatch, tmp_path, capsys):
    from scripts.run_isolated_test_suite import resolved_group_environment
    path = tmp_path / "synthetic.env"
    path.write_text("TEST_USER_LOGIN=synthetic\nTEST_USER_PASSWORD=synthetic\n")
    calls = []
    def run(command, **kwargs):
        calls.append((command, kwargs))
        return CompletedProcess(command, 0, json.dumps({"services": {"test": {
            "environment": {"TEST_DOMAIN": "synthetic", "TEST_API_KEY": "synthetic",
                            "TEST_USER_LOGIN": "synthetic", "TEST_USER_PASSWORD": "synthetic"}}}}))
    monkeypatch.setattr(subprocess, "run", run)
    result = resolved_group_environment([str(path)])
    assert result["TEST_USER_LOGIN"] == "synthetic"
    command, kwargs = calls[0]
    assert command[-3:] == ["config", "--format", "json"]
    assert str(path.resolve()) in command
    assert kwargs["capture_output"] and kwargs["text"]
    assert not capsys.readouterr().out


def test_nightly_api_only_reaches_inventory(monkeypatch, tmp_path):
    env = {"TEST_DOMAIN": "synthetic", "TEST_API_KEY": "synthetic"}
    monkeypatch.setattr(nightly, "resolved_group_environment", lambda paths: env)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: CompletedProcess(a, 0, "sha256:" + "a" * 64))
    monkeypatch.setattr("sys.argv", ["nightly", "--evidence-dir", str(tmp_path / "evidence")])
    calls = []
    monkeypatch.setattr(nightly, "run_command", lambda name, *a: calls.append(name) or 1)
    assert nightly.main() == 1
    assert calls == ["inventory"]
    summary = json.loads((tmp_path / "evidence/artifact/summary.json").read_text())
    assert len(summary["not_configured"]) == 6
    assert summary["configured_nodes"] == 139


def test_direct_token_enables_only_its_existing_optional_node():
    from scripts.real_group_gate import configured_manifest, manifest_hash
    manifest = json.loads((ROOT / "scripts/real_group_manifest.json").read_text())
    api, _ = configured_manifest(manifest, {})
    direct, unavailable = configured_manifest(manifest, {"TEST_USER_TOKEN": "synthetic"})
    assert len(unavailable) == 5
    assert manifest_hash(api) != manifest_hash(direct)
    assert all(reason == "login-password" for reason in unavailable.values())


@pytest.mark.asyncio
async def test_prepare_derives_token_and_base_url_before_execution(tmp_path, monkeypatch, capsys):
    from scripts import prepare_real_test_auth as auth
    monkeypatch.setenv("TEST_DOMAIN", "synthetic")
    monkeypatch.setenv("TEST_API_KEY", "synthetic")
    monkeypatch.setenv("TEST_USER_LOGIN", "synthetic")
    monkeypatch.setenv("TEST_USER_PASSWORD", "synthetic")
    monkeypatch.delenv("TEST_USER_TOKEN", raising=False)
    async def exchange(*args, **kwargs):
        return "https://synthetic.invalid", "synthetic-derived-token"
    monkeypatch.setattr(auth, "exchange_user_token", exchange)
    path = tmp_path / "auth.env"
    await auth.prepare(path, require_api=True)
    assert path.read_text() == ("TEST_USER_TOKEN=synthetic-derived-token\n"
                                "TEST_USER_TOKEN_BASE_URL=https://synthetic.invalid\n")
    assert "synthetic-derived-token" not in capsys.readouterr().out


def _postprocess_command(tmp_path, *, fault=None, outcome="success", auth_mode="full",
                         observation="", diagnostics="", evidence_diagnostics="", default_nodes=(), postgres_nodes=(),
                         read_evidence=None):
    workflow = yaml.safe_load((ROOT / ".github/workflows/nightly.yml").read_text())
    step = workflow["jobs"]["nightly"]["steps"][-2]
    assert step["name"] == "Publish triage summary"
    run_root = tmp_path / "runner"
    evidence = run_root / "nightly-77-2"
    archive = evidence / "artifact"
    archive.mkdir(parents=True)
    if read_evidence is not None:
        copytree(read_evidence, evidence / "real")
    job_summary = tmp_path / "job-summary"
    job_output = tmp_path / "job-output"
    scripts = tmp_path / "tracked" / "scripts"
    scripts.mkdir(parents=True)
    for name in ("__init__.py", "nightly_regression.py", "real_group_gate.py", "offline_gate_manifest.py",
                 "run_isolated_test_suite.py", "isolated_run_state.py", "test_recovery_supervisor.py"):
        (scripts / name).write_bytes((ROOT / "scripts" / name).read_bytes())
    from scripts.offline_gate_manifest import inventory
    from scripts.real_group_gate import configured_manifest
    manifest = json.loads(nightly.MANIFEST.read_bytes())
    (scripts / "real_group_manifest.json").write_text(json.dumps(manifest))
    profiles = {"missing": {}, "token": {"TEST_USER_TOKEN": "synthetic"},
                "full": {"TEST_USER_LOGIN": "synthetic", "TEST_USER_PASSWORD": "synthetic"}}
    configured, absent = configured_manifest(manifest, profiles[auth_mode])

    def xml(path, allowed, failed=False):
        root = ET.Element("testsuites")
        suite = ET.SubElement(root, "testsuite")
        for (classname, node), node_id in nightly.expected_cases(set(allowed)).items():
            row = ET.SubElement(suite, "testcase", classname=classname, name=node)
            if failed and node_id == allowed[0]:
                ET.SubElement(row, "failure", message="synthetic-private-message")
        ET.ElementTree(root).write(path, encoding="unicode")

    if fault == "partial_auth_class":
        optional = next(iter(manifest["auth_requirements"]))
        absent = {optional: manifest["auth_requirements"][optional]}
        for nodes in configured["groups"].values():
            if optional in nodes:
                nodes.remove(optional)

    contours = {name: {"exit": 0, "seconds": 1}
                for name in ("inventory", "default", "postgres", *configured["groups"], "aggregate")}
    if outcome == "failure":
        contours["aggregate"]["exit"] = 1
        contours["read"]["exit"] = 1
    for name in ("default", "postgres"):
        allowed = [f"tests/test_synthetic_{name}.py::Probe::test_works[case]"]
        (scripts / f"{name}_node_inventory.json").write_text(json.dumps(inventory(allowed)))
        xml(archive / f"{name}.xml", allowed)
    for contour, nodes in (("default", default_nodes), ("postgres", postgres_nodes)):
        if nodes:
            (evidence / f"{contour}-nodes.json").write_text(json.dumps(nodes))
            (scripts / f"{contour}_node_inventory.json").write_text(json.dumps(inventory(nodes)))
    for name, allowed in configured["groups"].items():
        failed = name == "read" and outcome == "failure"
        xml(archive / f"{name}.xml", allowed, failed)
        statuses = {node: ("failed" if failed and index == 0 else "passed") for index, node in enumerate(allowed)}
        (archive / f"{name}.outcome.json").write_text(json.dumps({
            "collected": len(allowed), "nodes": statuses,
            "counts": {"passed": len(allowed) - int(failed), "failed": int(failed),
                       "skipped-not-configured": 0, "skipped-error": 0},
        }))
    summary = {"groups": contours, "result": "passed" if outcome == "success" else "failed",
               "configured_nodes": sum(map(len, configured["groups"].values())), "not_configured": absent}
    (archive / "summary.json").write_text(json.dumps(summary))
    lines = ["## Nightly regression", "", "| Contour | Exit | Seconds | Status |",
             "| --- | ---: | ---: | --- |"]
    lines.extend(f"| {name} | {row['exit']} | {row['seconds']} | completed |"
                 for name, row in contours.items())
    lines.append(f"\nConfigured real/browser nodes: {summary['configured_nodes']}; "
                 f"not configured (optional auth): {len(absent)}. "
                 "Result covers configured nodes; absent auth coverage is listed below.")
    lines.extend(f"- Not configured ({reason}): `{node}`" for node, reason in absent.items())
    lines.append(f"\nResult: **{summary['result']}**")
    for path in (evidence / "summary.md", archive / "summary.md"):
        path.write_text("\n".join(lines) + "\n")
    if fault == "extra":
        (archive / "unexpected.txt").write_text("synthetic-private-message")
    elif fault == "summary_mismatch":
        (archive / "summary.md").write_text("stale summary\n")
    elif fault == "missing":
        (archive / "default.xml").unlink()
    elif fault == "symlink":
        external = tmp_path / "outside"
        external.write_text("synthetic-private-message")
        selected = archive / "summary.json"
        selected.unlink()
        selected.symlink_to(external)
    elif fault == "status_mismatch":
        chosen = archive / "read.outcome.json"
        data = json.loads(chosen.read_text())
        data["nodes"][next(iter(data["nodes"]))] = "failed"
        data["counts"]["passed"] -= 1
        data["counts"]["failed"] += 1
        chosen.write_text(json.dumps(data))
    elif fault == "bad_inventory":
        xml(archive / "default.xml", ["tests/test_synthetic_default.py::test_other"])
    elif fault == "bad_result":
        summary["result"] = "passed" if outcome == "failure" else "failed"
        (archive / "summary.json").write_text(json.dumps(summary))
    elif fault == "bad_count":
        summary["configured_nodes"] = True
        (archive / "summary.json").write_text(json.dumps(summary))
    elif fault == "missing_receipt":
        (evidence / "summary.md").unlink()
    elif fault == "missing_aggregate":
        del summary["groups"]["aggregate"]
        (archive / "summary.json").write_text(json.dumps(summary))
    elif fault == "invalid_exclusion":
        summary["not_configured"] = {"unknown-node": "login-password"}
        (archive / "summary.json").write_text(json.dumps(summary))
    elif fault == "duplicate_json":
        (archive / "summary.json").write_text('{"result":"failed","result":"passed"}')
    elif fault == "receipt_rows":
        summary["groups"]["default"]["seconds"] = 2
        (archive / "summary.json").write_text(json.dumps(summary))
    elif fault == "duplicate_outcome":
        path = archive / "read.outcome.json"
        path.write_text(path.read_text().replace('"collected":', '"collected": 0, "collected":', 1))
    elif fault == "report_text":
        first = archive / "read.xml"
        tree = ET.parse(first)
        ET.SubElement(tree.find(".//testcase"), "system-out").text = "synthetic-private-message"
        tree.write(first)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    git = bin_dir / "git"
    git.write_text(f"""#!{os.sys.executable}
import json, os, sys, tarfile
with open(os.environ["SYNTHETIC_TRACE"], "a") as trace:
    trace.write(json.dumps(["git", sys.argv[1:]]) + "\\n")
if sys.argv[1:] == ["rev-parse", "--verify", "HEAD"]:
    print("b"*40)
elif sys.argv[1:] == ["archive", "b"*40, "scripts"]:
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as archive:
        archive.add(os.environ["SYNTHETIC_TRACKED"], arcname="scripts")
elif len(sys.argv) == 3 and sys.argv[1] == "show" and sys.argv[2] in (
    "b"*40 + ":scripts/default_node_inventory.json", "b"*40 + ":scripts/postgres_node_inventory.json",
):
    from pathlib import Path
    print((Path(os.environ["SYNTHETIC_TRACKED"]) / Path(sys.argv[2]).name).read_text())
else:
    raise SystemExit(2)
""")
    git.chmod(0o700)
    docker = bin_dir / "docker"
    docker.write_text(f"""#!{os.sys.executable}
import json, os, subprocess, sys
args = sys.argv[1:]
with open(os.environ["SYNTHETIC_TRACE"], "a") as trace:
    trace.write(json.dumps(["docker", args]) + "\\n")
if args[:2] == ["image","inspect"]:
    print("sha256:" + "a"*64)
    raise SystemExit(0)
assert args[0] == "run" and args[args.index("--network")+1] == "none"
assert "--read-only" in args and args[args.index("--pull")+1] == "never"
assert not any(item in args for item in ("--env", "-e", "--env-file", "--privileged"))
mounts = {{}}
for pos, arg in enumerate(args):
    if arg != "--mount":
        continue
    options = dict(field.split("=", 1) for field in args[pos+1].split(",") if "=" in field)
    mounts[options["dst"]] = options["src"]
    assert options["dst"] == "/output" or "readonly" in args[pos+1].split(",")
assert set(mounts) == {{"/app/scripts", "/input", "/local-summary", "/output"}}
tail = args[args.index("sha256:" + "a"*64)+1:]
assert tail[:2] == ["python","-"]
from pathlib import Path
assert {{Path(p).name for p in mounts.values()}} >= {{"scripts", "artifact", "summary.md"}}
raise SystemExit(subprocess.run(
    [sys.executable, "-", *(mounts.get(arg, arg) for arg in tail[2:])],
    cwd=Path(mounts["/app/scripts"]).parent, check=False,
).returncode)
""")
    docker.chmod(0o700)
    rm = bin_dir / "rm"
    rm.write_text(f"""#!{os.sys.executable}
import json, os, subprocess, sys
with open(os.environ["SYNTHETIC_TRACE"], "a") as trace:
    trace.write(json.dumps(["rm", sys.argv[1:]]) + "\\n")
if os.environ["SYNTHETIC_CLEANUP"] == "fail":
    raise SystemExit(1)
raise SystemExit(subprocess.run(["/bin/rm", *sys.argv[1:]], check=False).returncode)
""")
    rm.chmod(0o700)
    env = {"PATH": str(bin_dir) + os.pathsep + os.environ["PATH"], "RUNNER_TEMP": str(run_root),
           "GITHUB_OUTPUT": str(job_output), "GITHUB_STEP_SUMMARY": str(job_summary),
           "GITHUB_RUN_ID": "77", "GITHUB_RUN_ATTEMPT": "2", "GITHUB_SHA": "c" * 40,
           "PRE_TRIAGE_STATUS": outcome, "REGRESSION_OUTCOME": outcome,
           "NIGHTLY_OBSERVATION": observation, "NIGHTLY_DIAGNOSTICS": diagnostics,
           "NIGHTLY_EVIDENCE_DIAGNOSTICS": evidence_diagnostics,
           "SYNTHETIC_TRACKED": str(scripts), "SYNTHETIC_TRACE": str(tmp_path / "publication-trace.jsonl"),
           "SYNTHETIC_CLEANUP": "fail" if fault == "cleanup" else "success",
           "PYTHONDONTWRITEBYTECODE": "1"}
    run = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", step["run"]], env=env,
                         capture_output=True, check=False, cwd=tmp_path)
    return run, job_output.read_text(), job_summary.read_text(), archive


@pytest.mark.parametrize(("auth_mode", "excluded"), [("full", 0), ("token", 5), ("missing", 6)])
def test_stage539_postprocessing_republishes_only_revalidated_attempt(tmp_path, auth_mode, excluded):
    run, outputs, summary, archive = _postprocess_command(tmp_path, auth_mode=auth_mode)
    assert run.returncode == 0
    values = dict(line.split("=", 1) for line in outputs.splitlines())
    assert values["artifact_ready"] == "true"
    public = Path(values["artifact_path"])
    assert public.is_dir() and public != archive
    report = json.loads((public / "summary.json").read_text())
    assert report["checkout_sha"] == "b" * 40 and "c" * 40 not in summary
    assert report["run_id"] == "77" and report["attempt"] == "2"
    assert report["not_configured_count"] == excluded
    assert report["recorded_result"] == "passed"
    assert report["scope"] == "configured_run"
    upload = yaml.safe_load((ROOT / ".github/workflows/nightly.yml").read_text())["jobs"]["nightly"]["steps"][-1]
    assert upload["with"]["path"] == "${{ steps.triage.outputs.artifact_path }}"


@pytest.mark.parametrize("fault", ["extra", "summary_mismatch", "missing", "symlink", "status_mismatch",
                                    "bad_inventory", "bad_result", "bad_count", "missing_receipt",
                                    "missing_aggregate", "invalid_exclusion", "duplicate_json", "cleanup"])
def test_stage539_postprocessing_failure_never_publishes_stale_archive(tmp_path, fault):
    run, outputs, summary, archive = _postprocess_command(tmp_path, fault=fault)
    assert run.returncode == 1
    assert "artifact_ready=false" in outputs and "artifact_path=" not in outputs
    assert "archive_unverified" in summary and "synthetic-private-message" not in summary
    assert archive.is_dir()


def test_stage539_postprocessing_resanitizes_legacy_xml(tmp_path):
    run, outputs, summary, archive = _postprocess_command(tmp_path, fault="report_text")
    assert run.returncode == 0
    output = dict(line.split("=", 1) for line in outputs.splitlines())
    assert "synthetic-private-message" in (archive / "read.xml").read_text()
    assert "synthetic-private-message" not in (Path(output["artifact_path"]) / "read.xml").read_text()


def test_stage539_postprocessing_missing_archive_keeps_earlier_failure(tmp_path):
    run, outputs, summary, _ = _postprocess_command(tmp_path, fault="missing_receipt", outcome="failure")
    assert run.returncode == 0
    assert "artifact_ready=false" in outputs and "archive_unverified" in summary


def test_stage539_postprocessing_never_uploads_archive_after_failed_producer(tmp_path):
    run, outputs, summary, archive = _postprocess_command(tmp_path, outcome="failure")
    assert run.returncode == 0
    assert "artifact_ready=false" in outputs and "artifact_path=" not in outputs
    assert "archive_unverified" in summary and "failure" in summary
    assert archive.is_dir()


@pytest.mark.parametrize("fault", ["receipt_rows", "partial_auth_class", "duplicate_outcome"])
def test_stage539_postprocessing_checks_complete_original_receipt(tmp_path, fault):
    run, outputs, summary, _ = _postprocess_command(tmp_path, fault=fault)
    assert run.returncode == 1
    assert "artifact_ready=false" in outputs and "artifact_path=" not in outputs
    assert "archive_unverified" in summary


def _stage539_attempt(tmp_path, monkeypatch, scenario, *, read_stop=None, postgres_case=None, auth_case=None):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    manifest = checkout / "manifest.json"
    legacy = scenario in {"normal", "legacy_cleanup_zero", "write_failure", "offline_report",
                          "deep_after_default", "deep_after_image", "deep_reached"}
    names = ("write-restore", "read") if legacy else tuple(json.loads(nightly.MANIFEST.read_bytes())["groups"])
    groups = {name: [f"tests/test_synthetic.py::test_{name.replace('-', '_')}"] for name in names}
    if scenario == "read_producer_failure":
        groups["read"] = json.loads(nightly.MANIFEST.read_bytes())["groups"]["read"]
    manifest.write_text(json.dumps({
        "schema_version": 1, "marker_expression": "real_api or real_browser", "groups": groups,
    }))
    evidence = tmp_path / "evidence"
    output = tmp_path / "step-output"
    output.touch()
    monkeypatch.setattr(nightly, "ROOT", checkout)
    monkeypatch.setattr(nightly, "MANIFEST", manifest)
    monkeypatch.setattr(nightly, "resolved_group_environment",
                        lambda paths: {"TEST_DOMAIN": "synthetic", "TEST_API_KEY": "synthetic"})
    monkeypatch.setattr("sys.argv", ["nightly", "--evidence-dir", str(evidence)])
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_RUN_ID", "77")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    monkeypatch.setenv("NIGHTLY_CHECKOUT", "b" * 40)
    trace = []
    image = "sha256:" + "a" * 64
    aggregate = (7 if scenario.startswith("deep_after") else
                 int((not legacy and scenario != "success") or scenario == "write_failure"))

    def inspect(command, **kwargs):
        ordinal = sum(row[0] == "inspect" for row in trace)
        changed = ((scenario == "deep_after_image" and ordinal > 0)
                   or (scenario in {"image_changed", "double_guard"} and ordinal == 2))
        code = 13 if scenario == "image_inspect_failed" and ordinal == 2 else 0
        unavailable = scenario == "image_inspect_unavailable" and ordinal == 2
        trace.append(("inspect", {"argv": command, "exit": None if unavailable else code,
                                  "exception": "OSError" if unavailable else None}))
        if unavailable:
            raise OSError("synthetic-private-message")
        return CompletedProcess(command, code, "sha256:" + "c" * 64 if changed else image)

    def reports(directory, label, node, code):
        directory.mkdir()
        (classname, method), = nightly.expected_cases({node})
        (directory / f"{label}.xml").write_text(
            f'<testsuite><testcase classname="{classname}" name="{method}">'
            + ('<failure message="synthetic-private-message"/>' if code else '')
            + '</testcase></testsuite>')
        return directory

    def command(name, argv, path, results):
        code = (aggregate if name == "aggregate" else
                int((name == "default" and scenario.startswith("default_"))
                    or (name == "postgres" and (scenario == "offline_report" or postgres_case is not None))
                    or (name == "write-restore" and scenario in {"write_failure", "write_failure_manifest"})
                    or (name == "read" and not legacy and scenario not in {
                        "success", "write_failure_manifest", "read_disagreement"})))
        trace.append((name, argv, code))
        results[name] = {"exit": code, "seconds": 1}
        if name in ("default", "postgres"):
            node = f"tests/test_synthetic.py::test_{name}"
            directory = reports(path / name, name, node, code)
            gate = checkout / ".stage465-default-gate.json" if name == "default" else directory / "postgres-gate.json"
            gate.write_text(json.dumps({"contour": name, "complete": True, "nodes": [node]}))
            (path / f"{name}-nodes.json").write_text(json.dumps([node]))
            cleanup = int(name == "default" and scenario == "deep_after_default")
            summary = json.dumps({"results": {"cleanup": False if scenario == "legacy_cleanup_zero" else cleanup}})
            if name == "postgres" and scenario.startswith("deep_"):
                summary = '{"results":{"cleanup":' + "[" * 20000 + "0" + "]" * 20000 + "}}"
            (directory / "summary.json").write_text(summary)
            (directory / "cleanup.log").touch()
            if name == "postgres" and postgres_case:
                from scripts.offline_gate_manifest import inventory

                steps = {"startup": 125, "cleanup": 0} if postgres_case == "startup" else {"postgres": 1, "cleanup": 0}
                (directory / "summary.json").write_text(json.dumps({
                    "sha": ("a" if postgres_case == "stale" else "b") * 40,
                    "steps": steps, "results": steps,
                }))
                (directory / "postgres-failure").write_text(
                    "pytest 2\n" if postgres_case == "mismatch" else "pytest 1\n")
                raw = directory / "postgres.xml"
                if postgres_case == "invalid":
                    raw.write_text("<invalid")
                elif postgres_case == "linked":
                    target = raw.rename(path / "detached-postgres.xml")
                    raw.symlink_to(target)
                elif postgres_case in ("missing", "startup"):
                    raw.unlink()
                inventory_path = checkout / "scripts/postgres_node_inventory.json"
                inventory_path.parent.mkdir(exist_ok=True)
                inventory_path.write_text(json.dumps(inventory(
                    [node if postgres_case != "inventory" else "tests/test_synthetic.py::test_other"])))
            if name == "default" and scenario == "offline_report":
                (directory / "default.xml").unlink()
                (directory / "default.xml").mkdir()
                gate.write_text("[]")
            if name == "default" and scenario.startswith("default_"):
                from scripts.offline_gate_manifest import inventory

                raw = directory / "default.xml"
                if scenario in {"default_missing", "default_startup"}:
                    raw.unlink()
                if scenario == "default_invalid":
                    raw.write_text("<invalid")
                if scenario in {"default_valid", "default_unproven_node"}:
                    tree = ET.parse(raw)
                    for test in ("test_b", "test_a[synthetic-private-message]"):
                        case = ET.SubElement(tree.getroot(), "testcase", classname="tests.test_synthetic", name=test)
                        ET.SubElement(case, "failure", message="synthetic-private-message")
                    tree.write(raw)
                    nodes = [node, "tests/test_synthetic.py::test_b",
                             "tests/test_synthetic.py::test_a[synthetic-private-message]"]
                    (path / "default-nodes.json").write_text(json.dumps(nodes))
                    inventory_path = checkout / "scripts/default_node_inventory.json"
                    inventory_path.parent.mkdir()
                    inventory_path.write_text(json.dumps(inventory(nodes if scenario == "default_valid" else [node])))
                steps = {"cleanup": 0}
                if scenario == "default_startup":
                    steps["startup"] = 125
                elif scenario != "default_missing":
                    steps["default"] = 1
                (directory / "summary.json").write_text(json.dumps({
                    "results": steps, "steps": steps, "sha": "b" * 40,
                }))
        elif name in groups:
            path = Path(argv[-1])
            nodes = groups[name]
            node = nodes[0]
            if name == "read" and (read_stop is not None or auth_case is not None):
                directory = path / "read-0123456789ab"
                directory.mkdir()
                if auth_case is None:
                    index_group, checkout_sha, step_code = read_stop
                    summary = {"sha": checkout_sha, "results": {"startup": 125, "cleanup": 0},
                               "steps": {"startup": step_code, "cleanup": 0}}
                else:
                    index_group = "read"
                    pending = auth_case in ("launch_failed", "pending")
                    auth_exit = 125 if auth_case == "compose_failure" else 1
                    summary = {"sha": ("a" if auth_case == "stale" else "b") * 40,
                               "results": {"cleanup": 0},
                               "steps": {"auth": None if pending else auth_exit, "cleanup": 0}}
                    if auth_case == "launch_failed":
                        summary["auth_launch_failed"] = True
                    if not pending:
                        summary["results"]["auth"] = auth_exit
                    if auth_case not in ("launch_failed", "missing", "pending"):
                        marker = "configuration" if auth_case in ("stale", "compose_failure") else auth_case
                        (directory / "auth-failure").write_text(marker + "\n")
                (directory / "summary.json").write_text(json.dumps(summary))
                (path / "attempts.jsonl").write_text(json.dumps({
                    "group": index_group, "directory": directory.name,
                }) + "\n")
                return code
            test_code = 0 if name == "read" and scenario in {"cleanup_missing", "cleanup_failed"} else code
            read_producer_failure = name == "read" and scenario == "read_producer_failure"
            directory = reports(path / ("read-0123456789ab" if read_producer_failure else f"{name}-synthetic"),
                                name, node, test_code)
            summary = {"results": {"cleanup": 0, "real-group": test_code},
                       "steps": {"cleanup": 0, "real-group": test_code}}
            if read_producer_failure:
                summary["sha"] = "b" * 40
                raw = directory / "read.xml"
                tree = ET.parse(raw)
                for classname, method in nightly.expected_cases(set(nodes[1:])):
                    ET.SubElement(tree.getroot(), "testcase", classname=classname, name=method)
                tree.write(raw)
            (directory / "summary.json").write_text(json.dumps(summary))
            shard = {"group": name, "nodes": nodes, "image_id": image,
                     "results": {"test": test_code, "cleanup": 0}}
            counts = dict.fromkeys(nightly.COUNTS, 0)
            status = "failed" if test_code else "passed"
            counts[status] = 1
            counts["passed"] += len(nodes) - 1
            outcome = {"counts": counts, "nodes": {node: status, **dict.fromkeys(nodes[1:], "passed")},
                       "collected": len(nodes)}
            if name == "read":
                if scenario in {"evidence_incomplete", "double_guard"}:
                    outcome["collected"] = 0
                if scenario == "summary_missing":
                    (directory / "summary.json").unlink()
                elif scenario == "invalid_results":
                    (directory / "summary.json").write_text('{"results":[]}')
                elif scenario == "cleanup_missing":
                    summary["results"].pop("cleanup")
                    summary["steps"]["cleanup"] = None
                    shard["results"]["cleanup"] = 1
                    (directory / "summary.json").write_text(json.dumps(summary))
                elif scenario == "cleanup_failed":
                    summary["results"]["cleanup"] = 9
                    summary["steps"]["cleanup"] = 9
                    shard["results"]["cleanup"] = 1
                    (directory / "summary.json").write_text(json.dumps(summary))
                elif scenario == "ambiguous_source":
                    (path / "read-second").mkdir()
                elif scenario == "read_reports":
                    (directory / "read.xml").unlink()
                    outcome["collected"] = 0
                elif scenario == "read_disagreement":
                    tree = ET.parse(directory / "read.xml")
                    ET.SubElement(tree.find(".//testcase"), "failure", message="synthetic-private-message")
                    tree.write(directory / "read.xml")
                elif scenario == "read_junit_encoding":
                    (directory / "summary.json").unlink()
                    (directory / "read.xml").write_bytes(
                        b'<?xml version="1.0" encoding="synthetic_bad_encoding"?><testsuite />')
                elif scenario == "read_shard_result_missing":
                    shard["results"].pop("test")
                elif scenario == "read_shard_result_null":
                    shard["results"]["test"] = None
                elif scenario == "read_shard_result_text":
                    shard["results"]["test"] = "synthetic-private-message"
                elif scenario == "read_producer_failure":
                    shard["results"]["cleanup"] = 1
            if name == "write-restore" and scenario == "write_failure_manifest":
                shard["results"]["cleanup"] = 1
            (directory / "shard.json").write_text(json.dumps(shard))
            if name == "read" and scenario == "read_shard_missing":
                (directory / "shard.json").unlink()
            (directory / f"{name}.outcome.json").write_text(json.dumps(outcome))
            with (path / "attempts.jsonl").open("a") as stream:
                stream.write(json.dumps({"group": name, "directory": directory.name}) + "\n")
        return code

    original_guard = nightly.offline_cleanup_ok
    original_sanitizer = nightly.sanitize_junit

    def observe_guard(path, **kwargs):
        trace.append(("cleanup", path.name))
        return original_guard(path, **kwargs)

    def sanitize(source, target, allowed):
        if scenario == "group_sanitize" and source.name == "read.xml":
            raise ValueError("synthetic-private-message")
        return original_sanitizer(source, target, allowed)

    monkeypatch.setattr(nightly, "subprocess", SimpleNamespace(run=inspect))
    monkeypatch.setattr(nightly, "run_command", command)
    monkeypatch.setattr(nightly, "offline_cleanup_ok", observe_guard)
    monkeypatch.setattr(nightly, "sanitize_junit", sanitize)
    try:
        outcome = nightly.main()
    except (AttributeError, LookupError, RecursionError) as error:
        outcome = type(error).__name__
    normalized = json.dumps({"trace": trace, "outcome": outcome,
                             "artifact": (evidence / "artifact").is_dir()}, indent=2)
    (tmp_path / "dispatch.json").write_text(normalized.replace(str(tmp_path), "<fixture>") + "\n")
    outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
    return json.loads((tmp_path / "dispatch.json").read_bytes()), outputs


@pytest.mark.parametrize(("scenario", "exit_code", "exception", "stop", "aggregate"), [
    ("normal", 0, None, None, 0),
    ("legacy_cleanup_zero", 0, None, None, 0),
    ("write_failure", 1, None, None, 1),
    ("offline_report", None, AttributeError, None, None),
    ("deep_after_default", 1, None, "default_cleanup", 7),
    ("deep_after_image", 1, None, "image", 7),
    ("deep_reached", None, RecursionError, None, None),
])
def test_stage539_observer_preserves_nightly_execution(
        tmp_path, monkeypatch, scenario, exit_code, exception, stop, aggregate):
    dispatch, outputs = _stage539_attempt(tmp_path, monkeypatch, scenario)
    assert dispatch["outcome"] == (exception.__name__ if exception else exit_code)
    labels = [row[0] for row in dispatch["trace"] if row[0] not in {"inspect", "cleanup"}]
    assert labels[:3] == ["inventory", "default", "postgres"]
    expected_live = ([] if exception or stop else
                     ["write-restore"] if scenario == "write_failure" else ["write-restore", "read"])
    assert labels[3:] == expected_live + (["aggregate"] if aggregate is not None else [])
    payload = outputs["observation"]
    record = json.loads(payload)
    assert record["commands"] == {
        "inventory": 0, "default": 0, "postgres": int(scenario == "offline_report"), "aggregate": aggregate,
    }
    assert record["exit"] == exit_code
    assert record["offline_reports_failed"] == (["default"] if scenario == "offline_report" else [])
    assert record["offline_stop"] == stop
    details = json.loads(outputs["diagnostics"])
    assert details["observation"] == record
    if scenario == "deep_reached":
        assert details["cleanup"]["postgres"] == "unverified"
        assert ["postgres", "cleanup_unreadable"] in details["reasons"]
    outcome = "success" if exit_code == 0 else "failure"
    run, published, summary, _ = _postprocess_command(
        tmp_path / "publish", fault="missing", outcome=outcome, observation=payload,
        diagnostics=outputs["diagnostics"],
    )
    assert run.returncode == int(outcome == "success")
    assert published == "artifact_ready=false\n"
    assert "archive_unverified" in summary and "synthetic-private-message" not in summary
    assert "Run 77, attempt 2" in summary
    if scenario == "offline_report":
        assert "default: artifact_sanitize_failed" in summary
        assert "postgres: offline_command_failed (exit 1)" in summary
    if stop:
        assert f"Live groups blocked: {stop}" in summary
        assert "postgres cleanup: not checked" in summary
        assert "aggregate: exit 7" in summary
    if scenario == "deep_reached":
        assert "postgres cleanup: unverified" in summary
        assert "aggregate: not observed" in summary


@pytest.mark.parametrize(("scenario", "reason", "stopped"), [
    ("success", None, False),
    ("read_failure", None, False),
    ("evidence_incomplete", "evidence_incomplete", True),
    ("summary_missing", "summary_unavailable", True),
    ("invalid_results", "results_invalid", True),
    ("cleanup_missing", "cleanup_result_missing", True),
    ("cleanup_failed", "cleanup_failed", True),
    ("image_changed", "image_changed", True),
    ("image_inspect_failed", "image_inspection_failed", True),
    ("image_inspect_unavailable", "image_inspection_unavailable", True),
    ("double_guard", "evidence_incomplete", True),
    ("write_failure_manifest", "write_failed", True),
    ("ambiguous_source", "artifact_source_unverified", False),
    ("group_sanitize", "artifact_sanitize_failed", False),
])
def test_stage539_guard_observations_keep_original_results(tmp_path, monkeypatch, scenario, reason, stopped):
    dispatch, outputs = _stage539_attempt(tmp_path, monkeypatch, scenario)
    code = int(scenario != "success")
    assert dispatch["outcome"] == code
    assert json.loads(outputs["observation"])["commands"]["aggregate"] == code
    details = json.loads(outputs["diagnostics"])
    read_code = 0 if scenario == "write_failure_manifest" else code
    assert details["read"] == read_code
    expected = ["read", "auth-web", "write-restore", "report-ai", "report-ai-420", "report-ai-422", "export", "workers"]
    offset = 3 if scenario == "write_failure_manifest" else 1
    assert details["blocked"] == (expected[offset:] if stopped else [])
    if scenario in {"cleanup_missing", "cleanup_failed", "write_failure_manifest"}:
        phase = "write-restore" if scenario == "write_failure_manifest" else "read"
        directory = tmp_path / "evidence" / "real" / f"{phase}-synthetic"
        summary = json.loads((directory / "summary.json").read_bytes())
        shard = json.loads((directory / "shard.json").read_bytes())
        test_code = int(phase == "write-restore")
        assert summary["results"]["real-group"] == summary["steps"]["real-group"] == test_code
        assert shard["results"] == {"test": test_code, "cleanup": 1}
        if scenario == "cleanup_missing":
            assert "cleanup" not in summary["results"] and summary["steps"]["cleanup"] is None
            assert [phase, "cleanup_failed"] not in details["reasons"]
        else:
            assert summary["results"]["cleanup"] == summary["steps"]["cleanup"] == (
                9 if scenario == "cleanup_failed" else 0)
    if reason:
        phase = "write-restore" if scenario == "write_failure_manifest" else "read"
        assert [phase, reason] in details["reasons"]
    if scenario == "double_guard":
        assert ["read", "image_changed"] in details["reasons"]
    if scenario in {"ambiguous_source", "group_sanitize"}:
        assert not dispatch["artifact"]
    run, published, summary, _ = _postprocess_command(
        tmp_path / "publish", outcome="failure" if code else "success",
        fault=None if code else "missing", observation=outputs["observation"],
        diagnostics=outputs["diagnostics"],
    )
    assert run.returncode == int(code == 0) and published == "artifact_ready=false\n"
    assert ("read: contour_command_failed (exit 1)" if read_code else "read: exit 0") in summary
    assert "Root cause: unavailable" in summary
    assert "synthetic-private-message" not in summary
    if reason:
        assert reason in summary


@pytest.mark.parametrize("fault", ["injected_text", "boolean_read", "wrong_observation"])
def test_stage539_invalid_extension_keeps_verified_observation(tmp_path, fault):
    record = {"checkout": "b" * 40, "run": "77", "attempt": "2", "exit": 1,
              "commands": {"inventory": 0, "default": 1, "postgres": 0, "aggregate": 1},
              "offline_reports_failed": ["default"], "offline_stop": "image"}
    details = {"observation": record.copy(), "read": None, "blocked": [], "reasons": [],
               "cleanup": {"default": "not_checked", "postgres": "not_checked"}}
    if fault == "injected_text":
        details["reasons"] = [["read", "synthetic-private-message"]]
    elif fault == "boolean_read":
        details["read"] = False
    elif fault == "wrong_observation":
        details["observation"]["attempt"] = "1"
    payload = json.dumps(record, separators=(",", ":"))
    baseline = _postprocess_command(tmp_path / "baseline", outcome="failure", observation=payload)
    changed = _postprocess_command(tmp_path / "changed", outcome="failure", observation=payload,
                                   diagnostics=json.dumps(details, separators=(",", ":")))
    assert (baseline[0].returncode, baseline[1], baseline[2]) == (changed[0].returncode, changed[1], changed[2])
    assert "default: offline_command_failed (exit 1)" in changed[2]
    assert "default: artifact_sanitize_failed" in changed[2]
    assert "aggregate: exit 1" in changed[2]
    assert "Live groups blocked: image" in changed[2]
    assert "synthetic-private-message" not in changed[2]


@pytest.mark.parametrize("fault", ["wrong_checkout", "wrong_attempt", "wrong_run", "wrong_exit",
                                    "injected_text", "impossible_order", "duplicate_key", "boolean_code",
                                    "returned_before_offline", "returned_without_aggregate"])
def test_stage539_unverified_observation_uses_fixed_fallback(tmp_path, fault):
    record = {
        "checkout": "b" * 40, "run": "77", "attempt": "2", "exit": None,
        "commands": {"inventory": 0, "default": 0, "postgres": 1, "aggregate": None},
        "offline_reports_failed": ["default"], "offline_stop": None,
    }
    if fault == "wrong_checkout":
        record["checkout"] = "c" * 40
    elif fault == "wrong_attempt":
        record["attempt"] = "1"
    elif fault == "wrong_run":
        record["run"] = "78"
    elif fault == "wrong_exit":
        record["exit"] = 0
    elif fault == "injected_text":
        record["offline_reports_failed"] = ["synthetic-private-message"]
    elif fault == "impossible_order":
        record["commands"]["default"] = None
    elif fault == "boolean_code":
        record["commands"]["default"] = False
    elif fault == "returned_before_offline":
        record["exit"] = 1
        record["commands"].update(default=None, postgres=None)
        record["offline_reports_failed"] = []
    elif fault == "returned_without_aggregate":
        record["exit"] = 1
        record["commands"]["postgres"] = 0
        record["offline_reports_failed"] = []
    payload = json.dumps(record, separators=(",", ":"))
    if fault == "duplicate_key":
        payload = payload.replace('"attempt":"2"', '"attempt":"1","attempt":"2"')

    run, outputs, summary, _ = _postprocess_command(
        tmp_path, outcome="failure", fault="missing", observation=payload,
    )
    assert run.returncode == 0
    assert outputs == "artifact_ready=false\n"
    assert summary == (
        "## Nightly regression\n\nCheckout: `" + "b" * 40
        + "`. Prior job status: `failure`. archive_unverified.\n"
        "\nRun 77, attempt 2. Regression step: `failure`.\n"
    )


@pytest.mark.parametrize(("scenario", "state", "steps", "node"), [
    ("default_valid", "verified", {"default": 1}, "tests/test_synthetic.py::test_b"),
    ("default_missing", "missing", {}, None),
    ("default_invalid", "invalid", {"default": 1}, None),
    ("default_startup", "missing", {"startup": 125}, None),
    ("default_unproven_node", "verified", {"default": 1}, None),
])
def test_stage5393_default_report_and_failure_evidence(tmp_path, monkeypatch, scenario, state, steps, node):
    dispatch, outputs = _stage539_attempt(tmp_path, monkeypatch, scenario)
    observed = json.loads(outputs["observation"])
    assert observed["commands"]["default"] == 1 and dispatch["outcome"] == 1
    assert observed["offline_reports_failed"] == (["default"] if state == "invalid" else [])
    extension = json.loads(outputs["evidence_diagnostics"])
    assert extension["default"] == {"junit": state, "failed_steps": steps, "failed_node": node}
    nodes = json.loads((tmp_path / "evidence/default-nodes.json").read_text())
    result, publication, summary, _ = _postprocess_command(
        tmp_path / "publish", fault="missing", outcome="failure", observation=outputs["observation"],
        diagnostics=outputs["diagnostics"], evidence_diagnostics=outputs["evidence_diagnostics"],
        default_nodes=nodes,
    )
    assert result.returncode == 0 and publication == "artifact_ready=false\n"
    assert f"default JUnit: {state}" in summary
    formatted = ", ".join(f"{step} (exit {code})" for step, code in steps.items())
    assert f"default failed steps: {formatted or 'unavailable'}" in summary
    assert f"default failed node: {f'`{node}`' if node else 'unavailable'}" in summary
    assert "synthetic-private-message" not in summary


@pytest.mark.parametrize(("scenario", "checks", "rejected", "blocked"), [
    ("read_failure", ("verified", "verified", "verified", "verified"), [], False),
    ("read_reports", ("verified", "missing", "invalid", "not_checked"), ["junit", "outcome"], True),
    ("read_shard_missing", ("missing", "verified", "verified", "verified"), [], True),
    ("read_disagreement", ("verified", "verified", "verified", "mismatch"), [], True),
    ("group_sanitize", ("verified", "verified", "verified", "verified"), ["junit"], False),
    ("read_shard_result_missing", ("invalid", "verified", "verified", "verified"), [], False),
    ("read_shard_result_null", ("invalid", "verified", "verified", "verified"), [], False),
    ("read_shard_result_text", ("invalid", "verified", "verified", "verified"), [], False),
    ("read_producer_failure", ("invalid", "verified", "verified", "verified"), [], True),
])
def test_stage5393_read_report_and_sanitization_evidence(tmp_path, monkeypatch, scenario, checks, rejected, blocked):
    dispatch, outputs = _stage539_attempt(tmp_path, monkeypatch, scenario)
    previous = json.loads(outputs["diagnostics"])
    parts = ("shard", "junit", "outcome", "agreement")
    assert dispatch["outcome"] == 1
    assert len(previous["blocked"]) == (7 if blocked else 0)
    assert previous["reasons"].count(["read", "artifact_sanitize_failed"]) == len(rejected)
    read = json.loads(outputs["evidence_diagnostics"])["read"]
    if scenario == "read_producer_failure":
        outcome = tmp_path / "evidence" / "real" / "read-0123456789ab" / "read.outcome.json"
        failed, = (node for node, status in json.loads(outcome.read_bytes())["nodes"].items() if status == "failed")
        assert read.pop("failed_node") == failed
        assert read.pop("failed_step") == ["real-group", 1]
    assert read == {
        **dict(zip(parts, checks)), "cleanup_exit": 0, "sanitize_failed": rejected,
    }
    result, publication, summary, _ = _postprocess_command(
        tmp_path / "publish", fault="missing", outcome="failure", observation=outputs["observation"],
        diagnostics=outputs["diagnostics"], evidence_diagnostics=outputs["evidence_diagnostics"],
    )
    assert result.returncode == 0 and publication == "artifact_ready=false\n"
    for component, state in zip(parts, checks):
        assert f"read {component}: {state}" in summary
    for component in rejected:
        assert f"read {component}: artifact_sanitize_failed" in summary
    assert "read cleanup: exit 0" in summary
    assert "synthetic-private-message" not in summary


@pytest.mark.parametrize("substitution", ["tests/test_synthetic.py::test_forged",
                                         "tests/test_synthetic.py::test_a[synthetic-private-message]"])
def test_stage5393_publisher_rechecks_public_node(tmp_path, monkeypatch, substitution):
    _, outputs = _stage539_attempt(tmp_path, monkeypatch, "default_valid")
    extension = json.loads(outputs["evidence_diagnostics"])
    extension["default"]["failed_node"] = substitution
    nodes = json.loads((tmp_path / "evidence/default-nodes.json").read_text())
    result, publication, summary, _ = _postprocess_command(
        tmp_path / "publish", fault="missing", outcome="failure", observation=outputs["observation"],
        diagnostics=outputs["diagnostics"], evidence_diagnostics=json.dumps(extension, separators=(",", ":")),
        default_nodes=nodes,
    )
    assert result.returncode == 0 and publication == "artifact_ready=false\n"
    assert "default JUnit: verified" in summary and "default failed node: unavailable" in summary
    assert substitution not in summary


@pytest.mark.parametrize("substitute_passed", [False, True], ids=["verified", "passed-substitution"])
def test_stage5394_publisher_recomputes_read_failed_node(tmp_path, monkeypatch, substitute_passed):
    dispatch, outputs = _stage539_attempt(tmp_path, monkeypatch, "read_producer_failure")
    group_root = tmp_path / "evidence" / "real"
    attempt = group_root / "read-0123456789ab"
    statuses = json.loads((attempt / "read.outcome.json").read_bytes())["nodes"]
    failed, = (node for node, status in statuses.items() if status == "failed")
    passed = next(node for node, status in statuses.items() if status == "passed")
    extension = json.loads(outputs["evidence_diagnostics"])
    forwarded = extension["read"].get("failed_node")
    extension["read"]["failed_node"] = passed if substitute_passed else failed
    result, publication, summary, _ = _postprocess_command(
        tmp_path / "publish", outcome="failure", observation=outputs["observation"],
        diagnostics=outputs["diagnostics"], evidence_diagnostics=json.dumps(extension, separators=(",", ":")),
        read_evidence=group_root,
    )
    expected = "unavailable" if substitute_passed else f"`{failed}`"
    assert f"- read failed node: {expected}\n" in summary
    assert forwarded == failed
    assert dispatch["outcome"] == 1
    assert len(json.loads(outputs["diagnostics"])["blocked"]) == 7
    assert result.returncode == 0 and result.stderr == b"" and publication == "artifact_ready=false\n"
    assert "- Guard observation (read): evidence_incomplete\n" in summary
    assert "- read agreement: verified\n" in summary
    assert passed not in summary and "synthetic-private-message" not in summary


@pytest.mark.parametrize("case", [
    "confirmed", "other_group", "other_sha", "step_mismatch", "untrusted_label", "invalid_cleanup",
])
def test_stage5394_read_stop_uses_only_confirmed_current_step(tmp_path, monkeypatch, case):
    stop = ("auth-web" if case == "other_group" else "read",
            ("a" if case == "other_sha" else "b") * 40,
            1 if case == "step_mismatch" else 125)
    dispatch, outputs = _stage539_attempt(tmp_path, monkeypatch, "read_reports", read_stop=stop)
    previous = json.loads(outputs["diagnostics"])
    assert dispatch["outcome"] == previous["read"] == 1
    assert dispatch["artifact"] is False
    assert len(previous["blocked"]) == 7
    assert ["read", "evidence_incomplete"] in previous["reasons"]
    extension = json.loads(outputs["evidence_diagnostics"])
    read = extension["read"]
    assert read["cleanup_exit"] == 0
    assert [read[part] for part in ("shard", "junit", "outcome")] == ["missing"] * 3
    if case in ("confirmed", "untrusted_label", "invalid_cleanup"):
        assert read["failed_step"] == ["startup", 125]
    else:
        assert "failed_step" not in read
    if case == "untrusted_label":
        read["failed_step"] = ["synthetic-private-message", 125]
    if case == "invalid_cleanup":
        read["failed_step"] = ["cleanup", 1]
        read["cleanup_exit"] = True
    result, publication, summary, _ = _postprocess_command(
        tmp_path / "publish", fault="missing", outcome="failure", observation=outputs["observation"],
        diagnostics=outputs["diagnostics"], evidence_diagnostics=json.dumps(extension, separators=(",", ":")),
    )
    assert result.returncode == 0 and publication == "artifact_ready=false\n"
    expected = "startup (step_failed, exit 125)" if case == "confirmed" else "unavailable"
    assert f"- read stop: {expected}\n" in summary
    assert "read: contour_command_failed (exit 1)" in summary
    assert ("read cleanup: exit 0" in summary) == (case != "invalid_cleanup")
    assert "synthetic-private-message" not in summary


@pytest.mark.parametrize(("case", "junit", "substep", "node"), [
    ("confirmed", "verified", "pytest (exit 1)", True),
    ("stale", "verified", "unavailable", False),
    ("mismatch", "verified", "unavailable", True),
    ("invalid", "invalid", "pytest (exit 1)", False),
    ("linked", "unverified", "pytest (exit 1)", False),
    ("missing", "missing", "pytest (exit 1)", False),
    ("inventory", "verified", "pytest (exit 1)", False),
    ("startup", "missing", "unavailable", False),
])
def test_stage539_postgres_failure_remains_in_fallback(tmp_path, monkeypatch, case, junit, substep, node):
    dispatch, outputs = _stage539_attempt(tmp_path, monkeypatch, "read_reports", postgres_case=case)
    assert dispatch["outcome"] == 1 and not dispatch["artifact"]
    allowed = json.loads((tmp_path / "evidence/postgres-nodes.json").read_bytes())
    result, publication, summary, _ = _postprocess_command(
        tmp_path / "publish", fault="missing", outcome="failure", observation=outputs["observation"],
        diagnostics=outputs["diagnostics"], evidence_diagnostics=outputs["evidence_diagnostics"],
        postgres_nodes=allowed,
    )
    assert result.returncode == 0 and publication == "artifact_ready=false\n"
    assert "postgres: offline_command_failed (exit 1)" in summary and "postgres cleanup: verified" in summary
    assert f"- postgres JUnit: {junit}\n" in summary
    assert f"- postgres failed substep: {substep}\n" in summary
    assert f"- postgres failed node: {f'`{allowed[0]}`' if node else 'unavailable'}\n" in summary
    if case == "startup":
        assert "- postgres failed steps: startup (exit 125)" in summary
    if case == "linked":
        assert json.loads(outputs["observation"])["offline_reports_failed"] == []
    assert "synthetic-private-message" not in summary


@pytest.mark.parametrize(("case", "expected"), [
    ("launch_failed", "launch_failed"),
    ("pending", "unconfirmed"),
    ("configuration", "configuration"),
    ("host_resolution", "host_resolution"),
    ("token_exchange", "token_exchange"),
    ("missing", "unconfirmed"),
    ("compose_failure", "unconfirmed"),
    ("synthetic-private-message", "unconfirmed"),
    ("stale", None),
])
def test_stage539_read_auth_reason_preserves_failure(tmp_path, monkeypatch, case, expected):
    dispatch, outputs = _stage539_attempt(tmp_path, monkeypatch, "read_reports", auth_case=case)
    assert dispatch["outcome"] == 1 and not dispatch["artifact"]
    assert len(json.loads(outputs["diagnostics"])["blocked"]) == 7
    result, publication, summary, _ = _postprocess_command(
        tmp_path / "publish", fault="missing", outcome="failure", observation=outputs["observation"],
        diagnostics=outputs["diagnostics"], evidence_diagnostics=outputs["evidence_diagnostics"],
    )
    assert result.returncode == 0 and publication == "artifact_ready=false\n"
    if expected is None:
        assert "- read auth:" not in summary
    else:
        assert f"- read auth: {expected}\n" in summary
    if case not in ("launch_failed", "pending", "stale"):
        assert f"- read stop: auth (step_failed, exit {125 if case == 'compose_failure' else 1})\n" in summary
    assert "read cleanup: exit 0" in summary and "read junit: missing" in summary
    assert "synthetic-private-message" not in summary


def test_stage539_publisher_rejects_unverified_postgres_and_auth_fields(tmp_path, monkeypatch):
    _, outputs = _stage539_attempt(
        tmp_path, monkeypatch, "read_reports", postgres_case="confirmed", auth_case="configuration",
    )
    extension = json.loads(outputs["evidence_diagnostics"])
    postgres = extension.setdefault("postgres", {"junit": "verified", "failed_steps": {"postgres": 1}})
    postgres["substep"] = ["synthetic-private-message", 1]
    postgres["failed_node"] = "tests/test_synthetic.py::test_postgres[synthetic-private-message]"
    extension["read"]["auth_failure"] = "synthetic-private-message"
    result, publication, summary, _ = _postprocess_command(
        tmp_path / "publish", fault="missing", outcome="failure", observation=outputs["observation"],
        diagnostics=outputs["diagnostics"], evidence_diagnostics=json.dumps(extension, separators=(",", ":")),
        postgres_nodes=["tests/test_synthetic.py::test_postgres"],
    )
    assert result.returncode == 0 and publication == "artifact_ready=false\n"
    assert "- postgres failed substep: unavailable" in summary
    assert "- postgres failed node: unavailable" in summary
    assert "- read auth: unconfirmed" in summary
    assert "- read stop: auth (step_failed, exit 1)" in summary
    assert "synthetic-private-message" not in summary


def test_stage539_runner_records_auth_launch_without_changing_cleanup(tmp_path, monkeypatch):
    calls = []

    def output(command, **_kwargs):
        if command[:2] == ["git", "rev-parse"]:
            return "b" * 40
        assert command[-3:] == ["ps", "-a", "-q"]
        return ""

    def process(command, **_kwargs):
        if "scripts/prepare_real_test_auth.py" in command:
            calls.append("auth")
            raise OSError("synthetic-private-message")
        if command[-3:] == ["down", "-v", "--remove-orphans"]:
            calls.append("cleanup")
        assert "scripts/run_opt_in_real_test_suite.py" not in command
        return Mock(wait=lambda: 0)

    monkeypatch.setattr(isolated, "resolved_group_environment", lambda _paths: {})
    monkeypatch.setattr(isolated, "runtime_files", lambda: [])
    monkeypatch.setattr(isolated, "validate_manifest", lambda *_args: None)
    monkeypatch.setattr(isolated, "resolve_test_image_id", lambda _compose: "sha256:" + "a" * 64)
    monkeypatch.setattr(isolated, "subprocess",
                        SimpleNamespace(check_output=output, Popen=process, STDOUT=subprocess.STDOUT))
    args = argparse.Namespace(suite="real", group="read", evidence_dir=tmp_path / "read", env_file=[],
                              aggregate=False, list_groups=False, validate_manifest=False, build=False)
    lease = Mock(pass_fds=(), owner={"phase": "live"})
    with ExitStack() as lifetime, pytest.raises(OSError, match="synthetic-private-message"):
        isolated.run_isolated(args, argparse.ArgumentParser(), lifetime, lease)
    summary = json.loads(next(args.evidence_dir.glob("read-*/summary.json")).read_bytes())
    assert calls == ["auth", "cleanup"]
    assert summary["auth_launch_failed"] is True
    assert summary["steps"]["auth"] is None and "auth" not in summary["results"]
    assert summary["steps"]["cleanup"] == summary["results"]["cleanup"] == 0
    lease.complete.assert_not_called()


@pytest.mark.parametrize("stage", ["fingerprint", "pytest", "results", "gate", "ok", "unwritable"])
def test_stage539_postgres_shell_keeps_commands_and_status(tmp_path, stage):
    producer = tmp_path / "python"
    producer.write_text(f"""#!{os.sys.executable}
import json, os, sys
args = sys.argv[1:]
if "--write-fingerprint" in args:
    stage = "fingerprint"
elif "pytest" in args:
    stage = "pytest"
elif args[0] == "scripts/check_stage424_postgres_results.py":
    stage = "results"
else:
    assert "--starting-fingerprint-file" in args
    stage = "gate"
with open(os.environ["SYNTHETIC_TRACE"], "a") as stream:
    stream.write(json.dumps([stage, args]) + "\\n")
raise SystemExit(17 if stage == os.environ["FAIL_STAGE"] else 0)
""")
    producer.chmod(0o700)
    receipt = tmp_path / "postgres-failure"
    if stage == "unwritable":
        receipt.mkdir()
    failed = "pytest" if stage == "unwritable" else stage
    trace = tmp_path / "trace"
    command = isolated.POSTGRES_COMMAND.replace("/evidence/", str(tmp_path) + "/")
    result = subprocess.run(
        ["sh", "-c", command], check=False, capture_output=True,
        env=dict(os.environ, PATH=str(tmp_path) + os.pathsep + os.environ["PATH"],
                 FAIL_STAGE=failed, SYNTHETIC_TRACE=str(trace)),
    )
    steps = ["fingerprint", "pytest", "results", "gate"]
    seen = [json.loads(line) for line in trace.read_text().splitlines()]
    assert [name for name, _ in seen] == (steps if failed == "ok" else steps[:steps.index(failed) + 1])
    assert result.returncode == (0 if failed == "ok" else 17)
    assert result.stdout == result.stderr == b""
    if stage == "ok":
        assert not receipt.exists()
    elif stage != "unwritable":
        assert receipt.read_text() == f"{failed} 17\n"


@pytest.mark.parametrize(("case", "marker"), [
    ("configuration", "configuration"),
    ("invalid_domain", None),
    ("host_resolution", "host_resolution"),
    ("token_exchange", "token_exchange"),
    ("cleanup", None),
    ("ambiguous", None),
    ("success", None),
])
def test_stage539_auth_helper_emits_only_known_failures(tmp_path, monkeypatch, capsys, case, marker):
    import host_resolver
    import vetmanager_connection_service as service
    from exceptions import AuthError, HostResolutionError, VetmanagerError
    from tests import live_test_lifecycle

    calls = []

    async def resolve(domain):
        assert domain == "synthetic"
        calls.append("resolve")
        raise HostResolutionError("synthetic-private-message")

    async def exchange(domain, *, login, password):
        assert domain == login == password == "synthetic"
        calls.append("exchange")
        if case in ("token_exchange", "cleanup"):
            raise AuthError("synthetic-private-message", status_code=401)
        if case == "ambiguous":
            raise VetmanagerError("synthetic-private-message")
        return "https://synthetic.invalid", "synthetic"

    async def close():
        calls.append("cleanup")
        if case == "cleanup":
            raise RuntimeError("synthetic-private-message")

    for key in ("TEST_DOMAIN", "TEST_API_KEY", "TEST_USER_LOGIN", "TEST_USER_PASSWORD"):
        monkeypatch.setenv(key, "synthetic")
    monkeypatch.delenv("TEST_USER_TOKEN", raising=False)
    if case == "configuration":
        monkeypatch.delenv("TEST_API_KEY")
    if case in ("host_resolution", "invalid_domain"):
        monkeypatch.setenv("TEST_USER_TOKEN", "synthetic")
    if case == "invalid_domain":
        monkeypatch.setenv("TEST_DOMAIN", "synthetic invalid")
        monkeypatch.setattr(host_resolver, "_resolve_vetmanager_host_uncached",
                            Mock(side_effect=AssertionError("unexpected address lookup")))
    else:
        monkeypatch.setattr(host_resolver, "resolve_vetmanager_host", resolve)
    monkeypatch.setattr(service, "exchange_user_token", exchange)
    monkeypatch.setattr(live_test_lifecycle, "close_loop_http_clients", close)
    monkeypatch.setattr("sys.argv", ["prepare_real_test_auth.py", str(tmp_path / "auth.env"), "--require-api"])
    with monkeypatch.context() as logging_state:
        import logging

        logging_state.setattr(logging, "disable", lambda *_args: None)
        script = ROOT / "scripts/prepare_real_test_auth.py"
        if case == "success":
            runpy.run_path(str(script), run_name="__main__")
            assert (tmp_path / "auth.env").read_text().endswith("TEST_USER_TOKEN_BASE_URL=https://synthetic.invalid\n")
        else:
            with pytest.raises(SystemExit) as stopped:
                runpy.run_path(str(script), run_name="__main__")
            assert stopped.value.code == 1
            assert not (tmp_path / "auth.env").exists()
    expected_calls = [] if case in ("configuration", "invalid_domain") else [
        "resolve" if case == "host_resolution" else "exchange"]
    assert calls == [*expected_calls, "cleanup"]
    receipt = tmp_path / "auth-failure"
    if marker:
        assert receipt.read_text() == marker + "\n"
    else:
        assert not receipt.exists()
    stderr = capsys.readouterr().err
    if case == "invalid_domain":
        host_resolver._resolve_vetmanager_host_uncached.assert_not_called()
        assert "Test auth preparation failed: VetmanagerError" in stderr
    assert "synthetic-private-message" not in stderr


def test_stage5393_invalid_extension_keeps_legacy_receipt(tmp_path, monkeypatch):
    _, outputs = _stage539_attempt(tmp_path, monkeypatch, "read_reports")
    extension = json.loads(outputs["evidence_diagnostics"])
    extension["read"]["shard"] = "synthetic-private-message"
    result, publication, summary, _ = _postprocess_command(
        tmp_path / "publish", fault="missing", outcome="failure", observation=outputs["observation"],
        diagnostics=outputs["diagnostics"], evidence_diagnostics=json.dumps(extension, separators=(",", ":")),
    )
    assert result.returncode == 0 and publication == "artifact_ready=false\n"
    assert "read: contour_command_failed (exit 1)" in summary
    assert "Observed blocked groups: auth-web, write-restore" in summary
    assert "Guard observation (read): evidence_incomplete" in summary
    assert summary.count("Guard observation (read): artifact_sanitize_failed") == 2
    assert "default cleanup: verified" in summary and "postgres cleanup: verified" in summary
    assert "read junit: missing" in summary and "read outcome: invalid" in summary
    assert "synthetic-private-message" not in summary


def test_stage5393_new_junit_observation_preserves_aggregate(tmp_path, monkeypatch):
    dispatch, outputs = _stage539_attempt(tmp_path, monkeypatch, "read_junit_encoding")
    observation = json.loads(outputs["observation"])
    details = json.loads(outputs["diagnostics"])
    assert dispatch["outcome"] == "LookupError" and observation["exit"] is None
    assert observation["commands"]["aggregate"] == 1
    assert len(details["blocked"]) == 7 and ["read", "summary_unavailable"] in details["reasons"]
    read = json.loads(outputs["evidence_diagnostics"])["read"]
    assert read["junit"] == "invalid" and read["cleanup_exit"] is None


@pytest.mark.parametrize("invalid", [True, 999, 0])
def test_stage5393_invalid_step_exit_keeps_default_receipt(tmp_path, monkeypatch, invalid):
    _, outputs = _stage539_attempt(tmp_path, monkeypatch, "default_startup")
    extension = json.loads(outputs["evidence_diagnostics"])
    extension["default"]["failed_steps"] = {"startup": invalid}
    result, publication, summary, _ = _postprocess_command(
        tmp_path / "publish", fault="missing", outcome="failure", observation=outputs["observation"],
        diagnostics=outputs["diagnostics"], evidence_diagnostics=json.dumps(extension, separators=(",", ":")),
    )
    assert result.returncode == 0 and publication == "artifact_ready=false\n"
    assert "default: offline_command_failed (exit 1)" in summary and "default JUnit: missing" in summary
    assert "startup" not in summary
