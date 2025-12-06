from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..models.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationCreateResponse,
    ConversationDeleteResponse,
    ConversationDetail,
    ConversationSummary,
)
from ..services.conversation_service import ConversationService
from ..services.file_service import FileService
from ..services.llm_service import LLMService

router = APIRouter(prefix="/api", tags=["chat"])


def get_convo_service(request: Request) -> ConversationService:
    return request.app.state.conversation_service


def get_llm_service(request: Request) -> LLMService:
    return request.app.state.llm_service


def get_file_service(request: Request) -> FileService:
    return request.app.state.file_service


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    llm: LLMService = Depends(get_llm_service),
    files: FileService = Depends(get_file_service),
) -> ChatResponse:
    file_ids = _resolve_file_ids(payload, files)
    return await llm.answer(payload.conversation_id, payload.message, file_ids)


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    llm: LLMService = Depends(get_llm_service),
    files: FileService = Depends(get_file_service),
):
    file_ids = _resolve_file_ids(payload, files)
    convo_id, stream = await llm.stream_answer(payload.conversation_id, payload.message, file_ids)
    async def sse_events():
        meta = json.dumps({"conversation_id": convo_id})
        yield f"event:meta\ndata:{meta}\n\n"
        async for chunk in stream:
            if chunk:
                yield f"event:token\ndata:{json.dumps({'delta': chunk})}\n\n"
        yield f"event:done\ndata:{meta}\n\n"

    return StreamingResponse(sse_events(), media_type="text/event-stream")


def _resolve_file_ids(payload: ChatRequest, files: FileService) -> list[str]:
    file_ids = payload.file_ids or []
    if not file_ids:
        return []
    if not payload.conversation_id:
        raise HTTPException(status_code=400, detail="使用文件时必须提供 conversation_id")
    try:
        return files.ensure_conversation_scope(payload.conversation_id, file_ids)
    except ValueError as exc:  # pragma: no cover - thin wrapper
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/conversations", response_model=ConversationCreateResponse)
def create_conversation(service: ConversationService = Depends(get_convo_service)) -> ConversationCreateResponse:
    convo_id = service.create_conversation()
    return ConversationCreateResponse(conversation_id=convo_id)


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(service: ConversationService = Depends(get_convo_service)) -> list[ConversationSummary]:
    return service.list_conversations()


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def conversation_detail(
    conversation_id: str,
    service: ConversationService = Depends(get_convo_service),
) -> ConversationDetail:
    convo = service.get_conversation(conversation_id)
    if not convo:
        raise HTTPException(status_code=404, detail="conversation not found")
    return convo


@router.delete("/conversations/{conversation_id}", response_model=ConversationDeleteResponse)
def delete_conversation(
    conversation_id: str,
    service: ConversationService = Depends(get_convo_service),
) -> ConversationDeleteResponse:
    deleted = service.delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="conversation not found")
    return ConversationDeleteResponse(conversation_id=conversation_id, deleted=True)


__all__ = ["router"]
