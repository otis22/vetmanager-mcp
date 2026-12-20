"""Validate the existing test-run formats without executing their producers."""

from __future__ import annotations

import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from scripts.check_stage424_postgres_results import validate_results
from scripts.offline_gate_manifest import inventory, junit_nodes, validate_record
from scripts.real_group_gate import configured_manifest, manifest_hash, validate_aggregate, validate_manifest, validate_shard
from scripts.train_handoff_core import ArtifactStore, EvidenceError


def require_success(results: dict, *steps: str) -> None:
    if not isinstance(results, dict):
        raise EvidenceError("missing producer exit codes")
    for step in steps:
        code = results.get(step)
        if type(code) is not int or code != 0:
            raise EvidenceError(f"missing or unsuccessful {step} exit")


def check_junit(junit: Path, expected: list[str]) -> int:
    try:
        files = {node.split("::", 1)[0] for node in expected}
        observed = junit_nodes(junit, files)
    except (ValueError, TypeError, AttributeError) as exc:
        raise EvidenceError("invalid or incomplete JUnit result") from exc
    if sorted(observed) != sorted(expected):
        raise EvidenceError("JUnit node mismatch")
    return len(observed)


def check_coverage(path: Path | None) -> None:
    try:
        if path is None:
            raise ValueError("missing coverage")
        coverage = ET.parse(path).getroot()
        lines = list(coverage.iter("line"))
        if coverage.tag != "coverage" or int(coverage.get("lines-valid", "0")) <= 0 or not lines:
            raise ValueError("incomplete coverage")
        if any(int(line.attrib["number"]) < 1 or int(line.attrib["hits"]) < 0 for line in lines):
            raise ValueError("invalid covered line")
    except (OSError, ValueError, KeyError, ET.ParseError) as exc:
        raise EvidenceError("missing, invalid or incomplete coverage XML") from exc


def check_offline(contour: str, expected_inventory: dict, manifest: dict, junit: Path,
                  fingerprint: str, *, coverage: Path | None = None,
                  summary: dict | None = None, cleanup: Path | None = None) -> int:
    if type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1:
        raise EvidenceError("wrong offline manifest schema")
    if contour not in ("default", "postgres") or manifest.get("contour") != contour:
        raise EvidenceError("wrong offline manifest contour")
    nodes = manifest.get("nodes")
    if not isinstance(nodes, list) or not nodes or any(not isinstance(node, str) or "::" not in node for node in nodes):
        raise EvidenceError("missing or malformed offline manifest nodes")
    if inventory(nodes) != expected_inventory:
        raise EvidenceError("offline node inventory mismatch")
    try:
        validate_record(manifest, expected_nodes=nodes, current_fingerprint=fingerprint)
    except ValueError as exc:
        raise EvidenceError(str(exc)) from exc
    count = check_junit(junit, nodes)
    if contour == "default":
        check_coverage(coverage)
    else:
        if summary is None or cleanup is None or not cleanup.is_file() or not cleanup.stat().st_size:
            raise EvidenceError("missing PostgreSQL cleanup")
        require_success(summary.get("results"), "postgres", "cleanup")
        try:
            validate_results(junit)
        except (OSError, ValueError, ET.ParseError) as exc:
            raise EvidenceError("mandatory PostgreSQL result is incomplete") from exc
    return count


def _validate_real_collection(store: ArtifactStore, hashes: dict, path: str, manifest: dict) -> None:
    raw = store.read(path, hashes.get(path)).decode()
    nodes = [line.strip() for line in raw.splitlines() if line.startswith("tests/") and "::" in line]
    try:
        validate_manifest(manifest, nodes)
    except ValueError as exc:
        raise EvidenceError("real collection differs from the original manifest") from exc


