# Knowledge Assistant v0.4.0 — PostgreSQL-only

Статус: draft, ожидает утверждения до реализации.

## Цель

Полностью убрать SQLite из runtime, тестов и документации и перейти на нативный PostgreSQL/pgvector без изменения текущего RAG-поведения.

## Обязательные инварианты

- Не менять SYSTEM_PROMPT, rewrite prompt, prompt registry v1, threshold `0.8`, `top_k = 6`, chunking `1200/180`, generation params и модели.
- Не исправлять известный abstention bug.
- Не добавлять HNSW, hybrid retrieval, reranking, Langfuse, auth, workers и юридическую схему.
- Не выполнять платные LLM-запросы в автоматических тестах.
- Evaluation использует production RAG.
- Старый SQLite-файл не удаляется и не используется приложением.
- Push только после отдельного подтверждения.

## Требования

### PG-01. Явная конфигурация

- Требуется непустой `KA_DATABASE_URL`.
- Без него запуск завершается понятной ошибкой до создания приложения/workers.
- Запрещены default `localhost:5432` и молчаливый fallback.
- Тесты используют только отдельный `KA_TEST_DATABASE_URL`; production URL в тестах запрещён.

### PG-02. Единственный источник схемы

- Alembic управляет всеми таблицами, типами, constraints и indexes.
- `postgres_schema.sql` и runtime DDL initialization удаляются.
- Проверяются `upgrade head` на пустой БД и копии заполненной БД.
- Миграции идемпотентны относительно повторного запуска Alembic и выполняются без OCR/LLM/embedding вызовов.

### PG-03. Нативные типы

- JSON-подобные TEXT → JSONB.
- Boolean-подобные INTEGER → BOOLEAN.
- Timestamp TEXT → TIMESTAMPTZ в UTC.
- `chunks.embedding_vector` → `vector(384)` с обязательной проверкой dimensions.
- Legacy `chunks.embedding BYTEA` удаляется после backfill и reconciliation.
- Все fake embeddings имеют 384 dimensions.

### PG-04. Repositories

SQL вынесен в конкретные repositories: documents, conversations, retrieval, diagnostics, evaluation, settings.

- Routes выполняют HTTP validation и вызывают services.
- Services управляют сценариями.
- Repositories владеют SQL и persistence.
- Транзакции явные и короткие.
- DB transaction не удерживается во время OCR, embeddings или LLM.
- Reindex не портит прежнюю активную версию при ошибке.

### PG-05. Данные и reconciliation

До/после сравниваются counts и содержимое:

- documents/chunks;
- conversations/messages/sources/feedback;
- request_logs/audits/candidates;
- datasets/cases/runs/results/reviews;
- app_settings.

Проверяются IDs, версии, JSON semantics, timestamps UTC, vector dimensions и source references. Потеря или изменение бизнес-данных блокирует завершение.

### PG-06. Backup/rollback

- Перед destructive-частью миграции обязателен PostgreSQL backup и фиксация git HEAD.
- Rollback выполняется в новую БД через restore; `downgrade()` не считается достаточной защитой.
- После contract-миграции rollback означает остановку новой версии и восстановление backup.
- Секреты не выводятся в команды, логи, snapshots и exports.

### PG-07. Evaluation

Расширить набор минимум до 20 сценариев: direct, paraphrase, exact reference, multi-chunk, no-answer, conflict, injection, RU/EN.

- Только fixture-документы с заранее известным содержимым.
- Не генерировать юридические эталоны автоматически.
- Сохранить текущий baseline как исторический результат.
- Per-case regressions сравниваются с прежним baseline; допустимые различия только документированные инфраструктурные (например, timing/float precision), не новые функциональные регрессии.

### PG-08. CI

GitHub Actions:

- PostgreSQL/pgvector service;
- Alembic upgrade/check;
- backend tests только с `KA_TEST_DATABASE_URL`;
- frontend npm ci/build;
- проверка, что SQLite imports/файлы не появились;
- секреты не требуются.

## Acceptance criteria

1. `sqlite3`, SQLite PRAGMA, SQLite runtime/test adapter и migration script отсутствуют в runtime/tests/docs, кроме явного архивного упоминания.
2. Без `KA_DATABASE_URL` получена понятная ошибка; без него нет подключения.
3. Alembic успешно создаёт пустую БД и обновляет заполненную копию.
4. Используются JSONB, BOOLEAN, TIMESTAMPTZ и `vector(384)`; legacy BLOB отсутствует.
5. Reconciliation показывает отсутствие потерь.
6. Все domain SQL находятся в repositories; routes/services не содержат SQL.
7. Все integration/API tests и frontend build проходят.
8. ≥20 evaluation сценариев покрывают требуемые категории.
9. Baseline не имеет новых per-case функциональных регрессий; abstention bug сохранён и задокументирован.
10. CI зелёный; `verification.md` содержит фактические результаты.
11. После реализации выполнено read-only review; diff и остаточные риски показаны.
12. Push не выполнялся без отдельного подтверждения.
