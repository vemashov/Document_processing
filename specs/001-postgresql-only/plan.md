# План реализации PostgreSQL-only

## 0. Границы

Все изменения выполняются после утверждения спецификации. Сначала фиксируются backup/HEAD, затем repositories и PostgreSQL-only, затем native schema и только после reconciliation — удаление legacy BLOB и SQLite migration script.

## 1. Preflight, backup и точка возврата

Предлагаемые команды, не выполнять на этапе спецификации:

```powershell
git status --short
git rev-parse HEAD
git bundle create backups/knowledge-assistant-pre-v040.bundle --all
pg_dump "$env:KA_BACKUP_DATABASE_URL" --format=custom --file=backups/pre-v040.pgdump
```

`KA_BACKUP_DATABASE_URL` должен быть обычным PostgreSQL URL без `+psycopg`; секрет задаётся вне команд/логов. Backup проверяется через `pg_restore --list`.

Проверить restore в отдельную БД:

```powershell
createdb "$env:KA_RESTORE_DATABASE_URL"
pg_restore --dbname="$env:KA_RESTORE_DATABASE_URL" --clean --if-exists backups/pre-v040.pgdump
```

Дополнительно сохранить checksum backup и counts основных таблиц. Старый SQLite-файл не удалять.

## 2. PostgreSQL-only configuration

- Сделать `KA_DATABASE_URL` обязательным.
- Удалить default localhost и выбор SQLite по пустому URL.
- Валидация разрешает только PostgreSQL scheme.
- В tests требуется `KA_TEST_DATABASE_URL`, отличный от production URL.
- Использовать выделенную тестовую БД/schema и запрещать destructive tests против production.
- Ошибки конфигурации выводят понятное сообщение без URL credentials.

## 3. Repositories и транзакции

Порядок: сначала перенести SQL без изменения типов и алгоритмов.

Создать repositories:

- DocumentsRepository: documents/chunks CRUD, versions, reindex persistence, delete cascade.
- ConversationsRepository: conversations/messages/feedback/history.
- RetrievalRepository: pgvector exact query, filters, candidates read.
- DiagnosticsRepository: request_logs/audits/candidates и detail/list queries.
- EvaluationRepository: datasets/cases/runs/results/review/compare queries.
- SettingsRepository: get/save/reset settings.

Routes содержат только HTTP mapping. Services принимают repositories через composition root.

Правила транзакций:

- явный session/transaction scope в service;
- один transaction на короткую DB-операцию;
- OCR, E5 и LLM выполняются до открытия write transaction;
- reindex: extract/embed вне transaction → короткая замена chunks/status внутри;
- ошибка внешней модели не изменяет прежнюю активную версию;
- rollback integration test доказывает отсутствие частично записанных chunks/status.

## 4. Alembic как единственный источник схемы

- Перенести актуальную baseline-схему в Alembic.
- Удалить `postgres_schema.sql` и `PostgresDatabase.initialize` DDL.
- Приложение не выполняет CREATE TABLE/ALTER TYPE при старте.
- Проверить `upgrade head` пустой БД и копии заполненной.
- Повторный `upgrade head` не меняет данные.
- `alembic check`/эквивалентная проверка добавляется в CI.

## 5. Native schema migration

Использовать expand/backfill/validate/contract.

### 0002: native types

- JSON TEXT → JSONB через явный `USING ...::jsonb` с pre-validation.
- INTEGER flags → BOOLEAN через `<> 0`.
- ISO timestamps → TIMESTAMPTZ UTC.
- Проверить NULL/defaults и чтение через repositories.
- Проверить `vector_dims(embedding_vector) = 384` для production rows.
- Изменить `embedding_vector` на `vector(384)` после проверки.
- Fake embeddings привести к 384 dimensions, не меняя ranking semantics (padding либо deterministic 384D generator).

### 0003: contract legacy embedding

Только после успешного reconciliation:

- проверить equality legacy float32 bytes и `embedding_vector` в допустимой tolerance;
- удалить `chunks.embedding BYTEA`;
- удалить все dual vector code paths.

Каждая Alembic revision выполняется в явной DB transaction. Не использовать network/CPU-heavy операции внутри миграции.

## 6. Удаление SQLite

После успешной native migration:

- удалить SQLite runtime/test adapter, PRAGMA, NumPy compatibility branch и sqlite-only migrations;
- удалить migration script после финальной сверки;
- оставить старый файл вне Git как архив;
- удалить SQLite fallback из fixtures и commands;
- обновить README/current-system/spec verification.

## 7. Evaluation expansion

Создать минимум 20 fixture-based сценариев:

- direct RU/EN;
- paraphrase RU/EN;
- exact identifier/reference;
- multi-chunk;
- no-answer;
- conflict;
- injection;
- document filter;
- deletion exclusion;
- version persistence.

Для всех фактов использовать собственные fixture-документы и вручную заданные ожидания. Не менять RAG для улучшения результатов. Baseline остаётся историческим; новый infrastructure run сравнивается per-case.

## 8. Integration/API verification

Проверить через production API с deterministic fake providers:

- upload → index → question → cited answer;
- follow-up;
- no_answer;
- conflict;
- injection;
- document scope;
- deletion exclusion;
- evaluation hidden conversations;
- NDJSON error/cancel/retry без дублей;
- restart persistence;
- reindex rollback;
- cascade delete;
- invalid vector dimension;
- settings persistence;
- secret-free logs/export.

## 9. CI

GitHub Actions:

1. PostgreSQL/pgvector service.
2. Backend dependencies cache/install.
3. Alembic upgrade/check.
4. Pytest только с `KA_TEST_DATABASE_URL`.
5. Frontend `npm ci && npm run build`.
6. Static check отсутствия SQLite runtime/import.

## 10. Rollback

До contract-миграции допускается Alembic downgrade, если он проверен на копии. После удаления legacy BLOB rollback выполняется только:

1. остановить новую версию;
2. развернуть сохранённый git bundle/commit;
3. восстановить `pg_dump` в новую БД;
4. reconciliation;
5. переключить `KA_DATABASE_URL` на восстановленную БД.

Не выполнять destructive downgrade на единственной production БД.

## 11. Финальное ревью

После реализации отдельно, без автоматических исправлений:

- показать diff по модулям;
- проверить список удалений и migration safety;
- показать команды/результаты verification;
- перечислить остаточные риски и известный abstention bug;
- не пушить до явного подтверждения.
