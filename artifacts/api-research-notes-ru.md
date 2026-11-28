# API research notes — Vetmanager

Документ для накопления **неочевидных знаний** об API Vetmanager, которых нет напрямую в `vetmanager_openapi_v6.json` или `api_entity_reference-ru.md`. Сюда попадают: расхождения между полями разных сущностей, подводные камни фильтрации, не описанные в OpenAPI поведения, выводы из legacy PHP-кода (`../vetmanager-extjs/`).

Каждая запись: **дата — источник — суть — влияние**. Новые записи — сверху.

---

## 2026-11-28 — Синхронизация OpenAPI `4e3b0e5` и границы доверия

**Источник:** публичный `vetmanager-openapi` commit `4e3b0e5`, MCP runtime code;
решение владельца 28.11.2026. Локальная копия содержит 143 paths, 194 operations
и 86 schemas. OpenAPI документирует контракт; при расхождении окончательный
источник истины — код фактической реализации. Это не отменяет стендовую проверку
внешнего поведения и не разрешает переносить закрытую реализацию в публичный репозиторий.

- `tools/invoice.py` использует `PUT /rest/api/invoice/{id}` для `update_invoice`,
  но соответствующий PUT отсутствует в синхронизированном OpenAPI.
- `report-ai-job`, включая `POST /rest/api/report-ai-job/{id}/reject`, по-прежнему
  отсутствует в OpenAPI. Наблюдаемые ранее ответы выше остаются historical probes,
  а не доказательством неизменного текущего контракта.
- `treatment`, состав полей и связи `MedcardsTextTemplates`, параметры
  `messages/reports` и `user/anonymousList`, а также семантика `Diagnoses` против
  `MedicalCards/AllDiagnoses` требуют отдельной сверки. Наличие generic схемы не
  закрывает эти пробелы.
- `MedicalCards/MedicalcardItemByClient` исследуется только после диагностики
  таймаутов 496; `laboratoryResults` — read-only с HTML в `healing_process`,
  без гарантированного attachments array и без `UploadFiles`.
- `invoice/createinvoice` и `invoice/payinvoice` помечены upstream «на тестировании».
  Владелец утвердил этап 502 для обоих MCP tools только с `finance.write`.
  До реализации обязательны PRD, deny-by-default guards, preview и отдельный confirm,
  readback/финансовая сверка и доказанная политика retry/idempotency. Неизвестный
  исход запрещает неподтверждённый повторный POST; production write не входит в
  acceptance. Подробности и сохранённые ограничения — `Roadmap.md`, этап 502.

---

## 2026-09-25 — Report AI после релиза 18.09

**Источник:** внешний контракт из постановки Д. Сироты от 18.09; живые вызовы
инструментов на devtr6 25.09, очищенные ответы в evidence этапа 350.
Локальный OpenAPI v6 описывает `StartReport` и `reportFile`, но не содержит
`report-ai-job`. Ниже приведены только наблюдаемые поля и статусы, без SQL,
локаторов выгрузки, идентификаторов клиники и строк отчёта.

- `POST /report-ai-job/{id}/reject`: HTTP 200, `data.job.status=needs_confirmation`
  сразу после вызова; последующий GET того же job дал HTTP 200,
  `data.job.status=ready_to_save`. Повторный POST не нужен. Неверный job ID
  вернул 404 `data.error_code=NOT_FOUND`.
- `GET /report/StartReport`: HTTP 200, `data.report.report_file_id`.
  Последующий `GET /report/reportFile` дал 409
  `data.error_code=FILE_BUILD_NOT_STARTED`, `data.retry_after_seconds=5`.
  Отдельный уже готовый тестовый file дал 200; коннектор вернул локальную
  очищенную ссылку, 2 строки и 3 колонки.
- `GET /report-ai-job/{id}/data` для сохранённого тестового job: HTTP 200,
  `data.columns/rows/total/limited/csv_export_url`, 1 строка, `limited=false`.
- Ненаблюдённые в этом прогоне коды `QUEUE_TIMEOUT`, `LLM_UNAVAILABLE`,
  `FILE_NOT_READY`, `FILE_BUILD_FAILED`, `CONSTRUCTOR_BUSY`,
  `RUN_RATE_LIMITED`, `REPORT_NOT_ALLOWED_FOR_REST` и предел 10 000 строк
  следуют проверенному супервизором контракту в постановке, а не объявляются
  собственным live наблюдением этого коннектора. Сторожа покрывают их форму.

