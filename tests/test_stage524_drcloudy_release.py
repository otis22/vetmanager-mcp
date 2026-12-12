"""Reject mixed EU release values before any remote mutation."""

from types import SimpleNamespace

import pytest

from scripts import drcloudy_release as release


EU = "https://eu.example.org"
EU_IP = "8.8.4.4"
RU_IP = "8.8.8.8"
SHA = "a" * 40


def test_binding_verifies_complete_dns_answer_and_exact_ssh_ip():
    target = release.Target(EU, EU_IP, f"root@{EU_IP}")
    target.verify(EU, resolve=lambda _host: {EU_IP})
    with pytest.raises(ValueError):
        target.verify(EU, resolve=lambda _host: {EU_IP, "2001:4860:4860::8888"})
    with pytest.raises(ValueError):
        target.verify("https://ru.example.org", resolve=lambda _host: {EU_IP})
    with pytest.raises(ValueError):
        release.Target(EU, EU_IP, f"root@{RU_IP}").verify(EU, resolve=lambda _host: {EU_IP})


def test_stage_probe_requires_expected_origin_before_upload(monkeypatch):
    target = release.Target(EU, EU_IP, f"root@{EU_IP}")
    monkeypatch.setattr(release, "address_set", lambda _host: {EU_IP})
    sent = []
    def remote(_argv, **kwargs):
        sent.append(kwargs)
        return SimpleNamespace(stdout="https://ru.example.org\n")
    monkeypatch.setattr(release, "run", remote)
    with pytest.raises(ValueError):
        release.check_remote_origin(target, ssh=["ssh", f"root@{EU_IP}"])
    assert len(sent) == 1
    assert sent[0].get("input") is None


def test_ci_success_without_required_jobs_is_not_evidence():
    run = dict(repository={"id": 13}, head_repository={"id": 13}, workflow_id=24,
               event="push", path=".github/workflows/test.yml", head_branch="main",
               head_sha=SHA, status="completed", conclusion="success", run_attempt=1)
    jobs = [{"name": name, "conclusion": "success"} for name in sorted(release.REQUIRED_JOBS)]
    assert release.usable_test_run(run, jobs, sha=SHA, repo_id=13, workflow_id=24)
    assert not release.usable_test_run(run, jobs[1:], sha=SHA, repo_id=13, workflow_id=24)
    assert not release.usable_test_run(run, jobs, sha="b"*40, repo_id=13, workflow_id=24)


def test_stop_marker_persists_and_fences_old_publish_callback(tmp_path):
    from scripts.drcloudy_state import ReleaseState, StateStore

    store = StateStore(tmp_path)
    with store.locked():
        store.write(ReleaseState(generation=4, phase="local_ready", current={"sha": SHA}))
        store.start_publish(4)
        assert store.ingress.exists()
        stopped = store.start_stop()
        assert stopped.phase == "stopping" and stopped.generation == 5
    with StateStore(tmp_path).locked():
        assert store.stopped.exists() and not store.ingress.exists()
        with pytest.raises(RuntimeError, match="generation"):
            store.start_publish(4)
        with pytest.raises(RuntimeError, match="accepted"):
            store.start_publish(5)


def test_publishing_requires_a_successful_local_release(tmp_path):
    from scripts.drcloudy_state import ReleaseState, StateStore

    store = StateStore(tmp_path)
    with store.locked():
        store.write(ReleaseState(generation=4, phase="migrating", candidate={"sha": SHA}))
        with pytest.raises(RuntimeError, match="accepted"):
            store.start_publish(4)
    assert not store.ingress.exists()


@pytest.mark.parametrize("operation", [False, True])
def test_uncertain_schema_blocks_both_resume_and_rollback(tmp_path, operation):
    from scripts.drcloudy_cutover import restart_approved
    from scripts.drcloudy_state import ReleaseState, StateStore

    state = ReleaseState(generation=7, phase="blocked", candidate={"sha": "b" * 40},
                         current={"sha": SHA}, previous={"sha": SHA})
    with pytest.raises(RuntimeError, match="No compatible"):
        restart_approved(StateStore(tmp_path), state, rollback=operation, origin=EU)


