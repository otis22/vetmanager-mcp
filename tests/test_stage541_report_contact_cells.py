"""Telephone column semantics apply to the entire Report AI cell."""

import pytest

from depersonalization import REDACTED_PHONE, _normalize_key, _PHONE_KEYS, sanitize_tool_result
from report_row_types import normalize_report_rows


PHONE_HEADINGS = {
    "phone": "PHONE",
    "cellphone": "Cell_Phone",
    "homephone": "home-phone",
    "workphone": "Work Phone",
    "ownerphone": "OwnerPhone",
    "doctorphone": "doctor_phone",
    "телефон": "ТЕЛЕФОН",
    "телефонклиента": "Телефон клиента",
    "телефонвладельца": "Телефон-владельца",
    "мобильный": "Мобильный",
    "мобильныйтелефон": "мобильный_телефон",
    "контактныйтелефон": "Контактный телефон",
    "номертелефона": "Номер телефона",
}


def _row_result(rows, columns):
    return sanitize_tool_result(
        {"data": {"rows": rows, "columns": columns}}, report_mode=True,
        tool_name="get_report_ai_job_data", trusted_titles=frozenset({"fixture"}),
    )


def test_known_phone_headings_match_independent_contract():
    assert set(PHONE_HEADINGS) == _PHONE_KEYS
    assert {canonical: _normalize_key(heading) for canonical, heading in PHONE_HEADINGS.items()} == {
        canonical: canonical for canonical in PHONE_HEADINGS
    }


@pytest.mark.parametrize("value", [
    pytest.param("fixture", id="text"),
    pytest.param("", id="empty-text"),
    pytest.param(" ", id="blank-text"),
    pytest.param(34, id="integer"),
    pytest.param(7.25, id="decimal"),
    pytest.param(False, id="boolean"),
    pytest.param("[client:41:owner_phone]", id="addressed-mask"),
    pytest.param([{"item": 84}, 17], id="list"),
    pytest.param({"item": 84}, id="object"),
    pytest.param([], id="empty-list"),
    pytest.param({}, id="empty-object"),
])
def test_explicit_phone_cells_mask_every_non_null_representation(value):
    for headings in (tuple(PHONE_HEADINGS), tuple(PHONE_HEADINGS.values())):
        row = dict.fromkeys(headings, value) | {"owner_id": 41, "doctor_id": 42}
        columns = [{"name": heading, "type": "decimal"} for heading in headings]
        expected = dict.fromkeys(headings, REDACTED_PHONE) | {"owner_id": 41, "doctor_id": 42}
        assert _row_result([row], columns)["data"]["rows"] == [expected]


def test_empty_slots_and_non_phone_columns_keep_their_contract():
    rows = [
        {"Телефон": None, "Количество телефонов": "003", "Сумма": "48.2500000000",
         "Количество": "7.125", "client_id": "00042", "Код товара": "007",
         "Измерение": "3.25"},
        {"Количество": 6, "Сумма": 48.25, "client_id": 42},
        {},
    ]
    columns = [*rows[0]]
    columns[-1] = {"name": "Измерение", "type": "decimal"}
    data = normalize_report_rows(_row_result(rows, columns))["data"]
    assert data == {"columns": columns, "rows": [
        {"Телефон": None, "Количество телефонов": "003", "Сумма": 48.25,
         "Количество": 7.125, "client_id": "00042", "Код товара": "007",
         "Измерение": 3.25},
        rows[1], {},
    ]}
    assert type(data["rows"][0]["Сумма"]) is float
    assert type(data["rows"][0]["Количество"]) is float
    assert type(data["rows"][1]["Количество"]) is int
