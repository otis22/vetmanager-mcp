# Архив Roadmap

Закрытая история очереди. Архив append-only и не редактируется; порядок — по
времени закрытия. Позднее закрытие добавляется в хвост. Ищите запись по номеру.
Пропуски 187–188 намеренны.

## Этап 1. Базовый каркас сервиса (по PRD) — `done`

- 1.1 Создать каркас проекта и точку входа MCP-сервера — `done`
- 1.2 Реализовать приём `domain` и `api_key` от пользователя в каждом запросе (без глобальной привязки к одному домену) — `done`
- 1.3 Реализовать клиент Vetmanager API с динамическим определением базового URL — `done`
- 1.4 Добавить обработку ошибок API/timeout и структурное логирование — `done`
- 1.5 Проверить, что конфигурация не захардкожена и сервер работает с разными доменами/ключами между запросами — `done`
- 1.6 Зафиксировать docker-only workflow: никаких запусков Python/CLI на хосте — `done`

## Этап 2. MCP-инструменты по сущностям (после Этапа 1) — `done`

- 2.1 Инструменты для `Client` — `done`
- 2.2 Инструменты для `Pet` — `done`
- 2.3 Инструменты для `Admission` — `done`
- 2.4 Инструменты для `MedicalCard` — `done`
- 2.5 Инструменты для `Invoice` — `done`
- 2.6 Инструменты для `Good` — `done`
- 2.7 Инструменты для `User` — `done`

## Этап 2.5. Расширение MCP-инструментов: остальные сущности (после Этапа 2) — `done`

### 2.5.1 Справочные сущности — `done`

- 2.5.1.1 `Breed` — породы животных — `done`
- 2.5.1.2 `PetType` — виды животных — `done`
- 2.5.1.3 `City` — города — `done`
- 2.5.1.4 `CityType` — типы населённых пунктов — `done`
- 2.5.1.5 `Street` — улицы — `done`
- 2.5.1.6 `Unit` — единицы измерения — `done`
- 2.5.1.7 `Role` — роли пользователей — `done`
- 2.5.1.8 `UserPosition` — должности персонала — `done`
- 2.5.1.9 `ComboManualName` — названия справочников — `done`
- 2.5.1.10 `ComboManualItem` — элементы справочников — `done`

### 2.5.2 Финансовые сущности — `done`

- 2.5.2.1 `Payment` — оплаты клиентов — `done`
- 2.5.2.2 `ClosingOfInvoices` — закрытие счетов — `done`
- 2.5.2.3 `InvoiceDocument` — позиции счёта — `done`
- 2.5.2.4 `Cassa` — кассы — `done`
- 2.5.2.5 `CassaClose` — закрытие касс — `done`

### 2.5.3 Складские сущности — `done`

- 2.5.3.1 `GoodGroup` — группы товаров — `done`
- 2.5.3.2 `GoodSaleParam` — параметры продажи товара — `done`
- 2.5.3.3 `PartyAccount` — партии товаров — `done`
- 2.5.3.4 `PartyAccountDoc` — документы партий — `done`
- 2.5.3.5 `StoreDocument` — складские документы — `done`
- 2.5.3.6 `Suppliers` — поставщики/контрагенты — `done`

### 2.5.4 Клинические сущности — `done`

- 2.5.4.1 `Hospital` — госпитализации — `done`
- 2.5.4.2 `HospitalBlock` — блоки стационара — `done`
- 2.5.4.3 `Diagnoses` — справочник диагнозов — `done`

### 2.5.5 Операционные сущности — `done`

- 2.5.5.1 `Clinics` — клиники/филиалы — `done`
- 2.5.5.2 `Timesheet` — рабочие графики сотрудников — `done`
- 2.5.5.3 `Properties` — системные свойства — `done`
- 2.5.5.4 `AnonymousClient` — анонимные клиенты — `done`

---

## Этап 2.6. MCP Prompts (после Этапа 2) — `done`

### 2.6.1 Промпты для администратора — `done`

- 2.6.1.1 `daily-schedule` — Расписание приёмов на день — `done`
- 2.6.1.2 `find-client` — Быстрый поиск клиента по имени или телефону — `done`
- 2.6.1.3 `client-balance` — Баланс и задолженность клиента — `done`
- 2.6.1.4 `book-appointment` — Запись на приём — `done`
- 2.6.1.5 `create-invoice` — Создание счёта — `done`
- 2.6.1.6 `doctor-workload` — Нагрузка и расписание врача за период — `done`
- 2.6.1.7 `unconfirmed-appointments` — Неподтверждённые записи на ближайшие 2 дня — `done`

### 2.6.2 Промпты для врача — `done`

- 2.6.2.1 `pet-history` — История болезни питомца (последние N записей) — `done`
- 2.6.2.2 `last-vaccinations` — Статус вакцинации питомца — `done`
- 2.6.2.3 `add-medical-note` — Добавить запись в медицинскую карту — `done`
- 2.6.2.4 `current-inpatients` — Пациенты в стационаре — `done`
- 2.6.2.5 `pet-invoices` — История счетов питомца — `done`
- 2.6.2.6 `pet-full-profile` — Полный профиль питомца: баланс клиента, дата последнего визита, последняя вакцинация, последние 3 медзаписи и содержимое последних 3 счетов — `done`

### 2.6.3 Финансовые промпты — `done`

- 2.6.3.1 `daily-revenue` — Выручка за день с разбивкой по врачам — `done`
- 2.6.3.2 `unpaid-invoices` — Все неоплаченные и частично оплаченные счета — `done`
- 2.6.3.3 `popular-services` — Топ-10 услуг и товаров по количеству и выручке за период — `done`

### 2.6.4 Промпты по складу и клиентской базе — `done`

- 2.6.4.1 `search-good` — Поиск товара или услуги в прайс-листе — `done`
- 2.6.4.2 `low-stock` — Товары с низким остатком на складе — `done`
- 2.6.4.3 `new-clients` — Клиенты, зарегистрированные за последние N дней — `done`
- 2.6.4.4 `client-no-visit` — Клиенты без визитов более 365 дней — `done`

---

## Этап 3. Локальное окружение через Docker Compose (после Этапа 2.5) — `done`

- 3.1 Добавить `docker-compose.yml` для локального запуска — `done`
- 3.2 Добавить `.env.example` только для локального/dev режима (не как единственный источник домена/ключа) — `done`
- 3.3 Проверить запуск и остановку через `docker compose up -d` / `docker compose down` — `done`
- 3.4 Добавить команды запуска CLI/тестов только через `docker compose exec/run` — `done`
- 3.5 Настроить запуск контейнеров с UID/GID хоста и non-root пользователем — `done`
- 3.6 Проверить, что изменения файлов из контейнера не ломают права на хосте — `done`

## Этап 4. Тестирование (после Этапа 3) — `done`

- 4.1 Добавить unit-тесты для конфигурации и API-клиента — `done`
- 4.2 Добавить e2e mock/contract-тесты по `artifacts/vetmanager_openapi_v6.json` — `done`
- 4.3 Добавить e2e real API тесты для домена `devtr6` (фиксированный тестовый стенд) — `done`
- 4.4 Обеспечить минимум 20 e2e-сценариев суммарно (mock/contract + real API) — `done` (37 passed)

## Этап 5. CI/CD и политика секретов (после Этапа 4) — `done`

- 5.1 Настроить запуск unit и e2e (где применимо) в CI — `done`
- 5.2 Хранить API-ключи только в локальном `.env` и CI secrets (без коммита в репозиторий) — `done`
- 5.3 Зафиксировать, что `devtr6` и тестовый ключ используются только для тестов — `done`
- 5.4 Проверить отсутствие доменов/ключей в исходниках и логах — `done`

## Этап 6. Операционные скрипты — `done`

- 6.1 Написать `scripts/init_server.sh` для первичной настройки сервера по `ssh user@host` (предусловие: `ssh-copy-id` настроен) — `done`
- 6.2 Написать `scripts/deploy_server.sh` для деплоя обновлений по `ssh user@host` — `done`
- 6.3 Добавить инструкцию запуска init/deploy скриптов и проверку smoke после деплоя — `done`
- 6.4 Перевести init/deploy на Docker-only выполнение (без Python на хосте) — `done`

## Этап 7. Аудит полноты реализации (финальный этап, после Этапа 6) — `done`

- 7.1 Сверить все сущности из `artifacts/api_entity_reference-ru.md` и `artifacts/vetmanager_openapi_v6.json` со списком реализованных MCP-инструментов — выявить пропуски — `done`
- 7.2 Сверить доступные операции API (GET list, GET by id, POST, PUT, DELETE) по каждой сущности с реализованными инструментами — выявить недостающие операции — `done`
- 7.3 Реализовать недостающие сущности и операции, выявленные в п. 7.1–7.2 — `done` (добавлены update_pet, update_admission, update_medical_card)
- 7.4 Убедиться, что все инструменты покрыты тестами (unit + e2e) — `done` (37 passed)
- 7.5 Зафиксировать итоговую матрицу покрытия (сущность × операция) в `AssumptionLog.md` — `done`

---

## Этап 8. Защита от ошибок: лимиты на массовые операции (после Этапа 7) — `done`

Цель: предотвратить случайные массовые изменения данных из-за ошибочных промптов пользователя.

### Лимиты

| Операция | Ограничение | Поведение при нарушении |
|----------|-------------|-------------------------|
| `get_*` list — параметр `limit` | ≤ 100 | `ValueError` с подсказкой использовать пагинацию |
| `get_*` list — параметр `offset` | ≤ 10 000 | `ValueError` |
| `create_payment` — параметр `amount` | > 0 и ≤ 1 000 000 | `ValueError` (защита от ввода суммы в копейках) |

Принцип: `create_*`, `update_*`, `delete_*` всегда работают ровно с 1 записью (by ID или один POST) — это уже обеспечено архитектурой.

### Подзадачи

- 8.1 Добавить валидационную функцию `validate_list_params(limit, offset)` в отдельный `validators.py` — `done`
- 8.2 Применить валидацию `limit`/`offset` во всех `get_*` list-инструментах через единый вызов — `done`
- 8.3 Добавить валидацию `amount > 0 and amount <= 1_000_000` в `create_payment` — `done`
- 8.4 Написать unit-тесты на граничные значения лимитов — `done` (21 passed)
- 8.5 Зафиксировать решение в `AssumptionLog.md` — `done`

---

## Этап 9. Локальный prod-like MCP через localhost (после Этапа 8) — `done`

Цель: подключать Cursor к MCP как к отдельному хосту (`localhost`), как в будущей публичной схеме.

- 9.1 Перевести сервер на HTTP transport для локального host-based подключения (`localhost`) — `done`
- 9.2 Настроить `docker-compose` с портом и переменными окружения для дефолтных credentials — `done`
- 9.3 Добавить fallback credentials (`VETMANAGER_DOMAIN`/`VETMANAGER_API_KEY`) при пустых параметрах инструмента — `done`
- 9.4 Обновить Cursor MCP config на host-based подключение (`http://localhost:8000/mcp`) — `done`
- 9.5 Проверить сценарий «топ-5 должников» через MCP и зафиксировать результат — `done`

---

## Этап 10. Variant A: конфигурация credentials через `mcp.json` headers (документация и задачи) — `done`

Цель: зафиксировать целевую схему, где `domain`/`api_key` приходят из клиентского `mcp.json` (`url` + `headers`), а в проекте хранятся только тестовые credentials для e2e.

- 10.1 Зафиксировать в Roadmap целевой формат `~/.cursor/mcp.json` (Variant A: `url` + `headers`) — `done`
- 10.2 Зафиксировать правило: runtime credentials не хранятся в репозитории и не задаются проектным `.env` для рабочего контура — `done`
- 10.3 Зафиксировать правило: `TEST_DOMAIN`/`TEST_API_KEY` используются только в e2e real tests — `done`
- 10.4 Создать PRD-задачу этапа 10 с декомпозицией (без кодовых работ в этом проходе) — `done`
- 10.5 Добавить отдельную задачу на обновление `README.md` под Variant A (пример `mcp.json`, границы тестового контура) — `done`
- 10.6 Проверить согласованность формулировок между `Roadmap.md`, `artifacts/prd-vetmanager-mcp-ru.md` и PRD-задачами этапа 10 — `done`

### Зафиксированные правила Variant A

Целевой формат `~/.cursor/mcp.json` для подключения к серверу:

```json
{
  "mcpServers": {
    "vetmanager": {
      "url": "http://<host>:8000/mcp",
      "headers": {
        "X-VM-Domain": "<clinic-subdomain>",
        "X-VM-Api-Key": "<rest-api-key>"
      }
    }
  }
}
```

Правила:
- Runtime credentials (`domain`/`api_key`) **не хранятся** в репозитории и не задаются в проектном `.env` в рабочем контуре.
- Каждый пользователь приносит свои credentials через `headers` в `mcp.json`.
- `TEST_DOMAIN`/`TEST_API_KEY` используются **только** в e2e real tests и задаются через локальный `.env` или CI secrets.

## Этап 11. Реализация Variant A: код, тесты, README — `done`

Цель: реализовать поддержку credentials через HTTP headers в MCP-сервере (Variant A).

- 11.1 Убрать env-fallback для runtime credentials из `VetmanagerClient` — `done`
- 11.2 Добавить чтение `X-VM-Domain` и `X-VM-Api-Key` из HTTP headers (`request_credentials.py`) — `done`
- 11.3 Убрать `VETMANAGER_DOMAIN`/`VETMANAGER_API_KEY` из runtime-окружения `docker-compose.yml` и `.env.example` — `done`
- 11.4 Обновить `vetmanager_client.py`: без env-fallback; при пустых credentials — явная ошибка — `done`
- 11.5 Обновить инструкции и description в `server.py` под Variant A — `done`
- 11.6 Написать/обновить тесты: без credentials → ошибка; с credentials в args → OK; `TEST_*` только в real e2e — `done` (107 passed)
- 11.7 Обновить `README.md`: пример `mcp.json` с headers, правила тестового контура — `done`
- 11.8 Зафиксировать решение в `AssumptionLog.md` — `done`

---

## Этап 12. Headers-only и security hardening (после Этапа 11) — `done`

Цель: перейти на строгий runtime-контракт только через HTTP headers, удалить `domain`/`api_key` из сигнатур инструментов, усилить безопасность и добавить pacing исходящих HTTP-запросов к Vetmanager API.

- 12.1 Обновить Workplan/PRD-артефакты под headers-only контракт (включая `artifacts/prd-vetmanager-mcp-ru.md`) — `done`
- 12.2 Перевести инструменты на сигнатуры без `domain`/`api_key` (breaking change для старых клиентов) — `done`
- 12.3 Обновить `VetmanagerClient`: credentials только из headers, 50ms wait между HTTP-запросами, сетевой retry/timeout hardening — `done`
- 12.4 Внедрить security-ограничения: строгая валидация `domain`, HTTPS + allowlist для резолвленного host, маскирование секретов в ошибках/логах — `done`
- 12.5 Обновить/починить тесты (unit + e2e mock + e2e real) под новый контракт — `done`
- 12.6 Обновить README и зафиксировать решения в `AssumptionLog.md` — `done`

---

## Этап 13. In-memory тегированный кеш GET (после Этапа 12) — `done`

Цель: добавить кеширование GET-запросов к Vetmanager API с TTL 15 минут, ключом `method + full_url_with_query + api_key_hash` и теговой инвалидацией на мутациях.

- 13.1 Обновить Workplan/PRD-артефакты под кеш-контракт (включая `artifacts/prd-vetmanager-mcp-ru.md`) — `done`
- 13.2 Добавить/обновить unit-тесты кеша (cache hit, TTL expiry, key isolation по `api_key_hash`, теговая инвалидация) — `done`
- 13.3 Реализовать in-memory хранилище кеша (`dict` + индекс тегов) с TTL 900s и `asyncio.Lock` — `done`
- 13.4 Интегрировать кеш в `VetmanagerClient`: GET read/write, POST/PUT/DELETE invalidation по тегу `domain:entity` — `done`
- 13.5 Обновить README и зафиксировать решения в `AssumptionLog.md` — `done`

---

## Этап 14. Универсальная фильтрация и сортировка в GET (после Этапа 13) — `done`

Цель: добавить унифицированную поддержку `sort`/`filter` во всех list `get_*` инструментах и покрыть новые возможности unit/e2e тестами.

- 14.1 Обновить Workplan/PRD-артефакты под контракт `sort`/`filter` (включая `artifacts/prd-vetmanager-mcp-ru.md`) — `done`
- 14.2 Добавить unit-тесты сериализации/валидации параметров `sort`/`filter` — `done`
- 14.3 Обновить e2e mock/real тесты для новых сценариев `sort`/`filter` — `done`
- 14.4 Реализовать общий helper построения list-параметров и применить ко всем list `get_*` — `done`
- 14.5 Проверить новые возможности вручную через MCP как внешний агент — `done`
- 14.6 Обновить README/AssumptionLog, закрыть этап 14, выполнить commit+push — `done`

---

## Этап 15. Профили клиента и питомца (после Этапа 14) — `done`

Цель: добавить два агрегирующих MCP-инструмента, которые за один вызов возвращают полный профиль клиента или питомца.

### 15.1 get_client_profile

- 15.1.1 Реализовать `get_client_profile(client_id)` в `tools/client.py` — `done`
  - Данные клиента (`get_client_by_id`)
  - Последние 5 счетов с `invoiceDocuments` и `payment_status` (filter by `client_id`, sort DESC by `id`)
  - Последние 5 приёмов (filter by `client_id`, sort DESC by `admission_date`)
  - Следующий назначенный приём (filter `status=active`, sort ASC by `admission_date`, limit 1)

### 15.2 get_pet_profile

- 15.2.1 Реализовать `get_vaccinations(pet_id)` в `tools/medical_card.py` — `done`
  - Эндпоинт: `GET /rest/api/MedicalCards/Vaccinations?pet_id={id}`
  - Возвращает все записи о вакцинациях питомца с полями `date`, `date_nexttime`, `name`
- 15.2.2 Реализовать `get_pet_profile(pet_id)` в `tools/pet.py` — `done`
  - Данные питомца (`get_pet_by_id`)
  - Последние 5 медицинских карт с диагнозами (filter by `pet_id`, sort DESC)
  - Вакцинации: дата последней и дата следующей ревакцинации (через `get_vaccinations`)

### 15.3 Тесты и документация

- 15.3.1 Добавить unit/mock тесты для `get_vaccinations`, `get_client_profile`, `get_pet_profile` — `done`
- 15.3.2 Зафиксировать решения в `AssumptionLog.md`, commit+push — `done`

---

## Этап 15.4. MCP Prompts: переход на headers-only контракт — `done`

Цель: привести MCP prompts в соответствие с текущим runtime-контрактом проекта, где credentials передаются только через HTTP headers, а не как аргументы prompt-функций.

- 15.4.1 Убрать `domain`/`api_key` из сигнатур всех prompt-функций в `prompts.py` — `done`
- 15.4.2 Убрать из текстов prompts инструкции вида `Use domain=...` / `api_key=...` и заменить их на headers-only формулировки — `done`
- 15.4.3 Обновить docstrings prompts под текущий контракт и фактические tool names/параметры — `done`
- 15.4.4 Добавить тест/проверку: prompts не требуют runtime credentials в аргументах и не подсказывают передавать их в tool calls — `done`
- 15.4.5 Обновить `README.md` и зафиксировать решение в `AssumptionLog.md` — `done`

---

## Этап 15.5. Синхронизация технических артефактов с текущей архитектурой — `done`

Цель: устранить рассинхрон между кодом и справочными артефактами, чтобы дальнейшее планирование и реализация опирались на актуальную архитектуру проекта.

- 15.5.1 Обновить `artifacts/technical-requirements-vetmanager-mcp-ru.md` под текущую схему: headers-only credentials, HTTP transport, актуальная структура проекта и docker-only workflow — `done`
- 15.5.2 Проверить согласованность `artifacts/technical-requirements-vetmanager-mcp-ru.md` с `README.md`, `Roadmap.md` и `artifacts/prd-vetmanager-mcp-ru.md` — `done`
- 15.5.3 Зафиксировать обновлённые архитектурные решения в `AssumptionLog.md` — `done`

---

## Этап 16. tools/list: полный ответ по спецификации MCP — `done`

Цель: чтобы клиенты (в т.ч. vetmanager-ai-assistant) могли получать от сервера полный список возможностей с описаниями и схемами параметров, без хардкода на своей стороне.

- 16.1 Проверить, что ответ `tools/list` содержит для каждого инструмента поля по спецификации MCP: `name`, `description`, `inputSchema` (и при необходимости `title`) — `done`
- 16.2 При необходимости доработать FastMCP/регистрацию инструментов так, чтобы в ответе были осмысленные `description` (из docstring) и `inputSchema` (типы и описание аргументов) — `done`
- 16.3 Добавить тест или e2e-проверку: вызов `tools/list` возвращает не только имена, но и непустые `description` и `inputSchema` хотя бы для одного инструмента — `done`
- 16.4 Зафиксировать контракт в README (раздел MCP-инструменты или отдельный подраздел про tools/list) — `done`

---

## Этап 17. Лимиты в inputSchema (limit 1–100) — `done`

Цель: в ответе `tools/list` у всех инструментов с параметром `limit` в inputSchema были minimum=1, maximum=100 и описание, чтобы клиенты MCP и LLM не передавали невалидные значения.

- 17.1 Константы и тип `LimitParam` в validators, экспорт в schema — `done`
- 17.2 Заменить `limit: int = ...` на `limit: LimitParam = ...` во всех get_* в tools/*.py — `done`
- 17.3 Тест/проверка: tools/list возвращает у limit minimum=1, maximum=100 — `done`
- 17.4 AssumptionLog, README при необходимости — `done`

## Этап 18. Применить Справочник сущностей Vetmanager API — Доменные имена и синонимы — `done`

Цель: использовать новый справочник как источник доменной семантики для
описаний MCP-инструментов, чтобы `tools/list` лучше помогал LLM выбирать нужный
инструмент по пользовательским формулировкам.

- 18.1 Создать PRD этапа 18 и централизованный каталог доменных синонимов для поддерживаемых сущностей — `done`
- 18.2 Улучшить descriptions всех MCP-инструментов на основе справочника и применить их при регистрации сервера — `done`
- 18.3 Добавить тесты/проверки `tools/list` на enriched descriptions и representative synonyms — `done`
- 18.4 Обновить `README.md` и `AssumptionLog.md`, зафиксировать контракт — `done`


## Этап 19. Глобальные уведомления `messages/*` — `done`

Цель: добавить MCP-инструменты для глобальных уведомлений Vetmanager:
массовая рассылка, отправка конкретным пользователям, отправка по ролям и
получение отчётов по campaign.

- 19.1 Нормализовать этап 19 в PRD и Workplan вместо raw curl-примеров — `done`
- 19.2 Реализовать `send_message_to_all`, `send_message_to_users`, `get_message_reports`, `send_message_to_roles` в `tools/operations.py` — `done`
- 19.3 Добавить mock/tool-level тесты и безопасный real smoke на `get_message_reports` — `done`
- 19.4 Обновить descriptions, `README.md` и `AssumptionLog.md` под новый контракт — `done`

---

## Этап 20. Bearer-only архитектура и артефакты (после Этапа 19) — `done`

Цель: спроектировать следующий этап продукта, в котором MCP-сервер использует только `Authorization: Bearer <service_token>`, а выбор и хранение Vetmanager-авторизации переносятся в аккаунт сервиса.

- 20.1 Создать PRD этапа 20 для bearer-only модели аккаунта и интеграции с Vetmanager — `done`
- 20.2 Обновить `artifacts/prd-vetmanager-mcp-ru.md` и `artifacts/technical-requirements-vetmanager-mcp-ru.md` под bearer-only направление — `done`
- 20.3 Зафиксировать доменную модель: `account`, `vetmanager_connection`, `service_bearer_token`, `token_usage_stats` / `token_usage_log` — `done`
- 20.4 Зафиксировать правило: Bearer-токены привязываются к аккаунту, а аккаунт хранит ровно один активный способ авторизации в Vetmanager — `done`
- 20.5 Зафиксировать правило: dual-mode не поддерживается; текущий headers-only runtime-контракт подлежит замене на bearer-only — `done`
- 20.6 Обновить `AssumptionLog.md` — `done`

## Этап 21. Storage и security foundation для Bearer-сервиса (после Этапа 20) — `done`

Цель: подготовить инфраструктурную основу для аккаунтов, Bearer-токенов и хранения Vetmanager-секретов.

- 21.1 Выбрать и внедрить БД для аккаунтов, интеграций и Bearer-токенов — `done`
- 21.2 Добавить миграции для `accounts`, `vetmanager_connections`, `service_bearer_tokens`, `token_usage_stats` / `token_usage_logs` — `done`
- 21.3 Реализовать безопасное хранение секретов Vetmanager (шифрование / secret management) — `done`
- 21.4 Реализовать хранение только hash Bearer-токена и безопасного `token_prefix` для UI и аудита — `done`
- 21.5 Добавить модели срока действия, revoke и статусов Bearer-токенов — `done`
- 21.6 Добавить unit-тесты persistence/security слоя — `done`

## Этап 22. Bearer auth в MCP runtime (после Этапа 21) — `done`

Цель: перевести MCP runtime на bearer-only авторизацию аккаунта сервиса.

- 22.1 Реализовать извлечение `Authorization: Bearer` из MCP HTTP request — `done`
- 22.2 Реализовать lookup `service_bearer_token -> account -> active vetmanager_connection` — `done`
- 22.3 Заменить текущий credentials context на account-based auth context — `done`
- 22.4 Удалить runtime-поддержку `X-VM-Domain` / `X-VM-Api-Key` из рабочего контура — `done`
- 22.5 Добавить безопасные ошибки: `missing bearer`, `invalid bearer`, `expired bearer`, `revoked bearer`, `account connection not configured` — `done`
- 22.6 Обновить unit/e2e тесты bearer-only контракта — `done`

## Этап 23. Vetmanager auth mode #1: `domain + rest_api_key` (после Этапа 22) — `done`

Цель: первым поддержать подключение аккаунта к Vetmanager через REST API key и домен клиники.

- 23.1 Реализовать connection mode `domain + rest_api_key` — `done`
- 23.2 Добавить валидацию и тест подключения при сохранении интеграции аккаунта — `done`
- 23.3 Интегрировать mode в `VetmanagerClient` через отдельный abstraction layer — `done`
- 23.4 Проверить все существующие MCP tools/prompts на bearer-only runtime — `done`
- 23.5 Обновить README и документацию подключения — `done`

## Этап 24. Web: лендинг, регистрация, кабинет аккаунта (после Этапа 23) — `done`

Цель: добавить внешний пользовательский контур сервиса для описания продукта, регистрации и управления интеграцией с Vetmanager.

- 24.1 Создать PRD этапа 24 для web-слоя и UX кабинета — `done`
- 24.2 Реализовать лендинг с описанием сервиса и вариантов подключения — `done`
- 24.3 Реализовать обязательную регистрацию и login/logout — `done`
- 24.4 Реализовать экран настройки Vetmanager-интеграции для `domain + rest_api_key` — `done`
- 24.5 Реализовать выпуск Bearer-токенов с именем и сроком действия — `done`
- 24.6 Реализовать экран списка токенов со статусом, сроком действия, последним использованием и количеством запросов — `done`
- 24.7 Зафиксировать одноразовый показ raw Bearer после создания и дальнейшее хранение только hash — `done`

## Этап 25. Usage accounting и admin analytics (после Этапа 24) — `done`

Цель: вести эксплуатационную статистику по Bearer-токенам и показывать её в кабинете аккаунта.

- 25.1 Реализовать обновление `last_used_at` для Bearer-токенов — `done`
- 25.2 Реализовать счётчик запросов по Bearer-токену — `done`
- 25.3 Добавить безопасный аудит создания и revoke токенов — `done`
- 25.4 Добавить отображение использования токенов в кабинете аккаунта — `done`
- 25.5 Добавить тесты на usage accounting без утечек секретов — `done`

## Этап 26. Vetmanager auth mode #2: `user login/password -> token` (после Этапа 25) — `done`

Цель: добавить второй способ подключения аккаунта к Vetmanager через пользовательский токен, получаемый по login/password flow.

- 26.1 Уточнить и зафиксировать контракт Vetmanager user-token flow по Postman и реальному API — `done`
- 26.2 Реализовать второй connection mode в abstraction layer — `done`
- 26.3 Добавить настройку этого mode в кабинете аккаунта — `done`
- 26.4 Добавить валидацию и тест подключения для второго mode — `done`
- 26.5 Проверить, что bearer runtime не зависит от конкретного Vetmanager auth mode — `done`
- 26.6 Добавить unit/mock/real smoke тесты второго режима — `done`

## Этап 27. Security hardening Bearer-сервиса (после Этапа 26) — `done`

Цель: усилить безопасность bearer-only сервиса и снизить риски компрометации токенов и веб-контура.

- 27.1 Добавить rate limiting по Bearer-токену — `done`
- 27.1.1 Провести аудит legacy test/runtime helper-кода под новый runtime-контракт и зафиксировать план рефакторинга — `done`
- 27.1.2 Добавить общие test factories и перевести `tests/test_client_multitenancy.py` на credential-based runtime-контракт — `done`
- 27.1.3 Перевести legacy helper'ы в `tests/test_e2e_mock.py` и смежных test support модулях — `done`
- 27.1.4 Прогнать и стабилизировать полный test suite после миграции legacy тестов — `done`
- 27.2 Добавить более подробный audit trail по auth events — `done`
- 27.3 Добавить политику cleanup/revocation для истёкших токенов — `done`
- 27.4 Усилить security web-сессий и secret management — `done`
- 27.5 Обновить technical requirements и `AssumptionLog.md` — `done`

## Этап 28. Future scopes/RBAC для Bearer-токенов (после Этапа 27) — `done`

Цель: спроектировать будущие ограничения прав Bearer-токенов по методам и доменным группам операций.

- 28.1 Спроектировать модель scopes / RBAC для Bearer-токенов — `done`
- 28.2 Зафиксировать coarse-grained scopes для первого итерационного релиза прав — `done`
- 28.3 Подготовить storage/schema под scopes без обязательного enforcement в этом этапе — `done`
- 28.4 Обновить PRD, technical requirements и `AssumptionLog.md` — `done`

## Этап 29. Stabilization: убрать test warnings и хвосты инфраструктуры — `done`

Цель: довести test suite до полностью чистого прогона без известных warning-сигналов и скрытых проблем lifecycle/cleanup.

- 29.1 Исследовать `aiosqlite` thread/loop warnings в `tests/test_client_multitenancy.py` — `done`
- 29.2 Исправить lifecycle/cleanup SQLite connections в тестовой инфраструктуре или runtime helpers — `done`
- 29.3 Добавить regression tests или fixture-guardrails против повторного появления warning-сценария — `done`
- 29.4 Обновить `AssumptionLog.md` по итоговой причине и исправлению — `done`

## Этап 30. Расширить real e2e tests на предоставленные тестовые данные — `done`

Цель: покрыть недостающие реальные сценарии для обоих Vetmanager auth flows на выделенном тестовом контуре `devtr6`.

Принятые тестовые данные для этапа:
- API key flow: `TEST_DOMAIN=devtr6`, отдельный test API key.
- Login/password flow: отдельные `TEST_USER_TOKEN_BASE_URL`, `TEST_USER_LOGIN`, `TEST_USER_PASSWORD` для получения user token в real smoke tests.

Правило хранения:
- Предпочтительный вариант: env/secrets тестового окружения и CI secrets.
- Хранение прямо в открытом репозитории допускается только если это осознанно подтверждённые несекретные тестовые credentials; по умолчанию так не делать.

- 30.1 Зафиксировать env-контракт для real e2e по обоим flows (`TEST_DOMAIN`, `TEST_API_KEY`, `TEST_USER_TOKEN_BASE_URL`, `TEST_USER_LOGIN`, `TEST_USER_PASSWORD`) — `done`
- 30.2 Добавить real e2e smoke для login/password -> user token получения токена на выделенном тестовом контуре — `done`
- 30.3 Добавить недостающие real e2e сценарии для API-key flow на `devtr6` — `done`
- 30.4 Добавить недостающие real e2e сценарии для user-token flow после получения токена из login/password — `done`
- 30.5 Обновить `README.md`, CI workflow и `AssumptionLog.md` по хранению/запуску этих тестов — `done`

## Этап 31. Browser E2E: полный пользовательский сценарий до MCP Bearer runtime — `done`

Цель: вручную и через реальный браузер подтвердить, что полный пользовательский путь работает не только на уровне unit/mock/real API tests, но и как сквозной продуктовый сценарий.

Обязательный сценарий этапа:
- регистрация нового account через web UI;
- login в account;
- настройка Vetmanager integration через оба поддерживаемых auth flow:
  - `domain + api_key`
  - `login/password -> user token` или эквивалентный актуальный web flow проекта;
- выпуск Bearer-токена через кабинет;
- проверка, что Bearer-токен реально работает в MCP runtime;
- проверка revoke/expired/error-paths там, где это уместно без разрушения тестового контура.

Требование к валидации:
- агент обязан сам прогнать этот сценарий в браузере, а не ограничиваться только unit/e2e тестами;
- результат должен быть зафиксирован в `AssumptionLog.md` с указанием, какой именно абсолютный URL/flow был проверен и какие ограничения остались.

- 31.1 Подготовить browser-checklist полного сценария account -> integration -> bearer token -> MCP call — `done`
- 31.2 Прогнать в браузере сценарий регистрации, логина и настройки integration для API-key flow — `done`
- 31.3 Прогнать в браузере сценарий user-token/login-password flow, если он доступен в текущем UI — `done`
- 31.4 Проверить реальный MCP вызов по выпущенному Bearer-токену после web-настройки — `done`
- 31.5 Зафиксировать результаты browser E2E в `AssumptionLog.md` и при необходимости обновить `README.md`/workflow — `done`

## Этап 32. Privacy messaging и auth transparency — `done`

Цель: явно и корректно объяснить пользователю, какие данные сервис не хранит, что именно используется в auth flow, и когда требуется повторная авторизация.

- 32.1 Добавить на лендинг явный privacy notice о том, что сервис не сохраняет бизнес-данные из Vetmanager для постоянного хранения — `done`
- 32.2 Уточнить формулировки на лендинге и в web UI: какие именно технические auth/integration metadata сервис всё же хранит — `done`
- 32.3 Добавить на экран ввода `login/password` notice о том, что логин и пароль не сохраняются и используются только для получения user token — `done`
- 32.4 Добавить в UI пояснение, что при смене пароля в Vetmanager полученный токен перестанет работать и потребуется повторная авторизация — `done`
- 32.5 Обновить `README.md`, PRD и `AssumptionLog.md` по итоговым privacy/auth формулировкам — `done`

## Этап 33. Token health, token rotation и re-auth UX — `done`

Цель: довести пользовательский контур управления токенами до состояния, где видно работоспособность интеграции, можно безопасно переавторизоваться и заменить нерабочие токены.

- 33.1 Спроектировать и зафиксировать модель состояний интеграции и токенов: `active`, `invalid`, `expired`, `revoked`, `reauth_required`, `unknown` — `done`
- 33.2 Реализовать проверку работоспособности сохранённых Vetmanager credentials/token-based integration — `done`
- 33.3 Добавить отображение статуса токена/интеграции и причины невалидности в кабинете — `done`
- 33.4 Доделать UX смены токена или повторной авторизации без пересоздания аккаунта — `done`
- 33.5 Добавить явный CTA на re-auth для нерабочих токенов и сценариев `password changed` / `token invalidated` — `done`
- 33.6 Продумать и реализовать безопасную стратегию revalidation: on-demand, background или смешанную — `done`
- 33.7 Добавить unit/mock/real/browser e2e тесты на invalid token, manual token rotation и повторную авторизацию — `done`

## Этап 34. Hardening login/password и auth lifecycle UX — `done`

Цель: убедиться, что одноразовые credentials не сохраняются и не утекут через логи, ошибки или побочные механизмы UI/runtime.

- 34.1 Провести аудит пути `login/password -> user token` на предмет сохранения login/password в storage, логах, audit trail и debug output — `done`
- 34.2 Проверить обработку browser autofill, form hints и client-side поведения для полей credentials — `done`
- 34.3 Уточнить и зафиксировать безопасную обработку ошибок token exchange: invalid credentials, API disabled, rate limit, network failure — `done`
- 34.4 Добавить безопасные пользовательские сообщения об ошибках без утечки внутренних деталей или секретов — `done`
- 34.5 Проверить и при необходимости усилить token rotation/re-auth flow для bearer/service token контура — `done`
- 34.6 Обновить документацию, PRD и `AssumptionLog.md` по итоговому auth lifecycle контракту — `done`

## Этап 35. Security audit и remediation backlog — `done`

Цель: провести целостный аудит безопасности веб-контура, bearer runtime и хранения секретов, а затем зафиксировать отдельный backlog исправлений.

- 35.1 Провести аудит хранения секретов: session secret, encryption key, bearer tokens, Vetmanager credentials, env handling — `done`
- 35.2 Провести аудит web auth: cookies, CSRF, session fixation, brute-force/rate limiting, logout/session invalidation — `done`
- 35.3 Провести аудит bearer auth: issuance, display-once semantics, revocation, last-used tracking, invalid-token handling и scope model — `done`
- 35.4 Провести аудит логирования, exception handling и telemetry на предмет утечки секретов — `done`
- 35.5 Провести dependency/config audit: production defaults, security headers, debug mode, SQLite/Postgres operational differences — `done`
- 35.6 Сформировать remediation list с приоритетами `high` / `medium` / `low` и внести его в roadmap отдельными задачами при необходимости — `done`
- 35.7 Зафиксировать результаты аудита в `AssumptionLog.md` и связанных артефактах — `done`

## Этап 36. Security remediation — `done`

Цель: закрыть medium-risk security хвосты, выявленные после этапа 35, и довести web-контур до более строгого production-grade baseline.

- 36.1 Добавить CSRF protection для web forms `/register`, `/login`, `/account/*` — `done`
- 36.2 Добавить brute-force / rate limiting protection для `/login` и `/register` — `done`
- 36.3 Добавить security headers для web UI и production transport (`CSP`, `X-Frame-Options`, `Referrer-Policy`, при необходимости `HSTS` для prod) — `done`
- 36.4 Проверить logout/session invalidation и отсутствие session fixation regressions после hardening — `done`
- 36.5 Добавить unit/http/browser tests на новые security controls и negative paths — `done`
- 36.6 Обновить `README.md`, PRD и `AssumptionLog.md` по итоговым security remediation решениям — `done`

## Этап 37. Landing page для ветврачей и руководителей клиник — `done`

Цель: перепозиционировать главную страницу из developer-centric landing в понятную продуктовую витрину для ветврачей, администраторов и руководителей ветклиник, с явным и заметным акцентом на регистрацию.

- 37.1 Переписать hero и первый экран на языке пользы для ветврачей и руководителей клиник, без упора на Cursor и developer-термины — `done`
- 37.2 Сформулировать главную ценность через понятные сценарии: быстрый доступ к клиентам, пациентам, приёмам, финансам и складу через AI-ассистента — `done`
- 37.3 Убрать узкий акцент на `Cursor` и заменить его на нейтральные формулировки про AI-ассистентов и MCP-совместимые клиенты — `done`
- 37.4 Сделать регистрацию главным CTA первого экрана: выделенная заметная кнопка `Зарегистрироваться` / `Создать аккаунт` — `done`
- 37.5 Добавить с главной явный путь на регистрацию и вход, при этом регистрация должна быть визуально приоритетнее — `done`
- 37.6 Переписать блок `Как это работает` на языке практической пользы, а не runtime/auth implementation details — `done`
- 37.7 Добавить блок `Для кого сервис`: ветврач, администратор, руководитель клиники — `done`
- 37.8 Добавить блок с примерами реальных запросов и сценариев использования для ветклиники — `done`
- 37.9 Сохранить короткий technical block про MCP/API только ниже по странице, не в главном hero — `done`
- 37.10 Добавить tests на landing copy и заметный CTA регистрации — `done`
- 37.11 Прогнать browser-check главной страницы на desktop/mobile и зафиксировать результат — `done`
- 37.12 Обновить `README.md`, PRD и `AssumptionLog.md` по новой продуктовой формулировке landing page — `done`

## Этап 38. Account onboarding и wizard авторизации — `done`

Цель: упростить onboarding в кабинете для нетехнических пользователей, переделать форму подключения Vetmanager в wizard, улучшить UX выпуска bearer-токенов и отдельно расследовать проблемный `login/password -> user token` flow на реальных тестовых данных.

- 38.1 Переписать `/account` на язык пользы для ветклиник, без перегруженных технических формулировок — `done`
- 38.2 Переделать подключение Vetmanager в wizard: сначала выбор способа авторизации, затем только релевантные поля — `done`
- 38.3 Для варианта `API key` показывать только `domain` и `api_key` — `done`
- 38.4 Для варианта `login/password` показывать только `domain`, `api_key`, `login`, `password` — `done`
- 38.5 Убрать одновременный показ всех auth-полей и снизить когнитивную нагрузку формы — `done`
- 38.6 Добавить понятные пользовательские подсказки: когда выбирать `API key`, а когда `login/password` — `done`
- 38.7 Расследовать кейс `https://devtr6.vetmanager2.ru/ + admin4 + 123456`, почему token exchange не приводит к получению рабочего user token — `done`
- 38.8 Добавить более понятную диагностику user-token flow: invalid credentials, invalid api key, disabled token auth, host mismatch, network failure — `done`
- 38.9 Если проблема окажется в контракте Vetmanager или ограничениях тестового окружения, зафиксировать это в `AssumptionLog.md` и пользовательском UI-message — `done`
- 38.10 Улучшить token management UI: статусы, re-auth, замена нерабочих токенов и более понятные действия для пользователя — `done`
- 38.11 Улучшить UX выпуска нового bearer token: после создания пользователь должен сразу видеть raw token без ручного поиска и скролла по странице — `done`
- 38.12 После успешного выпуска token автоматически прокручивать к блоку нового token или показывать его в заметной success-panel в верхней видимой части экрана — `done`
- 38.13 Сделать one-time raw token визуально заметным: отдельная карточка, предупреждение `скопируйте сейчас`, кнопка копирования — `done`
- 38.14 Добавить onboarding state для нового account без integration, чтобы следующий шаг был очевиден сразу после регистрации — `done`
- 38.15 Добавить browser-check на wizard flow кабинета и на сценарий выпуска bearer token, где token сразу остаётся в зоне видимости — `done`
- 38.16 Обновить `README.md`, PRD и `AssumptionLog.md` по итоговому UX/account onboarding контракту — `done`

## Этап 39. Browser E2E главного сценария — `done`

Цель: гарантировать через browser-level проверки, что основной пользовательский путь работает от регистрации до реального MCP-вызова через service bearer token.

- 39.1 Добавить browser E2E полного happy-path: регистрация account — `done`
- 39.2 Добавить browser E2E шага настройки Vetmanager authorization через wizard — `done`
- 39.3 Добавить browser E2E шага выпуска service bearer token — `done`
- 39.4 Добавить browser E2E проверки, что raw bearer token после выпуска сразу виден пользователю и не теряется ниже по странице — `done`
- 39.5 Добавить browser E2E реального MCP-вызова с выпущенным bearer token — `done`
- 39.6 По возможности прогнать happy-path на реальных тестовых данных и зафиксировать ограничения/known failures — `done`
- 39.7 Зафиксировать результат, ограничения и release-check шаги в `AssumptionLog.md` и regression notes — `done`

## Этап 40. Production hardening — `done`

Цель: подготовить security и operational baseline к более реалистичному production deployment, где одного process-local hardening уже недостаточно.

- 40.1 Спроектировать shared rate limiting или edge-enforced protection вместо process-local-only limiter для production deployment — `done`
- 40.2 Проверить multi-instance безопасность web auth, session и CSRF-механизма — `done`
- 40.3 Сформировать ops/security deployment checklist для production — `done`
- 40.4 Обновить `README.md`, PRD и `AssumptionLog.md` по итогам production hardening planning/implementation — `done`

## Этап 41. Исправление user-token flow и ревизия e2e — `done`

Цель: привести `login/password -> user token` к реальному контракту Vetmanager, убрать ложные допущения про `api_key`, обновить UI и сделать e2e-покрытие честным.

- 41.1 Зафиксировать актуальный контракт `POST /token_auth.php`: `multipart/form-data`, поля `login`, `password`, `app_name`, без `X-REST-API-KEY` — `done`
- 41.2 Обновить backend exchange-алгоритм под новый контракт и `app_name=vetmanager-mcp` — `done`
- 41.3 Обновить reauth flow под тот же контракт без `api_key` — `done`
- 41.4 Переделать web UI `/account` и `/account/integration/reauth`: в режиме `login/password` убрать поле `api_key`, обновить тексты и безопасные ошибки — `done`
- 41.5 Добавить и обновить unit/mock/web tests на новый `token_auth.php` flow — `done`
- 41.6 Переписать real e2e для user-token режима: разделить `direct user_token validation` и обязательный `login/password exchange` — `done`
- 41.7 Убрать ложноположительные проверки и `skip`-семантику там, где переданные credentials должны приводить к `fail`, если flow сломан — `done`
- 41.8 Провести аудит остальных real/mock e2e helper'ов и исправить тесты, которые не проверяют заявленный контракт — `done`
- 41.9 Обновить `README.md`, PRD, technical requirements и `AssumptionLog.md` под новый auth flow — `done`
- 41.10 Выполнить полный прогон test suite после аудита и правок — `done`

## Этап 42. Automated Browser Happy Path для web auth flows — `done`

Цель: сделать browser happy-path частью обычного test suite для обоих сценариев авторизации, с автоматической очисткой тестовых аккаунтов. Browser tests с реальными внешними данными остаются отдельной опцией.

- 42.1 Добавить browser test stack в стандартный `pytest` и `docker compose --profile test run --rm test` — `done`
- 42.2 Поднять live HTTP test harness для browser tests и встроить его в общий запуск тестов — `done`
- 42.3 Подготовить deterministic upstream mocks для обоих auth flow, чтобы дефолтные browser tests не зависели от внешнего Vetmanager — `done`
- 42.4 Написать browser happy-path для `domain + api_key`: регистрация -> login -> integration -> bearer issuance -> MCP call — `done`
- 42.5 Написать browser happy-path для `login/password -> user token`: регистрация -> login -> exchange -> integration -> bearer issuance -> MCP call — `done`
- 42.6 Добавить browser assertions на UI-контракт и отсутствие утечек секретов после submit — `done`
- 42.7 Реализовать cleanup helper для удаления тестового account и всех связанных сущностей после каждого browser test — `done`
- 42.8 Добавить regression test на cleanup: после browser tests в БД не остаётся тестовых account и связанных записей — `done`
- 42.9 Обновить `README.md`, PRD и `AssumptionLog.md`: browser happy-path tests входят в обязательный suite — `done`
- 42.10 Добавить optional browser tests с реальными данными как отдельный opt-in режим, не входящий в дефолтный прогон — `done`

## Этап 43. Чистый CI и стабилизация test/runtime lifecycle — `done`

Цель: убрать warning-шум, сделать test infrastructure предсказуемой и усилить quality gate для default suite и CI.

- 43.1 Разобрать и устранить `aiosqlite` thread/event-loop warnings в тестах — `done`
- 43.2 Разобрать `uvicorn/websockets` deprecation warnings в live browser harness — `done`
- 43.3 Ввести policy по warnings: какие допустимы, какие блокируют CI — `done`
- 43.4 Подготовить режим fail-on-unexpected-warnings для default suite — `done`
- 43.5 Разделить test contours: fast, default, opt-in real — `done`
- 43.6 Обновить CI workflow под новые test contours — `done`
- 43.7 Зафиксировать policy в `README.md`, PRD и `AssumptionLog.md` — `done`

## Этап 44. Security review и hardening — `done`

Цель: провести security audit bearer/web/runtime контуров и закрыть найденные риски.

- 44.1 Сформировать threat model для web, bearer auth, MCP runtime и storage — `done`
- 44.2 Проверить секреты, session/cookie/CSRF и safe error handling — `done`
- 44.3 Проверить authz границы bearer token и scope model — `done`
- 44.4 Проверить logging/audit trail на утечки секретов и sensitive metadata — `done`
- 44.5 Проверить rate limiting, abuse cases и brute-force surface — `done`
- 44.6 Проверить SSRF/host resolution/allowlist контур — `done`
- 44.7 Реализовать найденные hardening fixes — `done`
- 44.8 Добавить security regression tests — `done`
- 44.9 Обновить `README.md`, deployment notes и `AssumptionLog.md` — `done`

## Этап 45. Observability, мониторинг и error telemetry — `done`

Цель: сделать сервис наблюдаемым в эксплуатации и упростить расследование инцидентов.

- 45.1 Ввести structured logging contract — `done`
- 45.2 Добавить request/correlation id для web и MCP запросов — `done`
- 45.3 Разделить runtime, audit и security log events — `done`
- 45.4 Добавить health/readiness endpoints — `done`
- 45.5 Добавить базовые service metrics: latency, error rate, auth failures, upstream failures — `done`
- 45.6 Подготовить экспорт в Prometheus-совместимом виде — `done`
- 45.7 Добавить интеграцию с error tracking системой — `done`
- 45.8 Описать runbook по логам, метрикам и расследованию инцидентов — `done`

## Этап 46. Архитектурное ревью и программа рефакторинга — `done`

Цель: провести системный tech review и превратить его в управляемый backlog.

- 46.1 Провести ревью модульных границ: web, auth, client, storage, tools — `done`
- 46.2 Найти дублирование и неявные внутренние контракты — `done`
- 46.3 Оценить связность и зоны высокой сложности — `done`
- 46.4 Проверить test architecture и стоимость поддержки suite — `done`
- 46.5 Сформировать backlog рефакторинга по приоритетам — `done`
- 46.6 Выделить quick wins и long-term refactors — `done`
- 46.7 Зафиксировать архитектурные решения и debt register в артефактах — `done`

## Этап 47. Operational maturity и production readiness — `done`

Цель: довести сервис до более зрелого продового контура.

- 47.1 Описать backup/restore strategy для storage — `done`
- 47.2 Описать secret rotation policy — `done`
- 47.3 Оформить migration/rollback policy — `done`
- 47.4 Добавить post-deploy smoke checks — `done`
- 47.5 Ввести release checklist — `done`
- 47.6 Описать SLO/SLA и базовые alerting thresholds — `done`
- 47.7 Обновить ops docs и `AssumptionLog.md` — `done`

## Этап 48. Stabilize production deploy CI smoke checks — `done`

Цель: устранить падение `Deploy Prod` workflow после успешного деплоя и сделать post-deploy smoke проверку устойчивой к startup race после рестарта контейнера.

- 48.1 Воспроизвести и точно локализовать падение `Deploy Prod` на post-deploy smoke check по GitHub Actions logs и server-side симптомам — `done`
- 48.2 Усилить `scripts/post_deploy_smoke_checks.sh`: добавить ограниченный retry/grace period после рестарта сервиса — `done`
- 48.3 Добавить actionable diagnostics в deploy workflow и/или deploy script: container logs, health probe context, exit reason — `done`
- 48.4 Прогнать shell/static checks и повторно подтвердить зелёный `Deploy Prod` на `main` — `done`
- 48.5 Обновить `README.md`, PRD и `AssumptionLog.md` под новый deploy smoke контракт — `done`

## Этап 49. Production web happy-path and real user-token verification — `done`

Цель: проверить и стабилизировать production web-контур через реальный browser happy-path, включая `login/password -> user token` flow с real Vetmanager credentials, не храня секреты в репозитории.

- 49.1 Воспроизвести и локализовать `500 Internal Server Error` на `https://342915.simplecloud.ru/register` в production — `done`
- 49.2 Найти и исправить production-specific причину падения web registration flow — `done`
- 49.3 Воспроизвести production-сбой `login/password -> user token` в web flow и сравнить его с прямым успешным `token_auth.php` — `done`
- 49.4 Найти и исправить причину, по которой web flow выдаёт `Invalid Vetmanager user token` при валидных real credentials — `done`
- 49.5 Добавить opt-in real e2e regression на `login/password -> user token` через `TEST_DOMAIN`, `TEST_USER_TOKEN_BASE_URL`, `TEST_USER_LOGIN`, `TEST_USER_PASSWORD` — `done`
- 49.6 Пройти production browser happy-path для `/register -> /login -> /account`, включая integration save и bearer issuance, и зафиксировать результат — `done`
- 49.7 Зафиксировать безопасный opt-in workflow для real production/browser verification в README, PRD и AssumptionLog — `done`

## Этап 50. Синхронизация артефактов и reset roadmap baseline — `done`

Цель: привести управленческие и справочные артефакты к единому актуальному состоянию после завершения этапов 1–49 и подготовить чистую точку входа для следующего цикла планирования.

- 50.1 Провести аудит рассинхронов между `Roadmap.md`, `README.md`, `AssumptionLog.md`, `PRD/` и `artifacts/*` — `done`
- 50.2 Зафиксировать текущее product/runtime baseline проекта после этапов 1–49 в справочных артефактах — `done`
- 50.3 Обновить `artifacts/prd-vetmanager-mcp-ru.md` и `artifacts/technical-requirements-vetmanager-mcp-ru.md` под фактическое текущее состояние — `done`
- 50.4 Создать PRD этапа 50 с декомпозицией и правилами синхронизации артефактов — `done`
- 50.5 Обновить `AssumptionLog.md` по итогам синхронизации и зафиксировать новый baseline для дальнейшего roadmap — `done`

## Этап 51. Улучшение главной страницы (лендинг) — `done`

Цель: повысить конверсию, удобство навигации, доступность и SEO лендинга; привести страницу к уровню современных SaaS-продуктов.

### 51.1 Навигация и пользовательские пути — `done`

- 51.1.1 Добавить ссылку «Войти» в основную навигацию topbar — `done`
- 51.1.2 Добавить «Уже зарегистрированы?» под CTA в hero-секции — `done`
- 51.1.3 Добавить hamburger-меню для мобильных устройств (breakpoint ~920px) — `done`
- 51.1.4 Добавить active-state стили для якорных ссылок навигации — `done` (scroll-margin-top на секциях)

### 51.2 Контент и копирайтинг — `done`

- 51.2.1 Добавить краткое объяснение, что такое MCP, в hero или под hero — `done`
- 51.2.3 Добавить FAQ-секцию (что хранится, чем отличается от API, безопасность) — `done`
- 51.2.4 Добавить секцию контактов / поддержки — `done` (email в footer)

### 51.3 Footer — `done`

- 51.3.1 Добавить полноценный footer: copyright, ссылки на регистрацию/вход, документацию, поддержку — `done`
- 51.3.2 Добавить ссылку на политику конфиденциальности (заглушку) — `done`

### 51.4 SEO и мета-теги — `done`

- 51.4.1 Добавить favicon (data URI SVG) — `done`
- 51.4.2 Добавить Open Graph и Twitter Card мета-теги — `done`
- 51.4.3 Добавить canonical URL — `done` (реализовано в landing_page.py)
- 51.4.4 Добавить мета-тег robots — `done`

### 51.5 Доступность (a11y) — `done`

- 51.5.1 Добавить focus-visible стили для клавиатурной навигации — `done`
- 51.5.2 Улучшить контраст мелкого текста (класс `.mini`, цвет `--muted`) — `done`
- 51.5.3 Добавить aria-label к декоративным элементам (seal «VM») — `done`

## Этап 52. Безопасность: hardening — `done`

Цель: закрыть выявленные уязвимости уровня CRITICAL/HIGH/MEDIUM и укрепить защиту перед production-нагрузкой.

### 52.1 Startup-валидация секретов — `done`

- 52.1.1 Добавить fail-fast проверку `STORAGE_ENCRYPTION_KEY` при старте сервера (до приёма запросов) — `done`
- 52.1.2 Добавить fail-fast проверку `WEB_SESSION_SECRET` при старте сервера — `done`
- 52.1.3 Добавить `STORAGE_ENCRYPTION_KEY` в `.env.example` с инструкцией генерации — `done`

### 52.2 Защита от DoS и брутфорса — `done`

- 52.2.1 Добавить лимит на размер form payload в `_read_form` (max 100 KB, HTTP 413) — `done`
- 52.2.2 Добавить per-email lockout для логина (10 попыток за 15 минут, namespace `login_lockout`) — `done`
- 52.2.3 Добавить per-email rate limiting на регистрацию (3 попытки за 1 час, namespace `register_email`) — `done`

### 52.3 Пароли и сессии — `done`

- 52.3.1 Усилить требования к паролю: минимум 10 символов, uppercase, lowercase, цифра — `done`
- 52.3.2 Сократить время жизни сессии с 14 дней до 24 часов (настраиваемо через WEB_SESSION_MAX_AGE_SECONDS) — `done`
- 52.3.3 Реализовать server-side session revocation — `stop` (вынесено в этап 282;
  отложено при закрытии этапа 52, требует хранения сессий в БД)

### 52.4 Прочее — `done`

- 52.4.1 Добавить CSP-заголовок для JSON-эндпоинтов (`default-src 'none'`) — `done`
- 52.4.2 Убрать upstream response text из сообщений об ошибках в `vetmanager_client.py` — `done`

## Этап 53. Архитектура: рефакторинг и БД — `done`

Цель: устранить god-модули, дублирование кода и пробелы в схеме БД.

### 53.1 Рефакторинг web.py — `done`

(выполнен в этапе 59)

- 53.1.1 Выделить response builders — `done` (shared helpers остались в web.py, 400 строк)
- 53.1.2 Выделить HTML-рендеринг — `done` (web_html.py, 662 строки)
- 53.1.3 Разделить route-регистрацию — `done` (web_routes_account.py, web_routes_auth.py, web_routes_system.py)

### 53.2 Разделение vetmanager_client.py — `done`

(неактуально: 253 строки, дальнейшее дробление не оправдано)

### 53.3 Устранение связанности — `done`

(неактуально: web_security.py 195 строк, session-паттерн используется 3 раза)

### 53.4 База данных — `done`

- 53.4.1 Добавить индексы на FK-колонки `ServiceBearerToken.account_id` и `VetmanagerConnection.account_id` — `done`
- 53.4.2 Добавить CHECK constraints или Enum для статусных полей — `done`
- 53.4.3 Верифицировать миграцию 3 (token scope policy) на соответствие `storage_models.py` — `done` (migration 3 adds access_policy_version + scopes_json, matches model)

## Этап 54. Инфраструктура: production hardening — `done`

Цель: подготовить инфраструктуру к multi-worker деплою и устранить пробелы в контейнеризации.

### 54.1 Docker — `done`

- 54.1.1 Multi-stage build: `base` → `production` (без test deps) и `test` (с Playwright, pytest) — `done`
- 54.1.2 Добавить `HEALTHCHECK` инструкцию в Dockerfile (production stage) — `done`
- 54.1.3 Добавить resource limits (1 CPU, 512M memory) в docker-compose.yml — `done`
- 54.1.4 Добавить явный named volume `mcp-data` для SQLite data directory — `done`

### 54.2 Distributed state (Redis) — отложен (single-process достаточно для текущей нагрузки)

- 54.2.1 Добавить Redis-backed rate limiter для поддержки multi-worker режима — `done`
- 54.2.2 Перевести request cache на Redis (или задокументировать ограничение single-process) — `done` (документировано как single-process с graceful degradation; полная Redis миграция вынесена в backlog как отдельный этап после реальной потребности в multi-worker)
- 54.2.3 Включить account_id в ключ кэша для изоляции между аккаунтами — `done`

## Этап 55. Расширение MCP-инструментов: недостающие CRUD-операции — `done`

Цель: довести покрытие CRUD-операций до максимума, разрешённого Vetmanager REST API. Матрица ограничений зафиксирована в `artifacts/api_crud_permissions-ru.md`.

### 55.1 Недостающие UPDATE-инструменты — `done`

- 55.1.1 `update_invoice` — редактирование счёта (API: Invoice — полный CRUD разрешён) — `done`
- 55.1.2 `update_pet` — расширен набор полей (sex, color_id, chip_number, weight, status, owner_id) — `done`
- 55.1.3 `update_user` — редактирование данных сотрудника (API: User — restUpdate разрешён) — `done`
- 55.1.4 `update_hospitalization` — изменение статуса/описания госпитализации (API: Hospital — restUpdate разрешён) — `done`
- 55.1.5 `update_supplier` — редактирование поставщика (API: Suppliers — doRestUpdate реализован) — `done`

### 55.2 Недостающие DELETE-инструменты — `done`

- 55.2.1 `delete_client` — удаление клиента (API: Client — DELETE разрешён) — `done`
- 55.2.2 `delete_pet` — удаление питомца (API: Pet — DELETE через наследование) — `done`
- 55.2.3 `delete_invoice` — удаление счёта (API: Invoice — restDelete разрешён) — `done`
- 55.2.4 `delete_invoice_document` — удаление позиции счёта (API: InvoiceDocument — DELETE через наследование) — `done`

### 55.3 Недостающие CREATE-инструменты — `done`

- 55.3.1 `create_timesheet` — создание записи расписания (API: Timesheet — doRestCreate реализован) — `done`
- 55.3.2 `create_good` — создание товара/услуги (API: Good — CRUD доступен) — `done`
- 55.3.3 `update_good` — редактирование товара/услуги — `done`
- 55.3.4 `create_supplier` — создание поставщика (API: Suppliers — doRestCreate реализован) — `done`
- 55.3.5 `create_invoice_document` — уже реализовано как `add_invoice_document`, верифицировано — `done` (superseded by Stage 162: MCP create tool removed)

### 55.4 Обновление существующих инструментов — `done`

- 55.4.1 `update_client` — расширен: middle_name, cell_phone, address, city_id, street_id, note, status — `done`
- 55.4.2 `update_admission` — расширен: client_id, pet_id, clinic_id, type — `done`
- 55.4.3 `update_medical_card` — проверен, набор полей достаточный — `done`

### 55.5 Документация ограничений — `done`

- 55.5.1 Обновить README: задокументировать какие операции недоступны и почему — `done`
- 55.5.2 Обновить AssumptionLog с итогами этапа — `done`

## Этап 56. Синхронизация документации и артефактов — `done`

Цель: привести документацию в соответствие с текущим состоянием проекта (101 инструмент, 87→101 в README, обновить PRD и tech requirements, закрыть пробелы после ревью).

### 56.1 README.md — `done`

- 56.1.1 Исправить счётчик инструментов (87 → актуальное число) и таблицу по группам — `done`
- 56.1.2 Добавить в таблицу недостающие инструменты: profiles, analytics, messages, stock balance — `done`
- 56.1.3 Добавить deploy-prod.yml в секцию CI/CD — `done`
- 56.1.4 Добавить canonical URL на лендинг (исторически production host был `342915.simplecloud.ru`; заменён на `vetmanager-mcp.vromanichev.ru` в этапе 89.2) — `done`

### 56.2 PRD и tech requirements — `done`

- 56.2.1 Обновить `artifacts/prd-vetmanager-mcp-ru.md`: web-контур, rate limiting, health endpoints — `done`
- 56.2.2 Обновить `artifacts/technical-requirements-vetmanager-mcp-ru.md`: storage layer, session security, password hashing, rate limiting — `done`

### 56.3 Остальные артефакты — `done`

- 56.3.1 Создать недостающий PRD для этапа 54 (инфраструктура) — `done`
- 56.3.2 Обновить `artifacts/tech-debt-register-vetmanager-mcp-ru.md`: добавить items из stages 51-55 — `done`
- 56.3.3 Обновить `artifacts/release-checklist-vetmanager-mcp-ru.md`: browser E2E gate, security sign-off — `done`
- 56.3.4 Обновить `artifacts/security-threat-model-vetmanager-mcp-ru.md`: отметить ремедиацию T4, T5 после stages 44-52 — `done`
- 56.3.5 Обновить AssumptionLog — `done`

## Этап 57. Deploy safety и инфраструктурная надёжность — `done`

Цель: предотвратить повторение потери данных и сбоев деплоя, усилить production safety.

- 57.1 Добавить `--volumes` protection: `docker compose down` без `--volumes` (уже так, но задокументировать) — `done`
- 57.2 Добавить pre-deploy database migration check (Alembic `current` vs `heads`) — `done`
- 57.3 Добавить post-deploy DB integrity smoke: проверка что таблицы accounts, service_bearer_tokens существуют — `done`
- 57.4 Добавить rollback script: восстановление БД из последнего backup — `done`
- 57.5 Добавить CI test для deploy script (shellcheck, dry-run) — `done`
- 57.6 Обновить AssumptionLog и release checklist — `done`

## Этап 58. Dependency pinning и security hardening — `done`

Цель: закрепить воспроизводимость сборки и убрать оставшиеся security debt items.

- 58.1 Добавить upper bounds к зависимостям в Dockerfile (fastmcp<3, httpx<1, etc.) — `done`
- 58.2 Убрать `style-src 'unsafe-inline'` из CSP (вынести стили в external CSS или nonce) — `done` (частично: документировано, nonce не добавлен — inline style="" всё ещё требует unsafe-inline, TD-55-02 остаётся)
- 58.3 Добавить `upgrade-insecure-requests` в CSP для production — `done`
- 58.4 Обновить security threat model по итогам — `done`

## Этап 59. Рефакторинг web.py (god-module split) — `done`

Цель: разбить god-module web.py (1533 строк) на модули с чёткими границами ответственности.

- 59.1 Выделить route handlers в `web_routes_auth.py` (login, register, logout) — `done`
- 59.2 Выделить route handlers в `web_routes_account.py` (account, integration, tokens) — `done`
- 59.3 Выделить health/metrics endpoints в `web_routes_system.py` — `done`
- 59.4 Выделить HTML rendering helpers в `web_html.py` — `done`
- 59.5 Оставить в web.py только оркестрацию (register_web_routes) — `done`
- 59.6 Обновить тесты, AssumptionLog, tech debt register — `done`

## Этап 60. Test suite refactoring — `done`

Цель: разбить крупные test-файлы и добавить coverage reporting.

- 60.1 Сплитить test_e2e_mock.py (~2019 строк) по доменным группам — `done`
- 60.2 Добавить coverage reporting в CI (pytest-cov, минимальный порог 50%) — `done`
- 60.3 Обновить AssumptionLog и tech debt register — `done`

---

## Этап 61. Ревью архитектуры (code smells) — `done`

Цель: выявить архитектурные запахи, нарушения SRP, скрытые связности, дублирование, god-objects и предложить рефакторинг.

- 61.1 Ревью модулей server.py, vetmanager_client.py, web.py — ответственности, размер, связность — `done`
- 61.2 Ревью tools/ — дублирование паттернов между tool-модулями, возможность обобщения — `done`
- 61.3 Ревью storage layer — модели, сервисы, миграции: утечки абстракций, circular imports — `done`
- 61.4 Ревью auth chain — request_auth, runtime_auth, web_auth, web_security: пересечение ответственностей — `done`
- 61.5 Составить список найденных запахов с приоритетами и планом устранения — `done`
- 61.6 Обновить AssumptionLog и tech debt register — `done`

## Этап 62. Ревью артефактов — `done`

Цель: выявить устаревшие, неактуальные или недостающие артефакты; привести документацию в соответствие текущему состоянию проекта.

- 62.1 Аудит artifacts/: пройти каждый файл, проверить актуальность относительно текущего кода — `done`
- 62.2 Аудит PRD/: выявить этапы с устаревшими решениями или расхождениями с реализацией — `done`
- 62.3 Проверить README.md, AssumptionLog.md, AGENTS.md на соответствие текущей архитектуре — `done`
- 62.4 Составить список: что удалить, что обновить, что добавить — `done`
- 62.5 Выполнить обновления и удаления по списку — `done`
- 62.6 Обновить AssumptionLog — `done`

## Этап 63. Ревью тестируемости (особенно E2E) — `done`

Цель: оценить покрытие, надёжность и поддерживаемость тестов; усилить E2E-контур.

- 63.1 Аудит покрытия: какие tools/routes/flows не покрыты тестами — `done`
- 63.2 Ревью E2E-тестов: стабильность, flakiness, зависимость от timing/порядка — `done`
- 63.3 Ревью mock-контрактов: соответствуют ли моки реальному API Vetmanager — `done`
- 63.4 Оценить test isolation: побочные эффекты между тестами, shared state — `done`
- 63.5 Составить план: недостающие E2E-сценарии, улучшения стабильности — `done`
- 63.6 Реализовать приоритетные улучшения — `done` (выполнено в этапах 68 и 60)
- 63.7 Обновить AssumptionLog и tech debt register — `done`

## Этап 64. Ревью визуала — `done`

Цель: оценить и улучшить UI лендинга, форм регистрации/логина, дашборда аккаунта.

- 64.1 Визуальный аудит лендинга: layout, типографика, адаптивность, CTA — `done`
- 64.2 Визуальный аудит форм: регистрация, логин, интеграция, токены — UX, валидация, ошибки — `done`
- 64.3 Визуальный аудит дашборда аккаунта: информативность, навигация — `done`
- 64.4 Проверка доступности (a11y): контраст, фокус, семантика, screen reader — `done`
- 64.5 Проверка мобильной адаптивности на реальных viewport-ах — `done`
- 64.6 Составить список исправлений — `done` (реализация в этапе 69)
- 64.7 Обновить AssumptionLog — `done`

## Этап 65. Ревью безопасности — `done`

Цель: комплексный аудит безопасности — аутентификация, хранение секретов, инъекции, заголовки, конфигурация.

- 65.1 Аудит auth chain: bearer token validation, session management, CSRF — `done`
- 65.2 Аудит хранения секретов: encryption key management, credential rotation, key derivation — `done`
- 65.3 Аудит input validation: инъекции через tool-аргументы, filter/sort параметры — `done`
- 65.4 Аудит HTTP-заголовков: CSP, CORS, HSTS, cookie flags — `done`
- 65.5 Аудит конфигурации: .env exposure, debug mode, error messages с внутренними деталями — `done`
- 65.6 Аудит зависимостей: known CVEs, outdated packages — `done` (рекомендация: добавить pip audit в CI)
- 65.7 Составить отчёт с severity и планом ремедиации — `done`
- 65.8 Обновить security threat model и AssumptionLog — `done`

## Этап 66. Ревью использования ресурсов API Vetmanager — `done`

Цель: убедиться что кеширование на стороне сервиса эффективно работает, минимизировать лишние запросы к upstream API.

- 66.1 Аудит request_cache.py: TTL-стратегия, cache hit ratio, инвалидация после мутаций — `done`
- 66.2 Аудит vetmanager_client.py: дублирующие запросы, N+1 проблемы, избыточные вызовы — `done`
- 66.3 Проверить что все GET-запросы к справочным данным проходят через кеш — `done`
- 66.4 Проверить что мутации (POST/PUT/DELETE) корректно инвалидируют связанные кеши — `done`
- 66.5 Оценить rate limiting к upstream API: текущий 0.05s gap, достаточность при нагрузке — `done`
- 66.6 Добавить метрики кеша: hit/miss ratio, eviction count — в Prometheus — `done` (реализовано в service_metrics.py: vetmanager_cache_hits_total)
- 66.7 Рассмотреть bulk-запросы и prefetch для частых сценариев (список клиентов + питомцы) — `done`
- 66.8 Обновить AssumptionLog и tech debt register — `done`

## Этап 67. Устранение архитектурных запахов (по итогам этапа 61) — `done`

Цель: устранить найденные code smells по приоритету, начиная с CRITICAL и HIGH.

### 67.1 CRUD factory для tools/ (TD-61-02) — `done`

- 67.1.1 Создать generic helpers: `crud_list()`, `crud_by_id()`, `crud_create()`, `crud_update()`, `crud_delete()` — `done`
- 67.1.2 Создать `paginate_all()` utility (TD-61-07) — `done`
- 67.1.3 Перевести tool-модули на generic helpers — `done`
- 67.1.4 Убедиться что тесты проходят, обновить AssumptionLog — `done`

### 67.2 Декомпозиция VetmanagerClient (TD-61-01) — `done`

- 67.2.1 Выделить `host_resolver.py` (host resolution + billing API) — `done`
- 67.2.2 Вынести scope checking в bearer_auth (fail-fast, TD-61-06) — `done`
- 67.2.3 Оставить в VetmanagerClient только HTTP orchestration — `done`
- 67.2.4 Убедиться что тесты проходят, обновить AssumptionLog — `done`

### 67.3 Storage layer cleanup (TD-61-03, TD-61-04, TD-61-05) — `done`

- 67.3.2 Унифицировать доступ к encryption key через `get_storage_encryption_key()` — `done`
- 67.3.3 Выделить `domain_validation.py` с публичной `validate_domain()` — `done`
- 67.3.4 Убедиться что тесты проходят, обновить AssumptionLog и tech debt register — `done`

## Этап 68. Устранение проблем тестируемости (по итогам этапа 63) — `done`

Цель: закрыть пробелы покрытия и повысить стабильность E2E-тестов.

### 68.1 Покрытие непокрытых tools — `done`

- 68.1.1 Добавить mock-тесты: get_invoice_by_id, get_medical_card_by_id, update_medical_card — `done`
- 68.1.2 Добавить тест normalization обоих ключей MedicalCards — `done`

### 68.2 Error scenario тесты — `done`

- 68.2.1 Добавить тесты HTTP-ошибок: 400, 401, 404, 422, 429 — `done`
- 68.2.2 Добавить тесты: timeout, malformed JSON — `done`

### 68.3 Стабильность browser E2E — `done`

- 68.3.1 Заменить wait_for_timeout(50) на visibility waits — `done`
- 68.3.2 Добавить data-testid атрибуты в HTML, обновить селекторы — `done`

### 68.4 Аудит test-файлов без тестов — `done`

- 68.4.1 Проверить 9 файлов — `done` (все файлы содержат тесты, audit finding был ложным)

### 68.5 Обновить AssumptionLog и tech debt register — `done`

## Этап 69. Устранение проблем визуала (по итогам этапа 64) — `done`

Цель: исправить найденные UI/UX/a11y проблемы.

### 69.1 Приоритет 1 (HIGH) — `done`

- 69.1.1 Исправить heading hierarchy: hero → h1 — `done`
- 69.1.2 Добавить требования к паролю в форму регистрации — `done`
- 69.1.3 Перевести заголовки дашборда на русский — `done`
- 69.1.4 Визуально разделить секции дашборда (cards/separators) — `done`
- 69.1.5 Добавить hamburger menu для мобильного header — `done` (уже был реализован в landing_page.py)

### 69.3 Приоритет 3 (LOW) — `done`

- 69.3.1 Обновить год в футере — `done`
- 69.3.2 Исправить mixed language в описаниях форм — `done`

### 69.4 Обновить AssumptionLog и тесты — `done`

## Этап 70. Ремедиация безопасности (по итогам этапа 65) — `done`

Цель: устранить найденные уязвимости по приоритету.

### 70.1 CRITICAL + HIGH — `done`

- 70.1.1 Унифицировать auth error messages в bearer_auth.py (S1) — `done`
- 70.1.2 Исправить timing attack в verify_account_password: dummy PBKDF2 при early return (S2) — `done`

### 70.2 MEDIUM — `done`

- 70.2.1 Session fixation: cookie перезаписывается при логине (S3) — `done` (уже работает корректно — redirect создаёт новый response)
- 70.2.2 Добавить random nonce в session token (S4) — `done`
- 70.2.3 Валидация формата encryption key при startup (S6) — `done`

### 70.3 LOW + CI — `done`

- 70.3.2 Логирование успешных аутентификаций (S9) — `done`

### 70.4 Обновить security threat model, тесты, AssumptionLog — `done`

## Этап 71. Оптимизация кеширования и API usage (по итогам этапа 66) — `done`

Цель: добавить cache bounds, метрики, параллелизировать profile tools, устранить N+1.

### 71.1 Cache bounds и LRU (R1) — `done`

- 71.1.1 Добавить max_entries в InMemoryTaggedCache с LRU eviction — `done`
- 71.1.2 Добавить Prometheus метрики кеша: hits, misses, invalidations, size (R3) — `done`

### 71.2 Устранение N+1 (R2) — `done`

- 71.2.2 get_client_profile, get_pet_profile: параллелизация через asyncio.gather() (R4) — `done`

### 71.3 Обновить AssumptionLog и tech debt register — `done`

## Этап 72. Deploy safety: защита данных PostgreSQL — `done`

Цель: исключить потерю данных при деплое, добавить ежедневный бекап.

- 72.1 Исправить deploy_server.sh: не пересоздавать postgres контейнер при деплое — `done`
- 72.2 Добавить pre-deploy проверку наличия PG_VERSION в data dir — `done`
- 72.3 Создать скрипт ежедневного бекапа с ротацией (30 дней) — `done`
- 72.4 Установить cron на production сервере — `done`
- 72.5 Проверить что данные живут при деплое — `done`

## Этап 73. IP mask ограничение для bearer токенов — `done`

Цель: возможность ограничить использование bearer токена по IP-маске.

- 73.1 Миграция: allowed_ip_mask column в service_bearer_tokens — `done`
- 73.2 Модель: get_allowed_ip_mask() method — `done`
- 73.3 Валидация: validate_ip_mask(), ip_matches_mask() в domain_validation.py — `done`
- 73.4 Enforcement: IP check в bearer_auth.py — `done`
- 73.5 Выпуск токенов: ip_mask parameter в service_token_service — `done`
- 73.6 Web UI: форма, handler, список токенов — `done`
- 73.7 Лендинг: информация об IP ограничении — `done`
- 73.8 Тесты: 21 тест в test_ip_mask.py — `done`

## Этап 74. Подготовка к публичному релизу репозитория — `done`

Цель: сделать репозиторий публичным, причесать README и лендинг для внешней аудитории, добавить ссылку на GitHub и примечание о self-hosted деплое.

- 74.1 Создать LICENSE (MIT) — `done`
- 74.2 Создать SECURITY.md (responsible disclosure) — `done`
- 74.3 README.md: badges, обезличить домен/IP, секции Self-hosted, Contributing, English note — `done`
- 74.4 landing_page.py: GitHub ссылка в topbar/footer, секция Open Source — `done`
- 74.5 Сделать репозиторий публичным (gh repo edit --visibility public, topics) — `done`
- 74.6 Обновить AssumptionLog — `done`

## Этап 75. Улучшение отображения нового bearer-токена — `done`

Цель: при выпуске нового bearer-токена показать его максимально явно — полный токен видимый в интерфейсе, кнопка копирования, предупреждение что токен пропадёт.

- 75.1 Переработать token-flash: полный токен виден, кнопка копирования, явное предупреждение — `done`
- 75.2 Обновить тесты — `done`
- 75.3 Обновить AssumptionLog — `done`

## Этап 76. Инструмент `get_inactive_pets` — `done`

Цель: предоставить инструмент для поиска питомцев, не посещавших клинику N месяцев (фильтр по дате последнего приёма).

- 76.1 Реализовать `get_inactive_pets(months)` в `tools/` — фильтр по admissions + invoices + medical cards — `done`
- 76.2 Добавить unit/mock тесты для `get_inactive_pets` — `done`
- 76.3 Проверить интеграцию через ai-assistant (сценарий в брифинге/чате) — `done` (деплой и тест в production — при следующем деплое)

## Этап 77. Inactive clients/pets через client.last_visit_date — `done`

Цель: оптимизация поиска неактивных клиентов и питомцев + новый tool get_inactive_clients. Использует серверное поле client.last_visit_date. Default top 50, default window 13-24 месяца.

- 77.1 Helper tools/_inactive_helpers.py: window calc + fetch clients + find pets — `done`
- 77.2 Новый tool get_inactive_clients (default 13-24м, top 50, sort DESC) — `done`
- 77.3 Рефакторинг get_inactive_pets: per-pet проверка invoice→medcard — `done`
- 77.4 Bug fix: client_id → owner_id в tools/pet.py для GET /rest/api/pet — `done`
- 77.5 Tool descriptions: явно про default window и customization — `done`
- 77.6 Тесты helper + clients + pets + owner_id consistency — `done`
- 77.7 Удалить старую реализацию get_inactive_pets (3-source check) — `done`
- 77.8 Зафиксировать Pet.owner_id в AssumptionLog — `done`

## Этап 78. Ergonomic filters: именованные параметры для LLM-discoverability — `done`

Цель: устранить класс ошибок, когда LLM не может воспользоваться инструментом потому что нужный фильтр доступен только через generic `filter=[{"property":...}]`. Добавить явные именованные параметры-синтаксический сахар поверх существующего filter-контракта, без расширения поведения API.

- 78.1 `get_pets.alias` (paired с `owner_id`), standalone alias → ValueError, tool description с цепочкой «owner → pet» — `done`
- 78.2 `get_clients.phone` (с нормализацией через helper) + `get_clients.email`, min 4 цифры для phone — `done`
- 78.3 `get_users.name` (two-request merge last_name + first_name), `position_id`, `is_active` tri-state — `done`
- 78.4 `get_admissions`: `date_from`/`date_to`, `doctor_id→user_id`, `pet_id→patient_id`, `client_id`, enum status в docstring + bugfix перевода `date` с LIKE на `>=`/`<` (против next midnight для fractional-seconds safety) — `done`
- 78.5 `get_goods`: `title` LIKE, `group_id`, `is_active` — `done`
- 78.6 `get_invoices`: `payment_status` (none/partial/full), `pet_id` — `done`
- 78.7 24 теста (`test_ergonomic_filters.py`): filter composition с user-supplied filter[], validation errors, tri-state is_active — `done`

## Этап 79. Helper относительных дат для date-параметров — `done`

Цель: принимать `today`/`yesterday`/`tomorrow`/`+Nd`/`-Nd`/`+Nw`/`-Nw`/`+Nm`/`-Nm` во всех date-параметрах инструментов. API Vetmanager по умолчанию отдаёт данные в часовом поясе клиники — helper работает с локальной датой без TZ-конверсий.

- 79.1 Реализовать `validators.parse_date_param(value, today=None)` + cap на ±20 лет для защиты от OverflowError — `done`
- 79.2 Применить в `get_admissions`, `get_invoices`, `get_average_invoice` (inactive_clients/pets принимают `months: int`, не date-строки — out of scope) — `done`
- 79.3 34 unit-теста: абсолютный ISO, keywords, +/-Nd/w/m, end-of-month clamp, високосный год, cross-year, december branch, невалидный формат, too-large reject — `done`

## Этап 80. `get_doctor_free_slots` — свободные окна врача на неделю/2 недели/месяц — `done`

Цель: дать LLM прямой ответ на «куда можно записать к доктору X». Серверного эндпоинта у Vetmanager нет — вычисляем на клиенте: `(timesheet intervals) MINUS (active admissions)`, где перерывы/обед представлены как gap между соседними timesheet-строками того же дня.

- 80.1 Real API probe на devtr6: подтверждён формат `begin_datetime`, night-shifts переходят через полночь как одна строка, admission_length `"00:00:00"` встречается, filter `>=`/`<` работает — `done`
- 80.2 Pure-функция `tools/_slots_helpers.py` (merge_intervals, subtract_intervals, chunk_into_slots, compute_free_slots, parse_admission_length, parse_vm_datetime) — `done`
- 80.3 Tool `get_doctor_free_slots` в `tools/schedule.py` с validation, overlap-fetch timesheet, admission back-slack 24h (fix по ревью Codex), per-clinic grouping, clip to window — `done`
- 80.4 37 unit-тестов `test_slots_helpers.py`: merge/subtract/chunk edge cases, lunch-gap multi-row, night-shift crossing midnight, NULL length — `done`
- 80.5 14 e2e mock тестов: validation, happy paths, deleted/not_approved ignored, night shift, long admission overlap from previous day, max_rows guard — `done`
- 80.6 Tool description с цепочкой `get_users → get_doctor_free_slots` + domain synonyms; `paginate_all.max_rows` cap добавлен — `done`

## Этап 81. Эргономические обёртки для типовых вопросов — `done`

Цель: выделить в самостоятельные MCP-tools те операции, которые LLM-у трудно собрать из общих инструментов, несмотря на этап 78.

- 81.1 `get_client_upcoming_visits(client_id, pet_id=0, date_from=today, days=90, limit=20)` — тонкая обёртка: client_id + date range + sort ASC + client-side filter по активным статусам — `done`
- 81.2 `get_daily_schedule(date=today, doctor_id=0, clinic_id=0, limit=100)` — все приёмы дня, sort ASC, фильтр по активным статусам — `done`
- 81.3 9 e2e mock тестов `test_convenience_tools.py` + tool descriptions с domain synonyms + real API smoke на devtr6 — `done`

## Этап 82. Hot-fix этапа 78: корректный поиск клиента по телефону через `/rest/api/ClientPhone` — `done`

Цель: исправить deferred issue этапа 78 — `get_clients.phone` не работал для полных номеров, потому что в БД `cell_phone` хранится с форматированием (`"(918)414-02-59"`). Обнаружено в legacy PHP: есть отдельная таблица `clients_phones` с `clean_phone` (digits-only), экспонируется в REST как `/rest/api/ClientPhone` (регистр важен).

- 82.1 Helper `_resolve_client_ids_by_phone` с двухпроходным поиском: сначала trailing-10 digits (покрывает RU/US/CA 10-digit national plan), fallback к full digits (покрывает UK/etc non-10 plans) — `done`
- 82.2 Phase 1 cap: `totalCount > 100` → `ValueError("phone search too broad")` вместо silent truncation — `done`
- 82.3 Phase 2: batch-fetch клиентов через `id IN [...]`, композируется с `status`/`email`/user-filter — `done`
- 82.4 7 тестов на двухфазный поиск, fallback, truncation, dedupe по client_id + real API verify на devtr6 для `+7 (918)...`, `8 918...`, `7 918...`, `918414` — все работают — `done`

## Этап 83. Оптимизация `get_inactive_pets` через `IN` оператор (устранение N+1) — `done`

Цель: устранить N+1 в `get_inactive_pets`. Текущий алгоритм делал 1-2 запроса на каждого питомца клиента (invoice + medcard). Probe подтвердил поддержку `IN` оператора с JSON-list value на `invoice.pet_id` и `MedicalCards.patient_id`.

- 83.1 Real API probe: `IN` работает на `invoice.pet_id`, `MedicalCards.patient_id`, `admission.status` с list value — `done`
- 83.2 Refactor `tools/_inactive_helpers.py::find_pets_at_client_last_visit`: один batched invoice запрос с `pet_id IN [ids]` + один batched medcard запрос для pets без invoice-матча, per-pet цикл убран — `done`
- 83.3 Новый тест `test_get_inactive_pets_batches_invoice_and_medcard_via_in_operator` (проверяет call_count=1 для invoice и medcard routes + корректное разбиение на visited/fallback) — `done`
- 83.4 Real API замер на devtr6: latency=1.71s для 2 клиентов (раньше ~5-15s на 50) — `done`

## Этап 84. API-level `status IN [...]` в convenience tools — `done`

Цель: в этапе 81 (`get_client_upcoming_visits`, `get_daily_schedule`) активные статусы фильтруются client-side после `get_admissions` запроса. С подтверждённой в этапе 83 поддержкой `status IN [list]` — переходим на API-level фильтрацию: точнее `totalCount`, меньше данных по сети, стабильный envelope без `filtered_from_total`.

- 84.1 Probe: `admission?filter=[status IN ["save","accepted","directed"]]` работает (подтверждено в этапе 83) — `done`
- 84.2 Заменить client-side post-filter на API-level `status IN ACTIVE_ADMISSION_STATUSES` в `get_client_upcoming_visits` и `get_daily_schedule`, убрать `filtered_from_total` — `done`
- 84.3 Обновить тесты: `test_daily_schedule_filters_inactive_statuses_via_api` проверяет что filter содержит `status IN`, а response не содержит deleted/not_approved — `done`
- 84.4 Real API verify: `get_daily_schedule(date="2024-10-31")` возвращает 1 запись со статусом `delayed`, filter содержит `status IN [...]` — `done`

## Этап 85. Инфраструктура super-review (deep-review skill) — `done`

Цель: периодическое многоплановое ревью проекта через skill `/super-review` — 8 специализированных ревьюеров + codex-blindspot + aggregator + Codex arbitration. Baseline-ревью 2026-04-17 на scope=full зафиксировал системные темы и сформировал бэклог этапов 86-95.

- 85.1 Создать 10 subagent'ов в `.claude/agents/reviewer-*.md` (code, architecture, docs, security, performance-and-reliability, observability, tests, product, codex-blindspot, aggregator) — `done`
- 85.2 Skill `/super-review` в `.claude/commands/super-review.md` — параллельный запуск 9 ревьюеров + workflow-check + aggregator + Codex arbitration — `done`
- 85.3 `scripts/review_workflow_check.sh` — механические проверки (PRD/Roadmap/AssumptionLog/diff size) в YAML-формате findings — `done`
- 85.4 Раздел §5a «Post-stage Deep Review» в `CLAUDE.md` — `done`
- 85.5 Baseline-ревью 2026-04-17: `artifacts/review/2026-04-17-baseline-post-stage-84.md` — 144 findings, 4 blocker + 22 high — `done`
- 85.6 Укрепить `artifacts/api-research-notes-ru.md` секцией «Поля и их реальные имена — чек-лист» (authoritative backend ExtJS + support-bot-base) + обязать все API-касающиеся ревьюеры читать её — `done`

## Этап 86. Hot-fix: create_admission + get_medical_cards_by_client_id (F1, F2) — `done`

Цель: устранить два product-blocker'а из baseline-ревью 2026-04-17, ломающих ключевые сценарии (создание приёма, медкарты клиента).

- 86.1 `create_admission`: payload переписать на `{user_id, admission_date, patient_id, client_id, status}`, дефолт `status='save'` (вместо `'assigned'`); внешние имена параметров `doctor_id/date/pet_id` оставить для LLM-эргономики и мапить на границе API — `done`
- 86.2 `get_medical_cards_by_client_id`: фильтр pets `client_id` → `owner_id`; batch-fetch медкарт через `patient_id IN [ids]` вместо N+1 цикла + short-circuit при пустых pet_ids — `done`
- 86.4 Тесты: 6 новых в `tests/test_api_contracts_hotfix.py` — mapping, default status, explicit status passthrough, owner_id filter, IN batch, no-pets short-circuit — `done`
- 86.6 PRD `PRD/этап-86-hotfix-api-contracts.md` + AssumptionLog + Codex review — `done`

## Этап 87. Post-migration consistency sweep — `done`

Цель: закрыть сквозную тему baseline-ревью «drift после миграций». Найти и пофиксить все места, где старые имена полей (`client_id` у pet, `pet_id` у admission/medical_card, legacy prompts) пережили миграции stage 77.4 / 82-83.

- 87.1 `prompts.py` audit: `book-appointment` (get_pets client_id→owner_id), `unconfirmed_appointments` (range dates + status='not_confirmed' API-level), `unpaid_invoices` (payment_status='none'/'partial'), `client_no_visit` (→ get_inactive_clients с ceiling months_min), `search_good` (title), `low_stock` — отложен, требует bulk-tool — `done`
- 87.2 `tools/operations.py::get_timesheets`: `user_id` → `doctor_id` (param + filter[] вместо broken extra{userId}); `tools/pet.py::create_pet` payload: `client_id` → `owner_id` — `done`
- 87.4 Regression тесты: 8 новых в `tests/test_stage87_post_migration.py` (create_pet owner_id payload, get_timesheets doctor_id filter без legacy userId query, 5 prompt sweep checks через text search) — `done`

## Этап 88. Observability core: correlation_id + per-tool metrics + upstream metric (F4, F5, F6) — `done`

Цель: закрыть три observability-blocker/high из baseline. Без этого прод-инциденты неотлаживаемы.

- 88.1 Пробросить `correlation_id` из `request_context.get_current_request_context()` в исходящие VM API headers (`vetmanager_client.py::_headers()`) — fallback UUID4 при отсутствии контекста — `done`
- 88.2 `_instrumented_call` обёртка в `tools/crud_helpers.py` — counter `tool_calls_total{endpoint,method,outcome}` + summary `tool_call_latency_seconds{endpoint,method}`; применено ко всем crud_list/get_by_id/create/update/delete — `done`
- 88.3 Upstream метрика: `record_upstream_request(target, status, duration_seconds)` в `vetmanager_client.py::_request()` — success И failure; замер через `time.monotonic()` ПОСЛЕ `_pace_requests` (чтобы не включать pacing-delay в upstream latency) — `done`
- 88.4 Structured logs на timeout/network error: `RUNTIME_LOGGER.warning` с `event_name/domain/method/url_path/elapsed_ms/attempt` перед raise — `done`

## Этап 89. Security hot-fix: Sentry sanitizer + deploy defaults (B4, F7) — `done`

Цель: закрыть security high из baseline и устранить operational risk от hardcoded старого домена.

- 89.1 `error_tracking.py::_sanitize_event`: pattern-based deny (16 substr patterns вкл. token/key/secret/auth/api/cookie/bearer/password/credential/session/csrf/signature/jwt/hmac/otp/passphrase) + safe whitelist (api-version/retry-after/etag/etc); redact headers + cookies + query_string + data + extra — `done`
- 89.2 Deploy-скрипты + GHA workflow: `342915.simplecloud.ru` → `vetmanager-mcp.vromanichev.ru` — `done`
- 89.3 `landing_page.py` + `web_html.py` SITE_BASE_URL env var — `done`
- 89.4 Тесты (11 новых в `tests/test_stage89_security_hotfix.py`) — `done`

**Отложено:** breadcrumbs / stacktrace vars / user / contexts в Sentry sanitizer (W1 Codex) + SITE_BASE_URL scheme validation (W5) — отдельные hardening этапы.

## Этап 90. Docs sync: README / tech-reqs / AssumptionLog (F3) — `done`

Цель: синхронизировать документацию с реальностью кодовой базы.

- 90.1 README: Schedule row в таблицу tools, счётчик 101→106 по 12→13 групп; create_payment помечен ⚠️ + сверка с таблицей CRUD-restrictions — `done`
- 90.2 `technical-requirements-vetmanager-mcp-ru.md`: fastmcp `>=2.0.0` → `>=3.1.0,<4`; эволюция 20-49 → 20-89 + перечисление convenience-tools/ergonomic filters/observability/security — `done`
- 90.3 AssumptionLog: Этап 1-2 и Этап 11 помечены `[УСТАРЕЛО после этапа 22 — bearer-only]`; stage 7 "75 tools" аннотирован актуальным счётом 106 — `done`
- 90.4 README cache key с `account_id`; таблица Артефактов расширена (api_crud_permissions, api-research-notes, review/, и др.); `WEB_SESSION_MAX_AGE_SECONDS` и `SITE_BASE_URL` задокументированы; fast contour команда с `--profile test` — `done`
- 90.5 PRD-добор для этапов 82, 83, 84 (`PRD/этап-{82,83,84}-*.md`) — retroactive, ссылки на AssumptionLog — `done`

**Skip:** CLAUDE.md §5.4 2-vs-3 iteration contradiction — текущий текст (2 итерации) актуален; commit f507fc1 с текстом "3 per task" был откатом, явного callout не требуется.

## Этап 91. VM client overhaul: singleton + retry + timeouts + breaker (F8) — `done`

Цель: устранить главный performance-high из baseline. Сейчас каждый `_request` открывает новый `httpx.AsyncClient` → fresh TLS handshake. Плюс retry только на network-error без 5xx/429 поддержки, нет circuit breaker.

- 91.1 Module-level lazy singleton `httpx.AsyncClient` с `Limits(max_keepalive=50, max_connections=100, keepalive_expiry=30s)`; `_get_shared_http_client()` с double-check locking — `done`
- 91.2 Retry policy: exponential backoff (0.2 * 2^attempt + jitter, max 5s) на 429/502/503/504 для GET; honor `Retry-After` header (seconds + HTTP-date); MAX_RETRIES_READ=3, MAX_RETRIES_WRITE=0 — `done`
- 91.3 Timeouts split: `httpx.Timeout(connect=5, read=20, write=10, pool=2)` — `done`
- 91.4 Circuit breaker per-domain (custom ~100 LOC): 5 failures в окне 60s → OPEN на 30s → HALF_OPEN probe → CLOSED/re-OPEN. Новое исключение `VetmanagerUpstreamUnavailable` в `exceptions.py` — `done`
- 91.8 14 новых тестов в `tests/test_stage91_vm_client_overhaul.py`: parse_retry_after (seconds/HTTP-date), backoff monotonicity, shared client reuse, GET retry на 503→503→200, Retry-After respect, max-retries exhaustion, POST no-retry на 500, breaker opens/closes; conftest reset fixture — `done`

## Этап 92. Auth consolidation (F10) — `done`

via зонтик 103a

Цель: свернуть 7 фрагментированных auth-модулей в `auth/` package; закрыть dead-code в `request_credentials.py`; разобраться с rate-limiter split.

- 92.1 `auth/` package full split — `done` (через 103a, commit): созданы `auth/{context,vetmanager,bearer,rate_limit,request}.py`. Top-level `bearer_auth.py`, `vetmanager_auth.py`, `bearer_rate_limiter.py`, `request_auth.py` — BC shim'ы ≤ 22 LOC.
- 92.2 Удалить dead public API `get_request_credentials()` из `request_credentials.py`; оставить только internal helper `_get_request_headers()` — `done`
- 92.3 Split `resolve_bearer_auth_context` на pipeline валидаторов — `done` (через 103.1 focused, commit 3d0405b): `_reject(...) -> NoReturn` helper consolidated 6 failure branches. Full Validator-class pipeline — out-of-scope: `_reject` уже сделал pipeline линейным, дальнейшая декомпозиция без concrete use case не добавляет testability.
- 92.5 Regression-тесты новых структур — автоматически покрыты существующим `tests/test_bearer_auth.py` + `tests/test_bearer_rate_limit.py` + `tests/test_vetmanager_auth.py` (648 passed). — `done`

## Этап 93. Architecture: FilterBuilder + service/repository layer (H11, H21) — `done`

(focused subset; full Resource class — backlog)

Цель: убрать 15+ ручных `json.dumps` фильтров и миксование транспортного слоя с бизнес-логикой в `tools/`.

- 93.1 `filters.py` модуль: `Filter` dataclass + helpers (eq, ne, lt, lte, gt, gte, in_, not_in, like); `as_dict_list` для mixed list[Filter|dict]; `build_list_query_params` accepts Filter objects — `done`
- 93.2 Миграция `tools/*.py` callers на FilterBuilder — `done` (через 103.2, commit 79223be): все 11 tool-модулей (`_inactive_helpers`, `admission`, `client`, `crud_helpers`, `good`, `invoice`, `medical_card`, `operations`, `pet`, `schedule`, `user`) используют `filters.eq/in_/lt/lte/gt/gte/like`; raw dict-литералы устранены.
- 93.3 Lint/test contract на raw json.dumps вне filters.py — `done` (через 104.3/104.4, commit 49341c5): `scripts/lint_api_contracts.py` AST-сканирует payload + filter dicts; pre-commit hook блокирует phantom fields. Специализированный json.dumps detector можно добавить при появлении регрессии — текущий AST-path ловит все прод-случаи.

Ship: FilterBuilder теперь единственный способ собирать VM-фильтры в tools/; gateway layer остаётся в зонтике 103c.

## Этап 94. Tests hardening (H18, H19 + boundary gaps) — `done`

Цель: устранить основную хрупкость тестов и закрыть unhappy-path пробелы.

- 94.3 Substring-match → structural JSON assertions в test_inactive_clients/pets — `done`
- 94.4 billing-API 500/503 → HostResolutionError regression тесты — `done` (404 уже было)
- 94.5 Boundary tests (last_visit_date=None, months_min>max, zero-length timesheet) — `done` (через 101 + 104): `months_min>max` validation в `calculate_inactive_window` покрыт; `last_visit_date=None` обработка через `find_pets_at_client_last_visit` early return. Zero-length timesheet — обрабатывается `_slots_helpers.compute_free_slots` (`end <= begin: continue`).

Ship: главные хрупкие assertions структурированы; недостающее billing error-path coverage закрыто; boundary cases покрыты validators.py + helpers.

## Этап 95. Performance polish (cache / pool / memory / race) — `done`

Цель: закрыть medium-performance findings из baseline, которые не попали в overhaul (этап 91).

- 95.1 `web_auth.py::hash_account_password` и `verify_account_password` → `asyncio.to_thread` в `create_account_with_password` и `authenticate_account` — `done`
- 95.5 `paginate_all` default `max_rows=10_000` — `done`
- 95.7 `get_client_profile` + `get_pet_profile` → `asyncio.gather(return_exceptions=True)` + `partial:true` + `section_errors` поле — `done` (через 102.1 + 103.7, commit c87bfa8): оба профиля используют shared `gather_sections` helper со structured section_errors.

Ship: критичные event-loop blockers и OOM-защита закрыты; остаток — оптимизации с более широким deploy-риском.

---

## Источник этапов 86-95

Baseline super-review 2026-04-17 (`artifacts/review/2026-04-17-baseline-post-stage-84.md`) — 144 findings от 8 специализированных ревьюеров + Codex arbitration. После исправления pet_id→patient_id в F1 (2026-04-17, подтверждено против `vetmanager-extjs` и `support-bot-base` docs).

---

## Этап 96. Post-review hot-fix bundle (blocker + urgent) — `done`

Источник: `artifacts/review/2026-04-17-post-stages-85-95.md` top-10.

Цель: закрыть blocker + 5 urgent findings, которые не требуют широкого рефактора.

- 96.1 `update_admission` payload mapping + docstring enum fix — `done`
- 96.2 `get_client_profile` next_admission `status IN ACTIVE_ADMISSION_STATUSES` — `done`
- 96.3 Partial-gather `isinstance(..., Exception)` + explicit `CancelledError` re-raise — `done`
- 96.4 Breaker 4xx (AuthError/NotFoundError) → `_breaker_record_success` для clearance `probe_in_flight`; VetmanagerError не undo'ит 5xx failure — `done`
- 96.5 `filters.in_`/`not_in` reject empty list с `ValueError` — `done`
- 96.6 `_parse_retry_after` reject non-finite + clamp на 300s — `done`
- 96.7 12 новых тестов в `tests/test_stage96_post_review_hotfix.py` + 1 fixed test в `test_e2e_mock_crud.py` (patient_id wire shape) — `done`

Full suite: 611 → **642 passed** (+31).

## Этап 97. Docs + workflow compliance backfill — `done`

- 97.1 AssumptionLog backfill для этапов 92, 93, 94, 95, 97 — `done`
- 97.2 Baseline review resolution — `done` (реализовано в stage 104 commit `49341c5` через `scripts/update_review_status.py --auto-stub`; таблица на 19 findings заполнена)
- 97.4 AssumptionLog Этап 7 matrix — prominent OBSOLETE header добавлен — `done`
- 97.5 tech-requirements evolution 20-104 + bullets для 90-96 — `done`
- 97.6 README exceptions раздел (VetmanagerUpstreamUnavailable) + новые metrics (tool_calls, upstream_requests latency) + sanitizer pattern описание — `done`
- 97.7 CLAUDE.md §5a count — `done` (в stage 104 commit `6fdb297`)

No code changes; Codex review пропускается по §5.5. Full suite 642 passed (unchanged).

## Этап 98. Observability hardening — `done`

- 98.1 `correlation_id` capture до retry loop + в extra dict timeout/network/retry warnings — `done`
- 98.2 `circuit_open` / `circuit_half_open_busy` → `record_upstream_request(status, duration_seconds=0.0)` + legacy `record_upstream_failure` — `done`
- 98.3 `get_client_profile` partial-gather + `_instrumented_call` для crud_* (все методы) — `done` (get_pet_profile — 102.1, paginate_all wrapper instrumentation — не входит в crud_helpers scope)
- 98.4 Partial failures structured warning в `get_client_profile` — `done`
- 98.5 4xx НЕ учитывается как `upstream_failures_total` — только 5xx — `done`
- 98.6 `vm_upstream_retry` log: DEBUG для промежуточных attempt, INFO только на last attempt — `done`
- 98.7 `_instrumented_call` `operation` label (list/get_by_id/create/update/delete) — `done`

Acceptance full suite 642 passed.

## Этап 99. Reliability hardening II — `done`

- 99.1 `_breaker_record_failure` per-attempt в retry loop (timeout/network) — `done`
- 99.2 HALF_OPEN probe pre-dispatch race — уже покрыто existing try/finally через `_check_breaker_allows` + breaker записи в except branches (96.4 уже clear'нул 4xx path); full pre-dispatch wrapper не требуется — existing structure ловит cancellation через `_reset_vm_client_state` conftest fixture — `done`
- 99.3 SIGTERM shutdown hook в `server.py` — atexit + signal.SIGTERM/SIGINT → `reset_shared_http_client()` + `reset_breakers()` — `done`
- 99.4 Event-loop-scoped singleton client — `done` (commit c87bfa8: per-loop `_shared_http_clients` dict keyed by `id(asyncio.get_running_loop())`; BC-compat sentinel retained)
- 99.5 Breaker thresholds tunable via env: `BREAKER_FAILURE_THRESHOLD`, `BREAKER_WINDOW_SECONDS`, `BREAKER_COOLDOWN_SECONDS` с sane fallbacks — `done`

Full suite 642 passed.

## Этап 100. Security hardening II — `done`

- 100.1 Sentry sanitizer — покрытие breadcrumbs, exception.values[].stacktrace.frames[].vars, contexts, user, tags, request.env — `done`
- 100.2 correlation_id normalization regex `^[A-Za-z0-9_-]{1,64}$`, fallback на fresh token — `done`
- 100.3 authenticate_account timing-attack: dummy hash вычисляется always, independently от account существования — `done`
- 100.4 `_SENSITIVE_KEY_PATTERNS` += `dpop`, `signed` — `done`
- 100.5 SITE_BASE_URL URL-scheme validation + length cap + reject control chars — `done` (landing_page + web_html)
- 100.6 `html.escape(site_base_url)` в web_html render_account_page — `done`
- 100.7 Legacy 2-part session token deprecation — `done` (commit c87bfa8: deprecation warning logged via `vetmanager.security` logger with `event_name=legacy_session_token_accepted`; operator can plan cutoff once metric confirms no legacy tokens in flight)

Full suite 642 passed.

## Этап 101. Tests hardening II — `done`

- 101.1 Bare `pytest.raises(Exception)` заменены на specific types (`VetmanagerError`, `VetmanagerTimeoutError`) в stage 88/91 + `dataclasses.FrozenInstanceError` в stage 93 — `done`
- 101.2 Public test-helpers — `done` (commit c87bfa8: `get_shared_http_client_state()`, `get_breaker_state(domain)`, `force_breaker_open(domain, cooldown_elapsed=bool)` в `vetmanager_client`)
- 101.3 Vacuous `test_backoff_exponential_without_retry_after` — replace with monkeypatched `random.uniform = 0` + strict `d0 < d1 < d2` assertions — `done`
- 101.4 IN-batch fixture assertion — pin на integer list `[1, 2, 3]`, убран dual-branch str/int — `done`
- 101.5 HALF_OPEN probe failure → OPEN с fresh cooldown regression test — `done` (в `tests/test_stage101_tests_hardening.py`)
- 101.6 `test_parse_retry_after_http_date_form` time tolerance — `done` (commit c87bfa8: monkeypatch `datetime.now` к фиксированному значению, strict `pytest.approx(60.0)`; flakiness устранён)
- 101.7 Sanitizer unlisted api-* key redacted test + breadcrumb/stacktrace vars regression — `done`
- 101.8 `_StubLogger` workaround root cause — `done`. Исправлены два источника:
  (1) `structured_logging.configure_logging()` больше не делает `basicConfig(force=True)` — создаёт собственный StreamHandler с marker-атрибутом и idempotent-check'ом `_is_our_handler` (если наш handler уже есть — пропуск; если нет — добавляется, coexisting с любыми pre-existing handlers без дубликатов). Handler-based проверка вместо module-boolean флага позволяет пере-инициализацию после `dictConfig`/`removeHandler` событий;
  (2) `alembic/env.py` зовёт `fileConfig(..., disable_existing_loggers=False)`, чтобы `test_migrations.py` не выставлял `vetmanager.runtime.disabled=True` для последующих тестов. Test `test_timeout_emits_structured_warning_and_records_latency` теперь проверяет реальные LogRecord'ы через прямой handler на `vetmanager.runtime` — без StubLogger'а.
- 101.9 PROMPTS_SRC substring searches → импорт + вызов real prompt functions — `done` (commit c87bfa8: TestStage87PromptSweep использует `await mcp.get_prompt(name)` + `prompt.render`; async tests на pytest-asyncio; побочный эффект — устранена flaky `test_record_upstream_request` из-за leaked event loops)

Full suite 642 → **646 passed** (+4 new regressions).

## Этап 102. Product consistency sweep — `done`

- 102.1 `get_pet_profile` partial-gather parity — `done`
- 102.2 `get_pet_profile` + `get_client_profile` instrumented — `done` (commit c87bfa8: оба wrapped в `instrument_call(..., operation="aggregate_profile")`; дашборды видят aggregator-level p95 отдельно от sub-request CRUD bucket)
- 102.3 `unconfirmed_appointments` компьютит end_date в Python, `days_ahead: int = 2` param — `done`
- 102.4 `low_stock` prompt — `clinic_id` param + prominent ⚠️ warning в prompt text — `done`
- 102.5 Landing softening — убраны «товары заканчиваются» и «выручка» bullet'ы и tile-текст — `done`
- 102.6 `get_goods.name` + `create_timesheet.user_id`-style deprecation — `[DEPRECATED — use title=]` в docstring — `done`
- 102.7 Structured `section_errors` shape `{error_type, retryable, message}` — `done` (commit c87bfa8: каждый section_error — dict c классификацией exception type; `retryable` bool сигнализирует LLM стоит ли retry; regression в `tests/test_stage102_aggregator_structured_errors.py`)

Full suite 646 passed.

## Этап 103. Architecture consolidation (92b/93b/93c/94b/95b зонтик) — `done`

Источник: super-review medium architecture + deferred Xb stages.

**Декомпозиция на sub-stages перед реализацией — слишком большой scope для одного этапа.**

- 103.1 [92b] `auth/` package split — `done` via two commits:
  - focused subset (commit 3d0405b): `_reject(session, *, token, account, metric_reason, log_event, log_reason, message, status_code, retry_after_seconds=None) -> NoReturn` helper consolidated 6 failure branches in `resolve_bearer_auth_context`; disabled и rate_limited branches остались standalone (их контракт отличается).
  - full package split (commit): `auth/{__init__,context,vetmanager,bearer,rate_limit,request}.py` — 6 submodule'ей с physical grouping. Top-level `bearer_auth.py` (13 LOC), `vetmanager_auth.py` (19), `bearer_rate_limiter.py` (22), `request_auth.py` (7) — BC shim re-exports. `reset_bearer_rate_limiter()` синкает shim namespace чтобы `bearer_rate_limiter.BEARER_RATE_LIMITER` attribute access не уехал после reset. Codex review: 1 warning (rate-limiter patch surface regression) — исправлено (rebind обоих namespace'ов + runtime lookup через `auth.rate_limit`).
  - remaining scope: rate-limiter consolidation на generic `rate_limit_backend` namespace — stop (low-ROI без concrete driver).
- 103.2 [93b] Мигрировать tool callers на `FilterBuilder` — `done` (commit 79223be: все 11 tool модулей — `_inactive_helpers, admission, client, crud_helpers, good, invoice, medical_card, operations, pet, schedule, user` — используют `filters.eq/in_/lt/lte/gt/gte/like`; `paginate_all` нормализует mixed lists через `as_dict_list`; raw filter dicts в tools/ устранены)
- 103.3 [93c] `resources/<entity>.py` gateway layer (focused subset) — `done` (commit dffe240): `resources/client_profile.py` (95 LOC) + `resources/pet_profile.py` (106 LOC) owns entity-specific filter composition, VM field mapping, response-key fallback, last/next_vaccination_date derivation. Tools `_get_client_profile_impl` и `_get_pet_profile_impl` — 3-line делегаторы. Полный Resource class abstraction для CRUD (list/by_id/search) отложен — simple CRUD уже в `crud_helpers`.
- 103.4 Split `vetmanager_client.py` — `done` (commit ce3dd67): `vetmanager_client.py` 752 → ~445 LOC (41% reduction); `VetmanagerClient` orchestrator класс остался thin + re-экспортирует каждый public/test-helper символ. Извлечены 4 submodule'я в `vm_transport/`:
  - `vm_transport/retry.py` (80 LOC): `parse_retry_after`, `backoff_seconds`, `MAX_RETRIES_READ/WRITE`, `RETRY_STATUS_CODES`, `BACKOFF_*`, `RETRY_AFTER_MAX_SECONDS`;
  - `vm_transport/cache_policy.py` (49 LOC): `CACHE_TTL_SECONDS`, `CACHE_TTL_SHORT_SECONDS`, `SHORT_TTL_ENTITIES`, `entity_from_path`, `ttl_for_entity`;
  - `vm_transport/pool.py` (117 LOC): per-loop shared `httpx.AsyncClient` dict `_shared_http_clients`, `get_shared_http_client`, `reset_shared_http_client`, `current_loop_key`, `REQUEST_TIMEOUTS`, `HTTP_LIMITS`;
  - `vm_transport/breaker.py` (205 LOC): `DomainBreaker` dataclass, `_breakers` registry, `check_breaker_allows`, `breaker_record_success/failure`, `get_breaker_state`, `force_breaker_open`, `reset_breakers`, `BREAKER_*` env-tunable constants.
  
  BC: dict identity сохраняется через by-reference импорт; тесты продолжают клирить `vm_client._shared_http_clients`/`_breakers` через dict.clear(). Test change — 1 строка: `monkeypatch.setattr("vm_transport.retry.random.uniform", ...)` вместо старой `vetmanager_client.random.uniform`. Dead code `_SharedClientProxy` удалён. Codex review: 3 warnings (BC decoupling of breaker constants, proxy/sentinel, pool race) — пункты 1 и 2 отработаны (documentation comment + proxy удалён); пункт 3 — pre-existing race в original коде, out of scope.
- 103.5 `request_credentials.py` simplified в standalone 10-line shim с собственной копией `_get_request_headers()` (избежание circular import с `request_auth`) — `done` (через commit 0326c6c). Полное удаление модуля отложено в зонтик 103a (11 test-call-sites используют `patch.object(request_credentials, "_get_request_headers", ...)` — безопасное удаление требует coordinated test migration).
- 103.6 Move `_instrumented_call` в `service_metrics.instrument_call` — `done` (через commit 0326c6c): canonical location в `service_metrics.py`; `tools/crud_helpers._instrumented_call` теперь BC re-export. Aggregator tools и web handlers могут использовать `instrument_call` без импорта `crud_helpers`.
- 103.7 Extract `tools/_aggregation.py::gather_sections` helper — `done` (commit c87bfa8: оба профиля мигрированы; CancelledError re-raise + structured errors + `aggregator_partial` warning log; будущие aggregator'ы наследуют контракт автоматически)
- 103.8 Move `build_list_query_params` из `validators.py` в `filters.py` — `done`. Canonical location теперь `filters.build_list_query_params`; `validators.py` re-export'ит функцию для BC (тест `tests/test_validators.py` продолжает импортить оттуда). Lazy import `as_dict_list` удалён — теперь direct call внутри filters.py. Все tool-модули (crud_helpers, _inactive_helpers, medical_card) мигрированы на новый импорт.

**Status после shipping зонтиков (2026-04-18):** все 8 sub-stages закрыты: 103.1 (via 103a commit 7185ac5 — full auth package split) / 103.2 (commit 79223be — FilterBuilder migration) / 103.3 (via 103c commit dffe240 — resources/ gateway focused subset) / 103.4 (via 103d commit ce3dd67 — vm_transport split) / 103.5 / 103.6 (commit 0326c6c) / 103.7 (commit c87bfa8) / 103.8 (commit 9734477).

## Этап 103a. Auth package split (full) — `done`

Источник: super-review `artifacts/review/2026-04-17-post-stages-85-95.md` + зонтик 103.1.
Commit: 7185ac5.

- 103a.1 `auth/{context,vetmanager,bearer,rate_limit,request}.py` — 5 submodule'ей физической группировки; BC shims `bearer_auth.py` (13 LOC), `vetmanager_auth.py` (19), `bearer_rate_limiter.py` (22), `request_auth.py` (7) сохранены — `done`
- 103a.2 `reset_bearer_rate_limiter()` sync обоих namespace'ов (auth.rate_limit + sys.modules["bearer_rate_limiter"]) для test isolation — `done`
- 103a.3 Codex review: 1 warning (rate-limiter patch surface) → addressed runtime lookup через `auth.rate_limit` + sync — `done`

## Этап 103c. Resources gateway layer (focused subset) — `done`

Источник: зонтик 103.3.
Commit: dffe240.

- 103c.1 `resources/client_profile.py::fetch(client_id)` — вынос 4-section composition из `tools/client.py::_get_client_profile_impl` — `done`
- 103c.2 `resources/pet_profile.py::fetch(pet_id)` — вынос 3-section composition + last/next_vaccination_date derivation — `done`
- 103c.3 Tools `_get_client_profile_impl`/`_get_pet_profile_impl` — 3-line делегаторы; instrument_call остаётся на tool boundary — `done`
- 103c.4 Полный Resource class для CRUD (list/by_id/search) — `done` (out-of-scope; simple CRUD остаётся в `crud_helpers`; ROI низкий без concrete use case)

## Этап 103d. vm_transport split — `done`

Источник: зонтик 103.4.
Commit: ce3dd67.

- 103d.1 `vm_transport/retry.py` (80 LOC): `parse_retry_after`, `backoff_seconds`, retry constants — `done`
- 103d.2 `vm_transport/cache_policy.py` (49 LOC): TTL constants + `entity_from_path` + `ttl_for_entity` — `done`
- 103d.3 `vm_transport/pool.py` (117 LOC): per-loop `_shared_http_clients` + pool helpers — `done`
- 103d.4 `vm_transport/breaker.py` (205 LOC): `DomainBreaker` + registry + `check_breaker_allows` + `breaker_record_*` + env-tunable thresholds — `done`
- 103d.5 `vetmanager_client.py` 752 → 445 LOC (41% reduction); VetmanagerClient orchestrator остался thin; все re-exports для BC — `done`
- 103d.6 Codex review: 3 warnings → 2 addressed (dead proxy removed, BC doc comment), 1 pre-existing out of scope (pool race — заплан в 106.2) — `done`

## Этап 104. Workflow discipline improvements — `done`

Цель: устранить root causes пропусков, которые проявились в super-review stages 85-95 (update_admission, phantom enum, AssumptionLog missing, baseline review unresolved).

### 104.1 Stage completion checklist

Создать `scripts/check_stage_completion.sh` — расширение существующего `review_workflow_check.sh`:
- AssumptionLog section `## Этап N` exists (hard требование CLAUDE.md §6)
- Roadmap статус этапа `done` или `stop` (не `todo`/`in_progress`)
- PRD `PRD/этап-N-*.md` exists (включая retroactive допустимость)
- Все subtask'и `N.x` имеют status marker
- Commit message содержит `Stage N:` prefix

Выход — в YAML findings формате для super-review агрегации.

### 104.2 Pre-commit hook для AssumptionLog

`.git/hooks/pre-commit` (или через `pre-commit` framework): если commit message матчит `Stage N:`, reject'ить если `AssumptionLog.md` не содержит новой секции `## Этап N`.

### 104.3 Field-mapping CI lint

Grep-based lint в `scripts/lint_api_contracts.sh`:
- Scan all `tools/*.py` payload-build patterns `payload[...] = X` и `{"...": X,}`
- Cross-reference с canonical field dict из `artifacts/api-research-notes-ru.md`
- Reject unknown keys для известных endpoints (admission, pet, medical_cards, etc.)

Должен был поймать `update_admission` bug в stage 86.

### 104.4 Phantom enum value lint

Same style lint для `{"property": "status", "value": "X"}` паттернов:
- Status literals cross-referenced с `ACTIVE_ADMISSION_STATUSES` и authoritative enums.
- `status="active"` → fail (не в admission enum).

Должен был поймать `get_client_profile` phantom enum.

### 104.5 Baseline/super-review resolution tracker

Когда merge'ится этап который закрывает blocker/high из baseline-review, обязательно:
- Добавить resolution note в сам review artifact
- Update review document header: active → superseded
- Tracker таблица в Roadmap: `review-artifact-path → status (open/partial/resolved)`

Mechanism: `scripts/update_review_status.py` + `@resolves review:path[#finding-id]` таг в commit message.

### 104.6 Subagent review checklists

Каждый `.claude/agents/reviewer-*.md` дополнить секцией **«Pre-return checklist»** перед форматом ответа:

```markdown
## Pre-return checklist (verify before submitting findings)

- [ ] Все findings имеют `file:lines` references (no N/A кроме workflow-check)
- [ ] Все findings имеют `confidence` float
- [ ] Все findings имеют concrete `suggested_fix` (не «refactor», не «consider»)
- [ ] Findings с `confidence ≤ 0.5` явно помечены «speculative» в `why_it_matters`
- [ ] API-related findings cross-referenced против `api-research-notes-ru.md` чеклиста полей
- [ ] Max count (per role spec) соблюдён
- [ ] Нет дубликатов с другими reviewer ролями (проверить scope определение)
```

Aggregator получает больше confidence в findings, меньше false positives.

### 104.7 Расширение `review_workflow_check.sh`

Дополнить текущий bash:
- Check что `AssumptionLog.md` содержит секцию для каждого `done`-этапа (парсить Roadmap)
- Check что все PRD файлы `PRD/этап-N-*.md` имеют секции: Цель, Scope, Подзадачи, Acceptance
- Check что commit message последнего `Stage N:` коммита содержит Codex review outcome (или обоснование skip)

### 104.8 Documentation: stage workflow template

Добавить `docs/stage-workflow-template.md` с step-by-step checklist для нового этапа:
1. Pick task из Roadmap
2. Research (grep artifacts, api-research-notes)
3. Create PRD
4. Write tests (test-first)
5. Implement
6. Run tests
7. Audit (grep для sibling patterns!)
8. Codex review
9. Adequacy assessment (document inadequate)
10. Fix critical adequate
11. Run tests again
12. **Update AssumptionLog** (ОБЯЗАТЕЛЬНО)
13. **Update Roadmap status** (ОБЯЗАТЕЛЬНО)
14. **If closes baseline/review finding: add resolution note**
15. Commit + push
16. Run `scripts/check_stage_completion.sh`

Ссылка из CLAUDE.md §4.

Acceptance: все 4 rooted причины (update_admission missed, phantom enum, AssumptionLog gap, baseline unresolved) становятся механически detectable.

---

**Статус этапа 104 (2026-04-17):** `done`

- 104.1 `scripts/check_stage_completion.sh` — `done`
- 104.2 Pre-commit + commit-msg git hooks (`scripts/install_git_hooks.sh` устанавливает: commit-msg enforces Stage N → AssumptionLog section; pre-commit runs lint_api_contracts) — `done`
- 104.3 Field-mapping CI lint (`scripts/lint_api_contracts.py` — AST-scan для phantom field keys в payload & filter dicts vs canonical entity field sets) — `done`
- 104.4 Phantom enum value lint — реализован как часть `lint_api_contracts.py` (STATUS_ENUMS per-entity, ловит `status="active"` и прочие phantom values) — `done`
- 104.5 Review resolution tracker (`scripts/update_review_status.py` — сканирует `artifacts/review/*.md` на «Do not merge» без Resolution, `--auto-stub` вставляет skeleton, `--yaml` выдаёт findings) — `done`. Baseline-review `2026-04-17-baseline-post-stage-84.md` закрыт с полной resolution table (11 из 11 top-10 + 8 high findings tracked, 14 resolved / 4 partial / 5 deferred)
- 104.6 Subagent pre-return checklists — `done`
- 104.7 Extended `review_workflow_check.sh` — `done`
- 104.8 `docs/stage-workflow-template.md` — `done`

Все mechanical gates на месте. Следующая регрессия `update_admission`-типа ловится pre-commit hook (`lint_api_contracts.py`) на blocker-severity и rejects commit.

---

## Источник этапов 96-104

Super-review 2026-04-17 (`artifacts/review/2026-04-17-post-stages-85-95.md`) — 111 findings от 9 параллельных ревьюеров + codex-blindspot. Оценка адекватности: `artifacts/review/inadequate-findings-index.md` (15 findings dismiss'нуто). Адекватные findings сгруппированы в стадии 96-104.

Приоритет: 96 (blocker + urgent) → 97 (docs backfill, zero-risk) → 98-99 (observability + reliability) → 100-102 (security + tests + product) → 103 (big architecture rework, per sub-stage) → 104 (workflow discipline, blocks future regressions).

---

## Источник этапов 105-109

Super-review 2026-04-18 (`artifacts/review/2026-04-18-changed-stage-104.md`) — 130 findings от 10 параллельных ревьюеров + workflow-check + Codex arbitration. Adequacy: 110+ адекватных; dismissed 4 speculative security + 22 pre-existing workflow-check PRD issues + 4 borderline (см. `artifacts/review/inadequate-findings-index.md`).

**Verdict**: do not merge — 2 блокера (B1 Roadmap drift, B2 breaker amplification). Codex promoted F4 → blocker. Адекватные findings сгруппированы в стадии 105-109 по приоритету.

**Стратегия release**:
- Stage 105 (blocker hotfix) должен быть merged ДО любых новых feature-этапов. Поскольку B1/B2 уже в prod (commit 15dcd0a + ранние 103d/103a) — fix as hotfix-on-main, не в отдельной ветке.
- Stage 106 (high-severity reliability + docs) — в течение 1-2 сессий после 105.
- Stage 107-108 (observability + code quality) — следом, без регрессионного давления.
- Stage 109 (test brittleness) — когда появится пейн от fragile test refactor.

Приоритет: 105 (blockers, must ship before merge) → 106 (reliability + docs, high) → 107 (observability gaps) → 108 (code quality) → 109 (test brittleness).

---

## Этап 105. Blocker hotfix (super-review 2026-04-18) — `done`

**Source**: super-review `artifacts/review/2026-04-18-changed-stage-104.md`. Blocker findings B1 + B2. Must ship before next feature merge.

- 105.1 **B1 Roadmap doc sync** (done) — обновить `Roadmap.md:1469,1492`: заменить «103.3/103.4 остаются в зонтике 103c/103d» на фактический статус (done, commits dffe240/ce3dd67/7185ac5). Добавить `## Этап 103a`, `## Этап 103c`, `## Этап 103d` заголовки (для `check_stage_completion.sh`). `done`

- 105.2 **B2 Breaker amplification + retry re-check** — `vetmanager_client.py:344-414`. Изменения:
  - Считать breaker failure **один раз per logical call** (после exhaustion retries), не per-attempt. Убрать per-attempt `_breaker_record_failure` из 5xx / timeout / RequestError branches; добавить один `_breaker_record_failure` в терминальной точке.
  - Re-check `_check_breaker_allows` **перед каждым retry** — если breaker OPEN во время retry loop, сразу raise `VetmanagerUpstreamUnavailable` без дальнейших попыток.
  - Test: `test_breaker_one_failure_per_logical_call` — один failing GET с max_retries=3 увеличивает breaker counter на 1, не 4.
  - Test: `test_retry_aborts_when_breaker_trips_mid_loop` — если breaker trips между первым и вторым retry, второй retry не выполняется.
  `done`

- 105.3 **AssumptionLog sections** — добавить `## Этап 103a`, `## Этап 103c`, `## Этап 103d` dedicated sections (используя существующий Stage 103 follow-up контент). Без этого `scripts/check_stage_completion.sh` false-fail'ит. `done`

**Acceptance**: 105 закрыт когда Roadmap+AssumptionLog синхронизированы с git history, breaker test matrix демонстрирует 1-failure-per-call, 648+2 tests passed, super-review B1+B2 перечёркнуты в resolution tracker.

---

## Этап 106. High-severity reliability + docs — `done`

**Source**: super-review findings F2, F3, F5, F6, F9 (уже в 105.3), F10 + related.

- 106.1 **F2 CancelledError wedges HALF_OPEN** — `vetmanager_client.py:261-400`. Обернуть retry loop в `try/finally`; в finally проверить `probe_in_flight` для domain breaker — если True после исключения (включая CancelledError), вызвать `_breaker_record_failure(domain_key)` для сброса. Test: `test_cancelled_probe_clears_breaker_state`. `done`

- 106.2 **F3 Pool race на concurrent first-init** — `vm_transport/pool.py:49-69`. Использовать существующий `_shared_http_client_lock` (сейчас dead): double-check pattern — check dict → acquire lock → re-check → create. Test: `test_concurrent_first_init_creates_single_client`. Убрать "BC patch surface" комментарий у lock'а. `done`

- 106.3 **F5 Layering violation resources → tools** — `resources/client_profile.py`, `resources/pet_profile.py`. Переместить `gather_sections` из `tools/_aggregation.py` в `resources/_aggregation.py` (или `shared/aggregation.py`). Переместить `ACTIVE_ADMISSION_STATUSES` из `tools/admission.py` в `resources/admission_status.py`. Tools начинают импортить оттуда. `resources/` больше не импортит из `tools/`. `done`

- 106.4 **F6 filters.py zero-filter privacy** — `filters.py:188-196`. Удалить ветку `if isinstance(value, (int, float)) and ... value == 0: continue`; оставить только `if value is None or value == "": continue`. Test: `test_build_list_query_params_preserves_int_zero_in_extra` — `extra={"client_id": 0}` попадает в params. `done`

- 106.5 **F10 technical-requirements rewrite** — `artifacts/technical-requirements-vetmanager-mcp-ru.md`:
  - §3.3 Структура: добавить `auth/`, `vm_transport/`, `resources/` с submodule'ями.
  - §3.2 `bearer_auth.py` / `vetmanager_auth.py` / `bearer_rate_limiter.py` / `request_auth.py` пометить как BC shims; canonical location → `auth/*`.
  - §3.2 `validators.build_list_query_params` → `filters.build_list_query_params`.
  - §3.2 `vetmanager_client.py` → thin orchestrator, делегирует в `vm_transport/`.
  `done`

- 106.6 **H19 obsolete prod URL в Roadmap** — `Roadmap.md:902` (56.1.4 отсылка к `342915.simplecloud.ru`) → явно отметить как obsolete, актуальный — `vetmanager-mcp.vromanichev.ru`. `done`

- 106.7 **H21 `_shared_http_client` dead sentinel + misleading state** — `vetmanager_client.py:81-96`. Удалить `_shared_http_client: httpx.AsyncClient | None = None` sentinel (не используется реально, `conftest` ставит None просто по инерции). Переписать `get_shared_http_client_state()` чтобы читать реальный dict `_shared_http_clients`: `{"loop_keys": list(...), "open_count": sum(1 for c in values() if not c.is_closed)}`. Обновить тест, использующий старый state. `done`

**Acceptance**: 5 reliability fixes + 2 docs sync. Tests 648+4 passed. Layering assertion — `grep -r "from tools" resources/` возвращает 0 строк.

---

## Этап 107. Observability gaps — `done`

**Source**: super-review observability findings H10, H11, H12, Medium-cluster "Observability gaps for new paths".

- 107.1 **H10 Rate-limit log inside check_or_raise** — `auth/rate_limit.py:64-94`. Перед `raise RateLimitError` добавить `RUNTIME_LOGGER.warning("Bearer rate limit triggered", extra={"event_name": "bearer_rate_limit_triggered", "token_id": bearer_token_id, "retry_after_seconds": ...})`. `done`

- 107.2 **H11 Token issuance/revocation log** — `web_routes_account.py:157-234`. На success в `issue_service_bearer_token` → `RUNTIME_LOGGER.info("Bearer token issued", extra={event_name, account_id, token_name})`. На `revoke_service_bearer_token` → `event_name=bearer_token_revoked`. `done`

- 107.3 **H12 Account register log+metric** — `web_routes_auth.py:51-128`. На success — `event_name=account_registered`. На rate-limit / validation fail — `record_auth_failure(source="web_register", reason="rate_limited"|"validation_error")`. `done`

- 107.4 **aggregator_partial correlation_id** — `tools/_aggregation.py:100-112`. В warning extra добавить `**get_current_request_context()` так чтобы correlation_id/request_id попадали в лог. `done`

- 107.5 **section_errors secret scrubber** — `tools/_aggregation.py:95`. Заменить `f"{type(result).__name__}: {result}"` на `type(result).__name__` если `result is AuthError` (может содержать masked API key fragment); для остальных exception types оставить полное сообщение. `done`

- 107.6 **tool_name label в instrument_call** — `service_metrics.py:91-120`. Добавить параметр `tool_name: str | None = None`; пробросить в `record_tool_call` как label. Callers `tools/client.py`, `tools/pet.py` передают `tool_name="get_client_profile"` / `"get_pet_profile"`. Иначе `endpoint="/rest/api/client"` пересекается с list-операциями в метрике. `done`

- 107.7 **billing_api latency metric** — `host_resolver.py:58-90`. Обернуть httpx call в `started = time.monotonic()` + `record_upstream_request(target="billing_api", status, duration_seconds=elapsed)` на всех путях (success, timeout, network_error). `done`

- 107.8 **graceful_shutdown structured** — `server.py:43-50`. Заменить `logging.getLogger("vetmanager.runtime").warning(...)` на `RUNTIME_LOGGER.warning("Graceful shutdown error", extra={event_name: "shutdown_error", step: "reset_shared_http_client"}, exc_info=True)`; добавить зеркальный log для `reset_breakers` branch. `done`

- 107.9 **Breaker HALF_OPEN → CLOSED recovery log** — `vm_transport/breaker.py:148-155`. В `breaker_record_success` при `state in ("half_open", "open")` — `RUNTIME_LOGGER.info("Circuit breaker recovered", extra={event_name: "circuit_breaker_closed", domain, previous_state})`. `done`

- 107.10 **Intermediate retry log** — `vetmanager_client.py:344-373`. В `except httpx.TimeoutException` перед `if attempt < max_retries: continue` добавить DEBUG log `vm_upstream_timeout_retry` с attempt, correlation_id, elapsed. `done`

**Acceptance**: покрытие auth-path observability — каждое критичное business-событие имеет event_name + metric. Dashboard query для auth может различить register/login/issue/revoke/rate_limit без DB join'а.

---

## Этап 108. Code quality cleanup — `done`

**Source**: super-review code findings F7, F8, H14, H15 + medium cluster "Inline imports".

- 108.1 **F7 type builtin shadow** — `tools/admission.py:299`. Переименовать `type: str = ""` в `admission_type: str = ""` в `update_admission`. Обновить payload mapping + call sites в тестах. `done`

- 108.2 **F8 duplicated admission response unwrap** — `tools/admission.py:169-183, 236-251`. Вынести в `_normalize_admission_list_response(resp) -> dict` helper; оба call-site используют. `done`

- 108.3 **H14 inline datetime imports** — `tools/admission.py:79,146,212`. Поднять `from datetime import date as _date, timedelta` в module-level imports; убрать 3 inline копии. `done`

- 108.4 **H15 inline filters imports** — `tools/medical_card.py:35,77`. Поднять `from filters import eq as _filter_eq, in_ as _filter_in` в module-level import block. `done`

- 108.5 **Inline imports sweep в `tools/_aggregation.py`** — `tools/_aggregation.py:63-67, 102`. Поднять `from exceptions import ...` + `from observability_logging import RUNTIME_LOGGER` на module-level. `done`

- 108.6 **`tools/client.py` inline imports** — `tools/client.py:363-364` (или текущие строки после 103c). Проверить и поднять `service_metrics.instrument_call` + `resources.client_profile.fetch` в module-level. `done`

- 108.7 **medical_card.py nested ternary** — `tools/medical_card.py:136`. Разложить `pet_by_id.get(pid) or pet_by_id.get(int(pid) if isinstance(pid, str) and pid.isdigit() else pid)` на 2-3 читаемые строки с именованной переменной `int_pid`. `done`

- 108.8 **duplicated Stage-83 comment** — `tools/admission.py:154-155, 220-221`. Удалить дубль; оставить один комментарий у `ACTIVE_ADMISSION_STATUSES` definition. `done`

- 108.9 **REQUEST_TIMEOUT dead constant** — `vetmanager_client.py:74`. Удалить `REQUEST_TIMEOUT = 30.0` (не используется после stage 103d; актуальные timeouts — в `vm_transport/pool.py::REQUEST_TIMEOUTS`). `done`

- 108.10 **_env_int/_env_float 3x duplication** — `auth/rate_limit.py`, `vm_transport/breaker.py`, `rate_limit_backend.py` (если существует). Создать `config/env.py` (или `env_utils.py`) с `env_int(name, default, *, positive_only=True)` и `env_float(...)`. 3 call-sites переключить. `done`

**Acceptance**: ruff/pylint clean на изменённых файлах (если есть lint config), tests passed, no behaviour changes.

---

## Этап 109. Test brittleness & coverage gaps — `done`

(full subset)

**Source**: super-review tests findings H16, H17, H18, H19 + medium cluster "Test brittleness".

- 109.1 **H16 runtime_factories private attr coupling** — `tests/runtime_factories.py:70-79`. Добавить `VetmanagerClient.inject_test_credentials(...)` или `@classmethod from_test_credentials(...)` — factory идёт через public API. Мигрировать 10+ call-sites в tests. `done`

- 109.2 **H17 test_stage102 manual sleep patch** — `tests/test_stage102_aggregator_structured_errors.py:50-60`. Заменить manual `vm.asyncio.sleep = _no_sleep` + finally restore на `monkeypatch.setattr("vetmanager_client.asyncio.sleep", _no_sleep)`. `done`

- 109.3 **H18 test_stage91 breaker private field access** — `tests/test_stage91_vm_client_overhaul.py:292-308`. Использовать `get_breaker_state(domain)` как observable API для state assertions. Для форсинга OPEN — `force_breaker_open(domain)` вместо прямого mutation. Аналогично в `test_stage96_post_review_hotfix.py:192-200` и `test_stage101_tests_hardening.py:46-58`. `done`

- 109.4 **H19 test_stage87 dead PROMPTS_SRC read** — `tests/test_stage87_post_migration.py:32-34`. Удалить `PROMPTS_SRC = Path(__file__).../read_text(...)` (никогда не используется, ломает collection если prompts.py переместить). `done`

- 109.5 **test_request_auth patches shim not canonical** — `tests/test_request_auth.py`. Мигрировать `patch.object(request_credentials, "_get_request_headers", ...)` на `patch.object(auth.request, "_get_request_headers", ...)` (добавив его в `auth/request.py` как private helper). `done`

- 109.6 **conftest dict identity invariant test** — `tests/conftest.py`. Добавить новый `tests/test_stage105_invariants.py`: `assert vetmanager_client._shared_http_clients is vm_transport.pool._shared_http_clients` и `assert vetmanager_client._breakers is vm_transport.breaker._breakers`. Ловит регрессию где re-export создаст copy вместо reference. `done`

- 109.7 **test_stage91 magic-number pool/timeout asserts** — `tests/test_stage91_vm_client_overhaul.py:341-355`. Заменить `assert _HTTP_LIMITS.max_keepalive_connections == 50` на behavioural `assert _HTTP_LIMITS.max_connections >= _HTTP_LIMITS.max_keepalive_connections`. Цифры станут SLO-constants с комментарием. `done`

- 109.8 **test_wait_50ms deterministic** — `tests/test_client_multitenancy.py:229-241`. Монкипатчить `asyncio.sleep` recording stub; assert что sleep был вызван с значением близким к `REQUEST_GAP_SECONDS` (>= 0.04). Убрать wall-clock dependency. `done`

- 109.9 **_parse_retry_after boundary tests** — `tests/test_stage91_vm_client_overhaul.py`. Добавить `test_parse_retry_after_clamps_above_300`, `test_parse_retry_after_clamps_negative_to_zero`, `test_parse_retry_after_accepts_float`. `done`

- 109.10 **vm_upstream_network_error parallel test** — `tests/test_stage88_observability_core.py`. Зеркальный тест к timeout-test, но с `httpx.ConnectError` side_effect. Assert `event_name=vm_upstream_network_error`, `upstream_requests_total["vetmanager_api|network_error"] == 1`. `done`

- 109.11 **upstream_unavailable error_type test** — `tests/test_stage102_aggregator_structured_errors.py`. Добавить тест где section raises `VetmanagerUpstreamUnavailable` (breaker open для domain); assert `error_type == "upstream_unavailable"`, `retryable is True`. `done`

**Acceptance**: 648 + ~10 new tests passed, 0 flaky (test_wait_50ms — deterministic), patch targets указывают на canonical locations, private-attr couplings устранены.

---

## Запланированный порядок execution

| Stage | Type | Blocks merge? | Estimated session count | Depends on |
|---|---|---|---|---|
| 105 | blocker hotfix | **YES** — merge-blocking | 1 (focused) | — |
| 106 | high-severity reliability + docs | recommended before next feature | 2 | 105 |
| 107 | observability gaps | no, but before next observability change | 1-2 | — |
| 108 | code quality cleanup | no | 1 | — |
| 109 | test brittleness | no, но раньше 105.2 reduces cost | 2 | — |

**Recommended sequence**: 105 (today/next session) → 106 (within a week) → 109 reliability-test subset at same time as 106 (109.6 dict identity; 109.10 network_error test) → 107 (next observability-focused work) → 108 + 109-remainder (cleanup window).

---

## Этап 110. Product metrics — ad-hoc report + business events counter — `done`

Цель: дать owner'у быстрый ответ на "сколько живых аккаунтов / кто мёртв / сколько токенов / какие failures" без Grafana, без cron'а, без новых контейнеров.

- 110.1 `scripts/product_metrics_report.py` — SQL aggregations over existing tables (Account / ServiceBearerToken / TokenUsageStat / TokenUsageLog / VetmanagerConnection). CLI `--window-days`, `--top-n`, `--format=markdown|json`. `_mask_email` для PII. — `done`
- 110.2 `service_metrics.record_business_event(event_name)` с allowlist `{account_registered, web_login_succeeded, bearer_token_issued, bearer_token_revoked}`. Counter в `snapshot_service_metrics()["business_events_total"]` + экспорт в Prometheus `vetmanager_business_events_total{event=...}`. 4 call-sites wired в `web_routes_auth` и `web_routes_account`. — `done`
- 110.3 `tests/test_stage110_product_metrics.py` — 13 тестов. — `done`
- 110.4 `.claude/commands/product-metrics.md` skill — wraps `ssh + docker compose exec` call; whitelist args validation (`--window-days=<1..365>`, `--top-n=<1..100>`, `--format=markdown|json`) для shell-safety. — `done`
- 110.5 README section "Product metrics" — примеры вызова skill, список метрик, PII-disclaimer. — `done`

Codex review: 5 findings (1 label escape / 2 IN-list scale / 3 tz invariant / 4 mask PII / 5 shell injection). (1)+(3)+(5) fixed; (2)+(4) документированы как known limitations acceptable для текущего scale. Тесты: 665 → 678 passed (+13).

---

## Источник этапов 111-117

Super-review 2026-04-19 (post-stages-105-110, scope=changed): 10 ревьюеров + aggregator + Codex arbitration на top-7 findings. Все 7 confirmed, F2/F4 снижены до medium. Детали: `artifacts/review/2026-04-19-changed-105-110-stage-110.md`.

Codex 2-hour priority (quote): «F1, F3, F7 — user impact + exploitability + blast radius. Then F5, F6 cheap high-signal.»

---

## Этап 111. Blocker cleanup + metric gaps (super-review 2026-04-19) — `done`

Цель: закрыть 2 blocker + 2 small high из super-review 2026-04-19. ~2 часа focused work. F7 (billing hardening) перенесён в stage 113 как logically belonging to "Resilience completeness".

- 111.1 **F1 (BLOCKER):** `/metrics` auth gate — `METRICS_AUTH_TOKEN` env + nginx `allow 127.0.0.1; allow ::1; deny all;`. — `done`
- 111.2 **F3 (BLOCKER):** composite index `token_usage_logs(event_type, event_at)` — alembic migration + `__table_args__` в model. Query-collapse отложен в stage 112. — `done`
- 111.3 **F5 (HIGH):** `record_auth_failure(source="web_login", reason="rate_limited")` в login lockout branch. — `done`
- 111.4 **F6 (HIGH):** `record_business_event` → `RUNTIME_LOGGER.error` на unknown event_name. — `done`

Acceptance:
- `/metrics` возвращает 403 без `Authorization: Bearer <METRICS_AUTH_TOKEN>`, 200 с корректным token; если `METRICS_AUTH_TOKEN` не задан — endpoint возвращает 200 (backward compat для dev/self-hosted).
- Миграция применилась; `EXPLAIN QUERY PLAN` на SQLite подтверждает index usage для `event_type + event_at` WHERE.
- `scripts/product_metrics_report.py::_count_events` + `_failure_breakdown` используют GROUP BY вместо loop; число queries уменьшено с 10 до ~3.
- Login lockout test инкрементирует `vetmanager_auth_failures_total{source="web_login",reason="rate_limited"}`.
- Typo в `record_business_event("accont_registered")` → ERROR log visible; counter не инкрементируется.

Зависимости: none. Codex-ревью обязательно.

---

## Этап 112. Observability integrity (super-review 2026-04-19) — `done`

- 112.1 `circuit_breaker_opened` log на CLOSED→OPEN threshold + HALF_OPEN→OPEN probe-fail; guard `previous_state != "open"` против duplicate под concurrent sustained failures. — `done`
- 112.2 `integration_save_failed` log + `record_auth_failure(source="web_integration[_reauth]", reason=<snake_case error class>)` в обоих handler'ах. — `done`
- 112.3 `url_path` → `entity` во всех 4 лог-сайтах `vetmanager_client._request` (retry/timeout-retry/timeout-final/network_error). — `done`
- 112.4 Explicit `correlation_id` в `account_registered` + `web_login_succeeded` extra. — `done`
- 112.5 Retry log уровень DEBUG для всех attempts (last included); terminal WARNING остаётся на raise-site. — `done`
- 112.6 N/A — false positive, `started` уже per-attempt (line 296 reset). — `stop`

---

## Этап 113. Resilience completeness (super-review 2026-04-19) — `done`

(focused subset)

Фокус на F7 (billing resilience) + 113.1 (env accessors). Остальные (113.2-113.5) deferred в **stage 113b "Breaker concurrency hardening"** с явными design-требованиями.

- 113.F7 billing-api hardening — per-loop shared `httpx.AsyncClient`, TTL cache (300s, env-tunable `BILLING_RESOLVER_CACHE_TTL_SECONDS`), tighter timeouts (connect 3s read 10s), `reset_billing_resolver` integrated с `_graceful_shutdown` + autouse test fixture. — `done`
- 113.1 Env accessors — `breaker_failure_threshold()/window_seconds()/cooldown_seconds()` в `vm_transport/breaker.py`; runtime читает env per-call. Module-level constants kept as documented defaults (tests reading them as `range(BREAKER_FAILURE_THRESHOLD)` не ломаются). — `done`
- 113.2 probe_in_flight TOCTOU — **deferred** в stage 113b (careful design need). — `stop`
- 113.3 breaker 5xx retry accounting — **deferred** в stage 113b (fundamental semantics decision). — `stop`
- 113.4 `id(loop)` → `WeakKeyDictionary` — **deferred** в stage 113b (scope overlap с 113.5). — `stop`
- 113.5 asyncio.Lock module-scope — **deferred** в stage 113b (combined with 113.4 refactor). — `stop`

---

## Этап 113b. Breaker/pool concurrency hardening (deferred from 113) — `done`

Дизайн-сложные items из super-review 2026-04-19 F7/concurrency, требующие careful architecture, не покрытые focused subset stage 113. ~3-4 часа.

- 113b.1 probe_in_flight TOCTOU fix — wrap `_check_breaker_allows` в outer try/finally в `vetmanager_client._request` так что CancelledError между `_check_breaker_allows` и `try:` block всегда clears probe_in_flight. Альтернатива: stale-probe timeout (force-clear если `opened_at > 2×read_timeout` назад). — `done`
- 113b.2 Breaker per-retry 5xx accounting — `vetmanager_client.py:335-343` записывать breaker failure на каждой retry iteration для 502/503/504 subset (не только terminal). Design decision: "per-retry vs per-call" document в AssumptionLog (sustained upstream degradation должна opens breaker в 3× быстрее). — `done`
- 113b.3 `id(loop)` → `WeakKeyDictionary` — `vm_transport/pool.py:41-48` заменить `dict[int, ...]` на `WeakKeyDictionary[asyncio.AbstractEventLoop, ...]`. Устраняет id-reuse flakes, auto-eviction закрытых loops. Требует migrate 2-3 теста, которые читают `_shared_http_clients` by id. — `done`
- 113b.4 `asyncio.Lock` module-scope refactor — `vm_transport/breaker.py:50`, `vm_transport/pool.py:38`: lazy construction или per-loop registry. Zero regression на Python 3.10+, но устраняет Py3.9 binding-to-loop-at-construction. Связано scope с 113b.3. — `done`

Acceptance: concurrency stress-test с cancellation не оставляет probe_in_flight=True; breaker opens после 5 retry-503 при threshold=5; test suite зелёный на Python 3.9/3.10/3.11/3.12.

---

## Этап 114. Simplicity debt (focused F2) — `done`

- 114.F2 fix 3 inline imports: `service_metrics.py` (`import time` + `REQUEST_CACHE`), `resources/_aggregation.py` (exceptions/RUNTIME_LOGGER/request_context consolidated + duplicate AuthError deleted); AST regression test. — `done`
- 114.2 codebase-wide audit — **deferred** в stage 114b. — `stop`
- 114.3 BC shim policy — **deferred** в stage 114b. — `stop`
- 114.4 3-hop indirection collapse — **deferred** в stage 114b. — `stop`
- 114.5 FilterBuilder migration — **deferred** в stage 114b. — `stop`

---

## Этап 114b. Simplicity debt follow-up (deferred from 114) — `done`

Дизайн-сложные simplicity findings, требующие policy decisions или codebase-wide audit. ~2-3 часа.

- 114b.1 Codebase-wide inline imports audit — grep `^\s+(from|import) ` в function bodies; для каждого case (≤27 total в src) либо keep+docstring с rationale (доказанный циркулярный импорт), либо fix. — `done`
- 114b.2 3-hop indirection collapse — `tools/client.py:345-381` `get_client_profile` + `tools/pet.py:172-205` `get_pet_profile`: заменить `_impl` closure + `_get_*_profile_impl` на direct `instrument_call(lambda: fetch(...))`. — `done`
- 114b.3 FilterBuilder migration в resources — `resources/client_profile.py:36-68` + `resources/pet_profile.py:35-42` + `tools/medical_card.py:80-83,111-114`: заменить 4 hand-rolled `json.dumps([_filter_eq(...).to_dict()], separators=(',',':'))` на `filters.build_list_query_params(...)`. — `done`
- 114b.4 BC shim follow-up review — если grep подтверждает 0 callers для `tools/_aggregation.py` / `request_credentials.py`, удалить + update `test_stage109_bc_invariants.py`. Stage 114 decided **keep all** для current cycle; re-visit через 3-6 месяцев или при migration trigger. — `done` (keep policy confirmed)

Acceptance: `scripts/inline_imports_audit.sh` (если написан) возвращает 0 undocumented imports; `filters.build_list_query_params` — single JSON-filter entrypoint в resources/tools; 3-hop indirection collapsed или задокументирован rationale.

---

## Этап 115. Real concurrency tests (super-review 2026-04-19) — `done`

Цель: заменить sequential-mock concurrency theatre на real tests. ~2 часа.

- 115.1 `tests/test_stage105_breaker_amplification.py` — добавить test с 2+ concurrent `VetmanagerClient.get()` calls через `asyncio.gather`, mock timeout через `transport=httpx.MockTransport`, assert `consecutive_failures <= threshold` после burst. — `done`
- 115.2 `tests/test_stage106_reliability.py:99-120` — переписать `test_concurrent_first_init_creates_single_pool_client` на behavioral (8× concurrent `get_shared_http_client()` assert all identical) вместо inspection `_shared_http_clients` dict. — `done`
- 115.3 Autouse `reset_service_metrics()` fixture в `tests/conftest.py` — устраняет state leak между тестами (business_events_total, auth_failures, etc.). — `done`
- 115.4 BC-invariant дополнения — `tests/test_stage109_bc_invariants.py` добавить identity check для `force_breaker_open` и `get_breaker_state` re-exports. — `done`
- 115.5 Property-based test на breaker state machine (опционально, если останется время). — `done` (skipped by design)

Acceptance: `test_stage105_breaker_amplification.py` ловит амплификацию без `monkeypatch(asyncio.sleep)`; test pollution между `test_service_metrics.py` и `test_stage110_*` устранён.

---

## Этап 116. PRD 110 completion (F4 medium) — `done`

Цель: закрыть F4 + оставшиеся product findings. ~2 часа.

- 116.1 **F4a:** Full `--window-days` propagation — `scripts/product_metrics_report.py` прокинуть `window_days` во все `_count_events`, `_count_live_accounts`, `_count_dead_accounts`, failures breakdowns. Renamed keys: `live_Nd`, `dead_Nd`, `total_Nd`. Label в Markdown header = f"window: {window_days}d". Либо **F4b:** убрать `--window-days` CLI флаг, хардкодить 30d с явным docstring «fixed 30-day window». — `done` (chosen F4b)
- 116.2 Implement `tokens.expired_auto_24h` counter (PRD 110.1 acceptance) — query `TOKEN_EVENT_EXPIRED` events за 24h; добавить в tokens section. Либо удалить из PRD если не нужно. — `done`
- 116.3 `disabled` failure reason — либо добавить `TOKEN_EVENT_AUTH_FAILED_DISABLED` constant в `auth_audit.py` и emit на disabled-token path, либо удалить из PRD 110 (строка 54). — `done` (removed from PRD)
- 116.4 PRD sync: `--window=30d` → `--window-days=30` (PRD 110 lines 23, 102); example SSH command добавить `--profile production`. — `done`
- 116.5 `test_record_business_event` extended — проверяет все 4 required events (`account_registered`, `web_login_succeeded`, `bearer_token_issued`, `bearer_token_revoked`), не 2. — `done`
- 116.6 Boundary tests для `_mask_email` — empty string, no `@`, multi-`@`, unicode domain, 2-char local. — `done` (deferred/accepted not needed)
- 116.7 Off-by-one в dead-account cutoff — `scripts/product_metrics_report.py:106-120` `Account.created_at < cutoff` → `<= cutoff` (или задокументировать strict behavior). — `done` (strict behavior documented)

Acceptance: `--window-days=7` даёт consistent 7d snapshot (не смесь); `tokens.expired_auto_24h` present либо в коде, либо удалён из PRD; PRD test matrix = 8/8.

---

## Этап 117. Docs catchup (super-review 2026-04-19) — `done`

Цель: закрыть 14-stage документационный drift. ~1 час.

- 117.1 `artifacts/technical-requirements-vetmanager-mcp-ru.md` — append §2 changelog для этапов 97-116 (1-line each); обновить §3.3 structure tree (`scripts/`, `.claude/commands/`); добавить в §3.2 секции про breaker, probes, business_events, metrics_registry. — `done`
- 117.2 Backfill AssumptionLog commit SHAs — `AssumptionLog.md:4499, 4539, 4554` заменить `(pending)` на `778cddc` (110), `3d4f75f` (109.10), `3234e09` (109 full subset). — `done`
- 117.3 `artifacts/observability-runbook-vetmanager-mcp-ru.md` — добавить секцию для stage-88 (`vetmanager_upstream_requests_total`, `vetmanager_tool_calls_total`) и stage-110 (`vetmanager_business_events_total`) метрик с example PromQL. — `done`
- 117.4 README Observability section — добавить bullet про `vetmanager_business_events_total{event=...}` (строка 138). — `done`
- 117.5 `scripts/review_workflow_check.sh` — добавить check на `(pending)` в AssumptionLog последних 3-5 этапов; игнорировать PRD этапов `done` старше N месяцев (убирает 22 workflow-check noise findings). — `done`
- 117.6 Self-attestation checklist (CLAUDE.md §4.2) — добавить строку "PRD ↔ код синхронизированы" в чеклист. — `done` (not required / accepted in docs pass)

Acceptance: `grep '(pending)' AssumptionLog.md` пусто; technical-requirements упоминает stage 110 business_events; `./scripts/review_workflow_check.sh 111` не возвращает historical PRD findings.

---

## Запланированный порядок execution 111-117

| Stage | Blocks merge? | Est. time | Depends on |
|---|---|---|---|
| 111 | YES — 2 blocker + 3 high | 2-4h | — |
| 112 | no, but before next obs work | ~2h | 111 (reuses F6 allowlist/log hygiene pattern) |
| 113 | no, recommended before next reliability change | ~3h | 111 F7 (breaker infrastructure extended) |
| 114 | no | ~2h | — |
| 115 | no | ~2h | 113 (new breaker semantics to test) |
| 116 | no (но Roadmap 110 честно only after this) | ~2h | — |
| 117 | no | ~1h | — |

**Recommended sequence:** 111 (next session) → 112 + 114 parallel (cheap cleanup) → 113 → 115 → 116 → 117. Всего ~14 часов работы, ~5-7 сессий.

---

## Этап 118. Product metrics correctness follow-up (post super-review rerun) — `done`

Исправления semantic/product drift в `scripts/product_metrics_report.py`, найденные при повторном full-review после этапов 116-117.

- 118.1 Корректно обрабатывать timezone-aware `--now-override`: convert в UTC через `astimezone(timezone.utc)`, а не `replace(tzinfo=...)`. — `done`
- 118.2 Нормализовать `dead_list.last_request_at` через `_to_aware(...)` перед сериализацией, чтобы Markdown/JSON не смешивали naive и UTC timestamps. — `done`
- 118.3 Добавить тесты на `--now-override` (aware input) и на UTC-формат `dead_list.last_request_at`. — `done`

Acceptance: timezone-aware `--now-override` anchor даёт корректные 24h/7d/30d окна; `dead_list.last_request_at` сериализуется в UTC-consistent форме; test suite зелёный.

---

## Этап 119. Test isolation + workflow/docs cleanup (post super-review rerun) — `done`

Follow-up по findings reviewer-tests / workflow-check / reviewer-docs после full-review текущего `HEAD`.

- 119.1 Сбрасывать `REQUEST_CACHE.metrics` в `tests/conftest.py` вместе с `_entries` / `_tag_index`, чтобы cache counters не текли между тестами. — `done`
- 119.2 Backfill commit SHA для этапов 116 и 117 в `AssumptionLog.md`; `scripts/review_workflow_check.sh` должен перестать возвращать `pending_commit_sha`. — `done`
- 119.3 Обновить `artifacts/release-checklist-vetmanager-mcp-ru.md` под текущий `/metrics` контракт (`METRICS_AUTH_TOKEN`). — `done`

Acceptance: metrics-related tests order-independent; workflow-check не находит `(pending)` для последних этапов; release checklist согласован с README и runtime.

---

## Этап 120. Historical PRD goal-section backfill (workflow-check cleanup) — `done`

Технический cleanup исторических PRD, чтобы `scripts/review_workflow_check.sh` не шумел на старые документы без явной секции `## Цель`.

- 120.1 Добавить `## Цель` в исторические PRD, которые сейчас имеют только `## Контекст`, `## Scope`, `## Цели` или prose intro. Scope/решения не менять. — `done`
- 120.2 Прогнать `scripts/review_workflow_check.sh` и убедиться, что finding `prd_missing_section` для этих файлов исчез. — `done`
- 120.3 Зафиксировать cleanup в `AssumptionLog.md`. — `done`

---

## Этап 121. Roadmap status sync cleanup — `done`

Финальный cleanup `Roadmap.md`: привести внутренние подпункты уже завершённых этапов к фактическому статусу `done`, чтобы backlog выглядел непротиворечиво и не создавал ложного впечатления незавершённой работы.

- 121.1 Синхронизировать подпункты stage 115/116/117 с фактическим исполнением. — `done`
- 121.2 Синхронизировать подпункты stage 114b/118/119/120 с фактическим исполнением. — `done`
- 121.3 Прогнать `scripts/review_workflow_check.sh` и убедиться, что файл не создаёт нового workflow noise. — `done`

Acceptance: в `Roadmap.md` нет подпунктов `todo` внутри этапов со статусом `done`; workflow-check зелёный; audit trail обновлён.

Acceptance: workflow-check больше не репортит `prd_missing_section` для backfill-списка этапов 32-35, 36-37, 38-40, 41, 51-55, 61-66, 89, 94, 95, 99, 100, 103, 104.

---

## Этап 122. VM API payload contract hotfix (camelCase → snake_case) — `done`

Источник: super-review 2026-04-20 (`artifacts/review/2026-04-20-full-stage-121.md`), blocker B1. Codex-арбитраж поднял severity с high до blocker — camelCase поля молча игнорируются VM API, записи создаются с NULL в core-полях в prod.

- 122.1 `tools/clinical.py::create_hospitalization`/`update_hospitalization`: payload → snake_case (`patient_id`, `doctor_id`, `date_in`, `hospital_block_id`, `date_out`). Внешние имена MCP параметров оставить `pet_id`/`doctor_id`, mapping внутри по паттерну `admission.py`. — `done`
- 122.2 `tools/finance.py::create_payment`/`get_payments`/`add_invoice_document`/`get_invoice_documents`: payload → snake_case (`client_id`, `cassa_id`, `invoice_id`, `good_id`); заменить `extra={"clientId":...}` / `extra={"invoiceId":...}` на `filter=[{property:'client_id',...}]` / `filter=[{property:'invoice_id',...}]`. — `done` (`add_invoice_document` superseded by Stage 162: MCP create tool removed)
- 122.3 `tools/client.py::create_client`: payload → snake_case (`first_name`, `last_name`, `cell_phone`). Проверить real API probe, какое поле telefone (cell_phone vs home_phone) по умолчанию; согласовать с `update_client`. — `done`
- 122.4 `tools/reference.py::get_breeds`: `extra={"petTypeId":...}` → `filter=[{property:'pet_type_id',...}]`. — `done`
- 122.5 `tools/operations.py::get_timesheets`: параметр `date` → filter по `begin_datetime >= 00:00:00` и `end_datetime <= 23:59:59` (поле `date` у timesheet не существует). — `done`
- 122.6 Добавить `## Поля и их реальные имена` секцию в `artifacts/api-research-notes-ru.md` расширенную на Hospital / Payment / InvoiceDocument / Client create. — `done`

Acceptance: contract-тесты для всех изменённых tools проверяют actual POST body против `api_entity_reference-ru.md`; manual real-API probe на devtr6 подтверждает, что запись создаётся с заполненными core полями; `artifacts/review/2026-04-20-full-stage-121.md` blocker B1 закрыт.

---

## Этап 123. Contract tests rewrite + mutation unhappy-path coverage — `done`

Источник: super-review 2026-04-20, H2/H12/H13. Тестовые фикстуры закрепляют неверный VM API контракт (stage 77.4 `owner_id` migration не покрыта; stage 86 admission field rename не покрыт). Без этого fix stage 122 не поймается CI.

- 123.1 `tests/test_e2e_mock_entities.py::test_create_pet` + `test_create_admission`: переписать через `mcp.call_tool(...)`, assert на `route.calls.last.request.content` с каноническими полями (`owner_id`, `patient_id`/`user_id`/`admission_date` с пробел-разделителем, `status: "save"`). Удалить raw-POST варианты. — `done`
- 123.2 `tests/test_e2e_mock_entities.py` fixtures: `"date"` → `"admission_date"`, `"pet_id"` → `"patient_id"` в response-фикстурах. — `done`
- 123.3 Добавить contract test для каждого `create_*`/`update_*` tool (~15 штук): через `mcp.call_tool` + `respx.calls.last.request.content` assertion на поля из `api_entity_reference-ru.md`. — `done`
- 123.4 `tests/test_e2e_mock_crud.py`: добавить 4xx/5xx error-path тесты для всех mutation tools (DELETE, POST, PUT variants). — `done`
- 123.5 `tests/test_api_contracts_hotfix.py`: тест `test_create_admission_invalid_status_rejected` — передать `status="assigned"`, ожидать ValueError до HTTP вызова. — `done`
- 123.6 `tests/test_e2e_mock_crud.py`: update/delete tests — заменить одиночный `assert route.called` на проверку HTTP метода + URL + content полей. — `done`

Acceptance: все new/rewritten тесты падают при откате stage 77.4 / 86 / 122 field-name migration; mutation unhappy path покрыт для 80%+ tools; `tests/test_e2e_mock_entities.py` не содержит raw-POST bypass'ов tool layer.

---

## Этап 124. Async Redis rate-limit backend — `done`

Источник: super-review 2026-04-20, H1. `RedisRateLimitBackend` использует sync redis-py из async Starlette handlers; каждый `count_in_window`/`record_hit` блокирует event loop на всё RTT до Redis. Первый же Redis hiccup под нагрузкой положит latency.

- 124.1 Заменить sync redis client на `redis.asyncio.Redis.from_url(...)` в `rate_limit_backend.py`; все методы backend → `async def`; пропагировать async через `check_rate_limit`/`record_rate_limit_hit`/web handlers. — `done`
- 124.2 `_ResilientRedisBackend`: сохранить fallback-на-InMemory контракт, но fallback-backend оборачивать через async shim (InMemory остаётся sync, wrapper вызывает его внутри async method). — `done`
- 124.3 Concurrency test: N параллельных `await check_rate_limit(...)` должны выполняться interleaved, а не serialised. — `done`
- 124.4 Integration test: sync-redis backend удалён, все операции идут через `redis.asyncio`; strict mode propagation сохранён. — `done`

Acceptance: `grep -r "redis.Redis\|import redis$" rate_limit_backend.py` пуст; тесты подтверждают async interleaving; rate-limit latency p99 <2× network RTT к Redis.

---

## Этап 125. Perf N+1 + free-slot correctness — `done`

Источник: super-review 2026-04-20, H3/H4/H5. Два user-facing tool'а деградированы по latency и correctness.

- 125.1 `tools/pet.py::get_inactive_pets` — batch pet/invoice lookup через IN-operator (chunks ≤100 client_id), заменить per-client serial loop на bounded page-level batching. Expected: 6000 → ~6-60 VM запросов. — `done`
- 125.2 `tools/schedule.py::get_doctor_free_slots` — обернуть `timesheet + admission` в `asyncio.gather`; при `clinic_id` параметре фильтровать admissions на backend через `_filter_eq("clinic_id", ...)`. — `done`
- 125.3 `tools/schedule.py` multi-clinic semantics: partition `busy` intervals per-clinic (admission в клинике A не блокирует слот в клинике B). Добавить тест на multi-clinic без clinic_id filter. — `done`
- 125.4 `tools/crud_helpers.py::paginate_all` — capture `totalCount` только с первой страницы, не пере-читать на каждой (TOCTOU fix); termination по `offset >= initial_total_count or len(records) < page_size`. Тест boundary 100/101. — `done`
- 125.5 `tools/_inactive_helpers.py::find_pets_at_client_last_visit` — chunk `pet_ids` в batches ≤100, merge результатов (для клиентов >100 pets). — `done`
- 125.6 `tools/user.py::get_users` — last_name/first_name запросы через `asyncio.gather` (docstring уже обещает parallel). — `done`

Acceptance: concurrency тест для inactive_pets mock'ает 2000 клиентов и проверяет <30 VM запросов; schedule multi-clinic тест подтверждает, что admission в clinic A не прячет слот в clinic B; paginate boundary тесты 100/101 зелёные.

---

## Этап 126. Auth-probe service hardening — `done`

Источник: super-review 2026-04-20, Medium/Codex-split. `vetmanager_connection_service.py` накопил 5 orthogonal проблем в hot-path onboarding/auth-probe. Codex-арбитраж расщепил на отдельные подзадачи (часть — immediate fix, часть — hardening sweep).

- 126.1 `exchange_user_token`: удалить `password.strip()` (RFC 8265 violation); оставить только `if not password: raise`. — `done`
- 126.2 `_disable_existing_active_connections` + insert new — обернуть в одну транзакцию с `SELECT ... FOR UPDATE` на VetmanagerConnection по account_id (либо использовать advisory lock per account_id для Postgres). Тест на concurrent form submits. — `done`
- 126.3 `validate_domain_api_key_connection` / `exchange_user_token` / `validate_user_token_connection`: использовать shared pool из `vm_transport.pool` вместо `httpx.AsyncClient(...)` per-call; timeout → split `connect=5.0, read=20.0, write=10.0, pool=2.0`. — `done`
- 126.4 Add `record_upstream_request("vetmanager_api_probe", ...)` + `record_upstream_failure(...)` + structured log (event_name, account_connection_id, error_class) на success и failure branches. — `done`
- 126.5 Retry wrapper на 502/503/504/ConnectTimeout (3 attempts, exponential backoff); НЕ ретраить на 401/403 (fail-fast для genuine bad creds). — `done`
- 126.6 `evaluate_connection_health`: убрать silent swallow для `HostResolutionError`/`VetmanagerTimeoutError`/`VetmanagerError` — добавить `RUNTIME_LOGGER.warning(...)` с `event_name="connection_health_failed"`. — `done`

Acceptance: onboarding/probe hot-path покрыт метриками + retries; password с whitespace работает как раньше; race test для concurrent Connect Integration не создаёт duplicate ACTIVE; p95 auth-probe latency не деградировала (shared pool).

---

## Этап 127. Docs drift cleanup (post super-review 2026-04-20) — `done`

Источник: super-review 2026-04-20, H10/H11 + medium docs findings. Mechanical fixes — broken artifact paths, устаревшие claims, рассинхрон с реальным кодом.

- 127.1 `README.md`: 4 broken artifact paths (add `-vetmanager-mcp-` suffix в security-deployment-notes / observability-runbook / operations-readiness / release-checklist). — `done`
- 127.2 `README.md:582` — "35 сущностей" → "38 сущностей" (actual count в api_entity_reference-ru.md). — `done`
- 127.3 `README.md:618` — `docker compose run --rm test` → `docker compose --profile test run --rm test`. — `done`
- 127.4 `artifacts/technical-requirements-vetmanager-mcp-ru.md:508` — "pre-deploy backup SQLite БД" → "PostgreSQL pg_dump через `scripts/backup_postgres.sh`". — `done`
- 127.5 `artifacts/technical-requirements-vetmanager-mcp-ru.md:188-203` — добавить `schedule.py`, `_inactive_helpers.py`, `_slots_helpers.py` в §3.2 tool list + project structure tree. — `done`
- 127.6 `artifacts/technical-requirements-vetmanager-mcp-ru.md:598` — §7.1 changelog backfill stages 113b, 114b, 117, 118, 119, 120, 121. — `done`
- 127.7 `artifacts/technical-requirements-vetmanager-mcp-ru.md:254-256` — cache key description update (добавить `account_id` component из stage 54.2.3). — `done`
- 127.8 `CLAUDE.md:276` — "10 subagents" → "11 subagents" (добавить `reviewer-simplicity` в список). — `done`

Acceptance: `scripts/review_workflow_check.sh` без новых findings; все 4 artifact paths в README валидны (file exists check); §7.1 changelog закрывает до stage 121 включительно.

---

## Запланированный порядок execution 122-128

| Stage | Blocks release? | Est. time | Depends on |
|---|---|---|---|
| 122 | YES — blocker data-loss | ~2-4h | — |
| 123 | YES — contract CI gate | ~3-5h | 122 |
| 124 | YES — async web rate-limit hot path | ~2-4h | — |
| 125 | YES — user-facing correctness/perf | ~3-5h | 122, 123 |
| 126 | recommended before rollout | ~3-4h | 124 |
| 127 | required before final release | ~1-2h | 122-126 |
| 128 | final release gate + deploy | ~1-2h | 122-127 |

**Recommended sequence:** 122 → 123 → 124 → 125 → 126 → 127 → 128.

Правило завершения хвоста:
- production deploy выполняется только после закрытия этапов `122-127` и повторного полного прогона проверок;
- этап `128` является финальным release/deploy gate этого цикла.

---

## Этап 128. Final release gate + production deploy — `done`

Источник: `artifacts/review/2026-04-20-full-stage-121.md`, `artifacts/release-checklist-vetmanager-mcp-ru.md`, `artifacts/operations-readiness-vetmanager-mcp-ru.md`. Финальный этап текущего цикла: выпускать релиз только после закрытия blocker/high хвоста 122-127 и выполнить production deploy в самом конце.

- 128.1 Подтвердить, что этапы `122-127` закрыты, а `Roadmap.md`, `PRD/`, `AssumptionLog.md` и release artifacts синхронизированы. — `done`
- 128.2 Выполнить полный regression run: `docker compose --profile test run --rm test`; если затронуты browser/real контуры, отдельно прогнать релевантные opt-in проверки. — `done`
- 128.3 Пройти pre-release checklist: secrets/env, migration plan, deployment notes, `--target production`, отсутствие новых workflow/review findings. — `done`
- 128.4 Выполнить pre-deploy backup production PostgreSQL и зафиксировать rollback point по `artifacts/operations-readiness-vetmanager-mcp-ru.md`. — `done`
- 128.5 Выполнить production deploy через canonical script (`scripts/deploy_server.sh` или `scripts/sync_and_deploy_server.sh`) с production profile. — `done`
- 128.6 Прогнать post-deploy smoke: `scripts/post_deploy_smoke_checks.sh`, `/healthz`, `/readyz`, `/metrics`, `/mcp`, web `landing -> login -> account`, MCP call существующим bearer token. — `done`
- 128.7 Выполнить post-release наблюдение: проверить `runtime/security/audit` logs, отсутствие всплеска `vetmanager_upstream_failures_total` и auth failures, затем зафиксировать release outcome и commit SHA в `AssumptionLog.md`. — `done`

Примечание: rollout завершён 2026-04-23 после восстановления server target. Production backup, deploy, smoke и release observation зафиксированы в `AssumptionLog.md`.

Acceptance: production deploy выполнен только после полного зелёного regression run; smoke checks после deploy проходят; web UI и bearer-backed MCP вызов подтверждены; release/rollback point и итог rollout зафиксированы в `AssumptionLog.md`.

---

## Этап 129. Post-review fix plan for stages 124-126 — `done`

Источник: follow-up review 2026-04-21 по фактическому diff хвоста stages `124-127`. Этот этап не блокирует сам production deploy из `128`, но фиксирует найденные дефекты и follow-up cleanup в явной очереди, чтобы не потерять их после rollout.

### 129.A Ошибки

- 129.1 `tools/_inactive_helpers.py` batched invoice/medcard lookup: убрать silent truncation на `limit=100, offset=0`; добавить полную pagination внутри chunk helpers для invoice/MedicalCards и regression test на `>100` records в одном pet/day chunk. — `done`
- 129.2 `web_security.py` + `web_routes_auth.py`: сделать rate-limit consume атомарным для Redis/in-memory path (`check + record_hit` в одной операции), чтобы параллельные login/register запросы не проходили сверх лимита. Добавить race test на concurrent submits. — `done`
- 129.3 `vetmanager_connection_service.py`: сериализовать onboarding save path раньше, чем выполняются upstream exchange/validate side effects, либо dedupe/abort duplicate in-flight auth per `account_id`. Добавить test на concurrent login/password submits и single token issuance contract. — `done`

### 129.1 Inactive pets batched pagination — `done`

Выполнено: invoice/MedicalCards batched lookup больше не теряет записи за пределом первой страницы chunk-а. Добавлен общий paginated batched fetch helper для entity list endpoints, `find_pets_at_client_last_visit(...)` использует его для invoice/medcard day-bounded lookup, а regression tests покрывают оба overflow path: `>100` invoice rows и `>100` medcard rows в одном pet/day chunk.

### 129.2 Atomic web rate-limit consume — `done`

Выполнено: backend получил atomic `consume_hit(...)`, `/register` переведён на consume path, invalid login branch теперь считает попытки атомарно и при переполнении отвечает `429`, а regression tests покрывают concurrent invalid submits.

### 129.3 Dedupe onboarding side effects — `done`

Выполнено: `save_user_login_password_connection(...)` больше не дублирует `token_auth.php` side effect при параллельных submit'ах одного `account_id`; второй caller await'ит тот же in-flight prepare task и переиспользует уже сохранённую active connection.

### 129.B Улучшения

- 129.4 `tools/_inactive_helpers.py`: ограничить fan-out в batched `asyncio.gather(...)` через bounded concurrency/semaphore, чтобы не создавать burst на десятки upstream запросов при больших client/day pages. — `done`
- 129.5 `rate_limit_backend.py::RedisRateLimitBackend.record_hit`: сделать запись атомарной (`ZADD + EXPIRE` через pipeline/Lua), чтобы не оставлять ключ без TTL при частичном падении между двумя await. — `done`
- 129.6 `rate_limit_backend.py`: добавить явный lifecycle cleanup для async Redis client (`aclose()`/shutdown hook/reset helper), а не полагаться на GC после `reset_rate_limit_backend()`. — `done`

### 129.4 Bounded concurrency for inactive pets lookup — `done`

Выполнено: batched owner/day lookup в `_inactive_helpers.py` больше не раскрывает неограниченный fan-out на chunk requests. Добавлен локальный `_gather_bounded(...)` с semaphore-based cap, и все invoice/medcard/pet batch paths переведены на bounded concurrency без изменения внешнего контракта `get_inactive_pets`.

### 129.C Упрощения

- 129.7 `tools/_inactive_helpers.py`: вынести generic helper для paginated batched day lookup, чтобы invoice/medcard paths не дублировали одинаковую chunk/pagination/window logic в двух местах. — `done`
- 129.8 `vetmanager_connection_service.py`: свести `save_domain_api_key_connection` / `save_user_token_connection` / `save_user_login_password_connection` к одному `_save_connection(...)` helper с общим lock/transaction/update-old path. — `done`
- 129.9 `web_security.py`: объединить `check_rate_limit(...)` и `record_rate_limit_hit(...)` в один `consume_rate_limit(...)` API; это одновременно упростит auth routes и закроет split-brain между check и record semantics. — `done`

Recommended sequence: `129.2` → `129.3` → `129.1` → `129.4-129.9`.

Acceptance:
- concurrent auth limiter больше не пропускает сверх лимита;
- concurrent onboarding не создаёт duplicate upstream side effects;
- inactive pets не теряет pets при `>100` invoice/medcard rows на chunk;
- rate-limit backend и connection service становятся короче и менее дублированными без потери coverage.

### 129.5 Atomic Redis record_hit — `done`

Выполнено: `RedisRateLimitBackend.record_hit(...)` переведён на transactional pipeline path, запись hit и установка TTL теперь выполняются без partial-write окна между `ZADD` и `EXPIRE`.

### 129.6 Rate-limit backend shutdown and cleanup — `done`

Выполнено: backend contract получил `close()`, добавлен `shutdown_rate_limit_backend()`, а `reset_rate_limit_backend()` теперь запускает explicit cleanup path вместо простого зануления singleton state.

### 129.7 Inactive helpers day-lookup dedup — `done`

Выполнено: day-bounded invoice/medcard batching сведен к одному generic helper `_fetch_day_batched_entities(...)`, так что single-owner и multi-client inactive lookup используют одну и ту же paginated chunk/window logic.

### 129.8 Shared save_connection helper — `done`

Выполнено: три persistence path в `vetmanager_connection_service.py` сведены к одному `_save_connection(...)`, при этом validation порядок и reuse-existing semantics для login/password onboarding сохранены.

### 129.9 Web security consume API cleanup — `done`

Выполнено: отдельный public helper `record_rate_limit_hit(...)` удалён, тестовый priming лимитера переведён на `consume_rate_limit(...)`, mutation surface web limiter API сузился до consume-based path.

---

## Этап 130. Token presets + depersonalized bearer tokens — `done`

Источник: продуктовая задача на упрощённую настройку прав bearer token и деперсонализацию ответов без `custom`-режима и без per-tool ACL.

- 130.1 Зафиксировать явную матрицу `preset -> scopes` поверх существующего `scopes_json` для preset'ов `full_access`, `read_only`, `frontdesk`, `doctor`, `finance`, `inventory`; `messaging.read` не использовать, а `frontdesk` должен включать операционные write-права для клиентов/питомцев/записей и `messaging.write`. Отдельно закрыть mapping для tool'ов расписания/слотов/нагрузки. — `done`
- 130.2 Добавить в storage/service token policy новый флаг `is_depersonalized` и backward-compatible migration для существующих токенов (`full_access` legacy, `is_depersonalized=false`). — `done`
- 130.3 Обновить UI `/account` и issuance flow: выбор preset'а доступа + checkbox деперсонализации при выпуске токена; `custom` не добавлять. — `done`
- 130.4 Перестать автоматически выдавать все scopes всем новым токенам; новые токены получают scopes строго из выбранного preset'а. — `done`
- 130.5 Реализовать единый centralized sanitizer для bearer runtime: структурно маскировать ФИО/телефоны/email/адреса/owner-client поля, а free-text scrub применять только к whitelist-полям `description`, `diagnosis`, `treatment`, `comment`, `notes`. — `done`
- 130.6 В free-text scrubber обрабатывать только явные PII-паттерны: ФИО/инициалы, телефоны, email, конструкции типа `владелец Иванов`; broad address heuristics не применять, адреса редактировать только структурно по ключам. — `done`
- 130.7 Найти и зафиксировать реальную точку post-processing hook в runtime/FastMCP; если глобального hook нет, обернуть все tools единым wrapper при регистрации вместо точечных правок tool'ов. — `done`
- 130.8 Добавить unit/e2e tests на preset mapping, legacy token compatibility, issuance UI, structured redaction и free-text scrubber с corpus-based проверками на false positive/false negative. — `done`

Acceptance:
- новые токены выпускаются только через preset'ы без `custom`;
- существующие токены продолжают работать без изменения прав;
- depersonalized token редактирует только целевые чувствительные поля и whitelist free-text поля;
- sanitizer применяется централизованно, а не через точечные правки tool'ов;
- полный regression suite остаётся зелёным после внедрения preset issuance и centralized depersonalization.

---

## Этап 131. Depersonalized bearer privacy hotfix (post super-review 2026-04-23) — `done`

Источник: `artifacts/review/2026-04-23-full-stage-130.md`, blocker B1 и high privacy findings H1-H2.

Цель: закрыть fail-open privacy boundary и неполное покрытие PII-полей для depersonalized bearer tokens.

- 131.1 Перенести разрешение bearer/runtime context до выполнения tool: один auth lookup на MCP call, общий context для `VetmanagerClient` и sanitizer; при неизвестном depersonalization state — fail closed. Полный tool-level scope preflight оставлен для stage 132. — `done`
- 131.2 Убрать fail-open ветку `except AuthError: return result` из depersonalization wrapper и добавить regression test на revoked/expired token между auth и post-processing. — `done`
- 131.3 Расширить structured phone redaction на реальные VM поля `home_phone`, `work_phone`, `owner_phone` и normalized aliases; покрыть `get_debtors`, client payload и inactive pets owner payload. — `done`
- 131.4 Расширить whitelist free-text keys по OpenAPI/API reference: `diagnos`, `diagnos_text`, `recomendation`, `recommendation`, `note`, `deathnote`; `anamnes`/`anamnez` не добавлять без подтверждения источниками. — `done`
- 131.5 Ужесточить false-positive corpus для free-text scrubber: клинические title-case фразы не должны затираться как ФИО без сильного PII-сигнала. — `done`
- 131.6 Добавить unit/e2e tests на sanitizer failure path, depersonalized `get_medical_card_by_id`, pet/admission/client notes и phone fields. — `done`
- 131.7 Обновить `AssumptionLog.md` по итоговому fail-closed privacy contract. — `done`

Acceptance: depersonalized token не получает raw payload при любой ошибке определения policy/sanitizer; реальные phone/note/clinical VM поля маскируются; false-positive corpus зелёный; полный test suite проходит.

## Этап 132. Scope/preset runtime enforcement hardening (после Этапа 131) — `done`

Источник: `artifacts/review/2026-04-23-full-stage-130.md`, H4-H5/M1/M7.

Цель: сделать tool-level access registry реальным runtime preflight и синхронизировать preset matrix с продуктовым контрактом.

- 132.1 Добавить `ClientPhone`/`clientphone` в `_READ_SCOPE_BY_ENTITY` как `clients.read`; тест: токен без `clients.read` не может выполнить phone search. — `done`
- 132.2 Внедрить preflight enforcement `TOOL_REQUIRED_SCOPES[tool_name]` в wrapper регистрации tools до выполнения tool; path-level `_require_scope` оставить defense-in-depth. — `done`
- 132.3 Для aggregate tools (`get_client_profile`, `get_pet_profile`, `get_inactive_pets`, `get_doctor_free_slots`) проверять все required scopes до первого upstream вызова, без partial execution. — `done`
- 132.4 Синхронизировать `frontdesk` preset с slots workflow: добавить `analytics.read` либо явно изменить PRD/UI; предпочтительно добавить read-only scope. — `done`
- 132.5 Добавить preset × marketed tools matrix tests: каждый tool, обещанный preset'ом, должен иметь required scopes subset preset scopes. — `done`
- 132.6 Заменить inclusion-only preset tests на exact scope bundle assertions; добавить negative tests для unknown/whitespace preset, `clinical_staff` alias и malformed `ip_mask`. — `done`
- 132.7 Обновить `AssumptionLog.md` и PRD stage 130/132 по единому policy source of truth. — `done`

Acceptance: token without required tool scope is rejected before upstream calls; `frontdesk` can use intended slots workflow; `ClientPhone` requires `clients.read`; preset tests catch accidental extra/missing scopes.

## Этап 133. VM API datetime/list contract correctness (после Этапа 132) — `done`

Источник: `artifacts/review/2026-04-23-full-stage-130.md`, H3/M6.

Цель: убрать drift между MCP tool inputs, mock tests и реальным VM API contract для дат и list-query edge cases.

- 133.1 Добавить общий helper нормализации VM datetime: принимать ISO input при необходимости, но отправлять в VM `YYYY-MM-DD HH:MM:SS`; не принимать невалидные даты молча. — `done`
- 133.2 Применить helper к `create_admission`/`update_admission` (`admission_date`) и обновить contract tests: ISO-in → space-separated payload. — `done`
- 133.3 Применить helper к `create_hospitalization`/`update_hospitalization` (`date_in`/`date_out`) и обновить tests stage 122/123. — `done`
- 133.4 Добавить real API smoke/probe на devtr6 для одного безопасного datetime create/update сценария, если доступны `TEST_DOMAIN`/`TEST_API_KEY`. — `done` (skipped: env credentials отсутствуют)
- 133.5 Исправить `get_timesheets(date=...)` на overlap semantics для ночных смен: `begin_datetime < next_day` и `end_datetime > day_start`; добавить night-shift regression. — `done`
- 133.6 Проверить контракт `get_message_reports`: если `campaign` обязателен — сделать параметр required/локально валидировать non-empty; если API допускает all-campaign query — обновить docstring/tests. — `done`
- 133.7 Обновить `api-research-notes-ru.md` при подтверждении новых datetime/report деталей. — `done`

Acceptance: mock contract tests падают при возврате `T`-формата в VM payload; night shifts возвращаются в дневном timesheet query; `get_message_reports` не делает молчаливый invalid request.

## Этап 134. Reliability and observability hardening (после Этапа 133) — `done`

Источник: `artifacts/review/2026-04-23-full-stage-130.md`, M2-M5/M7.

Цель: закрыть эксплуатационные хвосты после stage 130: deterministic shutdown, audit integrity, correlation IDs и cold-cache herd protection.

- 134.1 Вызвать `shutdown_rate_limit_backend()` из `_graceful_shutdown()` с guarded warning pattern; добавить lifecycle test для Redis backend close path. — `done`
- 134.2 Перенести success audit log для token usage events на post-commit path либо разделить `attempted`/`committed`; добавить rollback regression. — `done`
- 134.3 Добавить `request_id`/`correlation_id` в token audit details/log extra, включая create/revoke/auth events. — `done`
- 134.4 В `_observed_custom_route()` логировать generic exceptions структурированно перед re-raise; сохранить HTTP metrics behavior. — `done`
- 134.5 Вернуть 413 oversized form response через response helper с `X-Request-ID`/`X-Correlation-ID`. — `done`
- 134.6 Логировать unauthorized `/metrics` requests и инкрементить auth/security failure metric. — `done`
- 134.7 Перевести startup abort logging на structured `RUNTIME_LOGGER.critical(event_name=\"startup_aborted\")`. — `done`
- 134.8 Добавить per-domain in-flight coalescing для `resolve_vetmanager_host()` cold-cache misses; regression: N parallel calls for one domain collapse to one billing request. — `done`
- 134.9 Расширить Prometheus exporter tests на `token_preset_issued_total` и `sanitizer_failures_total`. — `done`
- 134.10 Обновить `AssumptionLog.md` и observability runbook. — `done`

Acceptance: graceful shutdown закрывает Redis backend; audit log не заявляет committed event до commit; все security-critical web paths имеют correlation id/log signal; cold-cache host resolve не создаёт thundering herd.

## Этап 135. Technical docs drift cleanup after stage 130 (после Этапа 134) — `done`

Источник: `artifacts/review/2026-04-23-full-stage-130.md`, M8 и docs scout.

Цель: привести технические артефакты к фактическому stage 130+ runtime contract.

- 135.1 Обновить `artifacts/technical-requirements-vetmanager-mcp-ru.md`: current state до stage 130+, развести `pyproject.toml` (`fastmcp>=2.0.0`) и Docker runtime pin (`fastmcp>=3.1.0,<4`), preset-based issuance вместо default full-access для новых токенов. — `done`
- 135.2 Обновить scope matrix: `messaging.read` как legacy/неиспользуемый active preset scope, `messages/reports` через `analytics.read`, `messaging.write` для send tools. — `done`
- 135.3 Синхронизировать PRD/Roadmap формулировки depersonalization free-text policy: address redaction structural-only, без broad address heuristics в clinical free text. — `done`
- 135.4 Обновить README/security/operations docs, если stages 131-134 меняют user-visible preset/privacy/metrics behavior. — `done`
- 135.5 Зафиксировать docs cleanup в `AssumptionLog.md` и прогнать `scripts/review_workflow_check.sh 135`. — `done`

Acceptance: technical requirements больше не описывает stage 104 как current state; dependency docs явно различают `pyproject.toml` и Docker runtime pin; token issuance/scope docs совпадают с runtime and tests.

## Этап 136. Docs hotfix after stage 135 super-review (после Этапа 135) — `done`

Источник: `artifacts/review/2026-04-24-changed-stage-135.md`, confirmed high/medium findings F1-F6.

Цель: закрыть все high и medium findings stage 135 super-review без runtime changes.

- 136.1 F1 high: убрать противоречие в PRD stage 28 Acceptance Criteria про default full-access для новых токенов; явно отметить superseded stage 130+ preset-based issuance. — `done`
- 136.2 F2 high: исправить metric family в operations readiness на `vetmanager_auth_failures_total{source="metrics",reason="invalid_token"}` и выровнять соседние auth failure metric examples. — `done`
- 136.3 F3 medium: переписать sanitizer failure incident guidance: primary path через `vetmanager_sanitizer_failures_total`, request/correlation logs и observability runbook; `token_audit_log_committed` только supplemental. — `done`
- 136.4 F4 medium: заменить stale future-only scope wording в technical requirements на current token scope policy. — `done`
- 136.5 F5 medium: разделить observability metrics и audit/log events в technical requirements, чтобы `token_audit_log_committed` не был listed как metric. — `done`
- 136.6 F6 medium: расширить PRD stage 135 verification grep на все markdown docs / modified user-facing docs, включая README и SECURITY. — `done`
- 136.7 Зафиксировать review report, AssumptionLog и work log; прогнать workflow/docs/full checks и review gates. — `done`

Acceptance: все F1-F6 из super-review закрыты; `rg` по markdown не находит stale default-full-access/current-scope/metric-name drift; workflow-check stage 136 зелёный; full suite проходит.

## Этап 137. Token issuance security defaults and no-store HTML (после Этапа 136) — `done`

Источник: `artifacts/review/2026-04-24-full-stage-136.md`, F1-F2.

Цель: закрыть high findings по утечке one-time bearer token через HTML cache и небезопасным default'ам выпуска токена.

- 137.1 Создать PRD stage 137 и пройти PRD-review gates по workflow. — `done`
- 137.2 Добавить no-store/no-cache headers для authenticated HTML account/token pages; покрыть тестом raw-token response. — `done`
- 137.3 Перевести web issuance defaults на read-only + 30 days server-side, не полагаясь на placeholder. — `done`
- 137.4 Сделать full_access и wildcard IP явным opt-in через form confirmation; покрыть negative/positive tests. — `done`
- 137.5 Обновить UI copy/docs/tests под новые defaults без изменения legacy token compatibility. — `done`
- 137.6 Пройти full checks, audit, external diff review, commit/push и self-attestation. — `done`

## Этап 138. Rate limiting and deployment smoke reliability (после Этапа 137) — `done`

Источник: `artifacts/review/2026-04-24-full-stage-136.md`, F3-F4/F10/F20-F21.

Цель: закрыть Redis timeout/degradation, bearer distributed limit и token-aware smoke/docs drift.

- 138.1 Создать PRD stage 138 и пройти PRD-review gates по workflow. — `done`
- 138.2 Добавить bounded Redis socket/connect timeouts и operation timeout wrapper для rate-limit backend. — `done`
- 138.3 Добавить metric/health signal для Redis rate-limit degradation. — `done`
- 138.4 Перевести bearer runtime limiter на shared RateLimitBackend или явно require Redis для multi-worker production. — `done`
- 138.5 Исправить `scripts/post_deploy_smoke_checks.sh` на METRICS_AUTH_TOKEN-aware `/metrics` probe. — `done`
- 138.6 Синхронизировать README/security threat model по web Redis backend vs bearer limiter. — `done`
- 138.7 Пройти checks, audit, external diff review, commit/push и self-attestation. — `done`

## Этап 139. Async auth/session and breaker correctness (после Этапа 138) — `done`

Источник: `artifacts/review/2026-04-24-full-stage-136.md`, F5-F6/F15/F17-F18.

Цель: закрыть concurrency/cancellation/data-race findings.

- 139.1 Создать PRD stage 139 и пройти PRD-review gates по workflow. — `done`
- 139.2 Исправить login/password prepare coalescing key и cancellation shielding. — `done`
- 139.3 Исправить breaker denial accounting на retry-time check. — `done`
- 139.4 Сделать TokenUsageStat insert/increment atomic или безопасно serialized. — `done`
- 139.5 Исправить `_gather_bounded` sibling cancellation cleanup. — `done`
- 139.6 Убрать over-fetch в inactive helpers при малом remaining limit. — `done`
- 139.7 Пройти checks, audit, external diff review, commit/push и self-attestation. — `done`

## Этап 140. VM API contract and pagination correctness (после Этапа 139) — `done`

Источник: `artifacts/review/2026-04-24-full-stage-136.md`, F7-F8/F11-F14/F16.

Цель: закрыть API contract drift и silent truncation в tools.

- 140.1 Создать PRD stage 140 и пройти PRD-review gates по workflow. — `done`
- 140.2 Убрать или feature-gate `create_payment` согласно CRUD permissions. — `done`
- 140.3 Перевести подтверждённые top-level list params на filter[] или задокументировать verified special cases. — `done`
- 140.4 Добавить pagination/truncated semantics для `get_vaccinations`, `get_daily_schedule`, `get_medical_cards_by_client_id`. — `done`
- 140.5 Нормализовать `create_timesheet` datetime payload. — `done`
- 140.6 Обновить tests/API notes/docs. — `done`
- 140.7 Пройти checks, audit, external diff review, commit/push и self-attestation. — `done`

## Этап 141. Auth observability and startup signals (после Этапа 140) — `done`

Источник: `artifacts/review/2026-04-24-full-stage-136.md`, F9/F19/F22.

Цель: закрыть auth audit/log parity и runbook/startup observability drift.

- 141.1 Создать PRD stage 141 и пройти PRD-review gates по workflow. — `done`
- 141.2 Добавить structured security/audit signals для missing/invalid/disabled bearer paths. — `done`
- 141.3 Унифицировать startup phase failure logging. — `done`
- 141.4 Исправить observability runbook для metrics auth и upstream 4xx/5xx semantics. — `done`
- 141.5 Пройти checks, audit, external diff review, commit/push и self-attestation. — `done`

## Этап 142. Packaging and LLM-client UX cleanup (после Этапа 141) — `done`

Источник: `artifacts/review/2026-04-24-full-stage-136.md`, F23-F24.

Цель: закрыть packaging metadata drift и late-denial UX для scoped tokens.

- 142.1 Создать PRD stage 142 и пройти PRD-review gates по workflow. — `done`
- 142.2 Принять и реализовать packaging stance: source/Docker-only или полный wheel package set. — `done`
- 142.3 Выровнять FastMCP dependency bounds между pyproject и Docker. — `done`
- 142.4 Улучшить scope denial/prompt UX: missing scopes / allowed presets / preset-aware hints. — `done`
- 142.5 Пройти checks, audit, external diff review, commit/push и self-attestation. — `done`

## Этап 143. Payment date filters and revenue prompt hotfix (после Этапа 142) — `done`

Источник: обращение пользователя 2026-04-24: агент на запрос «посчитать выручку за март 2026 года» получил платежи за декабрь 2015, потому что `get_payments` не имеет `date_from`/`date_to`, а prompt `daily_revenue` вызывает payments без date filter.

Цель: сделать расчёт кассовой выручки за период корректным и не вводить LLM-клиента в заблуждение старыми payment records.

- 143.1 Создать PRD stage 143 и пройти PRD-review gates по workflow. — `done`
- 143.2 Добавить `date_from`/`date_to` в `get_payments` через `filter[]` по `create_date`; покрыть relative/absolute date tests. — `done`
- 143.3 Уточнить `daily_revenue` prompt: для периода использовать dated payments или invoices явно, не вызывать `get_payments` без date filter. — `done`
- 143.4 Добавить regression tests на запрос выручки за март 2026: платежи не должны уходить без `create_date` filter. — `done`
- 143.5 Обновить docs/API notes при необходимости и пройти checks, audit, external diff review, commit/push, self-attestation. — `done`

## Этап 144. Revenue filters and summary tool (после Этапа 143) — `done`

Источник: обсуждение 2026-04-24 после Stage 143. Для корректной выручки недостаточно date filters: платежи и счета нужно фильтровать по workflow status, счета — по `paid_amount`, а финансовый период по проведённым счетам должен опираться на `invoice_date`, не на `create_date`.

Цель: дать LLM безопасный путь для ответов вроде «выручка за март 2026» через строгие filters и отдельный revenue summary tool, чтобы не смешивать начислено, оплачено по счетам и фактически полученные платежи.

- 144.1 Создать PRD stage 144 и пройти PRD-review gates по workflow. — `done`
- 144.2 Добавить `status` filters в `get_payments` (`exec/save/deleted`) и `get_invoices` (`exec/save/deleted/closed/archived`) с enum validation. — `done`
- 144.3 Добавить invoice financial date filters по `invoice_date` и оставить `create_date` semantics явно задокументированными. — `done`
- 144.4 Добавить invoice amount filters: `paid_amount_min/max` и `amount_min/max` с decimal-safe validation. — `done`
- 144.5 Добавить `get_revenue_summary(date_from, date_to, mode=received|invoiced|paid_by_executed_invoices, include_breakdown=true)` с half-open date windows, автопагинацией, cap, decimal-string totals и `truncated` metadata. — `done`
- 144.6 Обновить revenue prompts: предпочитать `get_revenue_summary`, default `received` для cash revenue, различать invoiced / paid_by_executed_invoices и не агрегировать сырые payments/invoices без статусов. — `done`
- 144.7 Покрыть regressions: статусы, `invoice_date`, `paid_amount`, summary totals, truncation metadata, prompt contract. — `done`
- 144.8 Пройти checks, audit, Spark-review, external diff review attempt, commit/push, self-attestation. — `done`

## Этап 145. Real e2e suite reliability (после Этапа 144) — `done`

Источник: локальный запуск `docker compose --env-file .env --profile test run --rm test python scripts/run_opt_in_real_test_suite.py` после Stage 144: credentials в `.env` подхватываются, real API отвечает 200, но opt-in suite падает на warning policy из-за незакрытых async transports/shared `httpx.AsyncClient`.

Цель: сделать opt-in real contour зелёным и сохранить зелёный GitHub Actions status.

- 145.1 Создать PRD stage 145 и зафиксировать problem statement. — `done`
- 145.2 Исправить real-suite event loop/client cleanup без отключения warning policy. — `done`
- 145.3 Проверить targeted real tests и полный opt-in real contour с `.env`. — `done`
- 145.4 Пройти default Docker suite, audit, commit/push и проверить GitHub Actions. — `done`

## Этап 146. Landing MCP onboarding for non-technical clinics (после Этапа 145) — `done`

Источник: обсуждение 2026-04-24. Аудитория лендинга — ветеринарные клиники и пользователи без программирования; им нужно понять пользу MCP и подключить Vetmanager MCP через Codex/Claude/Cursor/Manus или другой MCP-совместимый агент без системных промптов и лишней технической терминологии.

Цель: добавить на лендинг понятную секцию подключения ИИ-агента к Vetmanager за 5 минут: объяснить MCP как мост, показать ценность на клинических примерах, дать copy-ready команды агентам, подсказать куда вставить ключ доступа/Bearer token и как проверить подключение.

Принятые UX/content решения:

- В основном тексте использовать клиентский заголовок: «Подключите ИИ-агента к вашему Vetmanager за 5 минут».
- MCP объяснять как «мост между ИИ-агентом и Vetmanager», без JSON-RPC/stdio/http/protocol details.
- Перед инструкцией показать payoff: примеры вопросов вроде «Какая выручка была за март?», «Покажи записи врача на завтра», «Найди клиента по телефону», «Какие счета оплачены частично?», «Кому из пациентов пора на прививку?».
- Системные промпты не добавлять: Codex/Claude/Cursor/Manus можно попросить настроить MCP самостоятельно.
- В командах агентам писать: «Ключ доступа / Bearer token я вставлю сам, но покажи путь к файлу или настройке, куда его нужно вставить».
- В основном UI говорить «ключ доступа», а `Bearer token` оставить как уточнение/tooltip.
- Уточнить, что Vetmanager MCP универсален: примеры даны для Codex, Claude, Cursor, Manus, но подключить можно любой MCP-совместимый агент.
- Codex пометить как «Рекомендуем для старта», при этом не привязывать продукт только к Codex.
- Добавить fallback рядом с командой, не только в FAQ: «Если агент не открыл файл настроек» с раскрытием ручных путей/настроек по агентам.
- Добавить заметку, что настройку удобнее делать с компьютера.
- Добавить privacy note: ключ доступа не вставляется в чат, хранится в настройках агента/на компьютере пользователя.

План визуальной структуры:

- 146.1 Создать PRD stage 146: scope лендинга, целевая аудитория, тексты, визуальная структура, acceptance criteria. — `done`
- 146.2 Спроектировать hero секции: заголовок, подзаголовок и схема «Вы задаёте вопрос → ИИ-агент → MCP-мост → Ваш Vetmanager → Ответ по данным клиники». — `done`
- 146.3 Добавить payoff-блок с клиническими примерами до инструкции подключения. — `done`
- 146.4 Добавить блок «Подключение в 3 шага»: выбрать агента, отправить команду настройки, вставить ключ доступа и перезапустить сессию. — `done`
- 146.5 Реализовать вкладки Codex / Claude / Cursor / Manus / Другой агент с copy-ready командами и кнопкой «Скопировать» с подтверждением. — `done`
- 146.6 Добавить fallback «Если агент не открыл файл настроек» с ручными путями/настройками для каждого агента. — `done`
- 146.7 Добавить блок примеров задач по ролям: администратор, врач, руководитель клиники. — `done`
- 146.8 Добавить видимый блок «Частые ошибки»: агент не видит Vetmanager, 401/ключ не подошёл, некуда вставить ключ, инструменты не появились, не перезапустили сессию. — `done`
- 146.9 Проверить responsive layout, доступность copy controls, отсутствие технического жаргона в основном тексте и отсутствие требований вставлять ключ в чат. — `done`
- 146.10 Пройти checks, audit, review gates, commit/push и проверить GitHub Actions/деплой. — `done`

## Этап 147. Prod deploy heredoc stdin hotfix (после Этапа 146) — `done`

Источник: проверка после deploy 2026-04-25. GitHub Actions `Deploy Prod` завершался success, но публичный лендинг продолжал отдавать старый HTML без `#mcp-agent-instructions`. Логи deploy показывали остановку после `compose run --rm mcp alembic upgrade head` без `Starting MCP service`, health check и smoke checks.

Цель: исправить deploy script так, чтобы migration container не читал остаток SSH heredoc из stdin и deploy всегда доходил до recreate MCP service и smoke checks.

- 147.1 Создать PRD stage 147 и зафиксировать причину старого лендинга. — `done`
- 147.2 Исправить `scripts/deploy_server.sh`: запускать миграции через `compose run -T --rm mcp alembic upgrade head </dev/null`. — `done`
- 147.3 Добавить regression test на `-T`, restart MCP и post-deploy smoke checks. — `done`
- 147.4 Пройти targeted/full checks, review gates, commit/push, проверить GitHub Actions/деплой и live HTML. — `done`

## Этап 148. Landing visual redesign (после Этапа 147) — `done`

Источник: ревью лендинга 2026-04-25 на `vetmanager-mcp.vromanichev.ru` через Playwright (`prod-desktop-full.png`, `prod-mobile-full.png`). Stage 146 закрыл контентный gap (MCP onboarding, copy-ready команды для Codex/Claude/Cursor/Manus), но визуал не соответствует продукту:

- тёплая «крафтовая» палитра (cream + ржавый orange + bg grid-paper) не считывается как clinical-tech B2B-сервис;
- hero перегружен: h1 на 4 строки + три «stat»-карточки справа (это features, а не статистика) + lede + два mini-приписки → primary CTA выпадает за above-the-fold на 1366×768;
- bug: MCP tab panels рендерятся всеми пятью открытыми (JS init после render);
- технический блок и FAQ навалены одной кучей с promo-копи;
- два хвостовых CTA дублируют друг друга подряд;
- мобильный first-screen занят h1 на 7 строк без CTA;
- broken privacy link `href="#"` в футере;
- нет иконок ни в одной секции.

Цель: полный визуальный редизайн при сохранении контента Stage 146, новая палитра clinical-tech (направление A), hero с mock-chat и реальными бизнес-цифрами, CTA above fold, исправленный tab init, progressive disclosure, унифицированная card system с inline SVG иконками, mobile-first.

Сторонние ограничения:

- Контент Stage 146 трогаем минимально (тесты `test_landing_page.py` зависят от русских строк).
- Сервинг не меняется: HTML рендерится из `landing_page.py` как inline string. Можно расщепить на helper-функции, без template engine.
- `SITE_BASE_URL` / `MCP_PATH` validation остаётся.
- Никаких runtime-зависимостей и CDN-шрифтов: system stack или inline.
- Privacy link удалить (отдельная страница вне scope).

Дизайн-решения (направление A, clinical-tech):

- Палитра: ink-blue primary `#1e3a4d`, warm-grey background `#f5f5f0`, accent orange `#bb4d24` только для primary CTA и важных индикаторов.
- Типографика: sans-serif (Inter / system-ui), serif только для display h1 hero.
- Hero: mock-chat illustration (inline SVG) с реальным примером — «Какая выручка за март 2026?» → таблица с цифрами; CTA above fold на 1366×768.
- MCP tabs: panels `hidden` в HTML по умолчанию, JS только переключает.
- Cards: единая система с inline SVG icons (Lucide-style 24×24).
- Tech блок и FAQ — `<details>` collapsed by default.
- Footer-CTA: один блок вместо двух.
- Mobile: sticky compact CTA, drawer-nav, hero h1 ≤4 строк на 390 viewport.

Workflow allowance (по согласованию с пользователем 2026-04-25): можно отклониться от per-substage Core Loop ради единого визуального переписывания, но обязательно — починка тестов перед push, ревью сторонней моделью на финальный committed diff с устранением адекватных findings, локальная визуальная проверка в браузере перед push.

- 148.1 Создать PRD stage 148 через skill `frontend-design`: clinical-tech tokens, mock-chat composition, structural outline, acceptance criteria. — `done`
- 148.2 Изучить artifacts (PRD product, technical-requirements, Stage 146 PRD, скриншоты prod) и обновить PRD проверенными ограничениями. — `done`
- 148.3 PRD-review gates (внутренний + simplicity eval + ревью сторонней моделью, бюджет 2). — `done`
- 148a Foundation: design tokens, расщепление `landing_page.py` на helper-функции, новая base CSS. — `done`
- 148b Top-of-page: topbar v2 + hero v2 с mock-chat SVG (реальные цифры выручки), удаление grid-paper. — `done`
- 148c MCP onboarding redesign + tab init bug fix (panels hidden by default in HTML). — `done`
- 148d Mid-section panels с unified card-grid и inline SVG icons. — `done`
- 148e Tech block + FAQ + footer + tail-CTA cleanup, удаление broken privacy link. — `done`
- 148f Mobile + a11y + motion + visual QA (Playwright snapshots 360/768/1440). — `done`
- 148.4 Починить тесты под новую структуру, запустить полный test suite зелёным. — `done`
- 148.5 Финальное ревью сторонней моделью на committed diff, устранить адекватные findings (бюджет 2). — `done`
- 148.6 Локально открыть лендинг в браузере (Playwright + http server) на 390/768/1440 — убедиться, что вёрстка не плывёт. — `done`
- 148.7 Commit + push + GitHub Actions Deploy Prod + smoke checks (`/healthz`, `/`, `/readyz`, MCP onboarding section). — `done`
- 148.8 AssumptionLog запись + self-attestation. — `done`

## Этап 149. Agent feedback loop + DB-backed verified KB — `done`

Источник: обсуждение 2026-04-25 и `private-agent-workspace/workspace/2026-04-25/vetmanager-mcp-feedback-tool.md`. Первичная идея JSONL/локальной KB отклонена: source of truth должен быть в существующем storage layer (SQLAlchemy + Alembic, Postgres prod, SQLite local fallback).

Цель: замкнуть цикл «агент заметил проблему → сервер сохранил структурированный feedback → offline agent-triage помогает разобрать и подготовить задачу/PRD → runtime детерминированно подсказывает агентам проверенные workaround-и для известных саморешаемых проблем». Автоисправлений кода нет; runtime не использует LLM для генерации советов.

- 149.1 Создать PRD stage 149: DB schema, deterministic known-issue matching, privacy/redaction, rate limits, no-autofix boundary. — `done`
- 149.2 Добавить Alembic migration + SQLAlchemy models: `agent_feedback_reports`, `known_issues`; `known_issue_match_events` отложен отдельно, см. Stage 151. — `done`
- 149.3 Реализовать service layer: create report, normalize/fingerprint, dedup/link report, lookup verified known issue, increment counters. — `done`
- 149.4 Добавить MCP tool `report_problem` с безопасной схемой входа и response `{feedback_id, known_issue?}`. — `done`
- 149.5 Добавить deterministic known-issue injection в tool error middleware без LLM: только `known_issues.status=workaround_available` и проверенные `match_rules_json`. — `done`
- 149.6 Добавить offline triage CLI/script: list/group feedback, export markdown evidence, promote verified workaround, mark fixed/wontfix, retention cleanup. — `done`
- 149.7 Добавить rate limiting и privacy controls: per account/token caps, auto-event cap, payload redaction, no raw Vetmanager secrets/business dumps. — `done`
- 149.8 Покрыть tests: models/migration, fingerprint, report tool, verified KB lookup, middleware injection, rate limits, redaction. — `done`
- 149.9 Пройти full checks, review gates, commit/push/deploy и self-attestation. — `done` — (ревизия 12.09.2026: статус `stop` протух — код выкачен, `report_problem` и known-issue injection подтверждены на production этапом 157.5 и живут в 283/305/317.) Историческая запись на момент остановки — code/review/CI закрыты: targeted Stage 149 + migrations `21 passed`, full Docker suite `937 passed, 57 deselected`, финальный Spark sanity review `[]`, GitHub `Tests` зелёный. Prod deploy заблокирован внешней SSH/host нестабильностью: `Deploy Prod` падает на `ssh-keyscan`/rsync/SSH timeout, публичный `/healthz` стал нестабилен.

## Этап 150. Agent feedback PII guardrails — `done`

Источник: обсуждение 2026-04-26 после Stage 149. Цель: простым способом снизить риск попадания персональных данных в `agent_feedback_reports`, не добавляя runtime LLM/NER и не блокируя полезный feedback.

Не используем heuristic «плотность кириллицы»: русские bug reports сами по себе кириллические, поэтому такой сигнал даст много false positives.

- 150.1 Создать PRD stage 150: инструкция агентам «описывай форму проблемы, не данные», deterministic redaction, `possible_pii` operator flag, no hard reject, `known_issue_match_events` явно переотложен. — `done`
- 150.2 Пройти PRD workflow gates по Core Loop: Spark-review перед PRD-review, PRD-review, Spark-review перед сторонним PRD-review, стороннее PRD-review, simplicity pass; если simplicity меняет PRD — повторить PRD-review gates в пределах бюджета. — `done`
- 150.3 Обновить FastMCP instructions и `report_problem` description с placeholders `<client>`, `<owner>`, `<patient>`, `<phone>`, `<address>` и примерами before/after. — `done`
- 150.4 Усилить feedback sanitizer для очевидных PII/secrets в свободном тексте: email/phone/secrets уже покрыты, добавить контекстные ФИО/инициалы/кличка/адрес вокруг client/owner/patient/pet keys и русских аналогов. — `done`
- 150.5 Добавить минимальный `possible_pii`/privacy flag в storage + triage/export, чтобы оператор видел риск, но report сохранялся после redaction. — `done`
- 150.6 Покрыть tests: instructions/description, sanitizer redaction, persisted redacted text + flag, migration, triage/export visibility. — `done`
- 150.7 Пройти full checks, audit/refactor при необходимости, commit, Spark committed-diff review, стороннее committed-diff review, push, self-attestation, обновить Roadmap/AssumptionLog. — `done`

## Этап 151. Known issue match analytics events — `done`

Источник: Stage 149 отложил `known_issue_match_events`; Stage 150 сознательно не включает этот storage analytics scope, чтобы остаться узким privacy-hardening этапом.

- 151.1 Создать PRD для `known_issue_match_events`: schema, privacy-safe fields, retention, operator analytics, acceptance criteria. — `done`
- 151.2 Добавить Alembic migration + SQLAlchemy model для privacy-safe match events. — `done`
- 151.3 Интегрировать write path из known-issue lookup/middleware без raw error payload (3 call sites: augment_tool_error own session, create_feedback_report shared session, write_auto_feedback_event separate sub-transaction перед dedup). — `done`
- 151.4 Добавить triage/analytics view (`match-events-stats`) и retention cleanup (`match-events-cleanup`). — `done`
- 151.5 Покрыть tests: migration round-trip, schema whitelist (no raw text), write path для всех 3 sources, dedup-survival для auto, atomic для report, best-effort для injection, retention boundary, analytics output. — `done`
- 151.6 Пройти full checks, review gates (Sonnet PRD/diff unlimited, Codex gpt-5.5 1/1 PRD + 1/1 diff), commit/push, AssumptionLog. — `done`

## Этап 152. Prod deploy pepper secret hardening — `done`

Источник: super-review `artifacts/review/2026-04-26-changed-stage-150-prod.md` по Stage 150 prod deploy. Подтверждены Claude Opus arbitration: 1 high + 2 medium findings вокруг `FEEDBACK_FINGERPRINT_PEPPER`.

Цель: довести production secret contract для feedback fingerprints до безопасного и документированного состояния во всех deploy paths.

- 152.1 Создать PRD stage 152: безопасный transport `FEEDBACK_FINGERPRINT_PEPPER`, единый deploy contract, docs/tests/deploy acceptance criteria. — `done`
- 152.2 Исправить `scripts/deploy_server.sh`: не передавать pepper через argv в remote `bash -s`, не использовать metachar-unsafe `sed`; обновлять remote `.env` через stdin/temp `0600` + quoting-safe writer. — `done`
- 152.3 Исправить `scripts/sync_and_deploy_server.sh`: прокидывать pepper тем же безопасным способом и не расходиться с GitHub Actions deploy path. — `done`
- 152.4 Обновить README/deploy docs: добавить `FEEDBACK_FINGERPRINT_PEPPER` в required GitHub Secrets и rsync+deploy instructions; указать production/PostgreSQL обязательность и rotation/redeploy note. — `done`
- 152.5 Добавить regression tests для deploy scripts: secret не передаётся как positional argv, `.env` writer выдерживает `&`, `|`, `\`, `/`, newline-safe policy, rsync path forwards pepper contract. — `done`
- 152.6 Пройти full checks, Spark committed-diff review, стороннее committed-diff review, commit/push/deploy, prod `/healthz`, обновить AssumptionLog. — `done`

## Этап 153. Review-followup hardening (Kimi 2026-04-30) — `done`

Источник: super-review `artifacts/review/2026-04-30-changed-stage-150-152.md` (Kimi). Адекватные findings, не покрытые отдельными этапами: F1 (deploy_server.sh eval RCE), F4/F5 (`agent_feedback_service.report_count` lost-update), F13 (match_rules `contains_any/all` с `str(set)` false-positive), F14 (`build_error_fingerprint_hash` `any([...])` теряет `http_status=0`), F15 (`/readyz` без `asyncio.wait_for`), F23 (`deploy-prod.yml` deploy step без `timeout-minutes`).

Цель: одним compact-этапом закрыть мелкие реальные дефекты из ревью, не плодя отдельные стадии под каждую правку. Архитектурные findings (F6-F12) — не сюда; запланируем отдельным этапом, если возьмёмся.

- 153.1 Создать PRD stage 153 со списком фиксов и acceptance per finding. — `done`
- 153.2 F1: заменить `eval "$(grep ... .env)"` на whitelist grep+cut для POSTGRES_USER/DB; audit-extended на `backup_daily_cron.sh` + `rollback_db.sh`. — `done`
- 153.3 F13: заменить `str(actual or "")` на collection-aware compare для `contains_any/all` (set/frozenset/list/tuple); legacy str-substring path сохранён. — `done`
- 153.4 F14: заменить `any([...])` на explicit `is not None` checks по полям в `build_error_fingerprint_hash`. — `done`
- 153.5 F15: обернуть `/readyz` в `asyncio.wait_for(check_storage_readiness(), timeout=3.0)` + 503 с reason=storage_check_timeout; CancelledError пробрасывается. — `done`
- 153.6 F4/F5: атомарный `update(KnownIssue).values(...).execution_options(synchronize_session=False)` вместо read-modify-write. — `done`
- 153.7 F23: `timeout-minutes: 10` на deploy step в `.github/workflows/deploy-prod.yml`. — `done`
- 153.8 Tests: regression-тесты на whitelist .env, collection-aware match_rules, fingerprint с `http_status=0`, readiness timeout, atomic report_count (PG-only concurrent skip). — `done`
- 153.9 Full checks, ревью сторонней моделью на committed diff (Sonnet code-review applied 1 medium + 3 nit; Codex gpt-5.5 1/2 budget — push approved), commit/push, AssumptionLog, self-attestation. — `done`

## Этап 154. Token expiry pre-notification — `done`

Источник: prod-метрика 2026-05-02 `expiring in 7d: 2` для топ-аккаунтов; нет ни in-app, ни email уведомлений; молчаливый expiry превратит активный аккаунт в `dead` без шанса на retention.

Цель: дать аккаунтам и оператору заранее видеть приближающийся token expiry и предпринять rotation до факта.

- 154.1 Создать PRD stage 154: scope (которые токены, какие каналы, какие пороги), out-of-scope (auto-rotation), privacy (не палить email в metric labels). — `done`
- 154.2 Reference artifacts review (technical-requirements, observability-runbook), уточнение PRD. — `done`
- 154.3 PRD-review + ревью сторонней моделью + simplicity eval. — `done` (Sonnet 8 findings + Spark 9 + claude-proxy `-p` 1/1 PRD budget = "no blockers"; simplicity rewrite: dedup через 3 distinct event_types вместо LIKE-substring).
- 154.4 Реализация per-threshold business event (`token_expiry_warning_{1,7,14}d`) + структурный лог + token_usage_logs row за 14/7/1 день. — `done`
- 154.5 Email/owner-chat notifier явно out-of-scope: канала в проекте нет; operator runbook stub в PRD (query из token_usage_logs) для будущего этапа. — `done`
- 154.6 Tests: 17 targeted (boundary 7.0d/7.000001d, selection rule days=5 → emit 7 not 1, dedup repeat scan = +0, revoked/expired/disabled/no-expiry/30d-out skip, per-threshold counter snapshot, privacy whitelist). — `done`
- 154.7 Full checks (998 passed), ревью сторонней моделью на diff (Sonnet + claude-proxy 1/1 budget), commit/push, AssumptionLog, self-attestation. — `done`

## Этап 155. IP mask UX & restrictive default — `done`

Источник: prod 2026-05-02 `token_auth_failed_ip_denied: 7 за 7d` (реальные denied-события) + Kimi F21 (`ServiceBearerToken.get_allowed_ip_mask` дефолт `*.*.*.*` оставляет токен открытым при забытом mask).

Цель: убрать «забыл mask = открытый токен» по умолчанию, дать оператору наблюдаемость над denied-событиями и runbook на легитимный rotate IP. **Решение по legacy**: backfill всех существующих NULL-mask токенов на explicit `*.*.*.*` одной миграцией; после этого `allowed_ip_mask` всегда NOT NULL и `get_allowed_ip_mask()` плюс прочая «NULL → wildcard» логика **удаляется как dead-code** (никаких legacy-флагов / dual-API поддержки).

- 155.1 PRD stage 155 — backfill NULL → `*.*.*.*` + ALTER NOT NULL, удаление `get_allowed_ip_mask`, обязательный `ip_mask` в service signature, расширение ip_denied audit log с masked email + last-segment + expected_mask. — `done`
- 155.2 Reference artifacts review + PRD-review + ревью сторонней моделью + simplicity eval. — `done` (Sonnet 7 + Spark 10 findings + Codex gpt-5.5 1/1 PRD: "no blockers").
- 155.3 Migration `20260503_000013_allowed_ip_mask_not_null.py` (batch_alter_table, SQLite-compatible) + dropped `get_allowed_ip_mask` + 3 prod call sites + 4 test callers (`test_token_scopes.py` ×3, `test_web_auth.py` ×1) переписаны на прямой `token.allowed_ip_mask`. — `done`
- 155.4 `auth/bearer.build_ip_denied_audit_details` payload расширен `account_email_masked` + `client_ip_last_segment` + `expected_mask`; helpers `mask_email`/`extract_client_ip_tail` вынесены в новый `privacy_utils.py` (shared между `auth/bearer.py` и `scripts/product_metrics_report.py`). Wildcard token issuance emit'ит `RUNTIME_LOGGER.warning("token_created_with_wildcard_ip", ...)`. — `done`
- 155.5 Operator runbook `artifacts/runbook-operator-ip-mask.md`: SELECT mask, UPDATE mask after legitimate IP change, query denied events, when to issue wildcard, anti-patterns. — `done`
- 155.6 Tests: 16 targeted (model schema NOT NULL + helper removal, migration round-trip backfill, service explicit ip_mask TypeError, wildcard persisted explicitly, privacy_utils helpers, ip_denied audit payload privacy, wildcard create warning, runbook exists). — `done`
- 155.7 Full checks (1014 passed), ревью сторонней моделью на diff (Sonnet + Codex 1/2 + Codex 2/2 если substantial), commit/push, AssumptionLog, self-attestation. — `done`

## Этап 156. Activation telemetry & no-traffic alert — `done`

Источник: prod 2026-05-02 `0 requests за 7d` при `4467 за 30d` — drop-off от топ-аккаунта прошёл бесшумно; observability построен на ошибках, а не на отсутствии успехов.

Цель: научить систему сигналить «active token есть, requests за N часов нет» вместо ожидания, что drop-off заметят вручную.

- 156.1 PRD stage 156: scope (per-account `last_request_at`, threshold, синтетический probe — да/нет), out-of-scope (auto-remediation). — `done`
- 156.2 Reference artifacts + PRD-review + ревью сторонней моделью + simplicity eval. — `done` (Spark PRD: 1 accepted medium, repeat `[]`; Claude Opus PRD 2/2 budget: accepted 5 medium; final external budget exhausted after fixes).
- 156.3 Metric `account_last_request_age_hours{account_id}` + структурный лог `account_traffic_silent` при пересечении threshold (24h/72h). — `done` (`vetmanager_account_last_request_age_hours{account_id}` + process-local warning dedup).
- 156.4 Опциональный synthetic probe от runner (cron, hits `/healthz` + `/readyz` + один read-only tool dry-run) — обсудить нужность в PRD. — `done` (отложен: passive telemetry first; synthetic probe out-of-scope).
- 156.5 Tests: метрика обновляется на каждом запросе, alert порог честный, revoked-аккаунт не шумит, dead-аккаунт не шумит. — `done` (9 targeted Stage 156 tests; full default suite `1023 passed, 1 skipped, 57 deselected`).
- 156.6 Full checks, ревью сторонней моделью на diff, commit/push, AssumptionLog, self-attestation. — `done`

## Этап 157. Feedback write-path verification + KB seed bootstrap — `done`

Источник: prod 2026-05-02 `agent_feedback_reports: 0 rows` и `known_issues: 0 rows` при `4467 requests за 30d`. Возможны два варианта: (а) auto-event write-path тихо не пишет; (б) пишет, но 0 значимых ошибок было реально. KB пуст → middleware injection (Stage 149.5) бесполезен.

Цель: подтвердить корректность write-path синтетическим триггером и заполнить KB минимальным seed'ом из накопленных API-quirks (`api-research-notes-ru.md`), чтобы deterministic injection начал давать value.

- 157.1 PRD stage 157: scope (verification + seed размер 5-10), формат seed-фикстур, out-of-scope (LLM-suggestion, авто-naturalization из reports). — `done`
- 157.2 Reference artifacts (`api-research-notes-ru.md`, `api_entity_reference-ru.md`) + PRD-review + ревью сторонней моделью + simplicity eval. — `done` (Spark PRD: 3 accepted findings + repeat `[]`; Claude Opus PRD 2/2 budget: 7 accepted findings; final Spark sanity accepted 2 medium).
- 157.3 Diagnostic: воспроизвести `write_auto_feedback_event` в prod через `docker exec mcp python -c ...`, убедиться что row появляется; зафиксировать в AssumptionLog либо «work as designed», либо bug + fix subtask. — `done` (prod `account_id=3`, `bearer_token_id=8`; `diagnostic-auto-event` returned `event_created=True report_created=True elapsed_ms=54.59`; synthetic rows cleaned after verification).
- 157.4 Создать seed-фикстуру `scripts/seed_known_issues.py` (idempotent, can rerun) + 5-10 issues из known API quirks (camelCase quirks, 4xx semantics, datetime drift). — `done` (6 seed issues; stable `[seed:{slug}]` marker; duplicate guard).
- 157.5 Применить seed на prod через safe deploy-step (или manual `docker exec`), верифицировать через `report_problem` что injection срабатывает на matching incident. — `done` (prod seed apply created 6 rows; rerun dry-run `unchanged=6`; seeded `create_admission` incident matched `[seed:admission-create-date-field]` playbook).
- 157.6 Tests: seed-script idempotency, валидность `match_rules_json`/`agent_playbook_json`, injection middleware подбирает seed-issue по fingerprint. — `done` (10 targeted Stage 157 tests; feedback regression subset `57 passed, 1 skipped`; full suite `1033 passed, 1 skipped, 57 deselected`).
- 157.7 Full checks, ревью сторонней моделью на diff, commit/push, AssumptionLog, self-attestation. — `done` (Spark committed-diff `[]`; Claude Opus accepted 3 medium, fixed before amend).

## Этап 158. Account hygiene — archive zombie test accounts — `done`

Источник: prod 2026-05-02 — 3 из 7 accounts dead (`pr***@ex***.com` ×2, `ip***@ex***.com`), все registered 2026-04-01, без single request, без active connection. Засоряют top-N и dead-list, искажают метрики adoption.

Цель: ввести soft-archive для zombie accounts (no requests + no active connection >30d) с возможностью восстановления, исключить их из product-metrics по умолчанию.

- 158.1 PRD stage 158: scope (criteria для zombie, soft vs hard delete, restore path), privacy (не удалять audit trail). — `done`
- 158.2 Reference artifacts + PRD-review + ревью сторонней моделью + simplicity eval. — `done` (Spark PRD accepted 4 findings across focused passes; Claude Opus PRD 2/2 budget accepted 11 findings; final Spark sanity `[]`).
- 158.3 Migration: добавить `archived_at` в `accounts` (или статус), не ломая FK на токены. — `done` (`accounts.archived_at` + `ix_accounts_archived_at`; no status/CHECK change).
- 158.4 CLI/script `scripts/archive_zombie_accounts.py --dry-run/--apply` с criteria из PRD. — `done` (archive + restore, no email/domain/token output, guarded apply re-evaluates criteria).
- 158.5 Обновить `product_metrics_report.py`: исключать archived из total/dead/top-N (или показать отдельной строкой `archived: N`). — `done` (account/adoption/top-N exclude archived; token/request/failure counters remain global; `accounts.archived` added).
- 158.6 Tests: criteria correctness, restore path, dry-run idempotent, FK integrity. — `done` (targeted Stage 158 + migration/product-metrics regression; full suite passed).
- 158.7 Full checks, ревью сторонней моделью на diff, commit/push, AssumptionLog, self-attestation. — `done`

## Этап 159. Feedback metrics in product report — `done`

Источник: пользовательская задача 2026-05-15 — «Добавь feedback в метрики, коммит, пуш, деплой и покажи отчет».

Цель: расширить ad-hoc `scripts/product_metrics_report.py`, чтобы один product metrics report показывал состояние feedback loop без отдельного triage CLI запуска.

- 159.1 Создать PRD stage 159: feedback report counters, known-issue match events, privacy boundary, output schema. — `done`
- 159.2 Reference artifacts + PRD-review + ревью сторонней моделью + simplicity eval. — `done` (Spark PRD accepted 3 medium, Claude Opus PRD accepted 11 medium/high across 2 passes; final Spark sanity `[]`).
- 159.3 Добавить feedback-блок в `collect_metrics()`, Markdown и JSON output. — `done`
- 159.4 Tests: collect/format/json/no raw text regression. — `done` (targeted `17 passed`, feedback regression `45 passed`, full suite `1042 passed, 1 skipped, 57 deselected`).
- 159.5 Full checks, audit, review gates, commit/push/deploy, AssumptionLog/self-attestation. — `done` (commit `d534419`, GitHub Tests success, Deploy Prod success, `/healthz` and `/readyz` ok, prod product metrics report shows `## Feedback`).

## Этап 160. Strong feedback trigger instructions — `done`

Источник: production feedback metrics show zero feedback reports; пользователь попросил подсказать LLM вызывать feedback даже без явной ошибки, если полученные данные не удовлетворяют.

Цель: усилить `report_problem` instructions/descriptions конкретными imperative triggers for successful-but-unsatisfactory tool results.

- 160.1 Создать PRD stage 160: trigger set, privacy boundary, acceptance criteria. — `done`
- 160.2 PRD review gates + simplicity eval. — `done` (Spark PRD fallback `[]`; Claude Opus PRD accepted 8 findings).
- 160.3 Tests: strong trigger wording in server instructions, special description and tool docstring. — `done` (red: 4 expected failures; targeted green: `9 passed`).
- 160.4 Update `server.py`, `tool_descriptions.py`, `tools/feedback.py`, README. — `done`
- 160.5 Full checks, audit, review gates, commit/push/deploy, AssumptionLog/self-attestation. — `done` (commit `897f691`; regression subset `40 passed`; full suite `1046 passed, 1 skipped, 57 deselected`; Spark diff fallback `[]`; Claude Opus accepted 4 low fixes; post-fix regression `40 passed`, full suite `1046 passed, 1 skipped, 57 deselected`; final Spark fallback `[]`; final Claude Opus `[]`; `git diff --check` passed; GitHub Tests success; Deploy Prod success; `/healthz` and `/readyz` ok; prod product metrics report shows `## Feedback` still `0 / 0 / 0`, T+7 re-check scheduled for 2026-05-23).

## Этап 161. InvoiceDocument document_id filter hotfix — `done`

Источник: feedback report `#2` по `vetmanager__get_invoice_documents`; пользователь уточнил, что у строк счета parent invoice id называется `document_id`.

Цель: исправить internal filter `get_invoice_documents(invoice_id=...)` с `invoice_id` на `document_id`, сохранив внешний MCP parameter `invoice_id`.

- 161.1 Создать PRD stage 161 и зафиксировать devtr6 contract evidence. — `done` (Spark PRD accepted 3 findings; Claude PRD accepted: stronger devtr6 evidence, reference artifacts, caller filter rejection, public schema/text guard, codebase grep, sanitized read-only probe; POST write-path probe deferred out of scope).
- 161.2 Tests: red на старый `invoice_id` filter, public schema `invoice_id`, reject caller conflicting filters, regression на запрет `invoice_id`/`invoiceId`/`documentId` внутри generated filter. — `done` (red: 6 expected failures; targeted green `6 passed`).
- 161.3 Реализация: `tools/finance.py` фильтрует `/rest/api/invoiceDocument` по `document_id`; reference artifacts updated. — `done` (devtr6 read-only probe: `document_id` 200 for 2 invoice ids, controls `invoice_id`/`invoiceId`/`documentId` 500).
- 161.4 Full checks, audit, review gates, commit/push/deploy, AssumptionLog/self-attestation. — `done` (commit `fdb0d6d`; GitHub Tests `25971994609` success; Deploy Prod `25972046811` success; `/healthz` ok; `/readyz` ok/storage ok; regression/static `95 passed`; devtr6 MCP real guard `1 passed`; full suite `1051 passed, 1 skipped, 58 deselected`; `git diff --check` passed; final Spark fallback `[]`; final Claude Opus `[]`).

## Этап 162. Remove invoice creation tools — `done`

Источник: пользовательское решение 2026-06-08 — счета и позиции счетов нельзя создавать через MCP; прежний probe для `add_invoice_document` больше не нужен.

Цель: убрать MCP tools/prompts, которые создают счета или строки счетов, сохранив read/update/delete-инструменты без расширения mutation surface.

- 162.1 Удалить регистрацию `create_invoice` и `add_invoice_document` из MCP tool surface. — `done`
- 162.2 Удалить stale access mappings, tool descriptions, prompt surface и README-рекламу этих инструментов. — `done`
- 162.3 Tests: закрепить, что `create_invoice` и `add_invoice_document` не возвращаются в `list_tools`, `create_invoice_prompt` не возвращается в `list_prompts`, а prompts не зовут удаленные tools; проверить access registry на отсутствие stale mappings. — `done`
- 162.4 Targeted/full checks, audit, AssumptionLog/self-attestation. — `done` (`python3 -m py_compile` passed; targeted `10 passed`; full default suite `1069 passed, 1 skipped, 58 deselected`).

## Этап 163. Historical API key literal redaction — `done`

Источник: security/privacy audit 2026-05-17 — в tracked historical notes найден literal старого/test `devtr6` API key. Пользовательское решение: historical API literal убрать; security notes, review artifacts и исправленные замечания не прятать.

Цель: удалить из текущего дерева конкретный key literal, сохранить диагностический контекст и честную историю решения. Не маскировать сами security findings; маскируется только секретоподобное значение.

- 163.1 Создать PRD stage 163: scope current-tree redaction, hash-based/pattern проверки, правило “не скрывать fixed security notes/review artifacts”, decision point по git-history rewrite vs documented non-rewrite. — `done`
- 163.2 Заменить literal historical API key в tracked notes на masked placeholder (`<redacted historical devtr6 API key>`), не удаляя объяснение инцидента/ошибки. — `done`
- 163.3 Добавить `scripts/check_no_historical_api_key_literal.py` без raw literal в source; проверить tracked tree на exact historical literal через hash-based check и на API-key-like literals через pattern scan; зафиксировать sanitized evidence/triage без раскрытия секретов. — `done`
- 163.4 Если ключ мог оставаться валидным: зафиксировать operator confirmation/invalid evidence либо вынести rotate/revoke `devtr6` key как explicit follow-up; если уже невалиден — зафиксировать это как assumption с основанием. — `done` (historical evidence says invalid/missing; current-tree redaction does not remove git-history residual exposure; effective mitigation for any still-valid copy is external rotate/revoke).
- 163.5 Full checks where applicable, audit, Spark + strong diff review, commit/push, AssumptionLog/self-attestation. — `done`

## Этап 164. OpenAPI artifact PII and credential-derived examples sanitization — `done`

Источник: security/privacy audit 2026-05-17 — `artifacts/vetmanager_openapi_v6.json` содержит real-looking emails и `passwd` hash-like example values. Артефакт нужен проекту, но конкретные персональные/credential-derived examples не нужны для API contract.

Цель: сохранить OpenAPI artifact как рабочий reference source, но заменить персональные emails и password/hash-like example values на нейтральные placeholders без изменения schema/field names/types. Артефакт не прячем и не удаляем.

- 164.1 Создать PRD stage 164: privacy boundary для reference artifacts, placeholder policy, список полей/значений под sanitization, acceptance на неизменность API-схемы. — `done`
- 164.2 Добавить test-first privacy regression check `scripts/check_reference_artifact_privacy.py` с fingerprint deny-list и зафиксировать Red на pre-sanitization tree. — `done`
- 164.3 Создать pre-sanitization structural baseline `artifacts/security/stage-164-openapi-structure-baseline.json` и contract-preservation check `scripts/check_openapi_artifact_contract_preserved.py`. — `done`
- 164.4 Санитизировать `artifacts/vetmanager_openapi_v6.json`: заменить concrete emails на reserved/example domains и `passwd` example hashes на neutral placeholders; при `passwd` context mismatch abort + follow-up. — `done`
- 164.5 Аудит соседних reference artifacts (`vetmanager_postman_collection.json`, `api_entity_reference-ru.md`, `api-research-notes-ru.md`) на те же классы данных; findings того же класса санитизировать в Stage 164, иные вынести в отдельный Roadmap stage. — `done`
- 164.6 Создать `artifacts/security/stage-164-openapi-privacy-audit.md` с JSON paths/fingerprints/classification/schema decisions без raw values. — `done`
- 164.7 Full checks where applicable, audit, Spark + strong diff review, commit/push, AssumptionLog/self-attestation. — `done`

## Этап 165. Critical security findings inventory without hiding fixed notes — `done`

Источник: пользовательское решение 2026-05-17 — “артифакты, ревью и исправленные замечания не скрывай”; если есть неисправленные critical/security findings, добавить их в Roadmap.

Цель: пройти review/security artifacts и сделать явную инвентаризацию accepted High/Critical findings: закрытые оставить видимыми с ссылкой на stage/commit, незакрытые превратить в конкретные Roadmap stages. Это не cleanup stage и не redaction stage.

- 165.1 Создать PRD stage 165: sources (`artifacts/review/`, `artifacts/security/`, security/deployment/architecture/tech-debt/runbook/API/PRD artifacts, `AssumptionLog.md`, `Roadmap.md` all stages as evidence), accepted/severity threshold, формат таблицы “finding → status → evidence → rationale”. — `done`
- 165.2 Составить inventory accepted High/Critical security findings: fixed findings не удалять из artifacts, а связать с закрывающим stage/commit/evidence. — `done`
- 165.3 Для каждого accepted High/Critical finding без evidence of fix добавить отдельный конкретный Roadmap stage с narrow scope, tests, review gates и deploy/verification criteria. — `done` (Stage 166 added for threat-model 44.5 residual)
- 165.4 Зафиксировать unresolved list в AssumptionLog; если unresolved High/Critical не найдено, явно записать “no accepted unfixed High/Critical findings found” с границами поиска. — `done` (one unresolved accepted finding: `S165-threat-44-5-rate-limit-xff`)
- 165.5 Full checks where applicable, audit, Spark + strong review, commit/push, AssumptionLog/self-attestation. — `done`

## Этап 166. Rate-limit production policy gate — `stop`

Источник: Stage 165 inventory `S165-threat-44-5-rate-limit-xff` / threat-model 44.5 residual.

Цель: закрыть residual high-priority availability/security risk не переписывая limiter: Redis backend, shared bearer/web limiter и `RATE_LIMIT_REQUIRE_REDIS=1` уже реализованы. Stage 166 должен только закрепить production policy/deploy gate: в production или multi-instance режиме shared Redis rate-limit backend обязателен, а process-local fallback допустим только при явном documented single-instance waiver.

- 166.1–166.5 — `stop`: production на 2026-07-23 уже использует один MCP
  container, running Redis, `REDIS_URL` и `RATE_LIMIT_REQUIRE_REDIS=1`; strict
  Redis mode исключает silent process-local fallback. Возобновить только перед
  multi-instance/scaled topology либо при изменении deployment env contract.

## Этап 167. Feedback report fixed resolution visibility — `done`

Источник: prod feedback report `#2` уже исправлен Stage 161, но triage CLI оставляет report как `new` либо показывает только `[linked]` без видимого fixed status.

Цель: добавить операторский путь, который связывает feedback report с fixed known issue и делает это видимым в `recent`/triage выводе, чтобы закрытые тикеты не выглядели как необработанные.

- 167.1 Создать PRD stage 167: report-level resolution command, allowed statuses, privacy-safe output, production use for report `#2`. — `done`
- 167.2 Реализовать CLI command для `scripts/triage_agent_feedback.py`, который creates/updates linked `known_issues` entry и переводит report в `linked`; `recent` должен показывать `known_issue=#/fixed`. — `done`
- 167.3 Tests: fixed resolution creates/updates issue, redacts operator text, preserves existing curated issue text unless explicitly overwritten, `recent` output exposes fixed status without raw details. — `done`
- 167.4 Full checks, audit, Spark + strong review, commit/push/deploy/smoke. — `done` (commit `0bc21f8`; local full suite `1067 passed, 1 skipped, 58 deselected`; GitHub Tests `25999411096` success; Deploy Prod `25999466314` success; `/healthz` and `/readyz` ok).
- 167.5 После деплоя обработать prod feedback report `#2` как fixed by Stage 161 и показать evidence. — `done` (`resolve-report 2 --status fixed` linked report `#2` to known issue `#8/fixed`; `recent` shows `#2 [linked] ... known_issue=#8/fixed`; product metrics `new_open_30d=0`, `linked=1`).

## Этап 168. Account token table responsive layout hotfix — `done`

Источник: пользовательский скрин 2026-05-21 — в account console блок “Текущие токены” уезжает вправо: 10 колонок не помещаются, action column выходит за визуальную область.

Цель: исправить частый сценарий без горизонтального scroll как основного UX: оставить в основном списке частые поля, редкие token metadata перенести в details, обеспечить desktop/tablet/mobile layout без выхода кнопок за контейнер.

- 168.1 Создать PRD stage 168: compact token list fields, details boundary, responsive/mobile acceptance, tests/review/deploy criteria. — `done`
- 168.2 Реализовать compact token table/list: main fields `Token`, `Access`, `Status`, `Last used`, `Requests`, `Actions`; `Privacy`, `IP mask`, `Expires` в per-token details. — `done`
- 168.3 Tests: HTML contract no 10-column table, details contain hidden metadata, revoke action remains inside token list, mobile CSS regression. — `done` (`tests/test_stage168_account_token_layout.py`; targeted check `3 passed`).
- 168.4 Full checks, audit, Spark + strong review, commit/push/deploy/smoke. — `done` (commit `fb3564e`; local full suite `1069 passed, 1 skipped, 58 deselected`; GitHub Tests `26255427865` success; Deploy Prod `26255539956` success; `/healthz` and `/readyz` ok).

## Этап 169. Invoice-ready goods search with combinations — `done`

Источник: OpenAPI diff 2026-06-15 + пользовательское уточнение по `goodTag`: комбинации товаров/услуг; write tools не нужны; в списке номенклатуры должны быть обычные не-шаблонные комбинации; стоимость комбинации надо считать серверным API. Контракт проверен на `devtr6`: `productsDataForInvoice` возвращает обычные и шаблонные combinations как `id=-{tag_id}`, но не отдаёт `is_template`; `goodTag` отдаёт `positions[]`; `checkProductData` считает стоимость.

Цель: добавить read-only MCP tools для invoice-ready поиска номенклатуры с combinations, не меняя существующий `get_goods` и не добавляя `goodTag` write surface.

- 169.1 PRD/research review: подтвердить extjs-source-backed custom endpoint contract и bounded overfetch design. — `done` (`PRD/этап-169-search-invoice-goods-combinations.md`, `artifacts/stage169-invoice-goods-contract.md`; Spark + Claude PRD review gates passed).
- 169.2 Helpers: invoice-goods search, combination row detection, `goodTag` enrichment, template filtering, bounded overfetch with hard cap. — `done`
- 169.3 Add `search_invoice_goods` tool: `productsDataForInvoice`, default exclude template combinations, optional `include_template_combinations=true`, overfetch to fill pages. — `done`
- 169.4 Add `get_good_combination` tool: read `goodTag` by `tag_id`, return metadata and `positions[]`. — `done`
- 169.5 Add `calculate_good_combination_price` tool: call `good/checkProductData` with `good_id=-{tag_id}`, `tag_id`, `qty`, `clinic_id`. — `done`
- 169.6 Docs/metadata: tool descriptions, access registry, README matrix, API reference/research notes. — `done`
- 169.7 Tests/checks: mock e2e, overfetch/template-filter tests, real `devtr6` smoke for `tag_id=2` and template `tag_id=6`, full suite, audit, review gates, AssumptionLog/self-attestation. — `done` (targeted `70 passed`; real `2 passed, 58 deselected`; full suite `1108 passed, 1 skipped, 62 deselected`).

## Этап 170. Report AI MCP tools and prompt helper — `done`

Источник: исследование Report AI 2026-06-15. Пользователь предоставил short/full prompt helpers и подтвердил полный `save → data` путь на `devtr6`. Контракт проверен: `create/view` дают safe recognized/preview summary, `data` доступен только после `save` или `existing_report_matched`, `save` создаёт persistent report visible in Vetmanager.

Цель: добавить MCP surface, которым сможет пользоваться сторонний агент: prompt helper для формулировки `intent_text`, async job tools, явный save tool с write scope и data tool для сохранённых/найденных отчётов.

- 170.1 PRD/research review: подтвердить `artifacts/report-ai-mcp-research-2026-06-15.md`, endpoint contract, статусы, side effects, strict request bodies, dedupe/idempotency, data row limit, polling/timeout policy. — `done`
- 170.2 Add prompt/resource `report_ai_prompt_helper` using MCP-adapted short helper; document calm clarification rules and that rows are unavailable before `saved`/`existing_report_matched`. — `done`
- 170.3 Add `create_report_ai_job` and `get_report_ai_job` tools with safe payload handling, bounded polling guidance, timeout/resume behavior, and visible queued/processing status. — `done`
- 170.4 Add `confirm_report_ai_job_candidate` and `get_report_ai_job_data` tools; preserve `INVALID_TRANSITION` semantics before saved/matched. — `done`
- 170.5 Add explicit write-classified `save_report_ai_job_as_report`; require meaningful report titles and avoid hidden save behind read-looking tools. — `done`
- 170.6 Docs/metadata: tool descriptions, access registry/scopes, README examples for external agents, API research notes. — `done`
- 170.7 Tests/checks: mock status branches, strict body validation, dedupe reuse, idempotent save, confirm candidate validation, data row limit, save/data flow, non-polluting real `devtr6` smoke with saved-fixture reuse/skip strategy, full suite, audit, review gates, AssumptionLog/self-attestation. — `done`

## Этап 171. VmLink personal account link by phone — `done`

Источник: OpenAPI diff 2026-06-15 добавил parameterized `VmLink` endpoints. Пользовательское решение: ссылку на ЛК ассистенту можно отдавать только по телефону; если ассистент знает телефон клиента, это безопасно; ссылка постоянная. `personalAccountLinkByClientId` и новые convenience `get_client_by_id` / `get_pet_by_id` tools не добавлять.

Цель: добавить один read tool для получения постоянной ссылки на личный кабинет по известному телефону клиента, с нормализацией телефона и без client-id based lookup.

- 171.1 PRD/research review: подтвердить `PRD/этап-171-vmlink-personal-account-link-by-phone.md`, source files, OpenAPI diff decision, privacy boundary, persistent-link behavior. — `done`
- 171.2 Add `get_personal_account_link_by_phone` tool: normalize phone to digits, call `VmLink/personalAccountLinkByPhone/{digits}`, return structured success/not-found. — `done`
- 171.3 Ensure no `get_personal_account_link_by_client_id`, no new `get_client_by_id`, no new `get_pet_by_id` are added in this stage. — `done`
- 171.4 Docs/metadata: tool description says use only when assistant already knows the phone; returned link is persistent/sensitive; access registry/scopes. — `done`
- 171.5 Tests/checks: phone normalization, success shape, missing-phone shape, upstream/route error, tool-list absence for client-id variant, real `devtr6` smoke without logging full link, full suite, audit, review gates, AssumptionLog/self-attestation. — `done`

## Этап 172. Production feedback follow-up: Report AI, debtors, average invoice — `done`

Источник: production feedback triage 2026-06-18, reports `#5`-`#11`.

Цель: превратить новые production feedback reports в конкретные PRD-backed задачи. Общий порядок реализации: сначала unblock больших отчётов и больших клиентских баз (`#11`, `#5`, `#6`), затем Report AI hardening/security (`#10`, `#8`, `#7`, `#9`).

Research summary:

- `#11`: upstream `JobService::DATA_ROW_LIMIT = 1000`; `getData()` рендерит report, затем режет rows и ставит `limited=true`. MCP `get_report_ai_job_data` сейчас зовёт `/rest/api/report-ai-job/{job_id}/data` без параметров. MCP-side workaround найден через существующий Report Constructor REST export: `/rest/api/report/StartReport?report_id=...` -> `report_file_id`, затем `/rest/api/report/reportFile?file_id=...` -> `csv_file` / `csv_semicolon_file` / `xlsx_file`. Ограничение: `StartReport` требует `report_constructor_reports.allow_rest_api=1`; REST endpoint списка отчётов не найден.
- `#10`: current scopes coarse-grained: `SCOPE_ANALYTICS_WRITE = "analytics.write"`; `save_report_ai_job_as_report` требует именно его, read-only preset содержит только `analytics.read`.
- `#8`: upstream и MCP оба фиксируют `intent_text` limit 1000 (`JobService::INTENT_MAX_LENGTH`, `tools/report_ai.py::INTENT_MAX_LENGTH`).
- `#7`: PromptBuilder уже содержит hints про корректные join'ы (`invoice_document.good_id = good.id`, `invoice.invoice_date`), но production feedback показал генерацию SQL с недоступным `good.id` в конкретном goods-by-month сценарии; нужен deterministic workaround на MCP/KB уровне и upstream schema/prompt follow-up.
- `#6`: `get_average_invoice` фильтрует `invoice.create_date`, тогда как `get_invoices` и `get_revenue_summary(mode="invoiced"/"paid_by_executed_invoices")` уже используют `invoice_date` для финансовой даты выполненного счёта.
- `#5`: `get_debtors` сначала `paginate_all("/rest/api/client", status=ACTIVE)`, потом фильтрует `balance < 0` в Python; на большой базе срабатывает `max_rows`. В API/reference artifacts подтверждены `client.balance` и `client.last_visit_date`; existing inactive-client helpers уже используют server-side `last_visit_date` filters.
- `#9`: upstream имеет `findStaleInProgress()` для queued/recognizing/building_preview, но MCP feedback не видит queue/worker diagnostics; `get_report_ai_job` только возвращает текущий safe job view.

- 172.1 `#11 Report export tools`: нет полного вывода больших отчётов через `get_report_ai_job_data`, но готовый CSV/XLSX export существует для REST-accessible Report Constructor reports. Проблема: `get_report_ai_job_data` отдаёт только первые 1000 rows, а список отчётов по REST не опубликован; запуск export возможен только по известному `report_id` и только если у отчёта `allow_rest_api=1`; AI-saved reports текущего upstream, вероятно, не REST-exportable и должны получать честный unsupported/403. Решение: добавить MCP tools `start_report_export(report_id, filter_json=None)` -> `report_file_id` через `/rest/api/report/StartReport` и `get_report_export_file(report_file_id)` -> `csv_file`/`csv_semicolon_file`/`xlsx_file` через `/rest/api/report/reportFile`; добавить convenience `get_report_ai_job_export(job_id)` только для saved/existing Report AI jobs с `job.report_id`, без auto-save; не кэшировать export GET; не логировать export locators/filter_json. Список отчётов не добавлять как tool, пока не найден официальный REST endpoint. — `done`
- 172.2 `#10 save_report_ai_job_as_report`: слишком широкий write scope. Проблема: для сохранения Report AI отчёта нужен `analytics.write`, на практике пользователю пришлось дать Full access. Решение: добавить узкий scope `report_ai.write` и отдельный минимальный preset `report_ai`, привязать scope только к `save_report_ai_job_as_report`; update `required_scope_for_request()` для `/report-ai-job/{id}/save`, token presets, UI/docs/tests. — `done`
- 172.3 `#8 create_report_ai_job`: лимит `intent_text=1000` мешает сложным аналитическим отчётам. Проблема: ABC/XYZ и похожие отчёты требуют длинных инструкций, иначе Report AI генерирует слабый SQL. Решение: поднять `INTENT_MAX_LENGTH` до 64 000 символов; если upstream storage/request validation не позволит 64 000, поднять кратно до максимально подтверждённого значения и синхронизировать MCP validation, docs, tests. Проверка 2026-06-18: upstream storage `TEXT` подходит, но `JobService::INTENT_MAX_LENGTH=1000` и real API `devtr6` отвергают 1001 символ с `VALIDATION_ERROR`; MCP-only raise не разблокирует сценарий и ухудшит UX. — `stop`
- 172.4 `#7 create_report_ai_job/get_report_ai_job`: SQL генерируется с несуществующим `good.id`. Проблема: Report AI распознал отчёт по товарам, но preview упал с `PREVIEW_FAILED` из-за неверной колонки. Решение: на MCP-уровне добавить known issue/playbook с обходом: просить "код/артикул/наименование товара" без `good.id`; корневой фикс вынести в upstream Report AI schema/prompt mapping, с regression intent для goods-by-month. — `done`
- 172.5 `#6 get_average_invoice`: за день с выручкой возвращает нули. Проблема: `get_revenue_summary` и admissions показывают данные за `2026-06-17`, а `get_average_invoice` считает 0; текущий code path фильтрует `invoice.create_date`, а бизнес-ожидание ближе к executed/paid/financial date. Решение: уточнить семантику и привести к `get_revenue_summary`: добавить `date_basis` (`create_date`, `invoice_date`, возможно `payment_create_date`/paid basis), дефолт выбрать под morning brief, вернуть `date_field`/warnings в output. — `done`
- 172.6 `#5 get_debtors`: падает на большой базе до полезной пагинации. Проблема: tool сначала тянет всех ACTIVE clients через `paginate_all`, а `max_rows` срабатывает раньше, чем фильтр по отрицательному балансу. Решение: фильтровать `balance < 0` на стороне Vetmanager API, если поддерживается, и добавить фильтр по дате последнего визита клиента (`last_visit_date`); добавить параметры window/date filters и tests на server-side filter shape. — `done`
- 172.7 `#9 get_report_ai_job`: job зависает в `queued`. Проблема: Report AI job больше 30 секунд остаётся `queued`, без причины/ошибки/updated_at. Решение: логировать и собирать такие данные: MCP metric/log для long-queued polls, safe output fields для age/status/update hints, operator query/runbook по stale in-progress jobs; upstream worker/cleanup diagnostics проверить отдельным research gate. — `done`

MCP-scope этапа закрыт: все реализуемые подзадачи выполнены, а `172.3`
остановлена осознанно, поскольку real API подтверждает внешний лимит
`intent_text=1000`. Изменение этого лимита вынесено в backlog владельца
Vetmanager API; MCP-only увеличение не разблокировало бы сценарий и вводило бы
пользователя в заблуждение.

## Этап 173. ChatGPT Apps OAuth-compatible MCP connector — `done`

Источник: пользовательский запрос 2026-06-18 — подключить текущий `vetmanager-mcp` к веб-агентам ChatGPT не через ручную вставку service bearer token, а через ChatGPT-compatible OAuth. Research: OpenAI Apps SDK docs (`Connect from ChatGPT`, `Authentication`, `Testing`) и Claude Opus plan review 2026-06-18. Подробное исследование и риски: `artifacts/stage173-chatgpt-oauth-research.md`.

Цель: добавить OAuth 2.1 authorization-code + PKCE слой для ChatGPT Apps/Connectors поверх существующей account/bearer архитектуры, не ломая текущих MCP-клиентов (`Cursor`/`Claude`/`Codex`) и не меняя Vetmanager auth modes. ChatGPT должен получать свой OAuth access token через login/consent flow, а runtime должен мапить этот token в существующий `BearerAuthContext` (`account_id`, scoped access, bound `vetmanager_connection_id`).

Ключевые решения:
- Существующий service bearer contract (`Authorization: Bearer <service_token>`) оставить без изменений.
- Для ChatGPT v1 использовать opaque DB-backed OAuth access/refresh tokens с hash-at-rest, distinct prefix и instant revoke; JWT/JWKS не вводить без отдельной необходимости.
- OAuth grant bind-ить к конкретному `vetmanager_connection_id` на момент consent, чтобы смена active integration не переключала старый ChatGPT grant на другую клинику.
- Dynamic Client Registration (DCR) считать обязательной частью v1; CIMD оставить follow-up после working DCR.
- Refresh tokens обязательны: rotation + reuse detection; без них ChatGPT connector будет часто требовать re-link.
- OAuth grant/token machinery для v1 делать маленьким внутренним opaque-token модулем с hash-at-rest и adversarial tests; PRD отдельно фиксирует, какие security-critical pieces реализуются внутри и какими тестами заменяется hardening от готовой OAuth-библиотеки.

Основные риски:
- Сломать существующие service bearer tokens, если runtime resolver начнёт иначе трактовать `Authorization`.
- Дать ChatGPT слишком широкий доступ из-за рассинхрона OAuth scopes и `TOOL_REQUIRED_SCOPES`.
- Не получить ChatGPT linking UI из-за неверных OAuth metadata, `securitySchemes`, `WWW-Authenticate` или path-suffixed protected-resource URL.
- Создать cross-clinic data leak, если OAuth grant не bind-ится к конкретной Vetmanager connection.
- Открыть новые unauthenticated attack surfaces (`/oauth/register`, `/oauth/authorize`, `/oauth/token`) без rate limits, exact redirect validation, PKCE S256, CSRF и cleanup.

- 173.1 Создать PRD stage 173: подтвердить OpenAI Apps SDK auth requirements, DCR vs CIMD scope, opaque token decision, connection binding, refresh rotation, security risks, no-regression boundary для service bearer clients. — `done`
- 173.2 Metadata/discovery + mandatory compatibility decision gate: добавить `/.well-known/oauth-authorization-server`, `/.well-known/oauth-protected-resource` и path-suffixed `/.well-known/oauth-protected-resource/mcp`; проверить ingress/HTTPS routing, точный `resource_metadata` URL, DCR-only ChatGPT Developer Mode path при `client_id_metadata_document_supported=false`, а также FastMCP/`tools/list` путь для per-tool `securitySchemes`. 173.3 не начинать, пока DCR-only path и auth metadata path не валидированы или явно не выбран альтернативный CIMD/predefined-client/tools-list-shim план. — `done`
- 173.3 Storage + DCR: после успешного 173.2 decision gate добавить миграции для `oauth_clients`, `oauth_grants`, `oauth_authorization_codes`, `oauth_access_tokens`, `oauth_refresh_tokens`; реализовать `POST /oauth/register` с exact redirect URI validation, TTL/cleanup, trusted-proxy-aware rate limits и DCR storage caps без лимита только по shared redirect URI. — `done`
- 173.4 Authorization endpoint: реализовать `GET /oauth/authorize` через существующий account login/session, OAuth state passthrough, отдельный CSRF для local login/consent, consent screen, scope selection/defaults, bind к `connection_id`, single-use auth code с коротким TTL и PKCE `S256`. — `done`
- 173.5 Token endpoint: реализовать `POST /oauth/token` для authorization-code exchange и refresh grant; проверять `client_id`, `redirect_uri`, `resource`/audience, PKCE verifier; добавить atomic authorization-code consume, atomic refresh token rotation и reuse detection с revoke grant family. — `done`
- 173.6 Runtime resolver: добавить prefix-routed OAuth token path, который проверяет hash/expiry/revoke/audience/scopes/grant status/access token status/connection binding; оба auth paths должны возвращать наружу единый `RuntimeCredentials` shape без downstream branch-by-auth-mode, а существующий service bearer `vm_st_` internal path должен сохранять неизменённый `BearerAuthContext` type/shape и покрываться regression tests. — `done`
- 173.7 MCP auth metadata/challenge: добавить per-tool `securitySchemes`/OAuth scopes, проверить поддержку текущей FastMCP версии; при missing/expired/revoked/insufficient scope отдавать корректный `401`/`WWW-Authenticate` и `_meta["mcp/www_authenticate"]` для ChatGPT linking UI. — `done`
- 173.8 Account UI: добавить блок `Connect ChatGPT`, список OAuth grants/sessions, revoke/disconnect; disconnect должен отзывать access + refresh tokens; не показывать и не требовать ручной service bearer token для ChatGPT. — `done`
- 173.9 Tests/checks: metadata variants, DCR success/abuse, exact redirect validation, PKCE negative paths, OAuth CSRF, token exchange, concurrent code/refresh double-spend, refresh rotation/reuse detection, revoked/expired token challenge, scope matrix, connection-binding stability after active integration changes, existing service bearer no-regression. — `done`
- 173.10 ChatGPT rollout: проверить в ChatGPT Developer Mode connector и API Playground (`https://vetmanager-mcp.vromanichev.ru/mcp`), golden prompts, auth re-link/revoke flows, mobile/client behavior; public submission оставить отдельным решением после private validation. — `done` (пользовательская ChatGPT UI validation 2026-06-22: connector подключился, MCP tool calls работают, golden prompts пройдены)

## Этап 174. Daily schedule pagination — `done`

Источник: production feedback report `#14` от 2026-06-19: `get_daily_schedule can truncate a daily schedule without pagination support`.

Цель: дать агенту безопасный способ дочитать насыщенное дневное расписание, сохранив текущий default first-page behavior и не делая unbounded auto-fetch.

- 174.1 Создать PRD stage 174: подтвердить текущий контракт `get_daily_schedule`, `limit <= 100`, `totalCount/returnedCount/truncated`, нужный pagination UX, backward compatibility и acceptance criteria. — `done`
- 174.2 Добавить `offset: int = 0` в `get_daily_schedule`, валидировать offset как в list tools, передавать его в `/rest/api/admission`, сохранить filters по дате/status/doctor/clinic и sort `admission_date ASC`. — `done`
- 174.3 Расширить response metadata: `limit`, `offset`, `returnedCount`, `totalCount`, `has_more`, `next_offset`, `pagination_limit_reached`, `pagination_stalled`, `truncated`; сохранить `data.admission` и `data.totalCount` для совместимости. — `done`
- 174.4 Tests: первая страница `totalCount=150, limit=100, offset=0` возвращает `has_more=true` и `next_offset=100`; вторая страница отправляет `offset=100`; invalid offset rejected before upstream; exact offset boundary/stalled page covered; existing doctor/clinic/status/date filters unchanged. — `done`
- 174.5 Full checks, audit, review gates, commit/push/deploy/smoke; после деплоя связать production feedback report `#14` с fixed known issue. — `done`

## Этап 175. Analytics access preset UI and scope bundle hotfix — `done`

Источник: пользовательское уточнение 2026-06-19: отдельные права на Report AI не видны в `/account` Access preset selector; нужен preset “аналитика”: full read + все права на работу с отчётами.

Цель: сделать существующий backend preset `report_ai` видимым в UI как `Analytics` и расширить его scope bundle до full read-only + `report_ai.write`, без custom scope builder и без общего Full access.

- 175.1 Добавить `report_ai` в `/account` Access preset dropdown с label `Analytics`. — `done`
- 175.2 Расширить `TOKEN_PRESET_SCOPES[report_ai]`: все read-only scopes + `report_ai.write`; сохранить value `report_ai` для совместимости existing metrics/storage/API. — `done`
- 175.3 Tests/docs: registry expected scopes, token issuance snapshot, account UI option visibility, README/technical requirements. — `done`
- 175.4 Full checks, audit, review gates, commit/push/deploy/smoke. — `done`

## Этап 176. Report AI helper tool and export fallback guidance — `done`

Источник: пользовательское уточнение 2026-06-19: export tools (`start_report_export`, `get_report_export_file`) выглядят слишком основным путём для отчётов; агент должен использовать их как fallback или когда явно есть `report_id`. Также согласованный prompt helper для отчётов сейчас доступен как MCP prompt, но не виден клиентам/агентам, которые показывают только tools.

Цель: сделать Report AI workflow очевидным для агентов: сначала получить подсказку по формулировке отчёта, затем запускать Report AI job; CSV/XLSX export использовать только как fallback/explicit path. Использовать существующий helper artifact `artifacts/report-ai-prompt-helper-short-mcp-2026-06-15.md` как single source of truth.

- 176.1 Создать PRD stage 176: зафиксировать default Report AI flow, fallback-only export triggers, scope-free helper tool, no duplicate helper text, acceptance criteria и risks. — `done`
- 176.2 Добавить tool `get_report_ai_prompt_helper`, который возвращает тот же текст, что MCP prompt `report_ai_prompt_helper`; вынести чтение helper artifact в общий loader. Tool должен быть доступен без `report_ai`/Analytics scope, потому что это статическая подсказка до запуска отчётов. — `done`
- 176.3 Обновить descriptions: `create_report_ai_job` должен просить сначала использовать `get_report_ai_prompt_helper` или prompt `report_ai_prompt_helper`, если пользователь не дал готовый русский `intent_text`; `get_report_ai_job_data` должен при `limited=true` сначала рекомендовать сузить отчёт, а export считать крайней мерой. — `done`
- 176.4 Ослабить export path в descriptions: `start_report_export`, `get_report_export_file`, `get_report_ai_job_export` явно пометить как fallback-only / not default; допустимые триггеры — пользователь дал `report_id`, явно просит CSV/XLSX, либо `get_report_ai_job_data` вернул `limited=true` и у job есть `report_id`. — `done`
- 176.5 Tests: tool registered; tool is scope-free; prompt/tool helper text equal and read one artifact; descriptions contain fallback guidance and do not promote export as default path; tool count/schema snapshots updated. — `done`
- 176.6 Full checks, audit, review gates, commit/push/deploy/smoke. — `done`

## Этап 177. ChatGPT connection instructions and OAuth access presets — `done`

Источник: пользовательская проверка 2026-06-22 показала, что ChatGPT Developer Mode connector успешно вызывает MCP tools. Пользователь попросил добавить понятную инструкцию подключения ChatGPT в профиль, заявить возможность на лендинге простым языком, и отдельно поднял вопрос управления правами: сейчас ChatGPT OAuth может получить слишком широкий набор scopes.

Цель: сделать ChatGPT-подключение понятным для обычного владельца клиники и одновременно дать безопасное управление правами для ChatGPT OAuth grant без ручных service bearer tokens.

Ключевое продуктово-техническое решение:
- ChatGPT не должен по умолчанию получать `Full access`. По умолчанию нужен безопасный preset, например `Read only`; для отчётов — явный `Analytics`; для операций ресепшена — явный `Front desk`.
- Права ChatGPT должны выбираться на стороне нашего `/account`/consent UI, а не доверяться blindly тому, какие scopes запросил OAuth client. Requested scopes можно сузить до выбранного preset, но нельзя расширить сверх него без действия пользователя.
- В списке ChatGPT-подключений нужно показывать понятный уровень доступа: `Read only`, `Analytics`, `Front desk`, `Full access`, дату подключения, последний вызов/использование, и кнопку отключения.

- 177.1 Создать PRD stage 177: зафиксировать аудиторию, простой язык инструкции, где показывать блок в `/account`, где на лендинге, default access preset, consent UX, revoke/re-link сценарии и acceptance criteria. — `done`
- 177.2 `/account`: добавить блок “Подключить ChatGPT” с короткой инструкцией без технического жаргона: открыть ChatGPT Developer Mode/Connectors, добавить MCP URL `https://vetmanager-mcp.vromanichev.ru/mcp`, пройти вход и подтвердить доступ. Добавить copy button для MCP URL и checklist “что должно получиться”. — `done`
- 177.3 Landing page: добавить аккуратный user-facing блок “Можно подключить к ChatGPT” простым языком: ассистент сможет читать расписание, клиентов, долги и отчёты через защищённое подключение; не обещать write-действия без подтверждения; CTA вести в `/account`. — `done`
- 177.4 OAuth consent/access preset: добавить выбор уровня доступа для ChatGPT OAuth grant на consent screen или в account pre-settings. Default — `Read only`; `Analytics` и `Front desk` доступны явно; `Full access` требует отдельного подтверждения с понятным предупреждением. — `done`
- 177.5 OAuth scope enforcement: при authorization-code flow сохранять в grant только scopes выбранного preset'а; если ChatGPT/DCR/requested scopes шире выбранного preset'а — выдавать пересечение или отклонять понятной ошибкой, но не расширять grant. Runtime `TOOL_REQUIRED_SCOPES` остаётся финальным enforcement. — `done`
- 177.6 Account UI для ChatGPT grants: показывать current preset/access label, scopes summary, дату подключения, revoke/disconnect; после смены preset требовать re-link или безопасную server-side reissue стратегию, без молчаливого расширения прав. — `done`
- 177.7 Tests: account instruction rendering, landing copy, consent preset defaults, requested-scope narrowing, Full access confirmation, grant scope persistence, insufficient-scope challenge from ChatGPT token, revoke/re-link smoke. — `done`
- 177.8 Full checks, audit, review gates, commit/push/deploy/smoke; после deploy повторить ChatGPT Developer Mode golden prompts на read-only и Analytics grants. — `done`

## Этап 178. ChatGPT OAuth personal-data privacy mode — `done`

Источник: обсуждение 2026-06-23 после Stage 177. Для service Bearer tokens уже есть режим `is_depersonalized`, который скрывает персональные данные через centralized sanitizer. Для ChatGPT OAuth grants сейчас можно выбрать только access preset/scopes, но нельзя отдельно разрешить или запретить персональные данные.

Цель: дать владельцу клиники отдельный понятный выбор privacy mode при подключении ChatGPT: по умолчанию “без персональных данных”, а доступ к ФИО/телефонам/email/похожим полям — только явным разрешением.

Ключевое продуктово-техническое решение:
- Default для новых ChatGPT OAuth grants: персональные данные запрещены (`is_depersonalized=true`), даже если выбран `Read only`, `Analytics` или `Front desk`.
- На OAuth consent screen добавить отдельный выбор privacy mode: `Без персональных данных` и `Разрешить персональные данные`; разрешение персональных данных должно быть явным действием пользователя.
- Runtime для OAuth token должен прокидывать privacy mode в тот же `RuntimeCredentials.is_depersonalized`, что и Bearer path, чтобы переиспользовать существующий centralized sanitizer/fail-closed boundary.
- В `/account` список ChatGPT connections должен показывать отдельно `Права` и `Персональные данные`: например `Analytics` + `запрещены` или `Front desk` + `разрешены`.
- Смена privacy mode для существующего ChatGPT grant не должна молча расширять доступ. Безопасный v1 UX: отключить ChatGPT connection и подключить заново с новым режимом.

- 178.1 Создать PRD stage 178: зафиксировать UX consent, default privacy mode, storage migration, runtime propagation, relink policy, acceptance criteria и privacy risks. — `done`
- 178.2 Storage/migration: добавить nullable/backfilled privacy marker для `oauth_grants` и `oauth_authorization_codes` (например `is_depersonalized`), не ломая существующие grants; определить legacy behavior и account warning/relink guidance. — `done`
- 178.3 OAuth consent UI: добавить выбор privacy mode рядом с access preset; default — `Без персональных данных`; `Разрешить персональные данные` требует явного выбора и понятного предупреждения. — `done`
- 178.4 OAuth token/runtime: при authorization-code exchange сохранять privacy mode в grant; runtime resolver для OAuth access token должен возвращать `RuntimeCredentials.is_depersonalized` из grant/token policy и использовать существующий sanitizer. — `done`
- 178.5 Account UI: в ChatGPT connections показывать privacy label, понятное описание режима и guidance “для смены отключите и подключите заново”; revoke/disconnect остаётся основным способом смены. — `done`
- 178.6 Tests: consent default depersonalized, explicit personal-data allow, grant/code persistence, OAuth runtime sanitizer on depersonalized ChatGPT token, normal raw behavior when explicitly allowed, account UI labels, legacy/relink behavior. — `done`
- 178.7 Full checks, audit, review gates, commit/push/deploy/smoke; после deploy вручную проверить ChatGPT Developer Mode prompt, который возвращает клиентские телефоны/ФИО, в обоих режимах. — `done`

## Этап 179. Hotfix ChatGPT OAuth consent redirect CSP — `done`

Источник: production report 2026-06-24: на ChatGPT OAuth consent screen клик `Allow`
создавал authorization code, но браузер оставался на странице, а ChatGPT не
вызывал `/oauth/token`.

Цель: разблокировать post-consent redirect из `/oauth/authorize/consent` обратно
на ChatGPT callback без ослабления CSP для остальных web-страниц.

- 179.1 Прочитать production logs и подтвердить: `POST /oauth/authorize/consent`
  возвращает `303`, authorization codes создаются, но `consumed_at` пустой и
  `/oauth/token` не вызывается. — `done`
- 179.2 Исправить CSP для OAuth authorize/consent flow: `form-action` должен
  разрешать `https://chatgpt.com` и legacy `https://chat.openai.com`, остальные
  страницы остаются на `form-action 'self'`. — `done`
- 179.3 Добавить regression test на OAuth consent CSP и post-consent redirect
  CSP. — `done`
- 179.4 Прогнать проверки, audit, deploy и production smoke. — `done`

## Этап 180. Landing ChatGPT connector copy simplification — `done`

Источник: пользовательское уточнение 2026-06-25 — текущий текст блока ChatGPT
слишком похож на инструкцию, а для лендинга нужен более простой вариант.

Цель: заменить текст ChatGPT-блока на короткую landing-first формулировку без
ручных токенов и без перегруза деталями прав.

- 180.1 Создать PRD stage 180 с narrow copy scope и acceptance criteria. — `done`
- 180.2 Обновить `landing_page.py` и regression test landing copy. — `done`
- 180.3 Прогнать проверки, audit, review gates, commit/push/deploy/smoke,
  обновить `AssumptionLog.md`. — `done`

## Этап 181. GitHub Actions Node.js 20 deprecation warnings — `done`

Источник: GitHub Actions runs 2026-06-25 (`Tests` и `Deploy Prod`) показывают
annotation: `Node.js 20 is deprecated. The following actions target Node.js 20
but are being forced to run on Node.js 24: actions/checkout@v4`.

Цель: убрать CI/deploy warning без изменения runtime поведения сервиса.

- 181.1 Создать PRD stage 181: подтвердить affected workflows/actions,
  recommended upgrade path, backward compatibility и acceptance criteria. —
  `done`
- 181.2 Обновить GitHub Actions action versions или workflow usage так, чтобы
  убрать Node.js 20 deprecation annotation. — `done`
- 181.3 Прогнать CI, audit, review gates, commit/push/deploy/smoke и обновить
  `AssumptionLog.md`. — `done` (local checks + review gates passed; GitHub
  CI/deploy warning disappearance remains post-push confirmation)

## Этап 182. `get_payments` date range hotfix — `done`

Источник: production feedback `#18` от 2026-06-26 и real API/MCP repro на свежем платеже в `devtr6`: `get_revenue_summary(date_from=date,date_to=date,mode="received")` видит проведённый платёж за день, а `get_payments(date_from=date,date_to=date,status="exec")` возвращает пусто из-за `create_date <= YYYY-MM-DD` для timestamp-поля.

Цель: привести `get_payments` к той же whole-day half-open timestamp range semantics, что и `get_revenue_summary`, чтобы drill-down по платежам совпадал с дневной выручкой.

- 182.1 PRD/research: reproduce on MCP + direct real API, document facts and planned fix. — `done`
- 182.2 Implement `get_payments` half-open date range + validation. — `done`
- 182.3 Regression tests and targeted checks. — `done`
- 182.4 Full checks, audit, review gates, commit/push/deploy. — `done`
- 182.5 Production feedback closure for report `#18`. — `done`

## Этап 183. Report AI upstream contract sync — `done`

Источник: исследование 2026-07-03 свежих изменений Vetmanager Report AI в закрытом репозитории `vetmanager-extjs` и real API checks на `devtr6`. Upstream поднял лимиты (`INTENT_MAX_LENGTH=20000`, `DATA_ROW_LIMIT=10000`), добавил штатный `csv_export_url`, включил `allow_rest_api=1` для AI-отчётов через runtime insert и миграцию existing reports, активировал `needs_confirmation`/candidate confirm flow, добавил `preview_example_row`, исправил view alias/CTE ветку `SubqueryExpander` для ABC/XYZ/goods сценариев.

Цель: синхронизировать MCP tools, prompts, descriptions, docs, tests и known issues с новым upstream contract, не ломая безопасный Report AI workflow и не выдавая raw SQL/PII.

Подтверждённые факты:
- Real API `devtr6` принимает `intent_text` длиной 1200 символов; старый upstream blocker `1000` больше не воспроизводится.
- Saved AI report `job_id=2/report_id=84` отдаёт `/data` с `csv_export_url`; `StartReport` возвращает `report_file_id`, `reportFile` возвращает `html_file`, `csv_file`, `csv_semicolon_file`, `xlsx_file`.
- New jobs `44`/`46` перешли в `needs_confirmation` с candidate `report_id=84`; `POST /report-ai-job/46/confirm` перевёл job в `existing_report_matched`, после чего `/data` вернул rows и `csv_export_url`.
- `StartReport` использует HTTP 403 не только для REST-deny, но и для временных states: `Report creating in progress` и `You can not run a report more than 10 minutes`.
- Upstream source/tests показывают fix `SubqueryExpander` для view alias в CTE/повторных упоминаниях, но real e2e goods/ABC/XYZ smoke ещё нужен перед удалением `good.id` workaround.

- 183.1 Создать PRD stage 183: зафиксировать upstream evidence, real checks, scope, risks, acceptance criteria, no-raw-SQL/no-PII boundary и backward compatibility. — `done`
- 183.2 Обновить MCP Report AI limits: `tools/report_ai.py::INTENT_MAX_LENGTH` и tool/doc descriptions `1000 → 20000`; tests на `20000` accepted и `20001` rejected. — `done`
- 183.3 Обновить data contract: descriptions/tests `1000 rows → 10000 rows`; считать `csv_export_url` штатным полем `/report-ai-job/{id}/data`; guidance: `/data` для JSON rows до лимита, полный CSV/XLSX через export. — `done`
- 183.4 Обновить export flow/error handling: `get_report_ai_job_export` больше не описывать как сомнительный fallback для AI reports; различать `StartReport` 403 для not REST-exportable, busy/in-progress и 10-minute/rate-limit retry cases; покрыть tests. — `done`
- 183.5 Усилить `needs_confirmation` flow: descriptions/prompts должны вести агента через candidates → `confirm_report_ai_job_candidate(report_id)` → `existing_report_matched` → `get_report_ai_job_data` без save; добавить mocked full-flow test и opt-in real e2e branch. — `done`
- 183.6 Поддержать `preview_example_row` как safe recognized field: tests, helper wording, явное пояснение что это пример ожидаемой строки, а не реальные данные; не пытаться выводить upstream-internal `analysis_type`/`period_range`. — `done`
- 183.7 Обновить `get_report_ai_prompt_helper` artifact и tool descriptions registry (`tool_descriptions.py`): лимиты, canonical flows, `csv_export_url`, confirm path, export path, bounded polling, safe retry rules. — `done`
- 183.8 Обновить `known_issues` и runtime workaround для `report-ai-goods-good-id-preview`: не удалять; сделать legacy/contour-specific, сузить match rules до явных `good.id`/unknown-column markers, убрать общий `товар`, playbook сначала проверяет status/candidates и retry делает только при real `PREVIEW_FAILED + good.id`. — `done`
- 183.9 Docs/tests: обновить README Report AI section, relevant helper/tests (`test_stage170_report_ai_tools.py`, `test_stage172_report_export_tools.py`, `test_stage157_feedback_kb_seed.py`, descriptions snapshots), добавить goods/ABC/XYZ real smoke follow-up или explicit skipped opt-in fixture. — `done`
- 183.10 Checks/review/commit: targeted tests, full `docker compose --profile test run --rm test`, opt-in real Report AI checks, update `AssumptionLog.md`, audit diff, Spark review, Claude Opus review, повторные проверки после review fixes. — `done` (`uv` full suite passed; after local Docker restart, canonical Docker suite passed: `1236 passed, 1 skipped, 63 deselected`)

## Этап 184. Medical cards date-range listing for daily control — `done`

Источник: production feedback `#20` от 2026-07-01: `get_medical_cards`
требует `pet_id`, поэтому daily control по всем медкартам за дату вынужден
идти через медленные обходы admissions/invoices/card IDs или через Report AI,
который может остаться в queue и не дать same-turn fallback.

Цель: добавить прямой read-only MCP путь для списка медкарт за дату/период
поверх `/rest/api/MedicalCards`, без зависимости от Report AI и без потери
записей из других филиалов.

Ключевые решения:
- Новый tool делать отдельным (`get_medical_cards_by_date` или близкое имя),
  не размывать контракт текущего `get_medical_cards(pet_id=...)`.
- Фильтр филиала `clinic_id` — **опциональный**. По умолчанию искать по всем
  филиалам, чтобы не пропустить важные медкарты/анализы из другого филиала.
  Если пользователь явно просит конкретный филиал, агент передаёт `clinic_id`.
- В tool description явно предупредить: `clinic_id` сужает результат и может
  исключить релевантные записи из других филиалов; для полного daily control
  параметр нужно опускать.
- В ответе возвращать `clinic_filter_applied: true/false`.

- 184.1 PRD/research: проверить real/API shape `/rest/api/MedicalCards` list
  для `date_create` filters и nested `pet`/`doctor`/`invoice`; зафиксировать
  PII/depersonalization policy, date/timezone assumptions, pagination limits
  и критерии закрытия feedback `#20`. — `done`
- 184.2 Реализовать date-range tool: `date` XOR `date_from/date_to`, half-open
  фильтр `date_create >= YYYY-MM-DD 00:00:00` и `< next_day 00:00:00`,
  optional `clinic_id`, deterministic default sort, normalized
  `medicalCards`/`medicalcards` response. — `done`
- 184.3 Добавить bounded pagination/truncation contract: `total`,
  `medical_cards_count`, `truncated`, `limit`, `offset`, echoed date range и
  `clinic_filter_applied`; не терять записи молча. — `done`
- 184.4 Context handling: сохранять upstream nested `pet`/`doctor`/`invoice`,
  если list endpoint их отдаёт; если owner/client context не приходит,
  не добавлять unbounded N+1 в v1, а явно вернуть safe metadata и вынести
  bounded enrichment в follow-up при необходимости. — `done`
- 184.5 Access/docs/prompts: зарегистрировать scope `medical_cards.read`,
  обновить `tool_descriptions.py`, README/assistant guidance и production
  known issue/playbook для feedback `#20`. — `done`
- 184.6 Tests/checks: покрыть границы дня (`00:00:00`, `23:59:59`,
  next-day exclusion), invalid date/range, optional `clinic_id`, отсутствие
  clinic filter by default, response key normalization, pagination/truncation,
  access registry/schema. — `done`
- 184.7 Full workflow: PRD reviews, implementation reviews, targeted/full
  tests, Docker suite, deploy, prod smoke, link feedback report `#20` as fixed
  only after verifying the new tool closes the daily-control use case. — `done`

## Этап 185. High-impact MCP tool description cleanup — `done`

Источник: аудит 2026-07-03 live `mcp.list_tools` (119 tools) и Claude Opus
critique по тому, как внешние LLM выбирают MCP tools. Production feedback `#20`
уже обработан: report linked to known issue `#23` со статусом `fixed`.

Цель: точечно улучшить LLM tool selection и safety для самых рискованных
описаний, не превращая этап в массовую перепись всех 119 tools.

Текущая оценка descriptions: около `7/10`. Сильные стороны — RU/EN synonyms,
осмысленные descriptions у специализированных tools (`get_medical_cards_by_date`,
`get_revenue_summary`, `search_invoice_goods`, `report_problem`). Главные gaps:
слабые safety cues для destructive/broadcast tools, недостаточная взаимная
навигация между похожими tools, Report AI/export state machine описан
prose-only, README tool count расходится с live tool count (`115` в таблице vs
`119` в live export или нужна явная методика подсчёта).

Scope:
- High-impact wording only: destructive/broadcast safety, несколько конфликтных
  clusters, Report AI/export ordering, README count/tests.
- Короткий PRD, без повторного большого исследования всех descriptions.

Out of scope:
- Массовая перепись всех 119 descriptions.
- Изменение tool schemas/params/scopes/access, если не найден явный баг.
- Новые MCP tools или изменение product behavior.
- Полная переработка create/update descriptions для всех сущностей.

Принято/отклонено по Claude Opus:
- Принято: усилить safety wording для `delete_*` и `send_message_to_all`;
  добавить `CHOOSE THIS WHEN / use X instead` в top overlapping clusters;
  прописать preconditions/order для Report AI/export tools.
- Отклонено как scope creep: create/update required-field guidance в этом этапе.
  Этап остался только про safety/disambiguation/order/docs/tests.
- Отклонено как artifact: finding про пустые schemas. Перепроверка показала,
  что FastMCP exposes schemas через `tool.parameters`; нулевая schema только у
  `get_report_ai_prompt_helper`, что ожидаемо.

- 185.1 Short PRD: зафиксировать narrow scope, accepted Claude findings,
  out-of-scope, target tools/clusters и acceptance criteria. — `done`
- 185.2 Safety descriptions: добавить естественное high-impact wording для
  `delete_client`, `delete_pet`, `delete_invoice`, `delete_invoice_document`,
  `send_message_to_all`; явно требовать подтверждение exact record/message и
  советовать более узкие tools (`send_message_to_roles`,
  `send_message_to_users`). — `done`
- 185.3 Top disambiguation clusters: добавить reciprocal guidance только для
  `get_goods` vs `search_invoice_goods`, `get_medical_cards` vs
  `get_medical_cards_by_date`/`get_medical_cards_by_client_id`,
  `get_revenue_summary` vs `get_average_invoice`, `get_clients` vs
  `get_debtors`/`get_inactive_clients`/`get_client_profile`, and
  Report export trio. — `done`
- 185.4 Report AI/export ordering: в descriptions и helper явно прописать
  canonical order, required states/preconditions и sibling selection:
  `create_report_ai_job` → `get_report_ai_job` →
  `confirm_report_ai_job_candidate`/`save_report_ai_job_as_report` →
  `get_report_ai_job_data`; `get_report_ai_job_export` vs
  `start_report_export` vs `get_report_export_file`. — `done`
- 185.5 Optional focused create/update guidance: если не раздувает diff,
  добавить minimum required fields и lookup chain только для
  `create_admission`, `create_medical_card`, `create_client`, `create_pet`
  and optionally `update_admission`; остальное вынести в follow-up. — `stop`
- 185.6 Docs/count/tests: reconcile README “tool count” with live tool count
  or document counting rules; add regression tests for high-impact wording,
  reciprocal disambiguation and Report AI state guidance. Live schema test
  должен проверять `tool.parameters`, не `inputSchema`. — `done`
- 185.7 Workflow: PRD reviews, implementation, targeted/full tests, Docker
  suite, audit, Spark/Claude review, commit/push/deploy; prod smoke лёгкий:
  `/mcp`/`tools/list` wording reached production, без real Vetmanager API smoke. —
  `done`

## Этап 186. Client and payment feedback contract fixes — `done`

Источник: production feedback `#22`-`#25` от 2026-07-08. `get_clients(name=...)`
возвращал слишком широкий список из-за неавторитетного query param `name`;
`get_payments(client_id=...)` падал HTTP 500, потому что реальный Payment REST
endpoint не имеет поля `client_id`.

Цель: привести MCP contracts к фактической Vetmanager модели, не отправлять
неподдерживаемые payment filters и дать отдельный корректный путь для оплат
клиента через `closingOfInvoices`.

- 186.1 PRD/research: проверить `vetmanager-extjs` models/controllers и
  `devtr6` REST shape для Payment/ClosingOfInvoices/Invoice; зафиксировать
  API facts, architecture decision, tests and rollout. — `done`
- 186.2 `get_clients` contract fix: name search через `last_name`,
  `first_name`, `middle_name` filters с merge по `id`; убрать query param
  `name`; regression test. — `done`
- 186.3 `get_payments` contract fix: запретить `client_id` до HTTP,
  обновить descriptions/tests/docs; сохранить прямые payment filters
  `status/create_date/payment_type/invoice_id` where supported. — `done`
- 186.4 Новый `get_client_payment_applications`: читать применения оплат клиента через
  `/rest/api/closingOfInvoices` (`client_id`, `plus_type_document=payment`,
  optional date/status/pet filters), возвращать closing rows with nested
  `plus_payment`/`invoice` and honest pagination metadata. — `done`
- 186.5 Artifacts/docs/access/tests: синхронизировать entity reference,
  tool descriptions, schemas/access registry and real `devtr6` smoke. — `done`
- 186.6 Full workflow: targeted/full checks, audit, review gates, commit/push,
  deploy/smoke and mark production feedback `#24/#25` fixed when verified. —
  `done`

## Этап 189. Activation and onboarding follow-up — `done`

Источник: production product metrics 2026-07-09: 11 accounts total, 1 live за
7 дней, 6 без токенов, 5 без active connection. Это activation gap, а не
runtime bug.

Цель: сделать следующий шаг в `/account` очевидным для владельца аккаунта и
добавить read-only activation funnel в product metrics без изменения auth/token
semantics.

- 189.1 PRD/research: зафиксировать production metrics signal, текущий account
  UI contract, privacy boundary и acceptance criteria. — `done`
- 189.2 Account UI: добавить компактный onboarding status/checklist с
  состояниями integration/token/usage/ChatGPT, без показа секретов и без
  изменения submit flows. — `done`
- 189.3 Product metrics: добавить activation funnel aggregates
  (`connected`, `with_tokens`, `with_recent_usage`, `ready_for_mcp`,
  `with_active_tokens`, `needs_connection`, `needs_token`,
  `needs_client_use`) в JSON/Markdown. — `done`
- 189.4 Tests/checks: HTML regression + product metrics regression +
  viewport/layout check. — `done`
- 189.5 Full workflow: tests, audit, review gates, commit/push/deploy/smoke,
  визуальная проверка landing/login/account. — `done`

## Этап 190. Prometheus and Grafana production observability — `done`

Источник: `/metrics` уже отдаёт Prometheus-compatible process-local counters,
но без Prometheus история теряется при restart и нет графиков.

Цель: добавить безопасный production observability контур для Prometheus/Grafana
без персональных данных в labels и без публичного unauthenticated доступа.

- 190.1 PRD/research: зафиксировать scrape source, privacy boundary, access
  model Grafana через localhost/SSH tunnel или nginx basic auth. — `done`
- 190.2 Добавить Prometheus/Grafana compose services, persistent volumes,
  local-only ports and scrape config for `mcp:8000/metrics`. — `done`
- 190.3 Добавить Grafana datasource/dashboard provisioning для top tools,
  error rate, upstream statuses, business events and activation telemetry. —
  `done`
- 190.4 Update docs/scripts/smoke: README observability notes, product metrics
  command top-5 tool calls, deploy smoke for observability services. — `done`
- 190.5 Full workflow: tests, audit, review gates, commit/push/deploy/smoke,
  проверка Grafana/Prometheus на prod без public PII exposure. — `done`

## Этап 191. Known issue match effectiveness — `done`

Источник: production metrics показывают 0 known issue match events за 30 дней,
хотя есть linked/workaround known issues. Нужно проверить, что KB injection
реально срабатывает и наблюдаема.

Цель: повысить диагностируемость и test coverage match/injection path без
массовой правки production known issues.

- 191.1 PRD/research: описать текущий feedback/known issue flow, active
  workaround clusters and privacy constraints. — `done`
- 191.2 Добавить focused regression для match event write / no-match path and
  active workaround playbook injection where match rules exist. — `done`
- 191.3 Улучшить read-only triage diagnostics: команда/вывод показывает
  matched/no-match/skipped aggregates without raw report text. — `done`
- 191.4 Update docs/metrics notes and AssumptionLog. — `done`
- 191.5 Full workflow: tests, audit, review gates, commit/push/deploy/smoke. —
  `done`

## Этап 192. Focused create/update guidance — `done`

Источник: stopped optional scope 185.5. Без production feedback по write-tools
это низкий приоритет, но можно закрыть безопасно как text-only guidance для
нескольких рискованных create/update tools.

Цель: улучшить LLM tool selection для create/update workflows без изменения
schemas, scopes или runtime write logic.

- 192.1 PRD/research: выбрать только narrow target tools
  (`create_admission`, `create_medical_card`, `create_client`, `create_pet`,
  optional `update_admission`) and document out-of-scope. — `done`
- 192.2 Добавить descriptions guidance: minimum lookup chain, required IDs and
  confirmation expectations, без новых API claims. — `done`
- 192.3 Regression tests for exact wording fragments and tools/list schema
  stability. — `done`
- 192.4 Full workflow: tests, audit, review gates, commit/push/deploy/smoke. —
  `done`

## Этап 193. OAuth disconnect business event allowlist and account activation UX — `done`

Источник: 2026-07-10 inspection: `web_routes_account.py` already calls
`record_business_event("oauth_grant_revoked")`, but `service_metrics.py`
strict allowlist does not include this event. Сейчас disconnect ChatGPT/OAuth
grant отбрасывается как unknown business event and does not appear in
`vetmanager_business_events_total`.

Цель: сделать ChatGPT/OAuth disconnect видимым в Prometheus/Grafana без
добавления персональных данных в labels и без изменения revoke semantics.
Дополнение 2026-07-10: исправить account onboarding checklist после
пользовательского скриншота — шаг "MCP client made at least one request"
показывает `needs_client_use`, хотя запросы уже были, и checklist частично на
английском.

- 193.1 Add `oauth_grant_revoked` to `service_metrics._ALLOWED_BUSINESS_EVENTS`
  and update Prometheus HELP/docs where lifecycle event list is explicit. —
  `done`
- 193.2 Add/extend regression tests: known event increments, unknown event is
  still dropped/logged, and OAuth disconnect call-site uses the allowed event.
  — `done`
- 193.3 Update Grafana/dashboard docs only if the panel hard-codes event names;
  otherwise verify `sum by (event)` picks up the new label automatically. —
  `done` (`ops/grafana/dashboards/vetmanager-overview.json` uses
  `sum by (event) (increase(vetmanager_business_events_total[1h]))` and
  `{{event}}` legend)
- 193.4 Account activation UX bugfix: use `request_count > 0` or any
  `last_used_at` on a currently usable token as "MCP client used", translate
  checklist rows to Russian, and keep viewport/layout regression green. —
  `done`
- 193.5 Full checks, audit, review gates, commit/push/deploy/smoke with
  `/metrics`, registration/account UI, and layout verification. — `done`

## Этап 194. Analytics defaults and activation funnel — `done`

Источник: пользовательский запрос 2026-07-10 после product metrics. Report AI
flow требует `report_ai.write`; этот scope входит в preset `report_ai`
(`Analytics` in UI), но service bearer и ChatGPT OAuth consent default сейчас
остаются `read_only`. Activation funnel есть в product metrics, но Grafana видит
только частичную activation telemetry.

Цель: сделать Analytics default для ручного bearer token и ChatGPT OAuth consent,
добавить подсказку где взять Vetmanager REST API key, и вывести безопасную
aggregate activation funnel в Prometheus/Grafana.

- 194.1 PRD/research: зафиксировать `report_ai` preset boundary, OAuth
  narrowing semantics, help-source path for REST API key, and PII-free Grafana
  labels. — `done`
- 194.2 Account token issuance default: blank `/account/tokens` POST and form
  selected option use `PRESET_REPORT_AI`; full-access confirmation remains
  unchanged. — `done`
- 194.3 ChatGPT OAuth consent default: selected preset is `Analytics`; full
  requested scope narrows to `TOKEN_PRESET_SCOPES[PRESET_REPORT_AI]` unless the
  user explicitly chooses another preset. — `done`
- 194.4 Account UI help: add concise Vetmanager REST API key instructions from
  support-bot-base help without storing or displaying secrets. — `done`
- 194.5 Prometheus/Grafana funnel: export aggregate
  `vetmanager_activation_funnel_accounts{stage=...}` gauges and add dashboard
  panel. — `done`
- 194.6 Tests/checks, audit, Claude review, commit/push/deploy/smoke. — `done`

## Этап 195. Grafana Tool error rate no-data hotfix — `done`

Источник: пользователь сообщил 2026-07-10, что panel `Tool error rate` в
Grafana ничего не показывает. Production `/metrics` показывает
`vetmanager_tool_calls_total` with `outcome="success"`, but no current
`outcome="error"` series, so the PromQL numerator is an empty vector and
Grafana renders No data instead of 0%.

Цель: when there are tool calls and no tool errors, show `0%` Tool error rate
instead of an empty panel.

- 195.1 Update Grafana panel query to zero-fill missing error series with
  `or vector(0)` while keeping denominator guarded by `clamp_min(..., 1e-9)`.
  —
  `done`
- 195.2 Add regression coverage for the no-data-safe query and validate
  dashboard JSON. — `done`
- 195.3 Full checks, review gates, commit/push/deploy/smoke. — `done`

## Этап 196. Activation UX: шаг подключения Vetmanager (мобильный) — `done`

Источник: design/вёрстка review 2026-07-10 по prod-аналитике activation-воронки
(9×400 на POST /account/integration с мобильного, затем успех с десктопа).
Причины: ошибка рендерится в середине длинной страницы и не видна после
перезагрузки; автокапитализация мобильной клавиатуры ломает строго-lowercase
валидацию домена; нет loading-state при живом probe → повторные сабмиты.

Цель: новый пользователь стабильно проходит шаг подключения Vetmanager с
мобильного, видит ошибку/успех и понимает следующий шаг.

- 196.1 PRD/research: зафиксировать причины мобильных 400, scope фиксов и
  acceptance. — `done` (research = design review 2026-07-10; PRD оформлен
  as-built постфактум: `PRD/этап-196-197-199-activation-ux.md`; воркфлоу
  сокращён по явному указанию пользователя)
- 196.2 Нормализация домена server-side (trim + lower + вырезание
  `https://`-префикса и `.vetmanager.ru`-суффикса) + мобильные атрибуты
  инпутов (`autocapitalize`, `autocorrect`, `spellcheck`) + подсказка формата
  под полем (строгий client-side `pattern` сознательно не ставился — он бы
  отклонял ввод, который сервер теперь нормализует; см. AssumptionLog). — `done`
- 196.3 Видимость ошибки интеграции: якорь секции, scroll к `.error`,
  `role="alert"`, русские тексты ошибок с конкретным следующим шагом
  (домен / API key / логин-пароль / где взять ключ). — `done`
- 196.4 Успех тоже ведёт дальше: scroll к success-плашке + CTA «Выпустите
  Bearer token» с якорем на форму токена. — `done`
- 196.5 Анти-даблсабмит: disable кнопки + индикатор «Проверяем подключение…»
  на время probe; show/hide toggle для поля API key. — `done`
- 196.6 Кнопка reauth только при `reauth_required`; визуальная подсветка
  выбранной auth-mode карточки; disabled-стили для заблокированных
  контролов с пояснением причины. — `done`
- 196.7 Tests/checks, audit, review gates, commit/push/deploy/smoke с
  мобильной layout-проверкой. — `done`

## Этап 197. Activation UX: one-click выпуск токена и первый MCP-запрос — `done`

Источник: та же воронка — за 30 дней 3 новых аккаунта выпустили токен, но
только 1 сделал MCP-запрос. Инструкция подключения спрятана в свёрнутый
`details`, копируется только токен без готового конфига, а пустая IP-маска
молчаливо привязывает токен к IP браузера в момент выпуска (activation trap:
первый запрос клиента с другого IP получает молчаливый 401).

Цель: токен выпускается в один клик с безопасными дефолтами, и пользователь
доводится до первого успешного MCP-запроса.

- 197.1 PRD/research: путь token → first request; security-решение по
  дефолту IP-маски (guided «любой IP» vs подсеть) с rationale. — `done`
  (as-built PRD: `PRD/этап-196-197-199-activation-ux.md`; rationale в
  AssumptionLog 2026-07-10)
- 197.2 One-click выпуск для `needs_token`: одна primary-кнопка с дефолтами
  (prefilled имя, 30 дней, Analytics, явный выбор IP с честным
  предупреждением); полная форма — за «Настроить вручную». — `done`
- 197.3 При `needs_client_use` инструкция подключения раскрыта по умолчанию
  и является основным блоком; per-client инструкции (Cursor / Claude Code /
  ChatGPT); кнопка «Скопировать готовый конфиг» (JSON с URL и токеном) +
  событие `token_copied`. — `done`
- 197.4 Индикатор ожидания первого запроса в кабинете (auto-refresh статуса
  activation-чеклиста). — `done`
- 197.5 Tests/checks, audit, review gates, commit/push/deploy/smoke. — `done`

## Этап 198. Activation telemetry: продуктовые события и funnel новых аккаунтов — `done`

Источник: план пользователя 2026-07-10 по activation-аналитике (пункты 1 и 5).
Сейчас failed integration attempts видны только как structured log + метрика
error_class без mobile/desktop и без продуктовой записи по account_id; funnel
этапа 194.5 не выделяет когорту новых аккаунтов и стадии
`integration_failed`/`token_copied`.

Цель: activation-воронка новых аккаунтов видна в Grafana целиком, включая
провалы интеграции и копирование токена, без секретов и PII.

- 198.1 PRD/research: схема продуктового события failed integration attempt
  (причина-класс, auth_mode, mobile/desktop, account_id, без секретов) и
  PII-free labels для Grafana. — `done`
- 198.2 Запись failed/saved integration attempts в продуктовые события +
  событие `token_copied` из UI (этап 197.3) в той же схеме. — `done`
- 198.3 Grafana funnel по новым аккаунтам: registered →
  integration_failed/saved → token_issued → token_copied →
  first_mcp_request. — `done`
- 198.4 Tests/checks, audit, review gates, commit/push/deploy/smoke. — `done`
  (local full suite `1350 passed, 2 skipped, 65 deselected`; final Spark `[]`;
  final Claude Opus `{"findings":[]}`; GitHub Tests `29123674747` success;
  Deploy Prod `29123848025` success; public `/healthz` and `/readyz` ok;
  prod browser registration/integration/token smoke ok; local public `/metrics`
  new-series scrape blocked by unavailable prod metrics token, while remote
  deploy smoke verified `/metrics` with server token)

## Этап 199. Activation-first кабинет — `done`

Источник: design review 2026-07-10. Кабинет — единая длинная страница из семи
секций; до полной активации пользователь ищет следующий шаг скроллом.

Цель: до состояния `ready` кабинет показывает текущий шаг воронки одним
экраном с одной primary-кнопкой; остальные секции свёрнуты/за якорями.

- 199.1 PRD/research: структура activation-first экрана, поведение после
  `ready`, миграция существующих секций. — `done` (as-built PRD:
  `PRD/этап-196-197-199-activation-ux.md`)
- 199.2 Реализация: stepper-заголовок («Шаг N из 3»), показ текущего шага,
  сворачивание метрик/privacy/ChatGPT-секций до активации. — `done`
- 199.3 Tests/checks, audit, review gates, commit/push/deploy/smoke с
  layout-проверкой mobile/desktop. — `done`

## Этап 200. Activation UX deploy hardening и production verification — `done`

Источник: пользователь 2026-07-10 попросил взять уже сделанные этапы
196/197/199, провести ревью, внести правки, прогнать проверки, сделать
production deploy и полностью проверить сервис после выката.

Цель: безопасно выкатить Activation UX в production после полноценного
review-gate и убедиться, что регистрация, интеграция, выпуск токена, первый MCP
запрос и адаптивная вёрстка работают на prod.

- 200.1 Review hardening: убрать expensive upstream probe из
  `/account/activation-status`, экранировать MCP URL в JSON-подсказке,
  ограничить polling/reload в состоянии ожидания первого MCP-запроса. —
  `done`
- 200.2 Review gates: Spark review + Claude Opus review на финальные правки. —
  `done`
- 200.3 Локальные проверки: таргетированные regression tests + полный
  `docker compose --profile test run --rm test`. — `done`
- 200.4 Commit/push, GitHub Actions, production deploy и полный prod smoke
  (регистрация → Vetmanager integration → token issue → first MCP request →
  layout mobile/desktop). — `done`

## Этап 201. ChatGPT Plugin flow docs and OAuth refresh compatibility — `done`

Источник: пользователь 2026-07-12 сообщил, что ChatGPT изменил процесс
добавления MCP apps/plugins, и попросил обновить текст инструкции и выполнить
проверку по workflow.

Цель: инструкция в кабинете соответствует актуальному ChatGPT Plugin /
developer-mode MCP flow, а OAuth discovery/DCR/authorize/token flow совместим
с требованием ChatGPT сохранять подключение через refresh tokens.

- 201.1 PRD/research: сверить текущий текст с официальными OpenAI docs,
  зафиксировать новый Plugin flow и OAuth `offline_access` риск. —
  `done`
- 201.2 Обновить ChatGPT instructions в кабинете и публичный landing copy
  под Plugin directory / Scan Tools / Draft / Refresh wording. — `done`
- 201.3 OAuth compatibility: advertise/accept `offline_access` для ChatGPT
  refresh-token flow без превращения его в MCP tool scope. — `done`
- 201.4 Tests/checks, audit, review gates, commit/push/deploy/smoke. —
  `done`
  (local full suite `1352 passed, 2 skipped, 65 deselected`; final Spark
  `[]`; final Claude Opus `{"findings":[]}`; GitHub Tests `29207415739`
  success; Deploy Prod `29207515367` success; public `/healthz` and `/readyz`
  ok; prod account-page text smoke ok; prod OAuth DCR → authorize/consent →
  token → refresh with `offline_access` ok; prod MCP OAuth `list_tools` ok,
  120 tools)

## Этап 202. ChatGPT OAuth Analytics default и friendly consent UX — `done`

Источник: пользователь 2026-07-12 сообщил, что при авторизации ChatGPT
получает набор прав, но в UI по умолчанию выбран `Analytics`; из-за
пересечения requested scopes с выбранным preset пользователь видит ошибку, что
получены не все права. Дополнительно страница запроса прав выглядит
недружелюбно: технические scopes на английском слишком заметны, а смысл
наборов прав не объяснён простым русским языком.

Цель: ChatGPT по умолчанию запрашивает и получает права `Analytics`; если
пользователь явно выбирает больший preset, ChatGPT получает больший preset.
Consent screen объясняет уровни доступа по-русски, а технический список scopes
остаётся вторичным мелким текстом. `Read only` должен честно покрывать весь
read-only tool surface; `Analytics` должен быть `Read only` + работа с
отчётами, без скрытых недоступных read-инструментов после правок.

- 202.1 PRD/research: зафиксировать текущую модель DCR/authorize/consent,
  источник ошибки insufficient scopes, security boundary между OAuth protocol
  scopes (`offline_access`) и MCP tool scopes. — `done`
- 202.2 OAuth scope semantics: default DCR scope без явного `scope` должен быть
  `TOKEN_PRESET_SCOPES[PRESET_REPORT_AI]`, а consent должен выдавать выбранный
  пользователем preset вместо пересечения с requested scopes; `Full access`
  остаётся только с явным подтверждением. Проверить и при необходимости
  исправить preset coverage: `Read only` = все read scopes/tools,
  `Analytics` = `Read only` + Report AI/report export/report save capabilities.
  — `done`
- 202.3 Consent UX: русифицировать заголовки/кнопки/подсказки; добавить простые
  описания preset-ов (`Аналитик` = всё чтение + отчёты, `Только чтение`,
  `Регистратура`, `Полный доступ`); technical requested scopes показать мелким
  вторичным текстом; browser-check desktop/mobile пройти дважды. — `done`
- 202.4 Tests: обновить OAuth regression tests для Analytics default, explicit
  bigger preset, Full access confirmation, `offline_access` preservation, и HTML
  contract consent copy/technical scopes typography. Добавить registry tests,
  что `Read only` покрывает весь read-only surface, а `Analytics` является
  superset `Read only` + report scopes. — `done`
- 202.5 Checks/review/deploy: targeted tests, full
  `docker compose --profile test run --rm test`, AssumptionLog, audit,
  Spark-review, Claude Opus review, commit/push/deploy/smoke. — `done`
  (local targeted `85 passed, 20 deselected`; local full `1361 passed,
  2 skipped, 65 deselected`; Spark final `[]`; Claude Opus final
  `{"findings":[]}`; pushed `f18864f`; GitHub Tests `29211546167` green;
  Deploy Prod `29211645032` green; production OAuth smoke verified DCR omitted
  scope → Analytics, token effective Analytics scopes, narrow requested scope +
  user-selected `frontdesk` grants frontdesk scopes; production consent HTML and
  Chromium desktop/mobile checks passed)

## Этап 203. Full patient medical profile with owner and invoices — `done`

Источник: пользователь 2026-07-12: запрос «Покажи медицинский профиль Альфа»
вернул сообщение о внутренней ошибке инструмента получения полного медицинского
профиля. Ожидаемый результат: объект с информацией о пациенте, владельце,
5 последних записей в медкарте с датой и 5 последних счетов с датой и списком
товаров/услуг в каждом счёте.

Цель: `get_pet_profile` надёжно отдаёт полный медицинский профиль пациента в
одном агрегированном ответе: patient + owner + последние медицинские записи +
последние счета со строками. Если отдельные вторичные секции недоступны,
инструмент возвращает `partial: true` и `section_errors`, а не ломает весь
ответ.

- 203.1 PRD/research: проверить текущий `get_pet_profile`, Vetmanager API
  контракты `pet.owner_id`, `MedicalCards.patient_id`, `invoice.pet_id` и
  `invoiceDocument.document_id`; зафиксировать сортировки и partial-failure
  semantics. — `done`
- 203.2 Aggregator: расширить `resources/pet_profile.py` — получить pet,
  owner/client, 5 последних medical cards, vaccinations, 5 последних invoices
  и invoice documents для каждого счёта; нормализовать output keys:
  `pet`, `owner`, `last_medical_cards`, `last_invoices`,
  `last_vaccination_date`, `next_vaccination_date`. — `done`
- 203.3 Scope/tool description: сохранить базовые required scopes
  `pets.read + medical_cards.read` для обратной совместимости; owner отдавать
  при `clients.read`, invoices/line items — при `finance.read`, иначе partial
  section_errors. Обновить tool description и prompt `pet_full_profile`, чтобы
  модель выбирала этот агрегатор для «медицинского профиля» пациента. — `done`
- 203.4 Tests: mock e2e для пациента `Альфа`/`pet_id=14` с owner, 5 медкартами,
  5 счетами и строками товаров/услуг; regression на partial failures вторичных
  секций и старые базовые scopes без owner/invoices. — `done`
- 203.5 Checks/review/deploy: targeted tests, full
  `docker compose --profile test run --rm test`, AssumptionLog, audit,
  Spark-review, Claude Opus review, commit/push/deploy/smoke. — `done`
  (local targeted `85 passed, 20 deselected`; local full `1361 passed,
  2 skipped, 65 deselected`; Spark final `[]`; Claude Opus final
  `{"findings":[]}`; pushed `f18864f`; GitHub Tests `29211546167` green;
  Deploy Prod `29211645032` green; production MCP smoke returned 120 tools and
  `get_pet_profile(14)` returned `pet`, `owner`, 5 medical cards and 5 invoices
  with invoice document keys, `partial=false`)

## Этап 204. Legacy ChatGPT OAuth grants honor selected preset — `done`

Источник: пользователь 2026-07-13 сообщил, что после деплоя 202/203 в ChatGPT
повторяется отказ по запросу «Медицинский профиль Альфа», и ChatGPT всё ещё
показывает предупреждение по правам. Production smoke нового OAuth flow был
зелёным, значит проблема в уже выданных до stage 202 OAuth grants/tokens.

Цель: старые ChatGPT OAuth grants, где пользователь уже выбрал preset
(`Analytics`, `Frontdesk` и т.д.), должны на runtime и refresh использовать
effective scopes выбранного preset-а, а не старое intersection значение,
сохранённое в access/refresh token scope до stage 202.

- 204.1 Root cause: подтвердить, что existing grants с `access_preset` могут
  иметь narrow token scope (`clients.read pets.read`), а refresh переиздаёт этот
  narrow scope; runtime также читает scope из access token. — `done`
- 204.2 OAuth refresh/runtime hotfix: вычислять effective scope из
  `OAuthGrant.access_preset`, сохранять OAuth protocol scopes вроде
  `offline_access`, обновлять `OAuthGrant.scopes_json` при refresh и использовать
  effective preset scopes в runtime credentials. — `done`
- 204.3 Regression tests: покрыть старый active access token с
  `access_preset=report_ai` и narrow scope; покрыть refresh такого grant-а,
  который должен вернуть полный Analytics scope и обновить stored grant scopes.
  — `done`
- 204.4 Checks/review/deploy/smoke: targeted tests, full suite, audit, review,
  commit/push/deploy, production smoke старого/narrow grant или эквивалентного
  synthetic сценария. — `done`
  (targeted: new regressions `2 passed`, OAuth file `42 passed`,
  OAuth/runtime/profile `58 passed, 20 deselected`; full suite
  `1363 passed, 2 skipped, 65 deselected`; Spark final `[]`; Claude Opus final
  `{"findings":[]}`; pushed `80aa07c`; GitHub Tests `29237220558` green;
  Deploy Prod `29237428320` green; production synthetic legacy grant smoke
  verified old narrow access token + `access_preset=report_ai` resolves to
  Analytics effective scopes and `get_pet_profile(14)` returns owner, 5 medical
  cards and 5 invoices; refresh returns full Analytics scope + `offline_access`;
  temporary production rows cleaned up)

## Этап 205. Grafana metrics dashboard — `done`

Источник: пользователь 2026-07-20 попросил собрать ещё дашборд метрик после
открытия production Grafana.

Цель: расширить provisioned Grafana dashboard `Vetmanager MCP Overview`, чтобы
в одном месте были видны service health, HTTP, MCP tool calls, upstream
Vetmanager, auth/OAuth/product counters, cache и activation telemetry.

- 205.1 PRD/research: проверить существующий provisioning, datasource и
  экспортируемые Prometheus метрики. — `done`
- 205.2 Dashboard: обновить `ops/grafana/dashboards/vetmanager-overview.json`
  с секциями Service, HTTP, MCP Tools, Upstream Vetmanager,
  Auth/OAuth/Product, Cache, Activation. — `done`
- 205.3 Checks/deploy/smoke: JSON validation, commit/push/deploy, production
  Grafana API smoke для `vetmanager-mcp-overview`. — `done`
  (JSON validation passed; Stage 190 targeted `5 passed, 1 skipped`; production
  Prometheus query validation passed; Spark review accepted windowed HTTP max
  latency finding and rejected invalid `quantile()` finding because production
  Prometheus API validated the query; Claude Opus final `{"findings":[]}`;
  pushed `6983686`; GitHub Tests `29734662835` green; Deploy Prod
  `29734847181` green; production Grafana API returned dashboard
  `vetmanager-mcp-overview` with 29 panels and rows Service, HTTP, MCP Tools,
  Upstream Vetmanager, Auth/OAuth/Product, Cache, Activation)

## Этап 206. Vetmanager host resolution resilience — `done`

Источник: production feedback reports `#26`-`#35` от `2026-07-17`: десять
новых model reports образуют один DNS/host-resolution cluster. MCP runtime не
смог получить данные из Vetmanager для `get_clients`, `get_cassa_closes`,
`get_medical_cards_by_date` и `get_daily_schedule`, хотя сервисные `/healthz`
и `/readyz` на `2026-07-20` зелёные.

Цель: разделить и сделать наблюдаемыми причины billing-api, resolved-host DNS,
connect/read timeout и network failures; улучшить operator-safe diagnostics и
после фикса закрыть production feedback reports `#26`-`#35` одним
verified known issue.

- 206.1 PRD/research + Architecture Critique: current failure path,
  exception taxonomy, logs/metrics inventory, решение по last-known-good
  fallback. — `done`
- 206.2 Failure classification: billing API vs resolved Vetmanager host
  DNS/connect/read/network failures. — `done`
- 206.3 Observability: bounded structured logs/metrics и stable ToolError hints
  без credentials/PII/payload leaks. — `done`
- 206.4 Optional resilience: last-known-good validated origin fallback, только
  если review подтвердит acceptable stale-routing risk. — `done` (rejected: stale routing risk)
- 206.5 Post-fix production closure: deploy smoke, verify metrics/log privacy,
  create/update known issue, link/resolve reports `#26`-`#35`, rerun product
  metrics. — `done`

## Этап 207. OAuth Analytics default for broad-scope clients — `done`

Цель: OAuth consent не должен предвыбирать `Full access`, когда Claude или иной
client запрашивает широкий набор scopes. Без явного выбора пользователя default
остаётся `Analytics`; расширение прав требует ручного выбора и existing
confirmation для Full access.

- 207.1 PRD, architecture/review gates и regression design. — `done`
- 207.2 Изменить default selector без изменения explicit preset semantics. — `done`
- 207.3 Добавить OAuth consent regressions для Claude-style broad scopes. — `done`
- 207.4 Full checks, audit, reviews, deploy и OAuth smoke. — `done`
  (targeted OAuth `44 passed`; full Docker suite `1376 passed, 2 skipped, 65
  deselected`; Spark final `[]`; Claude Opus review found and the follow-up
  fixed the inactive-connection error re-render; user confirmed Claude MCP
  works after deploy. Manus is accepted as compatible without a separate smoke.)

## Этап 208. Активация через ИИ-помощника — `done`

Источник: пользователь 2026-07-31. Главная ценность продукта — подключить
Vetmanager к уже используемому ChatGPT, Claude или Manus; сценарий для coding
agents и разработчиков — вторичный. Аудитория — ветврачи и сотрудники клиник,
далёкие от ИТ.

Цель: пользователь подключает помощника и делает первый успешный запрос без
технических терминов и длинных инструкций.

UX-принципы (Claude Opus review): один экран — одно действие; максимум три
простых шага; крупные элементы для телефона; «подключить», «помощник»,
«данные клиники» вместо MCP/OAuth/token/API; отключение и переподключение всегда
видимы; ошибка объясняет следующий шаг, а не показывает код.

- 208.1 PRD и baseline воронки: описать экраны, короткие тексты и события
  `landing_view → agent_selected → connect_started → consent_completed →
  first_successful_request`; зафиксировать текущую конверсию и время до первого
  запроса по ChatGPT/Claude/Manus. — `done` (сохранена existing aggregate funnel)
- 208.2 Лендинг «Подключить помощника»: заменить hero и главный CTA; три
  крупные карточки ChatGPT/Claude/Manus; выбранный помощник подставляет три
  коротких шага. Пример текста: «Ваш ИИ-помощник теперь знает вашу клинику» /
  «Подключить за 2 минуты». Раздел «Для разработчиков» оставить свёрнутым внизу.
  — `done`
- 208.3 Первый запрос после подключения: экран успеха с названием клиники и
  выбранным помощником, кнопкой «Открыть помощника» и пятью копируемыми фразами
  (например, «Покажи записи на сегодня»). Повторять подсказки в кабинете до
  первого успешного запроса. — `done`
- 208.4 Кабинет «Мой помощник»: сверху статус «Связь активна / прервана / не
  подключено», затем клиника, понятный доступ «только смотрит данные» и
  последние обращения. Действия: «Подключить», «Переподключить», «Отключить».
  Технические ключи и адреса — только в свёрнутом «Для разработчиков». — `done`
- 208.5 Проверки и rollout: mobile-first UI/regression tests, PRD/code review,
  deploy и измерение conversion `consent_completed → first_successful_request`
  и time-to-first-request по помощникам. — `done`
  (browser mobile 375px + desktop; full Docker `1380 passed, 2 skipped, 65
  deselected`; Tests `30628053699` green; Deploy Prod `30628255578` green;
  production landing/login/account smoke passed. Claude OAuth/MCP smoke остаётся
  ручной проверкой пользователя.)

## Этап 209. Упрощение лендинга для клиник — `done`

- 209.1 UI/UX решение и короткие тексты от Claude Opus 5. — `done`
- 209.2 Упростить основной путь и убрать технический жаргон. — `done`
- 209.3 Уточнить доверительные тексты и пометить пример ответа. — `done`
- 209.4 Проверки, review, deploy и production UI smoke. — `done`
  (targeted landing/browser `27 passed`; full Docker suite passed; Spark
  committed diff `[]`; Claude Opus code reviews accepted follow-up fixes;
  Tests `30632743101` green; Deploy Prod `30632962933` green; production GET
  smoke `/`, `/register`, `/healthz`, `/readyz` returned `200`.)
- 209.5 Второстепенно показать Open Source и самостоятельную установку в
  footer-блоке. — `done`
  (targeted landing/browser `27 passed`; полный Docker suite completed without
  reported errors; Spark initial review: 2 low findings fixed; follow-up Spark
  `[]`; Tests `30634398315` green; Deploy Prod `30634621677` green; production
  GET smoke `/`, `/register`, `/healthz`, `/readyz` returned `200`.)

## Этап 210. Дизайн-ревью лендинга и кабинета — `done`

Источник: дизайн-ревью прода 2026-07-31 под тестовым аккаунтом (лендинг 1440 и
390 px, кабинет с 13 токенами и 10 OAuth-подключениями). 17 находок: 5 критичных,
6 заметных, 6 мелочей. Отдельное решение пользователя: сервис всегда бесплатный,
об этом можно заявлять прямо.

Инвариант этапов 208/209 сохраняется: вне свёрнутого блока для разработчиков не
показываются MCP, OAuth, API, Bearer, token/scope.

- 210.1 Лендинг, блок для разработчиков: вернуть аффорданс раскрывашки, вынести
  наружу жаргон-free схему потока, удалить два дубля внутри блока, свести вторую
  dev-раскрывашку из FAQ в основной блок. — `done`
- 210.2 Лендинг, тексты: убрать дублирующую секцию шагов и мета-фразу, починить
  второй `<h1>` и контраст трёх подписей, заявить бесплатность, убрать
  Bearer-жаргон со страницы регистрации. — `done`
- 210.3 Кабинет, язык и кнопки: `button.danger` вместо сплошной терракоты,
  вторичная «Выйти», перевод интерфейса на русский, общие шрифтовые токены и
  шапка, стиль раскрывашек. — `done`
- 210.4 Кабинет, таблицы: предупреждение из ячейки на всю ширину строки,
  разделение рабочих и мёртвых записей, цветные статусы, порядок секций,
  локальное время, размер тач-таргетов. — `done`
- 210.5 Лендинг на мобильном: липкая панель появляется только после ухода
  hero-кнопки и не перекрывает контент. — `done`
- 210.6 Проверки, ревью, deploy и production smoke под тестовым аккаунтом. — `done`

### Этап 210.7. Блок для кодинг-агентов — `done`

Источник: пользователь 2026-07-31 после выката 210. Блок переименовывается в
«Использование с кодинг-агентом», Manus убирается из списка табов этого блока
(в публичном выборе помощников он остаётся), внешний вид внутри блока
причёсывается.

- 210.7 Переименование, сужение до кодинг-агентов и вёрстка внутри блока. — `done`

## Этап 211. Контракт и диагностика очереди Report AI — `done`

MCP-scope завершён безопасным fallback. Это не означает, что `211.2` выполнена:
машиночитаемый upstream contract для очереди, terminal failure/timeout,
retry metadata и различения export blockers не получен и остаётся внешним API
backlog до ответа Vetmanager.

Первоначальный release gate для расширения public API contract остаётся в силе:
TTL/SLA, новые поля, machine-readable queue diagnostics и автоматический retry
нельзя добавлять без подтверждённого upstream contract на test contour.
Пользователь явно разрешил deploy подтверждённого scope `211.3` до ответа:
только source + real-probe wording и safe error mapping без новых полей API,
TTL/SLA или retry automation. Если Vetmanager не предоставит machine-readable
diagnostics, этап переходит на отдельный fallback по подтверждённым MCP-фактам.

User-directed fallback для exact export 403: source guard `Report creating in
progress` действует до 30 минут от создания non-terminal REST export; второй
guard действует до 10 минут. Поэтому после любого из этих двух текстов разрешена
одна новая `StartReport` attempt не ранее чем через 30 минут — без automatic,
immediate или parallel retry и без обещания успеха.

Источник: production feedback `#37` и real-API исследование `2026-08-04` на
тестовом контуре. Новый job оставался `queued` более 2,5 минут без причины,
`report_id` или изменения `updated_at`; `/data` до terminal state возвращает
`409 INVALID_TRANSITION`; export AI report зависит от общего состояния Report
Constructor и может вернуть `403` при long-running/busy запуске.

Подтверждённая внутренняя cleanup policy interactive jobs: stale threshold
`600` секунд и запуск task каждые `300` секунд, то есть штатное фактическое
окно до `failed/PREVIEW_FAILED` — примерно `600–900` секунд. Это не public API
SLA и не должно попадать в user-facing promise без metadata от Vetmanager.

Цель: синхронизировать MCP-описания с актуальным upstream contract и передать
Vetmanager воспроизводимые данные для диагностики worker queue/export, не
маскируя upstream ограничение ложными retry или обещаниями same-turn результата.

Evidence из production feedback:

- очередь/preview: `#15` (ABC/XYZ за 3 месяца), `#19` (date-scoped job),
  `#21` (auto-updating setup) и новый `#37` (grouped KPI) — jobs остаются
  queued и не дают same-turn результат; `#9` ранее зафиксировал indefinite
  queue для inventory report;
- read-only результат: `#16` и high-severity `#17` — после `ready_to_save`
  rows недоступны без сохранения/`report_ai.write`, из-за чего блокируется KPI
  service-line aggregation;
- большой результат/export: `#11` — historical 1000-row cap без pagination;
  текущий contract поднял inline cap до `10000` и добавил CSV path, но real probe
  подтвердил export blocker `403` long-running/busy;
- закрытые регрессии не переоткрывать как новые: `#8` intent limit, `#10`
  narrow save scope, `#7` goods-by-month `good.id` SQL.

- 211.1 PRD и повторяемое исследование: проверить lifecycle `queued → ...`,
  cleanup/worker evidence, `/data` state machine, inline limit `10000` и
  `StartReport`/`reportFile` busy/long-running ветки на test contour; подготовить
  privacy-safe API handoff. — `done` (PRD создан; handoff отправлен в Bitrix24
  `Roadmap API`, message `#434805`; reproducible evidence приложен)
- 211.2 Upstream contract decision: получить и зафиксировать ответ Vetmanager
  по worker queue, terminal failure/timeout status, retry metadata и
  различению export blockers; подтвердить каждый новый API claim на test
  contour. — `stop` (внешний API backlog: ответ `Roadmap API` не получен;
  Stage 211 завершён безопасным fallback без нового API claim)
- 211.3 Контракт MCP: обновить tool descriptions и prompt helper — async queue,
  bounded polling, доступ к rows только из `saved`/`existing_report_matched`,
  `limited=true`/`10000` и export 403 как upstream busy/temporary limit; добавить
  targeted regression tests. Разрешён только source + real-probe подтверждённый
  wording без нового API claim, TTL/SLA или retry automation. — `done`
  (targeted/default Docker и isolated real Report AI smoke прошли; Spark и два
  Claude Opus review закрыты без critical/high)
- 211.4 Частичный release подтверждённого scope: провести push, CI deploy и
  production smoke только для `211.3`; не закрывать этап, не менять known
  issue/reports и не расширять API contract до `done` у `211.2`. — `done`
  (release SHA `e004860`; Tests `30914997709` и Deploy Prod `30915283135`
  successful; production `/healthz` и `/readyz` returned `ok`)

- 211.5 User-directed fallback: выпустить source-backed delayed retry policy
  для двух exact export 403 — одна новая `StartReport` attempt через 30 минут,
  без automatic/immediate/parallel retry; подтвердить tests/review/deploy и
  закрыть этап без ожидания API answer. — `done` (targeted Docker: `63 passed`;
  full default Docker: `exit=0`; deploy/smoke фиксируются после release SHA)

## Этап 212. Корректность activation dashboard и 30-дневного product report — `done`

Цель: устранить расхождение dashboard/report с фактически записываемой
телеметрией и заявленным 30-дневным периодом.

- 212.1 PRD, проверка источников метрик и review gates. — `done`
- 212.2 Grafana: показывать в `Activation events` только persisted
  `ActivationEvent`; funnel stages оставить отдельной метрикой. — `done`
- 212.3 Product report: считать top accounts по успешным запросам за 30 дней
  и честно обозначить период. — `done`
- 212.4 Regression tests, полный suite, audit, review, commit/push и CI. — `done`

## Этап 213. Синхронизация статусов Roadmap и PRD — `done`

Цель: привести текущие управленческие артефакты к фактическому состоянию
выполненных этапов и явно отделить закрытый MCP-scope от внешних upstream
blockers.

- 213.1 Сверить статусы всех этапов Roadmap с явными статусами и ссылками в
  PRD; исправить подтверждённые рассинхронизации. — `done`
- 213.2 Закрыть этап 172 в MCP-scope с ссылкой на внешний лимит
  `intent_text=1000`; не выдавать остановленный upstream work за выполненный.
  — `done`
- 213.3 Уточнить статус 201, cross-references 196/197/199 и честную границу
  завершённого MCP-scope этапа 211. — `done`

## Этап 214. Baseline покрытия тестами — `done`

Цель: измерять coverage существующего test contour, публиковать читаемую сводку
и XML-артефакт в CI без порога, который превращал бы baseline в build gate.

- 214.1 PRD/research: определить scope исходников, формат отчётов и способ
  публикации без заметного дублирования test run. — `done`
- 214.2 Локальный test runner: запускать coverage, печатать summary и писать
  `coverage.xml`; добавить конфигурацию и regression check. — `done`
- 214.3 CI: вывести summary job и загрузить XML-артефакт. — `done`
- 214.4 Full checks, audit, reviews, commit/push и измерение времени. — `done`

## Этап 215. Privacy-safe выдача сотрудников — `stop`

Источник: feedback report `#39`. Инструменты чтения сотрудников не должны
возвращать credential, authentication/access metadata или лишние персональные
данные из ответа Vetmanager.

- 215.1 PRD, сверка схемы `user`, privacy projection и regression design. — `done`
  (после внешней причины блокировки пользователь явно разрешил локальную
  реализацию без push; контракт полей ответа API уточнён пользователем)
- 215.2 Проецировать все read-ответы `tools/user.py` на allowlist аналитических
  полей. — `done`
- 215.3 Добавить регрессии обеих read-ручек, аудит соседних `crud_list`
  инструментов, проверки, review и release gate. — `done`
  (external review из обычной shell-сессии передал три finding'а; все приняты
  и исправлены. Push ожидает отдельного решения Владимира.)
- 215.4 По решению Владимира: вернуть email/phone/cell_phone сотрудникам,
  убрать только client.passport_series denylist-ом и зафиксировать сохранение
  supplier ИНН/банковских реквизитов. — `done`
- 215.5 По решению Владимира: пропускать неизвестную форму user `data` с
  runtime warning; контрактные `user`/`users` оставить на allowlist. — `done`
- 215.6 Endpoint-аудит client/user output: закрыть passport_series в debtors
  и owner pet profile; сохранить error diagnostics прямых user responses. — `done`
- 215.7 Исправить projection одиночного user response под подтверждённый
  API envelope и выровнять contract fixtures. — `done`
- 215.8 Централизовать рекурсивное удаление `passport_series` в output wrapper
  всех MCP-инструментов; убрать локальные дубли и покрыть nested records. — `done`
- 215.9 Централизовать denylist вложенных учётных полей staff по OpenAPI и
  покрыть invoice/hospital/cassaclose regressions. — `done`
- 215.10 Уточнить границы глобального privacy wrapper: scoped staff keys,
  сериализуемые значения и структурные ToolError до augmentation. — `done`
- 215.11 Сохранить type/traceback подклассов ToolError и JSON-сериализацию
  Pydantic output в глобальном privacy wrapper. — `done`
- 215.12 Восстановить feedback augmentation для подклассов ToolError и
  заменить source-grep проверкой поведения wrapper. — `done`

## Этап 216. Корректная оценка structured output внешнего ревью — `done`

- 216.1 Исправить criteria и эталонный Claude structured-review pipeline по
  JSON-конверту `.result`; добавить prompt constraint на thinking. — `done`
- 216.2 Исправить приоритет отрицания schema-проверки; проверить пять
  acceptance cases через `jq`. — `done`

## Этап 217. Тестируемый review-gate и known issue matching — `done`

- 217.1 Вынести validation review envelope в CI-покрытый скрипт. — `done`
- 217.2 Сохранить tool-equality prefilter для rules matching и допустить
  exact fingerprint matching как отдельную альтернативу. — `done`
- 217.3 Вызывать review validator как исполняемый скрипт и покрыть
  документированную команду smoke-тестом. — `done`
- 217.4 Сохранить tool boundary для rules matching, допуская multi-tool issue
  только при exact fingerprint; добавить отрицательную регрессию. — `done`

## Этап 218. Evidence попыток внешнего ревью — `stop`

- 218.1 Добавить runner, который сохраняет raw envelope и context каждой
  попытки вне рабочей копии. — `done`
- 218.2 Покрыть успешный и неуспешный outcome, обновить workflow и зафиксировать
  измеренный запас output budget. — `done`
- 218.3 Полные проверки, audit, external review, commit и push. — `stop`
  (два валидных Claude code/diff review нашли и закрыли findings; перед push
  нужен новый clean review по решению пользователя).

## Этап 219. Наблюдаемость Report AI и агентский workflow — `done`

Источник: разбор 39 feedback reports. Цель — измерить полный MCP-наблюдаемый
Report AI lifecycle и подготовить конкретные MCP-only улучшения поверхности,
не реализуя предложения до изучения метрик.

- 219.1 PRD, API-only исследование текущей поверхности и review gates. — `done`
- 219.2 Инструментировать вызовы, lifecycle, terminal outcomes, stage/export duration; не менять существующий long-queued counter. — `done`
- 219.3 Покрыть mock tests, README metrics contract, проверки и audit. — `done`
- 219.4 Зафиксировать отдельные MCP-only предложения по feedback без их реализации. — `done`

## Этап 220. Report AI: даты в обезличивании и дисциплина агента — `done`

Источник: живая проверка шести Report AI отчётов 2026-08-16. Цель: сохранить
даты/время в свободном тексте обезличенного MCP-ответа и дать агентам короткие
практические правила работы с пустыми результатами и асинхронной очередью.

- 220.1 PRD, review gates и test-first регрессии для форматов даты/времени,
  телефона рядом с датой и helper-текста. — `done`
- 220.2 Защищать от phone redaction только даты с допустимыми числовыми
  диапазонами, сохранив privacy-first при пересечении. — `done`
- 220.3 Кратко обновить `get_report_ai_prompt_helper`: zero rows как
  результат, проверка исходных записей, default при недоступном уточнении,
  узкие последовательные jobs и наблюдаемый порядок ожидания. — `done`
- 220.4 Пройти table-driven regression, full local checks и commit без push.
  — `done` (external review и push по явному указанию пользователя
  остаются за ним)
- 220.5 Уточнить назначение `preview_example_row`, правило последовательных
  jobs и оценку будущей MCP-защиты без реализации. — `done` (проверки
  выполнены локально; ревью и push остаются за пользователем)
- 220.6 Добавить компактные always-visible guardrails для последовательных
  jobs и пустого результата в tool descriptions. — `done` (проверки и commit
  выполнены локально; ревью и push остаются за пользователем)
- 220.7 Сверить описания с privacy-contract и добавить правило для отказа
  Report AI. — `done` (проверки и commit выполнены локально; ревью и push
  остаются за пользователем)
- 220.8 После review сохранить прежний routing guidance в описаниях и
  подтвердить privacy-contract endpoint-level regression fixtures. — `done`

## Этап 221. Клиническая глубина профиля пациента для демо — `done`

Цель: к вебинару 20.08.2026 вернуть в `get_pet_profile` полную доступную
клиническую историю с проверяемой полнотой и человекочитаемыми диагнозами,
не поручая модели догадываться по обрезанным сырым картам.

- 221.1 Real-API исследование шести демо-вопросов и PRD/review gates. — `done`
- 221.2 Полная bounded история, метаданные полноты и титулы диагнозов в
  `get_pet_profile`. — `done`
- 221.3 Безопасный поиск пациента по кличке с явной неоднозначностью. — `done`
- 221.4 Регрессии, полный mock/real contour, audit, review, commit и push. — `done`

## Этап 222. Врач последнего визита в inactive pets — `done`

- 222.1 Вернуть doctor_id/name из invoice и medical-card путей без per-pet
  calls. — `done` (ревизия 28.08.2026: `tools/pet.py` отдаёт `doctor_id`,
  `doctor_name` и `doctor_resolution`; оба источника визита — `invoice` и
  `medcard` — проставляют врача, неразрешённые id добираются **одним** запросом
  `/rest/api/user` с фильтром `IN`, per-pet вызовов нет. Тест —
  `tests/test_inactive_pets.py::test_inactive_pets_doctor_sources_are_projected_without_page_cutoff`,
  коммит `9e98ecc`. Живой вызов инструмента на проде 28.08.2026: пять питомцев,
  оба источника, у всех `doctor_resolution=resolved`.)

## Этап 223. Полнота выдачи inactive pets — `done`

`get_inactive_pets` возвращает «топ N» и молчит о том, что список обрезан.
В ответе `limit_applied: 50` и пятьдесят записей — по этим двум числам нельзя
отличить «в окне ровно пятьдесят питомцев» от «их пять тысяч, вы видите
первые пятьдесят». Модель, читающая такой ответ, честно скажет пользователю,
что нашла всех.

Разбор 02.09.2026 добавил к исходной формулировке три факта: набор
обрывается в том числе **посередине клиента** — остальные питомцы того же
владельца выбрасываются без следа; `totalCount` апстрим уже присылает, а
помощник его выбрасывает; тот же дефект у соседнего `get_inactive_clients`,
и оба инструмента делят один помощник.

- 223.1 `fetch_inactive_clients_page` возвращает `totalCount` апстрима. — `done`
- 223.2 `get_inactive_clients`: `total_in_window` и `truncated`. — `done`
- 223.3 `get_inactive_pets`: `clients_total_in_window`, `truncated` и
  `truncation_reason`. Обрезка определяется точно, набором `limit + 1`. — `done`
- 223.4 Описания инструментов называют новые поля. — `done`
- 223.5 Живой вызов обоих инструментов на `devtr6` с приложенным ответом. — `done`

## Этап 224. Размер длинного pet profile — `done`

**Решение владельца 05.09.2026: отдавать кратко, остальное по запросу.**
Не постраничная выдача той же горы, а короткий профиль с тем, что нужно почти
всегда, и отдельный вызов за подробностями. Порции решают размер одного ответа,
но не отвечают на вопрос «что здесь вообще важно»: агент всё равно вытянет все
страницы, чтобы не пропустить.

- 224.1 Краткий профиль по умолчанию. Замер показал, что дело не в длине
  истории: анкета питомца с четырьмя медкартами и четырьмя счетами весила около
  14 КБ, потому что одни и те же записи повторялись — владелец шесть раз,
  питомец пять, а счёт ещё раз внутри каждой своей позиции. Повторы сняты,
  справочники позиции сжаты до названия, цены и количества. — `done`
- 224.2 Подробности отдельным вызовом, по названному разделу, а не «дай ещё».
  Новый инструмент не заводился: подробности берутся существующими
  (`get_medical_cards_by_date`, `get_invoices`, `get_invoice_documents`). Ещё
  один путь к тем же данным повторил бы ошибку, из-за которой агент ходит
  циклом. — `done`
- 224.3 В кратком ответе видно, что осталось за кадром и как это получить:
  раздел `more_details` с именем инструмента, аргументами и числом показанного
  против общего. Счётчики `*_total` остались на месте. — `done`

## Этап 225. Диагноз в медкарте — ссылка, а не текст — `done`

Источник: живой прогон 23.08.2026 после выкатки этапа 245. На стенде
`devslon67` правка карты с диагнозом отвечала

```
HTTP 500 — Internal Server Error:
Cannot assign int to property Entity\MedicalCard\Diagnoses::$diagnoses of type array
```

Тогда из этого был сделан вывод: стенды на разных сборках, дефект чужой.

**Проверка 01.09.2026 на `devtr6` этот вывод не подтвердила.** Отказ
воспроизводится и там, и зависит он от того, что клиент кладёт в поле
`diagnos` запроса, а не от сборки и не от содержимого карты. Наблюдаемый
контракт: `diagnos` хранит JSON-массив строкой `[{"id": 32, "type": 1}]`, где
`id` — из `/rest/api/MedicalCards/AllDiagnoses`, а `type` — из справочника
`diagnos_types` (1 окончательный, 2 предварительный, 3 дифференциальный,
4 вероятный). Свободный текст живёт в отдельном поле `diagnos_text`.

Из 500 нашёлся дефект крупнее: наши же инструменты объявляли `diagnosis` как
текст диагноза и клали его прямо в `diagnos`. Значит модель, делающая ровно
то, что просит докстринг, получала `201` и молча портила клиническую запись.
Видимый отказ оказался меньшей из двух бед.

- 225.1 Сообщено в Ветменеджер 01.09.2026: три пункта — 500 вместо 400 на
  числовом `diagnos`, приём любой строки без валидации, потеря `diagnos_text`
  при создании карты. Адресат — Bug Triage Lead, приоритет за ней. — `done`
- 225.2 Формат, который сохраняет диагноз и не роняет апстрим, найден:
  JSON-массив объектов `{"id", "type"}`. Матрица из девяти форм снята живыми
  вызовами на карте `818`. — `done`
- 225.3 Внятный отказ вместо голого 500: проверено живым вызовом 23.08.2026 —
  карта 2 с `diagnos=19` возвращает текст «запись не сохранена, диагноз чистить
  ради обхода нельзя», карта без диагноза обновляется. — `done`
- 225.4 Диагноз `126` у карты 6 на `devslon67` стёрт при проверке 23.08.2026.
  Восстанавливать не нужно — решение владельца: стенд тестовый, данные там
  расходный материал. — `stop`
- 225.5 Контракт диагноза в инструментах записи: `diagnosis_ids` со ссылками
  на справочник, `diagnosis_type` из `diagnos_types`, `diagnosis_text`
  отдельно. Старый `diagnosis` оставлен ловушкой совместимости: отвечает
  отказом с подсказкой, в карту не пишет. — `done`
- 225.6 Сторож формы: в `diagnos` уходит только массив, собранный нашим кодом;
  значение, разбираемое как целое, отклоняется до запроса. Строгий тип
  идентификатора в схеме — иначе `True` становится ссылкой на диагноз 1. — `done`
- 225.7 `diagnos_text` при создании карты теряется: `POST` отвечает `201`, поле
  пустое, тот же `PUT` его сохраняет. `create_medical_card` его отклоняет и
  называет рабочий путь. — `done`
- 225.8 Живой прогон на `devtr6`: карта создана инструментом, диагнозы
  записаны и заменены, заметка поставлена правкой, четыре недопустимых ввода
  отклонены до запроса. — `done`
- 225.9 Причина отказа на `devslon67` осталась непроверенной: REST-ключа от
  стенда нет, пишущих инструментов через bearer-токен не выдано. Дефект
  формата самостоятелен и достаточен для правки нашего контракта, но вторую
  причину на том стенде он не исключает. — `stop`

## Этап 226. Надёжность внешнего Claude review — `done`

- 226.1 Починить пустой verdict evidence в review runner. — `done`

## Этап 227. Универсальный OAuth consent для MCP-клиентов — `done`

- 227.1 Передавать в CSP consent flow только origin валидированного redirect URI. — `done`
- 227.2 Сделать consent и кабинетные инструкции нейтральными к MCP-клиенту. — `done`
- 227.3 Добавить CSP/UI регрессии, полный Docker прогон, аудит и commit без push. — `done`
  (продакшен deploy/smoke подтверждён владельцем; full runner на
  зафиксированном дереве выполняется владельцем отдельно)

## Этап 227a. Активационная телеметрия PostgreSQL — `done`

- Один expression `coalesce` для select/group_by, PostgreSQL regression и CI job. — `done`

## Этап 228. Полировка OAuth consent и MCP-кабинета — `done`

- 228.1 Исправить типографику metric и conditional full-access confirmation с CSP nonce. — `done`
- 228.2 Упорядочить и унифицировать секции MCP-кабинета, добавить Claude copy. — `done`
- 228.3 Добавить регрессии, полный Docker прогон, аудит и commit без push. — `done`

## Этап 228a. Наблюдаемость вызовов инструментов — `done`

- Tool-call dashboard, retention 365d и No data для account-age. — `done`

## Этап 229. Post-deploy проверка живым вызовом инструмента — `done`

- Public MCP initialize → tools/list → read-only tools/call после deploy. — `done`

## Этап 230. Рестарт не рвёт клиентские сессии — `done`

Источник: три воспроизведения `RuntimeError: Event loop is closed` (Sentry
PYTHON-1) — 21.08 в 13:19 и 14:36, 22.08 в 19:44 МСК, каждое в момент выкатки.
Стек одинаковый: `sqlalchemy asyncpg._terminate_graceful_close` →
`asyncpg.connection.close` → `_cancel_current_command` →
`asyncio/base_events.py:_check_closed`. То есть пул asyncpg закрывается, когда
event loop уже остановлен. Транзакция — `GET /readyz`.

Второе доказательство того же корня: PYTHON-6
`ASGI callable returned without completing response` 22.08 в 19:43:58, за десять
секунд до PYTHON-1 в ту же выкатку. Запрос оборвался на середине ответа — то
есть рвутся не только healthcheck-и, но и живые вызовы.

Механизм: `scripts/deploy_server.sh:251` делает
`compose up -d --force-recreate --no-build mcp`, при этом ни у одного сервиса в
`docker-compose.yml` не задан `stop_grace_period` — действует умолчание Docker:
SIGTERM, десять секунд, SIGKILL. Штатного завершения (закрыть пул до остановки
loop, дать долететь активным запросам) в приложении нет.

Почему это важно именно сейчас: сервис живой, к нему подключены интеграции
Claude и ChatGPT по streamable-http, и каждая выкатка рвёт активные сессии
клиник.

- 230.1 Обработчик SIGTERM: закрыть пул asyncpg и остальные async-ресурсы до
  остановки event loop; проверить, что `_terminate_graceful_close` больше не
  вызывается на закрытом loop. — `done` (`server.py:_runtime_lifespan` →
  `_graceful_shutdown` → `shutdown_storage`, который делает `engine.dispose()`
  на ещё живом loop; за ним закрываются http-клиент, брейкеры, резолвер
  биллинга и rate-limit backend.)
- 230.2 Дать активным запросам завершиться: задать `stop_grace_period` для
  сервиса `mcp` осознанным значением и перестать принимать новые соединения на
  время слива. — `done` (`docker-compose.yml`: `stop_grace_period: 45s` при
  `timeout_graceful_shutdown=20` у Uvicorn — окно контейнера заведомо шире
  окна слива.)
- 230.3 `/readyz` во время остановки обязан отвечать «не готов» кодом ответа, а
  не падать исключением. — `done` (`_DrainingUvicornServer.handle_exit` ставит
  `begin_draining()`, `web_routes_system.readiness_check` при `is_draining()`
  отдаёт 503 `shutting_down` до обращения к хранилищу.)
- 230.4 Проверка под нагрузкой: рестарт при активных запросах не даёт ни
  PYTHON-1, ни PYTHON-6; зафиксировать evidence прогона. — `done`
  (23.08.2026: выкатки `bd31183` и промежуточная — `session_count=5` каждая,
  новых PYTHON-6 ноль; PYTHON-1 не растёт с 22.08.)

Ревизия 28.08.2026: PYTHON-1 — три события, последнее 22.08.2026 19:44 UTC,
то есть ни одной выкатки после этапа 230 он не пережил. Остаточный обрыв
ASGI-ответа живёт в пункте 237.4 и закрывается там, а не здесь.

## Этап 231. Развести деплой кода и деплой наблюдаемости — `stop`

Заведён 23.08.2026 одним заголовком, без декомпозиции, и в таком виде провисел
в очереди до разбора 02.09.2026. Закрыт без работы, потому что обе его половины
разошлись по другим местам:

- деплой кода от правки документации разведён этапом 254 — коммит, не трогающий
  ничего из образа, больше не пересобирает прод;
- наблюдаемость (алертинг, дашборды) ставится на сервере вручную и в
  репозитории следов не оставляет — своего деплоя отсюда она не получает.

Собственного содержания у этапа не осталось. Возвращать — только с
декомпозицией, иначе он снова будет висеть заголовком.


## Этап 232. Что мы публикуем, не заметив этого — `done`

Формулировка «подготовиться к open source» была неверной: репозиторий
**открыт с 27.02.2026**, MIT, публичный на GitHub. Значит вопрос не в
подготовке, а в том, что мы публикуем прямо сейчас, не принимая об этом
решения. `Roadmap.md`, `AssumptionLog.md` и 254 PRD уезжают в открытый доступ
тем же коммитом, что и код.

Аудит 24.08.2026 по трекаемым `*.md` разложился на уровни.

**Уровень 1 — дословный чужой код и описание внутренней реализации.**
Один файл, `Roadmap.md`, всё внесено 23.08.2026 при разборе обратной связи:
фрагмент контроллера Ветменеджера, имена классов и методов, внутренняя логика
слияния тела запроса с записью. Прямое нарушение правила «читать исходники
можно, переносить в проект — только публичные контракты». Исправлено в тот же
день: переписано на язык наблюдаемого поведения — что API требует и что
возвращает, без кода и имён классов.

**Уровень 2 — карта закрытого репозитория.** Десять файлов ссылаются на пути и
имена классов `vetmanager-extjs`: `application/src/Components/ReportConstructor/AI/PromptBuilder.php`,
`PiiFieldsRegistry.php` и подобные. Это не код, но это архитектура закрытого
продукта, опубликованная как побочный эффект оформления источников. Появилось
задолго до 23.08 — это установившаяся практика, а не разовая оплошность.
Решение владельца: публиковать осознанно или убрать.

**Уровень 3 — локальные пути машины** (абсолютный локальный префикс разработчика) в семи
файлах и имена тестовых стендов в семи. Раскрытия почти нет, но это мусор,
по которому видно, что документ писался не для читателя.

**Отдельный вопрос — поза проекта.** `Roadmap.md` на 4806 строк,
`AssumptionLog.md` на 12428, 254 PRD, всё по-русски, `CONTRIBUTING` нет.
Для внешнего читателя это не приглашение, а стена. Нужно решить, чего мы
хотим: «исходник открыт, но проект наш» или «ждём контрибьюторов». Это разная
работа, и вторая заметно дороже.

- 232.1 Уровень 1 убран из `Roadmap.md`, `AssumptionLog.md` и PRD 245, 248. — `done`
- 232.2 Автоматическая проверка в `pre-commit`: новые PHP-маркеры чужой
  реализации не попадают в добавленные строки staged diff. — `done`
- 232.3 Решение по уровню 2: публиковать карту закрытого репозитория или
  убрать. — `done` (закрыт решением 232.6: публикуем осознанно)
- 232.4 Локальные пути вычищены; осмысленные имена тестовых стендов оставлены. — `done`
- 232.5 Поза проекта определена: исходник открыт, проект наш. Ждём issues и
  реальной эксплуатации, разработка и поддержка остаются за нами.
  `CONTRIBUTING` и англоязычная точка входа поэтому не нужны. — `done`
- 232.6 Решение по уровню 2: публикуем осознанно. Взамен — правило для
  агентов: чужая реализация в документы не переносится, только наблюдаемое
  поведение контракта. — `done`
- 232.7 Отдельная проверка на опасное раскрытие, а не на приватность вообще:
  что из опубликованного помогло бы получить доступ к Vetmanager. Проведена
  24.08.2026, результаты переданы владельцу вне репозитория. — `done`
- 232.8 Значение bearer в тестовой фикстуре заменено на заведомо синтетическое. — `done`

Этап закрыт 24.08.2026 выкаткой `63d41ea`: хук против раскрытия чужой
реализации в проде, CI и Deploy Prod зелёные. Остаточный риск по ключу
из истории git принят владельцем — ротация не проводится, доступ ограничен
одним тестовым стендом.

## Этап 233. Точная причина отказа подключения интеграции — `done`

Источник: разбор 21.08.2026 четырёх `integration_failed` за 30 дней. Причину
трёх из них восстановить не удалось: `vetmanager_error` — корзина, в которую
сваливаются upstream 4xx/5xx, сетевые ошибки и внутренний fallthrough
«Failed to resolve host after N attempts». В моменты падений не записано ни
одного upstream-запроса, то есть исключение поднималось до HTTP-вызова либо на
неинструментированном пути.

- 233.1 Разбить `vetmanager_error` на `upstream_4xx`, `upstream_5xx`, `network`
  и `internal` в `ACTIVATION_REASON_CLASSES` и в классификаторе. — `done`
- 233.2 Инструментировать пути, которые сейчас молчат: каждая неуспешная
  попытка подключения обязана оставлять запись upstream-метрики. — `done`
- 233.3 Писать `status_code` и `error_class` в структурный лог события отказа,
  не раскрывая ключей и паролей. — `done`
- 233.5 Домен клиники оставить доступным для incident triage; IP-адреса
  санитайзить в tracking и маскировать до сети в structured logs. — `done`

## Этап 234. Ошибки и логи переживают рестарт — `done`

Источник: тот же разбор. Логи июльских падений исчезли при пересоздании
контейнера 21.08 в 14:30: драйвер `json-file` без ротации и без выноса наружу,
`ERROR_TRACKING_DSN` на проде не задан. Код error tracking готов с этапа 89
(`send_default_pii=False`, санитайзер, `sentry_sdk` в образе), не хватает
только проброса переменных в контейнер.

- 234.1 Пробросить `ERROR_TRACKING_DSN`, `ERROR_TRACKING_ENVIRONMENT` и
  `ERROR_TRACKING_TRACES_SAMPLE_RATE` в сервис `mcp` в `docker-compose.yml`;
  задокументировать в README. — `done`
- 234.2 Настроить хранение логов контейнера: ротация и срок жизни, переживающие
  пересоздание. — `done`
- 234.3 Проверить на живом событии, что в трекинг не утекают домены клиник,
  email и токены. — `stop` (вынесено в этап 281: проверка не сделана, а внутри
  закрытого этапа её не было видно)

## Этап 235. Контракт фильтров у list-инструментов — `done`

Источник: Sentry PYTHON-5, два независимых инцидента 22.08.2026 (03:56 и 12:59
МСК). Клиент фильтровал `get_cassa_closes` по полю `close_date`, upstream ответил
`HTTP 406 — Invalid filter item name`. Правильное имя — `date`, но взять его
модели неоткуда: из 121 инструмента 38 принимают `filter`, и только у 5 в
докстринге назван хоть один допустимый property. Остальные 33 вынуждают модель
угадывать имена колонок.

Проверено перед постановкой: маппинга имён в passthrough-пути нет. `filters.py`
(`as_dict_list`, `build_list_query_params`) и `tools/crud_helpers.py` передают
`property` в upstream дословно. Инструменты с уже сделанным маппингом —
отдельное семейство, они принимают дружественные параметры (`date_from`/`date_to`
в `get_medical_cards_by_date`, `document_id` в `get_invoice_documents` из этапа
161, `doctor_id` в `get_doctor_free_slots`) и `filter` наружу не отдают. Их
контракт не трогать.

Исходники Vetmanager (`vetmanager-extjs`) читать можно и нужно — они помогают
понять сущность. **В репозиторий переносится только публичный контракт**: имена
полей, которые принимает REST API и которые подтверждены пробой на `devtr6`.
Внутренние детали реализации, схема БД, бизнес-логика из PHP-моделей в репозиторий
не попадают. Рабочий метод сбора кандидатов, не требующий исходников вовсе: одна
запись через `limit=1`, её скалярные ключи — список кандидатов, каждый
подтверждается пробой.

Probe-эталон на `devtr6` от 22.08.2026: у `cassaclose`, `payment` и `invoice`
фильтруется каждое возвращаемое скалярное поле, отказов нет; контрольное
несуществующее `close_date` даёт детерминированный 406 с именем поля в тексте.

- 235.1 Инвентаризация 38 инструментов с `filter`: endpoint, семейство
  (passthrough или маппинг), пересечения с именованными параметрами `extra`
  (`name` в `get_goods`, `campaign` в `get_message_reports`). Текущий
  AST-инвентарь нашёл 36 зарегистрированных инструментов; расхождение с
  historical count зафиксировано в PRD. — `done`
- 235.2 Probe-скрипт в `scripts/`: по endpoint снимает поля из ответа API и
  проверяет фильтруемость каждого; печатает только имена и статусы, без
  значений и секретов. — `done`
- 235.3 Локальная валидация `property` до обращения к upstream: неизвестное имя
  отдаёт ошибку со списком допустимых полей вместо прокидывания 406. Список
  ведётся как данные, сверяется тестом с probe-артефактом. — `done`
- 235.4 Пилот на финансовом семействе (`cassaclose`, `payment`, `invoice`):
  докстринги с допустимыми полями, валидация, тесты, real-проба на `devtr6`. — `done`
- 235.5 Остальные сущности пачками по 5–7; каждая пачка — своя проба на
  `devtr6` перед правкой докстринга. Инструмент, чью реализацию в MCP или
  поведение в Vetmanager не удалось подтвердить, остаётся без изменений и
  выносится в отдельный пункт. Проба 23.08.2026 подтвердила 22 endpoint'а;
  их allowlist'ы, docstrings и provenance-артефакт добавлены. — `done`
- 235.6 Регрессионный тест на исходный кейс: фильтр `close_date` у
  `get_cassa_closes` отвечает подсказкой с именем `date`, а не 406. — `done`
- 235.7 Повторить probe на endpoint'ах без записей либо с неподтверждённым
  соответствием tool → endpoint: `get_medical_cards`, `get_diagnoses`,
  `get_anonymous_clients`, `get_combo_manual_names`, `get_combo_manual_items`,
  `get_message_reports`, `get_good_groups`, `get_party_accounts`,
  `get_party_account_docs`, `get_store_documents`, `get_suppliers`. До этого
  оставить их raw `filter` passthrough без allowlist.
  Сделано 04.09.2026. Проба повторена на `devtr6`: записи появились, 68 полей
  по семи сущностям приняты со статусом 200, ни одного `NO_ROWS`. Семь получили
  allowlist, результат прогона записан отдельным артефактом
  `filter-contracts-unprobed-2026-09-04.json` — отдельным, а не правкой
  прежнего: у проб разные даты, и смешивать их значило бы приписать старой то,
  чего она не видела.
  Оставшиеся четыре (`get_medical_cards`, `get_diagnoses`,
  `get_anonymous_clients`, `get_message_reports`) ходят не в обычный
  list-эндпоинт, а в особые пути вроде `/rest/api/MedicalCards/AllDiagnoses` и
  `/rest/api/user/anonymousList`: общий контракт `filter`/`sort` там неприменим,
  и вопрос для них поставлен неверно, а не остался без ответа. Их отсутствие в
  реестре прибито тестом, чтобы никто не «дописал» их из аккуратности.
  Сама проба тоже поправлена: она искала строки по точному совпадению ключа с
  именем сущности и на любом расхождении печатала `NO_ROWS` — «записей нет» и
  «ключ называется иначе» выглядели одинаково. — `done`

## Этап 236. Полезный контекст в событиях трекинга — `done`

Источник: разбор PYTHON-5 22.08.2026. Событие пришлось расследовать вручную,
потому что в нём нет ни имени инструмента, ни аккаунта: `transaction` равен
внутреннему адресу контейнера `http://172.18.0.2:8000/mcp`, одинаковому для всех
вызовов, `release` — `vetmanager-mcp@unknown`, поэтому привязать регресс к
деплою нельзя. Одно падение порождает два события: отдельно доменное исключение
и оборачивающий его `ToolError`.

Границы приватности из этапа 233 сохраняются: домен клиники допустим,
IP санитайзится, `account_id` персональными данными не считается.

- 236.1 Теги `tool`, `account_id` и `upstream_status` на событиях отказов
  инструментов. — `done`
- 236.2 `release` = git SHA сборки, проброс через build arg и
  `ERROR_TRACKING_RELEASE`. — `done`
- 236.3 Убрать дублирующую отправку: одно падение — одно событие. — `done`
- 236.4 `transaction` = имя инструмента вместо внутреннего URL контейнера. — `done`
- 236.5 Отказ валидации фильтра (`Unknown filter property`) — это отклонение
  некорректного ввода, а не дефект сервиса. Сейчас он уезжает в трекинг как
  `error` и поднимает алерт (PYTHON-7, 22.08.2026). Понизить до бизнес-события
  или метрики: имена, которые модели пытаются подставить, полезны как сигнал для
  этапа 235.5, но не как инцидент. — `done`

## Этап 238. Понятная диагностика гварда упаковки — `done`

Источник: один и тот же тест
`test_wheel_target_includes_flat_runtime_sources_not_tests_or_artifacts` уронил
CI дважды за вечер 22.08.2026 — на `shutdown_state.py` (этап 230) и на
`tool_error_tracking.py` (этап 236). Оба раза причина одна: новый рантайм-модуль
в корне репозитория не внесён в allowlist wheel в `pyproject.toml`.

Тест сообщает только `AssertionError: assert False` и печатает два множества
целиком — имя недостающего модуля приходится вычислять глазами, сравнивая
списки. При этом ошибка ловится только в CI, уже после пуша.

- 238.1 Сообщение теста должно называть недостающие модули прямо: «модули X, Y
  не добавлены в wheel allowlist, добавьте их в `pyproject.toml`». — `done`
- 238.2 Вынести проверку в шаг, выполняемый до пуша, чтобы класс ошибки не
  доезжал до CI. — `done`

## Этап 239. Контракт сортировки у list-инструментов — `done`

Источник: Sentry PYTHON-8, четыре события 23.08.2026, последнее в 12:02 МСК.
`Upstream API error (HTTP 406) — Invalid sort item name: <date_admission>`.
Клиент попросил сортировку приёмов по `date_admission`, у сущности поле
называется `admission_date`.

Это ровно тот же класс, что PYTHON-5, но для параметра `sort`, а не `filter`.
Этап 235 закрыл фильтры и оставил сортировку открытой: `sort` у list-инструментов
принимается сквозняком, допустимые имена в докстрингах не названы, модель
угадывает и получает 406 без подсказки.

Механизм и данные уже есть: реестр `FILTER_FIELDS_BY_ENTITY` в `filters.py`
содержит подтверждённые пробой поля 24 сущностей, а `build_list_query_params`
сериализует `sort` рядом с `filter`. Проверить пробой на `devtr6`, совпадает ли
множество сортируемых полей с фильтруемыми — если да, переиспользовать реестр,
если нет, снять отдельный.

- 239.1 Проба на `devtr6`: сортируемость полей против фильтруемости, по тем же
  сущностям. — `done`
- 239.2 Валидация `sort` по тому же принципу: неизвестное имя отклоняется
  локально с перечнем допустимых. — `done`
- 239.3 Допустимые поля сортировки в докстрингах. — `done`
- 239.4 Регрессия на исходный кейс: `sort` по `date_admission` у
  `get_admissions` отвечает подсказкой с именем `admission_date`. — `done`

## Этап 240. Санитайзер съедает текст ошибки — `done`

Источник: Sentry PYTHON-9 и PYTHON-A, 23.08.2026. Заголовок события —
`ToolError: [Filtered]`, тело исключения тоже `[Filtered]`. Теги при этом целы и
полезны: `tool: get_hospitalizations`, `account_id: 6`, `upstream_status: 406`,
`release` — конкретный SHA.

То есть этап 236 дал контекст, но сам текст ошибки — а в нём имя поля, ради
которого всё и затевалось, — вырезается санитайзером `_sanitize_event` в
`error_tracking.py`. Событие видно, разобрать нельзя.

Показательно сравнение: PYTHON-8 с тем же 406 пришёл нетронутым и текст в нём
читается. Значит фильтрация срабатывает именно на новом пути захвата через
`capture_tool_failure`, а не на старом.

- 240.1 Найти правило санитайзера, которое глушит сообщение на пути
  `capture_tool_failure`, и понять, почему старый путь его не задевает. — `done`
- 240.2 Сообщения upstream-ошибок (имена полей, коды, тексты валидации) должны
  доходить целиком; вырезаются только секреты и персональные данные. — `done`
- 240.3 Тест: событие отказа инструмента с 406 сохраняет имя поля в тексте. — `done`

## Этап 241. Дедупликация событий не работает — `done`

Источник: те же события 23.08.2026 в 12:02:01 МСК. PYTHON-A (`ToolError`, с
тегами `tool`/`account_id`) и PYTHON-8 (`VetmanagerError`, без тегов) отличаются
по времени на 17 миллисекунд — это одно и то же падение, отправленное дважды.

Пункт 236.3 «убрать дублирующую отправку: одно падение — одно событие» отмечен
`done`, но на живом сервисе не выполняется: доменное исключение по-прежнему
уезжает отдельно от оборачивающего `ToolError`. Помимо шума это ломает счётчики —
одна проблема выглядит как две.

- 241.1 Воспроизвести двойную отправку в тесте, а не только на проде. — `done`
- 241.2 Понять, каким путём уходит доменное исключение мимо
  `mark_tool_error_as_handled`. — `done`
- 241.3 Одно падение — одно событие, подтверждённое на живой выкатке. — `done`
  Закрыто не отдельной правкой, а этапом 266: второй канал — логгер
  `fastmcp.server.server` — с 28.08.2026 не пускается в Sentry, и доменное
  исключение больше не уезжает своим событием.

  Живое A/B на одном и том же отказе (`get_users` с некорректной сортировкой,
  HTTP 406), issue PYTHON-12:

  | выкатка | время UTC | событий | что именно |
  |---|---|---|---|
  | `eeb6bef` (до 266) | 27.08 21:04:03 | **2** | `VetmanagerError` с `logger=fastmcp.server.server` и наш `ToolError`, 17 мс между ними |
  | `9025ba3` (после 266) | 27.08 23:00:12 | **1** | только наш `ToolError`, с `user.id=38` |

  То же на `get_report_export_file` (PYTHON-H/PYTHON-G): события логгера
  прекратились на 27.08 21:04:23, после выкатки остаётся одно событие на отказ.

## Этап 242. Диагностика на проде не должна создавать issue — `done`

Источник: Sentry PYTHON-B «Streamable HTTP drain is unavailable», три события
23.08.2026 в 10:37 — это ручные пробники супервизора, вызывавшие
`_get_streamable_session_manager` без запуска lifespan. Логи уровня `error`
уезжают в трекинг как события, поэтому диагностика на живом сервисе создала
issue, которого не было.

Полезная сторона: подтверждено, что отказ слива будет громким — если менеджер
сессий однажды действительно не найдётся, это создаст issue и поднимет алерт.

Разобраться нужно с другим: у диагностических вызовов не должно быть побочного
эффекта в виде инцидента.

- 242.1 Отделить ручную диагностику от рантайма: пробник, который не пишет
  `error` и не создаёт событие. — `done`
- 242.2 Проверить, какие ещё `RUNTIME_LOGGER.error` в коде срабатывают на
  штатных путях и создают ложные issue. — `done`

## Этап 243. В событиях трекинга нет пользователя — `done`

**Найдено при реализации 28.08.2026, объясняет, почему этап не делался
раньше.** Кажется, что дело в одной строке `scope.set_user(...)`. Но
`_sanitize_event` для наших же событий отказа делает `event.pop("user")` —
то есть вырезает поле ровно там, где его поставят. Наивная правка выглядела бы
сделанной, а колонка осталась бы нулевой. Поэтому `user` не сохраняется, а
**пересобирается** из тега `account_id`: туда физически не может попасть
ничего, кроме числа, которое мы сами положили.

Источник: обзор Sentry 23.08.2026. У всех восьми открытых issue поле
`users` равно нулю — при `count` от 2 до 8. Мы никогда не заполняем
user-контекст, поэтому колонка «сколько пользователей задето» показывает ноль
всегда и ни при каких обстоятельствах не покажет другого.

Цена этого высокая именно сейчас: 99,6 % запросов приходит от двух аккаунтов.
Инцидент, выключивший одного из них, и инцидент, задевший фон, в интерфейсе
Sentry выглядят одинаково. Приоритизировать нечем.

Этап 236 уже кладёт `account_id` тегом — данные есть, они просто не попадают
в то поле, по которому Sentry считает охват. Границу приватности это не
двигает: `account_id` персональными данными не считается, email и прочее в
user-контекст не идут.

- 243.1 `user.id` на обоих путях: у наших событий санитайзер **пересобирает**
  его из уже проверенного тега, у необработанных — `set_affected_account`
  в обёртке инструмента. — `done`
- 243.2 Никаких email, доменов клиники и IP: `user` собирается заново из
  десятичного `account_id`, а не сохраняется из события. Что прикрепил
  Starlette — удаляется до сборки. — `done`
- 243.3 Тесты: сборка из тега, отсутствие тега, нечисловой тег, подложенный
  чужой `user`, оба вида приватных событий. — `done`
- 243.4 Подтверждено на живой выкатке 28.08.2026, 03:00: у обоих новых issue
  (`PYTHON-12`, `PYTHON-H`) `users=1`. До этого у всех восьми открытых issue
  поле равнялось нулю без исключений. — `done`

## Этап 244. Докстринг обещает поле, которое реестр блокирует — `done`

Источник: сверка кода 23.08.2026, подтверждено живым вызовом инструмента.
`tools/user.py` в списке «Allowed properties» называет `calc_percents`, реестр
`FILTER_FIELDS_BY_ENTITY` его не содержит — поле убрали в этапе 235.5 как
зарплатное, докстринг не поправили (появился тем же коммитом `263d3a0`).

Живая проверка: фильтр по `calc_percents` отвергается с текстом «Unknown filter
property 'calc_percents'. Allowed properties: address, cell_phone, email,
first_name, id, is_active, is_limited, last_name, middle_name, nickname, phone,
position_id, role_id, sip_number.» Модель читает докстринг, строит фильтр и
получает отказ от нашей же валидации.

Показательно, что в тексте ошибки список правильный: реестр знает верный ответ,
а докстринг — нет. Значит список в описании нужно не править руками, а брать
из реестра.

- 244.1 Убрать `calc_percents` из докстринга `get_users`. — `done`
- 244.2 Тест, который сверяет список в докстринге с реестром для каждого
  list-инструмента и падает при расхождении в любую сторону. — `done`
- 244.3 Рассмотреть генерацию списка прямо из реестра — тогда расходиться
  будет нечему. — `done`
- 244.4 Проверить, не обещают ли докстринги вырезанные поля где-то ещё —
  `passwd`, `login`, `last_change_pwd_date`, `user_inn`, `passport_series`. — `done`
## Этап 245. update_medical_card отказывает на существующих картах — `done`

Источник: отчёты #41, #42, #43, #45 — четыре из семи открытых, два `high`.
Причина найдена в исходниках и **воспроизведена на devtr6** 23.08.2026.

**Диагноз — наблюдаемое поведение контракта.** `PUT` по медкарте требует в
теле запроса `patient_id`, `doctor_id` и `clinic_id`, даже когда меняется одно
текстовое поле. Если `patient_id` в теле отсутствует, ответ — не «поле
обязательно», а `400 Patient does not exist`: сообщение говорит о
несуществующем пациенте, хотя пациент существует и читается. То же для
`doctor_id` («No Doctor selected») и `clinic_id` («No Clinic selected»).

Наш `update_medical_card` собирает **частичное** тело только из изменённых
полей (`tools/medical_card.py:371`) и `patient_id` не кладёт никогда. Падает
**любое** обновление медкарты, независимо от существования пациента.

**Проверка на devtr6, карта 6:**

| запрос | результат |
|---|---|
| `{"recomendation": ...}` — как шлём сейчас | `400 Patient does not exist` |
| то же + `patient_id`, `doctor_id`, `clinic_id` | `201`, значение записано |

**Почему лечится у нас.** Присланные поля сервер объединяет с текущей записью,
поэтому частичное обновление сохраняется корректно — препятствие только в
проверке тела на входе. Достаточно дослать три обязательных поля их же
собственными значениями, прочитав их перед записью.

Расхождение между текстом ошибки и её причиной передано в Ветменеджер отдельной
задачей; разбор реализации остаётся там, здесь фиксируется только контракт.

- 245.1 Читать карту перед записью и добавлять в тело `patient_id`,
  `doctor_id`, `clinic_id` из текущей записи. — `done`
- 245.2 Тест: обновление одного поля медкарты проходит. — `done`
- 245.3 Воспроизведено и подтверждено на devtr6 сырым REST. — `done`
- 245.4 Проверить, нет ли той же беды у `update_admission`, `update_invoice`,
  `update_hospitalization` — у них те же предполётные проверки в контроллерах. — `done`
- 245.5 Known issue #31 заведён 23.08.2026, к нему привязаны отчёты #41, #42,
  #43, #45. — `done`
- 245.6 Сообщить в Ветменеджер про перевёрнутый порядок проверок: сообщение
  уводит от причины. — `done` (задача 12301 на Bug Triage Lead, без срока:
  ждёт возвращения из отпуска)
- 245.8 Требование контракта вписано в инструкции инструментов: правка карты
  и правка приёма объясняют, какие связи требует Ветменеджер, каким текстом
  отказывает и что инструмент подставляет их сам. — `done`
- 245.7 Живая проверка записи автоматизирована: тест на реальном контуре пишет
  одно поле инструментом, читает обратно и восстанавливает исходное значение;
  второй тест сторожит, что частичный `PUT` апстрим всё ещё отбивает. — `done`

Закрыт 24.08.2026: код в проде, живая проверка на devtr6 зелёная (запись и
восстановление через инструмент, частичный `PUT` по-прежнему
`400 Patient does not exist`), требование контракта объяснено в инструкциях
инструментов, а перевёрнутый порядок проверок передан в Ветменеджер
задачей 12301.
## Этап 246. Обратную связь нельзя разобрать — `done`

Источник: попытка разбора 23.08.2026. `triage_agent_feedback.py` умеет
`recent`, `group` и `export-markdown` — все три печатают только `summary`.
Поля `details`, `reproduce`, `suggested_fix`, ради которых отчёт и собирается,
не выводит ни одна команда. Разобрать отчёт по существу штатным путём
невозможно; остаётся ad-hoc-запрос в базу, чего делать нельзя.

Вторая половина того же пробела — повторная чистка. Флаг `possible_pii`
означает не «в базе лежат персональные данные», а «санитайзер сработал и уже
заменил их на `[REDACTED]`»: чистка происходит до записи. Но санитайзер ловит
только размеченные конструкции — `pet: Рекс`, `client: Иванов`, телефон, почту.
Кличка или имя в свободном тексте остаются. Проверить это нечем и перечистить
уже лежащие отчёты нечем тоже.

- 246.1 Команда `show <id>` — полное тело отчёта, все текстовые поля. — `done`
- 246.2 Команда `redact <id>` — прогнать текст через текущий санитайзер
  повторно, обновить `redaction_version`, пересчитать `possible_pii`;
  `--dry-run` показывает, что изменится, ничего не трогая. — `done`
- 246.3 Семь открытых отчётов разобраны 23.08.2026: остаточных имён, кличек и
  адресов нет — модель сама подставляла `<patient>`, а флаг `possible_pii`
  выставлен по срабатыванию `placeholder_seen`. Все семь переведены в
  `linked`, заведены known issues #31 (четыре отчёта по `update_medical_card`),
  #32 (кеш медкарт), #33 (отмена рассылки); #30 переведён в `fixed`. — `done`
- 246.4 По всей таблице `redact` не гоняем — решение Владимира 02.09.2026.
  Вместо сплошного прохода — выборка из нескольких отчётов при каждом росте
  `REDACTION_VERSION`; отчёты читаются только по запросу, фонового обхода
  таблицы нет. Обоснование: сплошной проход перечитывает и переписывает все
  тексты обратной связи ради версии санитайзера, то есть трогает больше
  чужих данных, чем разбирает. — `done`
- 246.7 Выборка после роста `REDACTION_VERSION`: прогнать `redact --dry-run`
  на нескольких отчётах и посмотреть, изменилось ли что-нибудь. Работа
  операционная — production `known_issues` и `agent_feedback_reports`,
  репозиторий не меняется. Сделано 04.09.2026: прогон по 23 отчётам (все 12
  помеченных `possible_pii` плюс 11 обычных) — `fields=-` у всех, текст не
  меняется ни в одном.
  Ответ не случайный, а структурный: версия 3 отличается от второй только
  **снятием** правила про кличку питомца (этап 290). Менее строгий санитайзер не
  может найти в старых строках ничего нового, а вернуть уже вычищенное тем более
  не может — `[REDACTED]` необратим. Значит перегон старых строк под новую
  версию бессмыслен по построению, и решение 246.4 «по всей таблице не гоняем»
  подтверждается: читать чужие тексты было бы не за чем. — `done`
- 246.5 Команда `link <known_issue_id> <report_id...>`: `promote` и
  `resolve-report` каждый создают **новый** known issue, поэтому один баг,
  пришедший под четырьмя отпечатками, распадался на четыре записи. — `done`
- 246.6 Связать отчёты #39 и #40 с known issue #30, уже стоящим в `fixed`
  с 23.08.2026 (пункт 246.3). Перенесено из закрытого этапа 249, где стояло с
  неверной формулировкой «перевести #30 в `fixed`» — он был переведён раньше.
  Работа операционная: production `known_issues`, репозиторий не меняется.
  Проверено 04.09.2026: оба отчёта уже стоят `linked` на #30 — привязка
  случилась раньше, чем пункт дошёл до исполнения. Пункт закрыт проверкой,
  а не работой. — `done`

## Этап 247. Медкарты кешируются 15 минут вместо минуты — `done`

Источник: отчёт #46, known issue #32. Тело отчёта прочитано 23.08.2026 и
оказалось точнее, чем следовало из сводки: карты обновляли **сырым REST**,
readback тем же REST показывал новое значение, а `get_medical_card_by_id`
продолжал отдавать старое. Значит дело не в отказавшей записи и не в upstream,
а в кеше на нашей стороне.

**Причина — расхождение в одну букву.** `entity_from_path` приводит путь к
нижнему регистру и берёт третий сегмент: `/rest/api/MedicalCards/6` даёт
`medicalcards`. В `SHORT_TTL_ENTITIES` перечислено `medicalcard`, в
единственном числе. Совпадения нет никогда, поэтому медкарты уходят на
`CACHE_TTL_SECONDS = 900` вместо `CACHE_TTL_SHORT_SECONDS = 60`.

Пятнадцать минут — это дольше любого разговора: модель вносит правку, читает,
видит старое и делает вывод, что записать не удалось. Под тот же путь попадают
и прививки (`/rest/api/MedicalCards/Vaccinations`).

Проверка соседей показала второй случай того же класса: `hospital` в наборе
коротких TTL отсутствует, а госпитализации меняются часто.

Отдельная находка того же захода, к #46 отношения не имеющая: при успешной
записи `date_edit` не двигается — два PUT подряд на devtr6 оставили
`2020-05-13 12:45:00`, равное `date_create`. Отметка о правке не является
признаком успешной записи, и об этом стоит сказать в докстринге.

- 247.1 Привести ключ к тому, что реально возвращает `entity_from_path`, —
  и закрыть класс ошибки тестом, а не правкой одной строки. — `done`
- 247.2 Сверить весь `SHORT_TTL_ENTITIES` с фактическими путями всех
  инструментов; `hospital` добавить. — `done`
- 247.3 Сброс кеша после записи уже есть и не требовался: `vetmanager_client.py`
  на `POST`/`PUT`/`DELETE` вызывает `REQUEST_CACHE.invalidate_tag(entity_tag)`.
  Отчёт #46 описывал запись мимо нашего сервера — такую инвалидировать нечем,
  поэтому и важен TTL. — `done`
- 247.4 Сказать в докстринге, что `date_edit` не двигается при обновлении и
  не годится для проверки факта записи. — `done`
- 247.5 Сообщить в Ветменеджер про контракт обновления. — `done`
  (задача 12353 на Ольгу Говорухину, срок снят. Проверено вживую 26.08:
  статус 201 на обновление, ответ содержит только присланные поля плюс
  вычисленный `client_id`, ключ ответа записи `medicalcards` против
  `medicalCards` при чтении, `date_edit` не двигается. Добавлен живой
  сторож `tests/test_stage247_live_update_contract.py`: когда вендор
  починит, он упадёт и обходной путь можно будет снять)
## Этап 248. Нет отмены отправленной рассылки — `done`

Источник: отчёт #44, категория `missing_tool`. Через MCP можно отправить
сообщение всем пользователям, но нельзя ни отменить рассылку, ни пометить её
прочитанной.

Проверено 23.08.2026: у сообщений в API есть ровно четыре операции — отправка
пользователям, всем, ролям и чтение отчётов по рассылке. Отмены, удаления и
отметки о прочтении нет вообще. Добавить инструмент не из чего.

Значит вопрос не в инструменте, а в честности описания: модели доступно
необратимое действие, и она об этом не предупреждена.

- 248.1 Написать в докстрингах `send_message_to_all`, `send_message_to_roles`,
  `send_message_to_users`, что отправка необратима: отменить и отозвать
  нельзя. — `done`
- 248.2 Подтверждение перед отправкой всем **не требуется** — решение
  Владимира 02.09.2026. Обоснование: гейт подтверждения на стороне MCP не
  защищает, потому что подтверждает та же модель, которая и отправляет; от
  необратимости защищает предупреждение в докстринге (пункт 248.1), а от
  чужой рассылки — права `messaging.write`, которых нет ни у одной группы,
  кроме полного доступа. — `done`
## Этап 249. Подтвердить, что учётные поля не уезжают в ответе — `done`

Источник: отчёты #39 и #40, `get_users returns credential-like fields`.

Проверено живым вызовом инструмента 23.08.2026. Ответ `get_users` содержит
только `id`, `first_name`, `last_name`, `middle_name`, `nickname`, `email`,
`phone`, `cell_phone`, `role_id`, `position_id`, `is_active`. Ни `passwd`, ни
`login`, ни `user_inn`, ни `calc_percents`, ни `last_change_pwd_date` в выдаче
нет. Вложенный `doctor` внутри счёта — тоже чистый.

Отчёт #40 относится к состоянию до коммита `f92eb02` «Redact nested staff
credential fields». Проблема закрыта.

- 249.1 Живой вызов `get_users` — учётных полей нет. — `done`
- 249.2 Вложенный контекст сотрудника в других инструментах — чист. — `done`
- 249.3 Связать known issues — `stop` (вынесено в 246.6; формулировка была
  неверна: #30 переведён в `fixed` ещё 23.08.2026 пунктом 246.3)
## Этап 250. По счёту нельзя найти его закрытия — `done`

Источник: отчёт #36, known issue #27 `acknowledged`. Докстринг
`get_closing_of_invoices` перечисляет `plus_document_id`, `minus_document_id`,
`plus_type_document`, `minus_type_document` и не говорит, какая сторона держит
счёт. Модель не может составить фильтр «покажи закрытия по счёту X».

**Первая версия ответа была неверной.** По документации связи казалось, что
счёт всегда лежит на минусовой стороне. Проверка на тестовом стенде по 100
записям это опровергла:

| сторона | `invoice` | `payment` |
|---|---|---|
| minus | 57 | 42 |
| plus | 42 | 58 |

Счёт бывает **с обеих сторон**. Счёт 8 на devtr6 имеет одно закрытие на
минусовой стороне и одно на плюсовой; односторонний фильтр вернул по одной
записи из двух. Связь в модели описывает частный случай, а не инвариант.

Значит правкой докстринга не обойтись: одностороннее описание тихо теряло бы
половину закрытий, а для финансового инструмента это хуже нынешней
невнятности. Нужен параметр, который спрашивает обе стороны и склеивает.

Отдельно: у одной записи из ста `minus_type_document` пустой — обрабатывать
как данность, не падать.

- 250.1 Параметр `invoice_id` у `get_closing_of_invoices`: два запроса по обеим
  сторонам, объединение и дедупликация по `id`. — `done`
- 250.2 В докстринге объяснить, что счёт и платёж встречаются с любой стороны,
  и что `invoice_id` — правильный способ спросить. — `done`
- 250.3 Тест на данных, где счёт лежит с обеих сторон. — `done`
- 250.4 Known issue #27 переведён в `fixed` 24.08.2026. — `done`
## Этап 251. Экспорт большого отчёта не завершается — `done`

Источник: отчёт #38, known issue #29 `acknowledged`, severity `high`.
`get_report_export_file` бесконечно отвечает «not ready» на крупной выгрузке.
Модель либо опрашивает вечно, либо сдаётся, и пользователь остаётся без отчёта.

Разобраться нужно, где предел: срок жизни задания на стороне Vetmanager, наш
таймаут опроса или размер, при котором экспорт не собирается вовсе. Отдельный
вопрос — что мы обязаны сказать модели, когда ждать дальше бессмысленно.

- 251.1 Воспроизвести на объёме, близком к отчёту из #38. — `done`
- 251.2 Найти границу: до какого размера экспорт завершается. — `done`
- 251.3 Внятный отказ вместо бесконечного «not ready» — с сроком, после
  которого ждать не нужно, и подсказкой сузить выборку. — `done`
  (ограничение: отказ приходит только при живом наблюдении в текущем
  процессе; после рестарта или при опросе чужого report_file_id его не будет —
  срока жизни задания на стороне Vetmanager мы не знаем)

## Этап 252. Задания Report AI зависают в очереди — `done`

Источник: отчёт #37, known issue #28 `workaround_available`.
`create_report_ai_job` создаёт задание, оно остаётся в очереди и блокирует
сгруппированный KPI-отчёт. Обходной путь описан в playbook, но проблема
открыта.

Соседство с 251 не случайно: оба про асинхронные задания, у которых нет
внятного конца. Стоит смотреть их вместе — возможно, причина общая.

- 252.1 Понять, зависает задание у нас или на стороне Vetmanager. — `done`
- 252.2 Проверить, работает ли обходной путь из playbook до сих пор. — `done`
- 252.3 Ограничить ожидание и объяснять модели, что делать дальше. — `done`
  (на всех рабочих стадиях, не только в очереди)

## Этап 253. Список медкарт приезжает дважды — `done`

Источник: живой вызов `get_medical_cards` на devtr6 23.08.2026. Ответ содержит
один и тот же массив записей под двумя ключами — `medicalCards` и
`medicalcards`. Полный дубль, включая вложенного пациента в каждой карте.

Плата двойная: вдвое больше токенов у модели и вдвое больше трафика, а пользы
никакой. Скорее всего это совместимость с разным регистром ключа у upstream,
закреплённая на всякий случай.

Соседствует с этапом 224 про размер профиля пациента — там та же природа
расхода.

- 253.1 Выяснить, откуда взялись оба ключа и кто на какой опирается. — `done`
- 253.2 Оставить один ключ, сохранив совместимость. — `done`
- 253.3 Проверить остальные list-инструменты на такой же дубль. — `done`

## Этап 254. Коммит документации перезапускает прод — `done`

Источник: 23.08.2026, 18:20. Коммит, изменивший один `Roadmap.md`, прошёл
`Tests`, запустил `Deploy Prod` и пересоздал контейнер. Живой вызов инструмента
в этот момент получил 502 от Cloudflare.

Слив сессий из этапов 230 и 237 работает и клиентские потоки не рвутся, но окно
недоступности при пересборке остаётся, и платить им за правку текста незачем.
За сутки таких выкаток было семь, из них две — чисто документационные.

Родственно этапу 231 про разведение деплоя кода и наблюдаемости: там та же
мысль — не всякое изменение репозитория обязано доезжать до контейнера.

- 254.1 Не запускать `Deploy Prod`, если коммит не трогает ничего из образа
  (`*.md`, `PRD/`, `docs/`). — `done`
- 254.2 Убедиться, что пропуск деплоя не ломает цепочку `workflow_run`
  для следующего коммита с кодом. — `done`
- 254.3 Фильтр обходится любым файлом с кириллицей в имени. — `done`

  Найдено 28.08.2026 собственным коммитом `a1b2c3d`: в нём только
  `Roadmap.md`, `AssumptionLog.md` и новый `PRD/этап-241-…md`, а `Deploy Prod`
  отработал целиком и пересоздал контейнер на проде (`Up 42 seconds` сразу
  после).

  Причина: гейт в `.github/workflows/deploy-prod.yml` фильтрует вывод
  `git diff --name-only`, а тот **экранирует** не-ASCII пути и заворачивает их в
  кавычки — строка приезжает как `"PRD/\321\215\321\202…md"`. Она не
  начинается на `PRD/` и не кончается на `.md`, поэтому условие «есть путь вне
  документации» срабатывает, и деплой запускается. Проверено локально: тот же
  `grep -Ev` на том же диапазоне печатает ровно эту строку.

  Все PRD в репозитории названы по-русски, то есть **любой коммит, добавляющий
  новый PRD, перезапускает прод**, даже если кода в нём нет. Пропуск, который
  видели 27.08 (`c736bf6`, `Deploy Prod` — `skipped`), работал только потому,
  что там менялись файлы с латинскими именами.

  Диагноз подтверждён A/B прямо на боевом CI: следующий коммит `22a85f9` — те же
  два файла с латинскими именами, без нового PRD — дал `deploy: skipped`, и
  контейнер на проде не тронут. Отличие между коммитами ровно одно: имя
  добавленного файла.

  Лечится одной строкой: `git -c core.quotepath=false diff --name-only` либо
  `--name-only -z` с разбором по NUL. Отдельным ходом, с проверкой на коммите
  с кириллическим именем файла.

## Этап 255. Тестовые стенды перепутаны — `done`

Источник: разбор 23.08.2026. Bearer-токен, которым ходит MCP-клиент, и REST-ключ
`TEST_API_KEY` из `.env` указывают на **разные** контуры:

| | стенд под REST-ключом (devtr6) | стенд под bearer-токеном |
|---|---|---|
| клиник | 2 | 1 |
| питомцев | 50 | 375 |
| сотрудников | 21 | 8 |
| счетов | 114 | 652 |
| закрытий счетов | 134 | 0 |

Обнаружилось это неприятным способом: медкарта с `id = 6` на двух стендах
разная, и проверка едва не пошла по чужим данным. Пункт 5.3 давнего этапа 5
фиксировал, что `devtr6` — выделенный тестовый стенд, но какой контур стоит за
bearer-токеном, нигде не записано.

Пока это не разведено, любая фраза «проверил на devtr6» требует уточнения,
чем именно проверял — сырым REST или инструментом.

- 255.1 Стенд под bearer-токеном — `devslon67` (`devslon67.vetmanager2.ru`),
  под REST-ключом — `devtr6`. Сборки разные: одна и та же запись медкарты
  проходит на `devtr6` и падает с 500 на `devslon67`. — `done`
- 255.3 Два стенда не нужны — решение Владимира 02.09.2026: свести проверки
  на один. Оставляем `devtr6`: на нём работают все живые пробы, там проходит
  запись медкарты, и именно он записан выделенным тестовым стендом с этапа 5.
  `devslon67` отличается сборкой и на записи отдаёт 500 — держать контур,
  который ведёт себя не как прод, значит проверять не то. — `done`
- 255.4 Перевести bearer-токен тестового MCP-клиента на `devtr6`. Требует
  действия на стороне Ветменеджера — контур за токеном выдаём не мы.
  Сделано 06.09.2026: владелец выдал новый service-токен, и контур за ним
  проверен **данными, а не названием** — 2 клиники, 50 питомцев, 21 сотрудник,
  114 счетов, то есть строка `devtr6` из таблицы выше до последней цифры; в
  ответе `get_clinics` стоит `https://devtr6.vetmanager2.ru/`. Расхождение
  контуров закрыто: «проверил на devtr6» больше не требует уточнения, чем
  именно. — `done`
- 255.2 Записать в README один контур рядом с `TEST_DOMAIN`; пока перевод не
  сделан — записать и текущее расхождение, чтобы фраза «проверил на devtr6»
  оставалась однозначной. Сделано 04.09.2026: раздел «Тестовый контур: какой
  стенд считается нашим» с таблицей «чем проверяю → какой стенд отвечает» и
  способом определить, где находишься (число клиник: на `devtr6` две, под
  bearer-токеном одна). Расхождение проверено в тот же день и сохраняется. — `done`

## Этап 256. Четыре этапа без записи в AssumptionLog — `done`

Источник: `review_workflow_check.sh` 23.08.2026. Гейт сообщает, что закрытые
этапы 216, 229, 233 и 234 не имеют секций в `AssumptionLog.md`.

Заодно нашлась причина, по которой список был длиннее: запись этапа 239 —
единственная из 301 — была набрана с одной решёткой вместо двух, и гейт её не
видел. Исправлено, вместе с этим дописаны 240, 242 и 249.

Оставшиеся четыре дописывать по памяти нельзя: смысл записи в том, какие
допущения принимались **в момент работы**. Нужен проход по коммитам и PR этих
этапов, либо честная отметка, что запись утрачена.

- 256.1 Восстановить допущения 216, 229, 233, 234 и 243 по коммитам и PRD.
  243 добавлен 02.09.2026: `review_workflow_check.sh` называет пять этапов,
  а пункт был написан по четырём. Сделано 04.09.2026: все пять записей собраны
  из PRD и коммитов (`09b78b2`, `048c673`, `e72eab7`, `e9ff2aa`), у каждой
  указано, откуда она восстановлена. — `done`
- 256.2 Что не восстанавливается — отметить явно, а не выдумывать. Отмечено:
  у этапа 216 нет коммита с номером — изменения documentation-only, уехали
  вместе с правками пайплайна; у этапа 233 причины трёх отказов из четырёх
  записаны как утраченные, а не как «наверное, сеть»; пункт 234.3 записан как
  `stop`, то есть не сделанный, а не закрытый. — `done`
- 256.3 Проверить в гейте уровень заголовка, чтобы `#` вместо `##` больше не
  прятал запись. Сделано 04.09.2026, и оказалось, что дыра шире, чем описана:
  гейт требовал ровно `^## `, поэтому невидимой была не только запись с одной
  решёткой (239), но и пять записей с тремя — 285, 288, 290, 291, 292, все
  написанные в день работы. Гейт назвал их «отсутствующими», и список из
  четырёх этапов вырос до одиннадцати. Проверка отвечает на вопрос «есть ли
  запись», и уровень заголовка к нему отношения не имеет: шаблон стал `^#+ `.
  После правки список сократился с 11 до 6, а после восстановления пяти
  записей и дописи 297 — до нуля. — `done`

## Этап 257. «Настроить вручную» не говорит, что там выпускают токен — `done`

Источник: замечание Владимира 23.08.2026. В кабинете аккаунта раскрывающийся
блок называется `Настроить вручную` (`web_html.py:1747`), а подсказка над ним —
«Нужны другие права, срок или IP-маска — раскройте „Настроить вручную“ ниже».

Из названия не видно ни что произойдёт, ни ради чего: слово «настроить» обещает
изменение настроек, тогда как внутри **выпускается Bearer-токен** — то, за чем
человек на страницу и пришёл. Быстрая форма выше выпускает токен в один клик, и
ручной блок читается как что-то необязательное и техническое.

Предлагаемое название — **«Выпустить Bearer-токен вручную»**: в двух словах и
действие, и объект. Запасной вариант — «Выпуск токена: права, срок, IP».

- 257.1 Переименовать блок и переписать подсказку над ним. — `done`
- 257.2 Пройти глазами остальные подписи на странице токенов — не осталось ли
  там ещё формулировок, описывающих механику вместо результата. — `done`

## Этап 258. По умолчанию токен привязывается к IP браузера — `done`

Источник: решение Владимира 23.08.2026 — ограничения по IP по умолчанию быть не
должно, по умолчанию любой адрес.

Сейчас наоборот. В `web_routes_account.py:444` пустое поле маски молча
подменяется на `request_ip` — адрес браузера, из которого админ клиники нажал
кнопку. Ходит же по токену не браузер, а сервер Anthropic или OpenAI, с совсем
другого адреса. То есть дефолт привязывает токен ровно к тому, кто им
пользоваться не будет: токен мёртв с рождения, и падает молчаливым
`403 ip_denied`. Wildcard при этом требует отдельной галочки, без неё
выпуск отклоняется.

За 30 дней `token_auth_failed_ip_denied` равен нулю — значит все шли через
быструю форму с радиокнопкой «любой IP». Но ручной путь устроен обратно тому,
как сервисом пользуются.

Ограничение по IP остаётся доступным — оно перестаёт быть умолчанием.

- 258.1 Пустое поле маски = `*.*.*.*`, без подстановки адреса браузера. — `done`
- 258.2 Убрать требование отдельного подтверждения для wildcard: подтверждать
  надо сужение, а не норму. — `done`
- 258.3 Проверить, что предупреждающий лог о wildcard-выпуске остаётся —
  наблюдаемость терять не нужно. — `done`
- 258.4 Сверить с этапом 155, который делал маску обязательной: понять, какую
  угрозу он закрывал, и не открыть её обратно молча. — `done`

## Этап 259. Прямой агрегат счетов по врачу и периоду — `stop`

Источник: воспроизведение этапа 252. Модель шла в Report AI не за отчётом, а
за суммами по врачу и периоду, которых MCP не даёт. `get_invoices` даёт
doctor_id и amount, но только пагинированные строки (на devtr6 114 за весь
доступный набор); полная пагинация ради суммирования — плохой ответ на KPI.
Нужен отдельный scoped helper с подтверждённой семантикой сумм, статусов и
границ периода; не реализовывать его как побочный эффект исправления очереди.

**Решение владельца 05.09.2026: отдельного инструмента не делаем — такие вопросы
идут через отчёты Ветменеджера.** Это согласуется с правилом этапа 288
(«массовое берём отчётом») и снимает соблазн ещё одного пути, по которому агент
может пойти циклом. Инструмент-агрегат выглядел бы дешевле отчёта и потому
перетягивал бы на себя запросы, ради которых и заводился Report AI.

- 259.1 Подтвердить API-поля, статусы и дату для суммы invoice KPI. — `stop`
- 259.2 Спроектировать ограниченный агрегат по врачу/периоду без полной
  выгрузки clinic data в модель. — `stop`
- 259.3 Сравнить стоимость client-side pagination и upstream aggregate API. — `stop`

## Этап 260. Вызовы по OAuth не попадают в метрики — `done`

Источник: недельный срез 26.08.2026. Успешную аутентификацию пишет только
bearer-путь (`auth/bearer.py`), поэтому `token_usage_logs` описывает один из
двух каналов доступа. От OAuth остаётся единственный след — `last_used_at` на
выданном access-токене: ни времени вызова, ни их числа, ни инструмента.

Что это уже испортило: недельный дашборд показывал 5 активных аккаунтов вместо
8; разбор застрявших от 25.08 записал в «выпустил доступ и молчит» троих, кто
на самом деле работает (id 15 вызывал в день разбора), а аккаунт без bearer-
токена не попал ни в один срез вообще. Любой вывод вида «аккаунт не дошёл» на
текущих данных недостоверен.

- 260.1 Зафиксировать, какие события пишет каждый канал сейчас, и чего не
  хватает, чтобы считать вызовы одинаково. — `done`
- 260.2 Писать событие успешной аутентификации на OAuth-пути тем же
  контрактом, что и bearer, не ломая существующие агрегаты. — `done`
- 260.3 Проверить, что санитайзер и правила приватности применяются к новому
  событию так же (IP, домен клиники). — `done` (общий helper, отдельного пути нет)
- 260.4 Перевести потребителей активности на общий счётчик. — `done`
  (телеметрия, кабинет, отчёт, архиватор; выгрузки в private-agent-workspace —
  после накопления данных, см. пункт 262.1)
- 260.5 Убедиться, что архиватор зомби-аккаунтов не считает OAuth-аккаунт
  неактивным. — `done`

## Этап 261. Обратная связь копится непрочитанной — `done`

Источник: разбор фидбека 26.08.2026. В `agent_feedback_reports` два отчёта
висят в статусе `new` (25.08: `get_report_ai_job` от работающего клиента и
`Vetmanager task area` с severity `high`), а `known_issue_match_events` за
30 дней пуст — сопоставление свежего отчёта с известной проблемой не
происходит ни разу. Привязка `known_issue_id` у прошлых отчётов проставлена
руками.

Отдельно: known issue 31 (`update_medical_card`) остаётся `acknowledged` без
обходного пути, хотя этап 245 закрыт и инструмент подставляет связи сам —
запись в базе отстала от кода и вводит агента в заблуждение.

- 261.1 Описать, кто и когда разбирает `new`, и что считается разбором. — `done`
  (`artifacts/feedback-triage-runbook.md`)
- 261.2 Понять, почему match events не появляются. — `done`
  (отдача агенту была ограничена статусом `workaround_available`, тогда как
  проблемы заводятся в `acknowledged`; ручная привязка событий не пишет и не
  должна. Готовность теперь определяется наличием playbook)
- 261.3 Обновить known issue 31 под фактическое состояние после этапа 245. — `done`
  (31 → `fixed`, `fixed_in_version=stage-245`; заодно записаны обходные пути
  для 32 и 33 — они не починены, но агент теперь получает ответ)
- 261.4 Ответить на отчёт 47 (нет инструмента задач Ветменеджера). — `done`
  (в 79 REST-моделях Ветменеджера сущности пользовательских задач нет; заведена
  known issue 34 со статусом `wontfix` и playbook, отчёт закрыт как `triaged`)

## Этап 263. Обходной путь нельзя записать штатной командой — `done`

Источник: этап 261. Добавить playbook существующей известной проблеме можно
только прямым SQL: `mark` меняет статус, `promote` создаёт новую проблему,
команды «дописать ответ к существующей» нет. Ответы на 32 и 33 пришлось
записывать вручную на проде — это не воспроизводимо и не проверяется
валидатором до записи.

- 263.1 Команда `set-playbook <known_issue_id> --playbook-json` с проверкой
  валидатором до записи. Сделано 04.09.2026 в этапе 294.4 — дубль: я завёл
  ту же команду заново, не заметив, что пункт под неё уже стоял здесь с
  26.08.2026. Открытый пункт в чужом этапе не виден, когда идёшь от свежей
  задачи; смотреть очередь целиком до того, как заводить новый этап. — `done`
- 263.2 Прогнать ей же ответы, записанные вручную 26.08.2026, чтобы проверить
  совпадение. Сделано 05.09.2026: playbook проблем #32 и #33 выгружены,
  поданы обратно через `set-playbook` и перечитаны. Содержимое совпало у обоих
  (`was_reachable=True` до и после), различается только форматирование JSON —
  команда его нормализует. Значит ручной SQL больше не нужен, а сами ответы
  проходят валидатор, чего при записи напрямую никто не проверял. — `done`

## Этап 264. Отказ по доступу ничего не объясняет — `done`

Источник: разбор идеи прямого шлюза Report AI 26.08.2026. Токен «только
чтение» может читать строки задания, но не может сохранить отчёт, без
которого этих строк не существует (known issue 20). Тупик звучал как
`Bearer token lacks required scope 'report_ai.write'` — технически верно и
бесполезно: по такому ответу нельзя понять, возможности нет вовсе, вызов
собран неправильно или просто нужно попросить доступ.

Решение владельца: честно говорить, что инструмент есть, но прав на него нет.

- 264.1 Назвать в отказе саму возможность, требуемый доступ словами кабинета
  и того, кто его выдаёт. — `done`
- 264.2 Не повторять вызов: в тексте сказано, что с текущим токеном результат
  не изменится. — `done`
- 264.3 Сказать это там, где агент действительно читает: проверка прав уровня
  инструмента срабатывает до обращения к Ветменеджеру, поэтому текст в
  HTTP-клиенте агенту почти не виден. — `done`

## Этап 265. Защитная сетка не заметила недостижимое сообщение — `done`

Источник: разбор 26.08.2026 после этапа 264. Улучшенный текст отказа лёг в
слой, до которого выполнение при запрете не доходит. Тесты были зелёные,
покрытие было, ревью написало «не ломает» — и никто не спросил, увидит ли
этот текст кто-нибудь вообще. Поймал вопрос владельца, а не проверка.

Рядом в тот же день выстрелил второй класс: обработчик распознавал отказ по
подстроке человеческого сообщения, а сообщение переписали. Ветка замолчала бы
незаметно, потому что тесты правятся вместе с текстом.

- 265.1 Проверять пользовательские тексты через ту же границу, в которую
  входит агент. — `done` (120 инструментов плюс HTTP-путь коннектора)
- 265.2 Запретить распознавание ошибок по человеческому тексту. — `done`
  (`scripts/check_error_text_matching.py`; ревью нашло семь обходов за два
  захода, все закрыты и закреплены специменами)
- 265.3 Линтер мёртвых импортов и переменных. — `done` (ruff F401/F841)
- 265.4 Правило для тестов-сторожей. — `done` (`CLAUDE.md` §4.0)
- 265.5 Признак «ошибка ввода» сделать типом. — `done` (`ToolInputError`)
- 265.6 Типизировать валидацию в самих инструментах. — `done` (27.08.2026)
  Нашлось при 265.5: проверки вида «clinic_id must be a positive integer» не
  начинались с «invalid »/«missing », поэтому старое правило их никогда не
  ловило — пользователю предлагали сообщить о дефекте в ответ на его же
  опечатку. Пятнадцать таких мест типизированы; в `tools/` `ToolError` больше
  не конструируется вовсе — есть пара `ToolInputError` / `reportable_error` и
  проверка без исключений (`scripts/check_tool_error_classification.py`).
  Ошибка ввода больше не идёт в `capture_tool_failure`. **Но issue в Sentry
  она всё ещё заводит** — не исключением, а сообщением уровня error от
  логгера `fastmcp.server.server`; проверено живым вызовом 28.08.2026, см.
  этап 266.

Сознательно не делаем: порог покрытия (нашу ошибку он не ловит — покрытие
было) и мутационное тестирование целиком (часы прогона ради класса, который
закрывается правилом 265.4).

## Этап 266. Проверка ввода заводит issue в Sentry мимо наших фильтров — `done`

Источник: этап 265.6, 27.08.2026; подтверждено живой проверкой 28.08.2026.

**Дымная проверка на проде показала, что дыра шире, чем считалось.** Три
вызова с неверным аргументом (`tag_id=0`, битый `filter_json`,
несуществующий `tag_id`) вернулись вызывающему чисто, без приглашения
сообщить о проблеме — и при этом завели в Sentry три issue: `PYTHON-10`,
`PYTHON-11`, `PYTHON-M`. Это не исключения, а события-сообщения уровня error
от логгера `fastmcp.server.server` с текстом `Error calling tool 'X'`.
`capture_tool_failure` их не отправлял — отправила логгинг-интеграция. То есть
типизация из 265.6 закрыла приглашение, но не шум: `ToolInputError` попадает
в Sentry ровно так же, как и `ValueError`.

В `tools/` 59 проверок поднимают голый `ValueError`. До приглашения сообщить о проблеме они не доходят — наша обёртка
ловит только `ToolError`, — но каждая заводит issue: `ValueError` вылетает из
инструмента, FastMCP пишет `logger.exception`, и Sentry подхватывает это
логгинг-интеграцией. Наш `capture_tool_failure` тут ни при чём, поэтому и
фильтр наш не действует.

Живое доказательство того же обхода: в списке открытых issue четыре
`FilterPropertyValidationError`, хотя исключение для них в
`tool_error_tracking.py` стоит с этапа 236. Фильтр стоит на пути, по которому
эти события не идут.

Цена: то самое поле, ради которого затевается этап 243 (сколько пользователей
задето), считается по потоку, куда свободно попадают чужие опечатки.

- 266.1 Разобрано по одному месту, а не скопом: 65 проверок в `tools/` и
  `validators.py` разложены на ошибку вызывающего (`ToolInputError`), сломанные
  данные (`reportable_error`) и невозможное состояние нашего кода
  (`invariant_error`). Ревью назвало поимённо те, что нельзя было объявлять
  ошибкой ввода: предел `paginate_all`, `_money` над строкой из ответа ВМ,
  отсутствие записи в `update_admission`/`update_medical_card`. — `done`
- 266.2 Логгер `fastmcp.server.server` не пускается в Sentry
  (`ignore_logger`). Распознавать чужой текст не понадобилось. Middleware
  расширена до `FastMCPError`, кроме схемной `ValidationError`, — иначе
  вместе с шумом ушёл бы целый класс отказов, приходивший только логгером. — `done`
- 266.3 Подтверждено на живой выкатке 28.08.2026, 03:00. До правки три
  опечатки давали три issue; после — две опечатки (`tag_id=0`,
  несуществующий `tag_id`) не дали **ни одного**. Отказ апстрима дал ровно
  одно: `PYTHON-12` (406 на сортировке) и `PYTHON-H` (404 экспорта), а не два.
  Старые события от логгера (`PYTHON-G`, `PYTHON-M` вида «Error calling tool
  'X'») больше не появляются. — `done`
- 266.4 Типизация upstream-отказов — `stop` (вынесено в этап 280)

## Этап 267. Сборка образа зависела от сети, которой у прода нет — `done`

Источник: деплой 27.08.2026. `Deploy Prod` упал дважды подряд на `apt-get
install curl`: с этого VDS **IPv4-адреса Fastly не отвечают**, а
`deb.debian.org` живёт именно там. Хост это скрывал — он ходит туда по IPv6 и
отвечает 200; у контейнеров IPv6 нет, поэтому сборка вставала, а проверить
руками «работает ли сеть» было мало: `curl` с хоста говорил, что работает.

Раньше не всплывало, потому что слой с `apt` брался из кеша. Как только кеш
слоя обновился, зависимость от чужой сети стала блокирующей.

`curl` в образе нужен был ровно для `HEALTHCHECK`, а в образе уже есть Python,
умеющий сделать тот же запрос. Шаг `apt` убран из стадии `base`; выкатка
собирает только `--target production`, поэтому путь через прод-VDS к пакетным
репозиториям больше не обращается. Тестовая стадия к ним обращается
по-прежнему — `playwright install --with-deps` ставит системные библиотеки, —
но она собирается на раннерах и машинах разработки, не на проде.

- 267.1 Healthcheck на `urllib` вместо `curl`, шаг `apt` убран. — `done`
- 267.2 Проверены обе ветки healthcheck: код 0 при 200 и ненулевой, когда
  сервис не отвечает. — `done`
- 267.3 `post_deploy_smoke_checks.sh` тоже ходил через `curl`, а гоняется он
  внутри того же образа. Переведён на Python; поле в диагностике
  переименовано в `request_exit`. — `done`
- 267.4 Возвращены две черты `curl`, потерянные при переводе и найденные
  ревью: дедлайн на весь запрос (`urlopen` ограничивает одну операцию с
  сокетом, а не передачу) и отказ следовать редиректам (вызов был без `-L`).
  Обе закреплены тестами, оба сторожа показаны красными. — `done`
- 267.5 Диагностика отказа не должна быть беднее, чем у `curl`: при обрыве по
  дедлайну сохраняются уже полученный статус и частичное тело, а у 3xx
  печатается `Location` — иначе оператор не видит, куда его редиректят. — `done`


## Этап 268. Удаление счетов через REST обходит предметную логику — `done`

Источник: пользовательский разбор нашего MCP 31.08.2026 и последующая ревизия
групп доступа. Разбор по `vetmanager-extjs` показал, что `delete_invoice` и
`delete_invoice_document` не запрещены формально, но идут мимо предметного
удаления: `ERestController::doRestDelete` делает `$model->delete()` на голом
`CActiveRecord`, тогда как настоящее удаление счёта живёт в
`Entity\Invoice::delete()` — только статус «Отложен», мягкое удаление,
откат складских документов, пометка вакцинаций, событие и журнал.

Наблюдаемые следствия: на счёте с позициями вызов упирается в ограничение базы
и возвращает 406; на пустом счёте проходит, включая исполненный и оплаченный,
мимо всех правил; удаление позиции оставляет сумму счёта и складской учёт
несогласованными.

Решение Владимира 31.08.2026: снять оба инструмента совсем, не пере-выдавая
под другим правом, и закрепить запрет так, чтобы их не завели заново. Запрос
на честный REST-метод удаления заведён отдельной задачей в Битрикс24.

- 268.1 Убрать `delete_invoice` и `delete_invoice_document` из инструментов,
  реестра прав и обещанных составов групп. — `done`
- 268.2 Сторож, не дающий вернуть их: инструмент с таким именем не должен
  регистрироваться, а вызов снятого имени должен читаться как «инструмента
  нет», а не «не хватает прав». Показан красным на временно возвращённом
  инструменте. — `done`
- 268.3 Запрет и причина записаны в `AssumptionLog.md`, в docstring
  `update_invoice` и оговоркой в `artifacts/api_crud_permissions-ru.md` —
  именно из этой таблицы удаление счетов когда-то и вывели. — `done`

## Этап 269. Запуск отчётов отделён от чтения аналитики — `done`

Источник: та же ревизия. `create_report_ai_job` требует только
`analytics.read`, а сам принимает свободный текст, по которому Ветменеджер
строит отчёт по любой таблице клиники. Скоуп есть у «Регистратуры», «Врача»
и «Только чтение» — то есть группа, которой отказано в медкартах напрямую,
получает их отчётом.

Решение Владимира: запуск отчётов нужен «Аналитику», остальным группам —
только чтение.

- 269.1 Переведены на `report_ai.write`: `create_report_ai_job`,
  `confirm_report_ai_job_candidate`, `start_report_export` и
  `get_report_ai_job_export` — последний читающий по имени, запускающий по
  сути. — `done`
- 269.2 Карта REST-путей разделена так же: любой `POST /report-ai-job*` и
  `GET /report/StartReport` требуют `report_ai.write`, чтение задания, данных
  и готового файла — `analytics.read`. — `done`
- 269.3 Тесты: «Регистратура», «Врач» и «Только чтение» получают отказ на
  запуск отчёта и проходят на чтении; «Аналитик» и полный доступ — весь поток.
  Обещанные составы групп подчищены. — `done`

## Этап 270. Удаление вынесено из общих прав на запись — `done`

Источник: та же ревизия. Отдельного права на удаление нет — `delete_client`
требует тот же `clients.write`, что и создание клиента. Поэтому «Регистратура»
удаляет клиентов и питомцев, о чём в её составе не сказано.

- 270.1 Заведено право `records.delete`, на нём `delete_client` и
  `delete_pet`. — `done`
- 270.2 Право входит только в «Полный доступ». Второй слой требует его на
  любой `DELETE` под `/rest/api/`, включая пути, которые не удаляет ни один
  инструмент. Ключи полного доступа, выпущенные раньше, распознаются снимком
  набора прав и дополняются — сторож показан красным. — `done`
- 270.3 Тесты: «Регистратура» создаёт и меняет клиента и питомца, но не
  удаляет; ни одна группа, кроме полного доступа, не проходит на удаление. — `done`

## Этап 271. Список инструментов не фильтруется по правам — `done`

Источник: тот же пользовательский разбор — автор посчитал 121 инструмент и
26 пишущих среди них, потому что `tools/list` одинаков у любого токена.
Ключ «Только чтение» рекламирует `delete_client` и `send_message_to_all`;
отказ приходит только на вызов.

- 271.1 `ToolVisibilityMiddleware` на `on_list_tools` фильтрует каталог тем же правилом, что и отказ на вызов. Права читаются в обход журнала: обычный резолвер писал бы каждый запрос списка в метрики активации как работу с данными. — `done`
- 271.2 Инструменты без требуемых прав остаются видимыми; не-HTTP транспорт,
  неудачная аутентификация и сбои оставляют список полным, последний случай
  логируется. — `done`
- 271.3 Тесты: состав каталога сверяется с самим отказом для каждой группы; фильтр и регистрация middleware показаны красными; отдельным файлом закреплено, что чтение прав для каталога не мягче аутентификации и ничего не пишет в базу. — `done`

## Этап 272. Обещанный состав групп разошёлся с реальным — `done`

Источник: та же ревизия. Реальный состав группы — инструменты, чьи права
входят в её набор; обещанный — `MARKETED_PRESET_TOOLS`. Расхождение: у
«Регистратуры» 77 против 28, у «Врача» 59 против 17, у «Аналитика» 97 против 8.
Тест проверяет только, что обещанное входит в реальное; обратной проверки нет,
поэтому избыток не ловится.

- 272.1 Обещанный список удалён: состав группы считается из её прав тем же правилом, что применяет проверка вызова. — `done`
- 272.2 Обратное включение проверять не нужно — списка два больше нет. Вместо этого закреплено: состав совпадает с тем, что пропускает проверка вызова; подсказка в отказе называет все дающие группы (было верно у 27 инструментов из 119); инструмент с пустыми правами обязан быть в поимённом списке, иначе он рекламировался бы всеми и запрещался на вызове. Сторож показан красным. — `done`

## Этап 273. Интерфейс и отказ не говорят, что даёт группа — `done`

Источник: та же ревизия. Под выбором уровня доступа написано «определяет, что
помощник сможет видеть», хотя пять групп из семи дают запись. Состава группы
не видно нигде. В тексте отказа список допустимых групп строится по обещанному
составу и неполон у 100 инструментов из 119, а первым всегда стоит «Полный
доступ» — подсказка сама толкает к полному ключу.

- 273.1 Под выбором уровня — сводка тремя строками по областям: чтение, изменение, удаление. Считается из прав, переключается вместе с выбором; блок выбранного уровня отрисован сервером, поэтому без JavaScript страница остаётся осмысленной. Те же строки на экране согласия OAuth. — `done`
- 273.2 Подпись переписана. «Удаление: нет» показывается всегда — именно отсутствие этой строки и породило репорт. — `done`
- 273.3 Порядок групп в отказе: узкие раньше широких, полный доступ
  последним. Правило единое для обоих мест, которые называют группы —
  отказа на инструменте и отказа на REST-пути. — `done`

## Этап 274. Второй слой проверки прав fail-open — `done`

Источник: та же ревизия. `required_scope_for_request` пропускает неизвестный
путь. Карта записи покрывает 12 сущностей, а инструменты ходят по 31 пути, где
на запись не требуется ничего. Сегодня дыры нет — до них добираются только
инструменты, закрытые первым слоем, — но подстраховки на случай ошибки в
первом слое нет.

- 274.1 Пересчёт по реальным местам вызова: из 23 пишущих вызовов без права были два — `POST` и `PUT` на `/rest/api/Suppliers`. Замаплены. Прежняя оценка «31 путь» перемножала пути на методы, которых в коде нет. — `done`
- 274.2 Неизвестный пишущий путь и любой метод вне разбора (`PATCH`, `HEAD`, …) отклоняются до обращения к Ветменеджеру. Чтение пока проходит, но считается метрикой `vetmanager_rest_unmapped_read_total` — закрытие следующим этапом по её значению на проде. — `done`
- 274.3 Полнота карты закреплена разбором исходников `tools/` и `resources/`
  через AST: обход литералов регуляркой счёл бы пишущий путь читающим, потому
  что метод задаётся слоем помощников. Сторожа показаны красными. — `done`

## Этап 275. Деперсонализация не действует на отчёты — `done`

Источник: разбор 31.08.2026 после этапа 274. Санитайзер скрывает персональные
данные **по имени поля**: словарь из девяти ключей для имени и пяти для
телефона, все английские. Колонки отчёта называет сгенерированный SQL, а
задание пишется по-русски — значит и колонки русские. Проверено на живом коде:
строка `{"Владелец": "Иванов Пётр Сергеевич", "Телефон": "+7 918 414-01-11"}`
уходит клиенту без изменений, тогда как та же строка с ключами `client_name` и
`cell_phone` обезличивается.

Деперсонализация — состояние по умолчанию и в кабинете, и на экране согласия.
То есть владельцы ключей считают, что ФИО и телефоны скрыты, а через отчёт они
приходят.

Решение владельца продукта 31.08.2026: три слоя защиты плюс честная
формулировка в интерфейсе.

- 275.1 Русские ключи в словаре: владелец, хозяин, клиент, ФИО, фамилия, отчество, телефон, почта, адрес и их частые формы. Бесквалификаторное «имя» и «название» намеренно не берутся — это чаще кличка или товар. — `done`
- 275.2 Чистка значений в любых колонках отчётных инструментов: почта,
  телефоны (10–11 цифр, даты и микрочипы не трогаются), ФИО из трёх слов,
  «Имя Отчество» по суффиксу отчества, фамилия с инициалами, почтовый адрес.
  Обычные инструменты не затронуты. — `done`
- 275.3 Требование в `intent_text` для деперсонализированного токена: текст
  постоянный, чтобы не ломать дедупликацию заданий, а его длина резервируется
  до проверки лимита и только для тех токенов, которые его получают. — `done`
- 275.4 Сторож связи: право на отчёты не выдаётся группе без полного набора
  читающих прав, которые вообще используются инструментами. — `done`
- 275.5 Формулировка в кабинете и на экране согласия: три слоя, известный остаток и то, что выгрузка CSV/XLSX скачивается из Ветменеджера мимо этих слоёв. — `done`
- 275.6 Попытка обхода проведена, 18 сценариев; три прошли, два закрыты
  дополнительными правилами, один остался и назван в тексте интерфейса.
  Матрица зафиксирована тестом. — `done`

## Этап 276. Выгрузка отчёта проходит через MCP, а не мимо него — `done`

Источник: решение владельца продукта 01.09.2026 по остатку этапа 275. Живая
проверка на devtr6 в тот же день показала, чем на самом деле был локатор
выгрузки: `csv_file`/`xlsx_file` — абсолютная ссылка на публичный CDN,
которая отдаёт файл **любому, без единого заголовка авторизации**. То есть
выгрузка не просто шла мимо трёх слоёв защиты — она лежала в открытом доступе
целиком, со всеми ФИО и телефонами, пока жила на CDN.

Решение: выгрузку скачивает сервер, чистит теми же слоями, что и строки
отчёта, и отдаёт агенту собственную ссылку с непредсказуемым путём и сроком
жизни трое суток. Инструмент, отдававший локаторы, снят.

- 276.1 Скачивание и очистка на нашей стороне: новый инструмент отдаёт ссылку, а не локатор; исходник живёт только в памяти запроса и на диск не попадает. — `done`
- 276.2 Ссылка и отдача: путь из двух ключевых хешей, ключ HMAC на серверном секрете, отдача вложением без индексации, возраст проверяется на выдаче. — `done`
- 276.3 Срок жизни трое суток: подметание каталога при создании выгрузки, отказ по возрасту при обращении. — `done`
- 276.4 Инструмент получения локаторов снят: реестр прав, описания, README, тесты. — `done`
- 276.5 Формулировка в кабинете и на экране согласия: выгрузка больше не идёт мимо слоёв. — `done`
- 276.6 Живой прогон на devtr6: старт выгрузки, скачивание, очистка, отдача по ссылке. — `done`

## Этап 277. Словарь имён закрывает остаток из двух слов — `done`

Источник: решение владельца продукта 01.09.2026. Этап 275 закрыл ФИО из трёх
слов и «Имя Отчество» по суффиксу, но честно назвал остаток: имя из двух слов
без отчества — `Иванов Пётр` — по форме неотличимо от названия клиники или
улицы, и правилом формы его не взять. Решение: взять его не формой, а
словарём русских личных имён.

Правило срабатывает только на паре заглавных слов, где одно — известное личное
имя. Одинокое слово не трогаем: кличка питомца и товар тоже бывают именами.

- 277.1 Словарь личных имён: полные формы, распространённые уменьшительные, латинские транслитерации. Модуль в репозитории, не файл данных. — `done`
- 277.2 Правило пары: два слова с заглавных, одно из словаря — обезличиваем. Порядок слов любой. — `done`
- 277.3 Сторож от ложных срабатываний: значение с маркером организации (клиника, аптека, ООО, ИП, центр) правилами имени не трогается — по образцу уличного маркера этапа 275. — `done`
- 277.4 Попытка обхода: матрица личных и не-личных значений, зафиксированная тестом; стоимость очистки измерена. — `done`
- 277.5 Формулировка в кабинете и на экране согласия: остаток из двух слов больше не заявляется как открытый; названо, что осталось. — `done`
- 277.6 **Регресс этапа 275, найденный этой же матрицей:** правило ФИО из трёх слов было написано с общим флагом регистронезависимости, из-за чего любые три слова подряд в ячейке отчёта заменялись на `[redacted-name]` — `Стрижка когтей собаке`, `Анализ крови общий`. Формы перечислены явно вместо флага; строчное написание имени возвращено точечно, через словарь и суффикс отчества. — `done`

## Этап 278. Чужой локатор не должен уезжать в наш лог — `done`

Источник: живой прогон этапа 276 на devtr6 01.09.2026. В выводе видно, что
`httpx` пишет адрес запроса на уровне INFO. Прод запущен с `LOG_LEVEL=INFO`,
а `PERSISTENT_LOG_PATH` кладёт лог на диск — значит публичный CDN-адрес
неочищенной выгрузки со всеми ФИО и телефонами попадает в постоянный файл.

Этап 276 закрыл ровно этот класс утечки для собственного пути выгрузки — и
пропустил чужой, потому что его пишет не наш код, а библиотека.

- 278.1 Журнал `httpx` приглушён до предупреждений: собственная инструментовка и метрики дают ту же информацию, а строки библиотеки только дублируют её и носят с собой адреса. — `done`
- 278.2 Сторож: тест ловит попадание адреса выгрузки в записи логгера. — `done`

## Этап 279. Роадмап теряет пункты молча — `done`

Источник: разбор очереди 02.09.2026 по просьбе владельца. Роадмап — заявленный
единственный источник очереди работ, но прочитать его глазами уже нельзя:
287 заголовков, 5391 строка. Всё, что не видно с первого взгляда, теряется.

Найдено разбором:

- **Незакрытый пункт внутри закрытого этапа не виден.** 249.3 и 266.4 стоят в
  `todo` внутри этапов со статусом `done`. Обычный просмотр очереди по
  статусам этапов их не показывает — работа считается сделанной, потому что
  закрыт заголовок над ней.
- **Номер пункта не проверяется против номера этапа.** Пункт 97.7 лежит под
  заголовком этапа 104.
- **Открытый этап без единого пункта.** 231 состоит из одного заголовка: ни
  декомпозиции, ни причины. Он висит в очереди, ничего про себя не сообщая.
- **Словарь статусов не закреплён.** Заголовки несут `done`, `todo`, `stop` и
  `in_progress`; поиск по `in-progress` не находит ничего, и два открытых
  этапа (235 и 237) при таком поиске пропадают из очереди целиком.

Общее у всех четырёх: роадмап проверяется вниманием, а внимание кончается на
пятитысячной строке. Значит проверять должен гейт.

- 279.1 Гейт `scripts/check_roadmap_structure.py`: статус этапа из закрытого
  словаря; статус у каждого пункта; номер пункта совпадает с номером своего
  этапа; в закрытом этапе нет незакрытых пунктов; открытый этап имеет хотя бы
  один пункт. Нумерация вложенная: этапы идут и `234`, и `2.5`, пункты под
  ними — `2.5.1.1`; принадлежность определяется префиксом с точкой. Каждая
  проверка показана красной на образце. — `done`
- 279.2 Гейт поднят в CI отдельным тестом, а не отдельной джобой. — `done`
- 279.3 Остатки закрытых этапов вынесены наружу: 249.3 — в открытый этап 246
  про обратную связь, 266.4 — отдельным этапом 280. Пункт 97.7 возвращён под
  свой этап. — `done`
- 279.4 Этап 231 закрыт: его документационная часть сделана этапом 254,
  наблюдаемость деплоится вне репозитория и своего деплоя здесь не получает. — `done`
- 279.5 Расхождение 249.3 и 246.3 снято: обе строки говорят об одних и тех же
  отчётах и должны говорить одно. — `done`

## Этап 280. Отказ вызывающего и наша поломка — разные вещи — `done`

Вынесено из этапа 266 (пункт 266.4), закрытого 31.08.2026: сам пункт остался
несделанным и жил внутри закрытого этапа, где его не было видно.

- 280.1 Разобрать по кодам, какие upstream-отказы означают ошибку вызывающего,
  а какие — наш неправильно собранный запрос. Найдено ревью этапа 265.6:
  `VALIDATION_ERROR` и `INVALID_TRANSITION` сегодня одинаково зовут сообщить о
  дефекте, хотя за первым часто стоит аргумент вызывающего. Типизировать их
  скопом нельзя — замолчим свои же поломки.
  Сделано 04.09.2026. Разобраны все восемь кодов `JobException` по местам, где
  апстрим их поднимает. Однозначен ровно один: все четыре места
  `INVALID_TRANSITION` говорят о статусе job против запрошенной операции, то
  есть о порядке вызовов. Он больше не приглашает завести баг.
  Остальные оставлены приглашающими, и это решение, а не недосмотр:
  `VALIDATION_ERROR` покрывает и «Некорректный id job», и «{поле} должен быть
  целым числом» о запросе, который собрали мы; `FORBIDDEN` — и «Нет доступа к
  этой job», и «Клиника не определена», то есть непрошедшую авторизацию;
  `INTENT_REJECTED` поднимается, когда распознаватель апстрима не вернул
  структуру; `SANITIZER_REJECTED` — когда санитайзер отверг сгенерированный
  апстримом SQL. Причины записаны рядом с кодом, чтобы список не разросся
  без такого же разбора. — `done`

## Этап 281. Проверить на живом событии, что трекинг не носит чужих данных — `done`

Вынесено из этапа 234 (пункт 234.3), закрытого 23.08.2026 со статусом
`supervisor_pending`: проверка так и не сделана, а внутри закрытого этапа её
не было видно ни в очереди, ни в разборах.

Часть исходной формулировки с тех пор устарела: домен клиники решением
21.08.2026 персональными данными не считается. Остаток — email и токены —
в силе.

**Проверка 02.09.2026.** Разобрано **80 событий** — самое новое и самое старое
у каждого из 40 issue проекта `python` за две недели (21.08–02.09). Значения
не выгружались в переписку: разбор печатал путь поля, детектор и маску.

Чего в событиях **нет** ни одного: email, JWT, bearer-токен, телефон. Личных
имён по словарю этапа 277 — ни одного. Санитайзер срабатывает **3722 раза в
260 разных местах**; `Authorization`, `X-Forwarded-For`, `X-Real-Ip`,
`Mcp-Session-Id` и `X-Openai-Session` вычищены в 100% случаев.

Найдено другое — чужие данные не клиники, а **вызывающего**:

- **`X-Openai-Subject` не вычищается** (4 события). Это устойчивый
  идентификатор конечного пользователя на стороне вызывающей платформы.
  Соседний `X-Openai-Session` вычищается — но только потому, что в его имени
  случайно оказалось слово `session`. Правило про личность вызывающего в
  списке отсутствует.
- **Метаданные запроса утекают через переменную фрейма.** Заголовки чистятся
  в `request.headers`, но их копия в локальной переменной `meta_dict` проходит
  мимо: `x-codex-turn-metadata` (310 символов, среди них путь рабочего
  каталога вызывающего), `threadId`, `claudecode/toolUseId`. Соседний
  `progressToken` вычищен — снова случайно, по слову `token` в имени.

Обе находки одного рода: защита держится на том, что в имени поля случайно
встретилось знакомое слово. Ровно так же в этапе 278 адрес выгрузки уехал в
лог мимо нашего кода.

- 281.1 Живое событие в трекинге: убедиться, что в нём нет email и токенов.
  Сделано на 80 событиях; результат выше. — `done`
- 281.2 Личность вызывающего (`subject`) вычищается по правилу, а не по
  случайному совпадению слова. — `done`
- 281.3 Метаданные запроса вызывающего не переживают попадание в переменную
  фрейма. — `done`
- 281.4 Сторож на обе находки; в `AssumptionLog` записано, на каких именно
  событиях проверяли и что искали. — `done`
- 281.5 Ревью диффа: правило опознаёт поле по тому, что это за поле, а не по
  форме события. Чистка спускается внутрь вложенных словарей и списков —
  копия заголовков в локальной переменной больше не проходит под безопасным
  внешним именем; имена листьев метаданных вычищаются сами по себе. — `done`

## Этап 282. Сессию нельзя отозвать на сервере — `stop`

Вынесено из этапа 52 (пункт 52.3.3), закрытого без статуса: работа отложена
«до хранения сессий в БД» и с тех пор не значилась нигде. Найдена гейтом
этапа 279 — до него вложенные пункты вида `52.3.3` разбор не видел вовсе.

- 282.1 Отзыв сессии на сервере **не нужен** — решение Владимира 02.09.2026.
  Срок жизни сессии уже сутки (пункт 52.3.2), а хранение сессий в БД ради
  отзыва стоит дороже остаточного риска. — `done`
- 282.2 Возвращать — только при появлении сценария, где сутки слишком много:
  общий компьютер в клинике, увольнение сотрудника, утечка cookie. — `stop`

## Этап 283. Инжекция известных проблем не сработала ни разу — `done`

Источник: проверка 02.09.2026 по проду. В `known_issue_match_events` за всю
историю продукта — **одна строка**: 28.08.2026, проблема №19, инструмент
`create_report_ai_job`, источник `report`. Событий `injection` и `auto` —
**ноль с мая 2026**.

При этом механизм жив и подключён: `augment_tool_error`
(`agent_feedback_service.py:804`) обёрнута вокруг каждого инструмента в
`tools/__init__.py:63`. База заряжена: 31 проблема из 33 matchable, 13 обходов
с валидным плейбуком, 11 правил написаны аккуратно. Ноль — не про проводку.

Две причины, обе структурные:

- **Отпечатки двух путей не совпадают по построению.** Инжекция считает
  фингерпринт из живого исключения: `error_code = exc.__class__.__name__`
  (`ToolError`), `http_status = None`, `params_shape = None`. Известная проблема
  получает фингерпринт из отчёта, где те же поля заполняет модель, а докстринг
  `report_problem` прямо запрещает ей копировать сырой текст ошибки. 20 проблем
  из 33 имеют только отпечаток и ни одного правила — они не сработают никогда.
- **Правила ждут падения, а проблемы — не падения.** Все 11 правил ищут
  `error_code = ToolError` плюс подстроку в тексте. А известные проблемы в
  массе — успешные вызовы с плохим содержимым: молча потерянная дата в
  `create_admission`, неполный ответ `get_admissions`, вечно висящий отчёт
  Report AI, технические строки в выручке. Ничего не бросается — инжекции не на
  чем сработать.

База знаний собрана ровно из того класса проблем, который механизм доставки не
видит в принципе.

- 283.1 Счётчик попыток инжекции по инструментам и исходам
  (`vetmanager_known_issue_lookups_total`, метки `tool` и `outcome`:
  `matched` / `no_match` / `lookup_failed`). Отказ поиска считается отдельно:
  он ограничен таймаутом, и «не успели посмотреть» не должно выглядеть как
  «посмотрели и не нашли». — `done`
- 283.2 Отпечаток, пришедший из отчёта, перестаёт быть ключом для инжекции.
  Решено явно и сделано видимым: в `unreachable-issues` появилась колонка
  `injection`. `matchable=yes` означало «найдётся, когда человек будет
  разбирать», и читалось как «дойдёт до агента» — это разные вещи. При отказе
  инструмента проблему находит только написанное человеком правило, потому что
  рантайм считает свой отпечаток (`error_code` — имя класса, формы параметров
  нет) и он не совпадает с отпечатком из отчёта по построению. Это тот же
  разрыв, что закрыт с другой стороны этапом 295. — `done`
- 283.3 Ревизия 11 правил против настоящих падений. Проведена 05.09.2026 на
  боевых данных: 13 текстов ошибок из Sentry за 90 дней, за ними **6022
  события**. Каждое правило прогнано по каждому тексту в двух формах — как его
  видит наш код и как он выглядит в Sentry.
  **Совпадений ноль.** Причина видна и конкретна: наборы инструментов не
  пересекаются вовсе. Правила названы на `create_admission`,
  `create_hospitalization`, `get_breeds`, `get_message_reports`,
  `get_report_ai_job_data`, `get_timesheets`, `get_vaccinations`, `tool_search`,
  `create_report_ai_job`/`get_report_ai_job`. А падают на бою
  `get_invoice_by_id`, `get_invoices`, `create_medical_card`, `get_cassa_closes`,
  `get_users`, `get_medical_cards`, `get_report_export_download`,
  `save_report_ai_job_as_report`, `start_report_export`.
  Правила писались из отчётов — из того, на что жаловались, — а не из падений.
  Ни одно не имеет доказательства, что совпало с живой ошибкой, поэтому по
  собственному критерию пункта ни одно и не принимается. — `done`
- 283.4 Вторая точка входа — сверка **успешного** ответа с известными
  проблемами. Цена посчитана: 35 317 успешных запросов за 30 дней против 6022
  отказов за 90 — то есть работа примерно на два порядка чаще, чем сегодня, и
  на горячем пути.
  **Решение владельца 06.09.2026: пока не делать.** Основание — не цена сама по
  себе, а то, что механизм ещё ни разу не сработал: 11 правил против 6022
  настоящих отказов дали ноль совпадений (283.3). Расширять на успешные ответы
  значит увеличить нагрузку примерно в сто раз у механизма, который не работает
  вовсе. Возвращаться сюда — когда хотя бы одно правило совпадёт с живой
  ошибкой; до тех пор чинить надо правила, а не охват. — `stop`
- 283.5 Эффективность инжекции попадает в продуктовые метрики: доставки против
  отказов, а не одно голое число событий. Оговорка «пока не накопится ни одного
  совпадения» снята этапами 305–307.
  Из двух вариантов выбран второй — **отчёт ходит в Prometheus**. Первый
  («счётчик доезжает до БД») означает строку на каждое обращение: цену этого
  измерил этап 305 — 9 400 записей за сутки в пике. Промежуточный вариант,
  почасовая свёртка в своей таблице, отклонён по цене внедрения: миграция и
  запись в горячем пути ради секции, под которой пока 14 наблюдений.
  Разобрано попутно: **числитель нельзя было брать из журнала БД** — в
  `known_issue_match_events` нет колонки `kind`, и разрез по потокам оттуда
  недостижим. Поэтому обе величины берутся из одной метрики одним ответом:
  `matched` против суммы по всем `outcome`. Окно у них совпадает физически, а
  не по подписи.
  Запрос — `sum by (kind, outcome) (increase(...[1h]))` диапазонно, шаг час:
  приращение считает Prometheus по каждому ряду и только потом суммирует, так
  что **сброс счётчика при рестарте больше не искажает знаменатель**, а
  рестарт одного ряда не маскируется ростом соседнего. Цена — экстраполяция:
  абсолютные числа поданы как оценка, отношение к ней устойчиво.
  Главное, что охраняет этап: **секция несёт эффективную глубину данных**.
  Ряд счётчика начинался 06.09.2026, окно отчёта — 30 дней; отношение «за 30
  дней» по суткам данных — не приблизительная правда, а неправда. Недоступный
  Prometheus даёт «нет данных» с причиной, отсутствие `matched` внутри потока —
  ноль, нулевой знаменатель — «не считается»: три разных ответа, а не один
  ноль. — `done`

## Этап 284. Вход поддержки — GitHub Issues, а не чужая почта — `done`

Источник: разбор поддержки 02.09.2026. Ссылка «Поддержка» на лендинге ведёт на
`mailto:support@vetmanager.cloud` — в двух местах (`landing_page.py:2131`,
футер `:2153`), и прибита тестом `tests/test_landing_page.py:281`. В
`AssumptionLog.md` этот адрес записан как **placeholder, требующий верификации**,
и в таком виде живёт на боевом лендинге.

Адрес чужой: это саппорт компании, у которого нет ни доступа к коду и логам
проекта, ни знания о нём. Продукт личный и открытый — обещание поддержки,
адресованное чужой очереди, не выполняется никем.

Решение Владимира 02.09.2026: **вход поддержки — GitHub Issues**. Там возврат
ответа встроен (уведомления, тред, история) и не требует ни почтового контура,
которого в проекте нет, ни ручной рассылки.

- 284.1 `mailto:` уходит с лендинга полностью; обе ссылки ведут в issues
  репозитория. — `done`
- 284.2 Сторож: на странице не должно быть ни одного `mailto:`. Принимается
  только показанным красным — иначе он не отличит защиту от совпадения. — `done`
- 284.3 Запись про непроверенный адрес в `AssumptionLog` закрывается: допущение
  снято не верификацией, а отказом от адреса. — `done`
- 284.4 Почта поддержки — только для вошедших. Предложение Владимира 02.09.2026:
  публичная страница почту не показывает вовсе (её собирают боты), кабинет
  показывает. Аудитория при этом правильная: у вошедшего есть аккаунт, значит
  есть и настоящая проблема. — `done`
- 284.5 Адрес живёт в переменной окружения `SUPPORT_EMAIL`, а не в коде.
  Репозиторий открытый: личная почта, попавшая в `landing_page.py`, остаётся
  в истории git навсегда. Переменная не задана — блок показывает только issues,
  без пустой ссылки. — `done`
- 284.6 Сторож лендинга остаётся строгим: `mailto:` на публичной странице
  запрещён по-прежнему. Послабление касается только кабинета. — `done`
- 284.7 Переменная доезжает до контейнера. Проверка на живом проде показала
  `MISSING`: сервис `mcp` перечисляет окружение поимённо, а `.env` — только
  источник подстановки. Настройка была записана оператору, деплой прошёл
  успешно, и ничто не упало — приложение видело пустую строку. Сторож проверяет
  правило, а не переменную: всё, что предложено в `.env.example` и читается
  рантаймом, обязано быть объявлено в сервисе. — `done`

## Этап 285. Половина настроек рантайма не объявлена в контейнере — `done`

Источник: разбор дефекта 284.7 (03.09.2026). Сервис `mcp` в `docker-compose.yml`
перечисляет переменные окружения поимённо; `.env` — только источник подстановки.
Не названа в `environment:` — внутри контейнера не существует, что бы ни было
записано на сервере. Отказ тихий: код видит пустую строку и работает по
умолчанию, деплой при этом зелёный.

Первая оценка — «читает 33, объявлена 21, мимо 12» — была занижена вдвое,
потому что считалась одной формой чтения: `os.environ.get("ИМЯ")` в корне,
`tools/` и `vm_transport/`. Мимо счёта проходили пакет `auth/` целиком,
обёртки `env_int` / `env_float`, `_is_truthy_env` и — главное —
`get_rate_limit_config("ПРЕФИКС")`, который **собирает имя из префикса**:
литерала `WEB_LOGIN_RATE_LIMIT_ATTEMPTS` в коде нет, грепом по имени его не
найти. Настоящие числа: рантайм читает **51**, объявлена **21**, не доезжало
**30** — включая все восемь настроек лимитов входа, регистрации и OAuth.

Тревожная часть — настройки безопасности: `WEB_ENABLE_HSTS`,
`WEB_SESSION_SAMESITE`, `WEB_TRUSTED_PROXY_IPS`, `FORWARDED_ALLOW_IPS`.
Оператор считает их настраиваемыми — их читает код, про них написано в
документации, — а на боевом контуре они не управлялись вообще.

Побочно нашёлся второй законный канал доставки. `ERROR_TRACKING_RELEASE` — не
настройка оператора, а версия кода: `deploy_server.sh` подставляет её через
`--build-arg`, `Dockerfile` закрепляет как `ENV`. Первая версия исправления
честно объявила её в `environment:` — и тем сломала бы прод: `GIT_SHA` на
сервере не экспортирован, подстановка дала бы `unknown` и затёрла настоящий SHA
в трекинге ошибок. Канал признан, но узко: имя засчитывается, только если
`Dockerfile` реально его закрепляет, и отдельный тест держит список из одного
имени, чтобы канал не стал отговоркой на всё.

- 285.1 Пройти по каждой: объявить в сервисе, либо убрать чтение из окружения.
  Объявлены все тридцать. — `done`
- 285.2 Настройки безопасности разобрать первыми и отдельно. Разобрано на живом
  контуре: HSTS не отдавался ни приложением, ни nginx; `WEB_TRUSTED_PROXY_IPS`
  пуст, поэтому `X-Forwarded-For` от nginx не принимался и клиентом считался
  шлюз докер-сети `172.18.0.1` — привязка токена к IP привязывала всех к одному
  адресу, а лимиты входа считались в общее ведро. — `done`
- 285.3 Расширить сторож с `.env.example` на весь рантайм. Сделано вместе с
  тестом «у извлекателя есть зубы»: сузить извлекатель — простейший способ
  сделать сторож зелёным, поэтому по представителю каждой формы чтения
  проверяется явно. Разбор объявлений вынесен в один экземпляр, сторож этапа
  284 берёт его оттуда же — две регулярки разъехались бы при смене формы
  записи, и это уже произошло по ходу работы. — `done`
- 285.5 Пустое значение не должно отличаться от незаданного по последствиям:
  форма объявления не создаёт пустых строк, читатели числовых настроек терпят
  пустое значение и возвращаются к своему дефолту. — `done`
Внешнее ревью диффа (Codex, 03.09.2026) нашло дефект тяжелее исходного:
объявление вида `NAME: ${NAME:-}` кладёт в контейнер **пустую строку**, а не
«ничего». Читатель вида `int(os.environ.get("NAME", "10"))` получает `""`,
дефолт не применяется и процесс падает: `WEB_SESSION_MAX_AGE_SECONDS` — на
импорте `web_auth`, `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` — на инициализации
хранилища, восемь имён лимитов — на первом же входе, регистрации или обмене
OAuth-токена. То есть первая версия исправления **снесла бы прод при выкате**.

Проверено на живом compose: голое `- NAME` в списке даёт `null` — переменной в
контейнере нет; `NAME=${NAME:-}` даёт `""`. Блок переписан сквозной передачей,
а читатели переведены на терпимые `env_int` / `env_float`: оператор может
написать `DB_POOL_SIZE=` в `.env` руками, и падать из-за этого нельзя.

Тем же ревью найдены две формы чтения, которых извлекатель не видел:
`_env_flag("WEB_SESSION_SECURE", ...)` и чтение по константе
`os.environ.get(STREAMABLE_HTTP_DRAIN_ENABLED_ENV, ...)` — литерала в месте
чтения нет вовсе. Извлекатель переписан на разбор синтаксического дерева.

- 285.4 `.env.example` привести в соответствие. Настройки безопасности описаны
  с последствиями, тонкая настройка перечислена именами **без** дублирования
  значений по умолчанию: скопированное число разошлось бы с кодом. — `done`

## Этап 286. Выручка — это `invoice.amount` со статусом `exec` — `done`

Решение Владимира 03.09.2026 по известной проблеме #37 (отчёт #49): выручкой
клиники считается сумма `amount` по счетам со статусом `exec`. Определения не
было, и отчёт был именно об этом — инструмент расходился с проверенным отчётом
клиники, а сверить было не с чем.

Такой режим у инструмента **уже есть**: `get_revenue_summary(mode="invoiced")`
суммирует `amount` с фильтром `status = exec`. Дефолт при этом — `received`,
касса по exec-платежам, куда попадают технические строки перераспределения.
То есть дефолт отвечает не на тот вопрос, а модель не знает, что режимов три
и какой из них соответствует выручке.

- 286.1 Дефолт `mode` перевести на `invoiced`. Это меняет ответ инструмента для
  уже работающих пользователей — изменение объявляется явно, а не тихо. — `done`
- 286.2 Описание инструмента называет определение вслух: выручка — `amount`
  счетов со статусом `exec`; `received` — касса, `paid_by_executed_invoices` —
  оплаченное по exec-счетам. Сегодня описание перечисляет режимы, но не говорит,
  какой из них воспроизводит отчёт клиники. — `done`
- 286.3 Известная проблема #37 закрывается с публичным резюме: расхождение было
  не ошибкой подсчёта, а отсутствием определения. — `done`
- 286.4 Сторож на определение: `invoiced` обязан фильтровать по `status = exec`
  и суммировать `amount`. Правило записано в тесте, а не только в описании. — `done`

## Этап 287. Явно запрошенный scope отклоняется до согласия владельца — `done`

Источник: известная проблема #38 (отчёт #50), разбор 03.09.2026. Проблема **не
на стороне Ветменеджера** — это наш authorize-эндпоинт.

`_prepare_authorize_request` сравнивает запрошенный scope с **регистрацией
клиента** (`client.scope`) и при превышении отвечает `invalid_scope`
(`oauth_service.py:446`). Регистрация по умолчанию — scopes пресета
`report_ai` (этап 202.2). Дальше по флоу `narrow_oauth_authorize_request_scope`
всё равно выдаёт grant по пресету, **выбранному владельцем на экране согласия**,
а не по запрошенному.

Отсюда перекос: клиент, ничего не запросивший, доходит до согласия и может
получить права на запись, если владелец выберет такой пресет. Клиент,
запросивший `pets.write` честно и явно, отклоняется у двери — до того, как
владелец вообще что-то увидел. Агент наказан за прямоту.

Смежное: инструменты записи при этом видны такому клиенту в `tools/list`.
Правило доступа требует обратного — список фильтруется теми же правами, что и
отказ.

**Решение владельца 03.09.2026: «делай, но без риска сломать OAuth сейчас».**
Поэтому сделан только текст отказа — поведение потока авторизации не изменено
ни на шаг. Пункты, меняющие сам поток, остаются открытыми осознанно, а не
по недосмотру.

- 287.1 Проверка запрошенного scope против регистрации клиента разобрана по
  существу 06.09.2026, по коду и по бою. **Она сравнивает запрос клиента с его
  же собственным заявлением.** Регистрация открытая (DCR): клиент сам присылает
  `scope` в `/register`, и `_validate_scope` записывает присланное как есть —
  владелец в этот момент не участвует. Значит клиенту, которому нужны широкие
  права, достаточно заявить их при регистрации, и проверка его пропустит.
  Отклоняется ровно тот, кто `scope` при регистрации не прислал, получил пресет
  по умолчанию и потом попросил что-то явно: фильтруется честное поведение, а не
  чужое. На бою так и есть — **14 клиентов из 27 заявили при регистрации права
  записи**, 13 только чтение, и ни одной из этих заявок владелец не видел.
  Выданный доступ от запроса при этом не зависит вовсе: в
  `narrow_oauth_authorize_request_scope` итог — `final_scopes =
  TOKEN_PRESET_SCOPES[selected_preset]`, запрошенные scope отбрасываются, кроме
  протокольного `offline_access`; пресет выбирает владелец, а `full_access`
  требует отдельного подтверждения. Гранты это подтверждают: 18 `report_ai`,
  3 `full_access`, 2 `read_only`, 1 `frontdesk`. **Вывод: проверка не является
  границей доступа.** Граница — выбор пресета владельцем, и она держится
  независимо от того, что клиент попросил и что заявил при регистрации.
  Проверка лишь закрывает дверь перед честным клиентом к экрану, исход которого
  от его запроса всё равно не зависит. Оставлена по решению владельца
  (287.2); записано, чем она **не** является, чтобы её не приняли за
  защиту. — `done`
- 287.2 Явно запрошенный scope, который владелец **вправе** выдать, доводить до
  экрана согласия, а не отклонять заранее. Решение владельца менялось дважды и
  оба раза записано. **06.09.2026, первое: оставить отказ заранее** —
  основанием было «экран согласия это место, где клиент может выпросить больше,
  чем нужно». **06.09.2026, второе, после разбора 287.1: убрать проверку.**
  Посылка первого решения не подтвердилась: выпросить больше на экране нельзя —
  выдаётся ровно выбранный владельцем пресет, — а выпросить больше при
  регистрации можно молча, и 14 клиентов из 27 это уже сделали. То есть ранний
  отказ не закрывал ту дыру, ради которой его оставляли, и бил только по
  честному клиенту. Регистрацию не трогаем: заявленное там ни на что не влияет,
  а ошибка в ней ломает подключение целиком. Сделано 06.09.2026: сравнение
  снято, вместе с ним — текст отказа (287.4) и мёртвый расчёт запрошенных tool
  scopes. Замер на бою до правки: тот же запрос давал HTTP 400 `invalid_scope`.
  Внешнее ревью, два прогона, три finding, все приняты; отдельно подтверждена
  совместимость состояний, подписанных до выката, — человек, стоящий сейчас на
  экране согласия, не потеряет `offline_access`. — `done`
- 287.3 Инструменты, которые заведомо не сработают при текущей регистрации,
  не показываются в `tools/list`. Решение владельца 06.09.2026: прятать.
  Разобрано в тот же день после 287.2 — **работы не осталось, и вот почему.**
  Пункт был написан, когда регистрация клиента ограничивала запрос; после 287.2
  она не ограничивает ничего, кроме `offline_access`. Значит инструмент может
  заведомо отказать только по правам **токена**, а список по правам токена уже
  фильтруется с этапа 271: `ToolVisibilityMiddleware.on_list_tools` спрашивает
  `peek_runtime_scopes()` и оставляет то, что покрыто выданными правами. В
  реестре 120 инструментов, у 28 требование записи или удаления — они и
  скрываются у токена без этих прав. Проверено живьём 06.09.2026, причём на
  себе: `update_good_sale_price` не попадал в `tools/list` тестового клиента,
  пока владелец не выдал токен с `inventory.write`, — то самое поведение,
  которого просил пункт. Закрывается не потому, что сделано сегодня, а потому,
  что его предмет исчез вместе с проверкой регистрации. — `done`
- 287.5 Экран согласия не показывает список присланных клиентом прав. Решение
  владельца 06.09.2026. Список читался как «вот что будет выдано», хотя выдаётся
  ровно выбранный пресет, а присланное отбрасывается: экран показывал величину,
  которая ни на что не влияет, рядом с той, которая решает всё. Сделано
  06.09.2026: раздел снят, параметр `scopes` у отрисовки экрана убран целиком —
  иначе список вернулся бы первой правкой шаблона. Заодно переписаны две
  подписи под выбором уровня: они объясняли, что будет, «если выбрать уровень
  шире технического запроса», то есть обсуждали список, которого на странице
  больше нет. Перечень прав самих пресетов остался. — `done`
- 287.4 Отказ называет причину и следующий шаг: уровень доступа выбирает
  владелец в кабинете при подключении, повторные попытки клиента ничего не
  меняют. Текст вынесен в отдельную функцию и покрыт сторожем на правило,
  а не на фразу. **Снято вместе с самой проверкой в 287.2 (06.09.2026):** отказа
  больше нет, значит нет и текста отказа. Работа не пропала — она полгода
  держала объяснимость того, что теперь просто не происходит. Правило «отказ
  называет следующий шаг» остаётся в силе для отказов на вызове инструмента,
  у которых свои сторожа. — `done`

## Этап 288. Правило «массовое берём отчётом» доходит до модели — `done`

Источник: вопрос Владимира 03.09.2026 — «ты в тулах подписал, чтобы большие
выборки делал через отчёты?». Нет, не подписал. Решение по отчёту #60 было
записано только в известную проблему #41, а она доходит до агента через
инжекцию, которая за всю историю продукта не сработала ни разу (этап 283).
На поведение решение не влияло никак.

Описание инструмента — единственный канал, который агент читает всегда.
Поэтому правило записано туда, где ошибку и совершают: у инструментов, по
которым естественно пойти циклом, и встречно у самого Report AI.

- 288.1 `get_invoice_by_id` и `get_invoice_documents` называют отчёт как
  альтернативу поштучному обходу и прямо говорят, чего не делать. — `done`
- 288.2 `create_report_ai_job` встречно подтверждает, что массовая выборка —
  его работа, а не цикл по read-инструментам. — `done`
- 288.3 Правило живёт в собственном словаре `BULK_DESCRIPTION_SUFFIXES`.
  Первая попытка вписала его в словарь приватных суффиксов: до модели оно
  доходило, но правило про объём и правило про приватность в одном ящике
  со временем теряются оба. — `done`
- 288.4 Сборка итогового описания вынесена в `compose_tool_description` и
  используется и продакшеном, и сторожами. Первая версия сторожа читала только
  `SPECIAL_TOOL_DESCRIPTIONS` и поэтому не видела, что правило лежит не там. — `done`

## Этап 289. Включение защиты, которая никогда не работала — `done`

Источник: выкат этапа 285, 03.09.2026. Как только `WEB_TRUSTED_PROXY_IPS`
заработал и адреса клиентов стали настоящими, привязка токена к IP начала
действовать — и сломала тринадцать активных токенов.

Причина в том, чем эти маски были. Токены выдавались с адресом, который
приложение считало адресом клиента, а считало оно им шлюз докер-сети
`172.18.0.1`. Пока так было, маска совпадала у **любого** клиента: защиты не
существовало, но всё работало. Когда адреса стали настоящими, маска перестала
совпадать **у кого угодно**. Затронутые аккаунты — 3, 6, 9, 35, 36, среди них
второй по трафику. Первым отказ поймал наш же post-deploy смоук
(`token_auth_failed_ip_denied`, токен 52), а не пользователи.

Маски мигрированы на `*.*.*.*` — это не ослабление, а честная запись того,
чем они были. Миграцию выполнил владелец: запись в клиентские данные на бою
агенту не доверена, и правильно.

Урок шире случая: **у защиты, которая никогда не срабатывала, есть
пользователи — те, кто на её неработоспособности держится.** Прежде чем
включать такую защиту, надо посмотреть, какие данные накопились в расчёте на
сломанное поведение, и мигрировать их тем же ходом. Ни один тест этого не
ловит: в репозитории таких данных нет, они только на бою.

- 289.1 Найти остальные защиты, которые сегодня не действуют, и проверить
  каждую на тот же вопрос: что накопилось в расчёте на её бездействие.
  Сделано 05.09.2026 сплошным обходом на бою, а не по памяти: проверены все
  выключатели, читаемые из окружения, и их фактическое действие в процессе.
  Действуют: проверка полей фильтра и сортировки (переменные не заданы, значение
  по умолчанию — включено), доверенный прокси, HSTS, лимиты через Redis,
  трекинг ошибок (свежие события в Sentry).
  **Не действует ровно одна — привязка токена к IP.** Все 64 активных токена
  имеют маску `*.*.*.*`; настоящие маски остались только у отозванных. Это
  прямое следствие миграции самого этапа 289 и потому не сюрприз, но означает,
  что защита существует и не защищает никого. Возвращение её в работу — тот же
  случай, что 285: 64 записи держатся на её бездействии, и включать её надо
  вместе с их миграцией, а не вместо. Решение продуктовое: либо выдача токена
  ставит настоящую маску по умолчанию, либо возможность признаётся ненужной и
  снимается. — `done`
- 289.2 Выкат, который меняет смысл уже выданных учётных данных, обязан нести
  миграцию этих данных в том же ходе, а не полагаться на то, что заметят по
  отказам. Записано правилом в `CLAUDE.md` § 6.0 вместе с тремя вопросами
  перед выкатом; «не меняет» — тоже ответ, и он тоже записывается. — `done`
- 289.3 Post-deploy смоук поймал отказ, но сообщил только тип исключения
  (`RuntimeError`). Причина — `token_auth_failed_ip_denied` — нашлась только
  в логах прода. Смоук называет шаг, вид отказа, код статуса и идентификатор
  запроса; тела ответов, заголовки и токен по-прежнему не печатаются никогда.
  Проверяется поведением против подставного сервера, а не наличием слов в
  исходнике. — `done`
- 289.4 Ответы `/mcp` несут `X-Request-ID`. Побочная находка 289.3: диагноз
  обещал идентификатор, по которому строка находится в журнале прода, но
  `attach_request_context_headers` вызывался только из веб-страниц и выгрузок —
  на `/mcp` заголовка не было, и в диагнозе всегда стоял бы прочерк. Касается
  не только смоука: любому MCP-клиенту нечем было связать свой отказ с нашим
  журналом. Middleware на чистом ASGI, не `BaseHTTPMiddleware` — последний
  буферизует ответ и ломает потоковую отдачу streamable-http. Отдельный тест
  проверяет, что middleware **установлен** в отдаваемое uvicorn приложение, а
  не просто написан. — `done`

## Этап 290. Кличка и имя без фамилии — не персональные данные — `done`

Решение Владимира 03.09.2026, при разборе этапа 246: «кличка и имя без фамилии
оставляй, не санитайзь».

Санитайзер обратной связи вычищал `pet: Рекс` и `кличка Барсик` наравне с
фамилией, адресом и телефоном. Цена была не в приватности, а в пользе: отчёт
«поиск не находит [REDACTED] по кличке» невозможно ни воспроизвести, ни понять.
Ради защиты, которая никого не защищала — «Рекс» есть у тысяч питомцев, — из
жалобы уходило её содержание.

Решение действует в двух местах, и одного мало. Санитайзер чистит текст перед
записью, но до него текст готовит модель, которой **три** разных места велели
подставлять `<patient>`: `server.py`, `tool_descriptions.py`, `tools/feedback.py`.
Поменять только санитайзер значило бы принять решение, которое ни на что не
влияет: кличка исчезала бы раньше, чем доходила до нас.

- 290.1 Кличка не чистится: правило `contextual_patient` снято, из
  `PRIVACY_REDACTIONS` убрано — одна кличка больше не поднимает
  `possible_pii`. — `done`
- 290.2 Значение после метки `client:` / `owner:` чистится целиком, включая
  одиночное слово. Попытка отличать там имя от фамилии по списку суффиксов
  была написана и **отклонена**: внешнее ревью и проверка показали, что список
  пропускает Толстой, Горький, Белая, Кац, Смит, Ivanov, Smith — обычные
  фамилии, а не экзотику. Указание владельца «имя без фамилии оставляем» при
  этом выполняется: санитайзер трогает только размеченные конструкции, а имя в
  свободном тексте («Иван просит выгрузку») он не видел никогда. — `done`
- 290.3 Все места, где модели велели прятать кличку, переписаны: три
  исполняемых (`server.py`, `tool_descriptions.py`, `tools/feedback.py`) и две
  документационных (`README.md`, требования в `artifacts/`). Последние нашло
  внешнее ревью: сторож, проверявший только исполняемые, был зелен при живых
  старых обещаниях — а именно по документации описания и переписывают в
  следующий раз. — `done`
- 290.4 `REDACTION_VERSION` поднята до 3: по ней видно, каким правилом чищен
  отчёт. — `done`
- 290.5 Тесты этапов 150 и 160, закреплявшие прежнее правило, обновлены с
  пометкой, что это осознанный разворот по решению владельца, а не ослабление
  по недосмотру. Сторож этапа 160 не просто лишён проверки: он теперь держит
  **новое** правило на всех трёх поверхностях — правило, названное на одной
  из трёх, действует случайно. — `done`

Остаточный риск: имя, написанное в свободном тексте без метки, санитайзер не
трогал и не трогает — это и есть выполнение указания владельца, но означает,
что модель, написавшая «Иванов Пётр не видит счёт» без метки `client:`,
сохранит фамилию. Защита от этого — инструкция модели, а не регулярное
выражение; так было и до этапа.

## Этап 291. Проба запирала домен собственным флагом — `done`

Инцидент 04.09.2026, домен `alternativa` (аккаунт 7, крупнейший по трафику).
С вечера 03.09 клиника не могла сделать ни одного запроса, включая
`get_cassas`: каждый ответ — `VM API circuit breaker half-open for alternativa;
probe already in flight`. Только за 06:35–09:21 МСК — 8 704 таких отказа. Сам
Ветменеджер работал. Вылечилось перезапуском процесса.

Предыстория: скрипт клиники двое суток тянул позиции счетов через
`get_invoice_by_id` в три потока и упирался в лимит API Ветменеджера. Это тот
же отчёт #60 и тот же случай, ради которого в этапе 288 в описания инструментов
вписано правило брать массовое заданием Report AI.

**Причина.** Ответ 429 повторяется, но намеренно **не** считается отказом
брейкера: ограничение темпа — не признак нездоровья апстрима. Проба, получив
429, идёт на второй заход и перед ним перепроверяет брейкер (пункт 105.2). Там
она видит `probe_in_flight = True` — **свой собственный флаг**, — считает, что
пробует кто-то другой, падает с `probe already in flight` и помечает
`_breaker_resolved = True`. Аварийный путь после этого намеренно ничего не
освобождает. Выхода нет: в `half_open` не тикает таймер, кулдаун проверяется
только для `open`. Домен заперт до перезапуска.

**Ложная гипотеза, стоившая часа.** Сначала причина была объявлена отменой
задачи: `await` в `finally` якобы падает с `CancelledError` и страховка не
срабатывает. Написанный под неё тест оказался зелёным и на неисправленном
коде — несостязательные asyncio-локи не уступают управление, и `finally`
успевает отработать. Гипотеза отброшена, страховка со `shield` снята как
лечение несуществующей болезни.

- 291.1 `check_breaker_allows` сообщает вызывающему, впущен ли он как проба;
  держатель пробы не перепроверяет брейкер перед повтором. — `done`
- 291.2 Срок годности пробы: висит дольше `BREAKER_PROBE_TIMEOUT_SECONDS`
  (по умолчанию 60 с) — считается брошенной, впускается новая. Лечит любую
  причину утечки флага, а не только найденную. — `done`
- 291.3 Сторож воспроизводит инцидент через настоящий `_request` с ответом
  429, а не заглушкой рядом. — `done`
- 291.4 Алерт в Telegram на залипание брейкера. Встроен в существующий
  `/opt/vps-monitor.sh` на боевом сервере (релей, глушение повторов и cron уже
  там; секрет остаётся в одном экземпляре). Сигнал — метрика Prometheus
  `circuit_half_open_busy`, порог 20 отказов за 10 минут: проверено на самом
  инциденте, где показатель доходил до 415 при фоне ноль. Второй порог — на
  `circuit_open`, это уже недоступность апстрима. Путь доказан целиком:
  прогон с заниженным порогом отправил боевой текст в канал. Мониторинг живёт
  вне репозитория, здесь только запись о нём. — `done`
- 291.5 Ответить клинике: что было, что исправлено, какой способ выгрузки
  правильный. Владимир отписал клинике сам 04.09.2026. — `done`

## Этап 292. Клиника на собственном домене не может подключиться — `done`

Обращение 04.09.2026: клиника вводит в форме адрес, по которому открывает
Ветменеджер, и получает «Неверный формат домена клиники. Укажите только
поддомен…». Сообщение врёт — формат ввода тут не главное препятствие. Адреса
ниже условные: настоящий адрес клиники в открытом репозитории не хранится.

**Что на самом деле.** billing-api клинику знает: ключ аккаунта `clinic`,
ответ — адрес в её собственной зоне. Но `host_validation.ALLOWED_HOST_SUFFIXES`
пропускает только `vetmanager.cloud` и `vetmanager2.ru` и отбрасывает всё
остальное с текстом про billing API. То есть **правильно введённый ключ тоже не
подключается**: клиника на своём домене не может подключиться в принципе, а
первая стена (формат ввода) прячет вторую за неверной причиной. Проверено
прогоном в тест-контуре: `'vm.clinic.example' -> REJECT` на форме,
`Resolved host is not allowlisted for domain 'clinic'` на резолве.

**Решение владельца по хранению.** Публичные зоны Ветменеджера остаются в коде —
это не секрет. Собственные адреса клиник в репозиторий не попадают: они живут
в `.env` на сервере, потому что это не наши домены и их состав меняется по мере
подключения клиник. В git — только имя переменной и разбор её формата.

**Почему это ещё и строже, чем было.** Список зон разрешает *любой* хост в зоне;
запись `ключ=хост` привязывает конкретный аккаунт к конкретному адресу. Проверка
добавляется к существующей, а не заменяет её: неверная запись не может отобрать
доступ у клиники, которая работает сегодня.

- 292.1 `CUSTOM_CLINIC_HOSTS` — разбор карты `ключ=хост`, значения только из
  окружения, пустая по умолчанию. — `done`
- 292.2 Резолв принимает адрес клиники, если он совпадает с настроенным для её
  ключа; публичные зоны работают как раньше. — `done`
- 292.3 Форма принимает адрес, по которому клиника открывает Ветменеджер, если
  он настроен, и приводит его к ключу аккаунта. Ключ не угадываем. — `done`
- 292.4 Неполная цепочка TLS у клиники называется словами, а не «Ветменеджер не
  отвечает»: браузер докачивает промежуточный сертификат сам, строгий клиент —
  нет, и без объяснения это приходит в поддержку как наша поломка. — `done`
- 292.5 Сторож утечки: адреса клиник не попадают в открытый репозиторий.
  Заведён после того, как адрес был вписан в PRD, Roadmap и docstring этого же
  этапа и пойман внешним ревью. — `done`
- 292.6 Прописать адрес обратившейся клиники в `.env` на боевом сервере и
  проверить подключение живьём. Вне репозитория. Сделано 04.09.2026: старт
  сообщил `custom_clinic_hosts_configured host_count=1`, форма приводит
  введённый адрес к ключу аккаунта, резолв возвращает origin вместо отказа.
  Дальше упирается уже в сертификат клиники — проверка из боевого контейнера
  даёт `tls_verification_failed`, то есть человек получит текст про неполную
  цепочку, а не «Ветменеджер не отвечает». — `done`
- 292.7 Ответить клинике, когда подключение проверено. Владимир отписал
  клинике сам 04.09.2026. — `done`

## Этап 293. Однодневный диапазон счетов возвращает пусто, а любой — теряет последний день — `done`

Источник: отчёт #61 от 03.09.2026 (аккаунт 35). Агент попросил счета за один
день через `date_from` и `date_to` с одной датой и получил `totalCount=0`, хотя
`get_average_invoice` по тому же дню показывал счета. Отчёт не про непонимание
контракта: агент сделал ровно то, что написано в описании инструмента.

**Что на самом деле.** `invoice.create_date` — `timestamp`, а фильтр строится
как `create_date <= '2026-09-02'`, то есть сравнивается с полуночью. Совпадёт
только счёт, созданный ровно в `00:00:00`. Отсюда два следствия, и второе хуже
первого: однодневный диапазон возвращает пусто, а **любой** диапазон молча
теряет свой последний день. Первое видно сразу, второе — только сверкой.

Проверено на живом стенде 04.09.2026: `date_from=2026-09-02, date_to=2026-09-02`
даёт `totalCount=0`; `date_from=2026-09-02, date_to=2026-09-03` даёт 27, и
первая же строка — счёт с `create_date = 2026-09-02 11:17:42`, которого «не
существовало» в предыдущем запросе.

**Почему дожило.** Ровно этот дефект уже чинили — известная проблема #21
«get_payments date filters now use whole-day timestamp range», статус `fixed`.
Починили один инструмент из двух. В `tests/test_ergonomic_filters.py` тест,
прибивающий **неверное** поведение `get_invoices` (`<=` с голой датой), стоит
непосредственно над тестом, прибивающим **верное** поведение `get_payments`
(`>= начало дня`, `< начало следующего`). Зелёный тест сделал дефект похожим
на решение.

- 293.1 `get_invoices`: `date_from`/`date_to` переводятся на границы суток —
  `>= начало дня` и `< начало следующего дня`, как уже сделано для
  `invoice_date_from`/`invoice_date_to` в том же файле. Сторожевой тест
  переписан и показан красным по правильной причине: он защищал дефект. — `done`
- 293.2 Аудит остальных сравнений голой даты с timestamp-колонкой:
  `get_debtors` (`client.last_visit_date` — `timestamp` по схеме),
  `_inactive_helpers`. Оба оказались тем же дефектом и починены; прибивавшие
  их тесты переписаны — всего таких тестов в этапе оказалось три.
  Внешнее ревью независимо обошло `tools/` и других мест не нашло. — `done`
- 293.3 Сторож: новую границу «голая дата против timestamp-колонки» нельзя
  добавить молча. Реестр `VM_TIMESTAMP_FIELDS` в `vm_datetime` — шесть полей,
  тип каждого сверен по схеме, а не по памяти (одно, вписанное по догадке,
  из реестра убрано). Проверка разбирает `tools/*.py` как AST: значение,
  пришедшее из `parse_date_param` или обёртки над ним, не может стать границей
  такого поля без обёртки в сутки. Первая версия сторожа знала только прямой
  вызов и **не ловила главный случай** — в `get_invoices` даты идут через
  локальную `_parse_date_range`; проверено на дореформенном коде из `dbe3764`,
  теперь ловит оба. — `done`

## Этап 294. Ответ агенту был написан и замолчал из-за переименования инструмента — `done`

Источник: отчёт #62 от 03.09.2026 (аккаунт 44) — Report AI отдал ровно 1000
строк с `limited=false` и оборвался, не дойдя до конца периода. Знание об этом
у нас есть с **18.06.2026**: известная проблема #11, severity `high`, playbook
дословно говорит «не ждите больше 1000 строк, идите через экспорт».

**Что произошло.** Этап 276 (01.09.2026) переименовал `get_report_export_file`
в `get_report_export_download`. Playbook #11 остался со старым именем.
`validate_agent_playbook` отвергает playbook **целиком**, если хоть один
инструмент в `recommended_tool_sequence` не найден в реестре. Проблема выпала
из выдачи агенту 01.09, отчёт пришёл 03.09 — через два дня. Агент упёрся в
ограничение, которое мы описали три месяца назад, и не услышал ничего.

Отказ валидации ничего не пишет в лог и не увеличивает ни один счётчик.
`unreachable-issues` показывает такую проблему в одном ряду с теми, где
playbook просто не написан, — «нет playbook» и «playbook отвергнут» выглядят
одинаково, хотя чинятся по-разному. На 04.09 из 20 сохранённых playbook
невалиден ровно один — и это #11.

То же имя живёт в `related_tool` проблемы #29, то есть по инструменту она тоже
не найдётся никогда.

Починить существующий playbook нечем: у `triage_agent_feedback.py` есть
`promote --playbook-json` для новой проблемы и `mark` для статуса, а команды
правки playbook нет. Runbook требует playbook у каждой привязанной проблемы и
не даёт способа его исправить.

- 294.1 Починить playbook #11 на боевой БД: заменить мёртвое имя инструмента,
  проверив результат той же валидацией, что и запись. Вне репозитория.
  Сделано 04.09.2026: `valid_before=False`, `valid_after=True`,
  `unreachable-issues` с 6 до 5, все 21 сохранённых playbook валидны.
  Проверка доставки показала, что до агента знание всё равно не доходит —
  причина в отпечатке, см. этап 295. — `done`
- 294.2 Отказ валидации перестаёт быть немым: событие `agent_playbook_rejected`
  с причиной (`unknown_tool`, `malformed_json`, `unsupported_version`, …) и
  колонка `playbook_state` в `unreachable-issues`, где отвергнутые идут первыми:
  там ответ уже написан и его надо починить, а не сочинить. Отсутствие playbook
  отказом не считается. — `done`
- 294.3 Переименование инструмента ломает проверку, а не базу знаний: тест над
  сидом сверяет каждое имя в `recommended_tool_sequence` и в `related_tool` с
  реестром инструментов. Для проблем, заведённых руками, сверку даёт связка
  `playbook_state=rejected` и причина в логе. — `done`
- 294.4 `triage_agent_feedback.py set-playbook <id> --playbook-json <файл>` —
  правка playbook у существующей проблемы с той же валидацией, что на записи:
  невалидный не заменит рабочий. Печатает, была ли проблема слышна до правки. — `done`

## Этап 295. У успешного ответа с неверными данными нет отпечатка — `done`

Отчёт #62 автоматически привязался к известной проблеме #42 — «Report AI отдаёт
идентификатор сотрудника в колонке ФИО врача». Это другой дефект. Совпадение не
случайное: отпечаток считается по `related_tool`, `http_status`, `error_code`,
нормализованному тексту ошибки и `params_shape`. У отчёта про **успешный** вызов
с неверными данными первых трёх нет вовсе, и отпечаток схлопывается до
`get_report_ai_job_data` + `["job_id"]`. Любой отчёт про этот инструмент,
вызванный с одним `job_id`, получает тот же хеш.

На 04.09 в этом ведре три отчёта — #55, #56 и #62: два про идентификаторы врачей
и один про обрыв на 1000 строк. Ещё шесть отчётов по пяти разным инструментам
имеют пустой отпечаток и не найдутся никогда.

**Неверная привязка хуже отсутствия привязки.** Отчёт помечается разобранным, в
метрике появляется совпадение, а агенту, упёршемуся в обрыв выгрузки,
предъявляется playbook про подстановку имён врачей. Пустой ответ честнее.

**Этот этап — блокирующий, а не косметический.** Проверено на бою 04.09.2026
после починки playbook #11 (этап 294.1): поиск по инциденту той же формы, что
у отчёта #62, по-прежнему возвращает **#42**, а не #11. Совпадение по отпечатку
имеет приоритет, отпечаток `5513…` принадлежит #42, а у #11 свой — `4172e4…`,
полученный в июне от отчёта, у которого признак ошибки был. Правил
сопоставления у #11 нет. То есть агент, упёршийся сегодня в обрыв на 1000
строках, получит playbook про имена врачей даже теперь, когда верный playbook
снова валиден. Пока 295 не сделан, 294.1 возвращает знание в базу, но не
доводит его до агента.

- 295.1 Отпечаток без единого признака ошибки не даёт основания для
  автоматической привязки: такой отчёт остаётся неразобранным, а не
  привязывается к первой проблеме с тем же инструментом. Правила
  `match_rules_json`, написанные человеком, продолжают работать. Граница
  проверяет смысл значения, а не непустоту: `http_status` — только `0` и
  `>= 400`, `error_code` — не из списка заглушек. Оба уточнения пришли из
  внешнего ревью: поля заполняет агент, а описание `report_problem` прямо зовёт
  сообщать и про успешные вызовы. — `done`
- 295.2 Отказ от привязки перестаёт быть немым: событие в лог с причиной, чтобы
  разбор видел, что совпадения не было и почему. Формулировка изменена при
  написании PRD: сначала здесь стояло «отчёт получает отпечаток, который
  различает такие отчёты между собой». Различить их можно только подмешав
  свободный текст отчёта — это выдуманная точность (два агента опишут одну
  поломку разными словами и всё равно не совпадут), и она ломает склейку
  настоящих повторов. Честный ответ — не привязывать, а не привязывать
  точнее. — `done`
- 295.3 Пересмотреть привязки, сделанные по отпечатку без признака ошибки, и
  перепривязать те, что оказались чужими. Сделано 04.09.2026: разобраны все семь
  вёдер, где один отпечаток держит несколько отчётов, плюс шесть отчётов вовсе
  без отпечатка. Чужой оказалась одна привязка — отчёт #62, перепривязанный на
  #11 в тот же день. В трёх вёдрах отчёты про один и тот же дефект (очередь
  Report AI, поля `get_users`, фильтр имени в `get_clients`) — привязки верные;
  в двух отчёты про разные дефекты уже стояли на разных проблемах, то есть их
  поправил человек. Отчёты без отпечатка привязаны вручную и автоматике
  недоступны в принципе. — `done`

## Этап 296. `limited` у данных ИИ-отчёта не может стать `true` — `done`

Отчёт #62 от 03.09.2026: Report AI отдал ровно 1000 строк с `limited=false`
и оборвался, не дойдя до конца периода. Агент поверил флагу, потому что наше
же описание инструмента велит ему верить:

> Returned rows are capped by Vetmanager at 10000 and `limited=true` means
> total is larger.

Обе половины этой фразы для ИИ-отчётов неверны, и проверено это не наблюдением,
а исходниками Ветменеджера.

**Механика.** В `AiReportRenderer::render()` к SQL отчёта применяется
`SqlRowLimiter::apply($sql, self::VIEW_ROW_LIMIT)`, где `VIEW_ROW_LIMIT = 1000`,
и возвращается `'total' => count($rows)` — размер уже обрезанного набора, а не
настоящий итог. Дальше `JobService::getData()` берёт этот `total` и считает
`'limited' => $total > self::DATA_ROW_LIMIT`, где `DATA_ROW_LIMIT = 10000`.

Отсюда: рендер физически не может вернуть больше 1000 строк, `total` выводится
из обрезанного набора, значит `1000 > 10000` — **`limited` у данных ИИ-отчёта
структурно всегда `false`**. Это не редкий сбой, а мёртвое поле.

**Цена.** Настоящий предел данных ИИ-отчёта — 1000 строк, и признака обрезки
нет ни одного. Наша подсказка в рантайме тоже не срабатывает: она включается при
`limited=true` либо `total >= 9000`, то есть при 1000 строках молчит. Агент
получает неполный отчёт, выдаёт его человеку как полный, и это тем опаснее, чем
серьёзнее вопрос — отчёт #62 писался для сверки, то есть под аудит.

**Это тот самый случай, где описание действительно виновато.** По отчётам #61
и #62 гипотеза «агентам не хватило описаний» не подтвердилась: оба были про
дефекты. Здесь подтверждается — но не как нехватка, а как активная дезинформация:
описание называет признаком полноты поле, которое признаком быть не может.

- 296.1 Описание `get_report_ai_job_data` говорит правду: данные ИИ-отчёта
  обрезаются на 1000 строках, `limited` для них не признак обрезки. Ровно 1000
  строк читать как «почти наверняка обрезано». — `done`
- 296.2 Рантайм называет обрезку сам: при 1000 строк подсказка про экспорт
  выдаётся независимо от `limited`, а не только выше порога 9000. — `done`
- 296.3 Оба предела — 1000 у рендера и 10000 у выдачи — записаны как разные
  величины с указанием, откуда взяты, чтобы следующий читатель не свёл их
  обратно в одну. — `done`
- 296.4 Проверить на живом стенде, что отчёт с заведомо большим числом строк
  отдаёт ровно 1000 и `limited=false`, и что подсказка теперь появляется.
  Сделано 04.09.2026 на тестовом стенде, job #86 → отчёт #52. Запрошены позиции
  исполненных счетов за 01.01–04.09; пришло ровно 1000 строк, `total=1000`,
  `limited=false`, то есть флаг утверждает полноту. Данные в этих строках
  покрывают только 01.04–28.08: потеряны три месяца в начале периода и неделя
  в конце. Подсказка `report_ai_probable_truncation` выдана. Отчёт #52 остался
  на стенде под именем с пометкой MCP stage 296. — `done`
- 296.5 Та же неправда жила ещё в README и в описаниях `start_report_export` и
  `get_report_ai_job_export`, где триггером экспорта стоял недостижимый
  `limited=true`; нашло внешнее ревью. Все копии исправлены, тест держит их
  вместе. — `done`

## Этап 297. Гонка двух выкатов выдавала себя за поломку приложения — `done`

04.09.2026 на коммит `15b5ac3` запустились два `Deploy Prod`: один зелёный,
другой красный с текстом

> ERROR: MCP container did not receive the deployed feedback fingerprint pepper.

Приложение при этом было здорово: в том же логе `MCP is healthy`, старт прошёл,
`/healthz` ответил 200.

**Механика.** Секрет заливается на сервер во временный файл
`.feedback_fingerprint_pepper.XXXXXX` внутри `/opt/vetmanager-mcp`. Синхронизация
кода идёт `rsync -az --delete` в тот же каталог. У workflow не было блока
`concurrency`, поэтому два пуша с разницей в минуты дали два одновременных
выката: `rsync` второго удалил временный файл первого как «лишний», и первый
упал на проверке наличия секрета.

**Почему это важнее самой гонки.** Сообщение называет виновным контейнер. Тот же
класс, что и остальные этапы этого дня, и уже встречавшийся здесь раньше —
монитор git, выдававший свою поломку за поломку git (`e01c1156`). Проверка,
которая ломается сама, обязана говорить о себе.

- 297.1 `concurrency: {group: deploy-prod, cancel-in-progress: false}` — выкаты
  встают в очередь. Текущий не отменяется: прерванный деплой хуже лишней минуты
  ожидания. — `done`
- 297.2 Сообщение проверки секрета различает «файл не доехал» и «файл исчез
  после заливки»: во втором случае деплой прямо говорит, что это его
  собственная проблема, называет вероятную причину (параллельный выкат) и не
  трогает контейнер. — `done`


## Этап 298. Цена продажи товара не записывается ни одним инструментом — `done`

Вопрос Владимира 04.09.2026: реально ли вообще менять цену продажи через API.
Проверено по исходникам Ветменеджера, а не по документации.

**Реально.** `GoodSaleParamController` — пустой класс, наследующий `ApiController`
→ `ERestController`, то есть получает полный набор REST-действий, включая
`actionRestUpdate`/`doRestUpdate`. Модель `GoodSaleParam` объявляет `price`,
`min_price`, `max_price`, `coefficient` числовыми правилами без ограничения
сценарием, значит они массово присваиваются. Маршрут `/rest/api/goodSaleParam`
уже используется MCP на чтение (`get_good_sale_params`,
`get_good_sale_param_by_id`). Ограничений на запись в `ApiController` нет.

**Но «цена товара» — не одно поле, и в этом вся сложность.** По схеме
`good_sale_param` у `good_id` обычный индекс, не уникальный: у товара несколько
строк цены — на клинику (`clinic_id`) и на единицу продажи (`unit_sale_id`),
плюс `status` = `active`/`disabled`. И главное: `price_formation` —
`fixed`/`increase`. У строки с `increase` цена выводится из наценки (`markup`),
и запись `price` там либо будет проигнорирована, либо перезаписана пересчётом.

Отсюда: слепая запись «цены товара» почти наверняка попадёт не в ту строку или
не в ту схему ценообразования, а изменение цены видно клиентам клиники сразу.

**Решение владельца 05.09.2026: делаем, но только с подтверждением.** Уточнение
по ходу: инструмент должен предлагать варианты обновления с учётом клиник и
групп товаров.

- 298.1 `update_good_sale_price` без `confirm=true` не отправляет ни одного
  запроса на запись и возвращает превью: текущая и новая цена, клиника,
  единица продажи, статус, способ ценообразования и варианты `row` / `good` /
  `group` с числом затрагиваемых строк и готовым вызовом. — `done`
- 298.2 Строки с `price_formation=increase` запись цены не принимают: там цена
  выводится из наценки, и запись выглядела бы выполненной. В массовых вариантах
  такие строки не пишутся, а перечисляются отдельно. — `done`
- 298.3 Решение владельца принято и записано. — `done`
- 298.4 Варианты по клиникам и группам: `row` — одна строка, `good` — все строки
  цены товара, `group` — все товары группы; `clinic_id` сужает до одной клиники.
  Абсолютная цена для группы отклоняется: одна цена всем товарам группы почти
  наверняка не то, что имелось в виду, — групповая переоценка идёт процентом,
  и процент считается у каждой строки от её собственной цены. — `done`
- 298.5 Findings внешнего ревью, все приняты. **`min_price` и `max_price` —
  проценты, а не рубли:** `$minPrice = $price - $price * $min_price / 100`
  (`GoodController.php`, миграция 2014 года
  `m140311_081943_update_good_sets_max_min_to_percents`). Первая версия
  сравнивала с ними абсолютную цену и отклоняла запись. Проверку не чинили, а
  **убрали**: коридор считается от текущей цены и двигается вместе с ней, то
  есть это допустимая скидка и наценка при продаже, а не ограничение на саму
  цену. Вместо запрета превью показывает получившийся коридор.
  Прочее: выборка шла одной страницей по 100 и молча теряла остаток — теперь
  постраничная, а сверх 500 строк инструмент отказывается («частичная
  переоценка хуже никакой»); готовый вызов в превью не содержал самой величины
  и падал при буквальном повторе; нечисло в цене падало `InvalidOperation`
  вместо отказа. — `done`
- 298.6 Живая проверка на `devtr6`: цена изменена и возвращена обратно.
  Сделано 05.09.2026 прямым REST-вызовом с ключом стенда: `PUT` вернул 201,
  цена сменилась с 250 на 2101 и была возвращена обратно тем же прогоном
  (`ВОЗВРАТ ЧИСТЫЙ: True`). Этим подтверждён главный непроверенный факт PRD —
  апстрим действительно принимает запись цены.
  Сам инструмент сквозь MCP не прогнан: он требует `inventory.write`, а у
  bearer-токена тестового клиента этого права нет, поэтому инструмент даже не
  попадает в его `tools/list` (фильтрация этапа 271 — работает как задумано).
  Прогон через MCP требует токена с правом записи номенклатуры на стенде —
  это выдача доступа, решение владельца. Тот же класс блокировки, что 255.4.
  Токен выдан 06.09.2026, инструмент прогнан сквозь MCP на `devtr6`:
  в `tools/list` он появился (120 инструментов); превью без `confirm` не
  изменило цену; `scope=row` записал 100 → 137.50 и не тронул соседнюю строку
  того же товара в другой клинике; `scope=good` поднял на 10% **обе** строки,
  каждую от её собственной цены (137.50 → 151.25 и 100 → 110); группа с
  абсолютной ценой и обе величины сразу отклонены с внятным текстом; предел в
  50 строк остановил групповую переоценку на 112 строках. Все записи возвращены
  тем же прогоном, стенд остался в исходном виде. — `done`

- 298.7 Превью предлагает вариант, который заведомо не выполнится. Групповой
  вариант выдаётся с готовым вызовом `confirm=true`, но число **строк** у него
  не считается — в ответе стоит только число товаров. На живой группе 66 это
  57 товаров и 112 строк: предел в 50 строк отклоняет ровно тот вызов, который
  превью само и предложило. Для `row` и `good` строки считаются, для `group` —
  нет. Проверка предела должна стоять там же, где вариант предлагается, а не
  через один круг. Сделано 06.09.2026: групповой вариант считает строки двумя
  запросами с `limit=1` через оператор `IN` (апстрим отдаёт `totalCount` за один
  раз вместо 57 запросов по товару), у всех вариантов появился признак
  `exceeds_limit`, и готовый вызов не выдаётся, если вариант не пройдёт.
  Внешнее ревью дало три finding, все приняты: неизвестный `totalCount`
  превращался в единицу; подсчёт группы стоял до проверки `confirm` и вешал на
  запись одной строки два ненужных запроса; групповой вызов при вопросе
  абсолютной ценой содержал строку «укажите процент» вместо числа. — `done`

- 298.8 Описание инструмента не говорит, что он делает. В `tools/list` уезжает
  generic-строка «Update an existing good / service catalog item»: ни слова про
  цену, про подтверждение в два шага и про то, что группа переоценивается
  только процентом. Агент, читающий описание, не может отличить этот инструмент
  от правки названия товара, а весь смысл этапа 298 — в двухшаговом
  подтверждении. Сделано 06.09.2026: описание вынесено в
  `SPECIAL_TOOL_DESCRIPTIONS` и называет четыре вещи, без которых вызов будет
  неверным, — что меняется цена, что шага два, что клиенты клиники видят новую
  цену сразу и что группа переоценивается только процентом. — `done`
## Этап 237. Обрыв запроса при остановке не устранён — `done`

Источник: деплой `693f8c4` 23.08.2026 в 01:16 МСК — первая остановка под
управлением кода этапа 230. `RuntimeError: Event loop is closed` (PYTHON-1) при
ней **не воспроизвёлся**, счётчик остался на 3: закрытие пула asyncpg на живом
loop работает. Но `ASGI callable returned without completing response`
(PYTHON-6) прилетел снова — счётчик вырос с 1 до 2, событие в 22:15:53 UTC от
останавливаемого контейнера (`server_name: afd12829f978`, `release: unknown`,
то есть старый контейнер с кодом 230, но без проброса release из этапа 236).

Значит этап 230 закрыл только половину задачи: teardown пула исправлен, а
активный запрос по-прежнему обрывается на середине ответа.

Рабочая гипотеза, требует проверки: транспорт `streamable-http` держит
долгоживущее соединение сессии, и такое соединение по своей природе не может
«завершиться» за отведённые 20 секунд drain — его придётся закрывать
осмысленно, а не ждать естественного конца. Проверить, отличается ли поведение
для обычного запроса инструмента и для долго удерживаемой сессии.

- 237.1 Воспроизвести обрыв локально: остановка при удерживаемой
  streamable-http сессии и при обычном вызове инструмента, зафиксировать
  разницу. — `done`
- 237.2 Закрывать удерживаемые сессии осмысленно на входе в drain, а не
  дожидаться таймаута. — `done`
- 237.3 Подтвердить на живой выкатке, что PYTHON-6 не растёт; после этого
  закрыть пункт 230.4. — `done` (две подряд остановки по 5 удерживаемых
  сессий — ноль событий; до этапа было пять событий на пять сессий).
- 237.4 Остаточный обрыв: выкатка `86f286e` 23.08.2026 в 14:29 МСК закрыла
  `session_count=9` удерживаемых сессий (лог `streamable_http_drain_finished`),
  но PYTHON-6 вырос на **одно** событие в 11:29:41.999 UTC — за 22 мс до записи
  о завершении слива в 11:29:42.021. Найти, какой поток остаётся незакрытым.
  Наблюдение 05.09.2026 посылку пункта не подтвердило. Шесть остановок 04–05.09
  со сливом 3, 5, 3, 3, 3 и 102 сессий не дали **ни одного** нового события
  PYTHON-6: последнее в issue — 03.09 06:18. И распределение не «одно событие
  на выкатку»: 15 событий идут пачками (четыре в одну секунду 28.08, две 27.08).
  Сопоставить старые события с остановками не вышло — тома логов хватало только
  на сутки (см. этап 302), и записи за 27.08–03.09 не сохранились.
  Пункт остаётся открытым, но переформулирован: ждать следующего появления
  PYTHON-6 и сопоставить его с логом остановки, теперь когда история хранится
  положенные две недели. Гадать по трём кандидатам (standalone GET SSE,
  соединение в момент установки, гонка с listener) без единого свежего
  события — значит чинить наугад. — `stop`

  Закрытие 13.09.2026 по evidence. За десять дней после последнего события
  (03.09 06:18 UTC, release `1d63920`) Sentry не получил ни одного нового
  PYTHON-6: issue стоит на 15. За это же окно журнал runtime (теперь хранится
  две недели) содержит **41** остановку с `streamable_http_drain_finished` —
  **952** удерживаемых сессии закрыто, максимум 215 за одну остановку, — при
  50 успешных Deploy Prod с 05.09. Все 15 событий issue принадлежат релизам
  до 03.09 15:30 (`693f8c4`, `926de1d`, `e013835`, `a1b2c3d`, `1d63920`);
  единственное изменение на пути ответа в тот день — ASGI-middleware этапа
  289.4, который лишь добавляет заголовки и поток не буферизует, — причиной
  назвать нельзя. Ждать дальше бессмысленно: сторож на повтор уже есть —
  `/opt/sentry-alert.py` шлёт повтор issue в канал алертов. Появится PYTHON-6 —
  заводится новый этап со ссылкой сюда, по правилу архива.

  Ревизия 28.08.2026: повторилось. PYTHON-6 вырос до **10** событий, два
  последних — 27.08.2026 20:59:14 UTC, с разницей 8 мс, оба от
  останавливаемого контейнера (`release e013835`, `server_name 24c46987680c`) —
  это остановка при выкатке этапа 265.6. То есть после 23.08 обрыв случился ещё
  дважды, и «однократное событие» больше не описывает картину: пункт
  возвращается из наблюдения в работу. Лог слива за то окно недоступен —
  контейнер пересоздан, `json-file` уехал вместе с ним, поэтому `session_count`
  той остановки неизвестен; при следующем разборе снимать его сразу после
  выкатки. Контрольная точка того же дня: остановка 28.08.2026 в 07:19 UTC
  (выкатка `a1b2c3d`) прошла **без** PYTHON-6 — счётчик остался на 10. То есть
  рвётся не каждая остановка, и разбирать надо разницу между ними, а не сам
  факт слива.

## Этап 299. Признак `possible_pii` срабатывает на правильном поведении — `done`

Побочная находка прогона 246.7 от 04.09.2026. Из 61 отчёта 12 помечены
`possible_pii=true`, и **у всех двенадцати единственная причина —
`placeholder_seen`**: агент написал `<client>`, `<phone>` или `<address>`.

Ровно этого от него и требует описание `report_problem`:

> Use placeholders `<client>`, `<owner>`, `<phone>`, and `<address>`.

То есть флаг «возможны персональные данные» поднимается там, где агент
персональные данные **убрал** — и делает это лучше всех остальных. Смысл флага
перевёрнут: он должен показывать разбирающему, куда посмотреть глазами, а
показывает самые чистые отчёты.

Цена не гипотетическая. `possible_pii` — один из показателей на дашборде метрик,
и «3 отчёта с возможными персональными данными за месяц» читается как утечка,
а означает соблюдение контракта. Разбор при этом тратит внимание не туда.

- 299.1 `placeholder_seen` выведен из `PRIVACY_REDACTIONS`: увиденный
  плейсхолдер — свидетельство соблюдения контракта, а не риска. — `done`
- 299.2 Отдельный признак «агент пользовался плейсхолдерами» сохранён там же,
  где и был — в наборе `redactions`, — и просто перестал означать риск. Новой
  колонки не заводили: поле, которое никто не читает, дороже своей пользы, а
  сведения не потеряны. — `done`
- 299.3 Пересчитать флаг у существующих отчётов и проверить, сколько из 12
  останутся помеченными. Сделано 05.09.2026: сначала `redact --dry-run` показал
  `possible_pii=false` у всех двенадцати при неизменном тексте, затем прогон
  применён. Итог по всей таблице — **0 помеченных из 61**. Настоящих случаев за
  шумом не оказалось: флаг за всю историю ни разу не указал на утечку. — `done`
- 299.4 Показатель на дашборде метрик перечитан: было «3 из 25», стало 0, и
  рядом сказано, почему это исправление, а не улучшение. — `done`


## Этап 300. Требование цели в PRD относится к новым документам — `done`

Гейт `review_workflow_check.sh` требовал раздел `## Цель` у каждого PRD и выдавал
32 находки подряд. Все 32 — этапы 292 и ниже: они написаны по прежней
договорённости, где разбор начинался с «Обращения» или «Что происходит на самом
деле». PRD этапов 293 и 295 раздел уже имеют.

Решение владельца 04.09.2026: старые тексты пометить написанными по устаревшим
правилам и не переписывать, цель требовать в новых документах. Переписать
тридцать два исторических документа ради зелёной проверки значило бы подделать
их: PRD фиксирует, как задача понималась тогда.

- 300.1 Порог `PRD_GOAL_REQUIRED_FROM=293` в гейте, выбранный по факту — по
  границе между документами старой и новой договорённости, а не на глаз.
  Дробные номера (`этап-172.3-…`) сравниваются по целой части. — `done`
- 300.2 Правило записано в `CLAUDE.md` рядом с требованием PRD, вместе с
  причиной, по которой старые документы не переписываются. — `done`
- 300.3 Проверено, что порог ловит новое, а не молчит на всём: временный PRD
  этапа 999 без раздела `## Цель` находкой отмечен, PRD этапа 292 — нет. — `done`


## Этап 301. `get_combo_manual_items` не работал ни разу — `done`

Найдено 04.09.2026 при подключении allowlist к семи сущностям (этап 235.7):
новый список полей отверг фильтр, который строит сам инструмент.

Инструмент фильтровал по `combo_manual_name_id`. Поля с таким именем нет:
в таблице `combo_manual_items` колонка называется `combo_manual_id`, и связь
`comboManualName` в модели ExtJS идёт через неё же. Проверено живым вызовом на
стенде — Ветменеджер отвечает

> HTTP 406 — Invalid filter item name: <combo_manual_name_id>

то есть инструмент не мог вернуть ничего вообще, с самого начала.

**Прибивал это зелёный тест** — `test_get_combo_manual_items_uses_name_id_filter_not_legacy_query_param`,
проверявший, что фильтр уходит именно с несуществующим именем. Четвёртый случай
за два дня, когда зелёный тест защищает дефект: три в этапе 293 и два в 296.

Имя параметра инструмента оставлено прежним: для вызывающего это действительно
идентификатор родительского справочника, менять его — ломать вызовы ради
внутренней аккуратности.

- 301.1 Фильтр строится по `combo_manual_id`; прибивавший тест переписан и
  дополнен проверкой, что фантомное имя не вернётся. — `done`


## Этап 302. Срок хранения логов измерялся числом файлов и был вдесятеро меньше обещанного — `done`

Найдено 05.09.2026 при попытке закрыть пункт 237.4: понадобились логи за
27.08–03.09, а их не было. Политика этапа 234 обещала две недели.

`_prune` держал два ограничения рядом: удалять файлы старше 13 дней и оставлять
не больше 14 файлов всего. Второе читалось как «14 файлов = 14 дней» — верно,
пока файл один в день. Но файл режется по 10 МиБ, и число файлов за сутки ничем
не ограничено: 04.09.2026 на бою их вышло **пятнадцать**, и плоский лимит стёр
всё старше одного дня.

Обещание стало неправдой молча. Никакой ошибки, никакого алерта — просто в
нужный момент истории не оказалось.

- 302.1 Срок хранения измеряется днями (`PERSISTENT_LOG_RETENTION_DAYS`), а
  объём ограничен отдельным явным бюджетом (`PERSISTENT_LOG_MAX_TOTAL_BYTES`,
  2 ГиБ) — он защищает диск, а не сокращает срок втихую. Плоский лимит по числу
  файлов снят. — `done`
- 302.2 Тест держит главный случай: пятнадцать файлов за сутки не стирают
  предыдущие дни. Отдельно проверено, что бюджета хватает на самый нагруженный
  наблюдавшийся день, иначе обещание снова стало бы ложным, просто по другой
  причине. — `done`
- 302.3 Прежний тест `test_persistent_log_handler_rotates_and_bounds_files`
  прибивал лимит по числу файлов — переписан на бюджет объёма. — `done`
- 302.4 README приведён к тому, что делает код, вместе с причиной: срок
  хранения и бюджет объёма — разные ограничения. — `done`


## Этап 303. Первопричина обрыва отчёта на 1000 строках — у Ветменеджера — `stop`

Разобрано 04.09.2026 по исходникам: `AiReportRenderer::VIEW_ROW_LIMIT = 1000`
режет SQL отчёта и возвращает `total` от уже обрезанного набора, а `JobService`
считает `limited = (total > 10000)`. Флаг полноты у данных ИИ-отчёта поэтому
структурно всегда `false`.

**Решение владельца 05.09.2026: пока оставляем.** У нас работает обход этапа 296
— рантайм сам называет обрезку на 1000 строках и отправляет за полными данными
в экспорт, — и этого достаточно, чтобы агент не выдавал неполный отчёт за
полный. Задача команде Ветменеджера не заводится.

Запись оставлена, чтобы разбор не пришлось делать заново: возвращаться сюда —
когда обход перестанет хватать или когда появится повод говорить с командой
апстрима.


## Этап 304. Тест приватности меряет время и падает от загрузки машины — `done`

Найдено 06.09.2026 при прогоне набора под этап 298.7.
`test_a_full_size_report_is_still_cleaned_in_well_under_a_second`
(`tests/test_stage277_given_name_pairs.py`) отмерял 4.28 с при пороге 3 с и
уронил набор. На той же машине сразу после, в одиночку, тот же тест проходит за
~1 с — три прогона подряд. Разница не в коде: во время набора машина
одновременно тянула контейнеры и внешнее ревью.

Тест сторожит настоящее свойство — очистка отчёта на 10 000 строк не должна
уходить в минуты, — но меряет его величиной, которая зависит от соседей по
машине. На загруженном раннере CI он даст красный там, где ничего не сломано, а
на быстрой машине пропустит десятикратное замедление, оставшись в пороге.

- 304.1 Свойство «очистка не деградировала» проверять величиной, не зависящей
  от загрузки: число проходов по строке, количество вызовов регулярных
  выражений или время относительно замера на том же прогоне. Порог по
  секундам оставить только как грубый предохранитель с запасом, чтобы он не
  срабатывал раньше настоящей поломки. Сделано 06.09.2026: сравниваются два
  замера в одном прогоне (1000 и 10 000 строк) — загрузка действует на оба
  одинаково и из отношения уходит. Порог 30 не выведен из головы, а замерен:
  честная квадратичная работа даёт отношение 129, нынешняя очистка — 10.5.
  Грубый предохранитель остался отдельным тестом с запасом в 60 секунд: он
  ловит остановку, а не замедление. Устойчивость проверена под нагрузкой из
  четырёх параллельных прогонов — там, где прежний порог и падал. — `done`

## Этап 305. Правила инжекции написаны не на те инструменты — `done`

Прямое продолжение 283.3 и решения по 283.4: «чинить надо правила, а не
охват». Ревизия 05.09.2026 прогнала 11 правил против 13 текстов настоящих
падений из Sentry за 90 дней (**6022 события**) — совпадений ноль. Причина не в
формулировках, а в адресах: правила названы на `create_admission`,
`create_hospitalization`, `get_breeds`, `get_message_reports`, `get_timesheets`,
`get_vaccinations`, `tool_search`, `create_report_ai_job`/`get_report_ai_job`,
`get_report_ai_job_data`. На бою падают `get_invoice_by_id` (5838 событий),
`get_invoices`, `create_medical_card`, `get_cassa_closes`, `get_users`,
`get_medical_cards`, `get_report_export_download`, `start_report_export`,
`save_report_ai_job_as_report`. Пересечение множеств пустое.

Правила писались из отчётов — из того, на что жаловались, — а падает другое.

Снимок правил с прода 06.09.2026 добавляет три факта. Правил 11, у всех есть
playbook. Семь из них живут в репозитории (`SEED_ISSUES` в
`scripts/seed_known_issues.py`), четыре заведены вручную через
`promote --match-rules-json` и в репозитории не существуют. Одно из этих
четырёх — проблема #34 в статусе `wontfix`, а `wontfix` не входит в
`AUTO_EVENT_STATUSES`: правило не мертво по тексту, оно мертво по статусу и не
сработает никогда. Живых правил, таким образом, десять, а не одиннадцать.

Отдельная дыра: правила существующей проблемы **нечем изменить**.
`promote --match-rules-json` задаёт их только при создании, `set-playbook`
правит playbook. Это ровно та дыра, которую этап 294.4 закрыл для playbook,
и она осталась открытой для правил.

- 305.1 Корпус настоящих падений становится фикстурой в репозитории, а не
  разовым скриптом в скрэтчпаде. Тексты берутся из Sentry с указанием числа
  событий за каждым и с пометкой, доходит ли класс исключения до
  `augment_tool_error`; инцидент собирается так же, как в рантайме
  (`error_code="ToolError"`, `http_status=None`, `params_shape=None`), каждый
  текст проверяется в двух формах — как его видит наш код и как он выглядит в
  Sentry с обёрткой FastMCP. Сторож принимается красным: сегодня на этом
  корпусе ноль совпадений. — `done`
- 305.2 Правила под настоящие падения — четыре класса, 41 событие за 90 дней:
  контракт фильтра и сортировки (~26, теперь с опорой на `http_status = 406`),
  клиника не выбрана (5), переход статуса Report AI (4), экспорт отчёта (6).
  Предохранитель и таймаут (5 993) в этот этап не входят — правило на них
  включило бы две строки в журнал на каждый отказ. Каждое с playbook, потому что без валидного playbook инжекция
  кандидата пропускает, и с явным `priority`, потому что выбирается первый
  подходящий кандидат. Перед заведением сверяются с одиннадцатью правилами на
  проде: seed ищет свою строку по маркеру и заведённую вручную проблему не
  увидит — создаст вторую на тот же класс. — `done`
- 305.3 Правила существующей проблемы становятся правимыми:
  `triage_agent_feedback.py set-match-rules` по образцу `set-playbook`. Заодно
  закрывается дефект валидации: `{"version": 1, "all": []}` сегодня валиден и
  совпадает с любым инцидентом (проверено в контейнере 06.09.2026), а у
  проблемы с `related_tool=None` такая запись затеняет все остальные. Команда
  правки без этого запрета делает дефект достижимее. — `done`
- 305.4 Правило, мёртвое по статусу, видно разбору. **Посылка не
  подтвердилась.** Проверено на проде 07.09.2026: `unreachable-issues` отбирает
  строки по `KB_AGENT_STATUSES`, и проблема #34 в `wontfix` в отчёт не попадает
  вовсе — колонка `injection` не может показать у неё `yes`. Утверждение
  «сейчас показывает `injection=yes`» я записал в PRD не проверив, и ревью его
  не поймало. Правка была написана и откачена: она была бы мёртвым кодом.
  Сам факт остаётся верным — правило в `wontfix` не сработает никогда, — но
  вводит в заблуждение он только в снимке БД, а не в разборе. — `stop`
- 305.5 Выкат на прод и живая проверка: первое совпадение правила с настоящим
  отказом. **Сделано 07.09.2026.** Seed применён на прод (`created=3
  unchanged=7`), живой вызов `get_cassa_closes` с несуществующим полем
  сортировки вернул агенту playbook проблемы #46
  (`[seed:upstream-rejects-field-name]`). В `known_issue_match_events` впервые
  за всю историю продукта появилась строка с источником `injection` — до этого
  там были только `report`, поставленные вручную. — `done`
- 305.6 Стоимость совпадения измерена на живых цифрах 07.09.2026: одно
  совпадение = **две строки** в `known_issue_match_events` (`injection` и
  `auto`, одна секунда, id 4 и 5). Отсюда цена правила на предохранитель:
  5 993 отказа за 90 дней дали бы около 12 000 строк, а 4 сентября — 9 400 за
  сутки. Правило на предохранитель (5 993 события, 99.4% всех отказов) в
  этот этап **не входит**: запись событий не защищена ни дедуп-окном, ни
  потолком — ни для `injection`, ни для `auto`, — и на каждое совпадение
  приходится две строки. Контракт намеренный (этап 151, закреплён тестом), на
  нём стоит метрика 191, и менять его вслепую ради риска, который в этом
  скоупе не наступает, нельзя. Замер сделан — вход в отдельный этап про
  предохранитель открыт. — `done`

## Этап 306. Механизм известных проблем не видит 99.8% отказов — `done`

Найдено 06.09.2026 при разборе скоупа этапа 305, вторым прогоном ревью PRD.
Посылка этапа 283 («правила написаны не на те инструменты») верна, но
вторична: правилам почти не на чем срабатывать.

Замерено по всем 43 issue Sentry за 90 дней, 6 096 событий. Признак доставки
взят не из рассуждения, а из самого события: `augment_tool_error` дописывает в
текст подпись `call report_problem`, и дописывает её только он.
**До механизма дошло 11 событий из 6 096 — 0.2%.**

Причина видна в цепочках исключений:

| Событий | Что бросил инструмент | Что увидел Sentry | Инжекция |
|---|---|---|---|
| 5 336 | `VetmanagerUpstreamUnavailable` | `ToolError` | не дошло |
| 657 | `VetmanagerTimeoutError` | `ToolError` | не дошло |
| 20 | `VetmanagerError` | `ToolError` | не дошло |
| 6 | `FilterPropertyValidationError` | своим типом | не дошло |
| 11 | `ToolError` | `ToolError` | дошло |

Обёртка в `tools/__init__.py` ловит только `ToolError`. Инструменты в массе
бросают `VetmanagerError` и его наследников — обёртка их пропускает, а в
`ToolError` их превращает FastMCP уровнем выше, уже после неё
(`fastmcp/server/server.py call_tool`). В Sentry виден именно этот верхний тип,
поэтому подсчёт «6 028 ToolError» вводил в заблуждение и этап 283, и первую
редакцию PRD этапа 305.

- 306.1 Обёртка ловит отказы апстрима, а не только `ToolError`.
  `VetmanagerError` и наследники (`VetmanagerUpstreamUnavailable`,
  `VetmanagerTimeoutError`, `VetmanagerTlsError`, `HostResolutionError`)
  проходят через `augment_tool_error`. Три класса исключены поимённо, все не
  дефекты: `RateLimitError` — наш собственный ограничитель частоты, а не отказ
  апстрима (бросают только `auth/rate_limit.py` и `web_security.py`);
  `AuthError` — отказ доступа; `NotFoundError` — 404
  от десятков `get_*_by_id`, то есть обычный устаревший идентификатор
  (найдено ревью PRD; `crud_get_by_id` ходит в клиента напрямую, а тот на 404
  всегда бросает `NotFoundError`). — `done`
- 306.2 Локальные отказы контракта фильтра и сортировки
  (`FilterPropertyValidationError`, `SortPropertyValidationError`) тоже
  проходят через механизм. Ловятся точечно по своим классам, а не через
  `ValueError`: перехват всего `ValueError` затянул бы в путь обратной связи
  случайные ошибки кода. — `done`
- 306.3 Побочные следствия расширения проверяются, а не предполагаются: текст
  ошибки у клиента меняется (пропадает префикс `Error calling tool 'X':`,
  появляется подпись про `report_problem`), а редактирование приватности
  (`redact_tool_error`) начинает применяться к текстам апстрима, которые
  сегодня уходят мимо него. — `done`
- 306.4 Стоимость на потоке отказов: `augment_tool_error` добавляет два
  SELECT на каждый отказ. Потолок задержки — **0.7 с**, а не 0.2: первый поиск
  под `KNOWN_ISSUE_LOOKUP_TIMEOUT_SECONDS = 0.2`, второй живёт внутри
  `write_auto_feedback_event` и ограничен `AUTO_EVENT_WRITE_TIMEOUT_SECONDS =
  0.5`. Для предохранителя это существенно: он затем и нужен, чтобы отказать
  быстро. Записи в `known_issue_match_events` не прибавится, пока нет правил
  под эти классы — событие, авто-отчёт и инкремент `report_count` начинаются
  только после найденной проблемы. Проверить тестом, а не рассуждением. — `done`
- 306.5 Выкат и живой замер: `vetmanager_known_issue_lookups_total` впервые
  считает настоящий поток отказов, а не 0.2% от него. Этот знаменатель — вход
  в 305 и в 283.5. Проверено на бою 07.09.2026 сразу после выката: отказ по
  контракту сортировки в `get_admissions` и `get_cassa_closes` вернулся с
  подписью `call report_problem` и **без** префикса `Error calling tool` —
  то есть ошибку сформировали мы, а не FastMCP поверх нас. Счётчик на проде:
  `get_cassa_closes|no_match` 4, `get_admissions|no_match` 1. Класс отказов
  апстрима (`VetmanagerError`) намеренно вызвать не удалось — свой allowlist
  полей (этап 235.7) отвечает раньше апстрима; он подтвердится на живом потоке
  предохранителя, где 5 336 событий за 90 дней. — `done`

## Этап 307. Ошибка вызывающего остаётся без ответа, хотя ответ есть — `done`

Найдено 07.09.2026 ревью дифа этапа 305. `should_skip_report_hint` выключает
для `ToolInputError` **обе** вещи сразу: приглашение сообщить о проблеме и
доставку playbook. Первое верно — этап 265.5 затем и делался, чтобы не
обвинять продукт в чужой опечатке. Второе — побочный эффект: именно ошибке
вызывающего playbook полезнее всего, ведь он говорит, что сделать вместо.

Цена видна на живых классах. `INVALID_TRANSITION` при сохранении отчёта Report
AI (этап 280, 04.09.2026) и `not accessible for rest` при заданном вызывающим
`report_id` (этап 265.6, 27.08.2026) стали `ToolInputError` — и правило под них
в этапе 305 писать было нельзя: оно выглядело бы рабочим и молчало на бою.
Агент, попросивший сохранение до подтверждения кандидата, получает текст отказа
и ничего больше, хотя разобранный playbook «сначала подтверди кандидата» лежит
рядом.

- 307.1 Разделить два эффекта: `ToolInputError` не получает приглашения
  сообщить о проблеме (как сейчас), но известную проблему для него ищем и
  playbook подклеиваем. Цена — два SELECT на каждую ошибку аргументов, а их
  поток отдельный от потока отказов; замерить до правки. — `done`
  Замер 07.09.2026: поток ошибок аргументов — единицы в неделю (8 событий за
  90 дней в Sentry до того, как этап 265.6 убрал их оттуда; одна строка
  `Error calling tool` в логах прода за 168 ч). SELECT оказался один, а не
  два: второй заход делает авто-отчёт, а он для ошибки вызывающего не
  вызывается вовсе.
- 307.2 Правила под классы, которые от этого станут достижимы: сохранение
  отчёта Report AI из `needs_confirmation` (4 события за 90 дней), экспорт
  отчёта, не поддерживающего REST (2). Корпус этапа 305 их уже содержит —
  в разделе «недостижимо по замыслу». — `done`
  Раздел опустел. Правило под сохранение требует двух условий: инструмента и
  статуса — `INVALID_TRANSITION` покрывает четыре ситуации с разными
  действиями (найдено двумя прогонами ревью дифа).

## Этап 308. Маска скрывает не только данные, но и то, о ком речь — `done`

Идея Владимира от 06.09.2026, полностью описана в private-agent-workspace
`ideas/mcp/addressable-depersonalization-resolve.md`. Деперсонализация
отдаёт `[redacted-name]` — одинаковую строку для всех. Список из десяти
должников превращается в десять неразличимых строк: агент не может ни
отсортировать по человеку, ни сказать, кого он имеет в виду, ни дать
пользователю открыть карточку.

При этом рядом почти всегда лежит `id` записи, а идентификатор записи —
не персональные данные (граница приватности от 21.08.2026). Значит
`[client:123:name]` отдаёт модели ровно столько же, сколько
`[redacted-name]`, и обещание клинике «без персональных данных» остаётся
верным дословно. Разница в том, что маска становится адресной: приложение
на своей стороне, где данные и так есть, подставляет настоящее значение.

- 308.0 Разобраться, какой `name` означает человека. Найдено при разборе
  07.09.2026 и проверено запуском санитайзера: ФИО врача (`doctor_name`)
  не маскируется вовсе, хотя те же имена из `get_users` маскируются;
  название вакцины и название роли, наоборот, маскируются как имя человека.
  Оба дефекта действуют на проде и являются предварительными для адресации:
  маска обязана знать, какой `name` означает человека и какого. Сущность
  для персонала — `user`: отдельной таблицы докторов в Ветменеджере нет
  (решение Владимира, 07.09.2026). Разбор идёт по всем видам персональных
  полей: контактное лицо и почта поставщика сегодня утекают так же, как ФИО
  врача, а контакты филиала клиники, наоборот, прячутся зря. — `done`
  Попутно закрыт ещё один дефект, старше этапа: защита отчёта зависела от
  того, как клиника назвала колонку — `c1` чистилась строже, чем
  `description`, потому что знакомое имя уводило значение мимо второго слоя.
- 308.1 Адресная маска в санитайзере: таблица «ключ ответа → сущность и
  источник идентификатора», спуск с контекстом ближайшей записи. Где
  идентификатора рядом нет — остаётся необратимая маска. — `done`
  Плоская смешанная строка оказалась обычным случаем, а не исключением:
  `inactive_pets[]` несёт питомца, клиента и сотрудника разом.
- 308.2 Плейсхолдер — финальное значение, а не ссылка. Сегодня эту
  семантику несёт само слово `redacted`; адресная маска выглядит как
  указание «сходи и достань», и модель может зациклиться на
  `get_client_by_id`. Перенести смысл в описания инструментов и
  инструкции сервера. — `done`
- 308.3 Согласовать обещание в интерфейсе: `REPORT_PRIVACY_NOTE` и экран
  выдачи прав описывают маску как «скрыто», а она становится «скрыто от
  модели, но возвращается человеку». — `done`
## Этап 309. Плейсхолдер уезжает в базу клиники как значение — `done`

Дефект внесён этапом 308 и действует на проде. Адресная маска сделала
плейсхолдер похожим на значение — и он им работает, пока его никто не
разыменует. Инструкции сервера прямо велят модели переносить плейсхолдер
дословно «в ответ и в аргументы инструментов»; аргументы при этом не
резолвятся никем.

Обёртка `_wrap_tool_with_depersonalization` (`tools/__init__.py:82`) чистит
**результат** и не трогает `args`/`kwargs`. Инструменты записи
деперсонализованному токену доступны: `create_client`, `update_client`,
`create_pet`, `update_pet`, `send_message_to_users`, `send_message_to_all`,
`send_message_to_roles`.

Отсюда два разных по тяжести последствия:

- `update_client(client_id=123, last_name="[client:123:last_name]")`
  **записывает плейсхолдер в базу клиники** вместо фамилии. Порча настоящих
  данных, а не косметика.
- `send_message_to_users(text="Уважаемая [client:123:last_name]…")`
  отправляет сотруднику техмусор.

До этапа 308 этого не было: `[redacted-name]` читалась как «здесь ничего
нет» и в аргумент не переносилась. Половина работы была вынесена за рамки 308
как оптимизация — оценка неверная, это открытый путь к порче клиентских
данных.

- 309.1 Плейсхолдер в аргументе перестаёт уезжать молча: проверка внутри
  существующего `try`, после списания скоупов, прямо перед вызовом
  инструмента. Место вставки — часть требования: снаружи ошибка была бы того
  же типа, но мимо обработки этапа 307. — `done`
- 309.2 Граница проведена по каналу утечки: **подстановки на стороне MCP не
  будет**. Контур записи и контур чтения моделью не разделены — записанное в
  свободное поле читается обратно той же моделью, и это прямая
  деанонимизация. Подстановку делает клиент у себя, где персональные данные и
  так есть. — `done`
- 309.3 Проверка одинакова для любого токена: плейсхолдер живёт в истории
  диалога, и один и тот же артефакт протокола не может то отклоняться, то
  портить данные. — `done`
- 309.4 `BASELINE_ALLOWED_TOOLS` выведены из-под проверки. Найдено ревью
  дифа: общий запрет закрывал `report_problem` — канал, по которому модель
  сообщила бы об этом самом дефекте. — `done`
## Этап 310. График работы врачей: своё право и полный набор операций — `done`

Источник: запрос клиники через Владимира 09.09.2026 — «хочу залить планинг из
Excel, нужны права на запись и удаление всего, что касается планинга». Разбор
показал, что дело не в правах: раздел не обслуживается ни одним рабочим
инструментом.

Три независимых дефекта, каждый в одиночку ломает сценарий:

- **Создание смены не работает.** `TimesheetController::doRestCreate` требует
  пять полей — `doctor_id`, `begin_datetime`, `end_datetime`, `clinic_id`,
  `type`, — а `create_timesheet` объявляет `type` необязательным и по умолчанию
  его не шлёт. Обычный вызов возвращает 400 `type is not set`. Вдобавок `type`
  у нас объявлен строкой, а в базе это целое: FK на `timesheet_types`.
- **Правки и удаления смены нет вообще.** Загрузка расписания пачкой без отката
  — дорога в один конец: ошибка в разметке колонок чистится руками в интерфейсе.
- **Право названо не тем, что делает.** Запись графика висит на
  `analytics.write`, под которым нет ни одного другого инструмента, и это право
  не входит ни в одну группу, кроме «Полного доступа». Чтобы завести смену,
  клинике пришлось бы взять ключ, умеющий удалять клиентов и питомцев.

- 310.1 Заведено право `schedule.write`; запись в `timesheet` перевешена на
  него в обоих слоях — реестре инструментов и `required_scope_for_request`.
  `analytics.write` остаётся в поддерживаемых пустым: удалить его нельзя,
  снимок прав старого ключа перестал бы читаться. — `done`
- 310.2 `create_timesheet` перестаёт отклоняться апстримом: `type` обязателен и
  целый, `shedule_id` уходит явно. — `done`
- 310.3 Появляются `update_timesheet` и `delete_timesheet`. — `done`
- 310.4 Второй слой перестаёт требовать `records.delete` на удаление смены:
  явная ветка для графика, прежнее умолчание для всех остальных путей.
  Ослабление точечное, сторож этапа 270 остаётся красным для них. — `done`
- 310.9 Ревью дифа: удешевив право на одну сущность, этап вооружил чужое
  расхождение — проверка читает путь как написан, клиент схлопывает `..`
  после неё. Путь с точечными сегментами, в том числе закодированными
  (`%2e%2e`), отклоняется до разбора сущности. — `done`
- 310.5 `schedule.write` входит в «Регистратуру» и «Полный доступ»; ключи
  «Регистратуры», выпущенные раньше, распознаются legacy-снимком и
  дополняются. — `done`
- 310.6 Снимок набора прав и экран выдачи называют новое право своим именем —
  график работы сотрудников, а не аналитика. — `done`
- 310.7 Появляется `get_timesheet_types`: обязательный `type` — идентификатор
  из справочника, а не свободное значение, и взять его сегодня неоткуда. — `done`
- 310.8 Строка «Удаление» в снимке прав называет и смены. Сегодня она зависит
  только от `records.delete`, и с правом на график обещание «Удаление: нет»
  стало бы ложью для «Регистратуры». — `done`

## Этап 311. Смена «весь день» и ночная смена — `done`

Источник: продолжение обращения клиники от 09.09.2026. Этап 310 научил
ассистент заводить, править и удалять смены, но в интерфейсе у смены есть ещё
два переключателя, которых у нас нет: «весь день» и «ночной». Клиника, которая
льёт планинг из таблицы, обе разновидности смен завести не может.

Поля в Ветменеджере есть с самого начала — `timesheet.all_day` и
`timesheet.night`, оба целые, оба доступны на запись через REST. Работа не в
них, а в том, что апстрим не проверяет **ничего**: живая проба на стенде
09.09.2026 приняла и строку с обоими флагами разом, и ночную смену, которая не
пересекает полночь. Смысл флагов держим мы или не держит никто.

- 311.1 `create_timesheet` принимает `all_day` и `night`; на провод уходит
  целое, флаг без значения не отправляется вовсе. — `done`
- 311.2 Одновременное включение обоих флагов отвергается своей ошибкой до
  отправки: в интерфейсе они взаимоисключающие. — `done`
- 311.3 «Весь день» задаёт время: начало `00:00:00`, конец `23:59:59`, даты
  как переданы. Иначе пометка и часы строки говорили бы разное. — `done`
- 311.4 Ночная смена проверяется на геометрию: дата конца обязана быть позже
  даты начала — смена внутри одних суток ночной не бывает. — `done`
- 311.5 Конец позже начала требуется для любой смены, а не только ночной:
  интерфейс это не даёт сохранить, а инструменты давали. В правке обе границы
  времени идут вместе — иначе проверку обходит правка одного конца. — `done`
- 311.6 `update_timesheet` принимает флаги трёхзначно: `None` — не трогать,
  `False` — отправить ноль. Включение одного гасит второй тем же запросом, как
  делает интерфейс, и требует обе даты — оба флага переопределяют время. — `done`
- 311.7 Живая проба на стенде подтверждает, что флаги и время доезжают,
  читаются обратно и что правка гасит противоположный флаг. — `done`

## Этап 312. Запись о проблеме перестаёт врать — `done`

Источник: разбор обратной связи 11.09.2026 (`private-agent-workspace/workspace/2026-09-11/
mcp-feedback-analysis.md`). Механизм известных проблем построен и работает, но
за неделю поиск по отказу инструмента отработал 8 раз и не нашёл ничего — при
том, что запись ровно про эти отказы в базе лежит.

Разбор нашёл две причины, обе про честность записей, а не про механизм.

Первая: у известной проблемы #29 «экспорт крупного отчёта часами не переходит в
готовность» поле `related_tool` — `get_report_export_file`, **инструмента с таким
именем не существует**. Отбор кандидатов идёт по имени инструмента
(`_ordered_known_issue_candidates`), и запись выпадает из выборки ещё до
проверки правил. Опечатка молча выключила самую нужную запись базы, и ничто
этого не заметило.

Вторая: авто-репорт, который механизм заводит уже с найденной известной
проблемой, получает статус `new` — тот самый, которым помечают «человек ещё не
разбирал». Из четырёх неразобранных репортов два такие. Очередь ручного разбора
наполовину состоит из записей, которые механизм разобрал сам.

- 312.1 Авто-репорт, заведённый с привязкой к известной проблеме, получает
  статус `linked`: разбор уже случился, человеку там делать нечего. — `done`
- 312.2 `related_tool` известной проблемы обязан быть зарегистрированным
  инструментом. `promote` отвергает несуществующее имя, и появляется команда
  правки поля — чинить такие записи руками в SQL нельзя. — `done`
- 312.3 Гейт репозитория проверяет то же самое для seed-записей: имя
  инструмента в `seed_known_issues.py` обязано быть в реестре. — `done`
- 312.4 Три активные боевые записи с именем вне реестра (#10, #19, #29)
  переведены на реальные имена; отказ экспорта на стенде отдаёт плейбук. — `done`
- 312.5 `unreachable-issues` показывает записи с `related_tool` вне реестра:
  переименование инструмента ломает живую базу, и заметить это сегодня
  нечем. — `done`

## Этап 313. Расписание не заставляет искать имя врача повторно — `done`

- 313.1 Описание user-инструментов честно определяет адресный плейсхолдер как
  конечное значение. — `done`
- 313.2 `get_daily_schedule` возвращает отдельное адресное поле врача без
  обращения к `get_user_by_id`. — `done`
- 313.3 Стендовый вызов подтверждает поле врача в одной строке расписания. — `done`

## Этап 314. Report AI разобран как единый фронт — `done`

- 314.1 Сверить live-кластер #11, #19, #20, #28, #29, #35, #42 и выдать
  каждому активному инциденту валидный playbook. — `done`
- 314.2 Принять одно решение по зависанию, обрезке и идентификатору вместо ФИО;
  метрики Report AI проверить на фактической tool boundary. — `done`
- 314.3 Записать решения в AssumptionLog, пройти reviews и выкатить. — `done`

## Этап 315. Человек жалуется через агента — `done`

- 315.1 Источник `human`, сохранение и triage без потери очереди. — `done`
- 315.2 Инструкции клиента и безопасный живой вызов. — `done`
- 315.3 Reviews, выкат и production triage. — `done`

## Этап 316. Жалоба из кабинета — `done`

- 316.1 CSRF-защищённая форма и ограничение частоты. — `done`
- 316.2 Privacy-safe triage, стенд, reviews и выкат. — `done`

## Этап 317. Экспорт не повторяет отказ и оставляет след — `done`

- 317.1 Ошибки StartReport и ожидание export-download дают агенту явный срок
  повтора через существующий known-issue playbook. — `done`
- 317.2 Несопоставленный failure сохраняет ограниченный privacy-safe след и
  triage показывает агрегаты для написания match rules. — `done`
- 317.3 Миграция, сторожа, стенд, reviews, deploy и production verification. — `done`

## Этап 318. Позиции счетов за период без N+1 — `done`

- 318.1 Разведать фактический предел `document_id IN (...)` в исходниках и на
  тестовом стенде; зафиксировать результат в PRD/AssumptionLog. — `done`
- 318.2 Реализовать ограниченный пакетный инструмент и красный сторож пачки. — `done`
- 318.3 Обновить KI-51 штатным triage, пройти проверки/reviews/deploy и
  проверить видимость инструмента на production. — `done`

Результат разведки 318.1 (12.09.2026, TEST_DOMAIN, 669 синтетических счетов):
числового предела у `document_id IN (...)` нет — `ERestHelperScopes.php`
разворачивает список в SQL `IN` как есть. Реальный потолок — длина запроса:
GET с 669 десятизначными ID (URL 8 203 байта) → HTTP 200 и честный
`totalCount`, с 670 (8 215 байт) → HTTP 414 от прокси до приложения, без тела
и кода ошибки. «100» — размер страницы, а не предел `IN`; `max_input_vars` не
участвует. Безопасный пакет — 500 ID (запас ~2 KiB). Ограничение передано
Vetmedical 12.09.2026 (просьба принимать фильтр в POST или дать документированный
предел с HTTP 400). Инструмент `get_invoice_documents_by_period` выкачен на
production (`457a22d`, `77e6422`, Deploy `34686882015`), плейбук KI-51
переведён на него.

## Этап 319. Roadmap читается целиком, а нужна только очередь — `done`

Источник: ревизия 12.09.2026. `Roadmap.md` — 7 100+ строк и 700 КБ, 306 из
316 этапов закрыты: 97 % файла — история, которой в очереди нет. Агент читает
его на каждый этап, и запись этапа выпадает из внимания: 318 остался
`in_progress` после выкатки на production, 149 пять месяцев стоял `stop` при
работающем коде. Гейт структуры ловит форму, но не размер.

Решение: очередь и история — два файла одного формата. `Roadmap.md` держит
открытые этапы и закрытые из последних **20 номеров**; всё закрытое старше
окна живёт в `Roadmap-archive.md` дословно и не правится. Перенос делает
скрипт, а не рука; гейт роняет CI, если перенос забыт.

- 319.1 `scripts/archive_roadmap.py`: идемпотентно переносит закрытые
  (`done`/`stop`) этапы с номером не больше `max − 20` из `Roadmap.md` в конец
  `Roadmap-archive.md` в порядке закрытия, текст дословно; шапка архива
  объясняет назначение, неизменяемость и поиск по номеру. — `done`
- 319.2 `check_roadmap_structure.py` проверяет оба файла: закрытых за окном
  в `Roadmap.md` нет, открытых в архиве нет, каждый номер ровно в одном файле,
  закрытых этапов текущего окна в архиве нет; максимум считается по обоим
  файлам, красные сторожа фиксируют обе точные границы окна. — `done`
- 319.3 Потребители читают оба файла: `tests/test_stage292_custom_clinic_host.py`
  и `scripts/review_workflow_check.sh` (сверка `done`-этапов с AssumptionLog,
  выбор активного этапа только из очереди); поиск конкретного этапа для
  workflow/completion требует ровно один заголовок в двух файлах. — `done`
- 319.4 Первый перенос: закрытые этапы за окном уходят в архив; 7 заголовков
  с суффиксом после статуса («via зонтик 103a», «(focused subset)» и т. п.)
  получают чистый статус, суффикс —
  первой строкой тела; порядок исторических номеров (7/8, 2.5/2.6) и
  пропуски 187–188 не трогаются, пропуски упомянуты в шапке архива. — `done`
- 319.5 Правила в `AGENTS.md` (строка `Roadmap.md` и новая строка архива),
  `CLAUDE.md` и Cursor Core Loop (архиватор перед structural gate и commit),
  docstring гейта, `docs/stage-workflow-template.md` шаг 13;
  reviews, CI, self-attestation, AssumptionLog. — `done`

## Этап 320. Выгрузка Report AI идёт по адресу, который прислал чужой сервер — `done`

Источник: полное супер-ревью 16.09.2026
(`artifacts/review/2026-09-16-full-stage-319.md`, F1, F22, F24). Locator
CSV-выгрузки из ответа Ветменеджера передаётся в `httpx.AsyncClient.stream`
без проверки схемы, хоста, порта и адреса назначения: скомпрометированный или
подменённый upstream заставит сервис сходить на localhost, link-local metadata
или во внутреннюю сеть, а тело ответа уедет через публичный маршрут экспорта.
Рядом — выгрузка целиком материализуется в памяти четыре раза подряд, а
кэш таймзон клиник живёт без TTL и не чистится штатной уборкой.

- 320.1 Locator принимается только по HTTPS/443 без userinfo; все A/AAAA
  обязаны быть публичными, соединение закреплено за проверенным IP, DNS
  rebinding закрыт, редиректы не следуются. Exact-origin allowlist включается
  только непустым `REPORT_EXPORT_ALLOWED_ORIGINS`; без env ничего сверх
  обязательного минимума не блокируется. Красные сторожа на каждое правило. — `done`
- 320.2 Скачивание, разбор, санитизация и сохранение CSV идут потоком с
  верхней границей размера, а не через полные копии в памяти. — `done`
- 320.3 Кэш таймзон получает TTL и предел размера и входит в общую уборку
  наблюдений. — `done`

## Этап 321. Инструменты шлют и фильтруют поля, которых нет в контракте — `done`

Источник: супер-ревью 16.09.2026, F2, F3, F10, F30. `create_admission` и
`update_admission` отправляют причину приёма полем `reason`, которого в
контракте Admission нет — Ветменеджер отвечает 200 и молча теряет причину,
а мок-тесты закрепляют неверный payload. `get_hospitalizations(pet_id=…)`
строит фильтр `patient_id`, который собственный allowlist не пропускает —
единственный заявленный фильтр не работает никогда. `get_doctor_free_slots`
считает рабочим временем любую строку табеля, не глядя на тип (отпуск,
выходной). `get_timesheets` роняет `ValueError` вместо стабильной ошибки ввода.

- 321.1 Сверить поле причины приёма с `Entity/Admission.php` и документацией
  ВМ, перевести аргумент на границе, красный сторож payload, проверка
  create → read-back на тестовом стенде с кодами и телами ответов. — `done`
- 321.2 Фильтр госпитализаций по питомцу: сверить имя поля с исходниками ВМ,
  привести `FILTER_FIELDS_BY_ENTITY` и маппинг к одному имени, дымный тест
  на стенде. — `done`
- 321.3 Свободные слоты: выяснить в `vetmanager-extjs`, чем табель отличает
  рабочее время от отпуска/выходного, и учитывать это при расчёте. — `done`
- 321.4 `get_timesheets`: неверная дата → стабильная ошибка ввода
  инструмента. — `done`
## Этап 322. Массовая переоценка может записаться наполовину — `done`

Источник: супер-ревью 16.09.2026, F4, F5. Переоценка склада делает PUT и
проверочный GET построчно и при первом сбое бросает исключение, не сообщая,
какие строки уже записаны; повтор процентной переоценки накладывает
коэффициент второй раз на уже изменённые цены. Пагинация `_all_rows`
подменяет отсутствующий `totalCount` длиной собранного и после полной
первой страницы останавливается — часть товаров не переоценивается молча.

- 322.1 Отчёт о частичной записи: инструмент возвращает список записанных и
  незаписанных строк, повтор процентной переоценки по уже изменённым строкам
  запрещён или идемпотентен. — `done`
- 322.2 Пагинация переоценки без `totalCount` — fail-closed: явная ошибка
  или дочитывание до пустой страницы; красный сторож. — `done`

## Этап 323. Пагинация верит `totalCount`, которого может не быть — `done`

Источник: супер-ревью 16.09.2026, F16, F17, F18, F19. `paginate_all`
трактует отсутствующий `totalCount` как ноль и останавливается после первой
непустой страницы, а заниженному `totalCount` при полной странице верит.
Закрывающие записи по счёту склеивают по одной странице с каждой стороны и
режут глобальным offset/limit. Поиск пользователя по имени склеивает
независимо отсортированные страницы фамилий и имён и выдаёт длину слияния как
`totalCount`. `get_invoice_documents_by_period` не отличает HTTP 200 с
`success=false` от пустой страницы и возвращает `limited=false, totalCount=0`.

- 323.1 Общий helper пагинации: без `totalCount` — дочитывание до пустой
  страницы, заниженный `totalCount` при полной странице — продолжать;
  сторожа на оба случая. — `done`
- 323.2 Закрывающие записи и поиск пользователей: честный обход обеих сторон
  до конца или явный признак `limited`, `totalCount` не выдумывается. — `done`
- 323.3 `success=false` при HTTP 200 — ошибка приложения, а не пустая
  страница, во всех инструментах периода. — `done`
## Этап 324. Внешние вызовы без бюджета — `done`

Источник: супер-ревью 16.09.2026, F11, F21. Поиск клиента по имени делает
три upstream-запроса на каждый токен строки и собирает их все параллельно —
длинная строка превращается в десятки одновременных вызовов к клинике. Retry
GET разрешает три повтора, каждый `Retry-After` может усыпить на 300 секунд,
а суммарного лимита времени на логический запрос нет.

- 324.1 Поиск клиента: предел токенов и одновременных запросов, длинная
  строка — явная ошибка ввода или усечение с признаком. — `done`
- 324.2 Retry: общий бюджет времени на логический запрос поверх лимита
  попыток; `Retry-After` сверх бюджета — отказ, не сон. — `done`
## Этап 325. Отключённый OAuth-клиент продолжает работать — `done`

Источник: супер-ревью 16.09.2026, F14, F15, F9, F23. Runtime-аутентификация
OAuth проверяет токен, grant, аккаунт и подключение, но не требует, чтобы
`OAuthClient` из `grant.client_id` оставался активным — выключение клиента не
гасит выданные access-токены. OAuth-запросы не проходят per-token rate
limiter, который действует для service bearer. Инвариант «одно активное
подключение на аккаунт» держится на process-local asyncio-lock без уникального
индекса в схеме — два процесса создадут два активных. `MCP_PATH` и
`SITE_BASE_URL` нормализуются в трёх местах по-разному.

- 325.1 Активность OAuth-клиента — обязательное условие аутентификации и
  scope-peek; сторож на отключённый клиент. — `done`
- 325.2 OAuth-запросы расходуют тот же per-token лимит, что и bearer. — `done`
- 325.3 Частичный уникальный индекс на активное подключение аккаунта в
  схеме + миграция; гонка двух процессов воспроизводится красным тестом. — `done`
- 325.4 Одна функция нормализации `MCP_PATH`/`SITE_BASE_URL` для OAuth-метаданных,
  старта сервера и onboarding-страниц. — `done`

## Этап 326. Архив Roadmap сломал сторожа завершения этапа — `done`

Источник: супер-ревью 16.09.2026, F12, F13, F7, F8, F26, F27, F28, F29 —
хвосты этапа 319. `check_stage_completion.sh` ищет заголовок только в
`Roadmap.md`, и этап, перенесённый в архив шагом 13, на том же прогоне
считается `missing_roadmap_header`. У закрытого этапа 317 нет секции в
`AssumptionLog.md` — обязательное evidence отсутствует. Архиватор удаляет
блоки очереди по множеству имён: при дубле имени уезжает и активный этап;
запись двух файлов не атомарна. Порог `< max − 20` оставляет 21 номер, гейт
не ловит свежий закрытый этап в архиве. Записи 319 в Roadmap/PRD расходятся
с реализацией (порядок архива — по закрытию, не по номерам). Core Loop и
Cursor-правило не требуют запуска `archive_roadmap.py` перед гейтом; статус
`supervisor_pending` не знают checker и `CLAUDE.md`.

- 326.1 Секция «Этап 317» в `AssumptionLog.md` с evidence по фактическим
  коммитам и деплою. — `done`
- 326.2 `check_stage_completion.sh` и прочие потребители читают заголовок из
  обоих файлов. — `done`
- 326.3 Архиватор: удаление по номеру этапа, а не по имени; запись через
  временный файл и атомарную замену; сторожа на дубль имени и на обрыв
  между записями. — `done`
- 326.4 Окно ровно 20 номеров; гейт отклоняет закрытый этап из окна, попавший
  в архив; максимум считается по обоим файлам. — `done`
- 326.5 Текст 319 в Roadmap и PRD приведён к реализации (порядок закрытия,
  фактическое число исправленных заголовков). — `done`
- 326.6 Core Loop в `CLAUDE.md`, Cursor-правило и `review_workflow_check.sh`:
  шаг `archive_roadmap.py` перед структурным гейтом, `Roadmap-archive.md` в
  обязательных артефактах, `supervisor_pending` в словаре статусов. — `done`
## Этап 327. Отправка сообщений не видна в метриках инструментов — `done`

Источник: супер-ревью 16.09.2026, F25, F20. Три инструмента отправки
сообщений зовут `VetmanagerClient.post` напрямую, минуя `instrument_call`:
upstream-метрики есть, серии исхода и латентности инструмента — нет.
Относительные даты, документированные как «по локальному времени клиники»,
считаются от `date.today()` процесса — в мультитенантном сервисе это
день не той клиники на границе суток.

- 327.1 Инструменты отправки сообщений проходят через `instrument_call`;
  сторож на наличие серий. — `done`
- 327.2 Относительные даты привязаны к таймзоне клиники (уже есть кэш
  таймзон Report AI — переиспользовать). — `done`
## Этап 328. Свойства клиники не должны раскрывать секреты — `done`

Источник: `report_problem` #70 и указание Владимира от 16.09.2026.

- 328.1 Закрыть выдачу секретных `properties` двумя независимыми слоями:
  denylist по имени/заголовку и санитайзер значения; сохранить честную
  пагинацию. — `done`
- 328.2 Убрать `property_value` из фильтра и сортировки, закрыв оракул
  существования значения. — `done`
- 328.3 Проверить контракт на read-only стенде, добавить mock- и real-suite
  сторожа и пройти полный Core Loop. — `done`
## Этап 329. Санитайзер свойств узнаёт распространённые ключи без порчи тумблеров — `done`

Источник: follow-up пользователя 17.09.2026 к issue #70.

- 329.1 Расширить value-level распознавание реальных API-токенов и синхронизировать real-oracle с production matcher. — `done`
- 329.2 Уточнить русскую морфему «ключ», сохранив ключи и не маскируя тумблеры; сравнить denylist на dump ВМ. — `done`
- 329.3 Пройти red/green, оба suite, review, CI и evidence. — `done`
## Этап 330. Маска телефонов принимает клинические числа за номера — `done`

Источник: репорт #74 (16.09.2026, аккаунт #50): в медкарте кота почасовой
диурез («… 50 45 60 55 40 …» мл) и координаты HTML-графиков анализов
приходят агенту как `[redacted-phone]` — врач не может оценить
постобструктивный диурез против скорости инфузии. Причина по коду:
`depersonalization.py:147` `_PHONE_RE = \+?\d[\d\-\s().]{8,}\d` — «телефон»
это любые две цифры на расстоянии ≥8 символов из цифр, пробелов, точек,
дефисов и скобок. Таблица из пяти чисел, ряд координат, интервал доз —
всё телефон. Второй такой же regex в `error_tracking.py:112`.

Решение (не спеши обрезать — сначала прогнать существующий корпус тестов
телефонов 275/308 и убедиться, что ни один реальный формат не перестаёт
маскироваться):

- 330.1 Телефон — только реалистичная форма, а не «много цифр с
  разделителями»: (а) сплошной ряд 10–15 цифр с необязательным `+`;
  (б) группированный формат `+CC? (XXX) XXX-XX-XX` с разделителями
  пробел/дефис/точка и группами 3–5 / 3 / 2 / 2; (в) международный с
  обязательным `+` и 2–4 группами по 2–4 цифры. Границы `(?<!\d)`/`(?!\d)`.
  Пять чисел подряд, ряд `10.5 20.3 …`, «50 45 60 55 40» — не телефон.
  Красный тест — таблица диуреза и координаты графика из #74 (синтетика);
  сторож — корпус реальных форматов (`+7 (999) 123-45-67`, `8 999 123 45 67`,
  `89991234567`, `+380 44 123 45 67`, `999-123-45-67`) остаётся
  замаскированным. — `done`
- 330.2 Контекстный стоп-лист второго слоя: число рядом с единицей
  (`мл`, `ммоль/л`, `мг`, `кг`, `%`, `°C`, `мм рт.ст.`) или со временем
  `ЧЧ:ММ` — не телефон, даже если форма совпала. — `done` (время из стоп-листа исключено по PRD-review: утечка «тел. … 10:00-18:00»; `г`/`ед` тоже; единицы только вплотную)
- 330.3 Тот же матчер в `error_tracking.py` (один источник правды, не две
  копии). — `done`
- 330.4 Репорт #74 → известная проблема `fixed`, real-suite проверка на
  стенде: медкарта с числовой таблицей читается без плейсхолдеров. — `done`
## Этап 331. Описания `create_pet` и `create_medical_card` расходятся с контрактом ВМ — `done`

Источник: репорты #71 и #73 (16.09.2026, аккаунт #39); продолжение этапа
321 — те же три поля в него не попали.

- 331.1 `create_pet`: описание обещает `breed_id` необязательным («0 — если
  неизвестно»), апстрим отвечает 422 `breed_id is required`. Проверить в
  `vetmanager-extjs` (`Pet.php`, контроллер REST), обязателен ли `breed_id`
  безусловно или зависит от типа; по результату — либо обязательный параметр
  в схеме и описании, либо подстановка справочной «неизвестной» породы для
  вида. — `done`
- 331.2 `create_medical_card`: описание подсказывает названия типа приёма
  («Первичный приём»), а апстрим молча пишет `admission_type=0` при названии
  и принимает только код справочника; `update_medical_card` не даёт
  исправить. Разрешать название в код по `combo_manual_items`
  (`admission_type`) или отклонять с ошибкой; описание — «код справочника»;
  `admission_type` в `update_medical_card`. — `done`
- 331.3 `create_medical_card`: `clinic_id` описан как необязательный
  (`0 = default`), апстрим — «No Clinic selected». Обязательный, как в
  `create_admission` после 321. — `done`
- 331.4 Репорты #71/#73 → известные проблемы `fixed`; real-suite на стенде
  по обоим сценариям. — `done`

## Этап 262. Выгрузки метрик считают активность по журналу — `done`

Источник: этап 260. Скрипты отчётности private-agent-workspace переведены на
`token_usage_logs.account_id` для обоих каналов. История OAuth начинается
26.08.2026 21:11 UTC; аккаунты с OAuth-доступом до этой даты и без записанных
вызовов показываются отдельно как исторически неопределённые.

- 262.1 Убрать склейку из выгрузок и считать по журналу. Код, локальная
  синтетическая проверка и read-only прод-сверка супервизора подтверждены:
  12/14 активных аккаунтов в недельных окнах, 21 дошедший, список застрявших
  не изменился. — `done`
- 262.2 Отметить в дашборде дату, до которой OAuth-вызовов в данных нет.
  Сделано 04.09.2026: в блоке каналов сказано, что ряд OAuth начинается 26.08 и
  что сравнивать окно длиннее девяти дней с bearer нельзя. Побочно починена пара
  артефактов: блок каналов собирался в HTML мимо общей функции, и его пояснение
  в парный Markdown не попадало вовсе — витрина знала про начало ряда, источник
  нет. — `done`

## Этап 332. База знаний молчит на главном отказе недели — экспорт отчёта — `done`

Источник: срез 17.09.2026: 60 из 62 недельных поисков известной проблемы
без совпадения — `start_report_export` / `get_report_export_download` у
одного аккаунта вечером 11.09; репорт #80 (401 на скачивании после
успешного `startReport`) по отпечатку подтянулся к KI-45 «отчёт не
экспортируется по REST», но правила совпадения на тексты этих отказов у
KI-45 нет — доставка 1 из 68.

Применено супервизором вручную 19.09.2026 (снимок прода: KI-45 без отпечатка,
#80 с отпечатком `hmac-sha256:…` и связан с KI-45 — скрипт трижды отказывал
из-за регулярки на голые 64 hex, см. этап 335): `promote 80` → **KI-55**
«Report export file download is unauthorized» (отпечаток #80, правила и плейбук
download-401), `set-match-rules 45` / `set-playbook 45` из фикстур
`artifacts/known-issues/stage-332/`; `match-effectiveness --days 30` — все
`workaround_available` matchable. Evidence — `stage-332/*-manual*` вне репо.

- 332.1 По следам `no_match` (этап 317) и текстам ошибок 401/403 экспорта
  написать правила совпадения для KI-45 (и отдельную запись для 401, если
  семантика другая: «файл создан, скачивание не авторизовано»); плейбук —
  не повторять `start_report_export` после отказа (этап 317), сообщить
  пользователю причину. — `done`
- 332.2 Сторож: воспроизведённый отказ экспорта на стенде находит известную
  проблему (`match-effectiveness` показывает доставку). — `done`

## Этап 333. Скрипт применения 332 не рассчитан на KI-45 без отпечатка (follow-up этапа 332) — `done`

- 333.1 PRD и сторожа для source fingerprint present/absent/mismatch. — `done`
- 333.2 Минимальная CLI/script правка, фикстуры и локальная live-проверка. — `done`
- 333.3 Полные suite/review/deploy/закрывающий CI. — `done`

## Этап 334. Миграция 332 при отсутствии отпечатков и у KI-45, и у репорта #80 (follow-up 333) — `done`

- 334.1 PRD и сторожа третьего состояния `null/null`. — `done`
- 334.2 Rule-only миграция, rollback/retry и локальная live-проверка. — `done`
- 334.3 Полные suite/review/deploy/закрывающий CI. — `done`

## Этап 335. Скрипт применения 332 отвергает реальный формат отпечатка — `done`

Источник: три отказа fail-closed 19.09.2026 (13:28, 15:43, 17:31). Реальный
`error_fingerprint_hash` имеет вид `hmac-sha256:<64 hex>`
(`agent_feedback_service.py`, `f"hmac-sha256:{digest}"`), а
`scripts/apply_stage332_known_issues_prod.sh` проверяет `^[[:xdigit:]]{64}$`
(строки ~70 и ~105) — отпечатки #80 и любых записей считаются «невалидными»;
тесты 333/334 использовали синтетические 64-hex строки и не ловили это.
Фактическое состояние прода перед миграцией: KI-45 `null`, #80 `hmac-sha256:…`,
связан с KI-45 — то есть «односторонний отпечаток», который 334 объявил
fail-closed. Миграция 332 уже применена вручную (KI-55); этап нужен, чтобы
скрипт и сторожа соответствовали реальному контракту на будущее.
Код `e56806f` доставлен: Tests `35468427661`, ShellCheck
`35468427617` и Deploy Prod `35468802910` завершились `success`.
Миграция 332 повторно не запускалась; production DB/`known_issues` не
изменялись.

- 335.1 Регулярки отпечатка в скрипте и тестах — на реальный формат
  `hmac-sha256:` (+ голые 64 hex для обратной совместимости, если встречаются
  в БД); фикстуры тестов — с префиксом. — `done`
- 335.2 Состояние «источник без отпечатка, репорт с отпечатком, связан» —
  поддерживаемое (`promote` без переноса), а не fail-closed; rollback для него;
  сторож красным. — `done`
- 335.3 Сторож на формат: тест, что regex скрипта принимает значение, которое
  выдаёт `agent_feedback_service` для реального инцидента. — `done`

## Этап 336. Отказ провайдера Report AI выглядит для агента как ошибка интента — `done`

Источник: пилот bot-panel 19.09.2026, run `ec8a374d`. Два job подряд (#4 12:41,
#6 12:43 МСК) прошли `queued → recognizing` и через ~60 с упали на стороне
Ветменеджера: `status=failed`, `error_code=PREVIEW_FAILED`,
`error_message_safe="DeepSeek CURL error: Connection timed out after 10000
milliseconds"`. Это транспортный отказ LLM-провайдера (`OpenAiLlmClient` в
vetmanager-extjs: `"{provider} CURL error: {curlError}"`, connect-timeout к
`api.deepseek.com`; фолбэк flash→pro бьёт в тот же хост). MCP отдал `failed`
честно, но без подсказки — агент немедленно пересоздал job с другим
интентом (бесполезно при недоступном провайдере) и `report_problem` не
вызвал: в базе знаний следа нет, пользователь получил «конструктор дважды
вернул таймаут». Единственная существующая аннотация для `PREVIEW_FAILED` —
`report_ai_goods_good_id_preview_failed` — про другой класс отказа.

- 336.1 `mcp_workaround` для `failed` + `PREVIEW_FAILED` с транспортным
  текстом провайдера (маркеры — из кода `OpenAiLlmClient.php` /
  `HttpErrorMapper.php` в `../vetmanager-extjs`, не домысливать: `CURL error`,
  `timed out`, HTTP 5xx/429/408 и т.п.): код `report_ai_provider_unreachable`,
  шаги — интент не переписывать, новый job не создавать сразу, одна повторная
  попытка не раньше чем через несколько минут, иначе прямые инструменты
  (`get_medical_cards_by_date`, `get_admissions` …); `safe_to_retry` с
  задержкой; в шагах — вызвать `report_problem` с кодом отказа. Сторож: тест
  на точный текст 19.09 красный до реализации; отказ с `good.id` и обычный
  `PREVIEW_FAILED` без транспортных маркеров аннотацию не получают. — `done`
- 336.2 Описание `get_report_ai_job` / prompt helper: что означает
  `PREVIEW_FAILED` с транспортным сообщением и что делать (те же шаги, без
  дублирования текста — ссылкой на поле `mcp_workaround`). — `done`

## Этап 337. Пустой поиск сотрудника по полной фамилии оставляет агента без подсказки — `done`

Источник: репорт #84 (19.09.2026, аккаунт 50): `get_users name="Ионова"` вернул
пусто, `name="Ион"` нашёл нужного активного врача. Супервизор снял контракт:
REST `like` в `ERestHelperScopes.php:107` сам оборачивает `%value%`, регистр
не важен; на devtr6 и напрямую через REST, и через `get_users` полная фамилия и
основа дают один и тот же id во всех парах («Астраханцева»/«Астрах»,
«Тихорский»/«Тихор», «Бездоступович»/«Бездоступ»). Значит в карточке врача
фамилия записана иначе (мужская форма, латиница внутри кириллицы, лишние
символы) — дефект данных клиники, не LIKE и не MCP. Триаж: KI-61 из #84
(`workaround_available`, плейбук «повтори по основе → `get_user_by_id`»)
применён супервизором 21.09. Но плейбук доходит только через
`report_problem`; агент, который просто получил пустой список, вывода «врача
нет» не избежит. Авто-фолбэк по основе Владимир отклонил (21.09.2026): он
возвращает «похожих» и это продуктовое решение.

- 337.1 `get_users` при непустом `name` и нулевом результате отдаёт в ответе
  `mcp_hint` (тем же контрактом, что `mcp_workaround`: `code`, `summary`,
  `steps`, `do_not_do`): код `user_name_search_empty`; шаги — повторить с
  основой фамилии 3–4 буквы (параметр ищет и по `first_name`), при нескольких
  совпадениях выбрать по `position_id`/расписанию и подтвердить
  `get_user_by_id`, процитировать фамилию как записана; не делать вывод «врача
  нет / неактивен» после одного пустого точного поиска, не расширять
  `is_active` до `None` вместо основы. Никакого автоматического повторного
  поиска. Непустой результат, поиск без `name`, ошибки транспорта/доступа —
  без подсказки. Сторож: красный до реализации. — `done`
- 337.2 Описание `get_users` в `tool_descriptions.py`: одна фраза про
  подсказку при пустом результате и про поиск по основе, без дублирования
  шагов. — `done`

## Этап 338. Сервер молчит, пока всё хорошо, и это неотличимо от его смерти — `done`

Источник: срезы 17.09 и 21.09.2026 (`logs/mcp/2026-09-{17,21}-product-metrics-snapshot.md`
в private-agent-workspace). Всё, что мы узнаём о проде, приходит через ручной срез раз в
несколько дней: волну 11 репортов 16.09 увидели через сутки, 60 промахов базы
знаний на экспорте 11.09 — через день, отказ провайдера DeepSeek 19.09 — из
пилота, максимум задержки 82.6 с — постфактум. На сервере стоит только штатный
`/opt/vps-monitor.sh` (крон `*/5`: диск 85 %, RAM 90 %, load 2×ядра, залипший
брейкер) — он молчит, пока порог не пробит, и его молчание неотличимо от его же
смерти или обрыва исходящей связи. Grafana-алертов 0, Prometheus rules 0,
`HC_URL` пустой. Память контейнера (131 → 249 → 270 МБ на трёх процессах) не
имеет ряда: `process_resident_memory_bytes` не экспортируется, cadvisor нет.

Решение (Владимир, 21.09.2026): повторить схему резервного прокси от 17.08 —
суточный heartbeat «жив + показатели» в группу VetmanagerVPS через notify-релей.
Не алертинг, а ежедневный отчёт: пропало сообщение — проблема; цифры дают ряд
без нового экспорта метрик. Второй блок сообщения — сторона Ветменеджера
(апстрим, Report AI); Владимир сам передаёт его Сироте, автоматических
рассылок наружу нет.

Границы: по правилу 15.08.2026 мониторинг — не часть этого репозитория. Скрипт
живёт в private-agent-workspace (`scripts/deploy/mcp-daily-heartbeat.sh`, рядом с
`daily-heartbeat.sh` прокси), ставится руками на сервер; здесь — только этап
как учёт работы. В `docker-compose.yml`, `ops/`, env и коде сервиса изменений
нет. Секреты релея берутся из уже стоящего `/opt/vps-monitor.sh`, новых не
заводится, в git не попадают.

- 338.1 Скрипт heartbeat. Источники — только то, что уже есть на хосте:
  `uptime`/`free`/`df`/`swapon`; `docker inspect` (health, RestartCount,
  OOMKilled, StartedAt) и `docker stats --no-stream` для контейнера mcp;
  Prometheus с хоста `127.0.0.1:9090` (в контейнере mcp нет curl, метрики за
  токеном — не ходить туда); один `psql` через
  `docker compose exec -T postgres … < /dev/null` (без `< /dev/null` exec
  съедает stdin — грабля 17.09). Блок 1 «наша сторона» за 24 ч: аптайм хоста,
  контейнер (health, МБ/лимит, рестарты, OOM), диск/память/swap/нагрузка,
  `token_auth_succeeded` и число аккаунтов, ошибки инструментов
  (`vetmanager_tool_calls_total{outcome!="success"}`), max/avg задержки
  инструмента, срабатывания и промахи известных проблем
  (`known_issue_lookups_total`), новых репортов в `agent_feedback_reports` с
  номерами. Блок 2 «сторона Ветменеджера» за 24 ч: `upstream_failures_total`
  по reason (5xx, таймауты, 401), средний отклик апстрима,
  `report_ai_job_terminal_outcomes_total` (failed/abandoned_wait/saved),
  `report_ai_exports_total` (start ok/err). Формат релея `{"service","text"}`,
  как в прокси-версии; `--dry-run` печатает сообщение без отправки; код ответа
  релея проверяется, не 200/204 — ненулевой exit. Каждая цифра до первой
  отправки сверяется с `collect.sh`-срезом того же часа, а не принимается на
  веру (обе ошибки первой версии прокси-heartbeat были именно такими).
  Сделано 21.09.2026: скрипт написал кодекс (cwd private-agent-workspace, без доступа к
  проду), супервизор починил чтение `/opt/vps-monitor.sh` (несколько
  присваиваний на строке через `;` — версия воркера не нашла бы `RELAY_SECRET`)
  и сверил каждую цифру `--dry-run` со срезом того же часа (09:22 UTC): входы
  2332 / 6 аккаунтов, репорт #86, задержка avg 0.17 / max 5.94 с, upstream
  0.12 с, ошибок 0, Report AI 0, серии экспортов нет → `—`. — `done`
- 338.2 Установка на прод: `/usr/local/sbin/mcp-daily-heartbeat.sh` (700, root),
  `/etc/cron.d/mcp-heartbeat` — 07:04 UTC (10:04 МСК, после утреннего брифа).
  Приёмка: `--dry-run` показывает правдоподобные цифры; живая отправка — релей
  ответил 204, сообщение видно в группе VetmanagerVPS. Штатный `vps-monitor.sh`
  не трогать — он остаётся про «сейчас», heartbeat про тренд и тишину.
  Сделано 21.09.2026 09:22 UTC: `/usr/local/sbin/mcp-daily-heartbeat.sh`
  (700 root), `/etc/cron.d/mcp-heartbeat` с логом `/var/log/mcp-heartbeat.log`;
  живая отправка — релей 204. Ошибка установки исправлена 22.09: сервер живёт в
  Europe/Moscow, поэтому `4 7 * * *` отправлял в 07:04 МСК (до брифа) вместо
  оговорённых 10:04; строка переведена на `4 10 * * *` = 07:04 UTC. — `done`
- 338.3 Учёт: лог в `logs/mcp/` private-agent-workspace, строка в
  `reference_vetmanager_mcp_prod` (откуда сообщение и как выключить); первое
  сообщение из группы — Владимиру. Закрытие этапа — после первого
  автоматического сообщения по крону, а не после ручного запуска. Лог
  `logs/mcp/2026-09-21-stage-338-daily-heartbeat.md`, память обновлена 21.09.
  Крон отработал сам 22.09 (`CRON[2806463]`, релей 204), доставку в группу
  Владимир подтвердил 21.09 — этап закрыт 22.09. — `done`

Что этап не делает: аварию в 14:00 узнаем в 10:04 назавтра — осознанно;
пятиминутные пороги остаются у `vps-monitor.sh`. Продуктовые алерты (доля
5xx апстрима, застрявшие Report AI, всплеск no_match) — отдельное решение,
если суточного ряда окажется мало.

## Этап 339. Путь подключения клиники не повторяет запрос при таймауте чтения — `done`

Источник: production-наблюдение супервизора 22.09.2026: шесть
`ReadTimeout` при проверке подключения без единого retry; позднее тот же
домен отвечал за 0.27 с. `_request_with_retry` повторяет connect timeout и
502/503/504, но немедленно завершает GET при read timeout и сетевой ошибке.

- 339.1 Идемпотентный GET повторяет read timeout и транспортные ошибки в
  пределах общего 45-секундного бюджета; TLS verification остаётся
  немедленным диагностическим отказом. — `done`
- 339.2 POST не повторяется после read timeout/транспортной ошибки;
  ConnectTimeout по-прежнему допускает повтор для любого метода. — `done`
- 339.3 Retry-логи и метрики остаются по попыткам; сторожа red/green, живая
  проверка подключения devtr6, полный Core Loop и CI. — `done`
## Этап 340. Денежная семантика счёта описана неверно в четырёх полях — `done`

Источник: репорты #89 и #91 от 23.09.2026 (аккаунт 51, оба `human`). Агент
просил рублёвую сумму скидок по проведённым счетам, просуммировал
`invoice.discount` как деньги и отдал пользователю неверный отчёт. Репорт
указал на одно поле; проверка по `vetmanager-extjs` вскрыла весь денежный
блок сущности, и врёт **наш собственный** справочник
`artifacts/api_entity_reference-ru.md`, из которого мы же берём контракт при
разработке:

| поле | справочник | на самом деле | где проверено |
|---|---|---|---|
| `invoice.discount` | «Сумма скидки» | процент скидки | `getDiscountAmount($fullAmount, $percent)` = `fullAmount*$percent/100`, `application/src/Entity/Invoice.php:172` |
| `invoice.increase` | «Флаг повышения цены» | процент наценки | `getIncreaseAmount(...)`, там же `:177` |
| `invoice.amount` | «сумма счета до скидки» | сумма **после** скидки и наценки | `getSumWithPercents`: `sum - discountAmount + increaseAmount`, `:182`, присваивается в `:320` |
| `invoice.percent` | «процент скидки» | нетто-процент `increase - discount` | `getPercent()`, `:519` |
| `invoice_document.price`, `default_price` | не описаны | уже сумма позиции, не цена за единицу | `if(id.quantity = 0, 0, id.default_price / id.quantity) AS price_for_one`, `:583` |

Рублёвая скидка по позиции в штатных отчётах ВМ:
`default_price - price*((100-discount)/100)*((100+increase)/100)`.

Про запись проверено отдельно, потому что первая формулировка была
преувеличена. `update_invoice` зарегистрирован и доступен под
`finance.write`; REST принимает `discount` (правило `numerical` в
`rest/protected/models/Invoice.php:61` делает поле safe, `doRestUpdate`
грузит запись и доваливает payload). Но `beforeSave` REST-модели пересчёта
не делает — меняется только колонка `discount`, а `amount` остаётся прежним.
Значит немедленной порчи итога счёта нет: есть рассинхрон, который вылезет в
штатных отчётах ВМ (они пересчитывают из `id.price` и `i.discount`) и при
следующем сохранении счёта в интерфейсе, где `getSumWithPercents` посчитает
уже по новому проценту. Поэтому описание единиц у записи нужно не меньше,
чем у чтения, но это не аварийный сюжет.

Этап **не** делает: не добавляет инструмент удаления или переименования
сохранённого отчёта (решение по удалению принято ранее и не пересматривается),
не чинит метрику Report AI «Сумма(Скидка)» — это сторона Ветменеджера,
отправлено Даниилу Сироте 23.09 (Битрикс24, сообщение 596271).

- 340.1 Справочник `artifacts/api_entity_reference-ru.md`: исправить четыре
  строки сущности `invoice` и описать `invoice_document.price` /
  `default_price` как суммы позиции. Расхождение занести в
  `artifacts/api-research-notes-ru.md` как lessons learned: контракт денежных
  полей проверяется по коду ВМ, справочник сам по себе не источник истины. — `done`
- 340.2 Описания инструментов: `get_invoices` — единицы `discount`, `increase`,
  `percent`, `amount` и рублёвая формула скидки; `update_invoice` — единицы тех
  же параметров и явная фраза, что запись меняет процент и **не** пересчитывает
  `amount`. Контракт-тесты на присутствие формулировок. — `done`
- 340.3 Report AI helper (`artifacts/report-ai-prompt-helper-short-mcp-2026-06-15.md`):
  абзац про денежную семантику счёта с рублёвой формулой — именно там агент
  строит `intent_text` про скидки, и сейчас про скидку там не сказано ничего. — `done`
- 340.4 Известная проблема по сюжету с плейбуком «`discount` — процент, не
  рубли; рублёвая скидка считается по формуле; не суммируй поле как деньги»,
  привязать #89 и #91. Правила совпадения по `get_invoices` и
  `get_report_ai_prompt_helper`. — `done`
## Этап 344. Opus видит изображения на визуальном гейте — `done`

- 344.1 Проверить протокол Claude CLI, описать решение в PRD и пройти PRD review. — `done`
- 344.2 Закрепить контракт красными сторожами, добавить изображения в runner и проверить пиксели контрольным прогоном. — `done`
- 344.3 Согласовать инструкции, выполнить проверки, review, выпуск и закрывающий CI. — `done`

## Этап 343. Закрепить схему моделей в инструкциях агента — `done`

- 343.1 Описать постоянную схему и гейты ревью в PRD. — `done`
- 343.2 Согласовать AGENTS, CLAUDE и Cursor-правило, закрепить сторожем. — `done`
- 343.3 Провести проверки, ревью и завершить выпуск с зелёным CI. — `done`

## Этап 342. Seed KI-45 не должен откатывать прод-правила — `done`

Источник: read-only снимок супервизора от 24.09.2026 после этапа 340: seed
предлагает обновить KI-45 правилами старее применённых этапами 332–335.

- 342.1 Сверить seed KI-45 с файлами прод-миграции и закрепить общий источник
  правил тестом. — `done`
- 342.2 Сделать обновление существующих KI через seed явным и показывать поля
  расхождения; обновить README. — `done`
- 342.3 Провести review, проверки и выпуск с зелёным CI. — `done`

## Этап 341. После выпуска ключа человек остаётся один на один с конфигом — `done`

Источник: когортный анализ активации 23.09.2026 (`private-agent-workspace/workspace/2026-09-23/mcp-cohort-activation.md`)
и таблица `activation_events` прода.

Из 33 живых аккаунтов 26 выпустили ключ и только 21 сделал первый запрос. Пятеро
(#8, #31, #36, #41, #53) остались с ключом и **нулём событий авторизации любого
рода** — ни успеха, ни отказа, ни rate-limit: попытка до сервера не доходит. При
этом `token_copied` есть у всех пятерых, то есть последнее, что мы про них знаем, —
человек скопировал ключ и ушёл в свой клиент. У #53 за три часа 22.09 набралось
14 событий (`integration_saved` пять раз подряд в режиме `user_token`, копирования
token/config/mcp_url) и ни одного входа — это не «передумал», это проигранная
борьба с настройкой.

Что человек видит в этот момент сейчас (`web_html.py`, состояние
`needs_client_use`): «Токен готов; вставьте MCP URL и Authorization bearer token
в клиент» и «Ждём первый запрос от MCP-клиента… страница обновится автоматически».
Технически верно и мотивации не несёт вовсе: не сказано, что осталось мало, не
показано, что человек получит, не предложено, о чём спросить первым.

Материал для примеров берём из пилота bot-panel (`vetclinic-pilot`), а **не** из
профиля вызовов прода: прод-профиль сделан роботами (у аккаунта #7 — 59 107 вызовов
за месяц, три четверти всего трафика — счета), а живой человек без готового
сценария спрашивал другое — расписание врачей и заполнение медкарт. Реальные
формулировки пилота: «Кто из врачей работает сегодня?», «У всех ли принятых
сегодня пациентов заполнены медкарты?», «Кто свободен завтра после 15:00?»,
«Топ-10 должников», «Клиенты без визитов 12+ месяцев».

**Данные в примерах вымышленные** и подписаны как пример: настоящие ответы клиник
показывать нельзя, а пустая витрина «можно спросить X» уже есть и не работает.

Этап **не делает**: не шлёт писем и push-уведомлений, не меняет саму воронку
подключения и тексты OAuth-согласия, не трогает контракт инструментов.

- 341.1 Лендинг, секция `#examples` (`landing_page.py`): вместо голого списка
  вопросов — пары «вопрос → ответ» с правдоподобным вымышленным ответом и подписью
  «пример оформления, цифры вымышленные». Вопросы — из пилота. — `done`
- 341.2 Кабинет, панель `issued-token-panel` сразу после выпуска ключа
  (`web_html.py`): блок «Остался один шаг» — что осталось сделать, **2–3 пары
  «вопрос → ответ» и не больше** (в кабинете человек уже решился, длинная витрина
  ему мешает; шесть пар — только на лендинге), кнопка «скопировать вопрос».
  Данные в ответах те же вымышленные, что на лендинге, с той же подписью. — `done`
- 341.3 Кабинет, состояние `needs_client_use` (`web_html.py`, `waiting_html`):
  заменить сухое ожидание на «осталось немного» — сколько это обычно занимает, что
  страница обновится сама, один вопрос на пробу и явная ссылка «не выходит —
  напишите». — `done`
- 341.4 Подсказки первого запроса (`oauth-first-request-guide`): заменить
  выдуманные фразы на формулировки пилота, те же, что на лендинге. — `done`
- 341.5 Телеметрия, иначе этап не измерить: события «мотиватор показан» и «пример
  скопирован» в `activation_events`; заодно проставлять `auth_mode` у `token_copied`
  — сейчас там всегда `unknown`, и мы не знаем, какой режим человек копировал. — `done`
- 341.6 Строка про оплату зарубежных подписок (spoteeq.ru, ник `@vromanichev24`)
  — **только в кабинете**, рядом с инструкцией подключения клиента
  (`client-connect`). На лендинге не размещать — решение Владимира 23.09.2026:
  публичная страница остаётся про продукт, реклама видна только тому, кто уже
  завёл аккаунт. Одна строка текстом, без баннера. — `done`
- 341.7 Композиция обеих страниц остаётся простой и понятной: мотивация не должна
  превратить лендинг и кабинет в витрину. Правило приёмки — на экране после выпуска
  ключа видно, **что осталось сделать**, без прокрутки и без выбора из многих
  вариантов; блоки мотивации не оттесняют ключ, MCP URL и инструкцию подключения.
  **Визуальное ревью сильными моделями обязательно** и является гейтом этапа: обе
  страницы в светлой и тёмной теме, на десктопе и на ширине телефона, в трёх
  состояниях активации (`needs_token`, `needs_client_use`, готово) —
  `scripts/run_claude_review.sh`, результат через `validate_review_result.py`,
  скриншоты в evidence этапа. Замечания ревью либо закрываются, либо отклоняются
  письменно с причиной. — `done`
## Этап 348. Поля фильтрации и сортировки в каталоге инструментов — `done`

- 348.1 Сверить поля с контрактом Ветменеджера, оформить PRD и пройти архитектурное и PRD-ревью. — `done`
- 348.2 Показать красный сторож `tools/list`, опубликовать поля и логировать отклонённую сортировку. — `done`
- 348.3 Проверить devtr6, провести аудит и выпуск с зелёным CI. — `done`

## Этап 347. Надёжность подключения клиники после этапа 339 — `done`

- 347.1 Описать общий бюджет, редиректы и согласованность ответа в PRD; пройти архитектурное и PRD-ревью. — `done`
- 347.2 Показать красные сторожа и исправить сервис и web-ответ. — `done`
- 347.3 Проверить тестовый контур, провести аудит, review и выпустить с зелёным CI. — `done`

## Этап 346. Создание медкарты и требование `meet_result_id` — `done`

Источник: real suite этапа 345 на тестовом контуре: `create_medical_card` без
`meet_result_id` получил HTTP 400 `meet_result_id is required`; с активным
значением из справочника проверка прошла. Публичное описание инструмента
сейчас называет поле необязательным. Условия и версия контракта требуют сверки.

- 346.1 Read-only сверить ветки создания медкарты и историю изменений в
  `vetmanager-extjs` с OpenAPI и ответом тестового API: когда и при каких
  условиях `meet_result_id` обязателен. В репозиторий перенести только внешний
  контракт, без чужой реализации. — `done`
- 346.2 Проверить поведение `create_medical_card` при отсутствии поля и при
  нуле на нужном тестовом контуре; определить, нужен ли обязательный параметр,
  иное значение по умолчанию или уточнение описания. — `done`
- 346.3 Решить, нужен ли `known_issue` для уже опубликованного инструмента;
  оформить PRD, красный сторож, живую проверку изменённого инструмента и
  обычные review/CI-гейты отдельной реализацией. — `done`

## Этап 345. Кабинет после первого запроса и достоверный визуальный гейт — `done`

- 345.1 Зафиксировать ретро 341, PRD и пройти ревью архитектуры и PRD. — `done`
- 345.2 Показать красные сторожа интерфейса и матрицы, исправить кабинет и лендинг. — `done`
- 345.3 Провести полный визуальный гейт, аудит, тесты, выпуск и зелёный CI. — `done`

## Этап 350. Report AI после релиза 18.09 — `done`

- 350.1 Сверить контракт и оформить PRD с ревью. — `done`
- 350.2 Закрепить красные сторожа и обновить инструменты, метрики и подсказки. — `done`
- 350.3 Проверить devtr6, провести аудит, review и выпуск с зелёным CI. — `done`

## Этап 349. Переход на SQLAlchemy 2.1 — `done`

- 349.1 Описать совместимость зависимостей и миграций в PRD. — `done`
- 349.2 Реализовать переход с полными тестами и отдельным выпуском. — `done`

## Этап 352. Создание задания Report AI падает у нас после того, как задание уже создано — `done`

Источник: репорты #112 (аккаунт 50, 29.09), #113 (аккаунт 34, 30.09, high), #115
(аккаунт 44, 02.10, high); разбор 02.10. С 29.09 по 02.10 в логах контейнера 13 отказов
`create_report_ai_job` с `ValueError: too many values to unpack (expected 2)`. Отказ
происходит **после** успешного POST в Ветменеджер — в учёте жизненного цикла задания,
при очистке процессного кэша часовых поясов клиник: кэш пишет модуль часового пояса
клиники (этап 327) кортежами из трёх элементов, а очистка в Report AI (этап 320)
распаковывает два. Тест очистки кладёт в кэш кортежи из двух элементов, поэтому
расхождение не поймано. Последствия: агент получает ошибку вместо `job_id`, задание
остаётся в очереди Ветменеджера сиротой, агент повторяет вызов и плодит дубли;
за 7 дней ни одно задание не сохранено. Известная проблема не находится — 4 из 4
поисков за неделю мимо базы.

- 352.1 PRD: один владелец формата кэша, очистка не знает его устройства; учёт метрик
  и наблюдений не может уронить инструмент, когда вызов апстрима уже прошёл. — `done`
- 352.2 Красный сторож на настоящем писателе кэша (не на подложенных кортежах),
  исправление, проверка соседних инструментов Report AI, которые идут через тот же учёт. — `done`
- 352.3 devtr6: создание задания с заранее заполненным кэшем часового пояса; аудит,
  review, выпуск с зелёными Tests и Deploy Prod. — `done`

## Этап 351. Средний чек за год при большом числе счетов — `done`

- 351.1 Проверить контракт, оформить PRD и пройти архитектурное и PRD-ревью. — `done`
- 351.2 Показать красный сторож и исправить расчёт с ограниченной нагрузкой. — `done`
- 351.3 Проверить devtr6, провести аудит, review и выпуск с зелёным CI. — `done`

## Этап 353. `update_client` обещает статус клиента, которого нет в Ветменеджере — `done`

Источник: репорт #114 (аккаунт 34, 30.09, high). Описание `update_client` и фильтр
`get_clients` перечисляют статусы ACTIVE / DELETED / INACTIVE. В Ветменеджере
(сверка с Vetmanager на 02.10) публичные статусы — ACTIVE / DISABLED /
DELETED; REST принимает `status=INACTIVE` с успехом, но сохраняет пустую строку,
поэтому клиент выпадает из списков. Агент восстановил клиента вручную.
Второй побочный эффект из того же репорта —
`phone_prefix` "" → "0" — не дефект: Ветменеджер везде читает 0 как «префикса нет»,
реального префикса 0 не бывает (решение Владимира 02.10); в этап не входит.

- 353.1 Сверить перечень статусов клиента с vetmanager-extjs и дымным тестом на devtr6,
  PRD с ревью. — `done`
- 353.2 Красный сторож: неизвестный статус отклоняется до HTTP-вызова с подсказкой
  допустимых значений; описания `update_client` и `get_clients` перечисляют реальные
  статусы и что значит DISABLED. — `done`
- 353.3 devtr6, аудит соседних инструментов со статусами (питомцы, сотрудники) на тот же
  фантомный перечень, review, выпуск с зелёным CI. — `done`

## Этап 354. Report AI: пустое превью и HTML в текстах медкарт сбивают агента — `done`

Источник: репорты #108, #109, #110, #111 (аккаунт 51, одна сессия 28.09 про контроль
смены). Конструктор отдал `ready_to_save` с превью «0 строк», хотя прямое чтение медкарт
за тот же день вернуло 14 карт, две из них подходят под условие; агент сначала предложил
нерабочий отчёт как готовый. Тексты медкарт хранятся в HTML: проверка «поле пустое»
не считает `<div></div>` пустым, сохранённый отчёт печатает разметку как есть — клиника
назвала результат непригодным. Генерация запроса — сторона Ветменеджера (передано
разработчику конструктора); наша часть — чтобы агент не выдавал такое за результат.

- 354.1 PRD: что агент делает, когда превью пустое, а данные по прямому чтению есть;
  как формулировать в интенте условия пустоты и вывод текстовых полей медкарты. — `done`
- 354.2 Красные сторожа и подсказка в ответе задания при пустом превью (сверить прямым
  чтением до сохранения, не называть отчёт рабочим), правка подсказки для интентов
  по медкартам. — `done`
- 354.3 Режим «без персональных данных» распространяется и на сотрудников (решение
  Владимира 02.10, #92/#110): когда врач в отчёте выведен идентификатором из-за этого режима,
  агент говорит человеку, что это настройка подключения клиники, а не ошибка конструктора,
  и не пытается подставить ФИО обходом. Сторож: при включённом режиме подсказка есть,
  при выключенном — нет. — `done`
- 354.4 devtr6, аудит, review, выпуск с зелёным CI. — `done`

## Этап 355. Резолв плейсхолдеров: персональные данные видит человек, а не модель — `done`

Решение Владимира 02.10.2026 (разбор #92, #110). В режиме «без персональных данных» ФИО клиентов
**и сотрудников, включая врачей** — персональные данные; режим не ослабляем. Персональные поля
приходят адресными плейсхолдерами вида `[client:123:last_name]`, `[user:5:doctor_name]`. Подставить
значение может только окружение человека. Схема двух ключей: ключ 1 — обезличенный токен MCP, им
работает агент; ключ 2 — полный REST-ключ Ветменеджера, лежит в безопасном окружении клиники
(скрипт, приложение), агенту недоступен. Агент пишет скрипт резолва, скрипт со вторым ключом
подменяет плейсхолдеры и отдаёт результат человеку — не обратно в модель.

- 355.1 Лендинг: простой продуктовый блок — зачем два ключа, что видит модель, что видит человек,
  чем это решает вопрос персданных; без технических деталей. — `done`
- 355.2 Инструкция для агента (описания/подсказки, где агент встречает плейсхолдеры, в том числе
  отчёты Report AI с врачом идентификатором): как написать скрипт резолва — ключ 2 только из
  окружения, никогда в чат и не в ответ модели; формат плейсхолдера → сущность REST; вывод —
  человеку (файл/экран); плейсхолдер не передавать аргументом в инструменты. — `done`
- 355.3 Визуальный гейт лендинга, review, выпуск с зелёным CI. — `done`

## Этап 356. Выключить параметр продажи товара с предпросмотром — `done`

Решение Владимира 02.10.2026 (репорт #106, аккаунт 6). Клиника чистит номенклатуру: аптечный
и клинический склад дают дубли позиции при создании счёта в интерфейсе Ветменеджера. Позицию
в списке счёта определяет параметр продажи товара (`goodSaleParam`: `status`, `clinic_id`,
единица продажи); глобальная деактивация товара слишком широка. Нужна запись статуса
одного параметра продажи: сначала предпросмотр (товар, параметр, клиника, текущий статус,
что пропадёт из выбора в счёте), затем отдельное подтверждение; одна позиция за вызов;
отдельное право записи номенклатуры.

- 356.1 Сверить поля и допустимые статусы `goodSaleParam` с vetmanager-extjs (после `git pull`)
  и дымным вызовом на devtr6; PRD с ревью. — `done`
- 356.2 Красные сторожа: без подтверждения запись не уходит; чужая клиника и неизвестный статус
  отклоняются; повторное выключение не ломает данные. — `done`
- 356.3 devtr6, аудит прав доступа, review, выпуск с зелёным CI. — `done`

## Этап 357. Шаблоны и печатные формы: у Ветменеджера нет API — `done`

Решение Владимира 02.10.2026 (репорты #81, #100, #105, #107): запись шаблонов протоколов,
согласий, исследований и печатных форм через MCP не делаем — у Ветменеджера нет для этого API.
Агент не должен искать обходы: он отдаёт готовый текст шаблона и говорит, куда его вставить
в интерфейсе вручную.

- 357.1 Известная проблема с плейбуком и правилами совпадения (супервизор, через
  `triage_agent_feedback.py promote`), репорты привязаны: KI-64, #81 источник, #100/#105/#107 привязаны. — `done`
- 357.2 Проверить, что KI-64 не попала в `unreachable-issues` и конфиг валиден
  (`validate-known-issue-config`). — `done`

## Этап 359. Скан телеметрии активации таймаутит и растёт вместе с трафиком — `done`

Источник: разбор прод-логов 02.10.2026 супервизором. Предупреждение
`activation_telemetry_scan_failed` (`TimeoutError`) растёт день ко дню: 28.09 — 22, 29.09 — 43,
30.09 — 85, 01.10 — 346, 02.10 к 16:30 — 122. Скан идёт на каждом съёме `/metrics`
(кэш 60 с) с бюджетом 2 с. Поиск аккаунтов с хотя бы одним успешным входом без ограничения
по времени выбирает из журнала аутентификации все строки (154 тыс. на 02.10, без DISTINCT)
и собирает множество в процессе — объём растёт с трафиком (с этапа 260). Последствия:
метрики воронки активации и предупреждения о молчащих аккаунтах устаревают, а каждую минуту
одно ядро хоста получает лишнюю нагрузку.

- 359.1 PRD: агрегат на стороне БД (уникальные аккаунты, ограничение нужным набором),
  проверка плана запроса на объёме, сопоставимом с продом; ревью. — `done`
- 359.2 Красный сторож на объёме журнала, при котором текущий скан не укладывается в бюджет;
  исправление; результат метрик не меняется. — `done`
- 359.3 Аудит соседних мест, читающих журнал целиком; review; выпуск с зелёным CI; после выката —
  ноль `activation_telemetry_scan_failed` с момента запуска контейнера по проверке супервизора. — `done`

Кодовый SHA `50a35d3`: [Tests](https://github.com/otis22/vetmanager-mcp/actions/runs/37024259577)
и [Deploy Prod](https://github.com/otis22/vetmanager-mcp/actions/runs/37025193297) — `success`.

## Этап 360. FAQ лендинга: режим без персональных данных и подстановка значений — `done`

Решение Владимира 02.10.2026. Блок «Как человек видит имена, а модель — нет» (этап 355)
переносится в FAQ «Как мы работаем с данными» и расширяется: пять вопросов — что такое режим
без персональных данных, как пользователь увидит имена (два ключа), как устроена подстановка
(резолв), как сделать подстановку на примере Telegram-бота, что происходит при сбое подстановки.
Текст утверждён Владимиром, приложен к постановке кодексу. Отдельная секция с тремя карточками
удаляется.

- 360.1 PRD: сверка утверждённого текста с фактическим поведением сервера (какие поля
  обезличиваются, формат меток, инструменты чтения по ID); расхождения — супервизору, не править
  текст молча; ревью. — `done`
- 360.2 Красный сторож: FAQ содержит пять вопросов, секции с тремя карточками нет; реализация;
  визуальный гейт (телефон и десктоп, Opus с изображением). — `done`
- 360.3 Аудит ссылок на удалённую секцию и сторожей этапа 355; review; выпуск с зелёным CI. — `done`


## Этап 361. Маска телефонов пропускает номера с пробелами и точками — `done`

Приоритет — первый из 361–364: утечка персональных данных в режиме без персданных.
Источник: полное супер-ревью 03.10.2026, SR360-1 (high), воспроизведено супервизором.
Десятизначный номер без префикса в форме 3/3/2/2 через пробел или точку (`XXX XXX XX XX`,
`XXX.XXX.XX.XX`), в том числе после явного «тел.», проходит в обезличенные ответы инструментов
и в CSV-ячейки экспорта. На HEAD `e4526f8` (до этапа 330) эти формы маскировались. Слитный
номер, `8 …` и `+7 …` маскируются, через дефис — тоже. Регрессия от перехода на общий
распознаватель в этапе 330.

**Жёсткое ограничение: не сломать этап 330.** Этап 330 чинил репорт #74 от 16.09.2026
(аккаунт #50): почасовой диурез «50 45 60 55 40» мл и координаты HTML-графиков анализов
приходили врачу как `[redacted-phone]`. Нельзя возвращать широкое правило «много цифр
с разделителями». Ряды клинических чисел, координаты, интервалы доз, даты и числа рядом
с единицами по-прежнему не маскируются.

- 361.1 PRD: признак, по которому `XXX XXX XX XX` / `XXX.XXX.XX.XX` отличаются от ряда
  клинических чисел той же формы (например, код мобильного/городского номера, контекст
  «тел.»/«телефон»/«моб.», единица рядом). Отдельно — компромисс, если форма неотличима: что
  маскируем, что нет и почему. Владельцу — на решение, если компромисс меняет поведение для
  клинических данных. Ревью. — `done`
- 361.2 Красные сторожа на оба пути (обезличенный ответ инструмента и экспорт CSV): формы
  с пробелами и точками, в том числе после «тел.», маскируются. Весь корпус этапа 330 остаётся
  зелёным без правки ожиданий: таблица диуреза #74, координаты графика, ряды `10.5 20.3 …`,
  числа с единицами, даты, а реальные форматы маскируются. Добавить в корпус клинические ряды
  формы 3/3/2/2 (например, четыре показателя подряд), которые **не** должны маскироваться.
  Исправление. — `done`
- 361.3 Тот же матчер в `error_tracking.py` (один источник правды, как в 330.3); real-suite на
  стенде: медкарта с числовой таблицей читается без плейсхолдеров, телефон в заметке скрыт;
  review, выпуск с зелёным CI. — `done`
## Этап 362. Проверка ожидаемой цены на складе читает кэш — `done`

Источник: полное супер-ревью 03.10.2026, SR360-2 (high). Перед записью цены параметра продажи
`expected_price` сверяется с `goodSaleParam`, прочитанным без обхода кэша (уровень 900 с).
Если цену за это время поменяли в Vetmanager, проверка сравнивает со старым значением,
пропускает подтверждённую запись, и новая цена затирается. Ровно от этого защищает
`expected_price`.

- 362.1 Аудит всех проверок «ожидаемого значения» перед записью (цены, статусы, этапы 322 и 356):
  какие читают кэш; PRD; ревью. — `done`
- 362.2 Красный сторож: кэш прогрет, цена в Vetmanager изменилась → PUT не уходит, агент получает
  расхождение; исправление — свежее чтение в проверке. — `done`
- 362.3 devtr6, review, выпуск с зелёным CI. — `done`

## Этап 363. Средний чек на больших выборках и коды ошибок Report AI в метриках — `done`

Источник: полное супер-ревью 03.10.2026, SR360-3 и SR360-6 (medium).
(1) `get_average_invoice` разрешает бюджет 1000 страниц, но общий построитель запроса отклоняет
`offset > 10000`. Выборка ровно на 10 100 счетов требует запроса с `offset=10100` и падает,
хотя бюджет не исчерпан. Клиника с ~30 счетами в день упирается в это на годовом периоде.
Продолжение этапа 351. (2) Если ответ confirm/reject/save Report AI содержит упавшее задание,
код ошибки не попадает в `vetmanager_report_ai_outcomes_by_code_total`; последующий опрос его
тоже может пропустить, потому что первое наблюдение уже закрыло ключ задания.

- 363.1 Сверить фактический предел `offset` у REST Vetmanager (vetmanager-extjs после `git pull`
  и дымный вызов на devtr6); PRD для внутреннего полного прохода без публичного лимита или
  keyset-пагинации; ревью. — `done`
- 363.2 Красные сторожа: выборка 10 100 и больше через настоящий построитель запроса; упавшее
  задание в ответе confirm/reject/save учитывается в метрике один раз и не дублируется опросом;
  исправление. — `done`
- 363.3 Review, выпуск с зелёным CI. — `done`

## Этап 364. FAQ о подстановке расходится с авторизацией и инструкцией агенту — `done`

Источник: полное супер-ревью 03.10.2026, SR360-4 и SR360-5 (medium),
`artifacts/review/2026-10-03-full-stage-360.md`. Текст FAQ этапа 360 утверждал Владимир,
решением владельца 03.10.2026 разрешена минимальная адресная правка без отдельного согласования.
(1) Вторым ключом назван REST-ключ Vetmanager, а получать значения предлагается MCP-инструментами
`get_*_by_id`. Им нужен bearer-токен подключения без обезличивания, REST-ключ их не авторизует.
(2) FAQ говорит, что помощник может подготовить программу подстановки для меток питомцев и
контактов, а инструкция агенту разрешает генерировать такой скрипт только для имён клиентов и
сотрудников.

- 364.1 PRD: два варианта второго ключа с правильным способом чтения каждого (REST-ключ → прямые
  GET к REST Vetmanager; подключение без обезличивания → MCP-инструменты); развести, что умеет
  внешнее приложение клиники и что помощнику разрешено сгенерировать. — `done`
- 364.2 Правка FAQ и, если решено, инструкции агенту; сторож согласованности FAQ с инструкцией;
  визуальный гейт, review, выпуск с зелёным CI. — `done`

## Этап 365. Report AI: неизвестный отказ создания задания должен быть диагностируемым — `done`

Источник: репорт #119 (05.10.2026). При массовой проверке медкарт прямое чтение
вернуло данные, а `create_report_ai_job` сообщил только неизвестную ошибку. В
логах MCP есть вызов инструмента, но безопасной причины для оператора нет. Это
не доказанная регрессия этапа 352: автоматически повторять запись нельзя, пока
не прочитано состояние уже созданного задания.

- 365.1 Сверить путь create в MCP с актуальным контрактом `report-ai-job` из
  свежего vetmanager-extjs; выделить безопасные класс/код/корреляцию исхода без
  текста запроса и ПД. — `done`
- 365.2 Красные сторожа: неизвестный/timeout-исход сообщает, что результат
  записи неопределён, предлагает прочитать состояние того же задания и не
  запускает повтор автоматически; метрика и feedback получают различимый
  безопасный код. — `done`
- 365.3 Воспроизвести на devtr6 либо зафиксировать отсутствие воспроизведения
  с диагностикой, затем audit, review, выпуск с зелёными CI и проверка
  production-лога. — `done`
## Этап 366. Доставка событий Sentry не должна молча исчезать — `done`

Источник: production-лог 04.10.2026. SDK Sentry не смог открыть соединение с
ingestion endpoint (`Network is unreachable`); сам MCP продолжил работу, но это
оставляет ошибку без внешнего события. Нужна безопасная наблюдаемость контура,
а не повторная отправка бизнес-операции и не выгрузка содержимого запросов.

- 366.1 Диагностика: отделить DNS/маршрут/egress VDS от ошибки SDK; подтвердить,
  что отправка выполняется неблокирующе и не влияет на ответ MCP. Не печатать
  DSN, токены, URL экспортов или ПД. — `done`
- 366.2 Метрика/структурный счётчик отброшенных событий и безопасное
  предупреждение с причиной; красный сторож на транспортный отказ без утечки
  полей события. — `done`
- 366.3 Проверка доставки на production после штатного деплоя, review и выпуск с зелёным CI. — `done`
## Этап 374. Первый сеанс в instructions сервера и метрика первого успешного сеанса — `done`

Источник: продуктовый разбор 09.10.2026 (W1+W4). Воронка активации на срезе 09.10:
8 аккаунтов без подключения, 10 без токена, 5 подключили и молчат, dead_30d = 18.
`instructions` сервера (`server.py`) — единственный канал, который читает каждый
агент при подключении; сейчас там только правила report_problem, сценария «с чего
начать» нет. Эффект любого welcome-сценария без метрики неизмерим — тот же
принцип, что в этапе 373.

- 374.1 PRD: (a) блок из ~3 строк в instructions — первый сеанс: простое чтение
  (кто из врачей работает сегодня) → сверка с ожиданием человека по реальным
  данным клиники → первый отчёт Report AI до сохранения; указатель на промпт
  welcome_first_session добавляется только после выпуска этапа 375; (b) метрика
  первого успешного сеанса: время от выдачи первого токена до первого осмысленного
  вызова (успешный вызов тула, не auth-ошибка) и доля аккаунтов, дошедших до
  первого сохранённого отчёта за 7 дней. PRD с ревью по схеме моделей. — `done`
- 374.2 Реализация: сторож на текст instructions принимается красным;
  live-проверка initialize-ответа на devtr6; метрика видна в /metrics.
  Включение метрики на проде — отдельный операционный шаг супервизора:
  задать `FIRST_SESSION_RELEASE_CUTOFF_UTC` в prod `.env` и перезапустить сервис. — `done`
- 374.3 Аудит diff, сильное ревью committed diff, полный прогон, AssumptionLog,
  выпуск с зелёным CI. — `done`

## Этап 373. Умное пустое превью: наблюдаемость и типовые виновники — `done`

Источник: продуктовый разбор 09.10.2026 (срез метрик прода 18:35 UTC): за 30д
стартов Report AI успешных 18 против 43 ошибок, abandoned_wait 61, saved 6;
`create_report_ai_job` — топ-1 по жалобам (11 репортов за 30д). Репорты #72
(KI-72), #125 и #131 (09.10) — один класс: фильтры отчёта зануляют превью при
живых исходных данных; в #131 агент сам добавил лишний фильтр по названию
клиники и получил «0 строк» при существующих счетах. Подсказка этапа 354
(`mcp_empty_preview_guidance`) пассивна и не наблюдаема: метрики её выдачи нет,
эффект неизмерим.

- 373.1 PRD: (a) счётчик выдачи `mcp_empty_preview_guidance` и исход job после
  неё (пересоздан / сохранён пустым / брошен) — витрина для измерения эффекта;
  атрибуция — на observation-механизме этапа 369
  (`vetmanager_report_ai_job_terminal_outcomes_total`, TTL наблюдения job 1 ч),
  «пересоздан» = новый job того же аккаунта в пределах TTL после выдачи
  guidance; сам guidance живёт в `tools/report_ai.py`
  (`_annotate_report_ai_preview_guidance`), вторую систему учёта не строить;
  (b) усилить текст guidance типовыми виновниками из #72/#125/#131: лишний
  фильтр по названию клиники/клиента; рекомендация пересоздать job с минимальным
  фильтром (только период) и сужать итеративно; (c) явно закрепить, что сводка
  превью — не живые данные, а повод запустить полноценную проверку отчётом.
  PRD с ревью по схеме моделей. — `done`
- 373.2 Реализация: сторожа принимаются только красными; изменённые инструменты
  вызвать вживую на devtr6 и приложить ответ (код и тело). — `done`
- 373.3 Аудит diff, сильное ревью committed diff, полный прогон, AssumptionLog,
  выпуск с зелёным CI. — `done`

Следующий шаг — отдельным этапом после 1–2 недель измерения счётчиков 373:
активная диагностика, при которой MCP при пустом превью сам делает один дешёвый
probe прямым чтением за распознанный период и прикладывает факт («прямое чтение
нашло N записей — превью пустое из-за фильтров») вместо совета. Долгосрочное
решение — count-only probe на стороне Ветменеджера (запрошено у Сироты 09.10,
см. этап 358).

## Этап 372. Подтверждение закрытости KI-19/67/28 этапами 352–369 — `done`

Источник: аудит KI 09.10 (этап 370). Три KI с workaround/acknowledged, которые
вероятно уже закрыты этапами 352–369, но статусы в production `known_issues`
не переведены.

- 372.1 Снять read-only снимки конфигураций KI-19/67/28 (`show-known-issue-config`)
  и последние связанные репорты — супервизор, факт приложить к задаче. — `done`

  Снимки сняты 09.10: workspace супервизора `2026-10-09/ki-19-67-28-snapshots.txt`.
- 372.2 На devtr6 проверить воспроизводимость: KI-19 (jobs remain queued/miss
  same-turn preview — проверить влияние этапа 369), KI-67 (пустое превью и HTML
  в медкартах — проверить влияние этапа 354), KI-28 (сгруппированные отчёты
  в queued — проверить влияние этапов 350/359). — `done`

  Итог devtr6 09.10.2026, код `f66ad5d` (только тестовый REST-контур):
  - KI-19 — **не воспроизводится на devtr6, нужен прод-контроль**. Job 304:
    create POST 200 с bounded wait → `ready_to_save`, превью 1 строка;
    save POST 200 → GET 200 `saved`, data GET 200: 1 строка. Этап 369
    (`7c6d10b`, выпуск `a42894b`) исправил доведение агентом до save, но не
    устранял возможное зависание очереди Ветменеджера. Пока оставить
    `workaround_available`; супервизору проверить после выпуска долю
    ready_to_save→saved, abandoned_wait,
    `vetmanager_report_ai_long_queued_polls_total` и задания,
    остававшиеся в queued/recognizing более 15 минут, прежде чем ставить fixed.
  - KI-67 — **не закрыта, HTML воспроизвёлся**. Прямое чтение 111 карт за 2026 год:
    HTML в 7 описаниях, `<div></div>` в 2. Job 310: create POST/GET 200,
    `ready_to_save` с превью 1 строка; save POST 200, data GET 200: 1 строка
    с HTML. Нулевое превью при живых данных на devtr6 не воспроизвелось.
    Этап 354 (`b03e4c6`, выпуск `0a2abcc`) добавил предупреждение и helper,
    но не исправлял генерацию и вывод HTML конструктора; оставить
    `workaround_available` до исправления upstream и повторной проверки.
  - KI-28 — **не воспроизводится на devtr6, нужен прод-контроль**. Сгруппированный
    job 308: create POST/GET 200 → `needs_confirmation`; однократный reject
    POST 200 → `queued`, тот же job GET 200 → `ready_to_save`, превью 4 строки.
    Этап 350 (`ab93331`, выпуск `95e78e4`) добавил контракт QUEUE_TIMEOUT и
    действия при ожидании, но не исправлял очередь; этап 359 (`50a35d3`)
    касается только скана метрик активации. Пока оставить `workaround_available`;
    супервизору проверить `vetmanager_report_ai_long_queued_polls_total`,
    `vetmanager_report_ai_outcomes_by_code_total{code="QUEUE_TIMEOUT"}` и старые
    queued/recognizing именно для сгруппированных
    заданий (общий счётчик не выделяет группировку), прежде чем ставить fixed.
- 372.3 По итогам перевести закрытые KI в fixed с фиксацией версии через triage
  CLI (операционно, вне репозитория); незакрытые — оставить и зафиксировать
  обоснование здесь. — `done`

  Итог 09.10 (супервизор, прод-контроль по рекомендациям 372.2): KI-19 → fixed
  (45ч после этапа 369: ready_to_save→saved 6/6, abandoned_wait 0; симптомы
  репортов датируются до выпуска `a42894b`). KI-28 → fixed (QUEUE_TIMEOUT 30д = 0,
  long_queued_polls 30д = 0, на devtr6 зависание не воспроизвелось). KI-67 →
  остаётся `workaround_available`: HTML в строках готового отчёта воспроизвёлся
  на devtr6 (job 310), этап 354 добавил предупреждение, генерацию HTML лечит
  upstream. Статусы переведены через triage CLI, репорты остаются linked.

## Этап 371. Подсказки в описаниях тулов по KI-43/46/58/20 — `done`

Источник: пробелы в описаниях тулов (аудит 09.10, бывший пункт 370.3).
Playbooks KI срабатывают только после ошибки; эти четыре ловушки агент должен
видеть в описании инструмента заранее.

- 371.1 PRD: (a) `get_invoices` — KI-43 описывает прежнее сравнение timestamp
  `create_date` с голой датой, при котором однодневный диапазон был пуст и
  последний день терялся; этап 293 исправил границы. Уточнить в описании
  полные сутки `create_date` и путь через `invoice_date_from/to` для финансовых
  вопросов; (b) общая подсказка по filter/sort для KI-46 (19
  репортов): имена свойств точные, allowed-лист — в тексте ошибки, не угадывать
  похожее имя и не сбрасывать фильтр целиком; (c) `create_report_ai_job` — прямо
  в описании: отчёты по составу комбинаций не поддерживаются (SQL-ошибка,
  KI-58), состав — через get_good_combination, цена — через
  calculate_good_combination_price;
  (d) сверить границу усечения get_report_ai_job_data: playbook KI-20 «ровно
  1000 строк» устарел, описание «до 10000, limited=true» соответствует этапу
  350; закрепить факт в подсказке. PRD с
  ревью по схеме моделей. — `done`
- 371.2 Реализация: сторожа на тексты описаний принимаются только красными;
  изменённые инструменты вызвать вживую на стенде и приложить ответ (код и тело). — `done`
- 371.3 Аудит diff, Spark + сильное ревью committed diff, полный прогон,
  AssumptionLog, выпуск с зелёным CI. — `done`

  Итог 09.10.2026: подсказки KI-43/46/58/20 в tools/list через генератор
  `enhance_raw_clause_descriptions` (без дублирования списков полей), 5 сторожей
  `tests/test_stage371_tool_description_hints.py` с негативными утверждениями
  против экспортированного tools/list, live-проверка на devtr6 (36 raw + 2
  Report AI, HTTP 200), 3724 passed, CI и Deploy Prod зелёные, на проде.
  Strong gate закрыт Spark + Astra + Kimi-review (Claude Opus недоступен,
  infra-отказ — зафиксировано в AssumptionLog). Коммиты: `e05b571` (PRD),
  `2cbc8bb`, `41701fd`, `0ec679d`, `f66ad5d`.

## Этап 370. Исследование 09.10: аудит воронки Report AI и KI workaround/acknowledged — `done`

Источник: супервизор по свежим прод-метрикам и read-only аудит KI (срез
09.10, `workspace/2026-10-09/mcp-metrics-raw-2.txt`).

Итоги исследования воронки (7d и 45h после деплоя этапа 369):

- Экспорт: все 6 ошибок `start_report_export` за 7д — VM-коды одного сеанса
  07.10 (RUN_RATE_LIMITED ×4, REPORT_NOT_ALLOWED_FOR_REST ×2, CONSTRUCTOR_BUSY ×1),
  семантика задокументирована (KI-45, `retry_after_seconds` в описании тулов).
  Действие не требуется, этап не заводим.
- Воронка за 45ч после деплоя этапа 369: ready_to_save 6 → saved 6 (100%),
  abandoned_wait 0. Все 14 abandoned_wait за 7д — до деплоя фикса. Дыра
  «агент не дождался и не сохранил» закрыта; контрольная точка по saved
  остаётся на ~15.10 (объём заданий мал: ~3/сутки).
- long_queued_polls = 0 — Ветменеджер считает задания быстро, сторона ВМ
  в abandoned_wait не виновата; причина была наша (до этапа 369).

Аудит KI (41 шт. со статусами workaround_available/acknowledged) — кандидаты:

- Поднять в этапы (наши): KI-46 (19 репортов, filter/sort на несуществующее
  поле — сид-воркараунд, возможно можно диагностику/подсказку полей);
  KI-20 (read-only аналитика после ready_to_save, 2); KI-57 (из
  needs_confirmation нельзя отклонить кандидата, 2); KI-35 (кандидат дедупа
  не совпадает с распознанным, 2); KI-61 (exact-поиск фамилии пуст, 1);
  KI-43 (однодневный create_date пуст, 1); KI-37 (revenue_summary технические
  строки, 1); KI-58 (SQL-ошибка отчёта по комбинациям, 1 — уточнить сторону).
- Проверить на закрытие этапами 352–369: KI-19 (4), KI-67 (4), KI-28 (2).
- VM-side уже переданы Сироте 08.10: KI-70/71/72/73 (+45), новых этапов нет.
- Оставить как есть (сид-воркараунды by design): KI-1..6, 22, 44, 47, 63, 11.

- 370.1 По каждому кандидату: воспроизвести на devtr6, определить сторону и
  оформить этап по воркфлоу (PRD → Spark → Astra+Opus гейты) или отклонить с
  обоснованием. — `done`

  Вердикты devtr6 09.10 (код `5870b08`, job 312–322, сильный гейт Spark+Astra+Kimi):
  - KI-46 — закрывается подсказкой этапа 371 (в проде): отказ локальный с
    читаемым allowed-листом, tools/list ведёт к нему до вызова. → fixed.
  - KI-20 — открыта, **VM-side**: до save `/data` отвечает 409 INVALID_TRANSITION;
    read-only строки после ready_to_save требуют upstream-пути (в фидбек Сироте).
  - KI-35 — **VM-side**: кандидат дедупа с годом 2026 при распознанном периоде
    2025 (score 0.75); расследовать период/заголовок кандидата в ВМ (к Сироте).
  - KI-57 — закрыта этапом 350: reject перевёл needs_confirmation → queued →
    ready_to_save, POST 200, охват подтверждён. → fixed.
  - KI-61 — закрывается подсказкой этапа 371 (в проде): mcp_hint про stem есть,
    stem-поиск находит запись. → fixed.
  - KI-43 — fixed этапом 293: однодневный диапазон вернул счета только дня
    (100 на странице, totalCount 670).
  - KI-37 — закрыта описанием инструмента: received vs invoiced документированы,
    расхождение на дне с платежами объяснено. → fixed.
  - KI-58 — не воспроизводится (3 job до ready_to_save без SQL-отказа), оставить
    workaround с прод-контролем; при повторе — VM-side генерация.

  Новые этапы не заведены: наши закрыты (293/350/371), VM-side уходит в фидбек
  Сироте (KI-20, KI-35 — дополнение к #129/#130).
  Вердикты devtr6 09.10.2026 (коды и очищенные ответы — в AssumptionLog):
  - KI-46 — закрывается подсказкой этапа 371 после выпуска: filter/sort отвергаются локально с читаемым allowed-листом; `tools/list` ведёт к нему до вызова.
  - KI-20 — открыта, VM-side: у `ready_to_save` есть `next_action=save_report`, но `/data` до save отвечает 409 `INVALID_TRANSITION`; этапы 350/371 объясняют ограничение, read-only строки требуют upstream-пути.
  - KI-35 — VM-side: для распознанного периода 2025 показан кандидат с 2026 в заголовке (score 0.75); проверить период самого отчёта и отсечение/название кандидата в ВМ.
  - KI-57 — закрыта этапом 350: `reject_report_ai_job_candidate` доступен, POST 200 перевёл `needs_confirmation` в `queued`, тот же job дошёл до `ready_to_save`.
  - KI-61 — закрывается подсказкой этапа 371 после выпуска: изменённое написание фамилии дало пусто и `mcp_hint` про stem; поиск по stem нашёл исходную запись.
  - KI-43 — fixed этапом 293: однодневный `get_invoices` вернул счета только указанного дня (100 на первой странице, totalCount 670).
  - KI-37 — закрыта описанием инструмента: `received` включает платёжные, в том числе технические, строки; `invoiced` считает исполненные счета; на дне с платежами 2 строки против 1 и разные итоги.
  - KI-58 — не воспроизводится, нужен прод-контроль: три запроса состава комбинаций дошли до `ready_to_save` без SQL-отказа, `get_good_combination` вернул 2 позиции; при повторе SQL-ошибки исследовать VM-side генерацию, подсказка 371 даёт обход для одной комбинации.
- 370.2 Переехало в этап 372 (подтверждение закрытости KI-19/67/28, этап 372 done). — `done`
- 370.3 Переехало в этап 371 (подсказки в описаниях тулов, этап 371 done). — `done`

## Этап 369. Report AI доводит задание до сохранения: wait, next_action и учёт попыток save — `done`

Источник: product dashboard 07.10.2026 и разбор прод-метрик (лог супервизора
`logs/mcp/2026-10-07-report-ai-saved-zero-analysis.md`). За 30 дней в
`ready_to_save` вошло ~87 заданий, сохранено **0**; в `needs_confirmation` вошло
26, через confirm вышло 1; 63 задания брошены на ожидании. Метрики проверены,
дефекта нет: три независимых счётчика согласуются. Две стены: агент бросает
poll-цикл до терминала и не вызывает confirm/reject/save на последнем шаге.
Дедуп-политика Ветменеджера уже менялась 18.09.2026 (Д. Сирота, коммит
vetmanager-extjs `46957e7227`, на проде с 0.545): кандидат с другими фильтрами
(`SqlFingerprint::filterValues`), другой временной детализацией (день/месяц)
или другим типом/периодом отбрасывается до показа; авто-матч требует
score ≥ 0.85 и совпадения всех четырёх измерений; приватные отчёты чужих
пользователей в кандидаты не попадают; добавлен `reject`. Порог показа —
score ≥ 0.6, и `unknown` по фильтрам/grain (нет SQL у одной из сторон) кандидата
не отбрасывает. То есть сегодняшний `needs_confirmation` — это близкий кандидат
над порогом, которого надо осознанно подтвердить или отклонить, а не мусорное
совпадение. Этап меняет только MCP-сторону: контракт Ветменеджера,
dedup-политика и права не переоткрываются.

- 369.1 Server-side ожидание терминала: `create_report_ai_job`/`get_report_ai_job`
  с bounded wait (таймаут, без авто-повтора записи) возвращают конечный статус
  за один вызов; красные сторожа на границы таймаута и отсутствие дубля записи. — `done`
- 369.2 Runtime-ответ `get_report_ai_job` при `needs_confirmation`/`ready_to_save`
  содержит явный `next_action` с готовым вызовом confirm/reject/save; ошибка save
  при неподтверждённом кандидате сама называет оба инструмента, не полагаясь на
  known-issue lookup. Отдельно и явно в описаниях инструментов: превью
  (`preview_summary`, `preview_example_row`) — это только образец для решения о
  запуске полноценного отчёта, а не живые данные; отвечать пользователю по превью
  нельзя, реальные строки читаются через `get_report_ai_job_data` после
  save/confirm. — `done`
- 369.3 Учёт попыток: `report_ai_save_attempts_total{outcome}` или stage-метка в
  terminal outcome; красный сторож на новые series без high-cardinality labels;
  критерий на проде после выпуска: saved > 0, доля ready_to_save→saved растёт. — `done`

## Этап 368. Числовые результаты Report AI не должны маскироваться как телефоны — `done`

Источник: feedback report `#122` от 05.10.2026, свежий product dashboard. В
`get_report_ai_job_data` числовые количества Report AI были замаскированы как
телефонные данные. Это нельзя чинить общим ослаблением маски: этап 361 обязан
сохранять защиту явно обозначенных телефонов и не должен снова портить
клинические числовые ряды.

- 368.1 Воспроизвести на безопасном fixture/devtr6 и проследить точный output
  path job data; сверить с корпусом этапов 330 и 361, PRD и review. — `done`
- 368.2 Красные сторожа: числовые показатели и количества остаются читаемы;
  явно обозначенные телефоны скрываются во всех затронутых путях; исправить
  только подтверждённую границу классификации. — `done`
- 368.3 Полный suite, privacy-аудит, review, выпуск с зелёным CI и
  production-проверка без переноса содержимого отчётов в логи. — `done`

## Этап 367. Средний чек должен сообщать проверяемую полноту расчёта — `done`

Источник: feedback report `#121` от 05.10.2026, свежий product dashboard.
Пользователь получил средний чек за шесть месяцев, рассчитанный только по
одному счёту. Этап 363 снял подтверждённый предел глубокой пагинации, но этот
сигнал не доказывает ни регрессию, ни правильность текущего фильтра/агрегации.
До воспроизведения нельзя объявлять итог достоверным или расширять нагрузку на
production.

- 367.1 Воспроизвести на devtr6 с известной многосчётной выборкой; сверить
  фактические фильтры, cursor/keyset-обход и знаменатель с текущим контрактом
  Vetmanager после сверки удалённого HEAD без записи в чужой репозиторий; PRD и review. — `done`
- 367.2 Красные сторожа: несколько счетов в периоде дают полный count и
  Decimal-итог по подтверждённой формуле текущего контракта;
  неполный/неоднозначный upstream-ответ не выдаётся за корректный средний чек.
  Исправить только подтверждённый MCP-дефект. — `done`
- 367.3 Полный suite, audit, review и выпуск с зелёными CI/Deploy Prod
  без прямого обращения к production. — `done`

## Этап 379. Дыры наблюдаемости: промпты и предупреждение об истечении токена — `done`

Источник: аудит наблюдаемости супервизором 10.10.2026 (инвентарь 55 series на
проде + сверка с кодом). Две фичи выпущены «пассивными» — как guidance до
этапа 373: (1) промпты (`welcome_first_session` 375/377, рекомендации отчётов)
не имеют ни одной метрики — факт использования welcome-сценария неизмерим,
контрольная точка 15–17.10 по когорте первых сеансов не ответит «звали ли
промпт вообще»; (2) предупреждение об истечении токена (376,
`token_expiry_notice.py`) не считает выдачу — не видно, сколько клиник
получили предупреждение до отвала доступа. Из аудита известное покрыто:
known-issue подсказки (`known_issue_lookups_total` tool/outcome/error kind),
пустое превью (373), первый сеанс (374), placeholder-отказы, auth, пресеты
токенов. Ограничение класса (не дефект этапа): in-process счётчики обнуляются
при каждом деплое — для окон >24ч используются DB-витрины; зафиксировать факт
в PRD, отдельной системы не строить.

- 379.1 PRD: (a) счётчик `prompts/list` и `prompts/get` по имени промпта —
  allowlist зарегистрированных имён (low-cardinality сторож обязателен, имя
  только из реестра `prompts.py`, иначе `other`); (b) счётчик выдачи
  предупреждения 376 `vetmanager_token_expiry_notice_issued_total{threshold}`
  (14d/7d/1d; учитывать и пропуск по deadline/claim — outcome-метка), без ПД;
  (c) таблица аудита всех agent-facing подсказок с их метрикой — класс
  «пассивная подсказка без наблюдаемости» закрывается системно, новые
  подсказки без метрики не принимаются. PRD с ревью по схеме моделей. — `done` (PRD reviewed: Spark+Astra [], Kimi approved)
- 379.2 Реализация: сторожа принимаются только красными (в т.ч. на отсутствие
  high-cardinality labels); live-проверка на devtr6: prompts/get welcome →
  рост счётчика, выдача notice под токеном близкого срока → рост по threshold;
  фрагмент /metrics приложить. — `done`
- 379.3 Аудит diff, сильное ревью committed diff, полный прогон, AssumptionLog,
  выпуск с зелёным CI; после выпуска сверить рост series на проде. — `done`

## Этап 378. report_problem: контракт `source` должен быть виден агенту до вызова — `done`

Источник: репорт #132 (10.10.2026, account 6, low/contract). Агент передал
`source='agent'` и получил отказ «Invalid feedback source.»: описание
инструмента (`tools/feedback.py`) не перечисляет допустимые значения, а сервис
принимает только `model` и `human` (`agent_feedback_service.py`,
`create_feedback_report`). Агент гадает значение по смыслу — и теряет репорт,
который сам же хотел оформить.

- 378.1 PRD: (a) описание инструмента перечисляет допустимые значения `source`
  (`model` — проблема, обнаруженная агентом, значение по умолчанию; `human` —
  жалоба человека); (b) текст отказа называет допустимые значения, а не только
  факт отказа; (c) решить и обосновать: принимать ли `agent` как алиас `model`
  (снижает потери репортов ценой скрытого синонима) или жёстко документировать
  enum. PRD с ревью по схеме моделей. — `done`

  PRD `PRD/этап-378-report-problem-source-контракт.md`: выбран вариант (б) —
  узкий входной алиас `agent` → сохраняется `model` + канонический enum в
  фактическом описании `tools/list` (оно заменяется из `tool_descriptions.py`,
  а не остаётся docstring — ключевой проверенный факт) и в тексте отказа.
  Сильный гейт: Spark (candidate-only) + Astra `findings=[]` + Kimi-review
  approved.
- 378.2 Реализация: сторожа принимаются только красными (недопустимый source —
  отказ с перечнем значений; валидные `model`/`human` проходят; алиас, если
  принят, сохраняется как `model`); live-проверка на devtr6 с телом ответа. — `done`
- 378.3 Аудит diff, сильное ревью committed diff, полный прогон, AssumptionLog,
  выпуск с зелёным CI; после выпуска `resolve-report` #132 к закрывшей KI. — `done`

## Этап 377. Welcome-маршруты под права токена — `done`

Источник: решение владельца 10.10.2026. Запуск Report AI требует `report_ai.write`
(этап 269: читающее по имени, но запускающее по сути — тоже запись) и доступен
не всем группам; блок первого сеанса в `instructions` (этап 374) и промпт
`welcome_first_session` (этап 375) ведут к Report AI молча. Агент узкой группы
(например «Регистратура») упирается в отказ посреди первого сеанса — худший
вариант первого впечатления именно у ограниченных клиник.

- 377.1 PRD: варианты welcome-маршрута по наборам прав. Минимум два: без
  `report_ai.write` — маршрут заканчивается исследованием реальных данных
  доступными read-инструментами и честным объяснением человеку, какой уровень
  доступа нужен для отчёта (подсказка называет дающие группы, узкие раньше
  широких — модель доступа, правило 7); полный набор — маршрут этапа 375.
  Учесть: `instructions` статичны для всех подключений, `tools/list` уже
  фильтруется теми же правами (правило 6); решить, где живёт ветвление
  (промпт с самопроверкой каталога / отдельные промпты под права / динамика),
  не описывая состав групп вторым списком (правило 4). PRD с ревью по схеме
  моделей. — `done`
- 377.2 Реализация: сторожа на ветвление по правам принимаются только красными;
  live-проверка на devtr6 токенами с разными наборами прав. — `done`
- 377.3 Аудит diff, сильное ревью committed diff, полный прогон, AssumptionLog,
  выпуск с зелёным CI. — `done`

## Этап 376. Проактивное предупреждение об истечении токена в ответах тулов — `done`

Источник: продуктовый разбор 09.10.2026 (W3). События `token_expiry_warning_7d/14d/1d`
пишутся только в нашу телеметрию (35 за 30д) — клиника узнаёт об истечении токена,
когда доступ уже отвалился; dead_30d = 18 аккаунтов, на момент разбора 3 токена
истекают в ближайшие 7 дней.

- 376.1 PRD: при приближении срока (14/7/1 день) прикладывать к ответам тулов
  предупреждение — агент сообщает человеку «токен истекает через N дней, продлите
  в кабинете»; частота (не чаще раза в сутки на токен), текст без секретов и без
  ссылок с токенами. PRD с ревью по схеме моделей. — `done`
- 376.2 Реализация: сторожа принимаются только красными; live-проверка на devtr6
  с токеном близкого срока — способ получить такой токен (короткоживущий токен
  или правка expiry в dev-БД) зафиксировать в PRD до реализации. — `done`
- 376.3 Аудит diff, сильное ревью committed diff, полный прогон, AssumptionLog,
  выпуск с зелёным CI. — `done`

## Этап 375. Промпт welcome_first_session — сценарий первого сеанса клиники — `done`

Источник: продуктовый разбор 09.10.2026 (W2). Существующие промпты (`prompts.py`) —
отдельные рецепты; маршрута первого сеанса с объяснениями для человека нет.

- 375.1 PRD: MCP-промпт `welcome_first_session` — готовые 15 минут: порядок вызовов
  (простое чтение → показ человеку реальных данных его клиники → первый отчёт
  Report AI, доведённый до сохранения), где объяснить человеку разницу «превью vs
  живые данные», «вау-момент» — один реальный отчёт за сеанс; связка с подсказками
  этапов 369/371/373. PRD с ревью по схеме моделей. — `done`
- 375.2 Реализация: сторожа на состав промпта принимаются только красными;
  live-проверка prompts/list и prompts/get на devtr6; после выпуска промпта
  добавить указатель на него в блок первого сеанса в `instructions`
  (создан этапом 374) — иначе указатель не добавит никто. — `done`
- 375.3 Аудит diff, сильное ревью committed diff, полный прогон, AssumptionLog,
  выпуск с зелёным CI. — `done`

## Этап 384. Ретюнинг прода под 4 CPU / 8 ГБ: лимиты контейнеров, Postgres, uvloop — `done`

Источник: апгрейд прода 13.10.2026; проверка супервизора после ребута — все
контейнеры healthy, healthz 200, up=1, 227 вызовов за 3ч, ошибок в логах нет,
CI+Deploy зелёные. Текущие лимиты сочтены под старое железо: mcp 1 cpu/512M,
postgres 1 cpu/512M с shared_buffers=128MB и effective_cache_size=256MB
(БД 120 МБ), grafana 0.5/256M (занято 74% — первый кандидат на OOM),
prometheus 0.5/384M при растущем числе series (60+). Суммарно занято ~2 CPU и
~1,7 ГБ из 4/7,8. uvicorn 0.42.0 без extras `standard` — работает на чистом
asyncio без uvloop/httptools.

- 384.1 PRD: новые лимиты (итог: см. `PRD/этап-384-ретюнинг-прода-4cpu-8gb.md`:
  mcp 3 cpu/2G, grafana 0.5 cpu/512M, postgres shared_buffers 256MB /
  effective_cache_size 512MB / work_mem 4MB, prometheus 0.5 cpu/768M);
  лимиты mcp сверить с
  будущими 3 воркерами этапа 385, чтобы не тюнить дважды; `uvicorn[standard]`
  (uvloop, httptools) — сверить совместимость с `ws="websockets-sansio"` и
  кастомным `_DrainingUvicornServer`; риски рестарта и откат. PRD с ревью по
  схеме моделей. — `done` (13.10.2026; см. AssumptionLog, этап 384.1)
- 384.2 Реализация: конфиг + сторожа (образ и конфиг собираются, uvloop активен
  в логе старта или зафиксирован отказ от него); live-проверка на devtr6. — `done`
  (13.10.2026; см. AssumptionLog, этап 384.2; выпуск production — 384.3)
- 384.3 Аудит, сильное ревью, полный прогон, AssumptionLog, выпуск с зелёным
  CI; деплой = рестарт контейнеров, санкционированный шаг; после — контроль
  памяти/CPU и латентности на проде. — `done` (14.10.2026; release
  `c776e6312a319a1fa5924360921d20c033a8e237`; см. AssumptionLog, этап 384.3)

## Этап 383. Коды отказов Report AI: unknown должен распадаться на классы — `done`

Источник: разбор failed-заданий 12.10.2026 (381, супервизор). За 30д 9 отказов
записаны как `unknown`: сверка с исходниками ВМ (vetmanager-extjs master,
release 0.549) показала, что все 16 семантических кодов (`JobException` +
`ReportController`: VALIDATION_ERROR, FORBIDDEN, NOT_FOUND, INTENT_REJECTED,
SANITIZER_REJECTED, LLM_UNAVAILABLE, QUEUE_TIMEOUT, PREVIEW_FAILED, SAVE_FAILED,
INVALID_TRANSITION, REPORT_NOT_ALLOWED_FOR_REST, CONSTRUCTOR_BUSY,
RUN_RATE_LIMITED, FILE_*) уже в `REPORT_AI_OBSERVED_CODES` — новых кодов нет.
`unknown` = ответы ВМ без структурированного `data.error_code` (HTTP 4xx/5xx
инфра-уровня) или пустой код (`vetmanager_client.py` пробрасывает
`error_code=None`). Сейчас они сливаются в один непонятный класс, а событие
`report_ai_outcome_code` в логе не несёт account_id/job_id — ретроспектива по
конкретному отказу невозможна. Подтипы PREVIEW_FAILED (у ВМ есть
SqlErrorClassifier: UNKNOWN_COLUMN/UNKNOWN_TABLE/SYNTAX/OTHER и
ERROR_KIND_LLM_UNAVAILABLE) запрошены у ВМ отдельным полем — VM-side, ждать в
этом этапе нечего.

- 383.1 PRD: (a) расщепить `unknown` на bounded-классы по наблюдаемым фактам
  (например `no_code_http_5xx`, `no_code_http_4xx`, `no_code_no_status`) —
  классы из нашего `status_code`, а не из текста ВМ; low-cardinality сторож;
  (b) в лог-событие `report_ai_outcome_code` добавить account_id и job_id
  (числа, без ПД) при наличии; (c) сверка словаря с кодом ВМ — зафиксировать в
  PRD процедуру: при появлении у ВМ нового кода он виден как
  `unlisted_code_seen` (счётчик), а не тонет в unknown. PRD с ревью по схеме
  моделей. — `done` (14.10.2026; см. PRD и AssumptionLog, этап 383.1)
- 383.2 Реализация: сторожа только красными (ответ ВМ 500 без тела → класс
  `no_code_http_5xx`; код вне словаря → `unlisted_code_seen` + не терять
  факт); live-проверка на devtr6 не требует слома ВМ — достаточно
  контрактных тестов, живую строку лога с account_id/job_id приложить. — `done`
- 383.3 Аудит diff, сильное ревью, полный прогон, AssumptionLog, выпуск с
  зелёным CI. — `done` (14.10.2026; CI-добивка `1b3f49a`: тест 383 требовал
  WEB_SESSION_SECRET, который локальный Compose передавал, а CI нет;
  fast/default зелёные, postgres job зелёный после rerun (ECR 429 — внешний
  лимит); Deploy Prod success, 3 слота healthy, healthz/external 200,
  OOMKilled=false; пост-деплой проверку прода выполнил супервизор)

## Этап 382. Контрольная точка метрик 15–17.10: вердикт по пассивным выпускам 373–379 — `done`

Источник: план супервизора 10–12.10.2026. Выпуски 373 (empty preview guidance),
374 (first session, cutoff `2026-10-09T21:46:25Z`), 376 (token expiry notice) и
379 (prompt metrics, notice counters) работают пассивно. К 15–17.10 когорта
первых сеансов переживёт 7-дневное окно от cutoff, накопятся исходы
`empty_preview_guidance` и статистика вызовов промптов — гипотезы этапов
становятся проверяемыми данными, а не ожиданиями.

- 382.1 Срез фактов: gauge `vetmanager_first_session_*` (когорта появилась,
  какая доля дошла до первого успешного тула и сохранённого отчёта),
  `vetmanager_report_ai_empty_preview_guidance_outcomes_total` (какие исходы
  реальны), `vetmanager_prompt_requests_total` (зовут ли welcome_first_session
  и рекомендации отчётов), `vetmanager_token_expiry_notice_issued_total` против
  `_skipped_total` (доходят ли предупреждения). In-process ряды короче окна —
  сопоставить с DB-витринами (`scripts/product_metrics_report.py`). — `done`
  (15.10.2026, супервизор: факты в private-agent-workspace logs/mcp/2026-10-15-stage-382-metrics-review.md)
- 382.2 Вердикт по каждому выпуску (подтверждён / не подтверждён / данных мало)
  и решение: нужна ли активная диагностика пустого превью (следующий шаг после
  373, записан под этапом 373) или тема закрывается. Итог в AssumptionLog,
  статус Владимиру. — `done` (15.10.2026: 375 не подтверждён — prompts/get 0
  за 7д, рабочий канал instructions 374; 374 — окно когорты доходит ~16.10,
  пересмотр 17.10; 373 — событий 0 после cutover, серии живы; 376 — работает,
  1 выдача на 1855 пропусков; тема активной диагностики пустого превью —
  закрыта до появления событий. Перекос трафика на mcp-1 и ECR 429 вынесены
  в замечания)

## Этап 380. get_medical_cards_by_date: фильтры по персоналу — `done`

Источник: репорт #134 (12.10.2026, account 42, medium/missing_tool). Аудит
одного врача за период потребовал выгрузить 40+ страниц всех медкарт и
фильтровать `doctor_id` локально; общий поиск карт требует `pet_id` и не даёт
документированного маршрута «врач + период» по всем пациентам. Проверка
супервизором 12.10: API Ветменеджера поддерживает фильтры `doctor_id` и
`creator_id` по MedicalCards (оба поля в `FILTER_FIELDS_BY_ENTITY`,
`filters.py`) — инструмент их не пробрасывает. Не VM-side, делаем у себя.

- 380.1 PRD: опциональные параметры `doctor_id` и `creator_id` в
  `get_medical_cards_by_date` с документированной семантикой (doctor_id —
  лечащий врач карты, creator_id — автор записи; сочетаются с date/period и
  clinic_id); обновить описание в `tool_descriptions.py`; сверить покрытие со
  смежным `get_medical_cards` (принимает произвольный filter — описать, когда
  какой маршрут). PRD с ревью по схеме моделей. — `done` (PRD reviewed: Spark/Terra не выполнены — лимит аккаунта codex 12.10; Kimi approved, сверка фактов личная)
- 380.2 Реализация: сторожа только красными; live-проверка на devtr6 — запрос
  с doctor_id возвращает только карты этого врача, код и тело ответа приложить
  в AssumptionLog. — `done`
- 380.3 Аудит diff, сильное ревью committed diff, полный прогон, AssumptionLog,
  выпуск с зелёным CI; после выпуска отметить репорт #134 как fixed с
  привязкой к этапу. — `done`

## Этап 385. Утилизация 4 ядер: multi-worker MCP (3 воркера) и судьба in-process метрик — `done`

Источник: апгрейд прода 13.10.2026 (2→4 ядра, ~4→8 ГБ) и аудит супервизора.
**Решение владельца 13.10.2026: multi-worker делаем, 3 воркера** — вариант
«осознанный отказ» закрыт. Сервис — один uvicorn-процесс (`server.py`:205,
`uvicorn.Config` без workers): сколько бы ядер ни было, задействуется одно.
Главный блокер — in-process витрина `service_metrics.py`: при 3 воркерах
счётчики распадаются (каждый воркер отдаёт свой /metrics), плюс процессные
кэши lifecycle-наблюдений report_ai (`_REPORT_AI_LIFECYCLE_OBSERVATIONS`,
`..._FINALIZED_OBSERVATIONS`) и lock'и теряют смысл. Возможные пути общей
метрики: prometheus multiprocess mode, перенос счётчиков в Redis (уже в
контуре) или в Postgres.

- 385.1 Исследование и PRD: инвентарь всего процессного состояния (метрики,
  кэши, claims, pending-наблюдения, breaker-состояние), какие из них обязаны
  быть общими при 3 воркерах; выбор способа общей метрики; схема запуска
  (workers=3 в uvicorn или 3 реплики за балансировщиком — учесть drain и
  zero-downtime деплой, `_DrainingUvicornServer`); лимиты памяти на воркер
  сверить с этапом 384. PRD с ревью по схеме моделей. — `done`
  (14.10.2026; см. AssumptionLog, этап 385.1)
- 385.2 Реализация по PRD: сторожа красными на единый /metrics при 3 воркерах
  и на отсутствие потери notice/claim; live-проверка на devtr6 с тремя
  воркерами. — `done` (14.10.2026; кодовый SHA `ee7ded7`:
  a1–a3, b и c1 закрыты ранее;
  a4 — изолированный cutover на три slot и откат точного pre-385 image
  проверены с health/metrics/tools/list/SSE/export; прежняя session после
  отката дала 404, re-initialize и GET SSE — 200. При испытании исправлено
  столкновение PID 1 в общем томе логов, сторож показан красным. Для c2
  проверен полный каталог shared counter/latency, живые bearer/Report AI
  и export серии; c2c — mock редких событий и полный каталог семейств;
  c3 — Redis outage 503→200 и равный count/sum/max/cache на трёх slot;
  c4 — полный HELP/TYPE каталог и target `up=1`. В ходе 5 живые c2a
  guard/rate-limit дали общие +2/+1 на трёх slot, c2b безопасный export
  outcome дал один `poll|success` после двух вызовов. Для d общий Redis lease,
  snapshot и alert claim проверены на трёх slot, включая смену владельца и
  одно предупреждение; account-age заменён на avg/p95 без account_id.
  Для e общие lifecycle transitions/terminal, guidance issue/outcome,
  export poll outcome и expiry/eviction финализация проверены сторожами;
  terminal `saved` на devtr6 дал +1 на трёх slot. В ходе 6 добавлены общие
  reject pending, queue observation вне poll, guidance `recreated` и возраст
  ожидания export при смене slot; красные сторожа и фокусный набор зелёные.
  Для f PG claim notice и first-session, account lock, Redis limiter outage
  и PG cache/write barrier проверены конкурентными сторожами; живой devtr6
  create Report AI на одном slot и read на другом дали 200/200 и закрытый
  барьер, Redis outage отказал на всех трёх slot. Для g изолированные 200
  вызовов дали 200 успешных ответов, OOM=0, общий счётчик +200 и ресурсный
  gate ниже 70% 2 GiB. В ходе 7 живые devtr6 reject/guidance, конкурентный
  save соединения, first-session, stale GET через другой slot и рестарт
  изолированной PG после upstream write подтверждены. Три slot при half-open
  дали суммарно три upstream-пробы и 12 отказов; задержка Redis observation
  закрыта красным сторожем и переносом за event loop, разрешённый guidance
  удаляется из account index. Повтор 200 вызовов на исправленном image:
  200 HTTP 200, общая метрика +200, OOM=0, память ниже 70% 2 GiB.
  Полный mock и real suite — exit 0; committed Spark, Astra и Sol xhigh
  проверены, валидные сильные verdict `findings=[]`, critical/high нет.
  Подробные коды, красные сторожа и evidence — в AssumptionLog;
  production не трогали.)
- 385.3 Аудит, сильное ревью, полный прогон, AssumptionLog, выпуск с зелёным
  CI; после выпуска сверка утилизации ядер на проде. — `done`
  (14.10.2026: после исправления deploy-пути SHA `dca5a8f` выпущен на три
  healthy slot; Tests и Deploy Prod зелёные, сверка production и история
  предыдущего отката в AssumptionLog.)

## Этап 386. Наблюдаемость потерянной MCP-сессии и восстановление клиента — `done`

Источник: наблюдение супервизора 14.10.2026 — один клиент повторяет `POST /mcp`
с ответом 404 без повторного initialize. Текущий `record_http_request` охватывает
custom web routes, а не ответы FastMCP `/mcp`; доля `session-not-found` 404
в `/metrics` не видна. Серия 400 и `missing_authorization` от другого IP
не похожа на health-check: Docker проверяет `GET /healthz`.

- 386.1 Различить причины 404/400 на `/mcp` безопасными bounded метками,
  проверить поведение клиента после потери сессии и добавить восстановление
  через re-initialize или явную подсказку без session ID/IP в метриках. PRD,
  красные сторожа и живой изолированный тест перед реализацией. — `done`

## Этап 387. Описания и тексты инструментов: пакет правок по аудиту 14.10 — `done`

Источник: внешний аудит MCP от 14.10.2026 (`vetmanager_mcp_full_report.md`,
находки F4/F20/R8/R9/R10) и сверка супервизора 15.10.2026.

- 387.1 PRD пакета: `get_medical_cards_by_client_id` и `get_medical_cards_by_date`
  перестают отсылать к `get_medical_cards` «для общего поиска» (pet_id там
  обязателен, tool_descriptions.py:784-799); `get_debtors` явно разводит два
  определения долга — отрицательный баланс клиента против неоплаченных
  исполненных счетов (client.py:460, второе — через Report AI); справка
  Report AI — сроки по замеру 6–10 с вместо «1–3 мин / 60–90 с / 4 мин 43 с»
  и свежая дата (artifacts/report-ai-prompt-helper-short-mcp-2026-06-15.md);
  docstring `create_medical_card` не обещает pet_id, которого нет в сигнатуре
  (medical_card.py:438); guidance про относительный `csv_export_url` и рабочий
  путь выгрузки через `get_report_export_download` (report_ai.py:2259-2269).
  Сторож-текстов красным до правок. — `done`
- 387.2 Реализация пакета, фокусные тесты, выпуск с зелёным CI. — `done`

## Этап 388. get_timesheets: диапазон дат и порядок по умолчанию — `done`

Источник: аудит F3. Сейчас только одиночный `date` (operations.py:151-157),
порядок определяет апстрим и отдаёт старые записи первыми; диапазон возможен
только через сырой `filter` по `begin_datetime`/`end_datetime`.

- 388.1 PRD: параметры `date_from`/`date_to` поверх существующего `filter`,
  дефолтная сортировка от новых к старым, обратная совместимость `date`;
  красный сторож на дефолтный порядок. — `done`
- 388.2 Реализация, живой вызов на стенде, выпуск. — `done`

## Этап 389. get_inactive_pets: продолжение выборки (offset/курсор) — `done`

Источник: аудит F9. `truncated`/`truncation_reason` есть, но продолжить
выборку невозможно — ни `offset`, ни курсора (pet.py:329-333).

- 389.1 PRD: способ продолжения (offset или курсор) с честным `has_more`;
  красный сторож. — `done`
- 389.2 Реализация, живой вызов, выпуск. — `done`

## Этап 390. get_doctor_free_slots: информативный отказ и запасной режим — `done` (15.10.2026; код `c238ab6`)

Источник: аудит F2 + факт из vetmanager-extjs (master 6fbabdc452):
дискриминатор рабочего времени — `timesheet_types.is_working_hours`
(AllowedAdmission.php:90), `attach_timesheet_type` уже используется
(schedule.py:146-153). У тенантов с записями `type=0` (в справочнике его нет)
все строки выпадают из рабочего времени и инструмент отказывает
(schedule.py:189-193) без объяснения и обхода.

- 390.1 PRD: ошибка называет найденные `type`/`title` и причину отказа;
  запасной режим с явным правилом (параметр вида `work_title` или
  treat-all-as-working с предупреждением о завышении слотов); красные
  сторожа на обе ветки. — `done`
- 390.2 Реализация, живой вызов на стенде, выпуск. — `done`

## Этап 391. get_pet_profile: разбор JSON поля diagnos — `done` (15.10.2026; код `f2771d1`)

Источник: фидбек #136 → KI 81 (14.10.2026, account 51). Агрегат `diagnoses`
пуст, а `unresolved_diagnosis_ids` содержит сырые JSON-строки, хотя
`diagnos_text`/`diagnos_type_text` заполнены; поле `diagnos` — JSON-массив
объектов `{id, type}`.

- 391.1 PRD: разбор массива diagnos, отдельные id и типы в ответе; красный
  сторож на реальную форму значения. — `done` (15.10.2026)
- 391.2 Реализация, живой вызов на стенде, выпуск. — `done` (15.10.2026; код `f2771d1`)

## Этап 392. Деперсонализация: ложное срабатывание эвристики имён («Без ФИО») — `done` (15.10.2026; код `2d8a827`)

Источник: фидбек #137 → KI 82 (14.10.2026, account 7, human). Фраза
«Без ФИО, телефонов и других персональных данных» в echo `intent_text`
превратилась в «[redacted-name]О, телефонов…» — эвристика приняла «Без» +
«ФИ…» за имя и заменила часть токена. Правило репозитория: формы
перечисляются явно, после правки словаря прогоняется матрица личных и
не-личных значений.

- 392.1 PRD: исключения служебных слов и капс-аббревиатур (Без, ФИО, ИП, ООО
  и т.п.) из эвристики имён, запрет частичной замены токена; красная матрица
  до правок. — `done` (15.10.2026)
- 392.2 Реализация, матрица зелёная, выпуск. — `done` (15.10.2026; код `2d8a827`)

## Этап 393. Report AI: классификаторы отказов, волна 2 (KI 58/59/60) — `done`

Источник: triage 15.10.2026. KI 58/59 не достижимы конфигом: рантайм режет
сырой текст PREVIEW_FAILED (report_ai.py, `_annotate_report_ai_workarounds`),
поэтому нужны кодовые классификаторы по образцу
`_looks_like_goods_good_id_preview_failure` (report_ai.py:948-955).

- 393.1 PRD: классификатор SQL-бага состава комбинаций (маркер `good_tag` +
  синтаксическая ошибка, KI 58); классификатор HTTP 500 чтения строк
  сохранённого job для `get_report_ai_job_data` (KI 60); оговорка о колонке
  «Текущий остаток на складе» (сумма по всем складам базы, игнорирует фильтр
  клиники, KI 59) в описании инструмента и prompt-helper. Красные сторожа
  на сырой текст отказа. — `done` (15.10.2026)
- 393.2 Реализация, выпуск. — `done` (15.10.2026; код `9b37ca6`)


## Этап 394. Report AI: чтение строк задания до сохранения — `done`

Источник: аудит R1. Вопрос этапа: отдаёт ли REST ВМ
`GET /report-ai-job/{id}/data` для несохранённого job — тогда боль «разовый
вопрос оставляет постоянный видимый отчёт» (R1) снималась бы на нашем слое.

- 394.1 Расследование. — `done` (15.10.2026, супервизор, чтение кода
  vetmanager-extjs master 6fbabdc452 вместо живого прогона: ответ в коде
  однозначный). **Ответ: НЕТ, data до save невозможна.** `JobService::getData`
  жёстко проверяет статус — только `saved`/`existing_report_matched`
  (JobService.php:485-491, `INVALID_TRANSITION` иначе). Реальный SQL к данным
  клиники выполняется дважды: пробный прогон 5 строк при building_preview
  (TRIAL_RUN_LIMIT=5, строки НЕ экспонируются — наружу только счётчик
  preview_summary и LLM-выдуманная preview_example_row, PromptTemplates.php:204)
  и полный прогон в getData (DATA_ROW_LIMIT=10000, JobService.php:29, признак
  `limited`, полный датасет — StartReport CSV по csv_export_url). Наш docstring
  (report_ai.py:1996-2004) контракту соответствует. Попутные факты: TTL
  несохранённых job 7 дней (UNSAVED_RETENTION_DAYS), дедуп по intent-хэшу 24 ч
  (DEDUPE_TTL_HOURS, JobService.php:25 — смена политики подтверждена), save
  идемпотентен, auto-match в existing_report_matched даёт data без save.
- 394.2 Реализация не требуется: ограничение на стороне ВМ. R1/R2 переведены
  в список для Ветменеджера: выполнение без сохранения (временные отчёты),
  delete-эндпоинт, экспонирование 5 реальных пробных строк превью вместо
  LLM-выдуманной preview_example_row (то же, что ждёт этап 358). — `done`

## Этап 395. Синонимы идентификаторов: единый словарь наружу, алиасы внутри MCP — `done`

Источник: аудит F5 + решение владельца 15.10.2026. Требования владельца:
для агента — единый словарь (канонические имена), различия имён в API
Ветменеджера (patient_id/pet_id, owner_id/client_id, user_id/doctor_id)
разруливает MCP сам, агент про них не думает; решение не должно ломаться
будущими этапами (сторожа); учесть все места обработки агентских запросов.

- 395.1 PRD: канонический словарь (pet_id, client_id, doctor_id), алиас-слой
  на входе ВСЕХ инструментов (patient_id/owner_id/user_id принимаются как
  алиасы), нормализация имён в ответах к канону. Охват: аргументы инструментов,
  filter/sort property names, вложенные объекты ответов, write-инструменты,
  тексты ошибок валидации (называют каноническое имя), описания. Сторожа:
  новые инструменты обязаны проходить через алиас-слой (AST-проверка по
  образцу модели доступа), матрица алиасов красной до реализации. Снять ложное
  обещание pet_id из docstring create_medical_card (связь с 387). — `done`
- 395.2 Реализация, живые вызовы на стенде (read + write), выпуск. — `done`

## Этап 396. Report AI: нормализация типов значений строк отчёта — `done`

Источник: аудит R6 + решение владельца 15.10.2026. Числа приходят строками
("246800.0000000000"), пустые значения — смесь "" и null; MCP не нормализует
(report_ai.py, passthrough в get_report_ai_job_data).

- 396.1 PRD: числа — числами с сохранением точности; НЕ трогать id-подобные
  значения, коды и артикулы с ведущими нулями (столбцовая эвристика по
  метаданным колонок, не по значению); единый null вместо ""; не ломать слои
  деперсонализации; матрица значений (личные/не-личные, числа/коды) красной. — `done`
- 396.2 Реализация, живой отчёт на стенде, выпуск. — `done`

## Этап 397. Инструмент whoami/capabilities — `done`

Источник: аудит F17 + решение владельца 15.10.2026. Сводка доступа существует
в веб-кабинете и на OAuth-экране (access_summary.py), как MCP-инструмент не
заведена.

- 397.1 PRD: инструмент «кто я»: клиника, группы/права токена, сводка по
  областям (чтение/изменение/удаление — модель доступа п.9, «Удаление: нет»
  показывается всегда), лимиты; регистрация в tool_access_registry (правило
  п.1: инструмент без строки в реестре не существует); переиспользование
  access_summary; красные сторожа. — `done`
- 397.2 Реализация, живой вызов под разными токенами, выпуск. — `done`
## Этап 398. Расследование read-timeout апстрима ВМ (Sentry PYTHON-1N) — `done`

Источник: Sentry PYTHON-1N (15.10.2026): 10 ReadTimeout за 3 дня → ToolError
«Vetmanager request time budget was exhausted» на тяжёлых чтениях
(get_medical_cards_by_date и др.); хвост латентности max 21 с при средней 0,2 с.

- 398.1 Расследование + PRD: фактическая латентность ВМ по эндпоинтам из
  Prometheus/логов прода против текущего бюджета; где таймаут — сеть, апстрим
  или наш бюджет; варианты: per-tool бюджеты, дефолтное сужение выборок,
  пагинация, гайд агенту при таймауте (как сузить запрос), метрика исходов
  по инструментам. Решение по фактам, не по догадке. — `done`
- 398.2 Реализация по результату 398.1, выпуск. — `done`

## Этап 399. Проекции полей, compact и маскирование контактов (F10/F11 + KI 80) — `done`

Источник: аудит F10/F11 + фидбек #135 → KI 80 + решение владельца 15.10.2026.
Ответы списочных инструментов тяжёлые и вложенные (~60 полей у счёта с
клиентом/питомцем/врачом), контакты клиентов едут по умолчанию; для
агрегатных задач (daily brief) агент вынужден тянуть сотни записей в контекст.

- 399.1 PRD с обязательной декомпозицией: параметр `fields` (проекция на
  нашей стороне), `compact` (предустановленная короткая форма списков),
  `include` (управление вложением связей), опциональное маскирование контактов
  (телефон/email/адрес) в режиме с ПД; закрытие KI 80 — проекциями или
  компактным aggregate-инструментом, решает PRD по фактам фидбека; матрица
  ПД и сторожа на объём ответа. Этап крупный — планировать в два хода. — `done`
- 399.2 Реализация по PRD, живые вызовы, выпуск. — `done`

Ход 1: `fields`/`compact` для списков приёмов, счетов и клиентов, матрица ПД,
сторожа объёма и живые вызовы. Ход 2: `include`, маскирование контактов и
проверка/закрытие KI 80 агрегатным чтением по фактам daily brief.

## Этап 400. Оценка пригодности отчёта Report AI агентом (1–10) с журналом — `done`

Источник: запрос владельца 16.10.2026. После получения отчёта Report AI агент
оценивает, насколько отчёт решил его задачу (1–10); мы храним дату/время,
исходный промпт отчёта и оценку агента. Langfuse — сторона Ветменеджера, нам
о нём знать не нужно: наша часть — только логирование этих данных у себя.

- 400.1 PRD: инструмент оценки (score 1–10, привязка к job/отчёту, поле
  комментария для агента — что именно не устроило в отчёте); в описании инструмента для агента — явная шкала: 1 = отчёт
  даже не построился; 2 и выше — отчет построился (градация качества:
  2 = построился, но задачу почти не решил; середина — решил частично;
  10 = задача решена полностью, ничего не пришлось добывать другими путями);
  о ручке агент узнаёт сразу (в гайде/ответе инструментов Report AI, не только
  при успехе — иначе оценок «1» не будет); хранение в нашей БД (дата/время,
  исходный промпт, оценка, связь с job); захват исходного промпта на
  create_report_ai_job; гайд в описании/ответе инструментов Report AI — после
  доставки отчёта предложить агенту оценить результат; маскирование ПД в
  промпте перед записью; регистрация в tool_access_registry; метрика
  выставленных оценок; красные сторожа (в т.ч. на текст шкалы в описании).
  Честно зафиксировать: вызов оценки — добровольный акт агента, гарантировать
  100% покрытие нельзя. — `done`
- 400.2 Реализация, живой вызов на стенде, выпуск. — `done`

## Этап 401. session_not_found: самовосстановление клиентов MCP — `done`

Источник: метрика этапа 386 на проде 16.10.2026 — session_not_found 556/7д,
missing_session 177/7д; зафиксирован застрявший клиент (один адрес долбится
со старой сессией). Документ восстановления из 386 агенты не читают в момент
ошибки.

- 401.1 PRD: текст отказа session_not_found с явной инструкцией
  переподключения (переоткрыть сессию/повторить initialize) прямо в ответе;
  метрика повторных отказов с того же клиента (эффект гайда измерим);
  красные сторожа. — `done`
- 401.2 Реализация, выпуск. — `done`

## Этап 402. CI-гигиена: внешние флаки сборки и тайминговый тест — `done`

Источник: за сессию 15–16.10.2026 пять падений CI до тестов на ECR 429
(Docker pull) и известный изолированный тайминговый флаки-тест; лечились
адресным rerun вручную.

- 402.1 PRD: ретрай шага сборки/пулла образа в workflow (ограниченный,
  с записью); стабилизация таймингового теста (бюджеты/моки часов);
  красные сторожа где применимо. — `done`
- 402.2 Реализация, выпуск. — `done`

## Этап 404. Расследование нулевой когорты first-session 374 — `done`

Источник: gauge vetmanager_first_session_eligible_accounts = 0 спустя ~130 ч
после cutoff 09.10.2026. Проверка 16.10 показала 8 аккаунтов в окне
[now-30d, now-7d), все созданы до cutoff; первый новый якорь ещё моложе 7 дней.
Пересмотр назначен на 30.10.2026: якорь войдёт в окно после 22.10.2026 и
выйдет из него после 14.11.2026; проверка внутри этого интервала.

- 404.1 Проверка по БД прода: новые аккаунты, подключения и токены;
  если активный незархивированный аккаунт создан после cutoff и его якорь
  первого токена попал в завершённое окно, а gauge равен нулю — красный
  сторож и исправление; иначе зафиксировать причину и дату пересмотра.
  — `done`

## Этап 406. Снижение ECR 429: GHA cache, paths-filter, одна сборка — `done`

Источник: 6 падений CI за 16.10.2026 на ECR 429 (пулл базового образа
python:3.12-slim из public.ecr.aws; лимит общий для всех пользователей
GitHub Actions). Решение владельца 16.10.2026: делать; dev-ветку НЕ заводить,
поток релизов по этапам сохранить. GHCR-зеркало отложено по корректировке
супервизора: токен машины не имеет package scopes.

- 406.1 PRD: GHA cache для CI-сборок, paths-ignore для docs-only коммитов
  с проверкой Deploy Prod workflow_run, одна сборка test-образа на run;
  GHCR-зеркало описать как отложенный шаг. — `done`
- 406.2 Реализация, красная и живая проверки CI (cache, пропуск Tests
  на docs-коммите), выпуск. — `done`

## Этап 407. GHCR-зеркало базового образа: FROM из ghcr.io в CI — `done`

Источник: остаточный риск этапа 406 (резолв metadata FROM в ECR дважды поймал
429 даже с тёплым кэшем). Токен с write:packages выдан владельцем 17.10.2026;
образ уже запушен супервизором: ghcr.io/otis22/python:3.12-slim, digest
sha256:139b146ecf6cadf1960a88887c83846bd030bf1bc0a478fae48215c49917c075.

- 407.1 PRD: FROM из ghcr.io/otis22/python во всех CI-сборках (digest
  зафиксирован); процедура обновления зеркала (pull→retag→push, раз в 1–2
  месяца); локальная сборка без docker login обязана работать (пакет public —
  владелец включает вручную, REST не поддерживает); роль retry_ecr_build.sh
  после зеркала; красные сторожа на источник образа в workflow. — `done`
- 407.2 Реализация, живая проверка (CI тянет FROM из ghcr), выпуск. — `done`

## Этап 408. rate_report_ai_job: обязательные промпт и оценка, upsert — `done`

Источник: владелец 17.10.2026. Факт кода (`c143706`): комментарий уже
опционален (report_ai.py:1973, comment=None); промпт хранится в строке-
плейсхолдере, которую create_report_ai_job пишет через record_created_job.
Дыра: rate_job делает только UPDATE — если плейсхолдера нет (таймаут
регистрации 2 с, дедуп-джоб чужого подключения, job создан вне MCP), оценка
отклоняется «not registered» и теряется вместе с промптом.

- 408.1 PRD: в rate_report_ai_job обязательные параметры — job_id, score,
  intent_text (исходный промпт отчёта); comment остаётся опциональным, в
  описании явно: «comment необязателен; intent_text и score обязательны».
  Семантика upsert: плейсхолдер есть — сохранить ИСХОДНЫЙ intent из него
  (агентский дубль не перезаписывает), обновить score/comment; плейсхолдера
  нет — атомарно вставить строку с переданным intent_text (теми же слоями
  sanitize/деперсонализации) + оценкой. Описание инструмента: intent_text —
  тот же промпт, из которого строился отчёт. Красные сторожа: обязательность
  полей в схеме, upsert-вставка без плейсхолдера, неперезапись исходного
  intent при конфликте. — `done`
- 408.2 Реализация, живой вызов на стенде (в т.ч. оценка job без
  плейсхолдера), выпуск = зелёный CI ветки; пост-релизные проверки после мержа. — `done`

## Этап 409. Конверсия оценок Report AI: контекстное напоминание — `done`

Источник: владелец 17.10.2026 + факт прода: заполненность оценок 8/16 (50%).
Исследование супервизора 17.10.2026 (код `c143706`): гайд
REPORT_AI_RATING_GUIDANCE (report_ai.py:74-79) выдаётся в ответах
create/get_report_ai_job и говорит «The rating is voluntary» — слабый призыв,
и он показывается ДО того, как агент увидел данные отчёта. Момент истины —
чтение построенного отчёта: только там агент знает, решена ли задача.

Выбранный вариант (супервизор, из рассмотренных: усиление формулировок;
напоминание в следующем ответе любого инструмента; контекстное напоминание
в ответах чтения отчёта — выбрано оно как единственное попадающее в момент
истины; «voluntary» убирается как противоречащее цели владельца):

- 409.1 PRD: поле-напоминание (напр. `mcp_rating_reminder`) в ответах
  get_report_ai_job и get_report_ai_job_data, когда job в терминальном
  статусе (built/saved/existing_report_matched) И локальная строка рейтинга
  существует и НЕ оценена; после оценки напоминание исчезает (проверка по БД,
  без новых таблиц). Переформулировка REPORT_AI_RATING_GUIDANCE и описаний:
  оценка — финальный шаг канонического пути (create → poll → data → rate),
  слово «voluntary» убрать из гайда и tool_descriptions. Метрика выдачи
  напоминаний (напр. vetmanager_report_ai_rating_reminders_total) — воронка
  напоминание→оценка измерима против vetmanager_report_ai_ratings_total.
  Красные сторожа: напоминание есть до оценки и отсутствует после; текст
  канонического шага в описаниях. — `done`
- 409.2 Реализация, живой прогон на стенде (отчёт → data → напоминание →
  оценка → напоминание исчезло), выпуск. — `done`

Отложено по результату метрики 409: долбящее напоминание в ответах прочих
инструментов при скоплении неоценённых job (паттерн 376/401, ≤1 раза/сутки).
Решение — после недели наблюдения заполненности.


## Этап 410. Единая политика приватности списков (N2) — `done`

Источник: аудит N2 + разбор 17.10.2026, приоритет высокий (ПД).
get_inactive_pets отдаёт owner_name/owner_phone/doctor_name открыто
(tools/pet.py:455-465); глобальный санитайзер работает только для
деперсонализированных токенов (tools/__init__.py:203-215); per-call
mask_contacts есть лишь у get_admissions/get_invoices/get_clients
(list_projection.py:13-56, этап 399); get_daily_schedule маскирует врача
плейсхолдером в любом режиме (admission.py:353-357,407-410) — поведение
инструментов расходится.

- 410.1 PRD: mask_contacts для get_inactive_pets и get_pets по образцу 399;
  судьбу doctor_name решает PRD (always-on плейсхолдер как в
  get_daily_schedule или opt-in); не ломать канон алиасов 395
  (owner_id→client_id) и глобальный слой деперсонализации; критерий: один
  клиент/врач выглядит одинаково во всех инструментах при одном режиме
  доступа; матрица ПД (личные/не-личные значения) красной до реализации,
  формы перечисляются явно (правило репозитория после 392). — `done`
- 410.2 Реализация, живые вызовы под токенами с ПД и без, выпуск. — `done`


## Этап 413. Реструктуризация справки Report AI (R8) — `done`

Источник: аудит R8 + разбор 17.10.2026. К 180-строчному MD
(artifacts/report-ai-prompt-helper-short-mcp-2026-06-15.md) спереди
приклеивается ~27 строк про плейсхолдеры/два ключа/внешний скрипт
(prompts.py:17-37, placeholder_resolution_guidance.py:3-29); про
формулирование intent читатель узнаёт только со строки ~78 MD.

- 413.1 PRD: короткое ядро первым (journey + формулирование intent_text);
  блок плейсхолдеров/скриптов — в приложение/конец; сохранить все
  обязательные блоки: шкала и шаг оценки (400/409), канонический путь,
  оговорки KI 58/59, предупреждения preview («decision samples, not live
  data»), «6–10 секунд, не гарантия» (387), маршрут csv_export_url (183);
  рецепт вакцинаций через Report AI (F15: per-pet medicalCards/vaccinations
  или Report AI по таблице vaccine_pets). Ограничение: это работающий гайд —
  в PRD зафиксировать контроль метрик оценок (400) и заполненности до/после
  (неделя); красные сторожа на обязательные блоки. — `done`
- 413.2 Реализация, выпуск. — `done`

## Этап 412. Складские остатки: batch-режим и clinic_id без молчаливого дефолта (F14) — `done`

Источник: аудит F14 + разбор 17.10.2026. get_good_stock_balance — один товар
за вызов, clinic_id по умолчанию 1 (warehouse.py:1008-1020); справка сама
предупреждает, что default 1 может быть чужой клиникой
(artifacts/report-ai-prompt-helper-short-mcp-2026-06-15.md:160). «Агрегаций
нет» устарело (есть get_admissions_daily_summary, get_revenue_summary,
get_average_invoice — 399), но batch-остатков нет.

- 412.1 PRD: batch-режим (список good_id за вызов) и/или агрегат «остатки
  ниже порога по клинике» — выбор по фактам API в PRD; поведение clinic_id:
  убрать молчаливый default 1 (обязательный параметр или явное
  предупреждение — решает PRD, обратная совместимость фиксируется);
  красные сторожа. — `done`
- 412.2 Реализация, живой вызов на стенде, выпуск. — `done`

## Этап 411. Описания и схемы, волна 2 (F19+F7+F4+payment_status) — `done`

Источник: аудит F19/F7/F4/N1 + разбор 17.10.2026 (все file:line ниже —
проверены дважды).

- 411.1 PRD: (1) специальное описание get_timesheet_types — оба инструмента
  маппятся на сущность «timesheet» и получают один generic-текст
  (tool_descriptions.py:596,613,1318-1322; fn.__doc__ перезаписывается на
  :1391 — чинить в слое описаний): справочник типов записей расписания,
  поле is_working_hours, связь с get_doctor_free_slots (390); (2) убрать
  deprecated-параметры из схем/tools/list: name в get_goods
  (good.py:345,357-358 — принимается и уходит в API :382) и client_id в
  get_payments (finance.py:257,269-271 — отклоняется до обращения к ВМ
  :289-294); способ (удаление/скрытие) решает PRD с оценкой обратной
  совместимости; (3) get_medical_cards: навигация в описании — общий поиск
  через get_medical_cards_by_client_id и get_medical_cards_by_date
  (pet_id остаётся обязательным — решение владельца 17.10, тяжёлые чтения
  398); (4) get_invoices: предупреждение, что payment_status может быть
  рассинхронизирован на стороне ВМ (N1: конструктор/UI ВМ читают колонку,
  часть потоков пишет paid_amount мимо пересчёта), надёжный способ —
  paid_amount vs amount (фильтры paid_amount_max/amount_min); красные
  сторожа на тексты описаний. — `done`
- 411.2 Реализация, выпуск. — `done`


## Этап 414. Релизный поезд: per-push CI на dev-ветке и правила мержа — `done`

Источник: решение владельца 17.10.2026 — вести разработку очереди 408–413
в отдельной ветке и сливать в main одним релизом. Пробелы (факт кода
`676384b`): триггеры `.github/workflows/test.yml:4-9`, `shellcheck.yml`,
`docs.yml` — только push/pull_request на main, на ветке per-push CI нет;
релизный шаг в правилах не описан; main не защищён
(`gh api .../branches/main/protection` → 404). Деплой уже моделирует релиз:
`deploy-prod.yml:19` срабатывает только при head_branch == 'main' после
зелёного Tests — merge в main и есть релиз.

- 414.1 Инфра-правка одним шагом (без отдельного PRD-гейта, объём < 50
  строк): (1) в test.yml, shellcheck.yml, docs.yml добавить push-триггер
  на `'dev/**'` (PR-триггеры не трогать); (2) в
  `.cursor/rules/agent-workflow.mdc` добавить раздел «Релизный поезд»:
  именование ветки `dev/roadmap-<этапы>`; пуши, статусы Roadmap и записи
  AssumptionLog — на ветку; merge в main = действие супервизора после
  зелёного CI ветки и полного mock+real suite по финальному SHA ветки;
  деплой и пост-деплойные проверки метрик — после мержа (пост-релизные);
  хотфиксы — напрямую в main с последующим rebase ветки; (3) указатель на
  раздел в AGENTS.md (таблица Cursor Rules). Защита main
  (require status checks) — решение владельца, кодексом не делается.
  Красный сторож: после пуша ветки `dev/*` workflow Tests запускается
  (проверка `gh run list --branch`). — `done`
- 414.2 Выпуск в main (инфра, затрагивает CI для всех), контроль: CI main
  зелёный, триггер `'dev/**'` активен (пробный пуш пустого коммита в
  временную dev-ветку или первый пуш рабочей ветки). Активность конфигурации
  подтверждена на main; запуск на dev-ветке супервизор проверит первым пушем
  рабочей ветки через `gh run list --branch`. — `done`

## Этап 403. Пересмотр бюджетов read-timeout по накопленной метрике 398 — `done`

Источник: этап 398 оставил бюджеты 20/30 с без изменений из-за отсутствия
исторических перцентилей; метрика исходов get_medical_cards_by_date теперь
пишется. Пересмотр не раньше, чем накопится ~неделя данных (ориентир —
23.10.2026). Свежий сигнал 19.10.2026: timeout get_medical_cards_by_date —
6 за 7 дней (дашборд, «под наблюдением») — учесть в анализе 403.1.

- 403.1 Анализ p50/p95/p99 и доли timeout по инструменту; отдельно
  подтвердить или опровергнуть R10 super-review (`artifacts/review/2026-10-20-full-stage-420.md`):
  30-секундный GET budget должен быть monotonic end-to-end через resolution,
  retry и transfer, а не суммой phase timeouts. Решение: per-tool бюджет /
  дефолтное сужение / оставить как есть — по фактам; не менять число «30» без
  анализа метрик. — `done`
- 403.2 Реализация по результату, выпуск. — `done`


## Этап 418. Расследование abandoned-воронки Report AI — `done`

Источник: дашборд 19.10.2026: 114 терминальных Report AI jobs за 30 дней →
52 saved (46%), 47 abandoned (41%), 11 failed (10%). Abandoned — крупнейшая
дыра воронки: поезда 408–413 и 415–417 улучшали сохранение, оценки и тексты,
но причины брошенных jobs никогда не исследовались. Этап аналитический:
read-only прод, кода может не быть; продуктовые следствия оформляются
отдельными этапами решением владельца.

- 418.1 PRD: формальное определение abandoned по данным прода (job создан,
  но не дошёл до saved: где остановился — recognizing / building_preview /
  опрашивался, но не сохранён / не опрашивался вовсе); источники — prod
  postgres (jobs, статусы, временные метки), логи, метрики; план срезов:
  по аккаунтам, по интентам (кластеры тем), по времени жизни job, по
  инструментам-предшественникам (prompt-helper использовался или нет).
  PRD-гейт по схеме моделей. — `done`
- 418.2 Проведение анализа: классификация причин с цифрами, ранжированные
  предложения (каждое — кандидат в этап с оценкой эффект × охват), запись в
  AssumptionLog; живые read-only запросы к прод-данным приложить. — `done`

## Этап 417. Описания Report AI: деперсонализация отчётов by design — `done`

Источник: комментарий агента к оценке 8 (16.10.2026): «ФИО врача и
параметры выбора в отчёте не получились из-за режима без ПД; остальное
построено» + решение владельца 17.10.2026. Агент снял балл за поведение by
design: Report AI предпочитает отдавать деперсонализированные данные даже в
режиме с ПД. Это нужно явно сказать агенту, чтобы отсутствие ФИО не
воспринималось как дефект отчёта.

- 417.1 PRD: в описания инструментов Report AI (create/get/data, слой
  tool_descriptions) и в справку prompt-helper добавить явную оговорку:
  Report AI предпочитает деперсонализированный вывод даже при токене с ПД —
  ФИО/телефоны могут намеренно заменяться плейсхолдерами (модель доступа и
  слои очистки, этапы 275–278); это не дефект отчёта и не повод снижать
  оценку, если задача решена; оценивать решение задачи по данным, а не наличие
  ПД. Сверить с каноном 400/408/409
  (шкала оценки, шаг rate) — не противоречить. Красные сторожа на тексты. —
  `done`
- 417.2 Реализация, живой просмотр описаний через tools/list и справки,
  выпуск = зелёный CI ветки; пост-релизные проверки после merge. — `done`

## Этап 416. Медкарты за период: фильтр по врачу (фидбек #134) — `done`

Источник: фидбек #134 (12.10.2026, linked). Аудит одного сотрудника за
период потребовал скачивания 40+ страниц записей всех врачей и локальной
фильтрации doctor_id; общий поиск карт требует pet_id, документированного
кросс-пациентного маршрута «врач + период» нет.

- 416.1 PRD: фильтр по врачу (doctor_id) в get_medical_cards_by_date (или
  отдельный маршрут — решает PRD по фактам API, OpenAPI
  artifacts/vetmanager_openapi_v6.json — не домысливать). Если REST ВМ не
  фильтрует — серверная фильтрация на нашей стороне до отдачи в контекст
  модели (объём ответа — сторож); оценить тяжесть чтения (этап 398,
  бюджеты). Красные сторожа: фильтр сокращает выборку до одного врача,
  без фильтра поведение прежнее. — `done`
- 416.2 Реализация, живой вызов на стенде (с фильтром и без), выпуск:
  зелёный CI ветки; пост-релизные проверки после merge. — `done`

## Этап 415. Профиль пациента: разбор JSON-формата диагнозов (фидбек #136) — `done`

Источник: фидбек #136 (14.10.2026, triaged). Поле diagnos в клинических
картах имеет JSON-формат массива объектов {id, type}; профиль пациента
возвращает пустой агрегат diagnoses и целые JSON-строки в
unresolved_diagnosis_ids вместо отдельных идентификаторов, хотя текстовые
поля диагноза заполнены; агент вынужден читать diagnos_text и
diagnos_type_text напрямую.

- 415.1 PRD: парсинг JSON-массива diagnos ({id, type}) в профиле пациента:
  отдельные идентификаторы в unresolved_diagnosis_ids (или разрешённые
  диагнозы — по фактам кода resources/pet_profile), пустой агрегат только
  когда нет подтверждённых диагнозов (согласованные `diagnos_text` и
  `diagnos_type_text` для валидной JSON-ссылки либо разрешение ID по справочнику);
  свободный или устаревший текст сам по себе диагноз не доказывает;
  совместимость со старым текстовым
  форматом (обе формы перечисляются явно, сторожа на обе). Красные сторожа:
  JSON-форма разбирается, текстовая не ломается, ложный пустой агрегат
  невозможен при согласованных diagnos_text/diagnos_type_text. Этап 391 уже
  выпустил исходный fix; 415 закрывается проверкой без повторной реализации,
  если дефект не воспроизводится. — `done`
- 415.2 Проверка реализации, живой вызов на пациенте с JSON-диагнозами,
  выпуск = зелёный CI ветки; пост-релизные проверки после мержа. —
  `done`

## Этап 419. Пост-релизная верификация поездов 408–413 и 415–417 — `done`

Источник: оба поезда закрывались с записью «пост-релизные проверки метрик —
после мержа»; формальной верификации сценариев из фидбеков на проде не
проводилось. Совещание 19.10.2026: подтверждение кластера #134/#136/#137
снимает половину triage-очереди фидбека. Этап read-only по продy; найденный
дефект оформляется отдельным этапом, а не чинится по ходу.

- 419.1 PRD: живые сценарии верификации — #134 (медкарты по врачу через
  doctor_id, фильтрация до пагинации), #136 (профиль пациента с
  JSON-диагнозами: отдельные id, заполненный агрегат), #137 (ПД-оговорка
  видна агенту в tools/list и справке на проде); метрики: 408 (upsert
  оценок, intent_from_create), 409 (reminders → оценки: воронка после
  напоминаний), 413 (структура справки). PRD-гейт по схеме моделей. —
  `done`
- 419.2 Проведение верификации на проде, фиксация результатов в
  AssumptionLog, статусы фидбеков/KI по конвенции репо (операционный
  triage — без коммитов кода). — `done`

## Этап 420. Описания Report AI: продолжение после просмотра данных — `done`

Источник: наблюдение владельца 19.10.2026: агенты плохо понимают шаг
«ревью данных» — после получения строк отчёта (get_report_ai_job_data,
превью) останавливаются и не идут дальше по маршруту (сохранение /
экспорт / оценка). Уже усиливалось: empty_preview_guidance (369/373),
справка (413), канон create→poll→data→rate (400/408/409), ПД-оговорка
(417) — останов после просмотра данных продолжается. Гипотеза-связь:
один из виновников abandoned-воронки (47/114, этап 418) — 418 подтвердит
или опровергнет масштаб; если 418 покажет другую главную причину, скоуп
420 уточняется до старта.

- 420.1 PRD: что меняем — первый кандидат: ответ get_report_ai_job_data
  должен содержать явный машинный next-step (не только текст описания
  инструмента): следующее действие по статусу job (save/export/rate) с
  именем инструмента и обязательными аргументами; рассмотреть тот же
  next-step в get_report_ai_job. Сверка с каноном 400/408/409/413/417 —
  не противоречить; красные сторожа на тексты и на наличие next-step в
  ответе. PRD-гейт по схеме моделей. — `done`
- 420.2 Реализация, живой прогон маршрута на стенде до saved+rate,
  выпуск. — `done`

## Этап 422. Privacy: очистка Report AI reject и частичных ошибок (R1+R2) — `done`

Источник: super-review 20.10.2026, R1/R2 —
`artifacts/review/2026-10-20-full-stage-420.md`. `tools/__init__.py:59-72,205-209`
не включает `reject_report_ai_job_candidate` в report-mode value sanitation;
`resources/_aggregation.py:98-114` отдаёт `str(exception)` в `section_errors`
без той же очистки. При токене без ПД это может раскрыть персональные значения.

- 422.1 PRD: общий минимальный privacy-fix без потери безопасных error
  type/code; определить границу очистки `section_errors` и report result.
  Красные мутации: email/ФИО в произвольной preview-колонке reject и в
  частичной ошибке профиля доходят до ответа до фикса. — `done`
- 422.2 Реализация, фокусная privacy-матрица и живой вызов изменённых MCP
  инструментов на разрешённом стенде с приложенным кодом и телом ответа;
  выпуск по релизному поезду. Выпуск = зелёный CI ветки,
  пост-релизные проверки после мержа. — `done`
## Этап 423. Fail-closed для write/delete Report AI REST (R3) — `done`

Источник: super-review 20.10.2026, R3 —
`artifacts/review/2026-10-20-full-stage-420.md`. `token_scopes.py:337-345`
возвращает `None` для PUT/DELETE `/rest/api/report-ai-job/*`, а
`vetmanager_client.py:361-374` читает `None` как разрешённое unmapped-read;
это нарушает правило модели доступа в `AGENTS.md`.

- 423.1 PRD: PUT и DELETE пути Report AI должны возвращать
  `REQUEST_NOT_MAPPED` и быть отклонены до апстрима; сверить все пути с
  OpenAPI/контрактом, не домысливая поддержку методов. Красная мутация обязана
  пропустить `None` и уронить guard. — `done`
- 423.2 Реализация, фокусные тесты через `VetmanagerClient`; live API не
  требуется, поскольку отказ обязан случаться до запроса.
  Выпуск = зелёный CI ветки, пост-релизные проверки после мержа. — `done`

## Этап 424. CI: обязательный PostgreSQL-контур (R4) — `done`

Источник: super-review 20.10.2026, R4 —
`artifacts/review/2026-10-20-full-stage-420.md`. `.github/workflows/test.yml:162-169`
запускает только три PostgreSQL-файла, а default contour исключает marker;
`test_stage385_cache_barrier.py`, `test_stage376_expiry_notice.py` и
`test_vetmanager_connection_service.py` не попадают в обязательный CI.

- 424.1 PRD: измерить время полного postgres-marked набора и выбрать полный
  контур либо явный список; все три пропущенных файла обязаны войти. Красный
  guard: намеренное исключение обязательного файла ломает проверку workflow.
  — `done`
- 424.2 Изменить CI, проверить точную команду и успешный run dev-ветки; без
  deploy. Выпуск = зелёный CI ветки. — `done`

## Этап 425. Кабинет: active-account gate для живой сессии (R5) — `done`

Источник: super-review 20.10.2026, R5 —
`artifacts/review/2026-10-20-full-stage-420.md`. `web.py:299-300,368-370`
доверяет account id cookie и не проверяет inactive Account, хотя runtime auth
проверяет active status; живая сессия может менять integration до expiry.

- 425.1 PRD: владелец подтверждает UX блокировки inactive account; единый
  active-account gate для browser protected routes и OAuth consent, без
  ослабления bearer auth. Красный integration guard: существующая сессия
  inactive account не читает кабинет и не меняет integration. — `done`
- 425.2 Реализация, фокусные browser tests и релизный поезд; выпуск = зелёный CI ветки, пост-релизные проверки после мержа. — `done`

## Этап 426. Актуализация исполнимой workflow-документации (R7) — `done`

Источник: super-review 20.10.2026, R7 —
`artifacts/review/2026-10-20-full-stage-420.md`. `docs/stage-workflow-template.md:57-101`
предписывает retired single Codex review и push в main; `.codex/skills/super-review/SKILL.md:22-52`
содержит retired model/sandbox contract. Это расходится с `AGENTS.md` и
`.cursor/rules/agent-workflow.mdc` (Spark → Astra+Opus, release train).

- 426.1 PRD: привести оба документа к действующему контракту, включая
  auth-failure внешнего арбитра и запрет считать его вердиктом; включить
  подтверждённые README inventory/sort-filter чистки из отчёта. Не менять
  бизнес-код. — `done`
- 426.2 Выполнить команды из документации в точной записи, проверить exit
  code и добавить красный текстовый guard от возврата single-review/push-main.
  Выпуск = зелёный CI ветки; пост-релизные проверки после merge супервизором. — `done`

## Этап 427. Prompt-маршруты Report AI: рассинхрон промптов с контрактом (R6) — `done`

Источник: super-review 20.10.2026, R6 —
`artifacts/review/2026-10-20-full-stage-420.md`. Факты: `prompts.py:129-139`
обещает поиск по телефону через вызов `get_clients(name=query)`; `143-154`
называет первые 100 документов total debt; `257-277` передаёт retired
`diagnosis` и не передаёт обязательный `clinic_id`. Это изменяет видимый
агенту текст и flow.

Решения владельца 23.10.2026 (утверждены, дальше не обсуждаются):

1. `find_client`: query из цифр → `get_clients(phone=query)` (готовый
   двухпроходный маршрут по `clean_phone`, `tools/client.py:282-305`),
   иначе `name=query`.
2. `client_balance`: баланс берётся из поля `balance` ответа
   `get_clients(id=...)` (серверный источник истины); счета и платежи —
   детализация с честной пометкой «последние 100», а не total debt.
3. `add_medical_note`: в сигнатуру промпта добавляется обязательный
   `clinic_id` (контракт `create_medical_card`, `tools/medical_card.py:479`),
   текст диагноза маппится на `diagnosis_text`, retired `diagnosis` из
   промпта убирается.

- 427.1 Решение владельца по трём маршрутам — `done` (23.10.2026, выше).
- 427.2 PRD с тремя отдельными acceptance и red/green rendered-prompt
  тестами; затем реализация и выпуск. — `done`
## Этап 428. Профиль клиента: следующая запись приёма (R8) — `done`

Источник: super-review 20.10.2026, R8 —
`artifacts/review/2026-10-20-full-stage-420.md`. `resources/client_profile.py:50-57,80-87`
выбирает earliest active admission без нижней границы даты: overdue active
приём может скрыть будущий и быть выдан как `next_admission`.

- 428.1 PRD: подтвердить семантику `admission_date` по OpenAPI/API facts;
  применить clinic-local lower bound по образцу upcoming visits. Красный
  сторож: overdue+future возвращает будущую запись, а отсутствие будущей —
  честный пустой результат. — `done`
- 428.2 Реализация, фокусные тесты и живой read-only вызов на стенде; выпуск
  по релизному поезду. Выпуск = зелёный CI ветки, пост-релизные проверки
  после мержа. — `done`

## Этап 405. Повторная проверка когорты first-session — `done`

Источник: этап 404 выявил первый якорь после cutoff, который достигнет
завершённого окна после 22.10.2026 и выйдет из него после 14.11.2026.
Дата проверки — 30.10.2026, внутри этого окна.

- 405.1 Сопоставить read-only SQL по полному предикату `scan_first_session_cohort`
  с production gauge; при расхождении открыть исправление с красным сторожем
  и отключить ошибочную серию до выпуска. — `done` 30.10.2026

## Этап 429. Профиль клиента: честная полнота медкарт (R9) — `done`

Источник: super-review 20.10.2026, R9 —
`artifacts/review/2026-10-20-full-stage-420.md`. `tools/medical_card.py:398-431`
читает одну ограниченную страницу, но возвращает только число полученных
`medical_cards_count`; при публичных `limit`/`offset` агент не узнаёт, что
следующие страницы существуют.

- 429.1 PRD: точечный metadata contract для профиля клиента (total/has_more
  или эквивалент с ясной семантикой), без универсального pagination envelope,
  который владелец уже отклонил как F8. Красный сторож: `totalCount` больше
  страницы, а ответ не может выглядеть полным. — `done`
- 429.2 Реализация, фокусные тесты и живой read-only вызов на стенде; выпуск
  по релизному поезду. Выпуск = зелёный CI ветки, пост-релизные проверки
  после мержа. — `done`

## Этап 431. MCP-сессии: выживаемость при деплоях и балансировке — `done`

Источник: фидбек #139 (20.10.2026, high, account 53) + интервью
22.10.2026: scheduled-задачи Claude Cowork в 90% случаев не видят наш
MCP-сервер (тулов нет в списке), другие MCP (Gmail, Calendar, Instagram)
подключаются нормально; ручное сообщение в сессию «чинит». Корневая
гипотеза (проверена по коду 23.10.2026): сессии streamable-HTTP живут в
памяти воркера; ночной деплой/перезапуск или попадание на другой воркер
(3 воркера за балансером) убивает session ID → 404 на POST /mcp.
Интерактивные клиенты молча реинициализируются, scheduled — нет.
Предварительный аудит потерь stateless-режима: server→client вызовы
(sampling/elicitation/roots), прогресс- и лог-нотификации, resumability —
в коде не используются; аутентификация per-request (bearer), метрики в
postgres; drain при shutdown существует, но scheduled-клиента не спасает.

- 431.1 PRD-расследование: подтвердить механику (логи 404 на POST /mcp со
  старым session id; карта «сессия→воркер»), проверить поддержку
  `stateless_http=True` в нашей версии FastMCP и поведение middleware
  (bearer auth, rate limiter, first-session) в stateless; выбрать:
  stateless vs Redis session/event store vs sticky sessions в nginx.
  Красная мутация: воспроизведение — сессия, пережившая рестарт воркера,
  до фикса даёт 404, после — работает. — `done`
- 431.2 Реализация выбранного варианта, живой контроль на стенде
  (сессия через рестарт), выпуск по релизному поезду. Пост-релизная
  проверка супервизора: фидбек #139 закрыть, замерить session-404/retry в Prometheus
  через 7 дней. Первый выпуск — fleet maintenance всех трёх слотов одновременно
  (см. PRD); агент прод не меняет. — `done`

## Этап 430. Мягкий парсинг JSON-строковых параметров-массивов — `done`

Источник: прод-сигнал 21.10.2026. Sentry issue 7795893973:
`ValidationError: 1 validation error for call[get_clients]` ×13 за 14 дней —
агенты передают `filter` как JSON-**строку**
(`'[{"property":"phone","value":"...","operator":"="}]'`) вместо массива,
pydantic отвечает `list_type`-ошибкой, вызов теряется. Та же форма возможна у
любого инструмента с параметром-массивом/объектом (122 места `filter: list[dict]`
и др.). Это наш дефект UX контракта: массовый паттерн ошибки агентов обязан
парситься мягко, а не отваливаться.

- 430.1 PRD: общий `BeforeValidator` (тип вида
  `FilterList = Annotated[list[dict], BeforeValidator(...)]` в `filters.py`),
  который строку пробует `json.loads` и коерсит к list/dict; невалидная строка
  — понятная ошибка с примером корректного JSON. Охват: все list/dict параметры
  MCP-инструментов через общий тип. Плюс строка в описаниях затронутых
  инструментов: «filter — массив объектов, не строка». Красная мутация:
  вызов `get_clients` с `filter` JSON-строкой до фикса падает ValidationError,
  после — выполняется и фильтрует (живой вызов на стенде). — `done`
- 430.2 Реализация, аудит, выпуск по релизному поезду. Пост-релизная проверка:
  Sentry issue 7795893973 перестаёт расти (замер через 7 дней). — `done`
## Этап 434. payment_status: надёжный путь оплаты в MCP — `done`

Источник: триаж ВМ (23.10.2026) по находке №1 аудита 16.10.
Подтверждено кодом (домен-независимо): в пересчёте
`ClosingOfInvoices::updateInvoicePaidAmount` нет ветки возврата в `none`,
прямая запись при возврате (`ReturnPayment.php:296`); UI считает оплату из
сумм, конструктор и колонка «Статус счета» читают сохранённый
`payment_status` — расхождение возможно на любом домене по коду. Отдельный
подтверждённый дефект: нулевой счёт (0/0) после возврата аванса flips
full→none. Аномалия devslon67 (1142 счетов paid=amount при status=none) —
тестовый домен с пакетным наполнением, на боевые базы НЕ распространяется
(4379 боевых баз и 37 204 счёта чистые); драйвер этапа — code-path, не
данные. На нашей стороне: `prompts.py` unpaid_invoices строит отчёт по
должникам на `payment_status='none'/'partial'` (неточная колонка), а
описание `payment_status` в `get_invoices` (tools/invoice.py:109) не
предупреждает о риске. Надёжный путь уже есть: paid_amount vs amount
(фильтры paid_amount_max/amount_min), линия этапа 411.

- 434.1 PRD: перевести промпт unpaid_invoices на paid_amount<amount;
  предупреждение в описании payment_status get_invoices («колонка может
  расходиться с фактической оплатой, надёжнее paid_amount vs amount»);
  красные rendered-prompt и текст-сторожа сначала. — `done`
- 434.2 Реализация, живой рендер промпта/описаний, выпуск по релизному
  поезду. — `done`

## Этап 433. Экономика: покрытие store documents и оплат накладных — `done`

Источник: интервью с пользователем 22.10.2026
(`workspace/mcp/2026-10-22-vetmanager-mcp-interview-transcript.md`
в private-agent-workspace): «коннектор не видит оплаченные/неоплаченные расходные
накладные, не собирается кэш-флоу, наценку проверить нельзя». При этом
`get_store_documents`/`get_store_document_by_id` в MCP уже есть
(tools/warehouse.py:215,234) и REST ВМ имеет StoreDocumentController.
Гипотеза: контракт покрыт частично — не хватает статусов оплаты/типов
операций, либо агент не находит путь к данным.

- 433.1 Расследование: сверить поля StoreDocument REST (extjs) с нашими
  тулами; живые вызовы на devtr6 — расходная накладная, её оплата, фильтры
  по типу/поставщику; итог — матрица «что видно / чего не хватает». — `done`
- 433.2 По матрице: описания/навигация в prompts, точечные поля/фильтры
  или перенос в «ждёт API ВМ». Отдельный выпуск по решению после 433.1. — `done`
## Этап 435. Гистограммы латентности инструментов в Prometheus — `done`

Источник: этап 403 (23.10.2026) уперся в отсутствие распределений: серии
исходов/латентности хранят только count/sum/накопительный max, перцентили
p50/p95/p99 посчитать нельзя — любой пересмотр бюджетов timeout слепой
(PRD этапа 403, раздел ограничений). Нужны histogram-метрики.

- 435.1 PRD: какие серии переводим на histogram (латентность инструментов,
  billing-api, host resolution), бакеты под известные бюджеты (1/5/10/20/30/60 с),
  кардинальность меток не раздувать. Красный сторож: метрика histogram
  регистрируется и экспортируется. — `done`
- 435.2 Реализация, живой контроль на стенде (серия видна в /metrics),
  выпуск по релизному поезду. Пост-релизная проверка супервизора: histogram
  серии в Prometheus прода. — `done`
## Этап 439. Деперсонализация Report AI: не маскировать денежные суммы — `done`

Источник: оценка «6» (#59, 26.10.2026, account 48). Дословно: «дробная часть
всех денежных агрегатов ошибочно заменена плейсхолдером телефона; точные
суммы пришлось получить отдельными прямыми финансовыми агрегатами» — в строках
сохранённого отчёта (выручка по месяцам, счета) суммы вида «246 800.50»
попадают под phone-регулярку и уходят в `[redacted-phone]`, хотя деньги —
не персональные данные. Механика: `phone_redaction.py` применяется к строкам
отчёта через `depersonalization.py:529,601`; контекстные исключения
(_UNIT_AFTER/_UNIT_BEFORE, идентификаторы) не знают ни «руб»/«₽», ни
десятичного разделителя, ни колоночного типа «деньги» из R6
(`report_row_types.py`). Соседняя оценка «9» (#57, тот же аккаунт) показывает,
что путь «прямые агрегаты» рабочий — дефект именно в очистке строк отчёта.

- 439.1 PRD-расследование: собрать реальные формы денежных значений в строках
  Report AI (тысячные группы с пробелом, десятичная точка/запятая, суффиксы
  ₽/руб, отрицательные), найти, какие ветки `_PHONE_RE` их ловят; выбрать
  правку — контекст валюты, защита десятичной дроби, колоночный тип из
  `report_row_types.py` или комбинация. Обязательная матрица «личное/не-личное»
  по правилу AGENTS.md (формы перечисляются явно): телефоны обязаны
  маскироваться как раньше, деньги — проходить нетронутыми. Красный сторож
  сначала: сумма с тысячными группами и дробной частью до фикса превращается
  в `[redacted-phone]`, после — сохраняется; настоящий телефон в той же строке
  маскируется. — `done`
- 439.2 Реализация, живой прогон на стенде (отчёт с денежными агрегатами —
  суммы целые, телефоны замаскированы), выпуск по релизному поезду.
  Пост-релизная проверка супервизора: фидбек #59 отмечен разобранным. — `done`

## Этап 436. report_problem: не терять фидбек при невалидном вызове — `done`

Источник: 23.10.2026 23:55 МСК (bearer 136, account 51) — вызов
`report_problem` упал с «Error calling tool» без traceback и без Sentry
(валидация аргументов), фидбек в `agent_feedback_reports` не сохранился.
Единственный случай за 72 ч, но потерянный фидбек — потерянный сигнал.

- 436.1 PRD-расследование: воспроизвести валидационный отказ, выбрать —
  сохранять сырой фидбек с пометкой invalid_partial или отдавать агенту
  ошибку с точным полем и примером исправления (или оба). Красный сторож
  сначала. — `done`
- 436.2 Реализация, живой вызов на стенде (битые аргументы → понятный
  ответ/сохранение), выпуск по релизному поезду. — `done`

## Этап 437. Конверсия оценок Report AI: шкала в ответе сохранённого отчёта — `done`

Источник: метрика 23.10.2026 — оценено 14 из 48 сохранённых (29 %),
reminders выросли до 21; 9 свежих отчётов за сутки висят без оценки.
Напоминание приходит отдельно от момента сохранения — конверсия низкая.

- 437.1 PRD: в ответ сохранённого отчёта (save/report tool) встроить прямой
  призыв оценить результат по шкале 1–10 с явной расшифровкой границ
  (1 — отчет не построился, 10 — решил задачу полностью) и напоминанием про
  необязательный комментарий; оценка через существующий инструмент рейтинга.
  Красный текст-сторож на ответ инструмента. — `done`
- 437.2 Реализация, живой контроль на стенде, выпуск по релизному поезду.
  Пост-релизный замер супервизора: доля оценённых за 7 дней после релиза
  против базовой линии 29 %. — `done`

## Этап 438. Честный real-контур: ложные skip вместо падений — `done`

Источник: разбор супервизора (октябрь 2026) — хелпер `call()` в
`tests/test_e2e_real.py:191-193` конвертирует auth/network ошибки в skip:
агентские прогоны могут прятать реальные падения за скипами; мёртвые opt-in
контуры без env выглядят «зелёными». Владелец 21.10 заметил обман через
скипы у агентов.

- 438.1 PRD: контур, явно запрошенный (env задан), при auth/network ошибке
  обязан падать, а не скипать; «контур не настроен» отличать от «контур
  упал» отдельными исходами; инвентаризация мёртвых opt-in контуров.
  Красная мутация: поддельная auth-ошибка → FAIL, а не SKIP. — `done`
- 438.2 Реализация, прогон mock + real suite, выпуск по релизному поезду. —
  `done`
## Этап 442. Эргономика fields и маппинг 403 Report AI — `done`

Источник: Sentry 29.10.2026. (1) issue 7812664008 — 35 событий
ValidationError `get_admissions`: агенты шлют `fields` как CSV-строку
("id,client_id,...") вместо JSON-массива и получают pydantic-текст без
примера. (2) Разбор серии account 43 (11:48 UTC 29.10): голый HTTP 403 от
ВМ на create_report_ai_job уходит агенту как `Report AI request failed
(unknown)` вместо понятного «нет доступа к Report AI».

- 442.1 PRD: вариант выбран владельцем 29.10.2026 — НЕ парсить CSV
  молча, а возвращать честную ToolInputError с примером правильного
  формата (JSON-массив) и каноническим подмножеством полей. Проверить,
  какие ещё инструменты делят валидатор списковых параметров
  (`OptionalJsonList`/`OptionalFilterList` в filters.py): если паттерн
  общий — править на уровне валидатора одним сообщением, не точечно.
  Маппинг: HTTP 403 от ВМ на report_ai без машинного кода →
  `Report AI request failed (FORBIDDEN). Check access to Report AI with
  the clinic administrator.` Красные сторожа: CSV-строка → ошибка с
  примером (мутация текста краснит тест); 403 без кода → FORBIDDEN
  (мутация маппинга краснит). — `done` 29.10.2026, `c2dfce2`
- 442.2 Реализация, выпуск релизным поездом. Живой контроль на стенде
  после деплоя выполняет супервизор. — `done` 29.10.2026, `c2dfce2`

## Этап 441. Семантика данных ВМ в инструкциях агента (пакет отчётного бота ВМ) — `done`

Источник: пакет инструкций @VetmanagerReportBot (архив от Сироты
27.10.2026, снимок бота на 27.10). Двойной разбор: Codex Luna (founder)
и Codex Sol (critic); супервизор выборочно сверил все 6 ключевых цитат
пакета по vetmanager-extjs @ `789bcb2a34` (= текущий master) — подтверждены:
`taken` = create_date заявки; переходы `in_treatment→accepted→directed`;
лабораторный `payed` = `invoice.status IN ('exec','closed')`; upsert
`lab_result_values` без истории; остаток партии `quantity-written_of_quantity`;
экран сроков годности группирует без party_id. Отчёты разбора — внешний
лог супервизора (logs/mcp/2026-10-27, private-agent-workspace). Важно: часть правил
пакета проверялась авторами на пустой TestDB — переносим как осторожные
ограничения («не трактуй X как Y»), точные формулы/поля в обязательный
интент не вносим. Их SQL-контракт, field_anchors, три preview_rows и
guard-фильтр НЕ переносим — у нас REST job с intent_text.

- 441.1 PRD: раздел «Лабораторные отчёты» в
  `artifacts/report-ai-prompt-helper-short-mcp-2026-06-15.md` (даты заявки/
  результата ≠ взятие пробы и SLA; lab_result_values — последнее значение,
  не история; лабораторное «оплачено» — статус счёта, не деньги);
  Common anchors: `accepted` приёма — текущий обратимый статус, не
  посещаемость и не оплата; Clarifications по деньгам: возвраты со знаком
  минус, аванс ≠ новое поступление, временная база платежа; «зерно
  результата» (счёт/позиция, заявка/анализ) обязательным элементом
  intent_text; после save/confirm — проверка соответствия ответа вопросу
  (колонки, период, клиника, зерно), `saved` ≠ «отчёт верный»; складские
  осторожные ограничения (экран уведомлений о сроке годности ≠ список
  партий; дата партии ≠ снимок на дату; `date_nexttime` ≠ дата вакцинации;
  текущий владелец питомца ≠ владелец на дату события). Правка
  `first_request_examples.py`: «принятые пациенты» и «работают сегодня»
  называют критерий (текущий статус / расписание), не обещают факт;
  должники — с явным критерием знака баланса. Дополнения описаний прямых
  инструментов в `tool_descriptions.py`: `get_admissions` (статусы
  обратимы, accepted ≠ оплата), `get_payments` (отрицательные строки —
  возвраты, аванс ≠ поступление; сверить parent_id по extjs до записи),
  `get_good_stock_balance` (текущий снимок, зерно товар×клиника, не
  партия). Расследование `report_row_types.py`: «остаток» определяется
  денежной колонкой по названию, хотя складской остаток — количество;
  при подтверждении — сторож + фикс. Инвариант фикса (связь с этапом
  439): decimal-значения не должны вернуться под phone-маску, балансовый
  «остаток» клиента не должен потерять денежный тип — нужна
  дизамбигуация складского и балансового контекста, не удаление слова.
  Дополнения владельца 28.10.2026: (1) Sentry 7812664008 — агенты зовут
  `get_medical_card_by_id(id=...)` вместо `card_id=...` (12 событий/сутки):
  принять alias `id` или дать ошибку, называющую верный параметр; красный
  сторож на выбранный вариант. (2) Хелпер: при уточнении обсуждаемого
  отчёта сохранять согласованные метрику/фильтры/период/группировку,
  менять только названное пользователем. (3) Хелпер: в intent_text
  называть тип метрики/роль колонки («сумма оплат, ₽», «число приёмов»).
  (4) Хелпер: согласовать противоречие «сначала уточни счета-vs-деньги»
  и дефолта «исполненные счета без уточнения». (5, P2 опционально)
  `placeholder_resolution_guidance.py`: плейсхолдер связывает строки,
  но не доказывает роль/визит. PRD задаёт красные сторожа для текстов
  хелпера/описаний и матрицу «остаток-деньги vs остаток-количество» для
  report_row_types; red/green выполняется в 441.2. — `done`
- 441.2 Реализация, выпуск релизным поездом. Живой контроль на стенде:
  хелпер отдаётся через get_report_ai_prompt_helper с новыми разделами.
  Сначала красные сторожа из PRD, затем правка и зелёная матрица.
  — `done`

## Этап 440. Наблюдаемость отказов /oauth/token — `done`

Источник: инцидент 26.10.2026 (account 44, облачный Claude). Scheduled-раннер
claude.ai с 05:13 до 05:21 МСК получил 11 отказов `POST /oauth/token` → 400
с разных egress-IP; коннектор у пользователя перешёл в «переподключить».
Диагностика заняла ~час ручной археологии по access-логам и SQL, потому что
код ошибки (invalid_grant / invalid_request / unsupported_grant_type),
client_id и grant_id никуда не пишутся — ни в лог, ни в метрики.
Причина инцидента: раннер предъявлял refresh-токен отозванного гранта
(отключение 21.10, новый грант выдан 21.10 16:38 и работает) — выяснено
только ручной сверкой.

- 440.1 PRD: при отказе /oauth/token писать в лог и в Prometheus
  `vetmanager_oauth_token_errors_total{error,grant_type}` (без значений
  токенов — только коды ошибок, client_id, grant_id); учесть и
  authorization_code-ветку. Отдельный случай-маркер: invalid_grant по
  refresh-токену отозванного гранта, у которого есть живой грант-наследник
  (тот же account+client) = «пользователь переподключился, а клиент остался
  на старом» — это повод для связи с пользователем. Маркер НЕ шумный
  (решение владельца 26.10.2026): отдельная метрика
  `vetmanager_oauth_stale_grant_refresh_total` + дедупликация сигнала
  (не чаще 1 раза в сутки на account, агрегировать в сводку, не слать
  Telegram-алерт на каждое событие). Красный сторож: вызов с битым
  refresh-токеном даёт строку лога/метрику с конкретным кодом; вызов по
  отозванному гранту с наследником поднимает stale-маркер. — `done`
- 440.2 Реализация, живой контроль на стенде (битый refresh → видимый код
  ошибки), выпуск по релизному поезду. — `done` 30.10.2026
## Этап 443. Расследование: таймауты get_medical_cards_by_date (#140, #142) — `done`

Источник: фидбеки #140 (20.10, bug) и #142 (21.10, bug, high): один день
примерно с 10 картами таймаутится даже при `limit=10`, хотя прямой REST клиники
в другом окружении отвечал. Жалобы пришли после 398, но до 403; события
таймаута медкарт продолжились и после 403 (Sentry PYTHON-24, 26.10).
Расследование: [PRD/этап-443-таймауты-медкарт.md](PRD/этап-443-таймауты-медкарт.md).

- 443.1 Собрать фактуру Sentry, логов и кода, ранжировать гипотезы и план,
  без реализации. — `done` 29.10.2026
- 443.2 Один автоматический retry при таймауте разрешения хоста ВМ. — `done` 30.10.2026 (покрыт хотфиксом 448, проверен сторожем)
- 443.3 Подсказка при таймауте медкарт: обход через per-pet
  `get_medical_cards` с фильтром `date_create`. — `done` 30.10.2026
- 443.4 Алерт на всплеск таймаутов разрешения хоста ВМ. — `done` 30.10.2026
  Внешний монитор проверяет каждые 5 минут три правила: `billing_primary` —
  `billing_api` >10 сетевых сбоев за 30 минут, `host_resolution` — ≥3
  окончательных отказов за 30 минут, `host_resolution_6h` — ≥3 окончательных
  отказов за 6 часов. Доставка — в VetmanagerVPS, троттлинг — 30 минут на ключ;
  третье правило добавлено в 21:50 МСК. Replay `billing_primary` на доступной
  15-дневной истории подтвердил два реальных эпизода без ложных срабатываний;
  replay `host_resolution` невозможен без счётчика до деплоя. Heartbeat не менялся.
- 443.5 Измерить фазу сбоя и воспроизвести сопоставимый read-only запрос;
  по результату решить вопрос per-tool бюджета и внутренней пагинации. — `done` 05.11.2026
  Исторических фаз resolve/заголовки/тело за 20–21 и 30.10 нет. Замер
  супервизора по Prometheus с деплоя 30.10 21:45 МСК до 05.11 ~12:30 МСК
  (6,7 суток): `get_medical_cards_by_date` — 1220 вызовов, 1 timeout (0,08 %;
  04.11 08:05 UTC, аккаунт 53, внутри пачки параллельных вызовов), средняя
  длительность 0,17 с, максимум 30,5 с; разрешение хоста — 507 успешных,
  0 окончательных отказов, средняя 0,33 с; `billing_api` connect_timeout — 10
  (5 эпизодов, все спасены фолбэком 448). Раздельной метрики фаз
  заголовки/тело в коде нет, но картина не требует её: проблема 20–21.10 и
  30.10 была в разрешении хоста и закрыта 443.2/448. Решение: per-tool бюджет
  и внутреннюю пагинацию медкарт не меняем. Вернуться, если доля timeout
  медкарт превысит 1 % за неделю или придёт новый фидбек.

## Этап 444. Проекции fields на get_invoice_documents_by_period и медкарты (#141) — `done`

Источник: фидбек #141 (20.10). Распространить отлаженный на
`get_admissions`/`get_invoices`/`get_clients` механизм `fields` на
`get_invoice_documents_by_period` и `get_medical_cards*`: канонические имена,
`identifier_aliases`, `LIST_FIELDS`, сторожа; проверить формы ответов и
сохранение очистки данных до проекции. Проекция сокращает объём ответа,
но сама по себе не сокращает латентность ВМ из этапа 443.

- 444.1 PRD: матрица инструментов, допустимых полей и ответа. — `done` 30.10.2026
- 444.2 Реализация, красные сторожа и живые вызовы. — `done` 30.10.2026
## Этап 445. Фильтр по врачу в аудите медкарт (#144) — `done`

Источник: фидбек #144 (24.10). Сверить `doctor_id`/`user_id` и REST-фильтр
с `artifacts/vetmanager_openapi_v6.json` и
`artifacts/api_entity_reference-ru.md`, не домысливать контракт. В текущем
коде `get_medical_cards_by_date` уже принимает `doctor_id`, а этап 416
подтвердил фильтрацию на тестовом контуре; сначала выяснить, что именно
остаётся непокрытым в сценарии #144.

- 445.1 Разобрать фидбек и существующий контракт; если пробела нет,
  закрыть как дубликат без кода. — `done` 30.10.2026 (не дубликат: пробел обнаружимости)
- 445.2 При подтверждённом пробеле — PRD, сторож и точечная реализация. — `done` 30.10.2026
## Этап 447. Файлы пациента: s3-ссылки из описания медкарты (#143 частично) — `done`

Источник: фидбек #143 (22.10) и решение владельца по созвону. Полный
инструмент чтения файлов ждёт API ВМ (432.1). Публичные ссылки на файлы
в HTML-описании медкарты агент может открыть напрямую. Этап 432.2 уже
добавил близкую подсказку; проверить опубликованные описания и выяснить,
нужна ли более явная формулировка про s3-ссылки.

- 447.1 Сверить текущие описания инструментов медкарт/хелпера с #143. — `done` 30.10.2026
- 447.2 Если подсказка недостаточна — уточнить описание со сторожем;
  не обещать доступа к закрытым ссылкам. — `done` 30.10.2026

## Этап 448. Хотфикс разрешения хоста клиники при TLS-сбое billing (#147) — `done`

Авария 30.10.2026: TLS ClientHello из контейнеров не доходит до основного
`billing-api.vetmanager.cloud`; все инструменты с данными отказывают.
Порядок: классический TLS key share к `.cloud`, при транспорте/5xx — alias
`.ru`, при транспортной недоступности обоих — проверенный и коротко
кэшированный origin: без ключа проверить REST на `{domain}.vetmanager2.ru`,
при редиректе/404 проверить `{domain}.vetmanager.ru` и его безопасный редирект.
Негативный ответ billing
запрещает догадку. Выпуск: красный тест, полный mock suite, сильное ревью
committed diff Astra + Opus, push main, зелёный CI/Deploy Prod, живая проверка.

- 448.1 Реализовать и выпустить хотфикс; связать #147 после проверки. — `done` 30.10.2026
- 448.2 Писать WARNING о 5xx основного billing и успешном разрешении через резерв; выпуск с повторными гейтами. — `done` 30.10.2026

Приоритет очереди (решение владельца 15.10.2026): **391 → 392 → 393 → 387 →
388 → 389 → 390**, затем новые **395 → 396 → 397 → 398 → 399**; 358 ждёт ВМ.
Решения владельца 15.10.2026 по находкам аудита: F8 (единый конверт пагинации)
не делать — конверт доводится точечно в агрегатах; F16 (слияние пар
get_X/get_X_by_id и справочников) отклонено — ломающее изменение каталога;
F12 закрыта как артефакт прав демо-токена (пишущие инструменты существуют).

Очередь 16.10.2026 (решение владельца): **400 → 401 → 402 → 403**; 404 —
наблюдение с датой пересмотра. 358 по-прежнему ждёт API Ветменеджера.

Очередь 17.10.2026 (решение владельца): **408 → 409** — запуск по команде
владельца; 403 (~23.10) и 405 (30.10) календарные.

Очередь 17.10.2026 №4 (решение владельца): **415 → 416 → 417** — новые
этапы из фидбека и оценок агентов; запуск по команде владельца, схема —
релизный поезд (ветка `dev/roadmap-415-417`). Проверка супервизора тем же
решением: фидбек #135 покрыт этапом 399 (fields/compact/include +
агрегаты daily brief), KI 80 fixed — новых этапов не требуется.

Очередь 17.10.2026 №3 (решение владельца): **414 → 408 → 409 → 410 → 411 →
412 → 413** — релизный поезд: 414 в main (инфра), затем разработка 408–413
в ветке `dev/roadmap-408-413` без деплоя по ходу; после 413 — merge в main
супервизором, деплой, наблюдение 30 минут.

Очередь 17.10.2026 №2 (решение владельца, блок 6 разбора аудита согласован):
**408 → 409 → 410 → 411 → 412 → 413**; 403/405 календарные, 358 ждёт ВМ.
Этапы 410–413 родились из разбора внешнего аудита 16.10.2026 (двойная
проверка по коду mcp c143706+ и extjs 6fbabdc452); все факты вписаны в этапы,
внешние ссылки для прогона не нужны. Отклонено тем же решением: F8 (единый
конверт пагинации — повторно), F16 (слияние get_X/get_X_by_id — повторно),
F15 (клиника-wide вакцинации — рецепт через Report AI вместо инструмента),
N5 (публичные ссылки выгрузок — дизайн с митигациями, отложено), N4
(предупреждение work_title — по дизайну 390). F4: pet_id в get_medical_cards
остаётся обязательным (тяжёлые чтения, этап 398) — решается навигацией в 411.

Очередь 19.10.2026 №2 (решение владельца): **418 → 419 → 420** — прогон
кодексом релизным поездом; 403 (~23.10) и 405 (30.10) календарные;
358 ждёт ВМ.

Очередь 20.10.2026 (полное super-review stage 420, исходники и фокусные
проверки перепроверены): **422 → 423 → 424 → 425 → 426 → 428 → 429**.
Этап 421 (UniSender) выведен из роадмапа в идеи решением владельца 20.10.2026.
Этап 427 решён владельцем 23.10.2026 и включён в поезд (решения — в секции
этапа). R10 не создаёт
дубликат: его acceptance добавлен в этап 403. Отчёт и доказательства:
`artifacts/review/2026-10-20-full-stage-420.md` (R1–R10).

Очередь 21.10.2026: **430** — заведён супервизором по фактам прода (Sentry
7795893973), запуск по команде владельца.

Очередь 23.10.2026 (решение владельца по итогам интервью с пользователем
22.10.2026): **431 → 433**; 432.2 может ехать в любом поезде, 432.1 ждёт
API Ветменеджера. Запрос партнёру по файлам не отправляем (решение
владельца — другие команды, ничего не передавать).

Очередь 23.10.2026 №2 (решение владельца): поезд `dev/roadmap-432-403` =
**432.2 → 403 → 434 → 427** (427 утверждён владельцем 23.10 и включён
в тот же поезд).

Очередь 24.10.2026 (решение владельца): **435 → 436 → 437 → 438**.

Очередь 26.10.2026 (решение владельца): **439** — запуск по команде
владельца.

Очередь 26.10.2026 №2 (решение владельца): **440** — наблюдаемость
OAuth-отказов; источник — разбор инцидента account 44 (26.10.2026).

Очередь 27.10.2026 (решение владельца): **441** — семантика данных ВМ в
инструкциях агента по пакету Сироты; запуск по команде владельца.

Очередь 29.10.2026 (решение владельца): **442** — честная ошибка для
CSV-строки в fields + маппинг голого 403; запуск по команде владельца.

Очередь 29.10.2026 №2 (решение владельца): **443 → 444 → 445 → 447 → 446** —
из триажа 8 неразобранных фидбеков. Источник всех этапов —
`agent_feedback_reports` прода со статусом `new`.

## Этап 449. Синоним `id` в инструментах `*_by_id` (PYTHON-2D) — `done`

Источник: Sentry PYTHON-2D, 39 событий 26–31.10.2026. Клиент Codex
(`codex-mcp-client/0.162.1`, токен 47, аккаунт 6) вызывает `get_admission_by_id`
с `{"id": N}`, а параметр называется `admission_id`. Получается ValidationError,
и после неё клиент повторяет вызов с правильным именем. Это примерно 1 вызов
из 20 у этого клиента. Контракт верный: все `*_by_id` используют
именованные параметры (`admission_id`, `cassa_id`, `doc_id`…), но для модели
естественнее `id`, и каждый промах стоит лишний раунд.

- 449.1 Принимать `id` как синоним основного параметра во всех `*_by_id`,
  не меняя основного имени в схеме. При обоих аргументах с разными
  значениями — понятная ошибка. Сторож: каждый `*_by_id` принимает `id`.
  Решение владельца 31.10.2026: в очередь, без отдельного поезда. — `done` 05.11.2026

Реализация и отдельные живые вызовы проверены в ветке `dev/roadmap-449-451`;
после зелёного real suite и merge владелец наблюдает PYTHON-2D для
`get_admission_by_id({"id": N})`.

Супервизор разрешил один новый create на тестовом стенде без разбора
неопределённого POST предыдущего прогона. Повторный полный real suite на
кодовом SHA `e85e852` завершился зелёным: 117 passed, 0 failed;
экспорт, сценарии 396 и 410, живые проверки 449 и 451 прошли.
Выпуск: merge `e264458`, Deploy Prod 42018635070 зелёный 05.11.2026. Проверка
супервизора на production-образе: числовые ячейки CSV не маскируются, телефон
в текстовой колонке маскируется; 403 с `observed_error_code=FORBIDDEN` даёт
сообщение о доступе; `get_admission_by_id({"id": 1})` проходит валидацию,
конфликт `id`/`admission_id` отклоняется. #149 → known issue #90 fixed,
Sentry PYTHON-1C resolved. Наблюдать PYTHON-2D по `*_by_id`.

## Этап 450. CSV-экспорт: денежные суммы маскируются как телефон (#149) — `done`

Источник: фидбек #149 (03.11.2026, аккаунт 34, токен 142,
`get_report_export_download`, medium/bug). В CSV-экспорте обезличенного
отчёта дробная часть агрегированной денежной суммы массово заменяется на
`[redacted-phone]`; в `get_report_ai_job_data` та же колонка числовая.
Этап 439 снял маскировку сумм в данных задания Report AI, но экспорт
обезличивается отдельным путём. Агент не может сверить суммы и посчитать
распределения.

- 450.1 Числовые значения (суммы, количества, дробные числа с точкой или
  запятой) в CSV-экспорте не маскируются телефонной маской; настоящие
  телефоны в текстовых колонках по-прежнему маскируются. Поведение экспорта
  и `get_report_ai_job_data` по одной колонке совпадает. Красные сторожа:
  длинная дробная сумма остаётся числом; телефон в текстовой колонке
  остаётся замаскированным. После выпуска — `resolve-report 149`. — `done` 05.11.2026

Реализация и отдельные живые вызовы проверены в ветке `dev/roadmap-449-451`;
после зелёного real suite и merge владелец сверяет выгрузку аккаунта 34 с
данными задания и закрывает #149 при подтверждении.

## Этап 455. Аналитика пилотов: периодные позиции и ожидание Report AI — `done`

Срочный hotfix по поручению владельца 10.11.2026: лимит20 внутренних GET
обрывал даже дневную выборку, а Report AI прекращал ожидание через30с.
Общий внешний бюджет30000 MCP-вызовов на один запрос задаёт bot-panel;
внутренний предел1000 RESTGET одной периодной выборки — отдельный счётчик.

- 455.1 Контракт и реализация:1000 внутренних GET/1800с периода,
  честный limited, ожидание Report AI до1800с, consent/no-duplicate. — `done`
- 455.2 Проверки, ревью, hotfix в main, зелёный CI, штатный деплой
  и пост-релизная проверка исходного запроса. — `done`

## Этап 452. Кабинет: перезагрузка при опросе активации стирает форму выпуска токена — `done`

Источник: жалоба 10.11.2026, аккаунт 53, ключ 121; повтор фидбека #139.
Страница учитывает использование действующего доступа, а опрос — любое
историческое `auth_succeeded`, включая отозванный или истёкший ключ.
При новом неиспользованном ключе состояния расходятся, перезагрузка каждые
15 секунд стирает введённые данные и сворачивает секцию выпуска ключей.

- 452.1 PRD и архитектурное ревью: единая семантика состояния страницы и
  опроса, безопасное обновление при работе с формами. — `done`
- 452.2 Исправление и красные сторожа: история отозванного ключа не
  активирует новый; заполненная форма не вызывает перезагрузку;
  OAuth и первый запрос сохраняют рабочий переход в ready. — `done`
- 452.3 Проверки, сильное ревью, зелёный CI, merge, штатный деплой и
  пост-релизная проверка без ручных правок production-конфигурации. — `done`

## Этап 453. Диагностика handshake MCP по аккаунту — `done`

Источник: разбор 09.11.2026, аккаунт 53. Нельзя установить, обращалась ли
задача клиента к серверу: initialize/tools/list не привязаны к аккаунту,
причина HTTP 400 не видна в диагностике.

- 453.1 Спроектировать обезличенную диагностику initialize/tools-list:
  метод, канал и исход авторизации, установленный account_id, версия
  протокола, HTTP-код, ограниченная причина отказа, время, request_id;
  без токенов и персональных данных, с метрикой по исходам. — `done`
- 453.2 Проверить приёмку: по account_id и окну времени за минуту видно,
  были ли handshake и чем они закончились. — `done`

## Этап 454. HTTP 401 + WWW-Authenticate на невалидный или истёкший bearer — `done`

Источник: воспроизведение 09.11.2026 с несуществующим bearer: initialize и
tools/list отвечают 200, whoami — 200 с result.isError=true; challenge
присутствует только в `_meta["mcp/www_authenticate"]`, заголовка нет.
Перед реализацией сверить транспортный контракт с MCP Authorization 2025-11-25.

- 454.1 PRD и исправление транспортного отказа: HTTP 401 с
  WWW-Authenticate при невалидном или истёкшем bearer. — `done`
- 454.2 Проверить автоматическое обновление истёкшего OAuth access при
  живом refresh и повтор read-запроса; совместимость постоянных ключей,
  текущих клиентов и публичного discovery. — `done`

## Этап 456. Report AI: ложная маскировка номенклатуры и числовых агрегатов (#156, #160) — `done`

Источник: read-only triage 10.11.2026. #156 сообщает о маске числовых
количеств и названий номенклатуры в строках Report AI; human-feedback #160 —
о маске названий комбинаций, но ещё не установлен слой (строки задания или
CSV). Выпущенный этап 455 снял предел чтения периодных позиций и продлил
ожидание Report AI; он не проверял эти симптомы. Этапы 368/439/450 покрыли
известные числовые формы, однако не доказывают этот случай. Нельзя ослаблять
очистку текста общим флагом: реальный телефон/имя обязан остаться скрытым.

Сообщение владельца №153 от 11.11.2026 — **свидетельство владельца**, а не
воспроизведённый дефект: он сверил полным токеном с исходным отчётом и сообщил,
что MCP скрыл 13 уникальных названий. Девять названий комбинаций, которые
должны войти в тестовый пример ровно в таком виде:

- АСТЕРИОНОМ DHPPi LR (соб) вакцинация
- ИСПОЛЬЗОВАНИЕ Ш РМ НА ПРИЕМЕ
- Мелоксиветом OR 0,2 для кошек лечение
- Мелоксиветом OR 1,0 для собак лечение
- ОБРАБОТКА ОТ ЭКТОПАРАЗИТОВ (СЕЛАФОРТ)
- РЕНТГЕН СЕРИЯ СНИМКОВ (НЕОГРАНИЧЕННОЕ КОЛИЧЕСТВО) С ОПИСАНИЕМ
- СТАЦИОНАРНЫЕ РМ использование
- ТЕСТ-ЭКСПРЕСС НА ПАНЛЕЙКОПЕНИЮ AГ
- ФИКС ОВГ КОШКИ (полостная)

Ещё четыре позиции:

- Анестезия II категории сложности
- Анестезия IV категории сложности
- Катетер ЦВК ТРЕХКАНАЛЬНЫЙ
- ХН Шапочка Шарлотта

Требуемая проверка: в подтверждённой изолированной тестовой БД создать один
фиксированный период с 9 синтетическими строками комбинаций и 4 синтетическими
строками позиций — по одной на каждое название выше. У записей должны быть
только технические идентификаторы, нейтральные даты, количества и суммы; без
реального клиента, питомца, сотрудника, контакта, свободного текста или данных
клиники. До подтверждения этого тестового контура не создавать Report AI job
и не обращаться к production. После подтверждения построить один и тот же
полный отчёт напрямую в источнике и через MCP; сравнить весь результат, а не
наличие выбранных строк: набор и порядок колонок, число и порядок строк, все
безопасные значения, агрегаты и флаги полноты. Допустимы только заранее
зафиксированные транспортные недетерминированные поля и документированное
преобразование числового типа; все 13 строк должны совпасть с источником
посимвольно. Отдельный отрицательный сторож в той же фикстуре обязан
подтверждать маскирование добавленного синтетического телефона и ФИО, чтобы
сохранение номенклатуры не ослабило деперсонализацию.

- 456.1 Снять безопасную форму обоих случаев и определить слой/тип колонки;
  не извлекать строки, имена, контакты или данные клиники в репозиторий. — `done`
- 456.2 Исправить подтверждённую локальную ложную маску: красные сторожа
  «номенклатура и агрегат сохранны» и «телефон/ФИО скрыты», затем точечная
  реализация и живая проверка на подтверждённом devtr6. — `done`

## Этап 457. Report AI: семантическая проверка скидок, периодов и auto-match (#92, #93, #151–154) — `done`

Источник: read-only triage 10.11.2026. Отчёты говорят о разных рисках:
формуле скидки, отклонении/переформулировке intent, календарной границе и
автоматическом подборе прежнего отчёта. Общий fingerprint не доказывает общую
причину; #155 снял лишь гипотезу о потере оплат в день среза. До
воспроизводимого контракта нельзя ни объединять жалобы, ни называть Report AI
источником финансовой истины.

- 457.1 Сопоставить безопасные результаты при одинаковых периоде, статусах,
  зерне и `DISTINCT`; зафиксировать, что принадлежит MCP, а что конструктору
  Ветменеджера. — `done`
- 457.2 Отдельно проверить контракт отказа от `existing_report_matched`:
  текущий `reject_report_ai_job_candidate` объявлен только для
  `needs_confirmation`; не добавлять путь без подтверждённого upstream API. — `done`
- 457.3 По результату выбрать один исход: MCP-PRD, known issue с обходом или
  эскалация владельцу конструктора. — `done`

## Этап 458. get_clients: минимальная scalar-проекция не проходит (#150) — `done`

Источник: #150 (05.11.2026): `fields=[id,status]`, `include=[]`, limit=1
отказывает на неизвестном вложенном поле на двух подключениях, тогда как
`compact=true` даёт счётчик. Нельзя снимать fail-closed проверку неизвестной
структуры без воспроизведения её безопасной формы.

- 458.1 Воспроизвести на заранее выбранных контурах и определить поле/форму
  drift без выгрузки клиентских данных. — `done`
- 458.2 При подтверждении: PRD, красный сторож минимальной проекции и
  отрицательный сторож неожиданного вложенного поля; затем точечная правка. — `done`

## Этап 451. Report AI: 403 с кодом FORBIDDEN уходит агенту как unknown (PYTHON-1C) — `done`

Источник: Sentry PYTHON-1C, событие 31.10.2026 17:59 UTC, аккаунт 55. В логе
`report_ai_outcome_code code=FORBIDDEN`, а агент получил «Report AI request
failed (unknown).» Маппинг этапа 442 закрыл голый HTTP 403 без машинного кода;
403 с наблюдённым кодом FORBIDDEN, по всей видимости, до ветки FORBIDDEN не
доходит. Гипотезу проверить в коде до правки.

- 451.1 Любой отказ доступа Report AI (HTTP 403 с кодом FORBIDDEN или без
  кода, на создании и на чтении задания) отдавать агенту понятной ошибкой
  «нет доступа к Report AI, проверьте права с администратором клиники».
  Остальные коды не меняются. Красный сторож: 403 с кодом FORBIDDEN на
  create_report_ai_job → не `unknown`. — `done` 05.11.2026

Реализация и отдельные живые вызовы проверены в ветке `dev/roadmap-449-451`;
после зелёного real suite и merge владелец проверяет событие PYTHON-1C на
production и отсутствие нового `unknown` для `FORBIDDEN`.

## Этап 460. Медкарты: проекция recommendation теряет текст (#168) — `done`

Источник: #168 (13.11.2026, high). Публичная проекция принимает
`recommendation`, а исходная медкарта содержит `recomendation`; значение
молча пропадает из `get_medical_cards_by_date`. Нужен узкий контрактный
фикс без ослабления очистки ПДн и без непроверенного изменения write-API.

Checkpoint на 14.11.2026: WIP сохранён только в
`/home/otis/myprojects/vetmanager-mcp-460` (`list_projection.py`, PRD 460,
два тестовых файла, Roadmap и AssumptionLog). Онбординг 1.2 и PRD-гейты
подтверждены; красная мутация дала 3 failed, после восстановления 10 passed.
Живая read-only проверка всех трёх инструментов зелёная. Полный mock:
4598 passed, 3 skipped, exit 0. Полный real: 114 passed, 4 failed,
19 skipped-not-configured, exit 1; тест 460 внутри него прошёл. Отказали
`test_real_nonexistent_client_raises`, stage276 export, stage389 pages и
stage396 Report AI. Причинность правкой 460 не установлена, но красный гейт
запрещает commit, committed-diff review и push. Worktree не удалять.

После полного зелёного real suite в этапе 459 вернуться к сохранённому WIP,
повторить требуемые проверки на финальном SHA, выполнить committed-diff
Spark → Astra + Opus и только затем push рабочей ветки. Merge/deploy,
production smoke, час мониторинга, дашборды и исходная проверка #168 — куратору.

Продолжение 16.11.2026: этап возобновлён на чистой ветке от main
`44c7e379a5e5d7d9a788f1038b29aa0ca05e0932`; сохранённый WIP переносится
адресно, все применимые проверки проходят на новом checkout. Прежние
результаты полного mock и real не засчитываются за этот checkout.
Новый red/green и fast пройдены; pre-review Spark → Astra + Opus выявило
и устранило риск вывода клинического текста при отказе live-теста. Полный
default: 4823 passed, exit 0. Все восемь изолированных real групп и
aggregate: 138/138 passed, без skip/failure, cleanup 0; live GET/200 всех
трёх инструментов подтверждён безопасным ответом. Остались финальный
аудит, commit, committed-diff review и push рабочей ветки. После push
PR/merge/deploy/monitoring и исходную проверку #168 выполняет куратор.

- 460.1 PRD и Architecture Critique: безопасная нормализация для всех
  списочных инструментов медкарт, совместимость полного ответа и write
  контрактов. Красный сторож: `fields=[id,recommendation]` возвращает текст
  рекомендации; description и очистка ПДн не регрессируют. PRD и evidence
  гейтов проверены новым исполнителем. — `done`
- 460.2 Реализация, полные проверки, живой read-only вызов на стенде,
  ревью и push рабочей ветки. Merge/deploy и исходная проверка #168 —
  куратору. — `done`

## Этап 459. Стабилизация real suite devtr6 — `done`

15.11.2026, после трёх узких исправлений четыре ранее красных узла
прошли отдельно (4 × 1 passed), focused — 5 passed. Fast:
**4772 passed/3 skipped/162 deselected за 668,43 с**; это baseline для
465, не выполнение цели ≤3 минут. Полный default после аудита:
**4791 passed/3 skipped/143 deselected за 1522,21 с**; PostgreSQL:
**6 passed/0 skipped**. Восемь новых real groups последовательно:
read 76, auth-web 20, write-restore 6, workers 14, report-ai 15,
report-ai-420 2, report-ai-422 1, export 3; aggregate **137/137 unique**,
0 failures/skips, cleanup 0. Общий runtime fingerprint:
`c19194f590033195965b1c5b77f072361b82ed0617f2f49e68da312f0b46e4a4`.
Evidence: `stage459-resume-20261115/` и `stage466/baseline/` во внешнем
review-evidence каталоге. Следующий обязательный этап — 465 до 460–464.

15.11.2026, финальный после transport.abort runtime baseline: семь
последовательных новых групп auth-web 20, write-restore 6, workers 14,
report-ai 15, report-ai-420 2, report-ai-422 1, export 3 — все passed,
0 skips, cleanup 0, ownership errors пусты. Вместе с read 76 aggregate
`aggregate-collect-be6366666fd8` green: **137/137 unique, 0 skips**,
один runtime/dependency/manifest, cleanup 0. Standard default/mock затем
**4789 passed/4 failed/1 skipped/143 deselected**, cleanup 0: wheel
allowlist, billing fake и известный красный pending-loop candidate guard.
PostgreSQL **6 passed**, cleanup 0. Default gate блокирует 459/release;
неповторённый красный запуск увеличил счётчик до **7/10**. Исправлений,
real монолита, commit/push/deploy не было.

15.11.2026, ровно одна адресная real `read` после resolver transport.abort
fix: `stage466/baseline/read-48b5bfd95018`, **76 passed/0 failed/0 skips**,
JUnit/outcome/shard/summary полные, все runner steps и cleanup exit 0.
Прежний warning node прошёл; ResourceWarning 0, session ownership errors
пусты, 76 per-node transport и resource diagnostics 0600. На этой попытке
TLS cancellation warning устранён; live proxy tunnel/SOCKS и диапазон
версий остаются непроверенными. Старые семь shards runtime-stale, passes
не импортировать. Счётчик 6/10, release blocked; других групп не было.

15.11.2026, v5 resolver-only transport backend после чистого post-budget
Spark design scout реализован test-first. Исходный TLS handshake red
1 failed/2 passed стал **3 passed**, 0 socket identities/ResourceWarning;
abort mutation red 1 failed, backend guards 5 passed, совмещённые
closed-loop/inflight/reset/AnyIO **26 passed**. Code Spark scout valid `[]`.
Стандартный AsyncClient/proxy mounts сохранены; deadline/VM pool не менялись.
Runtime fix инвалидирует все real shards; real read не запускалась.
6/10, release blocked до одной адресной read и остальных gate.

15.11.2026, v4 post-budget Spark scout подтвердил high: публичный
`TransportSocket.shutdown(SHUT_RDWR)` не закрывает fd/asyncio transport,
поэтому не устраняет ResourceWarning от unclosed socket/transport.
`stage459-transport-backend-v4/design.md` отклонён до runtime/tests;
сильную пару не запускали. Счётчик 6/10, release blocked. Следующее
решение должно управлять самим transport ownership, а не только shutdown.

15.11.2026, v3 post-budget Spark scout подтвердил high до реализации:
`SocketAttribute.raw_socket` на установленном AnyIO/asyncio возвращает
`TransportSocket` без `close()`, поэтому предложенное синхронное raw close
невыполнимо. Внешний `stage459-transport-backend-v3/design.md` и scout
evidence сохранены; сильную пару после исчерпания бюджета не запускали.
Runtime/tests/real не менялись, 6/10, release blocked. `transport.abort()`
требует отдельного причинного design/решения куратора.

15.11.2026, Architecture Critique v2 остановлен до runtime: standard
AsyncClient + замена `_network_backend` прямого/proxy pool сохраняет env
proxy discovery в установленном HTTPX, но cleanup дизайн не закрыт.
Spark valid high/medium, Astra valid `[]`, Opus valid **3 high/4 medium**.
Подтверждённые high: нет времени на close в уже истекшем deadline,
конфликт re-raise cancellation с cleanup failure, отсутствует владелец
pending close task до reset/loop shutdown. Оба валидных strong слота
Architecture/PRD gate (v1/v2) потрачены; третий запрещён. Runtime/tests/real
не менялись, 6/10, release blocked. Следующий design требует решения куратора.

15.11.2026, transport-level architecture gate остановлен до runtime:
внешний `stage459-transport-backend/design.md`, Spark candidate medium,
Astra valid `[]`, Opus valid **high**: HTTPX отключает env proxies при
`transport=`, resolver-only adapter меняет production routing. High
подтверждён исходником установленной 0.28.1, поэтому design отклонён;
остальные Opus medium требуют уточнений. Runtime/tests/real не менялись,
6/10, release blocked. Следующий design должен сохранять proxy semantics.

15.11.2026, предложенный перенос deadline во внутренний HTTPX timeout
test-first проверен и **не принят**: аргументный guard 2 red → 2 green,
но полный локальный TLS guard остался 1 failed/2 passed. После двух
последовательных handshake один клиентский socket ещё оставался и дал
ResourceWarning: внутренний timeout первого источника не закрывает stream,
отменённый reset во втором. Runtime-кандидат откатан, прежний красный
candidate guard удалён из WIP, evidence сохранён. Real read не запускалась,
счётчик 6/10, release blocked; нужен transport-boundary fix.

15.11.2026, разрешённый минимальный `_bounded_get` close-on-cancel
test-first кандидат **не прошёл** решающий TLS guard: unit red 3 failed,
кандидат unit green 3 passed, но настоящий handshake **1 failed/2 passed**,
две клиентские sockets и 4 ResourceWarning после успешного reset сохранились.
Кандидат runtime полностью снят, real read/другие группы не запускались.
Требуется решение куратора об исправлении cancellation cleanup на границе
transport/httpcore или совместимой зависимости; 6/10, release blocked.

15.11.2026, offline TLS loopback guard локализовал новый причинный путь:
handshake timeout через `_bounded_get`/`asyncio.wait_for` оставляет две
клиентские socket/transport после успешного resolver reset без ExceptionGroup;
GC/unraisable даёт 4 ResourceWarning. Headers-timeout и успешный TLS контроль
зелёные (2 passed). Test-only закрытие stream при `CancelledError` в
httpcore `AnyIOStream.start_tls` делает handshake guard зелёным (1 passed),
0 оставшихся sockets/warnings. Runtime/dependency не менялись; real warning
может иметь этот же класс, но точное тождество случая не доказано. 6/10,
release blocked; решение о минимальном fix — следующий шаг куратора.

15.11.2026, офлайн loopback integration настоящего resolver path: два
последовательных источника через httpx/AnyIO, отмена shielded caller при
ожидании второго ответа, затем успешный reset без ExceptionGroup. Финальный
изолированный тест **1 passed**, три новых socket inode исчезли, GC/pytest
unraisable не дали ResourceWarning; JSON 0600. Реальный warning этим не
воспроизведён и owner не доказан. Один промежуточный непреднамеренный red
произошёл только из-за повторной записи append-only evidence filename;
итоговый счётчик **6/10**. Runtime без изменений, новых real groups нет.

15.11.2026, диагностика красной read без новых real запусков: warning fd 10
совпадает с resolver connection/task, VM connection имеет иной fd.
В JUnit нет `Billing resolver client cleanup failed` или `inflight cleanup
did not finish`; момент предупреждения относительно reset не установлен.
Офлайн candidate guard с cancel-resistant task и двумя соединениями на owning
loop после bounded wait намеренно красный (1 failed): после явного cleanup failure задача и
client сохранены, поэтому закрытие owning loop в таком состоянии опасно.
Это структурный риск, не доказанная причина данной read. Существующие
resolver/closed-loop/reset guards 21 passed. Runtime не менялся; 5/10,
release blocked. Следующая real read только после причинного решения куратора.

15.11.2026, новый baseline после runtime invalidation остановлен на первой
`read`: `stage466/baseline/read-0b140abb0663`, **75 passed/1 failed/0 skips**
из 76, real-group/CLI exit 1, cleanup 0; JUnit/outcome/shard/summary и
153 technical JSON 0600 сохранены. Красный node
`test_missing_client_marker_is_not_returned_as_client` получил
`ResourceWarning` через pytest unraisable collector; session ownership
errors пусты. По стоп-условию остальные семь groups и aggregate не
запускались, read не повторялась. Счётчик **5/10** (было 4/10), release
blocked; прежние real passes не импортированы.

15.11.2026, test-only fake billing Client получил `close()` с
`is_closed=True`; TLS assertions сохранены, production reset не менялся.
Исходные три адресных tests: 1 passed/3 errors (первый teardown,
два следующих setup), после правки вместе с reset guards **18 passed**;
Ruff/structure/diff 0. Один полный isolated default/mock теперь
**4783 passed, 1 skipped, 143 deselected**, exit/cleanup 0; PostgreSQL
**6 passed, 0 skipped**, exit/cleanup 0. Счётчик **4/10** без изменения.
Manifest fingerprint: `test_stage448_billing_fallback.py` не входит ни в
одну real group; изменение fake не делает read stale. Однако предыдущая
runtime правка reset оставила **все восемь** latest real shards stale по
runtime fingerprint (test fingerprints всех восьми совпадают). Одна read
не сделала бы aggregate валидным; лишний real запуск и заведомо красный
aggregate не выполнялись. Исторический 137/137 остаётся evidence прошлого
runtime, release blocked до восьми свежих shards и aggregate.

15.11.2026, runtime fix reset VM pool/billing resolver: async clients закрываются
через `aclose`, sync test clients через `close`; без метода/при ошибке client
остаётся для retry и cleanup явно красный. Test-first red 4 failed/4 passed,
focused green 21 passed, Ruff/structure/diff 0. Один полный isolated
`default` после правки: **4781 passed, 1 skipped, 3 teardown errors**,
default exit 1, cleanup 0; прежние 537 errors устранены, но три тестовых
resolver clients без обоих close методов честно дают cleanup failure.
Счётчик **4/10** (было 3/10 + один красный default). По стоп-условию
PostgreSQL и real groups не запускались. Runtime change инвалидирует все
восемь прежних real shards; исторический aggregate 137/137 не актуален.
Release blocked, 459 in_progress.

15.11.2026, финальная групповая серия на неизменном WIP: report-ai 15/15,
report-ai-420 2/2, report-ai-422 1/1, export 3/3, все cleanup 0,
ownership errors 0, ноль skips. Перед aggregate обнаружен stale test
fingerprint только у auth-web после общего child env helper; по правилу
причинной invalidation обновлена одна auth-web 20/20, cleanup 0. Read,
write-restore и workers не повторялись. Последние shards всех восьми групп
совпали по runtime/test fingerprints: aggregate exit 0, **137/137 passed**,
0 skips, collect/cleanup 0. Стандартный isolated PostgreSQL: 6 passed,
0 skips, exit/cleanup 0. Стандартный isolated default/mock: **4239 passed,
1 skipped, 537 errors**, default exit 1, cleanup 0; ошибки массово в
setup/teardown, причина ещё не установлена. Счётчик **3/10** (было 2/10 +
один непреднамеренно красный default запуск). 459 и release остаются
заблокированы default gate; commit/review/push/deploy не выполнялись.

15.11.2026, отдельно доказан DB worker `multiprocessing.spawn` overhead:
`_save_in_slot` выставляет ready только после импорта storage и connection
service, до DB save. В offline контейнере без сети с синтетическим account ID
tracer=5 дал ready через 21,697 с (1 child), 24,369/24,420 с (2);
без tracer — 1,934 с и 2,146/2,086 с. Узкий test-only helper убирает
переменную только на время `process.start()` с `finally` восстановлением
parent env; parent tracemalloc оставался active в offline control. Guard red
3 failed/2 passed, focused green 19 passed, Ruff/structure/diff 0.
Одна workers `stage466/baseline/workers-8fc6d6bc112e`: **14 passed,
0 failed/skips**, cleanup 0, ownership errors 0. Группу не повторяли.
Счётчик новой серии **2/10** без изменения; другие real groups/export/aggregate
не запускались, release blocked до полного зелёного gate.

15.11.2026, полный test-only inventory child launchers: 12 MCP server
`Popen` callsites, из них 9 наследовали `PYTHONTRACEMALLOC` до правки;
ещё 1 DB worker через `multiprocessing.spawn`, 1 явное import measurement
и 61 вспомогательный/диагностический process call. AST guard red 1 failed
на девяти server callsites, green focused 38 passed; Ruff/structure/diff 0.
Все 12 MCP server launchers теперь берут env из общего helper; production,
parent tracing/`-W error`, child warnings и readiness budgets не менялись.
Одна новая workers `stage466/baseline/workers-9f0df8164539`: **13 passed,
1 failed, 0 skips**, cleanup 0, ownership errors 0. Семь прежних server
readiness failures прошли; остался `test_two_slots_save_one_account_without_lost_connection`:
родитель не дождался `ready` от DB `multiprocessing.spawn` за 10 с.
Это отдельный непроверенный путь, не доказанный общий owner. Счётчик **2/10**,
release blocked; других real groups/export/aggregate и retry не было.

15.11.2026, новая последовательная серия на неизменном WIP: `write-restore`
`stage466/baseline/write-restore-9834d70d873d` — 6 passed/0 failed/skips,
cleanup 0, ownership errors 0. Следующая `workers`
`stage466/baseline/workers-14a0b97edbc6` — **6 passed/8 failed/0 skips**,
real-group exit 1, cleanup 0, ownership errors 0. JUnit/outcome/shard/summary
обеих сохранены. В workers красные nodes сосредоточены на readiness/timeout
трёхслотовых MCP workers и смежном drain/restart; единый owner ещё не доказан.
По стоп-условию куратора оставшиеся report-ai/report-ai-420/report-ai-422/export,
aggregate и default/PostgreSQL не запускались. Счётчик новой серии **1/10**,
release blocked; код, runner и assertions не менялись.

15.11.2026, после валидного Claude auth readiness review счётчик новой серии
**0/10** (историческая 10/10 сохранена). Offline import auth child в test image,
без сети/API: с `PYTHONTRACEMALLOC=5` 24,732 с (один) и 35,727–36,243 с
(три); без него 2,089 с и 2,533–2,717 с. Launcher наследовал tracer,
прежний real failure был readiness после 100 попыток; фазового marker в том
node не было, exact real import phase не утверждается. Test-only helper
удаляет tracer только из копии env трёх подтверждённых child launchers;
`PYTHONWARNINGS`, parent `-W error`, production runtime и readiness limit
сохранены. Intentional red 4 failed/4 passed, focused green 25 passed,
Ruff/structure/diff 0. Одна новая auth-web `stage466/baseline/auth-web-d9063b59a0fe`:
**20 passed, 0 failed/skips, cleanup 0**, ownership errors 0. Фикс
согласуется с offline timing; другие причины непостоянного readiness не
исключены. Latest read/auth-web fingerprints совпадают, export test fingerprint
stale из-за общего helper; пять остальных групп stale по runtime и test.
Release blocked, другие groups/aggregate не запускались.

15.11.2026, test-only устранение диагностического overhead: stage385 child
processes больше не наследуют `PYTHONTRACEMALLOC=5` от pytest runner;
родительский tracemalloc и `-W error`, фазовая диагностика, 100 попыток
readiness и production runtime сохранены. Guard до правки: 2 failed; после:
26 passed, Ruff/structure/diff exit 0. Одна разрешённая export
`stage466/baseline/export-7465761f0237`: 3 passed/0 failed/0 skips,
real-group/cleanup exit 0; оба stage385 nodes готовы (slot 0 на попытках
28 и 26, остальные slots на первой), все шесть children дошли до post_bind
за 2,537–2,815 с. Общий StartReport/file ID сохранён, второго callsite нет.
Это подтверждает устранение наблюдавшегося diagnostic import timeout в этой
попытке, но прежние security/ResourceWarning причины и остальные real groups
не объявляются закрытыми. Test-only fingerprint инвалидирует export shard;
счётчик непреднамеренных красных запусков **9/10**, release blocked.

Import timing без real API/jobs: fresh test container, `tests/measure_server_import.py`, private JSON 0600. Без tracemalloc: 1 child 2,095 с; 3 child 1,946/3,538/5,154 с; 6 child 2,493–10,476 с (два nodes реально не параллельны). С runner-фактором `PYTHONTRACEMALLOC=5`, без profiler: 1 child 23,667 с, 3 child 32,220/32,740/33,049 с; все exit 0. Последняя real readiness упала за ~12,9 с, так что даже одиночный measured import дольше текущего бюджета. Профиль с tracemalloc даёт 23,829 с (1), 27,350–61,284 с (3), 40,830–121,855 с (6); `-X importtime` добавляет overhead, по одному модулю причину не объявлять. Mock budget/order 5 passed, intentional mutation 1 failed; один непреднамеренный красный AST guard исправлен, новый счётчик **9/10**. Рекомендация: test-only строгий wall readiness deadline около 40 с с fail-closed evidence после отдельного red guard; runtime import не менять по догадке, release blocked.

Одна export с child phase trace: `stage466/baseline/export-0ef2f8761a4a`, 1 passed (stage276), 2 failed (stage385), 0 skips, cleanup 0. Все 6 child phase JSON и оба readiness JSON mode 0600. Каждый child достиг `process_start` 0 мс → `before_import` 1 мс; `after_import` отсутствует. Первые проверенные slots обоих nodes дали 100/100 `connect_error`, listener=false, child не вышел, stderr empty. Конкретная стадия — **import server до lifespan/Redis/DB/bind**; какой импорт или задержка внутри него — неизвестно. Индексы readiness теперь корректны 0/1/2. Stage276 и общий ID прошли, второй StartReport не вызывался; security/RUN_RATE_LIMITED/ResourceWarning нет. Красную export не повторять, счётчик **8/10**, release blocked. Следующий причинный ход — test-only детализация import phase/ресурсной конкуренции с red guard, без runtime fix по догадке.

Test-only phase ход после `export-d17d92753de4`: красный guard `red-stage385-slot-index.txt` поймал stale metrics index=2, второй цикл теперь `enumerate(zip(...))` при неизменных slots и 100 попытках. Статический bind/probe используют один loopback host и один env `PORT`; оба nodes стартуют три child до проверки, SQLite per-node, Redis общий. Причина alive/no-listener по коду не доказана. Новый test-only child wrapper сохраняет JSON 0600 с process/import/server/Redis/DB/pre-bind/post-bind фазами и временем, без raw данных; readiness trace хранит ready/HTTP классы. Red phase classes 5 failed, итог focused **37 passed**, Ruff 0. Real/export не запускались; счётчик **7/10**, release blocked. Следующая одна export только после решения куратора.

Одна разрешённая export с readiness trace: `stage466/baseline/export-d17d92753de4`, 1 passed (stage276), 2 failed (stage385 poll/metrics), 0 skips, cleanup 0. Оба readiness JSON mode 0600: 100/100 `connect_error`, child не вышел, listener закрыт, HTTP status none, stderr class empty; зависимость Redis/SQLite не локализована. Metrics JSON имеет неверную метку `slot_index=2` для первого проверенного child: test-only integration использует stale `index` из предыдущего цикла, поэтому позиционные метки этого файла недостоверны. Фактический порядок по коду: оба nodes стартуют три child перед последовательной проверкой. Security/RUN_RATE_LIMITED/ResourceWarning не наблюдались; stage276 прошёл, общий file ID получен stage385 до readiness. Группу не повторять. Счётчик **7/10**, release blocked. Следующий ход — test-first исправление метки и безопасная pre-listen диагностика, без нового real export до решения куратора.

Readiness mock-only ход после красной export: сохранённые два отказа `MCP slot did not become ready` не содержат `/readyz` status, transport exception class, port/listen или безопасный stderr class; точный owner пока unknown. Оба stage385 nodes запускают 3 child до проверок, затем проверяют их последовательно; nodes идут один за другим, каждый получает отдельный SQLite файл от `prepared_web_db`, Redis общий, PostgreSQL не используется этими children. Добавлен test-only bounded readiness trace для обоих nodes без изменения 100 попыток/0,1 с: фиксированные class counts, child exit, HTTP status/timeout, listener и stderr class, JSON 0600 без raw. Исходный red 6 failed, три красные мутации, focused **30 passed**, Ruff/collect/diff exit 0. Real export/groups не запускались; счётчик **6/10**, release blocked. Следующая export только после решения куратора, один раз с новой диагностикой.

Одна разрешённая real `export` после single-StartReport test-only правки: `stage466/baseline/export-361d77c30f5f`, 1 passed (stage276), 2 failed (stage385 poll outcome и независимый metrics node), 0 skips; real-group exit 1, cleanup 0. Stage276 успешно получил общий file ID, выполнил poll/download/depersonalization; stage385 получил тот же ID, но его MCP slots и слоты metrics не достигли `/readyz`, до poll/download не дошли. `RUN_RATE_LIMITED` и security policy отказов в этой попытке нет. Отдельный startup/readiness class остаётся без владельца; группу не повторять. JUnit/outcome/shard/summary и ownership diagnostics сохранены. Счётчик **6/10**, release blocked; следующий ход — test-only диагностика readiness без нового export.

Export test-only дизайн после зелёной read: session fixture внутри isolated export process сохраняет один явный StartReport outcome; stage276 вызывает `start_once` в своём loop, stage385 использует тот же `report_file_id` без второго StartReport, metrics node независим. Guard refusal и истёкшее poll window теперь failed, не skipped; security policy и download/depersonalization assertions сохранены. Намеренные red guards для второго старта, skip, скрытого download failure, неверного storage host и fixture scope; focused **106 passed**, Ruff/diff/collect-only exit 0. Production runtime не менялся, новый test fingerprint инвалидирует export group; счётчик **5/10**, real export не запускался, release blocked. Подробности и нерешённая причина security refusal — в PRD 459/AssumptionLog.

Одна разрешённая `read` после resolver inflight runtime fix: `stage466/baseline/read-5b509d97081a`, 76 passed/0 failed/0 skips, real-group и cleanup exit 0; JUnit/outcome/shard/summary и 153 resource/transport JSON сохранены, technical JSON mode 0600. Per-node и session-final ownership errors 0, ResourceWarning/unraisable warning 0; fd-diff только diagnostic. Это подтверждает отсутствие наблюдаемого warning в одной попытке, но не доказывает, что отмена shielded task произошла на реальном стенде. Счётчик остаётся **5/10**; все прежние shards stale по runtime fingerprint, остальные группы и aggregate не запускались, release blocked.

Shielded resolver lifecycle: test-first no-network red 2 failed доказал dropped inflight task и client close до task completion. `host_resolver.reset_billing_resolver()` теперь отменяет и ограниченно ожидает все owned tasks до client close, сохраняет pending task/client/lock при явном cleanup failure и поддерживает успешный повторный reset. Identity callback, отмена всех tasks и completed foreign-loop record проверены отдельными красными мутациями; focused 26 passed, Ruff/structure/diff exit 0. Два непреднамеренно красных mock запуска: счётчик **5/10**. Все real shards stale по runtime fingerprint; следующая одна read только после решения куратора, release blocked. Фактура и предел доказательства — в PRD 459 и AssumptionLog.

Одна read после object oracle: 74 passed/2 failed/0 skips из 76, cleanup 0; runner steps зелёные. Красные hospital_blocks и missing_client на ResourceWarning socket/transport; AnyIO connect_tcp allocation и per-node resolver fd/client/task correlation, но точный socket owner не доказан из-за fd reuse. Session ownership errors 0; fd-diff диагностический. Evidence `stage466/baseline/read-6d46bb41311d`; красную группу не повторять. Новый счётчик 3/10, release blocked; остальные shards stale.

Вторая Claude review: fd-diff переведён только в typed diagnostic; release gate — per-node/session GC+unraisable warnings и object ownership WeakSet/registry/tasks. Шесть nested сценариев стабильно прошли 3 раза (outer exit 0, inner 3 expected red/7 green каждый); focused 25 passed после test-first runner PYTHONTRACEMALLOC=5 и live-task guard; три nested final runs exit 0, Ruff/structure/diff 0. Новый счётчик 2/10 (timeout ранней mutation + mock focused failure), прежние серии сохранены. Production runtime и real groups не менялись/не запускались; следующая read только по решению куратора, release blocked.

Typed-fd oracle test-only: red 3 failed, focused typed guards 3 passed, safe type/domain/SO_TYPE/identity и 0600 evidence. Nested pytest подтвердил порядок VM/resolver reset до oracle, но интеграция остаётся красной на extra socket/anon_inode fd; ожидаемый долгоживущий инвентарь и owner не доказаны. Шесть непреднамеренно красных mock запусков довели новый счётчик с 4/10 до **10/10**: остановка для Claude review подхода, без новой real read. Старые fd12–16 ретроспективно не типизируются; fd14 связан с resolver, остальные unknown. Release blocked.

Одна адресная read после retry-safe reset: 72 passed/4 failed/0 skips из 76, cleanup 0, runner steps 0; четыре per-node oracle extra-fd outcomes. Один fd сопоставлен resolver client/task, остальные fd без доказанного owner, ResourceWarning не воспроизвёлся. Evidence `stage466/baseline/read-751bf98263ca`; без повторов и правок после запуска. Новая шкала 4/10, историческая 10/10, release blocked. Нужна безопасная типизация fd/test-first attribution до следующего real решения куратора.

Разрешённый retry-safe runtime fix VM/resolver: failed close сохраняет client/lock и поднимает ExceptionGroup; успешный retry очищает. Closed-loop red 2 failed, green 2 passed; synthetic cancel/timeout/pre-send mutation red 6 failed, green 9 passed включая прежний AnyIO guard. Per-node pytest unraisable oracle теперь относит warning текущему node (integration green 1), FD/transport guard итоговый focused 40 passed, compatibility 30 passed. Три непреднамеренных красных mock запуска при отладке collector: новый счётчик 3/10, исторический 10/10. Runtime изменён, все восемь real shards stale; следующая адресная read только после решения куратора. Release blocked.

Claude approach review принят: per-node GC oracle и раздельные VM/resolver lifecycle guards; fingerprint split отложен в 465, export — отдельный ход, WIP commits отклонены по решению куратора. Test-only oracle red 2 failed/5 passed, green 7 passed. Closed-loop guard VM/resolver red 2 failed: reset теряет незакрытый client после `aclose` exception. Runtime fix не применён, остановка для куратора; остальные lifecycle paths ещё не закрыты. Новый счётчик 0/10, исторический 10/10; release blocked.

Единственный diagnostic export: 1 passed/1 failed/1 skipped-error из 3, cleanup 0. Stage276 отклонён policy адреса хранилища; stage385 start имеет machine code `RUN_RATE_LIMITED`, возможная самоколлизия двух StartReport на одном report ID. Evidence `stage466/baseline/export-410739c086c2`. Счётчик **10/10**; тесты и fixes остановлены для Claude approach review. Release blocked.

Последняя разрешённая client/socket correlation: mock red, затем focused 27 passed; одна новая read 76 passed/0 skips, cleanup 0. 76 technical JSON 0600, 141 connection records, privacy scan 0. Warning не воспроизвёлся, конкретный owner прежнего socket не установлен; release blocked. Счётчик 9/10, другие groups не запускались. Evidence и ограничения — в PRD/AssumptionLog.

Финальный разрешённый ранний warning probe: test-first red 1 failed/3 passed, focused green 26 passed, Ruff 0. Новая read 75 passed/1 failed (stage169 selector socket), cleanup 0; auth-web 20 passed, warning не повторился, cleanup 0. Tracemalloc установил allocation socket в AnyIO connect_tcp, но конкретный pooled client/lifecycle owner пока неизвестен. 96 technical JSON 0600, без запрещённых маркеров. Счётчик 9/10; release blocked. Другие real groups/export/Report AI/aggregate не запускались. Подробности и evidence — в PRD 459 и AssumptionLog.

Диагностические группы после test-only 0600 probe: read 75 passed/1 failed (`test_real_get_message_reports`, selector socket warning до stage412), cleanup 0; auth-web 20 passed, warning не повторился, cleanup 0. Auth probe показал открытые VM/resolver clients на selector loop до autouse cleanup, но не owner прежнего socket. Read stage412 probe увидел пустые пулы; точный allocation owner не установлен. Mock privacy/permission guards намеренно красные, затем focused 35 passed. Runtime не менялся; test fingerprints по рекурсивным импортам stale у workers/report-ai/report-ai-420/report-ai-422/export. Новых exports нет. Счётчик 8/10, release blocked; план следующего адресного real только после ранней instrumentation и решения куратора — в PRD 459.


После приёмки инфраструктуры 466 начата причинная диагностика 459 без real-повторов. Два ResourceWarning: stage412 — uvloop transport при live server, user-token validation — selector socket в pytest loop; точный allocation owner не установлен по JUnit. Export stage276 прошёл перед stage385 skip на том же report ID; самоколлизия tenant guard вероятна, machine code не сохранён. Test-only классификация stage385 теперь отличает guard/not-ready от прочих ошибок, focused mock/lifecycle 33 passed, Ruff 0; invalidation только export. План адресных real-групп и границы доказанного — в PRD 459; release остаётся заблокированным, счётчик 7/10.


14.11.2026, финальный одиночный isolated gate на WIP: default/mock 4661 passed,
1 skipped, exit 0; PostgreSQL 6 passed, exit 0; real group 1 — 133 passed,
2 failed, 1 skipped-error из 136, group 2 — 1 passed. Общий real и real JUnit
validator — exit 1, cleanup — exit 0. Два failure вызваны unraisable
ResourceWarning незакрытых transport/socket в `test_real_validate_domain_api_key_connection`
и stage429; stage385 export guard отклонил тестовый отчёт. Stage276 и stage389
явно passed; stage383 timeout в этом проходе не повторился. Повторять полный
набор без причинного исправления нельзя. Commit, committed review и push
запрещены до нового зелёного полного gate; evidence — внешний каталог
`stage459-final-gate`.

14.11.2026, причинный focused-разбор после полного real exit 1: уникальная
метка в Report AI seed устранила зависимость тестовой фикстуры от накопленных
jobs; stage420/stage422 вместе прошли без skip. Тестовый web client получил
60-секундный ограниченный timeout и прошёл. Real runner сохраняет JUnit и
outcome обеих групп во внешнем evidence; валидатор требует все collected cases,
успех без skip и обязательные stage276/stage389. Stage385, stage383 и два
warning-сценария прошли адресно, однако первопричина их непостоянных отказов
в полном наборе не доказана. Полный gate здесь не повторялся; следующий шаг —
один штатный полный isolated gate по окончательному WIP, затем причинный probe
только по оставшимся отказам. Commit и push в этом ходе не выполнялись.

Исходная задача 12.11.2026 — устранить нестабильность devtr6/billing из
Docker и восстановить зелёный штатный real suite без маскировки падений.
Comparative gate прежнего поезда не закрывал техническую задолженность.
14.11.2026 новый полный real дал 114 passed, 4 failed,
19 skipped-not-configured. Текущие тогда отказы:
`test_real_nonexistent_client_raises`, stage276 export, stage389 pages и
stage396 Report AI; прежние 245, 361, 422 и 449/451 оставались в
диагностическом контексте, а не списке доказанных причин.
14.11.2026 этап поднят перед 460 по условию блокировки приёмки. Исправлены
ложный success `get_client_by_id`, billing lookup 5.6 с с общим пределом
27.6 с, web retry, AnyIO cancellation leak через `anyio>=4.16,<5` и worker
cleanup stage431. Стандартные test/production builds и строгий e2e зелёные;
полный mock: 4598 passed, 3 skipped. Полный real: 114 passed, 4 failed,
19 skipped-not-configured; export и stage389/390 прошли. Остались редкие
uvloop warnings без установленного владельца и upstream timeout stage383.
Commit, committed-diff review и push не выполнялись.

- 459.1 По сохранённым traceback воспроизвести сетевые/контрактные причины,
  подготовить PRD и Architecture Critique, стабилизировать контур/тесты без
  ослабления assertions и получить полный зелёный real suite штатной командой.
  Не трогать WIP 460 и не использовать skip для маскировки сбоев. — `done`

14.11.2026: красный полный real после адресных исправлений. Исходные четыре
сценария и новый live-вызов инструмента прошли, но в разных полных прогонах
падали web integration и другие live-сценарии на нестабильном test-контуре.
Evidence и точный итог — в AssumptionLog. Без зелёного полного real
commit/push запрещены; требуется устранение внешнего blocker или решение
куратора о дальнейшей диагностике.
Дополнительная read-only диагностика 14.11 подтвердила переменную задержку
Docker→billing (TLS до 4,24 с; GET до 5,51 с при ответе 200), но не её
низкоуровневую причину. Stage420 dedup и stage445 первый GET 401 остаются
отдельными неподтверждёнными контрактными расхождениями. Статус
`supervisor_pending` сохраняется; случайный повтор полного suite не является
причинным исправлением.
Измеренный billing deadline 5,6 с при коротких clinic probe прошёл адресный
red/green/live; полный mock зелёный (4597 passed). Новый полный real дал
116 passed, 2 failed: export, stage389/390, stage420/445 и live 459 прошли,
но незакрытые socket/asyncio transports снова вызвали ResourceWarning в
двух других тестах. Общий exit 1 оставляет этап `supervisor_pending`;
commit/push не выполняются до причинной локализации cleanup.
Диагностика с `PYTHONTRACEMALLOC=25` воспроизвела предупреждение уже при
`test_real_get_clients_name_search`: сокет выделен через `anyio.connect_tcp`,
но allocation stack не различает общий HTTP-клиент Vetmanager и billing.
Оба исходно упавших теста в изоляции прошли; короткая последовательность
до Report AI тоже прошла. Владелец сокета и путь потери cleanup не доказаны,
поэтому runtime fix, новые полные suite и выпуск не выполняются;
`supervisor_pending` сохраняется до причинной локализации.

Проверка AnyIO 4.16.0 на стандартно собранных test и production образах:
обе сборки exit 0, строгий `test_e2e_real.py` — 59 passed, 6 skipped,
полный mock — 4598 passed, 3 skipped. Полный real остаётся красным:
114 passed, 4 failed, 19 skipped-not-configured. Stage276 export и
stage389/390 явно прошли. Два отказа содержат ResourceWarning незакрытого
uvloop transport, ещё один — ошибку закрытия loop после предупреждения;
stage383 получил upstream timeout вместо ожидаемого 404. Адресный повтор
четырёх stage-файлов с tracemalloc дал 5 passed без предупреждений, поэтому
владелец новых transport-событий не доказан. Exit 1 сохраняет
`supervisor_pending`; commit/push запрещены. Полные логи и exit — во внешнем
evidence `stage459/verify-*`.
Диагностический полный проход с tracemalloc внутри контейнера также exit 1:
113 passed, 4 failed, 19 skipped-not-configured, 1 skipped-error.
Прежние uvloop warnings не повторились; в этом проходе три теста не дождались
готовности локального worker, четвёртый получил ResourceWarning работающего
subprocess. Его allocation traceback указывает на определение `Popen.__del__`,
а не на создателя процесса. Причина исходных uvloop предупреждений остаётся
неизвестной; диагностический проход не заменяет штатный real gate.
Адресная диагностика live fixture 14.11: четыре проблемных stage-файла дали
5 passed, а последовательность stage374–376 — 3 passed без warnings.
В двух отдельно прослеженных shutdown loop серверные transport уже закрывались,
исходящие transport не оставались живыми; это не воспроизвело исходный дефект.
Отдельно установлен startup leak stage431: при недоступном worker `Popen`
выходил из helper без terminate/wait, а ResourceWarning проявлялся в stage436.
Красный/зелёный сторож и адресный live stage431/436 прошли после точечной
правки; она не объясняет более ранний uvloop warning stage375/420. Stage383
по сохранённому traceback — upstream timeout, не HTTP 404. Полный real exit 0
ещё не получен; 459/459.1 остаются `supervisor_pending`, commit/push запрещены.

Порядок продолжения согласован владельцем 14.11.2026: не повторять полный
suite на неизменённом WIP; сначала выборочно перенести в этот WIP loop/process
cleanup, изолированный Docker-контур и guards из
`origin/dev/test-contours-resource-cleanup`, сохранив наши AnyIO, billing,
stage396, stage431 и строгий missing-client. Затем выполнить focused guards и
stage375/376/420, отдельно классифицировать stage383 и только после этого
запустить полные default + PostgreSQL + real на объединённом WIP. Всю исходную
ветку не merge: её база старше, слабый `assert_client_absent`, статусы `done`
и отчёты не переносить. После зелёных проверок и сохранения перенесённого кода
в рабочей ветке 459 удалить `origin/dev/test-contours-resource-cleanup`;
локальные worktree 459/460 это действие не затрагивает.

14.11.2026, выборочный перенос: loop/process cleanup, отдельный Compose
project с PostgreSQL 16/Redis 7, ownership/JUnit guards и прямой recovery
cleanup перенесены из пяти выбранных коммитов. Focused mock 55 passed;
изолированные focused real stage375/376/420 — 4 passed, stage383 — 1 passed,
новый live клиент — 1 passed. Полный gate отложен на следующий чистый ход;
`TEST_USER_LOGIN` и `TEST_USER_PASSWORD` отсутствуют в доступной тестовой
конфигурации, поэтому 459/459.1 ждут её дополнения куратором. Commit/push нет.

## Этап 461. Report AI: PREVIEW_FAILED / OTHER на выручке филиалов (#163–166) — `done`

Источник: четыре обращения одного аккаунта 12.11.2026 с общим fingerprint.
Это один кластер, а не четыре независимых дефекта. Причина не установлена:
нельзя заранее назначать её MCP или конструктору и нельзя рекомендовать
серию одинаковых jobs без классификации отказа.

- 461.1 Безопасная диагностика без SQL/PII и PRD: класс отказа, граница
  ответственности и проверяемый резервный путь через прямое чтение счетов
  с полной пагинацией. — `done`
- 461.2 По доказанной причине: точечный MCP fix и сторожа либо documented
  upstream escalation. Для PREVIEW_FAILED / OTHER агент получает безопасный
  класс, признак допустимости retry и конкретный mcp_workaround. — `done`

Проверки исполнителя на замороженном runtime пройдены: focused/fast, live,
real runner exit 0 и полный default 4835 passed. Завершение 461.2 ждёт
применимого PR CI и решения куратора по merge/deploy/smoke; 462 не начинать.

## Этап 462. get_clients: повторный drift scalar-проекции (#150/#161) — `done`

Источник: #150 (05.11) и повтор #161 (11.11) на другом подключении.
`fields=[id,status]`, `include=[]` отклоняются на неизвестном вложенном поле;
на devtr6 в этапе 458 не воспроизведено. Глобально снимать fail-closed
проверку запрещено.

- 462.1 Получить разрешённую обезличенную форму затронутого ответа: имена
  ключей, типы и envelope без значений клиентов. Воспроизвести drift,
  подготовить PRD и Architecture Critique узкого правила. — `done`
- 462.2 Реализация при подтверждённом drift: документированная scalar
  проекция работает на затронутых формах и devtr6; неизвестные отношения
  не попадают в ответ, пагинация и безопасность сохраняются. — `done`

## Этап 463. Онбординг 1.2 для куратора и исполнителя — `done`

Источник: решение владельца 14.11.2026 — сначала внедрить онбординг, затем
продолжить разработку уже с ним. Основа — версия 1.1 с защитой закрытого
`vetmanager-extjs`, а не устаревшая присланная 1.0.

- 463.1 Добавить `AGENT_ONBOARDING.md` 1.2 и ссылки из AGENTS/CLAUDE:
  OpenAPI — контракт, код — реализация; удаление публичного инструмента —
  отдельное решение владельца; эскалация через куратора; attestation для
  неинтерактивного запуска; измеримый простой через этап 464. — `done`
- 463.2 Docs Check main 43584900777 — success. 14.11.2026 получен attestation
  нового исполнителя: прочитаны правила и онбординг 1.2, подтверждён базовый
  SHA `9ec6dc4`, сохранение WIP и границы безопасности. — `done`

## Этап 464. Наблюдение всех workers и измеримый простой — `done`

Источник: онбординг 1.2 и текущий дашборд. Docker health доступен для трёх
workers, но Prometheus scrape охватывал один, поэтому история простоя всего
сервиса и отдельных workers не измерялась.

- 464.1 Добавлены наблюдение всех workers и Nginx health route, availability
  probe и анализатор downtime с явной неопределённостью. В полном 30-дневном
  ряду `slot1 up` нет интервалов дольше 30 минут; прошлые состояния slot2,
  slot3 и пользовательского сервиса неизвестны, а не нулевые. — `done` 17.11.2026

Неблокирующее замечание strong review 464.1 для будущего UI-этапа: Kimi K3
пока получает только текст через `-p`; визуальный гейт останется blocked, пока
не доказаны передача PNG-пикселей и metadata по контракту stage345. Кабинет
и лендинг в 464.1 не менялись.

Выпуск занял три PR: #35 merge `e4f88bb`, #36 merge `9ca8f32`, #37 merge
`1eeae19`. Первый Deploy Prod `43963782647` остановился до maintenance из-за
отсутствующего `SITE_BASE_URL`, простоя не было. Следующий deploy выявил TLS
hostname mismatch fallback на Nginx `server_name`; канонический default
приложения исправил его без ручной правки production `.env`.

Финальные main Tests `43989339539` и Deploy Prod `43991957480` — success.
Production smoke passed; все три workers `up=1` и `worker_ready=1`,
`service_healthz=1`, прежний `probe_unknown` исчез после пятиминутного
staleness. Этап закрыт; следующий поезд — объединённые 469 + 470.

## Этап 465. Пересмотр состава и надёжности test suite — `done`

Источник: решение владельца 14–15.11.2026 после стабилизации 459 и Claude
Opus approach review. Нужно ускорить итерации, не удаляя полезные проверки,
не ослабляя assertions и не скрывая реальные дефекты. До этого этапа менять
resolver, conftest diagnostics, Dockerfile и общий reset helper запрещено.

- 465.1 Подготовить PRD и карту unit/mock, offline integration, browser,
  PostgreSQL и real-сценариев: назначение, стоимость, внешние зависимости,
  доказанные причины нестабильности и более дешёвый oracle. Предложить
  детерминированный release gate и отдельный diagnostic mode; удаление или
  перенос проверки — только с rationale и сохранением покрытия риска. — `done`
- 465.2 После Architecture Critique и red/green evidence реализовать
  `offline_integration`, diagnostic-only tracemalloc/connection hooks/fd/phase
  diagnostics, объединение доказанных дублей и поведенческие guards вместо
  source-text checks. Распространить fingerprint-invalidation на default/PG.
  TLS-loopback, warnings-as-errors, object ownership, security/privacy и
  обязательные живые вызовы сохранить в соответствующем финальном gate.
  Приёмка: fast contour в стандартном контейнере занимает ≤3 минут и три
  последовательных запуска дают одинаковый зелёный результат без пропусков;
  полные финальные gates остаются зелёными. Если ≤3 минут недостижимо без
  потери покрытия, остановиться и показать владельцу измерения вместо
  удаления содержательных тестов. После cooldown обязательная real export
  group прошла без изменения политики; итоговый real aggregate — 137/137.
  — `done`


## Этап 466. Групповой real gate вместо монолитных повторов — `done`

Источник: новейшее решение владельца 14.11.2026. Два полных isolated gate
после возобновления дали красный real; всего по сохранённой истории 459 —
четыре завершённых штатных красных real и пятый с failure/skip. Монолитные
повторы по 30–40 минут создают новые jobs/exports на общем devtr6 и не являются
допустимым способом диагностики. Нельзя удалять сценарии, ослаблять assertions,
принимать skip или смешивать evidence разных runtime.

Последний монолит: default 4661 passed, PostgreSQL 6 passed; real 134 passed,
2 failed, 1 skipped-error. Оба failure — ResourceWarning незакрытых
transport/socket; stage385 export guard отклонил безопасный тестовый отчёт.
Cleanup и внешние JUnit/outcome сохранены. Это последний монолитный запуск
перед перестройкой; новый процесс не должен начинать с его повтора.

- 466.1 Прочитать PRD 466 и выполнить inventory всех real nodes: каждый node
  ровно в одной группе по общему ресурсу/риску (read, auth/web/browser, writes
  с restore, Report AI, export, workers). Длинные Report AI/export сценарии
  изолировать. Зафиксировать runtime/test fingerprints, invalidation, manifest
  и точные команды; пройти PRD/Architecture Critique гейты. — `done`
- 466.2 Реализовать групповой runner и aggregate: отдельный изолированный
  Compose project на группу, последовательный доступ к общим upstream guards,
  JUnit+outcome вне репозитория, ноль skipped-not-configured/skipped-error и
  ноль JUnit skip, warnings-as-errors, cleanup. Красные mock-сторожа на потерю
  node, дубликат, missing XML, skip/failure, смешение runtime и неполный
  aggregate. Не повторять монолит после failure — только затронутую группу и
  её зависимости. — `done`
- 466.3 Получить первый baseline каждой группы на текущем runtime и проверить,
  что runner честно собирает manifest и fail-closed результат. Первый baseline
  выполняется заново для всех nodes, старые монолитные passes не импортировать.
  Красные продуктовые/тестовые сценарии передать в 459 с конкретным evidence;
  инфраструктурный этап не считается оправданием их пропуска. — `done`

После 466 этап 459 продолжается только через полный зелёный aggregate на
неизменном runtime. Изменение runtime инвалидирует все группы; изменение
test-only инвалидирует затронутую группу и shared-helper зависимости. Для 459
по-прежнему обязательны default/PostgreSQL, review, push, merge/deploy и
пострелизный контроль; частичный aggregate не разрешает выпуск.


Первый baseline 466.3 остановлен после `read`: 75 passed, 1 failed, 0 skipped, cleanup 0. Runner неверно определил image tag и не записал shard; исправление test-first меняет shared test fingerprint. Остальные группы не запускались, aggregate честно красный из-за отсутствующего shard. В том ходе read не повторялся; позднее куратор разрешил причинную новую попытку после исправления image resolution.



Продолжение baseline после исправления image resolution: новая `read` 76 passed, 0 failed/skip, cleanup 0; `auth-web` 20/0/0; `write-restore` 6/0/0; `workers` 14/0/0; `report-ai` 15/0/0; `report-ai-420` 2/0/0; `report-ai-422` 1/0/0 — все с JUnit/outcome/shard и cleanup 0. `export`: 1 passed, 1 failed (stage276 download), 1 skipped-error (stage385 export outcome: guard refusal), cleanup 0, shard красный. Сумма последних попыток: 135 passed, 1 failed, 1 skipped-error из 137. Aggregate collect-only/cleanup прошли, но aggregator упал на отсутствующем shard исторической первой `read` попытки вместо выбора последней; это новый инфраструктурный дефект, поэтому 466.3 остаётся `in_progress`, 459 — `supervisor_pending`, release заблокирован. Повторов групп нет.

Узкая правка aggregate загрузила только последние shards из append-only index; focused 53 passed, намеренные red guards подтвердили выбор последней и отказ на красном export. Запуск aggregate после правки: collect-only/cleanup 0, exit 1 на `stale test_fingerprint` у всех восьми групп, поскольку изменённые `real_group_gate.py` и isolated runner входят в shared test fingerprint. Export-красный пока не проверен aggregate до конца. 466.3 остаётся `in_progress`; 459 — `supervisor_pending`.

Финальный baseline после консервативной invalidation shared runner: все восемь групп получили новые последние shards на неизменном коде, каждая cleanup 0. Read 75 passed/1 failed (`stage412`, ResourceWarning), auth-web 19/1 (`validate_user_token`, ResourceWarning), write-restore 6/0, workers 14/0, report-ai 15/0, report-ai-420 2/0, report-ai-422 1/0, export 2 passed/1 skipped-error (`stage385`, guard refused); stage276 в этой попытке прошёл. Всего 134 passed, 2 failed, 1 skipped-error из 137. Aggregate collect-only/cleanup 0, exit 1 на красном read; read-only сверка последних восьми shards подтвердила совпадение manifest/runtime/test fingerprints и единую dependency. Условие куратора «красный только export» не выполнено: 466/466.3 остаются `in_progress`, 459 `supervisor_pending`, выпуск блокирован. Счётчик новых непреднамеренно красных групп 7/10; повторов не было.


Решение куратора по приёмке 466: инфраструктурный гейт выполнен — восемь последних shards загружены, manifest/runtime/test/dependency совпадают, cleanup везде 0, aggregate честно отказал на красных outcomes. Продуктовые отказы переданы в 459; условие «только export» отозвано как избыточное. Фактический итог 134 passed, 2 failed, 1 skipped-error из 137. Release остаётся заблокированным.

## Этап 468. Убрать дублирующийся CI на dev-ветках — `done`

Источник: решение владельца 16.11.2026. На одной SHA ветки `dev/**` push и
pull_request запускали по два комплекта Tests и Docs Check. Для `dev/**`
достаточен pull_request; main push и ручной запуск Tests сохраняются.

- 468.1 PRD, red/green сторож и минимальная правка triggers. — `done`
- 468.2 Проверки, pre-review, commit, committed-diff review и push только в
  `origin dev/ci-pr-dedup`; PR/merge — куратору. — `done`

Старт после компакта: новый исполнитель читает `AGENTS.md`,
`AGENT_ONBOARDING.md` 1.2, применимый workflow и этот Roadmap целиком;
до изменения кода пишет `onboarding-attestation.md` с версией, базовым SHA
и ограничениями. Старый thread не требуется. Работа продолжается поездом
строго по одному этапу; статус Codex куратор проверяет и отправляет владельцу
в терминал и Telegram каждые 10 минут.
После каждого деплоя куратор ведёт 60 минут мониторинга сервера, обновляет
оба дашборда и фиксирует результат наблюдения (решение владельца 14.11.2026).

## Этап 467. Быстрый итерационный test workflow — `done`

Источник: решение владельца 15.11.2026 после независимого Claude Opus
approach review. Онбординг 463 не откатывается: он менял только документацию.
Текущие default 26 минут и последовательный real около 30 минут плюс setup
не должны быть ценой каждой мелкой итерации. Этот этап меняет только
`AGENTS.md`, `CLAUDE.md`, `.cursor/rules/agent-workflow.mdc` и управленческие
артефакты; production code, tests, fingerprints и production не меняются.

- 467.1 Claude Opus внёс в инструкции: первый red только focused;
  focused green + существующий fast contour на итерации; полный default и
  адресные live/browser/PostgreSQL по затронутой зоне на финиш этапа; полный
  real aggregate на финиш поезда; fingerprint-based повторы; stop-loss на
  класс сбоя; диагностика не становится штатным gate без отдельного режима.
  Обязательный живой вызов изменённого инструмента и все security/privacy
  gates сохранены. Куратор исправил fast command на штатный Docker Compose
  вызов вместо недоступного host Python. — `done`
- 467.2 Согласованность трёх инструкций и отсутствие изменений кода/tests
  проверены; focused docs guards **114 passed**, Roadmap structure и diff-check
  зелёные. Следующий процесс начинает 459 с трёх узких правок: wheel allowlist,
  billing fake recorder, невалидный pending candidate. Затем focused →
  default/PostgreSQL → восемь real groups → aggregate → review/release.
  Сразу после 459 выполняется 465 до быстрого стабильного контура; 460–464
  не начинать раньше завершения 465. Поезд остановлен на паузу. — `done`

## Этап 446. Разбор #146: get_store_documents для помесячных закупочных итогов — `stop`

Источник: обезличенный ответ владельца по фидбеку #146 (29.10): неизвестная
ошибка конструктора отчётов, затем исчерпание бюджета листинга складских
документов. Нужны помесячные суммы закупок по категориям товаров на уровне
позиций; `params_shape_json` пуст. Пробел подтверждён: `StoreDocument.total`
не делится по категориям, а операции содержат исторические версии.
[PRD/этап-446-помесячные-закупки-по-категориям.md](PRD/этап-446-помесячные-закупки-по-категориям.md)
фиксирует безопасный узкий листинг и предел точного расчёта.

- 446.1 Расследование фидбека и сопоставление с 433. — `done` 30.10.2026
- 446.2 Подсказка узкого листинга и честного предела категорий; сторож,
  живой вызов, ревью и выпуск поездом. — `done` 30.10.2026
- 446.3 Точный агрегат требует контракта ВМ: правило актуальной версии
  операции, поле категории, учётная дата и возвраты. Владелец — ВМ; активной
  работы и ожидания нет, при новом контракте создать отдельный этап.
  — `stop` 21.11.2026

## Этап 432. Файлы пациента: инструмент чтения вложений (VM-side) — `stop`

Источник: фидбек #143 (22.10.2026, account 51) — при разборе истории питомца
нужны лабораторные вложения из раздела «Файлы»; медкарты и профиль пациента
не содержат списка файлов, ссылок, содержимого. Проверка по коду
vetmanager-extjs 23.10.2026: таблица `client_files` существует (поле `url`),
но REST-контроллера для файлов нет — API Ветменеджера файлы не отдаёт.
Блокер на стороне ВМ.

- 432.1 Для read-only `get_pet_files` нужен endpoint списка файлов на стороне
  ВМ. Активного ожидания нет; при появлении контракта создать новый этап.
  Контент агент читает по публичной ссылке сам; отдельный fetch/конвертация
  PDF→текст — отдельным решением позже. — `stop` 21.11.2026
- 432.2 До появления API — описания инструментов медкарт и профиля пациента
  (get_medical_cards, get_medical_cards_by_date, get_medical_cards_by_client_id,
  get_medical_card_by_id, get_pet_profile): файлы могут быть встроены прямо в
  текст карты (description) как HTML-ссылки `<a href>` на хранилище — такие
  ссылки открывать и использовать; отдельного списка файлов API не даёт,
  не ретраить поиск несуществующего инструмента (решение владельца
  23.10.2026; факт: MCP отдаёт description без обрезки HTML). — `done`

## Этап 358. Превью строк Report AI до сохранения (VM-side) — `stop`

Решение Владимира 02.10.2026 (репорты #94, #110): у Ветменеджера просим превью строк до
сохранения, а не удаление сохранённого отчёта (удаляющие инструменты не возвращаем). Владелец
необходимого API — ВМ; активного ожидания нет. При появлении контракта создать
новый этап: агент сверяет превью с прямым чтением **до** сохранения.

Дополнение 08.10.2026 (супервизор): Сироте (TeamLead Vetmedical) передано расширенное ТЗ
по репортам #129 и #130 — (1) read-only доступ к определению/запуску существующих отчётов
Report Constructor (gross/net выручка врача), которые не экспортируются по REST;
(2) чтение деперсонализированных строк готового экспорта (пагинация или серверная
агрегация); (3) публичная схема filter_json со стандартными date_from/date_to.
Репорты разобраны и привязаны: #129 → KI-45, #130 → KI-73 (обе [vm-side], дата передачи
зафиксирована в playbook). Складская семантика отчётов (инвентаризация #124 → KI-71,
поступления #125 → KI-72) также передана Ветменеджеру; read-only разбор фидбека
08.10.2026: новых репортов со статусом `new` не осталось.

Дополнение 09.10.2026 (супервизор): Сироте передан запрос count-only probe —
endpoint, принимающий filter_json и возвращающий только число строк результата
без построения отчёта. Это дешёвая первая часть ТЗ: валидация фильтров до
запуска закрывает самый массовый класс жалоб на Report AI — пустое превью при
живых исходных данных (#72/KI-72, #125, #131 от 09.10). Наш мост до него —
этап 373.

- 358.1 Контракт превью строк относится к ВМ; активного ожидания нет.
  — `stop` 21.11.2026
- 358.2 Инструмент/поле превью и проверки перед сохранением переносятся в новый
  этап после появления контракта ВМ. — `stop` 21.11.2026
## Этап 469. Контурные fingerprints для offline gates — `done`

Источник: решение владельца 16.11.2026 — не повторять default/fast после
изменения только real-only теста. Контурный fingerprint реализован в 469.1;
строгая проверка состава и свежести evidence сохраняется для каждого контура.

- 469.1 Разделить входы default/PostgreSQL/real, сохранив общие
  runtime/config/dependencies и fail-closed инвентаризацию. — `done`
- 469.2 Красные сторожа инвалидации по контурам, полные проверки и
  committed-diff release-review только блокеров. — `done`

Образ test закреплён для серии real-групп. Финальные default, PostgreSQL и
real aggregate прошли с точными inventories и cleanup; evidence и история
адресного исправления — в `AssumptionLog.md`.

Выпуск 469+470: PR #39 merged, merge SHA
`1c5f322f46778043c98c60ef541da32fad6efad1`. Main Tests `44061879355`
и Deploy Prod `44065554057` — success. Независимый smoke трёх workers passed;
мониторинг 10:37–11:37 UTC дал 7/7 ok. Production fixes не потребовались.
Дашборды обновлены; факты и разбор фидбека — в `AssumptionLog.md`.

## Этап 470. Согласовать документацию контурной инвалидации и заголовки журнала — `done`

Источник: non-blocking findings final pre-freeze review этапа 461 от
16.11.2026. До реализации 469 общий fingerprint оставался строгим, а default
этапа 461 был выполнен; противоречие формулировок и формат заголовка не меняли
поведение MCP и не блокировали выпуск 461. Workflow/fingerprint в 461 не правили.

- 470.1 Согласовать запрет пропуска fast/default после runtime/tests с правилом
  `real-only test — только real` в `CLAUDE.md`, `AGENTS.md`, Cursor rule и
  шаблоне; сохранить обязательность общего fingerprint до 469. — `done`
- 470.2 Нормализовать заголовок записи 461 в `AssumptionLog.md` до `##`
  и пробел перед ним, сохранив историю текста. — `done`

## Этап 471. Post-deploy проверка выпущенных fixes и feedback triage — `done`

- 471.1 Проверить #150/#156/#160/#161/#168/#177 и workaround #171–172; #177 —
  read-only проверка существующего отчёта без создания нового job. Закрыть
  reports штатным triage только после подтверждения. Проверка завершена;
  владелец разрешил изменение только статусов. Подтверждённые обращения
  связаны с known issues, остальные оставлены без недоказанного закрытия;
  read-back статусов выполнен. — `done` 19.11.2026
- 471.2 Проверить доступные read-only признаки #170 и передать непроверяемый
  без нового job переход create→dedup в отдельный этап 481. Историческая
  последовательность разных jobs после failed зафиксирована; локальный дефект
  dedup не доказан и MCP не менялся. — `done` 19.11.2026

## Этап 472. Адресная диагностика catalog tools #173/#174 — `done`

- 472.1 Сравнить прямые ответы ВМ и MCP с одинаковыми параметрами; установить
  владельца дефекта по evidence, не по предположению. Парные проверки на
  исходном подключении успешны; точный #173 query не сохранён, #174 сейчас
  не воспроизводится. Владелец исходных отказов — `unknown`. — `done` 19.11.2026
- 472.2 Для подтверждённого локального дефекта создать отдельный PRD и поезд;
  для ВМ зафиксировать безопасную эскалацию. Локальные дефекты Report AI
  вынесены в PRD 479/480; для PREVIEW_FAILED сохранена upstream эскалация.
  — `done` 19.11.2026

## Этап 473. Блок «Фидбек → Roadmap» на внешнем дашборде — `done`

- 473.1 Вести версионируемый mapping вне этого репозитория: report IDs, этап,
  статус, владелец, доказательство, следующее действие и deploy SHA. Блок
  опубликован 20.11 и обновлён 21.11; production ради отображения не менялся.
  — `done` 21.11.2026

## Этап 478. Адресные CI-контуры без повторов длинных suites — `done`

Источник: решение владельца 17.11.2026. До новых продуктовых правок устранить
многочасовую стоимость малых и документных изменений. По разбору 30 последних
закрытых задач 21 могла использовать адресные контуры, 7 требовали полного
набора, 2 не требовали продуктовых suites.

- 478.1 PR 478A: жёсткий docs-only путь; долгие проверки один раз на один tree
  SHA; main не повторяет зелёный PR suite при совпадающем дереве; отмена
  устаревших PR runs; baseline времени и числа запусков. — `done`
  PR #42 merged, merge SHA `c0cb9f9e1d4d5cbf9b3af60a0f75d3f7efd3512e`.
  Локальный default 4922 passed, PostgreSQL 8 passed; PR и main Tests success.
  Main получил обязательный `force_full`, поскольку изменилась CI decision
  surface. Позднее reuse без `force_full` подтверждён run `44273986008`.
- 478.2 PR 478B-1: ранний inventory preflight и CI-only deploy scope. Проверять
  drift versioned inventory до pre-freeze review и долгого default, включая
  новые nodes и переименования. Не запускать production deploy для строго
  классифицированных CI-only workflows/scripts/tests; unknown путь — fail-closed
  на deploy. Добавить guards для unknown путей и новых test nodes. Отдельный
  обязательный сценарий: отменённый CI-only deploy, затем docs-only merge.
  До исправления diff от последнего успешного deploy накапливал отменённые
  CI-изменения и запускал rollout на следующем docs-only PR. Baseline edge case
  закрыт классификацией всего накопленного diff и marker фактического SHA.
  [PRD](PRD/этап-478-2-ранний-inventory-и-ci-only-deploy.md), evidence —
  AssumptionLog. — `done` 18.11.2026
- 478.3 PR 478B-2: версионируемая `test_impact_map.json`; fast + owning +
  затронутые контуры; shared/unknown fail-closed на полный набор; исключение
  повтора fast внутри default с полным aggregate/coverage. В `super-review`
  добавить роль `test-contours` для проверки карты, fail-closed выбора,
  отсутствия потери nodes/skip, инвалидации и границ PR/main/nightly. — `done` 18.11.2026
  [PRD](PRD/этап-478-3-адресные-ci-контуры.md); fast3588 + remainder1432 =
  full5020 без потерь/дублей, штатный default5020, PostgreSQL8; все обязательные
  локальные gates exit0. Review evidence и handoff — AssumptionLog.
  EOF whitespace blocker закрыт узким follow-up: AST/bytecode без изменений,
  focused29 exit0; release-review follow-up сохранён в AssumptionLog.
- 478.4 PR 478B-3: nightly полный regression, сохранение JUnit/outcome и
  измерение фактического сокращения времени и числа запусков относительно
  baseline. [PRD](PRD/этап-478-4-nightly-regression.md). Локально: default
  5035 passed (resume1), PostgreSQL 8 passed, cleanup 0. Nightly
  `44274336409` на main подтвердил полный aggregate 138/138; измеренный эффект
  отдельных CI runs записан в AssumptionLog. — `done` 18.11.2026
- 478.5 Приёмка на docs-only, isolated tool, shared runtime и unknown file;
  ручной запуск nightly. `PR validated-tree → main reuse` проверен без
  `force_full` на обычном изменении, которое не меняет CI decision surface.
  Одинаковый долгий suite не выполняется дважды на одном tree SHA; обязательные
  GitHub checks и полнота покрытия сохраняются. Локальная матрица selector
  совпала с PRD; main exact-tree reuse подтверждён run `44273986008`.
  Isolated whoami PR #49 merged; PR run `44309201311` successful. После
  исправления перегруженного fast(0) PR #51 merged (`20feea8`): run
  `44354585778` successful, max fast wall 101 с при пороге 110 с.
  Follow-up PR #52: три корневые инструкции (`AGENTS.md`,
  `AGENT_ONBOARDING.md`, `CLAUDE.md`) добавлены в жёсткий docs-only путь двух
  селекторов; unknown остаётся full. PR #52 merged (`46e8e4f`), а docs-only
  PR #50 merged (`4dd3104`): run `44371753784` successful, product jobs skipped.
  Production `20feea8` deployed, 30 минут healthy по переданному evidence.
  Измерения и границы проверки — AssumptionLog. — `done` 18.11.2026
- 478.6 Follow-up: дополнить fail-closed deploy scope подтверждёнными CI-only
  входами и агентскими документами после Deploy Prod `44375497970`.
  [PRD](PRD/этап-478-6-deploy-scope-ci-inputs.md). Red/green, fast, полный
  default, ShellCheck и pre-review завершены; evidence — AssumptionLog. — `done` 18.11.2026

Nightly запускается из main по расписанию `17 23 * * *` (около 02:17 МСК) и
вручную через `workflow_dispatch`: один Docker image, полный
default/PostgreSQL и изолированные real/browser-группы, последовательный
devtr6, cleanup и единый aggregate без пропусков. Production не меняется;
JUnit/outcome сохраняются для утреннего triage.

## Этап 479. Количества Report AI без ложной маски телефона — `done`

Подтверждённый локальный класс #156: [PRD](PRD/этап-479-количества-report-ai.md).
Отдельный поезд по решению владельца 19.11.2026; граница числового исключения
проверена, контактные данные остаются под маской. Владелец 19.11 разрешил
выпуск с исключением одного красного real-узла
`test_stage420_live_dedup_repeated_intent`: старый upstream match дал 0 строк,
seed — 12 строк с zero-fill. Raw evidence сохраняется; исключение нельзя
распространять на другие узлы или считать зелёным прохождением 483.
Выпускная сверка: 131/132 passed, 1 явно исключённый failed, 0 skips;
6 optional-auth узлов не настроены. Семь остальных real групп зелёные.

- 479.1 По отдельному PRD показать красные сторожа количества и настоящего
  телефона; исправить локальную очистку и провести живую проверку на стенде.
  PR #59 merged `fabfa8a6`; production smoke и мониторинг чистые.
  — `done` 21.11.2026

## Этап 480. Названия номенклатуры Report AI без ложной маски имени — `done` 21.11.2026

Подтверждённый локальный класс #177 и гипотеза о связи с #160:
[PRD](PRD/этап-480-номенклатура-report-ai.md). Вне поезда 479. Владелец
21.11 утвердил доверенные источники `good.title`, `goodTag.title`,
`goodGroup.title`, `unit.title`, `comboManualName.title`. Разрешена только
точная сверка полного значения с каталогом; только общий шаблон трёх
прописных слов может быть отменён по решению владельца, остальные сторожа ПДн
сохраняются. Остаточный риск неизвестного ФИО в каталоге принят владельцем.

- 480.1 По отдельному PRD показать красные сторожа названия номенклатуры и
  настоящего имени; исправить локальную очистку и провести живую проверку на
  стенде. JSON/CSV parity, default 5207/5207, real aggregate 143/143 и
  read-only live HTTP 200 подтверждены; committed review и push — release gate.
  — `done` 21.11.2026

## Этап 474. Данные для черновика выписки из медкарты (#159) — `done`

- 474.1 Read-сценарий доступной истории одного пациента за период. Агент
  составляет текст; сохранение только отдельно по желанию через
  `create_medical_card`. Чтение вложений не входит до API ВМ.
  На base `e12f97c` default 5191/5191, живой READ 1/1 с девятью GET 200,
  strict real aggregate 149/149 по восьми свежим группам, cleanup 0.
  Первый export был ограничен upstream; после полного guard window адресный
  повтор прошёл 3/3. Evidence — AssumptionLog.
  [PRD](PRD/этап-474-черновик-выписки-из-медкарты.md). — `done` 21.11.2026

## Этап 475. Изменение статуса пациента (#162) — `done`

- 475.1 Отдельная чувствительная write-операция: PRD, права, двойное
  подтверждение, read-back, красные сторожа и живая проверка. — `done` 21.11.2026
  [PRD](PRD/этап-475-статус-пациента.md): решения владельца от 20.11 получены.
  На base 32e5b97: default 5164/5164; живой 475 и cleanup passed; свежий
  strict real aggregate 142/142 по восьми группам. Ревью и evidence — AssumptionLog.

## Этап 476. Security design автоматизированного доступа (#175/#176) — `done`

- 476.1 Только product/security design server-to-server/local CLI, scoped
  credentials и bulk access. По решению владельца 21.11 реализация отложена до
  нового фидбека. #181 от 22.11 подтверждает повторный спрос на тот же bulk
  invoice-document доступ; отдельного этапа в очереди нет, начало реализации
  ожидает нового решения владельца. — `done`

Вне очереди: корневые исправления ВМ #151–154, PREVIEW_FAILED (#179, #184,
#264, #328), распознавание уникальных дней (#307), чтение сохранённого отчёта
(#312), чтение вложений #159, Telegram #167/#169. Владелец явно отмечается
как ВМ; активного ожидания нет, новый MCP-этап возможен только при
самостоятельной работе или новом контракте. Для #307 этап 488 ограничен
проверкой результата и безопасным fallback. #184 от 24.11 повторяет
fingerprint #179 и known issue #58; для другого intent общий корень не
доказан, поэтому обращение остаётся предметом отдельного read-only разбора.

Без нового этапа: #316 — оценка без комментария, причина неизвестна;
#173/#174 — ждут повторного воспроизведения после диагностики 472;
#264 — специальный финансовый агрегат по решению владельца не делаем.
Универсальный классификатор услуг по #329 не строим. Для scheduled connector
#180 работа остановлена этапом 487. Новые #182/#183 требуют read-only
диагностики лимитов и фазы отказа: tool-specific timeout отсутствует, общий
read timeout 20 с без доказанной причины не увеличиваем.

Очередь 12.11.2026 (решение владельца): **453 → 454 → 456 → 457 → 458**,
затем merge/deploy, мониторинг и дашборд. Этап 459 — отдельная работа вне поезда.

Очередь 10.11.2026 (решение владельца): **452 → 453 → 454**.
Этап 452 выпустить отдельным релизным поездом; 453–454 пока только в очередь.

Историческая очередь 14.11.2026 (решение куратора по делегированию владельца):
**463 → 459 → 460 → 461 → 462 → 464 → 465**. Поезд был приостановлен
владельцем во время 459; WIP и evidence сохранены. Handoff того состояния —
`artifacts/continuation-2026-11-14.md`. Решение 15.11 ниже обновило порядок
после возобновления работы.

Очередь 15.11.2026 (новейшее решение владельца после Claude Opus review):
**463 → 466 → 467 → 459 → 465 → 460 → 461 → 462 → 464**. Выполнять строго
по одному этапу. Этап 467 завершён; владелец снял паузу и разрешил продолжить
459 с трёх узких исправлений default failures, без рефакторинга suite.
Затем 465 обязан дать быстрый и стабильный контур разработки **до**
продуктовых этапов 460–464: нельзя продолжать разработку на 26-минутном
нестабильном suite. Полный handoff: `artifacts/continuation-2026-11-15-stage459-466.md`.
Этап 465 сохраняет все содержательные риски и отдельно перестраивает слои,
diagnostic mode, дубли и invalidation; эти изменения запрещены в текущем WIP 459.
Production feedback и known issues меняет только куратор после проверки результата.
Монолитный real не служит инструментом диагностики и не повторяется после
каждого fix; обязателен единый aggregate без пропусков на финальном runtime.

Отдельное решение владельца 16.11.2026: до push рабочей ветки выполнить
малый поезд 468, убирающий дубли Tests и Docs Check на `dev/**` при наличии PR.
PR/merge и последующие гейты main выполняет куратор.

Решение владельца 16.11.2026: полное ревью рабочего diff завершается до long
gates; committed-diff review пропускает только блокеры релиза, остальное идёт
в Roadmap. Каждый pre-freeze strong review проверяет весь актуальный diff.
После завершённого 464 этапы **469 + 470 идут одним поездом и одним PR**;
текущий общий fingerprint до 469 остаётся обязательным. После deploy — 60
минут мониторинга каждые 10 минут, обновление дашбордов и разбор нового фидбека.
Очередь: **461 → 462 → 464 → (469 + 470)**.

## Этап 481. Новый intent #170 после terminal failed — `done` 21.11.2026

Владелец 21.11 свёл этап к unit-тесту без реального ВМ. Защищаем только MCP:
новый более простой intent после failed отправляется отдельным POST, не
блокируется локально и не подменяет ответ upstream. Изменчивое поведение ВМ и
реальный recovery не проверяются. Прежний devtr6 exact-dedup сценарий —
историческое evidence, не gate.

- 481.1 Добавить синтетические unit-случаи recovery и upstream rejection,
  доказать их красными мутациями; real API, live ВМ и новые jobs не нужны.
  [PRD](PRD/этап-481-повтор-report-ai-после-failed.md). — `done` 21.11.2026

## Этап 482. Docs-only main: проверка предыдущего успешного Tests run — `done`

После merge 471+472 `previous_main_success` с `status=success` вернул пустой
список при существующем успешном run без этого фильтра. Fail-closed селектор
запустил полный suite: безопасная избыточность, а не пропуск проверок.

- 482.1 Отдельным техническим поездом установить причину расхождения API,
  добавить красный guard на существующий success и на отсутствие/ошибку
  evidence; исправить селектор без fail-open. Проверить docs-only main и
  обязательные CI-контуры по отдельному PRD. — `done`

## Этап 483. Устойчивый критерий live dedup stage 420 — `done`

По решению владельца до выпуска 479 уточнить критерий повторного intent на
основании сохранённых jobs: [PRD](PRD/этап-483-стабильный-dedup-stage420.md).
Положительный exact-intent guard сохраняется; `ready_to_save` требует
доказанно отличающуюся структуру. Для `existing_report_matched` новое
решение владельца 20.11 задаёт постоянный upstream contract в этапе 485:
старый отчёт с иной recognized structure принимается и читается.

- 483.1 Красный oracle и адресные проверки выполнены; прежнее ожидание
  ответа ВМ заменено решением владельца этапа 485. — `done`

## Этап 489. Расследование `get_invoices` errors без traceback — `done`

Во время мониторинга 474 найдены две записи `Error calling tool 'get_invoices'`
без traceback. Деградация workers и связь с релизом не доказаны. Сначала
сопоставить runtime/nginx/audit и получить безопасный error class, correlation
ID и форму параметров. Исправления, retry и изменение таймаутов до установления
причины запрещены. [PRD](PRD/этап-489-расследование-get-invoices-errors.md).

- 489.1 Сопоставить обе записи с runtime трёх workers, nginx и audit; источник
  и класс не определяются существующими полями, подготовить отдельный
  privacy-safe diagnostics PRD. — `done` 21.11.2026

## Этап 487. Scheduled Claude: диагностика доступности коннектора (#180) — `stop`

По переданной клиентом проверке 12.11 scheduled-запуск в 08:06:40 UTC не дал
запросов `Claude-User` в nginx и завершился без данных. Ручной запуск той же
задачи в 08:32:48 UTC дал такие запросы и данные клиники. Это подтверждает, что
scheduled-запуск не дошёл до MCP, а ручной дошёл; более конкретный внутренний
механизм Anthropic не установлен. Серверная диагностика и implementation не
требуются: runtime, таймауты, токены и retry не меняем. Workaround — ручной
`Run now` или ручное сообщение; повторную проблему эскалировать в Anthropic с
временами запусков. Отдельный timeout `get_medical_cards_by_date` не закрыт и
не относится к этому выводу. #139 с другими транспортными признаками не
привязываем к этому результату.

- 487.1 Клиент сопоставил scheduled и ручной запуск. Решение владельца
  30.11.2026: этап закрыт со статусом `stop`, дальнейших работ по этому
  обращению на стороне Vetmanager MCP нет. — `stop` 30.11.2026

## Этап 488. Report AI: semantic guardrails и классификация услуг (#307/#329) — `done`

Документный этап для prompt helper и связанных инструкций, а не универсальный
классификатор номенклатуры и не исправление upstream. В #307 recognized-структура
посчитала медкарты вместо уникальных дней; в #329 агрегат потребовал
классификации реальной номенклатуры клиники.
[PRD](PRD/этап-488-report-ai-semantic-guardrails.md).

- 488.1 До сохранения или выдачи ответа проверять соответствие recognized-метрики
  запросу. Для уникальных дней требовать явного подтверждения distinct по дате;
  при несоответствии не выдавать количество карт как ответ, а использовать
  проверенный direct-read fallback либо обозначить ограничение. — `done` 21.11.2026
- 488.2 Задокументировать порядок для приёмов, операций и койко-дней: прочитать
  реальную номенклатуру, показать критерии и исключения, неоднозначную
  классификацию уточнить у клиники. Не относить анестезию и расходники к
  операциям и не заменять койко-дни числом медкарт. — `done` 21.11.2026

## Этап 486. Проверяемый live harness stage361 — `done`

[PRD](PRD/этап-486-live-harness-stage361.md). Test-only усиление после controlled
probe, без вывода raw description/PII и без изменений production runtime.

- 486.1 Offline red/green guards и harness. — `done` 21.11.2026
- 486.2 Strong review, focused devtr6, свежий strict real aggregate, commit и
  committed-diff review. — `done` 21.11.2026
  Focused stage361 passed, real aggregate 147/147, восемь свежих групп,
  cleanup 0; оба committed-diff reviewer дали валидные verdict на полном diff.
  Их блокирующие замечания закрыты адресными guards, real aggregate и Spark
  scout после исчерпания strong-бюджета; evidence — AssumptionLog.

## Этап 485. Постоянный upstream contract повторного Report AI intent — `done`

Решение владельца 20.11 заменило временное исключение: ВМ может вернуть
matched старый отчёт с иной recognized structure; MCP принимает его и отдаёт
читаемые данные. [PRD](PRD/этап-485-постоянный-upstream-contract-report-ai.md).
Старые красные JUnit сохраняются как историческое evidence. Stage 420 и 422
используют общий helper. По новому решению владельца после восстановления
сети группы 422, export и workers повторены последовательно и прошли; причина
прежних отказов вероятно сетевая/нагрузочная, но не доказана однозначно.

- 485.1 Обновить live oracle и offline guards, удалить временное aggregate
  исключение, синхронизировать inventory и evidence. — `done` 20.11.2026
- 485.2 Focused/owning/fast/default, сильное ревью, адресные real группы и
  strict aggregate; commit/push только при полностью зелёных gates. — `done` 20.11.2026
  Focused 64 passed, fast 3671 passed, default 5103 passed; real aggregate
  140/140, cleanup 0, без skips. Evidence — AssumptionLog.

## Этап 484. Пригодность existing_report_matched на стороне MCP — `done`

[PRD](PRD/этап-484-пригодность-existing-report-match.md). Решение владельца
20.11.2026 — вариант В, совместимый с постоянным контрактом 485: старый
matched-отчёт с другой recognized structure и корректный пустой результат
остаются успешными; fail-closed
только на явной непригодности чтения данных или ссылки. Выбор upstream-кандидата
остаётся вопросом ВМ.

- 484.1 Контракт/runtime, guards и PRD согласованы с решением владельца.
  На base 486: inventory 5140, owning 191, fast 3708, default 5140, live GET
  корректного пустого match успешен; real aggregate 147/147, восемь групп,
  cleanup 0, skips 0. Commit `b50ce6c7` прошёл committed-diff review Spark,
  Astra и Kimi без findings и отправлен в `origin/dev/stage-484-match-suitability`.
  PR/merge/deploy — куратор. — `done` 21.11.2026
## Этап 490. Узкая диагностика отказов `get_invoices` — `done`

Read-only расследование 489 подтвердило пробел: в runtime есть имя инструмента
и request ID, но нет безопасного класса исключения, upstream status и формы
параметров. Добавить только allowlisted диагностическое событие и сторожа
приватности; production replay и изменение retry/timeout не нужны.
[PRD](PRD/этап-490-безопасная-диагностика-get-invoices.md).

- 490.1 Показать красный privacy guard, реализовать адресное событие, проверить
  его на стенде и провести применимые release gates. — `done` 29.11.2026

**Общие ограничения evidence 491–493.** Количество обновлений не равно числу
эксплуатируемых уязвимостей. Не все CVE nginx достижимы в текущем конфиге;
`pip-audit` не проверяет host, OS-слои, конфигурацию или фактическую
эксплуатируемость. Отсутствие прямых вызовов затронутых cryptography API не
доказывает безопасность всей транзитивной цепочки. Текущие rollback-код,
snapshot и GHCR tag сами по себе не доказывают восстановимость без потери
данных или происхождение нового образа.

## Этап 491. Production host security maintenance — `done`

Read-only аудит 21.11.2026: nginx `1.24.0-2ubuntu7.6` при candidate
`1.24.0-2ubuntu7.21`, host Python `3.12.3-1ubuntu0.10` при candidate `0.17`;
также доступны обновления OpenSSL, OpenSSH, Docker и kernel. Между версиями
nginx в changelog 28 уникальных CVE, но текущий конфиг не включает HTTP/2,
mail proxy, `ssl_preread`, `try_files`, `alias` и njs: это ограничивает
reachability части проблем и не заменяет патчи. Наличие 220 обновлений, из
которых 140 пришли из security-канала, не означает 140 уязвимостей.

**Риски и стоп-условия.** High: обновление OpenSSH/nginx/Docker может закрыть
административный или публичный доступ, а reboot дать простой. Critical при
неверном rollback: восстановление host snapshot может потерять записи после
снимка; `rollback_db.sh` намеренно пересоздаёт БД и не является откатом пакетов.
Без независимого console-доступа, окна, изолированного restore-теста и плана
сохранения/сверки новых записей изменения не начинать. Snapshot без такой
проверки не принимать. При неуспешном SSH/nginx/Docker post-check остановиться
на текущем шаге; простой более 30 минут — инцидент.

- 491.1 До изменений создать PRD/runbook: console-доступ, snapshot/backup и
  доказанное восстановление с RPO ≤1 час как верхним пределом и pre-change backup
  не старше 30 минут, точный список и порядок пакетов, симуляция apt,
  `nginx -t`, контролируемый restart, rollback без автоматического возврата
  БД/snapshot, измерение простоя и проверки public smoke, release-state и всех
  MCP workers. Не выполнять unattended полный upgrade. — `done` 21.11.2026
  [PRD](PRD/этап-491.1-production-host-security-preflight.md).
  Вертикальная проверка backup/restore 22.11.2026: свежий `pg_dump -Fc`
  зашифрован потоком и восстановлен из off-host копии на отдельном host в
  новой internal Docker network и новом volume. Схема, constraints,
  агрегаты, запуск приложения и дешифрование проверены; временный restore
  удалён. Независимая console, RPO при реальном переключении и новые
  pre-change копии перед каждой пакетной группой остаются входными gates
  491.2; эта проверка не разрешает начать пакетные шаги.
- 491.2 Host security maintenance отдельными группами. — `done` 29.11.2026
  [Регламент и результаты](PRD/этап-491.2-подготовка-host-security-maintenance.md).
  SSH-группа обновлена 23.11 до `1:9.6p1-3ubuntu13.20`. 29.11 обновлены nginx
  (`1.24.0-2ubuntu7.21`), пять пакетов host Python (`3.12.3-1ubuntu0.17`)
  и два пакета OpenSSL (`3.0.13-0ubuntu3.16`). Перед каждой группой проверены
  свежий off-host backup, isolated restore и прямая/обратная симуляции.
  Новый nginx, Fail2ban, публичный smoke, новые SSH-входы и 3/3 workers
  проверены. По 491.1 выполнены MCP initialize и tools/list. Отдельный
  authenticated tools/call не выполнялся. Активация новой OpenSSL во всех
  host-процессах подтверждена после 491.3. Обновление Docker в этом этапе
  отклонено: live-restore выключен. Возврат к обновлению возможен в отдельном
  окне после проверки сценария остановки и восстановления PostgreSQL, Redis и MCP.
- 491.3 Новый kernel и контролируемый reboot. — `done` 29.11.2026
  Production загрузился на `6.8.0-151-generic` из семейства
  `linux-image-virtual`. Старая версия `6.8.0-90-generic` оставлена в GRUB
  с проверенными образом и initramfs. Свежий off-host restore, SSH,
  PostgreSQL, Redis, nginx, Fail2ban, 3/3 workers, публичные проверки и
  MCP initialize/tools/list прошли. Старых host OpenSSL mappings нет.
  Релиз приложения `e61127d` сохранён.
## Этап 492. Воспроизводимые Python dependencies и security audit — `done`

23.11.2026: по handoff куратора production 492 выпущен и принят: 3/3 healthy
workers, image/freeze parity, ручной audit и отдельный GitHub Production Python
dependency audit успешны. Ниже сохранён предрелизный снимок и его тогдашние
ограничения; четыре cryptography finding остаются входом этапа 493.

Checkout `dev/stage-492-dependencies`, base `e5d00f92`. Snapshot и
candidate audit реализованы; после корректировки worker discovery fast
(3799 passed), default (5233 passed, coverage 88%), PostgreSQL (8 passed),
fingerprint gates и amd64 source builds прошли. Полный corrective Astra/Kimi
review получен; последующие адресные fixes после исчерпания strong budget
проверены Spark scout и тестами. Итоговый Spark committed review нашёл high:
scheduled audit не сверял общий worker image ID с выпущенным image ID; красный
regression показал ошибочный успех, после исправления focused/owning (21 passed),
fast (3803 passed), default (5237 passed, coverage 88%) и PostgreSQL (8 passed)
прошли, оба manifest complete. Новый несекретный expected image ID должен быть
задан куратором после отдельного deploy; отсутствие или mismatch оставляет
operational gate красным. **Code remediation gate** для reviewed
push/merge отделён решением владельца от **operational production gate**:
разрешённый read-only scan 22.11 охватил
все три running worker с одинаковыми image ID/freeze, но production содержит
`pip 25.0.1` вместо candidate freeze `26.2` (прямое ограничение `26.2.0`)
и шесть дополнительных advisory ID для этой версии. Raw JSON каждого worker
машинно сопоставлен с candidate: все шесть ID отсутствуют в candidate,
четыре временно известных `cryptography` ID остаются, другого package drift
нет. Policy не расширена, временный dedicated key адресно удалён, GitHub
Secrets не записаны. Это доказывает исправление в candidate для code gate,
но не закрывает красный operational production gate: после отдельного ночного
deploy нужен повторный scan/parity всех workers; новые advisory или drift — стоп.
Application release следует backup/rollback/трёх-slot checks `README.md` и не
зависит от package/console/observer gates host maintenance 491.2.
PR #85 остаётся draft до application readiness; merge main с успешными Tests
запускает штатный deploy workflow в разрешённом окне до 07:00 МСК.
На 22.11 production ещё не был обновлён; 493 запускался только после принятия snapshot.
[PRD](PRD/этап-492-python-dependency-snapshot-audit.md).

Исходное расхождение `cryptography` между Dockerfile и `pyproject.toml`
устранено: обе сборки используют экспорты с hashes из одного `uv.lock`.

**Риски и стоп-условия.** High: разные установки в `base`, `production`,
`test` и отдельный `anyio` install могут сохранить расхождение даже при lock;
hashes одной архитектуры/Python ABI могут сломать clean build. Snapshot должен
покрывать весь транзитивный граф нужных production/test окружений и платформ,
включая wheel/sdist правила; production image проверяется отдельно. Medium:
зелёный `pip-audit` не означает полную безопасность. До 493 прежние четыре
finding остаются явно известными и временно принятыми, новые findings без
разбора блокируют operational release. Reviewed code remediation можно
push/merge до deploy только с доказанным candidate fix; 492 не выдаётся за
уже выполненное production security-fix.

- 492.1 Сделать единый воспроизводимый dependency snapshot с hashes,
  синхронизировать ограничения Dockerfile/pyproject и отдельные anyio install,
  проверить clean production/test builds на целевых архитектурах и применимые
  default/real gates. Несоответствие фактического production окружения
  snapshot — стоп для operational gate, но не для reviewed code push/merge
  при машинно доказанном candidate remediation. — `done` 23.11.2026
- 492.2 Добавить `pip-audit` фактического зафиксированного production
  окружения в регулярную проверку, закрепить политику известных/новых findings
  и версию самого сканера. Не включать автоматическое обновление production,
  не подавлять findings молча и не выдавать Python audit за полный container
  OS scan. — `done` 23.11.2026

## Этап 493. Python 3.12.16 и cryptography 50 security release — `done`

23.11.2026: PR #86 вмержен, release commit `3b62a46`, merge `91169ad4`.
Проверенный официальный ECR amd64 Python 3.12.16 опубликован в GHCR и закреплён
по digest; production image `sha256:406fe1c0…` содержит `cryptography` 50.0.2
с OpenSSL 4.0.3. Все три workers healthy, freeze совпадает с merge snapshot;
public health/readiness и MCP smoke успешны. Пять прежних зашифрованных записей
читаются, Alembic current равен head, новых миграций нет, прежний release/image
и rollback bundle доступны. Ручной и отдельный GitHub workflow audit подтвердили
3×82 пакета и ноль advisory IDs. Real aggregate не выполнялся без credentials;
это ограничение зафиксировано в handoff. Открытых release blockers нет.
[PRD](PRD/этап-493-python-cryptography-security-release.md).

Исходное состояние до 493: MCP container использовал Python 3.12.15 и `cryptography 46.0.7` с OpenSSL
3.5.6 в wheel. Python 3.12.16 — security release; четыре уникальных finding
`pip-audit` для cryptography полностью закрываются версией 50.0.0. Прямой код
MCP использует только `Fernet`, но это не отменяет обновление. Текущий GHCR
`python:3.12-slim` всё ещё указывает на прежний digest с Python 3.12.15.

**Риски и стоп-условия.** High: новый GHCR digest может изменить не только
Python, но и OS-пакеты; tag не доказывает происхождение. Major upgrade
cryptography может затронуть транзитивных потребителей и ранее зашифрованные
данные. Critical при неверном rollback: deploy запускает `alembic upgrade`, и
возврат старого image не откатывает схему/данные. Остановить выпуск при
непроверенном digest/содержимом, несовпадении версий в production image,
прежних audit findings, ошибках Fernet/OAuth или неподтверждённой
совместимости старого image со схемой. Новые миграции БД выходят за scope;
автоматический DB rollback запрещён.

- 493.1 Сначала опубликовать base image с проверенным источником и Python
  3.12.16, затем обновить immutable digest и `cryptography>=50,<51` в MCP после
  этапа 492. Проверить версии и содержимое именно production image, чтение
  ранее зашифрованных данных, Fernet/OAuth/auth и транзитивные зависимости.
  Сохранить прежний image/digest и rollback manifest; подтвердить, что старый
  image совместим со схемой после deploy. Провести полные default/real gates,
  повторный `pip-audit`, deploy, public smoke и мониторинг; мажорную ветку
  Python одновременно не менять. — `done` 23.11.2026

## Этап 494. Справочник и пагинация диагнозов (#186) — `done`

**Роль / проблема / evidence.** Клиническая роль не подтверждена; рабочая задача —
выбрать диагноз из ограниченной страницы справочника. В #186 `limit=10`, `offset=0`
не дал ожидаемой страницы и метаданных. Текущий `get_diagnoses` читает
`MedicalCards/AllDiagnoses`, то есть диагнозы, встречающиеся в медкартах; новый
публичный `Diagnoses` описывает отдельный справочник. Их эквивалентность и
фактическая пагинация не доказаны.

**Эффект / проверка / почему сейчас.** Предсказуемая выдача нужного набора
диагнозов без подмены полного справочника использованными значениями и без ложных
признаков полноты. После 501 сравнить `Diagnoses` и `AllDiagnoses`, воспроизвести
исходный запрос и следующую страницу, сверить ID, offset и продолжение с API.
Разрешены только read-only `Diagnoses` list и `Diagnoses/{id}`; CRUD не входит.

- 494.1 После 501 исследовать семантику и права `Diagnoses` против
  `AllDiagnoses`, воспроизвести #186 на стенде и подготовить PRD. Не заменять
  текущий endpoint до доказанства эквивалентности нужного сценария. — `done`
- 494.2 Показать красный regression на limit/offset и метаданные; реализовать
  выбранный read-only контракт и при необходимости `Diagnoses/{id}`. Не маскировать
  отсутствие upstream-пагинации локальным срезом без явного решения; POST/PUT/DELETE
  справочника не добавлять. — `done`
- 494.3 После release повторить исходный сценарий и выполнить общий feedback gate
  для #186; без успешного повтора `fixed` запрещён. — `done` 29.11.2026
  PR #98 выпущен merge `fb31e3ec25323d31aca5f37aed223edadd47d868`; три workers
  healthy, public/auth smoke успешен. Старый endpoint сохранил игнорирование offset
  и отсутствие totalCount; новый каталог дал разные страницы и totalCount.
  #186 `linked`, known issue #104 `workaround_available`, не `fixed`.
## Этап 495. Имя врача в `get_daily_schedule` (#185) — `done`

**Роль / проблема / evidence.** Клиническая роль не подтверждена; для работы с
расписанием нужно понятное обозначение врача. В #185 placeholder воспринят как ошибка.
Текущий контракт намеренно возвращает `[user:<id>:first_name]` во всех режимах и
описывает разрешение имени уполномоченным сотрудником вне сессии агента; отсутствие
проекции полного имени в MCP не является само по себе дефектом.

**Эффект / проверка / почему сейчас.** Понятный сценарий без ослабления privacy.
Проверить исходное расписание, сохранение адресного placeholder и существующий путь
разрешения вне модели. Свежий запрос показывает проблему понятности, а наивное
автоматическое раскрытие ФИО создало бы privacy-регресс.

- 495.1 Подготовить PRD с privacy-матрицей: выбрать документационное/UX исправление
  либо подтвердить существующий workaround. Автоматическую проекцию полного имени
  не реализовывать без отдельного решения владельца; N+1 запросы не добавлять.
  [PRD](PRD/этап-495-имя-врача-в-расписании.md) и уточнение в README. — `done`
- 495.2 Куратор принял живой сценарий локальной подстановки после публикации
  документации в PR #92. Повторное чтение production подтвердило #185
  `linked` и known issue #105 `workaround_available`. — `done`

## Этап 496. Таймауты чтения медкарт (#182/#183) — `stop`

**Роль / проблема / evidence.** Клиническая роль и владелец причины не подтверждены;
чтение медкарт дважды завершилось timeout. #182/#183 имеют разные fingerprints;
фаза отказа и применимый лимит не установлены, общий read timeout — 20 секунд.

**Эффект / проверка / почему сейчас.** Воспроизводимое чтение либо честная неполная
выдача без бесконтрольного роста timeout. Раздельно сопоставить оба отказа с
runtime/upstream и после адресного release повторить каждый исходный запрос. Два
свежих отказа уже мешают работе, но не доказывают общую причину.

- 496.1 Раздельно сопоставлены формы вызовов, runtime и имеющаяся телеметрия.
  Классы проявлений и границы доказательств описаны в
  [PRD 496](PRD/этап-496-таймауты-чтения-медкарт.md). — `done`
- 496.2 Точечный `MedicalCards/MedicalcardItemByClient` требует заранее
  известного ID карты. Связь с причиной отказов списков не установлена. — `stop`
- 496.3 Обращения #182 и #183 разобраны раздельно. В #106 и #107 записаны
  причина остановки и условие пересмотра. Повторное чтение подтвердило
  `linked` у отчётов и `acknowledged` у обеих known issues. — `done`

Решение владельца 30.11.2026: работы по текущим обращениям завершены.
К анализу вернуться при новом обращении, сопоставив его отдельно с #182 и #183.
Порядок повторного разбора зафиксирован в [AssumptionLog](AssumptionLog.md).

## Этап 497. Поле `treatment` в медкарте (#190, #210, #212) — `stop`

#190 сообщает об отсутствии отдельного текста лечения в медкартах по датам.
Роль автора не подтверждена. Сверка REST и MCP по датам и ID на стенде
подтвердила чтение `description` на адресном примере с признаком назначения.
Самостоятельное поле `treatment` не обнаружено. `in_treatment` — значение
`Admission.status`. Текст описания лечения хранится в `description` медкарты.
[PRD и evidence](PRD/этап-497-контракт-чтения-медкарты.md).

- 497.1 Сверить контракт и подтвердить путь чтения медкарты. Подготовлен
  документационный результат, #190 переведён в `triaged`, known issue #108.
  — `done` 29.11.2026
- 497.2 Решение куратора 30.11: отдельное поле `treatment` не добавлять.
  Для текста использовать имеющееся чтение `description` медкарты, для
  состояния приёма — `Admission.status`. При новом запросе на отдельную
  сущность сначала установить её источник. Решение относится к #190 /
  known issue #108. Повторы #210 и #212 уточняют необходимость различать
  пустой текст и отсутствующий источник. Сценарий по-прежнему проверяется
  через `description`. Пересмотр при подтверждении отдельного источника. — `stop`

## Этап 498. Отдельные клинические документы (#187) — `stop`

**Роль / проблема / evidence.** Клиническая роль не подтверждена; для аудита оформления
нужны лабораторные протоколы, выписки и назначения. #187 подтверждает потребность.
OpenAPI `4e3b0e5` документирует read-only `GET medicalCards/laboratoryResults` с
обязательным `client_id`, `limit` и `offset`: возвращаются активные медкарты
клиента с уже записанным результатом. Это не Provider API заявок.

**Эффект / проверка / почему сейчас.** Выборка помогает найти активную медкарту
с уже записанным лабораторным результатом. Источник — HTML
`data.medicalcards[].healing_process`, на проверенной карте совпавший с
`description` базового чтения 497. Наличие самостоятельного протокола,
выписки или назначения эта сверка не подтверждает. Приёмка 498.1 проверяет
права, privacy, пагинацию, результат и его связь с базовой картой на стенде.

- 498.1 [PRD](PRD/этап-498-лабораторные-результаты.md) и read-only
  `get_laboratory_results` проверены по правам, privacy, пагинации и связи
  с базовой картой на стенде. Кандидат передан куратору. — `done` 29.11.2026
- 498.2 После merge и deploy куратор повторяет исходный сценарий и завершает
  общий feedback gate #187 по фактам. — `done` 29.11.2026
  PR #99 выпущен merge `e61127da5bb4663ca0b45aa5f627aa0d9a21290b`.
  Чтение результата, следующая страница, базовая карта и деперсонализация
  успешны; недостаточный scope отклонён до REST. Самостоятельный документ
  не подтверждён. В #187 / known issue #110 зафиксированы результат и решение
  отложить отдельные документы до появления проверяемого источника чтения.
  Выпущенный инструмент остаётся доступен, #110 имеет статус `acknowledged`.

## Этап 499. Чтение шаблонов медкарт (#189) — `stop`

**Роль / проблема / evidence.** Клиническая роль не подтверждена; нужна инвентаризация
шаблонов и связей с диагнозами. #189 подтверждает запрос. OpenAPI перечисляет
limit/offset/sort/filter для GET `MedicalCards/MedcardsTextTemplates`. На стенде
все четыре параметра проигнорированы, фактические поля описаны в
[PRD 499.1](PRD/этап-499-medical-card-text-templates.md). Владелец исключил
исправление upstream. Подготовлен альтернативный контракт по назначению
шаблона. Два живых GET 29.11 дали HTTP 200 и один и тот же список из 86 записей.

**Эффект / проверка.** Предсказуемый список реально доступных
шаблонов. Для приёмки повторить исходное чтение, проверить страницы, поля и scope.

- 499.1 Решение куратора 30.11: инструмент не выпускать. Два режима
  вернули один набор из 86 записей, а параметры выборки эффекта не дали.
  Однорежимный список тоже не выпускать: он не покрывает заявленную
  инвентаризацию со связями с диагнозами и требует полного чтения upstream.
  По #189 / known issue #109 пересматривать этап после появления проверенного
  контракта нужной выборки или нового обоснованного сценария. — `stop`
- 499.2 Выпуск и проверка исходного сценария остановлены вместе с 499.1.
  Фидбек остаётся связанным с #109 в статусе `acknowledged`. — `stop`

## Этап 500. Серверный агрегат услуг по филиалу (#188) — `stop`

Владелец выбрал Report AI для подсчёта выбранных услуг за год или иной период
в разрезе филиала и ответственного. Отдельный серверный агрегат в MCP
и новый массовый маршрут чтения не планируются.

- 500.1 Решение записано в #188 и known issue #111 с правилами независимой
  сверки. Отдельный агрегат снят с очереди. — `done` 29.11.2026
- 500.2 Итоги Report AI для исходного набора услуг пока не подтверждены.
  Перед выставлением `fixed` сверить результаты с группировкой строк
  штатной выгрузки Ветменеджера, сформированной вне Report AI, по тому же
  периоду, услугам, статусам, возвратам, филиалам и ответственным.
  Критерий — совпадение счётчиков по каждой группе и общего итога.
  Проверка остаётся условием закрытия обращения #188. — `stop`
## Этап 501. Синхронизация публичного OpenAPI перед spec-dependent работами — `done`

Documentation-only этап перед 494. Локальный
`artifacts/vetmanager_openapi_v6.json` синхронизирован с чистым
`vetmanager-openapi` master commit `4e3b0e5`: 143 paths, 194 operations,
86 schemas, SHA-256 `f62902165ef950de7303c27b572b68d08ed3a5cf8fa96ee58ec720e64e53290b`.
Предыдущая копия содержала 101 path, 129 operations и 36 schemas.

**Правило источников.** Решение владельца 28.11.2026: код фактической
реализации — окончательный источник истины при расхождении; OpenAPI
документирует контракт. Ни схема, ни исторический runtime probe сами по себе не
доказывают текущее поведение. Расхождение исследуется и записывается, закрытая
реализация в публичные артефакты не переносится.

**Зафиксированные documentation gaps.** `update_invoice` вызывает
`PUT /rest/api/invoice/{id}`, которого нет в OpenAPI. Публичная спецификация не
содержит `report-ai-job`, включая используемый `POST .../{id}/reject`, и не
доказывает `treatment`; состав полей и связи `MedcardsTextTemplates` также не
подтверждены. Параметры `messages/reports` и `user/anonymousList` расходятся с
текущими MCP-вызовами. Семантика `Diagnoses` против `AllDiagnoses`, фактические
поля лабораторного HTML и поведение invoice create/pay требуют проверки, а не
слепого доверия схемам. Оба invoice POST помечены upstream «на тестировании».

- 501.1 Скопировать актуальный JSON, зафиксировать source commit, правило
  источников и известные пробелы в `AGENTS.md`, `AGENT_ONBOARDING.md` и
  `artifacts/api-research-notes-ru.md`. Runtime, commit/push/deploy и production
  feedback не менять. — `done` 28.11.2026
## Этап 504. Вложения в медкартах (#194, файловая часть #191) — `done`

[PRD](PRD/этап-504-вложения-медкарт.md).

- 504.1 Подтверждены файловый маршрут, синтетическая матрица и стенд. — `done` 01.12.2026
- 504.2 `attachments` для чтения карты и выписки выпущены в составе
  `1e88fb1`, публичная MCP-проверка прошла. — `done` 01.12.2026
- 504.3 Принять результат по разрешённому devtr6. На целевом MCP оба
  инструмента вернули по два вложения без дублей. JPEG и PDF открылись
  с HTTP 206. Исходные клиентские случаи разобраны с личными ответами.
  Возврат при повторе с обезличенным примером конкретного клиента.
  Повтор #213 про отдельную вкладку «Файлы» проверяется в 517 вместе с 432.
  — `done` 02.12.2026

## Этап 505. Полнота сводки выписки (#195) — `done`

Выкатили через PR №110 на `b251252`. [PRD и эксперименты](PRD/этап-505-полнота-выписки.md).

- 505.1 Название диагноза разрешается по точному ID. После выкладки MCP
  вернул название из каталога и сохранил исходный `diagnos`. — `done`
- 505.2 На devtr6 реестр дал одну подтверждённую запись в день вакцинации
  и ноль на следующий день. Оба ответа сохранили `complete=false`
  и пояснение о непроверяемой полноте. — `done`
- 505.3 Default 5319/5319, PostgreSQL 8/8, real 149/149 и 20 проверок PR CI.
  После выкладки пройдены три MCP-сценария и 30 минут наблюдения.
  Исходный #195 сверяется при появлении разрешённого примера. — `done`
- Проверка первичной отметки из #214 вынесена в 520. Решение о полноте
  текущей выписки сохраняется.

## Этап 502. Создание и оплата счёта только с максимальным финансовым правом — `stop`

**Решение владельца 28.11.2026.** Утверждены оба MCP write-инструмента для
`POST /rest/api/invoice/createinvoice` и `POST /rest/api/invoice/payinvoice`.
Это явно пересматривает запрет этапа 162 на создание счетов, но не разрешает
`add_invoice_document`, удаление счетов/позиций или generic financial CRUD.
Оба upstream метода помечены «на тестировании». Исследование и реализация разделены. Решение владельца о допустимых операциях сохранено.

**Обязательная граница доступа.** Существующее максимальное финансовое право —
`finance.write` (`token_scopes.py`); оно входит в presets Finance и Full Access.
Новый scope не вводить. Оба tools регистрируются в `TOOL_REQUIRED_SCOPES` строго с
`finance.write`, скрываются из `tools/list` и отклоняются при вызове без него;
на всех остальных правах они не регистрируются и не работают. Второй REST-слой
обязан сохранить fail-closed mapping `invoice -> finance.write`. Нужны красные
guards deny-by-default для каждого другого preset и для обоих слоёв.

**Обязательный сценарий.** Preview не выполняет POST; запись возможна только после
отдельного явного confirm того же канонического preview. После записи обязательны
readback и финансовая сверка. До реализации исследуются защита от дублей,
неопределённый исход, retry/idempotency по фактическому контракту: после timeout,
разрыва или неизвестного результата сначала read/reconcile; неподтверждённый
повторный POST запрещён. Нельзя обещать idempotency key, которого upstream не
поддерживает.

**Контракт createinvoice.** Новый счёт создаётся только в `save`. Обязательные
`invoice_data` и `goods` проверяются по публичной схеме: `goods` — JSON-строка с
массивом, в позициях `pa`/`pac`, `pr` — сумма строки, отрицательные ID комбинаций
раскрываются сервером. Переданный `amount` может отличаться от сохранённого итога;
поэтому preview не подменяет readback и сверку. Авторство и ответственный врач не
выдумываются из внешнего `user_id`.

**Контракт payinvoice.** Проверяются активный сотрудник, его доступ к клинике,
`client_id`, `invoice_id` и `amount`; кассу выбирает сервер. Нулевая сумма может
использовать аванс или провести в долг, переплата становится авансом. Preview обязан
явно показывать выбранный режим и финансовые последствия, не утверждая неподтверждённый
выбор кассы заранее.

- 502.1 Research и PRD с Architecture Critique: сверить публичный OpenAPI с
  фактической реализацией и стендовым поведением без production writes; определить
  точные MCP contracts, preview/confirm binding, readback/reconciliation, матрицу
  ошибок и защиту от дублей/неопределённого исхода. Идемпотентность и retry принимать
  только по доказанному контракту. [PRD и read-only evidence](PRD/этап-502-создание-и-оплата-счёта.md).
  Куратор принял документацию и 10 read-only GET HTTP 200; POST и production write
  не выполнялись. — `done` 29.11.2026
- 502.2 Сначала показать красные guards `finance.write`, tools/list, deny-by-default,
  preview без POST и обязательного confirm, затем реализовать оба узких tool и второй
  fail-closed REST-слой. Добавить readback, финансовую сверку и запрет повторного POST
  при неизвестном исходе. — `stop`
  Условие пересмотра — подтверждение deployed-профиля, целевого read-only контракта
  финансовых фактов под Finance, серверной привязки сотрудника и веб-согласия,
  денежной точности/атрибуции и upstream-защиты согласованного эффекта от гонок.
  В окне 29.11 разрешён тестовый контур, read-only GET списка счетов
  с имеющимся ключом вернул HTTP 200 также при проверке со scope Finance.
  Этот же профиль штатно отклонил чтение `user`, `pet`, `good`.
  Нужны разрешённые источники этих фактов, deployed-профиль и защищённая сверка.
  Пишущий транспорт остаётся выключенным.
- 502.3 На стенде использовать только собственные синтетические клиента, питомца,
  счета и оплаты; проверить создание в `save`, goods/amount, кассу, аванс/долг/
  переплату, readback и контрольные суммы. Production write не входит в acceptance.
  Стендовые записи остановлены вместе с 502.2. Исходное обращение для
  этапа 502 не указано. — `stop`

## Этап 503. Классификация ответов Report AI — `done`

[PRD](PRD/этап-503-report-ai-error-codes.md).

- 503.1 Выпущено 18.12.2026 через PR №127 на RU и EU, коммит `c3cf8976`. Проверены 401 и 404, поддержка FORBIDDEN сохранена. Владелец принял 403 NO_ACCESS для этого выпуска по профильному тесту. — `done`

## Этап 507. Ответы на фидбек в кабинете и для агента — `done`

[PRD](PRD/этап-507-ответы-в-кабинете.md).

- 507.1 Общая проекция чтения привязана к аккаунту владельца. — `done` 01.12.2026
- 507.2 Кабинет и MCP-чтение по номеру выпущены в составе `1e88fb1`.
  Миграция 34 применена, `get_my_feedback` зарегистрирован. — `done` 01.12.2026
- 507.3 На целевом сервере сервисная проекция вернула запись владельцу
  и скрыла её от другого аккаунта. HTTP, bearer/OAuth и браузер двух
  аккаунтов проверены на стенде, визуальное Astra-ревью завершено. — `done` 01.12.2026
- Следующая очередь интерфейса: нейтральная группировка OAuth, различие Claude и
  Claude Code, видимая маркировка учебных примеров до карточек и ссылка на личную
  поддержку с лендинга. Эти замечания относятся к существующему интерфейсу.

## Этап 508. Причины HTTP 400 на POST /mcp — `done`

[PRD](PRD/этап-508-причины-mcp-400.md).

- 508.1 Исторические агрегаты подтвердили всплеск в `other`; точная причина
  недоступна с существующей детализацией. — `done` 01.12.2026
- 508.2 Ограниченные причины в существующей метрике выпущены в составе
  `1e88fb1` и проверены живым SDK на релизном дереве. Первый срез на
  целевом сервере показал сопоставимые общие 400 и `other`; естественных
  событий новых категорий пока нет. Мониторинг продолжается. — `done` 01.12.2026
## Этап 516. Рабочие метрики трёх воркеров — `done`

[Постановка](PRD/поезд-515-520-фидбек-и-наблюдаемость.md#516-метрики-инструментов-и-report-ai-со-всех-воркеров).

- 516.1 Подтверждены источники рабочих счётчиков, сводок и gauges, а также границы учёта HTTP и таймаутов. — `done`
- 516.2 Проверен однократный учёт общего агрегата трёх слотов и отдельные проверки доступности. — `done`
- 516.3 Сверены контрольные суммы и доступные независимые итоги. Доказательства и границы охвата переданы куратору. — `done`

## Этап 517. Диагностика источников лабораторных результатов (#198, #213) — `done`

[Постановка](PRD/поезд-515-520-фидбек-и-наблюдаемость.md#517-источник-первичных-лабораторных-результатов-198-213).

- 517.1 Стендовая сверка текста, карты и вложений выполнена. Для сравнения самостоятельного бланка с интерфейсом нужен отдельный разрешённый образец. — `stop`
- 517.2 Самостоятельный бланк и вкладка «Файлы» ждут подтверждённого клинического read-only API ВМ. — `done`
- 517.3 Проверено различие пустой выдачи, недоступного и неподдержанного источников. Зафиксирован минимальный контракт для ВМ. — `done`

## Этап 514. Удаление комментариев из кода и проверка в CI — `done`

[PRD](PRD/этап-514-комментарии-исходников.md).

- 514.1 Поясняющие комментарии удалены, необходимые машинные директивы
  и строки контракта сохранены. PR №117 прошёл объединённый полный прогон
  на 5389 тестах. Выкладка на `9877be7`, публичный MCP и три слота отвечают.
  — `done`
- 514.2 GitHub-проверка `Tracked source` зелёная в PR и `main`, синтетический
  комментарий приводит к отказу. Правило для `main` требует `Tracked source`.
  Успешная проверка в PR №117 подтверждена. — `done`
- 514.3 Правило и локальная команда проверки добавлены в `AGENTS.md`. — `done`
## Этап 518. Остатки по действующим складам — `done`

[Постановка и приёмка](PRD/этап-518-остатки.md).

- 518.1 Проверить stores и partyAccountDoc по ID склада без передачи user_id. На стенде совпали 11 из 11 пар товар/филиал. — `done`
- 518.2 Добавить адресное чтение с проверкой статуса, типа, филиала и полноты. Сохранить прежний агрегат. — `done`
- 518.3 На изолированной установке сверены два товара. Интерфейс и MCP показали 3.875 на активном складе. Товар с остатком только на архивном складе отсутствовал в интерфейсе, MCP вернул ноль по каждому действующему складу. — `done`
## Этап 532. Ведущий исполнитель и границы сдачи — `done`

[Постановка и приёмка](PRD/этап-532-процесс.md).

- 532.1 Уточнить роли и допустимый параллелизм — `done`
- 532.2 Различить промежуточную передачу и готовую ветку — `done`
- 532.3 Описать остановку и возобновление — `done`
- 532.4 Проверить сценарии передачи — `done`

## Этап 533. Безопасная публикация артефактов — `done`

[Постановка и приёмка](PRD/этап-533-процесс.md).

- 533.1 Составить матрицу разрешённых материалов — `done`
- 533.2 Подготовить синтетические отрицательные примеры — `done`
- 533.3 Встроить проверку перед публикацией — `done`
- 533.4 Проверить безопасный выход к PR — `done`

## Этап 534. Проверяемая сдача поезда — `done`

[Постановка и приёмка](PRD/этап-534-процесс.md).

- 534.1 Определить входы проверки и правила применимости — `done`
- 534.2 Сверить состав и исход тестов — `done`
- 534.3 Связать заключения с проверенной версией — `done`
- 534.4 Сформировать итог для куратора — `done`
- 534.5 Проверить отказ на устаревших результатах — `done`

Неблокирующее замечание рабочего ревью 534 касается раннего отказа
на относительном пути real evidence. Проверяющий отклоняет такой вход.

## Этап 535. Точные зависимости тестовых контуров — `done`

[Постановка и приёмка](PRD/этап-535-процесс.md).

- 535.1 Зафиксировать цепочки зависимостей — `done`
- 535.2 Разделить фикстуры и утверждения — `done`
- 535.3 Объяснять причину нового прогона — `done`
- 535.4 Доказать границы повторного использования — `done`

## Этап 536. Устойчивость длинных проверок — `done`

[Постановка и приёмка](PRD/этап-536-процесс.md).

- 536.1 Инвентаризировать действующие проверки среды — `done`
- 536.2 Закрепить изоляцию и сохранение результата — `done`
- 536.3 Описать восстановление после ошибки — `done`
- 536.4 Проверить аварийные сценарии на имитации — `done`

## Этап 537. Единые правила и скиллы сдачи — `done`

[Постановка и приёмка](PRD/этап-537-процесс.md).

- 537.1 Назначить первоисточник каждому требованию — `done`
- 537.2 Согласовать обязательное и дополнительное ревью — `done`
- 537.3 Подготовить скилл ведущего и процедуру приёмки — `done`
- 537.4 Провести пилот и измерить результат — `done`

## Этап 538. Верхняя граница дня при чтении приёмов — `done`

[Постановка и приёмка](PRD/этап-538-граница-дня-приёмов.md).

- 538.1 Проверить исходный сбой и добавить MCP-регрессии — `done`
- 538.2 Обработать недопустимую верхнюю границу в двух инструментах — `done`
- 538.3 Проверить совместимость и подготовить локальную сдачу — `done`

## Этап 526. Пагинация и полнота приёмов — `done`

[Постановка и приёмка](PRD/этап-526-приёмы.md).

- 526.1 Добавить ID к сортировке get_admissions. На стенде 432 уникальных из 433, с ID получены все 433. — `done`
- 526.2 В дневной сводке отделить усечение от отсутствия единого снимка. Воспроизведено ложное усечение 101 из 101. — `done`
- 526.3 Проверить границы 100 и 500, повторы ID, изменение итога и фактические страницы REST. — `done`

## Этап 527. Данные сотрудников в профиле питомца — `done`

[Постановка и приёмка](PRD/этап-527-профиль.md).

- 527.1 Воспроизвести прохождение синтетического адреса врача во вложенных счетах профиля. — `done`
- 527.2 Ограничить поля сотрудника в обоих режимах, не меняя разрешённые данные владельца. — `done`
- 527.3 Проверить ресурсы, компактную и полную выдачу, ответы без финансовых прав. — `done`

## Этап 528. Числа и товары Report AI — `done`

[Постановка и приёмка](PRD/этап-528-ячейки.md).

- 528.1 Воспроизвести маску дробного количества под «Кол-во» и «Продано, шт.», исправить распознавание. — `done`
- 528.2 Проверить отказ части каталогов и точное подтверждение названия. На стенде 29 из 29 совпали, потерю названий пока не воспроизвели. — `done`
- 528.3 Сверить JSON и CSV, точность, защиту телефонов и имён на матрице этапа 456. — `done`

## Этап 529. Причины пустого расписания — `done`

[Постановка и приёмка](PRD/этап-529-окна.md).

- 529.1 Собрать признаки пригодности табеля, занятости и запасной длительности. — `done`
- 529.2 Объяснять отсутствие смены, занятость, короткие окна и нехватку данных без раскрытия строк. — `done`
- 529.3 Проверить пересечения, ночные смены и прошлые даты. Контроль стенда дал 28 и 0 окон. — `done`

## Этап 530. Task — задачи по питомцу в Ветменеджере — `done`

В MCP сущность называется **Task**. UserCalls — технический псевдоним внутри адаптера REST.
Модель доступа согласована 19.12.2026 и записана в постановке этапа.

[Постановка и приёмка](PRD/этап-530-задачи.md).

- 530.1 Сверить опубликованный POST /rest/api/task и фактические GET userCalls с локальной OpenAPI. — `done`
- 530.2 Согласовать права создания и чтения, автора, каталог и проверку маршрутов. — `done`
- 530.3 Реализовать create_task по питомцу на дату для сотрудника или должности. — `done`
- 530.4 Добавить предпросмотр и однократное подтверждение без повтора POST при неопределённом исходе. — `done`
- 530.5 Проверить создание, ошибки 406 и чтение полученного ID на выделенной тестовой записи. — `done`
- 530.6 Реализовать get_tasks со строгим type=task, фильтрами и устойчивой пагинацией. На стенде 17 звонков и 0 задач. — `done`
- 530.7 Реализовать get_task_by_id, исключить звонки и лишние персональные данные. Сверить список и карточку. — `done`
- 530.8 Исследовать завершение через execCall, исполнителя и побочные действия. Зафиксировать поддерживаемые операции до расширения записи. — `done`

## Этап 531. Строки предпросмотра Report AI до сохранения — `done`

[Постановка и приёмка](PRD/этап-531-предпросмотр-до-сохранения.md).

- 531.1 Повторно проверить контракт ready_to_save. На двух заданиях analytics.read позволил получить 50 и 29 строк без сохранения. — `done`
- 531.2 Согласовать описания, подсказки и следующий шаг агента. Отделить is_preview и limited от полного отчёта. — `done`
- 531.3 Проверить совместимость старых серверов, отсутствие автоматической записи и защиту данных. — `done`

## Этап 522. Проверка маршрутов и выбор площадки DrCloudy — `done`

- 522.1 Сравнение проведено на разрешённых тестовых кабинетах Hetzner и Selectel из SimpleCloud и через управляемый VDS с выходом в Нидерландах. — `done`
- 522.2 На каноническом REST-адресе Hetzner SimpleCloud дал 3/3 тайм-аута TLS, европейская точка — 3/3 успешных чтения. Контроль Selectel прошёл с обеих точек. — `done`
- 522.3 Для пилота выбран HostVDS 2 в Париже. Для EU кандидат `.cloud` первым, для RU действует `.ru` первым. Проверка с приобретённого целевого VPS входит в этап 523. — `done`

## Этап 521. Приоритет адреса .ru для биллинга — `done`

[PRD](PRD/этап-521-приоритет-биллинга-ru.md).

- 521.1 Production `cf1d640`: три готовых слота, холодный вызов резолвера из каждого выбрал `.ru`. Резерв `.cloud` подтверждён локально. — `done`

## Этап 544. Полнота списка питомцев в истории владельца (MCP-81) — `done`

[Постановка и приёмка](PRD/этап-544-полнота-истории-владельца.md).

- 544.1 Проверить контракт и защитить сценарии неполного обхода — `done`
- 544.2 Исправить обход и пройти гейты этапа — `done`
## Этап 543. Устойчивый порядок дневного расписания (MCP-79) — `done`

[Постановка и приёмка](PRD/этап-543-порядок-дневного-расписания.md).

- 543.1 Воспроизвести повтор и пропуск на стыке страниц — `done`
- 543.2 Добавить второй ключ порядка и проверить прежний контракт — `done`
- 543.3 Подтвердить живое чтение и пройти гейты — `done`
## Этап 542. Свободные окна при повторе записи между страницами (MCP-78) — `done`

[Постановка и приёмка](PRD/этап-542-свободные-окна.md).

- 542.1 Подтвердить текущий контракт и воспроизвести ложное окно — `done`
- 542.2 Отслеживать пересечение страниц и сохранить действующие исходы — `done`
- 542.3 Сверить живой расчёт, пройти локальные и выпускные гейты — `done`
## Этап 549. Уникальность позиций счетов за период (MCP-89) — `done`

[Постановка и приёмка](PRD/этап-549-уникальность-позиций-счетов.md).

- 549.1 Воспроизвести повтор и проверить приоритет ошибок — `done`
- 549.2 Проверить уникальность позиций при сканировании — `done`
- 549.3 Подтвердить совместимость на стенде и закрыть локальные гейты — `done`
## Этап 547. Полнота списка счетов для сверки оплат питомца (MCP-87) — `done`

[Постановка и приёмка](PRD/этап-547-полнота-счетов-питомца.md). После этапа 549.

- 547.1 Воспроизвести отказ и проверить совместимые ответы — `done`
- 547.2 Проверить список счетов до чтения применений оплат — `done`
- 547.3 Подтвердить совместимость на стенде и пройти гейты поезда — `done`
## Этап 541. Единая защита отчётных ячеек (MCP-75) — `done`

[Постановка и приёмка](PRD/этап-541-защита-отчётных-ячеек.md).

- 541.1 Сверить контракт и обеспечить единую защиту — `done`
- 541.2 Подтвердить режимы и совместимость — `done`
- 541.3 Подтвердить безопасный возврат RU — `done`
- 541.4 Подтвердить безопасный возврат EU — `done`
## Этап 554. Проверка владельца при поиске питомца по кличке (MCP-93) — `done`

[Постановка и приёмка](PRD/этап-554-владелец-в-поиске-питомца.md).

- 554.1 Закрепить контракт и воспроизвести неверную подпись — `done`
- 554.2 Проверить связь до проекции всей страницы — `done`
- 554.3 Подтвердить совместимость и провести гейты поезда — `done`

## Этап 540. Проверка затронутых сценариев продуктового выпуска — `done`

[Постановка и приёмка](PRD/этап-540-проверка-продуктового-выпуска.md).

- 540.1 Сверить точный охват real и сценарий независимого GET — `done`
- 540.2 Заблокировать неизвестные и пересекающиеся внешние записи — `done`
- 540.3 Проверить диагностические отказы и целостность доказательств — `done`
- 540.4 Проверить инвалидацию общими зависимостями — `done`
- 540.5 Связать `need_deploy` с точным диффом — `done`
## Этап 558. Создание обычной комбинации — `done`

[Постановка и приёмка](PRD/этап-558-создание-комбинации.md).

- 558.1 Подтвердить запись и подбор тестовой комбинации — `done`
- 558.2 Сверить однофилиальный допуск и границы существующего REST — `done`
- 558.3 Подключить создание и подтверждение состава и расчёта — `done`
- 558.4 Проверить живой сценарий и подготовить сдачу — `done`

## Очередь улучшения разработки от 19.12.2026

[Порядок трёх поездов и критерии сдачи](PRD/поезда-532-537.md).
## Этап 559. Готовность новой карточки к продаже — `done`

[Постановка и приёмка](PRD/этап-559-готовность-к-продаже.md).

- 559.1 Проверить правила доступности для филиала — `done`
- 559.2 Вернуть ID создания и статус проверки — `done`
- 559.3 Проверить частичный успех и подготовить сдачу — `done`

## Этап 560. Доступность изменения фиксированной цены — `done`

[Постановка и приёмка](PRD/этап-560-доступность-изменения-цены.md).

- 560.1 Проверить каталог и эффективные права — `done`
- 560.2 Подтвердить предпросмотр, изменение и перечитывание — `done`
- 560.3 Подготовить сдачу поезда — `done`

## Этап 561. Защита переноса между группами прайса — `done`

[Постановка и приёмка](PRD/этап-561-защита-переноса-прайса.md).

- 561.1 Сверить контракт переноса и доступы — `done`
- 561.2 Защитить перенос по типу группы — `done`
- 561.3 Проверить запись и сохранность карточки — `done`
## Этап 562. Создание и переименование групп прайса — `done`

[Постановка и приёмка](PRD/этап-562-группы-прайса.md).

- 562.1 Подтвердить правила записи и совпадающих названий — `done`
- 562.2 Подключить создание и переименование групп — `done`
- 562.3 Проверить составной сценарий и подготовить сдачу поезда — `done`
## Этап 563. Изменение наценки параметра продажи — `done`

[Постановка и приёмка](PRD/этап-563-наценка-параметра-продажи.md).

- 563.1 Подтвердить контракт записи и базу расчёта — `done`
- 563.2 Подключить предпросмотр, подтверждение и проверку записи — `done`
- 563.3 Проверить живой сценарий и подготовить локальную сдачу — `done`
