"""Exercise the normal test-run entry points with local synthetic controls."""

import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import pytest
from playwright.sync_api import TimeoutError as BrowserTimeout

from scripts import capture_visual_matrix, run_default_test_suite, run_isolated_test_suite


def test_manifest_preflight_cannot_execute_a_real_group(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["runner", "--validate-manifest", "--group", "read",
                                     "--evidence-dir", str(tmp_path)])
    live_config = Mock(side_effect=AssertionError("live configuration was queried"))
    monkeypatch.setattr(run_isolated_test_suite, "resolved_group_environment", live_config)
    with pytest.raises(SystemExit) as exc:
        run_isolated_test_suite.main()
    assert exc.value.code == 2
    live_config.assert_not_called()


def test_unknown_real_group_keeps_cli_usage_error(monkeypatch, tmp_path):
    from scripts import isolated_run_state

    monkeypatch.setattr(isolated_run_state, "REAL_LEASE_ROOT", tmp_path / "lock")
    monkeypatch.setattr(run_isolated_test_suite, "resolved_group_environment",
                        lambda _paths: {"TEST_USER_LOGIN": "synthetic", "TEST_USER_PASSWORD": "synthetic"})
    monkeypatch.setattr(sys, "argv", ["runner", "--group", "missing"])
    with pytest.raises(SystemExit) as exc:
        run_isolated_test_suite.main()
    assert exc.value.code == 2


def test_visual_open_waits_for_expected_marker_on_empty_page():
    page = Mock()
    page.goto.return_value.status = 200
    page.locator.return_value.wait_for.side_effect = BrowserTimeout("missing expected marker")
    assert page.goto("http://synthetic.invalid/").status == 200
    with pytest.raises(BrowserTimeout, match="missing expected marker"):
        capture_visual_matrix.open_visual_scene(page, "needs_connection")
    page.locator.assert_called_once_with('[data-activation-state="needs_connection"]')
    page.locator.return_value.wait_for.assert_called_once_with(state="visible")


@pytest.mark.browser
def test_visual_browser_distinguishes_empty_200_from_ready_page(page):
    url = "http://synthetic.invalid/"
    page.route(url, lambda route: route.fulfill(status=200, body="<html><body></body></html>"))
    page.set_default_timeout(200)
    assert page.goto(url).status == 200
    with pytest.raises(BrowserTimeout):
        capture_visual_matrix.open_visual_scene(page, "needs_connection")
    page.set_content('<main data-activation-state="needs_connection">Synthetic ready</main>')
    capture_visual_matrix.open_visual_scene(page, "needs_connection")


@pytest.fixture
def default_files(monkeypatch, tmp_path):
    junit = tmp_path / "default.xml"
    coverage = tmp_path / "coverage.xml"
    gate = tmp_path / ".stage465-default-gate.json"
    gate.write_text(json.dumps({"complete": True}))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run_default_test_suite, "PROJECT_ROOT", tmp_path)
    monkeypatch.setenv("DEFAULT_JUNIT_XML", str(junit))
    monkeypatch.setattr(run_default_test_suite, "check_inventory", lambda _: [])
    monkeypatch.setattr(run_default_test_suite, "source_fingerprint", lambda: "synthetic-inputs")
    validator = Mock()
    monkeypatch.setattr(run_default_test_suite, "check_gate", validator)
    return junit, coverage, gate, validator


@pytest.mark.parametrize("coverage_state", ["missing", "previous", "partial"])
def test_default_does_not_publish_pass_without_current_coverage(monkeypatch, default_files, coverage_state):
    junit, coverage, gate, validator = default_files
    if coverage_state == "previous":
        coverage.write_text('<coverage lines-valid="1"><line number="1" hits="1"/></coverage>')

    def run(command, **_kwargs):
        if "pytest" in command:
            junit.write_text('<testsuite tests="1"><testcase name="synthetic"/></testsuite>')
            if coverage_state == "partial":
                coverage.write_text("<coverage")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(run_default_test_suite.subprocess, "run", run)
    assert run_default_test_suite.main() == 1
    validator.assert_not_called()
    assert gate.read_text() == ""


def test_default_accepts_fresh_junit_and_coverage(monkeypatch, default_files):
    junit, coverage, gate, validator = default_files

    def run(command, **_kwargs):
        if "pytest" in command:
            junit.write_text("<testsuite/>")
            coverage.write_text('<coverage lines-valid="1"><line number="1" hits="1"/></coverage>')
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(run_default_test_suite.subprocess, "run", run)
    assert run_default_test_suite.main() == 0
    validator.assert_called_once_with("default", junit, gate, "synthetic-inputs")


