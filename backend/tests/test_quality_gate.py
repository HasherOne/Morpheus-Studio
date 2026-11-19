"""Quality Gate: word coverage, loop detection and single-pass retry (faster-whisper mocked)."""
import asyncio
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.engines import pipeline  # noqa: E402

# torch must be imported before patch.dict(sys.modules): the lazy import inside
# verify_vocal_quality would otherwise be wiped from sys.modules on patch exit.
try:
    import torch  # noqa: F401
except Exception:
    pass


def fake_whisper(transcript: str):
    """A faster_whisper stand-in returning a fixed transcript."""
    module = types.ModuleType("faster_whisper")

    class _Seg:
        def __init__(self, text):
            self.text = text

    class WhisperModel:
        calls = []

        def __init__(self, *args, **kwargs):
            WhisperModel.calls.append((args, kwargs))

        def transcribe(self, path, **kwargs):
            WhisperModel.calls.append(("transcribe", str(path), kwargs))
            return [_Seg(transcript)], None

    module.WhisperModel = WhisperModel
    return module


class WordTests(unittest.TestCase):
    def test_words_ignore_tags_flow_and_accents(self):
        text = "[Verse]\nCittà di vetro, cuore...\nFLOW: laid back\n[Chorus]\nNotte, notte."
        self.assertEqual(pipeline._vocal_words(text),
                         ["citta", "di", "vetro", "cuore", "notte", "notte"])

    def test_tail_loop_needs_four_identical(self):
        self.assertTrue(pipeline._tail_loop(["a", "b", "x", "x", "x", "x"]))
        self.assertFalse(pipeline._tail_loop(["a", "b", "x", "x", "x"]))
        self.assertFalse(pipeline._tail_loop(["x", "x", "y", "x"]))


class VerifyTests(unittest.TestCase):
    def _verify(self, transcript, lyrics, language="it"):
        module = fake_whisper(transcript)
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "block.wav"
            import soundfile as sf
            sf.write(str(wav), np.zeros((16000, 2), np.float32), 16000)
            with patch.dict(sys.modules, {"faster_whisper": module}):
                return pipeline.verify_vocal_quality(wav, lyrics, language)

    def test_full_coverage_passes(self):
        report = self._verify("Città di vetro, cuore Notte Notte",
                              "[Verse]\nCittà di vetro, cuore.\n[Chorus]\nNotte. Notte.")
        self.assertTrue(report["ok"])
        self.assertEqual(report["coverage"], 1.0)
        self.assertFalse(report["loop"])

    def test_rap_like_partial_coverage_still_passes(self):
        # Whisper misses some words on aggressive beats: with the low floor this is not retried.
        report = self._verify("Città vetro Notte",
                              "[Verse]\nCittà di vetro, cuore.\n[Chorus]\nNotte. Notte.")
        self.assertTrue(report["ok"])
        self.assertGreaterEqual(report["coverage"], pipeline.QUALITY_MIN_COVERAGE)

    def test_low_coverage_fails(self):
        report = self._verify("solo una parola",
                              "[Verse]\nCittà di vetro, cuore.\n[Chorus]\nNotte. Notte.")
        self.assertFalse(report["ok"])
        self.assertLess(report["coverage"], pipeline.QUALITY_MIN_COVERAGE)

    def test_tail_loop_fails_even_with_full_words(self):
        report = self._verify("Città di vetro cuore Notte Notte Notte Notte",
                              "[Verse]\nCittà di vetro, cuore.\n[Chorus]\nNotte. Notte.")
        self.assertFalse(report["ok"])
        self.assertTrue(report["loop"])


class RetryTests(unittest.TestCase):
    def _project(self):
        return {
            "settings": {"genre": "Trap", "substyle": "drill", "bpm": 140, "key": "F# Minor",
                         "prompt": "",
                         "structure": [{"name": "Strofa", "type": "verse", "bars": 8}]},
            "lyrics": {"language": "it", "sections": [
                {"name": "Strofa", "type": "verse", "text": "parola uno\nparola due",
                 "flow": ""}]},
        }

    class _Manager:
        def __init__(self, node):
            self._node = node

        def set_stage(self, _):
            pass

        def activate(self, name):
            node = self._node

            class Ctx:
                async def __aenter__(self):
                    return node

                async def __aexit__(self, *exc):
                    pass
            return Ctx()

    class Node:
        def __init__(self):
            self.calls = []

        def generate(self, req, prog):
            self.calls.append(req["seed"])
            return np.ones((2, 400), np.float32), 100

    def test_failed_pass_retries_once_with_seed_plus_one(self):
        project = self._project()
        p = pipeline.plan("ace_step", "full", project, 7)

        class _Seg:
            def __init__(self, text):
                self.text = text

        transcripts = iter(["parola", "parola uno parola due"])
        module = types.ModuleType("faster_whisper")

        class WhisperModel:
            def __init__(self, *a, **k):
                pass

            def transcribe(self, *a, **k):
                return [_Seg(next(transcripts, "parola uno parola due"))], None

        module.WhisperModel = WhisperModel
        node = self.Node()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {"faster_whisper": module}), \
                patch.object(pipeline, "memory_manager", self._Manager(node)):
            audio, sr = asyncio.run(pipeline.generate_mix(p, project["settings"], tmp,
                                                          lambda f, m: None, quality_gate=True))
        self.assertEqual(node.calls, [7, 8])  # first take fails the gate, retried once with seed+1
        self.assertEqual(sr, 100)
        self.assertEqual(audio.shape, (2, 400))

    def test_gate_disabled_never_calls_whisper(self):
        module = fake_whisper("parola uno parola due")
        project = self._project()
        p = pipeline.plan("ace_step", "full", project, 7)
        node = self.Node()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {"faster_whisper": module}), \
                patch.object(pipeline, "memory_manager", self._Manager(node)):
            asyncio.run(pipeline.generate_mix(p, project["settings"], tmp, lambda f, m: None,
                                              quality_gate=False))
        self.assertEqual(module.WhisperModel.calls, [])


if __name__ == "__main__":
    unittest.main()