def test_migration_failure_keeps_ingress_closed_and_never_starts_previous_worker(tmp_path, monkeypatch):
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import ReleaseState, StateStore

    store = StateStore(tmp_path)
    timeline = []
    class BrokenRelease:
        sha = "b" * 40
        image = "sha256:" + "c" * 64

        def verify_model(self):
            timeline.append("verify")

        def initialize_dependencies(self):
            timeline.append("dependencies")

        def revision(self):
            return ["prior_head"]

        def backup(self):
            timeline.append("backup")

        def declared_revisions(self):
            return ["new_head"]

        def prepare_migration(self):
            timeline.append("prepare")
            return "e" * 64

        def run_migration(self, container):
            assert container == "e" * 64
            timeline.append("migration")
            raise TimeoutError("synthetic transfer interruption")

        def start_worker(self):
            pytest.fail("worker must not start after an interrupted migration")

    monkeypatch.setattr(cutover, "stop_worker", lambda: timeline.append("stop"))
    monkeypatch.setattr(cutover, "verify_current_worker", lambda *_args: None)
    monkeypatch.setattr(cutover, "fence_migrations", lambda: timeline.append("fence"))
    old = {"sha": SHA, "image": "sha256:" + "d" * 64, "revisions": ["prior_head"]}
    with store.locked():
        store.ingress.touch()
        state = store.write(ReleaseState(generation=2, phase="public", current=old))
        with pytest.raises(TimeoutError):
            cutover.deploy(store, state, BrokenRelease())
        blocked = store.read()
        assert blocked.phase == "blocked" and blocked.generation == 3
        assert blocked.current == old and blocked.candidate["sha"] == BrokenRelease.sha
    assert timeline == ["verify", "stop", "dependencies", "backup", "prepare", "migration", "stop", "fence"]
    assert not store.ingress.exists()


def test_eu_dispatch_has_own_environment_and_concurrency_group():
    from pathlib import Path
    import yaml

    workflows = Path(__file__).resolve().parents[1] / ".github/workflows"
    data = yaml.load((workflows / "deploy-drcloudy.yml").read_text(), Loader=yaml.BaseLoader)
    assert set(data["on"]) == {"workflow_dispatch"}
    assert data["concurrency"]["group"] == "deploy-drcloudy"
    job = data["jobs"]["deploy-eu"]
    assert job["environment"] == "drcloudy"
    assert job["if"] == "github.ref == 'refs/heads/main'"
    assert "PROD_SSH_" not in (workflows / "deploy-drcloudy.yml").read_text()


def test_proxy_trust_rejects_another_address_in_docker_network():
    from scripts.drcloudy_start import proxy_gateway

    routes = "Iface Destination Gateway Flags RefCnt Use Metric Mask\n"
    routes += "eth0 00000000 010014AC 0003 0 0 0 00000000\n"
    assert proxy_gateway("172.20.0.1", routes) == "172.20.0.1"
    with pytest.raises(ValueError, match="container default gateway"):
        proxy_gateway("172.20.0.2", routes)


def test_control_directory_allows_nginx_to_stat_markers_under_restrictive_umask(tmp_path):
    import os
    from scripts.drcloudy_state import StateStore

    original = os.umask(0o077)
    try:
        store = StateStore(tmp_path)
        with store.locked():
            assert store.control.stat().st_mode & 0o777 == 0o755
            store.start_stop()
            assert store.stopped.is_dir()
            assert store.stop_requests()[0].stat().st_mode & 0o777 == 0o600
    finally:
        os.umask(original)


