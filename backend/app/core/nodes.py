"""Neural node catalogue. Step 1 ships the Test Synth and the Tensor-Core
probe, Step 2 the Ollama-backed AI Lyricist; audio AI nodes are registered as
dormant placeholders until Step 3."""
from __future__ import annotations

import threading
import time
from typing import Any

from .. import config
from ..services import ollama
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


class LyricistNode(NeuralNode):
    """Local LLM served by Ollama (GGUF Q4_K_M = 4-bit weights on Tensor Cores).

    The weights live in the Ollama process, so the node drives the same
    lifecycle through Ollama's API: ``load`` warms the model into VRAM,
    ``unload`` evicts it with ``keep_alive=0`` and waits until Ollama reports
    it gone, then the manager's purge runs as for any other node."""

    spec = NodeSpec(
        name="lyricist",
        label="AI Lyricist",
        description="LLM locale via Ollama: barre coerenti col sottogenere, rime interne, ad-libs e flow.",
        model_id=config.LYRICIST_MODEL,
        precision="int4",
        est_vram_gb=6.0,
        step=2,
        tags=["llm", "text", "ollama"],
    )
    persistent_attrs = ("model", "_status", "_status_ts", "_probing")

    def __init__(self) -> None:
        super().__init__()
        self.model = config.LYRICIST_MODEL
        self._status: tuple[bool, str | None] = (False, None)
        self._status_ts = 0.0
        self._probing = False

    def _probe(self) -> None:
        if ollama.version() is None:
            status: tuple[bool, str | None] = (False, "Ollama non è in esecuzione (avvia l'app Ollama)")
        else:
            try:
                ok = ollama.has_model(self.model)
                status = (ok, None if ok else f"Modello {self.model} non scaricato")
            except ollama.OllamaError as exc:
                status = (False, str(exc))
        self._status, self._status_ts = status, time.time()
        self._probing = False

    def status(self, force: bool = False) -> tuple[bool, str | None]:
        """Ollama/model availability. ``force`` probes synchronously; otherwise a stale cache is
        refreshed in a background thread so callers on the event loop never block on HTTP."""
        if force or self._status_ts == 0.0:
            self._probe()
        elif time.time() - self._status_ts > 3.0 and not self._probing:
            self._probing = True
            threading.Thread(target=self._probe, daemon=True).start()
        return self._status

    @property
    def available(self) -> bool:
        return self.status()[0]

    def availability_reason(self) -> str | None:
        return self.status()[1]

    def options(self, **extra: Any) -> dict[str, Any]:
        opts: dict[str, Any] = {"num_ctx": config.LYRICIST_NUM_CTX}
        if self.device != "cuda":
            opts["num_gpu"] = 0  # not enough free VRAM: run on CPU instead of OOM
        return {**opts, **extra}

    def load(self) -> None:
        from .telemetry import telemetry

        self.spec.model_id = self.model
        before = telemetry.vram_used_gb()
        ollama.warm(self.model, self.options())
        after = telemetry.vram_used_gb()
        loaded = {m["name"]: m["vram_gb"] for m in ollama.loaded_models()}
        self.external_vram_gb = loaded.get(self.model) or (
            round(after - before, 2) if before is not None and after is not None else None
        )

    def write(self, messages: list[dict[str, str]], on_token, **opts: Any) -> tuple[str, dict[str, Any]]:
        return ollama.chat(self.model, messages, self.options(**opts), on_token)

    def unload(self) -> None:
        try:
            ollama.unload(self.model)
        finally:
            super().unload()


PLANNED = [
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
    memory_manager.register(LyricistNode())
    for spec in PLANNED:
        memory_manager.register(PlannedNode(spec))
