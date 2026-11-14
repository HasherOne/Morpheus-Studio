"""Optional torch helpers. Morpheus must boot even when torch/CUDA are missing."""
from __future__ import annotations

import functools
from typing import Any


@functools.lru_cache(maxsize=1)
def get_torch() -> Any | None:
    try:
        import torch  # noqa: WPS433

        return torch
    except Exception:  # pragma: no cover - depends on the host
        return None


def cuda_available() -> bool:
    torch = get_torch()
    return bool(torch is not None and torch.cuda.is_available())


def configure_ada_lovelace() -> dict[str, Any]:
    """Enable Tensor-Core friendly math paths (TF32 / cuDNN autotune / SDPA)."""
    torch = get_torch()
    info: dict[str, Any] = {"torch": None, "cuda": False}
    if torch is None:
        return info
    info["torch"] = torch.__version__
    if not torch.cuda.is_available():
        return info
    info["cuda"] = True
    info["cuda_version"] = torch.version.cuda
    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True
    torch.backends.cudnn.benchmark = True
    try:
        torch.set_float32_matmul_precision("high")
    except Exception:
        pass
    props = torch.cuda.get_device_properties(0)
    info["device"] = props.name
    info["compute_capability"] = f"{props.major}.{props.minor}"
    # Ada Lovelace = SM 8.9 -> native FP8 (e4m3/e5m2) Tensor Cores.
    info["fp8_capable"] = (props.major, props.minor) >= (8, 9)
    info["bf16_capable"] = torch.cuda.is_bf16_supported()
    return info


def resolve_dtype(precision: str) -> Any | None:
    """Map a node precision label to the compute dtype used on device."""
    torch = get_torch()
    if torch is None:
        return None
    p = precision.lower()
    if p in {"fp32", "float32"}:
        return torch.float32
    if p in {"bf16", "bfloat16"}:
        return torch.bfloat16
    # fp16, fp8 (weights stored fp8, compute fp16), int8/int4 (bnb, compute fp16)
    return torch.float16


def fp8_dtype() -> Any | None:
    torch = get_torch()
    if torch is None:
        return None
    return getattr(torch, "float8_e4m3fn", None)
