"""Unit tests for the Step 3 engine glue (no GPU, no model weights)."""
from __future__ import annotations

import asyncio
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.engines import pipeline, prompts, stitch  # noqa: E402
from app.engines.demucs_node import map_stems  # noqa: E402

SETTINGS = {"genre": "Trap", "substyle": "drill", "bpm": 140, "key": "F# Minor", "prompt": "",
            "structure": [{"name": "Intro", "type": "intro", "bars": 4},
                          {"name": "Strofa 1", "type": "verse", "bars": 8}]}
LYRICS = {"language": "it", "sections": [
    {"name": "Intro", "type": "intro", "text": "", "flow": ""},
    {"name": "Strofa 1", "type": "verse", "text": "Barra uno *skrt*\nFlow: in levare\nBarra due (yeah)"},
]}


def project(lyrics=LYRICS):
    return {"settings": SETTINGS, "lyrics": lyrics}


class PromptTests(unittest.TestCase):
    def test_tagged_lyrics_keeps_order_drops_flow_and_empty(self):
        self.assertEqual(prompts.tagged_lyrics(project()),
                         "[Verse]\nBarra u-no,\nBarra due.")

    def test_song_seconds_from_structure(self):
        self.assertAlmostEqual(prompts.song_seconds(SETTINGS), 12 * 4 * 60 / 140)

    def test_caption_mentions_vocals_only_when_requested(self):
        self.assertIn("rap vocals", prompts.caption(SETTINGS, True))
        self.assertTrue(prompts.caption(SETTINGS, True, "it").endswith(
            ", clear articulated Italian vocals, natural phrasing, crisp diction, "
            "front-center lead vocal, steady rhythmic pocket, clean phrasing"))
        self.assertNotIn("Italian", prompts.caption(SETTINGS, False, "it"))
        self.assertIn("instrumental", prompts.caption(SETTINGS, False))


class SyllableTimingTests(unittest.TestCase):
    def test_syllable_count_ignores_consonants(self):
        self.assertEqual(prompts.syllable_count("non c'e piu tempo"), 6)
        self.assertGreater(prompts.syllable_count(
            "Dove il mio spirito combatte una guerra infinita"), 12)

    def test_line_length_factor_scales_long_verses_only(self):
        self.assertEqual(prompts.line_length_factor("Barra corta."), 1.0)
        long_line = "Il dolore accende un fuoco che non muore mai."  # 15 sillabe
        self.assertGreater(prompts.line_length_factor(long_line), 1.0)
        self.assertLessEqual(prompts.line_length_factor(long_line), prompts.SYL_MAX_FACTOR)

    def test_yue_seconds_gives_long_lines_more_time(self):
        short = "[Verse]\n" + "\n".join(["riga corta."] * 8) + "\n\n[Outro]"
        long_ = "[Verse]\n" + "\n".join(
            ["Il mio corpo e un campo di battaglia che brucia sempre."] * 8) + "\n\n[Outro]"
        self.assertGreater(prompts.yue_seconds(long_, 140), prompts.yue_seconds(short, 140))

    def test_ace_seconds_stretches_for_long_lines(self):
        lyrics = {"language": "it", "sections": [
            {"name": "Strofa 1", "type": "verse", "text": "Barra corta.\nBarra corta.", "flow": ""}]}
        base = prompts.ace_seconds(project(lyrics))
        long_lyrics = {"language": "it", "sections": [
            {"name": "Strofa 1", "type": "verse",
             "text": "Il mio corpo e un campo di battaglia che brucia sempre.\n"
                     "Nessuno vede le ferite che restano dentro la notte.", "flow": ""}]}
        stretched = prompts.ace_seconds(project(long_lyrics))
        self.assertGreater(stretched, base)

    def test_rage_trap_italian_caption_keeps_diction_clear(self):
        rage = dict(SETTINGS, substyle="rage_trap")
        cap = prompts.caption(rage, True, "it")
        self.assertIn("no vocal distortion", cap)
        self.assertIn("no screaming", cap)
        self.assertNotIn("steady rhythmic pocket", cap)
        # other substyles keep the standard phrasing
        self.assertIn("steady rhythmic pocket", prompts.caption(SETTINGS, True, "it"))


