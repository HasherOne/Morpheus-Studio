"""Prompt rules of the AI Lyricist (no Ollama needed)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.api.schemas import LyricsRequest  # noqa: E402
from app.music import lyricist  # noqa: E402


def ctx(lang: str) -> lyricist.SongContext:
    return lyricist.SongContext("drill", "Trap", 142, "F# Minor", "dark", "", lang)


class SystemPromptTests(unittest.TestCase):
    def test_italian_prompt_has_ghostwriter_rules_and_style_example(self):
        text = lyricist.system_prompt(ctx("it"))
        self.assertIn("ghostwriter", text)
        self.assertIn("AABB", text)
        self.assertNotIn("ABAB", text)
        self.assertIn("uno ogni 4 righe", text)
        self.assertIn("Cammino tra giganti di vetro.\nNon faccio neanche un passo indietro.", text)

    def test_short_aabb_bars_and_language_lock_in_every_language(self):
        needles = {"it": ("5 a 8 parole", "8-11 sillabe", "Rima baciata perfetta AABB", "SOLO in italiano",
                          "non mischiare mai le lingue", "Ma resto chiuso in questo schermo."),
                   "en": ("5 to 8 words", "8-11 syllables", "AABB couplets are mandatory", "ONLY in English",
                          "never mix languages", "Ready for the ultimate fight."),
                   "fr": ("5 à 8 mots", "8-11 syllabes", "AABB obligatoires", "UNIQUEMENT en français",
                          "ne mélange jamais les langues", "Le cœur serré au milieu du bruit.")}
        for lang, words in needles.items():
            text = lyricist.system_prompt(ctx(lang))
            for needle in words:
                self.assertIn(needle, text, (lang, needle))

    def test_french_example_is_aabb(self):
        from app.music import lyric_prompts
        self.assertIn("la sombre nuit.\nLe cœur serré au milieu du bruit.", lyric_prompts.EXAMPLES["fr"])
        self.assertEqual(lyric_prompts.DEMO["fr"][1], "RIMES: nuit/bruit, bitume/plume")

    def test_italian_theme_still_asks_for_selected_language(self):
        task = lyricist.SectionTask(index=0, name="Couplet", type="verse", bars=4)
        c = ctx("fr")
        c.theme = "notte in quartiere e voglia di riscatto"
        text = lyricist.user_prompt(c, task)
        self.assertIn("écris quand même uniquement en français) : notte in quartiere", text)
        self.assertIn("Couplet : récit concret", text)
        self.assertIn("RIMES:", lyricist.retry_prompt(c, task))

    def test_example_exchange_matches_output_format(self):
        for lang in ("it", "en", "fr"):
            bars = lyricist.messages(ctx(lang), lyricist.SectionTask(0, "Strofa", "verse", 4))[2]["content"]
            lines, flow = lyricist.parse(bars, 4)
            self.assertEqual(len(lines), 4, lang)
            self.assertTrue(flow)

    def test_end_word_first_plan_line_in_every_language(self):
        it = lyricist.system_prompt(ctx("it"))
        for needle in ("End-Word First", "RIME:", "strada/spada", "cuore/dolore", "filo narrativo"):
            self.assertIn(needle, it)
        self.assertIn("RHYMES:", lyricist.system_prompt(ctx("en")))
        self.assertIn("RIMES:", lyricist.system_prompt(ctx("fr")))
        self.assertEqual(lyricist.parse("RIMES: rue/vue\nBarre un\nBarre deux", 4)[0], ["Barre un", "Barre deux"])

    def test_user_prompt_asks_one_end_word_pair_every_two_bars(self):
        task = lyricist.SectionTask(index=0, name="Strofa 1", type="verse", bars=8)
        self.assertIn("8 barre da 5-8 parole in rima baciata AABB, quindi 4 coppie", lyricist.user_prompt(ctx("it"), task))
        self.assertIn("so 4 end-word pairs", lyricist.user_prompt(ctx("en"), task))
        self.assertIn("donc 4 paires", lyricist.user_prompt(ctx("fr"), task))
        self.assertEqual(lyricist.pairs(5), 3)

    def test_rhyme_plan_line_is_hidden_from_bars_and_preview(self):
        lines, flow = lyricist.parse("RIME: strada/spada\nBarra uno\nBarra due\nFLOW: in levare", 8)
        self.assertEqual(lines, ["Barra uno", "Barra due"])
        self.assertEqual(flow, "in levare")
        self.assertEqual(lyricist.live_preview("**RIME:** a/b\nBarra"), "Barra")

    def test_markdown_notes_never_reach_the_editor(self):
        raw = ("### RIME: torri/loro\n### Versione nuova della sezione\n---\n(ecco la strofa riscritta)\n"
               "*Strofa più cruda*\n**Nota del ghostwriter**\nBarra uno (yeah)\n*skrt* barra due\n### FLOW: in levare")
        lines, flow = lyricist.parse(raw, 8)
        self.assertEqual(lines, ["Barra uno (yeah)", "*skrt* barra due"])
        self.assertEqual(flow, "in levare")
        self.assertEqual(lyricist.live_preview("### Versione nuova\n---\nBarra"), "Barra")

    def test_subgenre_tone_and_bpm_cadence_reach_the_prompt(self):
        drill = lyricist.system_prompt(ctx("it"))
        self.assertIn("Sottogenere Drill (UK/NY) a 142 BPM", drill)
        self.assertIn("aggressività alta", drill)
        self.assertIn("half-time trap", drill)
        boom = lyricist.system_prompt(lyricist.SongContext("boom_bap", "Hip-Hop", 90, "C Minor", "dusty", "", "en"))
        self.assertIn("Subgenre Old School Boom Bap at 90 BPM", boom)
        self.assertIn("punchlines and wordplay", boom)
        self.assertIn("On-beat cadence", boom)
        self.assertIn("share their last 2-3 letters", boom)
        cloud = lyricist.system_prompt(lyricist.SongContext("cloud_rap", "Trap", 112, "A Minor", "", "", "fr"))
        self.assertIn("Cadence moyenne", cloud)
        self.assertIn("ton détaché", cloud)

    def test_chorus_is_a_short_four_bar_hook(self):
        self.assertEqual(lyricist.section_bars("chorus", 8), 4)
        self.assertEqual(lyricist.section_bars("chorus", 2), 2)
        self.assertEqual(lyricist.section_bars("verse", 16), 16)
        task = lyricist.SectionTask(index=1, name="Ritornello", type="chorus", bars=4)
        text = lyricist.user_prompt(ctx("it"), task)
        self.assertIn("NON una strofa narrativa", text)
        self.assertNotIn("riga 3", text)
        self.assertIn("4 barre melodiche da 7-9 parole", text)
        self.assertIn("4 barre da 7-9 parole", text)
        verse = lyricist.SectionTask(index=0, name="Strofa", type="verse", bars=8)
        self.assertIn("8 barre da 5-8 parole", lyricist.user_prompt(ctx("it"), verse))
        self.assertNotIn("line 3", lyricist.user_prompt(ctx("en"), task))
        self.assertIn("4 bars of 7-9 words", lyricist.user_prompt(ctx("en"), task))
        self.assertNotIn("ligne 3", lyricist.user_prompt(ctx("fr"), task))
        self.assertIn("4 mesures de 7-9 mots", lyricist.user_prompt(ctx("fr"), task))

    def test_default_temperature(self):
        self.assertEqual(LyricsRequest.model_fields["temperature"].default, 0.75)


if __name__ == "__main__":
    unittest.main()


class RhymeCheckTests(unittest.TestCase):
    def test_true_couplets_share_the_last_letters(self):
        for a, b, code in (("nuit", "bruit", "fr"), ("rue", "perdue", "fr"), ("vetro", "indietro", "it"),
                           ("cuore", "dolore", "it"), ("night", "fight", "en"), ("street", "heat", "en"),
                           ("Corro per la strada (grr)", "Taglio come spada.", "it"), ("città", "realtà", "it")):
            self.assertTrue(lyricist.rhymes(a, b, code), (a, b))

    def test_fake_rhymes_and_repeats_are_rejected(self):
        for a, b, code in (("brutal", "rue", "fr"), ("lueur", "pas", "fr"), ("froide", "bitume", "fr"),
                           ("notte", "notte", "it"), ("città", "sera", "it"), ("", "cuore", "it")):
            self.assertFalse(lyricist.rhymes(a, b, code), (a, b))

    def test_unrhymed_couplets_trigger_one_named_retry(self):
        c = ctx("fr")
        task = lyricist.SectionTask(index=0, name="Couplet", type="verse", bars=4)
        bad = ["Je roule seul, le son brutal.", "Je traîne encore dans la rue.",
               "Je cherche au loin une lueur.", "Je ne recule pas."]
        self.assertEqual(lyricist.unrhymed(bad, "fr"), [(0, 1), (2, 3)])
        retry = lyricist.retry_prompt(c, task, bad)
        self.assertIn("brutal/rue, lueur/pas", retry)
        self.assertIn("RIMES:", retry)
        good = ["Je marche seul dans la sombre nuit.", "Le cœur serré au milieu du bruit.",
                "Les tours s'allument sur le bitume.", "J'écris ma vie à la plume."]
        self.assertIsNone(lyricist.retry_prompt(c, task, good))
        self.assertIn("Ce n'est pas le format", lyricist.retry_prompt(c, task, good[:1]))
        self.assertGreater(lyricist.score(task, good, "fr"), lyricist.score(task, bad, "fr"))
        self.assertGreater(lyricist.score(task, bad, "fr"), lyricist.score(task, good[:1], "fr"))

    def test_odd_last_bar_is_not_a_couplet(self):
        self.assertEqual(lyricist.unrhymed(["vetro", "indietro", "solo"], "it"), [])


class HookAndCompleteTests(unittest.TestCase):
    def test_whole_song_writes_the_first_chorus_only(self):
        types = ["intro", "verse", "chorus", "verse", "chorus", "outro"]
        write, copies = lyricist.hook_plan(types, list(range(6)))
        self.assertEqual(write, [0, 1, 2, 3, 5])
        self.assertEqual(copies, {4: 2})
        self.assertEqual(lyricist.hook_plan(types, [4]), ([4], {}))
        self.assertEqual(lyricist.hook_plan(types, [1, 3]), ([1, 3], {}))

    def test_complete_keeps_written_bars_and_asks_only_the_missing_ones(self):
        text = "Cammino tra giganti di vetro.\nNon faccio un passo indietro.\n\nQui tutto sembra fermo.\nResto chiuso nello schermo."
        task = lyricist.complete_task(1, "Strofa 1", "verse", 8, text)
        self.assertEqual(task.bars, 4)
        self.assertEqual(len(task.keep), 4)
        self.assertIsNone(lyricist.complete_task(1, "Strofa 1", "verse", 4, text))
        self.assertEqual(lyricist.complete_task(2, "Ritornello", "chorus", 8, text).bars, 4)
        prompt = lyricist.user_prompt(ctx("it"), task)
        self.assertIn("Barre già scritte", prompt)
        self.assertIn("Resto chiuso nello schermo.", prompt)
        self.assertIn("SOLO le 4 barre mancanti", prompt)
        self.assertIn("rima baciata AABB", prompt)
        self.assertIn("Resto chiuso nello schermo.\nIl", lyricist.live_preview("RIME: x/y\nIl", task.keep))

    def test_complete_after_odd_bar_closes_its_couplet(self):
        task = lyricist.complete_task(1, "Strofa 1", "verse", 4, "Cammino tra giganti di vetro.")
        self.assertEqual(task.bars, 3)
        self.assertIn('rimare con "vetro"', lyricist.user_prompt(ctx("it"), task))
        self.assertIsNone(lyricist.retry_prompt(ctx("it"), task, ["Non torno indietro.", "Qui è fermo.", "Chiuso nello schermo."]))
        retry = lyricist.retry_prompt(ctx("it"), task, ["Non mi fermo.", "Qui è notte.", "Chiuso nello schermo."])
        self.assertIn("vetro/fermo", retry)
        self.assertIn("notte/schermo", retry)

    def test_complete_flag_defaults_to_off(self):
        self.assertFalse(LyricsRequest.model_fields["complete"].default)
