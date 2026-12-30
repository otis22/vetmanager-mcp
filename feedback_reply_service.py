"""Transactions for confirmed personal feedback replies."""

from dataclasses import dataclass
from hashlib import sha256

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from agent_feedback_service import DIAGNOSTIC_FEEDBACK_TOOL
from storage_models import ACCOUNT_STATUS_ACTIVE, Account, AgentFeedbackReply, AgentFeedbackReport


class FeedbackReplyError(ValueError):
    """The operation cannot be verified or completed on this contour."""


@dataclass(frozen=True)
class ReplyTarget:
    region: str
    storage_epoch: str
    system_identifier: str
    database: str
    server_address: str
    server_port: int
    server_started_at: str
    schema: str
    operator: str


@dataclass(frozen=True)
class ReplyRecipient:
    feedback_id: int
    row_key: str
    account_id: int


@dataclass(frozen=True)
class ReplyApproval:
    recipient: ReplyRecipient
    region: str
    storage_epoch: str
    operation_id: str
    phase: str
    result_version: str
    body_digest: str
    operator: str

    def result_key(self) -> tuple[int, str, str]:
        return self.recipient.feedback_id, self.phase, self.result_version


async def require_reply_target(session: AsyncSession, target: ReplyTarget) -> None:
    """Check the actual PostgreSQL peer before looking at a report or receipt."""
    if session.get_bind().dialect.name != "postgresql":
        raise FeedbackReplyError("Feedback history requires PostgreSQL.")
    actual = (await session.execute(text(
        "SELECT CAST(system_identifier AS text), pg_catalog.current_database(), "
        "pg_catalog.host(pg_catalog.inet_server_addr()), pg_catalog.inet_server_port(), "
        "CAST(EXTRACT(EPOCH FROM pg_catalog.pg_postmaster_start_time()) AS text), pg_catalog.current_schema() "
        "FROM pg_catalog.pg_control_system()"
    ))).one()
    if tuple(actual) != (
        target.system_identifier, target.database, target.server_address, target.server_port,
        target.server_started_at, target.schema,
    ):
        raise FeedbackReplyError("The configured feedback PostgreSQL target could not be verified.")


async def _find_recipient(
    session: AsyncSession, recipient: ReplyRecipient, *, lock: bool,
) -> AgentFeedbackReport:
    report = AgentFeedbackReport
    statement = (
        select(report)
        .join(Account, Account.id == report.account_id)
        .where(
            report.id == recipient.feedback_id,
            report.reply_row_key == recipient.row_key,
            report.account_id == recipient.account_id,
            report.related_tool.is_distinct_from(DIAGNOSTIC_FEEDBACK_TOOL),
            Account.status == ACCOUNT_STATUS_ACTIVE,
        )
    )
    if lock:
        statement = statement.with_for_update()
    row = await session.scalar(statement)
    if row is None:
        raise FeedbackReplyError("The original feedback recipient is unavailable.")
    return row


async def confirm_legacy_reply_author(
    session: AsyncSession, target: ReplyTarget, recipient: ReplyRecipient, evidence_ref: str,
) -> None:
    """Lock the reviewed historical binding and restore its prior reply."""
    await require_reply_target(session, target)
    row = await _find_recipient(session, recipient, lock=True)
    if row.reply_origin is None:
        row.reply_origin = "reviewed_legacy"
        row.reply_origin_evidence = evidence_ref
        await session.flush()
    elif row.reply_origin != "reviewed_legacy" or row.reply_origin_evidence != evidence_ref:
        raise FeedbackReplyError("Feedback recipient evidence conflicts with the existing binding.")


async def _approved_report(
    session: AsyncSession, target: ReplyTarget, approval: ReplyApproval, *, lock: bool,
) -> AgentFeedbackReport:
    if (approval.region, approval.storage_epoch, approval.operator) != (
        target.region, target.storage_epoch, target.operator,
    ):
        raise FeedbackReplyError("Feedback approval belongs to a different target or operator.")
    await require_reply_target(session, target)
    row = await _find_recipient(session, approval.recipient, lock=lock)
    if row.reply_origin is None:
        raise FeedbackReplyError("The original feedback recipient is unconfirmed.")
    return row


def _receipt(reply: AgentFeedbackReply) -> dict:
    return {
        "status": "saved",
        "operation_id": reply.operation_id,
        "feedback_id": reply.feedback_id,
        "position": reply.position,
        "phase": reply.phase,
        "result_version": reply.result_version,
    }


async def _read_matching_receipt(
    session: AsyncSession, approval: ReplyApproval,
) -> dict | None:
    reply = await session.scalar(
        select(AgentFeedbackReply)
        .join(AgentFeedbackReport, AgentFeedbackReport.id == AgentFeedbackReply.feedback_id)
        .join(Account, Account.id == AgentFeedbackReport.account_id)
        .where(
            AgentFeedbackReply.operation_id == approval.operation_id,
            AgentFeedbackReport.reply_row_key == approval.recipient.row_key,
            AgentFeedbackReport.account_id == approval.recipient.account_id,
            AgentFeedbackReport.reply_origin.is_not(None),
            Account.status == ACCOUNT_STATUS_ACTIVE,
        )
    )
    if reply is None:
        return None
    if (
        reply.feedback_id, reply.phase, reply.result_version, reply.operator, reply.storage_epoch,
        sha256(reply.body.encode()).hexdigest(),
    ) != (
        approval.recipient.feedback_id, approval.phase, approval.result_version, approval.operator,
        approval.storage_epoch, approval.body_digest,
    ):
        raise FeedbackReplyError("The feedback operation conflicts with its existing receipt.")
    return _receipt(reply)


async def check_feedback_reply(
    session: AsyncSession, target: ReplyTarget, approval: ReplyApproval,
) -> dict | None:
    """Read an existing receipt only after an independent recipient check."""
    await _approved_report(session, target, approval, lock=False)
    return await _read_matching_receipt(session, approval)


async def append_feedback_reply(
    session: AsyncSession, target: ReplyTarget, approval: ReplyApproval, body: str,
) -> dict:
    """Append approved bytes and the compatibility projection in one transaction."""
    if sha256(body.encode()).hexdigest() != approval.body_digest:
        raise FeedbackReplyError("Feedback reply differs from the approved text.")
    report = await _approved_report(session, target, approval, lock=True)
    previous = await _read_matching_receipt(session, approval)
    if previous is not None:
        return previous
    existing = await session.scalar(select(AgentFeedbackReply.operation_id).where(
        AgentFeedbackReply.feedback_id == report.id,
        AgentFeedbackReply.phase == approval.phase,
        AgentFeedbackReply.result_version == approval.result_version,
    ))
    if existing is not None:
        raise FeedbackReplyError("This feedback result already has an operation.")
    reply = AgentFeedbackReply(
        operation_id=approval.operation_id, feedback_id=report.id, position=report.reply_sequence + 1,
        phase=approval.phase, result_version=approval.result_version, body=body,
        operator=approval.operator, storage_epoch=approval.storage_epoch,
    )
    session.add(reply)
    await session.flush()
    return _receipt(reply)
