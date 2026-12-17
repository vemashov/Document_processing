from __future__ import annotations

import json

from fastapi import APIRouter, Query, Request


router = APIRouter(prefix="/diagnostics", tags=["diagnostics"])


@router.get("")
def diagnostics(request: Request) -> list[dict]:
    rows = request.app.state.diagnostics.latest()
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
    rows = request.app.state.diagnostics.list_requests({
        "status": status,
        "source": source,
        "document_id": document_id,
        "rewrite_warning": rewrite_warning,
        "citation_warning": citation_warning,
        "date_from": date_from,
        "date_to": date_to,
    })
    return [dict(row) for row in rows]


@router.get("/requests/{request_id}")
def request_detail(request_id: str, request: Request) -> dict:
    diagnostics = request.app.state.diagnostics
    log = diagnostics.get_log(request_id)
    if log is None:
        from fastapi import HTTPException
        raise HTTPException(404, "Диагностика запроса не найдена")
    audit = diagnostics.get_audit(request_id)
    candidates = diagnostics.get_candidates(request_id)
    result = {"log": dict(log), "audit": dict(audit) if audit else None, "candidates": [dict(row) for row in candidates]}
    if audit:
        for key in ("history_json", "rewrite_warnings", "config_snapshot", "context_excluded", "raw_citations", "valid_citations", "removed_citations"):
            try:
                if isinstance(result["audit"][key], str):
                    result["audit"][key] = json.loads(result["audit"][key])
            except (TypeError, json.JSONDecodeError):
                pass
    return result
