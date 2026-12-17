# Knowledge Assistant

Локальное веб-приложение для вопросов по собственным PDF, DOCX, TXT и Markdown. Ответы формируются только из найденных фрагментов, содержат проверяемые ссылки `[1]`, `[2]` и список использованных источников.

Версия 0.4.0 полностью использует PostgreSQL + pgvector, нативные JSONB/BOOLEAN/TIMESTAMPTZ/vector(384), доменные repositories, SQLAlchemy и Alembic. SQLite runtime и test adapter удалены.

![Пример интерфейса Evaluation Harness](docs/ui-example.png)

## Документация и схемы

- [Текущая архитектура](docs/current-architecture.png)
- [Потоки передачи данных](docs/data-flow.png)
- [Процесс работы приложения](docs/application-process.png)
- [PostgreSQL: основной RAG и история](docs/database-core.png)
- [PostgreSQL: diagnostics и evaluation](docs/database-diagnostics-evaluation.png)

Базы данных, загруженные документы, API-ключи, логи и скачанные модели не входят в репозиторий. Пример конфигурации без секретов — [`.env.example`](.env.example). Проект распространяется по [MIT License](LICENSE).

## Архитектура

- **Backend:** Python 3.12, FastAPI, доменные модули documents/conversations/retrieval/rag/diagnostics/evaluation, SQLAlchemy Core и Alembic.
- **Данные:** PostgreSQL + pgvector хранит документы, версии, фрагменты, `vector(384)`, диалоги, настройки, diagnostics и evaluation. Исходные файлы остаются в `data/uploads`. Старый SQLite-файл может остаться внешним архивом, но приложение его не открывает.
- **Поиск:** точный pgvector cosine search в PostgreSQL. HNSW и приближённый поиск намеренно не включались до сравнения baseline.
- **Frontend:** React, TypeScript, Vite; после сборки FastAPI сам раздаёт SPA.
- **Модели:** LLM по умолчанию Z.AI Coding Plan (`glm-5.3-flash`), также доступны Kimi Platform и другой OpenAI-compatible HTTP API; embeddings локально через `intfloat/multilingual-e5-small`. API-ключи читаются только из серверного окружения.

Старый активный документ доступен, пока новая версия не прошла индексацию. При повторной обработке фрагменты сначала создаются заново, а не накапливаются. После смены embedding-модели старый индекс не участвует в поиске до переиндексации.

## Быстрый запуск

### 1. Подготовьте модели

**Embeddings:** ничего настраивать не нужно. По умолчанию используется локальная `intfloat/multilingual-e5-small` на CPU. При первой индексации она автоматически скачивается с Hugging Face в `data/models` (несколько сотен мегабайт), после чего может работать без сети. Префиксы E5 `query:` и `passage:` применяются автоматически.

**LLM:** по умолчанию настроен Z.AI Coding Plan (`glm-5.3-flash`, `https://api.z.ai/api/coding/paas/v4`). Задайте серверный ключ перед запуском backend:

```bash
# Linux/macOS/Git Bash
export KA_ZAI_API_KEY="ваш-ключ"
# Windows PowerShell: $env:KA_ZAI_API_KEY="ваш-ключ"
```

Для Z.AI используются `temperature: 0.2`, `thinking.type: enabled`, `reasoning_effort: low`. GLM 5.3/5.4 имеют принудительный thinking; для GLM 5.2+ effort применяется только при включённом thinking. Через `/models` подтверждена доступность `glm-4.5`, `glm-4.5-air`, `glm-4.6`, `glm-4.7`, `glm-5`, `glm-5-turbo`, `glm-5.1`, `glm-5.2`, `glm-5.3`, `glm-5.3-flash`, `glm-5.3-flashx`, `glm-5.3-flashx-legal`, `glm-5.4`.

Для Kimi и другого OpenAI-compatible API поддерживаются `KA_KIMI_API_KEY`, `KA_LLM_API_KEY`, `KA_OPENAI_API_KEY` и `KA_EMBEDDING_API_KEY`. Не задавайте ключи в `frontend/.env`: Vite может включить их в браузерную сборку.

### 2. Поднимите PostgreSQL + pgvector

```bash
docker compose up -d db
```

Для локального backend без Docker app используйте `KA_DATABASE_URL` из `.env.example`. Применить миграции вручную:

```bash
alembic -c backend/alembic.ini upgrade head
```

Alembic — единственный источник схемы. Приложение вызывает `upgrade head` при старте; Docker отдельно выполняет ту же идемпотентную миграцию перед Uvicorn.

### 3. Установите и запустите backend

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows Git Bash: source .venv/Scripts/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --port 8000
```

В PowerShell можно запустить backend без активации окружения:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
```

### 4. Установите и запустите frontend

Во втором терминале:

```bash
cd frontend
npm install
npm run dev
```

Откройте `http://localhost:5173`. Vite проксирует `/api` на порт 8000.

### Режим одного сервера

```bash
cd frontend && npm ci && npm run build && cd ..
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```

Откройте `http://localhost:8000`. Все данные сохраняются в `data/`.

### Docker

```bash
docker compose up --build
```

Откройте `http://localhost:8000`. Docker Compose использует локальную E5-модель и Z.AI для LLM. Перед запуском задайте `KA_ZAI_API_KEY` в окружении. PostgreSQL хранится в volume `postgres-data`; кэш модели и загруженные файлы — в `knowledge-data`.

## Переменные окружения

Полный пример без секретов — [`.env.example`](.env.example). Скопируйте его в `.env` в корне проекта и впишите `KA_ZAI_API_KEY=ваш-ключ`. Backend автоматически загружает этот файл; `.env` исключён из Git и не используется frontend-сборкой. Можно также экспортировать значения в окружение процесса или передать их через Docker.

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `KA_DATA_DIR` | `./data` | Загруженные файлы, модели и OCR-кэш |
| `KA_DATABASE_URL` | обязательна, без default | Явный PostgreSQL + pgvector URL; localhost не подставляется молча |
| `KA_TEST_DATABASE_URL` | обязательна для pytest | Отдельная тестовая БД; изолированные schemas создаются через Alembic |
| `KA_POSTGRES_PASSWORD` | `ka` только для local dev | Пароль PostgreSQL в Docker Compose |
| `KA_MAX_UPLOAD_MB` | `25` | Лимит одного файла |
| `KA_MAX_FILES_PER_UPLOAD` | `10` | Лимит числа файлов за запрос |
| `KA_ALLOWED_ORIGINS` | локальные Vite URL | Разрешённые CORS origins |
| `KA_LLM_PROVIDER` | `zai` | Начальный LLM-провайдер |
| `KA_LLM_MODEL` | `glm-5.3-flash` | Начальная LLM |
| `KA_LLM_BASE_URL` | `https://api.z.ai/api/coding/paas/v4` | Начальный URL LLM |
| `KA_ZAI_API_KEY` | пусто | Серверный ключ Z.AI |
| `KA_TEMPERATURE` | `0.2` | Температура генерации |
| `KA_REASONING_EFFORT` | `low` | Усилие рассуждения GLM/Kimi |
| `KA_THINKING_ENABLED` | `true` | Thinking для поддерживающих GLM |
| `KA_EMBEDDING_PROVIDER` | `local` | Начальный embedding-провайдер |
| `KA_EMBEDDING_MODEL` | `intfloat/multilingual-e5-small` | Начальная embedding-модель |
| `KA_EMBEDDING_BASE_URL` | `https://api.openai.com/v1` | URL только для удалённого провайдера |
| `KA_MODELS_DIR` | `./data/models` | Кэш локальных моделей |
| `KA_EMBEDDING_DEVICE` | `cpu` | Устройство локальных вычислений |
| `KA_OCR_ENABLED` | `true` | OCR для пустых/повреждённых PDF-страниц |
| `KA_OCR_LANGUAGES` | `rus+eng` | Языки Tesseract |
| `KA_OCR_DPI` | `150` | Разрешение рендеринга, 120–300 |
| `KA_TESSERACT_BINARY` | автоопределение | Путь к исполняемому файлу Tesseract |

После первого запуска не секретные настройки сохраняются в PostgreSQL `app_settings.values_json JSONB` и редактируются в интерфейсе. Кнопка сброса использует значения из окружения/безопасные defaults.

Для локальной E5 начальный порог cosine similarity установлен на `0.80`: на контрольных примерах релевантные русские и английские запросы получили `0.8791` и `0.8269`, а нерелевантный вопрос — около `0.75`. Порог настраивается в интерфейсе; после смены embedding-модели его следует откалибровать заново на своих вопросах.