class PlanTests(unittest.TestCase):
    def test_full_mode_feeds_lyricist_text_to_vocal_engine(self):
        p = pipeline.plan("ace_step", "full", project(), 7)
        self.assertIn("Barra u-no", p.lyrics)
        self.assertEqual(p.language, "it")

    def test_both_engines_render_the_whole_song_in_one_pass(self):
        # YuE2 and ACE-Step generate the entire song in a single continuous call (one seed,
        # one style) so the beat and the voice stay coherent from intro to outro.
        long_settings = {**SETTINGS, "structure": [
            {"name": f"Strofa {i}", "type": "verse", "bars": 16} for i in range(1, 7)]}
        src = {"settings": long_settings, "lyrics": LYRICS}
        for engine in ("yue", "ace_step"):
            p = pipeline.plan(engine, "full", src, 7)
            self.assertFalse(hasattr(p, "segments"), engine)

    def test_yue_gets_standard_spelling_stress_and_closing_outro(self):
        lyr = {"language": "it", "sections": [
            {"name": "Strofa 1", "type": "verse", "text": "Nell'anima un sogno (yeah)\nChe forza i figli"}]}
        yue = pipeline.plan("yue", "full", project(lyr), 1)
        self.assertEqual(yue.lyrics, "[Verse]\nNellànima un so-gno,\nChe forza i figli.\n\n[Instrumental]\n\n[Outro]\n\n")
        ace = pipeline.plan("ace_step", "full", project(lyr), 1)
        # ACE-Step gets the same clean Italian (stress accents, standard spelling, no phonetic hacks).
        self.assertIn("Nellànima un so-gno,\nChe forza i figli.", ace.lyrics)
        self.assertNotIn("[Outro]", ace.lyrics)

    def test_french_gets_french_caption_and_no_italian_respelling(self):
        lyr = {"language": "fr", "sections": [
            {"name": "Couplet", "type": "verse", "text": "Je marche seul dans la nuit chiche (yeah)\nLe cœur serré sur le bitume!!"},
            {"name": "Refrain", "type": "chorus", "text": "Les tours s'allument"}]}
        for engine in ("yue", "ace_step"):
            p = pipeline.plan(engine, "full", project(lyr), 1)
            self.assertEqual(p.language, "fr")
            self.assertIn("french rap, clear french pronunciation, rhythmic trap flow, dry lead vocal", p.caption)
            self.assertNotIn("Italian", p.caption)
        yue = pipeline.plan("yue", "full", project(lyr), 1)
        self.assertTrue(yue.caption.startswith("French, "))
        self.assertEqual(yue.lyrics, "[Verse]\nJe marche seul dans la nuit chiche,\nLe cœur serré sur le bitume...\n\n"
                                     "[Chorus]\nLes tours s'allument.\n\n[Instrumental]\n\n[Outro]\n\n")

    def test_pause_before_chorus_on_both_engines(self):
        lyr = {"language": "it", "sections": [
            {"name": "Strofa 1", "type": "verse", "text": "Barra uno\nBarra due!"},
            {"name": "Ritornello", "type": "chorus", "text": "Hook uno\nHook due"},
            {"name": "Ritornello 2", "type": "chorus", "text": "Hook tre"}]}
        yue = pipeline.plan("yue", "full", project(lyr), 1).lyrics
        self.assertIn("Barra due...\n\n[Chorus]\nHook u-no,\nHook due...\n\n[Chorus]", yue)
        sections = prompts.song_sections({"settings": {**SETTINGS, "structure": [
            {"name": "Strofa 1", "type": "verse", "bars": 8},
            {"name": "Ritornello", "type": "chorus", "bars": 4}]}, "lyrics": lyr})
        self.assertEqual(sections[0]["lines"][-1], "Barra due...")
        self.assertEqual(lyr["sections"][0]["text"], "Barra uno\nBarra due!")

    def test_yue_splits_bars_over_thirteen_syllables(self):
        lyr = {"language": "it", "sections": [
            {"name": "Strofa 1", "type": "verse",
             "text": "Dove il mio spirito combatte una guerra infinita e muore\nBarra corta"}]}
        yue = pipeline.plan("yue", "full", project(lyr), 1).lyrics
        sung = [line for line in yue.splitlines() if line and not line.startswith("[")]
        self.assertEqual(len(sung), 3)  # the long bar became two half-lines
        self.assertTrue(sung[0].endswith(","))
        self.assertTrue(sung[1].endswith(","))  # couplet-opening bar keeps its suspension
        self.assertTrue(sung[2].endswith("."))
        for part in sung[:2]:
            self.assertLessEqual(prompts.syllable_count(part), prompts.YUE_MAX_SYLLABLES)
        # ACE-Step keeps the bar whole
        ace = pipeline.plan("ace_step", "full", project(lyr), 1).lyrics
        self.assertIn("guèrra infìnita, e muo-re,", ace)

    def test_yue_duration_follows_sung_lines_only(self):
        yue = pipeline.plan("yue", "full", project(), 1)
        self.assertEqual(yue.seconds, 2 * 4.5 + 12.0)
        self.assertEqual(pipeline.worker_request(yue, SETTINGS, "/tmp")["duration"], yue.seconds)

    def test_guidance_flows_into_worker_and_runpod_payloads(self):
        yue = pipeline.plan("yue", "full", project(), 1, guidance=1.8, vocal_temperature=0.85)
        self.assertEqual(pipeline.worker_request(yue, SETTINGS, "/tmp")["guidance"], 1.8)
        self.assertEqual(pipeline.worker_request(yue, SETTINGS, "/tmp")["temperature"], 0.85)
        self.assertEqual(pipeline.runpod_request(yue, SETTINGS)["guidance"], 1.8)
        self.assertEqual(pipeline.runpod_request(yue, SETTINGS)["temperature"], 0.85)
        mel = pipeline.plan("yue", "full", project(), 1, vocal_cot="melody")
        self.assertEqual(pipeline.runpod_request(mel, SETTINGS)["cot"], "melody")
        self.assertEqual(pipeline.worker_request(mel, SETTINGS, "/tmp")["cot"], "melody")
        plain = pipeline.plan("yue", "full", project(), 1)
        self.assertNotIn("guidance", pipeline.worker_request(plain, SETTINGS, "/tmp"))
        self.assertNotIn("guidance", pipeline.runpod_request(plain, SETTINGS))
        self.assertNotIn("temperature", pipeline.runpod_request(plain, SETTINGS))

    def test_yue_line_seconds_is_two_bars_never_below_floor(self):
        self.assertAlmostEqual(prompts.yue_line_seconds(142), 3.38, places=2)
        self.assertAlmostEqual(prompts.yue_line_seconds(80), 6.0)
        self.assertEqual(prompts.yue_line_seconds(250), 2.2)
        self.assertEqual(prompts.yue_seconds("[Verse]\n\n[Outro]", 140), 12.0)

    def test_safety_margin_is_35_percent_or_4_5_s_per_line_plus_12(self):
        self.assertAlmostEqual(prompts.safe_seconds(100.0, 10), 135.0)
        self.assertAlmostEqual(prompts.safe_seconds(40.0, 20), 20 * 4.5 + 12)
        lyrics = "[Verse]\n" + "\n".join(["riga."] * 28) + "\n\n[Outro]"
        self.assertEqual(prompts.yue_seconds(lyrics, 250), round(28 * 4.5 + 12, 2))
        self.assertEqual(prompts.yue_seconds(lyrics, 142), round((8 + 28 * 480 / 142) * 1.35, 2))

    def test_yue_italian_caption_asks_for_dry_clear_vocal(self):
        cap = pipeline.plan("yue", "full", project(), 1).caption
        self.assertTrue(cap.endswith(prompts.YUE_DICTION_IT))
        en = pipeline.plan("yue", "full", project({**LYRICS, "language": "en"}), 1).caption
        self.assertNotIn("italian rap", en)
        self.assertNotIn("italian rap", pipeline.plan("ace_step", "full", project(), 1).caption)

    def test_yue_worker_caps_semantic_tokens(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "workers"))
        import yue_worker
        s = {"temperature": 0.95, "top_p": 0.92, "repetition_penalty": 1.12}
        self.assertEqual(yue_worker.semantic_budget(60.0), {**s, "max_tokens": (60 + 4) * 25})
        self.assertEqual(yue_worker.semantic_budget(60.0)["max_tokens"] - 60 * 25, 100)
        self.assertEqual(yue_worker.semantic_budget(5.0), {**s, "max_tokens": 400})
        self.assertEqual(yue_worker.semantic_budget(None), s)
        self.assertEqual(yue_worker.semantic_budget(5000.0), {**s, "max_tokens": yue_worker.MAX_TOKENS})

    def test_yue_fade_out_last_four_seconds(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "workers"))
        import yue_worker
        audio = np.ones((1000, 2), np.float32)
        out = yue_worker.fade_out(audio, 100)
        self.assertTrue(np.all(out[:600] == 1.0))
        self.assertAlmostEqual(float(out[600, 0]), 1.0)
        self.assertLess(float(out[700, 0]), 1.0)
        self.assertAlmostEqual(float(out[-1, 1]), 0.0)
        self.assertTrue(np.all(np.diff(out[600:, 0]) <= 0))
        self.assertTrue(np.all(audio == 1.0))
        self.assertEqual(yue_worker.fade_out(np.ones(50, np.float32), 100).shape, (50,))

    def test_yue_instrumental_only_when_the_outro_is_empty(self):
        lyr = {"language": "it", "sections": [
            {"name": "Strofa 1", "type": "verse", "text": "Barra uno"},
            {"name": "Outro", "type": "outro", "text": ""}]}
        self.assertTrue(pipeline.plan("yue", "full", project(lyr), 1).lyrics
                        .endswith("[Verse]\nBarra uno.\n\n[Instrumental]\n\n[Outro]\n\n"))
        lyr["sections"][1]["text"] = "Fine della barra"
        sung = pipeline.plan("yue", "full", project(lyr), 1).lyrics
        self.assertNotIn("[Instrumental]", sung)
        self.assertTrue(sung.endswith("[Outro]\nFìne della barra.\n\n[Outro]\n\n"))
        self.assertNotIn("[Instrumental]", pipeline.plan("ace_step", "full", project(lyr), 1).lyrics)

    def test_yue_intro_keeps_its_own_lines(self):
        lyr = {"language": "it", "sections": [
            {"name": "Intro", "type": "intro", "text": "Morpheus sulla traccia"},
            {"name": "Ritornello", "type": "chorus", "text": "Ritornello uno"},
            {"name": "Strofa 1", "type": "verse", "text": "Barra uno\nBarra due"}]}
        yue = pipeline.plan("yue", "full", project(lyr), 1)
        self.assertEqual(yue.lyrics, "[Intro]\nMorpheus sulla traccia...\n\n"
                                     "[Chorus]\nRitornello uno...\n\n"
                                     "[Verse]\nBarra u-no,\nBarra due.\n\n[Instrumental]\n\n[Outro]\n\n")
        lyr["sections"] = lyr["sections"][:2]
        yue = pipeline.plan("yue", "full", project(lyr), 1)
        self.assertEqual(yue.lyrics, "[Intro]\nMorpheus sulla traccia...\n\n"
                                     "[Chorus]\nRitornello uno.\n\n[Instrumental]\n\n[Outro]\n\n")
        ace = pipeline.plan("ace_step", "full", project(lyr), 1)
        self.assertIn("Morpheus", ace.lyrics)

    def test_yue_caption_starts_with_language(self):
        self.assertTrue(pipeline.plan("yue", "full", project(), 1).caption.startswith("Italian, "))

    def test_beat_mode_sends_no_lyrics(self):
        self.assertEqual(pipeline.plan("ace_step", "beat", project(), 1).lyrics, "")

    def test_full_mode_without_lyrics_is_rejected(self):
        with self.assertRaises(pipeline.PipelineError):
            pipeline.plan("yue", "full", project({"sections": []}), 1)

    def test_invalid_engine_mode_combinations(self):
        with self.assertRaises(pipeline.PipelineError):
            pipeline.plan("musicgen", "full", project(), 1)
        with self.assertRaises(pipeline.PipelineError):
            pipeline.plan("yue", "beat", project(), 1)


