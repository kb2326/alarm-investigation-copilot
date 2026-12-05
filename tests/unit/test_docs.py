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


CATALOG = ROOT / "docs/mcp-tool-catalog.md"


LABELS = ("Input", "Output", "**Errors:**", "**Example:**")


def missing_labels(body: str) -> list[str]:
    """The catalogue labels a tool section lacks."""
    return [label for label in LABELS if label not in body]


def test_missing_labels_flags_a_section_without_errors_or_example() -> None:
    complete = "| Input | Type |\nOutput: x\n**Errors:** y\n**Example:** `f()`"
    assert missing_labels(complete) == []
    assert missing_labels(complete.replace("**Example:**", "Example")) == ["**Example:**"]
    assert missing_labels("Errors and Example are mentioned in prose") == list(LABELS)


async def test_tool_catalog_lists_every_mcp_tool() -> None:
    """Every registered MCP tool, and search_procedures, has a complete section (DOC-03)."""
    from alarm_mcp.server import build_server
    from alarm_mcp.settings import Settings

    server = build_server(Settings(mcp_server_token="unused", _env_file=None))  # type: ignore[call-arg]
    names = {t.name for t in (await server.list_tools())}
    assert len(names) == 12
    doc = CATALOG.read_text(encoding="utf-8")
    for name in sorted(names | {"search_procedures"}):
        parts = doc.split(f"### `{name}`", 1)
        assert len(parts) == 2, f"{name} has no heading in the catalogue"
        body = parts[1].split("\n### ", 1)[0].split("\n## ", 1)[0]
        assert missing_labels(body) == [], f"{name} section lacks {missing_labels(body)}"
