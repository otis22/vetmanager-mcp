"""Transactional submission and private reading of guest support tickets."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hmac
import re

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError

from agent_feedback_service import REDACTION_VERSION, feedback_public_status, sanitize_text_with_metadata
from guest_support_protocol import GUEST_CODE_PATTERN, GUEST_TOPICS, GuestSupportSettings, guest_code_verifier
from storage import get_session_factory
from storage_models import (
    AgentFeedbackReport, GuestFeedbackTicket,
    FEEDBACK_CATEGORY_OTHER, FEEDBACK_SEVERITY_MEDIUM, FEEDBACK_SOURCE_HUMAN, FEEDBACK_STATUS_NEW,
)


_LINK = re.compile(r"https?://[^\s<>]+", re.IGNORECASE)


class GuestPayloadConflict(ValueError):
    """The submitted intent already belongs to different input."""


class GuestTextRejected(ValueError):
    """The submitted text cannot be stored safely."""


@dataclass(frozen=True)
class GuestReceipt:
    number: int
    code: str = field(repr=False)


async def guest_transaction_budget(session) -> None:
    if session.get_bind().dialect.name == "postgresql":
        await session.execute(text("SET LOCAL lock_timeout = '400ms'"))
        await session.execute(text("SET LOCAL statement_timeout = '1500ms'"))


def guest_ticket_rows():
    report = AgentFeedbackReport
    ticket = GuestFeedbackTicket
    return select(report, ticket).join(ticket, ticket.report_row_key == report.reply_row_key).where(
        ticket.region == "ru",
        ticket.expires_at > datetime.now(timezone.utc),
        report.source == FEEDBACK_SOURCE_HUMAN,
        report.account_id.is_(None),
        report.bearer_token_id.is_(None),
        report.reply_origin.is_(None),
        report.reply.is_(None),
        report.held_reply.is_(None),
        report.reply_sequence == 0,
    )


def clean_guest_text(value: str, *, limit: int):
    text_value = _LINK.sub("[REDACTED]", GUEST_CODE_PATTERN.sub("[REDACTED]", value))
    result = sanitize_text_with_metadata(text_value, limit=limit)
    if not result.text or "sanitizer_error" in result.redactions or result.text == "[REDACTED]":
        raise GuestTextRejected("Guest text cannot be stored after cleaning.")
    return result


async def find_guest_receipt(
    settings: GuestSupportSettings, nonce: str, payload_mac: str,
) -> GuestReceipt | None:
    async with get_session_factory()() as session:
        await guest_transaction_budget(session)
        row = (await session.execute(
            guest_ticket_rows().where(GuestFeedbackTicket.intent_nonce == nonce),
        )).one_or_none()
        if row is None:
            return None
        report, ticket = row
        if not hmac.compare_digest(ticket.payload_mac, payload_mac):
            raise GuestPayloadConflict()
        code = settings.recovery_code(nonce, ticket.report_row_key)
        if not hmac.compare_digest(ticket.secret_verifier, guest_code_verifier(code)):
            raise ValueError("Guest receipt does not match the stored proof.")
        return GuestReceipt(report.id, code)


async def create_guest_ticket(
    settings: GuestSupportSettings, nonce: str, payload_mac: str, topic: str,
    assistant: str | None, description: str,
) -> tuple[GuestReceipt, bool]:
    cleaned = clean_guest_text(description, limit=1000)
    details = f"{assistant}\n\n{cleaned.text}" if assistant else cleaned.text
    commit_error = None
    async with get_session_factory()() as session:
        await guest_transaction_budget(session)
        report = AgentFeedbackReport(
            source=FEEDBACK_SOURCE_HUMAN, category=FEEDBACK_CATEGORY_OTHER,
            severity=FEEDBACK_SEVERITY_MEDIUM, status=FEEDBACK_STATUS_NEW,
            summary=f"Гостевой тикет MCP — {GUEST_TOPICS[topic]}", details=details,
            redaction_version=REDACTION_VERSION, possible_pii=bool(cleaned.redactions),
        )
        session.add(report)
        await session.flush()
        code = settings.recovery_code(nonce, report.reply_row_key)
        insert = postgres_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
        inserted = await session.scalar(
            insert(GuestFeedbackTicket).values(
                report_row_key=report.reply_row_key, region="ru", topic=topic,
                intent_nonce=nonce, payload_mac=payload_mac, secret_verifier=guest_code_verifier(code),
                expires_at=datetime.now(timezone.utc) + timedelta(days=180),
            ).on_conflict_do_nothing(index_elements=[GuestFeedbackTicket.intent_nonce])
            .returning(GuestFeedbackTicket.report_row_key)
        )
        if inserted is None:
            await session.rollback()
        else:
            receipt = GuestReceipt(report.id, code)
            try:
                await session.commit()
            except (SQLAlchemyError, OSError) as exc:
                commit_error = exc
            else:
                return receipt, True
    prior = await find_guest_receipt(settings, nonce, payload_mac)
    if prior is not None:
        return prior, False
    if commit_error is not None:
        raise commit_error
    raise ValueError("Guest receipt could not be verified.")


async def read_guest_ticket(number: int, code: str) -> dict | None:
    valid_shape = GUEST_CODE_PATTERN.fullmatch(code) is not None
    proof = guest_code_verifier(code if valid_shape else "")
    async with get_session_factory()() as session:
        await guest_transaction_budget(session)
        row = (await session.execute(guest_ticket_rows().where(AgentFeedbackReport.id == number))).one_or_none()
        stored = row[1].secret_verifier if row is not None else "0" * 64
        matches = hmac.compare_digest(stored, proof)
        if row is None or not valid_shape or not matches:
            return None
        report, ticket = row
        return {
            "number": report.id, "topic": GUEST_TOPICS[ticket.topic],
            "created": report.created_at.isoformat(),
            "status": feedback_public_status(report.status), "reply": ticket.reply,
        }
