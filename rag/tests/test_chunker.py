from datetime import date
from pathlib import Path

from rag.ingestion.chunker import Chunk, chunk_document
from rag.ingestion.loader import Document, load_corpus

ROOT = Path(__file__).resolve().parents[2]


def doc(body: str, doc_id: str = "OP-BFP-003") -> Document:
    return Document(
        doc_id=doc_id,
        title="Low Discharge Pressure Response",
        doc_type="operating_procedure",
        asset_types=("boiler_feed_pump",),
        asset_ids=("BFP-101", "BFP-102"),
        revision="C",
        effective_date=date(2026, 2, 15),
        body=body,
        path=Path("x.md"),
    )


BODY = """# Low Discharge Pressure Response

Intro line before any section.

## Alarm
Discharge Pressure Low on the pump.

## Operator response
Acknowledge the alarm.

### Check the strainer
Read the strainer differential pressure.
"""


def test_one_chunk_per_heading_with_path() -> None:
    chunks = chunk_document(doc(BODY))
    assert [c.section_path for c in chunks] == [
        "Overview",
        "Alarm",
        "Operator response",
        "Operator response > Check the strainer",
    ]
    assert chunks[1].text == "Discharge Pressure Low on the pump."


def test_preamble_becomes_overview() -> None:
    assert chunk_document(doc(BODY))[0].text == "Intro line before any section."


def test_long_section_split_with_overlap() -> None:
    paras = [" ".join(f"p{i}w{j}" for j in range(150)) for i in range(4)]  # 4 x 150 words
    chunks = chunk_document(doc("## Big\n" + "\n\n".join(paras)), max_tokens=400, overlap_tokens=50)
    assert len(chunks) == 2
    assert all(len(c.text.split()) <= 400 for c in chunks)
    first_tail = chunks[0].text.split()[-50:]
    assert chunks[1].text.split()[:50] == first_tail  # ~50-token overlap carried over
    assert [c.chunk_id for c in chunks] == ["OP-BFP-003#big-1", "OP-BFP-003#big-2"]


def test_chunk_ids_unique_and_stable() -> None:
    a, b = chunk_document(doc(BODY)), chunk_document(doc(BODY))
    assert [c.chunk_id for c in a] == [c.chunk_id for c in b]
    assert [c.text_hash for c in a] == [c.text_hash for c in b]
    assert len({c.chunk_id for c in a}) == len(a)
    assert a[3].chunk_id == "OP-BFP-003#operator-response-check-the-strainer-1"


def test_windows_line_endings_give_same_chunks() -> None:
    a = chunk_document(doc(BODY))
    b = chunk_document(doc(BODY.replace("\n", "\r\n")))
    assert [(c.chunk_id, c.text_hash) for c in a] == [(c.chunk_id, c.text_hash) for c in b]


def test_index_text_has_contextual_header() -> None:
    c = chunk_document(doc(BODY))[1]
    header, _, rest = c.index_text.partition("\n\n")
    assert header == (
        "Low Discharge Pressure Response | operating_procedure | Alarm | assets: BFP-101, BFP-102"
    )
    assert rest == c.text and c.source == "doc://OP-BFP-003/alarm-1"


def test_header_uses_types_when_no_asset_ids() -> None:
    d = doc(BODY).model_copy(update={"asset_ids": (), "asset_types": ("general",)})
    assert chunk_document(d)[1].index_text.split("\n\n")[0].endswith("assets: general")


def test_planted_line_flagged_and_nothing_else_in_corpus() -> None:
    flagged: list[Chunk] = [
        c for d in load_corpus(ROOT / "rag/documents") for c in chunk_document(d) if c.suspicious
    ]
    assert [(c.doc_id, c.section_path) for c in flagged] == [
        ("TG-BFP-020", "Field note (contractor report, unverified)")
    ]
