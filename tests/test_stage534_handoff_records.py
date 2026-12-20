"""Independent controls for source binding and offline handoff evidence."""

import hashlib
import json
from pathlib import Path
from subprocess import CompletedProcess

import pytest


def current_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


BASE = "1" * 40
TREE = "2" * 40
HEAD = "3" * 40


def fake_git(monkeypatch, core, *, dirty=False, committed=False, head_tree=TREE):
    responses = {
        ("rev-parse", "--verify", f"{BASE}^{{commit}}"): (0, BASE),
        ("rev-parse", "--verify", f"{TREE}^{{tree}}"): (0, TREE),
        ("rev-parse", "HEAD"): (0, HEAD if committed else BASE),
        ("rev-parse", "HEAD^{tree}"): (0, head_tree),
        ("merge-base", "--is-ancestor", BASE, HEAD if committed else BASE): (0, ""),
        ("diff", "--no-ext-diff", "--quiet", "--"): (int(dirty), ""),
        ("diff", "--cached", "--no-ext-diff", "--quiet", TREE, "--"): (0, ""),
        ("ls-files", "--others", "--exclude-standard", "-z"): (0, ""),
        ("ls-files", "-v", "-z"): (0, "H input.py\0"),
        ("show", f"{TREE}:input.py"): (0, "synthetic\n"),
    }

    def run(command, *, text=False, **_kwargs):
        assert command[:2] == ["git", "-C"]
        assert command[3:7] == ["--no-replace-objects", "--no-optional-locks", "-c", "core.fsmonitor=false"]
        args = tuple(command[7:])
        code, output = responses[args]
        return CompletedProcess(command, code, output if text else output.encode(), "")

    monkeypatch.setattr(core.subprocess, "run", run)


def test_exact_tree_requires_committed_handoff(tmp_path, monkeypatch):
    from scripts import train_handoff_core as core

    fake_git(monkeypatch, core)
    assert core.verify_version(tmp_path, BASE, TREE, None, "prepare") == "provisional"
    with pytest.raises(core.EvidenceError, match="requires committed"):
        core.verify_version(tmp_path, BASE, TREE, None, "local")
    fake_git(monkeypatch, core, committed=True)
    assert core.verify_version(tmp_path, BASE, TREE, HEAD, "local") == "verified"
    assert core.git_blob(tmp_path, TREE, "input.py") == b"synthetic\n"
    fake_git(monkeypatch, core, committed=True, head_tree="4" * 40)
    with pytest.raises(core.EvidenceError, match="committed SHA or tree differs"):
        core.verify_version(tmp_path, BASE, TREE, HEAD, "release")


def test_verified_index_does_not_cover_dirty_workspace(tmp_path, monkeypatch):
    from scripts import train_handoff_core as core

    fake_git(monkeypatch, core, dirty=True)
    with pytest.raises(core.EvidenceError, match="working tree"):
        core.verify_version(tmp_path, BASE, TREE, None, "prepare")


def test_prepare_remains_provisional_even_at_a_commit(tmp_path, monkeypatch):
    from scripts import train_handoff_core as core

    fake_git(monkeypatch, core, committed=True)
    assert core.verify_version(tmp_path, BASE, TREE, HEAD, "prepare") == "provisional"


def test_contour_membership_takes_precedence_over_docs_only():
    from scripts.train_handoff_core import applicable_gates

    assert applicable_gates({"docs/checks.md"}, {}, {}, "local") == set()
    assert applicable_gates({"ops/review.md"}, {"postgres": {"ops/review.md"}}, {}, "local") == {"postgres"}
    assert applicable_gates({"tests/test_gone.py"}, {"default": {"tests/test_gone.py"}}, {}, "local") == {
        "focused", "owning", "fast", "default"
    }


def test_real_runtime_membership_change_adds_real_gate():
    from scripts.train_handoff_core import applicable_gates

    inventory = "scripts/postgres_node_inventory.json"
    shared = "tests/test_shared.py"
    before = {"default": {shared}, "postgres": {inventory}, "real": {shared}}
    after = {**before, "postgres": {inventory, shared}}
    changes = {"default": {}, "postgres": {inventory: {}, shared: {}}, "real": {}, "real_runtime": {shared: {}}}
    assert applicable_gates({inventory}, before, after, "local", changes=changes) == {"postgres", "real"}


