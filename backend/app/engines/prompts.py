"""Turn a project (style settings + AI Lyricist sections) into engine inputs.

Pure functions: no I/O, no torch, unit-tested in ``tests/test_engines.py``."""
from __future__ import annotations

import re
from typing import Any

from ..music.presets import SUBSTYLES
from .vocal_text import anchor_pause, voice_lines

_TAGS = {"intro": "Intro", "verse": "Verse", "chorus": "Chorus", "bridge": "Bridge",
         "outro": "Outro"}
_NAME_TYPES = (("ritornello", "chorus"), ("hook", "chorus"), ("chorus", "chorus"),
               ("strofa", "verse"), ("verse", "verse"), ("ponte", "bridge"),
               ("bridge", "bridge"), ("intro", "intro"), ("outro", "outro"))
YUE_DICTION_IT = ("natural italian vocals, relaxed conversational flow, "
                  "every syllable articulated, dry lead vocal")
PHRASING = "steady rhythmic pocket, clean phrasing"
RAGE_IT_VOCAL = ("hard aggressive Italian rap vocals, powerful clear diction, heavy rhythmic flow, "
                 "no vocal distortion, no screaming, no autotune")
NUMETAL_IT_VOCAL = ("intense Italian nu metal vocals, rhythmic rap verses, melodic anthemic choruses, "
                    "clear diction, no screaming, no autotune")
