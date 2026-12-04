"""Chunk documents by heading, with a deterministic contextual header for indexing.

One chunk per ``##`` / ``###`` section (text before the first ``##`` becomes "Overview").
Sections longer than ``max_tokens`` words are split on paragraph boundaries, each part starting
with the last ``overlap_tokens`` words of the previous one. ``index_text`` (header + text) is what
gets embedded and keyword-indexed; ``text`` is what users see and what gets cited.
"""

import hashlib
import re
from collections import defaultdict
from datetime import date

from pydantic import BaseModel, ConfigDict

from ..retrieval.injection import find_injection
from .loader import Document

CHUNKER_VERSION = "1"  # bump when chunking rules change: it forces an index rebuild


class Chunk(BaseModel):
    model_config = ConfigDict(frozen=True)

    chunk_id: str
    source: str
    doc_id: str
    title: str
    doc_type: str
    section_path: str
    asset_types: tuple[str, ...]
    asset_ids: tuple[str, ...]
    revision: str
    effective_date: date
    text: str
    index_text: str
    text_hash: str
    suspicious: bool


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"


def _sections(body: str) -> list[tuple[str, str]]:
    """(section_path, text) pairs in document order; empty sections are dropped."""
    sections: list[tuple[str, list[str]]] = [("Overview", [])]
    h2 = ""
    for line in body.split("\n"):
        if line.startswith("# "):
            continue  # the document title (H1)
        if line.startswith("## "):
            h2 = line[3:].strip()
            sections.append((h2, []))
        elif line.startswith("### "):
            h3 = line[4:].strip()
            sections.append((f"{h2} > {h3}" if h2 else h3, []))
        else:
            sections[-1][1].append(line)
    out = []
    for path, lines in sections:
        text = "\n".join(lines).strip()
        if text:
            out.append((path, text))
    return out


def _split(text: str, max_tokens: int, overlap_tokens: int) -> list[str]:
    """Split on paragraphs so no part exceeds max_tokens words; carry overlap between parts."""
    if len(text.split()) <= max_tokens:
        return [text]
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    # A single paragraph longer than the limit is split into word windows.
    units: list[str] = []
    for p in paragraphs:
        words = p.split()
        step = max(max_tokens - overlap_tokens, 1)
        units.extend(" ".join(words[i : i + step]) for i in range(0, len(words), step))
    parts: list[str] = []
    current: list[str] = []
    for unit in units:
        candidate = [*current, unit]
        if current and len(" ".join(candidate).split()) > max_tokens:
            parts.append("\n\n".join(current))
            tail = " ".join(parts[-1].split()[-overlap_tokens:]) if overlap_tokens else ""
            current = ([tail] if tail else []) + [unit]
        else:
            current = candidate
    if current:
        parts.append("\n\n".join(current))
    return parts


def chunk_document(doc: Document, max_tokens: int = 400, overlap_tokens: int = 50) -> list[Chunk]:
    body = doc.body.replace("\r\n", "\n").replace("\r", "\n")  # same chunks on every platform
    assets = ", ".join(doc.asset_ids) if doc.asset_ids else ", ".join(doc.asset_types)
    counters: dict[str, int] = defaultdict(int)
    chunks: list[Chunk] = []
    for path, text in _sections(body):
        slug = slugify(path)
        for part in _split(text, max_tokens, overlap_tokens):
            counters[slug] += 1
            ref = f"{slug}-{counters[slug]}"
            header = f"{doc.title} | {doc.doc_type} | {path} | assets: {assets}"
            chunks.append(
                Chunk(
                    chunk_id=f"{doc.doc_id}#{ref}",
                    source=f"doc://{doc.doc_id}/{ref}",
                    doc_id=doc.doc_id,
                    title=doc.title,
                    doc_type=doc.doc_type,
                    section_path=path,
                    asset_types=doc.asset_types,
                    asset_ids=doc.asset_ids,
                    revision=doc.revision,
                    effective_date=doc.effective_date,
                    text=part,
                    index_text=f"{header}\n\n{part}",
                    text_hash=hashlib.sha256(part.encode("utf-8")).hexdigest(),
                    suspicious=bool(find_injection(f"{path}\n{part}")),
                )
            )
    return chunks
