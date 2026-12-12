# Вклад участников

## M1

| Результат | Вклад | Проверяемый след |
| --- | --- | --- |
| Паспорт проекта | Создал скелет паспорта и участвовал в его заполнении | [PROJECT.md](PROJECT.md), [fc7312f](https://github.com/VishupHell/GOAT/commit/fc7312f), [adc27e1](https://github.com/VishupHell/GOAT/commit/adc27e1) |
| Требования безопасности | Участвовал в формулировании первых SR | [SRs.md](SRs.md), [adc27e1](https://github.com/VishupHell/GOAT/commit/adc27e1), [f8bd889](https://github.com/VishupHell/GOAT/commit/f8bd889) |
| Скелет проекта | Модели БД и миграция, запуск через Docker Compose (`Dockerfile`, `docker-compose.yml`, `run.sh`), инструкция запуска в разделе 10 паспорта | [b1e1640](https://github.com/VishupHell/GOAT/commit/b1e1640), [deec36d](https://github.com/VishupHell/GOAT/commit/deec36d), [e65c05a](https://github.com/VishupHell/GOAT/commit/e65c05a), [PR #4](https://github.com/VishupHell/GOAT/pull/4) |

## M2

| Результат | Вклад | Проверяемый след |
| --- | --- | --- |
| Требования безопасности | Сформулировал основные SR с критериями приёмки | [SRs.md](SRs.md), [1b94c05](https://github.com/VishupHell/GOAT/commit/1b94c05), [7b08300](https://github.com/VishupHell/GOAT/commit/7b08300) |
| Паспорт проекта | Редактировал паспорт по итогам калибровки | [PROJECT.md](PROJECT.md), [c810a23](https://github.com/VishupHell/GOAT/commit/c810a23), [e905987](https://github.com/VishupHell/GOAT/commit/e905987), [9338b57](https://github.com/VishupHell/GOAT/commit/9338b57) |
| Ручки API | Реализовал endpoints для пользователей, команд и задач | [app/routes.py](app/routes.py), [c1d1f21](https://github.com/VishupHell/GOAT/commit/c1d1f21) |

## M3

| Результат | Вклад | Проверяемый след |
| --- | --- | --- |
| Требования безопасности | Уточнил существующие SR и добавил SR-08 – SR-10 | [SRs.md](SRs.md), [7c18f61](https://github.com/VishupHell/GOAT/commit/7c18f61), [PR #3](https://github.com/VishupHell/GOAT/pull/3) |
| Модель угроз | Описал угрозы T и их приоритеты | [Ts.md](Ts.md), [SRs.md](SRs.md), [38bfc93](https://github.com/VishupHell/GOAT/commit/38bfc93), [PR #5](https://github.com/VishupHell/GOAT/pull/5) |
| Проектные решения D | Сформулировал проектные решения безопасности | [SECURITY_DECISIONS.md](SECURITY_DECISIONS.md), [6702f4f](https://github.com/VishupHell/GOAT/commit/6702f4f) |
| Документация API | Описал endpoints в OpenAPI и подключил Swagger UI | [app/docs/](app/docs/), [3bafecf](https://github.com/VishupHell/GOAT/commit/3bafecf), [PR #6](https://github.com/VishupHell/GOAT/pull/6) |

## EK3: локальная подготовка

По git log: **M1 — VishupHell**, модели/миграции/запуск (b1e1640, deec36d, e65c05a);
**M2 — Restmine20**, API (c1d1f21), исходная модель угроз (5359895);
**M3 — paket8d / Kirill**, OpenAPI (3bafecf), уточнение угроз (38bfc93),
решения безопасности (6702f4f, 1b43182). Исправлена прежняя ошибочная атрибуция D участнику M2.

Работа над EK3 началась от `d9ffd4a`. Итоговый комплект находится в
`ek3/m3-paket8d`. Команды сравнивают зафиксированные коммиты по этапам.

| Участник | Зона ответственности для проверки | Цепочка свойства | Цепочка автоматизации / команда просмотра |
| --- | --- | --- | --- |
| M1 | Пароли, отзывные сессии, модели/миграция, Docker и зависимости | T-04/T-10 → SR-04/SR-10 → D-01 → app/auth.py → tests/test_auth.py → E-01 | Миграции и тесты входа на SQLite/PostgreSQL, сборка; `git diff d9ffd4ad7c40..3f368e884777` |
| M2 | Права API, приглашения и отзыв членства, негативные тесты | T-01/T-02/T-09 → SR-01/SR-02/SR-09 → D-01–D-03 → app/routes.py → tests/test_permissions.py → E-02 | Исходный дефект evidence/baseline.json и повторные проверки; `git diff 3f368e884777..eb8a868fe0e5` |
| M3 | OpenAPI, проверки и их интерпретация, комплект EK3 | SR-10 → D-01 → OpenAPI без actor-полей, tests/test_contract.py и аутентифицированные HTTP-пробы → E-04/E-05 | checks/check.sh, checks/dast.py, CI-конфигурация, первичные отчёты и RELEASE.md; `git diff eb8a868fe0e5..dd8100d9063c` |

Это распределение **ответственности за подготовленные наработки**, а не заявление,
что участники лично написали или уже проверили их. Изменения EK3 подготовил Codex.
Его вклад указан в `Co-authored-by` в коммитах EK3. Человеческая проверка M1/M2/M3 ещё не
зафиксирована. После неё участники должны дополнить эту запись фактическими
действиями и самостоятельными выводами; ветка с именем участника сама по себе
не подтверждает личный вклад для EK3. Использование ИИ — [AI_USAGE.md](AI_USAGE.md).
