"""Synthetic release-evidence tests with no network or production access."""

from copy import deepcopy
from io import StringIO
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import emergency_release_evidence as gate

SHA, BASE, HEAD, OTHER = (letter * 40 for letter in "abcd")
REPO = {"id": 100}

def user(identity):
    return {"id": identity, "login": f"user-{identity}", "type": "User"}

def workflow_run(workflow, identity, **changes):
    return {
        "id": identity, "workflow_id": identity // 10, "path": workflow,
        "repository": REPO, "head_repository": REPO, "head_branch": "main",
        "event": "push", "head_sha": SHA, "run_attempt": 1, "check_suite_id": 91,
        "status": "in_progress", "conclusion": None, **changes,
    }

def job(run, name, identity, status="completed", conclusion="success", **changes):
    return {
        "id": identity, "run_id": run["id"], "run_attempt": 1, "head_sha": run["head_sha"],
        "head_branch": "main", "name": name, "status": status, "conclusion": conclusion, **changes,
    }

class GitHub:
    def __init__(self):
        self.data = {}

    def get(self, path):
        return deepcopy(self.data[path])

class EvidenceTests(TestCase):
    def setUp(self):
        self.api = GitHub()
        self.api.data = {
            "/pulls/7/reviews?per_page=100": [
                {"id": 20, "state": "APPROVED", "commit_id": HEAD, "user": user(2),
                 "submitted_at": "2026-12-27T00:01:00Z", "author_association": "COLLABORATOR"}
            ],
            "/collaborators/user-2/permission": {"user": user(2), "permission": "write"},
            "/git/ref/heads/main": {"ref": "refs/heads/main", "object": {"type": "commit", "sha": SHA}},
        }
        self.merged = "2026-12-27T00:02:00Z"

    def test_exact_main_and_recheck(self):
        gate.require_current_main(self.api, SHA)
        self.api.data["/git/ref/heads/main"]["object"]["sha"] = OTHER
        with self.assertRaises(gate.Blocked):
            gate.require_current_main(self.api, SHA)

    def test_disabled_or_invalid_ref_is_rejected_before_io(self):
        env = {"EMERGENCY_RELEASE_EVIDENCE_RU": "true", "GITHUB_REPOSITORY": gate.REPOSITORY,
               "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": SHA, "GITHUB_EVENT_NAME": "workflow_dispatch",
               "REQUESTED_SHA": SHA}
        self.assertEqual(gate.requested_sha(env), SHA)
        for key, value in [("EMERGENCY_RELEASE_EVIDENCE_RU", ""), ("REQUESTED_SHA", SHA[:12]),
                           ("REQUESTED_SHA", "main"), ("GITHUB_REF", "refs/heads/dev"),
                           ("GITHUB_REPOSITORY", "fork/vetmanager-mcp"), ("GITHUB_SHA", OTHER)]:
            with self.subTest(key=key, value=value), self.assertRaises(gate.Blocked):
                gate.requested_sha(dict(env, **{key: value}))

    def test_exact_independent_review(self):
        self.assertEqual(gate.reviews(self.api, 7, HEAD, self.merged, {1}), (20,))

    def test_stale_nonindependent_or_revoked_reviews(self):
        path = "/pulls/7/reviews?per_page=100"
        original, = deepcopy(self.api.data[path])
        cases = [
            ([], {1}),
            ([dict(original, commit_id=OTHER)], {1}),
            ([dict(original, state="DISMISSED")], {1}),
            ([original], {1, 2}),
            ([dict(original, submitted_at="2026-12-27T00:03:00Z")], {1}),
            ([original, dict(original, id=21, state="CHANGES_REQUESTED", submitted_at="2026-12-27T00:01:01Z")], {1}),
            ([original, dict(original, id=21, commit_id=OTHER, submitted_at="2026-12-27T00:01:01Z")], {1}),
        ]
        for reviews, authors in cases:
            with self.subTest(reviews=reviews, authors=authors), self.assertRaises(gate.Blocked):
                self.api.data[path] = reviews
                gate.reviews(self.api, 7, HEAD, self.merged, authors)

    def fast_metadata(self):
        path = gate.TESTS_PATH
        run = workflow_run(path, 110)
        self.api.data[f"/actions/workflows/{path.rsplit('/', 1)[-1]}"] = {"id": 11, "path": path, "state": "active"}
        self.api.data[f"/actions/workflows/11/runs?branch=main&event=push&head_sha={SHA}&per_page=100"] = {
            "total_count": 1, "workflow_runs": [run]}
        self.api.data["/actions/runs/110"] = run
        jobs = [job(run, name, 200 + index, workflow_name="Tests")
                for index, name in enumerate(sorted(gate.FAST_PREREQUISITES))]
        jobs += [job(run, "fast-aggregate", 2010, workflow_name="Tests",
                     steps=[{"name": "Validate exact fast aggregate", "status": "completed", "conclusion": "success"}]),
                 job(run, "default", 2011, "in_progress", None, workflow_name="Tests"),
                 job(run, "postgres-activation-telemetry", 2012, "queued", None, workflow_name="Tests"),
                 job(run, "publication-fixtures", 2013, conclusion="skipped", workflow_name="Tests")]
        self.api.data["/actions/runs/110/attempts/1/jobs?per_page=100"] = {"total_count": len(jobs), "jobs": jobs}
        self.api.data["/check-runs/2010"] = {
            "id": 2010, "name": "fast-aggregate", "status": "completed", "conclusion": "success",
            "head_sha": SHA, "check_suite": {"id": 91}, "app": {"slug": "github-actions"},
        }
        return run, jobs

    def test_fast_aggregate_can_pass_before_full_workflow(self):
        self.fast_metadata()
        self.assertEqual(gate.fast_tests(self.api, REPO["id"], SHA), (110, 2010))

    def test_wrong_workflow_event_ref_attempt_or_sha(self):
        for changes in [{"workflow_id": 12}, {"event": "pull_request"}, {"head_branch": "dev"},
                        {"head_repository": {"id": 999}}, {"head_sha": OTHER}, {"run_attempt": 2}]:
            with self.subTest(changes=changes), self.assertRaises(gate.Blocked):
                run, _ = self.fast_metadata()
                run.update(changes)
                gate.fast_tests(self.api, REPO["id"], SHA)

    def test_unsuccessful_or_ambiguous_jobs(self):
        for index, changes in [(-4, {"status": "in_progress", "conclusion": None}),
                               (-4, {"conclusion": "skipped"}), (-4, {"run_attempt": 2}),
                               (-4, {"steps": []}), (-3, {"status": "completed", "conclusion": "failure"}),
                               (-2, {"status": "completed", "conclusion": "skipped"}),
                               (-1, {"name": "fast-aggregate"})]:
            with self.subTest(changes=changes), self.assertRaises(gate.Blocked):
                _, jobs = self.fast_metadata()
                jobs[index].update(changes)
                gate.fast_tests(self.api, REPO["id"], SHA)

    def test_foreign_check_suite(self):
        self.fast_metadata()
        self.api.data["/check-runs/2010"]["check_suite"]["id"] = 92
        with self.assertRaises(gate.Blocked):
            gate.fast_tests(self.api, REPO["id"], SHA)

    def test_raw_diff_rejects_forbidden_mode_path_or_missing_runtime_fix(self):
        old, new = SHA.encode(), BASE.encode()
        def entry(path, mode=b"100644", status=b"M"):
            return b":100644 " + mode + b" " + old + b" " + new + b" " + status + b"\0" + path + b"\0"
        allowed = entry(b"tools/whoami.py")
        gate.validate_diff(allowed + entry(b"Roadmap.md"), "dev/roadmap-566")
        for diff in [b"", entry(b"Roadmap.md"), allowed[:-1], allowed + entry(b".github/workflows/test.yml"),
                     allowed + entry(b"alembic/versions/fix.py"), allowed + entry(b"tools/whoami.py\nforged"),
                     entry(b"tools/whoami.py", b"120000"), entry(b"tools/whoami.py", status=b"D")]:
            with self.subTest(diff=diff), self.assertRaises(gate.Blocked):
                gate.validate_diff(diff, "dev/roadmap-566")

    def deployment_metadata(self):
        path = gate.DEPLOY_PATH
        older = workflow_run(path, 120, event="workflow_run", status="completed", conclusion="success",
                             updated_at="2026-12-26T00:20:00Z")
        newer = workflow_run(path, 121, event="workflow_run", status="completed", conclusion="success",
                             updated_at="2026-12-27T00:01:00Z")
        marker = job(older, "deploy", 44, steps=[
            {"name": "Run staged maintenance cutover", "status": "completed", "conclusion": "success"},
            {"name": gate.MARKER + BASE, "status": "completed", "conclusion": "success",
             "completed_at": "2026-12-26T00:19:00Z"}])
        self.api.data["/actions/workflows/deploy-prod.yml"] = {"id": 12, "path": path, "state": "active"}
        self.api.data["/actions/workflows/12/runs?per_page=100&page=1"] = {
            "total_count": 2, "workflow_runs": [newer, older]}
        self.api.data["/actions/runs/120/attempts/1/jobs?per_page=100"] = {"total_count": 1, "jobs": [marker]}
        self.api.data["/actions/runs/121/attempts/1/jobs?per_page=100"] = {
            "total_count": 1, "jobs": [job(newer, "deploy", 45, conclusion="skipped", steps=[])]}
        return older, newer, marker

    def test_last_cutover_rejects_unproven_newer_attempt_and_lag(self):
        _, newer, _ = self.deployment_metadata()
        with patch.object(gate, "workflow_blob", return_value=gate.DEPLOY_BLOB):
            self.assertEqual(gate.release_history(self.api, REPO["id"], BASE)[0], (120, 44))
            with self.assertRaises(gate.Blocked):
                gate.release_history(self.api, REPO["id"], OTHER)
            newer["run_attempt"] = 2
            with self.assertRaises(gate.Blocked):
                gate.release_history(self.api, REPO["id"], BASE)

    def test_exact_merge_pr_in_current_repo(self):
        pull = {"number": 7, "merged": True, "state": "closed", "merge_commit_sha": SHA,
                "merged_at": self.merged, "base": {"ref": "main", "repo": REPO},
                "head": {"sha": HEAD, "ref": "dev/roadmap-566"}, "commits": 1, "user": user(1)}
        association = f"/commits/{SHA}/pulls?per_page=100"
        self.api.data[association] = [{"number": 7, "merge_commit_sha": SHA}]
        self.api.data["/pulls/7"] = pull
        self.api.data[f"/git/commits/{HEAD}"] = {"sha": HEAD, "tree": {"sha": OTHER}}
        self.api.data[f"/compare/{BASE}...{HEAD}?per_page=1"] = {
            "base_commit": {"sha": BASE}, "merge_base_commit": {"sha": BASE}, "status": "ahead", "ahead_by": 1}
        self.api.data["/pulls/7/commits?per_page=100"] = [
            {"sha": HEAD, "author": user(1), "committer": user(1)}]
        with patch.object(gate, "git_text", return_value=OTHER):
            self.assertEqual(gate.merged_pr(self.api, REPO["id"], SHA, [BASE, HEAD]),
                             (7, HEAD, "dev/roadmap-566", (20,)))
            self.assertEqual(gate.merged_pr(self.api, REPO["id"], SHA, [BASE]),
                             (7, HEAD, "dev/roadmap-566", (20,)))
            with self.assertRaises(gate.Blocked):
                gate.merged_pr(self.api, REPO["id"], SHA, [BASE, OTHER])
            pull["base"]["ref"] = "dev"
            with self.assertRaises(gate.Blocked):
                gate.merged_pr(self.api, REPO["id"], SHA, [BASE])
            pull["base"]["ref"] = "main"
            self.api.data[association].append({"number": 8, "merge_commit_sha": SHA})
            with self.assertRaises(gate.Blocked):
                gate.merged_pr(self.api, REPO["id"], SHA, [BASE])

    def test_git_diff_of_real_regular_file_and_symlink(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", directory, "-c", "user.name=Fixture",
                     "-c", "user.email=fixture@example.invalid", *args], stderr=subprocess.PIPE)
            git("init", "--quiet")
            (root / "tools").mkdir()
            module = root / "tools" / "whoami.py"
            module.write_text("answer = 1\n")
            git("add", ".")
            git("commit", "--quiet", "-m", "base")
            module.write_text("answer = 2\n")
            git("add", ".")
            git("commit", "--quiet", "-m", "fix")
            args = ("diff", "--raw", "-z", "--no-abbrev", "--no-renames", "HEAD^")
            gate.validate_diff(git(*args, "HEAD", "--"), "dev/roadmap-566")
            module.unlink()
            module.symlink_to("elsewhere")
            git("add", ".")
            git("commit", "--quiet", "-m", "unexpected type")
            with self.assertRaises(gate.Blocked):
                gate.validate_diff(git(*args, "HEAD", "--"), "dev/roadmap-566")

    def test_changed_evidence_stops_handoff(self):
        env = {"EMERGENCY_RELEASE_EVIDENCE_RU": "true", "GITHUB_REPOSITORY": gate.REPOSITORY,
               "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": SHA, "GITHUB_EVENT_NAME": "workflow_dispatch",
               "GITHUB_TOKEN": "fixture-only", "REQUESTED_SHA": SHA}
        with (
            patch.dict(gate.os.environ, env, clear=True),
            patch.object(gate, "GitHub", return_value=self.api),
            patch.object(gate, "evidence", side_effect=[("first",), ("changed",)]),
            patch.object(gate.sys, "stderr", StringIO()),
        ):
            self.assertEqual(gate.main(), 1)
            self.assertIn("evidence changed", gate.sys.stderr.getvalue())

    def test_manual_job_checkout_contains_first_parent_and_diff(self):
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/emergency-release-evidence.yml").read_text()
        job_definition = workflow.split("  check-ru-evidence:\n", maxsplit=1)[1]
        match = re.search(r"^          fetch-depth: ([0-9]+)$", job_definition, re.MULTILINE)
        depth = match[1] if match else "1"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source, checkout = root / "source", root / "checkout"
            source.mkdir()
            def git(repo, *args):
                return subprocess.check_output(
                    ["git", "-C", str(repo), "-c", "user.name=Fixture",
                     "-c", "user.email=fixture@example.invalid", *args], stderr=subprocess.PIPE)
            git(source, "init", "--quiet", "--initial-branch=main")
            (source / "tools").mkdir()
            module = source / "tools" / "whoami.py"
            module.write_text("answer = 1\n")
            git(source, "add", ".")
            git(source, "commit", "--quiet", "-m", "base")
            expected = git(source, "rev-parse", "HEAD")
            git(source, "switch", "--quiet", "-c", "fix")
            module.write_text("answer = 2\n")
            git(source, "commit", "--quiet", "-am", "fix")
            reviewed = git(source, "rev-parse", "HEAD")
            git(source, "switch", "--quiet", "main")
            git(source, "merge", "--quiet", "--no-ff", "-m", "merge fixture", "fix")
            git(root, "clone", "--quiet", "--depth", depth, source.as_uri(), str(checkout))
            self.assertEqual(git(checkout, "rev-parse", "--is-shallow-repository"), b"true\n")
            self.assertEqual(git(checkout, "rev-parse", "HEAD^"), expected)
            self.assertEqual(git(checkout, "rev-parse", "HEAD^2"), reviewed)
            raw = git(checkout, "diff", "--raw", "-z", "--no-abbrev", "--no-renames", "HEAD^", "HEAD", "--")
            gate.validate_diff(raw, "dev/roadmap-566")

    def test_post_merge_approval_cannot_overwrite_pre_merge_objection(self):
        path = "/pulls/7/reviews?per_page=100"
        approval, = self.api.data[path]
        self.api.data["/collaborators/user-3/permission"] = {"user": user(3), "permission": "write"}
        self.api.data[path] = [
            approval,
            dict(approval, id=21, user=user(3), state="CHANGES_REQUESTED"),
            dict(approval, id=22, user=user(3), submitted_at="2026-12-27T00:03:00Z"),
        ]
        with self.assertRaises(gate.Blocked):
            gate.reviews(self.api, 7, HEAD, self.merged, {1})

    def test_evidence_refresh_checks_mutable_conditions_after_deploy_history(self):
        self.api.data[""] = {"id": gate.REPOSITORY_ID, "full_name": gate.REPOSITORY,
                             "default_branch": "main"}
        order = []
        def observed(label, value):
            order.append(label)
            return value
        with (
            patch.object(gate, "git_text", side_effect=[BASE, SHA, gate.TESTS_BLOB]),
            patch.object(gate, "git_bytes", return_value=b"fixture"),
            patch.object(gate, "validate_diff"),
            patch.object(gate, "release_history", side_effect=lambda *a: observed("history", (120, 44))),
            patch.object(gate, "merged_pr", side_effect=lambda *a: observed(
                "review", (7, HEAD, "dev/roadmap-566", (20,)))),
            patch.object(gate, "fast_tests", side_effect=lambda *a: observed("fast", (110, 2010))),
        ):
            gate.evidence(self.api, SHA)
        self.assertEqual(order, ["history", "review", "fast"])

    def test_trusted_commit_author_objection_blocks_independent_approval(self):
        path = "/pulls/7/reviews?per_page=100"
        approval, = self.api.data[path]
        self.api.data["/collaborators/user-3/permission"] = {"user": user(3), "permission": "write"}
        self.api.data[path].append(dict(approval, id=21, user=user(3), state="CHANGES_REQUESTED"))
        with self.assertRaises(gate.Blocked):
            gate.reviews(self.api, 7, HEAD, self.merged, {1, 3})

    def test_stale_approval_does_not_clear_trusted_objection(self):
        path = "/pulls/7/reviews?per_page=100"
        approval, = self.api.data[path]
        self.api.data["/collaborators/user-3/permission"] = {"user": user(3), "permission": "write"}
        self.api.data[path].extend([
            dict(approval, id=21, user=user(3), state="CHANGES_REQUESTED"),
            dict(approval, id=22, user=user(3), commit_id=OTHER, submitted_at="2026-12-27T00:01:01Z"),
        ])
        with self.assertRaises(gate.Blocked):
            gate.reviews(self.api, 7, HEAD, self.merged, {1})

    def test_unknown_collaborator_permission_blocks_evidence(self):
        path = "/pulls/7/reviews?per_page=100"
        approval, = self.api.data[path]
        self.api.data["/collaborators/user-3/permission"] = {"user": user(3), "permission": "unrecognized"}
        self.api.data[path].append(dict(approval, id=21, user=user(3), state="CHANGES_REQUESTED"))
        with self.assertRaises(gate.Blocked):
            gate.reviews(self.api, 7, HEAD, self.merged, {1})

    def test_deploy_started_during_final_refresh_blocks_result(self):
        env = {"EMERGENCY_RELEASE_EVIDENCE_RU": "true", "GITHUB_REPOSITORY": gate.REPOSITORY,
               "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": SHA, "GITHUB_EVENT_NAME": "workflow_dispatch",
               "GITHUB_TOKEN": "fixture-only", "REQUESTED_SHA": SHA}
        snapshot = ((BASE, HEAD), ((120, 44), ()), ((7, HEAD, "dev/roadmap-566", (20,)), (110, 2010)))
        with (
            patch.dict(gate.os.environ, env, clear=True),
            patch.object(gate, "GitHub", return_value=self.api),
            patch.object(gate, "evidence", return_value=snapshot),
            patch.object(gate, "release_history", side_effect=gate.Blocked("A deployment run is still active.")),
            patch.object(gate.sys, "stderr", StringIO()),
        ):
            self.assertEqual(gate.main(), 1)
            self.assertIn("deployment run is still active", gate.sys.stderr.getvalue())

    def test_history_blocks_activity_missing_receipt_and_reordered_rerun(self):
        for scenario in ("active", "missing-marker", "rerun", "ambiguous-timing", "wrong-definition"):
            with self.subTest(scenario=scenario):
                self.api.data = {}
                older, newer, marker = self.deployment_metadata()
                blob = gate.DEPLOY_BLOB
                if scenario == "active":
                    newer.update(status="queued", conclusion=None)
                elif scenario == "missing-marker":
                    marker["steps"].pop()
                elif scenario == "rerun":
                    older.update(run_attempt=2, updated_at=newer["updated_at"])
                elif scenario == "ambiguous-timing":
                    marker["steps"][-1]["completed_at"] = newer["updated_at"]
                else:
                    blob = OTHER
                with patch.object(gate, "workflow_blob", return_value=blob), self.assertRaises(gate.Blocked):
                    gate.release_history(self.api, REPO["id"], BASE)

    def test_deployment_history_requires_complete_distinct_pages(self):
        path = "/actions/workflows/12/runs?per_page=100&page="
        first = {"total_count": 101, "workflow_runs": [{"id": number} for number in range(1, 101)]}
        self.api.data[path + "1"] = first
        self.api.data[path + "2"] = {"total_count": 101, "workflow_runs": [{"id": 101}]}
        self.assertEqual(len(gate.deployment_runs(self.api, 12)), 101)
        for last in [
            {"total_count": 101, "workflow_runs": []},
            {"total_count": 101, "workflow_runs": [{"id": 100}]},
            {"total_count": 102, "workflow_runs": [{"id": 101}]},
        ]:
            with self.subTest(last=last), self.assertRaises(gate.Blocked):
                self.api.data[path + "2"] = last
                gate.deployment_runs(self.api, 12)

    def test_workflow_is_read_only_isolated_and_forwards_opt_in(self):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/emergency-release-evidence.yml"
        workflow = path.read_text()
        self.assertRegex(workflow, r"(?m)^name: Emergency Release Evidence$")
        self.assertNotRegex(workflow, r"(?m)^\s*(?:concurrency|environment|secrets|outputs|workflow_run|pull_request_target):")
        self.assertNotRegex(workflow, r"(?m)^\s*[a-z-]+:\s*write\s*$")
        scope = workflow.split("jobs:\n", 1)[1]
        self.assertEqual(re.findall(r"(?m)^  ([a-z-]+):$", scope),
                         ["synthetic-evidence-tests", "check-ru-evidence"])
        self.assertEqual(re.findall(r"(?m)^ +(?:- )?run: (.+)$", scope), [
            "python3 -W error -m unittest scripts.test_emergency_release_evidence",
            "python3 -W error -m scripts.emergency_release_evidence",
        ])
        self.assertEqual(re.findall(r"(?m)^ +(?:- )?uses: (.+)$", scope), ["actions/checkout@v7"] * 2)
        self.assertEqual(workflow.count("persist-credentials: false"), 2)
        self.assertIn("EMERGENCY_RELEASE_EVIDENCE_RU: ${{ vars.EMERGENCY_RELEASE_EVIDENCE_RU }}", workflow)
        self.assertIn("github.event_name == 'workflow_dispatch'", workflow)

    def test_conflicting_same_timestamp_verdicts_block_both_orders(self):
        path = "/pulls/7/reviews?per_page=100"
        approval, = self.api.data[path]
        objection = dict(approval, id=21, state="CHANGES_REQUESTED")
        for reviews in ([approval, objection], [objection, approval]):
            with self.subTest(reviews=reviews), self.assertRaises(gate.Blocked):
                self.api.data[path] = reviews
                gate.reviews(self.api, 7, HEAD, self.merged, {1})

    def test_pr_commit_inventory_requires_unique_checked_commits(self):
        comparison = f"/compare/{BASE}...{HEAD}?per_page=1"
        path = "/pulls/7/commits?per_page=100"
        self.api.data[f"/commits/{SHA}/pulls?per_page=100"] = [{"number": 7, "merge_commit_sha": SHA}]
        self.api.data["/pulls/7"] = {
            "number": 7, "merged": True, "state": "closed", "merge_commit_sha": SHA,
            "merged_at": self.merged, "base": {"ref": "main", "repo": REPO},
            "head": {"sha": HEAD, "ref": "dev/roadmap-566"}, "commits": 3, "user": user(1),
        }
        self.api.data[f"/git/commits/{HEAD}"] = {"sha": HEAD, "tree": {"sha": OTHER}}
        self.api.data[comparison] = {
            "base_commit": {"sha": BASE}, "merge_base_commit": {"sha": BASE}, "status": "ahead", "ahead_by": 3,
        }
        initial = {"sha": "e" * 40, "author": user(1), "committer": user(1)}
        second = {"sha": "f" * 40, "author": user(1), "committer": user(1)}
        final = {"sha": HEAD, "author": user(1), "committer": user(1)}
        with patch.object(gate, "git_text", return_value=OTHER):
            self.api.data[path] = [initial, second, final]
            gate.merged_pr(self.api, REPO["id"], SHA, [BASE])
            second["author"] = user(2)
            with self.assertRaises(gate.Blocked):
                gate.merged_pr(self.api, REPO["id"], SHA, [BASE])
            self.api.data[path] = [initial, initial, final]
            with self.assertRaises(gate.Blocked):
                gate.merged_pr(self.api, REPO["id"], SHA, [BASE])
            second["author"] = user(1)
            self.api.data[path] = [initial, second, final]
            self.api.data[comparison]["ahead_by"] = 4
            with self.assertRaises(gate.Blocked):
                gate.merged_pr(self.api, REPO["id"], SHA, [BASE])
            self.api.data[comparison]["ahead_by"] = 3
            for role in ("author", "committer"):
                previous = second[role]
                second[role] = None
                with self.assertRaises(gate.Blocked):
                    gate.merged_pr(self.api, REPO["id"], SHA, [BASE])
                second[role] = previous
            self.api.data[comparison]["merge_base_commit"]["sha"] = OTHER
            with self.assertRaises(gate.Blocked):
                gate.merged_pr(self.api, REPO["id"], SHA, [BASE])
            self.api.data[comparison]["merge_base_commit"]["sha"] = BASE
            self.api.data[f"/git/commits/{HEAD}"]["tree"]["sha"] = BASE
            with self.assertRaises(gate.Blocked):
                gate.merged_pr(self.api, REPO["id"], SHA, [BASE])

    def test_final_history_scan_cannot_hide_mutable_failures(self):
        env = {"EMERGENCY_RELEASE_EVIDENCE_RU": "true", "GITHUB_REPOSITORY": gate.REPOSITORY,
               "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": SHA, "GITHUB_EVENT_NAME": "workflow_dispatch",
               "GITHUB_TOKEN": "fixture-only", "REQUESTED_SHA": SHA}
        proof = ((120, 44), ())
        snapshot = ((BASE, HEAD), proof, ((7, HEAD, "dev/roadmap-566", (20,)), (110, 2010)))
        for reason in ("Approval dismissed.", "Tests failed."):
            failure = None
            def history(*args):
                nonlocal failure
                failure = gate.Blocked(reason)
                return proof
            def mutable(*args):
                if failure is not None:
                    raise failure
                return snapshot[2]
            with (
                self.subTest(reason=reason),
                patch.dict(gate.os.environ, env, clear=True),
                patch.object(gate, "GitHub", return_value=self.api),
                patch.object(gate, "evidence", return_value=snapshot),
                patch.object(gate, "release_history", side_effect=history),
                patch.object(gate, "review_and_tests", side_effect=mutable),
                patch.object(gate.sys, "stderr", StringIO()),
            ):
                self.assertEqual(gate.main(), 1)
                self.assertIn(reason, gate.sys.stderr.getvalue())

    def test_unfiltered_history_blocks_active_run_regardless_of_status(self):
        older, newer, _ = self.deployment_metadata()
        snapshot = gate.deployment_snapshot([newer, older])
        gate.require_same_deployment_history(self.api, snapshot)
        for status in ("requested", "waiting", "pending", "queued", "in_progress"):
            with self.subTest(status=status), self.assertRaises(gate.Blocked):
                newer.update(status=status, conclusion=None)
                gate.require_same_deployment_history(self.api, snapshot)

    def test_new_attempt_visible_only_in_workflow_listing_blocks_old_jobs(self):
        run, _ = self.fast_metadata()
        listing = f"/actions/workflows/11/runs?branch=main&event=push&head_sha={SHA}&per_page=100"
        self.api.data[listing]["workflow_runs"] = [dict(run, run_attempt=2)]
        with self.assertRaisesRegex(gate.Blocked, "Tests listing does not match"):
            gate.fast_tests(self.api, REPO["id"], SHA)

    def test_new_attempt_visible_in_listing_after_job_reads_blocks_old_jobs(self):
        run, _ = self.fast_metadata()
        listing = f"/actions/workflows/11/runs?branch=main&event=push&head_sha={SHA}&per_page=100"
        read = self.api.get

        def start_rerun(path):
            result = read(path)
            if path == "/check-runs/2010":
                self.api.data[listing]["workflow_runs"] = [dict(run, run_attempt=2)]
            return result

        with patch.object(self.api, "get", side_effect=start_rerun), self.assertRaises(gate.Blocked):
            gate.fast_tests(self.api, REPO["id"], SHA)

    def test_failed_first_attempt_in_listing_blocks_stale_run_details(self):
        for report_after_jobs in (False, True):
            with self.subTest(report_after_jobs=report_after_jobs):
                run, _ = self.fast_metadata()
                listing = f"/actions/workflows/11/runs?branch=main&event=push&head_sha={SHA}&per_page=100"
                failure = dict(run, status="completed", conclusion="failure")
                read = self.api.get
                if not report_after_jobs:
                    self.api.data[listing]["workflow_runs"] = [failure]

                def read_with_reported_failure(path):
                    result = read(path)
                    if report_after_jobs and path == "/check-runs/2010":
                        self.api.data[listing]["workflow_runs"] = [failure]
                    return result

                with (
                    patch.object(self.api, "get", side_effect=read_with_reported_failure),
                    self.assertRaisesRegex(gate.Blocked, "Tests listing has an ineligible status"),
                ):
                    gate.fast_tests(self.api, REPO["id"], SHA)

    def test_rerun_started_during_fast_job_reads_blocks_old_attempt(self):
        run, _ = self.fast_metadata()
        read = self.api.get
        def start_rerun(path):
            result = read(path)
            if path == "/check-runs/2010":
                run["run_attempt"] = 2
            return result
        with patch.object(self.api, "get", side_effect=start_rerun), self.assertRaises(gate.Blocked):
            gate.fast_tests(self.api, REPO["id"], SHA)

    def test_deploy_completed_during_final_review_blocks_history_snapshot(self):
        self.deployment_metadata()
        path = "/actions/workflows/12/runs?per_page=100&page=1"
        with patch.object(gate, "workflow_blob", return_value=gate.DEPLOY_BLOB):
            receipt = gate.release_history(self.api, REPO["id"], BASE)
        snapshot = ((BASE, HEAD), receipt, ((7, HEAD, "dev/roadmap-566", (20,)), (110, 2010)))
        env = {"EMERGENCY_RELEASE_EVIDENCE_RU": "true", "GITHUB_REPOSITORY": gate.REPOSITORY,
               "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": SHA, "GITHUB_EVENT_NAME": "workflow_dispatch",
               "GITHUB_TOKEN": "fixture-only", "REQUESTED_SHA": SHA}
        def refresh(*args):
            self.api.data[path]["workflow_runs"][0].update(run_attempt=2, conclusion="failure")
            return snapshot[2]
        with (
            patch.dict(gate.os.environ, env, clear=True),
            patch.object(gate, "GitHub", return_value=self.api),
            patch.object(gate, "evidence", return_value=snapshot),
            patch.object(gate, "release_history", return_value=receipt),
            patch.object(gate, "review_and_tests", side_effect=refresh),
            patch.object(gate.sys, "stderr", StringIO()),
        ):
            self.assertEqual(gate.main(), 1)
            self.assertIn("Deployment history changed", gate.sys.stderr.getvalue())
