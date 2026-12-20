"""Stage 469: contour input drift must invalidate only affected evidence."""

import json
import hashlib
import shutil

import pytest

from scripts import offline_gate_manifest as gate
from scripts.real_group_gate import validate_shard
from scripts.train_handoff_core import applicable_gates


@pytest.fixture
def source_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(gate.metadata, "distributions", lambda: [])
    fixed = (
        "Dockerfile", "docker-compose.yml", "docker-compose.test.yml",
        "pyproject.toml", "pytest.ini", ".coveragerc", "alembic.ini",
        "uv.lock", "requirements/production.txt", "requirements/test.txt",
        "requirements/audit.txt", "requirements/production-installed.txt",
        "requirements/test-installed.txt",
        "tests/fixtures/stage385_resource_gate_sample.json",
        ".github/workflows/test.yml", "scripts/offline_integration_files.json",
        "scripts/test_impact_map.json",
        "tests/conftest.py", "tests/real_suite_outcomes.py",
        "scripts/run_opt_in_real_test_suite.py", "app.py",
        "tests/test_default.py", "tests/test_postgres.py", "tests/test_real.py",
    )
    for name in fixed:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("pass\n" if path.suffix == ".py" else "original", encoding="utf-8")
    (tmp_path / "scripts/default_node_inventory.json").write_text(json.dumps({"tests/test_default.py": {}}))
    (tmp_path / "scripts/postgres_node_inventory.json").write_text(json.dumps({"tests/test_postgres.py": {}}))
    (tmp_path / "scripts/real_group_manifest.json").write_text(json.dumps({
        "groups": {"read": ["tests/test_real.py::test_live"]}, "shared_helpers": ["tests/conftest.py"]}))
    return tmp_path


def fingerprints(root):
    return {name: gate.source_fingerprint(root, contour=name)
            for name in ("default", "postgres", "real")}


@pytest.mark.parametrize(("path", "changed"), [
    ("tests/test_real.py", {"real"}),
    ("tests/test_default.py", {"default"}),
    ("tests/test_postgres.py", {"postgres"}),
    ("tests/conftest.py", {"default", "postgres", "real"}),
    ("app.py", {"default", "postgres", "real"}),
    ("docker-compose.test.yml", {"default", "postgres", "real"}),
    ("scripts/run_opt_in_real_test_suite.py", {"default", "postgres", "real"}),
    ("pyproject.toml", {"default", "postgres", "real"}),
    ("uv.lock", {"default", "postgres", "real"}),
    ("requirements/production.txt", {"default", "postgres", "real"}),
    ("requirements/test.txt", {"default", "postgres", "real"}),
    ("requirements/audit.txt", {"default", "postgres", "real"}),
    ("requirements/production-installed.txt", {"default", "postgres", "real"}),
    ("requirements/test-installed.txt", {"default", "postgres", "real"}),
    ("docker-compose.override.yml", {"default", "postgres", "real"}),
    (".env", {"default", "postgres", "real"}),
    ("scripts/real_group_manifest.json", {"real"}),
    ("scripts/default_node_inventory.json", {"default"}),
    ("scripts/test_impact_map.json", {"default", "postgres", "real"}),
    ("docs/process.md", set()),
])
def test_input_change_invalidates_exact_contours(source_tree, path, changed):
    before = fingerprints(source_tree)
    target = source_tree / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text((target.read_text() + "\n") if target.suffix == ".json" else "changed", encoding="utf-8")
    after = fingerprints(source_tree)
    assert {name for name in before if before[name] != after[name]} == changed


def test_unknown_test_file_invalidates_every_contour(source_tree):
    before = fingerprints(source_tree)
    (source_tree / "tests/test_unclassified.py").write_text("new")
    assert all(before[name] != after for name, after in fingerprints(source_tree).items())


def test_web_auth_assertions_are_default_only():
    assertions = {gate.ROOT / name for name in (
        "tests/test_web_auth.py", "tests/test_stage197_token_quick_issue.py",
    )}
    inputs = gate.contour_input_reasons(gate.ROOT)
    for contour in sorted(gate.CONTOURS):
        assert inputs[contour].keys() & assertions == (assertions if contour == "default" else set())
    assert inputs["real_runtime"].keys().isdisjoint(assertions)
    visual = gate.ROOT / "scripts/capture_visual_matrix.py"
    assert gate.test_imports(gate.ROOT, visual) == {gate.ROOT / "tests/account_page_fixtures.py"}


