"""Regression controls for the read-only schedule release profile."""

import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from scripts import real_group_gate


ROOT = Path(__file__).resolve().parents[1]
PROFILE = "schedule-get"
CASE354 = "tests/test_stage354_live_empty_preview.py::test_live_zero_preview_guidance"


def test_report_ai_post_is_in_the_report_ai_group():
    manifest = json.loads(real_group_gate.MANIFEST.read_text())
    assert CASE354 in manifest["groups"]["report-ai"]
    assert CASE354 not in manifest["groups"]["read"]


@pytest.mark.parametrize("extra", [None, "vetmanager_client.py", "auth/request.py", "future.py"])
def test_profile_requires_the_exact_schedule_delta(monkeypatch, extra):
    manifest = json.loads(real_group_gate.MANIFEST.read_text())
    profile = manifest["release_profiles"][PROFILE]
    tree, base, published = "1" * 40, "2" * 40, "3" * 40
    inventory = profile["inventory"]
    key = inventory["key"]
    records = {path: ["100644", "100644", *hashes, "M"] for path, hashes in profile["blobs"].items()}
    records[inventory["path"]] = ["100644", "100644", "4" * 40, "5" * 40, "M"]
    if extra:
        records[extra] = ["100644", "100644", "4" * 40, "5" * 40, "M"]

    def git(_repo, *args):
        if args[0] == "merge-base":
            return SimpleNamespace(returncode=0)
        if args[0] == "log":
            return SimpleNamespace(returncode=0, stdout=published)
        assert args[0] == "diff"
        delta = records if args[-3:-1] == (base, tree) else {}
        raw = "".join(f":{' '.join(values)}\0{path}\0" for path, values in delta.items())
        return SimpleNamespace(returncode=0, stdout=raw)

    def blob(_repo, ref, path):
        if path == "scripts/real_group_manifest.json":
            return json.dumps(manifest).encode()
        assert path == inventory["path"]
        return json.dumps({key: inventory["after" if ref == tree else "before"],
                           "tests/test_stage557_release_profile.py": {"count": 1}}).encode()

    monkeypatch.setattr(real_group_gate, "run_git", git)
    monkeypatch.setattr(real_group_gate, "git_blob", blob)
    actual = real_group_gate.select_release_profile(ROOT, base, tree)
    assert actual == (None if extra else profile)


@pytest.mark.parametrize("asynchronous", [False, True])
def test_transport_rejects_post_before_sending(monkeypatch, asynchronous):
    import asyncio

    from scripts.schedule_release_probe import _transport_check

    def unexpected(*_args):
        pytest.fail("the blocked POST reached the original transport")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", unexpected)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", unexpected)
    receipt = {"requests": [], "refused": 0}
    sync_guard, async_guard = _transport_check({}, {}, receipt)
    request = httpx.Request("POST", "https://example.test/rest/api/admission")
    with sync_guard, async_guard, pytest.raises(ValueError, match="outbound"):
        if asynchronous:
            asyncio.run(httpx.AsyncHTTPTransport().handle_async_request(request))
        else:
            httpx.HTTPTransport().handle_request(request)
    assert receipt == {"requests": [], "refused": 1}


def test_read_profile_lease_retains_the_normal_539_exclusion(tmp_path, monkeypatch):
    from scripts import isolated_run_state

    monkeypatch.setattr(isolated_run_state, "REAL_LEASE_ROOT", tmp_path)
    journal = tmp_path / "active.json"
    history = tmp_path / "reconciled.json"
    journal.write_bytes(b'{"phase":"live"}')
    history.write_bytes(b'[]')
    with isolated_run_state.real_lease(recovery=True):
        with pytest.raises(RuntimeError, match="Another real run"):
            with isolated_run_state.real_lease():
                pytest.fail("the profile did not hold the ordinary lock")
    assert journal.read_bytes() == b'{"phase":"live"}'
    assert history.read_bytes() == b'[]'
    with pytest.raises(RuntimeError, match="requires reconciliation"):
        with isolated_run_state.real_lease():
            pytest.fail("the profile released the ordinary 539 block")


