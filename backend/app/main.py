from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .documents.api import router as documents_router
from .conversations.api import router as conversations_router
from .diagnostics.api import router as diagnostics_router
from .evaluation.api import router as evaluation_router
from .settings.api import router as settings_router
from .core.config import AppConfig, DEFAULT_SETTINGS
from .settings.repository import SettingsRepository
from .documents.repository import DocumentsRepository
from .conversations.repository import ConversationsRepository
from .diagnostics.repository import DiagnosticsRepository
from .evaluation.repository import EvaluationRepository
from .core.database import Database
from .documents import DocumentService
from .evaluation import EvaluationService
from .rag import RagService


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    app.state.document_service.shutdown()
    app.state.evaluation_service.shutdown()


def create_app(config: AppConfig | None = None) -> FastAPI:
    config = config or AppConfig.from_env()
    config.data_dir.mkdir(parents=True, exist_ok=True)
    config.uploads_dir.mkdir(parents=True, exist_ok=True)
    database = Database(config.data_dir, config.database_url)
    settings = SettingsRepository(database)
    settings.ensure_defaults()
    evaluation = EvaluationRepository(database)
    evaluation.mark_interrupted()
    app = FastAPI(title="Knowledge Assistant", version="0.4.0", lifespan=lifespan)
    app.state.config = config
    app.state.database = database
    app.state.settings = settings
    app.state.documents = DocumentsRepository(database)
    app.state.conversations = ConversationsRepository(database)
    app.state.diagnostics = DiagnosticsRepository(database)
    app.state.evaluation = evaluation
    app.state.document_service = DocumentService(database, config)
    app.state.rag_service = RagService(database)
    app.state.evaluation_service = EvaluationService(database, app.state.rag_service)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.allowed_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    app.include_router(documents_router, prefix="/api")
    app.include_router(conversations_router, prefix="/api")
    app.include_router(settings_router, prefix="/api")
    app.include_router(diagnostics_router, prefix="/api")
    app.include_router(evaluation_router, prefix="/api")

    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if (frontend_dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        index = frontend_dist / "index.html"
        if not index.exists():
            raise HTTPException(404, "Соберите frontend командой npm run build")
        requested = (frontend_dist / path).resolve()
        if path and frontend_dist.resolve() in requested.parents and requested.is_file():
            return FileResponse(requested)
        return FileResponse(index)

    return app


app = create_app()