def test_cutover_compose_uses_pinned_local_socket_and_explicit_environment(tmp_path, monkeypatch):
    from scripts import drcloudy_cutover as cutover

    staged = tmp_path / "releases" / SHA
    staged.mkdir(parents=True)
    (staged / ".drcloudy-image-id").write_text("sha256:" + "d" * 64)
    env_file = tmp_path / ".env.drcloudy"
    env_file.write_text("SITE_BASE_URL=https://eu.example.org\n")
    env_file.chmod(0o600)
    calls = []

    def execute(words, *, env=cutover.LOCAL_ENV, timeout=180):
        if "compose" in words:
            from pathlib import Path
            assert Path(words[5]).read_text() == "SITE_BASE_URL=https://eu.example.org\n"
        calls.append((words, env))
        return SHA if "inspect" in words else "{}"

    monkeypatch.setattr(cutover, "execute", execute)
    monkeypatch.setenv("DOCKER_CONTEXT", "wrong-target")
    monkeypatch.setenv("DOCKER_HOST", "tcp://wrong-target:2375")
    monkeypatch.setenv("COMPOSE_PROFILES", "production")
    local = cutover.LocalRelease(tmp_path, SHA, EU)
    env_file.write_text("SITE_BASE_URL=https://wrong.example.org\n")
    local.compose("config", "--services")
    argv, env = calls[-1]
    assert argv[:3] == ["docker", "--host", "unix:///var/run/docker.sock"]
    assert argv[3:5] == ["compose", "--env-file"]
    assert argv[5] != str(tmp_path / ".env.drcloudy")
    assert argv[6:12] == ["--project-name", "drcloudy", "--profile", "drcloudy",
                          "-f", str(staged / "docker-compose.yml")]
    assert not ({"DOCKER_CONTEXT", "DOCKER_HOST", "COMPOSE_PROFILES"} & env.keys())


def test_stop_intent_fences_publication_while_release_lock_is_busy(tmp_path):
    from scripts.drcloudy_state import ReleaseState, StateStore

    store = StateStore(tmp_path)
    competing = StateStore(tmp_path)
    with store.locked():
        store.write(ReleaseState(generation=2, phase="local_ready", current={"sha": SHA}))
        with pytest.raises(BlockingIOError):
            with competing.locked():
                pytest.fail("release lock must remain exclusive")
        competing.request_stop()
        assert store.stopped.is_dir()
        with pytest.raises(RuntimeError, match="accepted"):
            store.start_publish(2)
        assert not store.ingress.exists()


def test_resume_cannot_clear_a_concurrent_stop_intent(tmp_path):
    from scripts.drcloudy_state import StateStore

    store = StateStore(tmp_path)
    with store.locked():
        store.request_stop()
        captured = store.stop_requests()
        StateStore(tmp_path).request_stop()
        with pytest.raises(RuntimeError, match="new stop"):
            store.clear_stop(captured)
        assert store.stopped.is_dir() and len(store.stop_requests()) == 1


def test_reconcile_closes_ingress_and_worker_if_release_record_is_lost(tmp_path, monkeypatch):
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import StateStore

    store = StateStore(tmp_path)
    stopped = []
    monkeypatch.setattr(cutover, "stop_worker", lambda: stopped.append(True))
    monkeypatch.setattr(cutover, "migration_workers", lambda *_args: [])
    with store.locked():
        store.ingress.touch()
        with pytest.raises(RuntimeError, match="without an approved release"):
            cutover.reconcile(store)
        assert store.stopped.is_dir() and not store.ingress.exists()
        assert stopped


def test_stopping_before_migration_preserves_current_and_previous_releases(tmp_path, monkeypatch):
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import ReleaseState, StateStore

    monkeypatch.setattr(cutover, "stop_worker", lambda: None)
    monkeypatch.setattr(cutover, "migration_workers", lambda *_args: [])
    store = StateStore(tmp_path)
    with store.locked():
        current = {"sha": "a" * 40, "image": "sha256:" + "a" * 64, "revisions": ["rev"]}
        prior = {"sha": "b" * 40, "image": "sha256:" + "b" * 64, "revisions": ["rev"]}
        interrupted = ReleaseState(generation=3, phase="preparing", current=current,
                                    previous=prior, candidate={"sha": "c" * 40})
        cutover.recover_pre_migration(store, interrupted)
        safe = store.read()
        assert safe.phase == "stopped" and safe.candidate is None
        assert safe.current == current and safe.previous == prior


