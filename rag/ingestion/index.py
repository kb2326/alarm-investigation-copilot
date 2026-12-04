"""Build and maintain the LanceDB index: one table of chunks with vectors and a BM25 index,
plus a manifest that makes the index reproducible and lets the service detect staleness."""

import hashlib
import importlib.metadata
import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import lancedb
import pyarrow as pa
from lancedb.index import FTS
from pydantic import BaseModel

from ..settings import RagSettings
from .chunker import CHUNKER_VERSION, Chunk, chunk_document
from .embedder import Embedder
from .loader import load_corpus

TABLE_PREFIX = "chunks_"
MANIFEST = "index_manifest.json"


class Manifest(BaseModel):
    table: str  # the LanceDB table this manifest describes (a new one per build)
    corpus_hash: str
    embed_model: str
    chunker_version: str
    chunk_count: int
    doc_count: int
    built_at: datetime
    lancedb_version: str
    fastembed_version: str


def corpus_hash(docs_dir: Path) -> str:
    """sha256 over (file name, text) of every document; line endings and README.md ignored."""
    h = hashlib.sha256()
    for path in sorted(docs_dir.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        h.update(path.name.encode())
        h.update(b"\0")
        h.update(text.encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def _schema(dim: int) -> pa.Schema:
    strs = pa.list_(pa.string())
    return pa.schema([
        ("chunk_id", pa.string()), ("source", pa.string()), ("doc_id", pa.string()),
        ("title", pa.string()), ("doc_type", pa.string()), ("section_path", pa.string()),
        ("asset_types", strs), ("asset_ids", strs), ("revision", pa.string()),
        ("effective_date", pa.string()), ("text", pa.string()), ("index_text", pa.string()),
        ("text_hash", pa.string()), ("suspicious", pa.bool_()),
        ("vector", pa.list_(pa.float32(), dim)),
    ])  # fmt: skip


def _row(chunk: Chunk, vector: list[float]) -> dict[str, Any]:
    row = chunk.model_dump(mode="json")
    row["asset_types"], row["asset_ids"] = list(chunk.asset_types), list(chunk.asset_ids)
    row["vector"] = vector
    return row


def _create_keyword_index(table: Any) -> None:
    table.create_index("index_text", config=FTS())


def build_index(docs_dir: Path, index_dir: Path, embedder: Embedder) -> Manifest:
    """Build a complete new table, then switch the manifest to it atomically.

    A crash part-way leaves the previous manifest pointing at the previous, complete table.
    The previous table is kept (readers may still have it open); older ones are dropped.
    """
    docs = load_corpus(docs_dir)
    chunks = [c for d in docs for c in chunk_document(d)]
    vectors = embedder.embed_documents([c.index_text for c in chunks])
    index_dir.mkdir(parents=True, exist_ok=True)
    db = lancedb.connect(index_dir)
    previous = read_manifest(index_dir)
    name = f"{TABLE_PREFIX}{uuid.uuid4().hex[:12]}"
    rows = [_row(c, v) for c, v in zip(chunks, vectors, strict=True)]
    table = db.create_table(name, data=rows, schema=_schema(embedder.dim))
    _create_keyword_index(table)
    manifest = Manifest(
        table=name,
        corpus_hash=corpus_hash(docs_dir),
        embed_model=embedder.name,
        chunker_version=CHUNKER_VERSION,
        chunk_count=len(chunks),
        doc_count=len(docs),
        built_at=datetime.now(UTC),
        lancedb_version=importlib.metadata.version("lancedb"),
        fastembed_version=importlib.metadata.version("fastembed"),
    )
    tmp = index_dir / f"{MANIFEST}.tmp"
    tmp.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp, index_dir / MANIFEST)  # atomic switch to the new table
    keep = {name} | ({previous.table} if previous else set())
    for old in list(db.list_tables().tables):
        if old.startswith(TABLE_PREFIX) and old not in keep:
            db.drop_table(old)
    return manifest


def read_manifest(index_dir: Path) -> Manifest | None:
    path = index_dir / MANIFEST
    if not path.exists():
        return None
    try:
        return Manifest.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, TypeError):
        return None  # unreadable manifest: treat as missing and rebuild


def _table_complete(index_dir: Path, manifest: Manifest) -> bool:
    db = lancedb.connect(index_dir)
    if not db.table_exists([manifest.table]):
        return False
    return bool(db.open_table(manifest.table).count_rows() == manifest.chunk_count)


def is_current(
    manifest: Manifest | None, index_dir: Path, docs_dir: Path, embedder: Embedder
) -> bool:
    return (
        manifest is not None
        and manifest.corpus_hash == corpus_hash(docs_dir)
        and manifest.embed_model == embedder.name
        and manifest.chunker_version == CHUNKER_VERSION
        and _table_complete(index_dir, manifest)
    )


def open_index_table(index_dir: Path) -> Any:
    """The table the current manifest points at."""
    manifest = read_manifest(index_dir)
    if manifest is None:
        raise FileNotFoundError(f"no index manifest in {index_dir}; run python -m rag.ingestion")
    return lancedb.connect(index_dir).open_table(manifest.table)


def ensure_index(
    settings: RagSettings, embedder: Embedder, force: bool = False
) -> tuple[Manifest, bool]:
    """Reuse the index when its manifest matches the corpus, model and chunker; else rebuild.
    Returns (manifest, rebuilt)."""
    manifest = read_manifest(settings.index_dir)
    if (
        not force
        and manifest is not None
        and is_current(manifest, settings.index_dir, settings.docs_dir, embedder)
    ):
        return manifest, False
    return build_index(settings.docs_dir, settings.index_dir, embedder), True
