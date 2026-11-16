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
        self.assertIn("ABAB", text)
        self.assertIn("uno ogni 4 righe", text)
        self.assertIn("Cresciuto dove il cemento non lascia passare il sole", text)

    def test_no_syllable_quota_in_any_language(self):
        for lang in ("it", "en"):
            text = lyricist.system_prompt(ctx(lang)).lower()
            self.assertNotRegex(text, r"\d+\s*-\s*\d+\s*(sillabe|syllables)")

    def test_example_exchange_matches_output_format(self):
        bars = lyricist.messages(ctx("it"), lyricist.SectionTask(0, "Strofa", "verse", 4))[2]["content"]
        lines, flow = lyricist.parse(bars, 4)
        self.assertEqual(len(lines), 4)
        self.assertTrue(flow)

    def test_rhyme_first_rules_in_both_languages(self):
        it = lyricist.system_prompt(ctx("it"))
        for needle in ("End-Word First", "RIME:", "strada/spada", "cuore/dolore", "6-9 parole",
                       "filo narrativo", "traduzioni dall'inglese"):
            self.assertIn(needle, it)
        en = lyricist.system_prompt(ctx("en"))
        self.assertIn("RHYMES:", en)
        self.assertIn("6-9 words", en)
        self.assertIn("One story from Intro to Outro", en)

    def test_user_prompt_asks_one_end_word_pair_every_two_bars(self):
        task = lyricist.SectionTask(index=0, name="Strofa 1", type="verse", bars=8)
        self.assertIn("8 barre, quindi 4 coppie di parole finali", lyricist.user_prompt(ctx("it"), task))
        self.assertIn("so 4 end-word pairs", lyricist.user_prompt(ctx("en"), task))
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

    def test_default_temperature(self):
        self.assertEqual(LyricsRequest.model_fields["temperature"].default, 0.75)


if __name__ == "__main__":
    unittest.main()
