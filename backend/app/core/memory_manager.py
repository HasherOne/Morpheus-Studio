"""Neuromorphic Memory Manager.

Event-driven, lazy-loading orchestration of AI models ("neural nodes").
Like a spiking neuron, a node only fires when an event reaches it:

    idle -> loading (weights -> VRAM) -> active (compute) -> releasing -> idle

No model is resident in VRAM between actions. After every activation the node
is torn down and the CUDA caching allocator is flushed with
``torch.cuda.empty_cache()`` + ``gc.collect()`` so the full 16 GB are free
for the next node.
"""
from __future__ import annotations

import asyncio
import gc
import time
import traceback
from abc import ABC, abstractmethod
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, AsyncIterator, Callable

from starlette.concurrency import run_in_threadpool

from .. import config
from .events import bus
from .torch_utils import cuda_available, get_torch, resolve_dtype

_GB = 1024 ** 3


class NodeState(str, Enum):
    DORMANT = "dormant"
    LOADING = "loading"
    ACTIVE = "active"
    RELEASING = "releasing"
    ERROR = "error"


@dataclass
class NodeSpec:
    name: str
    label: str
    description: str
    model_id: str
    precision: str  # fp16 | bf16 | fp8 | int8 | int4 | fp32
    est_vram_gb: float
    device_preference: str = "cuda"  # cuda | cpu
    step: int = 1  # roadmap step that ships the real backend
    tags: list[str] = field(default_factory=list)


class NeuralNode(ABC):
    """A lazily-loaded compute unit. Subclasses own their model objects and
    must drop every reference to them in :meth:`unload`."""

    spec: NodeSpec
    persistent_attrs: tuple[str, ...] = ()

    def __init__(self) -> None:
        self.device: str = "cpu"
        self.dtype: Any = None

    @property
    def available(self) -> bool:
        """Whether this node's backend can run on the current install."""
        return True

    def availability_reason(self) -> str | None:
        return None

    @abstractmethod
    def load(self) -> None:
        """Load weights onto ``self.device`` using ``self.dtype``."""

    def unload(self) -> None:
        """Drop references to model objects. Default: clear instance attrs
        that look like models/tensors."""
        keep = {"device", "dtype", "spec", *self.persistent_attrs}
        for attr in list(vars(self)):
            if attr in keep:
                continue
            setattr(self, attr, None)


@dataclass
class NodeRuntime:
    state: NodeState = NodeState.DORMANT
    activations: int = 0
    last_load_s: float | None = None
    last_compute_s: float | None = None
    last_release_s: float | None = None
    last_peak_vram_gb: float | None = None
    last_error: str | None = None
    device: str | None = None


