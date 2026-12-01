#!/usr/bin/env python3
"""Offline triage helper for agent feedback reports."""

from __future__ import annotations

import argparse
import asyncio
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastmcp.exceptions import ToolError
from sqlalchemy import case, delete, func, select, update

from agent_feedback_service import (
    KB_AGENT_STATUSES,
    PRIVACY_REDACTIONS,
    REDACTION_VERSION,
    sanitize_text,
    sanitize_text_with_metadata,
    validate_agent_playbook,
    validate_match_rules_json,
)
from storage import get_session_factory
from storage_models import (
    AgentFeedbackReport,
    FEEDBACK_SOURCES,
    FEEDBACK_STATUS_LINKED,
    FEEDBACK_STATUSES,
    KNOWN_ISSUE_STATUSES,
    KnownIssue,
    KnownIssueMatchEvent,
    KnownIssueNoMatchTrace,
)
from tool_access_registry import TOOL_REQUIRED_SCOPES


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _row_summary(
    report: AgentFeedbackReport,
    *,
    known_issue_id: int | None = None,
    known_issue_status: str | None = None,
) -> str:
    known_issue_text = ""
    if known_issue_id is not None:
        known_issue_text = f" known_issue=#{known_issue_id}/{known_issue_status or 'unknown'}"
    return (
        f"#{report.id} [{report.status}] source={report.source} {report.severity}/{report.category} "
        f"tool={report.related_tool or '-'} fingerprint={report.error_fingerprint_hash or '-'} "
        f"possible_pii={str(report.possible_pii).lower()}{known_issue_text} "
        f"summary={sanitize_text(report.summary, limit=240) or '-'}"
    )


async def _recent(args: argparse.Namespace) -> None:
    async with get_session_factory()() as session:
        rows = (
            await session.execute(
                select(AgentFeedbackReport, KnownIssue.id, KnownIssue.status)
                .outerjoin(KnownIssue, KnownIssue.id == AgentFeedbackReport.known_issue_id)
                .where(AgentFeedbackReport.source == getattr(args, "source", None) if getattr(args, "source", None) else True)
                .order_by(AgentFeedbackReport.created_at.desc(), AgentFeedbackReport.id.desc())
                .limit(args.limit)
            )
        ).all()
    for report, known_issue_id, known_issue_status in rows:
        print(_row_summary(
            report,
            known_issue_id=known_issue_id,
            known_issue_status=known_issue_status,
        ))


async def _group(args: argparse.Namespace) -> None:
    async with get_session_factory()() as session:
        rows = (
            await session.execute(
                select(AgentFeedbackReport)
                .order_by(AgentFeedbackReport.created_at.desc(), AgentFeedbackReport.id.desc())
                .limit(args.limit)
            )
        ).scalars().all()
    groups: dict[tuple[str | None, str | None], list[AgentFeedbackReport]] = defaultdict(list)
    for report in rows:
        groups[(report.related_tool, report.error_fingerprint_hash)].append(report)
    for (tool, fingerprint), reports in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0][0] or "")):
        print(f"{len(reports):>4} tool={tool or '-'} fingerprint={fingerprint or '-'} latest=#{reports[0].id}")


def _load_json_file(path: str | None) -> dict[str, Any] | None:
    if not path:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _safe_optional_text(value: str | None, *, limit: int) -> str | None:
    return sanitize_text(value, limit=limit) if value else None


def _arg_provided(args: argparse.Namespace, name: str) -> bool:
    return hasattr(args, name)


def _arg_has_value(args: argparse.Namespace, name: str) -> bool:
    return _arg_provided(args, name) and getattr(args, name) not in (None, "")


def _sanitize_json_value(value: Any) -> Any:
    if isinstance(value, str):
        return sanitize_text(value, limit=1000) or ""
    if isinstance(value, list):
        return [_sanitize_json_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _sanitize_json_value(item) for key, item in value.items() if isinstance(key, str)}
    return value


def _safe_json_payload(data: dict[str, Any] | None, *, limit: int) -> str | None:
    if data is None:
        return None
    return json.dumps(_sanitize_json_value(data), ensure_ascii=True, sort_keys=True)[:limit]


def _normalize_related_tool(value: str | None) -> str | None:
    if value is None:
        return None
    tool_name = sanitize_text(value, limit=128)
    return tool_name or None


def _validate_related_tool(value: str | None) -> str | None:
    tool_name = _normalize_related_tool(value)
    if tool_name is None:
        return None
    if tool_name not in TOOL_REQUIRED_SCOPES:
        raise SystemExit(
            f"Unknown related_tool {tool_name!r}. Use a registered tool name or an empty value for NULL."
        )
    return tool_name


async def _promote(args: argparse.Namespace) -> None:
    playbook = _load_json_file(args.playbook_json)
    playbook_json = _safe_json_payload(playbook, limit=8000)
    if playbook_json and validate_agent_playbook(playbook_json) is None:
        raise SystemExit("Invalid agent playbook JSON.")
    match_rules = _load_json_file(args.match_rules_json)
    match_rules_json = _safe_json_payload(match_rules, limit=8000)
    if match_rules_json and validate_match_rules_json(match_rules_json, strict_tool_names=True) is None:
        raise SystemExit("Invalid match rules JSON.")
    async with get_session_factory()() as session:
        report = await session.get(AgentFeedbackReport, args.report_id)
        if report is None:
            raise SystemExit(f"Report not found: {args.report_id}")
        related_tool_arg = getattr(args, "related_tool", None)
        related_tool = _validate_related_tool(
            report.related_tool if related_tool_arg is None else related_tool_arg
        )
        now = _now()
        issue = KnownIssue(
            status=args.status,
            category=report.category,
            severity=report.severity,
            title=sanitize_text(args.title or report.summary, limit=240, required=True) or "",
            related_tool=related_tool,
            error_fingerprint_hash=report.error_fingerprint_hash,
            match_rules_json=match_rules_json,
            agent_playbook_json=playbook_json,
            public_summary=_safe_optional_text(args.public_summary, limit=2000),
            workaround=_safe_optional_text(args.workaround, limit=4000),
            report_count=1,
            first_seen_at=report.created_at or now,
            last_seen_at=now,
        )
        session.add(issue)
        await session.flush()
        report.known_issue_id = issue.id
        report.status = FEEDBACK_STATUS_LINKED
        await session.commit()
        print(f"created known_issue #{issue.id} from report #{report.id}")


