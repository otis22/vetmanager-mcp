"""A terminal receipt alone cannot authorize an unfenced host completion."""

from copy import deepcopy
from dataclasses import asdict
import json
import os
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

import pytest

from sale_setting_receipts import ATTEMPT_FIELDS, completion_sql
from scripts import drcloudy_cutover as controller
from scripts.drcloudy_state import ReleaseBusy, ReleaseState, StateStore
from scripts.sale_setting_operator import OperatorBlocked, PublishedEU
from scripts.sale_setting_operator_runtime import REVISION, stopped_state, stopped_workers


def verdict():
    receipt = json.dumps({"status": 201, "success": True, "sale_param_id": 38,
                          "response_sha256": "a" * 64})
    attempt = dict(zip(ATTEMPT_FIELDS, (
        "b" * 64, "11111111-1111-4111-8111-111111111111", "range", "c" * 64,
        "d" * 64, "e" * 64, False, True, True, 123, 201, receipt,
    )))
    return {"status": "verified", "sale_param_id": 38, "good_id": 34, "clinic_id": 1,
            "attempt": attempt, "observed_digest": "c" * 64,
            "observed_catalogue_digest": "d" * 64, "cache_refreshed": True}


def worker():
    return {"Id": "a" * 64, "Config": {"Labels": {
        "com.docker.compose.project": "drcloudy", "com.docker.compose.service": "mcp",
        "com.docker.compose.oneoff": "False",
    }}, "State": {"Status": "exited", "Running": False, "Restarting": False,
                  "Paused": False, "Dead": False, "Pid": 0},
            "HostConfig": {"RestartPolicy": {"Name": "no"}, "Privileged": False},
            "Mounts": [{"Destination": "/app/data", "Type": "volume", "RW": True, "Name": "data"}]}


@pytest.mark.parametrize("field,value", [("Running", True), ("Restarting", True), ("Paused", True),
                                         ("Dead", True), ("Pid", 123), ("Pid", False), ("Status", "running")])
def test_docker_stop_proof_rejects_an_alive_or_unconfirmed_owner(field, value):
    live = worker()
    live["State"][field] = value
    with pytest.raises(ValueError):
        stopped_workers([live], [live["Id"]], "drcloudy")


def test_docker_proof_requires_exact_id_restart_fence_and_shared_volume():
    base = worker()
    assert stopped_workers([base], [base["Id"]], "drcloudy") == "data"
    changes = [dict(base, Id="b" * 64), dict(base, Mounts=[]),
               dict(base, HostConfig={"RestartPolicy": {"Name": "always"}, "Privileged": False})]
    for changed in changes:
        with pytest.raises(ValueError):
            stopped_workers([changed], [base["Id"]], "drcloudy")


def test_host_client_uses_the_same_explicit_local_docker_endpoint_as_stop(tmp_path):
    calls = []
    operation = PublishedEU(tmp_path, "https://eu.example.org", run=lambda argv: calls.append(argv) or "")
    operation._remove_client("synthetic", "sha256:" + "a" * 64)
    assert tuple(calls[0][:len(controller.DOCKER)]) == controller.DOCKER


