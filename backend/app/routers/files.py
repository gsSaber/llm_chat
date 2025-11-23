from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from ..models.schemas import (
    FileChunkUploadRequest,
    FileCompleteRequest,
    FileDeleteResponse,
    FileInitRequest,
    FileInitResponse,
    FileStatusResponse,
)
from ..services.file_service import FileService

router = APIRouter(prefix="/api/files", tags=["files"])


def get_file_service(request: Request) -> FileService:
    return request.app.state.file_service


@router.post("/init", response_model=FileInitResponse)
def init_file(payload: FileInitRequest, service: FileService = Depends(get_file_service)) -> FileInitResponse:
    try:
        file_id = service.init_upload(payload.conversation_id, payload.file_name, payload.file_size, payload.mime_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return FileInitResponse(file_id=file_id)


@router.post("/upload_chunk", response_model=FileStatusResponse)
def upload_chunk(payload: FileChunkUploadRequest, service: FileService = Depends(get_file_service)) -> FileStatusResponse:
    service.upload_chunk(payload.file_id, payload.chunk_index, payload.total_chunks, payload.chunk_data)
    status = service.status(payload.file_id)
    return FileStatusResponse(
        file_id=payload.file_id,
        uploaded_chunks=status.get("uploaded_chunks", []),
        total_chunks=status.get("total_chunks", 0),
        status=status.get("status", "pending"),
    )


@router.post("/complete", response_model=FileStatusResponse)
def complete(payload: FileCompleteRequest, service: FileService = Depends(get_file_service)) -> FileStatusResponse:
    try:
        service.complete_upload(payload.file_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    status = service.status(payload.file_id)
    return FileStatusResponse(
        file_id=payload.file_id,
        uploaded_chunks=status.get("uploaded_chunks", []),
        total_chunks=status.get("total_chunks", 0),
        status=status.get("status", "ready"),
    )


@router.get("/status/{file_id}", response_model=FileStatusResponse)
def file_status(file_id: str, service: FileService = Depends(get_file_service)) -> FileStatusResponse:
    try:
        status = service.status(file_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileStatusResponse(
        file_id=file_id,
        uploaded_chunks=status.get("uploaded_chunks", []),
        total_chunks=status.get("total_chunks", 0),
        status=status.get("status", "pending"),
    )


@router.delete("/{file_id}", response_model=FileDeleteResponse)
def delete_file(file_id: str, service: FileService = Depends(get_file_service)) -> FileDeleteResponse:
    deleted = service.delete(file_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="file not found")
    return FileDeleteResponse(file_id=file_id, deleted=True)


__all__ = ["router"]