def test_pull_request_artifact_requires_successful_exact_attempt_jobs(monkeypatch):
    tree, tested, main_sha = "b" * 40, "c" * 40, "f" * 40
    main_commit = {"tree": {"sha": tree}}
    record = dict(id=45, run_attempt=1, repository={"id": 13}, head_repository={"id": 13},
                  workflow_id=24, event="pull_request", path=".github/workflows/test.yml",
                  head_sha=SHA, status="completed", conclusion="success")
    artifact = dict(name=f"validated-tree-{tree}", expired=False, archive_download_url="unused",
                    workflow_run={"id": 45, "repository_id": 13})
    class FakeAPI:
        jobs = {name: "success" for name in release.REQUIRED_JOBS | {"validated-tree"}}

        def artifact_commit(self, _url):
            return tested

        def get(self, route):
            direct = {
                "": {"id": 13},
                "/actions/workflows/test.yml": {"id": 24},
                "/git/ref/heads/main": {"object": {"sha": main_sha}},
                f"/git/commits/{main_sha}": main_commit,
                f"/git/commits/{tested}": {"tree": {"sha": tree}, "parents": [{"sha": SHA}, {"sha": "d" * 40}]},
                "/actions/runs/45": record,
                f"/contents/.github/workflows/test.yml?ref={SHA}": {"sha": "reviewed"},
                "/actions/runs/45/attempts/1/jobs?per_page=100": {
                    "jobs": [dict(name=name, conclusion=conclusion) for name, conclusion in self.jobs.items()]
                },
            }
            if route.startswith("/actions/workflows/test.yml/runs?"):
                return {"workflow_runs": []}
            if route.startswith("/actions/artifacts?"):
                return {"artifacts": [artifact]}
            return direct[route]

    api = FakeAPI()
    assert release.proven_ci_tree(api, SHA, tree, "reviewed")
    assert release.proven_ci_tree(api, main_sha, tree, "reviewed")
    main_commit["tree"]["sha"] = "9" * 40
    assert not release.proven_ci_tree(api, main_sha, tree, "reviewed")
    main_commit["tree"]["sha"] = tree
    assert not release.proven_ci_tree(api, "e" * 40, tree, "reviewed")
    assert not release.proven_ci_tree(api, SHA, tree, "changed")
    api.jobs["fast (7)"] = "skipped"
    assert not release.proven_ci_tree(api, SHA, tree, "reviewed")
    api.jobs["fast (7)"] = "success"
    record["run_attempt"] = 2
    assert not release.proven_ci_tree(api, SHA, tree, "reviewed")


@pytest.mark.parametrize("phase", ["local_ready", "blocked", "public"])
def test_reconcile_closes_stale_ingress_for_other_generation(tmp_path, monkeypatch, phase):
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import ReleaseState, StateStore

    monkeypatch.setattr(cutover, "stop_worker", lambda: None)
    monkeypatch.setattr(cutover, "migration_workers", lambda *_args: [])
    store = StateStore(tmp_path)
    with store.locked():
        store.write(ReleaseState(generation=7, phase=phase, current={"sha": SHA}))
        store.ingress.write_text("6\n")
        cutover.reconcile(store)
        assert not store.ingress.exists()
        assert store.read().phase == ("local_ready" if phase == "public" else phase)


def test_reconcile_clears_pre_migration_candidate_with_concurrent_stop(tmp_path, monkeypatch):
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import ReleaseState, StateStore

    monkeypatch.setattr(cutover, "stop_worker", lambda: None)
    monkeypatch.setattr(cutover, "migration_workers", lambda *_args: [])
    store = StateStore(tmp_path)
    with store.locked():
        store.write(ReleaseState(generation=4, phase="preparing",
                                 current={"sha": SHA}, candidate={"sha": "b" * 40}))
        StateStore(tmp_path).request_stop()
        pending = store.start_stop()
        assert pending.phase == "preparing"
        cutover.reconcile(store)
        assert store.read().phase == "stopped" and store.read().candidate is None
        assert store.stopped.is_dir()


def test_fences_migration_even_when_stopping_worker_fails(tmp_path, monkeypatch):
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import ReleaseState, StateStore

    def broken_worker():
        raise RuntimeError("worker unavailable")

    fenced = []
    monkeypatch.setattr(cutover, "stop_worker", broken_worker)
    monkeypatch.setattr(cutover, "fence_migrations", lambda: fenced.append(True))
    store = StateStore(tmp_path)
    with store.locked():
        store.write(ReleaseState(generation=4, phase="migrating",
                                 candidate={"migration": "a" * 64}))
        with pytest.raises(RuntimeError, match="worker unavailable"):
            cutover.reconcile(store)
        assert fenced == [True]
        assert not store.ingress.exists()


