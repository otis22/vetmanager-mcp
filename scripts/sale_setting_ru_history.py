"""Read-only deployment history admission for a local published RU operation."""

import ast
import base64
from datetime import timedelta
from email.utils import parsedate_to_datetime
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request, build_opener

import yaml

from scripts.ci_scope import NoRedirect
from scripts.deploy_baseline import MARKER, last_deployed_sha

WORKFLOW = "/actions/workflows/deploy-prod.yml"
SOURCE = Path(__file__).resolve().parents[1]


class DeploymentHistory:
    """Use a read-only token and the API's own Date for the rerun window."""

    def __init__(self, token: str):
        if not token:
            raise ValueError("read_only_deployment_history_token_required")
        self.root = "https://api.github.com/repos/otis22/vetmanager-mcp"
        self.token, self.server_time = token, None

    def get(self, path: str) -> dict:
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("invalid_deployment_history_path")
        request = Request(self.root + path, headers={
            "Accept": "application/vnd.github+json", "Authorization": "Bearer " + self.token,
            "X-GitHub-Api-Version": "2026-03-10",
        })
        with build_opener(NoRedirect).open(request, timeout=15) as response:
            self.server_time = parsedate_to_datetime(response.headers["Date"])
            result = json.load(response)
        if not isinstance(result, dict):
            raise ValueError("deployment_history_response_unconfirmed")
        return result


def canonical_source(source: str) -> str:
    """Ignore comments while preserving the complete public Python program."""
    return hashlib.sha256(ast.dump(ast.parse(source), include_attributes=False).encode()).hexdigest()


def all_records(api, path: str, key: str, **parameters) -> list[dict]:
    """Require complete bounded API pages and stable explicit counters."""
    result, identities, total = [], set(), None
    for page in range(1, 12):
        value = api.get(path + "?" + urlencode({**parameters, "per_page": 100, "page": page}))
        count, rows = value.get("total_count"), value.get(key)
        if (type(count) is not int or not 0 <= count < 1000 or not isinstance(rows, list)
                or total is not None and count != total or len(rows) > 100):
            raise ValueError("deployment_history_incomplete")
        total = count
        if not rows:
            if len(result) != total:
                raise ValueError("deployment_history_counter_mismatch")
            return result
        for row in rows:
            identity = row.get("id") if isinstance(row, dict) else None
            if type(identity) is not int or identity <= 0 or identity in identities:
                raise ValueError("deployment_history_identity_unconfirmed")
            identities.add(identity)
        result.extend(rows)
        if len(result) > total:
            raise ValueError("deployment_history_overflow")
    raise ValueError("deployment_history_page_limit")


def repository_file(api, name: str, sha: str) -> str:
    """Read a bounded immutable repository file without following download URLs."""
    value = api.get("/contents/" + name + "?" + urlencode({"ref": sha}))
    if (value.get("type") != "file" or value.get("encoding") != "base64"
            or type(value.get("size")) is not int or not 0 < value["size"] <= 1_000_000):
        raise ValueError("deployment_source_unconfirmed")
    raw = base64.b64decode(value["content"], validate=False)
    if len(raw) != value["size"]:
        raise ValueError("deployment_source_incomplete")
    return raw.decode("utf-8")


def workflow_contract(source: str) -> str:
    """Bind cached job outputs to the original freshness gate and staging job."""
    actual = yaml.safe_load(source)
    expected = yaml.safe_load((SOURCE / ".github/workflows/deploy-prod.yml").read_text())
    if actual.get("concurrency") != expected["concurrency"] or actual["jobs"]["deploy"] != expected["jobs"]["deploy"]:
        raise ValueError("legacy_deployment_workflow_contract_changed")
    if any(actual.get(key) != expected.get(key) for key in ("defaults", "env")):
        raise ValueError("legacy_execution_environment_changed")
    changes, trusted = actual["jobs"]["changes"], expected["jobs"]["changes"]
    if ({key: value for key, value in changes.items() if key != "steps"}
            != {key: value for key, value in trusted.items() if key != "steps"}):
        raise ValueError("legacy_changes_execution_changed")
    if changes.get("outputs") != trusted["outputs"]:
        raise ValueError("legacy_deployment_outputs_changed")
    for candidate in (changes, trusted):
        checkouts = [step for step in candidate["steps"] if step.get("uses", "").startswith("actions/checkout@")]
        scopes = [step for step in candidate["steps"] if step.get("id") == "scope"]
        if (len(candidate["steps"]) != 2 or len(checkouts) != 1 or len(scopes) != 1
                or candidate["steps"][0] is not checkouts[0] or candidate["steps"][1] is not scopes[0]
                or checkouts[0] != trusted["steps"][0]
                or {key: value for key, value in scopes[0].items() if key not in {"run", "env"}}
                != {key: value for key, value in trusted["steps"][1].items() if key not in {"run", "env"}}
                or scopes[0].get("env") not in (
                    trusted["steps"][1]["env"],
                    {key: value for key, value in trusted["steps"][1]["env"].items()
                     if key != "APPROVED_DEPLOY_BOOTSTRAP"},
                )
                or scopes[0].get("env", {}).get("HEAD_SHA") != "${{ github.event.workflow_run.head_sha }}"):
            raise ValueError("legacy_freshness_inputs_unconfirmed")
        script = scopes[0]["run"].splitlines()
        prefix = [line for line in script[:script.index("fi") + 1]
                  if line.strip() and not line.lstrip().startswith("#")]
        if candidate is trusted:
            trusted_prefix = prefix
        else:
            actual_prefix = prefix
    if actual_prefix != trusted_prefix:
        raise ValueError("legacy_main_freshness_gate_changed")
    return hashlib.sha256(json.dumps({"deploy": actual["jobs"]["deploy"], "freshness": actual_prefix},
                                    sort_keys=True).encode()).hexdigest()