def test_default_child_keeps_ownership_after_parent_unwinds(monkeypatch, default_files):
    junit, coverage, gate, validator = default_files
    child = None

    def interrupt(command, **kwargs):
        nonlocal child
        if "pytest" in command:
            assert child is None, "a second pytest producer was started"
            child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"],
                                     pass_fds=kwargs.get("pass_fds", ()))
            raise KeyboardInterrupt
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(run_default_test_suite.subprocess, "run", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run_default_test_suite.main()
    try:
        assert run_default_test_suite.main() == 1
        assert junit.read_bytes() == b"" and not coverage.exists()
        assert gate.read_text() == ""
        validator.assert_not_called()
    finally:
        assert child is not None
        child.terminate()
        child.wait(timeout=5)


def test_default_child_owns_shared_junit_across_checkouts(monkeypatch, default_files, tmp_path):
    junit, _coverage, _gate, validator = default_files
    other = tmp_path / "other-checkout"
    other.mkdir()
    other_gate = other / ".stage465-default-gate.json"
    other_gate.write_text('{"complete": true}')
    child = None

    def interrupt(command, **kwargs):
        nonlocal child
        if "pytest" in command:
            assert child is None, "Two pytest producers started with the same JUnit path"
            child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"],
                                     pass_fds=kwargs.get("pass_fds", ()))
            raise KeyboardInterrupt
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(run_default_test_suite.subprocess, "run", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run_default_test_suite.main()
    try:
        monkeypatch.setattr(run_default_test_suite, "PROJECT_ROOT", other)
        assert run_default_test_suite.main() == 1
        assert other_gate.read_bytes() == b""
        assert not junit.exists() or junit.read_bytes() == b""
        validator.assert_not_called()
    finally:
        assert child is not None
        child.terminate()
        child.wait(timeout=5)


def test_failed_preflight_cannot_reach_auth_or_real_child(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["runner", "--suite", "real", "--evidence-dir", str(tmp_path / "run")])
    from scripts import isolated_run_state

    monkeypatch.setattr(isolated_run_state, "REAL_LEASE_ROOT", tmp_path / "lock")
    monkeypatch.setattr(run_isolated_test_suite, "resolve_test_image_id",
                        Mock(side_effect=RuntimeError("synthetic missing image")))
    monkeypatch.setattr(run_isolated_test_suite, "runtime_files", lambda: [])
    monkeypatch.setattr(isolated_run_state, "verify_empty_project", lambda _: None)

    def check_output(command, **_kwargs):
        if command[:2] == ["git", "rev-parse"]:
            return "synthetic-head\n"
        assert command[-3:] == ["ps", "-a", "-q"]
        return ""

    def cleanup_only(command, **_kwargs):
        assert command[-3:] == ["down", "-v", "--remove-orphans"]
        return Mock(wait=Mock(return_value=0))

    monkeypatch.setattr(run_isolated_test_suite.subprocess, "check_output", check_output)
    popen = Mock(side_effect=cleanup_only)
    monkeypatch.setattr(run_isolated_test_suite.subprocess, "Popen", popen)
    with pytest.raises(RuntimeError, match="synthetic missing image"):
        run_isolated_test_suite.main()
    assert popen.call_count == 1
    steps = json.loads((tmp_path / "run" / "summary.json").read_text())["steps"]
    assert steps == {"cleanup": 0}


def test_real_lease_location_is_independent_of_home(tmp_path):
    values = [
        subprocess.check_output(
            [sys.executable, "-c", "from scripts.isolated_run_state import REAL_LEASE_ROOT; print(REAL_LEASE_ROOT)"],
            env=dict(os.environ, HOME=str(tmp_path / home)), text=True,
        ).strip()
        for home in ("first", "second")
    ]
    assert Path(values[0]).is_absolute()
    assert values[0] == values[1]


@pytest.mark.parametrize(("offline_step", "real_exit", "valid_junit"), [
    pytest.param("default", 0, True, id="default-red"),
    pytest.param("postgres", 0, True, id="postgres-red"),
    pytest.param(None, 1, True, id="real-process-red"),
    pytest.param(None, 0, False, id="real-junit-red"),
])
def test_all_closes_only_verified_real_lease_after_cleanup(monkeypatch, tmp_path, offline_step, real_exit, valid_junit):
    from scripts import isolated_run_state as state

    root = tmp_path / "reports"
    monkeypatch.setattr(sys, "argv", ["runner", "--suite", "all", "--evidence-dir", str(root)])
    monkeypatch.setattr(state, "REAL_LEASE_ROOT", tmp_path / "lock")
    monkeypatch.setattr(run_isolated_test_suite, "runtime_files", lambda: [])
    monkeypatch.setattr(run_isolated_test_suite, "resolve_test_image_id", lambda *_args: "synthetic-image")

    def popen(command, **_kwargs):
        default_step = "scripts/run_default_test_suite.py" in command
        postgres_step = any("scripts/check_stage424_postgres_results.py" in part for part in command)
        failed = (default_step and offline_step == "default") or (postgres_step and offline_step == "postgres")
        return Mock(wait=Mock(return_value=int(failed)))

    def check_output(command, **_kwargs):
        if command[:2] == ["git", "rev-parse"]:
            return "synthetic-head\n"
        assert command[0] == "docker" and ("ps" in command or command[-2] == "--filter")
        return b"" if command[-2] == "--filter" else ""

    def real(command, *_args, **_kwargs):
        assert "scripts/run_opt_in_real_test_suite.py" in command
        (root / "real-group-1.xml").write_text(
            '<testsuite tests="2">'
            '<testcase classname="tests.test_stage276_live_export_download" '
            'name="test_real_export_is_downloaded_cleaned_and_served_by_us"/>'
            '<testcase classname="tests.test_stage389_live" name="test_stage389_two_live_pages"/>'
            '</testsuite>'
        )
        (root / "real-group-2.xml").write_text(
            '<testsuite tests="1"><testcase classname="tests.test_e2e_real" '
            'name="test_real_web_account_can_issue_bearer_and_call_tool"/></testsuite>'
        )
        (root / "real-group-1.outcome.json").write_text(json.dumps({"collected": 2}))
        (root / "real-group-2.outcome.json").write_text(json.dumps({"collected": 1 if valid_junit else 2}))
        return real_exit

    monkeypatch.setattr(run_isolated_test_suite.subprocess, "Popen", popen)
    monkeypatch.setattr(run_isolated_test_suite.subprocess, "check_output", check_output)
    supervisor = Mock(side_effect=real)
    monkeypatch.setattr(run_isolated_test_suite, "supervise", supervisor)

    assert run_isolated_test_suite.main() == 1
    supervisor.assert_called_once()
    results = json.loads((root / "summary.json").read_text())["results"]
    assert results["default"] == int(offline_step == "default")
    assert results["postgres"] == int(offline_step == "postgres")
    assert results["real"] == real_exit
    assert results["real-junit-result"] == int(not valid_junit)
    assert results["cleanup"] == 0
    assert (state.REAL_LEASE_ROOT / "active.json").exists() == bool(real_exit or not valid_junit)


@pytest.fixture
def local_group(monkeypatch, tmp_path):
    from scripts import isolated_run_state as state

    root = tmp_path / "reports"
    monkeypatch.setattr(sys, "argv", ["runner", "--group", "read", "--evidence-dir", str(root)])
    monkeypatch.setattr(state, "REAL_LEASE_ROOT", tmp_path / "lock")
    monkeypatch.setattr(run_isolated_test_suite, "resolved_group_environment",
                        lambda _paths: {"TEST_USER_LOGIN": "synthetic", "TEST_USER_PASSWORD": "synthetic"})
    monkeypatch.setattr(run_isolated_test_suite, "runtime_files", lambda: [])
    monkeypatch.setattr(run_isolated_test_suite, "test_files", lambda *_args: [])
    return root, state


def test_group_setup_failure_has_no_unowned_index_entry(monkeypatch, local_group):
    root, state = local_group
    fail = Mock(side_effect=RuntimeError("synthetic setup interruption"))
    monkeypatch.setattr(run_isolated_test_suite, "create_private_auth_file", fail)
    with pytest.raises(RuntimeError, match="setup interruption"):
        run_isolated_test_suite.main()
    journal = root / "attempts.jsonl"
    assert not journal.exists() or (state.REAL_LEASE_ROOT / "active.json").is_file()
    fail.assert_called_once()


def test_group_cannot_publish_cleanup_before_docker_verification(monkeypatch, local_group):
    root, state = local_group
    manifest = json.loads(run_isolated_test_suite.MANIFEST.read_text())
    nodes = [node for group in manifest["groups"].values() for node in group]

    def popen(command, *, stdout, **_kwargs):
        if "--collect-only" in command:
            stdout.write("\n".join(nodes) + "\n")
        return Mock(wait=Mock(return_value=0))

    def check_output(command, **_kwargs):
        if command[:2] == ["git", "rev-parse"]:
            return "synthetic-head\n"
        assert command[-3:] == ["ps", "-a", "-q"] or command[-3:] == ["-m", "pip", "freeze"]
        return ""

    monkeypatch.setattr(run_isolated_test_suite, "resolve_test_image_id", lambda *_args: "synthetic-image")
    monkeypatch.setattr(run_isolated_test_suite, "supervise", Mock(return_value=0))
    monkeypatch.setattr(run_isolated_test_suite, "validate_shard", Mock())
    monkeypatch.setattr(run_isolated_test_suite.subprocess, "Popen", popen)
    monkeypatch.setattr(run_isolated_test_suite.subprocess, "check_output", check_output)
    monkeypatch.setattr(state, "verify_empty_project",
                        Mock(side_effect=RuntimeError("synthetic residual Docker resources")))
    with pytest.raises(RuntimeError, match="residual Docker resources"):
        run_isolated_test_suite.main()
    shard_path, = root.glob("read-*/shard.json")
    shard = json.loads(shard_path.read_text())
    assert shard["results"]["test"] == 0
    assert shard["results"]["cleanup"] != 0
    assert (state.REAL_LEASE_ROOT / "active.json").is_file()


@pytest.mark.parametrize("phase, previous_group, next_group", [
    ("preparation", "read", "read"),
    ("live", "write-restore", "read"),
])
def test_reconciled_run_can_proceed_in_original_evidence(monkeypatch, tmp_path, phase, previous_group, next_group):
    from scripts import isolated_run_state as state

    root = tmp_path / "reports"
    root.mkdir(mode=0o700)
    attempt = root / (previous_group + "-111111111111")
    attempt.mkdir(mode=0o700)
    (root / "attempts.jsonl").write_text(json.dumps({"group": previous_group, "directory": attempt.name}) + "\n")
    (attempt / "summary.json").write_text(json.dumps({
        "steps": {"real-group": None} if phase == "live" else {"collect": None}, "results": {},
    }))
    monkeypatch.setattr(state, "REAL_LEASE_ROOT", tmp_path / "lock")
    monkeypatch.setattr(state, "_process_alive", lambda _pid: False)
    monkeypatch.setattr(state, "verify_empty_project", lambda _project: None)
    project = "vm-test-123456789abc"
    with state.real_lease() as lease:
        lease.claim(project, "runtime", previous_group, attempt)
        if phase == "live":
            lease.mark_live()
    with state.real_lease(recovery=True) as lease:
        lease.reconcile({
            "project": project, "pid": os.getpid(),
            "outcome": "external-state-verified" if phase == "live" else "preparation-only",
            "evidence": "Closed synthetic confirmation",
        })

    monkeypatch.setattr(sys, "argv", ["runner", "--group", next_group, "--evidence-dir", str(root)])
    monkeypatch.setattr(run_isolated_test_suite, "resolved_group_environment",
                        lambda _paths: {"TEST_USER_LOGIN": "synthetic", "TEST_USER_PASSWORD": "synthetic"})
    monkeypatch.setattr(run_isolated_test_suite, "runtime_files", lambda: [])
    monkeypatch.setattr(run_isolated_test_suite, "test_files", lambda *_args: [])
    monkeypatch.setattr(run_isolated_test_suite, "digest_files", lambda _paths: "runtime")
    reach_preparation = Mock(side_effect=LookupError("next preparation reached"))
    monkeypatch.setattr(run_isolated_test_suite, "create_private_auth_file", reach_preparation)
    with pytest.raises(LookupError, match="next preparation reached"):
        run_isolated_test_suite.main()
    reach_preparation.assert_called_once()


def test_real_lease_stays_held_by_surviving_child(monkeypatch, tmp_path):
    from scripts import isolated_run_state as state

    monkeypatch.setattr(state, "REAL_LEASE_ROOT", tmp_path / "lease")
    with state.real_lease() as lease:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"],
                                 pass_fds=lease.pass_fds)
    try:
        with pytest.raises(RuntimeError, match="active"):
            with state.real_lease(recovery=True):
                pytest.fail("reconciliation entered while producer was alive")
    finally:
        child.terminate()
        child.wait(timeout=5)
    with state.real_lease():
        pass


