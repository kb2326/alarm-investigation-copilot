from datetime import date
from pathlib import Path

import pytest

from rag.ingestion.loader import CorpusError, load_corpus, load_document

GOOD = """---
doc_id: OP-BFP-003
title: "Boiler Feed Pump: Low Discharge Pressure Response"
doc_type: operating_procedure
asset_types: [boiler_feed_pump]
asset_ids: [BFP-101, BFP-102]
revision: C
effective_date: 2026-02-15
---
# Boiler Feed Pump: Low Discharge Pressure Response

## Purpose
Respond to low discharge pressure.
"""


def write(dir_: Path, name: str, text: str) -> Path:
    p = dir_ / name
    p.write_text(text, encoding="utf-8")
    return p


def test_loads_front_matter_and_body(tmp_path: Path) -> None:
    d = load_document(write(tmp_path, "a.md", GOOD))
    assert (d.doc_id, d.doc_type, d.revision) == ("OP-BFP-003", "operating_procedure", "C")
    assert d.asset_types == ("boiler_feed_pump",) and d.asset_ids == ("BFP-101", "BFP-102")
    assert d.effective_date == date(2026, 2, 15)
    assert d.body.startswith("# Boiler Feed Pump") and "## Purpose" in d.body


def test_missing_field_names_field_and_file(tmp_path: Path) -> None:
    p = write(tmp_path, "bad.md", GOOD.replace("revision: C\n", ""))
    with pytest.raises(CorpusError) as e:
        load_document(p)
    assert "revision" in str(e.value) and "bad.md" in str(e.value)


def test_no_front_matter_rejected(tmp_path: Path) -> None:
    with pytest.raises(CorpusError, match="front matter"):
        load_document(write(tmp_path, "x.md", "# Just a heading\n"))


def test_bad_doc_type_rejected(tmp_path: Path) -> None:
    with pytest.raises(CorpusError, match="doc_type"):
        load_document(write(tmp_path, "x.md", GOOD.replace("operating_procedure", "memo")))


def test_bad_doc_id_rejected(tmp_path: Path) -> None:
    with pytest.raises(CorpusError, match="doc_id"):
        load_document(write(tmp_path, "x.md", GOOD.replace("OP-BFP-003", "op bfp 3")))


def test_empty_asset_types_rejected(tmp_path: Path) -> None:
    with pytest.raises(CorpusError, match="asset_types"):
        load_document(write(tmp_path, "x.md", GOOD.replace("[boiler_feed_pump]", "[]")))


def test_duplicate_doc_id_rejected(tmp_path: Path) -> None:
    write(tmp_path, "a.md", GOOD)
    write(tmp_path, "b.md", GOOD)
    with pytest.raises(CorpusError, match="duplicate doc_id OP-BFP-003"):
        load_corpus(tmp_path)


def test_readme_skipped_and_sorted(tmp_path: Path) -> None:
    write(tmp_path, "README.md", "# Corpus\n")
    write(tmp_path, "z.md", GOOD)
    write(
        tmp_path,
        "a.md",
        GOOD.replace("OP-BFP-003", "MM-BFP-010").replace(
            "operating_procedure", "maintenance_manual"
        ),
    )
    docs = load_corpus(tmp_path)
    assert [d.doc_id for d in docs] == ["MM-BFP-010", "OP-BFP-003"]