class NeuromorphicMemoryManager:
    def __init__(self) -> None:
        self._nodes: dict[str, NeuralNode] = {}
        self._runtime: dict[str, NodeRuntime] = {}
        # One node owns the GPU at a time: guarantees no co-residency.
        self._gpu_lock = asyncio.Lock()
        self._active: str | None = None
        self._stage: str | None = None
        self.history: deque[dict[str, Any]] = deque(maxlen=200)
        self._cuda_ceiling_applied = False

    # ------------------------------------------------------------------ registry
    def register(self, node: NeuralNode) -> None:
        self._nodes[node.spec.name] = node
        self._runtime[node.spec.name] = NodeRuntime()

    def get(self, name: str) -> NeuralNode:
        if name not in self._nodes:
            raise KeyError(f"Unknown neural node '{name}'")
        return self._nodes[name]

    def runtime(self, name: str) -> NodeRuntime:
        return self._runtime[name]

    @property
    def active_node(self) -> str | None:
        return self._active

    def snapshot(self) -> dict[str, Any]:
        nodes = []
        for name, node in self._nodes.items():
            rt = self._runtime[name]
            nodes.append(
                {
                    **asdict(node.spec),
                    "available": node.available,
                    "availability_reason": node.availability_reason(),
                    "runtime": {**asdict(rt), "state": rt.state.value},
                }
            )
        return {
            "active": self._active,
            "stage": self._stage,
            "busy": self._gpu_lock.locked(),
            "nodes": nodes,
        }

    # ------------------------------------------------------------------ events
    def _emit(self, name: str, state: NodeState, **extra: Any) -> None:
        rt = self._runtime[name]
        rt.state = state
        event = {
            "type": "node",
            "node": name,
            "label": self._nodes[name].spec.label,
            "state": state.value,
            "stage": self._stage,
            "ts": time.time(),
            **extra,
        }
        self.history.appendleft(event)
        bus.publish(event)

    def set_stage(self, text: str | None) -> None:
        """Human readable sub-step of the active node (e.g. 'sampling 808')."""
        self._stage = text
        if self._active:
            bus.publish({"type": "stage", "node": self._active, "stage": text, "ts": time.time()})

    # ------------------------------------------------------------------ memory
    def _apply_vram_ceiling(self) -> None:
        if self._cuda_ceiling_applied or not cuda_available():
            return
        torch = get_torch()
        total = torch.cuda.get_device_properties(0).total_memory / _GB
        fraction = min(config.VRAM_CEILING_FRACTION, config.VRAM_PEAK_GB / total)
        torch.cuda.set_per_process_memory_fraction(fraction, 0)
        self._cuda_ceiling_applied = True

    @staticmethod
    def free_vram_gb() -> float | None:
        if not cuda_available():
            return None
        torch = get_torch()
        free, _total = torch.cuda.mem_get_info()
        return free / _GB

    @staticmethod
    def purge() -> None:
        """Synaptic pruning: return every cached block to the driver."""
        gc.collect()
        torch = get_torch()
        if torch is not None and torch.cuda.is_available():
            torch.cuda.synchronize()
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
        gc.collect()

    def _choose_device(self, node: NeuralNode) -> str:
        if node.spec.device_preference != "cuda" or not cuda_available():
            return "cpu"
        free = self.free_vram_gb() or 0.0
        if free < node.spec.est_vram_gb:
            self.purge()
            free = self.free_vram_gb() or 0.0
        if free < node.spec.est_vram_gb * 0.85:
            # Not enough headroom even after pruning (another app holds VRAM):
            # fall back to CPU instead of crashing with OOM.
            return "cpu"
        return "cuda"

    # ------------------------------------------------------------------ lifecycle
    @asynccontextmanager
    async def activate(self, name: str) -> AsyncIterator[NeuralNode]:
        node = self.get(name)
        if not node.available:
            raise RuntimeError(node.availability_reason() or f"Node '{name}' is not available")
        rt = self._runtime[name]
        async with self._gpu_lock:
            self._active = name
            self._stage = "waking up"
            torch = get_torch()
            self._apply_vram_ceiling()
            node.device = self._choose_device(node)
            node.dtype = resolve_dtype(node.spec.precision) if node.device == "cuda" else None
            rt.device = node.device
            if node.device == "cuda":
                torch.cuda.reset_peak_memory_stats()
            self._emit(name, NodeState.LOADING, device=node.device, precision=node.spec.precision)
            t0 = time.perf_counter()
            try:
                await run_in_threadpool(node.load)
                rt.last_load_s = round(time.perf_counter() - t0, 3)
                rt.activations += 1
                self._stage = "firing"
                self._emit(name, NodeState.ACTIVE, load_s=rt.last_load_s, device=node.device)
                t1 = time.perf_counter()
                yield node
                rt.last_compute_s = round(time.perf_counter() - t1, 3)
                rt.last_error = None
            except BaseException as exc:
                rt.last_error = f"{type(exc).__name__}: {exc}"
                self._emit(name, NodeState.ERROR, error=rt.last_error, trace=traceback.format_exc(limit=3))
                raise
            finally:
                self._stage = "releasing VRAM"
                self._emit(name, NodeState.RELEASING)
                t2 = time.perf_counter()
                external = getattr(node, "external_vram_gb", None)
                if external is not None:
                    # weights held by an external runtime (e.g. Ollama)
                    rt.last_peak_vram_gb = round(external, 3)
                elif node.device == "cuda" and torch is not None:
                    rt.last_peak_vram_gb = round(torch.cuda.max_memory_allocated() / _GB, 3)
                try:
                    await run_in_threadpool(node.unload)
                finally:
                    await run_in_threadpool(self.purge)
                rt.last_release_s = round(time.perf_counter() - t2, 3)
                self._active = None
                self._stage = None
                self._emit(
                    name,
                    NodeState.DORMANT,
                    release_s=rt.last_release_s,
                    peak_vram_gb=rt.last_peak_vram_gb,
                    free_vram_gb=self.free_vram_gb(),
                )

    async def fire(self, name: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Activate ``name``, run ``fn(node, *args)`` in a worker thread, release."""
        async with self.activate(name) as node:
            return await run_in_threadpool(fn, node, *args, **kwargs)


memory_manager = NeuromorphicMemoryManager()
