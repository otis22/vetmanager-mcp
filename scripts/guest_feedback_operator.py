"""Protected guest replies in the existing feedback operator process."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
from uuid import UUID

from feedback_reply_service import FeedbackReplyError, require_reply_target
from guest_support_service import guest_ticket_rows
from storage_models import AgentFeedbackReport, GuestFeedbackTicket


@dataclass(frozen=True)
class GuestRecipient:
    kind: str
    feedback_id: int
    row_key: str


def _digest(record: dict) -> str:
    content = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return sha256(content.encode("ascii")).hexdigest()


class GuestSlotJournal:
    """Track one approved final slot across all PostgreSQL epochs."""

    def __init__(self, path: Path, anchor: Path, target, ledger_identity: str, read_private, write_private):
        self.path = path
        self.anchor = anchor
        self.write_private = write_private
        self.data = read_private(path)
        self.witness = read_private(anchor)
        self.slots = self.data.get("slots")
        ledger_id = self.data.get("ledger_id")
        sequence = self.data.get("sequence")
        if (target.region != "ru" or self.data.get("region") != target.region
                or self.data.get("format") != 1 or ledger_id != ledger_identity or not isinstance(ledger_id, str)
                or str(UUID(ledger_id)) != ledger_id or type(sequence) is not int or sequence < 0
                or not isinstance(self.slots, dict) or sequence < len(self.slots)
                or self.witness != {
                    "region": target.region, "storage_epoch": target.storage_epoch, "ledger_id": ledger_id,
                    "sequence": sequence, "digest": _digest(self.data),
                }):
            raise FeedbackReplyError("Guest feedback journal continuity is unconfirmed.")

    def reservation(self, slot: str, operation_id: str, approval_digest: str) -> dict | None:
        entry = self.slots.get(slot)
        if entry is not None and (not isinstance(entry, dict)
                                  or entry.get("operation_id") != operation_id
                                  or entry.get("approval_digest") != approval_digest
                                  or entry.get("state") not in {"reserved", "rolled_back"}):
            raise FeedbackReplyError("The guest feedback slot has a different reservation.")
        if entry is None and any(item.get("operation_id") == operation_id for item in self.slots.values()):
            raise FeedbackReplyError("The operation identifier is already reserved for another guest.")
        return entry

    def save(self, slot: str, operation_id: str, approval_digest: str, state: str) -> None:
        self.slots[slot] = {"operation_id": operation_id, "approval_digest": approval_digest, "state": state}
        self.data["sequence"] += 1
        self.witness["sequence"] = self.data["sequence"]
        self.witness["digest"] = _digest(self.data)
        self.write_private(self.path, self.data)
        self.write_private(self.anchor, self.witness)


async def _read_guest_recipient(session, target, approval, *, lock: bool):
    if (approval.region, approval.storage_epoch, approval.operator) != (
        target.region, target.storage_epoch, target.operator,
    ) or target.region != "ru":
        raise FeedbackReplyError("Guest feedback approval belongs to a different target or operator.")
    await require_reply_target(session, target)
    statement = guest_ticket_rows().where(
        AgentFeedbackReport.id == approval.recipient.feedback_id,
        GuestFeedbackTicket.report_row_key == approval.recipient.row_key,
    )
    if lock:
        statement = statement.with_for_update(of=GuestFeedbackTicket)
    row = (await session.execute(statement)).one_or_none()
    if row is None:
        raise FeedbackReplyError("The original guest feedback recipient is unavailable.")
    return row[1]


def _guest_receipt(approval) -> dict:
    return {"status": "saved", "feedback_id": approval.recipient.feedback_id, "operation_id": approval.operation_id}


async def run_guest_reply(session, target, approval, body, journal: GuestSlotJournal) -> dict:
    if body is not None and sha256(body.encode()).hexdigest() != approval.body_digest:
        raise FeedbackReplyError("Feedback reply differs from the approved text.")
    ticket = await _read_guest_recipient(session, target, approval, lock=body is not None)
    slot = f"guest:{target.region}:{approval.recipient.row_key}:final"
    approval_digest = _digest(asdict(approval))
    operation = approval.operation_id
    entry = journal.reservation(slot, operation, approval_digest)
    if ticket.reply is not None:
        if (entry is None or entry["state"] != "reserved"
                or (ticket.reply_operation, ticket.reply_epoch, ticket.reply_approval, sha256(ticket.reply.encode()).hexdigest())
                != (operation, target.storage_epoch, approval_digest, approval.body_digest)):
            raise FeedbackReplyError("Guest feedback receipt disagrees with its reservation.")
        return _guest_receipt(approval)
    if body is None:
        return {"status": "unknown" if entry else "unreserved"}
    if entry is not None and entry["state"] != "rolled_back":
        raise FeedbackReplyError("The previous guest response has an unknown outcome.")
    journal.save(slot, operation, approval_digest, "reserved")
    ticket.reply = body
    ticket.reply_operation = operation
    ticket.reply_epoch = target.storage_epoch
    ticket.reply_approval = approval_digest
    try:
        await session.flush()
    except Exception:
        await session.rollback()
        journal.save(slot, operation, approval_digest, "rolled_back")
        raise
    await session.commit()
    return _guest_receipt(approval)