---

## 2026-09-23 — Денежные поля счёта: справочник не заменяет проверку контракта

**Источник:** наблюдаемый контракт счёта Ветменеджера, сверка на тестовом контуре.

- `invoice.discount` и `increase` выражены в процентах, `amount` — итог после их применения. `percent` — отдельное вычисляемое поле, не рублёвая сумма и не эффективная ставка: при отсутствии скидки оно равно нулю даже при наценке.
- `invoice_document.price` и `default_price` уже содержат сумму позиции. Повторное умножение на `quantity` завышает отчёт.
- Урок: денежную семантику сверять с поведением Ветменеджера; собственный справочник не является независимым источником истины.

---

## 2026-06-16 — VmLink personal-account link by phone

**Источник:** `artifacts/vetmanager_openapi_v6.json`, `artifacts/openapi-diff-2026-06-15-remote-vs-local.md`, `vetmanager-extjs/rest/protected/controllers/VmLinkController.php`, `vetmanager-extjs/application/src/ServiceIntegration/VmLink.php`, real `devtr6` probe.

- OpenAPI содержит оба endpoint: `GET /rest/api/VmLink/personalAccountLinkByClientId/{clientId}` и `GET /rest/api/VmLink/personalAccountLinkByPhone/{phone}`.
- Product boundary для MCP Stage 171: публиковать только phone-based tool. Client-ID variant не выводить в MCP, потому что пользователь разрешил отдавать постоянную ссылку на ЛК только когда ассистент уже знает телефон клиента.
- PHP controller возвращает envelope `data.vetmanagerLink.personal_link` + `data.vetmanagerLink.success=true` при успехе. При отсутствии клиента exception гасится в контроллере и возвращается HTTP 200/top-level `success=true`, `message="Client profile not found"`, `data.vetmanagerLink.success=false`, без `personal_link`.
- `VmLink::generatePersonalAccountLinkByClientPhone()` перед сравнением вызывает `formatPhone()`: снимает clinic/global prefixes, затем оставляет только цифры и ищет `clients_phones.clean_phone`.
- На `devtr6` formatted phone прямо в path дал route-level 404; digits-only phone для существующего клиента вернул ссылку, missing digits-only phone вернул nested `success=false`.
- Ссылка постоянная и чувствительная: не писать полный `personal_link` или phone digits в research artifacts, test output, logs, ToolError. Success payload MCP intentionally returns the link; error/not-found payloads do not echo arbitrary upstream message.
- Scope caveat для MCP: `vmlink -> clients.read` coarse entity mapping authorizes all `GET /rest/api/VmLink/...` внутри `VetmanagerClient`; product boundary обеспечивается отсутствием generic REST passthrough и отсутствием client-ID MCP tool.

---

## 2026-04-24 — Stage 140 contract notes

**Источник:** `artifacts/vetmanager_openapi_v6.json`, `artifacts/api_crud_permissions-ru.md`, `artifacts/api_entity_reference-ru.md`, super-review stage 136.

- `Payment` REST API поддерживает только чтение (`restList`, `restView`); MCP не публикует `create_payment`.
- Стандартные list constraints должны идти через `filter[]`: stage 140 закрепляет это для `invoice.client_id`, `goodSaleParam.good_id`, `city.title`, `street.city_id`, `ComboManualItem.combo_manual_name_id`.
- `MedicalCards/Vaccinations` остаётся special-case endpoint: фильтр питомца передаётся top-level `pet_id`, ответ читается из `data.medicalcards`; универсальные `filter`/`sort` не считаются поддержанными без real API probe.
- `messages/reports` остаётся custom endpoint с top-level `campaign` до real API проверки `filter[]`, несмотря на generic OpenAPI parameters.

---

## ⚠️ Поля и их реальные имена — чек-лист (читать ПЕРЕД ревью / правкой tools)

**Authoritative источники:**
1. `../vetmanager-extjs/application/src/Entity/*.php` и `rest/protected/models/*.php` — настоящий backend
2. `../support-bot-base/base/vetmanager_help/REST_API/*.md` — официальная публичная документация API
3. `artifacts/vetmanager_openapi_v6.json` — OpenAPI spec
4. Этот файл — накопленный опыт

**Путаница, на которой ловятся и люди, и LLM-ревьюеры:**

