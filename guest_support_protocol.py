"""Private credentials and admission for the RU guest support routes."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from urllib.parse import unquote

from oauth_metadata import DEFAULT_SITE_BASE_URL

GUEST_HELP_PATH = "/help"
GUEST_SUBMIT_PATH = "/help/tickets"
GUEST_READ_PATH = "/help/tickets/read"
GUEST_PATHS = (GUEST_HELP_PATH, GUEST_SUBMIT_PATH, GUEST_READ_PATH)
GUEST_TOPICS = {
    "login": "Не могу войти в кабинет MCP",
    "connection": "Не получается подключить помощника",
}
GUEST_ASSISTANTS = ("ChatGPT", "Claude", "Manus")
GUEST_CODE_PATTERN = re.compile(r"mcp-help-[A-Za-z0-9_-]{43}")
_INTENT_PATTERN = re.compile(r"([0-9a-f]{64})\.([0-9]{1,12})\.([0-9a-f]{64})")
_INTENT_LIFETIME = 1800


def guest_support_path(target: str) -> str | None:
    path = unquote(target.partition("?")[0]).rstrip("/")
    return path if path in GUEST_PATHS else None


@dataclass(frozen=True)
class GuestSupportSettings:
    mode: str
    secret: bytes = field(repr=False)

    def proof(self, purpose: str, payload: str) -> str:
        message = json.dumps(["guest-support-v1", purpose, payload], ensure_ascii=False, separators=(",", ":"))
        return hmac.digest(self.secret, message.encode("utf-8"), "sha256").hex()

    def create_intent(self, csrf: str) -> str:
        payload = f"{secrets.token_hex(32)}.{int(time.time())}"
        return f"{payload}.{self.proof('intent', f'{payload}.{csrf}')}"

    def read_intent(self, token: str, csrf: str) -> str | None:
        match = _INTENT_PATTERN.fullmatch(token)
        if match is None:
            return None
        nonce, issued, signature = match.groups()
        if not 0 <= int(time.time()) - int(issued) <= _INTENT_LIFETIME:
            return None
        expected = self.proof("intent", f"{nonce}.{issued}.{csrf}")
        return nonce if hmac.compare_digest(signature, expected) else None

    def payload_mac(self, nonce: str, topic: str, assistant: str | None, description: str) -> str:
        payload = json.dumps([nonce, topic, assistant, description], ensure_ascii=False, separators=(",", ":"))
        return self.proof("submission", payload)

    def recovery_code(self, nonce: str, row_key: str) -> str:
        encoded = base64.urlsafe_b64encode(bytes.fromhex(self.proof("recovery", f"{nonce}.{row_key}")))
        return "mcp-help-" + encoded.decode("ascii").rstrip("=")


def get_guest_support_settings() -> GuestSupportSettings | None:
    origin = os.environ.get("SITE_BASE_URL", "").removesuffix("/")
    mode = os.environ.get("FEEDBACK_GUEST_MODE", "")
    release = os.environ.get("ERROR_TRACKING_RELEASE", "")
    secret = os.environ.get("FEEDBACK_GUEST_SECRET", "")
    if (origin != DEFAULT_SITE_BASE_URL or mode not in {"enabled", "read-only"}
            or re.fullmatch(r"[a-f0-9]{40}", release) is None
            or release != os.environ.get("FEEDBACK_GUEST_RELEASE_SHA")
            or re.fullmatch(r"[a-f0-9]{64}", secret) is None):
        return None
    return GuestSupportSettings(mode, bytes.fromhex(secret))


def guest_code_verifier(code: str) -> str:
    return hashlib.sha256(code.encode("ascii")).hexdigest()