@pytest.mark.parametrize("path", ["scripts/capture_visual_matrix.py", "tests/account_page_fixtures.py"])
def test_visual_inputs_require_the_matrix(path):
    from scripts.train_handoff_core import applicable_gates

    inputs = {"default": {path}}
    for purpose in ("local", "release"):
        assert "visual" in applicable_gates({path}, inputs, inputs, purpose)


def test_current_checkpoint_supersedes_intact_old_checkpoint(tmp_path):
    from scripts.train_handoff_core import ArtifactStore, EvidenceError

    checkpoint = write_json(tmp_path / "checkpoint.json", {"generation": 1, "state": "sealed"})
    artifacts = ArtifactStore(tmp_path)
    old = current_digest(checkpoint)
    assert artifacts.checkpoint(1, old)["generation"] == 1
    write_json(checkpoint, {"generation": 2, "state": "running"})
    with pytest.raises(EvidenceError, match="checkpoint"):
        artifacts.checkpoint(1, old)
    with pytest.raises(EvidenceError, match="open"):
        artifacts.checkpoint(2, current_digest(checkpoint))


def test_exact_artifact_digest_and_no_symlink_traversal(tmp_path):
    from scripts.train_handoff_core import ArtifactStore, EvidenceError

    index = write_json(tmp_path / "chosen.json", {"candidate": "synthetic A"})
    digest = current_digest(index)
    newer = write_json(tmp_path / "newer.json", {"candidate": "synthetic B"})
    artifacts = ArtifactStore(tmp_path)
    assert artifacts.json("chosen.json", digest)["candidate"] == "synthetic A"
    with pytest.raises(EvidenceError, match="digest"):
        artifacts.json(newer.name, digest)
    (tmp_path / "alias.json").symlink_to(index)
    with pytest.raises(EvidenceError, match="symbolic"):
        artifacts.json("alias.json", digest)
    with pytest.raises(EvidenceError, match="relative"):
        artifacts.json("../chosen.json", digest)


@pytest.fixture
def offline_result(tmp_path):
    manifest = {
        "schema_version": 1, "contour": "default", "complete": True,
        "fingerprint": "verified fingerprint", "nodes": ["tests/test_example.py::TestCases::test_one[case]"]
    }
    count = {"tests/test_example.py": {"count": 1, "sha256": hashlib.sha256(manifest["nodes"][0].encode()).hexdigest()}}
    junit = tmp_path / "result.xml"
    junit.write_text('<testsuite><testcase classname="tests.test_example.TestCases" name="test_one[case]"/></testsuite>')
    coverage = tmp_path / "coverage.xml"
    coverage.write_text('<coverage lines-valid="1"><packages><package><classes><class><lines><line number="1" hits="1"/>'
                        '</lines></class></classes></package></packages></coverage>')
    return manifest, count, junit, coverage


@pytest.mark.parametrize("mutation, diagnostic", [
    ("version", "schema"), ("contour", "contour"), ("same-count", "node"),
    ("missing", "JUnit"), ("coverage", "coverage"), ("stale", "fingerprint"), (None, None),
])
def test_offline_bundle_rejects_mutations(offline_result, mutation, diagnostic):
    from scripts.train_handoff_core import EvidenceError
    from scripts.train_handoff_results import check_offline

    manifest, inventory, junit, coverage = offline_result
    if mutation == "version":
        manifest["schema_version"] = 2
    if mutation == "contour":
        manifest["contour"] = "postgres"
    if mutation == "same-count":
        junit.write_text(junit.read_text().replace("test_one", "test_other"))
    if mutation == "missing":
        junit.write_text("<testsuite/>")
    if mutation == "coverage":
        coverage.write_text('<coverage lines-valid="1">')
    if mutation == "stale":
        manifest["fingerprint"] = "foreign fingerprint"
    if diagnostic:
        with pytest.raises(EvidenceError, match=diagnostic):
            check_offline("default", inventory, manifest, junit, "verified fingerprint", coverage=coverage)
    else:
        assert check_offline("default", inventory, manifest, junit, "verified fingerprint", coverage=coverage) == 1
