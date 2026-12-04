"""Load the corpus: Markdown files with YAML front matter, validated into Document models."""

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

DocType = Literal["operating_procedure", "maintenance_manual", "troubleshooting_guide",
                  "safety_instruction"]  # fmt: skip
DOC_ID_PATTERN = r"^[A-Z]{2,3}-[A-Z]{2,4}-\d{3}$"


class CorpusError(Exception):
    def __init__(self, path: Path, reason: str) -> None:
        super().__init__(f"{path.name}: {reason}")
        self.path = path
        self.reason = reason


class Document(BaseModel):
    model_config = ConfigDict(frozen=True)

    doc_id: str = Field(pattern=DOC_ID_PATTERN)
    title: str = Field(min_length=1)
    doc_type: DocType
    asset_types: tuple[str, ...] = Field(min_length=1)
    asset_ids: tuple[str, ...] = ()
    revision: str = Field(min_length=1)
    effective_date: date
    body: str
    path: Path


def _split_front_matter(text: str) -> tuple[str, str] | None:
    if not text.startswith("---"):
        return None
    parts = text.split("\n---", 1)
    if len(parts) != 2:
        return None
    return parts[0].removeprefix("---"), parts[1].lstrip("\r\n")


def load_document(path: Path) -> Document:
    split = _split_front_matter(path.read_text(encoding="utf-8"))
    if split is None:
        raise CorpusError(path, "missing YAML front matter (--- ... ---)")
    raw, body = split
    try:
        meta = yaml.safe_load(raw) or {}
    except yaml.YAMLError as exc:
        raise CorpusError(path, f"invalid YAML front matter: {exc}") from None
    if not isinstance(meta, dict):
        raise CorpusError(path, "front matter must be a mapping")
    try:
        return Document(**meta, body=body, path=path)
    except ValidationError as exc:
        fields = ", ".join(
            ".".join(str(p) for p in e["loc"]) + f" ({e['msg']})" for e in exc.errors()
        )
        raise CorpusError(path, f"invalid front matter: {fields}") from None


def load_corpus(docs_dir: Path) -> list[Document]:
    """Every ``*.md`` except README.md, sorted by doc_id; doc_ids must be unique."""
    docs: dict[str, Document] = {}
    for path in sorted(docs_dir.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        doc = load_document(path)
        if doc.doc_id in docs:
            raise CorpusError(
                path, f"duplicate doc_id {doc.doc_id} (also in {docs[doc.doc_id].path.name})"
            )
        docs[doc.doc_id] = doc
    return [docs[k] for k in sorted(docs)]
