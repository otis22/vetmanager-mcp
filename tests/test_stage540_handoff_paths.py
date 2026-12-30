"""Regressions for binding sealed artifacts to a single observation root."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import pytest

from scripts import train_handoff as handoff
from scripts.capture_train_handoff import begin, observe, seal
from scripts.train_handoff_core import ArtifactStore, EvidenceError, sha256


_ROLES = ("run.owning", "collect.fast", "collect.real", "review.astra", "run.live", "run.real", "run.real-group")
_REPORT = "offline/owning.xml"


def _capture(root, prefix, role, outputs=(_REPORT,)):
    directory = root / prefix
    directory.mkdir(mode=0o700, exist_ok=True)
    for name in outputs:
        (directory / name).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    command = [
        sys.executable, "-c",
        "from pathlib import Path; import sys; "
        "[Path(path).write_text('<testsuites/>') for path in sys.argv[1:]]; print('collection')",
        *outputs,
    ]
    assert observe(directory, directory, command, list(outputs), "execution.json", role=role) == 0
    return (directory / "execution.json").relative_to(root).as_posix()


def _seal(root, execution, *outputs):
    digest = seal(root, 1, {}, [execution, execution + ".log", *outputs])
    store = ArtifactStore(root)
    return store, store.checkpoint(1, digest)["files"]


@pytest.mark.parametrize("role", _ROLES)
@pytest.mark.parametrize("prefix", ("", "run"))
def test_stage540_observation_paths_use_the_receipt_directory(tmp_path, role, prefix):
    begin(tmp_path, 1, None)
    execution = _capture(tmp_path, prefix, role)
    report = (Path(prefix) / _REPORT).as_posix()
    store, hashes = _seal(tmp_path, execution, report)
    record = handoff._observed(store, hashes, execution, role=role)
    assert record["outputs"] == {report: hashes[report], execution + ".log": hashes[execution + ".log"]}
    if prefix:
        assert _REPORT not in record["outputs"]


@pytest.fixture
def owning_package(tmp_path):
    begin(tmp_path, 1, None)
    (tmp_path / "run/offline").mkdir(mode=0o700, parents=True)
    report = "run/" + _REPORT
    execution = "run/owning.json"
    raw = b"<testsuites/>"
    (tmp_path / report).write_bytes(raw)
    (tmp_path / (execution + ".log")).write_bytes(b"synthetic owning receipt")
    identity = {"cwd": str(tmp_path), "tree": "a" * 40}
    inputs = {"image_id": "sha256:" + "b" * 64}
    runner = handoff.RUNNERS["owning"]
    now = datetime.now(timezone.utc).isoformat()
    effective = {"command": runner}
    receipt = {"schema_version": 1, "role": "run.owning", "argv": runner,
               "invocation_sha256": sha256(json.dumps(runner).encode()), "started": now, "finished": now,
               "exit": 0, "outputs": {_REPORT: sha256(raw)}, "log_sha256": sha256(b"synthetic owning receipt"),
               "image_id": inputs["image_id"], "ending_image_id": inputs["image_id"],
               "checkout": identity, "ending_checkout": identity, "starting_inputs": inputs, "ending_inputs": inputs,
               "effective": effective, "ending_effective": effective}
    (tmp_path / execution).write_text(json.dumps(receipt))
    run = {"tree": identity["tree"], "runner": runner, "execution": execution, "files": {"junit": report}}
    return run, inputs


def test_stage540_owning_report_is_bound_to_the_exact_nested_run(tmp_path, owning_package):
    run, inputs = owning_package
    report = run["files"]["junit"]
    twin = "sibling/" + _REPORT
    (tmp_path / twin).parent.mkdir(mode=0o700, parents=True)
    (tmp_path / twin).write_bytes((tmp_path / report).read_bytes())
    store, hashes = _seal(tmp_path, run["execution"], report, twin)
    assert hashes[report] == hashes[twin]
    handoff._bind_observation(store, hashes, "owning", run, inputs, tmp_path)
    for wrong in (twin, "absent.xml", "../outside.xml"):
        with pytest.raises(EvidenceError):
            handoff._bind_observation(store, hashes, "owning", {**run, "files": {"junit": wrong}}, inputs, tmp_path)
    with pytest.raises(EvidenceError):
        handoff._bind_observation(store, {**hashes, report: "f" * 64}, "owning", run, inputs, tmp_path)
    (tmp_path / report).write_bytes(b"<changed/>")
    with pytest.raises(EvidenceError, match="digest mismatch"):
        handoff._bind_observation(store, hashes, "owning", run, inputs, tmp_path)
    (tmp_path / report).unlink()
    (tmp_path / report).symlink_to(tmp_path.parent / "outside.xml")
    with pytest.raises(EvidenceError, match="symbolic evidence path"):
        handoff._bind_observation(store, hashes, "owning", run, inputs, tmp_path)


@pytest.mark.parametrize("bad", ("offline//owning.xml", "../outside.xml", "/outside.xml", "execution.json.log"))
def test_stage540_ambiguous_or_invalid_receipt_key_is_rejected(tmp_path, bad):
    begin(tmp_path, 1, None)
    execution = _capture(tmp_path, "run", "run.owning")
    receipt = json.loads((tmp_path / execution).read_bytes())
    receipt["outputs"][bad] = receipt["outputs"][_REPORT]
    (tmp_path / execution).write_text(json.dumps(receipt))
    store, hashes = _seal(tmp_path, execution, "run/" + _REPORT)
    with pytest.raises(EvidenceError):
        handoff._observed(store, hashes, execution)


def test_stage540_consumed_artifacts_use_the_aggregate_receipt_root(tmp_path):
    begin(tmp_path, 1, None)
    execution = _capture(tmp_path, "run", "run.real")
    report = "run/" + _REPORT
    receipt = json.loads((tmp_path / execution).read_bytes())
    receipt["consumed_artifacts"] = {_REPORT: receipt["outputs"][_REPORT]}
    (tmp_path / execution).write_text(json.dumps(receipt))
    store, hashes = _seal(tmp_path, execution, report)
    assert handoff._observed(store, hashes, execution)["consumed_artifacts"] == {report: hashes[report]}
