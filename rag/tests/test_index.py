import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import lancedb
import pytest

from rag.ingestion.embedder import FastEmbedder
from rag.ingestion.index import (
    Manifest,
    build_index,
    corpus_hash,
    ensure_index,
    read_manifest,
)
from rag.settings import RagSettings

from .conftest import DOCS, MODELS, ROOT, FakeEmbedder


def settings(docs: Path, index: Path) -> RagSettings:
    return RagSettings(docs_dir=docs, index_dir=index, model_cache=MODELS, _env_file=None)  # type: ignore[call-arg]


def test_build_writes_table_fts_and_manifest(built_index: tuple[Path, Manifest]) -> None:
    index_dir, manifest = built_index
    table = lancedb.connect(index_dir).open_table(manifest.table)
    assert table.count_rows() == manifest.chunk_count > 40
    assert manifest.doc_count == 16 and manifest.embed_model == "BAAI/bge-small-en-v1.5"
    assert read_manifest(index_dir) == manifest
    row = table.search("suction strainer", query_type="fts").limit(1).to_list()[0]
    assert row["doc_id"] and len(row["vector"]) == 384 and row["source"].startswith("doc://")
    assert {
        "chunk_id",
        "section_path",
        "asset_ids",
        "revision",
        "text",
        "index_text",
        "suspicious",
    } <= set(row)


def test_build_is_reproducible(tmp_path: Path) -> None:
    fake = FakeEmbedder()
    a = build_index(DOCS, tmp_path / "a", fake)
    b = build_index(DOCS, tmp_path / "b", fake)
    assert a.corpus_hash == b.corpus_hash == corpus_hash(DOCS)
    ids = [
        sorted(r["chunk_id"] for r in lancedb.connect(p).open_table(m.table).to_arrow().to_pylist())
        for p, m in ((tmp_path / "a", a), (tmp_path / "b", b))
    ]
    assert ids[0] == ids[1]


def test_ensure_reuses_matching_index(tmp_path: Path) -> None:
    fake = FakeEmbedder()
    first, rebuilt1 = ensure_index(settings(DOCS, tmp_path), fake)
    second, rebuilt2 = ensure_index(settings(DOCS, tmp_path), fake)
    assert (rebuilt1, rebuilt2) == (True, False) and second.built_at == first.built_at


def test_changed_corpus_triggers_rebuild(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    shutil.copytree(DOCS, docs)
    fake = FakeEmbedder()
    before, _ = ensure_index(settings(docs, tmp_path / "idx"), fake)
    p = docs / "OP-TK-001.md"
    p.write_text(p.read_text(encoding="utf-8") + "\nAn extra line.\n", encoding="utf-8")
    after, rebuilt = ensure_index(settings(docs, tmp_path / "idx"), fake)
    assert rebuilt and after.corpus_hash != before.corpus_hash


def test_model_change_triggers_rebuild(tmp_path: Path) -> None:
    ensure_index(settings(DOCS, tmp_path), FakeEmbedder("model-a"))
    manifest, rebuilt = ensure_index(settings(DOCS, tmp_path), FakeEmbedder("model-b"))
    assert rebuilt and manifest.embed_model == "model-b"


def test_corpus_hash_ignores_line_endings_and_readme(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    shutil.copytree(DOCS, docs)
    for p in docs.glob("*.md"):
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    (docs / "README.md").write_text("changed", encoding="utf-8")
    assert corpus_hash(docs) == corpus_hash(DOCS)


def test_query_prefix_only_on_queries(embedder: FastEmbedder) -> None:
    assert embedder.dim == 384
    q = embedder.embed_query("strainer")
    plain = FastEmbedder(embedder.name, MODELS, "").embed_query("strainer")
    doc_vec = embedder.embed_documents(["strainer"])[0]
    assert q != plain and plain == doc_vec  # prefix changes queries, never documents


def test_cli_prints_summary(tmp_path: Path) -> None:
    env = {
        **os.environ,
        "RAG_INDEX_DIR": str(tmp_path / "idx"),
        "FASTEMBED_CACHE_PATH": str(MODELS),
    }
    out = subprocess.run(
        [sys.executable, "-m", "rag.ingestion"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=True,
    )
    summary = json.loads(out.stdout.strip().splitlines()[-1])
    assert summary["rebuilt"] is True and summary["docs"] == 16 and summary["chunks"] > 40
    again = subprocess.run(
        [sys.executable, "-m", "rag.ingestion"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=True,
    )
    assert json.loads(again.stdout.strip().splitlines()[-1])["rebuilt"] is False


def test_crash_mid_build_keeps_previous_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import rag.ingestion.index as idx

    fake = FakeEmbedder()
    before, _ = ensure_index(settings(DOCS, tmp_path), fake)

    def boom(table: object) -> None:
        raise RuntimeError("crash while building the keyword index")

    monkeypatch.setattr(idx, "_create_keyword_index", boom)
    with pytest.raises(RuntimeError):
        ensure_index(settings(DOCS, tmp_path), fake, force=True)
    after = read_manifest(tmp_path)
    assert after == before  # the manifest still points at the old, complete table
    assert lancedb.connect(tmp_path).open_table(before.table).count_rows() == before.chunk_count


def test_missing_table_triggers_rebuild(tmp_path: Path) -> None:
    fake = FakeEmbedder()
    first, _ = ensure_index(settings(DOCS, tmp_path), fake)
    lancedb.connect(tmp_path).drop_table(first.table)
    second, rebuilt = ensure_index(settings(DOCS, tmp_path), fake)
    assert rebuilt and lancedb.connect(tmp_path).open_table(second.table).count_rows() > 0


def test_rebuild_keeps_previous_table_for_live_readers(tmp_path: Path) -> None:
    fake = FakeEmbedder()
    first, _ = ensure_index(settings(DOCS, tmp_path), fake)
    second, _ = ensure_index(settings(DOCS, tmp_path), fake, force=True)
    third, _ = ensure_index(settings(DOCS, tmp_path), fake, force=True)
    tables = set(lancedb.connect(tmp_path).list_tables().tables)
    assert {second.table, third.table} <= tables and first.table not in tables
