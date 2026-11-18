"""Turn a project (style settings + AI Lyricist sections) into engine inputs.

Pure functions: no I/O, no torch, unit-tested in ``tests/test_engines.py``."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..music.presets import SUBSTYLES
from .vocal_text import voice_lines

_TAGS = {"intro": "Intro", "verse": "Verse", "chorus": "Chorus", "bridge": "Bridge",
         "outro": "Outro"}
_NAME_TYPES = (("ritornello", "chorus"), ("hook", "chorus"), ("chorus", "chorus"),
               ("strofa", "verse"), ("verse", "verse"), ("ponte", "bridge"),
               ("bridge", "bridge"), ("intro", "intro"), ("outro", "outro"))
YUE_DICTION_IT = "italian rap, clear italian pronunciation, dry lead vocal, no vocal ad-libs"
PHRASING = "steady rhythmic pocket, clean phrasing"
RAGE_IT_VOCAL = ("hard aggressive Italian rap vocals, powerful clear diction, heavy rhythmic flow, "
                 "no vocal distortion, no screaming, no autotune")
DICTION = {"it": "clear articulated Italian vocals, crisp diction, front-center lead rap vocal",
           "en": "clear articulated English vocals, crisp diction, front-center lead rap vocal",
           "fr": "french rap, clear french pronunciation, rhythmic trap flow, dry lead vocal"}


def song_seconds(settings: dict[str, Any]) -> float:
    """Arrangement length from structure bars at the project tempo (4/4)."""
    bars = sum(int(s.get("bars", 0)) for s in settings.get("structure", [])) or 32
    return bars * 4 * 60.0 / max(60, int(settings.get("bpm", 140)))


def caption(settings: dict[str, Any], vocals: bool, language: str = "it") -> str:
    """Comma-separated style caption shared by MusicGen, ACE-Step and YuE2."""
    st = SUBSTYLES.get(settings.get("substyle", ""), {})
    parts = [settings.get("genre", "Trap").lower(), st.get("label", ""), st.get("prompt", "")]
    if settings.get("prompt"):
        parts.append(settings["prompt"])
    parts.append(f"{settings.get('bpm', 140)} bpm, {settings.get('key', 'C Minor')}")
    if vocals and language == "it" and settings.get("substyle") == "rage_trap":
        parts.append(RAGE_IT_VOCAL)
    else:
        parts.append(f"male rap vocals, {DICTION.get(language, DICTION['it'])}, {PHRASING}" if vocals
                     else "instrumental, no vocals")
    return ", ".join(p.strip() for p in parts if p and p.strip())


def section_tag(sec: dict[str, Any]) -> str:
    """Standard English tag ([Verse], [Chorus]...) from the section type, else its Italian name."""
    kind = sec.get("type")
    if kind not in _TAGS:
        name = str(sec.get("name", "")).lower()
        kind = next((t for key, t in _NAME_TYPES if key in name), "verse")
    return _TAGS[kind]


def engine_lines(project: dict[str, Any], text: str, engine: str = "ace_step") -> list[str]:
    """Section text -> vocal-engine bars; Italian gets digraph respelling on ACE-Step only,
    English and French only the shared clean-up, apostrophes kept (no Italian respelling).

    YuE2's tokenizer reads standard Italian spelling better, so it only gets stress accents."""
    if lyrics_language(project) != "it":
        return voice_lines(text, keep_apostrophes=True)
    return voice_lines(text, "stress" if engine == "yue" else "phonetic")


def lyrics_sections(project: dict[str, Any], engine: str = "ace_step") -> list[tuple[str, list[str]]]:
    """Ordered (tag, engine-ready lines) pairs from the AI Lyricist editor, empty ones dropped.

    YuE2 treats ``[Intro]`` as instrumental and would push its lines into the next Chorus,
    so it gets an empty Intro and the Intro lines open the first ``[Verse]``."""
    out: list[tuple[str, list[str]]] = []
    for sec in project.get("lyrics", {}).get("sections", []):
        lines = engine_lines(project, sec.get("text", ""), engine)
        if lines:
            out.append((section_tag(sec), lines))
    if engine == "yue":
        out = yue_empty_intro(out)
    breathe_before_chorus([tag for tag, _ in out], [lines for _, lines in out])
    return out


def yue_empty_intro(sections: list[tuple[str, list[str]]]) -> list[tuple[str, list[str]]]:
    """Intro lines -> start of the first Verse (a new Verse if none), leading ``[Intro]`` left empty."""
    intro = [line for tag, lines in sections if tag == "Intro" for line in lines]
    rest = [(tag, lines) for tag, lines in sections if tag != "Intro"]
    if not intro:
        return rest
    verse = next((i for i, (tag, _) in enumerate(rest) if tag == "Verse"), None)
    if verse is None:
        rest.insert(0, ("Verse", intro))
    else:
        rest[verse] = ("Verse", intro + rest[verse][1])
    return [("Intro", []), *rest]


def breathe_before_chorus(tags: list[str], lines: list[list[str]]) -> None:
    """End the last sung line before each ``[Chorus]`` with a ``...`` pause (in place)."""
    prev_tag, prev = "", None
    for tag, block in zip(tags, lines):
        if tag == "Chorus" and prev and prev_tag != "Chorus":
            prev[-1] = prev[-1].rstrip(".,") + "..."
        if block:
            prev_tag, prev = tag, block


