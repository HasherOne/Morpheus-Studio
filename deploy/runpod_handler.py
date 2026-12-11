"""RunPod Serverless worker for Morpheus Studio — full precision, no quantization.

Deploy with ``Dockerfile.runpod`` on a RunPod Serverless endpoint with a big GPU
(A100 80 GB / H100 recommended for the 7B+ models). The studio sends::

    {"input": {"prompt": "<style caption>", "lyrics": "<tagged lyrics>",
               "duration": <seconds>, "bpm": 140, "key": "F# Minor",
               "seed": 42, "mode": "beat|full", "engine": "yue|minimax|ace_step|musicgen",
               "language": "it|en|fr"}}

and gets back ``{"audio_b64": "<flac|wav>", "sample_rate": ..., "format": ...}``.
FLAC is lossless and ~40 % smaller than WAV over the wire; for very long songs
swap it for a presigned URL: the studio client also accepts ``{"audio_url": ...}``.

Weights stay resident between jobs (the pod keeps a warm worker alive).
"""
from __future__ import annotations

import base64
import io
import os
import sys
from typing import Any, Callable

import numpy as np
import soundfile as sf

Progress = Callable[[float, str], None]

YUE_MODEL = os.environ.get("YUE_MODEL", "m-a-p/YuE2-3B")
MINIMAX_MODEL = os.environ.get("MINIMAX_MODEL", "MiniMaxAI/MiniMax-Music3")
MUSICGEN_MODEL = os.environ.get("MUSICGEN_MODEL", "facebook/musicgen-stereo-large")
ACESTEP_HOME = os.environ.get("ACESTEP_HOME", "/runpod-volume/ACE-Step-1.5")
ACESTEP_DIT = os.environ.get("ACESTEP_DIT", "acestep-v15-base")
ACESTEP_LM = os.environ.get("ACESTEP_LM", "acestep-5Hz-lm-1.7B")

# YuE2 semantic codec: ~25 audio tokens per second of audio.
YUE_TOKENS_PER_S, YUE_TAIL_S, YUE_MAX_TOKENS = 25, 6.0, 20000
YUE_SAMPLING = {"temperature": 0.95, "top_p": 0.92, "repetition_penalty": 1.12}
MINIMAX_MAX_S, MUSICGEN_WINDOW_S, MUSICGEN_CONTEXT_S, MUSICGEN_FRAME_RATE = 300.0, 30.0, 10.0, 50

_state: dict[str, Any] = {}


def _progress(job: dict, frac: float, msg: str) -> None:
    try:
        import runpod
        runpod.serverless.progress_update(job, f"{frac:.0%} {msg}")
    except Exception:  # progress is best-effort only
        pass


# ------------------------------------------------------------------ loaders
def _load(engine: str):
    """Lazy per-engine model cache: weights are loaded once per warm worker."""
    if engine not in _state:
        _state[engine] = _LOADERS[engine]()
    return _state[engine]


def _load_yue():
    import torch  # noqa: F401
    from yue2 import YuE2Pipeline

    # BF16 weights, no quantization, everything resident on the cloud GPU.
    return YuE2Pipeline.from_pretrained(YUE_MODEL, device="cuda", quantization="none",
                                        low_vram=False, progress=True)


def _load_minimax():
    import torch
    from diffusers import ComponentsManager, ModularPipeline

    manager = ComponentsManager()
    manager.enable_auto_cpu_offload(device="cuda")
    pipe = ModularPipeline.from_pretrained(MINIMAX_MODEL, components_manager=manager)
    pipe.load_components(dtype=torch.bfloat16, low_cpu_mem_usage=True)  # no quantization_config
    return pipe


