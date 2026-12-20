"""Controls for the current trusted checkpoint and runner command binding."""

import json
from datetime import datetime, timezone
import hashlib
import sys

import pytest


def test_capture_retains_current_generation_and_detects_replay(tmp_path):
    from scripts.capture_train_handoff import begin, seal
    from scripts.train_handoff_core import ArtifactStore, EvidenceError

    begin(tmp_path, 1, None)
    (tmp_path / "result.json").write_text('{"synthetic": true}')
    first = seal(tmp_path, 1, {"report": "result.json"}, ["result.json"])
    store = ArtifactStore(tmp_path)
    sealed = store.checkpoint(1, first)
    assert sealed["files"].keys() == {"result.json"}
    begin(tmp_path, 2, first)
    with pytest.raises(EvidenceError, match="checkpoint"):
        store.checkpoint(1, first)
    with pytest.raises(EvidenceError, match="generation"):
        seal(tmp_path, 1, {}, [])


def test_fresh_output_rejects_reuse(tmp_path):
    from scripts.capture_train_handoff import fresh_outputs
    from scripts.train_handoff_core import EvidenceError

    output = tmp_path / "native"
    fresh_outputs(output, ["coverage.xml", "default-gate.json"])
    assert all(not path.read_bytes() for path in output.iterdir())
    (output / "coverage.xml").write_text("old")
    with pytest.raises(EvidenceError, match="already exists"):
        fresh_outputs(output, ["coverage.xml", "default-gate.json"])
    assert (output / "coverage.xml").read_text() == "old"


def test_runner_cannot_be_substituted_for_default():
    from scripts.train_handoff import check_invocation
    from scripts.train_handoff_core import EvidenceError

    record = {"runner": ["python", "scripts/run_default_test_suite.py"], "contour": "default"}
    check_invocation("default", record)
    with pytest.raises(EvidenceError, match="runner invocation"):
        check_invocation("default", dict(record, runner=["python", "-c", "print('synthetic')"]))


def test_current_snapshot_rejects_foreign_tree_and_generation():
    from scripts.train_handoff import check_snapshot
    from scripts.train_handoff_core import EvidenceError

    now = datetime.now(timezone.utc).isoformat()
    snapshot = {"generation": 2, "tree": "b" * 40, "captured_at": now, "contours": {}}
    assert check_snapshot(snapshot, 2, "b" * 40, now) == {}
    with pytest.raises(EvidenceError, match="snapshot"):
        check_snapshot(snapshot, 3, "b" * 40, now)
    with pytest.raises(EvidenceError, match="snapshot"):
        check_snapshot(snapshot, 2, "a" * 40, now)


def test_read_only_cli_rejects_missing_checkpoint_without_writes(tmp_path):
    from scripts.train_handoff import main

    out = tmp_path / "private"
    out.mkdir(mode=0o700)
    index = out / "index.json"
    index.write_text(json.dumps({"private": "do not print"}))
    assert main(["--repo", str(tmp_path), "--evidence", str(out), "--index", index.name,
                 "--generation", "1", "--checkpoint-sha256", "0" * 64, "--base", "1" * 40,
                 "--tree", "2" * 40, "--stages", "534", "--purpose", "prepare"]) == 1
    assert list(out.iterdir()) == [index]


def test_observer_records_exit_and_rejects_existing_report(tmp_path):
    from scripts.capture_train_handoff import observe
    from scripts.train_handoff_core import EvidenceError

    old = tmp_path / "old.xml"
    old.write_text("borrowed output")
    with pytest.raises(EvidenceError, match="pre-existing"):
        observe(tmp_path, tmp_path, [sys.executable, "-c", "raise SystemExit(51)"], ["old.xml"], "failed.json")
    command = [sys.executable, "-c", "from pathlib import Path; Path('new.xml').write_text('fresh')"]
    assert observe(tmp_path, tmp_path, command, ["new.xml"], "capture.json") == 0
    receipt = json.loads((tmp_path / "capture.json").read_text())
    assert receipt["exit"] == 0 and list(receipt["outputs"]) == ["new.xml"]
    assert receipt["invocation_sha256"] and receipt["started"] <= receipt["finished"]