@pytest.mark.parametrize("damage", ["operations", "junit", "later-attempt", "head", "fingerprint", None])
def test_release_accepts_only_the_latest_observed_profile(tmp_path, damage):
    from scripts.train_handoff import _verify_schedule_profile
    from scripts.train_handoff_core import ArtifactStore, EvidenceError, sha256

    store = ArtifactStore(tmp_path)
    profile = json.loads(real_group_gate.MANIFEST.read_text())["release_profiles"][PROFILE]
    root = tmp_path / "real"
    attempt = "schedule-get-012345abcdef"
    directory = root / attempt
    directory.mkdir(parents=True)
    head, tree, base = "1" * 40, "2" * 40, "3" * 40
    hashes = {}

    def put(path, value):
        raw = value if isinstance(value, bytes) else json.dumps(value).encode()
        (tmp_path / path).write_bytes(raw)
        hashes[path] = sha256(raw)
        return path

    inputs = {"profile": PROFILE, "base": base, "head": head, "tree": tree, "purpose": "release",
              "profile_hash": real_group_gate.manifest_hash(profile), "sources": "4" * 64,
              "environment": "5" * 64, "configuration": "6" * 64}
    entry = json.dumps({"attempt": attempt}).encode() + b"\n"
    journal = put("real/profile-attempts.jsonl", entry)
    xml = put(f"real/{attempt}/profile.xml", b'<testsuite><testcase classname="scripts.schedule_release_case" name="test_get_daily_schedule"/></testsuite>')
    operations = {"requests": [["discovery", 200], *[["schedule", *p, 200] for p in profile["schedule"]["pages"]]], "refused": 0}
    wire = put(f"real/{attempt}/operations.json", operations)
    result = put(f"real/{attempt}/result.json", {"inputs": inputs, "attempt": attempt,
                 "journal_sha256": hashes[journal], "test": 0, "cleanup": 0})
    log = put("execution.json.log", b"pytest: passed\n")
    argv = ["/venv/bin/python", *real_group_gate.PROFILE_PYTHON, "scripts/run_opt_in_real_test_suite.py", "--release-profile", PROFILE,
            "--base", base, "--tree", tree, "--head", head, "--profile-config", "/private/fixture.json", "--profile-wheels", "/private/wheels",
            "--evidence-dir", str(root), "--attempt", attempt]
    checkout = {"cwd": str(ROOT), "tree": tree, "head": "7" * 40 if damage == "head" else head}
    outputs = {path: hashes[path] for path in (xml, wire, result)}
    observed = {"role": "run.real-profile", "schema_version": 1, "argv": argv,
                "invocation_sha256": sha256(json.dumps(argv).encode()), "exit": 0,
                "started": "2026-12-23T12:01:00+00:00", "finished": "2026-12-23T12:02:00+00:00",
                "log_sha256": hashes[log], "outputs": outputs, "checkout": checkout, "ending_checkout": checkout,
                "effective": {"command": argv}, "ending_effective": {"command": argv},
                "starting_inputs": inputs, "ending_inputs": {**inputs, "sources": "8" * 64} if damage == "fingerprint" else inputs}
    execution = put("execution.json", observed)
    if damage == "junit":
        put(xml, (tmp_path / xml).read_bytes() + b"\n")
    if damage == "operations":
        put(wire, {**operations, "refused": 1})
    if damage == "later-attempt":
        put(journal, entry + json.dumps({"inputs": inputs, "attempt": "schedule-get-abcdef012345"}).encode() + b"\n")
    run = put("run.json", {"profile": PROFILE, "execution": execution, "inputs": inputs})
    checkpoint = {"real_roots": {"release": "real"}, "started": "2026-12-23T12:00:00+00:00",
                  "sealed": "2026-12-23T12:03:00+00:00"}
    subject = {"base": base, "head": head, "tree": tree}
    args = ROOT, store, hashes, checkpoint, {"release": {"real": run}}, subject, "release", profile
    if damage:
        with pytest.raises(EvidenceError):
            _verify_schedule_profile(*args)
    else:
        assert _verify_schedule_profile(*args) == 1


@pytest.mark.parametrize("bad_body", [
    {"success": False, "data": {"totalCount": 3, "admission": []}},
    {"success": True, "data": {"admission": []}},
    pytest.param(
        {"success": True, "data": {"totalCount": 3, "admission": [{"admission_date": "2026-12-23 09:00:00", "id": 1.5}]}},
        id="fractional-id",
    ),
    pytest.param(
        {"success": True, "data": {"totalCount": 3, "admission": [{"admission_date": "2026-12-23 09:00:00", "id": True}]}},
        id="boolean-id",
    ),
    pytest.param(
        {"success": True, "data": {"totalCount": 3.0, "admission": [{"admission_date": "2026-12-23 09:00:00", "id": 1}]}},
        id="float-count",
    ),
])
def test_schedule_rejects_bad_upstream_envelope(bad_body):
    from scripts.schedule_release_probe import check_schedule_envelope

    expected = [["2026-12-23 09:00:00", 1], ["2026-12-23 09:00:00", 2], ["2026-12-23 10:00:00", 3]]
    with pytest.raises(ValueError, match="upstream schedule envelope"):
        check_schedule_envelope(bad_body, [1, 0], expected)


