"""Check independent reviewer identity, subject, sequence and applicable budgets."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
import re

from scripts.train_handoff_core import EvidenceError
from scripts.validate_review_result import validate_review


MODELS = {"spark": "gpt-6.2-sol", "closure": "gpt-6.2-sol", "astra": "gpt-6.3-astra"}


def _review_time(value: str) -> datetime:
    try:
        value = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise EvidenceError("invalid review timestamp") from exc
    if value.tzinfo is None:
        raise EvidenceError("review timestamp has no timezone")
    return value


def _metadata(attempt: dict, role: str) -> tuple[datetime, datetime]:
    if MODELS.get(role) != attempt.get("model") or role not in MODELS:
        raise EvidenceError("incorrect reviewer model for role")
    if role != "astra" and attempt.get("reasoning") != "low":
        raise EvidenceError("incorrect Spark invocation mode")
    cli = attempt.get("cli")
    if not isinstance(cli, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", cli):
        raise EvidenceError("missing reviewer CLI version")
    if tuple(map(int, cli.split("."))) < (0, 155, 0):
        raise EvidenceError("unsupported reviewer CLI version")
    if attempt.get("independent") is not True or not attempt.get("session"):
        raise EvidenceError("missing independent review session")
    target = attempt.get("target")
    if not isinstance(target, str) or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", target):
        raise EvidenceError("missing reviewed object fingerprint")
    start, finish = (_review_time(attempt.get(field)) for field in ("started", "finished"))
    if start > finish:
        raise EvidenceError("review finished before it started")
    if any(type(attempt.get(key)) is not int for key in ("exit", "validator_exit")):
        raise EvidenceError("missing review process or validator exit")
    return start, finish


def _findings(attempt: dict, role: str) -> list | None:
    result = attempt.get("result")
    valid_reads = True
    if role != "astra":
        if not isinstance(result, dict) or set(result) != {"files_read", "findings"}:
            raise EvidenceError("Spark has no valid files_read and findings")
        files_read = result["files_read"]
        files = attempt.get("files")
        valid_reads = (isinstance(files, list) and bool(files) and isinstance(files_read, list) and bool(files_read)
                       and all(isinstance(path, str) and path in files for path in files_read)
                       and len(files_read) == len(set(files_read)))
        if not valid_reads and role == "closure":
            raise EvidenceError("Spark files_read differs from supplied files")
        result = {"findings": result["findings"]}
    try:
        findings = validate_review(result, strict_severity=True)["findings"]
    except ValueError as exc:
        raise EvidenceError("invalid reviewer findings") from exc
    return findings if valid_reads else None


def check_review_history(kind: str, attempts: list[dict], subject: dict, *, retained_target: str | None = None) -> list:
    canonical = {"architecture": "prd", "prd": "prd"}
    kind = canonical.get(kind, kind)
    sequence = Counter()
    valid = Counter()
    failed_astra = 0
    sessions = set()
    scouts = {}
    strong = {}
    closure = {}
    last_start = None
    last_astra_finish = None
    role_finished = {}
    for attempt in attempts:
        role = attempt.get("role")
        attempt_kind = attempt.get("kind")
        if canonical.get(attempt_kind, attempt_kind) != kind:
            raise EvidenceError("review attempt belongs to a different gate")
        sequence[role] += 1
        if type(attempt.get("ordinal")) is not int or attempt["ordinal"] != sequence[role]:
            raise EvidenceError("review attempt sequence is incomplete or conflicting")
        if role == "spark" and sequence[role] > 3:
            raise EvidenceError("pre-gate Spark budget exhausted")
        start, finish = _metadata(attempt, role)
        accepted = _review_time(attempt["accepted_at"]) if attempt.get("accepted_at") else finish
        if accepted < finish:
            raise EvidenceError("review acceptance predates the model exit")
        if role in role_finished and role_finished[role] > start:
            raise EvidenceError("review retry began before the prior validator finished")
        role_finished[role] = accepted
        target = attempt["target"]
        files = attempt.get("files")
        if target == subject["target"] and files != subject["files"]:
            raise EvidenceError("reviewed object files do not match the subject")
        if role == "astra" and (target not in scouts or scouts[target] > start):
            exception = subject.get("spark_exception")
            exhausted = sequence["spark"] == 3 and role_finished["spark"] <= start
            if not (sequence["astra"] > 1 and exhausted and isinstance(exception, str) and exception.strip()):
                raise EvidenceError("Astra lacks preceding Spark for the reviewed object")
        if last_start is not None and start < last_start:
            raise EvidenceError("review journal is out of chronological order")
        last_start = start
        if attempt["session"] in sessions:
            raise EvidenceError("duplicate independent review session")
        sessions.add(attempt["session"])
        if role == "astra" and failed_astra >= 3:
            raise EvidenceError("Astra infrastructure budget exhausted")
        if role == "closure" and (valid["astra"] != 2 or failed_astra >= 3
                                   or last_astra_finish > start):
            raise EvidenceError("closure requires two finished valid Astra verdicts")
        if attempt["exit"] or attempt["validator_exit"]:
            failed_astra += int(role == "astra")
            continue
        findings = _findings(attempt, role)
        if findings is None:
            continue
        valid[role] += 1
        if role == "spark":
            scouts[target] = accepted
        elif role == "astra":
            if valid[role] > 2:
                raise EvidenceError("Astra valid verdict budget exceeded")
            strong.setdefault(target, []).extend(findings)
            last_astra_finish = accepted
        else:
            closure.setdefault(target, []).extend(findings)
    if failed_astra >= 3:
        raise EvidenceError("Astra infrastructure budget exhausted")
    target = subject["target"]
    if retained_target and kind != "committed" and retained_target in strong and target in closure:
        if valid["astra"] != 2 or any(finding["severity"] in ("critical", "high") for finding in closure[target]):
            raise EvidenceError("retained Astra verdict lacks closure on the current subject")
        return [*strong[retained_target], *closure[target]]
    if target not in strong:
        raise EvidenceError("missing valid Astra verdict for the reviewed object")
    return [*strong[target], *closure.get(target, [])]
