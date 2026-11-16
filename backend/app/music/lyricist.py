"""Prompt design + output parsing for the AI Lyricist."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from . import lyric_prompts as lp
from .presets import SUBSTYLES

@dataclass
class SectionTask:
    index: int
    name: str
    type: str
    bars: int
    previous_text: str = ""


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
    return lp.SYSTEM[code].format(
        genre=ctx.genre, label=st["label"], bpm=ctx.bpm, key=ctx.key, sound=ctx.prompt, flow=st["flow"],
        adlibs=", ".join(f"({a})" for a in st["adlibs"][:3]), example=lp.EXAMPLES[code])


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
    if task.previous_text.strip():
        parts.append(req["previous"] + task.previous_text.strip())
    ask = req["ask"].format(name=task.name, bars=task.bars, pairs=pairs(task.bars))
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


def live_preview(raw: str) -> str:
    """Partial stream -> displayable text (drop the trailing FLOW line)."""
    return "\n".join(l for l in raw.splitlines()
                     if not (_FLOW.match(l.strip()) or _RHYME_PLAN.match(l.strip()) or _NOTE.match(l)))


def retry_prompt(ctx: SongContext, task: SectionTask) -> str:
    """Second attempt after a refusal or wrong format, in the selected language."""
    return lp.REQUEST[lp.lang(ctx.language)]["retry"].format(bars=task.bars, name=task.name)
