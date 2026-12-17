from __future__ import annotations

from pathlib import Path
from html import escape
import pymupdf

OUT = Path(__file__).parent


def table(x, y, w, title, fields, color):
    height = 48 + len(fields) * 30 + 12
    parts = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{height}" rx="12" fill="#ffffff" stroke="#d4d9e2" stroke-width="1.5"/>',
        f'<path d="M{x} {y+44} V{y+12} Q{x} {y} {x+12} {y} H{x+w-12} Q{x+w} {y} {x+w} {y+12} V{y+44} Z" fill="{color}"/>',
        f'<text x="{x+18}" y="{y+28}" font-family="Segoe UI,sans-serif" font-size="16" font-weight="600" fill="#ffffff">{escape(title)}</text>',
    ]
    for i, field in enumerate(fields):
        fy = y + 48 + i * 30
        if i % 2:
            parts.append(f'<rect x="{x+1}" y="{fy}" width="{w-2}" height="30" fill="#f8f9fb"/>')
        is_key = field.startswith(("PK ", "FK ", "PK/FK "))
        parts.append(f'<text x="{x+18}" y="{fy+20}" font-family="Consolas,monospace" font-size="13" font-weight="{700 if is_key else 400}" fill="{color if is_key else "#3f4652"}">{escape(field)}</text>')
    return "".join(parts), height


def line(path, label=None, lx=0, ly=0, dashed=False):
    dash = ' stroke-dasharray="7 5"' if dashed else ''
    result = f'<path d="{path}" fill="none" stroke="#7b8494" stroke-width="2"{dash} marker-end="url(#arrow)"/>'
    if label:
        result += f'<rect x="{lx-23}" y="{ly-15}" width="46" height="23" rx="11" fill="#ffffff" stroke="#d4d9e2"/><text x="{lx}" y="{ly+2}" text-anchor="middle" font-family="Segoe UI,sans-serif" font-size="12" fill="#596273">{escape(label)}</text>'
    return result


