from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from ..models.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationCreateResponse,
    ConversationDeleteResponse,
    ConversationDetail,
    ConversationSummary,
)
from ..services.conversation_service import ConversationService
from ..services.llm_service import LLMService

router = APIRouter(prefix="/api", tags=["chat"])


def get_convo_service(request: Request) -> ConversationService:
    return request.app.state.conversation_service


def get_llm_service(request: Request) -> LLMService:
    return request.app.state.llm_service


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, llm: LLMService = Depends(get_llm_service)) -> ChatResponse:
    return await llm.answer(payload.conversation_id, payload.message, payload.file_ids)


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