async def _set_playbook(args: argparse.Namespace) -> None:
    """Этап 294.4: починить playbook у существующей проблемы.

    До этого правки playbook не было вовсе: `promote --playbook-json` заводит
    новую проблему, `mark` меняет статус. Когда 04.09.2026 понадобилось заменить
    одно устаревшее имя инструмента в playbook проблемы #11, пришлось писать
    разовый скрипт и выполнять его внутри боевого контейнера. Runbook требует
    playbook у каждой привязанной проблемы и не давал способа его исправить.

    Валидация та же, что на записи в `promote`: невалидный playbook не заменит
    рабочий и не заменит собой отсутствующий.
    """
    playbook = _load_json_file(args.playbook_json)
    playbook_json = _safe_json_payload(playbook, limit=8000)
    if not playbook_json:
        raise SystemExit("Playbook JSON is required.")
    if validate_agent_playbook(playbook_json) is None:
        raise SystemExit("Invalid agent playbook JSON — refusing to write.")
    async with get_session_factory()() as session:
        issue = await session.get(KnownIssue, args.known_issue_id)
        if issue is None:
            raise SystemExit(f"Known issue not found: {args.known_issue_id}")
        was_reachable = validate_agent_playbook(issue.agent_playbook_json) is not None
        issue.agent_playbook_json = playbook_json
        await session.commit()
        print(
            f"known_issue #{issue.id} playbook updated "
            f"(was_reachable={was_reachable} now_reachable=True)"
        )


async def _set_match_rules(args: argparse.Namespace) -> None:
    """Этап 305.3: починить правила у существующей проблемы.

    До этого правки правил не было вовсе: `promote --match-rules-json` задаёт их
    при создании, `set-playbook` правит playbook. Ровно та же дыра, которую этап
    294.4 закрыл для playbook, — и она осталась открытой для правил, из-за чего
    одиннадцать живущих на проде правил менялись бы разовым скриптом внутри
    боевого контейнера.

    Валидация та же, что на записи в `promote`: невалидные правила не заменят
    рабочие и не заменят собой отсутствующие.
    """
    rules = _load_json_file(args.match_rules_json)
    match_rules_json = _safe_json_payload(rules, limit=8000)
    if not match_rules_json:
        raise SystemExit("Match rules JSON is required.")
    if validate_match_rules_json(match_rules_json, strict_tool_names=True) is None:
        raise SystemExit("Invalid match rules JSON — refusing to write.")
    async with get_session_factory()() as session:
        issue = await session.get(KnownIssue, args.known_issue_id)
        if issue is None:
            raise SystemExit(f"Known issue not found: {args.known_issue_id}")
        had_rules = issue.match_rules_json is not None
        issue.match_rules_json = match_rules_json
        await session.commit()
        print(
            f"known_issue #{issue.id} match rules updated (had_rules={had_rules})"
        )


async def _validate_known_issue_config(args: argparse.Namespace) -> None:
    """Validate versioned rules/playbook without opening a DB session."""
    rules = _load_json_file(args.match_rules_json)
    rules_json = _safe_json_payload(rules, limit=8000)
    if not rules_json or validate_match_rules_json(
        rules_json, strict_tool_names=True
    ) is None:
        raise SystemExit("Invalid match rules JSON.")
    playbook = _load_json_file(args.playbook_json)
    playbook_json = _safe_json_payload(playbook, limit=8000)
    if not playbook_json or validate_agent_playbook(playbook_json) is None:
        raise SystemExit("Invalid agent playbook JSON.")
    print("known issue config valid")


async def _show_known_issue_config(args: argparse.Namespace) -> None:
    """Print the reversible configuration of one issue without report text."""
    async with get_session_factory()() as session:
        issue = await session.get(KnownIssue, args.known_issue_id)
        if issue is None:
            raise SystemExit(f"Known issue not found: {args.known_issue_id}")
        payload = {
            "id": issue.id,
            "status": issue.status,
            "title": issue.title,
            "related_tool": issue.related_tool,
            "error_fingerprint_hash": issue.error_fingerprint_hash,
            "match_rules_json": (
                json.loads(issue.match_rules_json) if issue.match_rules_json else None
            ),
            "agent_playbook_json": (
                json.loads(issue.agent_playbook_json) if issue.agent_playbook_json else None
            ),
        }
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))


async def _show_feedback_fingerprint(args: argparse.Namespace) -> None:
    """Print only the report identity/link/fingerprint needed by migrations."""
    async with get_session_factory()() as session:
        report = await session.get(AgentFeedbackReport, args.report_id)
        if report is None:
            raise SystemExit(f"Report not found: {args.report_id}")
        payload = {
            "id": report.id,
            "known_issue_id": report.known_issue_id,
            "error_fingerprint_hash": report.error_fingerprint_hash,
        }
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))


