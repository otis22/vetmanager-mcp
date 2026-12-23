"""Exact-node validation and fingerprints for the stage 466 real shards."""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import time
from pathlib import Path
import xml.etree.ElementTree as ET

from scripts.train_handoff_core import git_blob, json_object, run_git
from scripts.ci_test_impact import DOC_FILES
from scripts.offline_gate_manifest import contour_input_paths, test_imports

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "scripts/real_group_manifest.json"


def digest_files(paths):
    digest = hashlib.sha256()
    for path in sorted(set(Path(p) for p in paths)):
        if not path.is_file():
            raise ValueError(f"missing fingerprint input: {path}")
        digest.update(str(path.relative_to(ROOT)).encode() + b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def runtime_files():
    return contour_input_paths(ROOT, "real", shared_only=True)


def test_files(manifest, group):
    nodes = manifest["groups"][group]
    files = {ROOT / node.split("::")[0] for node in nodes} | {ROOT / p for p in manifest["shared_helpers"]}
    pending = list(files)
    while pending:
        path = pending.pop()
        if path.suffix != ".py" or not path.is_file():
            continue
        for dependency in test_imports(ROOT, path):
            if dependency not in files:
                files.add(dependency)
                pending.append(dependency)
    return sorted(files)


def manifest_hash(manifest):
    return hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_manifest(manifest, collected):
    if manifest.get("schema_version") != 1 or manifest.get("marker_expression") != "real_api or real_browser":
        raise ValueError("unknown manifest schema or marker")
    groups = manifest.get("groups")
    if not isinstance(groups, dict) or not groups:
        raise ValueError("empty groups")
    nodes = [n for group in groups.values() for n in group]
    if not nodes or len(nodes) != len(set(nodes)) or set(nodes) != set(collected) or len(nodes) != len(collected):
        raise ValueError("manifest does not cover exact collected nodes")
    if not set(manifest.get("required_nodes", [])) <= set(nodes):
        raise ValueError("required node missing")
    if not all(isinstance(n, str) and n.startswith("tests/") and "::" in n for n in nodes):
        raise ValueError("invalid node ID")
    return nodes


def configured_manifest(manifest, env):
    """Account for existing optional-auth guards; executed shards remain skip-free."""
    nodes = [node for group in manifest["groups"].values() for node in group]
    validate_manifest(manifest, nodes)
    requirements = manifest.get("auth_requirements", {})
    if (not isinstance(requirements, dict) or not set(requirements) <= set(nodes)
            or set(requirements) & set(manifest.get("required_nodes", []))
            or any(value not in ("login-password", "user-token") for value in requirements.values())):
        raise ValueError("invalid optional auth requirements")
    login = bool(env.get("TEST_USER_LOGIN"))
    password = bool(env.get("TEST_USER_PASSWORD"))
    if login != password or (env.get("TEST_USER_TOKEN_BASE_URL") and not (login and password)):
        raise ValueError("incomplete optional login/password configuration")
    available = {"login-password": login and password,
                 "user-token": bool(env.get("TEST_USER_TOKEN")) or (login and password)}
    unavailable = {node: kind for node, kind in requirements.items() if not available[kind]}
    selected = copy.deepcopy(manifest)
    selected["groups"] = {name: [node for node in group if node not in unavailable]
                          for name, group in manifest["groups"].items()}
    if any(not group for group in selected["groups"].values()):
        raise ValueError("auth selection removed a required group")
    selected["not_configured"] = unavailable
    return selected, unavailable


def junit_nodes(path):
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        raise ValueError("missing or invalid JUnit") from exc
    cases = list(root.iter("testcase"))
    if not cases or any(case.find(tag) is not None for case in cases for tag in ("skipped", "failure", "error")):
        raise ValueError("JUnit skip or failure")
    nodes = [case.get("classname", "").replace(".", "/") + ".py::" + case.get("name", "") for case in cases]
    if len(nodes) != len(set(nodes)):
        raise ValueError("duplicate JUnit node")
    return nodes


def validate_shard(manifest, shard, directory, expected):
    group = shard.get("group")
    if group not in manifest["groups"]:
        raise ValueError("unknown group")
    for key, value in expected.items():
        if shard.get(key) != value:
            raise ValueError(f"stale {key}")
    if shard.get("nodes") != manifest["groups"][group] or not shard.get("image_id"):
        raise ValueError("missing, duplicate or substituted node/image")
    if not isinstance(shard.get("results"), dict) or any(shard["results"].get(k) != 0 for k in ("test", "cleanup")):
        raise ValueError("test or cleanup failed")
    created = shard.get("created_at")
    if type(created) not in (int, float) or not 0 <= time.time() - created <= 86400:
        raise ValueError("stale or future shard")
    try:
        summary = json.loads((Path(directory) / "summary.json").read_text())
    except (OSError, ValueError) as exc:
        raise ValueError("missing or invalid cleanup evidence") from exc
    if summary.get("results", {}).get("cleanup") != 0 or not (Path(directory) / "cleanup.log").is_file():
        raise ValueError("cleanup evidence missing or failed")
    nodes = junit_nodes(Path(directory) / f"{group}.xml")
    try:
        outcome = json.loads((Path(directory) / f"{group}.outcome.json").read_text())
    except (OSError, ValueError) as exc:
        raise ValueError("missing or invalid outcome") from exc
    counts = outcome.get("counts", {})
    wanted = set(shard["nodes"])
    if set(nodes) != wanted or len(nodes) != len(wanted) or outcome.get("collected") != len(wanted):
        raise ValueError("JUnit/manifest node mismatch")
    if counts.get("passed") != len(wanted) or any(counts.get(k) != 0 for k in ("failed", "skipped-not-configured", "skipped-error")):
        raise ValueError("outcome skip or failure")
    if outcome.get("nodes") != {node: "passed" for node in wanted}:
        raise ValueError("outcome node mismatch")
    return True


def validate_aggregate(manifest, attempts, directory, expected_by_group):
    if set(attempts) != set(manifest["groups"]):
        raise ValueError("incomplete aggregate")
    for group, history in attempts.items():
        if not history:
            raise ValueError("missing attempt")
        validate_shard(manifest, history[-1], history[-1].get("evidence_dir", directory), expected_by_group[group])
    return True


def latest_attempt_directories(root):
    """Read the latest directory of each indexed attempt, including unfinished ones."""
    root = Path(root)
    latest = {}
    try:
        lines = (root / "attempts.jsonl").read_text().splitlines()
        for line in lines:
            entry = json.loads(line)
            if (not isinstance(entry, dict) or set(entry) != {"group", "directory"}
                    or not isinstance(entry["group"], str)
                    or not isinstance(entry["directory"], str)
                    or Path(entry["directory"]).name != entry["directory"]):
                raise ValueError("invalid attempt index entry")
            latest[entry["group"]] = entry["directory"]
        if not latest:
            raise ValueError("empty attempt index")
        return latest
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        raise ValueError("missing or invalid latest real attempt index") from exc


def load_latest_attempts(root):
    """Keep the append-only index, but load evidence only for each latest attempt."""
    root = Path(root)
    try:
        attempts = {}
        for group, directory in latest_attempt_directories(root).items():
            path = root / directory
            shard = json.loads((path / "shard.json").read_text())
            if not isinstance(shard, dict) or shard.get("group") != group:
                raise ValueError("latest shard does not match index")
            shard["evidence_dir"] = str(path)
            attempts[group] = [shard]
        return attempts
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        raise ValueError("missing or invalid latest attempt evidence") from exc


SCHEDULE_PROFILE = "schedule-get"
PROFILE_PYTHON = ["-I", "-B", "-S", "-X", "pycache_prefix=/dev/null"]
PROFILE_PROBE = "scripts/schedule_release_probe.py"
PROFILE_CASE = "scripts/schedule_release_case.py"
PROFILE_INFRASTRUCTURE = {
    PROFILE_PROBE, PROFILE_CASE, "scripts/capture_train_handoff.py", "scripts/default_node_inventory.json",
    "scripts/real_group_gate.py", "scripts/real_group_manifest.json",
    "scripts/run_opt_in_real_test_suite.py", "scripts/train_handoff.py",
    "tests/test_stage557_release_profile.py",
}


def _profile_delta(repo, base, tree):
    raw = run_git(repo, "diff", "--raw", "--no-abbrev", "--no-renames", "-z", base, tree, "--")
    if raw.returncode:
        raise ValueError("cannot read the release profile Git delta")
    entries = raw.stdout.rstrip("\0").split("\0") if raw.stdout else []
    return {path: meta.removeprefix(":").split() for meta, path in zip(entries[::2], entries[1::2], strict=True)
            if path not in DOC_FILES and not (path.startswith(("docs/", "PRD/")) and path.endswith(".md"))}


def select_release_profile(repo, base, tree):
    """Select the schedule profile for the exact accepted product delta."""
    manifest = json_object(git_blob(repo, base, "scripts/real_group_manifest.json"))
    profile = manifest.get("release_profiles", {}).get(SCHEDULE_PROFILE)
    if not profile:
        return None
    if (profile["nodes"] != [PROFILE_CASE + "::test_get_daily_schedule"] or profile["stage"] != 543
            or profile["auth"] != ["TEST_DOMAIN", "TEST_API_KEY"]
            or profile["fixture"] != "existing-ru-synthetic-day" or profile["cleanup"] != "local-process-only"
            or any(profile[name]["method"] != "GET" for name in ("discovery", "schedule"))):
        raise ValueError("invalid schedule release profile")
    baseline = profile["baseline"]
    if run_git(repo, "merge-base", "--is-ancestor", baseline, base).returncode:
        return None
    publication = run_git(repo, "log", "--first-parent", "--diff-filter=A", "--format=%H",
                          f"{baseline}..{base}", "--", PROFILE_PROBE)
    history = publication.stdout.split()
    if publication.returncode or len(history) != 1:
        return None
    published = history[0]
    if (set(_profile_delta(repo, baseline, published)) - PROFILE_INFRASTRUCTURE
            or _profile_delta(repo, published, base)):
        return None
    delta = _profile_delta(repo, base, tree)
    inventory = profile["inventory"]
    if set(delta) != set(profile["blobs"]) | {inventory["path"]}:
        return None
    if any(delta[path] != ["100644", "100644", *hashes, "M"] for path, hashes in profile["blobs"].items()):
        return None
    if delta[inventory["path"]][:2] != ["100644", "100644"]:
        return None
    before = json_object(git_blob(repo, base, inventory["path"]))
    after = json_object(git_blob(repo, tree, inventory["path"]))
    key = inventory["key"]
    if (before.get(key) != inventory["before"]
            or after != {**before, key: inventory["after"]}):
        return None
    return profile


def validate_profile_result(profile, operations, junit):
    """Require the complete, successful ordered wire trace and one passed node."""
    expected = [["discovery", 200], *[["schedule", *page, 200] for page in profile["schedule"]["pages"]]]
    if operations != {"requests": expected, "refused": 0}:
        raise ValueError("release profile observed a missing, failed or unexpected operation")
    if junit_nodes(junit) != profile["nodes"]:
        raise ValueError("release profile did not execute its exact node selection")


def profile_site_packages():
    """Locate only the pinned virtual environment without Python site initialization."""
    prefix = Path(sys.executable).absolute().parent.parent
    if not sys.flags.isolated or not sys.flags.no_site or not (prefix / "pyvenv.cfg").is_file():
        raise ValueError("the profile requires isolated Python without site initialization")
    site = prefix / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
    if not site.is_dir() or not site.resolve().is_relative_to(prefix.resolve()):
        raise ValueError("the profile virtual environment has no local package directory")
    return site
