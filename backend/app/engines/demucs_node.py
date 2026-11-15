"""Stem Splitter node: Demucs (htdemucs_ft) under fp16 autocast.

Demucs returns drums/bass/other/vocals; ``other`` becomes the Melody track."""
from __future__ import annotations

import importlib.util
from typing import Callable

import numpy as np

from .. import config
from ..core.memory_manager import NeuralNode, NodeSpec

Progress = Callable[[float, str], None]
DEMUCS_TO_TRACK = {"drums": "drums", "bass": "bass", "other": "melody", "vocals": "vocals"}


def map_stems(sources: list[str], separated: np.ndarray) -> dict[str, np.ndarray]:
    """Map Demucs sources (S, C, N) to the timeline's four stem keys."""
    return {DEMUCS_TO_TRACK[name]: separated[i] for i, name in enumerate(sources)
            if name in DEMUCS_TO_TRACK}


class DemucsNode(NeuralNode):
    spec = NodeSpec(
        "stem_splitter", "Stem Splitter · Demucs", "Separazione in Drums, Bass/808, Melody, Vocals.",
        config.DEMUCS_MODEL, "fp16", 3.0, step=3, tags=["audio", "separation"],
    )

    @property
    def available(self) -> bool:
        return importlib.util.find_spec("demucs") is not None

    def availability_reason(self) -> str | None:
        return None if self.available else "Pacchetto 'demucs' mancante: rilancia install.bat"

    def load(self) -> None:
        import torch
        from demucs.pretrained import get_model

        torch.hub.set_dir(str(config.MODELS_DIR / "torch_hub"))
        self.model = get_model(config.DEMUCS_MODEL)
        self.model.to(self.device).eval()

    def separate(self, audio: np.ndarray, sr: int, progress: Progress) -> tuple[dict[str, np.ndarray], int]:
        """Split a (channels, samples) mix; returns stereo stems at the model rate."""
        import torch
        import torchaudio.functional as AF
        from demucs.apply import apply_model

        wav = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))
        if wav.dim() == 1:
            wav = wav[None]
        if wav.shape[0] == 1:
            wav = wav.repeat(2, 1)
        target = int(self.model.samplerate)
        if sr != target:
            wav = AF.resample(wav, sr, target)
        ref = wav.mean(0)
        mean, std = ref.mean(), ref.std() + 1e-8
        wav = ((wav - mean) / std)[None].to(self.device)
        progress(0.05, "Demucs · separazione 4 stem")
        cuda = self.device.startswith("cuda")
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16, enabled=cuda):
            out = apply_model(self.model, wav, shifts=1, split=True, overlap=0.25,
                              progress=False, device=self.device)
        out = (out[0].float() * std + mean).cpu().numpy()
        progress(1.0, "Demucs · completato")
        return map_stems(list(self.model.sources), out), target
