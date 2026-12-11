"""RunPod cloud execution tests: HTTP fully mocked, no GPU, no network."""
from __future__ import annotations

import asyncio
import base64
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.engines import pipeline, runpod_client  # noqa: E402

httpx = runpod_client.httpx  # real httpx or the pinned httpx2 fork

SETTINGS = {"genre": "Trap", "substyle": "drill", "bpm": 140, "key": "F# Minor", "prompt": "",
            "structure": [{"name": "Intro", "type": "intro", "bars": 4},
                          {"name": "Strofa 1", "type": "verse", "bars": 8}]}
LYRICS = {"language": "it", "sections": [
    {"name": "Strofa 1", "type": "verse", "text": "Barra uno\nBarra due", "flow": ""}]}


def _wav_b64(seconds: float = 0.05, sr: int = 48000) -> str:
    data = np.zeros((int(sr * seconds), 2), np.float32)
    buf = io.BytesIO()
    sf.write(buf, data, sr, format="WAV", subtype="PCM_16")
    return base64.b64encode(buf.getvalue()).decode()


def _wav_bytes(seconds: float = 0.05, sr: int = 48000) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, np.zeros((int(sr * seconds), 2), np.float32), sr,
             format="WAV", subtype="PCM_16")
    return buf.getvalue()


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


class ConfigTests(unittest.TestCase):
    def test_resolve_uses_request_fields_and_strips_action_tail(self):
        cfg = runpod_client.RunPodConfig.resolve("https://api.runpod.ai/v2/abc/runsync", "k1")
        self.assertEqual(cfg.endpoint_url, "https://api.runpod.ai/v2/abc")
        self.assertEqual(cfg.headers["Authorization"], "Bearer k1")

    def test_resolve_falls_back_to_env(self):
        with patch.object(config, "RUNPOD_ENDPOINT_URL", "https://x/v2/e9"), \
                patch.object(config, "RUNPOD_API_KEY", "env-key"):
            cfg = runpod_client.RunPodConfig.resolve(None, None)
        self.assertEqual((cfg.endpoint_url, cfg.api_key), ("https://x/v2/e9", "env-key"))

    def test_missing_credentials_are_a_clear_error(self):
        with patch.object(config, "RUNPOD_ENDPOINT_URL", ""), \
                patch.object(config, "RUNPOD_API_KEY", ""):
            with self.assertRaises(runpod_client.RunPodError):
                runpod_client.RunPodConfig.resolve(None, None)
            with self.assertRaises(runpod_client.RunPodError):
                runpod_client.RunPodConfig.resolve("https://api.runpod.ai/v2/e", None)


class PayloadTests(unittest.TestCase):
    def test_runpod_request_carries_prompt_lyrics_duration_seed_mode_engine(self):
        p = pipeline.plan("yue", "full", {"settings": SETTINGS, "lyrics": LYRICS}, 42)
        req = pipeline.runpod_request(p, SETTINGS)
        self.assertEqual((req["prompt"], req["lyrics"]), (p.caption, p.lyrics))
        self.assertEqual((req["seed"], req["mode"], req["engine"]), (42, "full", "yue"))
        self.assertEqual((req["bpm"], req["key"]), (140, "F# Minor"))
        self.assertEqual(req["duration"], round(p.seconds, 2))
        self.assertNotIn("out_dir", req)