def test_reconciled_external_failure_cannot_repeat_from_another_directory(monkeypatch, tmp_path):
    from scripts import isolated_run_state as state

    root = tmp_path / "lease"
    calls = tmp_path / "writes"
    fingerprint = "current-runtime"
    project = "vm-test-123456789abc"
    monkeypatch.setattr(state, "REAL_LEASE_ROOT", root)
    fake_post = 'import sys\nwith open(sys.argv[1], "a") as f: f.write("POST\\n")\nsys.exit(9)'
    with state.real_lease() as lease:
        lease.check_scope(fingerprint, "report-ai")
        lease.claim(project, fingerprint, "report-ai", tmp_path / "first")
        lease.mark_live()
        run = subprocess.run([sys.executable, "-c", fake_post, str(calls)], pass_fds=lease.pass_fds, check=False)
        assert run.returncode == 9
        with pytest.raises(RuntimeError, match="active"):
            with state.real_lease():
                pytest.fail("another producer acquired the live resource")
    with pytest.raises(RuntimeError, match="reconciliation"):
        with state.real_lease():
            pytest.fail("unresolved failure could be replayed")
    with state.real_lease(recovery=True) as lease:
        owner = lease.pending()
        proof = {"project": project, "pid": owner["pid"], "outcome": "external-state-verified",
                 "evidence": "synthetic confirmed one existing job"}
        with pytest.raises(RuntimeError, match="still alive"):
            lease.reconcile(proof)
        monkeypatch.setattr(state, "_process_alive", lambda _: False)
        monkeypatch.setattr(state, "verify_empty_project", lambda _: None)
        lease.reconcile(proof)
    with state.real_lease() as lease:
        with pytest.raises(RuntimeError, match="already reconciled"):
            lease.check_scope(fingerprint, "report-ai")
            subprocess.run([sys.executable, "-c", fake_post, str(calls)], check=False)
        with pytest.raises(RuntimeError, match="already reconciled"):
            lease.check_scope(fingerprint, "*")
        lease.check_scope(fingerprint, "read")
        lease.claim("vm-test-abcdef123456", fingerprint, "read", tmp_path / "second")
        lease.complete()
    assert calls.read_text().splitlines() == ["POST"]


