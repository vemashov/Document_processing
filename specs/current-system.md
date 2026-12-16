# Текущая система перед v0.4.0

Дата фиксации: спецификация составляется по HEAD `1e066a32380b663dd0722d16200cb2b8853b185d`.

## Runtime

- FastAPI + React/TypeScript/Vite.
- Z.AI `glm-5.3-flash`, локальная E5 `intfloat/multilingual-e5-small`, Tesseract OCR.
- RAG: optional rewrite → E5 query → retrieval → dedup/top_k/context → Z.AI answer → citation validation.
- Diagnostics и Evaluation Harness используют production RAG.
- Prompt Registry: `prompts/rag_answer.json`, `prompts/rag_rewrite.json`, version 1 + SHA-256 в config snapshot.
- HTTP API: documents, conversations, diagnostics, evaluation, settings; chat использует NDJSON.

## Модули

`core`, `documents`, `conversations`, `retrieval`, `rag`, `diagnostics`, `evaluation`, `providers`, `settings`, `shared`.

`main.py` собирает routers/services. Модульные границы есть физически, но SQL ещё находится в routes/services, полноценные domain repositories не выделены.

## Persistence

Есть два runtime-пути:

1. SQLite legacy через `core/database.py` и `core/migrations.py`.
2. PostgreSQL через SQLAlchemy adapter `core/postgres.py`.

Выбор происходит по `KA_TEST_DATABASE_URL`, переданному URL или `KA_DATABASE_URL`. Production default сейчас содержит localhost URL, что требуется удалить в v0.4.0.

PostgreSQL schema одновременно создаётся:

- runtime initialization через `core/postgres_schema.sql`;
- Alembic `0001_initial`.

Это параллельные источники схемы; v0.4.0 должен оставить только Alembic.

## Текущие PostgreSQL-типы

- JSON-подобные данные: TEXT.
- Boolean-подобные значения: INTEGER 0/1.
- Timestamps: ISO TEXT.
- Chunks: legacy `embedding BYTEA` + `embedding_vector vector` без dimension constraint.
- pgvector retrieval: exact `<=>`, без HNSW.
- SQLite retrieval: NumPy по BLOB vectors.

## Основные таблицы

`documents`, `chunks`, `conversations`, `messages`, `feedback`, `request_logs`, `retrieval_audits`, `retrieval_candidates`, `evaluation_datasets`, `evaluation_cases`, `evaluation_runs`, `evaluation_results`, `app_settings`.

## Данные, перенесённые ранее

3 documents, 996 chunks, 4 conversations, 14 messages, 7 request_logs, 3 retrieval_audits, 60 retrieval_candidates, 1 dataset, 3 cases, 1 старый baseline run, 3 results. Исходный `data/knowledge_assistant.db` остаётся архивом.

## Тесты и baseline

Последний подтверждённый результат: 50/50 на SQLite и 50/50 на PostgreSQL + pgvector, frontend build и Alembic upgrade проходят.

Baseline fixture содержит 3 cases. Известная проблема: no_answer получил `answered` из-за содержательного текста с citations; Correct Abstention = 0, False Answer = 100%. Исправление запрещено в этом этапе.

## Известный архитектурный долг

- Dual DB adapter и SQL compatibility conversion.
- Runtime DDL параллельно Alembic.
- Не все SQL-запросы вынесены в repositories.
- Нет 20+ evaluation scenarios и GitHub Actions.
- Evaluation/diagnostics без auth; это локальное однопользовательское приложение, auth не входит в v0.4.0.
- Postgres JSONB/BOOLEAN/TIMESTAMPTZ и vector(384) ещё не применены.
