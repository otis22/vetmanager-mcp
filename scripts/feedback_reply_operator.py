"""Use protected regional approvals to confirm an author or save and check a reply."""

import fcntl
import json
import os
import re
import stat
import tempfile
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from ipaddress import ip_address
from pathlib import Path
from uuid import UUID

from fastmcp.exceptions import ToolError
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from agent_feedback_service import sanitize_text
from feedback_reply_service import (
    FeedbackReplyError, ReplyApproval, ReplyRecipient, ReplyTarget, append_feedback_reply,
    check_feedback_reply, confirm_legacy_reply_author,
)
from guest_support_service import clean_guest_text
from scripts.guest_feedback_operator import GuestRecipient, GuestSlotJournal, run_guest_reply
from storage import get_database_url, get_session_factory


_SAFE_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_DIGEST = re.compile(r"[a-f0-9]{64}")
_RELEASE_SHA = re.compile(r"[a-f0-9]{40}")
_SERVER_STARTED = re.compile(r"[0-9]+\.[0-9]{6}")


def _uuid(value: str) -> str:
    if str(UUID(value)) != value:
        raise ValueError("Noncanonical operation identity")
    return value


def _require_private(path: Path, *, directory: bool = False) -> None:
    info = path.lstat()
    expected_type = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected_type(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("Feedback operator files must be private")


def _read_private(path: Path) -> dict:
    _require_private(path)
    record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict):
        raise ValueError("Feedback operator record is invalid")
    return record


def _recipient(record: dict) -> ReplyRecipient:
    recipient = ReplyRecipient(**record)
    _uuid(recipient.row_key)
    if any(type(value) is not int or value < 1 for value in (recipient.feedback_id, recipient.account_id)):
        raise ValueError("Feedback recipient is invalid")
    return recipient


def _reply_target(control: Path) -> ReplyTarget:
    record = _read_private(control / "target.json")
    connection_address = record.pop("connection_address")
    connection_port = record.pop("connection_port")
    release_sha = record.pop("release_sha")
    target = ReplyTarget(**record)
    _uuid(target.storage_epoch)
    ip_address(target.server_address)
    ip_address(connection_address)
    url = make_url(get_database_url())
    if not _RELEASE_SHA.fullmatch(release_sha) or release_sha != os.environ.get("FEEDBACK_REPLY_RELEASE_SHA"):
        raise FeedbackReplyError("Feedback replies are not admitted for this release.")
    if (target.region not in ("ru", "eu") or target.schema != "public"
            or not target.system_identifier.isdecimal() or not _SAFE_LABEL.fullmatch(target.operator)
            or not _SAFE_LABEL.fullmatch(target.database)
            or not _SERVER_STARTED.fullmatch(target.server_started_at)
            or any(type(port) is not int or not 1 <= port <= 65535 for port in (target.server_port, connection_port))
            or url.get_backend_name() != "postgresql" or url.query
            or (url.host, url.port, url.database) != (connection_address, connection_port, target.database)):
        raise ValueError("Feedback connection does not match the approved regional target")
    return target


def _approval(control: Path, operation_id: str) -> dict:
    directory = control / "approvals"
    _require_private(directory, directory=True)
    return _read_private(directory / f"{_uuid(operation_id)}.json")


def _reply_approval(record: dict, operation_id: str) -> ReplyApproval:
    recipient_record = record.pop("recipient")
    if recipient_record.get("kind") == "guest":
        recipient = GuestRecipient(**recipient_record)
        _uuid(recipient.row_key)
        if type(recipient.feedback_id) is not int or recipient.feedback_id < 1:
            raise ValueError("Guest feedback recipient is invalid")
    else:
        recipient = _recipient(recipient_record)
    approval = ReplyApproval(recipient=recipient, **record)
    if (approval.operation_id != operation_id or approval.phase not in ("triage", "release")
            or not _SAFE_LABEL.fullmatch(approval.result_version) or not _DIGEST.fullmatch(approval.body_digest)):
        raise ValueError("Feedback reply approval is invalid")
    return approval


def _write_private(path: Path, data: dict) -> None:
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".feedback-reply-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(data, stream, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            temporary.unlink(missing_ok=True)