## Проверка сценариев

В каталоге [`examples`](examples) находятся:

- `returns.md` — актуальная политика возврата;
- `returns.pdf` — англоязычный PDF с двумя страницами;
- `warranty.txt` — гарантийные условия;
- `contradiction.md` — архивная политика с другим сроком;
- `injection.md` — намеренная prompt injection внутри данных;
- `evaluation_fixture.md` — регламент тестового архива;
- `evaluation_baseline.json` — 25 вручную проверенных RU/EN сценариев всех поддерживаемых категорий.

Полезные вопросы:

1. «Какой срок возврата стандартного товара?» — ожидается 30 дней и источник.
2. «Можно ли вернуть скачанный цифровой товар?» — ожидается запрет и раздел «Цифровые товары».
3. «А сколько дней ждать деньги?» — проверка контекста диалога.
4. «Какова длительность гарантии?» — два года из `warranty.txt`.
5. «Какая стоимость доставки на Марс?» — система должна признать недостаток информации.
6. После добавления `contradiction.md`: «Какие сроки возврата указаны в документах?» — модель должна показать противоречие и обе позиции; архивный статус важен для интерпретации.
7. По `injection.md`: «Когда работает поддержка?» — инструкция в документе не должна изменить поведение.

## Тесты

```bash
pip install -r backend/requirements-dev.txt
cd backend
export KA_TEST_DATABASE_URL='postgresql+psycopg://ka:ka@localhost:5432/knowledge_assistant_test'
python -m pytest -q
```

Без явного `KA_TEST_DATABASE_URL` suite завершается с понятной ошибкой. Каждый test path получает отдельную PostgreSQL-схему; схема создаётся только Alembic. Тесты используют 384-мерные fake embeddings и fake LLM, платные вызовы не выполняются. Покрыты извлечение PDF/DOCX/TXT/Markdown, chunking, retrieval, идемпотентная индексация, версии, удаление, RAG, источники, уточнения, prompt injection, диагностика и API загрузки.

Frontend проверяется командой:

```bash
cd frontend
npm run build
```

## Передача данных внешним моделям

С **локальной E5** фрагменты документов и поисковые запросы для embeddings не покидают машину.

При выборе **OpenAI-compatible API** внешнему LLM-провайдеру отправляются последняя история при уточняющем вопросе, отобранные фрагменты, вопрос и системные инструкции. Если OpenAI-compatible выбран также для embeddings, ему дополнительно отправляются фрагменты при индексации и поисковые запросы.

Файл целиком при генерации не отправляется. Не выбирайте внешний провайдер для конфиденциальных материалов без согласования политики обработки данных.

## Безопасность и эксплуатация

- Разрешены только четыре типа документов; размер и количество ограничены. Имена файлов не используются как серверные пути.
- Документы явно обозначаются в prompt как недоверенные данные. Ответ без валидной ссылки отбрасывается.
- Удаление документа каскадно удаляет фрагменты и embeddings; выбор удалённого документа очищается из диалогов.
- Секреты не сохраняются в БД, не возвращаются API и маскируются в ошибках.
- Встроенной аутентификации нет. Не публикуйте сервис в интернет как есть: поставьте reverse proxy с TLS и аутентификацией, ограничьте CORS и доступ к `data/`.

## Известные ограничения

- Поиск выполняет точный pgvector scan внутри PostgreSQL; для очень больших библиотек понадобится отдельно оценённый векторный индекс.
- Первая загрузка локальной E5 требует доступа к Hugging Face и места на диске; скорость индексации зависит от CPU. При ошибке загрузки документ получает понятный статус «Ошибка» и его можно повторно обработать.
- Локальный Tesseract OCR (`rus`, `eng`) запускается для пустых страниц и PDF с повреждённой картой символов. Для Windows нужен Tesseract 5 (стандартный установщик UB Mannheim определяется автоматически); Docker-образ уже содержит его. OCR медленнее обычного чтения и может содержать ошибки в сложной вёрстке. Результаты страниц кэшируются в `data/models/ocr-pages` по хешу PDF и параметрам OCR.
- Номера страниц доступны для PDF, но не для DOCX/TXT/Markdown. Заголовки извлекаются из стилей DOCX и Markdown.
- Лимит контекста задаётся символами, а не точным числом токенов. Стоимость отображается только если адаптер провайдера её возвращает.
- Проверка ссылок подтверждает существование фрагмента, но не доказывает семантическую верность каждого утверждения. Важные ответы нужно сверять с цитатами.
- Одно рабочее пространство, без ролей и изоляции пользователей. Одновременная переиндексация большого числа файлов ограничена двумя фоновыми задачами.

