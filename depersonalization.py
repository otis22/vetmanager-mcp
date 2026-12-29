"""Centralized bearer-token response depersonalization helpers."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from exceptions import ToolInputError
from phone_redaction import iter_phone_matches, redact_phone_numbers
from report_row_types import (
    REPORT_EXPENSE_COLUMN,
    has_exact_report_expense_quantity,
    report_expense_column_status,
    report_money_columns,
    report_numeric_columns,
)
from russian_given_names import GIVEN_NAMES


REDACTED_PHONE = "[redacted-phone]"
REDACTED_EMAIL = "[redacted-email]"
REDACTED_NAME = "[redacted-name]"
REDACTED_ADDRESS = "[redacted-address]"

_NAME_KEYS = frozenset({
    "name",
    "firstname",
    "lastname",
    "middlename",
    "fio",
    "clientname",
    "ownername",
    "doctorname",
    "username",
    "contactperson",
    "client",
    "owner",
    "фио",
    "владелец",
    "владелецпитомца",
    "хозяин",
    "клиент",
    "имяклиента",
    "имявладельца",
    "фамилия",
    "отчество",
    "фамилияимяотчество",
    "полноеимя",
    "контактноелицо",
})
_PHONE_KEYS = frozenset({
    "phone",
    "cellphone",
    "homephone",
    "workphone",
    "ownerphone",
    "doctorphone",
    "телефон",
    "телефонклиента",
    "телефонвладельца",
    "мобильный",
    "мобильныйтелефон",
    "контактныйтелефон",
    "номертелефона",
})
_REPORT_QUANTITY_KEYS = frozenset({"количество", "count", "qty"})
_REPORT_QUANTITY_ALIASES = frozenset({"кол-во", "продано, шт."})
_REPORT_QUANTITY_AMBIGUOUS_WORDS = frozenset({
    "контакт", "контактов", "contact", "contacts", "идентификатор",
    "идентификаторов", "identifier", "identifiers", "карта", "карте",
    "карт", "card", "cards", "client", "clients", "owner", "owners",
    "клиент", "клиента", "клиентов", "владелец", "владельца",
    "владельцев", "хозяин", "хозяина", "хозяев",
})
_BARE_PHONE_LENGTH_COUNT_RE = re.compile(r"[0-9]{10,11}\Z")
_REPORT_MONEY_DECIMAL_RE = re.compile(
    r"[+-]?(?:\d{1,9}|\d{1,3}(?:[ \u00a0\u202f]\d{3}){1,2})[.,]\d{2}0{8}\Z"
)
_EMAIL_KEYS = frozenset({"email", "mail", "почта", "электроннаяпочта", "емейл", "имейл"})
_ADDRESS_KEYS = frozenset({"address", "адрес", "адресклиента", "адресдоставки"})
_NOT_A_PERSON = object()

_ENTITY_BY_KEY: dict[str, object] = {
    "client": "client", "clients": "client", "debtors": "client",
    "inactiveclients": "client", "owner": "client",
    "user": "user", "users": "user", "doctor": "user",
    "pet": "pet", "pets": "pet", "inactivepets": "pet", "patient": "pet",
    "supplier": "supplier", "suppliers": "supplier",
    "vaccination": _NOT_A_PERSON, "vaccinations": _NOT_A_PERSON,
    "role": _NOT_A_PERSON, "roles": _NOT_A_PERSON,
    "type": _NOT_A_PERSON, "types": _NOT_A_PERSON,
    "pettype": _NOT_A_PERSON, "pettypes": _NOT_A_PERSON,
    "breed": _NOT_A_PERSON, "breeds": _NOT_A_PERSON,
    "good": _NOT_A_PERSON, "goods": _NOT_A_PERSON,
    "goodgroup": _NOT_A_PERSON, "goodgroups": _NOT_A_PERSON,
    "unit": _NOT_A_PERSON, "units": _NOT_A_PERSON,
    "diagnosis": _NOT_A_PERSON, "diagnoses": _NOT_A_PERSON,
    "clinic": _NOT_A_PERSON, "clinics": _NOT_A_PERSON,
    "city": _NOT_A_PERSON, "cities": _NOT_A_PERSON,
    "street": _NOT_A_PERSON, "streets": _NOT_A_PERSON,
}

_NESTED_ID_IN_PARENT = {
    "owner": ("owner_id", "client_id"),
    "client": ("client_id",),
    "patient": ("patient_id", "pet_id"),
    "doctor": ("doctor_id", "user_id"),
    "user": ("user_id", "doctor_id"),
}

_FIELD_ADDRESS: dict[str, tuple[str, tuple[str, ...]]] = {
    "ownername": ("client", ("owner_id", "client_id")),
    "ownerphone": ("client", ("owner_id", "client_id")),
    "owner": ("client", ("owner_id", "client_id")),
    "clientname": ("client", ("client_id",)),
    "client": ("client", ("client_id",)),
    "doctorname": ("user", ("doctor_id", "user_id")),
    "doctorphone": ("user", ("doctor_id", "user_id")),
    "username": ("user", ("user_id",)),
}

_ENTITY_ONLY_KEYS = {"nickname": "user"}

_PLACEHOLDER_FIELD_RE = re.compile(r"^[A-Za-z0-9_]+$")

_FREE_TEXT_KEYS = frozenset({
    "description",
    "diagnos",
    "diagnosis",
    "diagnostext",
    "diagnostypetext",
    "diagnosistitles",
    "diagnoses",
    "unresolveddiagnosisids",
    "recomendation",
    "recommendation",
    "treatment",
    "healingprocess",
    "vaccinename",
    "comment",
    "note",
    "notes",
    "deathnote",
})
_REPORT_UNTRUSTED_TEXT_KEYS = _FREE_TEXT_KEYS | frozenset({
    "комментарий", "описание", "заметка", "примечание",
})

_EMAIL_RE = re.compile(r"(?i)\b[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}\b")
_DATE_OR_DATETIME_RE = re.compile(
    r"(?<!\d)(?:"
    r"(?:19\d{2}|20\d{2}|2100)-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])"
    r"|(?:0[1-9]|[12]\d|3[01])\.(?:0[1-9]|1[0-2])\.(?:19\d{2}|20\d{2}|2100)"
    r")(?:[T\s](?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):?[0-5]\d)?)?(?!\d)"
)
_OWNER_PHRASE_RE = re.compile(
    r"(?u)\b(?i:(?:владелец|хозяин|owner))\s+[A-ZА-ЯЁ][A-Za-zА-Яа-яЁё.\-]+(?:\s+[A-ZА-ЯЁ][A-Za-zА-Яа-яЁё.\-]+){0,2}"
)
_NAME_PART = r"(?:[А-ЯЁ][А-ЯЁа-яё]{1,30}|[A-Z][A-Za-z]{1,30})"
_NAME_TAIL = r"(?:[А-ЯЁ][А-ЯЁа-яё]{0,30}|[A-Z][A-Za-z]{0,30}|[а-яё]{1,30}|[a-z]{1,30})"
_SOFT_PUNCTUATION = {
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-",
    "\u2018": "'", "\u2019": "'", "\u02bc": "'",
}
_NAME_JOINERS = "['" + re.escape("-" + "".join(_SOFT_PUNCTUATION)) + "]"
_NAME_WORD = rf"(?:[А-ЯЁA-Z]{_NAME_JOINERS}{_NAME_PART}|{_NAME_PART}(?:{_NAME_JOINERS}{_NAME_TAIL})*)"
_NAME_LEFT_EDGE = rf"(?<!\w)(?<!\w{_NAME_JOINERS})"
_NAME_RIGHT_EDGE = rf"(?!\w)(?!{_NAME_JOINERS}\w)"
_FULL_NAME_RE = re.compile(
    rf"(?u)(?=({_NAME_LEFT_EDGE}{_NAME_WORD}\s+{_NAME_WORD}\s+{_NAME_WORD}{_NAME_RIGHT_EDGE}))"
)
_EXPLICIT_FIO_LABEL_RE = re.compile(
    r"(?iu)(?<!\w)фио(?:\s*(?:[^\w\s]|_)+\s*|\s+)(?=[А-ЯЁA-Z])"
)
_INITIALS_RE = re.compile(
    rf"(?u){_NAME_LEFT_EDGE}{_NAME_WORD}\s+[A-ZА-ЯЁ]\.?\s?[A-ZА-ЯЁ]\.?{_NAME_RIGHT_EDGE}"
)
_PATRONYMIC_RE = re.compile(
    rf"(?u){_NAME_LEFT_EDGE}{_NAME_WORD}\s+[А-ЯЁ][а-яёА-ЯЁ]*?"
    rf"(?i:ович|евич|ич|овна|евна|ична|инична){_NAME_RIGHT_EDGE}"
)
_STREET_MARKER_RE = re.compile(
    r"(?ui)\b(?:ул\.|улица|пр-?т|проспект|пер\.|переулок|ш\.|шоссе|б-р|бульвар)"
)
_ADDRESS_RE = re.compile(
    r"(?ui)(?:\bг\.\s?[А-ЯЁ][а-яё\-]+[,\s]+)?"
    r"(?:ул\.|улица|пр-?т|проспект|пер\.|переулок|ш\.|шоссе|б-р|бульвар)\s?[А-ЯЁа-яё0-9\-\s.]{2,40}?"
    r"[,\s]+д\.?\s?\d+[А-Яа-я]?(?:[,\s]+(?:кв\.?|оф\.?)\s?\d+)?"
)
_MARKER_WORDS = frozenset({
    "без", "фио",
    "ооо", "зао", "пао", "ао", "нко", "ано", "ип", "пк", "фгбу", "гбу", "муп",
    "llc", "ltd", "inc",
    "клиника", "ветклиника", "аптека", "центр", "госпиталь", "лаборатория",
    "сеть", "филиал", "отделение", "clinic", "pharma",
    "святой", "святая", "преподобный", "блаженный", "день",
})
_REPORT_TECHNICAL_WORDS = frozenset({
    "на", "от", "использование", "рентген", "серия", "анестезия", "шапочка",
    "стационарные", "мелоксиветом", "обработка", "тест-экспресс",
    "панлейкопению", "овг", "цвк", "рм", "dhppi",
})
_REPORT_TECHNICAL_INITIALS = {
    "dhppi": frozenset({"LR"}),
    "рм": frozenset({"НА"}),
    "мелоксиветом": frozenset({"OR"}),
    "обработка": frozenset({"ОТ"}),
    "стационарные": frozenset({"РМ"}),
    "тест-экспресс": frozenset({"НА"}),
    "панлейкопению": frozenset({"AГ"}),
    "анестезия": frozenset({"II", "IV"}),
}
_PLACE_WORDS = frozenset({
    "улица", "ул", "проспект", "пр", "переулок", "пер", "шоссе", "бульвар",
    "площадь", "сквер", "парк", "поселок", "село", "деревня", "станция",
    "район", "микрорайон", "город", "г",
})
_TAIL_WORDS = frozenset({
    "плюс", "люкс", "сервис", "групп", "трейд", "фарм", "вет", "эконом",
    "премиум", "plus", "group", "vet",
})
_PAIR_WORD_RE = re.compile(r"(?u)[^\W\d_]+(?:['\-][^\W\d_]+)*")
_LOWER_PATRONYMIC_RE = re.compile(
    r"(?ui)\b([^\W\d_]{2,31})\s+([^\W\d_]*?(?:ович|евич|овна|евна|ична|инична))\b"
)


def _fold(word: str) -> str:
    return word.lower().replace("ё", "е")


def _is_given_name(word: str) -> bool:
    folded = _fold(word)
    if folded in GIVEN_NAMES:
        return True
    return any(part in GIVEN_NAMES for part in folded.split("-") if part)


def _starts_capitalised(word: str) -> bool:
    head = word[0]
    return head.isupper() or (word.isupper() and head.isalpha())


def _blocks_pair(word: str, *, is_second: bool) -> bool:
    folded = _fold(word)
    if folded in _MARKER_WORDS or folded in _PLACE_WORDS:
        return True
    return is_second and folded in _TAIL_WORDS


def _redact_full_names(text: str, *, skip_generic: bool = False) -> str:
    parts: list[str] = []
    position = 0
    for match in _FULL_NAME_RE.finditer(text):
        start, end = match.span(1)
        if start < position:
            continue
        words = match.group(1).split()
        if _fold(words[0]) == "фио" and not any(
            _fold(word) in _MARKER_WORDS for word in words[1:]
        ):
            name_start = start + match.group(1).index(words[1], len(words[0]))
            following = _FULL_NAME_RE.match(text, name_start)
            if following and not skip_generic:
                continue
            if following:
                end = following.end(1)
            parts.extend((text[position:name_start], REDACTED_NAME))
            position = end
            continue
        if skip_generic:
            continue
        if any(_fold(word) in _MARKER_WORDS for word in words):
            continue
        tail = text[end:]
        next_word = tail.split(maxsplit=1)[0] if tail and tail[0].isspace() and tail.split() else ""
        technical_prefix_before_name = (
            any(_fold(word) in _REPORT_TECHNICAL_WORDS for word in words[:2])
            and not _is_given_name(words[1])
            and (_is_given_name(words[2]) or _is_given_name(next_word))
        )
        technical_nomenclature = (
            not any(_is_given_name(word) for word in words)
            and any(_fold(word) in _REPORT_TECHNICAL_WORDS for word in words)
            and _fold(words[1]) in _REPORT_TECHNICAL_WORDS
            and (words[2].isupper()
                 or (words[0].isupper() and len(words[0]) <= 3))
        )
        if technical_prefix_before_name or technical_nomenclature:
            continue
        parts.extend((text[position:start], REDACTED_NAME))
        position = end
    parts.append(text[position:])
    return "".join(parts)


def _catalog_may_skip_generic_triple(text: str, titles: frozenset[str]) -> bool:
    """Only an exact uppercase title without a stronger person signal qualifies."""
    return (
        text in titles
        and text.isupper()
        and _FULL_NAME_RE.search(text) is not None
        and _EXPLICIT_FIO_LABEL_RE.search(text) is None
        and _OWNER_PHRASE_RE.search(text) is None
        and _PATRONYMIC_RE.search(text) is None
        and redact_given_name_pairs(text) == text
    )


def _redact_initials(match: re.Match[str]) -> str:
    if _fold(match.group(0).split()[0]) in _MARKER_WORDS:
        return match.group(0)
    return REDACTED_NAME


def _redact_report_initials(match: re.Match[str]) -> str:
    first, code = match.group(0).split(maxsplit=1)
    if "." not in code and code in _REPORT_TECHNICAL_INITIALS.get(_fold(first), ()):
        return match.group(0)
    return _redact_initials(match)


def _normalize_soft_punctuation(text: str) -> str:
    for source, target in _SOFT_PUNCTUATION.items():
        text = text.replace(source, target)
    return text


def redact_given_name_pairs(text: str) -> str:
    """Redact a capitalised pair when one of its words is a known given name.

    Stage 277, the form stage 275 could not take. Overlapping pairs are all
    considered: in `ООО Вера Иванова` the first pair is blocked by the legal
    form and the second is not, and a scanner that consumed the first would
    never look at the second.
    """
    words = [(match.start(), match.end(), match.group(0)) for match in _PAIR_WORD_RE.finditer(text)]
    spans: list[tuple[int, int]] = []
    for index in range(len(words) - 1):
        left_start, left_end, left = words[index]
        right_start, right_end, right = words[index + 1]
        separator = text[left_end:right_start]
        if not separator or separator.strip():
            continue
        if not (_starts_capitalised(left) and _starts_capitalised(right)):
            continue
        if _blocks_pair(left, is_second=False) or _blocks_pair(right, is_second=True):
            continue
        if index and _fold(words[index - 1][2]) in _PLACE_WORDS:
            continue
        if not (_is_given_name(left) or _is_given_name(right)):
            continue
        spans.append((left_start, right_end))

    if not spans:
        return text
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    parts: list[str] = []
    position = 0
    for start, end in merged:
        parts.append(text[position:start])
        parts.append(REDACTED_NAME)
        position = end
    parts.append(text[position:])
    return "".join(parts)


def _normalize_key(key: str) -> str:
    return "".join(ch for ch in key.lower() if ch.isalnum())


def _positive_id(value: object) -> int | None:
    """Идентификатор приходит от апстрима — в адрес пускаем только целое > 0.

    Плейсхолдер разбирают регексом на стороне приложения: чужое двоеточие или
    скобка сломали бы разбор, а не просто выглядели плохо.
    """
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _placeholder_field(key: str) -> str | None:
    """Сегмент имени поля — имя колонки ответа, а не ключ классификатора.

    `_normalize_key` выбрасывает подчёркивания (`last_name` → `lastname`) и
    для адреса не годится: приложение резолвит по тому имени, которое видит.
    Регистр тоже сохраняется: `camelCase` встречается в ответах наравне со
    `snake_case`, и `firstname` — ключ, которого в ответе нет. Русский ключ
    адресом стать не может: падаем на необратимую маску.
    """
    candidate = key.strip()
    return candidate if _PLACEHOLDER_FIELD_RE.match(candidate) else None


def _record_address(
    mapping: Mapping, *, key: str | None, inherited: tuple | None, parent: Mapping | None
) -> tuple | None:
    """Чья это запись и какой у неё идентификатор."""
    entity = _ENTITY_BY_KEY.get(_normalize_key(key or "")) if key else None
    if entity is None:
        if inherited is not None and inherited[1] is None and isinstance(inherited[0], str):
            record_id = _positive_id(mapping.get("id"))
            if record_id is not None:
                return (inherited[0], record_id)
        return inherited
    if entity is _NOT_A_PERSON:
        return (_NOT_A_PERSON, None)
    record_id = _positive_id(mapping.get("id"))
    if record_id is None and isinstance(parent, Mapping):
        for parent_field in _NESTED_ID_IN_PARENT.get(_normalize_key(key or ""), ()):
            record_id = _positive_id(parent.get(parent_field))
            if record_id is not None:
                break
    return (entity, record_id)


ADDRESSED_PLACEHOLDER_ENTITIES = frozenset({"client", "user", "pet", "supplier"})
_ADDRESSED_PLACEHOLDER_RE = re.compile(
    r"\[(?:" + "|".join(sorted(ADDRESSED_PLACEHOLDER_ENTITIES)) + r"):[1-9]\d*:[A-Za-z0-9_]+\]"
)
_ARGUMENT_SCAN_MAX_DEPTH = 50


def build_addressed_placeholder(entity: str, record_id: int, field: str) -> str:
    """`[сущность:id:поле]` — единственное место, где формат собирается."""
    return f"[{entity}:{record_id}:{field}]"


def contains_addressed_placeholder(value: Any, _depth: int = 0, _seen: set | None = None) -> bool:
    """Есть ли в значении адресный плейсхолдер — с обходом вглубь.

    Ключи словарей проверяются наравне со значениями: плейсхолдер в ключе тоже
    уедет наверх. Нестроковые скаляры не разворачиваются в текст — `42` не
    должно случайно совпасть ни с чем.

    Цикл и слишком глубокая структура — не повод падать с `RecursionError`
    посреди обхода: это `ToolInputError` до вызова инструмента.
    """
    if isinstance(value, str):
        return _ADDRESSED_PLACEHOLDER_RE.search(value) is not None
    if not isinstance(value, (dict, list, tuple)):
        return False
    if _depth >= _ARGUMENT_SCAN_MAX_DEPTH:
        raise ToolInputError(
            "Tool arguments are nested too deeply to check for placeholders."
        )
    seen = set() if _seen is None else _seen
    marker = id(value)
    if marker in seen:
        raise ToolInputError("Tool arguments contain a cycle and cannot be checked.")
    seen = seen | {marker}
    items = (
        [item for pair in value.items() for item in pair]
        if isinstance(value, dict)
        else list(value)
    )
    return any(
        contains_addressed_placeholder(item, _depth + 1, seen) for item in items
    )


def _addressed_placeholder(
    key: str, *, record: Mapping | None, address: tuple | None
) -> str | None:
    """`[сущность:id:поле]` — или None, если адресовать нечем."""
    override = _FIELD_ADDRESS.get(_normalize_key(key))
    if override is not None and isinstance(record, Mapping):
        entity, id_fields = override
        record_id = next(
            (found for field in id_fields if (found := _positive_id(record.get(field)))),
            None,
        )
    elif address is not None:
        entity, record_id = address
    else:
        return None
    if not isinstance(entity, str) or record_id is None:
        return None
    field = _placeholder_field(key)
    return build_addressed_placeholder(entity, record_id, field) if field else None


def _redaction_for_key(key: str, *, entity: object = None) -> str | None:
    normalized = _normalize_key(key)
    required_entity = _ENTITY_ONLY_KEYS.get(normalized)
    if required_entity is not None:
        return REDACTED_NAME if entity == required_entity else None
    if normalized in _NAME_KEYS:
        return REDACTED_NAME
    if normalized in _PHONE_KEYS:
        return REDACTED_PHONE
    if normalized in _EMAIL_KEYS:
        return REDACTED_EMAIL
    if normalized in _ADDRESS_KEYS:
        return REDACTED_ADDRESS
    return None


def _is_free_text_key(key: str) -> bool:
    return _normalize_key(key) in _FREE_TEXT_KEYS


def sanitize_text(text: str) -> str:
    """Scrub only explicit PII patterns from whitelist free-text fields."""
    if not text:
        return text
    date_spans = [match.span() for match in _DATE_OR_DATETIME_RE.finditer(text)]
    email_spans = [match.span() for match in _EMAIL_RE.finditer(text)]
    redactions = [(start, end, REDACTED_EMAIL) for start, end in email_spans]
    for phone_match in iter_phone_matches(text):
        start, end = phone_match.span()
        if any(
            date_start <= start and end <= date_end
            for date_start, date_end in date_spans
        ):
            continue
        date_free = _DATE_OR_DATETIME_RE.sub("", text[start:end])
        if not any(char.isdigit() for char in date_free):
            continue

        phone_fragments = [(start, end)]
        for email_start, email_end in email_spans:
            fragments_without_email: list[tuple[int, int]] = []
            for fragment_start, fragment_end in phone_fragments:
                if fragment_end <= email_start or fragment_start >= email_end:
                    fragments_without_email.append((fragment_start, fragment_end))
                    continue
                if fragment_start < email_start:
                    fragments_without_email.append((fragment_start, email_start))
                if email_end < fragment_end:
                    fragments_without_email.append((email_end, fragment_end))
            phone_fragments = fragments_without_email
        redactions.extend(
            (fragment_start, fragment_end, REDACTED_PHONE)
            for fragment_start, fragment_end in phone_fragments
        )

    sanitized_parts: list[str] = []
    position = 0
    for start, end, replacement in sorted(redactions, key=lambda item: (item[0], -item[1])):
        if start < position:
            continue
        sanitized_parts.append(text[position:start])
        sanitized_parts.append(replacement)
        position = end
    sanitized_parts.append(text[position:])
    sanitized = "".join(sanitized_parts)
    sanitized = _OWNER_PHRASE_RE.sub(lambda _m: f"owner {REDACTED_NAME}", sanitized)
    sanitized = _INITIALS_RE.sub(_redact_initials, sanitized)
    return sanitized


def sanitize_report_value(text: str, *, trusted_titles: frozenset[str] = frozenset()) -> str:
    """Clean a value from a report, whatever column it arrived in.

    Stage 275, layer two. A generated report names its columns itself, so the
    column name cannot be relied on; what is left is the value. Emails and
    phone-shaped numbers are recognisable enough to remove outright. Names are
    only taken in the forms that cannot be mistaken for a company or a street:
    three capitalised words, or a surname with initials.
    """
    if not text:
        return text
    if text in trusted_titles and _EXPLICIT_FIO_LABEL_RE.search(text):
        return REDACTED_NAME
    catalog_match = _catalog_may_skip_generic_triple(text, trusted_titles)
    cleaned = _normalize_soft_punctuation(text)
    cleaned = _EMAIL_RE.sub(REDACTED_EMAIL, cleaned)
    cleaned = _ADDRESS_RE.sub(REDACTED_ADDRESS, cleaned)
    if not _STREET_MARKER_RE.search(cleaned):
        cleaned = _redact_full_names(cleaned, skip_generic=catalog_match)
        cleaned = _PATRONYMIC_RE.sub(REDACTED_NAME, cleaned)
        cleaned = _INITIALS_RE.sub(_redact_report_initials, cleaned)

    cleaned = redact_given_name_pairs(cleaned)
    cleaned = _LOWER_PATRONYMIC_RE.sub(
        lambda match: REDACTED_NAME if _is_given_name(match.group(1)) else match.group(0),
        cleaned,
    )

    return redact_phone_numbers(cleaned, REDACTED_PHONE)


def sanitize_report_column_name(text: str) -> str:
    """Generated labels are arbitrary text, so street-marker exemptions cannot hide a name."""
    cleaned = _redact_full_names(sanitize_report_value(text))
    cleaned = _PATRONYMIC_RE.sub(REDACTED_NAME, cleaned)
    return _INITIALS_RE.sub(_redact_report_initials, cleaned)


def sanitize_report_cell(
    column: str, value: str, *, trusted_titles: frozenset[str] = frozenset()
) -> str:
    """Clean one report cell the way a report row is cleaned.

    Stage 276: a CSV export is a report with its column names in the header
    row. Same two layers, same order — the name decides first, then the value.
    """
    if column in _report_decimal_columns([column]) and _safe_report_decimal_cell(column, value):
        return value
    return _sanitize_value(
        value, key=column or None, report_mode=True, quantity_cell=True,
        trusted_titles=trusted_titles,
    )


def _safe_report_money_decimal(value: str) -> bool:
    """Only fixed-scale amounts whose phone matches lie within the fraction."""
    return bool(
        _REPORT_MONEY_DECIMAL_RE.fullmatch(value)
        and all(match.start() > max(value.find("."), value.find(","))
                for match in iter_phone_matches(value))
    )


def _is_report_quantity_alias(column: str | None) -> bool:
    return column is not None and column.strip().casefold() in _REPORT_QUANTITY_ALIASES


def _safe_report_decimal_cell(column: str, value: str) -> bool:
    if column == REPORT_EXPENSE_COLUMN:
        return has_exact_report_expense_quantity(value)
    if _is_report_quantity_alias(column):
        return not value.startswith(("+", "-")) and _safe_report_money_decimal(value)
    if _is_extended_quantity_heading(column) and column not in report_money_columns([column]):
        return not value.startswith(("+", "-")) and bool(_REPORT_MONEY_DECIMAL_RE.fullmatch(value))
    return _safe_report_money_decimal(value)


def _is_extended_quantity_heading(column: str) -> bool:
    words = set(re.findall(r"[^\W_]+", column.casefold()))
    return (
        column.strip().casefold() not in _REPORT_QUANTITY_KEYS
        and bool(words & _REPORT_QUANTITY_KEYS)
        and not words & _REPORT_QUANTITY_AMBIGUOUS_WORDS
    )


def _report_decimal_columns(columns: Any) -> set[str]:
    """Vetted money and fixed-scale quantity headings."""
    return report_money_columns(columns) | {
        name for name in report_numeric_columns(columns, inferred_titles=_REPORT_QUANTITY_ALIASES)
        if (name.strip().casefold() in _REPORT_QUANTITY_KEYS
            or _is_report_quantity_alias(name) or _is_extended_quantity_heading(name))
    }


_ENTITY_BY_TOOL = {
    "get_client_by_id": "client",
    "get_client_profile": "client",
    "get_pet_by_id": "pet",
    "get_pet_profile": "pet",
    "get_user_by_id": "user",
    "get_supplier_by_id": "supplier",
}


def sanitize_tool_result(
    payload: Any, *, report_mode: bool = False, tool_name: str | None = None,
    trusted_titles: frozenset[str] = frozenset(),
    expense_column_confirmed: bool | None = None,
) -> Any:
    """Recursively sanitize structured fields and whitelist free-text fields.

    `report_mode` turns on the value-level cleaning that report rows need and
    ordinary tools must not get: their fields are predictable, and scrubbing
    every value there would cost real data for no gain.
    """
    entity = _ENTITY_BY_TOOL.get(tool_name or "")
    report_data = tool_name == "get_report_ai_job_data"
    if report_data and report_mode and expense_column_confirmed is None:
        expense_column_confirmed = report_expense_column_status(payload) == "confirmed"
    return _sanitize_value(
        payload, report_mode=report_mode, address=(entity, None) if entity else None,
        quantity_path="root" if report_data else None,
        numeric_columns={REPORT_EXPENSE_COLUMN} if report_data and expense_column_confirmed else None,
        trusted_titles=trusted_titles if report_data else frozenset(),
    )


def _sanitize_value(
    value: Any,
    *,
    key: str | None = None,
    report_mode: bool = False,
    address: tuple | None = None,
    record: Mapping | None = None,
    quantity_path: str | None = None,
    quantity_cell: bool = False,
    numeric_columns: set[str] | None = None,
    trusted_titles: frozenset[str] = frozenset(),
) -> Any:
    """`address` — чья запись сейчас разбирается, `record` — сама запись.

    Этап 308: без этих двух маска не может сказать, о ком речь. `address`
    наследуется вложенными значениями, `record` нужен полям, чей владелец —
    не та запись, в которой они лежат (`doctor_name` внутри строки о питомце).
    """
    if report_mode and quantity_path == "row_cell" and value is not None and key:
        if _normalize_key(key) in _PHONE_KEYS:
            return REDACTED_PHONE
    if isinstance(value, Mapping):
        child_address = _record_address(value, key=key, inherited=address, parent=record)
        child_numeric_columns = numeric_columns
        if quantity_path == "data":
            child_numeric_columns = _report_decimal_columns(value.get("columns"))
            child_numeric_columns.update(numeric_columns or ())
        cleaned = {}
        generated_columns = report_mode and key in {"rows", "preview_example_row"}
        for child_key, child_value in value.items():
            public_key = sanitize_report_column_name(child_key) if generated_columns and isinstance(child_key, str) else child_key
            if public_key in cleaned:
                raise ValueError("Report column names collide after depersonalization")
            cleaned[public_key] = _sanitize_value(
                child_value,
                key=str(child_key),
                report_mode=report_mode,
                address=child_address,
                record=value,
                quantity_path=(
                    "data" if quantity_path == "root" and child_key == "data"
                    else "rows" if quantity_path == "data" and child_key == "rows"
                    else "row_cell" if quantity_path == "rows" and key == "rows"
                    else None
                ),
                quantity_cell=quantity_cell and key == "rows",
                numeric_columns=child_numeric_columns,
                trusted_titles=trusted_titles,
            )
        return cleaned
    if isinstance(value, (list, tuple)):
        item_path = quantity_path
        if item_path == "row_cell" and (key == REPORT_EXPENSE_COLUMN or _is_report_quantity_alias(key)):
            item_path = None
        cleaned = [
            _sanitize_value(
                item, key=key, report_mode=report_mode, address=address, record=record,
                quantity_path=item_path,
                quantity_cell=quantity_cell or quantity_path == "rows",
                numeric_columns=numeric_columns,
                trusted_titles=trusted_titles,
            )
            for item in value
        ]
        if report_mode and key == "columns":
            names = set()
            for index, original in enumerate(value):
                name = original if isinstance(original, str) else original.get("name") if isinstance(original, Mapping) else None
                if not isinstance(name, str):
                    continue
                public_name = sanitize_report_column_name(name)
                if public_name in names:
                    raise ValueError("Report column names collide after depersonalization")
                names.add(public_name)
                if isinstance(original, str):
                    cleaned[index] = public_name
                else:
                    cleaned[index]["name"] = public_name
        return cleaned
    if not isinstance(value, str):
        return value

    if _ADDRESSED_PLACEHOLDER_RE.fullmatch(value):
        return value

    entity = address[0] if address else None
    if key and _is_free_text_key(key):
        cleaned = sanitize_text(value)
        return sanitize_report_value(cleaned) if report_mode else cleaned
    if entity is _NOT_A_PERSON and not report_mode:
        return value
    if key:
        replacement = _redaction_for_key(key, entity=entity)
        if replacement is not None:
            return _addressed_placeholder(key, record=record, address=address) or replacement
    if report_mode:
        if (
            quantity_path == "row_cell"
            and key is not None
            and numeric_columns is not None
            and key in numeric_columns
            and _safe_report_decimal_cell(key, value)
        ):
            return value
        if (
            quantity_cell
            and report_mode
            and key is not None
            and key.strip().casefold() in _REPORT_QUANTITY_KEYS
            and _BARE_PHONE_LENGTH_COUNT_RE.fullmatch(value)
        ):
            return value
        return sanitize_report_value(
            value,
            trusted_titles=(
                trusted_titles
                if (quantity_path == "row_cell" or quantity_cell)
                and _normalize_key(key or "") not in _REPORT_UNTRUSTED_TEXT_KEYS
                else frozenset()
            ),
        )
    return value