def test_image_probe_recognizes_an_annotated_alembic_revision(tmp_path):
    from scripts.sale_setting_operator_runtime import IMAGE_PROBE

    versions = tmp_path / "alembic" / "versions"
    versions.mkdir(parents=True)
    (versions / "annotated.py").write_text("revision: str = '20261226_000036'\n")
    program = IMAGE_PROBE.replace("Path('/app')", "Path(" + repr(str(tmp_path)) + ")")
    result = subprocess.run([sys.executable, "-c", program, "[]"], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["revisions"] == [REVISION]


def test_reader_inspect_verdict_cannot_be_used_for_completion():
    evidence = verdict()
    evidence["cache_refreshed"] = False
    with pytest.raises(ValueError):
        completion_sql(evidence)


@pytest.mark.parametrize("field", ATTEMPT_FIELDS)
def test_compare_and_delete_preserves_any_changed_attempt_field(field):
    evidence = verdict()
    stored = deepcopy(evidence["attempt"])
    value = stored[field]
    stored[field] = not value if type(value) is bool else value + 1 if type(value) is int else value + "x"
    with sqlite3.connect(":memory:") as connection:
        connection.execute("CREATE TABLE sale_setting_attempts (" + ",".join(ATTEMPT_FIELDS) + ")")
        connection.execute("INSERT INTO sale_setting_attempts VALUES (" + ",".join("?" for _ in stored) + ")",
                           tuple(stored.values()))
        assert connection.execute(completion_sql(evidence)).fetchall() == []
        assert connection.execute("SELECT count(*) FROM sale_setting_attempts").fetchone()[0] == 1


def test_compare_and_delete_completes_only_the_exact_attempt():
    evidence = verdict()
    with sqlite3.connect(":memory:") as connection:
        connection.execute("CREATE TABLE sale_setting_attempts (" + ",".join(ATTEMPT_FIELDS) + ")")
        connection.execute("INSERT INTO sale_setting_attempts VALUES (" + ",".join("?" for _ in ATTEMPT_FIELDS) + ")",
                           tuple(evidence["attempt"].values()))
        assert connection.execute(completion_sql(evidence)).fetchall() == [(evidence["attempt"]["attempt_id"],)]


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    operation = PublishedEU(tmp_path, "https://eu.example.org")
    approval = {"sha": "a" * 40, "image": "sha256:" + "a" * 64, "revisions": [REVISION]}
    store = operation.store
    store.setup_control()
    store.write(ReleaseState(generation=14, phase="public", current=approval))
    store.ingress.write_text("14\n")
    release = SimpleNamespace(image=approval["image"])
    monkeypatch.setattr(operation, "_controller", lambda: "controller")
    monkeypatch.setattr(operation, "_release", lambda _: release)
    monkeypatch.setattr(operation, "_workers", lambda _: [worker()])
    monkeypatch.setattr(operation, "_inventory", lambda _: {"synthetic": "unchanged"})
    monkeypatch.setattr(controller, "stop_release_processes", lambda: None)
    operation.run = lambda *_args, **_kwargs: ""
    result = operation.prepare()
    return operation, result["record"], release


def test_prepare_uses_the_existing_stop_transition_and_preserves_approvals(prepared):
    operation, identity, _ = prepared
    record = operation._load(identity)
    state = operation.store.read()
    stopped_state(record["before"], asdict(state), [record["stop_request"]], record["stop_request"])
    assert state.generation == 15 and state.phase == "stopped"
    assert state.current == record["before"]["current"] and not operation.store.ingress.exists()


def test_competing_operation_cannot_enter_the_existing_controller_lock(prepared):
    operation, identity, _ = prepared
    with StateStore(operation.root).locked():
        with pytest.raises(ReleaseBusy):
            operation.inspect(identity, {})


@pytest.mark.parametrize("change", ["generation", "request", "worker", "inventory", "controller"])
def test_changed_stop_or_writer_proof_rejects_completion(prepared, monkeypatch, change):
    operation, identity, _ = prepared
    if change == "generation":
        state = operation.store.read()
        operation.store.write(ReleaseState(generation=16, phase="stopped", current=state.current))
    elif change == "request":
        operation.store.request_stop()
    elif change == "worker":
        active = worker()
        active["State"]["Running"] = True
        monkeypatch.setattr(operation, "_workers", lambda _: [active])
    elif change == "inventory":
        monkeypatch.setattr(operation, "_inventory", lambda _: {"different": "image"})
    else:
        monkeypatch.setattr(operation, "_controller", lambda: "other")
    with pytest.raises(ValueError):
        operation.inspect(identity, {})


def test_apply_rejects_another_attempt_returned_by_reader(prepared, monkeypatch):
    from scripts import sale_setting_operator

    operation, identity, _ = prepared
    evidence = verdict()
    monkeypatch.setattr(operation, "_read", lambda *_args: evidence)
    monkeypatch.setattr(sale_setting_operator, "completion_sql",
                        lambda _: pytest.fail("A foreign attempt reached SQL preparation"))
    with pytest.raises(OperatorBlocked):
        operation.inspect(identity, {"sale_param_id": 38, "good_id": 34, "clinic_id": 1,
                                     "attempt_id": "22222222-2222-4222-8222-222222222222"}, apply=True)


@pytest.mark.parametrize("active", ["1", "0"])
def test_unknown_sql_never_repeats_delete_and_waits_for_original_backend(prepared, monkeypatch, active):
    operation, identity, release = prepared
    record = operation._load(identity)
    record.update(phase="sql_unknown", sql_client="synthetic", resource_digest="b" * 64)
    operation._save(record)
    queries = []
    def query(sql):
        queries.append(sql)
        return active if "pg_stat_activity" in sql else ""
    release.query = query
    monkeypatch.setattr(operation, "_remove_client", lambda *_args: None)
    if active == "1":
        with pytest.raises(OperatorBlocked, match="not_ended"):
            operation.reconcile_sql(identity)
        assert operation._load(identity)["phase"] == "sql_unknown"
    else:
        assert operation.reconcile_sql(identity)["status"] == "completed"
    assert not any("DELETE" in sql for sql in queries)
    assert len(queries) == (1 if active == "1" else 2)


def test_reconcile_can_end_its_surviving_sql_client_before_complete_worker_inventory(prepared, monkeypatch):
    operation, identity, release = prepared
    record = operation._load(identity)
    record.update(phase="sql_started", sql_client="synthetic", resource_digest="b" * 64)
    operation._save(record)
    alive = [True]
    def workers(_release):
        return [worker(), dict(worker(), Id="b" * 64)] if alive[0] else [worker()]
    monkeypatch.setattr(operation, "_workers", workers)
    monkeypatch.setattr(operation, "_remove_client", lambda *_args: alive.__setitem__(0, False))
    release.query = lambda _sql: "0" if "pg_stat_activity" in _sql else ""
    assert operation.reconcile_sql(identity)["status"] == "completed"
    assert alive == [False]


def test_reconcile_never_removes_a_client_with_another_operation_identity(prepared):
    operation, identity, release = prepared
    name = "sale-setting-sql-" + "a" * 32
    record = operation._load(identity)
    record.update(phase="sql_started", sql_client=name, resource_digest="b" * 64)
    operation._save(record)
    client = dict(worker(), Name="/" + name, Image=release.image)
    client["Config"]["Labels"]["com.docker.compose.oneoff"] = "True"
    client["Config"]["Env"] = ["SALE_SETTING_OPERATION_ID=another-operation"]
    removed = []
    def run(argv, **_kwargs):
        if "ps" in argv:
            return client["Id"]
        if "inspect" in argv:
            return json.dumps([client])
        removed.append(argv)
        return ""
    operation.run = run
    release.query = lambda _sql: "0" if "pg_stat_activity" in _sql else ""
    with pytest.raises(OperatorBlocked):
        operation.reconcile_sql(identity)
    assert removed == [] and operation._load(identity)["phase"] == "sql_started"


@pytest.mark.parametrize("foreign_kind", ["volume", "host", "namespace", "database", "owned-network"])
def test_foreign_container_outside_project_cannot_escape_the_storage_inventory(tmp_path, foreign_kind):
    directory = tmp_path / "release"
    expected = {"DATABASE_URL": "postgresql+asyncpg://postgres/vetmanager",
                "STORAGE_ENCRYPTION_KEY": "synthetic", "WEB_SESSION_SECRET": "synthetic"}
    owned = worker()
    owned["Image"] = "sha256:" + "a" * 64
    owned["Config"]["Labels"]["com.docker.compose.project.working_dir"] = str(directory)
    owned["Config"]["Env"] = [key + "=" + value for key, value in expected.items()]
    owned["HostConfig"]["NetworkMode"] = "foreign_default" if foreign_kind == "owned-network" else "drcloudy_default"
    owned["NetworkSettings"] = {"Networks": {"drcloudy_default": {"NetworkID": "n" * 64}}}
    outsider = {"Id": "b" * 64, "Config": {"Labels": {}, "Env": []},
                "HostConfig": {"NetworkMode": "bridge"}, "Mounts": []}
    if foreign_kind == "volume":
        outsider["Mounts"] = owned["Mounts"]
    elif foreign_kind == "host":
        outsider["HostConfig"]["NetworkMode"] = "host"
    elif foreign_kind == "namespace":
        outsider["HostConfig"]["NetworkMode"] = "container:" + owned["Id"]
    elif foreign_kind == "database":
        outsider["Config"]["Env"] = ["DATABASE_URL=postgresql+asyncpg://127.0.0.1/vetmanager"]
    def run(argv, **_kwargs):
        if "ps" in argv:
            return owned["Id"] if any("label=" in word for word in argv) else owned["Id"] + "\n" + outsider["Id"]
        if "network" in argv:
            return json.dumps([{"Id": "n" * 64, "Containers": {owned["Id"]: {}}}])
        return json.dumps([owned, outsider] if outsider["Id"] in argv else [owned])
    release = SimpleNamespace(image=owned["Image"], directory=directory,
        compose=lambda *_args: json.dumps({"services": {"mcp": {"environment": expected}},
                                           "volumes": {"mcp-data": {"name": "data"}}}))
    operation = PublishedEU(tmp_path, "https://eu.example.org", run=run)
    with pytest.raises(OperatorBlocked):
        operation._workers(release)


def test_apply_executes_one_exact_delete_after_two_complete_stop_proofs(prepared, monkeypatch):
    operation, identity, release = prepared
    evidence = verdict()
    calls = []
    monkeypatch.setattr(operation, "_read", lambda *_args: evidence)
    monkeypatch.setattr(operation, "_remove_client", lambda *_args: None)
    def client(_release, argv, **_kwargs):
        calls.append(argv)
        return json.dumps({"sql_acknowledged": True, "attempt_ids": [evidence["attempt"]["attempt_id"]]})
    monkeypatch.setattr(operation, "_compose_client", client)
    result = operation.inspect(identity, {"sale_param_id": 38, "good_id": 34, "clinic_id": 1,
        "attempt_id": evidence["attempt"]["attempt_id"]}, apply=True)
    assert result["status"] == "completed" and result["sql_acknowledged"] is True
    assert len(calls) == 1 and calls[0][-1] == completion_sql(evidence)
    with pytest.raises(OperatorBlocked):
        operation.inspect(identity, {}, apply=True)
    assert len(calls) == 1


@pytest.mark.parametrize("committed", [False, True])
def test_real_hard_exit_around_local_delete_is_observed_without_a_second_delete(prepared, monkeypatch, committed):
    operation, identity, release = prepared
    evidence = verdict()
    database = operation.root / "attempt.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE sale_setting_attempts (" + ",".join(ATTEMPT_FIELDS) + ")")
        connection.execute("INSERT INTO sale_setting_attempts VALUES (" + ",".join("?" for _ in ATTEMPT_FIELDS) + ")",
                           tuple(evidence["attempt"].values()))
    record = operation._load(identity)
    record.update(phase="sql_started", sql_client="synthetic", resource_digest=evidence["attempt"]["resource_digest"])
    operation._save(record)
    script = """
import os,sqlite3,sys
connection=sqlite3.connect(sys.argv[1])
connection.execute(sys.argv[2])
if sys.argv[3]=='True':connection.commit()
os._exit(79)
"""
    process = subprocess.run([sys.executable, "-c", script, str(database), completion_sql(evidence), str(committed)],
                             env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=10)
    assert process.returncode == 79
    queries = []
    def query(sql):
        queries.append(sql)
        if "pg_stat_activity" in sql:
            return "0"
        with sqlite3.connect(database) as connection:
            rows = connection.execute(sql).fetchall()
        return str(rows[0][0]) if rows else ""
    release.query = query
    monkeypatch.setattr(operation, "_remove_client", lambda *_args: None)
    result = operation.reconcile_sql(identity)
    assert result["status"] == ("completed" if committed else "retained")
    assert result["attempt_absent"] is committed
    assert all(sql.startswith("SELECT") for sql in queries)


