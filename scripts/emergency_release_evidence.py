"""Check GitHub evidence for a prospective emergency RU release without deploying."""

from datetime import datetime
import os
import re
import subprocess
import sys
from urllib.parse import urlencode

from scripts.ci_scope import GitHub
from scripts.deploy_baseline import MARKER

REPOSITORY = "otis22/vetmanager-mcp"
REPOSITORY_ID = 1168765138
SHA = re.compile(r"[0-9a-f]{40}")
TESTS_PATH = ".github/workflows/test.yml"
TESTS_BLOB = "bc2bf58516738524625afc6f10dca5ae37c0fa08"
DEPLOY_PATH = ".github/workflows/deploy-prod.yml"
DEPLOY_BLOB = "90700a0b4628726395755d73f49ff331cea93200"
FAST_PREREQUISITES = {"scope-and-reuse", "build-image", "inventory-preflight",
                      *(f"fast ({index})" for index in range(12))}
PUSH_SKIPS = {"publication-fixtures", "validated-tree"}
PRODUCT_PATHS = {"tools/whoami.py", "tools/reference.py"}
SUPPORT_PATHS = {"Roadmap.md", "AssumptionLog.md",
                 "tests/test_stage397_whoami.py", "tests/test_e2e_mock_entities.py"}


class Blocked(ValueError):
    """Report a fixed reason without exposing API data or release details."""


def require(condition, reason):
    if not condition:
        raise Blocked(reason)


def identifier(value):
    require(type(value) is int and value > 0, "Invalid GitHub identifier.")
    return value


def full_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def timestamp(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.utcoffset() is not None, "Unconfirmed GitHub timestamp.")
    return parsed


def requested_sha(env):
    require(env.get("EMERGENCY_RELEASE_EVIDENCE_RU") == "true", "RU evidence check is disabled.")
    sha = env.get("REQUESTED_SHA")
    require(full_sha(sha), "Expected a full lowercase Git SHA.")
    require(env.get("GITHUB_REPOSITORY") == REPOSITORY and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_SHA") == sha and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch",
            "Dispatch must target the exact main revision of the expected repository.")
    return sha


def require_current_main(api, sha):
    ref = api.get("/git/ref/heads/main")
    require(ref["ref"] == "refs/heads/main" and ref["object"]["type"] == "commit"
            and ref["object"]["sha"] == sha, "The requested SHA is no longer current main.")


def git_bytes(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], stderr=subprocess.PIPE)


def git_text(*args):
    return git_bytes(*args).decode("ascii").strip()


def workflow_blob(api, path, sha):
    value = api.get("/contents/" + path + "?" + urlencode({"ref": sha}))
    require(value["path"] == path and value["type"] == "file", "Unconfirmed workflow definition.")
    return value["sha"]


def workflow_id(api, path):
    workflow = api.get("/actions/workflows/" + path.rsplit("/", 1)[-1])
    require(workflow["path"] == path and workflow["state"] == "active", "Unconfirmed workflow identity.")
    return identifier(workflow["id"])


def validate_diff(raw, branch):
    """Inspect every raw Git entry, including file type, mode and change kind."""
    stage = re.fullmatch(r"dev/roadmap-([1-9][0-9]*)", branch)
    require(stage is not None, "Expected a numbered release branch.")
    prd = f"PRD/этап-{stage[1]}-аварийное-исправление.md"
    fields = raw.split(b"\0")
    require(not fields[-1] and len(fields) % 2 == 1, "Malformed raw Git diff.")
    seen = set()
    for metadata, raw_path in zip(fields[0:-1:2], fields[1:-1:2], strict=True):
        path = raw_path.decode("utf-8")
        match = re.fullmatch(rb":(100644|000000) 100644 ([0-9a-f]{40}) ([0-9a-f]{40}) ([AM])", metadata)
        require(match is not None and path not in seen, "Unexpected file type, mode or diff entry.")
        was_file = match[1] == b"100644" and match[2] != b"0" * 40 and match[4] == b"M"
        new_prd = path == prd and match[1] == b"000000" and match[2] == b"0" * 40 and match[4] == b"A"
        require(match[3] != b"0" * 40 and (was_file or new_prd), "File addition or change is not allowed.")
        require(path in PRODUCT_PATHS | SUPPORT_PATHS or path == prd, "Diff includes an ineligible path.")
        seen.add(path)
    require(seen & PRODUCT_PATHS, "Diff does not include an emergency fix in the allowlist.")