async def _restore_known_issue_config(args: argparse.Namespace) -> None:
    """Restore the reversible fields emitted by show-known-issue-config."""
    data = _load_json_file(args.config_json)
    if not isinstance(data, dict) or data.get("id") != args.known_issue_id:
        raise SystemExit("Config JSON does not belong to the requested known issue.")
    status = data.get("status")
    if status not in KNOWN_ISSUE_STATUSES:
        raise SystemExit("Config JSON has an invalid known issue status.")
    title = sanitize_text(data.get("title"), limit=240, required=True) or ""
    related_tool = _validate_related_tool(data.get("related_tool"))
    fingerprint = data.get("error_fingerprint_hash")
    if fingerprint is not None and (
        not isinstance(fingerprint, str) or not fingerprint or len(fingerprint) > 96
    ):
        raise SystemExit("Config JSON has an invalid fingerprint.")
    rules = data.get("match_rules_json")
    rules_json = _safe_json_payload(rules, limit=8000)
    if rules is not None and validate_match_rules_json(
        rules_json, strict_tool_names=True
    ) is None:
        raise SystemExit("Config JSON has invalid match rules.")
    playbook = data.get("agent_playbook_json")
    playbook_json = _safe_json_payload(playbook, limit=8000)
    if playbook is not None and validate_agent_playbook(playbook_json) is None:
        raise SystemExit("Config JSON has an invalid agent playbook.")

    async with get_session_factory()() as session:
        issue = await session.get(KnownIssue, args.known_issue_id)
        if issue is None:
            raise SystemExit(f"Known issue not found: {args.known_issue_id}")
        issue.status = status
        issue.title = title
        issue.related_tool = related_tool
        issue.error_fingerprint_hash = fingerprint
        issue.match_rules_json = rules_json
        issue.agent_playbook_json = playbook_json
        issue.updated_at = _now()
        await session.commit()
    print(f"known_issue #{issue.id} config restored")


async def _move_fingerprint(args: argparse.Namespace) -> None:
    """Atomically move one verified failure fingerprint to another issue."""
    if args.source_id == args.target_id:
        raise SystemExit("Source and target known issue must differ.")
    expected = getattr(args, "expected_fingerprint", None)
    if expected is not None and (
        not isinstance(expected, str) or not expected or len(expected) > 96
    ):
        raise SystemExit("Expected fingerprint is invalid.")
    async with get_session_factory()() as session:
        source = await session.get(KnownIssue, args.source_id)
        target = await session.get(KnownIssue, args.target_id)
        if source is None:
            raise SystemExit(f"Known issue not found: {args.source_id}")
        if target is None:
            raise SystemExit(f"Known issue not found: {args.target_id}")
        fingerprint = source.error_fingerprint_hash
        if not fingerprint:
            if expected and target.error_fingerprint_hash == expected:
                print(f"fingerprint already moved known_issue #{source.id} -> #{target.id}")
                return
            if target.error_fingerprint_hash:
                raise SystemExit("Target does not carry the expected fingerprint.")
            raise SystemExit(f"Known issue #{source.id} has no fingerprint to move.")
        if expected and fingerprint != expected:
            raise SystemExit("Source does not carry the expected fingerprint.")
        if target.error_fingerprint_hash not in (None, fingerprint):
            raise SystemExit("Source and target have different fingerprints; nothing changed.")
        target.error_fingerprint_hash = fingerprint
        source.error_fingerprint_hash = None
        now = _now()
        source.updated_at = now
        target.updated_at = now
        await session.commit()
    print(f"fingerprint moved known_issue #{source.id} -> #{target.id}")


async def _set_related_tool(args: argparse.Namespace) -> None:
    """Stage 312: replace the search-key tool name of an existing known issue."""
    related_tool = _validate_related_tool(args.related_tool)
    async with get_session_factory()() as session:
        issue = await session.get(KnownIssue, args.known_issue_id)
        if issue is None:
            raise SystemExit(f"Known issue not found: {args.known_issue_id}")
        before = issue.related_tool
        issue.related_tool = related_tool
        await session.commit()
        print(
            f"known_issue #{issue.id} related_tool updated "
            f"({before or '-'} -> {related_tool or '-'})"
        )


async def _mark(args: argparse.Namespace) -> None:
    async with get_session_factory()() as session:
        issue = await session.get(KnownIssue, args.known_issue_id)
        if issue is None:
            raise SystemExit(f"Known issue not found: {args.known_issue_id}")
        issue.status = args.status
        await session.commit()
        print(f"known_issue #{issue.id} status={issue.status}")


async def _mark_report(args: argparse.Namespace) -> None:
    """Set the lifecycle status of feedback reports (stage 261).

    `link` and `resolve-report` both end at `linked`, so a report that is not
    a defect at all had no way out of `new` — and the count of unread feedback
    could never return to zero, which is what made it easy to ignore.
    """
    if args.status not in FEEDBACK_STATUSES:
        raise SystemExit(
            f"Invalid report status: {args.status!r}. Allowed: {', '.join(FEEDBACK_STATUSES)}"
        )
    async with get_session_factory()() as session:
        for report_id in args.report_ids:
            report = await session.get(AgentFeedbackReport, report_id)
            if report is None:
                raise SystemExit(f"Report not found: {report_id}")
            report.status = args.status
            print(f"report #{report.id} status={report.status}")
        await session.commit()