def _real_attempts(store: ArtifactStore, hashes: dict, path: str, selected: dict, required_group: str | None) -> dict:
    lines = store.read(path, hashes.get(path)).splitlines()
    root = Path(path).parent
    latest = {}
    for line in lines:
        try:
            item = json.loads(line)
            if not isinstance(item, dict) or set(item) != {"group", "directory"}:
                raise ValueError("unexpected attempt fields")
            group, directory = item["group"], item["directory"]
            if group not in selected["groups"] or not re.fullmatch(rf"{re.escape(group)}-[0-9a-f]{{12}}", directory):
                raise ValueError("unexpected group or directory")
        except (ValueError, KeyError, TypeError) as exc:
            raise EvidenceError("invalid real attempt index") from exc
        latest[group] = directory
    groups = {required_group} if required_group is not None else set(latest)
    if not groups or not groups <= latest.keys():
        raise EvidenceError("missing latest real attempt")
    attempts = {}
    for group in sorted(groups):
        directory = root / latest[group]
        shard_path = (directory / "shard.json").as_posix()
        children = [(directory / name).as_posix() for name in
                    ("summary.json", "cleanup.log", f"{group}.xml", f"{group}.outcome.json")]
        if any(name not in hashes for name in [shard_path, *children]):
            raise EvidenceError("missing authenticated latest real attempt files")
        shard = store.json(shard_path, hashes[shard_path])
        if shard.get("group") != group:
            raise EvidenceError("latest real attempt shard disagrees with index")
        for entry in children:
            store.read(entry, hashes[entry])
        attempts[group] = [{**shard, "evidence_dir": str(store.path(shard_path).parent)}]
    return attempts


def _check_aggregate_summary(store, hashes, aggregate, selected, excluded, attempts) -> None:
    record = store.json(aggregate, hashes.get(aggregate))
    if record.get("not_configured") != excluded:
        raise EvidenceError("real auth exclusions differ from the current configuration")
    groups = record.get("groups")
    if record.get("status") != "passed" or not isinstance(groups, dict) or set(groups) != set(selected["groups"]):
        raise EvidenceError("incomplete real aggregate")
    for group, attempt in attempts.items():
        shard = attempt[-1]
        directory = Path(shard["evidence_dir"])
        outcome = (directory / f"{group}.outcome.json").relative_to(store.root).as_posix()
        expected = {
            "evidence_dir": str(directory), "nodes": shard["nodes"], "test_exit": 0, "cleanup_exit": 0,
            "runtime_fingerprint": shard["runtime_fingerprint"], "test_fingerprint": shard["test_fingerprint"],
            "outcome": store.json(outcome, hashes[outcome])["counts"],
        }
        if groups[group] != expected:
            raise EvidenceError("real aggregate points to a different attempt or results")


def check_real(store: ArtifactStore, hashes: dict, manifest: dict, expected: dict, auth: dict,
               aggregate: str | None, *, attempts_path: str = "attempts.jsonl",
               collection_path: str = "collection.log", required_group: str | None = None) -> int:
    if Path(attempts_path).name != "attempts.jsonl":
        raise EvidenceError("wrong real attempt index filename")
    _validate_real_collection(store, hashes, collection_path, manifest)
    try:
        selected, excluded = configured_manifest(manifest, auth)
    except ValueError as exc:
        raise EvidenceError("invalid real auth selection") from exc
    if set(expected) != set(selected["groups"]) or any(
        any(not group.get(field) for field in ("runtime_fingerprint", "test_fingerprint", "dependency_fingerprint",
                                               "contour_identity", "image_id"))
        or group.get("manifest_hash") != manifest_hash(selected) for group in expected.values()
    ):
        raise EvidenceError("incomplete current real inputs")
    attempts = _real_attempts(store, hashes, attempts_path, selected, required_group)
    evidence_root = store.path(attempts_path).parent
    try:
        if required_group is None:
            validate_aggregate(selected, attempts, evidence_root, expected)
        else:
            attempt = attempts[required_group][-1]
            validate_shard(selected, attempt, attempt["evidence_dir"], expected[required_group])
    except (ValueError, KeyError) as exc:
        cause = str(exc)
        reasons = ("test or cleanup failed", "cleanup evidence missing or failed", "stale runtime_fingerprint",
                   "stale or future shard", "incomplete aggregate", "JUnit/manifest node mismatch")
        safe = cause if cause in reasons else "invalid shard, result or cleanup evidence"
        raise EvidenceError(f"real result rejected: {safe}") from exc
    if required_group is not None:
        return len(selected["groups"][required_group])
    if aggregate is None:
        raise EvidenceError("missing exact real aggregate selection")
    _check_aggregate_summary(store, hashes, aggregate, selected, excluded, attempts)
    return sum(map(len, selected["groups"].values()))
