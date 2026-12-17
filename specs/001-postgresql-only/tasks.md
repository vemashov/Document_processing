# Задачи v0.4.0

## A. Подготовка

- [x] Получить утверждение спецификации.
- [x] Проверить чистый git status и записать HEAD.
- [x] Создать git bundle и PostgreSQL custom-format backup.
- [x] Проверить `pg_restore --list` и restore в отдельную БД.
- [x] Зафиксировать pre-migration counts/checksums.

## B. Конфигурация

- [x] Сделать `KA_DATABASE_URL` обязательным и запретить default localhost.
- [x] Добавить понятную startup-ошибку без секретов.
- [x] Разделить `KA_DATABASE_URL` и `KA_TEST_DATABASE_URL`.
- [x] Запретить tests против production URL.

## C. Repositories

- [x] DocumentsRepository + unit/integration tests.
- [x] ConversationsRepository + tests.
- [x] RetrievalRepository + pgvector tests.
- [x] DiagnosticsRepository + tests.
- [x] EvaluationRepository + tests.
- [x] SettingsRepository + tests.
- [x] Убрать SQL из routes/services.
- [x] Ввести явные transaction scopes.
- [x] Доказать rollback и отсутствие transaction во время OCR/E5/LLM.

## D. Alembic/native schema

- [x] Сделать Alembic единственным источником schema.
- [x] Удалить runtime DDL и `postgres_schema.sql`.
- [x] Добавить migration JSONB/BOOLEAN/TIMESTAMPTZ.
- [x] Добавить vector(384) и 384D fake embeddings.
- [x] Проверить empty upgrade и filled-copy upgrade.
- [x] Выполнить data reconciliation.
- [x] После reconciliation удалить legacy BYTEA.
- [x] Добавить rollback failure tests.

## E. Удаление SQLite

- [x] Удалить runtime adapter/PRAGMA/SQLite migrations.
- [x] Удалить SQLite test fallback и dual branches.
- [x] После сверки удалить SQLite migration script.
- [x] Обновить все инструкции и diagrams.

## F. Evaluation/API

- [x] Расширить fixture dataset минимум до 20 сценариев.
- [x] Добавить RU/EN/direct/paraphrase/exact/multi/no-answer/conflict/injection cases.
- [x] Добавить production API integration tests с fake providers.
- [x] Проверить hidden evaluation и отсутствие дублей при error/cancel/retry.
- [x] Проверить restart persistence.
- [x] Сравнить per-case с baseline без оптимизации RAG.

## G. CI/docs/review

- [x] Добавить GitHub Actions PostgreSQL/pgvector/Alembic/tests/frontend build.
- [x] Обновить README/current-system/verification.
- [x] Зафиксировать известный abstention bug.
- [x] Выполнить read-only review без автоисправлений.
- [x] Показать diff, результаты и риски.
- [ ] Ждать подтверждения push.
