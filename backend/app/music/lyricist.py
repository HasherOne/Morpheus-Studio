"""Prompt design + output parsing for the AI Lyricist."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .presets import SUBSTYLES

SECTION_BRIEF_IT = {
    "intro": "Intro: poche barre d'atmosfera, frasi corte e dirette che presentano il mood.",
    "verse": "Strofa: racconto concreto e punchline, immagini reali, niente frasi fatte.",
    "chorus": "Ritornello: hook semplice e cantabile, frasi brevi, ripeti la frase chiave almeno due volte.",
    "bridge": "Bridge: cambio di prospettiva o di emozione, ritmo diverso dalle strofe.",
    "outro": "Outro: chiusura, riprendi un'immagine del ritornello.",
}
SECTION_BRIEF_EN = {
    "intro": "Intro: a few short, direct, atmospheric bars that set the mood.",
    "verse": "Verse: concrete storytelling and punchlines, real imagery, no clichés.",
    "chorus": "Chorus: simple singable hook, short phrases, repeat the key line at least twice.",
    "bridge": "Bridge: shift of perspective or emotion, different rhythm from the verses.",
    "outro": "Outro: closure, echo an image from the chorus.",
}

STYLE_EXAMPLE_IT = (
    "Cresciuto dove il cemento non lascia passare il sole,\n"
    "ho trasformato la fame in rime e queste parole.\n"
    "Nessuno ci ha regalato niente dentro questo posto,\n"
    "ora ci prendiamo tutto quanto a qualsiasi costo."
)
STYLE_EXAMPLE_EN = (
    "Grew up where the concrete never let the sunlight through,\n"
    "turned the hunger into bars, now every word is true.\n"
    "Nobody gave us nothing in the place that we were from,\n"
    "now we're taking all of it, no matter what's to come."
)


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
    language: str  # "it" | "en"
    sections: list[dict[str, Any]] = field(default_factory=list)  # name/type/bars/text of the whole song

    @property
    def style(self) -> dict[str, Any]:
        return SUBSTYLES.get(self.substyle, SUBSTYLES["melodic_trap"])


def system_prompt(ctx: SongContext) -> str:
    """Ghostwriter persona + rhyme/ad-lib rules. No syllable quota: the UI counter is advisory."""
    st = ctx.style
    adlibs = ", ".join(f"({a})" for a in st["adlibs"][:3])
    if ctx.language == "en":
        return (
            f"You are a ghostwriter for modern {ctx.genre} artists, specialised in {st['label']}. "
            "You write original lyrics for songs meant to be released: this is creative, artistic work.\n"
            f"Beat: {ctx.bpm} BPM, key {ctx.key}. Sound: {ctx.prompt}. Flow reference: {st['flow']}\n"
            "Rules:\n"
            "- Reply ONLY with the bars, one bar per line. No titles, numbering, labels, preambles or explanations.\n"
            "- Write like a real modern rapper: raw, direct, visual, believable. Everyday words and real slang; "
            "no poetic or archaic words, never invent words just to rhyme.\n"
            "- Natural rhymes: couplets (AABB) or alternating (ABAB). The rhyme must sound right out loud; "
            "never rhyme a word with itself.\n"
            f"- Ad-libs are rare: at most one every 4 lines, in parentheses at the end of the line, e.g. {adlibs}. "
            "Many bars have none.\n"
            "- Keep each bar short enough to rap on the beat, but meaning comes before syllable counting.\n"
            "- After the last bar write one final line starting with 'FLOW:' with a short delivery tip.\n"
            f"Style reference (tone and rhyme quality, do not copy it):\n{STYLE_EXAMPLE_EN}"
        )
    return (
        f"Sei un ghostwriter della scena {ctx.genre} italiana moderna, specializzato in {st['label']}. "
        "Scrivi testi originali per brani destinati alla pubblicazione: è un lavoro creativo e artistico.\n"
        f"Beat: {ctx.bpm} BPM, tonalità {ctx.key}. Sound: {ctx.prompt}. Riferimento di flow: {st['flow']}\n"
        "Regole:\n"
        "- Rispondi SOLO con le barre in italiano, una barra per riga. Niente titoli, numeri, etichette, "
        "premesse o spiegazioni.\n"
        "- Scrivi come un vero rapper italiano di oggi: crudo, diretto, visivo, credibile. Parole di tutti i giorni "
        "e slang reale; zero parole auliche, poetiche o antiquate, non inventare mai parole per far rima.\n"
        "- Rime naturali baciate (AABB) o alternate (ABAB). La rima deve suonare bene ad alta voce; "
        "non far rimare una parola con se stessa.\n"
        f"- Ad-libs con estrema parsimonia: al massimo uno ogni 4 righe, tra parentesi a fine riga, es. {adlibs}. "
        "Molte barre non ne hanno.\n"
        "- Barre abbastanza corte da rappare a tempo, ma il senso viene prima del conteggio delle sillabe.\n"
        "- Dopo l'ultima barra scrivi una riga finale che inizia con 'FLOW:' con un consiglio breve di interpretazione "
        "(cadenza, pause, doppie, dove accentare).\n"
        f"Esempio dello stile richiesto (tono e qualità delle rime, non copiarlo):\n{STYLE_EXAMPLE_IT}"
    )


def user_prompt(ctx: SongContext, task: SectionTask) -> str:
    it = ctx.language != "en"
    brief = (SECTION_BRIEF_IT if it else SECTION_BRIEF_EN).get(task.type, "")
    others = [
        f"[{s['name']}]\n{s['text'].strip()}"
        for i, s in enumerate(ctx.sections)
        if i != task.index and s.get("text", "").strip()
    ]
    parts: list[str] = []
    if it:
        parts.append(f"Tema del brano: {ctx.theme or 'libero, coerente con il sottogenere'}.")
        if others:
            parts.append("Resto del brano già scritto (mantieni coerenza di tema e personaggio, non ripetere le stesse rime):\n" + "\n\n".join(others)[-1800:])
        if task.previous_text.strip():
            parts.append(f"Versione precedente di questa sezione, da RISCRIVERE completamente con barre nuove e migliori:\n{task.previous_text.strip()}")
        parts.append(f"{brief}\nScrivi la sezione \"{task.name}\": esattamente {task.bars} barre.")
    else:
        parts.append(f"Song theme: {ctx.theme or 'free, consistent with the subgenre'}.")
        if others:
            parts.append("Rest of the song already written (keep theme and persona consistent, avoid reusing rhymes):\n" + "\n\n".join(others)[-1800:])
        if task.previous_text.strip():
            parts.append(f"Previous version of this section, REWRITE it completely with new, better bars:\n{task.previous_text.strip()}")
        parts.append(f"{brief}\nWrite the section \"{task.name}\": exactly {task.bars} bars.")
    return "\n\n".join(parts)


def _bare(text: str) -> str:
    """Example bars without line-end punctuation, matching the requested output format."""
    return "\n".join(line.rstrip(",.;") for line in text.splitlines())


_EXAMPLE = {
    "it": (
        "Tema del brano: la fame di farcela partendo da zero.\n\n"
        "Strofa: racconto concreto e punchline.\nScrivi la sezione \"Esempio\": esattamente 4 barre.",
        _bare(STYLE_EXAMPLE_IT)
        + "\nFLOW: entra in levare, calca l'ultima parola di ogni barra e respira prima dello snare.",
    ),
    "en": (
        "Song theme: hunger to make it from nothing.\n\n"
        "Verse: concrete storytelling and punchlines.\nWrite the section \"Example\": exactly 4 bars.",
        _bare(STYLE_EXAMPLE_EN)
        + "\nFLOW: come in on the off-beat, lean on the last word of each bar, breathe before the snare.",
    ),
}


def messages(ctx: SongContext, task: SectionTask) -> list[dict[str, str]]:
    """System rules + one short example exchange (pins the output format) + the real request."""
    ex_user, ex_bars = _EXAMPLE["en" if ctx.language == "en" else "it"]
    return [
        {"role": "system", "content": system_prompt(ctx)},
        {"role": "user", "content": ex_user},
        {"role": "assistant", "content": ex_bars},
        {"role": "user", "content": user_prompt(ctx, task)},
    ]


_NUMBERING = re.compile(r"^\s*(?:(?:barra|bar|riga|line)\s*\d{1,2}\s*[\.\):\-]?|\d{1,2}\s*[\.\):\-]|[-*•>]\s+)\s*", re.I)
_LABEL = re.compile(r"^\s*[\[(]?\s*(intro|outro|strofa|verse|ritornello|chorus|hook|bridge|ponte|pre-?chorus)\b[^\n]*?[\])]?\s*:?\s*$", re.I)
_FLOW = re.compile(r"^\s*\**\s*flow\s*\**\s*:\s*(.+)$", re.I)
_CHATTER = re.compile(
    r"^(mi dispiace|non posso|non sono in grado|se invece|se vuoi|per[oò],|tuttavia|ecco|certo|spero|nota:|"
    r"i'?m sorry|sorry|i can'?t|i cannot|i won'?t|however|here (is|are)|sure|note:|hope)\b",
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
        if _LABEL.match(line) or line.startswith("```"):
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
    return "\n".join(l for l in raw.splitlines() if not _FLOW.match(l.strip()))


def retry_prompt(ctx: SongContext, task: SectionTask) -> str:
    if ctx.language == "en":
        return (f"That is not the requested format. It is a song lyric for an artistic release. "
                f"Write now only the {task.bars} bars of \"{task.name}\", one per line, then the FLOW: line.")
    return (f"Non è il formato richiesto. È il testo di una canzone per una pubblicazione artistica. "
            f"Scrivi ora solo le {task.bars} barre di \"{task.name}\", una per riga, poi la riga FLOW:.")