def resource_list(api, path):
    rows = api.get(path + "?per_page=100")
    require(isinstance(rows, list) and len(rows) < 100 and all(isinstance(row, dict) for row in rows),
            "GitHub evidence listing is incomplete.")
    return rows


def trusted_reviewer(api, review):
    user = review["user"]
    if user["type"] != "User" or review["author_association"] not in {"OWNER", "MEMBER", "COLLABORATOR"}:
        return False
    login = user["login"]
    require(re.fullmatch(r"[A-Za-z0-9-]{1,39}", login), "Invalid reviewer identity.")
    result = api.get(f"/collaborators/{login}/permission")
    require(result["user"]["id"] == user["id"], "Unconfirmed reviewer identity.")
    permission = result["permission"]
    trusted = {"write", "maintain", "admin"}
    require(permission in trusted | {"read", "triage", "none"}, "Unrecognized collaborator permission.")
    return permission in trusted


def reviews(api, number, head, merged, authors):
    merged_at = timestamp(merged)
    latest = {}
    seen = set()
    for review in resource_list(api, f"/pulls/{number}/reviews"):
        identity = identifier(review["id"])
        require(identity not in seen, "Duplicate review in GitHub evidence.")
        seen.add(identity)
        state = review["state"]
        if state in {"COMMENTED", "PENDING"}:
            continue
        require(state in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}, "Unknown review state.")
        reviewer = identifier(review["user"]["id"])
        submitted = timestamp(review["submitted_at"])
        prior = latest.get(reviewer)
        if prior is not None:
            earlier = timestamp(prior["submitted_at"])
            require(earlier <= submitted, "Unordered review history.")
            require(earlier < submitted or (prior["state"], prior["commit_id"]) == (state, review["commit_id"]),
                    "Conflicting decisions have the same timestamp.")
        if state != "CHANGES_REQUESTED" and submitted >= merged_at:
            continue
        if prior and prior["state"] == "CHANGES_REQUESTED":
            if state == "DISMISSED" or (state == "APPROVED" and review["commit_id"] != head):
                continue
        latest[reviewer] = review
    approvals = []
    for reviewer, review in latest.items():
        state = review["state"]
        if state == "DISMISSED" or not trusted_reviewer(api, review):
            continue
        require(state != "CHANGES_REQUESTED", "A trusted reviewer has outstanding change requests.")
        if reviewer not in authors and review["commit_id"] == head:
            approvals.append(review["id"])
    require(approvals, "No effective independent approval of the merged PR head.")
    return tuple(sorted(approvals))


