"""Neural node catalogue. Step 1 ships the Test Synth and the Tensor-Core
probe; AI nodes are registered as dormant placeholders until their step."""
from __future__ import annotations

import time
from typing import Any

from .memory_manager import NeuralNode, NodeSpec, memory_manager
from .torch_utils import fp8_dtype, get_torch


class TestSynthNode(NeuralNode):
    spec = NodeSpec(
        name="test_synth",
        label="Test Synth",
        description="Motore procedurale DSP: genera stems di test (Drums, 808, Melody, Vocals) coerenti con stile, BPM e tonalità.",
        model_id="morpheus/procedural-dsp",
        precision="fp32",
        est_vram_gb=0.0,
        device_preference="cpu",
        step=1,
        tags=["audio", "stems", "cpu"],
    )

    def load(self) -> None:
        from ..music import synth

        self.engine_module = synth

    def render(self, arrangement: Any, progress) -> dict[str, Any]:
        engine = self.engine_module.TestSynthEngine(arrangement, progress)
        return engine.render()


class TensorProbeNode(NeuralNode):
    """Diagnostics node: allocates a fake 'weight' block in fp16 (and fp8 when
    the GPU supports it), runs Tensor-Core GEMMs, then is fully released."""

    spec = NodeSpec(
        name="tensor_probe",
        label="Tensor Core Probe",
        description="Diagnostica: carica ~4 GB di pesi fittizi fp16/fp8 in VRAM, esegue GEMM sui Tensor Core e verifica il rilascio totale.",
        model_id="morpheus/diagnostics",
        precision="fp16",
        est_vram_gb=4.0,
        step=1,
        tags=["diagnostics", "gpu"],
    )
    persistent_attrs = ("size_gb",)

    def __init__(self) -> None:
        super().__init__()
        self.size_gb = 4.0

    @property
    def available(self) -> bool:
        return get_torch() is not None

    def availability_reason(self) -> str | None:
        return None if self.available else "PyTorch non installato"

    def load(self) -> None:
        torch = get_torch()
        if self.device == "cuda":
            n = 8192
            per = n * n * 2  # bytes of one fp16 matrix
            count = max(2, int(self.size_gb * 1024 ** 3 / per))
            self.weights = [torch.randn(n, n, device="cuda", dtype=torch.float16) for _ in range(count)]
        else:
            n = 1024
            self.weights = [torch.randn(n, n) for _ in range(4)]
        self.size_gb_loaded = sum(w.numel() * w.element_size() for w in self.weights) / 1024 ** 3

    def run(self) -> dict[str, Any]:
        torch = get_torch()
        a, b = self.weights[0], self.weights[1]
        n = a.shape[0]
        iters = 20 if self.device == "cuda" else 5
        if self.device == "cuda":
            torch.cuda.synchronize()
        t0 = time.perf_counter()
        for _ in range(iters):
            c = a @ b
        if self.device == "cuda":
            torch.cuda.synchronize()
        dt = time.perf_counter() - t0
        result: dict[str, Any] = {
            "device": self.device,
            "dtype": str(a.dtype).replace("torch.", ""),
            "weights_gb": round(self.size_gb_loaded, 2),
            "fp16_tflops": round(2 * n ** 3 * iters / dt / 1e12, 2),
        }
        del c
        f8 = fp8_dtype()
        scaled_mm = getattr(torch, "_scaled_mm", None)
        if self.device == "cuda" and f8 is not None and scaled_mm is not None:
            try:
                a8 = a.to(f8)
                b8 = b.t().contiguous().to(f8).t()  # column-major second operand
                one = torch.tensor(1.0, device="cuda")
                scaled_mm(a8, b8, scale_a=one, scale_b=one, out_dtype=torch.float16)
                torch.cuda.synchronize()
                t0 = time.perf_counter()
                for _ in range(iters):
                    scaled_mm(a8, b8, scale_a=one, scale_b=one, out_dtype=torch.float16)
                torch.cuda.synchronize()
                result["fp8_tflops"] = round(2 * n ** 3 * iters / (time.perf_counter() - t0) / 1e12, 2)
                del a8, b8
            except Exception as exc:  # older torch / driver
                result["fp8_error"] = str(exc)[:160]
        return result


class PlannedNode(NeuralNode):
    def __init__(self, spec: NodeSpec) -> None:
        super().__init__()
        self.spec = spec

    @property
    def available(self) -> bool:
        return False

    def availability_reason(self) -> str | None:
        return f"In arrivo nello Step {self.spec.step}"

    def load(self) -> None:  # pragma: no cover
        raise RuntimeError(self.availability_reason())


PLANNED = [
    NodeSpec("lyricist", "AI Lyricist", "LLM locale per barre, rime interne, ad-libs e flow.",
             "meta-llama/Llama-3.1-8B-Instruct", "int4", 6.0, step=2, tags=["llm", "text"]),
    NodeSpec("beatmaker", "Beatmaker · MusicGen", "Strumentali ad alta fedeltà da prompt sonoro.",
             "facebook/musicgen-large", "fp16", 8.5, step=3, tags=["audio", "instrumental"]),
    NodeSpec("full_song", "Full Production · ACE-Step", "Traccia completa beat + voce rappata sul testo.",
             "ACE-Step/ACE-Step-v1-3.5B", "bf16", 10.0, step=3, tags=["audio", "vocals"]),
    NodeSpec("stem_splitter", "Stem Splitter · Demucs", "Separazione in Drums, Bass/808, Melody, Vocals.",
             "htdemucs_ft", "fp16", 3.0, step=3, tags=["audio", "separation"]),
]


def register_all() -> None:
    memory_manager.register(TestSynthNode())
    memory_manager.register(TensorProbeNode())
    for spec in PLANNED:
        memory_manager.register(PlannedNode(spec))
