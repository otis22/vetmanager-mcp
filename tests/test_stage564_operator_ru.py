"""A completed Actions run alone does not fence an old RU launcher."""

from copy import deepcopy
import base64
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

from scripts.sale_setting_ru_history import fresh_history, validate_run
from scripts import sale_setting_operator_ru as ru
from scripts.sale_setting_operation_lock import operation_lock
from scripts import sale_setting_host_proof as host_proof
from tests.test_stage385_deploy_path import PROD_SITE
from tests.test_stage564_operator_host import verdict, worker

SHA = "a" * 40
SOURCE = Path(__file__).resolve().parents[1]


def successful_job():
    return {"id": 11, "name": "deploy", "status": "completed", "conclusion": "success", "steps": [
        {"name": "Stage immutable release", "conclusion": "success"},
        {"name": "Record deployed commit " + SHA, "conclusion": "success"},
    ]}


@pytest.mark.parametrize("case", ["live", "failed", "cancelled-with-job", "missing-stage",
                                  "missing-marker", "missing-directory", "symlink", "foreign-stager"])
def test_legacy_ru_admission_rejects_an_unproven_first_stage(tmp_path, case):
    directory = tmp_path / "releases" / SHA
    directory.mkdir(parents=True)
    source = (SOURCE / "scripts/stage385_release.py").read_text()
    (directory / "scripts").mkdir()
    (directory / "scripts/stage385_release.py").write_text(source)
    run = {"id": 1, "status": "completed", "conclusion": "success"}
    job = successful_job()
    if case == "live":
        run["status"] = "in_progress"
    elif case == "failed":
        job["conclusion"] = "failure"
    elif case == "cancelled-with-job":
        run["conclusion"] = "cancelled"
    elif case == "missing-stage":
        job["steps"][0]["conclusion"] = "skipped"
    elif case == "missing-marker":
        job["steps"].pop()
    elif case == "missing-directory":
        directory.rename(directory.with_name("b" * 40))
    elif case == "symlink":
        moved = directory.with_name("b" * 40)
        directory.rename(moved)
        directory.symlink_to(moved, target_is_directory=True)
    else:
        source = "raise RuntimeError('unconfirmed staging')\n"
    with pytest.raises(ValueError):
        validate_run(run, [job], tmp_path, lambda _sha: source)


def test_successful_staged_legacy_job_is_bound_to_existing_directory_identity(tmp_path):
    directory = tmp_path / "releases" / SHA
    (directory / "scripts").mkdir(parents=True)
    source = (SOURCE / "scripts/stage385_release.py").read_text()
    (directory / "scripts/stage385_release.py").write_text(source)
    result = validate_run({"id": 1, "status": "completed", "conclusion": "success"},
                          [successful_job()], tmp_path, lambda _sha: source)
    assert result[SHA]["inode"] == directory.stat().st_ino


def test_prior_failed_attempt_is_not_hidden_by_latest_success(tmp_path):
    failed = deepcopy(successful_job())
    failed["conclusion"] = "failure"
    with pytest.raises(ValueError):
        validate_run({"id": 1, "status": "completed", "conclusion": "success"},
                     [failed, successful_job()], tmp_path, lambda _sha: "")


def test_cancelled_run_without_any_jobs_has_no_admitted_host_launcher(tmp_path):
    assert validate_run({"id": 1, "status": "completed", "conclusion": "cancelled"},
                        [], tmp_path, lambda _sha: "") == {}


