"""Fonetica Pro: optional Ollama pass that marks Italian stress before ACE-Step / YuE2.

The LLM may only add stress accents (hyphens it inserts are removed): each rewritten line is
compared letter by letter with the original and dropped if anything else changed.
The editor text is never modified; a project copy goes to the vocal engines."""
from __future__ import annotations

import copy
import re
import unicodedata
from typing import Any, Callable

from starlette.concurrency import run_in_threadpool

from ..core.memory_manager import memory_manager
from .vocal_text import clean_line

SYSTEM = (
    "Sei un fonetista italiano che prepara testi rap per un cantante sintetico. Ricevi righe numerate. "
    "Riscrivi OGNI riga con le stesse identiche parole, nello stesso ordine: non aggiungere, togliere, "
    "correggere o tradurre nulla.\n"
    "- Metti solo l'accento grafico (à è é ì ò ó ù) sulla vocale tonica delle parole sdrucciole "
    "e di quelle con accento incerto; ogni parola resta intera e unita.\n"
    "- VIETATO usare trattini '-' dentro le parole o spezzarle in sillabe.\n"
    "- Esempi: nuvole -> nùvole, perdona -> perdòna, sinonimo -> sinònimo, musica -> mùsica, "
    "ultimo -> ùltimo, battito -> bàttito, subito -> sùbito.\n"
    "- Le parole di una o due sillabe restano come sono.\n"
    "Rispondi solo con le righe numerate nel formato 'N. testo', senza commenti."
)
_BAD_ACCENT = re.compile(r"(^|\s)[àá](?=\s|$)", re.M)  # the preposition "a" never takes an accent
_INNER_HYPHEN = re.compile(r"(?<=\w)-(?=\w)")
_NUMBERED = re.compile(r"^\s*\**\s*(\d+)\s*[.):]\s*(.+?)\s*$")


def section_lines(project: dict[str, Any]) -> list[list[str]]:
    """Cleaned bars (no ad-libs/apostrophes) of every Lyricist section, in order."""
    return [[b for line in sec.get("text", "").splitlines() for b in clean_line(line)]
            for sec in project.get("lyrics", {}).get("sections", [])]


def messages(lines: list[str]) -> list[dict[str, str]]:
    """Chat messages asking the LLM to accent the numbered bars."""
    body = "\n".join(f"{i + 1}. {line}" for i, line in enumerate(lines))
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": body}]


def skeleton(text: str) -> str:
    """Letters only: lower-case, no accents, hyphens or punctuation (validation key)."""
    plain = unicodedata.normalize("NFD", text.lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z]+", " ", plain.replace("-", "")).split())


def merge(original: list[str], raw: str) -> tuple[list[str], int]:
    """Accented line where the LLM kept the same letters, else the original; returns (lines, accepted)."""
    found = {int(m.group(1)): m.group(2) for m in map(_NUMBERED.match, raw.splitlines()) if m}
    out, accepted = [], 0
    for i, line in enumerate(original):
        cand = _BAD_ACCENT.sub(lambda m: m.group(1) + "a", found.get(i + 1, "").strip(" ,.;"))
        if "-" not in line:
            cand = _INNER_HYPHEN.sub("", cand)
        if cand and skeleton(cand) == skeleton(line):
            out.append(cand)
            accepted += cand != line
        else:
            out.append(line)
    return out, accepted


def with_lines(project: dict[str, Any], per_section: list[list[str]]) -> dict[str, Any]:
    """Project copy whose Lyricist sections hold the given bars (original untouched)."""
    clone = copy.deepcopy(project)
    for sec, lines in zip(clone.get("lyrics", {}).get("sections", []), per_section):
        sec["text"] = "\n".join(lines)
    return clone


async def accent_project(project: dict[str, Any], model: str | None,
                         update: Callable[[float, str], None]) -> tuple[dict[str, Any], str]:
    """Run the Lyricist node once over all bars; returns (engine project, status note).

    Falls back to the unchanged project when Ollama or the model is unavailable."""
    node = memory_manager.get("lyricist")
    if model and model != node.model and memory_manager.active_node != "lyricist":
        node.model = model
    ok, reason = await run_in_threadpool(node.status, True)
    if not ok:
        return project, f"Fonetica Pro saltata: {reason or 'Ollama non attivo'}"
    per_section = section_lines(project)
    flat = [line for lines in per_section for line in lines]
    if not flat:
        return project, ""
    update(0.02, f"Fonetica Pro · {node.model} accenta {len(flat)} righe")
    async with memory_manager.activate("lyricist") as n:
        raw, _ = await run_in_threadpool(n.write, messages(flat), None, temperature=0.1,
                                         num_predict=40 * len(flat) + 64)
    accented, accepted = merge(flat, raw)
    it = iter(accented)
    regrouped = [[next(it) for _ in lines] for lines in per_section]
    return with_lines(project, regrouped), f"Fonetica Pro: {accepted}/{len(flat)} righe accentate"
