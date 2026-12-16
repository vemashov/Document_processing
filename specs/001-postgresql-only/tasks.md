# Задачи v0.4.0

## A. Подготовка

- [ ] Получить утверждение спецификации.
- [ ] Проверить чистый git status и записать HEAD.
- [ ] Создать git bundle и PostgreSQL custom-format backup.
- [ ] Проверить `pg_restore --list` и restore в отдельную БД.
- [ ] Зафиксировать pre-migration counts/checksums.

## B. Конфигурация

- [ ] Сделать `KA_DATABASE_URL` обязательным и запретить default localhost.
- [ ] Добавить понятную startup-ошибку без секретов.
- [ ] Разделить `KA_DATABASE_URL` и `KA_TEST_DATABASE_URL`.
- [ ] Запретить tests против production URL.

## C. Repositories

- [ ] DocumentsRepository + unit/integration tests.
- [ ] ConversationsRepository + tests.
- [ ] RetrievalRepository + pgvector tests.
- [ ] DiagnosticsRepository + tests.
- [ ] EvaluationRepository + tests.
- [ ] SettingsRepository + tests.
- [ ] Убрать SQL из routes/services.
- [ ] Ввести явные transaction scopes.
- [ ] Доказать rollback и отсутствие transaction во время OCR/E5/LLM.

## D. Alembic/native schema

- [ ] Сделать Alembic единственным источником schema.
- [ ] Удалить runtime DDL и `postgres_schema.sql`.
- [ ] Добавить migration JSONB/BOOLEAN/TIMESTAMPTZ.
- [ ] Добавить vector(384) и 384D fake embeddings.
- [ ] Проверить empty upgrade и filled-copy upgrade.
- [ ] Выполнить data reconciliation.
- [ ] После reconciliation удалить legacy BYTEA.
- [ ] Добавить rollback failure tests.

## E. Удаление SQLite

- [ ] Удалить runtime adapter/PRAGMA/SQLite migrations.
- [ ] Удалить SQLite test fallback и dual branches.
- [ ] После сверки удалить SQLite migration script.
- [ ] Обновить все инструкции и diagrams.

## F. Evaluation/API

- [ ] Расширить fixture dataset минимум до 20 сценариев.
- [ ] Добавить RU/EN/direct/paraphrase/exact/multi/no-answer/conflict/injection cases.
- [ ] Добавить production API integration tests с fake providers.
- [ ] Проверить hidden evaluation и отсутствие дублей при error/cancel/retry.
- [ ] Проверить restart persistence.
- [ ] Сравнить per-case с baseline без оптимизации RAG.

## G. CI/docs/review

- [ ] Добавить GitHub Actions PostgreSQL/pgvector/Alembic/tests/frontend build.
- [ ] Обновить README/current-system/verification.
- [ ] Зафиксировать известный abstention bug.
- [ ] Выполнить read-only review без автоисправлений.
- [ ] Показать diff, результаты и риски.
- [ ] Ждать подтверждения push.