SUBSTYLE_VOCAL_IT = {"rage_trap": RAGE_IT_VOCAL, "nu_metal_trap": NUMETAL_IT_VOCAL}
DICTION = {"it": "clear articulated Italian vocals, natural phrasing, crisp diction, front-center lead vocal",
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
    vocal_line = SUBSTYLE_VOCAL_IT.get(settings.get("substyle", "")) if language == "it" else None
    if vocals:
        parts.append(vocal_line or f"male rap vocals, {DICTION.get(language, DICTION['it'])}, {PHRASING}")
    else:
        parts.append("instrumental, no vocals")
    return ", ".join(p.strip() for p in parts if p and p.strip())


def section_tag(sec: dict[str, Any]) -> str:
    """Standard English tag ([Verse], [Chorus]...) from the section type, else its Italian name."""
    kind = sec.get("type")
    if kind not in _TAGS:
        name = str(sec.get("name", "")).lower()
        kind = next((t for key, t in _NAME_TYPES if key in name), "verse")
    return _TAGS[kind]


def engine_lines(project: dict[str, Any], text: str, engine: str = "ace_step") -> list[str]:
    """Section text -> vocal-engine bars. Italian gets stress accents only (standard spelling,
    no fake phonetic respelling: ACE-Step 1.5 reads it better and digraph hacks caused glitches);
    English and French only the shared clean-up, apostrophes kept."""
    if lyrics_language(project) != "it":
        return voice_lines(text, keep_apostrophes=True)
    return voice_lines(text, "stress")


def lyrics_sections(project: dict[str, Any], engine: str = "ace_step") -> list[tuple[str, list[str]]]:
    """Ordered (tag, engine-ready lines) pairs from the AI Lyricist editor, empty ones dropped.

    Intro lines stay under ``[Intro]``: they belong to the intro and moving them into the
    first Verse makes the verse start early, attached to the intro."""
    out: list[tuple[str, list[str]]] = []
    for sec in project.get("lyrics", {}).get("sections", []):
        lines = engine_lines(project, sec.get("text", ""), engine)
        if lines:
            out.append((section_tag(sec), lines))
    lang = project.get("lyrics", {}).get("language", "it")
    if engine == "yue":
        out = [(tag, split_long_bars(lines, lang=lang)) for tag, lines in out]
    if lang in _BREATH_LANGS:
        out = [(tag, [internal_breath(line, lang) for line in lines]) for tag, lines in out]
        out = [(tag, anchor_pause(lines, lang)) for tag, lines in out]
    breathe_between_sections([tag for tag, _ in out], [lines for _, lines in out])
    return out


def breathe_between_sections(tags: list[str], lines: list[list[str]]) -> None:
    """End the last sung line of every section but the final one with ``...`` (in place):
    a held breath that separates intro/verse/chorus/outro instead of running them together."""
    sung = [i for i, block in enumerate(lines) if block]
    for i in sung[:-1]:
        lines[i][-1] = lines[i][-1].rstrip(".,…!?") + "..."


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


# A bar past ~18 syllables is still sung in ~2 bars: the model rushes and eats
# syllables. Splitting it into two half-lines gives the singer air — the editor
# text is untouched; only the tagged text sent to YuE2 changes. Medium bars
# (12-18) stay one line and get an internal breath comma instead (internal_breath).
YUE_MAX_SYLLABLES = 18


_WEAK_END = {
    "it": {
        "a", "di", "da", "in", "con", "su", "per", "tra", "fra", "e", "ed", "o", "ma",
        "se", "che", "il", "lo", "la", "i", "gli", "le", "un", "una", "del", "della",
        "nel", "nella", "sul", "non", "più", "come", "quando", "dove",
        "mi", "ti", "si", "ci", "vi", "ne", "li",
    },
    "en": {
        "a", "an", "the", "to", "of", "in", "on", "at", "for", "with", "by", "from",
        "and", "or", "but", "as", "if", "than", "that", "this", "these", "those",
        "my", "your", "his", "her", "our", "their", "its", "me", "you", "him", "us",
        "them", "be", "is", "are", "was", "were", "do", "does", "did", "have", "has",
        "had", "will", "would", "can", "could", "shall", "should", "may", "might",
        "must", "not", "no", "so", "just", "like", "i", "we", "he", "she", "it", "they",
    },
    "fr": {
        "le", "la", "les", "un", "une", "des", "de", "du", "à", "au", "aux", "en",
        "dans", "sur", "sous", "pour", "par", "avec", "sans", "et", "ou", "mais",
        "que", "qui", "quoi", "dont", "où", "comme", "si", "ne", "pas", "plus",
        "je", "tu", "il", "elle", "nous", "vous", "ils", "elles", "me", "te", "se",
        "ce", "ces", "son", "sa", "ses", "mon", "ma", "mes", "ton", "ta", "tes",
        "leur", "leurs", "ni", "chez", "vers", "entre", "y", "là",
    },
}
_WEAK_START = {
    "it": {"e", "ed", "o", "ma", "che", "se", "né"},
    "en": {"and", "or", "but", "so", "yet", "that", "if"},
    "fr": {"et", "ou", "mais", "que", "qui", "si", "ni"},
}
_PREPS = {
    "it": {
        "di", "a", "da", "in", "con", "su", "per", "tra", "fra", "del", "dello",
        "della", "dei", "nel", "nello", "nella", "sul", "sullo", "sulla", "al",
        "allo", "alla", "dal", "dallo", "dalla", "col", "coi",
    },
    "en": {
        "of", "to", "in", "on", "at", "for", "with", "by", "from", "into", "onto",
        "upon", "about", "against", "between", "through", "during", "before",
        "after", "under", "over", "without", "within", "toward", "towards",
        "behind", "beneath", "beside", "besides", "beyond", "near", "across",
        "around", "along", "among",
    },
    "fr": {
        "de", "du", "des", "à", "au", "aux", "en", "dans", "sur", "sous", "pour",
        "par", "avec", "sans", "chez", "entre", "vers", "avant", "après", "contre",
        "pendant", "depuis", "jusque", "selon", "malgré", "hormis", "sauf",
    },
}
# Words that naturally OPEN a phrase after a breath (relative clauses, adverbials).
_BREATH_START = {
    "it": _WEAK_START["it"] | {
        "come", "quando", "dove", "mentre", "insieme", "però", "poi", "dopo", "senza",
        "dentro", "fuori", "sotto", "sopra", "dietro", "contro", "verso", "fino",
        "anche", "pure", "ancora", "sempre", "mai", "già", "non", "qui", "là", "quasi",
    },
    "en": _WEAK_START["en"] | {
        "when", "where", "while", "though", "although", "because", "unless", "until",
        "as", "like", "than", "then", "now", "still", "even", "never", "always",
        "again", "inside", "outside", "under", "over", "behind", "beyond", "without",
        "within", "toward", "through", "across", "once", "almost", "nearly",
    },
    "fr": _WEAK_START["fr"] | {
        "quand", "où", "comme", "si", "donc", "car", "alors", "encore", "déjà",
        "jamais", "toujours", "même", "aussi", "sans", "sous", "sur", "dans",
        "entre", "vers", "contre", "après", "avant", "presque", "plus", "puis",
        "tandis", "lorsque", "puisque", "parce",
    },
}
_BREATH_LANGS = set(_BREATH_START)
_BREATH_MIN_SYLLABLES = 11   # bars longer than this get an internal breath comma
_BREATH_TAIL = (4, 8)        # syllables after the breath: the short landing tail


def _pick(table: dict[str, set[str]], lang: str) -> set[str]:
    return table.get(lang, table["it"])


def internal_breath(line: str, lang: str = "it") -> str:
    """Insert a ``,`` micro-suspense inside a long bar just before the landing tail
    (4-8 syllables): "della mia anima, perdutamente". Prefers the latest boundary
    after a content word and before relative/adverbial starters; never after a
    function word or before a preposition. Bars already carrying a comma keep it."""
    if line.endswith("..."):
        end, body = "...", line[:-3]
    elif line[-1:] in ",.!?":
        end, body = line[-1], line[:-1]
    else:
        end, body = "", line
    words = body.split()
    if len(words) < 4 or "," in body or syllable_count(body) <= _BREATH_MIN_SYLLABLES:
        return line
    weak_end, breath_start, preps = (_pick(_WEAK_END, lang), _pick(_BREATH_START, lang),
                                     _pick(_PREPS, lang))
    total, acc, cut, best = syllable_count(body), 0, 0, 1e9
    for i in range(1, len(words)):
        acc += syllable_count(words[i - 1])
        tail = total - acc
        score = 0.0 if _BREATH_TAIL[0] <= tail <= _BREATH_TAIL[1] else min(abs(tail - 4), abs(tail - 8))
        if words[i - 1].rstrip(",").lower() in weak_end:
            score += 5
        if words[i].lower() in breath_start:
            score -= 2
        if words[i].lower() in preps:
            score += 3
        if acc < 3 or tail < 3:
            score += 4
        if score <= best:  # ties -> the LATER boundary wins: closer to the landing word
            cut, best = i, score
    if not cut:
        return line
    return " ".join(words[:cut]).rstrip(",") + ", " + " ".join(words[cut:]) + end


def split_long_bars(lines: list[str], max_syllables: int = YUE_MAX_SYLLABLES,
                    lang: str = "it") -> list[str]:
    """Halve bars over ``max_syllables`` at a word boundary near the mid-syllable
    point (preferring an existing comma). The first half ends with ``,`` (a
    continuation breath), the second keeps the bar's rhyming end word.

    Cuts that leave the first half dangling on a function word ("...da,") are
    penalized hard: the model completes them with invented words."""
    out: list[str] = []
    for line in lines:
        if line.endswith("..."):
            end, body = "...", line[:-3]
        elif line[-1:] in ",.!?":
            end, body = line[-1], line[:-1]
        else:
            end, body = ".", line.rstrip(" .,…")
        words = body.split()
        if len(words) < 3 or syllable_count(body) <= max_syllables:
            out.append(line)
            continue
        weak_end, weak_start = _pick(_WEAK_END, lang), _pick(_WEAK_START, lang)
        commas = [i for i in range(1, len(words)) if words[i - 1].endswith(",")]
        if commas:
            cut = commas[-1]  # the writer's comma marks the breath: split there
        else:
            half = syllable_count(body) / 2
            cut, best, acc = 1, 1e9, 0
            for i in range(1, len(words)):
                acc += syllable_count(words[i - 1])
                score = abs(acc - half)
                if words[i - 1].rstrip(",").lower() in weak_end:
                    score *= 4
                if words[i].lower() in weak_start:
                    score *= 2
                if score < best:
                    cut, best = i, score
        out.append(" ".join(words[:cut]).rstrip(",") + ",")
        out.append(" ".join(words[cut:]).rstrip(".,") + end)
    return out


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
ACE_MIN_S, ACE_MAX_S = 10.0, 600.0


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
    breathe_between_sections([s["tag"] for s in out], [s["lines"] for s in out])
    return out


def ace_seconds(project: dict[str, Any]) -> float:
    """ACE-Step Beat + Voce length for the whole song in one continuous pass.

    Bars at the project tempo + 2.5 s per sung line (syllable-scaled for long verses)
    + a 6-bar intro pad, with the 35 % safety margin / 4.5 s-per-line floor."""
    sections = song_sections(project)
    bar_s = bar_seconds(project["settings"])
    all_lines = [line for s in sections for line in s["lines"]]
    seconds = (sum(s["bars"] for s in sections) * bar_s
               + INTRO_PAD_BARS * bar_s
               + sum(SECONDS_PER_LINE * line_length_factor(line) for line in all_lines))
    seconds = safe_seconds(seconds, len(all_lines))
    return round(min(ACE_MAX_S, max(ACE_MIN_S, seconds)), 2)
