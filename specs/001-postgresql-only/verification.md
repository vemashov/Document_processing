# Verification matrix

Статус всех проверок на этапе спецификации: **не запускалось**. Значения будут заменены фактическими результатами после утверждения и реализации.

Общие переменные:

```bash
export KA_DATABASE_URL='postgresql+psycopg://USER@HOST/DB'
export KA_TEST_DATABASE_URL='postgresql+psycopg://USER@HOST/TEST_DB'
```

URL с реальными credentials не выводить в логи/экспорт.

| Требование | Тест/проверка | Команда | Результат |
|---|---|---|---|
| Явный `KA_DATABASE_URL` | Startup без URL даёт понятную ошибку и не подключается | `env -u KA_DATABASE_URL python -c 'from app.main import create_app; create_app()'` | Не запускалось |
| Нет silent localhost | Static/config test | `python -m pytest backend/tests -k database_url` | Не запускалось |
| Tests отдельны от production | Config guard test | `python -m pytest backend/tests -k test_database_url` | Не запускалось |
| Alembic empty upgrade | Пустая БД | `alembic -c backend/alembic.ini upgrade head` | Не запускалось |
| Alembic filled upgrade | Копия заполненной БД | `KA_DATABASE_URL="$KA_COPY_DATABASE_URL" alembic -c backend/alembic.ini upgrade head` | Не запускалось |
| Повторный upgrade | Идемпотентность | `alembic -c backend/alembic.ini upgrade head` повторно | Не запускалось |
| Alembic единственный schema source | Static grep/CI check | `python -m pytest backend/tests -k schema_source` | Не запускалось |
| JSONB/BOOLEAN/TIMESTAMPTZ | `information_schema` assertions | `python -m pytest backend/tests -k native_types` | Не запускалось |
| `vector(384)` | Type/dimension test | `python -m pytest backend/tests -k vector_dimension` | Не запускалось |
| 384D fake embeddings | Fixture test | `python -m pytest backend/tests -k fake_embedding_dimensions` | Не запускалось |
| Legacy BLOB удалён | Schema assertion | `python -m pytest backend/tests -k legacy_blob_removed` | Не запускалось |
| Reindex без потери версии | Failure injection test | `python -m pytest backend/tests -k reindex_keeps_active_version` | Не запускалось |
| Rollback при ошибке | Transaction integration test | `python -m pytest backend/tests -k rollback` | Не запускалось |
| Cascade delete | DB integration test | `python -m pytest backend/tests -k cascade_delete` | Не запускалось |
| Settings persistence | Restart test | `python -m pytest backend/tests -k settings_persistence` | Не запускалось |
| Upload/index/ask/source | Production API + fake providers | `python -m pytest backend/tests -k production_rag_flow` | Не запускалось |
| Follow-up | API test | `python -m pytest backend/tests -k followup` | Не запускалось |
| no_answer | API test, текущее поведение | `python -m pytest backend/tests -k no_answer` | Не запускалось |
| Conflict/injection | API tests | `python -m pytest backend/tests -k 'conflict or injection'` | Не запускалось |
| Document scope/deletion | API tests | `python -m pytest backend/tests -k 'document_scope or deleted_document'` | Не запускалось |
| Evaluation production/hidden | Service/API tests | `python -m pytest backend/tests -k evaluation` | Не запускалось |
| NDJSON error/cancel/retry | Duplicate prevention tests | `python -m pytest backend/tests -k 'ndjson or retry or cancel'` | Не запускалось |
| Restart history | API restart test | `python -m pytest backend/tests -k restart_persistence` | Не запускалось |
| Нет секретов | Logs/export assertions | `python -m pytest backend/tests -k secrets` | Не запускалось |
| Data reconciliation | Counts/hash/JSON/vector comparison | `python backend/scripts/reconcile_postgres_migration.py --before ... --after ...` | Не запускалось |
| Backup/restore | Custom dump + restore list | `pg_restore --list backups/pre-v040.pgdump` | Не запускалось |
| ≥20 evaluation cases | Dataset validation | `python -m pytest backend/tests -k evaluation_catalog` | Не запускалось |
| Baseline per-case | Compare runs | `python -m pytest backend/tests -k baseline_regression` + compare API | Не запускалось |
| Полный backend suite | Только PostgreSQL | `python -m pytest backend/tests -q` с `KA_TEST_DATABASE_URL` | Не запускалось |
| Frontend | Production build | `cd frontend && npm ci && npm run build` | Не запускалось |
| CI | GitHub Actions | `git push`/CI run после отдельного разрешения | Не запускалось |
| Read-only review | Diff/risks без автоисправлений | `git diff --stat && git diff` | Не запускалось |
| Push по подтверждению | Только после approval | `git push origin main` | Не выполнялось |

## Формат итогового отчёта

После реализации каждая строка получает: `PASS`, `FAIL` или `BLOCKED`, дату/время, commit SHA и краткое доказательство. Для FAIL/BLOCKED фиксируется причина без автоматического исправления на этапе review.
