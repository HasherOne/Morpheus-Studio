"""Prompt design + output parsing for the AI Lyricist."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from . import lyric_prompts as lp
from .presets import SUBSTYLES

HOOK_BARS = 4
BAR_WORDS, HOOK_WORDS = "5-8", "7-9"

@dataclass
class SectionTask:
    index: int
    name: str
    type: str
    bars: int
    previous_text: str = ""
    keep: list[str] = field(default_factory=list)  # "Completa": bars already written, only ``bars`` more are asked


@dataclass
class SongContext:
    substyle: str
    genre: str
    bpm: int
    key: str
    prompt: str
    theme: str
    language: str  # "it" | "en" | "fr"
    sections: list[dict[str, Any]] = field(default_factory=list)  # name/type/bars/text of the whole song

    @property
    def style(self) -> dict[str, Any]:
        return SUBSTYLES.get(self.substyle, SUBSTYLES["melodic_trap"])


def system_prompt(ctx: SongContext) -> str:
    """End-Word First ghostwriter rules in the selected language (IT/EN/FR).

    The model plans perfect-rhyme end words on a hidden ``RIME:``/``RHYMES:``/``RIMES:`` line, then
    writes 5-8 word bars in AABB couplets, one story from Intro to Outro, only in that language."""
    st, code = ctx.style, lp.lang(ctx.language)
    tone = lp.TONE[code].get(ctx.substyle, lp.TONE[code]["melodic_trap"])
    return lp.SYSTEM[code].format(
        genre=ctx.genre, label=st["label"], bpm=ctx.bpm, key=ctx.key, sound=ctx.prompt, flow=st["flow"],
        tone=tone, cadence=cadence(ctx.bpm, code),
        adlibs=", ".join(f"({a})" for a in st["adlibs"][:3]), example=lp.EXAMPLES[code])


def cadence(bpm: float, code: str) -> str:
    """Delivery hint from the tempo: on-beat (< 100), mid (100-124), half-time trap (>= 125)."""
    bpm = float(bpm or 140)
    return lp.CADENCE[code][0 if bpm < 100 else 1 if bpm < 125 else 2]


def section_bars(kind: str, bars: int) -> int:
    """A Chorus is a 4-bar hook, not a narrative verse; other sections keep their bar count."""
    return min(bars, HOOK_BARS) if kind == "chorus" else bars


def hook_plan(types: list[str], targets: list[int]) -> tuple[list[int], dict[int, int]]:
    """Whole-song writing: only the first targeted Chorus is written, later ones copy its hook.

    Returns (sections to write, {copied chorus index: source chorus index})."""
    choruses = [i for i in targets if types[i] == "chorus"]
    if len(choruses) < 2:
        return list(targets), {}
    copies = {i: choruses[0] for i in choruses[1:]}
    return [i for i in targets if i not in copies], copies


def bar_lines(text: str) -> list[str]:
    """Non-empty editor lines of a section (the bars a "Completa" request keeps)."""
    return [line.strip() for line in text.splitlines() if line.strip() and not _FLOW.match(line.strip())]


def complete_task(index: int, name: str, kind: str, bars: int, text: str) -> SectionTask | None:
    """"Completa": keep the written bars and ask only the missing ones up to the planned
    bar count (a 4-bar hook in an 8-bar Chorus can be extended); ``None`` if already full."""
    keep = bar_lines(text)
    missing = bars - len(keep)
    return SectionTask(index, name, kind, missing, keep=keep) if missing > 0 else None


def pairs(bars: int) -> int:
    """End-word rhyme pairs needed for ``bars`` bars (an odd last bar still gets a pair)."""
    return max(1, (bars + 1) // 2)


def user_prompt(ctx: SongContext, task: SectionTask) -> str:
    """Per-section request: theme (any language), rest of the song, bar and rhyme-pair count."""
    code = lp.lang(ctx.language)
    req = lp.REQUEST[code]
    others = [
        f"[{s['name']}]\n{s['text'].strip()}"
        for i, s in enumerate(ctx.sections)
        if i != task.index and s.get("text", "").strip()
    ]
    parts = [req["theme"].format(theme=ctx.theme or req["free"])]
    if others:
        parts.append(req["others"] + "\n\n".join(others)[-1800:])
    if task.previous_text.strip() and not task.keep:
        parts.append(req["previous"] + task.previous_text.strip())
    words = HOOK_WORDS if task.type == "chorus" else BAR_WORDS
    if task.keep:
        parts.append(req["have"] + "\n".join(task.keep))
        ask = req["complete"].format(name=task.name, bars=task.bars, pairs=pairs(task.bars), words=words)
        if len(task.keep) % 2:
            ask += req["odd"].format(word=end_word(task.keep[-1]))
    else:
        ask = req["ask"].format(name=task.name, bars=task.bars, pairs=pairs(task.bars), words=words)
    parts.append(f"{lp.BRIEFS[code].get(task.type, '')}\n{ask}")
    return "\n\n".join(parts)


def messages(ctx: SongContext, task: SectionTask) -> list[dict[str, str]]:
    """System rules + one short example exchange (pins the output format) + the real request."""
    code = lp.lang(ctx.language)
    ex_user, plan, flow = lp.DEMO[code]
    bars = "\n".join(line.rstrip(",.;") for line in lp.EXAMPLES[code].splitlines())
    return [
        {"role": "system", "content": system_prompt(ctx)},
        {"role": "user", "content": ex_user},
        {"role": "assistant", "content": f"{plan}\n{bars}\n{flow}"},
        {"role": "user", "content": user_prompt(ctx, task)},
    ]


_NUMBERING = re.compile(r"^\s*(?:(?:barra|bar|riga|line)\s*\d{1,2}\s*[\.\):\-]?|\d{1,2}\s*[\.\):\-]|[-*•>]\s+)\s*", re.I)
_LABEL = re.compile(r"^\s*[\[(]?\s*(intro|outro|strofa|verse|ritornello|chorus|hook|bridge|ponte|pre-?chorus)\b[^\n]*?[\])]?\s*:?\s*$", re.I)
_FLOW = re.compile(r"^\s*#*\s*\**\s*flow\s*\**\s*:\s*(.+)$", re.I)
_RHYME_PLAN = re.compile(r"^\s*#*\s*\**\s*(rime|rhymes|rimes)\s*\**\s*:", re.I)
# Markdown headings, rules and whole-line notes like "(versione nuova)" / "*Ecco la strofa*"
_NOTE = re.compile(r"^\s*(#|---|===|\*\*\*|\(.*\)\s*$|\[.*\]\s*$|\*[^*].*\*\s*$|\*\*.*\*\*\s*$)")
_CHATTER = re.compile(
    r"^(mi dispiace|non posso|non sono in grado|se invece|se vuoi|per[oò],|tuttavia|ecco|certo|spero|nota:|"
    r"i'?m sorry|sorry|i can'?t|i cannot|i won'?t|however|here (is|are)|sure|note:|hope|"
    r"désolé|je ne peux pas|voici|bien sûr|cependant|remarque :?)\b",
    re.I,
)


def parse(raw: str, bars: int) -> tuple[list[str], str]:
    lines: list[str] = []
    flow = ""
    for line in raw.splitlines():
        line = line.strip().strip("\u200b")
        if not line:
            continue
        m = _FLOW.match(line)
        if m:
            flow = m.group(1).strip().strip("*").strip()
            continue
        if _RHYME_PLAN.match(line) or _NOTE.match(line) or _LABEL.match(line) or line.startswith("```"):
            continue
        if _CHATTER.match(line) or line.endswith(":"):
            continue
        line = _NUMBERING.sub("", line)
        line = line.strip().strip('"“”').replace("**", "")
        if line:
            lines.append(line)
    return lines[:bars] if bars > 0 else lines, flow


def live_preview(raw: str, keep: list[str] | None = None) -> str:
    """Partial stream -> displayable text (drop the trailing FLOW line), after any kept bars."""
    return "\n".join([*(keep or []), *(l for l in raw.splitlines()
                     if not (_FLOW.match(l.strip()) or _RHYME_PLAN.match(l.strip()) or _NOTE.match(l)))])


_TAIL_NOISE = re.compile(r"\([^)]*\)|\*[^*]*\*|\[[^\]]*\]")
# English spellings of the same sound, so street/heat and night/bite count as rhymes
_EN_SOUNDS = (("ea", "ee"), ("ite", "ight"), ("yte", "ight"))
_ACCENTED = "àèéìíòóùú"


def end_word(line: str) -> str:
    """Last word of a bar, lower case, ad-libs and punctuation removed (accents kept)."""
    words = re.findall(r"[^\W\d_]+", _TAIL_NOISE.sub(" ", line).lower())
    return words[-1] if words else ""


def rhymes(a: str, b: str, code: str = "it") -> bool:
    """Spelling check of a perfect rhyme: the end words share their last 3 letters (2 when one has
    fewer than 4), or the same final stressed vowel (città/realtà). Identical words never rhyme."""
    a, b = end_word(a), end_word(b)
    if not a or not b or a == b:
        return False
    if a[-1] in _ACCENTED or b[-1] in _ACCENTED:
        return a[-1] in _ACCENTED and b[-1] in _ACCENTED and _plain(a[-1]) == _plain(b[-1])
    a, b = _plain(a), _plain(b)
    if code == "en":
        for src, dst in _EN_SOUNDS:
            a, b = a.replace(src, dst), b.replace(src, dst)
    n = 3 if min(len(a), len(b)) >= 4 else 2
    return a[-n:] == b[-n:]


def _plain(word: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", word) if not unicodedata.combining(c))


def unrhymed(lines: list[str], code: str = "it", start: int = 0) -> list[tuple[int, int]]:
    """AABB couplets (0-based line indices) whose end words do not rhyme; an odd last bar is free.
    ``start``: ignore couplets that end before that line (the bars kept by "Completa")."""
    return [(i, i + 1) for i in range(0, len(lines) - 1, 2)
            if i + 1 >= start and not rhymes(lines[i], lines[i + 1], code)]


def _new_couplets(task: SectionTask, lines: list[str], code: str) -> tuple[list[str], list[tuple[int, int]]]:
    full = [*task.keep, *lines]
    return full, unrhymed(full, code, len(task.keep))


def score(task: SectionTask, lines: list[str], code: str = "it") -> tuple[bool, int]:
    """Rank two attempts: complete enough first, then fewer broken couplets."""
    return len(lines) >= max(1, task.bars // 2), -len(_new_couplets(task, lines, code)[1])


def retry_prompt(ctx: SongContext, task: SectionTask, lines: list[str] | None = None) -> str | None:
    """Second (and last) attempt, in the selected language: after a refusal or wrong format, or
    naming the couplets that do not rhyme. ``None`` when the bars are fine."""
    code = lp.lang(ctx.language)
    if lines is None or len(lines) < max(1, task.bars // 2):
        return lp.REQUEST[code]["retry"].format(bars=task.bars, name=task.name)
    full, bad = _new_couplets(task, lines, code)
    if not bad:
        return None
    named = ", ".join(f"{end_word(full[i])}/{end_word(full[j])}" for i, j in bad)
    return lp.RHYME_RETRY[code].format(pairs=named, name=task.name, bars=task.bars)
