from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class Message(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ConversationSummary(BaseModel):
    id: str
    title: str
    last_message_at: Optional[datetime]


class ConversationDetail(ConversationSummary):
    messages: List[Message] = Field(default_factory=list)


class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str
    file_ids: List[str] = Field(default_factory=list)


class ChatResponse(BaseModel):
    conversation_id: str
    answer: str
    references: List[str] = Field(default_factory=list)


class ConversationCreateResponse(BaseModel):
    conversation_id: str


class ConversationDeleteResponse(BaseModel):
    conversation_id: str
    deleted: bool


class FileInitRequest(BaseModel):
    conversation_id: str
    file_name: str
    file_size: int
    mime_type: Optional[str] = None


class FileInitResponse(BaseModel):
    file_id: str


class FileChunkUploadRequest(BaseModel):
    file_id: str
    chunk_index: int
    total_chunks: int
    chunk_data: str


class FileCompleteRequest(BaseModel):
    file_id: str


class FileStatusResponse(BaseModel):
    file_id: str
    uploaded_chunks: List[int]
    total_chunks: int
    status: Literal["pending", "uploading", "ready", "failed"]


class FileDeleteResponse(BaseModel):
    file_id: str
    deleted: bool


class HealthResponse(BaseModel):
    status: str = "ok"


__all__ = [name for name in globals().keys() if name[0].isupper()]