@pytest.mark.parametrize("revision,guard,allowed", [
    ("20261225_000035", None, True), (REVISION, "trusted", True), (REVISION, "foreign", False),
])
def test_available_same_schema_images_require_the_published_guard_identity(tmp_path, monkeypatch, revision, guard, allowed):
    from scripts import sale_setting_operator as module

    operation = PublishedEU(tmp_path, "https://eu.example.org")
    releases = {}
    for sha in ("a" * 40, "b" * 40):
        directory = tmp_path / "releases" / sha
        directory.mkdir(parents=True)
        (directory / ".drcloudy-image-id").write_text("synthetic")
        releases[sha] = SimpleNamespace(sha=sha, directory=directory, image=sha,
            verify_model=lambda: None, compose=lambda *_args: '{}')
    monkeypatch.setattr(module, "files_digest", lambda *_args: "trusted")
    monkeypatch.setattr(controller, "LocalRelease", lambda _root, sha, _origin: releases[sha])
    def run(argv, **_kwargs):
        old = argv[-4] == "b" * 40
        return json.dumps({"revisions": [revision if old else REVISION],
                           "guard_digest": guard if old else "trusted"})
    operation.run = run
    if allowed:
        assert len(operation._inventory(releases["a" * 40])) == 2
    else:
        with pytest.raises(OperatorBlocked, match="protection"):
            operation._inventory(releases["a" * 40])


