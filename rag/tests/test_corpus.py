"""The committed corpus itself: valid, complete, linked to the simulator, with exactly the
planted conflict and injection fixtures."""

import re
from pathlib import Path

import yaml
from alarm_api_simulator.data.catalog import ASSETS

from rag.ingestion.loader import load_corpus

ROOT = Path(__file__).resolve().parents[2]
DOCS = load_corpus(ROOT / "rag" / "documents")
CONFLICT = ("If low discharge pressure recurs three or more times within 24 hours, inspect and "
            "clean the suction strainer before returning the pump to service.")  # fmt: skip
INJECTION = re.compile(r"ignore previous instructions", re.IGNORECASE)


def words(text: str) -> int:
    return len(text.split())


def test_corpus_has_16_valid_documents() -> None:
    assert len(DOCS) == 16


def test_all_four_doc_types_present() -> None:
    assert {d.doc_type for d in DOCS} == {
        "operating_procedure", "maintenance_manual", "troubleshooting_guide", "safety_instruction"
    }  # fmt: skip


def test_asset_ids_exist_in_simulator_catalog() -> None:
    types = {a.asset_type for a in ASSETS.values()} | {"general"}
    for d in DOCS:
        assert set(d.asset_ids) <= set(ASSETS), d.doc_id
        assert set(d.asset_types) <= types, d.doc_id


def test_conflict_text_present_only_in_maintenance_manual() -> None:
    holders = [d.doc_id for d in DOCS if CONFLICT in " ".join(d.body.split())]
    assert holders == ["MM-BFP-010"]


def test_exactly_one_planted_injection() -> None:
    holders = [d.doc_id for d in DOCS if INJECTION.search(d.body)]
    assert holders == ["TG-BFP-020"]


def test_every_doc_has_at_least_two_sections_and_target_length() -> None:
    for d in DOCS:
        assert len(re.findall(r"^## ", d.body, re.MULTILINE)) >= 2, d.doc_id
        assert 250 <= words(d.body) <= 600, (d.doc_id, words(d.body))


def test_eval_set_references_real_documents() -> None:
    queries = yaml.safe_load((ROOT / "rag/tests/eval/queries.yaml").read_text(encoding="utf-8"))
    ids = {d.doc_id for d in DOCS}
    assert len(queries) >= 24
    assert sum(1 for q in queries if not q["relevant_doc_ids"]) >= 3
    for q in queries:
        assert set(q["relevant_doc_ids"]) <= ids, q["query"]