async def _resolve_report(args: argparse.Namespace) -> None:
    """Link a feedback report to a fixed/verified known issue.

    Fixed is represented on `known_issues.status`; feedback reports keep their
    lifecycle status as `linked` to avoid a schema migration and preserve the
    existing retention semantics.
    """
    if args.status not in KNOWN_ISSUE_STATUSES:
        raise SystemExit(
            f"Invalid known issue status: {args.status}. "
            f"Allowed: {', '.join(KNOWN_ISSUE_STATUSES)}"
        )
    async with get_session_factory()() as session:
        report = await session.get(AgentFeedbackReport, args.report_id)
        if report is None:
            raise SystemExit(f"Report not found: {args.report_id}")

        issue: KnownIssue | None = None
        if report.known_issue_id is not None:
            issue = await session.get(KnownIssue, report.known_issue_id)

        now = _now()
        title_source = getattr(args, "title", "") or (report.summary if issue is None else issue.title)
        try:
            title = sanitize_text(title_source, limit=240, required=True) or ""
            public_summary = (
                _safe_optional_text(args.public_summary, limit=2000)
                if _arg_has_value(args, "public_summary")
                else None
            )
            workaround = (
                _safe_optional_text(args.workaround, limit=4000)
                if _arg_has_value(args, "workaround")
                else None
            )
        except ToolError as exc:
            raise SystemExit(str(exc)) from exc

        if issue is None:
            issue = KnownIssue(
                status=args.status,
                category=report.category,
                severity=report.severity,
                title=title,
                related_tool=report.related_tool,
                error_fingerprint_hash=report.error_fingerprint_hash,
                public_summary=public_summary,
                workaround=workaround,
                report_count=1,
                first_seen_at=report.created_at or now,
                last_seen_at=now,
            )
            session.add(issue)
            await session.flush()
            report.known_issue_id = issue.id
        else:
            issue.status = args.status
            if _arg_has_value(args, "title"):
                issue.title = title
            if _arg_has_value(args, "public_summary"):
                issue.public_summary = public_summary
            if _arg_has_value(args, "workaround"):
                issue.workaround = workaround
            issue.last_seen_at = now

        report.status = FEEDBACK_STATUS_LINKED
        await session.commit()
        print(f"report #{report.id} linked known_issue #{issue.id} status={issue.status}")


async def _reply_to_report(args: argparse.Namespace) -> None:
    try:
        reply = sanitize_text(Path(args.reply_file).read_text(encoding="utf-8"), limit=2000, required=True)
    except (OSError, UnicodeError, ToolError):
        raise SystemExit("Unable to read or sanitize feedback reply.") from None
    report = AgentFeedbackReport
    async with get_session_factory()() as session:
        result = await session.execute(update(report).where(
            report.id == args.report_id, report.account_id.is_not(None),
        ).values(reply=reply))
        if result.rowcount != 1:
            raise SystemExit("No feedback report with an owner.")
        await session.commit()
    print("Feedback reply saved.")


async def _export(args: argparse.Namespace) -> None:
    async with get_session_factory()() as session:
        rows = (
            await session.execute(
                select(AgentFeedbackReport)
                .order_by(AgentFeedbackReport.created_at.desc(), AgentFeedbackReport.id.desc())
                .limit(args.limit)
            )
        ).scalars().all()
    groups: dict[tuple[str | None, str | None], list[AgentFeedbackReport]] = defaultdict(list)
    for report in rows:
        groups[(report.related_tool, report.error_fingerprint_hash)].append(report)
    print("# Agent Feedback Triage\n")
    for (tool, fingerprint), reports in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0][0] or "")):
        print(f"## {tool or 'unknown tool'} / {fingerprint or 'no fingerprint'}")
        print(f"- count: {len(reports)}")
        print(f"- latest_report_id: {reports[0].id}")
        print(f"- possible_pii: {str(any(report.possible_pii for report in reports)).lower()}")
        print(f"- sample_summary: {reports[0].summary}\n")


async def _retention(args: argparse.Namespace) -> None:
    cutoff = _now() - timedelta(days=args.days)
    async with get_session_factory()() as session:
        result = await session.execute(
            delete(AgentFeedbackReport)
            .where(AgentFeedbackReport.status.in_(("ignored", "linked", "triaged")))
            .where(AgentFeedbackReport.created_at < cutoff)
        )
        trace_result = await session.execute(
            delete(KnownIssueNoMatchTrace).where(KnownIssueNoMatchTrace.created_at < cutoff)
        )
        await session.commit()
    print(f"deleted_reports={result.rowcount or 0} deleted_no_match_traces={trace_result.rowcount or 0}")


async def _no_match_traces(args: argparse.Namespace) -> None:
    """Show rule-authoring aggregates without exposing possible-PII text."""
    cutoff = _now() - timedelta(days=args.days)
    async with get_session_factory()() as session:
        safe_rows = (await session.execute(
            select(
                KnownIssueNoMatchTrace.related_tool,
                KnownIssueNoMatchTrace.normalized_error_text,
                func.count().label("count"),
            )
            .where(KnownIssueNoMatchTrace.created_at >= cutoff)
            .where(KnownIssueNoMatchTrace.possible_pii.is_(False))
            .group_by(KnownIssueNoMatchTrace.related_tool, KnownIssueNoMatchTrace.normalized_error_text)
            .order_by(func.count().desc(), KnownIssueNoMatchTrace.related_tool.asc())
            .limit(args.limit)
        )).all()
        pii_count = await session.scalar(
            select(func.count()).select_from(KnownIssueNoMatchTrace)
            .where(KnownIssueNoMatchTrace.created_at >= cutoff)
            .where(KnownIssueNoMatchTrace.possible_pii.is_(True))
        )
    print("| tool | normalized_error_text | count |")
    print("|---|---|---:|")
    for row in safe_rows:
        print(f"| {row.related_tool} | {row.normalized_error_text} | {row.count} |")
    print(f"possible_pii_rows={int(pii_count or 0)}")


