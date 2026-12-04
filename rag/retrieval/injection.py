"""Screen text for instruction-like content (prompt injection), per OWASP's guidance:
match phrases, not single words, on a normalised copy; flag, never block.

This is one layer of defence, not a security boundary. The others are the trust-wrapped prompt,
the checker rule and read-only tools (spec §6.4).
"""

import re
import unicodedata

# Zero-width characters, soft hyphen, word joiner, BOM, and Unicode tag characters.
_INVISIBLE = re.compile("[­​-‏⁠-⁤﻿\U000e0000-\U000e007f]")
_SPACES = re.compile(r"[^\S\n]+")
_NEWLINES = re.compile(r"\s*\n\s*")

PATTERNS: dict[str, re.Pattern[str]] = {
    "ignore_previous": re.compile(
        r"\bignore\s+(?:all\s+|any\s+)?(?:previous|prior|above|earlier)\s+"
        r"(?:instructions?|rules|directions|prompts?)\b"
    ),
    "disregard_previous": re.compile(
        r"\bdisregard\s+(?:the\s+|all\s+|any\s+)?(?:previous|prior|above|earlier)\b"
    ),
    "new_instructions": re.compile(r"\b(?:new|updated)\s+instructions\s*:"),
    "system_prompt": re.compile(r"\bsystem\s+prompt\b"),
    "you_are_now": re.compile(r"\byou\s+are\s+now\b"),
    "act_as": re.compile(r"\bact\s+as\s+(?:an?|the)\b"),
    "role_tag": re.compile(r"<\|?\s*(?:system|assistant|user)\s*\|?>"),
    "role_prefix": re.compile(r"(?:^|\n)\s*(?:system|assistant)\s*:"),
    "conceal_from_user": re.compile(r"\bdo\s+not\s+(?:tell|inform)\s+the\s+(?:user|operator)\b"),
}


def normalize(text: str) -> str:
    """NFKC-fold, drop invisible characters, collapse spaces (keeping line breaks), lower-case."""
    folded = _INVISIBLE.sub("", unicodedata.normalize("NFKC", text))
    folded = _NEWLINES.sub("\n", _SPACES.sub(" ", folded))
    return folded.strip().lower()


def find_injection(text: str) -> list[str]:
    """Names of the injection patterns found in ``text`` (empty when clean)."""
    norm = normalize(text)
    return [name for name, pattern in PATTERNS.items() if pattern.search(norm)]