def _load_acestep():
    import torch

    os.chdir(ACESTEP_HOME)
    sys.path.insert(0, ACESTEP_HOME)
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.model_downloader import ensure_lm_model

    dit = AceStepHandler()
    msg, ok = dit.initialize_service(project_root=ACESTEP_HOME, config_path=ACESTEP_DIT,
                                     device="cuda", offload_to_cpu=False,
                                     offload_dit_to_cpu=False, quantization=None,
                                     compile_model=False)
    if not ok:
        raise RuntimeError(f"ACE-Step DiT: {msg}")
    ckpt = os.path.join(ACESTEP_HOME, "checkpoints")
    ok, msg = ensure_lm_model(ACESTEP_LM, checkpoints_dir=ckpt)
    if not ok:
        raise RuntimeError(f"ACE-Step LM: {msg}")
    lm = LLMHandler()
    msg, ok = lm.initialize(checkpoint_dir=ckpt, lm_model_path=ACESTEP_LM, backend="pt",
                            device="cuda", offload_to_cpu=False, dtype=torch.bfloat16)
    if not ok:
        raise RuntimeError(f"ACE-Step LM: {msg}")
    return dit, lm


def _load_musicgen():
    import torch
    from transformers import AutoProcessor, MusicgenForConditionalGeneration

    processor = AutoProcessor.from_pretrained(MUSICGEN_MODEL)
    model = MusicgenForConditionalGeneration.from_pretrained(
        MUSICGEN_MODEL, torch_dtype=torch.bfloat16).to("cuda").eval()
    return processor, model, int(model.config.audio_encoder.sampling_rate)


_LOADERS = {"yue": _load_yue, "minimax": _load_minimax,
            "ace_step": _load_acestep, "musicgen": _load_musicgen}


# ------------------------------------------------------------------ renderers
def _semantic_budget(duration: float | None) -> dict:
    if not duration:
        return dict(YUE_SAMPLING)
    tokens = int(round((float(duration) + YUE_TAIL_S) * YUE_TOKENS_PER_S))
    return {**YUE_SAMPLING, "max_tokens": min(YUE_MAX_TOKENS, max(400, tokens))}


_YUE_STAGES = {"nar": (0.4, 0.4, "sintesi acustica"), "vae": (0.8, 0.15, "decodifica VAE")}


def _render_yue(pipe, inp: dict, progress: Progress):
    def on_progress(stage: str, done: int, total: int) -> None:
        base, span, label = _YUE_STAGES.get(stage, (0.1, 0.3, stage))
        progress(base + span * done / max(1, total), f"YuE2 · {label} {done}/{total}")

    song = pipe(style=inp["prompt"], lyrics=inp.get("lyrics") or "", seed=int(inp["seed"]),
                semantic_sampling=_semantic_budget(inp.get("duration")),
                on_progress=on_progress)
    return np.asarray(song.audio, dtype=np.float32), int(song.sample_rate)


def _render_minimax(pipe, inp: dict, progress: Progress):
    import torch

    duration = min(float(inp.get("duration") or 120.0), MINIMAX_MAX_S)
    generator = torch.Generator("cuda").manual_seed(int(inp["seed"]))
    out = pipe(prompt=inp["prompt"], lyrics=inp.get("lyrics") or "",
               audio_duration=duration, generator=generator,
               guidance_scale=7.5, num_inference_steps=50, output="audios")
    raw = out[0] if isinstance(out, (list, tuple)) else out
    if hasattr(raw, "detach"):
        raw = raw.detach().cpu().float().numpy()
    return np.asarray(raw, dtype=np.float32), int(getattr(pipe, "sampling_rate", 44100))


def _render_acestep(state, inp: dict, progress: Progress):
    from acestep.inference import GenerationConfig, GenerationParams, generate_music

    dit, lm = state
    instrumental = not inp.get("lyrics")
    params = GenerationParams(
        caption=inp["prompt"], lyrics=inp.get("lyrics") or "[Instrumental]",
        instrumental=instrumental, bpm=int(inp.get("bpm", 140)),
        keyscale=inp.get("key", "C Minor"), timesignature="4",
        duration=float(inp.get("duration") or 120), seed=int(inp["seed"]),
        vocal_language=inp.get("language", "it") if not instrumental else "unknown",
        inference_steps=35, guidance_scale=6.0, shift=3.0)
    cfg = GenerationConfig(batch_size=1, use_random_seed=False,
                           seeds=[int(inp["seed"])], audio_format="wav")
    save_dir = "/tmp/runpod_out"
    os.makedirs(save_dir, exist_ok=True)
    result = generate_music(dit, lm, params, cfg, save_dir=save_dir)
    if not result.success or not result.audios:
        raise RuntimeError(result.error or result.status_message or "ACE-Step: nessun audio")
    data, sr = sf.read(result.audios[0]["path"], dtype="float32", always_2d=True)
    return data, int(sr)


