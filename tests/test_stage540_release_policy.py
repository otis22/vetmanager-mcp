"""Offline release acceptance controls with no stand access."""

import json
from pathlib import Path
from contextlib import nullcontext

import pytest

from scripts import train_handoff as handoff
from scripts.capture_train_handoff import contour_input_changes
from scripts.offline_gate_manifest import COMMON_CONFIG, CONTOUR_CONFIG, SHARED_TEST_HELPERS
from scripts.train_handoff_core import EvidenceError


GET = "tests/test_get.py::test_get_schedule"
POST = "tests/test_post.py::test_start_report"


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    manifest = json.dumps({
        "groups": {"schedule-get": [GET], "report-post": [POST]}, "shared_helpers": list(SHARED_TEST_HELPERS),
    })
    classifier = Path(handoff.__file__).with_name("deploy_scope_check.sh").read_bytes()
    base, tree = "a" * 40, "b" * 40
    for identity in (base, tree):
        root = tmp_path / identity
        fixed = set(COMMON_CONFIG) | set(SHARED_TEST_HELPERS)
        for paths in CONTOUR_CONFIG.values():
            fixed.update(paths)
        for name in sorted(fixed):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("")
        for name, body in {
            "scripts/default_node_inventory.json": json.dumps({"tests/test_get_helper.py": {}, "tests/test_get_query.py": {}}),
            "scripts/postgres_node_inventory.json": json.dumps({"tests/test_pg.py": {}}),
            "scripts/real_group_manifest.json": manifest,
            "tests/test_get.py": "from tests.test_get_helper import fetch",
            "tests/test_get_helper.py": "from tests.test_get_query import build",
            "tests/test_get_query.py": f"QUERY = {identity!r}",
            "tests/test_post.py": "def test_start_report(): pass",
            "tests/test_pg.py": "def test_pg(): pass",
            "vm_transport/client.py": "TIMEOUT = 15",
        }.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)

    def blob(repo, identity, path):
        if path == "scripts/deploy_scope_check.sh":
            return classifier if identity == base else b"echo false"
        return (repo / identity / path).read_bytes()

    monkeypatch.setattr(handoff, "git_blob", blob)
    monkeypatch.setattr(handoff, "changed_paths", lambda *_: {"vm_transport/client.py"})
    monkeypatch.setattr(handoff, "_git_tree", lambda repo, identity: nullcontext(repo / identity))
    return tmp_path, base, tree


def _impact(candidate, changed):
    repo, base, tree = candidate
    comparison = contour_input_changes(repo / base, repo / tree, changed)
    return {**comparison["contours"], "real_runtime": comparison["real_runtime"]}


def test_independent_get_during_external_failure(candidate):
    repo, base, tree = candidate
    impact = _impact(candidate, {"tests/test_get_query.py"})
    assert not impact["real_runtime"]
    assert impact["real"]["tests/test_get_query.py"]["after"]["chain"] == [
        "tests/test_get.py", "tests/test_get_helper.py", "tests/test_get_query.py",
    ]
    groups = handoff.release_real_groups(repo, base, tree, impact)
    assert groups == ["schedule-get"]
    assert handoff.release_real_scope(groups, {
        "report-post": {"outcome": "upstream_failure_verified", "write": "unknown"},
    }, {"report-post": {"schedule-get"}}) == ["schedule-get"]


def test_unknown_write_blocks_affected_or_overlapping_scope():
    incident = {"report-post": {"outcome": "upstream_failure_verified", "write": "unknown"}}
    with pytest.raises(EvidenceError, match="unknown write"):
        handoff.release_real_scope(["report-post"], incident, {"report-post": {"schedule-get"}})
    with pytest.raises(EvidenceError, match="unknown write"):
        handoff.release_real_scope(["schedule-get"], incident, {})


def test_shared_http_client_invalidates_report_independence(candidate):
    repo, base, tree = candidate
    path = "vm_transport/client.py"
    (repo / tree / path).write_text("TIMEOUT = 30")
    impact = _impact(candidate, {"tests/test_get_query.py", path})
    assert path in impact["real_runtime"]
    groups = handoff.release_real_groups(repo, base, tree, impact)
    assert groups == ["report-post", "schedule-get"]
    with pytest.raises(EvidenceError, match="unknown write"):
        handoff.release_real_scope(groups, {
            "report-post": {"outcome": "upstream_failure_verified", "write": "unknown"},
        }, {"report-post": {"schedule-get"}})


def test_changed_shared_fixture_never_counts_as_an_independent_group(candidate):
    repo, base, tree = candidate
    assert handoff.release_real_groups(repo, base, tree, {
        "real": {"tests/get_helper.py"}, "real_runtime": {"tests/get_helper.py"},
    }) == ["report-post", "schedule-get"]


def test_need_deploy_must_match_trusted_diff_classifier(candidate):
    repo, base, tree = candidate
    with pytest.raises(EvidenceError, match="need_deploy"):
        handoff.check_need_deploy(repo, base, tree, False)
    assert handoff.check_need_deploy(repo, base, tree, True) is True


def test_unowned_real_input_blocks_na(candidate):
    repo, base, tree = candidate
    with pytest.raises(EvidenceError, match="unclassified dependencies"):
        handoff.release_real_groups(repo, base, tree, {"real": {"mystery.txt"}, "real_runtime": set()})


def test_no_real_delta_is_na_even_when_need_deploy_is_true(candidate):
    repo, base, tree = candidate
    assert handoff.check_need_deploy(repo, base, tree, True)
    assert handoff.release_real_groups(repo, base, tree, {"real": set(), "real_runtime": set()}) == []


def test_upstream_assessment_cannot_be_substituted():
    from scripts.train_handoff_core import ManualRequired

    final = {"real_assessment": "assessment.json"}
    hashes = {"assessment.json": "1" * 64}
    with pytest.raises(ManualRequired, match="curator confirmation"):
        handoff._check_release_incidents(None, hashes, final, "base", "head", "tree", ["read"], None)
    with pytest.raises(EvidenceError, match="confirmed digest"):
        handoff._check_release_incidents(None, hashes, final, "base", "head", "tree", ["read"], "2" * 64)


def test_real_failure_cannot_get_credit_from_snapshot():
    tree = "a" * 40
    snapshot = {
        "scoped_release_real": True,
        "upstream": {"schedule-get": {"outcome": "upstream_failure_verified"}},
        "contours": {"real": {"groups": {"schedule-get": {}}}}, "real_groups": ["schedule-get"],
    }
    inputs = snapshot["contours"]["real"]
    run = {"contour": "real", "runner": ["python3", "scripts/run_isolated_test_suite.py", "--group"],
           "tree": tree, "inputs": inputs, "starting_inputs": inputs,
           "exits": {"test": 1, "collection": 0, "cleanup": 0}}
    with pytest.raises(EvidenceError, match="unsuccessful test exit"):
        handoff._verify_test_result(None, {}, None, "real", run, snapshot, tree)
