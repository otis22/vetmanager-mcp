import asyncio
import json
import time
from datetime import date, timedelta
from typing import Annotated, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult
from pydantic import BeforeValidator, StringConstraints

from filters import OptionalFilterList, OptionalJsonList
from filters import (
    FILTER_FIELDS_BY_ENTITY,
    build_list_query_params,
    eq as _filter_eq,
    gte as _filter_gte,
    in_ as _filter_in,
    lt as _filter_lt,
    validate_filter_properties,
    validate_sort_properties,
)
from exceptions import HostResolutionTimeoutError, ToolInputError, VetmanagerTimeoutError, reportable_error
from service_metrics import record_tool_call
from tools.crud_helpers import crud_get_by_id, crud_create, crud_update, unwrap_single_record
from tools.laboratory_results import register as register_laboratory_results
from tools.medical_card_attachments import find_card_image
from tools.medical_card_image import image_preview_message, load_card_image
from runtime_auth import get_current_runtime_credentials
from validators import (
    DiagnosisIdParam,
    DiagnosisTypeParam,
    LimitParam,
    PositiveReferenceIdParam,
    is_relative_date_param,
    parse_date_param,
)
from clinic_timezone import clinic_local_today
from vetmanager_client import VetmanagerClient, VetmanagerError

_MC_ENDPOINT = "/rest/api/MedicalCards"
_MC_KEY = "medicalCards"
_CLIENT_PETS_PAGE_SIZE = 100
_CLIENT_PETS_MAX_PAGES = 20
_PREVIEW_CARD_TIMEOUT_SECONDS = 5
_DEFAULT_DATE_SORT = [
    {"property": "date_create", "direction": "ASC"},
    {"property": "id", "direction": "ASC"},
]


def _card_id_input(value: object) -> object:
    if isinstance(value, (bool, float)):
        raise ToolInputError("medical card ID must be an integer")
    return value


_CardIdInput = Annotated[int, BeforeValidator(_card_id_input)]

_DIAGNOSES_TYPE_ERROR = "Cannot assign int to property Entity\\MedicalCard\\Diagnoses::$diagnoses of type array"

_DIAGNOSIS_TYPES = (1, 2, 3, 4)
_DEFAULT_DIAGNOSIS_TYPE = 1
_DIAGNOSIS_CATALOGUE_HINT = (
    "Diagnosis ids come from get_diagnoses; free text belongs in 'diagnosis_text'."
)


def _diagnos_field(diagnosis_ids: list[int], diagnosis_type: int) -> str:
    """Build the `diagnos` value, or refuse before anything reaches the API."""
    if type(diagnosis_type) is not int or diagnosis_type not in _DIAGNOSIS_TYPES:
        raise ToolInputError(
            f"'diagnosis_type' must be one of {', '.join(str(t) for t in _DIAGNOSIS_TYPES)}"
            f" (1 final, 2 preliminary, 3 differential, 4 probable), got {diagnosis_type}."
        )
    if not isinstance(diagnosis_ids, list):
        raise ToolInputError(
            f"'diagnosis_ids' takes a list of diagnosis ids, got {type(diagnosis_ids).__name__}."
            f" {_DIAGNOSIS_CATALOGUE_HINT}"
        )
    if not diagnosis_ids:
        raise ToolInputError(
            "'diagnosis_ids' must name at least one diagnosis; an empty list is not a way"
            " to clear the diagnosis, and clearing it is not supported by this tool."
            f" {_DIAGNOSIS_CATALOGUE_HINT}"
        )
    for value in diagnosis_ids:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ToolInputError(
                f"'diagnosis_ids' takes positive diagnosis ids, got {value!r}."
                f" {_DIAGNOSIS_CATALOGUE_HINT}"
            )
    return json.dumps(
        [{"id": value, "type": diagnosis_type} for value in diagnosis_ids],
        separators=(",", ":"),
    )


def _refuse_legacy_diagnosis(diagnosis: str) -> None:
    """The removed free-text parameter: refuse loudly instead of writing junk."""
    if diagnosis:
        raise ToolInputError(
            "'diagnosis' no longer reaches the card. The field it used to fill holds"
            " references to the clinic diagnosis catalogue, so free text written there"
            " pointed at nothing and a bare number crashed the save."
            " Use 'diagnosis_ids' to record a diagnosis, or 'diagnosis_text' for a note."
        )


