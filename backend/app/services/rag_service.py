from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from ..config import RagConfig

try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter  # type: ignore
except Exception:  # pragma: no cover
    class RecursiveCharacterTextSplitter:  # fallback splitter
        def __init__(self, chunk_size: int = 800, chunk_overlap: int = 200):
            self.chunk_size = chunk_size
            self.chunk_overlap = chunk_overlap

        def split_text(self, text: str) -> List[str]:
            chunks: List[str] = []
            start = 0
            step = max(1, self.chunk_size - self.chunk_overlap)
            while start < len(text):
                chunks.append(text[start : start + self.chunk_size])
                start += step
            return chunks


class RagService:
    def __init__(self, config: RagConfig):
        self._cfg = config
        self._path = Path(config.vector_store_dir)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if not self._path.exists():
            self._path.write_text(json.dumps({}))
        self._index: Dict[str, List[str]] = json.loads(self._path.read_text())
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
        )

    def _save(self) -> None:
        self._path.write_text(json.dumps(self._index, ensure_ascii=False, indent=2))

    def ingest_file(self, file_id: str, file_path: Path) -> None:
        try:
            text = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            text = ""
        chunks = self._splitter.split_text(text) if text else ["(无法解析文件内容)"]
        self._index[file_id] = chunks
        self._save()

    def drop_file(self, file_id: str) -> None:
        if self._index.pop(file_id, None) is not None:
            self._save()

    def query(self, question: str, scope_file_ids: Optional[Iterable[str]] = None, limit: int = 3) -> List[str]:
        def score(chunk: str) -> int:
            lowered = chunk.lower()
            return sum(1 for token in question.lower().split() if token in lowered)

        candidates: List[tuple[int, str]] = []
        ids = list(scope_file_ids) if scope_file_ids else list(self._index.keys())
        for fid in ids:
            for chunk in self._index.get(fid, []):
                candidates.append((score(chunk), chunk))
        candidates.sort(key=lambda pair: pair[0], reverse=True)
        return [text for _, text in candidates[:limit] if text]


__all__ = ["RagService"]