class AudioTests(unittest.TestCase):
    def test_to_timeline_resamples_and_makes_stereo(self):
        out = pipeline.to_timeline(np.zeros((1, 48000), np.float32), 48000)
        self.assertEqual(out.shape, (44100, 2))

    def test_demucs_other_becomes_melody(self):
        stems = map_stems(["drums", "bass", "other", "vocals"], np.zeros((4, 2, 10)))
        self.assertEqual(sorted(stems), ["bass", "drums", "melody", "vocals"])


LONG = {"genre": "Trap", "substyle": "drill", "bpm": 120, "key": "C Minor", "prompt": "",
        "structure": [{"name": "Intro", "type": "intro", "bars": 4},
                      {"name": "Strofa 1", "type": "verse", "bars": 8},
                      {"name": "Ritornello", "type": "chorus", "bars": 4},
                      {"name": "Strofa 2", "type": "verse", "bars": 8},
                      {"name": "Outro", "type": "outro", "bars": 4}]}


def long_project():
    text = lambda n, w: "\n".join(f"{w} {i}" for i in range(n))  # noqa: E731
    return {"settings": LONG, "lyrics": {"language": "it", "sections": [
        {"name": "Intro", "type": "intro", "text": ""},
        {"name": "Strofa 1", "type": "verse", "text": text(8, "uno")},
        {"name": "Ritornello", "type": "chorus", "text": text(4, "rit")},
        {"name": "Strofa 2", "type": "verse", "text": text(8, "due")},
        {"name": "Outro", "type": "outro", "text": text(2, "fine")},
    ]}}


