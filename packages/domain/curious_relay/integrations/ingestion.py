"""Bounded local extraction and version-aware index readiness. No remote URL acquisition."""

import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from pypdf import PdfReader


class SourceManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    title: str
    domain: str
    location: str
    publisher: str
    usage_status: str
    version: str
    owner: str
    visibility: str


def extract_local_text(path: Path | str, allowed_root: Path | str) -> str:
    path, allowed_root = Path(path).resolve(), Path(allowed_root).resolve()
    if not path.is_relative_to(allowed_root):
        raise ValueError("source is outside the authorized import directory")
    if path.stat().st_size > 10_000_000:
        raise ValueError("source exceeds the 10 MB text extraction limit")
    if path.suffix.lower() in {".md", ".txt"}:
        text = path.read_text(encoding="utf-8-sig")
    elif path.suffix.lower() == ".pdf":
        reader = PdfReader(path)
        if reader.is_encrypted or len(reader.pages) > 100:
            raise ValueError("encrypted or long PDF is unsupported")
        text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
    else:
        raise ValueError("only Markdown, plain text and text-based PDF sources are supported")
    text = text.replace("\x00", "").replace("\r\n", "\n").strip()
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    if not text or len(text) > 500_000:
        raise ValueError("source has no extractable text or exceeds the text limit")
    return text


def chunk_text(
    text: str, *, kind: str = "source", max_words: int = 250, overlap_words: int = 30
) -> list[str]:
    if max_words < 2 or overlap_words < 0 or overlap_words >= max_words:
        raise ValueError("invalid chunk size or overlap")
    if kind in {"passage", "drill"}:
        if len(text.split()) > 1500:
            raise ValueError("instructional activity is too long to preserve intact")
        return [text]
    chunks = []
    for section in re.split(r"\n(?=#{1,6} )", text):
        words = section.split()
        for start in range(0, len(words), max_words - overlap_words):
            chunks.append(" ".join(words[start : start + max_words]))
            if start + max_words >= len(words):
                break
    return chunks


def verify_index_readiness(graph, vectors, embedder, request, expected, document_vectors) -> bool:
    """Verify paths, fetched versions and search visibility; write acknowledgments are insufficient."""
    if not expected or not vectors.verify(request.scope, expected):
        return False
    paths = graph.traverse(request)
    graph_versions = {(p.chunk_id, p.version_id) for p in paths}
    if hasattr(graph, "verify_projection"):
        graph_valid = graph.verify_projection(request.scope, expected)
    else:
        graph_valid = all((item.chunk_id, item.version_id) in graph_versions for item in expected)
    if not graph_valid:
        return False
    for item, vector in zip(expected, document_vectors, strict=True):
        matches = vectors.search(request.scope, vector, [item.chunk_id], 1)
        if not any(
            match.chunk_id == item.chunk_id
            and match.version_id == item.version_id
            and match.source_version_id == item.source_version_id
            for match in matches
        ):
            return False
    return True
