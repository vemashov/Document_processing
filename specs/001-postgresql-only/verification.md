# Verification matrix

Дата проверки: 2026-12-16. Проверялось незакоммиченное рабочее дерево поверх spec commit `abb6ad852276f92682f4f6e3af73298cd8744a09`; исходный implementation base — `1e066a32380b663dd0722d16200cb2b8853b185d`.

Общие переменные задаются явно, реальные credentials в отчёты не включаются:

```bash
export KA_DATABASE_URL='postgresql+psycopg://USER@HOST/DB'
export KA_TEST_DATABASE_URL='postgresql+psycopg://USER@HOST/TEST_DB'
```

| Требование | Тест/проверка | Команда/доказательство | Результат |
|---|---|---|---|
| Явный `KA_DATABASE_URL` | Startup/config tests | `pytest tests/test_database_config.py` | **PASS** — 3/3, URL обязателен |
| Нет silent localhost/SQLite fallback | Config/static check | `AppConfig.from_env().database_url == ""`; неPostgreSQL URL отклонён | **PASS** |
| Tests отдельны от production | Import guard + per-path schemas | `backend/tests/conftest.py`; suite без `KA_TEST_DATABASE_URL` останавливается | **PASS** |
| Alembic empty upgrade | Новая `knowledge_assistant_v040_empty` | `alembic -c backend/alembic.ini upgrade head`, повторный upgrade | **PASS** — head `0003` |
| Alembic filled upgrade | Копия backup `knowledge_assistant_v040_filled` | `alembic ... upgrade head` | **PASS** — все counts сохранены |
| Alembic единственный schema source | Static review | Runtime `postgres_schema.sql` удалён; `0001` читает `backend/alembic/initial_schema.sql` | **PASS** |
| JSONB/BOOLEAN/TIMESTAMPTZ | Migration integration | `pytest tests/test_postgres_migrations.py` | **PASS** — включая UTC `12:00+03 → 09:00Z` |
| `vector(384)` | information_schema + contract test | `pytest tests/test_retrieval.py::test_vector_contract_rejects_wrong_dimensions` | **PASS** |
| 384D fake embeddings | Full PostgreSQL suite | Все fake vectors дополняются до 384 | **PASS** |
| Migration rollback | Неверная размерность в старой копии | `test_native_migration_rolls_back_on_invalid_vector_dimensions` | **PASS** — TEXT/data/version не изменились |
| Legacy BLOB удалён | `0003` + schema assertions | `legacy_blob_columns=0`, `missing_vectors=0` на 996 chunks | **PASS** |
| Reindex без потери активной версии | Failure injection в pgvector insert | `test_reindex_rolls_back_chunk_replacement_on_vector_error` | **PASS** — active/version/chunk IDs сохранены |
| Cascade delete | Production retrieval integration | `test_deleted_document_is_not_returned` | **PASS** |
| Settings persistence | Два `create_app` на одной БД | `test_settings_survive_database_restart`, legacy settings migration | **PASS** |
| Upload/index/ask/source | Production REST/NDJSON + fake providers | `test_production_api_flow_followup_no_answer_and_restart` | **PASS** |
| Follow-up | Production rewrite/NDJSON | Тот же test; standalone query и 4 сообщения после restart | **PASS** |
| no_answer без LLM | Production diagnostics | `llm_called=false`, answer call count не изменился | **PASS** |
| Conflict/injection | Production API | `test_conflict_and_injection_through_production_api` | **PASS** |
| Document scope/deletion | Production API | `test_document_scope_and_deleted_document_are_enforced` | **PASS** |
| Evaluation production/hidden | REST run через `RagService` | `test_evaluation_api_is_hidden_and_error_retry_cancel_do_not_duplicate` | **PASS** — обычный список чатов пуст |
| NDJSON error/retry | Provider failure + повтор пользователя | `test_ndjson_provider_error_and_user_retry_do_not_duplicate_messages` | **PASS** — 4 уникальных сообщения |
| Evaluation error/cancel/retry | Sequential fake run | Completed 3 → errors 3 → retry 3 → cancelled 1; request IDs уникальны | **PASS** |
| ≥20 evaluation cases | Catalog static + API import | `pytest tests/test_evaluation_catalog.py` | **PASS** — 25 cases, все обязательные tags |
| Нет секретов в export | Existing API export assertions + snapshot review | `test_dataset_crud_import_and_export`; API keys отсутствуют | **PASS** |
| Data reconciliation | Canonical row-by-row comparison 13 tables | Psycopg comparison backup-copy vs migrated copy | **PASS** — все keys/JSON/bool/timestamps/content совпали |
| Vector reconciliation | Legacy float32 BLOB vs pgvector | NumPy exact comparison | **PASS** — 996/996, `rtol=0`, `atol=0` |
| Backup/restore | Custom dump/list/restore counts | `backups/pre-v040.pgdump`, `pre-v040-restore-list.txt`, restore-check | **PASS** |
| Baseline per-case | Local E5 + historical raw-answer replay | Old `3917c441…` → replay `7bf16d1a…` | **PASS** — 3/3 statuses/answers/metrics, regressions `[]`, paid LLM=0 |
| Известный abstention bug | Baseline replay + docs | no_answer остаётся `answered`; Correct Abstention 0%, False Answer 100% | **PASS / задокументировано**, не исправлялось |
| Полный backend suite | Только PostgreSQL | `cd backend && python -m pytest -q` с `KA_TEST_DATABASE_URL` | **PASS — 64/64**, 20.81 s |
| Frontend production build | TypeScript + Vite | `cd frontend && npm run build` | **PASS** — 36 modules, build успешен |
| Diff whitespace | Git check | `git diff --check` | **PASS** |
| GitHub Actions | `.github/workflows/ci.yml` | pgvector service, double Alembic upgrade, backend tests, frontend build | **PENDING** — workflow добавлен, запуск возможен после push |
| Read-only review | Diff/services/repositories/migrations | Отдельный review без автоматических исправлений | **PASS** — блокирующих дефектов не найдено; риски ниже |
| Push | Только после подтверждения | `git push origin main` | **PENDING — не выполнялся** |

## Остаточные риски review

1. Приложение само вызывает Alembic при старте. Для нескольких replicas потребуется отдельный migration step/lock и минимальные DB privileges; текущий scope — один сервер.
2. `0003` необратим без pre-0003 backup: BLOB намеренно не реконструируется фиктивным downgrade.
3. Indexing/evaluation workers остаются in-process; отдельная persistent queue не входила в этап.
4. Exact pgvector scan и прежние threshold/top_k/chunking/prompt сохранены; масштабная производительность не оценивалась.
5. Replay подтверждает отсутствие regressions на трёх исторических cases, но не является семантической оценкой 25-case catalog. Все 25 импортированы и валидированы; полный paid-model semantic run не выполнялся.
6. CI ещё не подтверждён GitHub runner до разрешённого push.