def render(name, title, subtitle, width, height, body):
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"><defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#7b8494"/></marker></defs><rect width="{width}" height="{height}" fill="#fafbfc"/><text x="55" y="55" font-family="Segoe UI,sans-serif" font-size="30" font-weight="700" fill="#20242c">{escape(title)}</text><text x="55" y="84" font-family="Segoe UI,sans-serif" font-size="14" fill="#697180">{escape(subtitle)}</text>{body}</svg>'''
    path = OUT / f"{name}.svg"
    path.write_text(svg, encoding="utf-8")
    doc = pymupdf.open(path)
    doc[0].get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False).save(OUT / f"{name}.png")


def core():
    b = []
    b.append(table(60, 140, 450, "documents", ["PK id", "family_id · name · format · sha256", "version · status · active", "pending_activation · replace_id", "extracted_text · embedding_signature", "chunk_size · chunk_overlap · chunk_count", "created_at · updated_at · processed_at"], "#635bdf")[0])
    b.append(table(750, 140, 450, "chunks", ["PK id", "FK document_id → documents.id", "position · page · heading", "text · start_char · end_char", "embedding_vector vector(384) NOT NULL", "dimensions INTEGER CHECK = 384", "UNIQUE(document_id, position)"], "#635bdf")[0])
    b.append(table(1400, 140, 340, "app_settings", ["PK id = 1", "values_json JSONB", "settings_version = 2", "UI overrides defaults"], "#697180")[0])
    b.append(table(60, 570, 450, "conversations", ["PK id", "title · document_ids JSONB", "is_evaluation BOOLEAN", "created_at · updated_at TIMESTAMPTZ"], "#635bdf")[0])
    b.append(table(750, 570, 450, "messages", ["PK id", "FK conversation_id → conversations.id", "role · content · sources JSONB", "status · error · standalone_question", "created_at"], "#635bdf")[0])
    b.append(table(1400, 570, 340, "feedback", ["PK/FK message_id → messages.id", "rating · reasons JSONB", "comment · question", "source_ids JSONB", "created_at · updated_at"], "#635bdf")[0])
    b.append(table(750, 940, 450, "request_logs", ["PK id = request_id", "conversation_id · message_id (logical)", "source_type · question_preview", "retrieval / generation / total ms", "found/used chunks · models/tokens/cost", "status · error · warnings"], "#18795b")[0])
    b += [
        line("M510 270 H745", "1 : N", 628, 250),
        line("M510 665 H745", "1 : N", 628, 645),
        line("M1200 665 H1395", "1 : 1", 1298, 645),
        line("M285 750 V1045 H745", "1 : N", 515, 1025),
        line("M975 750 V935", "1 : N", 1030, 865),
    ]
    b.append('<text x="60" y="1190" font-family="Segoe UI,sans-serif" font-size="13" fill="#697180">ON DELETE CASCADE: documents → chunks; conversations → messages; messages → feedback. request_logs хранит логические связи без обязательного FK.</text>')
    render("database-core", "PostgreSQL + pgvector — основной RAG и история", "PK/FK выделены цветом. Нативные JSONB/BOOLEAN/TIMESTAMPTZ; embeddings — только vector(384) NOT NULL.", 1800, 1230, "".join(b))


def diagnostics():
    b = []
    b.append('<text x="55" y="120" font-family="Segoe UI,sans-serif" font-size="18" font-weight="600" fill="#303746">Retrieval audit — один production запрос</text>')
    b.append(table(55, 150, 430, "request_logs", ["PK id = request_id", "source_type chat / evaluation", "question_preview · status", "timings · tokens · cost"], "#18795b")[0])
    b.append(table(600, 150, 520, "retrieval_audits", ["PK/FK request_id → request_logs.id", "original_question · history JSONB", "standalone_query · rewrite diagnostics", "config_snapshot JSON · prompt hash", "raw/final answer · citations JSONB", "outcome · insufficient/error · llm_called"], "#18795b")[0])
    b.append(table(1240, 150, 500, "retrieval_candidates", ["PK id", "FK audit_id → retrieval_audits.request_id", "chunk/document IDs · page/heading", "raw_score · original_rank · preview", "threshold/dedup/top_k/context/cited", "rejection_reason"], "#18795b")[0])
    b += [line("M485 255 H595", "1 : 1", 540, 235), line("M1120 255 H1235", "1 : N", 1178, 235)]
    b.append('<text x="55" y="535" font-family="Segoe UI,sans-serif" font-size="18" font-weight="600" fill="#303746">Evaluation — исторические запуски и ручная проверка</text>')
    b.append(table(55, 570, 350, "evaluation_datasets", ["PK id", "name · description · version", "created_at · updated_at"], "#635bdf")[0])
    b.append(table(500, 570, 410, "evaluation_cases", ["PK id", "FK dataset_id → evaluation_datasets.id", "question · expected_answer", "should_answer · expected sources JSONB", "locator · tags · notes · enabled"], "#635bdf")[0])
    b.append(table(1005, 570, 370, "evaluation_runs", ["PK id", "FK dataset_id → evaluation_datasets.id", "dataset_version · parent_run_id", "config_snapshot · case_ids JSONB", "status · progress · cancel_requested"], "#635bdf")[0])
    b.append(table(1470, 570, 285, "evaluation_results", ["PK id", "FK run_id → evaluation_runs.id", "FK case_id → evaluation_cases.id", "FK request_id → request_logs.id", "answer/sources/metrics JSONB", "manual review fields"], "#635bdf")[0])
    b += [
        line("M405 675 H495", "1 : N", 450, 655),
        line("M1375 675 H1465", "1 : N", 1420, 655),
        line("M230 570 V510 H1190 V565", "1 : N runs", 710, 490),
        line("M705 750 V885 H1620 V760", "1 : N results", 1160, 865),
    ]
    b.append('<text x="55" y="970" font-family="Segoe UI,sans-serif" font-size="13" fill="#697180">evaluation_results.request_id связывает каждый case с request_logs и, далее, с retrieval_audits/candidates. Отдельная линия через схему не нужна.</text>')
    render("database-diagnostics-evaluation", "PostgreSQL + pgvector — diagnostics и evaluation", "Чистые ортогональные связи; audit и evaluation показаны как отдельные контуры.", 1800, 1030, "".join(b))


core(); diagnostics()
print("Regenerated clean ERD diagrams")
