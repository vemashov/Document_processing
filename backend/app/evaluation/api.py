from __future__ import annotations

import csv
import io
import json
from typing import Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .service import result_dict
from .metrics import compare_runs
from ..shared.utils import new_id, parse_json_list


router = APIRouter(prefix="/evaluation", tags=["evaluation"])
TAGS = {"direct", "paraphrase", "exact_reference", "multi_chunk", "no_answer", "conflict", "version", "injection", "russian", "english"}


class DatasetPayload(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)


class CasePayload(BaseModel):
    question: str = Field(min_length=1, max_length=12000)
    expected_answer: str = Field(default="", max_length=30000)
    should_answer: bool
    expected_document_ids: list[str] = Field(default_factory=list)
    expected_chunk_ids: list[str] = Field(default_factory=list)
    expected_pages: list[int] = Field(default_factory=list)
    expected_source_locator: str | None = None
    tags: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=10000)
    enabled: bool = True


class RunPayload(BaseModel):
    dataset_id: str
    confirmed: bool


class ReviewPayload(BaseModel):
    source_quality: Literal["correct", "partial", "incorrect", "not_applicable"] | None = None
    answer_quality: Literal["correct", "partial", "incorrect", "not_applicable"] | None = None
    groundedness: Literal["correct", "partial", "unsupported", "not_applicable"] | None = None
    review_comment: str = Field(default="", max_length=10000)
    reviewed: bool


def case_dict(row: Any) -> dict:
    result = dict(row)
    for key in ("expected_document_ids", "expected_chunk_ids", "expected_pages", "tags"):
        result[key] = parse_json_list(result[key])
    result["enabled"] = bool(result["enabled"])
    result["should_answer"] = bool(result["should_answer"])
    return result


def dataset_detail(repository: Any, dataset_id: str) -> dict:
    dataset = repository.get_dataset(dataset_id)
    if dataset is None:
        raise HTTPException(404, "Набор не найден")
    cases = repository.get_cases(dataset_id)
    return {**dict(dataset), "cases": [case_dict(row) for row in cases]}


def touch_dataset(repository: Any, dataset_id: str) -> None:
    repository.touch_dataset(dataset_id)


def insert_case(repository: Any, dataset_id: str, data: dict, position: int) -> str:
    case_id = new_id()
    repository.insert_case(case_id, dataset_id, data, position)
    return case_id


@router.get("/datasets")
def datasets(request: Request) -> list[dict]:
    rows = request.app.state.evaluation.datasets()
    return [dict(row) for row in rows]


@router.post("/datasets", status_code=201)
def create_dataset(payload: DatasetPayload, request: Request) -> dict:
    dataset_id = new_id()
    request.app.state.evaluation.create_dataset(dataset_id, payload.name, payload.description)
    return dataset_detail(request.app.state.evaluation, dataset_id)


@router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: str, request: Request) -> dict:
    return dataset_detail(request.app.state.evaluation, dataset_id)


@router.patch("/datasets/{dataset_id}")
def update_dataset(dataset_id: str, payload: DatasetPayload, request: Request) -> dict:
    request.app.state.evaluation.update_dataset(dataset_id, payload.name, payload.description)
    return dataset_detail(request.app.state.evaluation, dataset_id)


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: str, request: Request) -> None:
    request.app.state.evaluation.delete_dataset(dataset_id)


@router.post("/datasets/{dataset_id}/duplicate", status_code=201)
def duplicate_dataset(dataset_id: str, request: Request) -> dict:
    source = dataset_detail(request.app.state.evaluation, dataset_id)
    created = create_dataset(DatasetPayload(name=source["name"] + " — копия", description=source["description"]), request)
    for position, case in enumerate(source["cases"]):
        insert_case(request.app.state.evaluation, created["id"], case, position)
    return dataset_detail(request.app.state.evaluation, created["id"])


