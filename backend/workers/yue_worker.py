"""YuE2 worker (runs in engines/yue/.venv, not in the studio venv).

BF16 weights, FP8 (8-bit) autoregressive stage, ``low_vram`` placement (only
the active AR/NAR modules live on the GPU, the song model is dropped before the
VAE decode) and an allocator budget below the studio's peak limit. YuE2 only
ships ``none``/``fp8`` quantization; int8/int4 are not available upstream."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
import _protocol as proto  # noqa: E402

MODEL = os.environ.get("MORPHEUS_YUE_MODEL", "m-a-p/YuE2-3B")
QUANT = os.environ.get("MORPHEUS_YUE_QUANT", "fp8")
BUDGET = float(os.environ.get("MORPHEUS_VRAM_PEAK_GB", "14"))
TOKENS_PER_SECOND = 25  # YuE2 semantic codec: 48 kHz / 1920-sample VAE frames
MAX_TOKENS = 20000  # YuE2 context is 24576 tokens, lyrics/style prefix included
TAIL_S = 4.0  # extra room after the planned length so the last beat can ring out (more = spoken filler)
FADE_S = 4.0
# Semantic (audio-token) sampling, overriding YuE2's 1.0 / 0.95 / 1.2 defaults: a softer repetition
# penalty and a tighter nucleus stop the "scratch" stutter on syllables without dropping words.
SAMPLING = {"temperature": 0.95, "top_p": 0.92, "repetition_penalty": 1.12}
_STAGES = {"nar": (0.45, 0.35, "YuE2 · sintesi acustica"), "vae": (0.8, 0.18, "YuE2 · decodifica VAE")}


def load():
    import torch
    from yue2 import YuE2Pipeline

    proto.progress(0.05, f"YuE2 · carico {MODEL} (bf16, AR {QUANT})")
    pipe = YuE2Pipeline.from_pretrained(
        MODEL, device="cuda", quantization=QUANT, low_vram=True,
        memory_budget_gib=BUDGET, progress=True,
    )
    torch.cuda.reset_peak_memory_stats()
    return pipe


def semantic_budget(duration: float | None) -> dict:
    """``semantic_sampling`` overrides for ``pipe(...)`` (merged onto YuE2's defaults): balanced
    sampling, plus a cap at the planned length + 6 s of tail so YuE2 neither improvises
    past the lyrics nor stops in the middle of the last beat."""
    if not duration:
        return dict(SAMPLING)
    tokens = int(round((float(duration) + TAIL_S) * TOKENS_PER_SECOND))
    return {**SAMPLING, "max_tokens": min(MAX_TOKENS, max(400, tokens))}


def fade_out(audio, sample_rate: int, seconds: float = FADE_S):
    """Smooth (half-cosine) fade over the last ``seconds``: the song never ends with a hard cut."""
    import numpy as np

    out = np.array(audio, dtype=np.float32, copy=True)
    n = min(len(out), int(sample_rate * seconds))
    if n > 1:
        ramp = (0.5 * (1 + np.cos(np.linspace(0, np.pi, n)))).astype(np.float32)
        out[-n:] *= ramp.reshape((n,) + (1,) * (out.ndim - 1))
    return out


def run(pipe, req: dict) -> dict:
    out = Path(req["out_dir"])
    out.mkdir(parents=True, exist_ok=True)

    def on_progress(stage: str, done: int, total: int) -> None:
        base, span, label = _STAGES.get(stage, (0.1, 0.3, f"YuE2 · {stage}"))
        proto.progress(base + span * done / max(1, total), f"{label} {done}/{total}")

    proto.progress(0.1, "YuE2 · composizione melodia e testo")
    sampling = semantic_budget(req.get("duration"))
    if req.get("temperature"):
        sampling["temperature"] = float(req["temperature"])
    extra = {"cfg_scale": float(req["guidance"])} if req.get("guidance") else {}
    if req.get("cot"):
        extra["cot"] = req["cot"]
    song = pipe(style=req["caption"], lyrics=req["lyrics"], seed=int(req["seed"]),
                semantic_sampling=sampling, on_progress=on_progress,
                **extra)
    song.audio = fade_out(song.audio, song.sample_rate)
    path = song.save(out / "yue2_song.wav")
    truncated = any(song.truncated.values())
    proto.progress(1.0, "YuE2 · completato" + (" (fine alla durata pianificata)"
                                               if truncated else ""))
    return {"path": path, "truncated": song.truncated}


if __name__ == "__main__":
    proto.serve(load, run)
