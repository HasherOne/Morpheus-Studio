"""Step 3 production pipeline.

engine node (MusicGen / ACE-Step / YuE2) -> release + VRAM purge -> Demucs node
-> four timeline stems. The two GPU phases are separate ``activate`` blocks, so
the generator is fully unloaded before Demucs is even loaded."""
from __future__ import annotations

import asyncio
import gc
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from math import gcd
from pathlib import Path
from typing import Any, Awaitable, Callable

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from starlette.concurrency import run_in_threadpool

from ..config import SAMPLE_RATE
from ..core.memory_manager import memory_manager
from . import prompts, runpod_client, stitch

Update = Callable[[float, str], None]

# Quality Gate: faster-whisper (small, fp16, <1 GB VRAM) checks every sung block before the stitch.
# Off by default: on aggressive rap beats Whisper rejects good takes and the seed+1 retry
# breaks beat/voice coherence. When enabled it only retries on extreme tail loops; the word
# coverage floor is low so normal rap diction is not flagged.
QUALITY_MIN_COVERAGE = 0.40
QUALITY_LOOP_WORDS = 4
WHISPER_MODEL = "small"

ENGINE_NODES = {"musicgen": "beatmaker", "ace_step": "full_song", "yue": "yue", "minimax": "minimax"}
VOCAL_ENGINES = {"ace_step", "yue", "minimax"}
_LANG_NAMES = {"it": "Italian", "en": "English", "fr": "French"}


class PipelineError(ValueError):
    """Request that cannot run (wrong engine/mode combination, missing lyrics)."""


@dataclass
class Plan:
    engine: str
    mode: str
    seed: int
    seconds: float
    caption: str
    lyrics: str
    language: str
    guidance: float | None = None
    vocal_temperature: float | None = None
    vocal_cot: str | None = None
    # Filled by best-of-N reranking: coverage score per take and the winning seed.
    take_scores: list[float] | None = None
    take_seed: int | None = None


def plan(engine: str, mode: str, project: dict[str, Any], seed: int,
         guidance: float | None = None, vocal_temperature: float | None = None,
         vocal_cot: str | None = None) -> Plan:
    """Validate the request and derive every engine input from the project."""
    if engine == "musicgen" and mode == "full":
        raise PipelineError("MusicGen genera solo strumentali: per Beat + Voce usa ACE-Step o YuE2")
    if engine == "yue" and mode == "beat":
        raise PipelineError("YuE2 genera brani cantati: per il solo beat usa MusicGen o ACE-Step")
    settings = project["settings"]
    vocals = mode == "full" and engine in VOCAL_ENGINES
    lyrics = prompts.tagged_lyrics(project, engine) if vocals else ""
    if vocals and not lyrics:
        raise PipelineError("Beat + Voce: scrivi o genera prima il testo nell'AI Lyricist")
    language = prompts.lyrics_language(project)
    caption = prompts.caption(settings, vocals, language)
    if engine == "yue":
        caption = f"{_LANG_NAMES[language]}, {caption}"
        if language == "it":
            caption = f"{caption}, {prompts.YUE_DICTION_IT}"
    # Both vocal engines render the whole song in one continuous pass (one seed, one style).
    if engine == "yue":
        seconds = prompts.yue_seconds(lyrics, settings.get("bpm", 140))
    elif vocals:
        # ACE-Step and MiniMax Music 3: bars + syllable-scaled line time + intro pad.
        seconds = prompts.ace_seconds(project)
    else:
        seconds = prompts.song_seconds(settings)
    return Plan(engine, mode, seed, seconds, caption, lyrics, language,
                guidance, vocal_temperature, vocal_cot)


