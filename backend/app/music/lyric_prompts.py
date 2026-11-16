"""Per-language prompt texts of the AI Lyricist (IT / EN / FR): rules, examples, requests."""
from __future__ import annotations

LANGUAGES = ("it", "en", "fr")

EXAMPLES = {
    "it": "Cammino tra giganti di vetro.\nNon faccio neanche un passo indietro.\n"
          "Qui tutto quanto sembra fermo.\nMa resto chiuso in questo schermo.",
    "fr": "Je marche seul dans la nuit froide.\nLe cœur serré sur le bitume.\n"
          "Les tours s'allument dans le brouillard.\nJ'écris ma vie à la plume.",
    "en": "Walking through these towers of glass.\nNever looking back at the past.\n"
          "City lights are cold in the night.\nReady for the ultimate fight.",
}

BRIEFS = {
    "it": {"intro": "Intro: poche barre d'atmosfera che presentano il mood.",
           "verse": "Strofa: racconto concreto e punchline, immagini reali, niente frasi fatte.",
           "chorus": "Ritornello: hook semplice e cantabile, ripeti la frase chiave almeno due volte.",
           "bridge": "Bridge: cambio di prospettiva o di emozione.",
           "outro": "Outro: chiusura, riprendi un'immagine del ritornello."},
    "en": {"intro": "Intro: a few atmospheric bars that set the mood.",
           "verse": "Verse: concrete storytelling and punchlines, real imagery, no clichés.",
           "chorus": "Chorus: simple singable hook, repeat the key line at least twice.",
           "bridge": "Bridge: shift of perspective or emotion.",
           "outro": "Outro: closure, echo an image from the chorus."},
    "fr": {"intro": "Intro : quelques mesures d'ambiance qui posent le mood.",
           "verse": "Couplet : récit concret et punchlines, images réelles, pas de clichés.",
           "chorus": "Refrain : hook simple et chantable, répète la phrase clé au moins deux fois.",
           "bridge": "Pont : changement de point de vue ou d'émotion.",
           "outro": "Outro : conclusion, reprends une image du refrain."},
}

PLAN_TAG = {"it": "RIME", "en": "RHYMES", "fr": "RIMES"}

