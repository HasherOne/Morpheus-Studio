"""Stdlib-only JSON-lines protocol shared by the isolated engine workers.

Workers run inside their own virtualenv (pinned torch/transformers), so they
must not import the Morpheus backend. Messages go to the real stdout with a
prefix; everything the libraries print is redirected to stderr."""
from __future__ import annotations

import json
import os
import sys
import traceback
from typing import Any, Callable

PREFIX = "@@MORPHEUS "
_out = sys.stdout
sys.stdout = sys.stderr  # library prints/progress bars never corrupt the channel


def send(event: str, **data: Any) -> None:
    _out.write(PREFIX + json.dumps({"event": event, **data}) + "\n")
    _out.flush()


def progress(frac: float, msg: str) -> None:
    send("progress", frac=round(float(frac), 4), msg=msg)


def apply_vram_budget() -> None:
    import torch

    if torch.cuda.is_available():
        budget = float(os.environ.get("MORPHEUS_VRAM_PEAK_GB", "14"))
        total = torch.cuda.get_device_properties(0).total_memory / 1024 ** 3
        torch.cuda.set_per_process_memory_fraction(min(0.95, budget / total), 0)
        torch.cuda.reset_peak_memory_stats()


def peak_vram_gb() -> float | None:
    """Peak VRAM reserved by this worker's torch allocator, in GiB (None without CUDA)."""
    try:
        import torch
    except ImportError:
        return None
    if not torch.cuda.is_available():
        return None
    return round(torch.cuda.max_memory_reserved() / 1024 ** 3, 3)


def serve(load: Callable[[], Any], run: Callable[[Any, dict], dict]) -> None:
    """Load the model once, then answer ``run`` requests until ``exit``/EOF."""
    try:
        state = load()
    except BaseException as exc:  # noqa: BLE001 - reported to the parent
        send("error", error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc(limit=6))
        return
    send("ready", peak_vram_gb=peak_vram_gb())
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        if req.get("cmd") == "exit":
            break
        try:
            result = run(state, req)
            send("result", peak_vram_gb=peak_vram_gb(), **result)
        except BaseException as exc:  # noqa: BLE001
            send("error", error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc(limit=6))
    send("bye")
