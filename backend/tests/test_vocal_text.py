"""Phonetic pre-processing of lyrics sent to ACE-Step / YuE2."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.engines import prompts  # noqa: E402
from app.engines.vocal_text import split_long, voice_line, voice_lines  # noqa: E402


class VoiceLineTests(unittest.TestCase):
    def test_adlibs_apostrophes_and_breath_comma(self):
        self.assertEqual(voice_line("Nell'ombra di un'altra notte (yeah)"),
                         ["Nell ombra di un altra notte,"])
        self.assertEqual(voice_line("Skrt *skrt* fino all’alba."), ["Skrt fino all alba,"])

    def test_flow_and_adlib_only_lines_are_dropped(self):
        self.assertEqual(voice_lines("FLOW: in levare\n(uh)\n\nBarra vera"), ["Barra vera,"])

    def test_long_bar_is_split_near_the_middle_preferring_commas(self):
        line = "Ho la testa tra le nuvole, ma i piedi sul pavimento freddo"
        self.assertEqual(split_long(line), ["Ho la testa tra le nuvole,", "ma i piedi sul pavimento freddo"])
        bars = voice_line("uno due tre quattro cinque sei sette otto nove dieci undici dodici")
        self.assertEqual(len(bars), 2)
        self.assertTrue(all(len(b.split()) <= 9 for b in bars))

    def test_short_bar_is_untouched_except_comma(self):
        self.assertEqual(voice_line("Cemento e sole"), ["Cemento e sole,"])


class TaggedLyricsTests(unittest.TestCase):
    def project(self, sections):
        return {"settings": {"bpm": 140, "structure": []}, "lyrics": {"sections": sections}}

    def test_italian_names_become_standard_tags_separated_by_blank_lines(self):
        text = prompts.tagged_lyrics(self.project([
            {"name": "Intro", "text": "Yeah (uh)\nMorpheus"},
            {"name": "Strofa 1", "text": "Barra uno\nBarra due"},
            {"name": "Ritornello", "text": "Hook (yeah)"},
            {"name": "Outro", "type": "outro", "text": "Fine"},
        ]))
        self.assertEqual(text, "[Intro]\nYeah,\nMorpheus,\n\n[Verse]\nBarra uno,\nBarra due,"
                               "\n\n[Chorus]\nHook,\n\n[Outro]\nFine,")
        self.assertNotIn("(", text)
        self.assertNotIn("Strofa", text)

    def test_editor_text_is_not_modified(self):
        sec = {"name": "Strofa 1", "type": "verse", "text": "Nell'ombra (yeah)"}
        prompts.tagged_lyrics(self.project([sec]))
        self.assertEqual(sec["text"], "Nell'ombra (yeah)")


if __name__ == "__main__":
    unittest.main()