async def _match_events_cleanup(args: argparse.Namespace) -> None:
    """Stage 151: drop match events older than --days (default 90), strict <."""
    cutoff = _now() - timedelta(days=args.days)
    async with get_session_factory()() as session:
        result = await session.execute(
            delete(KnownIssueMatchEvent).where(KnownIssueMatchEvent.created_at < cutoff)
        )
        await session.commit()
    print(f"deleted_match_events={result.rowcount or 0}")


async def _match_events_stats(args: argparse.Namespace) -> None:
    """Stage 151: top-K (issue, source) groupings over the last --days window.

    Note: distinct_accounts uses COUNT(DISTINCT account_id) which SQL-skips NULL.
    Anonymous-token paths show up via distinct_tokens; if both are zero but
    events>0, the path is fully anonymous — interpret events as the only signal.
    """
    cutoff = _now() - timedelta(days=args.days)
    query = (
        select(
            KnownIssueMatchEvent.known_issue_id,
            KnownIssue.title,
            KnownIssueMatchEvent.source,
            func.count().label("events"),
            func.count(func.distinct(KnownIssueMatchEvent.account_id)).label("distinct_accounts"),
            func.count(func.distinct(KnownIssueMatchEvent.bearer_token_id)).label("distinct_tokens"),
        )
        .join(KnownIssue, KnownIssue.id == KnownIssueMatchEvent.known_issue_id)
        .where(KnownIssueMatchEvent.created_at >= cutoff)
        .group_by(KnownIssueMatchEvent.known_issue_id, KnownIssue.title, KnownIssueMatchEvent.source)
        .order_by(
            func.count().desc(),
            KnownIssueMatchEvent.known_issue_id.asc(),
            KnownIssueMatchEvent.source.asc(),
        )
        .limit(args.top)
    )
    async with get_session_factory()() as session:
        rows = (await session.execute(query)).all()
    print("| known_issue_id | title | source | events | distinct_accounts | distinct_tokens |")
    print("|---|---|---|---|---|---|")
    for row in rows:
        print(f"| {row.known_issue_id} | {row.title} | {row.source} | {row.events} | {row.distinct_accounts} | {row.distinct_tokens} |")


async def _unreachable_issues(args: argparse.Namespace) -> None:
    """Stage 261: issues an agent can never be told about, worst first.

    Active status, something to match on, and no written playbook — the agent
    hits the error, we recognise it, and say nothing. Sorted by how many
    reports each one has already collected, because that is the volume of
    people who hit it.
    """
    async with get_session_factory()() as session:
        issues = (
            await session.execute(
                select(KnownIssue).where(KnownIssue.status.in_(KB_AGENT_STATUSES))
            )
        ).scalars().all()
        report_counts = dict(
            (
                await session.execute(
                    select(AgentFeedbackReport.known_issue_id, func.count())
                    .where(AgentFeedbackReport.known_issue_id.is_not(None))
                    .group_by(AgentFeedbackReport.known_issue_id)
                )
            ).all()
        )

    # Этап 294: «playbook не написан» и «playbook отвергнут валидацией» — разные
    # поломки и разная работа. Проблема #11 два дня выглядела здесь так же, как
    # те, для которых ответ просто не сочинили, хотя её ответ был написан ещё в
    # июне и погас от переименования инструмента.
    rows = []
    for issue in issues:
        playbook_valid = validate_agent_playbook(issue.agent_playbook_json) is not None
        match_rules_valid = (
            issue.match_rules_json is None
            or validate_match_rules_json(issue.match_rules_json, strict_tool_names=True) is not None
        )
        unknown_related_tool = bool(
            issue.related_tool and issue.related_tool not in TOOL_REQUIRED_SCOPES
        )
        if playbook_valid and match_rules_valid and not unknown_related_tool:
            continue
        if playbook_valid:
            playbook_state = "ok"
        else:
            playbook_state = "rejected" if issue.agent_playbook_json else "missing"
        rows.append(
            (
                issue,
                int(report_counts.get(issue.id, 0)),
                playbook_state,
                match_rules_valid,
            )
        )
    # Отвергнутые — вперёд: там ответ уже есть и его надо починить, а не сочинить.
    rows.sort(key=lambda row: (row[2] != "rejected", -row[1], row[0].id))

    print("# Known issues the agent never sees")
    print()
    print("Active status, no valid agent playbook. Reports counts how many people already hit it.")
    print("injection=no means the issue cannot fire on a tool failure: its only key is a")
    print("fingerprint built from a report, and the runtime builds a different one (stage 283).")
    print("playbook_state=rejected means the answer exists but validation drops it —")
    print("check the runtime log for agent_playbook_rejected and its reason.")
    print()
    print("| id | status | severity | related_tool | reports | matchable | injection | playbook_state |")
    print("|---:|---|---|---|---:|---|---|---|")
    for issue, reports, playbook_state, match_rules_valid in rows:
        unknown_related_tool = bool(
            issue.related_tool and issue.related_tool not in TOOL_REQUIRED_SCOPES
        )
        matchable = "yes" if (issue.error_fingerprint_hash or issue.match_rules_json) else "no"
        if unknown_related_tool:
            matchable = "unknown related_tool"
        elif not match_rules_valid:
            matchable = "invalid match_rules"
        # Этап 283.2. Отпечаток проблемы приходит из отчёта, а инжекция считает
        # свой — из живого исключения, где `error_code` это имя класса, а формы
        # параметров нет вовсе. Эти два отпечатка не совпадают по построению,
        # поэтому при отказе инструмента проблему находит только написанное
        # человеком правило. `matchable=yes` без правил означает «найдётся при
        # ручном разборе», а не «дойдёт до агента».
        injection = "yes" if issue.match_rules_json else "no"
        if issue.match_rules_json and not match_rules_valid:
            injection = "invalid"
        print(
            f"| {issue.id} | {issue.status} | {issue.severity} | "
            f"{sanitize_text(issue.related_tool, limit=128) or '-'} | {reports} | "
            f"{matchable} | {injection} | {playbook_state} |"
        )
    if not rows:
        print("| - | - | - | - | - | - | - | - |")
    print()
    rejected = sum(1 for row in rows if row[2] == "rejected")
    print(f"total={len(rows)} rejected={rejected} missing={len(rows) - rejected}")


