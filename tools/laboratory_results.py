"""Read laboratory results already recorded on a client's medical cards."""

from html import escape
from html.parser import HTMLParser
from json import JSONDecodeError
import re
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from exceptions import reportable_error
from runtime_auth import get_current_runtime_credentials
from validators import LimitParam, PositiveReferenceIdParam, VETMANAGER_MAX_LIMIT, VETMANAGER_MAX_OFFSET
from vetmanager_client import VetmanagerClient, VetmanagerError


_ENDPOINT = "/rest/api/medicalCards/laboratoryResults"
_EDIT_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}")
_IDS = ("medical_card_id", "client_id", "pet_id")
_ROW_FIELDS = (*_IDS, "medical_card_status", "date_edit", "healing_process")
_LIMIT = Annotated[LimitParam, Field(strict=True)]
_OFFSET = Annotated[int, Field(strict=True, ge=0, le=VETMANAGER_MAX_OFFSET, description="Pagination offset.")]

_OMIT = frozenset({"a", "head", "iframe", "math", "noscript", "object", "script", "style", "svg", "template", "textarea"})
_VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"})
_ROW_BOUNDARIES = frozenset({"table", "tr"})
_BLOCKS = _ROW_BOUNDARIES | {"br", "div", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "li", "p"}


class _ResultText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        self.skip_tag: str | None = None
        self.skip_depth = 0
        self.row_has_cell = False

    def _separate_block(self, tag: str) -> None:
        if tag in _BLOCKS:
            self.chunks.append("\n")
        if tag in _ROW_BOUNDARIES:
            self.row_has_cell = False

    def handle_starttag(self, tag, attrs) -> None:
        if self.skip_tag is not None:
            if tag == self.skip_tag:
                self.skip_depth += 1
            return
        if tag not in _VOID and (tag in _OMIT or any(key == "hidden" for key, _ in attrs)):
            self.skip_tag = tag
            self.skip_depth = 1
        elif tag in {"td", "th"}:
            if self.row_has_cell:
                self.chunks.append("\t")
            self.row_has_cell = True
        else:
            self._separate_block(tag)

    def handle_endtag(self, tag) -> None:
        if self.skip_tag is not None:
            if tag == self.skip_tag:
                self.skip_depth -= 1
                if self.skip_depth == 0:
                    self.skip_tag = None
            return
        self._separate_block(tag)

    def handle_data(self, data) -> None:
        if self.skip_tag is None:
            self.chunks.append(data)


def _result_text(markup: str) -> str:
    parser = _ResultText()
    parser.feed(markup)
    parser.close()
    # Keep leading and trailing tab delimiters for empty table cells.
    text = "\n".join(line.strip(" \u00a0") for line in "".join(parser.chunks).splitlines() if line.strip())
    # Character references in the source may decode to markup delimiters.
    # Protect the output against HTML and Markdown link/image syntax.
    return escape(text, quote=False).replace("[", "&#91;").replace("]", "&#93;")


async def _read_page(vc: VetmanagerClient, client_id: int, limit: int, offset: int) -> list[dict]:
    try:
        response = await vc.get(_ENDPOINT, params={"client_id": client_id, "limit": limit, "offset": offset}, cache=False)
    except (JSONDecodeError, UnicodeDecodeError):
        raise reportable_error("Vetmanager sent an invalid response for laboratory results.") from None
    except VetmanagerError as exc:
        if type(exc) is VetmanagerError and exc.status_code is not None:
            raise reportable_error(f"Vetmanager could not read laboratory results (HTTP {exc.status_code}).") from None
        raise

    data = response.get("data") if isinstance(response, dict) and response.get("success") is True else None
    rows = data.get("medicalcards") if isinstance(data, dict) else None
    if not isinstance(rows, list) or len(rows) > limit:
        raise reportable_error("Vetmanager sent an invalid page of laboratory results.")
    for row in rows:
        if (
            not isinstance(row, dict)
            or any(type(row.get(key)) is not int or row[key] <= 0 for key in _IDS)
            or row["client_id"] != client_id
            or row.get("medical_card_status") != "active"
            or not isinstance(row.get("healing_process"), (str, type(None)))
            or "healing_process" not in row
        ):
            raise reportable_error("Vetmanager sent an invalid record for laboratory results.")
        date_edit = row.get("date_edit")
        if date_edit is not None and (not isinstance(date_edit, str) or not _EDIT_TIMESTAMP.fullmatch(date_edit)):
            raise reportable_error("Vetmanager sent an invalid edit timestamp for laboratory results.")
    return rows


def register(mcp: FastMCP) -> None:
    @mcp.tool
    async def get_laboratory_results(client_id: PositiveReferenceIdParam, limit: _LIMIT = 20, offset: _OFFSET = 0) -> dict:
        """Read laboratory results already recorded on one client's active medical cards."""
        vc = VetmanagerClient()
        rows = await _read_page(vc, client_id, min(limit + 1, VETMANAGER_MAX_LIMIT), offset)
        next_offset = offset + limit
        has_more = len(rows) > limit
        if limit == VETMANAGER_MAX_LIMIT and len(rows) == limit:
            has_more = bool(await _read_page(vc, client_id, 1, next_offset))

        credentials = get_current_runtime_credentials()
        withheld = credentials is None or credentials.is_depersonalized
        results = []
        for row in rows[:limit]:
            record = {key: row.get(key) for key in _ROW_FIELDS}
            markup = record["healing_process"]
            record["healing_process"] = None if withheld or markup is None else _result_text(markup)
            results.append(record)
        return {
            "success": True,
            "limit": limit,
            "offset": offset,
            "has_more": has_more,
            "next_offset": next_offset if has_more and next_offset <= VETMANAGER_MAX_OFFSET else None,
            "result_text_withheld": withheld,
            "laboratory_results": results,
        }