@pytest.mark.parametrize("case", ["missing-freshness", "different-checkout", "different-stage"])
def test_a_skipped_legacy_job_requires_its_original_workflow_freshness_barrier(tmp_path, case):
    original = yaml.safe_load((SOURCE / ".github/workflows/deploy-prod.yml").read_text())
    legacy = deepcopy(original)
    if case == "missing-freshness":
        scope, = [step for step in legacy["jobs"]["changes"]["steps"] if step.get("id") == "scope"]
        scope["run"] = "echo unsafe\n"
    elif case == "different-checkout":
        legacy["jobs"]["changes"]["steps"][0]["with"]["ref"] = "unconfirmed"
    else:
        stage, = [step for step in legacy["jobs"]["deploy"]["steps"] if step.get("name") == "Stage immutable release"]
        stage["run"] = "echo skip staging\n"
    class API:
        server_time = datetime(2026, 12, 26, tzinfo=timezone.utc)
        def get(self, route):
            parsed = urlsplit(route)
            parameters = parse_qs(parsed.query)
            page = int(parameters.get("page", ["1"])[0])
            if parsed.path == "/actions/workflows/deploy-prod.yml":
                return {"id": 5, "path": ".github/workflows/deploy-prod.yml", "state": "active"}
            if parsed.path.endswith("/runs"):
                status = parameters.get("status", [""])[0]
                rows = [] if status and status != "completed" else [
                    {"id": 9 if status else 1, "status": "completed", "conclusion": "success",
                     "head_sha": "b" * 40, "workflow_id": 5, "path": ".github/workflows/deploy-prod.yml"}]
                return {"total_count": len(rows), "workflow_runs": rows if page == 1 else []}
            if parsed.path.endswith("/jobs"):
                rows = [successful_job()] if "/9/" in parsed.path else [
                    {"id": 12, "name": "deploy", "status": "completed", "conclusion": "skipped", "steps": []}]
                return {"total_count": 1, "jobs": rows if page == 1 else []}
            if parsed.path == "/git/ref/heads/main":
                return {"object": {"sha": "9" * 40}}
            if parsed.path.startswith("/contents/"):
                name = parsed.path.removeprefix("/contents/")
                raw = yaml.safe_dump(legacy).encode() if parameters["ref"] == ["b" * 40] else (SOURCE / name).read_bytes()
                return {"type": "file", "encoding": "base64", "size": len(raw),
                        "content": base64.b64encode(raw).decode()}
            raise AssertionError(route)
    with pytest.raises(ValueError):
        fresh_history(API(), tmp_path, SHA)


