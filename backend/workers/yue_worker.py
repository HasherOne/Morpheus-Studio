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


def semantic_budget(duration: float | None) -> dict | None:
    """Cap the semantic tokens at the planned length so YuE2 does not improvise past the lyrics."""
    if not duration:
        return None
    return {"max_tokens": min(MAX_TOKENS, max(400, int(round(float(duration) * TOKENS_PER_SECOND))))}


def run(pipe, req: dict) -> dict:
    out = Path(req["out_dir"])
    out.mkdir(parents=True, exist_ok=True)

    def on_progress(stage: str, done: int, total: int) -> None:
        base, span, label = _STAGES.get(stage, (0.1, 0.3, f"YuE2 · {stage}"))
        proto.progress(base + span * done / max(1, total), f"{label} {done}/{total}")

    proto.progress(0.1, "YuE2 · composizione melodia e testo")
    song = pipe(style=req["caption"], lyrics=req["lyrics"], seed=int(req["seed"]),
                semantic_sampling=semantic_budget(req.get("duration")), on_progress=on_progress)
    path = song.save(out / "yue2_song.wav")
    truncated = any(song.truncated.values())
    proto.progress(1.0, "YuE2 · completato" + (" (fine alla durata pianificata)"
                                               if truncated else ""))
    return {"path": path, "truncated": song.truncated}


if __name__ == "__main__":
    proto.serve(load, run)
