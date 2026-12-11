from __future__ import annotations

import json

from fastapi import APIRouter, Query, Request


router = APIRouter(prefix="/diagnostics", tags=["diagnostics"])


@router.get("")
def diagnostics(request: Request) -> list[dict]:
    rows = request.app.state.database.fetch_all("SELECT * FROM request_logs ORDER BY started_at DESC LIMIT 100")
    return [dict(row) for row in rows]


@router.get("/requests")
def requests_list(
    request: Request,
    status: str | None = None,
    source: str | None = None,
    document_id: str | None = None,
    rewrite_warning: bool | None = None,
    citation_warning: bool | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list[dict]:
    clauses, params = ["1 = 1"], []
    if status:
        clauses.append("l.status = ?")
        params.append("insufficient" if status == "insufficient" else "done" if status == "answered" else status)
    if source:
        clauses.append("l.source_type = ?")
        params.append(source)
    if date_from:
        clauses.append("l.started_at >= ?")
        params.append(date_from)
    if date_to:
        clauses.append("l.started_at <= ?")
        params.append(date_to)
    if rewrite_warning is not None:
        clauses.append("l.rewrite_warning = ?")
        params.append(int(rewrite_warning))
    if citation_warning is not None:
        clauses.append("l.citation_warning = ?")
        params.append(int(citation_warning))
    if document_id:
        clauses.append("EXISTS (SELECT 1 FROM retrieval_candidates c WHERE c.audit_id = l.id AND c.document_id = ?)")
        params.append(document_id)
    rows = request.app.state.database.fetch_all(f"SELECT l.*, a.standalone_query, a.insufficient_reason FROM request_logs l LEFT JOIN retrieval_audits a ON a.request_id = l.id WHERE {' AND '.join(clauses)} ORDER BY l.started_at DESC LIMIT 200", tuple(params))
    return [dict(row) for row in rows]


@router.get("/requests/{request_id}")
def request_detail(request_id: str, request: Request) -> dict:
    database = request.app.state.database
    log = database.fetch_one("SELECT * FROM request_logs WHERE id = ?", (request_id,))
    if log is None:
        from fastapi import HTTPException
        raise HTTPException(404, "Диагностика запроса не найдена")
    audit = database.fetch_one("SELECT * FROM retrieval_audits WHERE request_id = ?", (request_id,))
    candidates = database.fetch_all("SELECT * FROM retrieval_candidates WHERE audit_id = ? ORDER BY original_rank LIMIT 20", (request_id,))
    result = {"log": dict(log), "audit": dict(audit) if audit else None, "candidates": [dict(row) for row in candidates]}
    if audit:
        for key in ("history_json", "rewrite_warnings", "config_snapshot", "context_excluded", "raw_citations", "valid_citations", "removed_citations"):
            try:
                result["audit"][key] = json.loads(result["audit"][key])
            except (TypeError, json.JSONDecodeError):
                pass
    return result
