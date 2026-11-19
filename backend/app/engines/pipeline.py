"""Step 3 production pipeline.

engine node (MusicGen / ACE-Step / YuE2) -> release + VRAM purge -> Demucs node
-> four timeline stems. The two GPU phases are separate ``activate`` blocks, so
the generator is fully unloaded before Demucs is even loaded."""
from __future__ import annotations

import gc
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from math import gcd
from pathlib import Path
from typing import Any, Awaitable, Callable

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from starlette.concurrency import run_in_threadpool

from ..config import SAMPLE_RATE
from ..core.memory_manager import memory_manager
from . import prompts, stitch

Update = Callable[[float, str], None]

# YuE2 is generated in blocks like ACE-Step once the song is long: one call for a
# multi-minute song smears the vocal in the second half.
YUE_BLOCK_BARS = 12  # long verses (13-17 syllables) sing cleaner in shorter blocks
YUE_BLOCK_SECONDS = 75.0
YUE_BLOCK_JOIN_MS = 80
YUE_FADE_S = 4.0  # yue_worker fades the last seconds of every render; joined blocks drop that tail

# Quality Gate: faster-whisper (small, fp16, <1 GB VRAM) checks every sung block before the stitch.
# Off by default: on aggressive rap beats Whisper rejects good takes and the seed+1 retry
# breaks beat/voice coherence. When enabled it only retries on extreme tail loops; the word
# coverage floor is low so normal rap diction is not flagged.
QUALITY_MIN_COVERAGE = 0.40
QUALITY_LOOP_WORDS = 4
WHISPER_MODEL = "small"

ENGINE_NODES = {"musicgen": "beatmaker", "ace_step": "full_song", "yue": "yue"}
VOCAL_ENGINES = {"ace_step", "yue"}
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
    segments: list[prompts.Segment] = field(default_factory=list)


def plan(engine: str, mode: str, project: dict[str, Any], seed: int) -> Plan:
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
    seconds = prompts.yue_seconds(lyrics, settings.get("bpm", 140)) if engine == "yue" else prompts.song_seconds(settings)
    segments: list[prompts.Segment] = []
    if engine == "ace_step":
        segments = (prompts.vocal_segments(project) if vocals
                    else [prompts.Segment([], "", round(seconds, 2))])
        seconds = sum(s.duration for s in segments)
    if engine == "yue" and vocals:
        segments = _yue_segments_plan(project, settings, seconds)
        if segments:
            seconds = sum(s.duration for s in segments)
    return Plan(engine, mode, seed, seconds, caption, lyrics, language, segments)


def worker_request(p: Plan, settings: dict[str, Any], out_dir: str,
                   seg: prompts.Segment | None = None, seed: int | None = None) -> dict[str, Any]:
    """JSON payload for the ACE-Step / YuE2 workers (one segment if given)."""
    lyrics, duration = (seg.lyrics, seg.duration) if seg else (p.lyrics, round(p.seconds, 2))
    return {"caption": p.caption, "lyrics": lyrics, "language": p.language,
            "bpm": settings["bpm"], "key": settings["key"], "duration": duration,
            "seed": p.seed if seed is None else seed, "out_dir": out_dir}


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


