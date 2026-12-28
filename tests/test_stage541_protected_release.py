"""Isolated image verification and protected EU publication transitions."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from scripts import drcloudy_cutover as controller
from scripts import drcloudy_state
from scripts.drcloudy_state import ReleaseState, StateStore
from scripts.report_contact_release_guard import PROBE, image_protects_report_contacts
from scripts.stage541_eu_publish import _require_installed_controller, publish_protected, recover_protected


ORIGIN = "https://eu.example.org"
IP = "192.0.2.3"
OLD = {"sha": "a" * 40, "image": "sha256:" + "1" * 64, "revisions": ["synthetic"]}
NEW = {"sha": "b" * 40, "image": "sha256:" + "2" * 64, "revisions": ["synthetic"]}


def test_image_probe_runs_the_product_behavior_and_preserves_useful_values():
    result = subprocess.run([sys.executable, "-B", "-c", PROBE], check=True,
                            capture_output=True, text=True)
    assert result.stdout.strip() == "protected"


def test_image_guard_never_accepts_a_tag_or_unconfirmed_result():
    calls = []

    def run(*args, timeout):
        calls.append(args)
        assert timeout == 45
        assert args[-4:] == (NEW["image"], "-B", "-c", PROBE)
        assert "--pull=never" in args and "--read-only" in args
        assert args[args.index("--network") + 1] == "none"
        return "unexpected output"

    assert not image_protects_report_contacts("recovery:latest", run)
    assert not calls
    assert not image_protects_report_contacts(NEW["image"], run)
    assert len(calls) == 1


def test_eu_launcher_pins_the_installed_controller_and_its_release_state(tmp_path):
    root = Path(controller.__file__).resolve().parents[1]
    files = [f"scripts/{name}.py" for name in ("drcloudy_cutover", "drcloudy_state", "drcloudy_release")]
    pin = {"files": {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files}}
    path = tmp_path / "pin.json"
    path.write_text(json.dumps(pin))
    _require_installed_controller(root, path)
    with pytest.raises(RuntimeError, match="import path changed"):
        _require_installed_controller(tmp_path, path)
    pin["files"]["scripts/drcloudy_state.py"] = "0" * 64
    path.write_text(json.dumps(pin))
    with pytest.raises(RuntimeError, match="identity changed"):
        _require_installed_controller(root, path)


@pytest.fixture
def isolated_eu(tmp_path, monkeypatch):
    store = StateStore(tmp_path / "eu")
    second = StateStore(tmp_path / "independent")
    store.setup_control()
    second.setup_control()
    second.write(ReleaseState(generation=5, phase="public", current=NEW))
    second.ingress.write_text("5\n")
    worker = {}
    starts = []

    class LocalRelease:
        def __init__(self, _root, sha, _origin):
            self.record = {OLD["sha"]: OLD, NEW["sha"]: NEW}[sha]
            self.image = self.record["image"]
            self.sha = sha

        def verify_model(self):
            assert self.record in (OLD, NEW)

        def verify_worker(self):
            assert worker == self.record

        def revision(self):
            return self.record["revisions"]

        declared_revisions = revision

        def initialize_dependencies(self):
            assert not store.ingress.exists()

        def backup(self):
            assert not store.ingress.exists()

        def start_worker(self):
            worker.update(self.record)
            starts.append(self.record["image"])
            assert not store.ingress.exists()

    monkeypatch.setattr(controller, "LocalRelease", LocalRelease)
    monkeypatch.setattr(controller, "verify_current_worker", lambda _store, _state: None)
    monkeypatch.setattr(controller, "running_workers", lambda: ["synthetic-worker"] if worker else [])
    monkeypatch.setattr(controller, "migration_workers", lambda *_: [])
    def stop_worker():
        assert not store.ingress.exists()
        worker.clear()

    monkeypatch.setattr(controller, "stop_worker", stop_worker)
    monkeypatch.setattr(controller, "verify_public_endpoint",
                        lambda *_args: store.ingress.exists() or pytest.fail("ingress missing"))
    monkeypatch.setattr(controller, "host_for_origin", lambda _: "eu.example.org")
    monkeypatch.setattr(controller.Target, "verify", lambda *_args: None)
    monkeypatch.setattr(controller, "execute",
                        lambda args, **_: "protected" if NEW["image"] in args else "")
    return store, second, starts


def _publish(store, record, *, generation=None):
    if generation is None:
        generation = store.read().generation
    publish_protected(store, generation, record["sha"], record["image"], ORIGIN, IP)


def test_stopped_old_release_recovers_only_the_exact_protected_staged_image(isolated_eu):
    store, second, starts = isolated_eu
    second_before = (second.path.read_bytes(), second.ingress.read_bytes())
    store.request_stop()
    stopped = store.write(ReleaseState(generation=6, phase="stopped", current=OLD))
    with pytest.raises(RuntimeError, match="did not prove"):
        recover_protected(store, stopped.generation, OLD["sha"], OLD["image"], ORIGIN)
    assert not starts and not store.ingress.exists()
    recover_protected(store, stopped.generation, NEW["sha"], NEW["image"], ORIGIN)
    assert starts == [NEW["image"]]
    assert store.read().phase == "local_ready" and not store.ingress.exists()
    assert store.read().current == NEW and store.read().previous == OLD
    with pytest.raises(RuntimeError, match="generation changed"):
        _publish(store, NEW, generation=stopped.generation)
    _publish(store, NEW)
    assert store.read().phase == "public" and store.ingress.exists()
    assert (second.path.read_bytes(), second.ingress.read_bytes()) == second_before


def test_protected_recovery_refuses_an_unsettled_migration(isolated_eu):
    store, _, starts = isolated_eu
    store.request_stop()
    state = store.write(ReleaseState(generation=6, phase="blocked", current=OLD,
                                    candidate={"migration": "synthetic"}))
    with pytest.raises(RuntimeError, match="settled stopped release"):
        recover_protected(store, state.generation, NEW["sha"], NEW["image"], ORIGIN)
    assert not starts and not store.ingress.exists() and store.read() == state


def test_publish_failure_fences_ingress_until_exact_protected_resume(isolated_eu, monkeypatch):
    store, _, starts = isolated_eu
    store.request_stop()
    stopped = store.write(ReleaseState(generation=6, phase="stopped", current=NEW, previous=OLD))
    recover_protected(store, stopped.generation, NEW["sha"], NEW["image"], ORIGIN)
    with monkeypatch.context() as failed:
        def failed_public_check(*_):
            assert store.ingress.exists()
            raise RuntimeError("synthetic public failure")

        failed.setattr(controller, "verify_public_endpoint", failed_public_check)
        with pytest.raises(RuntimeError, match="synthetic public failure"):
            _publish(store, NEW)
    assert store.read().phase == "stopped" and not store.ingress.exists()
    recover_protected(store, store.read().generation, NEW["sha"], NEW["image"], ORIGIN)
    assert not store.ingress.exists()
    _publish(store, NEW)
    assert store.read().phase == "public" and store.ingress.exists()
    assert starts == [NEW["image"], NEW["image"]]


def test_publish_start_failure_fences_partially_created_ingress(isolated_eu, monkeypatch):
    store, _, _ = isolated_eu
    store.request_stop()
    stopped = store.write(ReleaseState(generation=6, phase="stopped", current=NEW))
    controller.restart_approved(store, stopped, rollback=False, origin=ORIGIN)
    generation = store.read().generation
    atomic_write = drcloudy_state.atomic_write
    original_error = OSError("synthetic marker sync failure")
    worker_stops = []
    stop_worker = controller.stop_worker

    def fail_after_ingress(path, text):
        atomic_write(path, text)
        if path == store.ingress:
            raise original_error

    def record_stop():
        stop_worker()
        worker_stops.append(True)

    monkeypatch.setattr(drcloudy_state, "atomic_write", fail_after_ingress)
    monkeypatch.setattr(controller, "stop_worker", record_stop)
    with pytest.raises(OSError) as exc:
        _publish(store, NEW)
    assert exc.value is original_error
    assert not store.ingress.exists() and store.stopped.exists() and worker_stops
    assert store.read().phase == "stopped" and store.read().generation == generation
