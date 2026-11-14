"""Prompt design + output parsing for the AI Lyricist."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .presets import SUBSTYLES

SECTION_BRIEF_IT = {
    "intro": "Intro: poche barre d'atmosfera, frasi corte, quasi parlate, che presentano il mood. Molti ad-libs.",
    "verse": "Strofa: racconto e punchline, rime multisillabiche e interne fitte, immagini concrete, niente frasi fatte.",
    "chorus": "Ritornello: hook orecchiabile e cantabile, frasi brevi, ripeti la frase chiave almeno due volte, facile da ricordare.",
    "bridge": "Bridge: cambio di prospettiva o di emozione, ritmo diverso dalle strofe.",
    "outro": "Outro: chiusura, riprendi un'immagine del ritornello, sfuma con ad-libs.",
}
SECTION_BRIEF_EN = {
    "intro": "Intro: a few atmospheric, almost spoken bars that set the mood. Lots of ad-libs.",
    "verse": "Verse: storytelling and punchlines, dense multisyllabic and internal rhymes, concrete imagery, no clichés.",
    "chorus": "Chorus: catchy singable hook, short phrases, repeat the key line at least twice.",
    "bridge": "Bridge: shift of perspective or emotion, different rhythm from the verses.",
    "outro": "Outro: closure, echo an image from the chorus, fade out with ad-libs.",
}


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
    st = ctx.style
    lo, hi = st.get("syllables", [8, 14])
    adlibs = ", ".join(f"({a})" for a in st["adlibs"])
    if ctx.language == "en":
        return (
            f"You are a professional {ctx.genre} songwriter specialised in {st['label']}. "
            "You write original lyrics for songs meant to be released: this is creative, artistic work.\n"
            f"Beat: {ctx.bpm} BPM, key {ctx.key}. Sound: {ctx.prompt}. Flow reference: {st['flow']}\n"
            "Rules:\n"
            "- Reply ONLY with the bars, one bar per line. No titles, no numbering, no 'Bar 1:', no labels, preambles or explanations.\n"
            f"- Every bar has about {lo}-{hi} syllables so it sits on the beat.\n"
            "- Real end rhymes in couplets (AABB): pick a rhyme sound and end both bars of the couplet on it "
            "(e.g. pocket/rocket). Add internal and multisyllabic rhymes.\n"
            f"- Put ad-libs in parentheses at the end of some bars, e.g. {adlibs}.\n"
            "- Direct, energetic, original language for this subgenre; concrete imagery (city, ambition, hunger for success, "
            "comeback, emotions). No rhyming the same word twice.\n"
            "- After the last bar write one final line starting with 'FLOW:' with a short delivery tip "
            "(cadence, pauses, where to double, triplets, etc.)."
        )
    return (
        f"Sei un autore professionista di testi {ctx.genre} italiani, specializzato in {st['label']}. "
        "Scrivi testi originali per brani musicali destinati alla pubblicazione: è un lavoro creativo e artistico.\n"
        f"Beat: {ctx.bpm} BPM, tonalità {ctx.key}. Sound: {ctx.prompt}. Riferimento di flow: {st['flow']}\n"
        "Regole:\n"
        "- Rispondi SOLO con le barre in italiano, una barra per riga. Niente titoli, numeri, 'Barra 1:', etichette, "
        "premesse o spiegazioni.\n"
        f"- Ogni barra ha circa {lo}-{hi} sillabe, così cade a tempo sul beat.\n"
        "- Rime finali vere a coppie (AABB): scegli un suono di rima (es. -ento, -ata, -ore) e chiudi le due barre della coppia "
        "con parole che finiscono con quel suono (es. momento/vento, strada/scalata). Aggiungi rime interne e multisillabiche.\n"
        f"- Metti gli ad-libs tra parentesi alla fine di alcune barre, es. {adlibs}.\n"
        "- Linguaggio diretto, energico e originale da scena rap italiana; immagini concrete (città, ambizione, fame di "
        "successo, riscatto, emozioni), slang credibile, niente frasi da tema scolastico. "
        "Non far rimare una parola con se stessa.\n"
        "- Dopo l'ultima barra scrivi una riga finale che inizia con 'FLOW:' con un consiglio breve di interpretazione "
        "(cadenza, pause, doppie, terzine, dove accentare)."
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


_EXAMPLE = {
    "it": (
        "Tema del brano: la fame di farcela partendo da zero.\n\n"
        "Strofa: racconto e punchline.\nScrivi la sezione \"Esempio\": esattamente 4 barre.",
        "Partito dal blocco con le tasche bucate (yeah)\n"
        "Ora la mia fame fa rumore in tutte le strade\n"
        "Notti sul quaderno, la penna sopra il momento (uh)\n"
        "Chi rideva ieri adesso parla col vento\n"
        "FLOW: entra in levare, doppia l'ultima parola di ogni barra e respira prima dello snare.",
    ),
    "en": (
        "Song theme: hunger to make it from nothing.\n\n"
        "Verse: storytelling and punchlines.\nWrite the section \"Example\": exactly 4 bars.",
        "Started on the block with the holes in my pocket (yeah)\n"
        "Now the hunger in my chest is a rocket\n"
        "Late nights with the pen, couldn't stop it (uh)\n"
        "Same ones that laughed now be watching me profit\n"
        "FLOW: come in on the off-beat, double the last word of each bar, breathe before the snare.",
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
