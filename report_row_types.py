"""Conservative JSON type normalization for Report AI data rows only."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from phone_redaction import iter_phone_matches


_NUMBER_RE = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z")
MONEY_COLUMN_NAMES = frozenset({
    "сумма", "баланс", "цена", "стоимость", "итого", "выручка",
    "долг", "остаток", "средний чек", "amount", "balance", "price",
    "total", "sum", "revenue",
})
_NUMERIC_NAMES = MONEY_COLUMN_NAMES | {"количество", "count", "qty"}
_NUMERIC_WORDS = frozenset({
    "сумма", "баланс", "количество", "цена", "стоимость", "итого",
    "выручка", "долг", "остаток", "count", "qty", "amount", "balance",
    "price", "total", "sum", "revenue",
})
_NUMERIC_TYPES = frozenset({"int", "integer", "float", "double", "decimal", "numeric", "number"})
_TEXT_TYPES = frozenset({"string", "text", "varchar", "char", "uuid", "date", "datetime"})
_PROTECTED_PARTS = ("код", "code", "артикул", "article", "телефон", "phone",
                    "sku", "barcode", "ean", "gtin", "isbn", "serial", "номер", "uuid")
_MAX_SAFE_JSON_INTEGER = 2**53 - 1
REPORT_EXPENSE_COLUMN = "Расход, ед."
ReportExpenseColumnStatus = Literal["absent", "ambiguous", "confirmed"]
_EXPENSE_QUANTITY_RE = re.compile(r"(?:0|[1-9][0-9]{0,8})\.0{10}\Z")
_EXPENSE_RECONCILIATION = (
    "You cannot determine an exact total for «Расход, ед.» from these rows. "
    "Check the quantity against authorized source records."
)


def _protected_name(name: str) -> bool:
    compact = "".join(char for char in name.casefold() if char.isalnum())
    tokens = re.split(r"[^\w]+|_", name.casefold())
    return (compact.startswith(("id", "ид")) or compact.endswith(("id", "ид"))
            or any(token in {"id", "ид"} for token in tokens)
            or any(part in compact for part in _PROTECTED_PARTS))


def _column_name_and_type(column: Any) -> tuple[str | None, str | None]:
    if isinstance(column, str):
        return column, None
    if isinstance(column, dict):
        name = column.get("name")
        kind = column.get("type")
        if isinstance(name, str):
            return name, kind if isinstance(kind, str) else ""
    return None, None


def report_expense_column_status(payload: Any) -> ReportExpenseColumnStatus:
    """Check the exact expense heading and its supported declarations."""
    data = payload.get("data") if isinstance(payload, Mapping) else None
    columns = data.get("columns") if isinstance(data, Mapping) else None
    if not isinstance(columns, list):
        return "absent"
    names = [_column_name_and_type(column)[0] for column in columns]
    declarations = [column for column, name in zip(columns, names) if name == REPORT_EXPENSE_COLUMN]
    if not declarations:
        return "absent"
    if all(names) and declarations in (
        [REPORT_EXPENSE_COLUMN],
        [{"name": REPORT_EXPENSE_COLUMN, "type": "decimal"}],
    ):
        return "confirmed"
    return "ambiguous"


def has_exact_report_expense_quantity(value: Any) -> bool:
    """Allow only fixed zero formatting beyond the already visible integer."""
    if not isinstance(value, str) or not _EXPENSE_QUANTITY_RE.fullmatch(value):
        return False
    fraction = (value.index(".") + 1, len(value))
    return all(match.span() == fraction for match in iter_phone_matches(value))


def _numeric_title(name: str) -> bool:
    lowered = name.strip().casefold()
    return lowered in _NUMERIC_NAMES or bool(set(re.findall(r"[^\W_]+", lowered)) & _NUMERIC_WORDS)


def _numeric_columns(columns: Any, inferred_titles: frozenset[str] = frozenset()) -> set[str]:
    if not isinstance(columns, list):
        return set()
    decisions: dict[str, list[bool]] = {}
    for column in columns:
        name, kind = _column_name_and_type(column)
        if not name:
            continue
        normalized_kind = kind.strip().casefold() if kind is not None else None
        eligible = not _protected_name(name) and normalized_kind not in _TEXT_TYPES and (
            normalized_kind in _NUMERIC_TYPES or (
            normalized_kind is None and (_numeric_title(name) or name.strip().casefold() in inferred_titles)
            )
        )
        decisions.setdefault(name, []).append(eligible)
    return {name for name, flags in decisions.items() if all(flags)}


def report_numeric_columns(
    columns: Any, *, inferred_titles: frozenset[str] = frozenset(),
) -> set[str]:
    """Numeric report headings eligible for conservative cell preservation."""
    return _numeric_columns(columns, inferred_titles)


def report_money_columns(columns: Any) -> set[str]:
    """Money labels eligible for Report AI numeric rows, respecting types and protected names."""
    numeric = _numeric_columns(columns)
    money_words = MONEY_COLUMN_NAMES - {"средний чек"}
    return {
        name for name in numeric
        if name.strip().casefold() in MONEY_COLUMN_NAMES
        or bool(set(re.findall(r"[^\W_]+", name.casefold())) & money_words)
    }


def _number(value: str) -> int | float | str:
    if len(value) > 128 or not _NUMBER_RE.fullmatch(value):
        return value
    try:
        decimal = Decimal(value)
        if abs(decimal.as_tuple().exponent) > 100 or len(decimal.as_tuple().digits) > 100:
            return value
        if not decimal.is_finite() or (decimal.is_zero() and value.startswith("-")):
            return value
        if decimal == decimal.to_integral_value():
            integer = int(decimal)
            return integer if abs(integer) <= _MAX_SAFE_JSON_INTEGER else value
        floating = float(decimal)
        if math.isfinite(floating) and Decimal(str(floating)) == decimal:
            return floating
    except (InvalidOperation, OverflowError, ValueError):
        pass
    return value


def normalize_report_rows(
    payload: Any, *, original_expense_status: ReportExpenseColumnStatus | None = None,
) -> Any:
    """Normalize row cells and flag unavailable expense precision."""
    if not isinstance(payload, dict):
        return payload
    data = payload.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
        return payload
    columns = data.get("columns")
    numeric = _numeric_columns(columns)
    numeric_without_expense = numeric - {REPORT_EXPENSE_COLUMN}
    expense_status = original_expense_status or report_expense_column_status(payload)
    has_expense = expense_status != "absent"
    missing_expense_precision = expense_status == "ambiguous"
    rows = []
    for row in data["rows"]:
        if not isinstance(row, dict):
            rows.append(row)
            continue
        has_expense = has_expense or REPORT_EXPENSE_COLUMN in row
        exact_expense = expense_status == "confirmed" and has_exact_report_expense_quantity(
            row.get(REPORT_EXPENSE_COLUMN),
        )
        missing_expense_precision = missing_expense_precision or not exact_expense
        convertible = numeric_without_expense if exact_expense else numeric
        rows.append({key: (None if value == "" else _number(value)
                           if key in convertible and isinstance(value, str) else value)
                     for key, value in row.items()})
    normalized_data = {**data, "rows": rows}
    if has_expense and missing_expense_precision:
        normalized_data["mcp_quantity_reconciliation"] = _EXPENSE_RECONCILIATION
    return {**payload, "data": normalized_data}