def merged_pr(api, repo_id, sha, parents):
    matches = [row for row in resource_list(api, f"/commits/{sha}/pulls") if row["merge_commit_sha"] == sha]
    require(len(matches) == 1, "No unique PR for the exact merge commit.")
    number = identifier(matches[0]["number"])
    pull = api.get(f"/pulls/{number}")
    require(pull["number"] == number and pull["merged"] is True and pull["state"] == "closed"
            and pull["merge_commit_sha"] == sha and pull["base"]["ref"] == "main"
            and pull["base"]["repo"]["id"] == repo_id, "The exact SHA is not a PR merge into this main.")
    timestamp(pull["merged_at"])
    head = pull["head"]["sha"]
    require(full_sha(head) and head not in parents[:1] and head != sha, "Unconfirmed merged PR head.")
    require(len(parents) == 1 or parents[1] == head, "Merge has an unexpected second parent.")
    head_commit = api.get(f"/git/commits/{head}")
    require(head_commit["sha"] == head and head_commit["tree"]["sha"] == git_text("rev-parse", sha + "^{tree}"),
            "The reviewed PR head tree differs from the release tree.")
    comparison = api.get(f"/compare/{parents[0]}...{head}?per_page=1")
    require(comparison["base_commit"]["sha"] == parents[0] and comparison["merge_base_commit"]["sha"] == parents[0]
            and comparison["status"] == "ahead", "The reviewed PR head does not contain the release parent.")
    commits = resource_list(api, f"/pulls/{number}/commits")
    commit_shas = [commit["sha"] for commit in commits]
    require(bool(commits) and all(full_sha(current) for current in commit_shas)
            and len(set(commit_shas)) == len(commits) == pull["commits"] == comparison["ahead_by"]
            and commit_shas[-1] == head, "Incomplete final PR commit history.")
    authors = {identifier(pull["user"]["id"])}
    for commit in commits:
        for role in ("author", "committer"):
            account = commit[role]
            require(isinstance(account, dict), "Unknown PR commit author or committer.")
            authors.add(identifier(account["id"]))
    return number, head, pull["head"]["ref"], reviews(api, number, head, pull["merged_at"], authors)


def counted_rows(payload, key):
    rows, total = payload[key], payload["total_count"]
    require(isinstance(rows, list) and len(rows) <= 100 and type(total) is int and 0 <= total <= 5000,
            "Invalid or oversized GitHub evidence listing.")
    return rows, total


def exact_attempt_jobs(api, run, name=None):
    rows, total = counted_rows(api.get(f"/actions/runs/{run['id']}/attempts/1/jobs?per_page=100"), "jobs")
    require(len(rows) == total and len({identifier(row["id"]) for row in rows}) == total,
            "Incomplete or repeated attempt jobs.")
    for row in rows:
        require(row["run_id"] == run["id"] and row["run_attempt"] == 1
                and row["head_sha"] == run["head_sha"] and row["head_branch"] == "main"
                and (name is None or row["workflow_name"] == name), "Job belongs to a different attempt or workflow.")
    return rows


def valid_run(run, repo_id, path, identity, event):
    return (run["workflow_id"] == identity and run["path"] == path and run["event"] == event
            and run["head_branch"] == "main" and run["repository"]["id"] == repo_id
            and run["head_repository"]["id"] == repo_id and run["run_attempt"] == 1)


def successful(row):
    return row["status"] == "completed" and row["conclusion"] == "success"


def eligible_tests_status(run):
    return successful(run) or (run["status"] == "in_progress" and run["conclusion"] is None)


def listed_tests_run(api, repo_id, sha, workflow):
    query = urlencode({"branch": "main", "event": "push", "head_sha": sha, "per_page": 100})
    rows, total = counted_rows(api.get(f"/actions/workflows/{workflow}/runs?{query}"), "workflow_runs")
    require(total == len(rows) == 1, "Expected one exact Tests push run.")
    listed_run = rows[0]
    require(listed_run["head_sha"] == sha and valid_run(listed_run, repo_id, TESTS_PATH, workflow, "push"),
            "Tests listing does not match the SHA, branch, workflow or first attempt.")
    require(eligible_tests_status(listed_run), "Tests listing has an ineligible status.")
    return identifier(listed_run["id"])