class AceTimingTests(unittest.TestCase):
    def test_short_song_counts_bars_pad_and_line_time(self):
        bar = 240 / 140
        self.assertAlmostEqual(prompts.ace_seconds(project()), round((12 * bar + 6 * bar + 2 * 2.5) * 1.35, 2))

    def test_long_song_is_one_continuous_pass(self):
        # 28 bars at 120 BPM + 6-bar pad + 22 sung lines, all in a single duration.
        self.assertAlmostEqual(prompts.ace_seconds(long_project()), round((28 * 2.0 + 6 * 2.0 + 22 * 2.5) * 1.35, 2))

    def test_plan_seconds_matches_ace_seconds(self):
        p = pipeline.plan("ace_step", "full", long_project(), 1)
        self.assertAlmostEqual(p.seconds, prompts.ace_seconds(long_project()))


class MiniMaxTests(unittest.TestCase):
    LONG = {"settings": {**SETTINGS, "structure": [
        {"name": f"Strofa {i}", "type": "verse", "bars": 16} for i in range(1, 7)]},
        "lyrics": LYRICS}

    def test_minimax_is_a_single_pass_vocal_engine(self):
        # MiniMax Music 3 renders the whole song in one continuous pass, like YuE2 and ACE-Step.
        p = pipeline.plan("minimax", "full", self.LONG, 3)
        self.assertFalse(hasattr(p, "segments"))
        ace = pipeline.plan("ace_step", "full", self.LONG, 3)
        self.assertEqual(p.seconds, ace.seconds)
        self.assertIn("[Verse]", p.lyrics)
        self.assertNotIn("[Outro]", p.lyrics)  # YuE2-only closing block

    def test_minimax_worker_request_carries_caption_lyrics_duration_seed(self):
        p = pipeline.plan("minimax", "full", project(), 9)
        req = pipeline.worker_request(p, SETTINGS, "/tmp/out")
        self.assertEqual((req["caption"], req["lyrics"], req["seed"]), (p.caption, p.lyrics, 9))
        self.assertEqual(req["duration"], round(p.seconds, 2))

    def test_minimax_node_points_at_the_local_fp8_folder(self):
        from app.engines.vocal import MiniMaxNode

        node = MiniMaxNode()
        self.assertEqual((node.env_name, node.script, node.spec.name), ("minimax", "minimax_worker.py", "minimax"))
        env = node.worker_env()
        self.assertIn("MORPHEUS_MINIMAX_MODEL", env)
        self.assertIn("MORPHEUS_VRAM_PEAK_GB", env)

    def test_minimax_renders_through_the_generic_worker_path(self):
        # generate_mix treats MiniMax exactly like the other vocal workers: one node, one call.
        calls: list[str] = []

        class Node:
            def generate(self, req, prog):
                calls.append(req["caption"])
                return np.ones((2, 1000), np.float32), 1000

        class Manager:
            def set_stage(self, _):
                pass

            def activate(self, name):
                class Ctx:
                    async def __aenter__(self):
                        calls.append(name)
                        return Node()

                    async def __aexit__(self, *exc):
                        pass
                return Ctx()

        p = pipeline.plan("minimax", "full", project(), 5)
        with patch.object(pipeline, "memory_manager", Manager()):
            audio, sr = asyncio.run(pipeline.generate_mix(p, SETTINGS, "/tmp", lambda f, m: None))
        self.assertEqual(calls[0], "minimax")
        self.assertEqual(len(calls), 2)  # node name + the single generate call
        self.assertEqual(audio.shape, (2, 1000))

    def test_best_of_takes_picks_the_highest_whisper_coverage(self):
        seeds: list[int] = []
        scores = iter([0.60, 0.90, 0.40])

        class Node:
            def generate(self, req, prog):
                seeds.append(req["seed"])
                return np.full((2, 1000), req["seed"], np.float32), 1000

        class Manager:
            def set_stage(self, _):
                pass

            def activate(self, name):
                class Ctx:
                    async def __aenter__(self):
                        return Node()

                    async def __aexit__(self, *exc):
                        pass
                return Ctx()

        def fake_gate(path, lyrics, lang):
            return {"ok": True, "coverage": next(scores), "loop": False, "transcript": ""}

        import tempfile
        p = pipeline.plan("yue", "full", project(), 7)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(pipeline, "memory_manager", Manager()), \
                patch.object(pipeline, "verify_vocal_quality", fake_gate):
            audio, sr = asyncio.run(
                pipeline.generate_mix(p, SETTINGS, tmp, lambda f, m: None, takes=3))
        self.assertEqual(seeds, [7, 8, 9])
        self.assertEqual(audio[0, 0], 8)          # take 2 (seed 8) won the rerank
        self.assertEqual(p.take_seed, 8)
        self.assertEqual(p.take_scores, [0.6, 0.9, 0.4])


