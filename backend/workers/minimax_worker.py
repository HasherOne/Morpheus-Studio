"""MiniMax Music 3 worker (4-bit quantized language model to fit 16GB VRAM fast)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np

os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

sys.path.insert(0, os.path.dirname(__file__))
import _protocol as proto  # noqa: E402

HOME = Path(os.environ["MORPHEUS_ENGINE_HOME"])
MODEL_DIR = Path(os.environ.get("MORPHEUS_MINIMAX_MODEL", HOME / "model_fp8"))
MAX_S = 180.0


def load():
    import torch
    from diffusers import ComponentsManager, ModularPipeline
    from transformers import BitsAndBytesConfig

    proto.apply_vram_budget()
    proto.progress(0.05, "MiniMax Music 3 · carico componenti (4-bit + offload)")
    manager = ComponentsManager()
    manager.enable_auto_cpu_offload(device="cuda")

    bnb_config = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16)
    pipe = ModularPipeline.from_pretrained(str(MODEL_DIR), components_manager=manager)
    pipe.load_components(
        dtype=torch.bfloat16,
        low_cpu_mem_usage=True,
        quantization_config={"language_model": bnb_config},
    )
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
    out_audios = pipe(
        prompt=req["caption"],
        lyrics=req.get("lyrics") or "",
        audio_duration=duration,
        generator=generator,
        guidance_scale=7.5, num_inference_steps=50, output="audios",
    )
    raw = out_audios[0] if isinstance(out_audios, (list, tuple)) else out_audios
    if hasattr(raw, "detach"):
        raw = raw.detach().cpu().float().numpy()
    audio = np.squeeze(np.asarray(raw, dtype=np.float32))
    if audio.ndim == 1:
        audio = np.stack([audio, audio], axis=-1)
    elif audio.ndim == 2 and audio.shape[0] <= 8 and audio.shape[1] > 8:
        audio = audio.T
    path = out / "minimax_song.wav"
    sf.write(str(path), audio, int(getattr(pipe, "sampling_rate", 44100)), subtype="PCM_24")
    proto.progress(1.0, "MiniMax Music 3 · completato")
    return {"path": str(path)}


if __name__ == "__main__":
    proto.serve(load, run)