def worker_request(p: Plan, settings: dict[str, Any], out_dir: str,
                   seed: int | None = None) -> dict[str, Any]:
    """JSON payload for the ACE-Step / YuE2 workers (one continuous pass)."""
    req = {"caption": p.caption, "lyrics": p.lyrics, "language": p.language,
           "bpm": settings["bpm"], "key": settings["key"], "duration": round(p.seconds, 2),
           "seed": p.seed if seed is None else seed, "out_dir": out_dir}
    if p.guidance:
        req["guidance"] = p.guidance
    if p.vocal_temperature:
        req["temperature"] = p.vocal_temperature
    if p.vocal_cot:
        req["cot"] = p.vocal_cot
    return req


def runpod_request(p: Plan, settings: dict[str, Any], seed: int | None = None) -> dict[str, Any]:
    """JSON payload for the RunPod worker (``deploy/runpod_handler.py``)."""
    req = {"prompt": p.caption, "lyrics": p.lyrics, "language": p.language,
           "bpm": settings["bpm"], "key": settings["key"], "duration": round(p.seconds, 2),
           "seed": p.seed if seed is None else seed, "mode": p.mode, "engine": p.engine}
    if p.guidance:
        req["guidance"] = p.guidance
    if p.vocal_temperature:
        req["temperature"] = p.vocal_temperature
    if p.vocal_cot:
        req["cot"] = p.vocal_cot
    return req


