"""RAG configuration, read from environment variables (see .env.example)."""

from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _env(name: str, env: str) -> AliasChoices:
    return AliasChoices(name, env)


class RagSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", populate_by_name=True, env_ignore_empty=True
    )

    docs_dir: Path = Field(Path("rag/documents"), validation_alias=_env("docs_dir", "RAG_DOCS_DIR"))
    index_dir: Path = Field(
        Path("var/rag/index"), validation_alias=_env("index_dir", "RAG_INDEX_DIR")
    )
    model_cache: Path = Field(
        Path("var/models"), validation_alias=_env("model_cache", "FASTEMBED_CACHE_PATH")
    )
    embed_model: str = Field(
        "BAAI/bge-small-en-v1.5", validation_alias=_env("embed_model", "RAG_EMBED_MODEL")
    )
    # BGE's retrieval instruction, prepended to queries only (fastembed does not add it).
    query_prefix: str = Field(
        "Represent this sentence for searching relevant passages: ",
        validation_alias=_env("query_prefix", "RAG_QUERY_PREFIX"),
    )
    reranker: str = Field("none", validation_alias=_env("reranker", "RAG_RERANKER"))
    rerank_model: str = Field(
        "Xenova/ms-marco-MiniLM-L-6-v2", validation_alias=_env("rerank_model", "RAG_RERANK_MODEL")
    )
    # Calibrated on the eval set (docs/rag-design.md): relevant top passages sat at cosine
    # distance 0.10-0.32, off-topic queries at 0.43+; real keyword-only matches score BM25 8+,
    # an off-topic stray word scored ~4.
    max_distance: float = Field(0.38, validation_alias=_env("max_distance", "RAG_MAX_DISTANCE"))
    confident_distance: float = Field(
        0.30, validation_alias=_env("confident_distance", "RAG_CONFIDENT_DISTANCE")
    )
    min_keyword_score: float = Field(
        6.0, validation_alias=_env("min_keyword_score", "RAG_MIN_KEYWORD_SCORE")
    )
    host: str = Field("127.0.0.1", validation_alias=_env("host", "RETRIEVAL_HOST"))
    port: int = Field(8100, validation_alias=_env("port", "RETRIEVAL_PORT"))
    log_level: str = Field("INFO", validation_alias=_env("log_level", "LOG_LEVEL"))