def test_explicit_shared_test_propagates_through_two_default_tests(source_tree, monkeypatch):
    names = ("tests/test_shared.py", "tests/test_intermediate.py", "tests/test_default.py")
    shared, intermediate, leaf = (source_tree / name for name in names)
    monkeypatch.setattr(gate, "SHARED_TEST_HELPERS", (*gate.SHARED_TEST_HELPERS, names[0]))
    path = source_tree / "scripts/default_node_inventory.json"
    path.write_text(json.dumps({name: {} for name in names}))
    shared.write_text("from tests import test_intermediate\n")
    intermediate.write_text("from tests import test_default\n")
    before = fingerprints(source_tree)
    leaf.write_text("assert True\n")
    after = fingerprints(source_tree)
    assert all(before[name] != after[name] for name in gate.CONTOURS)
    assert {intermediate, leaf} <= set(gate.contour_input_paths(source_tree, "real", shared_only=True))
    shared.write_text("pass\n")
    assert {intermediate, leaf} <= set(gate.contour_input_paths(source_tree, "default"))
    for name in ("postgres", "real"):
        assert {intermediate, leaf}.isdisjoint(gate.contour_input_paths(source_tree, name))


def test_explain_inputs_tracks_both_sides_without_exposing_contents(source_tree, tmp_path_factory):
    from scripts.capture_train_handoff import contour_input_changes

    entry = "scripts/run_opt_in_real_test_suite.py"
    bridge, leaf = "tests/test_intermediate.py", "tests/test_default.py"
    (source_tree / bridge).write_text("from tests import test_default\n")
    (source_tree / "scripts/default_node_inventory.json").write_text(json.dumps({bridge: {}, leaf: {}}))
    (source_tree / "deleted_input.py").write_text("pass\n")
    after_root = tmp_path_factory.mktemp("stage535-tree")
    shutil.copytree(source_tree, after_root, dirs_exist_ok=True)
    (after_root / entry).write_text("from tests import test_intermediate\n")
    (after_root / "app.py").rename(after_root / "moved_input.py")
    (after_root / "deleted_input.py").unlink()
    (after_root / "new_input.py").write_text("pass\n")
    (after_root / "unclassified.file").write_text("synthetic unclassified content")
    (after_root / "docker-compose.test.yml").write_text("synthetic configuration content")
    changed = {entry, "app.py", "deleted_input.py", "moved_input.py", "new_input.py", "unclassified.file",
               "docker-compose.test.yml"}

    forward = contour_input_changes(source_tree, after_root, changed)
    assert forward["unclassified_paths"] == ["unclassified.file"]
    assert "synthetic configuration content" not in json.dumps(forward)
    chain = {"kind": "import", "chain": [entry, bridge, leaf]}
    assert forward["contours"]["real"][leaf] == {"before": None, "after": chain}
    assert forward["contours"]["postgres"][leaf] == {"before": None, "after": chain}
    for changes in forward["contours"].values():
        assert changes["app.py"]["after"] is None
        assert changes["deleted_input.py"]["after"] is None
        assert changes["moved_input.py"]["before"] is None
        assert changes["new_input.py"]["before"] is None
    reverse = contour_input_changes(after_root, source_tree, changed)
    assert reverse["contours"]["real"][leaf] == {"before": chain, "after": None}
    for root, side in ((source_tree, "before"), (after_root, "after")):
        for contour, changes in forward["contours"].items():
            inputs = {path.relative_to(root).as_posix() for path in gate.contour_input_paths(root, contour)}
            assert all((name in inputs) == (reason[side] is not None) for name, reason in changes.items())
    old, new = fingerprints(source_tree), fingerprints(after_root)
    assert all(old[name] != new[name] for name in gate.CONTOURS)
    with pytest.raises(ValueError, match="stale or mixed"):
        gate.validate_record({"nodes": [leaf], "complete": True, "fingerprint": old["real"]},
                             expected_nodes=[leaf], current_fingerprint=new["real"])

    direct, indirect = "scripts/linked_input.py", "scripts/indirect_input.py"
    (source_tree / direct).symlink_to("../" + leaf)
    (source_tree / indirect).symlink_to("linked_input.py")
    linked = tmp_path_factory.mktemp("stage535-links")
    shutil.copytree(source_tree, linked, dirs_exist_ok=True, symlinks=True)
    (linked / leaf).write_text("assert True\n")
    changes = contour_input_changes(source_tree, linked, {leaf})
    before = gate.contour_input_reasons(source_tree)
    after = gate.contour_input_reasons(linked)
    memberships = [{contour: {path.relative_to(root).as_posix() for path in reasons[contour]}
                    for contour in gate.CONTOURS} for root, reasons in ((source_tree, before), (linked, after))]
    assert gate.CONTOURS <= applicable_gates({leaf}, *memberships, "local", changes=changes["contours"])
    for selected in (*changes["contours"].values(), changes["real_runtime"]):
        for alias in (direct, indirect):
            assert selected[alias]["before"]["resolved_input"] == leaf
            assert selected[alias]["after"]["resolved_input"] == leaf
    old, new = fingerprints(source_tree), fingerprints(linked)
    assert all(old[name] != new[name] for name in gate.CONTOURS)

    workflows = source_tree / ".github/workflows"
    target_folder = source_tree / "workflow_inputs"
    workflows.rename(target_folder)
    workflows.symlink_to("../workflow_inputs", target_is_directory=True)
    target = "workflow_inputs/another.yml"
    (source_tree / target).write_text("name: before\n")
    nested = tmp_path_factory.mktemp("stage535-directory-link")
    shutil.copytree(source_tree, nested, dirs_exist_ok=True, symlinks=True)
    (nested / target).write_text("name: synthetic changed workflow\n")
    workflow_alias = ".github/workflows/another.yml"
    changes = contour_input_changes(source_tree, nested, {target})
    for selected in (*changes["contours"].values(), changes["real_runtime"]):
        assert selected[workflow_alias]["before"]["resolved_input"] == target
        assert selected[workflow_alias]["after"]["resolved_input"] == target
    assert "synthetic changed workflow" not in json.dumps(changes)
    old, new = fingerprints(source_tree), fingerprints(nested)
    assert all(old[name] != new[name] for name in gate.CONTOURS)