def to_timeline(audio: np.ndarray, sr: int) -> np.ndarray:
    """(channels, samples) at ``sr`` -> (samples, 2) float32 at the studio rate."""
    x = np.atleast_2d(np.asarray(audio, dtype=np.float32))
    if x.shape[0] == 1:
        x = np.repeat(x, 2, axis=0)
    x = x[:2]
    if sr != SAMPLE_RATE:
        g = gcd(sr, SAMPLE_RATE)
        x = resample_poly(x, SAMPLE_RATE // g, sr // g, axis=1)
    return np.clip(x.T, -1.0, 1.0).astype(np.float32)


def _scaled(update: Update, lo: float, hi: float) -> Update:
    def inner(frac: float, msg: str) -> None:
        memory_manager.set_stage(msg)
        update(lo + (hi - lo) * max(0.0, min(1.0, frac)), msg)
    return inner


# ----------------------------------------------------------------- quality gate
def _vocal_words(text: str) -> list[str]:
    """Expected-sung words: section tags and FLOW lines dropped, accents/punctuation removed."""
    words: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("[") or line.lower().startswith("flow"):
            continue
        line = unicodedata.normalize("NFKD", line.lower())
        line = "".join(c for c in line if not unicodedata.combining(c))
        words.extend(w for w in re.findall(r"[a-z0-9']+", line) if w.strip("'"))
    return words


def _tail_loop(words: list[str], n: int = QUALITY_LOOP_WORDS) -> bool:
    """4+ identical words repeated consecutively at the very end of the transcript."""
    if len(words) < n:
        return False
    tail = words[-n:]
    return len(set(tail)) == 1


def verify_vocal_quality(audio_path: str | Path, expected_lyrics: str,
                         language: str = "it") -> dict[str, Any]:
    """Transcribe one sung block with faster-whisper and score it.

    Returns coverage (share of expected words heard), loop (tail repetition) and ok.
    The model is loaded for this call only and its VRAM is released immediately after."""
    from faster_whisper import WhisperModel

    model = WhisperModel(WHISPER_MODEL, device="cuda", compute_type="float16")
    try:
        segments, _ = model.transcribe(str(audio_path), language=language, beam_size=5)
        transcript = " ".join(seg.text for seg in segments)
    finally:
        del model
        gc.collect()
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass
    heard = _vocal_words(transcript)
    expected = _vocal_words(expected_lyrics)
    if not expected:
        return {"ok": True, "coverage": 1.0, "loop": False, "transcript": transcript}
    coverage = sum((Counter(expected) & Counter(heard)).values()) / len(expected)
    loop = _tail_loop(heard)
    return {"ok": coverage >= QUALITY_MIN_COVERAGE and not loop,
            "coverage": round(coverage, 3), "loop": loop, "transcript": transcript}


def _quality_checked(node: Any, p: Plan, settings: dict[str, Any], out_dir: str,
                     audio: np.ndarray, sr: int, prog: Update, update: Update) -> tuple[np.ndarray, int]:
    """Quality Gate on the whole sung track: verify, and retry once with seed+1 if it fails."""
    if not p.lyrics:
        return audio, sr
    path = Path(out_dir) / "quality_mix.wav"
    sf.write(str(path), audio.T, sr)
    try:
        report = verify_vocal_quality(path, p.lyrics, p.language)
    except Exception as exc:  # gate must never break a generation
        update(0.0, f"Quality Gate · controllo non disponibile ({exc})")
        return audio, sr
    finally:
        path.unlink(missing_ok=True)
    if report["ok"]:
        prog(0.97, f"Quality Gate · {report['coverage']:.0%} parole riconosciute")
        return audio, sr
    reason = "loop finale" if report["loop"] else f"solo {report['coverage']:.0%} parole riconosciute"
    prog(0.0, f"Quality Gate · {reason}: ritentativo con seed {p.seed + 1}")
    retry, retry_sr = node.generate(worker_request(p, settings, out_dir, seed=p.seed + 1), prog)
    path2 = Path(out_dir) / "quality_mix_retry.wav"
    sf.write(str(path2), retry.T, retry_sr)
    try:
        report2 = verify_vocal_quality(path2, p.lyrics, p.language)
        prog(0.99, f"Quality Gate · retry {report2['coverage']:.0%}"
                  + (" (ancora diffuso)" if not report2["ok"] else ""))
    except Exception:
        pass
    finally:
        path2.unlink(missing_ok=True)
    return retry, retry_sr


class _CloudEngine:
    """Sync adapter: lets the Quality Gate retry a RunPod job like a local worker node."""

    def __init__(self, cfg: runpod_client.RunPodConfig, p: Plan,
                 settings: dict[str, Any], out_dir: str) -> None:
        self.cfg, self.p, self.settings, self.out_dir = cfg, p, settings, out_dir

    def generate(self, request: dict[str, Any], prog: Update) -> tuple[np.ndarray, int]:
        payload = runpod_request(self.p, self.settings, seed=request["seed"])
        return asyncio.run(runpod_client.generate_audio(self.cfg, payload, self.out_dir, prog))


async def _best_of_takes(p: Plan, settings: dict[str, Any], out_dir: str,
                         update: Update, takes: int,
                         runpod: runpod_client.RunPodConfig | None) -> tuple[np.ndarray, int]:
    """Generate ``takes`` candidates on seeds ``p.seed + i``, whisper-score each on CPU
    and keep the take with the best lyric coverage (loops penalized). RunPod takes
    run as parallel jobs; local takes queue inside the single activated node."""
    lo, hi = 0.05, 0.55
    span = (hi - lo) / takes
    candidates: list[tuple[np.ndarray, int]] = []
    if runpod is not None:
        update(lo, f"Best-of-{takes} · {takes} job in parallelo su RunPod")

        async def one(i: int) -> tuple[np.ndarray, int]:
            return await runpod_client.generate_audio(
                runpod, runpod_request(p, settings, seed=p.seed + i), out_dir,
                _scaled(update, lo + i * span, lo + (i + 1) * span))

        candidates = list(await asyncio.gather(*(one(i) for i in range(takes))))
    else:
        node_name = ENGINE_NODES[p.engine]
        update(lo, f"risveglio nodo {node_name} · Best-of-{takes}")
        async with memory_manager.activate(node_name) as node:
            for i in range(takes):
                update(lo + i * span, f"Best-of-{takes} · take {i + 1}/{takes} (seed {p.seed + i})")
                candidates.append(await run_in_threadpool(
                    node.generate, worker_request(p, settings, out_dir, seed=p.seed + i),
                    _scaled(update, lo + i * span, lo + (i + 1) * span)))
    prog = _scaled(update, hi, 0.58)
    scores: list[float] = []
    for i, (audio, sr) in enumerate(candidates):
        path = Path(out_dir) / f"take{i + 1}.wav"
        await run_in_threadpool(sf.write, str(path), audio.T, sr)
        try:
            rep = await run_in_threadpool(verify_vocal_quality, path, p.lyrics, p.language)
            score = rep["coverage"] - (0.5 if rep["loop"] else 0.0)
            scores.append(score)
            prog((i + 1) / takes,
                 f"Best-of-{takes} · take {i + 1}: {rep['coverage']:.0%} parole"
                 + (" (loop)" if rep["loop"] else ""))
        except Exception:
            scores.append(-1.0)
        finally:
            path.unlink(missing_ok=True)
    best = max(range(takes), key=lambda i: scores[i])
    p.take_scores = [round(s, 3) for s in scores]
    p.take_seed = p.seed + best
    update(0.58, f"Best-of-{takes} · scelto take {best + 1} "
                 f"(seed {p.take_seed}, {max(scores):.0%} parole)")
    return candidates[best]


async def generate_mix(p: Plan, settings: dict[str, Any], out_dir: str,
                       update: Update, quality_gate: bool = False,
                       runpod: runpod_client.RunPodConfig | None = None,
                       takes: int = 1) -> tuple[np.ndarray, int]:
    """GPU phase 1: local engine node, or the RunPod endpoint when ``runpod`` is set."""
    prog = _scaled(update, 0.05, 0.58)
    if p.lyrics and takes > 1:
        audio, sr = await _best_of_takes(p, settings, out_dir, update, takes, runpod)
        return stitch.fade_out(audio, sr), sr
    if runpod is not None:
        update(0.03, "invio job a RunPod")
        audio, sr = await runpod_client.generate_audio(
            runpod, runpod_request(p, settings), out_dir, prog)
        if quality_gate:
            cloud = _CloudEngine(runpod, p, settings, out_dir)
            audio, sr = await run_in_threadpool(_quality_checked, cloud, p, settings, out_dir,
                                                audio, sr, prog, update)
        return (stitch.fade_out(audio, sr) if p.lyrics else audio), sr
    node_name = ENGINE_NODES[p.engine]
    update(0.03, f"risveglio nodo {node_name}")
    async with memory_manager.activate(node_name) as node:
        if p.engine == "musicgen":
            return await run_in_threadpool(node.generate, p.caption, p.seconds, p.seed, prog)
        audio, sr = await run_in_threadpool(node.generate, worker_request(p, settings, out_dir), prog)
        if quality_gate:
            audio, sr = await run_in_threadpool(_quality_checked, node, p, settings, out_dir,
                                                audio, sr, prog, update)
        return (stitch.fade_out(audio, sr) if p.lyrics else audio), sr


async def split_stems(audio: np.ndarray, sr: int, update: Update) -> dict[str, np.ndarray]:
    """GPU phase 2: Demucs, started only after the generator has been purged."""
    free = memory_manager.free_vram_gb()
    update(0.6, "VRAM liberata" + (f" ({free:.1f} GB liberi)" if free is not None else "")
           + " · avvio Demucs")
    async with memory_manager.activate("stem_splitter") as node:
        stems, rate = await run_in_threadpool(node.separate, audio, sr, _scaled(update, 0.62, 0.9))
    return {k: to_timeline(v, rate) for k, v in stems.items()}


async def produce(p: Plan, settings: dict[str, Any], out_dir: str, update: Update,
                  separate: bool, save_mix: Callable[[np.ndarray], Awaitable[None]],
                  quality_gate: bool = False,
                  runpod: runpod_client.RunPodConfig | None = None,
                  takes: int = 1) -> dict[str, np.ndarray]:
    """Full chain; the raw mix is saved before separation so it is never lost."""
    audio, sr = await generate_mix(p, settings, out_dir, update, quality_gate, runpod, takes)
    mix = to_timeline(audio, sr)
    await save_mix(mix)
    if not separate:
        return {"mix": mix}
    return await split_stems(audio, sr, update)
