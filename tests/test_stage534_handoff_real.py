"""Exercise native real aggregates, exact pointers and private child bindings."""

import hashlib
import json
import time

import pytest

from scripts.real_group_gate import manifest_hash


NODE = "tests/test_article.py::test_read"
GROUP = "read"
ATTEMPT = "read-123456789abc"


@pytest.fixture
def real_bundle(tmp_path):
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    directory = root / ATTEMPT
    directory.mkdir()
    hashes = {}

    def write(path, content):
        raw = content if isinstance(content, str) else json.dumps(content)
        (root / path).write_text(raw)
        hashes[path] = hashlib.sha256(raw.encode()).hexdigest()

    manifest = {
        "schema_version": 1, "marker_expression": "real_api or real_browser",
        "groups": {GROUP: [NODE]}, "required_nodes": [NODE], "shared_helpers": [],
    }
    configured = {**manifest, "not_configured": {}}
    runtime = {
        "manifest_hash": manifest_hash(configured), "runtime_fingerprint": "runtime",
        "test_fingerprint": "tests", "dependency_fingerprint": "dependencies",
        "contour_identity": "contour", "image_id": "sha256:synthetic"
    }
    counts = {"passed": 1, "failed": 0, "skipped-not-configured": 0, "skipped-error": 0}
    write("collection.log", NODE + "\n")
    write("attempts.jsonl", json.dumps({"group": GROUP, "directory": ATTEMPT}) + "\n")
    write(f"{ATTEMPT}/shard.json", {**runtime, "group": GROUP, "nodes": [NODE],
                                    "created_at": time.time(), "results": {"test": 0, "cleanup": 0}})
    write(f"{ATTEMPT}/summary.json", {"results": {"cleanup": 0}})
    write(f"{ATTEMPT}/cleanup.log", "synthetic cleanup\n")
    write(f"{ATTEMPT}/{GROUP}.xml", '<testsuite><testcase classname="tests.test_article" name="test_read"/></testsuite>')
    write(f"{ATTEMPT}/{GROUP}.outcome.json", {"collected": 1, "nodes": {NODE: "passed"}, "counts": counts})
    write("aggregate-chosen.json", {"status": "passed", "not_configured": {}, "groups": {GROUP: {
        "nodes": [NODE], "test_exit": 0, "cleanup_exit": 0, "runtime_fingerprint": "runtime",
        "test_fingerprint": "tests", "outcome": counts, "evidence_dir": str(directory),
    }}})
    write("aggregate-newer.json", {"status": "passed", "not_configured": {}, "groups": {GROUP: {
        "nodes": [NODE], "test_exit": 0, "cleanup_exit": 0, "runtime_fingerprint": "earlier runtime",
        "test_fingerprint": "tests", "outcome": counts, "evidence_dir": str(directory),
    }}})
    return root, manifest, {GROUP: runtime}, hashes, write


@pytest.mark.parametrize("mutation, diagnostic", [
    (None, None), ("other-aggregate", "different attempt"), ("extra-collected", "collection"),
    ("new-attempt", "latest"), ("substituted-child", "digest"), ("bad-cleanup", "cleanup"),
    ("stale-inputs", "runtime_fingerprint"), ("stale-age", "stale or future"), ("auth-exclusion", "auth"),
])
def test_exact_real_aggregate_and_current_collection(real_bundle, mutation, diagnostic):
    from scripts.train_handoff_core import ArtifactStore, EvidenceError
    from scripts.train_handoff_results import check_real

    root, manifest, expected, hashes, write = real_bundle
    aggregate = "aggregate-chosen.json"
    if mutation == "other-aggregate":
        aggregate = "aggregate-newer.json"
    if mutation == "extra-collected":
        write("collection.log", NODE + "\ntests/test_new.py::test_new\n")
    if mutation == "new-attempt":
        write("attempts.jsonl", (root / "attempts.jsonl").read_text()
              + json.dumps({"group": GROUP, "directory": "read-123456789abd"}) + "\n")
    if mutation == "substituted-child":
        (root / f"{ATTEMPT}/{GROUP}.xml").write_text("<testsuite/>")
    if mutation == "bad-cleanup":
        write(f"{ATTEMPT}/summary.json", {"results": {"cleanup": 1}})
    if mutation == "stale-inputs":
        expected[GROUP]["runtime_fingerprint"] = "different runtime"
    if mutation == "stale-age":
        name = f"{ATTEMPT}/shard.json"
        write(name, dict(json.loads((root / name).read_text()), created_at=time.time() - 86401))
    if mutation == "auth-exclusion":
        payload = json.loads((root / aggregate).read_text())
        write(aggregate, dict(payload, not_configured={NODE: "user-token"}))
    if diagnostic:
        with pytest.raises(EvidenceError, match=diagnostic):
            check_real(ArtifactStore(root), hashes, manifest, expected, {}, aggregate)
    else:
        assert check_real(ArtifactStore(root), hashes, manifest, expected, {}, aggregate) == 1


