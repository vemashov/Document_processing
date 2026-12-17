from __future__ import annotations
from pathlib import Path
from html import escape
import pymupdf

OUT=Path(__file__).parent
C={"ui":("#eef2ff","#9ca9e8"),"api":("#f1edff","#b4a8e8"),"db":("#f3f4f6","#aab0ba"),"local":("#eaf7f0","#8cc8aa"),"ext":("#fff2e5","#e6a25e"),"json":("#fff9e8","#e2c16b")}

def box(x,y,w,h,title,lines=(),kind="api"):
    fill,stroke=C[kind]
    p=[f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>',f'<text x="{x+16}" y="{y+27}" font-family="Segoe UI,sans-serif" font-size="15" font-weight="600" fill="#29303b">{escape(title)}</text>']
    for i,s in enumerate(lines):p.append(f'<text x="{x+16}" y="{y+50+i*20}" font-family="Segoe UI,sans-serif" font-size="12" fill="#626c7a">{escape(s)}</text>')
    return "".join(p)

def code(x,y,w,h,title,lines):
    p=[f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#252a34"/><text x="{x+15}" y="{y+25}" font-family="Segoe UI,sans-serif" font-size="13" font-weight="600" fill="#f3d587">{escape(title)}</text>']
    for i,s in enumerate(lines):p.append(f'<text x="{x+15}" y="{y+48+i*19}" font-family="Consolas,monospace" font-size="11" fill="#e8ebf1">{escape(s)}</text>')
    return "".join(p)

def edge(x1,y1,x2,y2,label="",external=False):
    color="#c66a16" if external else "#667080";dash=' stroke-dasharray="7 5"' if external else ''
    p=f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{color}" stroke-width="2" fill="none"{dash} marker-end="url(#arrow)"/>'
    if label:p+=f'<text x="{(x1+x2)//2}" y="{(y1+y2)//2-8}" text-anchor="middle" font-family="Segoe UI,sans-serif" font-size="11" fill="{color}">{escape(label)}</text>'
    return p

def render(name,title,subtitle,w,h,body):
    svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#667080"/></marker></defs><rect width="{w}" height="{h}" fill="#fafbfc"/><text x="50" y="50" font-family="Segoe UI,sans-serif" font-size="29" font-weight="700" fill="#20242c">{escape(title)}</text><text x="50" y="78" font-family="Segoe UI,sans-serif" font-size="14" fill="#697180">{escape(subtitle)}</text>{body}</svg>'''
    p=OUT/f"{name}.svg";p.write_text(svg,encoding="utf-8");d=pymupdf.open(p);d[0].get_pixmap(matrix=pymupdf.Matrix(1.5,1.5),alpha=False).save(OUT/f"{name}.png")

def architecture():
    b=[]
    b.append(box(50,120,300,100,"React UI",["Chat / Diagnostics / Evaluation","JSON fetch + NDJSON reader"],"ui"))
    b.append(box(450,120,360,100,"FastAPI routers",["conversations · diagnostics · evaluation","documents: multipart upload"],"api"))
    b.append(box(920,120,350,100,"RagService / EvaluationService",["один production pipeline","source_type = chat/evaluation"],"api"))
    b.append(box(1390,120,350,100,"Z.AI /chat/completions",["rewrite JSON + answer JSON","Bearer только на backend"],"ext"))
    b.append(box(450,315,360,120,"Локальные вычисления",["E5: encode(list[str]) → vectors","Tesseract: image → text","Никакого JSON-over-HTTP"],"local"))
    b.append(box(920,315,350,120,"RetrievalRepository + pgvector",["query vector → vector(384) <=>","score → threshold → top_k","diagnostic candidates top-20"],"local"))
    b.append(box(50,535,460,230,"PostgreSQL JSONB: chat + document data",["documents / chunks","conversations / messages / feedback","app_settings","messages.sources JSONB содержит chunk_id,","document_id, page, heading, quote, score"],"db"))
    b.append(box(590,535,460,230,"PostgreSQL JSONB: request diagnostics",["request_logs: id = request_id","retrieval_audits: 1:1 request_id","retrieval_candidates: N:1 audit","config_snapshot/history/citations: JSONB","raw_answer и final_answer: TEXT"],"db"))
    b.append(box(1130,535,460,230,"PostgreSQL JSONB: evaluation",["evaluation_datasets / cases","evaluation_runs: config_snapshot JSONB","evaluation_results: sources/metrics JSONB","results.request_id → request_logs.id","manual review fields + reviewed_at"],"db"))
    b.append(code(50,825,740,185,"Основной request/response UI ↔ backend",["POST /conversations/{id}/ask","{", '  "question": "Какой срок?", "document_ids": []',"} → NDJSON status/search, status/generation, done/message","message.request_id связывает UI с diagnostics"]))
    b.append(code(850,825,740,185,"Основной payload backend ↔ Z.AI",["{", '  "model": "glm-5.3-flash", "messages": [...],', '  "temperature": 0.2, "max_tokens": 1200,', '  "thinking": {"type":"enabled"}, "reasoning_effort":"low"',"} → choices[0].message.content + usage"]))
    b += [edge(350,170,445,170,"HTTP JSON"),edge(810,170,915,170,"вызов"),edge(1270,170,1385,170,"JSON",True),edge(630,220,630,313),edge(1095,220,1095,313),edge(630,435,350,533),edge(1095,435,820,533),edge(1270,220,1360,533)]
    render("architecture-json","Архитектура: JSON-контракты и PostgreSQL","Каждый внешний вызов соотнесён с JSONB/vector tables; E5 и OCR не используют HTTP JSON.",1800,1060,"".join(b))

def flow():
    b=[]
    b.append(box(45,115,350,90,"1. Upload — НЕ JSON body",["multipart/form-data: files[]","ответ JSON: documents[id,status,version]"],"ui"))
    b.append(box(500,115,350,90,"documents + chunks",["files → data/uploads","text/vectors → PostgreSQL/pgvector"],"db"))
    b.append(code(940,105,800,145,"Upload response",["{", '  "documents": [{"id":"doc-id","status":"processing","version":1}],', '  "cancelled": false',"}"]))
    b.append(box(45,300,350,110,"2. Ask request",["POST /api/conversations/{id}/ask","question + document_ids"],"ui"))
    b.append(code(45,445,500,160,"Ask JSON",["{", '  "question": "А какой там срок?",', '  "document_ids": ["doc-id"]',"}"]))
    b.append(box(650,300,380,110,"3. Rewrite → Z.AI",["messages: system + history + question","max_tokens = 180"],"ext"))
    b.append(box(1120,300,350,110,"4. Retrieval → DB read",["E5 query локально","SELECT chunks/documents + vectors"],"local"))
    b.append(box(650,510,380,110,"5. Answer → Z.AI",["system prompt + question + fragments","max_tokens = 1200"],"ext"))
    b.append(box(1120,510,350,110,"6. DB writes",["messages + sources JSONB","request_logs/audits/candidates"],"db"))
    b.append(code(650,680,1090,210,"Audit JSON внутри retrieval_audits.config_snapshot",["{", '  "settings": {"llm_model":"glm-5.3-flash", "retrieval_top_k":6,', '    "similarity_threshold":0.8, "chunk_size":1200, "chunk_overlap":180},', '  "selected_document_ids": [...], "documents": [{"id":"...","version":1}],', '  "embedding_signature":"local:intfloat/multilingual-e5-small",', '  "system_prompt_sha256":"...", "app_version":"0.4.0"',"}"]))
    b.append(code(45,680,500,210,"NDJSON ответ браузеру",['{"type":"status","status":"search"}','{"type":"status","status":"generation"}','{"type":"done","message":{','  "role":"assistant","content":"45 дней [1].', '  "request_id":"req-id", "sources":[{', '    "chunk_id":"...","score":0.9159',"  }]}}"]))
    b += [edge(395,160,495,160,"file + metadata"),edge(395,355,645,355,"Z.AI rewrite JSON",True),edge(1030,355,1115,355,"standalone"),edge(1295,410,1295,505),edge(1120,565,1035,565,"fragments"),edge(835,510,835,415,"standalone"),edge(1030,565,1115,565,"answer+request_id",True)]
    b.append(box(45,940,1695,90,"Соответствие базе",["documents/chunks ← indexing; conversations/messages ← вопрос и ответ; request_logs/retrieval_audits/candidates ← request_id; sources JSONB ← только cited chunks.","E5 вызывает model.encode([...]) локально; repositories сохраняют vector(384) в chunks.embedding_vector."],"json"))
    render("data-flow-json","Data flow: какие JSON куда идут","Оранжевые вызовы — Z.AI; серые/зелёные — PostgreSQL JSONB/pgvector и локальные E5.",1800,1080,"".join(b))

def process():
    b=[]
    stages=[("1. Upload",["multipart files[]","→ documents","→ chunks + files on disk"]),("2. Chat",["Ask JSON","→ conversations/messages","→ request_logs/audits/candidates"]),("3. Evaluation",["Dataset/Run JSON","→ datasets/cases/runs/results","→ тот же request_id контур"]),("4. Review/Compare",["Review JSON","→ evaluation_results","export ← run+results+summary"])]
    for i,(title,lines) in enumerate(stages):
        x=45+i*440;b.append(box(x,120,400,125,title,lines,"api" if i<3 else "local"))
        if i<3:b.append(edge(x+400,182,x+433,182))
    b.append(code(45,305,820,225,"Dataset import / case JSON",["{", '  "question":"Какой срок хранения?", "expected_answer":"45 дней",', '  "should_answer":true, "expected_document_ids":["doc-id"],', '  "expected_chunk_ids":[], "expected_pages":[],', '  "expected_source_locator":"Срок хранения",', '  "tags":["direct","russian"], "enabled":true',"} → evaluation_cases"]))
    b.append(code(930,305,810,225,"Run + Review JSON",['POST /evaluation/runs {"dataset_id":"...","confirmed":true}',"→ evaluation_runs.config_snapshot + case_ids[]","",'PATCH /evaluation/results/{id}/review','{"source_quality":"correct","answer_quality":"correct",', ' "groundedness":"correct","review_comment":"","reviewed":true}',"→ evaluation_results manual fields"]))
    b.append(box(45,595,510,240,"request_logs + retrieval_audits",["одна строка на chat/evaluation запрос","source_type различает источник","snapshot, rewrite, insufficient reason","raw/final answers и citations JSONB","candidates хранят этапы и rejection reason"],"db"))
    b.append(box(645,595,510,240,"evaluation_runs + results",["run хранит dataset_version и config_snapshot","result хранит question как исторический текст","request_id → полный retrieval audit","metrics JSONB: hits и N/A","reviewed denominator для semantic %"],"db"))
    b.append(box(1245,595,495,240,"messages + hidden evaluation",["Обычный chat: is_evaluation = FALSE","Evaluation: hidden conversation = TRUE","Оба используют messages/sources JSONB","Список чатов фильтрует evaluation","Результаты переживают restart/delete docs"],"db"))
    b.append(code(45,895,1695,125,"Run detail / export shape",['{"run":{"id":"...","status":"completed","config_snapshot":{...}},', ' "results":[{"request_id":"...","status":"answered","sources":[...],"metrics":{...},"reviewed":false}],', ' "summary":{"document_hit_at_k":100,"false_answer_rate":0,"reviewed":0,"latency_ms":{"p50":...}}}',"JSON/CSV export: нет API keys, полных документов и embeddings"]))
    render("application-process-json","Процесс работы: payload → таблица → результат","Evaluation не имеет отдельного RAG: он добавляет run/result поверх того же chat request_id контура.",1800,1070,"".join(b))

architecture();flow();process();print("Generated JSON/DB diagrams")