class StitchTests(unittest.TestCase):
    def test_crossfade_keeps_everything_but_the_overlap(self):
        a, b = np.ones((2, 1000), np.float32), np.ones((2, 500), np.float32)
        out = stitch.crossfade_concat([a, b], 1000, ms=80)
        self.assertEqual(out.shape, (2, 1420))
        self.assertTrue(np.all(out[:, 950] > 0.99))

    def test_fade_out_never_changes_length(self):
        x = np.ones((2, 3000), np.float32)
        y = stitch.fade_out(x, 1000, 1.5)
        self.assertEqual(y.shape, x.shape)
        self.assertAlmostEqual(float(y[0, -1]), 0.0, places=5)
        self.assertEqual(float(y[0, 1000]), 1.0)


class OrderingTests(unittest.TestCase):
    def test_generator_released_before_demucs_loads(self):
        events: list[str] = []

        class FakeManager:
            def set_stage(self, _):
                pass

            def free_vram_gb(self):
                return 15.0

            def activate(self, name):
                mgr = self

                class Ctx:
                    async def __aenter__(self):
                        events.append(f"load:{name}")
                        return mgr

                    async def __aexit__(self, *exc):
                        events.append(f"release:{name}")

                return Ctx()

            def generate(self, *a):
                return np.zeros((2, 32000), np.float32), 32000

            def separate(self, audio, sr, prog):
                return {"drums": audio, "bass": audio, "melody": audio, "vocals": audio}, sr

        async def save(_):
            events.append("save_mix")

        p = pipeline.plan("musicgen", "beat", project(), 3)
        with patch.object(pipeline, "memory_manager", FakeManager()):
            stems = asyncio.run(pipeline.produce(p, SETTINGS, "/tmp", lambda f, m: None, True, save))
        self.assertEqual(events, ["load:beatmaker", "release:beatmaker", "save_mix",
                                  "load:stem_splitter", "release:stem_splitter"])
        self.assertEqual(sorted(stems), ["bass", "drums", "melody", "vocals"])

    def test_ace_renders_the_whole_song_in_one_call(self):
        calls: list[float] = []
        events: list[str] = []

        class Node:
            def generate(self, req, prog):
                calls.append(req["duration"])
                return np.ones((2, int(req["duration"] * 100)), np.float32), 100

        class Manager:
            def set_stage(self, _):
                pass

            def activate(self, name):
                class Ctx:
                    async def __aenter__(self):
                        events.append(name)
                        return Node()

                    async def __aexit__(self, *exc):
                        pass
                return Ctx()

        p = pipeline.plan("ace_step", "full", long_project(), 5)
        with patch.object(pipeline, "memory_manager", Manager()):
            audio, sr = asyncio.run(pipeline.generate_mix(p, LONG, "/tmp", lambda f, m: None))
        self.assertEqual(events, ["full_song"])
        self.assertEqual(calls, [round(p.seconds, 2)])  # one continuous pass, whole-song duration
        self.assertEqual(audio.shape[1], int(calls[0] * 100))
        self.assertAlmostEqual(float(audio[0, -1]), 0.0, places=5)


