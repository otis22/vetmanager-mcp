"""Focused controls for the stand-alone schedule read and its release evidence."""

import asyncio
from datetime import datetime, timedelta, timezone
import io
import json
import sys

import httpx
import pytest

from scripts import schedule_release_probe as probe
from scripts import train_handoff as handoff
from scripts.train_handoff_core import ArtifactStore, EvidenceError, sha256


def test_independent_schedule_uses_real_registered_tool_in_synthetic_mode(capsys):
    assert probe.main(["synthetic"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report == {"schema_version": 1, "mode": "synthetic", "refused": 0,
                      "requests": [[*step, 200] for step in probe._plan(probe.PAGES)]}


def test_live_fixture_checks_every_page_with_a_late_equal_time_pair():
    rows = [[f"2026-04-10 {hour:02d}:00:00", hour] for hour in range(1, 13)]
    rows[8][0] = rows[7][0]
    raw = json.dumps({"domain": "devslon67", "host": "devslon67.vetmanager2.ru", "key": "synthetic",
                      "day": "2026-04-10", "clinic_id": 1, "rows": rows}).encode()
    config, pages = probe._live_fixture(raw)
    assert pages == [[100, 0], [1, 7], [1, 8], [2, 0], [2, 2], [2, 4], [2, 6], [2, 8], [2, 10], [2, 12]]
    receipt = {"schema_version": 1, "mode": "live", "requests": [], "refused": 0}
    profile = {**probe.PROFILE, "discovery": None, "schedule": {**probe.PROFILE["schedule"], "pages": pages}}
    sync, asynchronous = probe._transport_check(profile, config, receipt, synthetic=True)
    with sync, asynchronous:
        asyncio.run(probe._exercise(config, pages, synthetic=False))
    probe.validate_receipt(receipt, "live", pages)


@pytest.mark.parametrize("method, origin, path", [
    ("POST", "https://billing-api.vetmanager.cloud", "/host/schedule-test"),
    ("GET", "https://wrong.example", "/host/schedule-test"),
    ("GET", "https://billing-api.vetmanager.cloud", "/host/unrelated"),
    ("GET", "https://billing-api.vetmanager.cloud", "/host/schedule-test?other=1"),
])
def test_unapproved_request_is_stopped_before_the_wire(monkeypatch, method, origin, path):
    def wire(*_):
        raise AssertionError("unapproved request reached the transport")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", wire)
    result = {"requests": [], "refused": 0}
    config = {"domain": "schedule-test", "host": "schedule-test.vetmanager.cloud", "key": "synthetic"}
    sync, _ = probe._transport_check(probe.PROFILE, config, result)
    with sync, httpx.Client(trust_env=False) as client:
        with pytest.raises(ValueError, match="approved profile sequence"):
            client.request(method, origin + path)
    assert result == {"requests": [], "refused": 1}


def test_schedule_get_receipt_is_independent_of_full_real(tmp_path, monkeypatch):
    root = tmp_path / "package"
    root.mkdir(mode=0o700)
    receipt = "schedule-get/synthetic.json"
    (root / receipt).parent.mkdir()
    image = "sha256:" + "1" * 64
    tree, head = "2" * 40, "3" * 40
    checkout = {"cwd": str(tmp_path), "tree": tree, "head": head}
    argv = ["docker", "run", "--rm", "-i", "--network", "none", "-v", f"{tmp_path}:/app:ro", "-w", "/app",
            image, "python", "-B", "-W", "error", "-m", "scripts.schedule_release_probe", "synthetic"]
    log = {"schema_version": 1, "mode": "synthetic", "refused": 0,
           "requests": [[*step, 200] for step in probe._plan(probe.PAGES)]}
    now = datetime.now(timezone.utc)
    effective = {"command": argv[12:]}
    final = {"tree": tree, "head": head, "snapshot": "snapshot.json",
             "schedule_get": {"execution": receipt, "mode": "synthetic"}}
    snapshot = json.dumps({"generation": 1, "tree": tree, "captured_at": now.isoformat(),
                           "contours": {"default": {"image_id": image}}}).encode()
    (root / "snapshot.json").write_bytes(snapshot)
    monkeypatch.setattr(handoff, "_check_environment_observations", lambda *_: None)
    run = {"schema_version": 1, "role": "run.schedule-get", "argv": argv, "started": now.isoformat(),
           "finished": now.isoformat(), "exit": 0, "outputs": {}, "image_id": image, "ending_image_id": image,
           "checkout": checkout, "ending_checkout": checkout, "effective": effective, "ending_effective": effective}
    store = ArtifactStore(root)

    def verify():
        payload = json.dumps(log).encode()
        record = json.dumps({**run, "invocation_sha256": sha256(json.dumps(run["argv"]).encode()),
                             "log_sha256": sha256(payload)}).encode()
        (root / receipt).write_bytes(record)
        (root / (receipt + ".log")).write_bytes(payload)
        checkpoint = {"generation": 1, "files": {receipt: sha256(record), receipt + ".log": sha256(payload),
                                "snapshot.json": sha256(snapshot)},
                      "started": (now - timedelta(seconds=1)).isoformat(), "sealed": now.isoformat()}
        return handoff._verify_schedule_get(tmp_path, store, checkpoint, final, None)

    assert verify() == {"scope": "release", "gate": "schedule-get", "status": "verified",
                        "mode": "synthetic", "full_real": "not_evaluated"}
    foreign_image = "sha256:" + "4" * 64
    run["image_id"] = run["ending_image_id"] = foreign_image
    run["argv"] = [foreign_image if item == image else item for item in argv]
    with pytest.raises(EvidenceError, match="independently observed image"):
        verify()
    run["image_id"] = run["ending_image_id"] = image
    run["argv"] = argv
    run["checkout"] = run["ending_checkout"] = {**checkout, "head": "4" * 40}
    with pytest.raises(EvidenceError, match="authenticated candidate"):
        verify()
    run["checkout"] = run["ending_checkout"] = checkout
    log["requests"].pop()
    with pytest.raises(ValueError, match="unexpected read-only schedule trace"):
        verify()


def test_schedule_get_requires_confirmation_to_read_when_another_write_is_unknown(tmp_path):
    from scripts.train_handoff_core import ManualRequired

    incident = {"post": {"group": "other", "write": "unknown"}}
    assert handoff.release_real_scope(["schedule-get"], incident, {"post": {"schedule-get"}}) == ["schedule-get"]
    with pytest.raises(EvidenceError, match="unknown write"):
        handoff.release_real_scope(["schedule-get", "other"], incident, {"post": {"schedule-get"}})
    with pytest.raises(ManualRequired, match="independently confirmed"):
        handoff._verify_schedule_get(tmp_path, ArtifactStore(tmp_path), {"files": {}}, {
            "schedule_get": {"execution": "schedule-get/live.json", "mode": "live"},
        }, None)


def test_live_entrypoint_requires_approval_before_exercising_tool(tmp_path, monkeypatch):
    rows = [["2026-04-10 10:00:00", 1], ["2026-04-10 10:00:00", 2]]
    config = {"domain": "devslon67", "host": "devslon67.vetmanager2.ru", "key": "synthetic",
              "day": "2026-04-10", "clinic_id": 1, "rows": rows}
    raw = json.dumps(config).encode()
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw)))
    calls = []

    async def exercise(*_, **__):
        calls.append("exercise")

    monkeypatch.setattr(probe, "_exercise", exercise)
    assert probe.main(["live"]) == 1
    assert calls == []

    register = b"synthetic incident register"
    (tmp_path / "register.json").write_bytes(register)
    declared = {"incident_register": "register.json", "artifacts": {"register.json": sha256(register)},
                "incidents": {}, "schedule_get_input_fingerprint": "current",
                "schedule_get_fixture_sha256": sha256(raw), "schedule_get_fixture_shape": {"rows": 2, "seam": 0}}
    approval = json.dumps(declared).encode()
    (tmp_path / "assessment.json").write_bytes(approval)
    monkeypatch.setattr(probe, "ArtifactStore", lambda _: ArtifactStore(tmp_path))
    monkeypatch.setattr("scripts.offline_gate_manifest.source_fingerprint", lambda: "current")
    args = ["live", "--assessment", "assessment.json", "--assessment-sha256", sha256(approval)]
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw + b"\n")))
    assert probe.main(args) == 1
    assert calls == []
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw)))
    assert probe._approved_live_fixture("assessment.json", sha256(approval))[0] == config
