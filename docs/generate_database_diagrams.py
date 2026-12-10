from __future__ import annotations

from pathlib import Path
from html import escape
import pymupdf

OUT=Path(__file__).parent

def table(x,y,w,title,fields,color="#635bdf"):
    row=23;h=42+len(fields)*row
    parts=[f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#fff" stroke="#ccd1da" stroke-width="1.5"/>',f'<path d="M{x} {y+38} H{x+w}" stroke="{color}" stroke-width="38"/>',f'<text x="{x+14}" y="{y+25}" class="thead">{escape(title)}</text>']
    for i,field in enumerate(fields):parts.append(f'<text x="{x+14}" y="{y+57+i*row}" class="field">{escape(field)}</text>')
    return "".join(parts),h

def edge(path,label,x,y):
    return f'<path d="{path}" stroke="#737c8c" stroke-width="1.7" fill="none" marker-end="url(#arrow)"/><text x="{x}" y="{y}" class="relation">{escape(label)}</text>'

def render(name,title,body):
    svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1050" viewBox="0 0 1600 1050"><defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#737c8c"/></marker><style>.title{{font:700 30px 'Segoe UI',sans-serif;fill:#20242c}}.sub{{font:14px 'Segoe UI',sans-serif;fill:#697180}}.thead{{font:600 15px 'Segoe UI',sans-serif;fill:white}}.field{{font:12px 'Consolas',monospace;fill:#3c4350}}.relation{{font:12px 'Segoe UI',sans-serif;fill:#697180}}</style></defs><rect width="1600" height="1050" fill="#fafbfc"/><text x="50" y="52" class="title">{escape(title)}</text><text x="50" y="80" class="sub">PK — primary key; FK — foreign key; JSON хранится как TEXT; embeddings — BLOB float32.</text>{body}</svg>'''
    p=OUT/f"{name}.svg";p.write_text(svg,encoding="utf-8");doc=pymupdf.open(p);doc[0].get_pixmap(matrix=pymupdf.Matrix(1.5,1.5),alpha=False).save(OUT/f"{name}.png")

def core():
    b=[]
    specs=[(55,130,410,"documents",["PK id","family_id · name · format · sha256","version · status · active","pending_activation · replace_id","extracted_text · embedding_signature","chunk_size · chunk_overlap · chunk_count","created/updated/processed_at"]),(560,130,410,"chunks",["PK id","FK document_id → documents.id","position · page · heading","text · start_char · end_char","embedding BLOB · dimensions","UNIQUE(document_id, position)"]),(1080,130,410,"app_settings",["PK id = 1","values_json JSON","UI overrides DEFAULT_SETTINGS","settings_version = 2"]),(55,550,410,"conversations",["PK id","title · document_ids JSON","is_evaluation","created_at · updated_at"]),(560,550,410,"messages",["PK id","FK conversation_id → conversations.id","role · content · sources JSON","status · error · standalone_question","created_at"]),(1080,550,410,"feedback",["PK/FK message_id → messages.id","rating · reasons JSON · comment","question · source_ids JSON","created_at · updated_at"]),(560,790,410,"request_logs",["PK id = request_id","conversation_id · message_id","source_type · question_preview","retrieval/generation/total ms","found/used chunks · models/tokens/cost","status · error · warnings"])]
    for x,y,w,t,f in specs:
        s,h=table(x,y,w,t,f);b.append(s)
    b += [edge("M465 255 H555","1 : N",495,240),edge("M260 405 V545","1 : N",275,480),edge("M465 675 H555","1 : N",495,660),edge("M970 675 H1075","1 : 1",1000,660),edge("M260 805 V915 H555","1 : N",285,900),edge("M765 735 V785","message_id (logical)",780,770)]
    render("database-core","SQLite — основной RAG и история","".join(b))

def evaluation():
    b=[]
    specs=[(45,120,350,"request_logs",["PK id = request_id","source_type chat/evaluation","question_preview · status","timings · tokens · cost"]),(460,120,370,"retrieval_audits",["PK/FK request_id → request_logs.id","original_question · history JSON","standalone_query · rewrite diagnostics","config_snapshot JSON · prompt hash","raw/final answer · citations JSON","outcome · insufficient/error · llm_called"]),(920,120,390,"retrieval_candidates",["PK id","FK audit_id → retrieval_audits.request_id","chunk/document IDs · page/heading","raw_score · original_rank · preview","threshold/dedup/top_k/context/cited","rejection_reason"]),(45,590,330,"evaluation_datasets",["PK id","name · description · version","created_at · updated_at"]),(450,590,350,"evaluation_cases",["PK id","FK dataset_id → datasets.id","question · expected_answer","should_answer · expected sources JSON","locator · tags · notes · enabled"]),(875,590,350,"evaluation_runs",["PK id","FK dataset_id → datasets.id","dataset_version · parent_run_id","config_snapshot · case_ids JSON","status · progress · cancel_requested"]),(1270,590,290,"evaluation_results",["PK id","FK run_id → runs.id","FK case_id → cases.id","FK request_id → request_logs.id","answer/sources/metrics JSON","manual review fields"])]
    for x,y,w,t,f in specs:
        s,h=table(x,y,w,t,f,"#18795b");b.append(s)
    b += [edge("M395 225 H455","1 : 1",410,210),edge("M830 225 H915","1 : N",850,210),edge("M210 400 V585","1 : N datasets→cases",225,490),edge("M385 700 H445","1 : N",400,685),edge("M385 760 H760 V805 H1040 V850","1 : N runs",400,745),edge("M1225 720 H1265","1 : N",1235,705),edge("M800 720 H850 V850 H1265","1 : N cases→results",815,705),edge("M1420 585 V400 H220 V325","N : 1 request_id",1435,490)]
    render("database-diagnostics-evaluation","SQLite — diagnostics и evaluation","".join(b))

core();evaluation();print("Generated database-core and database-diagnostics-evaluation")
