from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

if __package__ in {None, ""}:
    current_path = Path(__file__).resolve()
    project_root = current_path.parents[2]
    project_root_str = str(project_root)
    if project_root_str not in sys.path:
        sys.path.insert(0, project_root_str)
    __package__ = "backend.app"

from .config import get_config
from .models.schemas import HealthResponse
from .routers import chat as chat_router
from .routers import files as files_router
from .services.conversation_service import ConversationService
from .services.file_service import FileService
from .services.llm_service import LLMService
from .services.rag_service import RagService


def create_app() -> FastAPI:
    config = get_config()
    base_dir = Path(__file__).resolve().parent
    data_dir = base_dir / "data"
    uploads_dir = data_dir / "uploads"
    chunks_dir = data_dir / "chunks"

    rag_service = RagService(config.rag)
    convo_service = ConversationService(data_dir)
    file_service = FileService(uploads_dir, chunks_dir, rag_service)
    llm_service = LLMService(config, convo_service, rag_service)

    app = FastAPI(title="LLM Chat", version="0.1.0")

    app.state.config = config
    app.state.rag_service = rag_service
    app.state.conversation_service = convo_service
    app.state.file_service = file_service
    app.state.llm_service = llm_service

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(chat_router.router)
    app.include_router(files_router.router)

    @app.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return HealthResponse()

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