@router.post("/datasets/{dataset_id}/cases", status_code=201)
def add_case(dataset_id: str, payload: CasePayload, request: Request) -> dict:
    database = request.app.state.evaluation
    dataset_detail(database, dataset_id)
    if any(tag not in TAGS for tag in payload.tags):
        raise HTTPException(422, "Неизвестный тег")
    position = database.next_position(dataset_id)
    case_id = insert_case(database, dataset_id, payload.model_dump(), position)
    touch_dataset(database, dataset_id)
    return case_dict(database.get_case(case_id))


@router.patch("/cases/{case_id}")
def update_case(case_id: str, payload: CasePayload, request: Request) -> dict:
    database = request.app.state.evaluation
    row = database.get_case(case_id)
    if row is None:
        raise HTTPException(404, "Вопрос не найден")
    data = payload.model_dump()
    database.update_case(case_id, data)
    touch_dataset(database, row["dataset_id"])
    return case_dict(database.get_case(case_id))


@router.delete("/cases/{case_id}", status_code=204)
def delete_case(case_id: str, request: Request) -> None:
    database = request.app.state.evaluation
    row = database.get_case(case_id)
    if row:
        touch_dataset(database, row["dataset_id"])
        database.delete_case(case_id)


@router.post("/datasets/{dataset_id}/import")
async def import_dataset(dataset_id: str, request: Request, file: UploadFile = File(...), allow_partial: bool = Form(False)) -> dict:
    database = request.app.state.evaluation
    dataset_detail(database, dataset_id)
    try:
        text = (await file.read()).decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise HTTPException(422, "Файл должен быть в UTF-8") from error
    errors, items = [], []
    try:
        if file.filename.lower().endswith(".csv"):
            raw_items = list(csv.DictReader(io.StringIO(text)))
        else:
            parsed = json.loads(text)
            raw_items = parsed if isinstance(parsed, list) else parsed.get("cases", [])
    except (json.JSONDecodeError, csv.Error) as error:
        raise HTTPException(422, f"Некорректный JSON/CSV: {error}") from error
    seen = set()
    for index, raw in enumerate(raw_items, start=1):
        try:
            for key in ("expected_document_ids", "expected_chunk_ids", "expected_pages", "tags"):
                if isinstance(raw.get(key), str):
                    raw[key] = json.loads(raw[key]) if raw[key].strip().startswith("[") else [v.strip() for v in raw[key].split(",") if v.strip()]
            if isinstance(raw.get("should_answer"), str):
                if raw["should_answer"].lower() not in {"true", "false", "1", "0"}:
                    raise ValueError("should_answer должен быть boolean")
                raw["should_answer"] = raw["should_answer"].lower() in {"true", "1"}
            data = CasePayload(**raw).model_dump()
            if data["question"] in seen:
                raise ValueError("Дубликат вопроса в файле")
            seen.add(data["question"])
            if database.duplicate_question(dataset_id, data["question"]):
                raise ValueError("Дубликат вопроса в наборе")
            missing = set(data["expected_document_ids"]) - request.app.state.documents.existing_ids(data["expected_document_ids"])
            if missing:
                raise ValueError("Документы не найдены: " + ", ".join(missing))
            if any(tag not in TAGS for tag in data["tags"]):
                raise ValueError("Неизвестный тег")
            items.append(data)
        except Exception as error:
            errors.append({"row": index, "error": str(error)})
    if errors and not allow_partial:
        raise HTTPException(422, detail={"errors": errors, "valid_count": len(items), "requires_partial_confirmation": bool(items)})
    position = database.next_position(dataset_id)
    for item in items:
        insert_case(database, dataset_id, item, position)
        position += 1
    if items:
        touch_dataset(database, dataset_id)
    return {"imported": len(items), "errors": errors, "partial": bool(errors and items)}