@pytest.mark.parametrize("database,concurrent_stop", [("", False), ("old_table", False), ("", True)])
def test_resume_before_first_release_needs_empty_database_and_no_new_stop(tmp_path, monkeypatch,
                                                                         database, concurrent_stop):
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import ReleaseState, StateStore

    store = StateStore(tmp_path)
    monkeypatch.setattr(cutover, "verify_current_worker", lambda *_args: None)
    monkeypatch.setattr(cutover, "migration_workers", lambda *_args: [])
    monkeypatch.setattr(cutover, "running_workers", lambda: [])

    class EmptyCandidate:
        def verify_model(self):
            pass

        def initialize_dependencies(self):
            if concurrent_stop:
                StateStore(tmp_path).request_stop()

        def revision(self):
            return []

        def empty_database(self):
            return not database

    with store.locked():
        store.request_stop()
        state = store.write(ReleaseState(generation=4, phase="stopped"))
        if database or concurrent_stop:
            with pytest.raises(RuntimeError):
                cutover.resume_empty_pilot(store, state, EmptyCandidate())
            assert store.read().phase == "stopped" and store.stopped.is_dir()
        else:
            cutover.resume_empty_pilot(store, state, EmptyCandidate())
            assert store.read().phase == "new" and store.read().generation == 5
            assert not store.stopped.exists()


def test_one_exact_git_tree_archive_ignores_export_attributes_and_verifies_staged_files(tmp_path, monkeypatch):
    from contextlib import nullcontext
    import hashlib
    from io import BytesIO
    import tarfile
    from scripts import drcloudy_source

    attrs, code = b"code.txt export-ignore\n", b"exact bytes\n"
    attr_oid, code_oid = b"a" * 40, b"b" * 40
    entries = b"100644 blob " + attr_oid + b"\t.gitattributes\0"
    entries += b"100644 blob " + code_oid + b"\tcode.txt\0"

    def git_tree(argv, **kwargs):
        assert argv == ["git", "ls-tree", "-r", "-z", SHA]
        return SimpleNamespace(stdout=entries)

    def git_blobs(argv, **kwargs):
        assert argv == ["git", "cat-file", "--batch"]
        results = b"".join(oid + b" blob " + str(len(content)).encode() + b"\n" + content + b"\n"
                           for oid, content in ((attr_oid, attrs), (code_oid, code)))
        return nullcontext(SimpleNamespace(stdin=BytesIO(), stdout=BytesIO(results),
                                           wait=lambda timeout: 0))

    monkeypatch.setattr(drcloudy_source.subprocess, "run", git_tree)
    monkeypatch.setattr(drcloudy_source.subprocess, "Popen", git_blobs)
    release_dir = tmp_path / "release"
    release_dir.mkdir()
    archive = release_dir / drcloudy_source.SOURCE_RECORD
    drcloudy_source.archive_git_tree(tmp_path, SHA, archive)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    with tarfile.open(archive, "r") as contents:
        contents.extractall(release_dir, filter="data")
    assert (release_dir / "code.txt").read_bytes() == code
    (release_dir / drcloudy_source.IMAGE_RECORD).touch()
    drcloudy_source.verify_source(release_dir, archive, digest)
    (release_dir / "code.txt").write_text("invalid bytes\n")
    with pytest.raises(RuntimeError, match="contents changed"):
        drcloudy_source.verify_source(release_dir, archive, digest)


def test_reconcile_fences_live_migration_after_loss_of_state(tmp_path, monkeypatch):
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import StateStore

    store = StateStore(tmp_path)
    active = "a" * 64
    fenced = []
    monkeypatch.setattr(cutover, "migration_workers", lambda *_args: [active])
    monkeypatch.setattr(cutover, "running_workers", lambda: [])
    monkeypatch.setattr(cutover, "stop_worker", lambda: None)
    monkeypatch.setattr(cutover, "execute", lambda argv, **_kwargs: fenced.append(argv[-1]))
    with store.locked():
        with pytest.raises(RuntimeError, match="without an approved release"):
            cutover.reconcile(store)
        assert fenced == [active]
        assert store.stopped.is_dir()
        assert store.read().candidate == {"untracked_migrations": [active]}
        assert store.read().phase == "blocked"


