"""The architecture diagram is exported from the handbook page (ARCH-02, DOC-02)."""

from pathlib import Path

from scripts.export_diagram import extract_svg

ROOT = Path(__file__).resolve().parents[2]
HANDBOOK = ROOT / "docs/handbook/index.html"
DIAGRAM = ROOT / "docs/architecture-diagram.svg"


def test_diagram_matches_handbook() -> None:
    html = HANDBOOK.read_text(encoding="utf-8")
    assert extract_svg(html) == DIAGRAM.read_text(encoding="utf-8")


def test_diagram_is_standalone() -> None:
    svg = DIAGRAM.read_text(encoding="utf-8")
    assert 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "var(--" not in svg
    assert "<style>" in svg


def test_diagram_keeps_every_numbered_step() -> None:
    svg = DIAGRAM.read_text(encoding="utf-8")
    for step in "12345678":
        assert f">{step}</text>" in svg