def _diagnosis_fields(
    diagnosis: str, diagnosis_ids: list[int] | None,
    diagnosis_type: int, diagnosis_text: str, *, on_create: bool = False,
) -> dict:
    """The diagnosis part of an outgoing payload — or a refusal, or nothing.

    Called before anything else touches the network, so a bad argument never
    costs an upstream request and never hides behind a read error.
    """
    _refuse_legacy_diagnosis(diagnosis)
    if diagnosis_text and on_create:
        raise ToolInputError(
            "'diagnosis_text' is not saved when the card is created: Vetmanager"
            " accepts the request and drops the field. Create the card first,"
            " then set the note with update_medical_card."
        )
    fields: dict = {}
    if diagnosis_ids is not None:
        fields["diagnos"] = _diagnos_field(diagnosis_ids, diagnosis_type)
    if diagnosis_text:
        fields["diagnos_text"] = diagnosis_text
    return fields


def _medical_card_update_error(exc: VetmanagerError) -> ToolError | None:
    """Translate the confirmed upstream Diagnoses type defect, and nothing else."""
    if exc.status_code == 500 and _DIAGNOSES_TYPE_ERROR in str(exc):
        return reportable_error(
            "Vetmanager did not update this medical card: its current diagnosis triggers "
            "a known upstream compatibility error. The record was not saved; do not clear "
            "the diagnosis to retry. Contact Vetmanager support or retry after their fix."
        )
    return None


def _next_day_start(value: str) -> str:
    return (date.fromisoformat(value) + timedelta(days=1)).isoformat() + " 00:00:00"


def _day_start(value: str) -> str:
    return f"{value} 00:00:00"


def _extract_medical_cards(data: dict) -> list[dict]:
    return (
        data.get(_MC_KEY)
        or data.get("medicalcards")
        or data.get("medicalcard")
        or []
    )


def _owner_history_pet_key(value: object) -> str:
    if type(value) is int and value > 0:
        return str(value)
    if isinstance(value, str) and value.isascii() and value.isdigit():
        return value.lstrip("0")
    return ""