| Операция | Внешнее/интуитивное имя | **Реальное имя в API** | Источник |
|---|---|---|---|
| Admission → врач | `doctor_id` | **`user_id`** | `Entity/Admission.php:57-74`, `Dostup_k_priemam.md:10,63,73` |
| Admission → дата | `date` | **`admission_date`** (формат `Y-m-d H:i:s`) | `Dostup_k_priemam.md:6,68` |
| Admission → питомец | `pet_id` | **`patient_id`** | `Entity/Admission.php:57-74` |
| Admission → клиент | `client_id` | `client_id` ✓ | там же |
| Admission → status | `assigned` (нет такого!) | **enum:** `save`, `directed`, `accepted`, `deleted`, `delayed`, `not_approved`, `in_treatment`, `not_confirmed`. Дефолт при create в ORM — **`save`** | migration `m190218_081130_add_admission_not_confirmed_status.php` |
| Pet → владелец | `client_id` | **`owner_id`** | `models/Pet.php:18,32`, `Dostup_k_pitomtsam.md:6,47` |
| MedicalCards → питомец (CRUD filter) | `pet_id` | **`patient_id`** | `models/MedicalCards.php:9,55,75` |
| MedicalCards → питомец (specialized actions `MedicalcardsDataByClient`, `AddVaccination`) | — | **`pet_id`** (query-param, не filter) | `Dostup_k_medkartam.md:204,259,514` |
| Timesheet → врач | — | **`doctor_id`** ✓ | там же |
| Hospital create → питомец | `pet_id` | **`patient_id`** | super-review 2026-04-20 B1 + stage 122 contract fix |
| Hospital create/update → блок | `block_id` / `blockId` | **`hospital_block_id`** | super-review 2026-04-20 B1 + stage 122 contract fix |
| Hospital create/update → даты | `dateIn` / `dateOut` | **`date_in` / `date_out`** | super-review 2026-04-20 B1 + stage 122 contract fix |
| Payment create/list → клиент | `clientId` | **`client_id`** | super-review 2026-04-20 B1 + stage 122 contract fix |
| Payment create → касса | `cassaId` | **`cassa_id`** | super-review 2026-04-20 B1 + stage 122 contract fix |
| InvoiceDocument list → счёт | `invoiceId` / `invoice_id` / `documentId` | **`document_id`** | stage 161 devtr6 read-only probe: only `document_id` filter returns 200; supersedes stage 122 list-filter finding |
| InvoiceDocument create → счёт | `invoiceId` | **`invoice_id`** | super-review 2026-04-20 B1 + stage 122 contract fix; write-path not changed by stage 161 |
| InvoiceDocument create → товар/услуга | `goodId` | **`good_id`** | super-review 2026-04-20 B1 + stage 122 contract fix |
| Client create → имя/фамилия | `firstName` / `lastName` | **`first_name` / `last_name`** | super-review 2026-04-20 B1 + stage 122 contract fix |
| Client create → телефон | `phone` | **`cell_phone`** | roadmap 122.3 + stage 122 contract fix |
| Breed list filter → тип животного | `petTypeId` | **`pet_type_id`** | super-review 2026-04-20 medium finding + stage 122 contract fix |
| Timesheet date filter | top-level `date` query | **overlap predicate:** `begin_datetime < next_day 00:00:00` + `end_datetime > day_start 00:00:00` | stage 122 contract fix + stage 133 night-shift fix |

### Полный payload `POST /rest/api/admission` (canonical)

```json
{
  "admission_date": "2026-04-17 10:00:00",
  "client_id": 6,
  "patient_id": 42,
  "user_id": 1,
  "status": "save"
}
```

Поля `doctor_id`, `date`, `pet_id` в payload **молча игнорируются** — запись создаётся с NULL/дефолтами и исчезает из всех schedule-фильтров.

### Дополнительные canonical payload/query примеры (stage 122)

```json
POST /rest/api/hospital
{
  "patient_id": 42,
  "doctor_id": 1,
  "date_in": "2026-04-21 09:00:00",
  "hospital_block_id": 3
}
```

```json
POST /rest/api/payment
{
  "client_id": 6,
  "amount": 1500.0,
  "cassa_id": 1
}
```

```json
POST /rest/api/invoiceDocument
{
  "invoice_id": 50,
  "good_id": 2,
  "quantity": 1,
  "price": 250.0
}
```