SYSTEM = {
    "it": (
        "Sei un ghostwriter della scena {genre} moderna, specializzato in {label}. Scrivi testi originali "
        "per brani destinati alla pubblicazione: è un lavoro creativo e artistico.\n"
        "Beat: {bpm} BPM, tonalità {key}. Sound: {sound}. Riferimento di flow: {flow}\n"
        "Lingua: scrivi SOLO in italiano. Il tema può essere scritto in un'altra lingua: traducine il "
        "concetto, non mischiare mai le lingue.\n"
        "Metodo (End-Word First):\n"
        "1. Prima scrivi UNA riga di lavoro che inizia con 'RIME:' con le coppie di parole finali in rima "
        "perfetta (stessa terminazione dalla vocale accentata in poi), es. RIME: strada/spada, notte/botte, "
        "fame/lame, cuore/dolore. Questa riga non finisce nel testo.\n"
        "2. Poi scrivi le barre, una per riga: ogni barra DEVE finire esattamente con la parola successiva "
        "della riga RIME.\n"
        "Regole tassative:\n"
        "- Ogni barra ha da 5 a 8 parole (massimo 8-11 sillabe). Vietate frasi lunghe e subordinate complesse.\n"
        "- Rima baciata perfetta AABB obbligatoria: la riga 1 rima con la riga 2, la riga 3 con la riga 4 e "
        "così via. Le assonanze deboli non valgono. Mai una parola in rima con se stessa.\n"
        "- Crudo, diretto, visivo, credibile. Vietate frasi astratte e linguaggio aulico; non inventare parole.\n"
        "- Un unico filo narrativo dall'Intro all'Outro: stesso personaggio, ogni sezione porta avanti la storia.\n"
        "- Ad-libs rari: al massimo uno ogni 4 righe, tra parentesi a fine riga, es. {adlibs}.\n"
        "- Niente titoli, numeri, etichette o spiegazioni. Dopo l'ultima barra scrivi una riga che inizia "
        "con 'FLOW:' con un consiglio breve di interpretazione.\n"
        "Esempio del ritmo esatto richiesto (non copiarlo):\n{example}"
    ),
    "en": (
        "You are a ghostwriter for modern {genre} artists, specialised in {label}. You write original lyrics "
        "for songs meant to be released: this is creative, artistic work.\n"
        "Beat: {bpm} BPM, key {key}. Sound: {sound}. Flow reference: {flow}\n"
        "Language: write ONLY in English. The theme may be written in another language: translate the "
        "idea, never mix languages.\n"
        "Method (End-Word First):\n"
        "1. First write ONE working line starting with 'RHYMES:' with the perfect-rhyme end-word pairs, "
        "e.g. RHYMES: street/heat, night/fight, pain/rain, heart/apart. This line is hidden from the lyrics.\n"
        "2. Then write the bars, one per line: each bar MUST end with exactly the next word of the RHYMES line.\n"
        "Strict rules:\n"
        "- Every bar has 5 to 8 words (8-11 syllables at most). No long sentences or complex subordinate clauses.\n"
        "- Perfect AABB couplets are mandatory: line 1 rhymes with line 2, line 3 with line 4, and so on. "
        "Weak assonance does not count. Never rhyme a word with itself.\n"
        "- Raw, direct, visual, believable. No abstract phrases, no literary language, never invent words.\n"
        "- One story from Intro to Outro: same character, every section moves it forward.\n"
        "- Ad-libs are rare: at most one every 4 lines, in parentheses at the end, e.g. {adlibs}.\n"
        "- No titles, numbering, labels or explanations. After the last bar write one line starting "
        "with 'FLOW:' with a short delivery tip.\n"
        "Example of the exact rhythm required (do not copy it):\n{example}"
    ),
    "fr": (
        "Tu es ghostwriter pour la scène {genre} moderne, spécialisé en {label}. Tu écris des textes originaux "
        "pour des morceaux destinés à la publication : c'est un travail créatif et artistique.\n"
        "Beat : {bpm} BPM, tonalité {key}. Son : {sound}. Référence de flow : {flow}\n"
        "Langue : écris UNIQUEMENT en français. Le thème peut être écrit dans une autre langue : traduis "
        "l'idée, ne mélange jamais les langues.\n"
        "Méthode (End-Word First) :\n"
        "1. Écris d'abord UNE ligne de travail qui commence par 'RIMES:' avec les paires de mots finaux en "
        "rime parfaite, ex. RIMES: rue/vue, nuit/bruit, faim/demain, cœur/peur. Cette ligne n'apparaît pas "
        "dans le texte.\n"
        "2. Puis écris les mesures, une par ligne : chaque mesure DOIT finir exactement par le mot suivant "
        "de la ligne RIMES.\n"
        "Règles strictes :\n"
        "- Chaque mesure a de 5 à 8 mots (8-11 syllabes maximum). Interdit : phrases longues et subordonnées "
        "complexes.\n"
        "- Rimes plates parfaites AABB obligatoires : la ligne 1 rime avec la ligne 2, la ligne 3 avec la "
        "ligne 4, etc. Les assonances faibles ne comptent pas. Jamais un mot qui rime avec lui-même.\n"
        "- Cru, direct, visuel, crédible. Pas de phrases abstraites ni de langage littéraire, n'invente aucun mot.\n"
        "- Une seule histoire de l'Intro à l'Outro : même personnage, chaque section fait avancer le récit.\n"
        "- Ad-libs rares : au maximum un toutes les 4 lignes, entre parenthèses en fin de ligne, ex. {adlibs}.\n"
        "- Pas de titres, numéros, étiquettes ni explications. Après la dernière mesure écris une ligne qui "
        "commence par 'FLOW:' avec un court conseil d'interprétation.\n"
        "Exemple du rythme exact demandé (ne le copie pas) :\n{example}"
    ),
}

