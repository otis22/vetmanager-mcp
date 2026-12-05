# Правило комментариев в исходниках

Обязательный check `Source comments / Tracked source` сканирует отслеживаемые Python, Bash, Dockerfile, YAML, TOML, Mako и конфигурационные файлы проекта. Проверка отклоняет комментарий и сообщает путь и строку. В кавычечных и сворачиваемых блоках `run` она может указать заголовок блока или первое совпадение текста. Markdown, JSON, `uv.lock`, YAML-артефакты и снимки Playwright относятся к данным и документации. Git hook, `.env.*`, `.coveragerc`, `.gitignore`, `.dockerignore` и `requirements/*.txt` входят в проверку.

В Python сохраняют строки документации, включая публикуемые MCP описания. Отсутствие описания и обязательных подсказок проверяет `tests/test_tools_list_schema.py`. Строки, YAML block scalar с данными, Docker `COPY` heredoc и Bash heredoc с текстовыми данными сохраняются. Исполняемые Bash-блоки workflow и composite actions, shell-формы Docker `RUN`, `CMD`, `ENTRYPOINT` и узнаваемые исполняемые шаблоны проверяются по синтаксису вложенного языка. Для рабочих процессов используются Bash и `sh`; динамический или Windows runner требует отдельного решения по языку до добавления.

| Где | Допустимая директива |
| --- | --- |
| Первая строка скрипта | `#!/usr/bin/env python3`, `#!/usr/bin/env bash`, `#!/bin/sh` |
| Первая или вторая строка Python | `# coding: utf-8` |
| Python | `# noqa` с кодами `A003`, `D401`, `E402`, `F401`, `N802`; `# type: ignore[arg-type]`, `# pragma: no cover`, `# pragma: no branch` |
| Bash | `# shellcheck disable=SC2086`, другие коды `SC` в форме проверки |
| Начало Dockerfile | `# syntax=docker/dockerfile:1` и директивы `escape` и `check` |

К директиве нельзя дописывать пояснение. Смена формата или перечня директив сопровождается синтетической проверкой. Изменения workflow, парсеров и guard требуют независимого одобрения на ветке выпуска.

```bash
python3 -m venv /tmp/vm-source-comments
/tmp/vm-source-comments/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements/source-comments.txt
/tmp/vm-source-comments/bin/python scripts/test_source_comments.py
/tmp/vm-source-comments/bin/python scripts/check_source_comments.py
```

## Сопровождение конфигурации

Список переменных окружения для сервиса MCP хранится в `docker-compose.yml`. В форме `- NAME` Compose передаёт переменную только если она задана. Форма `- NAME=${NAME:-}` передаёт пустое значение и может переопределить дефолт приложения. Локальный пример значений находится в `.env.example`. `WEB_TRUSTED_PROXY_IPS` и `FORWARDED_ALLOW_IPS` должны описывать одну и ту же границу доверия. Переключение `WEB_ENABLE_HSTS` и `WEB_SESSION_SECURE` зависит от наличия HTTPS перед приложением.

Скрипт `scripts/init_server.sh` настраивает PostgreSQL backup дважды в сутки и проксирует `/metrics` только для loopback. Удалённый Prometheus требует явно разрешённого адреса в конфигурации nginx и действующей bearer-авторизации `METRICS_AUTH_TOKEN`.

`REPORT_EXPORT_ALLOWED_ORIGINS` принимает необязательный список точных HTTPS origins через запятую. Пустое значение означает отсутствие дополнительного списка. Проверка HTTPS, порта 443 и публичного IP действует всегда.

`apply_stage332_known_issues_prod.sh` запускает только куратор после успешного `Deploy Prod` этого коммита. Скрипт требует явного `CONFIRM_STAGE332_PROD=apply-stage-332` и проверяет обе конфигурации до изменений.