def tagged_lyrics(project: dict[str, Any], engine: str = "ace_step") -> str:
    """Lyrics as ``[Verse]\\nline.`` blocks separated by a blank line.

    YuE2 also gets a closing empty ``[Outro]`` (followed by two blank lines) so the vocal stops
    and only the music fades; with no Outro lyrics an ``[Instrumental]`` block comes first, so the
    voice stays silent over the closing beat."""
    sections = lyrics_sections(project, engine)
    blocks = ["\n".join([f"[{tag}]", *lines]) for tag, lines in sections]
    if engine == "yue" and blocks:
        if all(tag != "Outro" for tag, _ in sections):
            blocks.append("[Instrumental]")
        blocks.append("[Outro]\n\n")
    return "\n\n".join(blocks)


# ----------------------------------------------------------------- safety margin
SAFETY_MARGIN, SAFE_LINE_S, SAFE_EXTRA_S = 1.35, 4.5, 12.0


def safe_seconds(base: float, lines: int, extra: float = SAFE_EXTRA_S) -> float:
    """Planned length + 35 %, never less than 4.5 s per sung line + ``extra`` (intro, pauses, fade)."""
    return max(base * SAFETY_MARGIN, lines * SAFE_LINE_S + extra)


# ----------------------------------------------------------------- YuE2 timing
YUE_INTRO_S, YUE_OUTRO_S, YUE_MIN_LINE_S, YUE_BARS_PER_LINE = 4.0, 4.0, 2.2, 2


def yue_line_seconds(bpm: float) -> float:
    """YuE2 sings about one lyric line every 2 bars (4/4); never less than 2.2 s."""
    return max(YUE_MIN_LINE_S, YUE_BARS_PER_LINE * 4 * 60 / float(bpm or 140))


# Long verses (13-17 syllables, Hard/Rage Trap) need more air time per line or the vocal
# eats syllables and rushes the rhymes; bars up to 11 syllables keep the base cost.
SYL_BASE = 11
SYL_MAX_FACTOR = 1.8
_VOWELS = re.compile(r"[aeiouàèéìíòóùúâêîôûäëïöü]")


def syllable_count(line: str) -> int:
    """Rough sung-syllable estimate: one vowel sound per syllable."""
    return max(1, len(_VOWELS.findall(line.lower())))


def line_length_factor(line: str, base: int = SYL_BASE) -> float:
    """1.0 for normal bars, up to ``SYL_MAX_FACTOR`` for long ones (never below 1)."""
    return min(SYL_MAX_FACTOR, max(1.0, syllable_count(line) / base))


def yue_line_cost(line: str, bpm: float) -> float:
    """Seconds one sung line occupies, scaled by its syllable count."""
    return yue_line_seconds(bpm) * line_length_factor(line)


def yue_seconds(lyrics: str, bpm: float) -> float:
    """YuE2 length from the sung lines: (4 s intro + per-line cost + 4 s fade) with the safety margin."""
    sung = [line.strip() for line in lyrics.splitlines() if line.strip() and not line.startswith("[")]
    total = YUE_INTRO_S + sum(yue_line_cost(line, bpm) for line in sung) + YUE_OUTRO_S
    return round(safe_seconds(total, len(sung)), 2)


def lyrics_language(project: dict[str, Any]) -> str:
    """ISO 639-1 code chosen in the Lyricist panel (defaults to Italian)."""
    lang = project.get("lyrics", {}).get("language") or "it"
    return lang if lang in DICTION else "it"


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
        lines = engine_lines(project, src.get("text", ""))
        out.append({"name": sec.get("name", ""), "tag": section_tag(sec),
                    "type": sec.get("type", "verse"), "bars": int(sec.get("bars", 0)),
                    "lines": lines})
    breathe_before_chorus([s["tag"] for s in out], [s["lines"] for s in out])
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
    """One ACE-Step call; the 12 s intro/pause/fade floor is counted once, on the first segment."""
    all_lines = [line for s in group for line in s["lines"]]
    seconds = (sum(s["bars"] for s in group) * bar_s
               + sum(SECONDS_PER_LINE * line_length_factor(line) for line in all_lines))
    if first:
        seconds += INTRO_PAD_BARS * bar_s
    seconds = safe_seconds(seconds, len(all_lines), SAFE_EXTRA_S if first else 0.0)
    lyrics = "\n\n".join(f"[{s['tag']}]\n" + "\n".join(s["lines"]) for s in group if s["lines"])
    return Segment([s["name"] for s in group], lyrics,
                   round(min(ACE_MAX_S, max(ACE_MIN_S, seconds)), 2))


def vocal_segments(project: dict[str, Any]) -> list[Segment]:
    """ACE-Step Beat + Voce plan.

    Each segment lasts (bars + 2.5 s per lyric line, plus a 6-bar instrumental pad on the
    first one) + 35 %, never less than 4.5 s per line (+12 s on the first one). Songs over 16 bars are split section by section
    (Intro+Verse 1, Chorus, Verse 2+Outro, ...); shorter ones render in one go."""
    sections = song_sections(project)
    bar_s = bar_seconds(project["settings"])
    if sum(s["bars"] for s in sections) <= SECTION_SPLIT_BARS:
        return [_segment(sections, bar_s, True)]
    return [_segment(g, bar_s, i == 0) for i, g in enumerate(_groups(sections))]