def test_real_aggregate_uses_the_nested_attempt_root(tmp_path, real_bundle):
    from scripts.train_handoff_core import ArtifactStore
    from scripts.train_handoff_results import check_real

    root, manifest, expected, hashes, write = real_bundle
    assert root.parent == tmp_path
    root.rename(tmp_path / "real")
    bundle = tmp_path / "real"
    name = "aggregate-chosen.json"
    data = json.loads((bundle / name).read_text())
    data["groups"][GROUP]["evidence_dir"] = str(bundle / ATTEMPT)
    raw = json.dumps(data)
    (bundle / name).write_text(raw)
    hashes[name] = hashlib.sha256(raw.encode()).hexdigest()
    top = {f"real/{key}": digest for key, digest in hashes.items()}
    assert check_real(ArtifactStore(tmp_path), top, manifest, expected, {}, "real/" + name,
                      attempts_path="real/attempts.jsonl", collection_path="real/collection.log") == 1


def test_partial_real_only_loads_selected_latest_attempt(real_bundle):
    from scripts.train_handoff import release_real_scope
    from scripts.train_handoff_core import ArtifactStore, EvidenceError
    from scripts.train_handoff_results import check_real

    root, manifest, expected, hashes, write = real_bundle
    other_node = "tests/test_other.py::test_other"
    manifest["groups"]["other"] = [other_node]
    runtime = {**expected[GROUP], "manifest_hash": manifest_hash({**manifest, "not_configured": {}})}
    expected = {GROUP: runtime, "other": runtime}
    write("collection.log", NODE + "\n" + other_node + "\n")
    journal = (root / "attempts.jsonl").read_text()
    journal += json.dumps({"group": "other", "directory": "other-123456789abc"}) + "\n"
    write("attempts.jsonl", journal)
    shard = f"{ATTEMPT}/shard.json"
    write(shard, {**json.loads((root / shard).read_text()), **runtime})
    store = ArtifactStore(root)
    open_writes = {"post": {"group": "other", "write": "unknown"}}
    groups = release_real_scope([GROUP], open_writes, {"post": {GROUP}})
    assert check_real(store, hashes, manifest, expected, {}, None, required_group=groups[0]) == 1
    with pytest.raises(EvidenceError, match="unknown write"):
        release_real_scope([GROUP, "other"], open_writes, {"post": {GROUP}})
    with pytest.raises(EvidenceError, match="latest"):
        check_real(store, hashes, manifest, expected, {}, "aggregate-chosen.json")
    write("attempts.jsonl", journal + json.dumps({"group": GROUP, "directory": "read-123456789abd"}) + "\n")
    with pytest.raises(EvidenceError, match="latest"):
        check_real(store, hashes, manifest, expected, {}, None, required_group=GROUP)


def test_manifest_listed_shared_runtime_change_requires_every_group(tmp_path, monkeypatch):
    from scripts import train_handoff as handoff

    changed = "tests/test_group_one.py"
    manifest = {"groups": {"one": [changed + "::test_one"], "two": ["tests/test_group_two.py::test_two"]}}
    snapshot = {"tree": "b" * 40, "real_attempts": "real/attempts.jsonl", "real_groups": ["one", "two"],
                "contours": {"real": {"auth": {}}}}
    window = {"snapshot": "snapshot.json", "tree": snapshot["tree"]}
    checkpoint = {"files": {}, "real_roots": {"534": "real"}}
    monkeypatch.setattr(handoff, "_json_file", lambda *_: snapshot)
    monkeypatch.setattr(handoff, "_check_environment_observations", lambda *_: None)
    monkeypatch.setattr(handoff, "git_blob", lambda *_: json.dumps(manifest).encode())
    monkeypatch.setattr(handoff, "configured_manifest", lambda *_: (manifest, []))
    monkeypatch.setattr(handoff, "_verify_test_result", lambda **_: 2)
    changes = {"real": {changed: {}}, "real_runtime": {changed: {}}}
    rows = handoff._verify_window(tmp_path, None, checkpoint, {"534": {"real": "run.json"}}, window,
                                  "534", {"real"}, False, {changed}, changes)
    assert rows == [{"scope": "534", "gate": "real", "status": "verified", "count": 2}]