def test_cannot_discard_prior_failed_review_history(tmp_path):
    from scripts.capture_train_handoff import begin, seal
    from scripts.train_handoff_core import EvidenceError

    begin(tmp_path, 1, None)
    journal = {"534:prd": [{"role": "astra", "ordinal": 1, "exit": 1}]}
    digest = seal(tmp_path, 1, {"review_journal": journal}, [])
    begin(tmp_path, 2, digest)
    with pytest.raises(EvidenceError, match="review journal"):
        seal(tmp_path, 2, {"review_journal": {"534:prd": []}}, [])


def test_observed_entrypoint_cannot_be_hidden_in_unrelated_arguments():
    from scripts.train_handoff import _argv_includes

    runner = ["python", "scripts/run_default_test_suite.py"]
    assert _argv_includes(runner, runner)
    assert _argv_includes(["docker", "run", "--rm", "image", *runner], runner)
    assert not _argv_includes(["python", "-c", "print('synthetic')", *runner], runner)


def test_host_process_cannot_declare_container_image(monkeypatch):
    from scripts import capture_train_handoff as capture
    from scripts.train_handoff_core import EvidenceError

    monkeypatch.setattr(capture, "image_id", lambda name: "sha256:" + "a" * 64)
    with pytest.raises(EvidenceError, match="host invocation"):
        capture._execution_image(["python", "-m", "pytest"], "some-test-image")


def test_observed_container_cannot_overlay_collected_tests(tmp_path, monkeypatch):
    from scripts import capture_train_handoff as capture
    from scripts.train_handoff_core import EvidenceError

    monkeypatch.setattr(capture.subprocess, "check_output", lambda *_args, **_kwargs: b"null\n")
    root = ["docker", "run", "--rm", "-v", f"{tmp_path}:/app:ro", "-w", "/app"]
    command = ["image", "python", "-m", "pytest"]
    assert capture._check_bound_checkout(tmp_path, [*root, *command], "a" * 40)["cwd"] == "/app"
    with pytest.raises(EvidenceError, match="overlays"):
        capture._check_bound_checkout(tmp_path, [*root, "-v", "/tmp/synthetic:/app/tests:ro", *command], "a" * 40)


def test_aggregate_observation_does_not_publish_success_when_child_changes(tmp_path, monkeypatch):
    from scripts import capture_train_handoff as capture
    from scripts.train_handoff_core import EvidenceError

    digests = iter(({"result.xml": "before"}, {"result.xml": "different"}))
    monkeypatch.setattr(capture, "_aggregate_children", lambda *_: next(digests))
    monkeypatch.setattr(capture, "_fresh_real_outputs", lambda *_: {"aggregate.json": "synthetic"})
    monkeypatch.setattr(capture.subprocess, "run", lambda *a, **k: capture.subprocess.CompletedProcess(a, 0))
    with pytest.raises(EvidenceError, match="inputs changed"):
        capture.observe(tmp_path, tmp_path, ["python3", "scripts/run_isolated_test_suite.py", "--aggregate"],
                        [], "run.json", role="run.real")
    assert not (tmp_path / "run.json").read_bytes()


