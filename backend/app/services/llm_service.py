from __future__ import annotations

import asyncio
from datetime import date, datetime
import logging
import re
from typing import AsyncIterator, Iterable, Optional
from urllib.parse import quote
from uuid import uuid4
import os
from langchain.callbacks.streaming_aiter import AsyncIteratorCallbackHandler
from langchain_tavily import TavilySearch
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.messages import SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langgraph.prebuilt import chat_agent_executor
import httpx

from ..config import AppConfig
from ..models.schemas import ChatResponse, Message
from .conversation_service import ConversationService
from .rag_service import RagService
try:
    from duckduckgo_search import DDGS  # type: ignore
except Exception:  # pragma: no cover
    DDGS = None  # type: ignore

try:
    from tavily import TavilyClient  # type: ignore
except ImportError:  # pragma: no cover
    TavilyClient = None  # type: ignore

try:
    from zoneinfo import ZoneInfo  # type: ignore
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore


logger = logging.getLogger(__name__)


class LLMService:
    _COUNTDOWN_REGEX = re.compile(r"(?:距离|离|距)?\s*(?P<year>\d{4})年(?:还有)?(?:多少|几)?天")
    _WEATHER_KEYWORDS = ("天气", "气温", "下雨", "降水", "weather")
    _QUESTION_REWRITE_PROMPT = (
        "给定一段聊天记录以及最新的用户问题（该问题可能参考了聊天记录中的背景信息），\n"
        "构建一个独立的问题，该问题在没有聊天记录的情况下也能被理解。\n"
        "不要回答这个问题，只需在需要时对其进行重新表述，否则直接返回原问题即可。"
    )

    def __init__(self, config: AppConfig, convo_service: ConversationService, rag_service: RagService) -> None:
        self._cfg = config
        self._convos = convo_service
        self._rag = rag_service
        self._lc_histories: dict[str, list] = {}
        self._build_agent()

    async def answer(self, conversation_id: Optional[str], question: str, file_ids: Iterable[str]) -> ChatResponse:
        convo_id, payload_messages = await self._prepare_payload(conversation_id, question, file_ids)
        agent_answer = await self.agent.ainvoke({"messages": payload_messages})
        message_content = self._extract_message_content(agent_answer)
        return self._finalize_answer(convo_id, message_content, [])

    async def stream_answer(
        self, conversation_id: Optional[str], question: str, file_ids: Iterable[str]
    ) -> tuple[str, AsyncIterator[str]]:
        convo_id, payload_messages = await self._prepare_payload(conversation_id, question, file_ids)
        handler = AsyncIteratorCallbackHandler()
        agent_task = asyncio.create_task(
            self.agent.ainvoke({"messages": payload_messages}, config={"callbacks": [handler]})
        )
        loop = asyncio.get_running_loop()

        def _signal_handler_completion(_task: asyncio.Task) -> None:
            # Ensure the iterator loop exits even if handler.done was cleared before the task finished.
            loop.call_soon_threadsafe(handler.done.set)
            loop.call_soon_threadsafe(handler.queue.put_nowait, None)

        agent_task.add_done_callback(_signal_handler_completion)
        streamed_chunks: list[str] = []

        async def iterator() -> AsyncIterator[str]:
            nonlocal streamed_chunks
            try:
                while True:
                    async for token in handler.aiter():# 为什么handler.aiter()会返回我所需要的回复呢？
                        if token:
                            streamed_chunks.append(token)
                            yield token
                    if agent_task.done():
                        break
                    handler.done.clear()
            finally:
                agent_answer = await agent_task
                message_content = self._extract_message_content(agent_answer)
                if message_content is None:
                    message_content = "".join(streamed_chunks)
                if not streamed_chunks and message_content:
                    for chunk in self._chunk_text(message_content):
                        streamed_chunks.append(chunk)
                        yield chunk
                self._finalize_answer(convo_id, message_content, [])

        return convo_id, iterator()

    def _build_agent(self):  # pragma: no cover - integration tested via FastAPI layer
        self._llm = ChatOpenAI(
            model=self._cfg.llm.model_name,
            api_key=self._cfg.llm.api_key,
            base_url=self._cfg.llm.base_url,
            timeout=self._cfg.llm.timeout,
            temperature=0,
            streaming=True,
        )

        default_timezone = self._cfg.realtime.default_timezone or "Asia/Shanghai"
        default_city = self._cfg.realtime.default_city or "上海"
        service = self

        @tool
        def get_current_time(timezone: str = default_timezone) -> str:
            """获取指定时区的当前日期与时间，例如 Asia/Shanghai、UTC。"""
            tz_name = timezone or default_timezone
            now_dt = service._now_in_timezone(tz_name)
            weekday_map = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
            weekday = weekday_map[now_dt.weekday() % len(weekday_map)]
            date_str = now_dt.strftime("%Y年%m月%d日")
            time_str = now_dt.strftime("%H时%M分%S秒")
            return f"当前时间：{date_str} {time_str} {weekday}（{tz_name}）"

        tools = [get_current_time,TavilySearch(max_results=2,include_answer=True,tavily_api_key=self._cfg.search.api_key)]
        self.agent = chat_agent_executor.create_tool_calling_executor(self._llm, tools)



    async def _search_and_answer(self, question: str, rag_context: str, base_prompt: str) -> Optional[str]:
        if not self._cfg.search.enabled:
            return None

        provider = self._cfg.search.provider.lower()
        notes: Optional[str] = None

        # Tavily Search - 专为 AI/RAG 设计，对实时信息更准确
        if provider == "tavily":
            notes = await self._search_with_tavily(question)
        # Google Custom Search - 最精准的搜索
        elif provider == "google":
            notes = await self._search_with_google(question)
        # DuckDuckGo - 备用选项
        elif provider == "duckduckgo":
            notes = await self._search_with_duckduckgo(question)
        else:
            logger.warning("Unknown search provider: %s, falling back to DuckDuckGo", provider)
            notes = await self._search_with_duckduckgo(question)

        if not notes:
            return None

        return await self._call_llm(
            f"{base_prompt}\n资料:\n{rag_context or '(无)'}\n联网搜索:\n{notes}\n问题:{question}"
        )


    async def _search_with_google(self, query: str) -> Optional[str]:
        """使用 Google Custom Search API 进行搜索"""
        api_key = self._cfg.search.api_key
        if not api_key:
            logger.warning("Google API key not configured")
            return None

        search_engine_id = self._cfg.search.search_engine_id
        if not search_engine_id:
            logger.warning("Google Search Engine ID not configured")
            return None

        try:
            async def do_search() -> str:
                url = "https://www.googleapis.com/customsearch/v1"
                params = {
                    "key": api_key,
                    "cx": search_engine_id,
                    "q": query,
                    "num": 5,
                }
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(url, params=params)
                    resp.raise_for_status()
                    data = resp.json()

                    results = []
                    if "items" in data:
                        for idx, item in enumerate(data["items"][:5], 1):
                            title = item.get("title", "")
                            snippet = item.get("snippet", "")
                            link = item.get("link", "")
                            results.append(f"{idx}. [{title}]({link})\n{snippet}")
                    return "\n\n".join(results) if results else "未找到相关信息"

            return await do_search()
        except Exception as exc:
            logger.warning("Google search failed: %s", exc)
            return None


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
        except Exception as exc:
            logger.warning("LLM HTTP request failed: %s", exc)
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

    def _now_in_timezone(self, tz_name: str) -> datetime:
        if ZoneInfo is not None:
            try:
                return datetime.now(ZoneInfo(tz_name))
            except Exception:
                pass
        return datetime.utcnow()

    def _today_in_timezone(self, tz_name: str) -> date:
        return self._now_in_timezone(tz_name).date()

    def _finalize_answer(
        self,
        convo_id: str,
        answer_text: Optional[str],
        references: Iterable[str],
    ) -> ChatResponse:
        final_answer = answer_text or "暂时无法回答，请稍后再试。"
        bot_msg = Message(id=uuid4().hex, role="assistant", content=final_answer, created_at=datetime.utcnow())
        self._convos.append_message(convo_id, bot_msg)
        self._get_lc_messages(convo_id).append(AIMessage(content=final_answer))
        return ChatResponse(conversation_id=convo_id, answer=final_answer, references=list(references))

    def _get_lc_messages(self, convo_id: str):
        cached = self._lc_histories.get(convo_id)
        if cached is not None:
            return cached

        convo = self._convos.get_conversation(convo_id)
        lc_messages = [SystemMessage(content="你是一个有帮助的助手，请认真回答用户的问题。")]
        if convo:
            for msg in convo.messages:
                if msg.role == "assistant":
                    lc_messages.append(AIMessage(content=msg.content))
                else:
                    lc_messages.append(HumanMessage(content=msg.content))

        self._lc_histories[convo_id] = lc_messages
        return lc_messages

    def _build_rag_note(self, question: str, file_ids: Optional[Iterable[str]]) -> Optional[str]:
        scope = list(file_ids or [])
        if not scope:
            return None
        snippets = self._rag.query(question, scope_file_ids=scope, limit=3)
        if not snippets:
            return None
        formatted = "\n\n".join(f"{idx}. {snippet}" for idx, snippet in enumerate(snippets, start=1))
        return "以下是用户上传文件中的相关片段，请结合回答：\n" + formatted

    def _chunk_text(self, text: str, size: int = 120) -> list[str]:
        if size <= 0:
            return [text]
        return [text[i : i + size] for i in range(0, len(text), size)]

    async def _prepare_payload(
        self, conversation_id: Optional[str], question: str, file_ids: Iterable[str]
    ) -> tuple[str, list]:
        convo_id = conversation_id or self._convos.create_conversation()
        lc_messages = self._get_lc_messages(convo_id)
        user_msg = Message(id=uuid4().hex, role="user", content=question)
        self._convos.append_message(convo_id, user_msg)
        lc_messages.append(HumanMessage(content=question))
        payload_messages = list(lc_messages)
        file_scope = list(file_ids or [])
        question_for_rag = await self._rewrite_question(payload_messages) if file_scope else question
        rag_note = self._build_rag_note(question_for_rag, file_scope)
        if rag_note:
            insert_at = len(payload_messages) - 1
            payload_messages.insert(insert_at, SystemMessage(content=rag_note))
        return convo_id, payload_messages

    def _extract_message_content(self, agent_answer: dict) -> Optional[str]:
        agent_answer_message = agent_answer.get("messages", []) if isinstance(agent_answer, dict) else []
        if agent_answer_message:
            final_response = agent_answer_message[-1]
            if hasattr(final_response, "content"):
                return final_response.content
            return str(final_response)
        return None

    async def _rewrite_question(self, lc_messages: list) -> str:
        latest = getattr(lc_messages[-1], "content", "") if lc_messages else ""
        if not getattr(self, "_llm", None):
            return latest
        try:
            prompt = [SystemMessage(content=self._QUESTION_REWRITE_PROMPT), *lc_messages[1:]]
            rewritten = await self._llm.ainvoke(prompt)
            content = getattr(rewritten, "content", "")
            return content.strip() or latest
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Question rewrite failed: %s", exc)
            return latest


__all__ = ["LLMService"]