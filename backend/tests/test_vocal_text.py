"""Phonetic pre-processing of lyrics sent to ACE-Step / YuE2."""
from __future__ import annotations

import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.engines import prompts  # noqa: E402
from app.engines import phonetic_ai  # noqa: E402
from app.engines.vocal_text import italian_to_phonetic, voice_line, voice_lines  # noqa: E402


class VoiceLineTests(unittest.TestCase):
    def test_adlibs_apostrophes_and_closing_full_stop(self):
        self.assertEqual(voice_line("Nell'ombra di un'altra notte (yeah)"),
                         ["Nellombra di unaltra notte."])
        self.assertEqual(voice_line("Skrt *skrt* fino all’alba."), ["Skrt fino allalba."])

    def test_english_and_french_keep_apostrophes(self):
        self.assertEqual(voice_line("J'écris dans l'ombre (yeah)", keep_apostrophes=True), ["J'écris dans l'ombre."])
        lyr = {"language": "en", "sections": [{"name": "Verse", "type": "verse", "text": "I'm here, don't stop"}]}
        self.assertIn("I'm here, don't stop.", prompts.engine_lines({"lyrics": lyr}, lyr["sections"][0]["text"]))

    def test_flow_and_adlib_only_lines_are_dropped(self):
        self.assertEqual(voice_lines("FLOW: in levare\n(uh)\n\nBarra vera"), ["Barra vera."])

    def test_long_bar_stays_on_one_line(self):
        line = "Ho la testa tra le nuvole, ma i piedi sul pavimento freddo (yeah)"
        self.assertEqual(voice_line(line), ["Ho la testa tra le nuvole, ma i piedi sul pavimento freddo."])
        self.assertEqual(len(voice_lines("uno due tre quattro cinque sei sette otto nove dieci\nundici")), 2)

    def test_multiple_question_or_exclamation_marks_become_one_full_stop(self):
        self.assertEqual(voice_line("Chi sei?! Nessuno!!!"), ["Chi sei. Nessuno."])

    def test_short_bar_is_untouched_except_full_stop(self):
        self.assertEqual(voice_line("Cemento e sole"), ["Cemento e sole."])


class ItalianPhoneticTests(unittest.TestCase):
    def test_digraphs(self):
        cases = {"che chi": "ke ki", "ghepardo ghiaccio": "gepardo giaccio", "sogno": "sonyo",
                 "gli figli": "lyi filyi", "famiglia": "familya", "scena sci": "shena shi",
                 "lascia": "lasha", "forza pizza": "fortsa pitsa", "schiena": "skiena"}
        for src, want in cases.items():
            self.assertEqual(italian_to_phonetic(src), want, src)

    def test_sdrucciole_get_stress_and_hyphen(self):
        self.assertEqual(italian_to_phonetic("sinonimo anima musica subito"),
                         "sinònimo ànima mùsica sùbito")
        self.assertEqual(italian_to_phonetic("Ultimi attimi, fragili e liberi"),
                         "Ùltimi àttimi, fràgili e lìberi")
        self.assertEqual(italian_to_phonetic("musiche magiche"), "mùsike màgike")

    def test_non_sdrucciole_and_accented_words_are_left_alone(self):
        self.assertEqual(italian_to_phonetic("tenere subita città perché"), "tenere subita città perké")

    def test_dictionary_overrides_wrong_llm_stress(self):
        self.assertEqual(italian_to_phonetic("subì-to à-ni-ma sinònimo"), "sùbito ànima sinònimo")
        self.assertEqual(italian_to_phonetic("ce-mèn-to"), "ce-mèn-to")
        self.assertEqual(italian_to_phonetic("Cemento e sole"), "Cemento e sole")

    def test_voice_line_respells_only_when_asked(self):
        self.assertEqual(voice_line("Nell'anima un sogno (yeah)", "phonetic"), ["Nellànima un sonyo."])
        self.assertEqual(voice_line("Nell'anima un sogno (yeah)"), ["Nellanima un sogno."])