def test_busy_stop_reports_persisted_request_instead_of_successful_worker_stop(tmp_path, monkeypatch, capsys):
    import sys
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import StateStore

    store = StateStore(tmp_path)
    monkeypatch.setattr(cutover, "RELEASE_ROOT", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["drcloudy_cutover", "stop"])
    with store.locked():
        cutover.main()
        assert store.stopped.is_dir()
        assert "worker stop queued" in capsys.readouterr().out


def test_public_oauth_and_bearer_are_checked_on_the_same_tls_target(monkeypatch):
    import json
    from scripts import drcloudy_cutover as cutover
    from scripts import deploy_mcp_probe

    paths = []
    metadata = f"{EU}/.well-known/oauth-protected-resource/mcp"
    issuer = {key: f"{EU}/oauth/{name}" for key, name in
              (("authorization_endpoint", "authorize"), ("token_endpoint", "token"),
               ("registration_endpoint", "register"))}
    issuer["issuer"] = EU
    resource = {"resource": f"{EU}/mcp", "authorization_servers": [EU]}
    answers = {f"{EU}/readyz": json.dumps({"probe": "readiness"}),
               f"{EU}/.well-known/oauth-authorization-server": json.dumps(issuer),
               metadata: json.dumps(resource),
               f"{EU}/mcp": f'WWW-Authenticate: Bearer resource_metadata="{metadata}"\\r\\n401'}

    def invoke(argv):
        assert argv[argv.index("--resolve") + 1] == f"eu.example.org:443:{EU_IP}"
        assert argv[argv.index("--proto") + 1] == "=https"
        paths.append(argv[-1])
        return answers[argv[-1]].replace("\\r\\n", "\r\n")

    monkeypatch.setattr(cutover, "execute", invoke)
    cutover.verify_public_endpoint(EU, "eu.example.org", EU_IP)
    assert set(paths) == set(answers)
    assert cutover.require_oauth_metadata is deploy_mcp_probe.require_oauth_metadata
    answers[f"{EU}/mcp"] = answers[f"{EU}/mcp"].replace("eu.example.org", "wrong.example.org")
    with pytest.raises(RuntimeError, match="public bearer challenge"):
        cutover.verify_public_endpoint(EU, "eu.example.org", EU_IP)


@pytest.mark.parametrize("auth", [
    'Basic resource_metadata="https://eu.example.org/.well-known/oauth-protected-resource/mcp"',
    'Bearer resource_metadata="https://eu.example.org/.well-known/oauth-protected-resource/mcp/other"',
    'Bearer resource_metadata="https://eu.example.org/.well-known/oauth-protected-resource/mcp", '
    'resource_metadata="https://wrong.example.org/.well-known/oauth-protected-resource/mcp"',
])
def test_public_challenge_requires_exact_unique_bearer_metadata(monkeypatch, auth):
    import json
    from scripts import drcloudy_cutover as cutover

    issuer = {key: f"{EU}/oauth/{name}" for key, name in
              (("authorization_endpoint", "authorize"), ("token_endpoint", "token"),
               ("registration_endpoint", "register"))}
    issuer["issuer"] = EU
    values = {"/readyz": json.dumps({"probe": "readiness"}),
              "/.well-known/oauth-authorization-server": json.dumps(issuer),
              "/.well-known/oauth-protected-resource/mcp": json.dumps(
                  {"resource": f"{EU}/mcp", "authorization_servers": [EU]}),
              "/mcp": f"WWW-Authenticate: {auth}\\r\\n401"}

    def execute(argv):
        return values[argv[-1].removeprefix(EU)].replace("\\r\\n", "\r\n")

    monkeypatch.setattr(cutover, "execute", execute)
    with pytest.raises(RuntimeError, match="public bearer challenge"):
        cutover.verify_public_endpoint(EU, "eu.example.org", EU_IP)


def test_corrupt_release_state_also_fences_active_migration(tmp_path, monkeypatch):
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import StateStore

    store = StateStore(tmp_path)
    active = "a" * 64
    fenced = []
    monkeypatch.setattr(cutover, "migration_workers", lambda *_args: [active])
    monkeypatch.setattr(cutover, "stop_worker", lambda: None)
    monkeypatch.setattr(cutover, "execute", lambda argv, **_kwargs: fenced.append(argv[-1]))
    with store.locked():
        store.path.write_text("invalid json")
        store.ingress.write_text("4\n")
        with pytest.raises(RuntimeError, match="release state is invalid"):
            cutover.reconcile(store)
        assert fenced == [active]
        assert store.stopped.is_dir() and not store.ingress.exists()
        assert store.path.read_text() == "invalid json"