def fast_tests(api, repo_id, sha):
    workflow = workflow_id(api, TESTS_PATH)
    run_number = listed_tests_run(api, repo_id, sha, workflow)
    run = api.get(f"/actions/runs/{run_number}")
    require(run["id"] == run_number and run["head_sha"] == sha
            and valid_run(run, repo_id, TESTS_PATH, workflow, "push"),
            "Tests metadata does not match the SHA, branch, workflow or first attempt.")
    require(eligible_tests_status(run), "Tests run has an ineligible status.")
    jobs = exact_attempt_jobs(api, run, "Tests")
    by_name = {row["name"]: row for row in jobs}
    require(len(by_name) == len(jobs), "Tests jobs have ambiguous names.")
    expected = FAST_PREREQUISITES | {"fast-aggregate", "default", "postgres-activation-telemetry"}
    require(expected <= by_name.keys() <= expected | PUSH_SKIPS, "Tests job inventory is incomplete or unexpected.")
    require(all(successful(by_name[name]) for name in FAST_PREREQUISITES | {"fast-aggregate"}),
            "Fast Tests has not completed successfully.")
    for name in ("default", "postgres-activation-telemetry"):
        result = by_name[name]
        require(successful(result) or (run["status"] == "in_progress" and result["conclusion"] is None
                and result["status"] in {"queued", "in_progress", "waiting", "pending", "requested"}),
                "A required Tests job has an ineligible result.")
    require(all(by_name[name]["status"] == "completed" and by_name[name]["conclusion"] == "skipped"
                for name in by_name.keys() & PUSH_SKIPS), "A PR-only Tests job has an unexpected result.")
    aggregate = by_name["fast-aggregate"]
    steps = [step for step in aggregate["steps"] if step["name"] == "Validate exact fast aggregate"]
    require(len(steps) == 1 and successful(steps[0]), "The aggregate validation step did not succeed.")
    check_id = identifier(aggregate["id"])
    check = api.get(f"/check-runs/{check_id}")
    require(check["id"] == check_id and check["name"] == "fast-aggregate" and check["head_sha"] == sha
            and check["check_suite"]["id"] == identifier(run["check_suite_id"])
            and check["app"]["slug"] == "github-actions" and successful(check), "Fast check identity did not match Tests.")
    latest = api.get(f"/actions/runs/{run_number}")
    require(latest["id"] == run_number and latest["head_sha"] == sha
            and valid_run(latest, repo_id, TESTS_PATH, workflow, "push")
            and all(latest[key] == run[key] for key in ("status", "conclusion", "check_suite_id")),
            "Tests attempt or result changed while reading its jobs.")
    require(listed_tests_run(api, repo_id, sha, workflow) == run_number,
            "The listed Tests run changed while reading its jobs.")
    return run_number, check_id


def deployment_runs(api, workflow):
    rows, seen, total = [], set(), None
    for page in range(1, 51):
        batch, count = counted_rows(
            api.get(f"/actions/workflows/{workflow}/runs?per_page=100&page={page}"), "workflow_runs")
        require(total is None or total == count, "Deployment history changed during pagination.")
        total = count
        for row in batch:
            identity = identifier(row["id"])
            require(identity not in seen, "Deployment history contains a duplicate run.")
            seen.add(identity)
            rows.append(row)
        require(len(rows) <= total, "Deployment history contains excess records.")
        if len(rows) == total:
            return rows
        require(len(batch) == 100, "Deployment history is incomplete.")
    raise Blocked("Deployment history exceeds the evidence limit.")


def deployment_snapshot(rows):
    require(all(row["status"] == "completed" for row in rows), "A deployment run is still active.")
    return tuple(sorted((row["id"], row["run_attempt"], row["status"], row["conclusion"],
                         row["updated_at"], row["head_sha"]) for row in rows))


