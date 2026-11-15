"""Phonetic clean-up of lyrics before they reach ACE-Step / YuE2.

Only the text sent to the vocal engines changes; the Lyricist editor keeps the
original bars. Pure functions, unit-tested in ``tests/test_vocal_text.py``."""
from __future__ import annotations

import re

MAX_WORDS = 9
_FLOW_LINE = re.compile(r"^\s*\**\s*flow\s*\**\s*:", re.I)
_ADLIB = re.compile(r"\([^)]*\)|\*[^*\n]*\*|\[[^\]]*\]")
_APOSTROPHE = re.compile(r"['’‘`´]")
_NOISE = re.compile(r"[\"“”«»()\[\]*_~#]")
_EDGE_PUNCT = ",.;:!?…-– "


def _break_at(words: list[str]) -> int:
    """Split index nearest the middle, preferring a word that ends with a comma."""
    mid = len(words) / 2
    commas = [i + 1 for i, w in enumerate(words[:-1]) if w.endswith((",", ";", ":"))]
    return min(commas, key=lambda i: abs(i - mid)) if commas else round(mid)


def split_long(line: str, max_words: int = MAX_WORDS) -> list[str]:
    """Break a bar longer than ``max_words`` words into balanced shorter bars."""
    words = line.split()
    if len(words) <= max_words:
        return [line] if words else []
    cut = _break_at(words)
    return split_long(" ".join(words[:cut]), max_words) + split_long(" ".join(words[cut:]), max_words)


def voice_line(line: str) -> list[str]:
    """One editor bar -> engine bars: no ad-libs/FLOW, no apostrophes, comma at the end."""
    if _FLOW_LINE.match(line):
        return []
    text = _NOISE.sub(" ", _APOSTROPHE.sub(" ", _ADLIB.sub(" ", line)))
    text = " ".join(text.split())
    return [f"{part.strip(_EDGE_PUNCT)}," for part in split_long(text)
            if part.strip(_EDGE_PUNCT)]


def voice_lines(text: str) -> list[str]:
    """Whole section text -> list of engine-ready bars (empty lines dropped)."""
    return [bar for line in text.splitlines() for bar in voice_line(line)]
