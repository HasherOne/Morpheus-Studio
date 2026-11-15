"""Beatmaker node: MusicGen-Large (stereo) in fp16 via Hugging Face Transformers.

MusicGen generates ~30 s per pass; longer beats are built by continuation: the
last ``_CONTEXT_S`` seconds are fed back as audio prompt for the next window."""
from __future__ import annotations

import importlib.util
from typing import Callable

import numpy as np

from .. import config
from ..core.memory_manager import NeuralNode, NodeSpec

Progress = Callable[[float, str], None]
_WINDOW_S = 30.0
_CONTEXT_S = 10.0
_FRAME_RATE = 50  # EnCodec 32 kHz tokens per second


class MusicGenNode(NeuralNode):
    spec = NodeSpec(
        "beatmaker", "Beatmaker · MusicGen-Large", "Strumentali stereo ad alta fedeltà da prompt sonoro.",
        config.MUSICGEN_MODEL, "fp16", 8.0, step=3, tags=["audio", "instrumental"],
    )

    @property
    def available(self) -> bool:
        return importlib.util.find_spec("transformers") is not None

    def availability_reason(self) -> str | None:
        return None if self.available else "Pacchetto 'transformers' mancante: rilancia install.bat"

    def load(self) -> None:
        import torch
        from transformers import AutoProcessor, MusicgenForConditionalGeneration

        cache = str(config.MODELS_DIR / "hf")
        self.processor = AutoProcessor.from_pretrained(config.MUSICGEN_MODEL, cache_dir=cache)
        dtype = torch.float16 if self.device.startswith("cuda") else torch.float32
        self.model = MusicgenForConditionalGeneration.from_pretrained(
            config.MUSICGEN_MODEL, cache_dir=cache, torch_dtype=dtype,
        ).to(self.device).eval()
        self.sample_rate = int(self.model.config.audio_encoder.sampling_rate)

    def _window(self, prompt: str, context: np.ndarray | None, seconds: float) -> np.ndarray:
        """One generation pass; returns only the new audio as (channels, samples)."""
        import torch

        kw = {"text": [prompt], "padding": True, "return_tensors": "pt"}
        if context is not None:
            kw.update(audio=[context], sampling_rate=self.sample_rate)
        inputs = self.processor(**kw).to(self.device)
        if "input_values" in inputs:
            inputs["input_values"] = inputs["input_values"].to(self.model.dtype)
        ctx_s = 0.0 if context is None else context.shape[-1] / self.sample_rate
        tokens = int((seconds + ctx_s) * _FRAME_RATE)
        with torch.inference_mode():
            out = self.model.generate(**inputs, do_sample=True, guidance_scale=3.0, max_new_tokens=tokens)
        audio = out[0].float().cpu().numpy()
        skip = 0 if context is None else context.shape[-1]
        return audio[:, skip:]

    def generate(self, prompt: str, seconds: float, seed: int, progress: Progress) -> tuple[np.ndarray, int]:
        """Return a stereo float32 beat (channels, samples) at ``self.sample_rate``."""
        import torch

        torch.manual_seed(seed)
        seconds = float(min(max(seconds, 8.0), config.MUSICGEN_MAX_S))
        chunks: list[np.ndarray] = []
        done = 0.0
        while done < seconds - 0.5:
            span = min(_WINDOW_S if not chunks else _WINDOW_S - _CONTEXT_S, seconds - done)
            context = None
            if chunks:
                context = np.concatenate(chunks, axis=-1)[:, -int(_CONTEXT_S * self.sample_rate):]
            progress(done / seconds, f"MusicGen · {done:.0f}/{seconds:.0f}s")
            new = self._window(prompt, context, span)
            if new.shape[-1] < self.sample_rate:
                break
            chunks.append(new)
            done = sum(c.shape[-1] for c in chunks) / self.sample_rate
        audio = np.concatenate(chunks, axis=-1)[:, : int(seconds * self.sample_rate)]
        progress(1.0, "MusicGen · completato")
        return audio.astype(np.float32), self.sample_rate