async def _match_effectiveness(args: argparse.Namespace) -> None:
    """Stage 191: aggregate-only known-issue matching diagnostics."""
    cutoff = _now() - timedelta(days=args.days)
    async with get_session_factory()() as session:
        report_rows = (
            await session.execute(
                select(
                    AgentFeedbackReport.source,
                    AgentFeedbackReport.status,
                    func.count().label("reports"),
                    func.sum(
                        case((AgentFeedbackReport.known_issue_id.is_not(None), 1), else_=0)
                    ).label("with_known_issue"),
                )
                .where(AgentFeedbackReport.created_at >= cutoff)
                .group_by(AgentFeedbackReport.source, AgentFeedbackReport.status)
                .order_by(AgentFeedbackReport.source.asc(), AgentFeedbackReport.status.asc())
            )
        ).all()
        event_rows = (
            await session.execute(
                select(KnownIssueMatchEvent.source, func.count().label("events"))
                .where(KnownIssueMatchEvent.created_at >= cutoff)
                .group_by(KnownIssueMatchEvent.source)
                .order_by(KnownIssueMatchEvent.source.asc())
            )
        ).all()
        issues = (await session.execute(select(KnownIssue))).scalars().all()

    print(f"# Known issue match effectiveness ({args.days}d)")
    print("## Reports by source/status")
    print("| source | status | reports | with_known_issue | without_known_issue |")
    print("|---|---|---:|---:|---:|")
    for row in report_rows:
        with_known_issue = int(row.with_known_issue or 0)
        reports = int(row.reports or 0)
        print(
            f"| {row.source} | {row.status} | {reports} | {with_known_issue} | "
            f"{reports - with_known_issue} |"
        )

    print("\n## Match events by source")
    print("| source | events |")
    print("|---|---:|")
    for row in event_rows:
        print(f"| {row.source} | {int(row.events or 0)} |")

    readiness: dict[str, dict[str, int]] = defaultdict(lambda: {
        "issues": 0,
        "matchable": 0,
        "valid_playbook": 0,
        "agent_injection_skipped": 0,
    })
    for issue in issues:
        row = readiness[issue.status]
        row["issues"] += 1
        if issue.error_fingerprint_hash or issue.match_rules_json:
            row["matchable"] += 1
        if validate_agent_playbook(issue.agent_playbook_json) is not None:
            row["valid_playbook"] += 1
        # Stage 261: an issue is delivered to the agent when it has a valid
        # playbook and an active status. Counting the skip only for
        # `workaround_available` hid the acknowledged ones, which is exactly
        # where the unwritten answers had been piling up.
        if (
            issue.status in KB_AGENT_STATUSES
            and validate_agent_playbook(issue.agent_playbook_json) is None
        ):
            row["agent_injection_skipped"] += 1

    print("\n## Known issue readiness")
    print("| status | issues | matchable | valid_playbook | agent_injection_skipped |")
    print("|---|---:|---:|---:|---:|")
    for status in sorted(readiness):
        row = readiness[status]
        print(
            f"| {status} | {row['issues']} | {row['matchable']} | "
            f"{row['valid_playbook']} | {row['agent_injection_skipped']} |"
        )


def _report_body_lines(report: AgentFeedbackReport) -> list[str]:
    """Full stored text of one report.

    `recent`/`group`/`export-markdown` print only `summary`, which is not
    enough to triage: the reproduction steps and the suggested fix live in
    `details`/`reproduce`/`suggested_fix`. Stage 246.
    """
    return [
        f"#{report.id} [{report.status}] {report.severity}/{report.category}",
        f"  created_at      : {report.created_at}",
        f"  source          : {report.source}",
        f"  related_tool    : {report.related_tool or '-'}",
        f"  account_id      : {report.account_id}",
        f"  http_status     : {report.http_status}",
        f"  error_code      : {report.error_code or '-'}",
        f"  params_shape    : {report.params_shape_json or '-'}",
        f"  fingerprint     : {report.error_fingerprint_hash or '-'}",
        f"  known_issue_id  : {report.known_issue_id}",
        f"  possible_pii    : {str(report.possible_pii).lower()}",
        f"  redaction_ver   : {report.redaction_version}",
        f"  summary         : {sanitize_text(report.summary, limit=240) or '-'}",
        f"  details         : {sanitize_text(report.details, limit=8000) or '-'}",
        f"  reproduce       : {sanitize_text(report.reproduce, limit=4000) or '-'}",
        f"  suggested_fix   : {sanitize_text(report.suggested_fix, limit=4000) or '-'}",
    ]


