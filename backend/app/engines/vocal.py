"""Vocal engines (ACE-Step 1.5, YuE2, MiniMax Music 3) exposed as worker-backed neural nodes."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

from .. import config
from ..core.memory_manager import NodeSpec
from .worker import Progress, WorkerNode


def read_audio(path: str | Path) -> tuple[np.ndarray, int]:
    """Load a rendered file as float32 (channels, samples)."""
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return np.ascontiguousarray(data.T), int(sr)


class _VocalWorker(WorkerNode):
    def generate(self, request: dict[str, Any], progress: Progress) -> tuple[np.ndarray, int]:
        """Run one song request in the worker and load the resulting audio."""
        result = self.call(request, progress)
        return read_audio(result["path"])


class AceStepNode(_VocalWorker):
    env_name = "acestep"
    script = "acestep_worker.py"
    install_hint = "ACE-Step non installato: esegui install_engines.bat acestep"
    spec = NodeSpec(
        "full_song", "Full Production · ACE-Step 1.5",
        "Beat + voce rappata sul testo dell'AI Lyricist (DiT turbo + LM 5 Hz).",
        f"ACE-Step/{config.ACESTEP_DIT} + {config.ACESTEP_LM}", "bf16", 9.0,
        step=3, tags=["audio", "vocals", "worker"],
    )

    def worker_env(self) -> dict[str, str]:
        env = super().worker_env()
        env.update(MORPHEUS_ACESTEP_DIT=config.ACESTEP_DIT, MORPHEUS_ACESTEP_LM=config.ACESTEP_LM,
                   MORPHEUS_ACESTEP_LM_BACKEND=config.ACESTEP_LM_BACKEND)
        return env


class YuENode(_VocalWorker):
    env_name = "yue"
    script = "yue_worker.py"
    install_hint = "YuE2 non installato: esegui install_engines.bat yue"
    spec = NodeSpec(
        "yue", "Full Song · YuE2", "Brano completo con voce dal testo (low-VRAM, AR in FP8).",
        config.YUE_MODEL, f"bf16 + {config.YUE_QUANT}", 12.0,
        step=3, tags=["audio", "vocals", "worker"],
    )

    def worker_env(self) -> dict[str, str]:
        env = super().worker_env()
        env.update(MORPHEUS_YUE_MODEL=config.YUE_MODEL, MORPHEUS_YUE_QUANT=config.YUE_QUANT)
        return env


class MiniMaxNode(_VocalWorker):
    env_name = "minimax"
    script = "minimax_worker.py"
    install_hint = "MiniMax Music 3 non installato: esegui install_engines.bat minimax"
    spec = NodeSpec(
        "minimax", "Full Song · MiniMax Music 3",
        "Song completa con voce dal testo, fino a 5 minuti in un'unica passata (FP8 + offload).",
        config.MINIMAX_MODEL, "fp8", 12.0,
        step=3, tags=["audio", "vocals", "worker"],
    )

    def worker_env(self) -> dict[str, str]:
        env = super().worker_env()
        env.update(MORPHEUS_MINIMAX_MODEL=str(config.MINIMAX_DIR))
        return env
