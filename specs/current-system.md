# Текущая система после v0.4.0

Дата обновления: 2026-12-16. Спецификация начиналась от HEAD `1e066a32380b663dd0722d16200cb2b8853b185d`; реализация на момент обновления ещё не запушена.

## Runtime

- FastAPI 0.4.0 + React/TypeScript/Vite.
- Z.AI `glm-5.3-flash`, локальная E5 `intfloat/multilingual-e5-small`, Tesseract OCR.
- RAG без изменений: optional rewrite → E5 query → exact pgvector cosine → threshold/dedup/top_k/context → answer → citation validation.
- Diagnostics и Evaluation Harness используют production `RagService`.
- Prompt Registry: `prompts/rag_answer.json`, `prompts/rag_rewrite.json`, version 1 + SHA-256 в config snapshot.
- HTTP API: documents, conversations, diagnostics, evaluation, settings; chat использует NDJSON.

## Модули и repositories

`main.py` собирает routers, services и repositories. SQL находится только в следующих persistence modules:

- `documents/repository.py` — documents, chunks, versions, атомарная индексация;
- `conversations/repository.py` — conversations, messages, feedback;
- `retrieval/repository.py` — ready/signature filter и pgvector search;
- `diagnostics/repository.py` — request logs, audits, candidates;
- `evaluation/repository.py` — datasets, cases, runs, results, review;
- `settings/repository.py` — JSONB settings и legacy settings migration.

Routes не содержат SQL. Services управляют сценариями. OCR, embeddings и LLM вызываются до/вне DB transaction; chunk replacement и version activation атомарны.

## Persistence

Только PostgreSQL + pgvector. `KA_DATABASE_URL` обязателен; pytest требует явный `KA_TEST_DATABASE_URL`. Silent localhost и SQLite fallback отсутствуют.

Alembic — единственный источник схемы:

1. `0001` читает `backend/alembic/initial_schema.sql`;
2. `0002` атомарно преобразует старые TEXT/INTEGER timestamps в JSONB/BOOLEAN/TIMESTAMPTZ UTC и проверяет vector dimensions;
3. `0003` удаляет legacy `chunks.embedding BYTEA`, требует `embedding_vector NOT NULL` и `dimensions=384`.

Все application timestamps хранятся как TIMESTAMPTZ; на границе старого API они сериализуются в ISO UTC. JSONB возвращается как Python list/dict, BOOLEAN — как bool. Embeddings — только `vector(384)`.

Тестовые schemas имеют собственную `alembic_version` и создаются через тот же migration runner. Runtime `postgres_schema.sql`, SQLite adapter/migrations и SQLite→PostgreSQL script удалены. Старый SQLite-файл остаётся внешним архивом и не открывается приложением.

## Данные и сверка

Pre-migration backup восстановлен и сверен: 3 documents, 996 chunks, 4 conversations, 14 messages, 0 feedback, 7 request_logs, 3 retrieval_audits, 60 retrieval_candidates, 1 dataset, 3 cases, 1 baseline run, 3 results, 1 settings row.

Все 13 таблиц сравнены post-migration по primary keys и содержимому. 996/996 pgvector values точно совпали с legacy float32 BLOB. Рабочая `knowledge_assistant_v2` обновлена до `0003`; documents/chunks сохранены.

## Тесты и baseline

- 64 backend tests на PostgreSQL, включая migration rollback, wrong vector rejection, reindex rollback, production REST/NDJSON, error/cancel/retry, restart persistence.
- 25-case fixture catalog: direct, paraphrase, exact_reference, multi_chunk, no_answer, conflict, version, injection, russian, english.
- Baseline replay `7bf16d1a-f729-44ee-94a9-d1056691a3d0`: 3/3 statuses/answers/source metrics без regressions, платные LLM не вызывались.
- Известный abstention bug сохранён: no_answer получает `answered`, если модель пишет об отсутствии данных с citations.

## Оставшиеся ограничения

- Exact pgvector scan без HNSW/hybrid/reranking; параметры RAG не оптимизировались.
- Одно рабочее пространство без auth; diagnostics/evaluation доступны тому же локальному пользователю.
- Фоновые tasks остаются in-process; auth и отдельные workers не входят в этап.
- Валидная citation подтверждает существование источника, не семантическую верность.
