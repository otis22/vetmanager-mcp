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


@pytest.mark.parametrize("offline", [
    "missing", "missing-observation", "wrong-root", "wrong-totals", "misplaced-failure",
    "invalid-assessment", "contradictory-exit", "mcp-failure", "unknown-write", "invalid-node",
    "malformed-checkout", "missing-confirmation", "intersecting-write", "setup-error", "failure-and-teardown",
    "wrong-live-image", "conflicting-live-steps", "boolean-live-step",
    "boolean-outcome-count", "skip-errors", "not-configured",
    "first-group-invalid", "second-group-invalid", "first-live-incomplete", "first-live-malformed",
    "first-live-incomplete-with-pass", "valid",
])
def test_failed_live_receipt_survives_independent_offline_decision(real_bundle, monkeypatch, capsys, offline):
    from scripts import train_handoff as handoff
    from scripts.train_handoff_core import ArtifactStore

    root, manifest, expected, hashes, write = real_bundle
    incomplete_live = offline in {"first-live-incomplete", "first-live-malformed", "first-live-incomplete-with-pass"}
    passing_group = "other" if offline == "first-live-incomplete-with-pass" else None
    if incomplete_live or offline in {"first-group-invalid", "second-group-invalid"}:
        manifest["groups"]["other"] = ["tests/test_other.py::test_other"]
    groups = list(manifest["groups"])
    runtime = {**expected[GROUP], "manifest_hash": manifest_hash({**manifest, "not_configured": {}})}
    expected = dict.fromkeys(groups, runtime)
    attempts = {group: f"{group}-123456789abc" for group in groups}
    write("attempts.jsonl", "".join(
        json.dumps({"group": group, "directory": attempt}) + "\n" for group, attempt in attempts.items()
    ))
    write("collection.log", "".join(nodes[0] + "\n" for nodes in manifest["groups"].values()))
    base, head, tree = "a" * 40, "b" * 40, "c" * 40
    default = {"image_id": "sha256:" + "1" * 64}
    real = {"groups": expected, "auth": {}, "attempt_index_sha256": hashes["attempts.jsonl"]}
    timestamp = "2026-12-24T12:00:00+00:00"
    snapshot = {"tree": tree, "generation": 1, "captured_at": timestamp, "real_attempts": "attempts.jsonl",
                "real_config_args": [], "real_groups": groups, "contours": {"real": real, "default": default}}
    run = {"contour": "real", "runner": ["python3", "scripts/run_isolated_test_suite.py", "--group"],
           "tree": tree, "inputs": real, "starting_inputs": real,
           "exits": {"test": 0 if offline == "contradictory-exit" else 1, "collection": 0, "cleanup": 0},
           "files": {"attempts": "attempts.jsonl", "collection": "collection.log"},
           "collection_execution": "collector.json", "group_executions": {group: group for group in groups}}
    upstream = {}
    for number, (group, attempt) in enumerate(attempts.items(), start=1):
        (root / attempt).mkdir(exist_ok=True)
        node, = manifest["groups"][group]
        classname, name = node.split(".py::")
        classname = classname.replace("/", ".")
        live_exit = int(group != passing_group)
        write(f"{attempt}/shard.json", {**runtime, "group": group, "nodes": [node],
                                        "created_at": time.time(), "results": {"test": live_exit, "cleanup": live_exit}})
        steps = {"real-group": live_exit, "cleanup": 0}
        live_step = {"conflicting-live-steps": 0, "boolean-live-step": True}.get(offline, steps["real-group"])
        write(f"{attempt}/summary.json", {
            "test_image_id": "wrong" if offline == "wrong-live-image" else runtime["image_id"],
            "results": steps, "steps": {**steps, "real-group": live_step},
        })
        write(f"{attempt}/cleanup.log", "synthetic cleanup\n")
        setup = offline == "setup-error"
        teardown = offline == "failure-and-teardown"
        case_start = f'<testcase classname="{classname}" name="{name}">'
        status = "error" if setup else "failure"
        cases = f"{case_start}<{status}/></testcase>" if live_exit else f"{case_start}</testcase>"
        if teardown:
            cases += f"{case_start}<error/></testcase>"
        xml = (f'<testsuites><testsuite tests="1" failures="{int(live_exit and not setup)}" errors="{int(setup or teardown)}"'
               f' skipped="0">{cases}</testsuite></testsuites>')
        if offline == "first-live-malformed" and group == GROUP:
            xml = "<testsuite/>"
        write(f"{attempt}/{group}.xml", xml)
        failed_count = True if offline == "boolean-outcome-count" else live_exit
        write(f"{attempt}/{group}.outcome.json", {"collected": 1, "nodes": {node: "failed" if live_exit else "passed"},
              "counts": {"passed": 1 - live_exit, "failed": failed_count, "skipped-not-configured": 0, "skipped-error": 0},
              "not_configured": [node] if offline == "not-configured" else [],
              "skip_errors": [node] if offline == "skip-errors" else []})
        if not live_exit:
            continue
        proof = {"outcome": "mcp_failure" if offline == "mcp-failure" else "upstream_failure_verified",
                 "write": "unknown" if offline == "unknown-write" else "not_applicable",
                 "failed_nodes": [node], "bug_report": f"https://example.org/issues/{number}"}
        upstream[group] = proof
        if offline == "missing":
            continue
        for label in ("upstream_receipt", "contract", "error_handling", "safety"):
            proof[label] = f"{group}-{label}"
            write(proof[label], "synthetic independent proof")
        junit = f"{group}-offline.xml"
        execution = f"{group}-offline.json"
        proof.update(offline_execution=execution, offline_junit=junit,
                     offline_nodes=[42] if offline == "invalid-node" else [node])
        wrapper = "unrelated" if offline == "wrong-root" else "testsuite"
        totals = 'tests="0" failures="1"' if offline == "wrong-totals" else 'tests="1" failures="0"'
        misplaced = "<failure/>" if offline == "misplaced-failure" else ""
        write(junit, f'<{wrapper} {totals} errors="0" skipped="0">'
              f'<testcase classname="{classname}" name="{name}"/>{misplaced}</{wrapper}>')
        runner = ["python", "-W", "error", "-m", "pytest", "-q", "-m", handoff.MARKERS["default"],
                  f"--junitxml=/evidence/{junit}", node]
        argv = ["docker", "run", "--rm", "--network", "none", "-v", f"{root}:/app:ro",
                "-v", f"{root}:/evidence", "-w", "/app", default["image_id"], *runner]
        checkout = [] if offline == "malformed-checkout" else {"tree": tree, "cwd": str(root)}
        write(execution + ".log", "synthetic offline test\n")
        write(execution, {"schema_version": 1, "role": "run.upstream-offline", "argv": argv,
                          "invocation_sha256": hashlib.sha256(json.dumps(argv).encode()).hexdigest(),
                          "started": timestamp, "finished": timestamp, "exit": 0,
                          "log_sha256": hashes[execution + ".log"], "checkout": checkout, "ending_checkout": checkout,
                          "effective": {"command": runner}, "ending_effective": {"command": runner},
                          "starting_inputs": default, "ending_inputs": default, "image_id": default["image_id"],
                          "ending_image_id": default["image_id"], "outputs": {junit: hashes[junit]}})
        proof["artifacts"] = {proof[label]: hashes[proof[label]] for label in (
            "upstream_receipt", "contract", "error_handling", "safety", "offline_execution", "offline_junit",
        )}
    invalid_group = {"first-group-invalid": GROUP, "second-group-invalid": "other"}.get(offline)
    if invalid_group:
        (root / upstream[invalid_group]["offline_junit"]).unlink()

    observed_receipt = handoff._observed

    def observe(store, sealed, filename, *, role, **kwargs):
        command = ["python3", "scripts/run_isolated_test_suite.py"]
        if role == "collect.real":
            return {"argv": [*command, "--validate-manifest", "--evidence-dir", str(root)],
                    "exit": 0, "outputs": {"collection.log": hashes["collection.log"]}}
        if role == "run.real-group":
            outputs = {name: digest for name, digest in hashes.items() if name.startswith(attempts[filename] + "/")}
            if offline in {"first-live-incomplete", "first-live-incomplete-with-pass"} and filename == GROUP:
                outputs.pop(f"{attempts[GROUP]}/{GROUP}.xml")
            return {"argv": [*command, "--group", filename, "--evidence-dir", str(root)],
                    "exit": int(filename != passing_group), "outputs": outputs}
        return observed_receipt(store, sealed, filename, role=role, **kwargs)

    def check_inputs(_store, _hashes, _snapshot, gates, _started):
        if offline == "missing-observation" and "default" in gates:
            raise handoff.EvidenceError("missing authenticated offline input observation")

    monkeypatch.setattr(handoff, "_check_environment_observations", check_inputs)
    monkeypatch.setattr(handoff, "_observed", observe)
    monkeypatch.setattr(handoff, "git_blob", lambda *_: json.dumps(manifest).encode())
    write("snapshot.json", snapshot)
    write("run.json", run)
    store = ArtifactStore(root)
    checkpoint = {"files": hashes, "real_roots": {"release": "."}}
    window = {"tree": tree, "snapshot": "snapshot.json"}
    runs = {"release": {"real": "run.json"}}
    changes = {"real": {"tests/test_article.py"}, "real_runtime": {}}

    if offline in {"missing-confirmation", "intersecting-write"}:
        write("register.json", {"incidents": ["open-post"]})
        write("receipt.json", {"write": "unknown"})
        write("assessment.json", {
            "base": base, "head": head, "tree": tree, "inputs": real, "incident_register": "register.json",
            "artifacts": {name: hashes[name] for name in ("register.json", "receipt.json")},
            "incidents": {"open-post": {"group": GROUP, "write": "unknown", "outcome": "upstream_failure_verified",
                                       "receipt": "receipt.json"}},
            "upstream": upstream,
        })
        write("index.json", {"schema_version": 1, "runs": runs})
        checkpoint.update(schema_version=1, base=base, tree=tree, head=head, stages=[534], generation=1,
                          started=timestamp, sealed=timestamp,
                          windows=[{**window, "base": base, "stage": 534, "before": {}, "after": {}}],
                          release={**window, "head": head, "after": {contour: [] for contour in handoff.CONTOURS},
                                   "need_deploy": True,
                                   "real_assessment": "assessment.json", "reviews": {"committed": {"target": head}}})
        monkeypatch.setattr(ArtifactStore, "checkpoint", lambda *_: checkpoint)
        monkeypatch.setattr(ArtifactStore, "verify_history", lambda *_: None)
        monkeypatch.setattr(handoff, "verify_version", lambda *_: "verified")
        monkeypatch.setattr(handoff, "_check_stage_boundaries", lambda *_: None)
        monkeypatch.setattr(handoff, "git_output", lambda *_: base)
        monkeypatch.setattr(handoff, "changed_paths", lambda *_: set(changes["real"]))
        monkeypatch.setattr(handoff, "tracked_input_details",
                            lambda *_: ({contour: {} for contour in handoff.CONTOURS}, {}))
        monkeypatch.setattr(handoff, "compare_input_details",
                            lambda *_: {"contours": {"real": changes["real"]}, "real_runtime": {}})
        monkeypatch.setattr(handoff, "applicable_gates",
                            lambda _paths, _before, _after, scope, *_args, **_kw: {"real"} if scope == "release" else set())
        monkeypatch.setattr(handoff, "check_need_deploy", lambda *_: True)
        monkeypatch.setattr(handoff, "release_real_groups", lambda *_: groups)
        monkeypatch.setattr(handoff, "_check_reviews", lambda *_: [])
        argv = ["--repo", str(root), "--evidence", str(root), "--index", "index.json", "--generation", "1",
                "--checkpoint-sha256", "d" * 64, "--base", base, "--tree", tree, "--head", head,
                "--purpose", "release", "--stages", "534"]
        if offline == "intersecting-write":
            argv += ["--real-assessment-sha256", hashes["assessment.json"]]
        assert handoff.main(argv) == (1 if offline == "intersecting-write" else 2)
        report = json.loads(capsys.readouterr().out)
        decision, = report["checks"]
    else:
        decisions = [] if offline == "invalid-assessment" else upstream
        decision, = handoff._verify_window(root, store, checkpoint, runs, window, "release", {"real"}, False,
                                           set(changes["real"]), changes, release_groups=groups, upstream=decisions)

    expected_status = {"valid": "verified", "missing-confirmation": "manual-required"}.get(offline, "blocked")
    assert decision["status"] == expected_status
    if offline in {"wrong-live-image", "conflicting-live-steps", "boolean-live-step", "boolean-outcome-count",
                   "skip-errors", "not-configured"}:
        assert "live_outcomes" not in decision
        return
    if offline == "intersecting-write":
        assert "unknown write" in decision["reason"]
    assert decision["full_real"] == "not_evaluated"
    assert [receipt["group"] for receipt in decision["live_outcomes"]] == (["other"] if incomplete_live else groups)
    for receipt in decision["live_outcomes"]:
        group = receipt["group"]
        if group == passing_group:
            assert receipt == {"group": group, "live_outcome": "passed", "live_exit": 0, "failed_nodes": []}
            continue
        assert receipt["live_exit"] == 1
        assert receipt["live_outcome"] == "failed"
        assert receipt["failed_nodes"] == manifest["groups"][group]
        if offline in {"setup-error", "failure-and-teardown"}:
            assert receipt["execution_error_nodes"] == manifest["groups"][group]
        if offline in {"invalid-assessment", "contradictory-exit", "missing-confirmation"}:
            assert "bug_report" not in receipt
        else:
            assert receipt["bug_report"] == upstream[group]["bug_report"]
        accepted = offline == "valid" or incomplete_live or (invalid_group is not None and group != invalid_group)
        assert receipt.get("offline_acceptance") == ("verified" if accepted else None)


@pytest.mark.parametrize("decision", [{GROUP: {"offline_junit": "unavailable.xml"}}, []])
def test_incident_assessment_does_not_read_offline_evidence(tmp_path, decision):
    from scripts import train_handoff as handoff
    from scripts.train_handoff_core import ArtifactStore, sha256

    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    inputs = {"groups": {GROUP: {"image_id": "test-image"}}}
    base, head, tree = ("a" * 40, "b" * 40, "c" * 40)
    files = {}

    def seal(name, record):
        raw = json.dumps(record).encode()
        (root / name).write_bytes(raw)
        files[name] = sha256(raw)

    seal("register.json", {"incidents": []})
    seal("snapshot.json", {"contours": {"real": inputs}})
    seal("assessment.json", {
        "base": base, "head": head, "tree": tree, "inputs": inputs,
        "incident_register": "register.json", "incidents": {}, "upstream": decision,
        "artifacts": {"register.json": files["register.json"]},
    })
    final = {"snapshot": "snapshot.json", "real_assessment": "assessment.json"}
    assert handoff._check_release_incidents(ArtifactStore(root), files, final, base, head, tree,
                                           [GROUP], files["assessment.json"]) == (decision, None)
