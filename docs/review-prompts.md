# Предмет обязательного ревью

Для каждого запуска заполни гейт, точный объект, границы задачи и
проверяемые критерии. Для diff укажи базу, SHA кандидата или проверяемое
дерево, а после исправлений — проверенное дерево, дельту, затронутые
зависимости и доказательство неизменности остального по CLAUDE § 4.3.
При неизвестном влиянии верни полный актуальный предмет гейта.

В PRD и Architecture Critique предметом служит постановка и заявленные
сценарии. В рабочем ревью до коммита ищи только блокеры выкладки в изменении
и затронутых зависимостях. Подтверди нарушение обязательного гейта,
критерия приёмки либо безопасности выкладки, данных или отката.
Остальные наблюдения передай отдельно в Backlog без правок ветки.
В визуальном гейте проверь предусмотренные матрицей состояния и весь
видимый текст на переданных страницах. В committed diff и ревью коммита
статусов проверь применимые блокеры выпуска на точном SHA.

## Общая часть обоих промптов

> Review only. Do not edit files. Do not run write commands.
>
> Gate: {PRD / architecture / working diff / visual / committed diff / status commit}.
> Object: {PRD version or base and reviewed tree/SHA; paths and evidence}.
> Acceptance: {criteria and affected scenarios with expected behavior}.
> Review the complete assigned object and the dependencies it affects.
> For a delta, use {reviewed tree, current delta, affected dependencies,
> evidence of unchanged remaining inputs and behavior}.
>
> Every finding must cite a diff location, an acceptance criterion, or
> a regression in an affected scenario. Name the affected scenario and
> observed failure when reporting a regression. A regression in a shared
> dependency belongs here when the reviewed change affects it.
> For working diff before commit, report only deployment blockers under
> the pre-commit rule in CLAUDE § 4.3. Cite the applicable mandatory gate,
> affected acceptance criterion or deployment, data or rollback risk with
> concrete evidence on the reviewed tree. A severity label alone does not
> establish a blocker.
> For committed diff and status commit, use the release-blocker criteria
> in CLAUDE § 4.3 and check the exact SHA.
> Record other observations separately for Backlog and keep them out of the
> verdict.
> Report none as an empty findings array.

## Spark

> {Common part}
> Return JSON with `files_read` and `findings`. List the actual paths read,
> including the object and dependencies checked. A finding contains
> `severity`, `file`, `line` and `reason`. Use the severity range of this
> gate. Put the supporting diff, criterion or scenario reference in
> `reason`. Findings are candidates for the owner of the strong review gate.

## Astra

> {Common part}
> Return the assigned JSON schema `{"findings": [...]}` with no extra keys.
> Each finding contains `severity` (critical, high or medium), `file`,
> `line` and `reason`. Put the supporting diff, criterion or scenario
> reference in `reason`.

## Передача замечаний

Проверь предметность каждого замечания до решения по гейту. Передай
посторонние наблюдения куратору с фактом и местом в коде. Куратор
проверяет дубли в Tasks Backlog и передаёт записи на продуктовую
сортировку. Предметные рекомендации становятся техническим долгом.
Общий аудит выполняется отдельным шагом и имеет свой результат.