@pytest.mark.parametrize("live", [False, True])
def test_crash_reconciliation_needs_owner_and_relevant_facts(monkeypatch, tmp_path, live):
    from scripts import isolated_run_state as state

    root = tmp_path / "lease"
    project = "vm-test-123456789def"
    monkeypatch.setattr(state, "REAL_LEASE_ROOT", root)
    with state.real_lease() as lease:
        lease.claim(project, "runtime", "read", tmp_path / "attempt")
        if live:
            lease.mark_live()
    proof = {"project": project, "pid": os.getpid(), "outcome": "preparation-only",
             "evidence": "synthetic interrupted attempt"}
    monkeypatch.setattr(state, "_process_alive", lambda _: False)
    verified = Mock()
    monkeypatch.setattr(state, "verify_empty_project", verified)
    with state.real_lease(recovery=True) as lease:
        with pytest.raises(RuntimeError, match="owner"):
            lease.reconcile({**proof, "project": "vm-test-000000000000"})
        if live:
            with pytest.raises(RuntimeError, match="external state"):
                lease.reconcile(proof)
            proof["outcome"] = "external-state-verified"
        lease.reconcile(proof)
    verified.assert_called_once_with(project)


def test_real_lease_cannot_be_cleared_after_cleanup_failure(monkeypatch, tmp_path):
    from scripts import isolated_run_state as state

    monkeypatch.setattr(state, "REAL_LEASE_ROOT", tmp_path / "lease")
    failed_cleanup = Mock(side_effect=RuntimeError("synthetic project still owns resources"))
    monkeypatch.setattr(state, "verify_empty_project", failed_cleanup)
    with state.real_lease() as lease:
        lease.claim("vm-test-123456789abc", "runtime", "read", tmp_path / "attempt")
        lease.mark_live()
        with pytest.raises(RuntimeError, match="still owns resources"):
            lease.complete()
    with pytest.raises(RuntimeError, match="reconciliation"):
        with state.real_lease():
            pytest.fail("another run started after failed cleanup")


@pytest.mark.parametrize("steps, cleanup, accepted", [
    ({"build": 1}, 0, True),
    ({"auth": None}, 0, False),
    ({"real-group": 0}, 0, False),
    ({"build": 1}, 1, False),
])
def test_group_retry_is_limited_to_completed_preparation(tmp_path, steps, cleanup, accepted):
    attempt = tmp_path / "prior"
    attempt.mkdir()
    (attempt / "summary.json").write_text(json.dumps({"steps": steps, "results": {"cleanup": cleanup}}))
    if accepted:
        run_isolated_test_suite._check_group_retry(tmp_path, {"read": "prior"}, "read")
    else:
        with pytest.raises(ValueError, match="cannot be repeated"):
            run_isolated_test_suite._check_group_retry(tmp_path, {"read": "prior"}, "read")