```json
POST /rest/api/client
{
  "first_name": "Ivan",
  "last_name": "Petrov",
  "cell_phone": "+7 999 123-45-67"
}
```

### Урок ревью 2026-04-17

Baseline deep-review пропустил `pet_id` → `patient_id` в suggested_fix F1 потому что в inline-контексте Codex'у это было задекларировано неверно. Mitigation: все ревьюеры обязаны **читать этот раздел** при работе с tools, касающимися admission/medical_card/pet, и передавать его в промпт при Codex-эскалации.

---

## 2026-04-08 — ClientPhone endpoint для нормализованного поиска по телефону

**Источник:** `../vetmanager-extjs/rest/protected/models/ClientPhone.php`, `rest/protected/controllers/ClientPhoneController.php`, `application/src/Entity/ClientEntity.php::updateClearPhone()`. Real API probe на devtr6.

### Endpoint: `/rest/api/ClientPhone` (регистр важен)

- **Имя в URL**: `ClientPhone` с заглавными C/P. Варианты `clientPhone`, `client_phone`, `clientphone` возвращают 404.
- **Entity key в data**: `clientPhone` (camelCase) — вот так: `data.clientPhone: [...]`.
- **Поля**:
  - `client_id` (integer) — FK к client
  - `type` (enum): `"home"`, `"work"`, `"cell"`
  - `original_phone` (string) — как хранится в `client.home_phone`/`work_phone`/`cell_phone` со всем форматированием (например `"(918)414-02-59"`)
  - `clean_phone` (string) — **digits-only**, полученный через SQL `replace(replace(replace(replace(X, '-', ''), '(', ''), ')', ''), ' ', '')`
- **Доступен только `restList`** (filterRestAccessRules в контроллере режет всё кроме GET list). То есть можно фильтровать и получать, CRUD через этот endpoint нельзя.
- **Таблица-источник**: `clients_phones`. Заполняется автоматически через `ClientEntity::updateClearPhone($client_id)` на каждом create/edit клиента.

### Verified probe: фильтр `clean_phone LIKE`

```python
filter=[{"property": "clean_phone", "value": "9184140259", "operator": "LIKE"}]
# → {"client_id": 6, "type": "cell", "original_phone": "(918)414-02-59", "clean_phone": "9184140259"}
```

Работает корректно. Это решает deferred issue этапа 78 (поиск клиента по полному номеру телефона).

### Как использовать для поиска клиента по телефону

Двухфазный запрос:
1. `GET /rest/api/ClientPhone?filter=[{clean_phone LIKE digits}]` → список `client_id`.
2. `GET /rest/api/client?filter=[{id IN [ids]}]` → полные карточки клиентов.

### Ограничения

- Данные `clients_phones` ЖИВУТ на write-операциях через `ClientEntity::save/edit`. Если клиент правился через прямое SQL-обновление (не через entity), `clean_phone` может быть stale. На практике — в клиниках все апдейты идут через UI → ClientEntity, так что риск низкий.
- Не содержит исторических телефонов: только текущие `home_phone`/`work_phone`/`cell_phone`. Старый номер клиента после смены не найдётся.

---

## 2026-04-08 — Filter operator `IN` с list value

**Источник:** real API probe на devtr6.

`/rest/api/client?filter=[{"property":"id","value":[1,6],"operator":"IN"}]` возвращает клиентов с id=1 и id=6.

### Подтверждённые формы

| Форма value | Результат |
|---|---|
| `[1, 6]` (JSON list) | ✅ работает — возвращает 2 клиента |
| `[1, 6]` с `operator: "in"` (lowercase) | ✅ работает |
| `"1,6"` (comma-string) | ❌ возвращает только первого |

**Правило**: передавать value как JSON-array, не строку. Оператор регистр-независим.

### Потенциальные применения

- **Batch-fetch по ID**: `id IN [...]` заменяет N последовательных `GET /rest/api/entity/{id}` одним запросом. Экономит в случаях N+1 циклов.
- **Двухфазный поиск**: Phase 1 резолвит идентификаторы (например, `ClientPhone` → `client_id`), Phase 2 батчит `client?filter=[id IN [ids]]`.
- **Фильтр по множеству статусов**: `status IN ["save","accepted","directed"]` вместо клиентского пост-фильтра (см. этап 81, где сейчас это реализовано client-side).

