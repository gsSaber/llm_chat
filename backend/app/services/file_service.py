from __future__ import annotations

import base64
import json
from pathlib import Path
from threading import Lock
from typing import Dict, Iterable
from uuid import uuid4

from .rag_service import RagService


class FileService:
    def __init__(self, upload_dir: Path, chunk_dir: Path, rag_service: RagService):
        self._upload_dir = upload_dir
        self._chunk_dir = chunk_dir
        self._rag = rag_service
        self._upload_dir.mkdir(parents=True, exist_ok=True)
        self._chunk_dir.mkdir(parents=True, exist_ok=True)
        self._meta_path = self._upload_dir / "meta.json"
        if not self._meta_path.exists():
            self._meta_path.write_text(json.dumps({}))
        self._lock = Lock()

    def _read_meta(self) -> Dict[str, dict]:
        try:
            return json.loads(self._meta_path.read_text())
        except json.JSONDecodeError:
            return {}

    def _write_meta(self, payload: Dict[str, dict]) -> None:
        self._meta_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))

    def init_upload(self, conversation_id: str, file_name: str, file_size: int, mime_type: str | None) -> str:
        if not conversation_id:
            raise ValueError("conversation_id is required")
        file_id = uuid4().hex
        with self._lock:
            meta = self._read_meta()
            meta[file_id] = {
                "conversation_id": conversation_id,
                "file_name": file_name,
                "file_size": file_size,
                "mime_type": mime_type,
                "uploaded_chunks": [],
                "total_chunks": 0,
                "status": "pending",
                "path": None,
            }
            self._write_meta(meta)
        return file_id

    def upload_chunk(self, file_id: str, chunk_index: int, total_chunks: int, chunk_data: str) -> None:
        chunk_bytes = base64.b64decode(chunk_data)
        with self._lock:
            meta = self._read_meta()
            record = meta.get(file_id)
            if not record:
                raise ValueError("unknown file")
            record["total_chunks"] = total_chunks
            record["status"] = "uploading"
            folder = self._chunk_dir / file_id
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{chunk_index}.part").write_bytes(chunk_bytes)
            uploaded = set(record.get("uploaded_chunks", []))
            uploaded.add(chunk_index)
            record["uploaded_chunks"] = sorted(uploaded)
            self._write_meta(meta)

    def complete_upload(self, file_id: str) -> Path:
        with self._lock:
            meta = self._read_meta()
            record = meta.get(file_id)
            if not record:
                raise ValueError("unknown file")
            total = record.get("total_chunks") or 0
            uploaded = record.get("uploaded_chunks", [])
            if total == 0 or len(uploaded) != total:
                raise ValueError("chunks missing")
            folder = self._chunk_dir / file_id
            final_path = self._upload_dir / f"{file_id}__{record['file_name']}"
            with final_path.open("wb") as dst:
                for idx in range(total):
                    dst.write((folder / f"{idx}.part").read_bytes())
            record["status"] = "ready"
            record["path"] = str(final_path)
            self._write_meta(meta)
        self._rag.ingest_file(file_id, final_path)
        return final_path

    def status(self, file_id: str) -> dict:
        meta = self._read_meta()
        record = meta.get(file_id)
        if not record:
            raise ValueError("unknown file")
        return record

    def delete(self, file_id: str) -> bool:
        with self._lock:
            meta = self._read_meta()
            record = meta.pop(file_id, None)
            self._write_meta(meta)
        if not record:
            return False
        if record.get("path"):
            Path(record["path"]).unlink(missing_ok=True)
        folder = self._chunk_dir / file_id
        if folder.exists():
            for part in folder.glob("*.part"):
                part.unlink(missing_ok=True)
            folder.rmdir()
        self._rag.drop_file(file_id)
        return True

    def ensure_conversation_scope(self, conversation_id: str, file_ids: Iterable[str]) -> list[str]:
        if not conversation_id:
            raise ValueError("conversation_id is required when using files")
        meta = self._read_meta()
        allowed: list[str] = []
        for fid in file_ids:
            record = meta.get(fid)
            if not record:
                raise ValueError(f"文件 {fid} 不存在")
            if record.get("conversation_id") != conversation_id:
                raise ValueError("文件不属于当前对话")
            if record.get("status") != "ready":
                raise ValueError("文件尚未就绪")
            allowed.append(fid)
        return allowed


__all__ = ["FileService"]
