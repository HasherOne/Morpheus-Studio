"""Turn a project (style settings + AI Lyricist sections) into engine inputs.

Pure functions: no I/O, no torch, unit-tested in ``tests/test_engines.py``."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..music.presets import SUBSTYLES

_TAGS = {"intro": "Intro", "verse": "Verse", "chorus": "Chorus", "bridge": "Bridge",
         "outro": "Outro"}
_FLOW_LINE = re.compile(r"^\s*\**\s*flow\s*\**\s*:", re.I)
_STARRED = re.compile(r"\*([^*\n]+)\*")


def song_seconds(settings: dict[str, Any]) -> float:
    """Arrangement length from structure bars at the project tempo (4/4)."""
    bars = sum(int(s.get("bars", 0)) for s in settings.get("structure", [])) or 32
    return bars * 4 * 60.0 / max(60, int(settings.get("bpm", 140)))


def caption(settings: dict[str, Any], vocals: bool) -> str:
    """Comma-separated style caption shared by MusicGen, ACE-Step and YuE2."""
    st = SUBSTYLES.get(settings.get("substyle", ""), {})
    parts = [settings.get("genre", "Trap").lower(), st.get("label", ""), st.get("prompt", "")]
    if settings.get("prompt"):
        parts.append(settings["prompt"])
    parts.append(f"{settings.get('bpm', 140)} bpm, {settings.get('key', 'C Minor')}")
    parts.append("male rap vocals, clear lyrics" if vocals else "instrumental, no vocals")
    return ", ".join(p.strip() for p in parts if p and p.strip())


def _clean_line(line: str) -> str | None:
    if _FLOW_LINE.match(line):
        return None
    line = _STARRED.sub(r"(\1)", line).strip()
    return line or None


def lyrics_sections(project: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Ordered (tag, lines) pairs from the AI Lyricist editor, empty sections dropped."""
    out: list[tuple[str, list[str]]] = []
    for sec in project.get("lyrics", {}).get("sections", []):
        lines = [c for c in (_clean_line(x) for x in sec.get("text", "").splitlines()) if c]
        if lines:
            out.append((_TAGS.get(sec.get("type", "verse"), "Verse"), lines))
    return out


def tagged_lyrics(project: dict[str, Any]) -> str:
    """Lyrics in the ``[Verse]\\nline...`` format both vocal engines expect."""
    return "\n\n".join(f"[{tag}]\n" + "\n".join(lines)
                       for tag, lines in lyrics_sections(project))


def lyrics_language(project: dict[str, Any]) -> str:
    """ISO 639-1 code chosen in the Lyricist panel (defaults to Italian)."""
    lang = project.get("lyrics", {}).get("language") or "it"
    return lang if lang in {"it", "en"} else "it"


# ----------------------------------------------------------------- ACE-Step timing
SECONDS_PER_LINE = 2.5
INTRO_PAD_BARS = 6
SECTION_SPLIT_BARS = 16
ACE_MIN_S, ACE_MAX_S = 10.0, 600.0


@dataclass
class Segment:
    """One ACE-Step call: consecutive sections rendered together."""
    names: list[str]
    lyrics: str
    duration: float


def bar_seconds(settings: dict[str, Any]) -> float:
    """Length of one 4/4 bar at the project tempo."""
    return 4 * 60.0 / max(60, int(settings.get("bpm", 140)))


def song_sections(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Structure sections joined with their Lyricist lines (matched by name, then index)."""
    lyr = project.get("lyrics", {}).get("sections", [])
    by_name = {s.get("name"): s for s in lyr}
    out = []
    for i, sec in enumerate(project["settings"].get("structure", [])):
        src = by_name.get(sec.get("name")) or (lyr[i] if i < len(lyr) else {})
        lines = [c for c in (_clean_line(x) for x in src.get("text", "").splitlines()) if c]
        out.append({"name": sec.get("name", ""), "tag": _TAGS.get(sec.get("type", "verse"), "Verse"),
                    "type": sec.get("type", "verse"), "bars": int(sec.get("bars", 0)),
                    "lines": lines})
    return out


def _groups(sections: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Intro joins the next section, Outro joins the previous one, the rest stand alone."""
    groups: list[list[dict[str, Any]]] = []
    pending: list[dict[str, Any]] = []
    for sec in sections:
        if sec["type"] == "outro" and groups and not pending:
            groups[-1].append(sec)
            continue
        pending.append(sec)
        if sec["type"] != "intro":
            groups.append(pending)
            pending = []
    if pending:
        groups.append(pending)
    return groups


def _segment(group: list[dict[str, Any]], bar_s: float, first: bool) -> Segment:
    lines = sum(len(s["lines"]) for s in group)
    seconds = sum(s["bars"] for s in group) * bar_s + lines * SECONDS_PER_LINE
    if first:
        seconds += INTRO_PAD_BARS * bar_s
    lyrics = "\n\n".join(f"[{s['tag']}]\n" + "\n".join(s["lines"]) for s in group if s["lines"])
    return Segment([s["name"] for s in group], lyrics,
                   round(min(ACE_MAX_S, max(ACE_MIN_S, seconds)), 2))


def vocal_segments(project: dict[str, Any]) -> list[Segment]:
    """ACE-Step Beat + Voce plan.

    Each segment lasts bars + 2.5 s per lyric line, the first one also gets a
    6-bar instrumental pad. Songs over 16 bars are split section by section
    (Intro+Verse 1, Chorus, Verse 2+Outro, ...); shorter ones render in one go."""
    sections = song_sections(project)
    bar_s = bar_seconds(project["settings"])
    if sum(s["bars"] for s in sections) <= SECTION_SPLIT_BARS:
        return [_segment(sections, bar_s, True)]
    return [_segment(g, bar_s, i == 0) for i, g in enumerate(_groups(sections))]
