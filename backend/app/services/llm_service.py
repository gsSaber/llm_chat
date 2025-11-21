from __future__ import annotations

import asyncio
from datetime import datetime
import logging
from typing import Iterable, Optional
from uuid import uuid4

import httpx

from ..config import AppConfig
from ..models.schemas import ChatResponse, Message
from .conversation_service import ConversationService
from .rag_service import RagService

try:
    from langchain_community.tools import DuckDuckGoSearchRun  # type: ignore
except Exception:  # pragma: no cover
    DuckDuckGoSearchRun = None  # type: ignore


logger = logging.getLogger(__name__)


class LLMService:
    def __init__(self, config: AppConfig, convo_service: ConversationService, rag_service: RagService) -> None:
        self._cfg = config
        self._convos = convo_service
        self._rag = rag_service

    async def answer(self, conversation_id: Optional[str], question: str, file_ids: Iterable[str]) -> ChatResponse:
        convo_id = conversation_id or self._convos.create_conversation()
        user_msg = Message(id=uuid4().hex, role="user", content=question)
        self._convos.append_message(convo_id, user_msg)

        rag_snippets = self._rag.query(question, scope_file_ids=file_ids, limit=3)
        rag_context = "\n\n".join(f"[片段{i+1}] {chunk}" for i, chunk in enumerate(rag_snippets))
        base_prompt = (
            "你是一位能够阅读用户上传资料并用中文回答的助手。"
            "若资料不足，应说明并尝试使用联网搜索补充。"
        )

        answer_text = await self._call_llm(
            f"{base_prompt}\n资料:\n{rag_context or '(无)'}\n问题:{question}"
        )

        if not answer_text and self._cfg.search.enabled:
            answer_text = await self._search_and_answer(question, rag_context, base_prompt)

        if not answer_text:
            answer_text = self._build_offline_answer(question, rag_snippets)

        final_answer = answer_text or "暂时无法回答，请稍后再试。"
        bot_msg = Message(id=uuid4().hex, role="assistant", content=final_answer, created_at=datetime.utcnow())
        self._convos.append_message(convo_id, bot_msg)
        return ChatResponse(conversation_id=convo_id, answer=final_answer, references=rag_snippets)

    async def _search_and_answer(self, question: str, rag_context: str, base_prompt: str) -> Optional[str]:
        if not self._cfg.search.enabled or DuckDuckGoSearchRun is None:
            return None

        def do_search() -> str:
            tool = DuckDuckGoSearchRun()
            return tool.run(question)

        try:
            notes = await asyncio.to_thread(do_search)
        except Exception as exc:  # pragma: no cover - best effort fall back
            logger.warning("Search provider failed: %s", exc)
            return None
        return await self._call_llm(
            f"{base_prompt}\n资料:\n{rag_context or '(无)'}\n联网搜索:\n{notes}\n问题:{question}"
        )

    async def _call_llm(self, content: str) -> Optional[str]:  # pragma: no cover
        headers = {"Authorization": f"Bearer {self._cfg.llm.api_key}"}
        payload = {
            "model": self._cfg.llm.model_name,
            "messages": [
                {"role": "system", "content": "你是专业中文助理"},
                {"role": "user", "content": content},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=self._cfg.llm.timeout) as client:
                endpoint = self._chat_endpoint()
                resp = await client.post(endpoint, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                return (data.get("choices") or [{}])[0].get("message", {}).get("content")
        except Exception:
            return None

    def _chat_endpoint(self) -> str:
        base = (self._cfg.llm.base_url or "").rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"

    def _build_offline_answer(self, question: str, snippets: list[str]) -> str:
        intro = "当前无法连接到模型接口，我根据可用资料生成了临时答复。"
        cleaned_snippets = []
        for idx, chunk in enumerate(snippets, start=1):
            normalized = " ".join(chunk.split())
            preview = normalized[:160]
            if len(normalized) > 160:
                preview += "…"
            cleaned_snippets.append(f"{idx}. {preview}")

        if cleaned_snippets:
            references = "\n".join(cleaned_snippets)
        else:
            references = "暂无可用资料。"

        suggestion = "如需更精确的答案，可稍后重试或补充更多上下文/文件。"
        return f"{intro}\n问题：{question}\n\n参考资料：\n{references}\n\n{suggestion}"


__all__ = ["LLMService"]