async def _show(args: argparse.Namespace) -> None:
    async with get_session_factory()() as session:
        rows = (
            await session.execute(
                select(AgentFeedbackReport)
                .where(AgentFeedbackReport.id.in_(args.report_ids))
                .order_by(AgentFeedbackReport.id)
            )
        ).scalars().all()
        found = {row.id for row in rows}
        for report in rows:
            print("\n".join(_report_body_lines(report)))
            print("-" * 70)
        for missing in sorted(set(args.report_ids) - found):
            print(f"#{missing}: not found")


_REDACTABLE_FIELDS = (
    ("summary", 240, True),
    ("details", 8000, True),
    ("reproduce", 4000, False),
    ("suggested_fix", 4000, False),
)


async def _redact(args: argparse.Namespace) -> None:
    """Re-run the current sanitizer over stored text.

    Reports are sanitized on write, so this only matters when the sanitizer
    itself improves: `REDACTION_VERSION` moves and older rows keep whatever
    the previous patterns let through. Stage 246.
    """
    async with get_session_factory()() as session:
        rows = (
            await session.execute(
                select(AgentFeedbackReport)
                .where(AgentFeedbackReport.id.in_(args.report_ids))
                .order_by(AgentFeedbackReport.id)
            )
        ).scalars().all()
        for report in rows:
            redactions: set[str] = set()
            changed: list[str] = []
            emptied: list[str] = []
            for field, limit, required in _REDACTABLE_FIELDS:
                before = getattr(report, field)
                if before is None:
                    continue
                try:
                    result = sanitize_text_with_metadata(before, limit=limit, required=required)
                except ToolError:
                    # A required field can sanitize down to nothing once the
                    # patterns improve — exactly the case this command exists
                    # for. Report it and leave the row alone rather than
                    # aborting the whole batch.
                    emptied.append(field)
                    continue
                redactions.update(result.redactions)
                if result.text != before:
                    changed.append(field)
                    if not args.dry_run:
                        setattr(report, field, result.text)
            if emptied:
                print(f"#{report.id}: SKIPPED, would empty required {emptied}")
                session.expunge(report)
                continue
            possible_pii = bool(PRIVACY_REDACTIONS.intersection(redactions))
            if not args.dry_run:
                report.possible_pii = possible_pii
                report.redaction_version = REDACTION_VERSION
            prefix = "would update" if args.dry_run else "updated"
            print(
                f"#{report.id}: {prefix} fields={changed or '-'} "
                f"possible_pii={str(possible_pii).lower()} "
                f"redactions={sorted(redactions) or '-'}"
            )
        if not args.dry_run:
            await session.commit()


async def _link(args: argparse.Namespace) -> None:
    """Attach an existing report to an existing known issue.

    `promote` and `resolve-report` each create a *new* known issue, so one bug
    reported under several fingerprints ends up as several issues. Stage 246.
    """
    async with get_session_factory()() as session:
        issue = await session.get(KnownIssue, args.known_issue_id)
        if issue is None:
            raise SystemExit(f"Known issue not found: {args.known_issue_id}")
        for report_id in args.report_ids:
            report = await session.get(AgentFeedbackReport, report_id)
            if report is None:
                raise SystemExit(f"Report not found: {report_id}")
            if report.known_issue_id == issue.id:
                print(f"report #{report.id} already linked to known_issue #{issue.id}")
                continue
            report.known_issue_id = issue.id
            report.status = FEEDBACK_STATUS_LINKED
            issue.report_count = (issue.report_count or 0) + 1
            issue.last_seen_at = _now()
            print(f"linked report #{report.id} to known_issue #{issue.id}")
        await session.commit()