class WorkerProtocolTests(unittest.TestCase):
    def test_worker_roundtrip_and_shutdown(self):
        from app import config
        from app.core.memory_manager import NodeSpec
        from app.engines.worker import WorkerNode

        with tempfile.TemporaryDirectory() as tmp:
            venv = Path(tmp) / "fake" / ".venv"
            venv.mkdir(parents=True)
            workers = Path(tmp) / "workers"
            workers.mkdir()
            (workers / "_protocol.py").write_text((config.WORKERS_DIR / "_protocol.py").read_text())
            (workers / "fake_worker.py").write_text(textwrap.dedent("""
                import os, sys
                sys.path.insert(0, os.path.dirname(__file__))
                import _protocol as proto
                print("noise from a library")
                def run(state, req):
                    proto.progress(0.5, "half")
                    return {"echo": req["x"] * state}
                proto.serve(lambda: 2, run)
            """))

            class Fake(WorkerNode):
                env_name, script = "fake", "fake_worker.py"
                spec = NodeSpec("fake", "Fake", "", "none", "fp32", 0.0)

                @property
                def python(self) -> Path:
                    return Path(sys.executable)

            node = Fake()
            seen = []
            with patch.object(config, "ENGINES_DIR", Path(tmp)), \
                    patch.object(config, "WORKERS_DIR", workers):
                self.assertFalse(node.available)
                (venv / "morpheus_ready").write_text("ok")
                self.assertTrue(node.available)
                node.load()
                self.assertEqual(node.call({"x": 21}, lambda f, m: seen.append(m))["echo"], 42)
                proc = node.proc
                node.unload()
            self.assertEqual(seen, ["half"])
            self.assertIsNotNone(proc.poll())


if __name__ == "__main__":
    unittest.main()