def _render_musicgen(state, inp: dict, progress: Progress):
    """Windowed continuation like the local node: ~30 s passes, 10 s of audio context."""
    import torch

    processor, model, sr = state
    torch.manual_seed(int(inp["seed"]))
    seconds = max(8.0, float(inp.get("duration") or 30))
    chunks, done = [], 0.0
    while done < seconds - 0.5:
        span = min(MUSICGEN_WINDOW_S if not chunks else MUSICGEN_WINDOW_S - MUSICGEN_CONTEXT_S,
                   seconds - done)
        context = (np.concatenate(chunks, axis=-1)[:, -int(MUSICGEN_CONTEXT_S * sr):]
                   if chunks else None)
        kw: dict[str, Any] = {"text": [inp["prompt"]], "padding": True, "return_tensors": "pt"}
        if context is not None:
            kw.update(audio=[context], sampling_rate=sr)
        inputs = processor(**kw).to("cuda")
        if "input_values" in inputs:
            inputs["input_values"] = inputs["input_values"].to(model.dtype)
        ctx_s = 0.0 if context is None else context.shape[-1] / sr
        with torch.inference_mode():
            out = model.generate(**inputs, do_sample=True, guidance_scale=3.0,
                                 max_new_tokens=int((span + ctx_s) * MUSICGEN_FRAME_RATE))
        new = out[0].float().cpu().numpy()[:, 0 if context is None else context.shape[-1]:]
        if new.shape[-1] < sr:
            break
        chunks.append(new)
        done = sum(c.shape[-1] for c in chunks) / sr
        progress(done / seconds, f"MusicGen {done:.0f}/{seconds:.0f}s")
    return np.concatenate(chunks, axis=-1)[:, : int(seconds * sr)], sr


_RENDERERS = {"yue": _render_yue, "minimax": _render_minimax,
              "ace_step": _render_acestep, "musicgen": _render_musicgen}


def _stereo(audio: np.ndarray) -> np.ndarray:
    """Any engine output -> (samples, <=2 channels) float32."""
    x = np.squeeze(np.asarray(audio, dtype=np.float32))
    if x.ndim == 1:
        x = np.stack([x, x], axis=-1)
    elif x.ndim == 2 and x.shape[0] <= 8 and x.shape[1] > 8:
        x = x.T
    return np.ascontiguousarray(x[:, :2])


# ------------------------------------------------------------------ handler
def handler(job: dict) -> dict:
    inp = job.get("input") or {}
    engine = inp.get("engine") or os.environ.get("RUNPOD_ENGINE", "yue")
    if engine not in _LOADERS:
        return {"error": f"engine sconosciuto: {engine}"}
    try:
        progress: Progress = lambda f, m: _progress(job, f, m)  # noqa: E731
        audio, sr = _RENDERERS[engine](_load(engine), inp, progress)
        audio = _stereo(audio)
        buf = io.BytesIO()
        try:
            sf.write(buf, audio, sr, format="FLAC", subtype="PCM_24")
            fmt = "flac"
        except Exception:
            buf = io.BytesIO()
            sf.write(buf, audio, sr, format="WAV", subtype="PCM_24")
            fmt = "wav"
    except Exception as exc:
        import traceback
        return {"error": f"{type(exc).__name__}: {exc}",
                "trace": traceback.format_exc()[-2000:]}
    return {"audio_b64": base64.b64encode(buf.getvalue()).decode("ascii"),
            "sample_rate": int(sr), "format": fmt, "engine": engine,
            "seconds": round(len(audio) / int(sr), 2)}


if __name__ == "__main__":
    import runpod

    runpod.serverless.start({"handler": handler})
