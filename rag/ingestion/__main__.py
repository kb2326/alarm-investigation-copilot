"""``python -m rag.ingestion [--force]``: build the index if the corpus, model or chunker
changed (or always, with --force), then print a one-line JSON summary."""

import argparse
import json

from ..settings import RagSettings
from .embedder import FastEmbedder
from .index import ensure_index


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m rag.ingestion", description=__doc__)
    parser.add_argument("--force", action="store_true", help="rebuild even if the index is current")
    args = parser.parse_args(argv)
    settings = RagSettings()
    embedder = FastEmbedder(settings.embed_model, settings.model_cache, settings.query_prefix)
    manifest, rebuilt = ensure_index(settings, embedder, force=args.force)
    print(json.dumps({
        "rebuilt": rebuilt,
        "docs": manifest.doc_count,
        "chunks": manifest.chunk_count,
        "corpus_hash": manifest.corpus_hash,
        "embed_model": manifest.embed_model,
        "index_dir": str(settings.index_dir),
    }))  # fmt: skip


if __name__ == "__main__":
    main()
