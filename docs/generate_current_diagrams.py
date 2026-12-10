from __future__ import annotations

from pathlib import Path
from html import escape
import pymupdf

OUT = Path(__file__).parent
COLORS = {"ui":("#eef2ff","#9ca9e8"),"backend":("#f1edff","#b4a8e8"),"local":("#eaf7f0","#8cc8aa"),"external":("#fff2e5","#e6a25e"),"store":("#f3f4f6","#aab0ba"),"risk":("#fff0f1","#df9aa1")}


def box(x,y,w,h,title,lines=(),kind="backend"):
    fill,stroke=COLORS[kind]
    text=[f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="13" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>',f'<text x="{x+18}" y="{y+28}" class="label">{escape(title)}</text>']
    text += [f'<text x="{x+18}" y="{y+51+i*20}" class="small">{escape(line)}</text>' for i,line in enumerate(lines)]
    return "".join(text)


def edge(x1,y1,x2,y2,external=False):
    color="#c66a16" if external else "#596273"
    dash=' stroke-dasharray="7 5"' if external else ""
    return f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{color}" stroke-width="2" fill="none"{dash} marker-end="url(#arrow)"/>'


def render(name,title,subtitle,body):
    svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1050" viewBox="0 0 1600 1050"><defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#596273"/></marker><style>.title{{font:700 30px 'Segoe UI',sans-serif;fill:#20242c}}.subtitle{{font:15px 'Segoe UI',sans-serif;fill:#697180}}.head{{font:700 20px 'Segoe UI',sans-serif;fill:#303746}}.label{{font:600 15px 'Segoe UI',sans-serif;fill:#29303b}}.small{{font:13px 'Segoe UI',sans-serif;fill:#687180}}</style></defs><rect width="1600" height="1050" fill="#fafbfc"/><text x="50" y="52" class="title">{escape(title)}</text><text x="50" y="82" class="subtitle">{escape(subtitle)}</text>{body}</svg>'''
    path=OUT/f"{name}.svg"
    path.write_text(svg,encoding="utf-8")
    doc=pymupdf.open(path)
    doc[0].get_pixmap(matrix=pymupdf.Matrix(1.5,1.5),alpha=False).save(OUT/f"{name}.png")


def architecture():
    b=[]
    b.append('<text x="55" y="125" class="head">Пользовательский интерфейс</text>')
    for i,(title,lines) in enumerate([("Документы",["upload, версии, OCR status"]),("Чат",["история, фильтр docs, sources"]),("Диагностика",["request_id, candidates, citations"]),("Оценка",["datasets, runs, review, compare"]),("Настройки",["модели и RAG-параметры"])]):
        b.append(box(55+i*295,145,270,90,title,lines,"ui"))
    b.append(box(55,285,1480,90,"FastAPI REST + NDJSON",["documents / conversations / diagnostics/requests / evaluation / settings", "Сервер держит API-ключи; браузер получает только публичные данные"],"backend"))
    services=[("DocumentService",["2 indexing workers, versioning"]),("Extraction + Chunking",["PDF/DOCX/TXT/MD → chunks"]),("RagService + Retriever",["rewrite → vector → context → answer"]),("EvaluationService",["1 sequential worker, cancel/retry"]),("Audit + Metrics",["snapshot, candidates, hit/abstention"])]
    for i,(title,lines) in enumerate(services): b.append(box(55+i*295,430,270,105,title,lines,"backend"))
    b.append(box(55,610,455,145,"Локальные модели",["E5-small: passage/query → 384 float32","Tesseract: rus+eng для проблемных PDF","NumPy: cosine similarity по SQLite vectors"],"local"))
    b.append(box(575,610,455,145,"SQLite и файловое хранилище",["documents/chunks/messages/request_logs","retrieval_audits/candidates + evaluation tables","uploads, model cache, OCR cache, logs"],"store"))
    b.append(box(1095,610,440,145,"Внешний провайдер Z.AI",["glm-5.3-flash","rewrite: история + вопрос","answer: prompt + отобранные chunks"],"external"))
    b.append(box(55,825,1480,130,"Наблюдаемость и воспроизводимость",["Каждый chat/evaluation запрос связан request_id с audit, candidates, raw/final answer и config snapshot.","Evaluation вызывает production RagService, использует скрытые conversations и сохраняет исторические результаты.","После restart незавершённые runs → interrupted; документы, индекс, настройки и история сохраняются."],"store"))
    for x in [190,485,780,1075,1370]: b.append(edge(x,235,x,283))
    for x in [190,485,780,1075,1370]: b.append(edge(x,375,x,428))
    b += [edge(190,535,190,608),edge(485,535,700,608),edge(780,535,1320,608,True),edge(1075,535,850,608),edge(1370,535,1400,608,True)]
    render("current-architecture","Knowledge Assistant 0.2.0 — текущая архитектура","Локальный backend и индекс; внешним является только LLM-провайдер.","".join(b))


def data_flow():
    b=[]
    b.append('<text x="55" y="125" class="head">A. Индексация — документы не покидают машину</text>')
    steps=[("Файл",["PDF/DOCX/TXT/MD"],"ui"),("Extraction",["текст + страницы/заголовки"],"backend"),("OCR fallback",["только пустой/битый text layer"],"local"),("Chunks",["1200 chars, overlap 180"],"backend"),("E5 passage",["384 float32, local"],"local"),("SQLite",["text + BLOB + metadata"],"store")]
    for i,(title,lines,kind) in enumerate(steps):
        x=55+(i%3)*245; y=150+(i//3)*150
        b.append(box(x,y,220,95,title,lines,kind))
    b += [edge(275,198,298,198),edge(520,198,543,198),'<path d="M665 245 L665 270 L165 270 L165 298" stroke="#596273" stroke-width="2" fill="none" marker-end="url(#arrow)"/>',edge(275,348,298,348),edge(520,348,543,348)]
    b.append('<text x="850" y="125" class="head">B. Вопрос — внешние вызовы выделены оранжевым</text>')
    b.append(box(850,150,300,90,"Вопрос + история",["выбранные docs или вся база"],"ui"))
    b.append(box(1240,150,300,90,"Z.AI rewrite",["если есть история; иначе нет вызова"],"external"))
    b.append(box(850,285,300,90,"E5 query",["standalone query, локально"],"local"))
    b.append(box(850,420,300,110,"Retrieval + audit",["active+ready+signature; cosine ≥0.80","dedup → top_k 6 → context 12000"],"store"))
    b.append(box(850,575,300,90,"Контекст",["только выбранные [1]…[6] + metadata"],"backend"))
    b.append(box(1240,575,300,90,"Z.AI answer",["system prompt + вопрос + chunks"],"external"))
    b.append(box(850,710,300,100,"Citations + сохранение",["синтаксическая проверка [n]","sources, diagnostics, feedback"],"store"))
    b += [edge(1150,195,1238,195,True),edge(1000,240,1000,283),edge(1000,375,1000,418),edge(1000,530,1000,573),edge(1150,620,1238,620,True),edge(1000,665,1000,708)]
    b.append(box(55,500,710,310,"Диагностический контур request_id",["snapshot: модели, docs/versions, RAG params, prompt hash","rewrite: оригинал/standalone, warnings, error/fallback","candidates: top-20, scores, rejection reasons","context: sizes/counts; citations: raw/valid/removed","outcome: answered / insufficient / error"],"backend"))
    b.append(box(55,850,1485,130,"Evaluation использует тот же поток",["Каждый case создаёт скрытый evaluation conversation и вызывает production RagService.","Результат связывается с request_id и diagnostics; отдельной специальной retrieval/generation логики нет.","Наружу не экспортируются API-ключи, полные документы или embeddings."],"local"))
    render("data-flow","Потоки передачи данных","Зелёное — локальные вычисления, серое — хранилище, оранжевое — внешние текстовые запросы.","".join(b))


def process_flow():
    b=[]
    b.append('<text x="55" y="125" class="head">1. Работа пользователя</text>')
    items=[("Upload",["validate + hash","duplicate action"],"ui"),("Background indexing",["processing → ready/error","старая версия активна до успеха"],"backend"),("Question",["search → generation NDJSON","или insufficient без LLM"],"ui"),("Answer",["citations + used sources","feedback + diagnostics"],"store")]
    for i,(title,lines,kind) in enumerate(items):
        x=55+i*375;b.append(box(x,150,340,110,title,lines,kind))
        if i<3:b.append(edge(x+340,205,x+368,205))
    b.append('<text x="55" y="330" class="head">2. Evaluation lifecycle</text>')
    b.append(box(55,355,330,105,"Dataset",["CRUD / JSON / CSV import","валидация; partial только явно"],"backend"))
    b.append(box(445,355,330,105,"Preflight",["активные cases, модели, RAG params","подтверждение платных вызовов"],"ui"))
    b.append(box(835,355,330,105,"Sequential run",["pending → running","progress; cancel после текущего"],"backend"))
    b.append(box(1225,355,330,105,"Historical results",["completed / errors / cancelled","restart active → interrupted"],"store"))
    for x in [385,775,1165]:b.append(edge(x,407,x+58,407))
    b.append(box(250,520,330,105,"Automatic metrics",["hits, abstention, errors","latency, tokens, cost"],"backend"))
    b.append(box(635,520,330,105,"Human review",["source / answer / groundedness","только reviewed в semantic %"],"ui"))
    b.append(box(1020,520,330,105,"Compare + export",["config diff и regressions","JSON/CSV без секретов"],"store"))
    b += [edge(1000,460,415,518),edge(1000,460,800,518),edge(1000,460,1185,518)]
    b.append('<text x="55" y="700" class="head">3. Жизненный цикл данных</text>')
    b.append(box(55,725,455,120,"Версии и удаление",["Только active + ready участвуют в новых ответах.","Delete → каскадное удаление chunks/embeddings.","Старые сообщения остаются историческими записями."],"store"))
    b.append(box(575,725,455,120,"Persistence",["SQLite + uploads + model/OCR caches.","Настройки UI перекрывают defaults.","Evaluation результат не изменяется с новой конфигурацией."],"store"))
    b.append(box(1095,725,440,120,"Baseline и изменения",["Текущий baseline сохранён до оптимизации.","Сравнение не сводится к одному баллу.","Новые threshold/reranking только отдельным этапом."],"local"))
    b.append(box(55,890,1480,100,"Текущий baseline",["3 fixture cases: Document/Source/Citation Hit = 100%; Answer Rate = 100%; Correct Abstention = 0%; False Answer = 100%.","Это маленький baseline для проверки harness, не доказательство качества на юридической базе."],"risk"))
    render("application-process","Процесс работы приложения","Upload, обычный чат, evaluation и жизненный цикл исторических данных.","".join(b))


architecture();data_flow();process_flow()
print("Generated current-architecture, data-flow, application-process SVG/PNG")