def test_missing_required_inventory_fails_closed(source_tree):
    (source_tree / "scripts/postgres_node_inventory.json").unlink()
    with pytest.raises(ValueError, match="missing"):
        gate.source_fingerprint(source_tree, contour="postgres")


@pytest.mark.parametrize("statement", [
    "from tests.test_default import helper\n",
    "from tests import test_default\n",
    "from . import test_default\n",
])
def test_imported_test_helper_is_in_importer_contour(source_tree, statement):
    importer = source_tree / "tests/test_real.py"
    importer.write_text(statement)
    before = fingerprints(source_tree)
    (source_tree / "tests/test_default.py").write_text("changed")
    after = fingerprints(source_tree)
    assert after["real"] != before["real"]
    assert after["postgres"] == before["postgres"]


@pytest.mark.parametrize("helper", ["tests/conftest.py", "scripts/run_opt_in_real_test_suite.py"])
def test_shared_helper_import_propagates_all_contours(source_tree, helper):
    (source_tree / helper).write_text("from tests import test_default\n")
    before = fingerprints(source_tree)
    (source_tree / "tests/test_default.py").write_text("changed")
    after = fingerprints(source_tree)
    assert all(after[name] != before[name] for name in before)
    assert source_tree / "tests/test_default.py" in gate.contour_input_paths(
        source_tree, "real", shared_only=True)


def test_shard_rejects_stale_current_image_id(tmp_path):
    node = "tests/test_real.py::test_live"
    manifest = {"groups": {"read": [node]}}
    shard = {"group": "read", "nodes": [node], "image_id": "old",
             "manifest_hash": "m", "runtime_fingerprint": "r", "test_fingerprint": "t",
             "contour_identity": "c", "dependency_fingerprint": "d"}
    expected = {"manifest_hash": "m", "runtime_fingerprint": "r",
                "test_fingerprint": "t", "contour_identity": "c",
                "dependency_fingerprint": "d", "image_id": "current"}
    with pytest.raises(ValueError, match="image_id"):
        validate_shard(manifest, shard, tmp_path, expected)


def test_current_real_dependency_comes_from_image(monkeypatch):
    from scripts.run_isolated_test_suite import current_real_image_evidence

    calls = []
    def fake_output(command, **kwargs):
        calls.append(command)
        if command[-3:] == ["config", "--format", "json"]:
            return json.dumps({"services": {"test": {"image": "test-image"}}})
        if command[:3] == ["docker", "image", "inspect"]:
            return "sha256:current\n"
        if command[:3] == ["docker", "run", "--rm"]:
            return "package==new\n"
        raise AssertionError(command)
    monkeypatch.setattr("subprocess.check_output", fake_output)
    evidence = current_real_image_evidence(["docker", "compose"], {})
    assert evidence["image_id"] == "sha256:current"
    assert evidence["dependency_fingerprint"] == hashlib.sha256(b"package==new\n").hexdigest()
    assert ["docker", "run", "--rm", "--entrypoint", "python", "sha256:current",
            "-m", "pip", "freeze"] in calls


def test_real_group_builds_only_first_image_for_evidence_root(tmp_path):
    from scripts.run_isolated_test_suite import group_image_build_required, pin_group_image

    assert group_image_build_required(tmp_path, requested=False) is True
    pin_group_image(tmp_path, "sha256:first")
    assert group_image_build_required(tmp_path, requested=False) is False
    with pytest.raises(ValueError, match="rebuild"):
        group_image_build_required(tmp_path, requested=True)


def test_real_group_rejects_image_change_between_shards(tmp_path):
    from scripts.run_isolated_test_suite import pin_group_image

    pin_group_image(tmp_path, "sha256:first")
    with pytest.raises(ValueError, match="image changed"):
        pin_group_image(tmp_path, "sha256:second")