def release_history(api, repo_id, parent):
    workflow = workflow_id(api, DEPLOY_PATH)
    rows = deployment_runs(api, workflow)
    snapshot = deployment_snapshot(rows)
    marker_time, proof = None, None
    for row in sorted(rows, key=lambda row: timestamp(row["updated_at"]), reverse=True):
        updated = timestamp(row["updated_at"])
        if marker_time is not None and updated < marker_time:
            break
        require(valid_run(row, repo_id, DEPLOY_PATH, workflow, "workflow_run") and full_sha(row["head_sha"]),
                "A potentially newer deployment attempt is ambiguous.")
        require(workflow_blob(api, DEPLOY_PATH, row["head_sha"]) == DEPLOY_BLOB,
                "Deployment history used an unrecognized workflow definition.")
        deploy = [job for job in exact_attempt_jobs(api, row) if job["name"] == "deploy"]
        if len(deploy) == 1 and deploy[0]["status"] == "completed" and deploy[0]["conclusion"] == "skipped":
            require(deploy[0]["steps"] == [], "Skipped deployment has unexpected execution evidence.")
            continue
        require(len(deploy) == 1 and successful(deploy[0]) and successful(row),
                "A potentially newer deployment has no confirmed outcome.")
        steps = deploy[0]["steps"]
        marker = [step for step in steps if step["name"].startswith(MARKER)]
        cutover = [step for step in steps if step["name"] == "Run staged maintenance cutover"]
        require(len(marker) == len(cutover) == 1 and successful(marker[0]) and successful(cutover[0]),
                "Deployment cutover or receipt is unconfirmed.")
        require(proof is None and marker[0]["name"] == MARKER + parent,
                "Deployment history is ambiguous or has not reached the candidate's first parent.")
        marker_time = timestamp(marker[0]["completed_at"])
        require(marker_time <= updated, "Deployment receipt timing is inconsistent.")
        proof = (row["id"], deploy[0]["id"])
    require(proof is not None, "No exact first-parent deployment receipt.")
    return proof, snapshot


def review_and_tests(api, repo_id, sha, parents):
    pull = merged_pr(api, repo_id, sha, parents)
    raw = git_bytes("diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--no-ext-diff",
                    "--no-textconv", "--ignore-submodules=none", parents[0], sha, "--")
    validate_diff(raw, pull[2])
    return pull, fast_tests(api, repo_id, sha)


def require_same_deployment_history(api, expected):
    workflow = workflow_id(api, DEPLOY_PATH)
    actual = deployment_snapshot(deployment_runs(api, workflow))
    require(actual == expected, "Deployment history changed during review and Tests verification.")


def evidence(api, sha):
    require_current_main(api, sha)
    repository = api.get("")
    repo_id = identifier(repository["id"])
    require(repo_id == REPOSITORY_ID and repository["full_name"] == REPOSITORY
            and repository["default_branch"] == "main", "Unconfirmed repository identity.")
    parents = git_text("show", "-s", "--format=%P", sha).split()
    require(len(parents) in {1, 2} and all(full_sha(parent) for parent in parents), "Unexpected Git parents.")
    require(git_text("rev-parse", "HEAD") == sha, "Checkout does not match the requested SHA.")
    require(git_text("rev-parse", f"{sha}:{TESTS_PATH}") == TESTS_BLOB, "The Tests workflow contract changed.")
    baseline = release_history(api, repo_id, parents[0])
    mutable = review_and_tests(api, repo_id, sha, parents)
    require_current_main(api, sha)
    return tuple(parents), baseline, mutable


def main():
    try:
        sha = requested_sha(os.environ)
        api = GitHub(REPOSITORY, os.environ["GITHUB_TOKEN"])
        initial = evidence(api, sha)
        require(initial == evidence(api, sha), "GitHub evidence changed during verification.")
        parents, receipt, mutable = initial
        require(release_history(api, REPOSITORY_ID, parents[0]) == receipt, "Deployment evidence changed.")
        require(review_and_tests(api, REPOSITORY_ID, sha, parents) == mutable, "PR or Tests evidence changed.")
        require_same_deployment_history(api, receipt[1])
        require_current_main(api, sha)
    except Blocked as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        print("GitHub or Git evidence could not be verified.", file=sys.stderr)
        return 1
    print("RU evidence checks passed for the observed GitHub snapshot. Deployment remains blocked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