class PhoneticAiTests(unittest.TestCase):
    def test_merge_keeps_only_letter_identical_rewrites(self):
        original = ["sinonimo di strada", "il cemento brucia", "fame e lame"]
        raw = "1. si-nò-nimo di strada\n2. il cemento che brucia\n3. fà-me e là-me,"
        lines, accepted = phonetic_ai.merge(original, raw)
        self.assertEqual(lines, ["sinònimo di strada", "il cemento brucia", "fàme e làme"])
        self.assertEqual(accepted, 2)
        self.assertEqual(phonetic_ai.merge(["a camminare"], "1. à cam-mi-nà-re")[0], ["a camminàre"])

    def test_merge_removes_word_splitting_hyphens(self):
        lines, _ = phonetic_ai.merge(["non perdona il basso", "beat hip-hop"],
                                     "1. non pe-r-dò-na il bà-sso\n2. beat hip-hop")
        self.assertEqual(lines, ["non perdòna il bàsso", "beat hip-hop"])
        self.assertIn("VIETATO", phonetic_ai.SYSTEM)
        self.assertNotIn("si-nò-nimo", phonetic_ai.SYSTEM)

    def test_engine_copy_leaves_editor_text_untouched(self):
        project = {"lyrics": {"sections": [{"name": "Strofa 1", "text": "Un'anima (yeah)\nFLOW: x"}]}}
        per_section = phonetic_ai.section_lines(project)
        self.assertEqual(per_section, [["Unanima"]])
        clone = phonetic_ai.with_lines(project, [["Un à-nima"]])
        self.assertEqual(clone["lyrics"]["sections"][0]["text"], "Un à-nima")
        self.assertEqual(project["lyrics"]["sections"][0]["text"], "Un'anima (yeah)\nFLOW: x")
        self.assertIn("sinònimo", phonetic_ai.messages(["sinonimo"])[0]["content"])


class AccentProjectTests(unittest.IsolatedAsyncioTestCase):
    def manager(self, available: bool):
        node = MagicMock(model="gemma2:9b")
        node.status.return_value = (available, None if available else "Ollama spento")
        node.write.return_value = ("1. sùbito vinco", {})
        mm = MagicMock(active_node=None)
        mm.get.return_value = node
        mm.activate.return_value.__aenter__ = AsyncMock(return_value=node)
        mm.activate.return_value.__aexit__ = AsyncMock(return_value=False)
        return mm, node

    async def test_accents_through_the_lyricist_node(self):
        mm, node = self.manager(True)
        project = {"lyrics": {"sections": [{"text": "subito vinco (yeah)"}]}}
        with patch.object(phonetic_ai, "memory_manager", mm):
            out, note = await phonetic_ai.accent_project(project, "llama3.1:8b", lambda *_: None)
        self.assertEqual(out["lyrics"]["sections"][0]["text"], "sùbito vinco")
        self.assertEqual(node.model, "llama3.1:8b")
        mm.activate.assert_called_once_with("lyricist")
        self.assertIn("1/1", note)

    async def test_skipped_when_ollama_is_down(self):
        mm, node = self.manager(False)
        project = {"lyrics": {"sections": [{"text": "subito"}]}}
        with patch.object(phonetic_ai, "memory_manager", mm):
            out, note = await phonetic_ai.accent_project(project, None, lambda *_: None)
        self.assertIs(out, project)
        self.assertIn("saltata", note)
        node.write.assert_not_called()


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
        self.assertEqual(text, "[Intro]\nYe-ah,\nMorpheus...\n\n[Verse]\nBarra u-no,\nBarra due..."
                               "\n\n[Chorus]\nHook...\n\n[Outro]\nFìne.")
        self.assertNotIn("(", text)
        self.assertNotIn("Strofa", text)

    def test_editor_text_is_not_modified(self):
        sec = {"name": "Strofa 1", "type": "verse", "text": "Nell'ombra (yeah)"}
        prompts.tagged_lyrics(self.project([sec]))
        self.assertEqual(sec["text"], "Nell'ombra (yeah)")


if __name__ == "__main__":
    unittest.main()