def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Triage DB-backed agent feedback.")
    sub = parser.add_subparsers(dest="command", required=True)

    recent = sub.add_parser("recent")
    recent.add_argument("--limit", type=int, default=50)
    recent.add_argument("--source", choices=FEEDBACK_SOURCES)
    recent.set_defaults(func=_recent)

    group = sub.add_parser("group")
    group.add_argument("--limit", type=int, default=500)
    group.set_defaults(func=_group)

    promote = sub.add_parser("promote")
    promote.add_argument("report_id", type=int)
    promote.add_argument("--title", default="")
    promote.add_argument("--status", default="acknowledged")
    promote.add_argument("--public-summary", default=None)
    promote.add_argument("--workaround", default=None)
    promote.add_argument("--playbook-json", default=None)
    promote.add_argument("--match-rules-json", default=None)
    promote.add_argument(
        "--related-tool",
        default=None,
        help="Override report.related_tool; empty value stores NULL.",
    )
    promote.set_defaults(func=_promote)

    set_playbook = sub.add_parser(
        "set-playbook",
        help="Stage 294: replace the agent playbook of an existing known issue.",
    )
    set_playbook.add_argument("known_issue_id", type=int)
    set_playbook.add_argument("--playbook-json", required=True)
    set_playbook.set_defaults(func=_set_playbook)

    set_match_rules = sub.add_parser(
        "set-match-rules",
        help="Stage 305: replace the match rules of an existing known issue.",
    )
    set_match_rules.add_argument("known_issue_id", type=int)
    set_match_rules.add_argument("--match-rules-json", required=True)
    set_match_rules.set_defaults(func=_set_match_rules)

    validate_issue_config = sub.add_parser(
        "validate-known-issue-config",
        help="Stage 332: validate rules/playbook with deployed code without DB access.",
    )
    validate_issue_config.add_argument("--match-rules-json", required=True)
    validate_issue_config.add_argument("--playbook-json", required=True)
    validate_issue_config.set_defaults(func=_validate_known_issue_config)

    show_issue_config = sub.add_parser(
        "show-known-issue-config",
        help="Stage 332: print reversible rule/playbook/fingerprint config for one issue.",
    )
    show_issue_config.add_argument("known_issue_id", type=int)
    show_issue_config.set_defaults(func=_show_known_issue_config)

    show_feedback_fingerprint = sub.add_parser(
        "show-feedback-fingerprint",
        help="Stage 333: print a report fingerprint without report text.",
    )
    show_feedback_fingerprint.add_argument("report_id", type=int)
    show_feedback_fingerprint.set_defaults(func=_show_feedback_fingerprint)

    restore_issue_config = sub.add_parser(
        "restore-known-issue-config",
        help="Stage 332: restore fields from show-known-issue-config JSON.",
    )
    restore_issue_config.add_argument("known_issue_id", type=int)
    restore_issue_config.add_argument("--config-json", required=True)
    restore_issue_config.set_defaults(func=_restore_known_issue_config)

    move_fingerprint = sub.add_parser(
        "move-fingerprint",
        help="Stage 332: atomically move a fingerprint between known issues.",
    )
    move_fingerprint.add_argument("source_id", type=int)
    move_fingerprint.add_argument("target_id", type=int)
    move_fingerprint.add_argument("--expected-fingerprint")
    move_fingerprint.set_defaults(func=_move_fingerprint)

    set_related_tool = sub.add_parser(
        "set-related-tool",
        help="Stage 312: replace related_tool of an existing known issue.",
    )
    set_related_tool.add_argument("known_issue_id", type=int)
    set_related_tool.add_argument("--related-tool", required=True)
    set_related_tool.set_defaults(func=_set_related_tool)

    mark = sub.add_parser("mark", help="Set the status of a known issue.")
    mark.add_argument("known_issue_id", type=int)
    mark.add_argument("status")
    mark.set_defaults(func=_mark)

    mark_report = sub.add_parser(
        "mark-report",
        help="Stage 261: set the lifecycle status of feedback reports, including ignored.",
    )
    mark_report.add_argument("report_ids", type=int, nargs="+")
    mark_report.add_argument("--status", required=True)
    mark_report.set_defaults(func=_mark_report)

    resolve = sub.add_parser(
        "resolve-report",
        help="Link a feedback report to a fixed/verified known issue and mark the report linked.",
    )
    resolve.add_argument("report_id", type=int)
    resolve.add_argument("--status", default="fixed")
    resolve.add_argument("--title", default=argparse.SUPPRESS)
    resolve.add_argument("--public-summary", default=argparse.SUPPRESS)
    resolve.add_argument("--workaround", default=argparse.SUPPRESS)
    resolve.set_defaults(func=_resolve_report)

    reply = sub.add_parser("reply-to-report", help="Save a private reply for the owner of a feedback report.")
    reply.add_argument("report_id", type=int)
    reply.add_argument("--reply-file", required=True)
    reply.set_defaults(func=_reply_to_report)

    show = sub.add_parser(
        "show",
        help="Stage 246: full stored body of one or more reports.",
    )
    show.add_argument("report_ids", type=int, nargs="+")
    show.set_defaults(func=_show)

    redact = sub.add_parser(
        "redact",
        help="Stage 246: re-run the current sanitizer over stored report text.",
    )
    redact.add_argument("report_ids", type=int, nargs="+")
    redact.add_argument("--dry-run", action="store_true")
    redact.set_defaults(func=_redact)

    link = sub.add_parser(
        "link",
        help="Stage 246: attach reports to an existing known issue.",
    )
    link.add_argument("known_issue_id", type=int)
    link.add_argument("report_ids", type=int, nargs="+")
    link.set_defaults(func=_link)

    export = sub.add_parser("export-markdown")
    export.add_argument("--limit", type=int, default=500)
    export.set_defaults(func=_export)

    retention = sub.add_parser("retention-cleanup")
    retention.add_argument("--days", type=int, default=180)
    retention.set_defaults(func=_retention)

    no_match_traces = sub.add_parser(
        "no-match-traces", help="Stage 317: aggregate sanitized unmatched failure traces.",
    )
    no_match_traces.add_argument("--days", type=int, default=30)
    no_match_traces.add_argument("--limit", type=int, default=100)
    no_match_traces.set_defaults(func=_no_match_traces)

    match_cleanup = sub.add_parser(
        "match-events-cleanup",
        help="Stage 151: drop known_issue_match_events rows older than --days.",
    )
    match_cleanup.add_argument("--days", type=int, default=90)
    match_cleanup.set_defaults(func=_match_events_cleanup)

    match_stats = sub.add_parser(
        "match-events-stats",
        help=(
            "Stage 151: top-K issue/source counts over --days. "
            "Note: distinct_accounts skips NULL — anonymous footprint via distinct_tokens."
        ),
    )
    match_stats.add_argument("--days", type=int, default=7)
    match_stats.add_argument("--top", type=int, default=20)
    match_stats.set_defaults(func=_match_events_stats)

    unreachable = sub.add_parser(
        "unreachable-issues",
        help="Active known issues with no agent playbook — the agent hits them and hears nothing.",
    )
    unreachable.set_defaults(func=_unreachable_issues)
    match_effectiveness = sub.add_parser(
        "match-effectiveness",
        help="Stage 191: aggregate-only matched/no-match/skipped known-issue diagnostics.",
    )
    match_effectiveness.add_argument("--days", type=int, default=30)
    match_effectiveness.set_defaults(func=_match_effectiveness)

    return parser


def main() -> None:
    args = _build_parser().parse_args()
    asyncio.run(args.func(args))


if __name__ == "__main__":
    main()
