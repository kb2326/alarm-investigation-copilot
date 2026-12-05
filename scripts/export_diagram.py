"""Export the request-flow diagram from the handbook page as a standalone SVG.

The handbook styles the figure with page CSS and CSS variables. GitHub shows an SVG file as an
image, so neither works there. This script copies the figure, adds the namespace, a white
background and the few styles it needs with fixed colours.

Run `uv run python scripts/export_diagram.py`, then `npm run diagram` in apps/frontend for the PNG.
A unit test fails when the committed SVG no longer matches the handbook (ARCH-02, DOC-02).
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HANDBOOK = ROOT / "docs/handbook/index.html"
OUTPUT = ROOT / "docs/architecture-diagram.svg"

INK = "#101418"
MUTE = "#4a535b"
RED = "#d81f12"
WHITE = "#ffffff"
WIDTH = 1110
HEIGHT = 640

STYLE = f"""<style>
svg{{color:{INK}}}
text{{font:13px Inter,"Segoe UI",Helvetica,Arial,sans-serif;fill:{INK}}}
.t{{font-weight:600;font-size:14px}}
.s{{font-size:12px;fill:{MUTE}}}
.badge circle{{fill:{INK}}}
.badge text{{fill:{WHITE};font-weight:700;font-size:12px;text-anchor:middle}}
</style>"""

_SVG = re.compile(r'<svg class="arch"[^>]*>.*?</svg>', re.DOTALL)
_OPEN = re.compile(r'<svg class="arch"')


def extract_svg(html: str) -> str:
    """Return the first `<svg class="arch">` of the page as a standalone SVG document."""
    found = _SVG.search(html)
    if found is None:
        raise ValueError('no <svg class="arch"> in the page')
    svg = found.group(0)
    svg = _OPEN.sub(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}"',
        svg,
        count=1,
    )
    svg = svg.replace("var(--red)", RED).replace("var(--mute)", MUTE)
    # Dedent the lines inside the figure so the file reads as plain SVG.
    lines = [line.strip() for line in svg.splitlines()]
    background = f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{WHITE}"/>'
    lines.insert(1, STYLE)
    lines.insert(2, background)
    return "\n".join(lines) + "\n"


def main() -> None:
    OUTPUT.write_text(extract_svg(HANDBOOK.read_text(encoding="utf-8")), encoding="utf-8")


if __name__ == "__main__":
    main()