def test_postgres_dns_attached_endpoint_must_be_unique(monkeypatch):
    import json
    from scripts import drcloudy_cutover as cutover

    expected, competing = "a" * 64, "b" * 64
    net = "drcloudy_default"
    hosts = [{"Id": expected, "Name": "/drcloudy-postgres",
              "NetworkSettings": {"Networks": {net: {"DNSNames": ["drcloudy-postgres", "postgres"]}}}},
             {"Id": competing, "Name": "/drcloudy-other",
              "NetworkSettings": {"Networks": {net: {"Aliases": ["POSTGRES"]}}}}]
    monkeypatch.setattr(cutover, "execute", lambda argv: json.dumps(hosts))
    with pytest.raises(RuntimeError, match="DrCloudy PostgreSQL DNS"):
        cutover.verify_postgres_dns({"Name": net, "Containers": {expected: {}, competing: {}}}, expected)
    hosts[1]["NetworkSettings"]["Networks"][net]["Aliases"] = ["other"]
    cutover.verify_postgres_dns({"Name": net, "Containers": {expected: {}, competing: {}}}, expected)


@pytest.mark.parametrize("recorded", [None, "b" * 64])
def test_reconcile_fences_owned_migrator_when_state_identity_is_missing_or_stale(tmp_path, monkeypatch, recorded):
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import ReleaseState, StateStore

    owned = "a" * 64
    unrelated = "c" * 64
    inspected = []
    removed = []
    monkeypatch.setattr(cutover, "stop_worker", lambda: None)

    def docker(arguments, **_kwargs):
        if "ps" in arguments:
            inspected.append(arguments)
            assert "label=com.docker.compose.service=migrate" in arguments
            if "label=com.docker.compose.project=drcloudy" not in arguments:
                return f"{owned}\n{unrelated}"
            return "" if recorded and f"id={recorded}" in arguments else owned
        removed.extend(arguments[arguments.index("-f") + 1:])

    monkeypatch.setattr(cutover, "execute", docker)
    store = StateStore(tmp_path)
    with store.locked():
        store.write(ReleaseState(generation=4, phase="migrating",
                                 candidate={"migration": recorded} if recorded else {}))
        store.ingress.write_text("4\n")
        cutover.reconcile(store)
        assert not store.ingress.exists()
        assert store.read().phase == "blocked"
        assert inspected
        assert removed == [owned]
        assert "--all" in inspected[0]


@pytest.mark.parametrize("running", [False, True])
def test_preparing_recovery_fences_migration_created_before_recording_id(tmp_path, monkeypatch, running):
    from scripts import drcloudy_cutover as cutover
    from scripts.drcloudy_state import ReleaseState, StateStore

    owned = "a" * 64
    unrelated = "b" * 64
    containers = {owned, unrelated}

    def docker(arguments, **_kwargs):
        if "ps" in arguments:
            assert "label=com.docker.compose.service=migrate" in arguments
            labelled = "label=com.docker.compose.project=drcloudy" in arguments
            if not running and "--all" not in arguments:
                return ""
            selected = containers & {owned} if labelled else containers
            return "\n".join(sorted(selected))
        containers.remove(arguments[-1])
        return ""

    monkeypatch.setattr(cutover, "execute", docker)
    monkeypatch.setattr(cutover, "running_workers", lambda: [])
    store = StateStore(tmp_path)
    with store.locked():
        store.write(ReleaseState(generation=4, phase="preparing", candidate={"sha": SHA}))
        store.ingress.write_text("4\n")
        if running:
            with pytest.raises(RuntimeError, match="already running"):
                cutover.reconcile(store)
            assert store.read().phase == "blocked"
            assert store.stopped.is_dir()
        else:
            cutover.reconcile(store)
            assert store.read().phase == "new"
            assert store.read().candidate is None
            cutover.reconcile(store)
        assert not store.ingress.exists()
        assert containers == {unrelated}