def register(mcp: FastMCP) -> None:
    register_laboratory_results(mcp)

    @mcp.tool
    async def get_medical_cards(
        pet_id: int,
        limit: LimitParam = 20,
        offset: int = 0,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List medical card records for a specific pet.

        Args:
            pet_id: ID of the pet whose records to retrieve.
            limit: Max records to return (1–100, default 20).
            offset: Pagination offset (0–10000).
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        validate_sort_properties(sort, FILTER_FIELDS_BY_ENTITY["medicalCards"])
        validate_filter_properties(filter, FILTER_FIELDS_BY_ENTITY["medicalCards"])
        vc = VetmanagerClient()
        extra_filters: list = []
        if filter:
            extra_filters = filter if isinstance(filter, list) else []
        combined_filters = [
            _filter_eq("patient_id", str(pet_id)),
            *extra_filters,
        ]
        params = build_list_query_params(
            limit=limit,
            offset=offset,
            sort=sort,
            filters=combined_filters,
        )
        result = await vc.get(_MC_ENDPOINT, params=params)
        return result

    @mcp.tool
    async def get_medical_cards_by_date(
        date: str = "",
        date_from: str = "",
        date_to: str = "",
        clinic_id: int | None = None,
        doctor_id: int | None = None,
        creator_id: int | None = None,
        limit: LimitParam = 20,
        offset: int = 0,
        sort: OptionalFilterList = None,
    ) -> dict:
        """List medical card records by clinic-local date range.

        Use this for daily medical-card control across all branches by default.
        Pass clinic_id only when the user explicitly asks for one branch; it
        narrows results and can exclude relevant medical cards or analyses from
        other branches.

        Args:
            date: Single clinic-local day (YYYY-MM-DD or relative date).
            date_from: Start clinic-local day for range mode.
            date_to: End clinic-local day for range mode.
            clinic_id: Optional branch filter. Omit for all branches.
            doctor_id: Optional attending veterinarian ID; omit for all doctors.
            creator_id: Optional record creator ID; omit for all creators.
            limit: Max records to return (1-100, default 20).
            offset: Pagination offset (0-10000).
            sort: Optional Vetmanager sort list. Defaults to date_create ASC, id ASC.
        """
        started = time.monotonic()
        try:
            validate_sort_properties(sort, FILTER_FIELDS_BY_ENTITY["medicalCards"])
            if date and (date_from or date_to):
                raise ToolInputError("use either `date` or `date_from`/`date_to`, not both")
            if bool(date_from) != bool(date_to):
                raise ToolInputError("date_from and date_to must be provided together")
            if not date and not (date_from and date_to):
                raise ToolInputError("date or date_from/date_to is required")

            clinic_today = await clinic_local_today(
                clinic_id,
                relative=is_relative_date_param(date or date_from)
                or is_relative_date_param(date_to),
            )
            resolved_from = parse_date_param(date or date_from, today=clinic_today)
            resolved_to = parse_date_param(date or date_to, today=clinic_today)
            if resolved_from > resolved_to:
                raise ToolInputError("date_from must be on or before date_to")

            filters = [
                _filter_gte("date_create", _day_start(resolved_from)),
                _filter_lt("date_create", _next_day_start(resolved_to)),
            ]
            clinic_filter_applied = clinic_id is not None and clinic_id > 0
            if clinic_filter_applied:
                filters.append(_filter_eq("clinic_id", str(clinic_id)))
            if doctor_id is not None and doctor_id > 0:
                filters.append(_filter_eq("doctor_id", str(doctor_id)))
            if creator_id is not None and creator_id > 0:
                filters.append(_filter_eq("creator_id", str(creator_id)))

            params = build_list_query_params(
                limit=limit,
                offset=offset,
                sort=sort or _DEFAULT_DATE_SORT,
                filters=filters,
            )
        except BaseException:
            record_tool_call(
                endpoint=f"{_MC_ENDPOINT}#list", method="GET", outcome="error",
                duration_seconds=time.monotonic() - started,
                tool_name="get_medical_cards_by_date",
            )
            raise
        outcome = "success"
        try:
            result = await VetmanagerClient().get(_MC_ENDPOINT, params=params)
            if result.get("success") is False:
                outcome = "error"
            data = result.get("data", {})
            cards = _extract_medical_cards(data) if isinstance(data, dict) else []
            raw_total = data.get("totalCount") if isinstance(data, dict) else None
            total_known = raw_total is not None
            total = int(raw_total) if total_known else None
            count = len(cards)
            truncated = (offset + count) < total if total_known else None

            return {
                "success": result.get("success", True),
                "date_from": resolved_from,
                "date_to": resolved_to,
                "clinic_filter_applied": clinic_filter_applied,
                "clinic_id": clinic_id if clinic_filter_applied else None,
                "limit": limit,
                "offset": offset,
                "total": total,
                "total_known": total_known,
                "medical_cards_count": count,
                "truncated": truncated,
                "owner_context_available": False,
                "medical_cards": cards,
            }
        except VetmanagerTimeoutError as exc:
            outcome = "timeout"
            pet_fallback = (
                " If you have a small set of known pet_id values, you may "
                "sequentially try get_medical_cards for each pet with a "
                "date_create filter for the same period. This does not prove "
                "complete coverage of all pets; report incomplete coverage "
                "unless you have an independent complete pet list."
                if not isinstance(exc, HostResolutionTimeoutError) else ""
            )
            raise VetmanagerTimeoutError(
                "Vetmanager medical-card read timed out. Retry a smaller limit. "
                "For any retry, start with offset=0 and read all pages. For a "
                "date range, retry each day. Deduplicate previously "
                "collected results by medical-card ID. If a day or page still "
                "fails, report incomplete coverage. Only add doctor_id if the "
                "original request was limited to the attending veterinarian, "
                "creator_id only if it requested the record author, and "
                "clinic_id only if it requested one branch." + pet_fallback
            ) from exc
        except BaseException:
            outcome = "error"
            raise
        finally:
            record_tool_call(
                endpoint=f"{_MC_ENDPOINT}#list", method="GET", outcome=outcome,
                duration_seconds=time.monotonic() - started,
                tool_name="get_medical_cards_by_date",
            )

    @mcp.tool
    async def get_medical_cards_by_client_id(
        client_id: int,
        limit: LimitParam = 20,
        offset: int = 0,
        sort: OptionalFilterList = None,
    ) -> dict:
        """List all medical card records for all pets belonging to a client.

        Use this tool when the user asks to see medical cards / history for a
        client identified by their client ID (not a pet ID).  The tool fetches
        all pets of the client first, then returns their medical cards in a
        single aggregated response. ``medical_cards_total`` counts matching
        records before limit/offset, or is None when the upstream total is
        unavailable. ``medical_cards_has_more`` is true when records follow
        this page, false when none follow, or None when the total is unknown
        or an empty page contradicts a larger total. The public offset limit
        remains 10000 even if further records exist upstream.
        If ``pets_truncated`` is true, the pet list is incomplete. Card fields
        cover only identified pets. If none could be identified, the total
        and has-more flag are unknown.

        Args:
            client_id: Unique numeric ID of the client (owner).
            limit: Max medical cards across fetched pets (1–100, default 20).
            offset: Pagination offset (0–10000).
        """
        validate_sort_properties(sort, FILTER_FIELDS_BY_ENTITY["medicalCards"])
        vc = VetmanagerClient()

        pet_by_id: dict[str, dict] = {}
        known_pets_total = None
        pets_truncated = False
        probed_unknown_total = False
        for page_index in range(_CLIENT_PETS_MAX_PAGES):
            pet_offset = page_index * _CLIENT_PETS_PAGE_SIZE
            pet_params = build_list_query_params(
                limit=_CLIENT_PETS_PAGE_SIZE,
                offset=pet_offset,
                filters=[_filter_eq("owner_id", str(client_id))],
            )
            pets_resp = await vc.get("/rest/api/pet", params=pet_params)
            if not isinstance(pets_resp, dict) or pets_resp.get("success") is False:
                pets_truncated = True
                break
            pets_data = pets_resp.get("data")
            page_pets = pets_data.get("pet") if isinstance(pets_data, dict) else None
            if not isinstance(page_pets, list):
                pets_truncated = True
                break
            for pet in page_pets[:_CLIENT_PETS_PAGE_SIZE]:
                key = _owner_history_pet_key(pet.get("id")) if isinstance(pet, dict) else ""
                if not key or key in pet_by_id:
                    pets_truncated = True
                    continue
                pet_by_id[key] = pet

            page_total = pets_data.get("totalCount")
            if isinstance(page_total, str) and page_total.isascii() and page_total.isdigit():
                try:
                    page_total = int(page_total)
                except ValueError:
                    page_total = -1
            if page_total is not None:
                if type(page_total) is not int or page_total < 0:
                    pets_truncated = True
                    break
                if known_pets_total is not None and page_total != known_pets_total:
                    known_pets_total = max(known_pets_total, page_total)
                    pets_truncated = True
                    break
                known_pets_total = page_total

            scanned = pet_offset + len(page_pets)
            if len(page_pets) > _CLIENT_PETS_PAGE_SIZE or (
                known_pets_total is not None and scanned > known_pets_total
            ):
                pets_truncated = True
                break
            if len(page_pets) < _CLIENT_PETS_PAGE_SIZE:
                if known_pets_total is not None and scanned < known_pets_total:
                    pets_truncated = True
                break
            if known_pets_total is not None:
                if scanned == known_pets_total:
                    break
            elif probed_unknown_total:
                pets_truncated = True
                break
            else:
                probed_unknown_total = True
        else:
            pets_truncated = True

        pets_total = max(known_pets_total or 0, len(pet_by_id))
        if not pet_by_id:
            return {
                "success": True,
                "client_id": client_id,
                "pets_count": 0,
                "pets_total": pets_total,
                "pets_truncated": pets_truncated,
                "medical_cards_total": None if pets_truncated else 0,
                "medical_cards_has_more": None if pets_truncated else False,
                "medical_cards": [],
                **({"medical_cards_count": 0} if pets_truncated else {
                    "message": "No pets found for this client.",
                }),
            }

        params = build_list_query_params(
            limit=limit,
            offset=offset,
            sort=sort,
            filters=[_filter_in("patient_id", [pet["id"] for pet in pet_by_id.values()])],
        )
        cards_resp = await vc.get(_MC_ENDPOINT, params=params)
        if cards_resp.get("success") is False:
            raise reportable_error("Vetmanager refused to read medical cards for this client.")
        cards_data = cards_resp.get("data", {})
        if isinstance(cards_data, dict):
            all_cards = (
                cards_data.get(_MC_KEY)
                or cards_data.get("medicalcards")
                or []
            )
        else:
            all_cards = []
        raw_total = cards_data.get("totalCount") if isinstance(cards_data, dict) else None
        if isinstance(raw_total, bool) or not (
            isinstance(raw_total, int)
            or (isinstance(raw_total, str) and raw_total.isascii() and raw_total.isdigit())
        ):
            medical_cards_total = None
        else:
            parsed_total = int(raw_total)
            medical_cards_total = parsed_total if parsed_total >= 0 else None
        if medical_cards_total is None or (
            not all_cards and offset < medical_cards_total
        ):
            medical_cards_has_more = None
        else:
            medical_cards_has_more = offset + len(all_cards) < medical_cards_total
        for card in all_cards:
            pid = card.get("patient_id")
            pet = pet_by_id.get(_owner_history_pet_key(pid))
            if pet:
                card["_pet_alias"] = pet.get("alias") or pet.get("name") or str(pid)
                card["_pet_id"] = pid

        return {
            "success": True,
            "client_id": client_id,
            "pets_count": len(pet_by_id),
            "pets_total": pets_total,
            "pets_truncated": pets_truncated,
            "medical_cards_count": len(all_cards),
            "medical_cards_total": medical_cards_total,
            "medical_cards_has_more": medical_cards_has_more,
            "medical_cards": all_cards,
        }

    @mcp.tool
    async def get_medical_card_by_id(
        card_id: _CardIdInput | None = None,
        id: _CardIdInput | None = None,
    ) -> dict:
        """Get a medical card record by its unique ID.

        Args:
            card_id: Canonical positive numeric ID of the medical card record.
            id: Deprecated alias for card_id. Supply exactly one of id/card_id.
        """
        if (card_id is None) == (id is None):
            raise ToolInputError("Pass ровно один из id/card_id; card_id is canonical")
        card_id = card_id if card_id is not None else id
        if type(card_id) is not int or card_id <= 0:
            raise ToolInputError("card_id (or deprecated id) must be a positive integer")
        return await crud_get_by_id(_MC_ENDPOINT, card_id)

    @mcp.tool
    async def open_medical_card_image(
        card_id: _CardIdInput,
        image_ref: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$", max_length=64)],
        presentation: Literal["text", "image"] = "text",
    ) -> ToolResult:
        """Open one JPEG or PNG selected by image_ref from get_medical_card_by_id.

        Send presentation=image only when the user asks to view the image and the
        client supports image results. The default returns the original-card
        route as text. Depersonalized access cannot preview images.
        """
        if type(card_id) is not int or card_id <= 0:
            raise ToolInputError("card_id must be a positive integer")
        credentials = get_current_runtime_credentials()
        if credentials is None or not credentials.connection_id:
            return image_preview_message("Предпросмотр недоступен для текущего подключения.")
        if credentials.is_depersonalized:
            return image_preview_message("Предпросмотр недоступен в режиме деперсонализации.")
        if presentation == "text":
            return image_preview_message("Предпросмотр через MCP не запрошен.", is_error=False)
        try:
            async with asyncio.timeout(_PREVIEW_CARD_TIMEOUT_SECONDS):
                card = await crud_get_by_id(_MC_ENDPOINT, card_id, fresh=True)
        except TimeoutError:
            return image_preview_message("Ветменеджер не успел выдать исходную медкарту.")
        except VetmanagerError as exc:
            if exc.status_code in (401, 403):
                return image_preview_message("Ветменеджер отказал в доступе к медкарте.")
            return image_preview_message("Ветменеджер не выдал исходную медкарту.")
        attachment = find_card_image(card, credentials.domain, credentials.connection_id, card_id, image_ref)
        if attachment is None:
            return image_preview_message("Снимок недоступен в текущем ответе исходной медкарты.")
        return await load_card_image(attachment)

    @mcp.tool
    async def create_medical_card(
        patient_id: int,
        doctor_id: int,
        date_create: str,
        clinic_id: PositiveReferenceIdParam,
        description: str = "",
        diagnosis: str = "",
        diagnosis_ids: OptionalJsonList[DiagnosisIdParam] = None,
        diagnosis_type: DiagnosisTypeParam = _DEFAULT_DIAGNOSIS_TYPE,
        diagnosis_text: str = "",
        treatment: str = "",
        recomendation: str = "",
        admission_type: PositiveReferenceIdParam | None = None,
        meet_result_id: int = 0,
        weight: float = 0.0,
        temperature: float = 0.0,
    ) -> dict:
        """Add a new medical card record for a pet.

        Use patient_id (pet ID) to identify the animal. clinic_id is required;
        the remaining clinical fields are optional.

        A diagnosis is a reference, not a sentence: pass `diagnosis_ids` with
        ids from `get_diagnoses`. Anything the catalogue does not cover goes in
        `diagnosis_text`. The tool checks the shape of the ids, not whether the
        clinic actually has them — an unknown id is stored as written.

        Args:
            patient_id: ID of the pet (patient).
            doctor_id: ID of the veterinarian creating the record.
            date_create: Record date in YYYY-MM-DD or YYYY-MM-DD HH:MM:SS format.
            description: Clinical description / anamnesis (optional).
            diagnosis: Removed. A non-empty value is refused and names what to
                use instead; an empty one is ignored.
            diagnosis_ids: Diagnosis ids from get_diagnoses. Omit to leave the
                diagnosis alone; an empty list is refused, not treated as
                "clear it".
            diagnosis_type: How certain the diagnosis is, from the clinic
                `diagnos_types` catalogue: 1 final (default), 2 preliminary,
                3 differential, 4 probable.
            diagnosis_text: Not saved on create — Vetmanager answers 201 and
                drops the field. Set the note with update_medical_card after
                the card exists.
            treatment: Prescribed treatment (optional).
            recomendation: Recommendations for the owner (optional).
            clinic_id: ID of the clinic branch.
            admission_type: Positive numeric catalogue code of the admission
                type from combo_manual_items (optional).
            meet_result_id: Visit result code from the clinic's admission_result
                combo manual. Omit or pass 0 when no result is recorded; the
                tool sends 0 explicitly because some API versions require
                the field to be present.
            weight: Animal weight in kg at the time of visit (optional, 0 = not recorded).
            temperature: Animal body temperature in °C (optional, 0 = not recorded).
        """
        diagnosis_fields = _diagnosis_fields(
            diagnosis, diagnosis_ids, diagnosis_type, diagnosis_text, on_create=True,
        )
        payload: dict = {
            "patient_id": patient_id,
            "doctor_id": doctor_id,
            "date_create": date_create,
            "clinic_id": clinic_id,
        }
        if description:
            payload["description"] = description
        payload.update(diagnosis_fields)
        if treatment:
            payload["treatment"] = treatment
        if recomendation:
            payload["recomendation"] = recomendation
        if admission_type is not None:
            payload["admission_type"] = admission_type
        payload["meet_result_id"] = meet_result_id
        if weight:
            payload["weight"] = weight
        if temperature:
            payload["temperature"] = temperature
        return await crud_create(_MC_ENDPOINT, payload)

    @mcp.tool
    async def update_medical_card(
        card_id: int,
        description: str = "",
        diagnosis: str = "",
        diagnosis_ids: OptionalJsonList[DiagnosisIdParam] = None,
        diagnosis_type: DiagnosisTypeParam = _DEFAULT_DIAGNOSIS_TYPE,
        diagnosis_text: str = "",
        treatment: str = "",
        recomendation: str = "",
        admission_type: PositiveReferenceIdParam | None = None,
        weight: float = 0.0,
        temperature: float = 0.0,
    ) -> dict:
        """Update an existing medical card record.

        Editing a card requires the patient, doctor and clinic it already
        belongs to: Vetmanager refuses a body without them and answers
        `400 Patient does not exist` even when the patient exists and reads
        fine. This tool reads the stored card and sends those three back
        unchanged, so pass only the fields you want to change — there is no
        need to look up the pet first.

        If the stored card has no patient, doctor or clinic, the update is not
        sent and the error names what is missing; fix the card in Vetmanager
        before retrying.

        Do not use `date_edit` to verify this update: Vetmanager may leave that
        field unchanged even after a successful write. Read the changed field
        back instead.

        A diagnosis is a reference, not a sentence: pass `diagnosis_ids` with
        ids from `get_diagnoses`. Anything the catalogue does not cover goes in
        `diagnosis_text`. The tool checks the shape of the ids, not whether the
        clinic actually has them — an unknown id is stored as written.

        Args:
            card_id: ID of the medical card record to update.
            description: Updated clinical description/anamnesis.
            diagnosis: Removed. A non-empty value is refused and names what to
                use instead; an empty one is ignored.
            diagnosis_ids: Diagnosis ids from get_diagnoses; they replace the
                ones on the card. Omit to leave the diagnosis alone; an empty
                list is refused, not treated as "clear it".
            diagnosis_type: How certain the diagnosis is, from the clinic
                `diagnos_types` catalogue: 1 final (default), 2 preliminary,
                3 differential, 4 probable.
            diagnosis_text: Free-text note about the diagnosis. Stored beside
                the references, never instead of them.
            treatment: Updated treatment notes.
            recomendation: Updated recommendations for the owner.
            admission_type: Positive numeric catalogue code of the admission
                type from combo_manual_items.
            weight: Updated animal weight in kg (0 = no change).
            temperature: Updated body temperature in °C (0 = no change).
        """
        diagnosis_fields = _diagnosis_fields(
            diagnosis, diagnosis_ids, diagnosis_type, diagnosis_text,
        )
        current_response = await crud_get_by_id(_MC_ENDPOINT, card_id)
        current = unwrap_single_record(current_response, "medicalCards")
        if current is None:
            raise reportable_error("Medical card read returned no record; update was not sent.")
        required_context = ("patient_id", "doctor_id", "clinic_id")
        missing_context = [field for field in required_context if not current.get(field)]
        if missing_context:
            raise reportable_error(
                "Medical card lacks required update context: "
                + ", ".join(missing_context)
                + ". Vetmanager requires patient, doctor and clinic on every card"
                " edit; set them on the card in Vetmanager, then retry."
            )
        payload: dict = {field: current[field] for field in required_context}
        if description:
            payload["description"] = description
        payload.update(diagnosis_fields)
        if treatment:
            payload["treatment"] = treatment
        if recomendation:
            payload["recomendation"] = recomendation
        if admission_type is not None:
            payload["admission_type"] = admission_type
        if weight:
            payload["weight"] = weight
        if temperature:
            payload["temperature"] = temperature
        try:
            return await crud_update(_MC_ENDPOINT, card_id, payload)
        except VetmanagerError as exc:
            mapped_error = _medical_card_update_error(exc)
            if mapped_error is not None:
                raise mapped_error from None
            raise

    @mcp.tool
    async def get_vaccinations(
        pet_id: int,
        limit: LimitParam = 50,
    ) -> dict:
        """Get vaccination records for a pet.

        Returns up to `limit` vaccinations plus truncation metadata. The
        Vetmanager endpoint uses a top-level `pet_id` parameter.

        Args:
            pet_id: Unique numeric ID of the pet.
            limit: Max number of records to return (1–100, default 50).
        """
        vc = VetmanagerClient()
        params: dict = {"pet_id": pet_id, "limit": limit}
        result = await vc.get("/rest/api/MedicalCards/Vaccinations", params=params)
        data = result.get("data", {})
        records = data.get("medicalcards", []) if isinstance(data, dict) else []
        total_count = data.get("totalCount") if isinstance(data, dict) else None
        returned_records = records[:limit]
        returned_count = len(returned_records)
        try:
            total_count_int = int(total_count) if total_count is not None else None
        except (TypeError, ValueError):
            total_count_int = None
        if total_count_int is None:
            truncated = len(records) > returned_count or len(records) >= limit
        else:
            truncated = total_count_int > returned_count
        return {
            "pet_id": pet_id,
            "total": returned_count,
            "returnedCount": returned_count,
            "totalCount": total_count,
            "truncated": truncated,
            "vaccinations": [
                {
                    "id": r.get("id"),
                    "name": r.get("name"),
                    "date": r.get("date"),
                    "date_nexttime": r.get("date_nexttime"),
                    "vaccine_id": r.get("vaccine_id"),
                    "medcard_id": r.get("medcard_id"),
                    "doza_value": r.get("doza_value"),
                    "next_admission_id": r.get("next_admission_id"),
                    "pet_age_at_time_vaccination": r.get("pet_age_at_time_vaccination"),
                }
                for r in returned_records
            ],
        }