def _yue_sections(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Structure sections with YuE2-ready lines (standard Italian spelling, stress accents)."""
    lyr = project.get("lyrics", {}).get("sections", [])
    by_name = {s.get("name"): s for s in lyr}
    out = []
    for i, sec in enumerate(project["settings"].get("structure", [])):
        src = by_name.get(sec.get("name")) or (lyr[i] if i < len(lyr) else {})
        out.append({"name": sec.get("name", ""), "tag": prompts.section_tag(sec),
                    "type": sec.get("type", "verse"), "bars": int(sec.get("bars", 0)),
                    "lines": prompts.engine_lines(project, src.get("text", ""), "yue")})
    return out


def _yue_blocks(sections: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Consecutive sections packed into blocks of at most ``YUE_BLOCK_BARS`` bars;
    Intro joins the next block, Outro the previous one."""
    groups: list[list[dict[str, Any]]] = []
    pending: list[dict[str, Any]] = []
    for sec in sections:
        if sec["type"] == "outro" and groups and not pending:
            groups[-1].append(sec)
            continue
        pending.append(sec)
        if sec["type"] != "intro":
            groups.append(pending)
            pending = []
    if pending:
        groups.append(pending)
    blocks: list[list[dict[str, Any]]] = []
    for group in groups:
        cur: list[dict[str, Any]] = []
        for sec in group:
            if cur and sum(x["bars"] for x in cur) + sec["bars"] > YUE_BLOCK_BARS:
                blocks.append(cur)
                cur = []
            cur.append(sec)
        if cur:
            blocks.append(cur)
    return blocks


def _yue_block_lyrics(block: list[dict[str, Any]], first: bool, last: bool,
                      sung_outro: bool) -> str:
    """One block as YuE2 lyrics: an empty ``[Intro]`` only on the first block, the closing
    empty ``[Outro]`` only on the last one (``[Instrumental]`` first if nothing is sung there)."""
    parts = []
    for i, sec in enumerate(block):
        if not sec["lines"] and not (first and i == 0 and sec["type"] == "intro" and sec.get("had_lines")):
            continue
        parts.append("\n".join([f"[{sec['tag']}]", *sec["lines"]]))
    if last:
        if not sung_outro:
            parts.append("[Instrumental]")
        parts.append("[Outro]\n\n")
    return "\n\n".join(parts)


def _yue_segments_plan(project: dict[str, Any], settings: dict[str, Any],
                       seconds: float) -> list[prompts.Segment]:
    """YuE2 blocks once the song is long; ``[]`` keeps the single-pass generation."""
    sections = _yue_sections(project)
    total_bars = sum(s["bars"] for s in sections)
    if total_bars <= YUE_BLOCK_BARS and seconds <= YUE_BLOCK_SECONDS:
        return []
    # YuE2 treats [Intro] as instrumental: its lines open the first Verse, [Intro] stays empty.
    intro = next((s for s in sections if s["tag"] == "Intro" and s["lines"]), None)
    if intro:
        intro["had_lines"] = True
        verse = next((s for s in sections if s["tag"] == "Verse" and s is not intro), None)
        if verse is None:
            at = sections.index(intro) + 1
            sections.insert(at, {"name": "", "tag": "Verse", "type": "verse", "bars": 0,
                                 "lines": intro["lines"]})
        else:
            verse["lines"] = intro["lines"] + verse["lines"]
        intro["lines"] = []
    prompts.breathe_before_chorus([s["tag"] for s in sections], [s["lines"] for s in sections])
    sung_outro = any(s["type"] == "outro" and s["lines"] for s in sections)
    bpm = settings.get("bpm", 140)
    blocks = _yue_blocks(sections)
    out = []
    for i, block in enumerate(blocks):
        lyrics = _yue_block_lyrics(block, i == 0, i == len(blocks) - 1, sung_outro)
        out.append(prompts.Segment([s["name"] for s in block if s["name"]], lyrics,
                                   prompts.yue_seconds(lyrics, bpm)))
    return out


def _ace_segments(node: Any, p: Plan, settings: dict[str, Any], out_dir: str,
                  update: Update, quality_gate: bool = False) -> tuple[np.ndarray, int]:
    """Render every ACE-Step segment with the same loaded model, then crossfade them."""
    chunks, sr, n = [], 0, len(p.segments)
    for i, seg in enumerate(p.segments):
        label = " + ".join(seg.names) or "strumentale"
        prog = _scaled(update, 0.05 + 0.53 * i / n, 0.05 + 0.53 * (i + 1) / n)
        prog(0.0, f"ACE-Step · sezione {i + 1}/{n}: {label} ({seg.duration:.0f}s)")
        audio, sr = node.generate(worker_request(p, settings, out_dir, seg), prog)
        if quality_gate:
            audio, sr = _quality_checked(node, p, settings, out_dir, seg, audio, sr, i, prog, update)
        chunks.append(audio)
    return stitch.crossfade_concat(chunks, sr), sr


def _yue_segments(node: Any, p: Plan, settings: dict[str, Any], out_dir: str,
                  update: Update, quality_gate: bool = False) -> tuple[np.ndarray, int]:
    """Render every YuE2 block with the same seed and caption, then crossfade them."""
    chunks, sr, n = [], 0, len(p.segments)
    for i, seg in enumerate(p.segments):
        label = " + ".join(seg.names) or "blocco"
        prog = _scaled(update, 0.05 + 0.53 * i / n, 0.05 + 0.53 * (i + 1) / n)
        prog(0.0, f"YuE2 · blocco {i + 1}/{n}: {label} ({seg.duration:.0f}s)")
        audio, sr = node.generate(worker_request(p, settings, out_dir, seg), prog)
        if quality_gate:
            audio, sr = _quality_checked(node, p, settings, out_dir, seg, audio, sr, i, prog, update)
        if i < n - 1:
            audio = _trim_block_fade(audio, sr)
        chunks.append(audio)
    return stitch.crossfade_concat(chunks, sr, YUE_BLOCK_JOIN_MS), sr


def _trim_block_fade(audio: np.ndarray, sr: int) -> np.ndarray:
    """Drop the worker's closing fade from a block that is not the last one, so the
    crossfade does not dip to silence at every seam."""
    x = np.asarray(audio)
    n = min(int(sr * YUE_FADE_S), x.shape[-1] // 4)
    return x[..., :-n] if n > 0 else x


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
                     seg: prompts.Segment, audio: np.ndarray, sr: int, index: int,
                     prog: Update, update: Update) -> tuple[np.ndarray, int]:
    """Quality Gate on one sung block: verify, and retry once with seed+1 if it fails."""
    if not p.lyrics:
        return audio, sr
    path = Path(out_dir) / f"quality_{index}.wav"
    sf.write(str(path), audio.T, sr)
    try:
        report = verify_vocal_quality(path, seg.lyrics, p.language)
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
    retry, retry_sr = node.generate(worker_request(p, settings, out_dir, seg, seed=p.seed + 1), prog)
    path2 = Path(out_dir) / f"quality_{index}_retry.wav"
    sf.write(str(path2), retry.T, retry_sr)
    try:
        report2 = verify_vocal_quality(path2, seg.lyrics, p.language)
        prog(0.99, f"Quality Gate · retry {report2['coverage']:.0%}"
                  + (" (ancora diffuso)" if not report2["ok"] else ""))
    except Exception:
        pass
    finally:
        path2.unlink(missing_ok=True)
    return retry, retry_sr


async def generate_mix(p: Plan, settings: dict[str, Any], out_dir: str,
                       update: Update, quality_gate: bool = False) -> tuple[np.ndarray, int]:
    """GPU phase 1: run the selected engine; the node is released on exit."""
    node_name = ENGINE_NODES[p.engine]
    update(0.03, f"risveglio nodo {node_name}")
    prog = _scaled(update, 0.05, 0.58)
    async with memory_manager.activate(node_name) as node:
        if p.engine == "musicgen":
            return await run_in_threadpool(node.generate, p.caption, p.seconds, p.seed, prog)
        if p.segments and p.engine == "ace_step":
            audio, sr = await run_in_threadpool(_ace_segments, node, p, settings, out_dir, update,
                                                quality_gate)
        elif p.segments:
            audio, sr = await run_in_threadpool(_yue_segments, node, p, settings, out_dir, update,
                                                quality_gate)
        else:
            audio, sr = await run_in_threadpool(node.generate, worker_request(p, settings, out_dir), prog)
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
                  quality_gate: bool = False) -> dict[str, np.ndarray]:
    """Full chain; the raw mix is saved before separation so it is never lost."""
    audio, sr = await generate_mix(p, settings, out_dir, update, quality_gate)
    mix = to_timeline(audio, sr)
    await save_mix(mix)
    if not separate:
        return {"mix": mix}
    return await split_stems(audio, sr, update)
