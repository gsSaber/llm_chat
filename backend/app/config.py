from __future__ import annotations

import functools
from pathlib import Path
from typing import Any, Dict, Optional

import yaml
from pydantic import BaseModel, Field, ConfigDict

CONFIG_PATH = Path(__file__).with_name("config.yaml")


class LLMConfig(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    model_name: str
    base_url: str
    api_key: str
    timeout: int = Field(30, ge=1)


class RagConfig(BaseModel):
    vector_store_dir: str
    chunk_size: int = 800
    chunk_overlap: int = 200


class SearchConfig(BaseModel):
    enabled: bool = True
    provider: str = "tavily"  # Options: "tavily", "google", "duckduckgo"
    api_key: Optional[str] = None  # Required for tavily and google
    search_engine_id: Optional[str] = None  # Required for google (Custom Search Engine ID)


class FrontendConfig(BaseModel):
    api_base_url: str = "http://localhost:8000"


class RealtimeConfig(BaseModel):
    default_timezone: str = "Asia/Shanghai"
    default_city: str = "上海"


class AppConfig(BaseModel):
    llm: LLMConfig
    rag: RagConfig
    search: SearchConfig = SearchConfig()
    frontend: FrontendConfig = FrontendConfig()
    realtime: RealtimeConfig = RealtimeConfig()


@functools.lru_cache(maxsize=1)
def get_config() -> AppConfig:
    payload: Dict[str, Any] = {}
    if CONFIG_PATH.exists():
        payload = yaml.safe_load(CONFIG_PATH.read_text()) or {}
    return AppConfig(**payload)


__all__ = ["AppConfig", "get_config"]