@pytest.mark.parametrize("mode, paths, expected", [
    ("local", {"docs/guide.md"}, (0, "verified")),
    ("prepare", {"docs/guide.md"}, (2, "provisional")),
    ("local", {"unclassified"}, (2, "manual-required")),
    ("release", {"docs/guide.md"}, (1, "blocked")),
])
def test_cli_applies_scope_without_claiming_release(mode, paths, expected, tmp_path, monkeypatch, capsys):
    from scripts import train_handoff as handoff
    from scripts.capture_train_handoff import begin, seal

    evidence = tmp_path / "private"
    evidence.mkdir(mode=0o700)
    base, head, tree, base_tree = (digit * 40 for digit in "1234")
    def now():
        return datetime.now(timezone.utc).isoformat()
    sets = {contour: [] for contour in ("default", "postgres", "real")}
    links = []
    for label, identity in (("before", base_tree), ("after", tree)):
        name = f"{label}.json"
        log = name + ".log"
        raw = json.dumps({"tree": identity, "paths": sets})
        (evidence / log).write_text(raw)
        argv = ["python3", "-m", "scripts.capture_train_handoff", "boundary-inputs", str(tmp_path), identity]
        record = {"schema_version": 1, "role": "inputs.boundary", "argv": argv,
                  "invocation_sha256": hashlib.sha256(json.dumps(argv).encode()).hexdigest(),
                  "started": now(), "finished": now(), "exit": 0, "outputs": {},
                  "log_sha256": hashlib.sha256(raw.encode()).hexdigest()}
        (evidence / name).write_text(json.dumps(record))
        links.extend((name, log))
    begin(evidence, 1, None)
    (evidence / "snapshot.json").write_text(json.dumps({"generation": 1, "tree": tree, "captured_at": now(), "contours": {}}))
    (evidence / "index.json").write_text(json.dumps({"schema_version": 1, "runs": {}}))
    window = {"stage": 534, "base": base, "head": head, "tree": tree, "before": sets, "after": sets,
              "boundary_before": "before.json", "boundary_after": "after.json", "snapshot": "snapshot.json"}
    plan = {"schema_version": 1, "base": base, "head": head, "tree": tree, "stages": [534], "windows": [window]}
    digest = seal(evidence, 1, plan, [*links, "snapshot.json"])

    def fake_git(_repo, *args):
        if args == ("rev-parse", f"{base}^{{tree}}"):
            return base_tree
        if args == ("rev-parse", f"{head}^{{tree}}"):
            return tree
        assert args[0] == "merge-base"
        return ""

    monkeypatch.setattr(handoff, "git_output", fake_git)
    monkeypatch.setattr(handoff, "verify_version", lambda *args: "provisional" if args[-1] == "prepare" else "verified")
    monkeypatch.setattr(handoff, "contour_input_paths", lambda *_: [])
    monkeypatch.setattr(handoff, "changed_paths", lambda *_: paths)
    args = ["--repo", str(tmp_path), "--evidence", str(evidence), "--index", "index.json", "--generation", "1",
            "--checkpoint-sha256", digest, "--base", base, "--tree", tree, "--head", head, "--purpose", mode, "--stages", "534"]
    assert handoff.main(args) == expected[0]
    assert json.loads(capsys.readouterr().out)["status"] == expected[1]


@pytest.mark.parametrize("mutation, diagnostic", [
    ("role", "role"), ("target", "checkout"), ("runtime", "fingerprints"), ("stdin", "different input"),
    ("stdout", "digest"), (None, None),
])
def test_observation_binds_process_to_role_tree_inputs_and_outputs(tmp_path, mutation, diagnostic):
    from scripts.train_handoff import _observed
    from scripts.train_handoff_core import ArtifactStore, EvidenceError

    def digest(raw):
        return hashlib.sha256(raw.encode()).hexdigest()

    role = "collect.owning"
    tree = "a" * 40
    checkout = {"cwd": str(tmp_path), "tree": tree}
    inputs = {"image_id": "sha256:" + "1" * 64, "fingerprint": "2" * 64}
    argv = ["python3", "-W", "error", "-m", "pytest", "--collect-only"]
    now = datetime.now(timezone.utc).isoformat()
    log = tmp_path / "run.json.log"
    log.write_text("an observed selection\n")
    log_hash = digest(log.read_text())
    stdin = "3" * 64
    record = {"schema_version": 1, "role": role, "argv": argv, "invocation_sha256": digest(json.dumps(argv)),
              "started": now, "finished": now, "exit": 0, "outputs": {}, "log_sha256": log_hash,
              "checkout": checkout, "ending_checkout": checkout, "starting_inputs": inputs,
              "ending_inputs": inputs, "stdin_sha256": stdin, "effective": {"cwd": "/app"},
              "ending_effective": {"cwd": "/app"}}
    if mutation == "role":
        record["role"] = "review.astra"
    if mutation == "target":
        record["ending_checkout"] = {**checkout, "tree": "b" * 40}
    if mutation == "runtime":
        record["starting_inputs"] = {**inputs, "fingerprint": "4" * 64}
    if mutation == "stdin":
        record["stdin_sha256"] = "5" * 64
    if mutation == "stdout":
        log.write_text("unobserved selection\n")
    raw = json.dumps(record)
    (tmp_path / "run.json").write_text(raw)
    hashes = {"run.json": digest(raw), "run.json.log": log_hash}
    if diagnostic:
        with pytest.raises(EvidenceError, match=diagnostic):
            _observed(ArtifactStore(tmp_path), hashes, "run.json", role=role, repo=tmp_path, tree=tree,
                      inputs=inputs, stdin_digest=stdin)
    else:
        assert _observed(ArtifactStore(tmp_path), hashes, "run.json", role=role, repo=tmp_path, tree=tree,
                         inputs=inputs, stdin_digest=stdin)["outputs"] == {"run.json.log": log_hash}
