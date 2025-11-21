from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Dict, List, Optional
from uuid import uuid4

from ..models.schemas import ConversationDetail, ConversationSummary, Message


class ConversationService:
    def __init__(self, storage_dir: Path):
        self._dir = storage_dir
        self._dir.mkdir(parents=True, exist_ok=True)
        self._path = self._dir / "conversations.json"
        if not self._path.exists():
            self._path.write_text(json.dumps({}))
        self._lock = Lock()

    def _read(self) -> Dict[str, dict]:
        try:
            return json.loads(self._path.read_text())
        except json.JSONDecodeError:
            return {}

    def _write(self, payload: Dict[str, dict]) -> None:
        self._path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))

    def create_conversation(self, title: str | None = None) -> str:
        convo_id = uuid4().hex
        now = datetime.utcnow().isoformat()
        with self._lock:
            data = self._read()
            data[convo_id] = {
                "id": convo_id,
                "title": title or "新的对话",
                "messages": [],
                "last_message_at": now,
            }
            self._write(data)
        return convo_id

    def list_conversations(self) -> List[ConversationSummary]:
        raw = self._read()
        summaries: List[ConversationSummary] = []
        for item in raw.values():
            last = item.get("last_message_at")
            summaries.append(
                ConversationSummary(
                    id=item["id"],
                    title=item.get("title", "对话"),
                    last_message_at=datetime.fromisoformat(last) if last else None,
                )
            )
        summaries.sort(key=lambda s: s.last_message_at or datetime.min, reverse=True)
        return summaries

    def get_conversation(self, convo_id: str) -> Optional[ConversationDetail]:
        raw = self._read()
        convo = raw.get(convo_id)
        if not convo:
            return None
        messages = [Message(**msg) for msg in convo.get("messages", [])]
        last = convo.get("last_message_at")
        return ConversationDetail(
            id=convo_id,
            title=convo.get("title", "对话"),
            last_message_at=datetime.fromisoformat(last) if last else None,
            messages=messages,
        )

    def append_message(self, convo_id: str, message: Message) -> None:
        with self._lock:
            data = self._read()
            convo = data.setdefault(
                convo_id,
                {"id": convo_id, "title": "新的对话", "messages": [], "last_message_at": None},
            )
            payload = message.model_dump()
            created_at = payload.get("created_at")
            if isinstance(created_at, datetime):
                payload["created_at"] = created_at.isoformat()
            convo.setdefault("messages", []).append(payload)
            convo["last_message_at"] = message.created_at.isoformat()
            self._write(data)

    def delete_conversation(self, convo_id: str) -> bool:
        with self._lock:
            data = self._read()
            removed = data.pop(convo_id, None)
            if removed is None:
                return False
            self._write(data)
            return True


__all__ = ["ConversationService"]
