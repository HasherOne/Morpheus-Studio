"""Phonetic clean-up of lyrics before they reach ACE-Step / YuE2.

Only the text sent to the vocal engines changes; the Lyricist editor keeps the
original bars. Pure functions, unit-tested in ``tests/test_vocal_text.py``."""
from __future__ import annotations

import re
import unicodedata

MAX_WORDS = 9
_FLOW_LINE = re.compile(r"^\s*\**\s*flow\s*\**\s*:", re.I)
_ADLIB = re.compile(r"\([^)]*\)|\*[^*\n]*\*|\[[^\]]*\]")
_APOSTROPHE = re.compile(r"['’‘`´]")
_NOISE = re.compile(r"[\"“”«»()\[\]*_~#]")
_EDGE_PUNCT = ",.;:!?…-– "

# Common Italian proparoxytones ("sdrucciole"): stress mark + hyphen up to the stressed syllable,
# so the singer does not stretch the penultimate vowel ("sinonimo" -> "si-nò-nimo").
_SDRUCCIOLE = """
si-nò-nimo a-nò-nimo à-nima mù-sica sù-bito ùl-timo àt-timo lì-bero frà-gile là-crima
bàt-tito brì-vido nù-mero pà-gina rè-gola ì-sola fà-vola tà-volo pò-polo sè-colo cà-mera
lèt-tera è-poca sìm-bolo tì-tolo spì-rito mè-rito dé-bito cré-dito òr-dine lì-mite
im-mà-gine o-rì-gine fùl-mine màr-gine pól-vere cé-nere gió-vane àn-gelo dià-volo dè-mone
mi-rà-colo pe-rì-colo spet-tà-colo o-stà-colo ca-pì-tolo màc-china te-lè-fono mi-crò-fono
sa-tèl-lite cóm-plice vìt-tima màs-simo mì-nimo òt-timo pès-simo pròs-simo mè-dico pùb-blico
po-lì-tico crì-tico ù-nico mà-gico tòs-sico clàs-sico pà-nico cì-nico lò-gico trà-gico
lù-cido stù-pido rà-pido tì-mido ù-mido sò-lido tè-nero pò-vero à-gile fà-cile ù-tile
i-nù-tile dé-bole nò-bile mò-bile
""".split()
_NO_INFLECTION = {"subito"}
_NOT_SDRUCCIOLE = {"tenere"}
_WORD = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
_V = "aeiouàèéìíòóùú"
_DIGRAPHS = [
    (re.compile(rf"sci(?=[{_V}])", re.I), "sh"),
    (re.compile(r"sc(?=[eièéì])", re.I), "sh"),
    (re.compile(r"ch(?=[eièéì])", re.I), "k"),
    (re.compile(r"gh(?=[eièéì])", re.I), "g"),
    (re.compile(rf"gli(?=[{_V}])", re.I), "ly"),
    (re.compile(r"gli", re.I), "lyi"),
    (re.compile(r"gn", re.I), "ny"),
    (re.compile(r"zz?", re.I), "ts"),
]


def _plain(word: str) -> str:
    """Lower-case word without accents or hyphens (dictionary key)."""
    decomposed = unicodedata.normalize("NFD", word.replace("-", "").lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


_FORMS = {_plain(f): f for f in _SDRUCCIOLE}


def _stressed(word: str) -> str | None:
    """Dictionary form of an inflected sdrucciola (anime -> à-nime), None if unknown."""
    key = _plain(word)
    if key in _FORMS:
        return _FORMS[key]
    if key in _NOT_SDRUCCIOLE:
        return None
    for cut, endings in ((1, "aeio"), (2, ("he", "hi"))):
        base = next((key[:-cut] + v for v in "aeio" if key[:-cut] + v in _FORMS), None)
        if base and base not in _NO_INFLECTION and key[-cut:] in endings:
            if cut == 2 and not base[:-1].endswith(("c", "g")):
                continue
            return _FORMS[base][:-1] + key[-cut:]
    return None


def _keep_case(src: str, new: str) -> str:
    return new[:1].upper() + new[1:] if src[:1].isupper() else new


def _stress_word(m: re.Match[str]) -> str:
    word = m.group(0)
    if any(unicodedata.combining(c) for c in unicodedata.normalize("NFD", word)):
        return word  # already accented (by the user or the Fonetica Pro pass)
    form = _stressed(word)
    return _keep_case(word, form) if form else word


def italian_to_phonetic(line: str) -> str:
    """Respell Italian for English-trained vocal models: stress on sdrucciole, then digraphs.

    sinonimo -> si-nò-nimo, che -> ke, ghiaccio -> giaccio, sogno -> sonyo, figli -> filyi,
    famiglia -> familya, scena -> shena, lascia -> lasha, forza -> fortsa."""
    out = _WORD.sub(_stress_word, line)
    for pattern, repl in _DIGRAPHS:
        out = pattern.sub(lambda m, r=repl: _keep_case(m.group(0), r), out)
    return out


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


def clean_line(line: str) -> list[str]:
    """One editor bar -> short bars without ad-libs, FLOW notes, apostrophes or end punctuation."""
    if _FLOW_LINE.match(line):
        return []
    text = _NOISE.sub(" ", _APOSTROPHE.sub(" ", _ADLIB.sub(" ", line)))
    text = " ".join(text.split())
    return [part.strip(_EDGE_PUNCT) for part in split_long(text) if part.strip(_EDGE_PUNCT)]


def voice_line(line: str, phonetic: bool = False) -> list[str]:
    """One editor bar -> engine bars ending with a breath comma (Italian respelling if asked)."""
    return [f"{italian_to_phonetic(b) if phonetic else b}," for b in clean_line(line)]


def voice_lines(text: str, phonetic: bool = False) -> list[str]:
    """Whole section text -> list of engine-ready bars (empty lines dropped)."""
    return [bar for line in text.splitlines() for bar in voice_line(line, phonetic)]
