"""MiniMax Music 3 worker (runs in engines/minimax/.venv, not in the studio venv).

Diffusers modular pipeline (MiniMaxMusic3ModularPipeline, diffusers >= 0.40):
Qwen3-8B autoregressive stage -> depth decoder -> 2.4B flow-matching DiT ->
DAC-style vocoder at 44.1 kHz stereo. Weights are loaded from the local
``engines/minimax/model_fp8`` folder (no download at generation time).

VRAM: automatic CPU offload keeps only the active component on the GPU, and the
8B language model is additionally group-offloaded layer by layer, so a full
song fits the 14 GB peak budget. One continuous pass, up to ~5 minutes."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import _protocol as proto  # noqa: E402

HOME = Path(os.environ["MORPHEUS_ENGINE_HOME"])
MODEL_DIR = Path(os.environ.get("MORPHEUS_MINIMAX_MODEL", HOME / "model_fp8"))
MAX_S = 300.0  # MiniMax Music 3 native ceiling: five continuous minutes


def load():
    import torch
    from diffusers import ComponentsManager, ModularPipeline

    proto.apply_vram_budget()
    proto.progress(0.05, "MiniMax Music 3 · carico componenti (bf16 + offload)")
    manager = ComponentsManager()
    manager.enable_auto_cpu_offload(device="cuda")
    pipe = ModularPipeline.from_pretrained(str(MODEL_DIR), components_manager=manager)
    pipe.load_components(dtype=torch.bfloat16)
    try:  # group-offload the AR language model: fits the 14 GB budget on 16 GB cards
        from diffusers.hooks import apply_group_offloading
    except ImportError:  # older layout
        from diffusers.hooks.group_offloading import apply_group_offloading
    apply_group_offloading(pipe.language_model, onload_device=torch.device("cuda"),
                           offload_type="leaf_level", use_stream=True)
    pipe.to("cuda")
    torch.cuda.reset_peak_memory_stats()
    proto.progress(0.2, "MiniMax Music 3 · pronto")
    return pipe


def run(pipe, req: dict) -> dict:
    import soundfile as sf
    import torch

    out = Path(req["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    duration = min(float(req.get("duration") or 120.0), MAX_S)
    generator = torch.Generator("cuda").manual_seed(int(req["seed"]))
    proto.progress(0.25, f"MiniMax Music 3 · generazione brano ({duration:.0f}s)")
    audio = pipe(prompt=req["caption"], lyrics=req.get("lyrics") or "",
                 audio_duration=duration, generator=generator, output="audios")[0]
    audio = np.asarray(audio, dtype=np.float32)
    if audio.ndim == 1:
        audio = np.stack([audio, audio], axis=-1)
    path = out / "minimax_song.wav"
    sf.write(str(path), audio, int(getattr(pipe, "sampling_rate", 44100)), subtype="PCM_24")
    proto.progress(1.0, "MiniMax Music 3 · completato")
    return {"path": str(path)}


if __name__ == "__main__":
    proto.serve(load, run)