REQUEST = {
    "it": {"theme": "Tema del brano (può essere in un'altra lingua, scrivi comunque solo in italiano): {theme}.",
           "free": "libero, coerente con il sottogenere",
           "others": "Resto del brano già scritto (mantieni coerenza di tema e personaggio, non ripetere le stesse rime):\n",
           "previous": "Versione precedente di questa sezione, da RISCRIVERE completamente con barre nuove e migliori:\n",
           "ask": "Scrivi la sezione \"{name}\": esattamente {bars} barre da 5-8 parole in rima baciata AABB, "
                  "quindi {pairs} coppie di parole finali nella riga RIME.",
           "retry": "Non è il formato richiesto. È il testo di una canzone per una pubblicazione artistica. "
                    "Scrivi ora la riga RIME:, poi solo le {bars} barre di \"{name}\", una per riga, poi la riga FLOW:."},
    "en": {"theme": "Song theme (it may be in another language, still write only in English): {theme}.",
           "free": "free, consistent with the subgenre",
           "others": "Rest of the song already written (keep theme and persona consistent, avoid reusing rhymes):\n",
           "previous": "Previous version of this section, REWRITE it completely with new, better bars:\n",
           "ask": "Write the section \"{name}\": exactly {bars} bars of 5-8 words in AABB couplets, "
                  "so {pairs} end-word pairs in the RHYMES line.",
           "retry": "That is not the requested format. It is a song lyric for an artistic release. "
                    "Write now the RHYMES: line, then only the {bars} bars of \"{name}\", one per line, then the FLOW: line."},
    "fr": {"theme": "Thème du morceau (il peut être dans une autre langue, écris quand même uniquement en français) : {theme}.",
           "free": "libre, cohérent avec le sous-genre",
           "others": "Reste du morceau déjà écrit (garde le même thème et personnage, ne réutilise pas les mêmes rimes) :\n",
           "previous": "Version précédente de cette section, à RÉÉCRIRE entièrement avec des mesures nouvelles et meilleures :\n",
           "ask": "Écris la section \"{name}\" : exactement {bars} mesures de 5-8 mots en rimes plates AABB, "
                  "donc {pairs} paires de mots finaux dans la ligne RIMES.",
           "retry": "Ce n'est pas le format demandé. C'est le texte d'une chanson pour une publication artistique. "
                    "Écris maintenant la ligne RIMES:, puis seulement les {bars} mesures de \"{name}\", une par ligne, puis la ligne FLOW:."},
}

DEMO = {
    "it": ("Tema del brano: la città che non si ferma mai.\n\nStrofa: racconto concreto e punchline.\n"
           "Scrivi la sezione \"Esempio\": esattamente 4 barre.",
           "RIME: vetro/indietro, fermo/schermo",
           "FLOW: entra in levare, calca l'ultima parola di ogni barra e respira prima dello snare."),
    "en": ("Song theme: a cold city and the will to win.\n\nVerse: concrete storytelling and punchlines.\n"
           "Write the section \"Example\": exactly 4 bars.",
           "RHYMES: glass/past, night/fight",
           "FLOW: come in on the off-beat, lean on the last word of each bar, breathe before the snare."),
    "fr": ("Thème du morceau : la nuit en ville et l'envie de s'en sortir.\n\nCouplet : récit concret et "
           "punchlines.\nÉcris la section \"Exemple\" : exactement 4 mesures.",
           "RIMES: froide/bitume, brouillard/plume",
           "FLOW: entre sur le contretemps, appuie le dernier mot de chaque mesure, respire avant la caisse claire."),
}


def lang(code: str) -> str:
    """Supported language code, Italian by default."""
    return code if code in LANGUAGES else "it"