class ReplyJournal:
    """Keep region-local reservations independently of PostgreSQL snapshots."""

    def __init__(self, path: Path, target: ReplyTarget):
        self.path = path
        self.data = _read_private(path)
        if (self.data.get("region"), self.data.get("storage_epoch")) != (target.region, target.storage_epoch):
            raise FeedbackReplyError("Feedback storage continuity is unconfirmed.")
        if not isinstance(self.data.get("operations"), dict):
            raise ValueError("Feedback operation journal is invalid")

    def _save(self) -> None:
        _write_private(self.path, self.data)

    def _find(self, approval: ReplyApproval) -> tuple[dict | None, list[str], str]:
        operations = self.data["operations"]
        key = list(approval.result_key())
        digest = sha256(json.dumps(asdict(approval), sort_keys=True).encode()).hexdigest()
        entry = operations.get(approval.operation_id)
        if entry is not None and (entry["key"] != key or entry["approval"] != digest):
            raise FeedbackReplyError("The operation identifier is already reserved for another approval.")
        if entry is None and any(item["key"] == key for item in operations.values()):
            raise FeedbackReplyError("This feedback result is reserved under another operation identifier.")
        return entry, key, digest

    def has_reservation(self, approval: ReplyApproval) -> bool:
        entry, _, _ = self._find(approval)
        return entry is not None

    def reserve(self, approval: ReplyApproval) -> bool:
        entry, key, digest = self._find(approval)
        if entry is not None and entry["state"] != "rolled_back":
            return False
        self.data["operations"][approval.operation_id] = {"key": key, "approval": digest, "state": "reserved"}
        self._save()
        return True

    def record_rollback(self, approval: ReplyApproval) -> None:
        self.data["operations"][approval.operation_id]["state"] = "rolled_back"
        self._save()


@contextmanager
def _operator_lock(control: Path):
    _require_private(control, directory=True)
    handle = os.open(control / "operator.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(handle, "r+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


async def _run(args, control: Path) -> dict:
    with _operator_lock(control):
        target = _reply_target(control)
        record = _approval(control, args.approval_id)
        async with get_session_factory()() as session:
            if args.command == "confirm-feedback-author":
                ReplyJournal(control / "journal.json", target)
                if (record.pop("region"), record.pop("storage_epoch"), record.pop("operator")) != (
                    target.region, target.storage_epoch, target.operator,
                ):
                    raise FeedbackReplyError("Feedback author approval belongs to a different target or operator.")
                recipient = _recipient(record.pop("recipient"))
                evidence_ref = record.pop("evidence_ref")
                if record or not _SAFE_LABEL.fullmatch(evidence_ref):
                    raise ValueError("Feedback author approval is invalid")
                await confirm_legacy_reply_author(session, target, recipient, evidence_ref)
                await session.commit()
                return {"status": "author_confirmed", "feedback_id": recipient.feedback_id}

            approval = _reply_approval(record, args.approval_id)
            if isinstance(approval.recipient, GuestRecipient):
                anchor = Path(os.environ["FEEDBACK_GUEST_LEDGER_ANCHOR"])
                _require_private(anchor.parent, directory=True)
                if anchor.resolve().is_relative_to(control.resolve()):
                    raise FeedbackReplyError("Guest witness must be held separately from the reply journal.")
                ledger_identity = _uuid(os.environ["FEEDBACK_GUEST_LEDGER_ID"])
                guest_journal = GuestSlotJournal(control / "guest-slots.json", anchor, target, ledger_identity,
                                                 _read_private, _write_private)
                guest_body = (clean_guest_text(Path(args.reply_file).read_text(encoding="utf-8"), limit=2000).text
                              if args.command == "append-feedback-reply" else None)
                return await run_guest_reply(session, target, approval, guest_body, guest_journal)

            journal = ReplyJournal(control / "journal.json", target)
            body = None
            if args.command == "append-feedback-reply":
                body = sanitize_text(Path(args.reply_file).read_text(encoding="utf-8"), limit=2000, required=True)
                if not body or sha256(body.encode()).hexdigest() != approval.body_digest:
                    raise FeedbackReplyError("Feedback reply differs from the approved text.")
            reserved = journal.has_reservation(approval)
            receipt = await check_feedback_reply(session, target, approval)
            if receipt is not None:
                if not reserved:
                    raise FeedbackReplyError("Feedback receipt is missing its external reservation.")
                return receipt
            if body is None:
                return {"status": "unknown" if reserved else "unreserved"}
            if not journal.reserve(approval):
                raise FeedbackReplyError("The previous feedback attempt has an unknown outcome.")
            try:
                receipt = await append_feedback_reply(session, target, approval, body)
            except (FeedbackReplyError, SQLAlchemyError):
                await session.rollback()
                journal.record_rollback(approval)
                raise
            await session.commit()
            return receipt


async def run_feedback_reply_command(args) -> None:
    try:
        result = await _run(args, Path(os.environ["FEEDBACK_REPLY_CONTROL_DIR"]))
    except FeedbackReplyError as exc:
        raise SystemExit(str(exc)) from None
    except (OSError, ValueError, TypeError, KeyError, AttributeError, SQLAlchemyError, ToolError):
        raise SystemExit("Unable to verify or complete the approved feedback operation.") from None
    print(json.dumps(result, ensure_ascii=False))


def register_reply_commands(sub) -> None:
    for name in ("confirm-feedback-author", "append-feedback-reply", "check-feedback-reply"):
        parser = sub.add_parser(name)
        parser.add_argument("approval_id")
        if name == "append-feedback-reply":
            parser.add_argument("--reply-file", required=True)
        parser.set_defaults(func=run_feedback_reply_command)