class GenerateAudioTests(unittest.TestCase):
    def setUp(self):
        self.cfg = runpod_client.RunPodConfig("https://api.runpod.ai/v2/e1", "key")
        self.poll = patch.object(config, "RUNPOD_POLL_S", 0.001)
        self.poll.start()

    def tearDown(self):
        self.poll.stop()

    def _run(self, client, tmp: Path, payload=None):
        return asyncio.run(runpod_client.generate_audio(
            self.cfg, payload or {"engine": "yue", "duration": 30}, str(tmp),
            lambda f, m: None, client=client))

    def test_run_then_poll_until_completed_and_decode_b64(self):
        calls = []

        def handler(request):
            calls.append(request.url.path)
            if request.url.path.endswith("/run"):
                return httpx.Response(200, json={"id": "job1", "status": "IN_QUEUE"})
            if "/status/" in request.url.path:
                status = "IN_PROGRESS" if calls.count("/v2/e1/status/job1") <= 1 else "COMPLETED"
                out = {"audio_b64": _wav_b64()} if status == "COMPLETED" else {}
                return httpx.Response(200, json={"id": "job1", "status": status, "output": out})
            return httpx.Response(404)

        import tempfile
        with tempfile.TemporaryDirectory() as td:
            audio, sr = asyncio.run(runpod_client.generate_audio(
                self.cfg, {"engine": "yue", "duration": 30}, td,
                lambda f, m: None, client=_client(handler)))
            self.assertEqual(sr, 48000)
            self.assertEqual(audio.shape, (2, 2400))
            self.assertTrue((Path(td) / "runpod_yue.wav").exists())
        self.assertIn("/v2/e1/run", calls[0])
        self.assertGreaterEqual(len([c for c in calls if "/status/" in c]), 2)

    def test_audio_url_output_is_downloaded(self):
        wav = _wav_bytes()

        def handler(request):
            if request.url.path.endswith("/run"):
                return httpx.Response(200, json={
                    "id": "j2", "status": "COMPLETED",
                    "output": {"audio_url": "https://cdn.example/song.wav"}})
            if request.url.host == "cdn.example":
                return httpx.Response(200, content=wav)
            return httpx.Response(404)

        import tempfile
        with tempfile.TemporaryDirectory() as td:
            audio, sr = self._run(_client(handler), Path(td))
        self.assertEqual((audio.shape[0], sr), (2, 48000))

    def test_failed_job_and_worker_error_raise_runpod_error(self):
        import tempfile

        def failed(request):
            return httpx.Response(200, json={"id": "j3", "status": "FAILED", "error": "OOM"})

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(runpod_client.RunPodError, "OOM"):
                self._run(_client(failed), Path(td))

        def worker_error(request):
            return httpx.Response(200, json={"id": "j4", "status": "COMPLETED",
                                             "output": {"error": "model load failed"}})

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(runpod_client.RunPodError, "model load failed"):
                self._run(_client(worker_error), Path(td))

    def test_http_error_and_missing_audio_are_errors(self):
        import tempfile

        def bad_request(request):
            return httpx.Response(403, json={"error": "invalid api key"})

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(runpod_client.RunPodError, "403"):
                self._run(_client(bad_request), Path(td))

        def empty_output(request):
            return httpx.Response(200, json={"id": "j5", "status": "COMPLETED", "output": {}})

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(runpod_client.RunPodError, "senza audio"):
                self._run(_client(empty_output), Path(td))


class CloudPipelineTests(unittest.TestCase):
    def test_cloud_skips_local_engine_and_still_splits_with_demucs(self):
        events: list[str] = []
        sent: list[dict] = []

        async def fake_generate(cfg, payload, out_dir, progress):
            sent.append(payload)
            return np.ones((2, 32000), np.float32), 32000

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

            def separate(self, audio, sr, prog):
                return {"drums": audio, "bass": audio, "melody": audio, "vocals": audio}, sr

        async def save(_):
            events.append("save_mix")

        cfg = runpod_client.RunPodConfig("https://api.runpod.ai/v2/e1", "key")
        p = pipeline.plan("yue", "full", {"settings": SETTINGS, "lyrics": LYRICS}, 7)
        with patch.object(pipeline, "memory_manager", FakeManager()), \
                patch.object(pipeline.runpod_client, "generate_audio", fake_generate):
            stems = asyncio.run(pipeline.produce(p, SETTINGS, "/tmp", lambda f, m: None,
                                                 True, save, runpod=cfg))
        # the local GPU engine is never woken: only Demucs runs locally
        self.assertEqual(events, ["save_mix", "load:stem_splitter", "release:stem_splitter"])
        self.assertEqual(sorted(stems), ["bass", "drums", "melody", "vocals"])
        self.assertEqual(sent[0]["engine"], "yue")
        self.assertEqual(sent[0]["seed"], 7)


if __name__ == "__main__":
    unittest.main()