def test_fixture_uses_the_verified_ru_host(tmp_path):
    from scripts.run_opt_in_real_test_suite import _profile_configuration

    config = {"domain": "devtr6", "key": "synthetic", "host": "devtr6.vetmanager2.ru",
              "clinic_id": 1, "day": "2026-12-23",
              "rows": [["2026-12-23 09:00:00", 2], ["2026-12-23 09:00:00", 3], ["2026-12-23 10:00:00", 1]]}
    path = tmp_path / "fixture.json"
    path.touch(mode=0o600)
    path.write_text(json.dumps(config))
    assert _profile_configuration(path)[0] == config


def test_preflight_failure_supersedes_the_previous_attempt(tmp_path, monkeypatch):
    from scripts import isolated_run_state, run_opt_in_real_test_suite

    lease = tmp_path / "lease"
    evidence = tmp_path / "evidence"
    evidence.mkdir(mode=0o700)
    monkeypatch.setattr(isolated_run_state, "REAL_LEASE_ROOT", lease)
    journal = evidence / "profile-attempts.jsonl"
    journal.write_text('{"attempt":"schedule-get-012345abcdef"}\n')

    def refuse(_args):
        raise ValueError("configuration error before any request")

    monkeypatch.setattr(run_opt_in_real_test_suite, "profile_inputs", refuse)
    args = SimpleNamespace(profile_inputs=False, evidence_dir=evidence, attempt="schedule-get-012345abcdee")
    with pytest.raises(ValueError, match="configuration error"):
        run_opt_in_real_test_suite.run_release_profile(args)
    assert json.loads(journal.read_text().splitlines()[-1]) == {"attempt": args.attempt}


def test_transport_does_not_retry_a_failed_send(monkeypatch):
    from scripts.schedule_release_probe import _transport_check

    sends = []

    def interrupted(_transport, request):
        sends.append(request)
        raise httpx.ReadTimeout("response interrupted")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", interrupted)
    profile = json.loads(real_group_gate.MANIFEST.read_text())["release_profiles"][PROFILE]
    receipt = {"requests": [], "refused": 0}
    sync, _ = _transport_check(profile, {"domain": "devtr6"}, receipt)
    transport = httpx.HTTPTransport()
    request = httpx.Request("GET", "https://billing-api.vetmanager.ru/host/devtr6")
    with sync:
        with pytest.raises(httpx.ReadTimeout):
            transport.handle_request(request)
        with pytest.raises(ValueError, match="outbound"):
            transport.handle_request(request)
    assert sends == [request]
    assert receipt == {"requests": [["discovery", None]], "refused": 1}


@pytest.mark.asyncio
async def test_profile_cleanup_propagates_client_failure(monkeypatch):
    from scripts import schedule_release_case

    async def fail():
        raise RuntimeError("cleanup failure")

    monkeypatch.setattr(schedule_release_case, "reset_billing_resolver", fail)
    with pytest.raises(RuntimeError, match="profile clients"):
        await schedule_release_case._close_profile_clients()


def test_observed_preflight_failure_supersedes_the_previous_attempt(tmp_path, monkeypatch):
    import subprocess

    from scripts import capture_train_handoff, isolated_run_state

    root = tmp_path / "real"
    root.mkdir(mode=0o700)
    monkeypatch.setattr(isolated_run_state, "REAL_LEASE_ROOT", tmp_path / "lease")
    journal = root / "profile-attempts.jsonl"
    journal.write_text('{"attempt":"schedule-get-012345abcdef"}\n')
    attempt = "schedule-get-012345abcdee"
    tree, head, base = "1" * 40, "2" * 40, "3" * 40
    argv = ["/venv/bin/python", *real_group_gate.PROFILE_PYTHON, "scripts/run_opt_in_real_test_suite.py",
            "--release-profile", PROFILE, "--base", base, "--tree", tree, "--head", head,
            "--profile-config", "/private/fixture.json", "--profile-wheels", "/private/wheels", "--evidence-dir", str(root), "--attempt", attempt]
    identity = {"head": head, "tree": tree, "cwd": str(ROOT)}
    monkeypatch.setattr(capture_train_handoff, "_checkout", lambda *_: identity)

    def refuse(command, **_kwargs):
        assert command == [*argv, "--profile-inputs"]
        raise subprocess.CalledProcessError(2, command)

    monkeypatch.setattr(capture_train_handoff.subprocess, "check_output", refuse)
    outputs = [f"real/{attempt}/{name}" for name in ("profile.xml", "operations.json", "result.json")]
    with pytest.raises(subprocess.CalledProcessError):
        capture_train_handoff.observe(tmp_path, ROOT, argv, outputs, "execution.json", tree=tree, role="run.real-profile")
    assert json.loads(journal.read_text().splitlines()[-1]) == {"attempt": attempt}

    checkout_attempt = "schedule-get-012345abcded"
    argv[-1] = checkout_attempt
    outputs = [f"real/{checkout_attempt}/{name}" for name in ("profile.xml", "operations.json", "result.json")]

    def refuse_checkout(*_args):
        raise capture_train_handoff.EvidenceError("working tree differs from the verified index")

    monkeypatch.setattr(capture_train_handoff, "_checkout", refuse_checkout)
    with pytest.raises(capture_train_handoff.EvidenceError, match="working tree differs"):
        capture_train_handoff.observe(tmp_path, ROOT, argv, outputs, "checkout.json", tree=tree, role="run.real-profile")
    assert json.loads(journal.read_text().splitlines()[-1]) == {"attempt": checkout_attempt}