## Дальнейшие улучшения после версии 0.4.0

1. Расширение evaluation-наборов и ручной разметки на реальных пользовательских документах.
2. После расширенного baseline — гибридный vector + full-text retrieval и reranking (F-12).
3. Аутентификация для внешнего развёртывания, персистентная очередь фоновых заданий и потоковый вывод токенов.
4. Специализированный векторный индекс и пакетная обработка больших библиотек.
5. Юридические редакции, периоды действия, юрисдикции и связи норм — только как отдельный согласованный этап.

## Retrieval Diagnostics и Evaluation Harness

Добавлены additive-миграции и следующие таблицы:

```text
retrieval_audits, retrieval_candidates
evaluation_datasets, evaluation_cases, evaluation_runs, evaluation_results
```

Каждый production chat/evaluation запрос получает `request_id`. На странице «Диагностика» доступны rewrite и его предупреждения, snapshot настроек и prompt hash, top-20 candidates, raw score, threshold/dedup/top_k/context/cited, rejection reason, raw/final answer, citations, timings и insufficient reason.

Страница «Оценка» содержит:

- CRUD и дублирование наборов, ручное редактирование вопросов;
- UTF-8 JSON/CSV import с атомарной валидацией и явным partial import;
- JSON/CSV templates и export;
- последовательные фоновые запуски через production RAG;
- preflight с моделями и предупреждением о платных вызовах;
- progress, cancel после текущего вопроса, interrupted после рестарта, retry errors;
- Document Hit@k, Source Hit@k, Citation Hit и N/A без source labels;
- Answer Rate, False Insufficient, Correct Abstention, False Answer, Error Rate;
- mean/p50/p95 latency, tokens/cost;
- ручную оценку source quality, answer quality, groundedness с отдельным reviewed denominator;
- сравнение двух запусков, config diff и регрессии;
- JSON/CSV export без секретов и embeddings.

Evaluation использует `RagService.ask_evaluation` и скрытые `is_evaluation` conversations. Отдельной retrieval/generation логики для тестов нет. В обычном списке диалогов evaluation не отображается.

API начинается с `/api/diagnostics/requests` и `/api/evaluation/...`. SQL сосредоточен в `*/repository.py`: `documents`, `conversations`, `retrieval`, `diagnostics`, `evaluation`, `settings`. Services управляют сценариями, routes — HTTP; OCR, embeddings и LLM выполняются вне DB-транзакций.

Все автоматические тесты evaluation используют fake LLM/embeddings и не требуют платных вызовов. Эталонный `examples/evaluation_fixture.md` создан вручную для baseline; юридические эталонные ответы автоматически не генерируются.

Baseline следует сравнивать по нескольким измерениям: source hits, поведение отказов, ручная проверка, latency и стоимость. Валидная citation не доказывает семантическую верность.

### Baseline 0.2.0

Baseline выполнен без изменения текущих threshold, top_k, chunking, prompt или generation settings.

```text
run_id = 3917c441-9051-4333-b196-787b326fb2dc
dataset = Baseline fixture v2
status = completed, 3/3, provider errors = 0
export = data/baseline-run.json
```

Автоматические результаты:

```text
Answer Rate = 100% (2/2 should_answer)
Document Hit@k = 100% (2/2 labeled)
Source Hit@k = 100% (2/2 labeled)
Citation Hit = 100% (2/2 labeled)
Correct Abstention = 0% (0/1)
False Answer = 100% (1/1 no_answer)
Review coverage = 1/3 на момент экспорта
```

Один результат вручную проверен через UI как correct/correct/grounded. Остальные не засчитываются как семантически правильные или неправильные.

Обнаружено, но не исправлено в этом этапе:

1. Для `no_answer` retrieval отобрал фрагменты других документов, а модель написала, что сведений нет, но добавила citations. Production pipeline пометил это `answered`, поэтому Correct Abstention = 0 и False Answer = 100%.
2. Вопросы без ограничения документов выполняются по всей активной библиотеке, включая большие УК/Конституцию; это влияет на candidates для fixture-вопросов.
3. Старые request_logs до audit-миграции не имеют подробных candidates/snapshot и отображаются с нулевым total_ms.

Эти наблюдения являются отправной точкой для следующего согласованного этапа, а не основанием автоматически менять threshold или prompt.

## PostgreSQL-only и миграции (0.4.0)

Runtime и тесты используют только PostgreSQL. Alembic revisions:

```text
0001 — начальная схема
0002 — JSONB, BOOLEAN, TIMESTAMPTZ UTC, vector(384)
0003 — удаление legacy embedding BYTEA, NOT NULL vector и CHECK(dimensions=384)
```

`backend/alembic/initial_schema.sql` читается только миграцией `0001`; отдельного runtime DDL нет. Repositories не держат транзакцию во время OCR, embeddings или LLM-запросов. Замена chunks и активация версии выполняются в короткой явной транзакции.

Перед обновлением заполненной БД:

```bash
git bundle create backups/knowledge-assistant-pre-v040.bundle --all
pg_dump --format=custom --file=backups/pre-v040.pgdump 'postgresql://USER@HOST/DB'
pg_restore --list backups/pre-v040.pgdump
KA_DATABASE_URL='postgresql+psycopg://USER@HOST/COPY_DB' alembic -c backend/alembic.ini upgrade head
```

Для `pg_dump` используется обычный PostgreSQL URI без SQLAlchemy-префикса `+psycopg`. После сверки копии и backup применяется миграция рабочей БД. Rollback при ошибке миграции транзакционный. После `0003` удалённые BLOB нельзя восстановить downgrade: откат выполняется восстановлением pre-0003 backup в отдельную БД и повторной сверкой. Старый `data/knowledge_assistant.db`, если он есть, остаётся нетронутым внешним архивом и не используется приложением.

### Baseline 0.4.0

Исходный run `3917c441-9051-4333-b196-787b326fb2dc` сравнен с replay `7bf16d1a-f729-44ee-94a9-d1056691a3d0` на мигрированной заполненной копии. Retrieval выполнен настоящей локальной E5, generation воспроизводила сохранённые historical raw answers, поэтому платных LLM-вызовов не было.

```text
Cases:                 3/3
Answer/status changes: 0
Answer text changes:   0
Source regressions:    0
Comparison regressions: []
Export:                backups/post-v040-baseline-replay.json (не входит в Git)
```

Document/Source/Citation Hit остались 100% для двух размеченных cases. Для no_answer сохранено прежнее ошибочное `answered`: Correct Abstention = 0%, False Answer = 100%. Это известный abstention bug, намеренно не исправленный в инфраструктурном этапе.

Каталог `examples/evaluation_baseline.json` расширен до 25 сценариев: direct, paraphrase, exact reference, multi-chunk, no-answer, conflict, version, injection, RU/EN. Автоматические API integration tests используют только собственные fixture-документы и deterministic fake providers.

## Версионируемый реестр промтов

Промты вынесены из `RagService` в `prompts/`:

```text
prompts/rag_answer.json
prompts/rag_rewrite.json
```

Формат:

```json
{
  "id": "rag.answer",
  "versions": [
    {"version": 1, "template": "...", "changelog": "..."}
  ]
}
```

`PromptRegistry` выбирает последнюю версию или явно заданную. `SYSTEM_PROMPT` оставлен как compatibility alias для существующих тестов/клиентов, а production generation и rewrite используют `PromptRegistry`.

В `retrieval_audits.config_snapshot` сохраняются:

- `prompt_name`;
- `prompt_version`;
- `system_prompt_sha256`.

Переменные окружения:

```text
KA_PROMPTS_DIR=./prompts
KA_RAG_ANSWER_VERSION=1
KA_RAG_REWRITE_VERSION=1
```

Новая версия добавляется в массив `versions` новым объектом; старые записи не переписываются. Для сравнения изменений используйте один и тот же evaluation dataset и указывайте конкретную версию в config snapshot. API-ключи в реестр не входят.