### Ограничения

- Vetmanager limit на `limit` — 100 записей на страницу. Если резолвленных ID больше 100, нужна пагинация (или chunked IN запросы по 100).

---

## 2026-04-08 — Timesheet и свободные окна врача

**Источник:** OpenAPI v6 + `../vetmanager-extjs/ajax_calendar.php`, `Timesheet.php`, `UserRow.php` (research в рамках этапа 80).

### Расхождение имён: `doctor_id` vs `user_id`

- `/rest/api/timesheet` использует **`doctor_id`** как FK к user.
- `/rest/api/admission` использует **`user_id`** как FK к тому же самому user (врач, назначенный на приём).

Это один и тот же человек, но поле называется по-разному. При фильтрации по «врачу» нужно выбирать правильное имя для конкретного endpoint'а. MCP-tools наружу публикуют единое имя `doctor_id` и мапят внутри.

### Перерывы/обед не моделируются отдельно

Нет ни поля `break_*`, ни отдельной сущности. Врач с обедом представлен как **несколько timesheet-строк на один день**:

- строка 1: `2026-04-08 09:00:00` → `2026-04-08 12:30:00`
- строка 2: `2026-04-08 14:00:00` → `2026-04-08 19:00:00`

Gap `12:30–14:00` = обед. Алгоритмы расчёта свободного времени должны работать с multi-row timesheet как с самостоятельными интервалами.

### Нет публичного эндпоинта «свободные окна»

Legacy PHP использует приватный метод `Timesheet::getDataForPlaning($startDate, $doctorsIds, $clinicId)` и `UserRow::getDoctorsForDayCalendarByTimesheet()` — ни один из них не экспонирован в REST. Для MCP считаем на клиенте: `(timesheet intervals) MINUS (active admissions)`.

### `admission.admission_length` — nullable, fallback через `userPosition`

- В OpenAPI `admission.admission_length` объявлен как string `HH:MM:SS`, но по факту nullable и может быть `00:00:00`.
- Дефолтная длительность приёма хранится в `userPosition.admission_length` (non-null) — эту величину UI использует как fallback.
- Для MCP: MVP использует параметр `slot_minutes` как fallback без доп. запроса; долгосрочно — второй запрос к `userPosition` если NULL встречается часто.

### Multi-clinic: один врач в нескольких клиниках

`timesheet.clinic_id` обязателен. Один врач может иметь параллельные timesheet-строки в разных клиниках. При агрегации «все окна врача» нужно явно решить: объединять по всем клиникам или фильтровать по одной. Пересечение рабочих смен в разных клиниках маловероятно, но технически возможно.

### Статусы admission: что считать «занято»

В `admission.status` enum: `save`, `directed`, `accepted`, `deleted`, `delayed`, `not_approved`, `in_treatment`, `not_confirmed`.

- **Занимают слот (активные):** `save`, `directed`, `accepted`, `in_treatment`, `delayed`, `not_confirmed`.
- **Не занимают:** `deleted` (удалён), `not_approved` (не утверждён — по сути черновик).

Это согласовано с тем, как фронтенд рисует календарь. Фиксируем как константу `ACTIVE_ADMISSION_STATUSES` в коде MCP.

### `all_day` / `night` флаги timesheet

- `all_day=1` означает запись на весь день — `begin_datetime`/`end_datetime` всё равно заполнены (обычно `00:00:00–23:59:59`).
- `night=1` означает ночную смену; интервал может переходить через полночь одной строкой.
- Для фильтра конкретного дня нельзя использовать containment `begin_datetime >= day_start AND end_datetime <= day_end`: так теряются ночные смены. Использовать overlap predicate `begin_datetime < next_day 00:00:00 AND end_datetime > day_start 00:00:00`.

---

## 2026-04-08 — Filterability и операторы

**Источник:** OpenAPI v6 + анализ существующих MCP-tools.

### `admission_date` поддерживает `>=` / `<=`

Существующий код в `tools/admission.py::get_admissions` использует `operator: "like"` на строке даты — работает, но субоптимально. API принимает `>=` / `<=` как datetime-компараторы. Переключение даёт корректное поведение для range-запросов и не меняет семантику для запроса одного дня (эквивалентно `>= "DATE 00:00:00" AND <= "DATE 23:59:59"`).

### `invoice.payment_status` — тринарный, не бинарный