def validate_run(run: dict, jobs: list[dict], root: Path, source_for_sha) -> dict:
    """Refuse a legacy deployment that might still stage its first target."""
    if run.get("status") != "completed" or run.get("conclusion") not in {"success", "skipped", "cancelled"}:
        raise ValueError("legacy_deployment_not_terminal")
    if not jobs:
        return {}
    if run.get("conclusion") == "cancelled":
        raise ValueError("cancelled_legacy_deployment_had_jobs")
    result = {}
    trusted = canonical_source((SOURCE / "scripts/stage385_release.py").read_text())
    for job in jobs:
        if job.get("status") != "completed":
            raise ValueError("legacy_job_not_terminal")
        if job.get("name") != "deploy":
            continue
        if job.get("conclusion") == "skipped" and not job.get("steps"):
            continue
        if job.get("conclusion") != "success":
            raise ValueError("legacy_deploy_attempt_might_still_stage")
        steps = job.get("steps", [])
        stages = [step for step in steps if step.get("name") == "Stage immutable release"]
        markers = [step for step in steps if step.get("name", "").startswith(MARKER)]
        if (len(stages) != 1 or stages[0].get("conclusion") != "success" or len(markers) != 1
                or markers[0].get("conclusion") != "success"):
            raise ValueError("legacy_stage_or_target_receipt_missing")
        sha = markers[0]["name"][len(MARKER):]
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError("legacy_target_identity_unconfirmed")
        directory = root / "releases" / sha
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("legacy_target_directory_missing")
        source = directory / "scripts/stage385_release.py"
        if (source.is_symlink() or not source.is_file() or canonical_source(source.read_text()) != trusted
                or canonical_source(source_for_sha(sha)) != trusted):
            raise ValueError("legacy_fresh_directory_contract_changed")
        stat = directory.stat()
        result[sha] = {"device": stat.st_dev, "inode": stat.st_ino, "stage_ast": trusted}
    return result


def fresh_history(api, root: Path, current_sha: str) -> dict:
    """Bind fresh Actions admission to the exact recorded published image."""
    workflow = api.get(WORKFLOW)
    if (workflow.get("path") != ".github/workflows/deploy-prod.yml" or workflow.get("state") != "active"
            or type(workflow.get("id")) is not int or workflow["id"] <= 0
            or api.server_time is None or api.server_time.utcoffset() is None):
        raise ValueError("deployment_workflow_unconfirmed")
    observed = api.server_time
    if last_deployed_sha(api) != current_sha:
        raise ValueError("published_ru_deployment_receipt_changed")
    main = api.get("/git/ref/heads/main")["object"]["sha"]
    for name in ("scripts/stage385_deploy.py", "scripts/sale_setting_operation_lock.py"):
        if canonical_source(repository_file(api, name, main)) != canonical_source((SOURCE / name).read_text()):
            raise ValueError("next_ru_launcher_not_covered_by_operation_lock")
    if repository_file(api, ".github/workflows/deploy-prod.yml", main) != (SOURCE / ".github/workflows/deploy-prod.yml").read_text():
        raise ValueError("deployment_workflow_changed")
    for status in ("in_progress", "queued", "waiting", "pending", "requested"):
        if all_records(api, WORKFLOW + "/runs", "workflow_runs", status=status):
            raise ValueError("an_existing_ru_deployment_is_not_finished")
    since = (observed - timedelta(days=31)).date().isoformat()
    runs = all_records(api, WORKFLOW + "/runs", "workflow_runs", created=">=" + since)
    sources, directories, workflows = {}, {}, {}
    def source_for_sha(sha):
        if sha not in sources:
            sources[sha] = repository_file(api, "scripts/stage385_release.py", sha)
        return sources[sha]
    for run in runs:
        definition = run.get("head_sha")
        if (not isinstance(definition, str) or not re.fullmatch(r"[0-9a-f]{40}", definition)
                or run.get("workflow_id") != workflow["id"] or run.get("path") != workflow["path"]):
            raise ValueError("legacy_workflow_identity_unconfirmed")
        if definition not in workflows:
            workflows[definition] = workflow_contract(repository_file(api, ".github/workflows/deploy-prod.yml", definition))
        jobs = all_records(api, "/actions/runs/" + str(run["id"]) + "/jobs", "jobs", filter="all")
        directories.update(validate_run(run, jobs, root, source_for_sha))
    for status in ("in_progress", "queued", "waiting", "pending", "requested"):
        if all_records(api, WORKFLOW + "/runs", "workflow_runs", status=status):
            raise ValueError("ru_deployment_started_during_history_check")
    return {"server_time": observed.isoformat(), "published_sha": current_sha,
            "main_sha": main, "runs_checked": len(runs), "staged": directories,
            "workflow_contracts": workflows}
