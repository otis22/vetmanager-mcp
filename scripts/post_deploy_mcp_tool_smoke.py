#!/usr/bin/env python3
"""Read-only public MCP smoke: initialize, tools/list, then get_users(limit=1).

Этап 289.3: при отказе печатается диагноз, а не тип исключения. Строка
`MCP tool smoke failed: RuntimeError` не отличала отказ авторизации от
недоступного апстрима и стоила двадцати минут ручного поиска в логах прода
03.09.2026. Печатаются четыре вещи, ни одна из которых не секрет: шаг, вид
отказа, код статуса и идентификатор запроса — по последнему строка находится
в журнале прода сразу. Тела ответов, заголовки и токен по-прежнему не
печатаются никогда.
"""

from __future__ import annotations

import os
import re
import sys
import time
import json

import httpx

DEFAULT_BASE_URL = "https://vetmanager-mcp.vromanichev.ru"

STEP_INITIALIZE = "initialize"
STEP_NOTIFY = "notifications/initialized"
STEP_TOOLS_LIST = "tools/list"
STEP_TOOLS_CALL = "tools/call"
SCHEMA_ANNOTATIONS = {"title", "description", "default", "examples", "$comment", "deprecated", "readOnly", "writeOnly"}
INVOICE_SCHEMA_KEYS = SCHEMA_ANNOTATIONS | {"type", "required", "properties", "additionalProperties", "$schema", "$id", "$defs"}


class SmokeFailure(Exception):
    """Отказ, о котором есть что сказать, кроме имени класса."""

    def __init__(
        self,
        step: str,
        reason: str,
        *,
        status: int | None = None,
        request_id: str | None = None,
    ) -> None:
        super().__init__(f"{step}:{reason}")
        self.step = step
        self.reason = reason
        self.status = status
        self.request_id = request_id

    def diagnosis(self) -> str:
        return (
            f"MCP tool smoke failed: step={self.step} reason={self.reason} "
            f"status={self.status if self.status is not None else '-'} "
            f"request_id={self.request_id or '-'}"
        )


def _correlation_id(headers: httpx.Headers | None) -> str | None:
    if headers is None:
        return None
    return headers.get("x-request-id") or headers.get("x-correlation-id")