Enum: **`none` / `partial` / `full`**. Нет `paid` / `unpaid` — LLM часто путает. Отдельно есть `invoice.status` (workflow state): `exec` / `save` / `deleted`. Это два разных поля, их нельзя смешивать.

### `client.cell_phone` — основное поле телефона

В entity `client` есть: `cell_phone`, `home_phone`, `work_phone`, `phone_prefix`. Для поиска клиента по телефону использовать `cell_phone` с LIKE. `phone_prefix` — это код страны/оператора, хранится отдельно.

**Гипотеза требующая проверки на real API:** хранятся ли телефоны в нормализованном виде (только цифры) или с форматированием (`+7 (916) 123-45-67`). От этого зависит стратегия LIKE-поиска. MVP нормализует запрос под «только цифры», если прод покажет проблему — расширяем.

### `get_users.name` поиск: OR между полями не поддерживается

В entity `user` есть `first_name` и `last_name`, но стандартный REST filter
соединяет элементы только через AND. Он поддерживает `IN` нескольких значений
одного поля, но не OR-группы и не `IN` по разным полям. Read-only probe
16.09.2026: вложенная OR-группа для `/rest/api/user` и
`/rest/api/closingOfInvoices` вернула HTTP 406 с `success=false`, а
`user.id IN [x,y]` — HTTP 200 с числовым `totalCount`. Поэтому поиск
`last_name LIKE X OR first_name LIKE X` и invoice на любой стороне
`closingOfInvoices` требуют двух полных bounded веток, дедупликации и локальной
глобальной сортировки до offset/limit.

### List `totalCount`: отдельный count не является границей полной страницы

Стандартный list формирует страницу и `totalCount` отдельными операциями с
одинаковыми фильтрами/relations; страница получается раньше count. На
стабильных данных фильтр/relations не создают отдельного штатного механизма
undercount, но конкурентное изменение между операциями может сделать счётчик
меньше уже полученной полной страницы. Поэтому полный batch нельзя завершать
по `totalCount`: нужно читать до короткой/пустой страницы под локальными
row/call/no-progress guards. Read-only probe 16.09.2026 на `invoice`,
`invoiceDocument`, `user`, `closingOfInvoices` подтвердил обычную форму HTTP
200 / `success=true` / object `data` / integer `totalCount`; invalid field на
каждом endpoint дал HTTP 406 / `success=false`, а не HTTP 200.

### `pet.owner_id` vs привычка называть `client_id`

FK от питомца к владельцу — это **`owner_id`**, не `client_id`. Зафиксировано в AssumptionLog (этап 77.8). Часто путают в issue-описаниях.

### `admission.patient_id` vs привычка называть `pet_id`

FK от приёма к питомцу — это **`patient_id`**. Аналогичная путаница. Внутри tools оставляем как в API, наружу MCP может публиковать `pet_id` для единообразия — в таком случае обязательно задокументировать mapping в docstring.

---

## 2026-04-08 — Полезные операции из legacy PHP (кандидаты для будущих tools)

**Источник:** `../vetmanager-extjs/ajax_*.php`.

Вещи, которые полезны для AI-ассистента, но ещё не обёрнуты в MCP:

| PHP endpoint | Операция | Потенциальный MCP-tool |
|---|---|---|
| `ajax_calendar.php::get_planned_clients_for_print` | Список запланированных клиентов на период по врачам | `get_daily_schedule` (этап 81.2) |
| `ajax_admission.php::get_planned_admissions_for_client_pet` | Будущие визиты клиента/питомца | `get_client_upcoming_visits` (этап 81.1) |
| `ajax_admission.php::getJournalInfo` | Клиническая сводка по приёму | кандидат — `get_admission_clinical_summary` |
| `ajax_calendar.php::copy_day` / `copy_week` | Копирование дня/недели расписания | не подходит для AI — админская операция |

---

## Как дополнять этот файл

- Каждый раз при исследовании API, которое раскрыло неочевидный факт (расхождение, limitation, поведение не из OpenAPI) — добавить запись сверху с датой и источником.
- Если факт потом опровергнут real API — **не удалять**, а добавить заметку «ОПРОВЕРГНУТО YYYY-MM-DD: …» под исходной записью. История ошибочных гипотез полезна.
- Если факт закрепился как стабильное свойство API — можно перенести в `api_entity_reference-ru.md` с коротким редирект-комментом здесь.