@pytest.mark.parametrize("damage", ["module-and-record", "sourceless-bytecode"])
def test_profile_rejects_unpinned_dependency_bytes(tmp_path, monkeypatch, damage):
    import base64
    import hashlib
    from zipfile import ZipFile

    from scripts import run_opt_in_real_test_suite

    prefix = tmp_path / "env"
    site = prefix / "lib" / "python3.12" / "site-packages"
    dist = site / "sample-1.0.dist-info"
    dist.mkdir(parents=True)
    (prefix / "pyvenv.cfg").write_text("include-system-site-packages = false\n")
    requirements = tmp_path / "requirements"
    requirements.mkdir()
    (requirements / "test-installed.txt").write_text("sample==1.0\n")
    metadata = b"Name: sample\nVersion: 1.0\n"

    def record(module):
        hashes = [base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
                  for data in (module, metadata)]
        return (f"sample.py,sha256={hashes[0]},{len(module)}\n"
                f"sample-1.0.dist-info/METADATA,sha256={hashes[1]},{len(metadata)}\n"
                "sample-1.0.dist-info/RECORD,,\n")

    wheels = tmp_path / "wheels"
    wheels.mkdir()
    file = wheels / "sample-1.0-py3-none-any.whl"
    original = b"value = 'original'\n"
    with ZipFile(file, "w") as archive:
        archive.writestr("sample.py", original)
        archive.writestr("sample-1.0.dist-info/METADATA", metadata)
        archive.writestr("sample-1.0.dist-info/RECORD", record(original))
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    (requirements / "test.txt").write_text(f"sample==1.0 --hash=sha256:{digest}\n")
    (site / "sample.py").write_bytes(original)
    (dist / "METADATA").write_bytes(metadata)
    (dist / "RECORD").write_text(record(original))
    monkeypatch.setattr(run_opt_in_real_test_suite, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(run_opt_in_real_test_suite, "profile_site_packages", lambda: site)
    assert run_opt_in_real_test_suite._environment_fingerprint(wheels)
    if damage == "sourceless-bytecode":
        (site / "untracked.pyc").write_bytes(b"synthetic bytecode input")
    else:
        altered = b"value = 'different'\n"
        (site / "sample.py").write_bytes(altered)
        (dist / "RECORD").write_text(record(altered))
    with pytest.raises(ValueError, match="pinned wheel|bytecode"):
        run_opt_in_real_test_suite._environment_fingerprint(wheels)


@pytest.mark.parametrize("arguments", [
    ["--release-profile", PROFILE], ["--release-profile=" + PROFILE],
    ["--release-prof=" + PROFILE], ["--profile-child", "attempt"],
])
def test_profile_startup_checks_checkout_before_importing_it(tmp_path, arguments):
    import shutil
    import subprocess
    import sys

    scripts = tmp_path / "scripts"
    scripts.mkdir()
    module = scripts / "run_opt_in_real_test_suite.py"
    shutil.copyfile(ROOT / "scripts/run_opt_in_real_test_suite.py", module)
    (scripts / "__init__.py").write_text("raise RuntimeError('checkout imported before validation')\n")
    (scripts / "foreign.pyc").write_bytes(b"synthetic bytecode input")
    result = subprocess.run(
        [sys.executable, *real_group_gate.PROFILE_PYTHON, str(module), *arguments],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2, result.stderr
    assert "unverified executable bytecode" in result.stderr
    assert "checkout imported before validation" not in result.stderr
