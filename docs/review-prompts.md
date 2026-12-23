# Предмет обязательного ревью

Для каждого запуска заполни гейт, точный объект, границы задачи и
проверяемые критерии. Для diff укажи базу, SHA кандидата или проверяемое
дерево, а после исправлений — проверенное дерево, дельту, затронутые
зависимости и доказательство неизменности остального по CLAUDE § 4.3.
При неизвестном влиянии куратор определяет охват в оставшемся бюджете.

На всех этапах ищи доказанные блокеры публикации по CLAUDE § 4.3.
На PRD и Architecture Critique проверяй постановку и заявленные сценарии.
На визуальном гейте проверяй состояния из матрицы и видимый текст.
На diff проверяй конкретное изменение и затронутые зависимости.
Неблокирующие наблюдения передавай в Backlog.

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
> Apply the same release-blocker standard from CLAUDE § 4.3 at every
> review gate. Cite a mandatory check, affected acceptance behavior,
> security/privacy/access requirement, deployment or rollback risk.
> Give concrete evidence from the reviewed object. A severity label
> alone does not establish a blocker. Bind committed review to the exact SHA.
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

## Пакет исправлений

Заполни один запрос Astra на весь пакет по § 4.3. Приложи адресные
тесты, аудит, прежний вердикт и точную дельту. Отдельный Spark или Scout
для пакета не нужен. Если это кандидат на push, укажи точный SHA
и доказательство покрытия остального состава.

> {Common part, Astra schema}
> Prior accepted blockers: {IDs and evidence}.
> Correction package: {reviewed base, exact delta, affected dependencies,
> evidence of unchanged remainder, focused test and audit results}.
> Check closure of the previous blockers and new release blockers caused
> by this delta. State the concrete cause and scenario on the reviewed
> object. For the final publication gate, bind the verdict to {exact SHA}
> and verify the prior accepted coverage of the remaining changes.

## Передача замечаний

Проверь предметность каждого замечания до решения по гейту. Передай
посторонние наблюдения куратору с фактом и местом в коде. Куратор
проверяет дубли в Tasks Backlog и передаёт записи на продуктовую
сортировку. Предметные рекомендации становятся техническим долгом.
Общий аудит выполняется отдельным шагом и имеет свой результат.