def _request(
    client: httpx.Client, method: str, params: dict, request_id: int, step: str
) -> tuple[dict, httpx.Headers]:
    response = client.post("/mcp", json={"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
    if response.status_code >= 400:
        raise SmokeFailure(
            step,
            "http_status",
            status=response.status_code,
            request_id=_correlation_id(response.headers),
        )
    correlation = _correlation_id(response.headers)
    # Разбор тела — тоже отказ шага, а не безымянная ошибка: промежуточный
    # прокси умеет отдать HTML с `content-type: application/json`.
    try:
        if response.headers.get("content-type", "").startswith("text/event-stream"):
            payload = next(
                (json.loads(line.removeprefix("data: ")) for line in response.text.splitlines() if line.startswith("data: ")),
                None,
            )
        else:
            payload = response.json()
    except ValueError:
        raise SmokeFailure(
            step, "unparsable", status=response.status_code, request_id=correlation
        ) from None
    if not isinstance(payload, dict):
        raise SmokeFailure(step, "malformed_response", status=response.status_code, request_id=correlation)
    if payload.get("id") != request_id:
        raise SmokeFailure(step, "response_id_mismatch", status=response.status_code, request_id=correlation)
    if "error" in payload:
        raise SmokeFailure(step, "jsonrpc_error", status=response.status_code, request_id=correlation)
    if not isinstance(payload.get("result"), dict):
        raise SmokeFailure(step, "result_missing", status=response.status_code, request_id=correlation)
    return payload["result"], response.headers


def _require_staff_filter_catalogue(tools: list[dict], headers: httpx.Headers | None) -> None:
    """Verify stage 380's public read-only input contract without printing tool data."""
    dated = next((tool for tool in tools if isinstance(tool, dict)
                  and tool.get("name") == "get_medical_cards_by_date"), None)
    description = dated.get("description", "") if dated else ""
    schema = dated.get("inputSchema", {}) if dated else {}
    if not isinstance(description, str) or not isinstance(schema, dict):
        raise SmokeFailure(STEP_TOOLS_LIST, "staff_filter_catalogue_missing",
                           request_id=_correlation_id(headers))
    properties = schema.get("properties") or {}
    if not isinstance(properties, dict):
        properties = {}
    meanings = {"doctor_id": "attending veterinarian", "creator_id": "record creator"}
    valid = bool(dated) and "all patients" in description and "clinic_id" in description
    for key, meaning in meanings.items():
        field = properties.get(key)
        options = (field.get("anyOf") or []) if isinstance(field, dict) else []
        types = {item.get("type") for item in options if isinstance(item, dict)}
        valid = valid and key in description and meaning in description
        valid = valid and "integer" in types and key not in schema.get("required", [])
    if not valid:
        raise SmokeFailure(STEP_TOOLS_LIST, "staff_filter_catalogue_missing",
                           request_id=_correlation_id(headers))


def _initialize(client: httpx.Client) -> None:
    initialized, headers = _request(client, "initialize", {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "post-deploy-smoke", "version": "1"},
    }, 1, STEP_INITIALIZE)
    protocol_version = initialized.get("protocolVersion")
    if not isinstance(protocol_version, str) or not protocol_version:
        raise SmokeFailure(STEP_INITIALIZE, "protocol_version_missing", request_id=_correlation_id(headers))
    client.headers["Mcp-Protocol-Version"] = protocol_version
    session_id = headers.get("mcp-session-id")
    if session_id:
        client.headers["Mcp-Session-Id"] = session_id
    notification = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    if notification.status_code >= 400:
        raise SmokeFailure(STEP_NOTIFY, "http_status", status=notification.status_code,
                           request_id=_correlation_id(notification.headers))


def _schema_variant(schema: object, variant_type: str) -> dict:
    if not isinstance(schema, dict):
        return {}
    if schema.get("type") == variant_type:
        return schema
    variants = schema.get("anyOf")
    if not isinstance(variants, list) or set(schema) - SCHEMA_ANNOTATIONS != {"anyOf"}:
        return {}
    typed = [item for item in variants if isinstance(item, dict) and item.get("type") == variant_type]
    nullable = [item for item in variants if isinstance(item, dict) and item.get("type") == "null"]
    return typed[0] if len(variants) == 2 and len(typed) == len(nullable) == 1 else {}


def _positive_integer(schema: object) -> bool:
    if not isinstance(schema, dict) or schema.get("type") != "integer":
        return False
    constraints = {key: value for key, value in schema.items() if key not in SCHEMA_ANNOTATIONS}
    for key, expected in (("exclusiveMinimum", 0), ("minimum", 1)):
        boundary = constraints.get(key)
        if set(constraints) == {"type", key} and type(boundary) in (int, float) and boundary == expected:
            return True
    return False


def _require_invoice_catalogue(result: dict, headers: httpx.Headers) -> None:
    request_id = _correlation_id(headers)
    meta = result.get("_meta")
    version = meta.get("vetmanager.ru/tool-catalog-version") if isinstance(meta, dict) else None
    tools = result.get("tools")
    if not isinstance(tools, list) or not all(isinstance(tool, dict) for tool in tools):
        raise SmokeFailure(STEP_TOOLS_LIST, "malformed_catalogue", request_id=request_id)
    invoice = next((tool for tool in tools if tool.get("name") == "get_invoice_documents_by_period"), None)
    if invoice is None:
        raise SmokeFailure(STEP_TOOLS_LIST, "invoice_catalogue_tool_missing", request_id=request_id)
    if not isinstance(version, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", version):
        raise SmokeFailure(STEP_TOOLS_LIST, "catalogue_version_missing", request_id=request_id)
    schema = invoice.get("inputSchema")
    properties = schema.get("properties") if isinstance(schema, dict) else None
    required = schema.get("required") if isinstance(schema, dict) else None
    if (not isinstance(properties, dict) or schema.get("type") != "object"
            or set(schema) - INVOICE_SCHEMA_KEYS):
        raise SmokeFailure(STEP_TOOLS_LIST, "invoice_catalogue_schema_mismatch", request_id=request_id)
    good = _schema_variant(properties.get("good_id"), "integer")
    goods = _schema_variant(properties.get("good_ids"), "array")
    item = goods.get("items")
    bounds = (goods.get("minItems"), goods.get("maxItems"))
    if (not _schema_variant(properties.get("date_from"), "string")
            or not _schema_variant(properties.get("date_to"), "string")
            or required not in (["date_from", "date_to"], ["date_to", "date_from"])
            or not _positive_integer(good) or not _positive_integer(item)
            or set(goods) - SCHEMA_ANNOTATIONS != {"type", "items", "minItems", "maxItems"}
            or any(type(value) is not int for value in bounds) or bounds != (1, 20)):
        raise SmokeFailure(STEP_TOOLS_LIST, "invoice_catalogue_schema_mismatch", request_id=request_id)


def main() -> int:
    token = os.environ.get("PROD_SMOKE_BEARER_TOKEN", "").strip()
    if not token:
        print("Missing PROD_SMOKE_BEARER_TOKEN.", file=sys.stderr)
        return 2
    base_url = (sys.argv[1] if len(sys.argv) > 1 else DEFAULT_BASE_URL).rstrip("/")
    public_headers = {"Accept": "application/json, text/event-stream"}
    headers = {**public_headers, "Authorization": f"Bearer {token}"}
    for attempt in range(1, 11):
        try:
            with httpx.Client(base_url=base_url, headers=headers, timeout=30.0) as client:
                _initialize(client)
                tools, tools_headers = _request(client, "tools/list", {}, 2, STEP_TOOLS_LIST)
                tools = tools.get("tools", [])
                if "get_users" not in {tool.get("name") for tool in tools}:
                    raise SmokeFailure(
                        STEP_TOOLS_LIST, "tool_missing", request_id=_correlation_id(tools_headers)
                    )
                _require_staff_filter_catalogue(tools, tools_headers)
                call, call_headers = _request(client, "tools/call", {"name": "get_users", "arguments": {"limit": 1}}, 3, STEP_TOOLS_CALL)
                if call.get("isError"):
                    # Текст ошибки инструмента не печатается: в нём могут быть
                    # данные клиники. Идентификатор запроса ведёт к полной
                    # причине в журнале прода, где её читать безопасно.
                    raise SmokeFailure(
                        STEP_TOOLS_CALL, "tool_error", request_id=_correlation_id(call_headers)
                    )
            with httpx.Client(base_url=base_url, headers=public_headers, timeout=30.0) as client:
                _initialize(client)
                catalogue, catalogue_headers = _request(client, "tools/list", {}, 2, STEP_TOOLS_LIST)
                _require_invoice_catalogue(catalogue, catalogue_headers)
            print("MCP read-only smoke passed; staff and invoice catalogues verified.")
            return 0
        except SmokeFailure as exc:
            # Повторяем только то, что бывает временным сразу после выката.
            if exc.reason == "http_status" and exc.status in {502, 503, 504} and attempt < 10:
                time.sleep(3)
                continue
            print(exc.diagnosis(), file=sys.stderr)
            return 1
        except httpx.TransportError as exc:
            if attempt == 10:
                print(
                    f"MCP tool smoke failed: step=transport reason={type(exc).__name__} "
                    "status=- request_id=-",
                    file=sys.stderr,
                )
                return 1
            time.sleep(3)
        except ValueError:
            # Сюда попадает только разбор вне `_request`; у него шага нет.
            print(
                "MCP tool smoke failed: step=response reason=unparsable status=- request_id=-",
                file=sys.stderr,
            )
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
