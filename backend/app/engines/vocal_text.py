"""Phonetic clean-up of lyrics before they reach ACE-Step / YuE2.

Only the text sent to the vocal engines changes; the Lyricist editor keeps the
original bars. Pure functions, unit-tested in ``tests/test_vocal_text.py``."""
from __future__ import annotations

import re
import unicodedata

_FLOW_LINE = re.compile(r"^\s*\**\s*flow\s*\**\s*:", re.I)
_ADLIB = re.compile(r"\([^)]*\)|\*[^*\n]*\*|\[[^\]]*\]")
_APOSTROPHE = re.compile(r"['’‘`´]")
_NOISE = re.compile(r"[\"“”«»()\[\]*_~#]")
_EDGE_PUNCT = ",.;:!?…-– "
_MULTI_PUNCT = re.compile(r"\s*[!?]{2,}")

# Common Italian proparoxytones ("sdrucciole"): a stress mark on the tonic vowel keeps the singer
# from stretching the penultimate one ("sinonimo" -> "sinònimo"); words stay whole.
_SDRUCCIOLE = """
sinònimo anònimo ànima mùsica sùbito ùltimo àttimo lìbero fràgile làcrima
bàttito brìvido nùmero pàgina règola ìsola fàvola tàvolo pòpolo sècolo càmera
lèttera època sìmbolo tìtolo spìrito mèrito débito crédito òrdine lìmite
immàgine orìgine fùlmine màrgine pólvere cénere gióvane àngelo diàvolo dèmone
miràcolo perìcolo spettàcolo ostàcolo capìtolo màcchina telèfono micròfono
satèllite cómplice vìttima màssimo mìnimo òttimo pèssimo pròssimo mèdico pùbblico
polìtico crìtico ùnico màgico tòssico clàssico pànico cìnico lògico tràgico
lùcido stùpido ràpido tìmido ùmido sòlido tènero pòvero àgile fàcile ùtile
inùtile débole nòbile mòbile
""".split()
_NO_INFLECTION = {"subito"}
_NOT_SDRUCCIOLE = {"tenere"}

# Common words vocal models tend to mis-stress (added as they get reported): the explicit
# tonic vowel pins the stress the same way the sdrucciole marks do ("lotta" -> "lòtta",
# so it is not sung "lottà"). Inflected forms are derived like the sdrucciole.
_PINNED = """
òmbra àlba guèrra tèrra sèra vèra lòtta nòtte fìtta gròtta scrìtta infìnita ferìta ferìte guarìta
mòrte sòrte fòrte pòrta vìta fìne lùce vòce cròce pàce gènte mènte sènte pèlle sòtto frèdda lènta
cièlo fùoco bùio vuòto suòno cuòre amòre fiòre dolòre onòre terròre colòre silènzio insième
gelàto spietàto desolàto dimenticàto bruciàto bruciàre scappàre gridàre
cède vède brìlla cròlla sòffoca scènde pòsa càrne gàbbia fiàmma tormènta
abìsso nessùno invisìbili insopportàbile consùma pèso sàngue piànto spènti sentimènti
scintìlla risvèglia càmmino oscùro confìne immòndo profòndo brucìano contìnua finìsce guarìsce
uscìta infèrno debolèzze
""".split()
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


_FORMS = {_plain(f): f for f in _SDRUCCIOLE + _PINNED}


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
    word = m.group(0)  # known sdrucciole win over accents from the user or the Fonetica Pro pass
    form = _stressed(word)
    if form is None and "-" not in word:  # merged elision ("nellanima") or compounds: stress a known suffix ("nellànima")
        for i in range(1, len(word) - 3):
            key = _plain(word[i:])
            if key in _FORMS:  # direct dictionary hits only: inflected suffixes guess too much
                form = word[:i] + _FORMS[key]
                break
    return _keep_case(word, form) if form else word


def italian_stress(line: str) -> str:
    """Stress accents on known sdrucciole only, standard spelling kept (YuE2): anima -> ànima."""
    return _WORD.sub(_stress_word, line)


def italian_to_phonetic(line: str) -> str:
    """Respell Italian for English-trained vocal models: stress on sdrucciole, then digraphs.

    sinonimo -> sinònimo, che -> ke, ghiaccio -> giaccio, sogno -> sonyo, figli -> filyi,
    famiglia -> familya, scena -> shena, lascia -> lasha, forza -> fortsa."""
    out = italian_stress(line)
    for pattern, repl in _DIGRAPHS:
        out = pattern.sub(lambda m, r=repl: _keep_case(m.group(0), r), out)
    return out


def clean_line(line: str, keep_apostrophes: bool = False) -> list[str]:
    """One editor bar -> the same whole bar (never split) without ad-libs, FLOW notes, end
    punctuation and (Italian only) apostrophes; ``[]`` when nothing singable is left.

    Italian elisions are merged, not spaced ("l'anima" -> "lanima"): a lone letter would be
    sung as its name, while the fused word keeps the natural pronunciation."""
    if _FLOW_LINE.match(line):
        return []
    text = _ADLIB.sub(" ", line)
    text = _NOISE.sub(" ", text if keep_apostrophes else _APOSTROPHE.sub("", text))
    text = " ".join(_MULTI_PUNCT.sub(".", text).split()).strip(_EDGE_PUNCT)
    return [text] if text else []


RESPELL = {"": lambda b: b, "stress": italian_stress, "phonetic": italian_to_phonetic}


def voice_line(line: str, respell: str = "", keep_apostrophes: bool = False) -> list[str]:
    """One editor bar -> engine bars closed by a full stop (clean, scanned rhyme ending).

    ``respell``: "" keeps the text, "stress" accents sdrucciole (YuE2), "phonetic" also
    rewrites digraphs (ACE-Step); ``keep_apostrophes`` for English/French (j'écris, don't)."""
    return [f"{RESPELL[respell](b)}." for b in clean_line(line, keep_apostrophes)]


def voice_lines(text: str, respell: str = "", keep_apostrophes: bool = False) -> list[str]:
    """Whole section text -> list of engine-ready bars (empty lines dropped).

    AABB couplet phrasing: the first bar of each couplet ends with ``,`` (suspension,
    the rhyme is still open) and the second with ``.`` (closure on the rhyming word);
    a trailing unpaired bar closes with ``.``."""
    bars = [b for line in text.splitlines() for b in clean_line(line, keep_apostrophes)]
    last = len(bars) - 1
    return [f"{RESPELL[respell](b)}{'.' if i == last or i % 2 else ','}"
            for i, b in enumerate(bars)]
