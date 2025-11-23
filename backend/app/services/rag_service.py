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

# PDF support
try:
    import PyPDF2  # type: ignore
except ImportError:
    PyPDF2 = None  # type: ignore

# DOCX support
try:
    from docx import Document  # type: ignore
except ImportError:
    Document = None  # type: ignore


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

    def _extract_text_from_file(self, file_path: Path) -> str:
        """根据文件扩展名提取文本内容"""
        suffix = file_path.suffix.lower()

        # PDF 文件
        if suffix == ".pdf":
            if PyPDF2 is None:
                return "(需要安装 PyPDF2 库以支持 PDF 文件)"
            try:
                text_parts: List[str] = []
                with file_path.open("rb") as f:
                    pdf_reader = PyPDF2.PdfReader(f)
                    for page in pdf_reader.pages:
                        text_parts.append(page.extract_text())
                return "\n".join(text_parts)
            except Exception as e:
                return f"(PDF 解析失败: {str(e)})"

        # DOCX 文件
        elif suffix == ".docx":
            if Document is None:
                return "(需要安装 python-docx 库以支持 DOCX 文件)"
            try:
                doc = Document(file_path)
                text_parts: List[str] = []
                for paragraph in doc.paragraphs:
                    text_parts.append(paragraph.text)
                return "\n".join(text_parts)
            except Exception as e:
                return f"(DOCX 解析失败: {str(e)})"

        # Markdown 和纯文本文件
        elif suffix in {".md", ".markdown", ".txt", ""}:
            try:
                return file_path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                try:
                    return file_path.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    return "(无法读取文件内容)"
            except Exception as e:
                return f"(文件读取失败: {str(e)})"

        # 其他文件类型，尝试作为文本读取
        else:
            try:
                return file_path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                try:
                    return file_path.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    return f"(不支持的文件类型: {suffix or '无扩展名'})"
            except Exception as e:
                return f"(文件读取失败: {str(e)})"

    def ingest_file(self, file_id: str, file_path: Path) -> None:
        text = self._extract_text_from_file(file_path)
        # 如果提取的文本是错误消息（以括号开头），直接作为单个 chunk
        if text.startswith("(") and text.endswith(")"):
            chunks = [text]
        elif text:
            chunks = self._splitter.split_text(text)
        else:
            chunks = ["(无法解析文件内容)"]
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