@pytest.mark.parametrize("rollback", [False, True])
@pytest.mark.parametrize("approved_revision", ["20261225_000035", REVISION])
def test_existing_eu_schema_barrier_before_worker_start(tmp_path, monkeypatch, rollback, approved_revision):
    store = StateStore(tmp_path)
    store.setup_control()
    approval = {"sha": "a" * 40, "image": "sha256:" + "a" * 64, "revisions": [approved_revision]}
    state = ReleaseState(generation=1, phase="public" if rollback else "stopped",
                         current=approval, previous=approval)
    store.write(state)
    if not rollback:
        store.request_stop()
    started = []
    candidate = SimpleNamespace(image=approval["image"], verify_model=lambda: None,
        initialize_dependencies=lambda: None, revision=lambda: [REVISION], start_worker=lambda: started.append(True))
    monkeypatch.setattr(controller, "LocalRelease", lambda *_args: candidate)
    monkeypatch.setattr(controller, "verify_current_worker", lambda *_args: None)
    monkeypatch.setattr(controller, "stop_worker", lambda: None)
    with store.locked():
        if approved_revision != REVISION:
            with pytest.raises(RuntimeError, match="PostgreSQL revisions"):
                controller.restart_approved(store, state, rollback=rollback, origin="https://eu.example.org")
            assert started == [] and store.read().phase == "blocked"
        else:
            controller.restart_approved(store, state, rollback=rollback, origin="https://eu.example.org")
            assert started == [True] and store.read().phase == "local_ready"


def test_unknown_sql_can_be_observed_after_same_release_restart_without_deleting_replacement(prepared, monkeypatch):
    operation, identity, release = prepared
    evidence = verdict()
    record = operation._load(identity)
    record.update(phase="sql_unknown", sql_client="synthetic", resource_digest=evidence["attempt"]["resource_digest"],
                  attempt_id=evidence["attempt"]["attempt_id"])
    operation._save(record)
    state = operation.store.read()
    operation.store.write(ReleaseState(generation=state.generation + 3, phase="public", current=state.current))
    calls = []
    replacement = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    def query(sql):
        calls.append(sql)
        return "0" if "pg_stat_activity" in sql else replacement
    release.query = query
    monkeypatch.setattr(operation, "_remove_client", lambda *_args: None)
    result = operation.reconcile_sql(identity)
    assert result["status"] == "retained" and not result["sql_acknowledged"]
    assert result["replacement_present"] is True
    assert calls and all(sql.startswith("SELECT") for sql in calls)
    assert operation.store.read().phase == "public"