@pytest.fixture
def ru_contour(tmp_path, monkeypatch):
    root = tmp_path / "live"
    directory = root / "releases" / SHA
    directory.mkdir(parents=True)
    state_dir = root / "release-state"
    state_dir.mkdir()
    state_bytes = json.dumps({"release": str(directory), "image": "sha256:" + "a" * 64,
                              "registration_privacy": True}).encode()
    (state_dir / "current.json").write_bytes(state_bytes)
    (state_dir / "base-nginx.conf").write_text(PROD_SITE)
    site = root / "site.conf"
    site.write_text(ru.deployment.render_nginx_site(PROD_SITE, "active"))
    environment = {"DATABASE_URL": "postgresql+asyncpg://postgres:5432/vetmanager",
                   "STORAGE_ENCRYPTION_KEY": "synthetic", "WEB_SESSION_SECRET": "synthetic",
                   "METRICS_AUTH_TOKEN": "synthetic"}
    model = {"services": {name: {"environment": environment} for name in ru.deployment.SLOTS},
             "volumes": {"mcp-data": {"name": "data"}}}
    events, workers = [], []
    controls = {"ignore_term": None, "exit_code": 0, "stderr_only": False}
    for index, service in enumerate(ru.deployment.SLOTS):
        item = worker()
        item.update(Id=("abc"[index] * 64), Image="sha256:" + "a" * 64)
        item["Config"]["Labels"].update({"com.docker.compose.project": "synthetic_ru",
            "com.docker.compose.service": service, "com.docker.compose.project.working_dir": str(directory)})
        item["Config"]["Env"] = [key + "=" + value for key, value in environment.items()]
        item["HostConfig"]["RestartPolicy"]["Name"] = "unless-stopped"
        item["HostConfig"]["NetworkMode"] = "synthetic_ru_default"
        item["NetworkSettings"] = {"Networks": {"synthetic_ru_default": {"NetworkID": "n" * 64}}}
        if index:
            item["State"].update(Status="running", Running=True, Pid=index + 10)
        else:
            item["State"]["ExitCode"] = 79
        workers.append(item)
    def run(argv, **_kwargs):
        events.append(argv)
        if "run" in argv:
            return json.dumps({"guard_digest": "trusted", "revisions": ["20261226_000036"]})
        if "ps" in argv:
            return "" if any(word.startswith("name=") for word in argv) else "\n".join(item["Id"] for item in workers)
        if "network" in argv:
            return json.dumps([{"Id": "n" * 64, "Containers": {item["Id"]: {} for item in workers if item["State"]["Running"]}}])
        if "inspect" in argv:
            return json.dumps(workers)
        if "update" in argv:
            item = next(item for item in workers if item["Id"] == argv[-1])
            item["HostConfig"]["RestartPolicy"]["Name"] = next(word.split("=", 1)[1] for word in argv if word.startswith("--restart="))
        if "kill" in argv and "--signal=TERM" in argv:
            item = next(item for item in workers if item["Id"] == argv[-1])
            if controls["ignore_term"] != item["Config"]["Labels"]["com.docker.compose.service"]:
                item["State"].update(Status="exited", Running=False, Pid=0, ExitCode=controls["exit_code"])
        if "start" in argv:
            item = next(item for item in workers if item["Id"] == argv[-1])
            item["State"].update(Status="running", Running=True, Pid=11)
        if "wait" in argv:
            return str(controls["exit_code"])
        if "logs" in argv:
            return "synthetic-drain-complete" if not controls["stderr_only"] or _kwargs.get("combine_output") else ""
        return ""
    def compose(*arguments, **_kwargs):
        if "run" in arguments:
            events.append(["sql", arguments[-1]])
            return json.dumps({"sql_acknowledged": True, "attempt_ids": [verdict()["attempt"]["attempt_id"]]})
        return json.dumps(model)
    release = SimpleNamespace(sha=SHA, directory=directory, state_bytes=state_bytes,
        state={"registration_privacy": True}, settings=b"synthetic-private-settings", image="sha256:" + "a" * 64,
        project="synthetic_ru", services=set(ru.deployment.SLOTS), compose=compose, model=model, environment={})
    monkeypatch.setattr(ru, "RURelease", lambda *_args: release)
    monkeypatch.setattr(ru, "fresh_history", lambda *_args: {"staged": {SHA: {
        "inode": directory.stat().st_ino, "device": directory.stat().st_dev}}})
    monkeypatch.setattr(ru, "no_legacy_launchers", lambda *_args: None)
    monkeypatch.setattr(ru, "files_digest", lambda *_args: "trusted")
    monkeypatch.setattr(ru.deployment, "_write_site", lambda text, path: path.write_text(text))
    monkeypatch.setattr(ru.deployment, "_wait_write_fence", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(ru.deployment, "_drain_finished", lambda text: text == "synthetic-drain-complete")
    monkeypatch.setattr(ru.deployment, "_ready", lambda *_args: None)
    monkeypatch.setattr(ru.deployment, "_stateless_protocol_ready", lambda *_args: None)
    monkeypatch.setattr(ru.deployment, "_nginx_local_smoke", lambda *_args: None)
    operator = ru.PublishedRU(root, "https://example.org", history=object(), run=run, site=site)
    monkeypatch.setattr(operator, "_inventory", lambda _: {"protected": True})
    return SimpleNamespace(operator=operator, workers=workers, events=events, controls=controls,
                           state_bytes=state_bytes, state_path=state_dir / "current.json", site=site, release=release)


def test_ru_prepare_proves_three_stopped_writers_including_a_hard_exit_owner(ru_contour):
    contour = ru_contour
    result = contour.operator.prepare()
    assert result["status"] == "prepared"
    assert all(not item["State"]["Running"] and item["HostConfig"]["RestartPolicy"]["Name"] == "no"
               for item in contour.workers)
    assert sum("--signal=USR1" in event for event in contour.events) == 2
    assert contour.state_path.read_bytes() == contour.state_bytes


def test_ru_prepare_cannot_cross_the_native_deploy_operation_lock(ru_contour):
    with operation_lock(ru_contour.operator.root):
        with pytest.raises(BlockingIOError):
            ru_contour.operator.prepare()
    assert ru_contour.events == []


def test_ru_incomplete_stop_remains_preparing_and_can_only_finish_its_exact_record(ru_contour):
    contour = ru_contour
    contour.controls["ignore_term"] = "mcp2"
    with pytest.raises(ValueError):
        contour.operator.prepare()
    path, = contour.operator.records.glob("*.json")
    record = json.loads(path.read_text())
    assert record["phase"] == "preparing"
    with pytest.raises(ValueError):
        contour.operator.resume(record["id"])
    contour.controls["ignore_term"] = None
    assert contour.operator.finish_prepare(record["id"])["status"] == "prepared"


@pytest.mark.parametrize("phase", ["sql_started", "sql_unknown"])
def test_ru_resume_rejects_an_unsettled_sql_outcome(ru_contour, phase):
    operator = ru_contour.operator
    identity = operator.prepare()["record"]
    record = operator._load(identity)
    record["phase"] = phase
    operator._save(record)
    before = len(ru_contour.events)
    with pytest.raises(ValueError):
        operator.resume(identity)
    assert not any("start" in event for event in ru_contour.events[before:])


def test_ru_conditional_completion_and_resume_keep_the_published_image_and_state(ru_contour, monkeypatch):
    operator = ru_contour.operator
    identity = operator.prepare()["record"]
    evidence = verdict()
    monkeypatch.setattr(operator, "_read", lambda *_args: evidence)
    result = operator.inspect(identity, {"sale_param_id": 38, "good_id": 34, "clinic_id": 1,
        "attempt_id": evidence["attempt"]["attempt_id"]}, apply=True)
    assert result["status"] == "completed"
    assert operator.resume(identity)["status"] == "resumed"
    assert all(item["State"]["Running"] and item["HostConfig"]["RestartPolicy"]["Name"] == "unless-stopped"
               for item in ru_contour.workers)
    assert ru_contour.state_path.read_bytes() == ru_contour.state_bytes
    assert sum(event[0] == "sql" for event in ru_contour.events) == 1


def test_ru_shutdown_and_resume_preserve_the_guest_ingress_version(ru_contour):
    contour = ru_contour
    state = json.loads(contour.state_bytes) | {"guest_ingress_release": SHA}
    contour.release.state = state
    contour.release.state_bytes = json.dumps(state).encode()
    contour.state_path.write_bytes(contour.release.state_bytes)
    gate = contour.operator.root / "guest-ingress" / SHA
    active = ru.deployment.render_nginx_site(PROD_SITE, "active", guest_gate=gate)
    contour.site.write_text(active)
    identity = contour.operator.prepare()["record"]
    assert contour.site.read_text() == ru.deployment.render_nginx_site(PROD_SITE, "maintenance", guest_gate=gate)
    assert "proxy_pass" not in contour.site.read_text()
    assert all(not worker["State"]["Running"] for worker in contour.workers)
    assert contour.operator.resume(identity)["status"] == "resumed"
    assert contour.site.read_text() == active
    assert contour.state_path.read_bytes() == contour.release.state_bytes


def test_ru_failed_resume_fences_the_same_three_workers_and_allows_a_safe_retry(ru_contour, monkeypatch):
    operator = ru_contour.operator
    identity = operator.prepare()["record"]
    def unavailable(*_args):
        raise TimeoutError("synthetic readiness failure")
    monkeypatch.setattr(ru.deployment, "_ready", unavailable)
    with pytest.raises(TimeoutError):
        operator.resume(identity)
    assert operator._load(identity)["phase"] == "resume_failed"
    assert all(not item["State"]["Running"] for item in ru_contour.workers)
    monkeypatch.setattr(ru.deployment, "_ready", lambda *_args: None)
    assert operator.resume(identity)["status"] == "resumed"


@pytest.mark.parametrize("public_ingress", [False, True])
def test_ru_interrupted_resume_refences_before_starting_any_worker(ru_contour, public_ingress):
    operator = ru_contour.operator
    identity = operator.prepare()["record"]
    record = operator._load(identity)
    record["phase"] = "resuming"
    operator._save(record)
    ru_contour.workers[0]["State"].update(Status="running", Running=True, Pid=12)
    if public_ingress:
        ru_contour.site.write_text(record["active_site"])
    assert operator.resume(identity)["status"] == "resumed"
    assert ru_contour.state_path.read_bytes() == ru_contour.state_bytes


def test_ru_safe_resume_does_not_depend_on_a_new_github_request(ru_contour, monkeypatch):
    operator = ru_contour.operator
    identity = operator.prepare()["record"]
    def unavailable(*_args):
        raise TimeoutError("synthetic deployment history unavailable")
    monkeypatch.setattr(ru, "fresh_history", unavailable)
    assert operator.resume(identity)["status"] == "resumed"


def test_ru_live_drain_marker_on_stderr_is_not_lost(ru_contour):
    ru_contour.controls["stderr_only"] = True
    assert ru_contour.operator.prepare()["status"] == "prepared"


def test_ru_finish_prepare_never_promotes_a_failed_live_drain_to_prepared(ru_contour):
    operator = ru_contour.operator
    ru_contour.controls["exit_code"] = 1
    with pytest.raises(ValueError):
        operator.prepare()
    path, = operator.records.glob("*.json")
    record = json.loads(path.read_text())
    ru_contour.controls["exit_code"] = 0
    with pytest.raises(ValueError):
        operator.finish_prepare(record["id"])
    assert operator._load(record["id"])["phase"] == "preparing"


@pytest.mark.parametrize("kind", ["cwd", "argv"])
def test_an_existing_legacy_host_launcher_is_not_a_stopped_writer(tmp_path, monkeypatch, kind):
    import os

    own = os.getpid()
    other = {"parent": 1, "birth": "123", "cwd": "/", "argv": "python"}
    other[kind] = str(tmp_path / "releases" / SHA)
    monkeypatch.setattr(host_proof, "kernel_processes", lambda: {
        own: {"parent": 0, "birth": "456", "cwd": "/", "argv": "operator"},
        own + 100: other,
    })
    with pytest.raises(ValueError, match="host_launcher"):
        host_proof.no_legacy_launchers(tmp_path)


def test_an_unrelated_host_process_does_not_block_the_local_contour(tmp_path, monkeypatch):
    import os

    own = os.getpid()
    monkeypatch.setattr(host_proof, "kernel_processes", lambda: {
        own: {"parent": 0, "birth": "456", "cwd": "/", "argv": "operator"},
        own + 100: {"parent": 1, "birth": "123", "cwd": "/unrelated", "argv": "unrelated"},
    })
    host_proof.no_legacy_launchers(tmp_path)


@pytest.mark.parametrize("case", ["scope-before-checkout", "preceding-ref-mutation"])
def test_legacy_workflow_rejects_reordered_or_preceded_freshness(case):
    from scripts.sale_setting_ru_history import workflow_contract
    value = yaml.safe_load((SOURCE / ".github/workflows/deploy-prod.yml").read_text())
    steps = value["jobs"]["changes"]["steps"]
    if case == "scope-before-checkout":
        steps.reverse()
    else:
        steps.insert(0, {"run": "git update-ref refs/remotes/origin/main HEAD"})
    with pytest.raises(ValueError):
        workflow_contract(yaml.safe_dump(value))


def test_ru_prepare_refuses_a_second_operation_after_an_interrupted_resume(ru_contour):
    operator = ru_contour.operator
    identity = operator.prepare()["record"]
    operator.resume(identity)
    record = operator._load(identity)
    record["phase"] = "resuming"
    operator._save(record)
    before = len(ru_contour.events)
    with pytest.raises(ValueError):
        operator.prepare()
    assert len(ru_contour.events) == before


@pytest.mark.parametrize("action,phase", [
    ("inspect", "prepared"), ("apply", "prepared"), ("resume", "resuming"),
    ("finish_prepare", "preparing"), ("reconcile_sql", "sql_started"),
])
def test_ru_old_record_cannot_control_another_active_operation(ru_contour, monkeypatch, action, phase):
    operator = ru_contour.operator
    old = operator.prepare()["record"]
    operator.resume(old)
    current = operator.prepare()["record"]
    record = operator._load(current)
    record["phase"] = "sql_started"
    operator._save(record)
    stale = operator._load(old)
    stale.update(phase=phase, sql_client="synthetic", resource_digest="b" * 64)
    operator._save(stale)
    def unsafe(*_args, **_kwargs):
        raise RuntimeError("Stale operation reached protected work")
    monkeypatch.setattr(operator, "_read", unsafe)
    monkeypatch.setattr(operator, "_remove_client", unsafe)
    with pytest.raises(ValueError):
        if action in {"inspect", "apply"}:
            operator.inspect(old, {"attempt_id": "synthetic"}, apply=action == "apply")
        else:
            getattr(operator, action)(old)
    assert operator._load(current)["phase"] == "sql_started"
    assert all(not item["State"]["Running"] for item in ru_contour.workers)


def test_ru_native_deploy_respects_the_unfinished_operator_record(ru_contour, monkeypatch):
    operator = ru_contour.operator
    identity = operator.prepare()["record"]
    operator.resume(identity)
    record = operator._load(identity)
    record["phase"] = "resuming"
    operator._save(record)
    def unsafe(*_args, **_kwargs):
        raise RuntimeError("Native deploy crossed the operator ownership")
    monkeypatch.setattr(ru.deployment, "_deploy_locked", unsafe)
    with pytest.raises(ValueError):
        ru.deployment.deploy(operator.root / "releases" / SHA, operator.root, SHA,
                             site=ru_contour.site, pepper="synthetic")


@pytest.mark.parametrize("case", ["scope-shell", "default-shell", "skipped-scope"])
def test_legacy_workflow_requires_actual_freshness_execution(case):
    from scripts.sale_setting_ru_history import workflow_contract
    value = yaml.safe_load((SOURCE / ".github/workflows/deploy-prod.yml").read_text())
    if case == "scope-shell":
        value["jobs"]["changes"]["steps"][1]["shell"] = "python {0}"
    elif case == "default-shell":
        value["defaults"] = {"run": {"shell": "python {0}"}}
    else:
        value["jobs"]["changes"]["steps"][1]["if"] = "false"
    with pytest.raises(ValueError):
        workflow_contract(yaml.safe_dump(value))


@pytest.mark.parametrize("fresh", [True, False])
def test_validated_workflow_actually_rejects_a_stale_sha(tmp_path, fresh):
    import os
    import subprocess
    from scripts.sale_setting_ru_history import workflow_contract
    source = (SOURCE / ".github/workflows/deploy-prod.yml").read_text()
    workflow_contract(source)
    script = yaml.safe_load(source)["jobs"]["changes"]["steps"][1]["run"].splitlines()
    prefix = "\n".join(script[:script.index("fi") + 1])
    git = tmp_path / "git"
    git.write_text("#!/bin/sh\nif [ \"$2\" = HEAD ]; then printf '%s\\n' \"$CHECKOUT_SHA\"; "
                   "else printf '%s\\n' \"$MAIN_SHA\"; fi\n")
    git.chmod(0o700)
    result = subprocess.run(["bash", "--noprofile", "--norc", "-e", "-c", prefix],
        env=dict(PATH=str(tmp_path) + os.pathsep + os.defpath, HEAD_SHA=SHA, CHECKOUT_SHA=SHA,
                 MAIN_SHA=SHA if fresh else "b" * 40), capture_output=True, text=True)
    assert result.returncode == (0 if fresh else 1)


def test_legacy_freshness_without_later_bootstrap_variable_remains_supported():
    from scripts.sale_setting_ru_history import workflow_contract
    value = yaml.safe_load((SOURCE / ".github/workflows/deploy-prod.yml").read_text())
    del value["jobs"]["changes"]["steps"][1]["env"]["APPROVED_DEPLOY_BOOTSTRAP"]
    assert workflow_contract(yaml.safe_dump(value))
