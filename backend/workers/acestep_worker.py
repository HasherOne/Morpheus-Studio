"""ACE-Step 1.5 worker (runs in engines/acestep/.venv, not in the studio venv).

DiT turbo + 5 Hz LM in bf16, VAE/text-encoder offloaded to CPU between phases
(ACE-Step's own 16 GB profile), batch 1, process VRAM capped by the budget."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
import _protocol as proto  # noqa: E402

HOME = Path(os.environ["MORPHEUS_ENGINE_HOME"]) / "ACE-Step-1.5"
DIT = os.environ.get("MORPHEUS_ACESTEP_DIT", "acestep-v15-turbo")
LM = os.environ.get("MORPHEUS_ACESTEP_LM", "acestep-5Hz-lm-1.7B")
LM_BACKEND = os.environ.get("MORPHEUS_ACESTEP_LM_BACKEND", "pt")


def load():
    import torch

    proto.apply_vram_budget()
    os.chdir(HOME)
    sys.path.insert(0, str(HOME))
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.model_downloader import ensure_lm_model

    proto.progress(0.1, "ACE-Step · carico DiT (bf16)")
    dit = AceStepHandler()
    msg, ok = dit.initialize_service(project_root=str(HOME), config_path=DIT, device="cuda",
                                     offload_to_cpu=True, offload_dit_to_cpu=False,
                                     quantization=None, compile_model=False)
    if not ok:
        raise RuntimeError(f"ACE-Step DiT: {msg}")
    proto.progress(0.6, f"ACE-Step · carico LM {LM}")
    ckpt = HOME / "checkpoints"
    ok, msg = ensure_lm_model(LM, checkpoints_dir=ckpt)
    if not ok:
        raise RuntimeError(f"ACE-Step LM: {msg}")
    lm = LLMHandler()
    msg, ok = lm.initialize(checkpoint_dir=str(ckpt), lm_model_path=LM, backend=LM_BACKEND,
                            device="cuda", offload_to_cpu=True, dtype=torch.bfloat16)
    if not ok:
        raise RuntimeError(f"ACE-Step LM: {msg}")
    return dit, lm


def run(state, req: dict) -> dict:
    from acestep.inference import GenerationConfig, GenerationParams, generate_music

    dit, lm = state
    instrumental = not req.get("lyrics")
    params = GenerationParams(
        caption=req["caption"], lyrics=req.get("lyrics") or "[Instrumental]",
        instrumental=instrumental, bpm=int(req["bpm"]), keyscale=req["key"],
        timesignature="4", duration=float(req["duration"]), seed=int(req["seed"]),
        vocal_language=req.get("language", "it") if not instrumental else "unknown",
        inference_steps=60, guidance_scale=14.0, shift=3.0,
    )
    cfg = GenerationConfig(batch_size=1, use_random_seed=False, seeds=[int(req["seed"])],
                           audio_format="wav")
    proto.progress(0.2, "ACE-Step · generazione beat + voce" if not instrumental
                   else "ACE-Step · generazione strumentale")
    result = generate_music(dit, lm, params, cfg, save_dir=req["out_dir"])
    if not result.success or not result.audios:
        raise RuntimeError(result.error or result.status_message or "ACE-Step: nessun audio")
    proto.progress(1.0, "ACE-Step · completato")
    return {"path": result.audios[0]["path"]}


if __name__ == "__main__":
    proto.serve(load, run)