@router.get("/datasets/{dataset_id}/export")
def export_dataset(dataset_id: str, request: Request, format: Literal["json", "csv"] = "json") -> Response:
    data = dataset_detail(request.app.state.evaluation, dataset_id)
    if format == "json":
        return Response(json.dumps(data, ensure_ascii=False, indent=2), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="dataset-{dataset_id}.json"'})
    output = io.StringIO()
    fields = ["question", "expected_answer", "should_answer", "expected_document_ids", "expected_chunk_ids", "expected_pages", "expected_source_locator", "tags", "notes", "enabled"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for case in data["cases"]:
        writer.writerow({key: json.dumps(case[key], ensure_ascii=False) if isinstance(case[key], (list, dict)) else case[key] for key in fields})
    return Response("\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="dataset-{dataset_id}.csv"'})


@router.get("/templates/{format}")
def template(format: Literal["json", "csv"]) -> Response:
    case = {"question": "Ваш вопрос", "expected_answer": "Проверенный человеком эталон", "should_answer": True, "expected_document_ids": [], "expected_chunk_ids": [], "expected_pages": [], "expected_source_locator": None, "tags": ["direct"], "notes": "", "enabled": True}
    if format == "json":
        return Response(json.dumps([case], ensure_ascii=False, indent=2), media_type="application/json")
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(case))
    writer.writeheader()
    writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, list) else value for key, value in case.items()})
    return Response("\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8")


@router.post("/runs", status_code=201)
def start_run(payload: RunPayload, request: Request) -> dict:
    if not payload.confirmed:
        raise HTTPException(400, "Подтвердите возможные платные вызовы LLM")
    try:
        run_id = request.app.state.evaluation_service.create_run(payload.dataset_id)
    except KeyError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return request.app.state.evaluation_service.run_detail(run_id)


@router.get("/runs")
def runs(request: Request) -> list[dict]:
    rows = request.app.state.evaluation.runs()
    return [dict(row) for row in rows]


@router.get("/runs/{run_id}")
def run_detail(run_id: str, request: Request) -> dict:
    try:
        return request.app.state.evaluation_service.run_detail(run_id)
    except KeyError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: str, request: Request) -> dict:
    request.app.state.evaluation.cancel(run_id)
    return {"cancel_requested": True}


@router.post("/runs/{run_id}/retry-errors", status_code=201)
def retry_errors(run_id: str, request: Request) -> dict:
    database = request.app.state.evaluation
    run = database.get_run(run_id)
    if run is None:
        raise HTTPException(404, "Запуск не найден")
    case_ids = database.error_case_ids(run_id)
    if not case_ids:
        raise HTTPException(422, "Нет ошибочных вопросов")
    new_id_value = request.app.state.evaluation_service.create_run(run["dataset_id"], case_ids, run_id)
    return request.app.state.evaluation_service.run_detail(new_id_value)


@router.patch("/results/{result_id}/review")
def review_result(result_id: str, payload: ReviewPayload, request: Request) -> dict:
    database = request.app.state.evaluation
    database.review(result_id, payload.model_dump())
    row = database.get_result(result_id)
    if row is None:
        raise HTTPException(404, "Результат не найден")
    return result_dict(row)


@router.get("/compare")
def compare(request: Request, left: str = Query(...), right: str = Query(...)) -> dict:
    service = request.app.state.evaluation_service
    try:
        a, b = service.run_detail(left), service.run_detail(right)
    except KeyError as error:
        raise HTTPException(404, str(error)) from error
    if a["run"]["dataset_id"] != b["run"]["dataset_id"]:
        raise HTTPException(422, "Сравнивать можно запуски одного набора")
    return compare_runs(a["run"], b["run"], a["results"], b["results"])


@router.get("/runs/{run_id}/export")
def export_run(run_id: str, request: Request, format: Literal["json", "csv"] = "json") -> Response:
    try:
        data = request.app.state.evaluation_service.export(run_id)
    except KeyError as error:
        raise HTTPException(404, str(error)) from error
    if format == "json":
        return Response(json.dumps(data, ensure_ascii=False, indent=2), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="evaluation-{run_id}.json"'})
    output = io.StringIO()
    fields = ["case_id", "question", "status", "answer", "sources", "metrics", "source_quality", "answer_quality", "groundedness", "reviewed", "review_comment", "error", "total_ms", "prompt_tokens", "completion_tokens", "cost"]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for result in data["results"]:
        writer.writerow({key: json.dumps(result.get(key), ensure_ascii=False) if isinstance(result.get(key), (list, dict)) else result.get(key) for key in fields})
    return Response("\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="evaluation-{run_id}.csv"'})
