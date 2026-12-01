"""Extract already visible medical-card file links without network access."""

from html.parser import HTMLParser
import re
from urllib.parse import unquote, unquote_plus, urlsplit

from domain_validation import DOMAIN_PATTERN

_TOOL_NAMES = {"get_medical_card_by_id", "get_pet_discharge_history"}
_PROXY_HOST = "files.vetmanager2.ru"
_LEGACY_HOST = "vetmanager-public-user-files.s3.amazonaws.com"
_MAX_HTML_BYTES = 256 * 1024
_MAX_LINKS = 256
_AUTH_QUERY_KEYS = {"token", "access_token", "api_key", "api-key", "apikey",
                    "authorization", "password", "client_secret"}
_BAD_ESCAPE = re.compile(r"%(?![0-9a-fA-F]{2})")
_UNSAFE_URL = re.compile(r"[\s\x00-\x1f\x7f\\\[\]<>]")
_KINDS = {
    extension: kind
    for kind, extensions in {
        "document": ("pdf", "txt", "doc", "docx", "xls", "xlsx", "odt", "rtf", "csv"),
        "image": ("jpeg", "jpg", "png", "gif", "webp", "heic", "bmp", "tiff"),
        "audio": ("mp3", "wav", "ogg", "m4a", "aac", "flac"),
        "video": ("mp4", "webm", "mov", "mkv"),
    }.items()
    for extension in extensions
}


class _LinkLimit(Exception):
    pass


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.values: list[str] = []
        self.count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attribute = {"a": "href", "img": "src"}.get(tag)
        if attribute is None:
            return
        urls = [value for name, value in attrs if name == attribute and value]
        self.count += len(urls)
        if self.count > _MAX_LINKS:
            raise _LinkLimit
        attributes = dict(attrs)
        if tag == "img" and ((attributes.get("role") or "").lower() == "presentation"
                             or (attributes.get("aria-hidden") or "").lower() == "true"):
            return
        if len(urls) == 1:
            self.values.append(urls[0])


def _file_reference(url: str, clinic: str) -> tuple[str | None, str | None]:
    if _UNSAFE_URL.search(url) or _BAD_ESCAPE.search(url) or "#" in url:
        return None, None
    try:
        parts = urlsplit(url)
        host = parts.hostname
        if parts.scheme != "https" or host not in {_PROXY_HOST, _LEGACY_HOST}:
            return None, None
        if parts.netloc.rsplit("@", 1)[-1].lower() not in {host, f"{host}:443"}:
            return None, None
        prefix = f"/{clinic}/var/downloads/"
        if host == _PROXY_HOST:
            prefix = "/vetmanager-public-user-files" + prefix
        if not parts.path.startswith(prefix):
            return None, None
        path = [unquote(segment, errors="strict") for segment in parts.path[len(prefix):].split("/")]
        if any(segment in {"", ".", ".."} or any(char in segment for char in "/\\%?#[]<>")
               or any(ord(char) < 32 or ord(char) == 127 for char in segment) for segment in path):
            return None, None
        if "@" in parts.netloc:
            return "restricted", None
        for parameter in re.split("[&;]", parts.query):
            raw_key, _, raw_value = parameter.partition("=")
            key = unquote_plus(raw_key, errors="strict").lower()
            value = unquote_plus(raw_value, errors="strict")
            if "%" in key or key.strip() in _AUTH_QUERY_KEYS:
                return "restricted", None
            if ("%" in value or "://" in value or value.lstrip().startswith("//")
                    or any(ord(char) < 32 or ord(char) == 127 for char in value)):
                return None, None
    except ValueError:
        return None, None
    if host == _LEGACY_HOST:
        return "unsupported_source", None
    _, dot, extension = path[-1].rpartition(".")
    return "checked", extension.lower() if dot else None


def _inventory(description: object, clinic: str) -> tuple[str, list[dict] | None]:
    if not isinstance(description, str) or not DOMAIN_PATTERN.fullmatch(clinic):
        return "source_unavailable", None
    if len(description) > _MAX_HTML_BYTES or len(description.encode("utf-8", "surrogatepass")) > _MAX_HTML_BYTES:
        return "limit_reached", None
    parser = _Links()
    try:
        parser.feed(description)
        parser.close()
    except _LinkLimit:
        return "limit_reached", None
    except (AssertionError, ValueError):
        return "source_unavailable", None

    attachments = []
    statuses = set()
    for url in dict.fromkeys(parser.values):
        status, extension = _file_reference(url, clinic)
        statuses.add(status)
        if status == "checked":
            kind = _KINDS.get(extension, "file")
            attachments.append({"url": url, "kind": kind, "format": extension if kind != "file" else None})
    for status in ("restricted", "unsupported_source"):
        if status in statuses:
            return status, attachments or None
    return "checked", attachments


def add_card_attachments(tool_name: str, result: dict, clinic: str) -> dict:
    if tool_name not in _TOOL_NAMES or not isinstance(result, dict):
        return result
    if tool_name == "get_medical_card_by_id":
        data = result.get("data")
        if isinstance(data, dict):
            card = data.get("medicalCards", data.get("medicalcards"))
            if isinstance(card, dict):
                card["attachments_status"], card["attachments"] = _inventory(card.get("description"), clinic)
        return result

    section = result.get("medical_cards")
    if not isinstance(section, dict):
        return result
    gaps = []
    for card in section.get("records", ()):
        status, attachments = _inventory(card.get("description"), clinic)
        card.update(attachments_status=status, attachments=attachments)
        if attachments:
            gaps.append(f"medical_cards:{card.get('id')}:attachment_unread")
        if status != "checked":
            gaps.append(f"medical_cards:{card.get('id')}:attachments_{status}")
    if gaps:
        section.setdefault("gaps", []).extend(gaps)
        section["complete"] = False
        result.setdefault("gaps", []).extend(gaps)
        result["complete"] = False
    return result
