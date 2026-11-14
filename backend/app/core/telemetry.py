from __future__ import annotations

import os
import platform
import threading
import time
from typing import Any

import psutil

from .torch_utils import get_torch

_GB = 1024 ** 3


class HardwareTelemetry:
    """Samples VRAM / RAM / CPU. Uses NVML for whole-card numbers and torch for
    the allocator view of this process. Degrades gracefully without a GPU."""

    def __init__(self) -> None:
        self._nvml = None
        self._handle = None
        self._lock = threading.Lock()
        self._process = psutil.Process(os.getpid())
        psutil.cpu_percent(interval=None)
        try:
            import pynvml

            pynvml.nvmlInit()
            if pynvml.nvmlDeviceGetCount() > 0:
                self._nvml = pynvml
                self._handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        except Exception:
            self._nvml = None

    @property
    def has_gpu(self) -> bool:
        return self._handle is not None

    def static_info(self) -> dict[str, Any]:
        info: dict[str, Any] = {
            "platform": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
            "cpu_cores": psutil.cpu_count(logical=True),
            "ram_total_gb": round(psutil.virtual_memory().total / _GB, 2),
            "gpu": None,
        }
        if self._handle is not None:
            nv = self._nvml
            name = nv.nvmlDeviceGetName(self._handle)
            if isinstance(name, bytes):
                name = name.decode()
            mem = nv.nvmlDeviceGetMemoryInfo(self._handle)
            info["gpu"] = {"name": name, "vram_total_gb": round(mem.total / _GB, 2)}
            try:
                drv = nv.nvmlSystemGetDriverVersion()
                info["gpu"]["driver"] = drv.decode() if isinstance(drv, bytes) else drv
            except Exception:
                pass
        return info

    def vram_used_gb(self) -> float | None:
        if self._handle is None:
            return None
        with self._lock:
            try:
                return self._nvml.nvmlDeviceGetMemoryInfo(self._handle).used / _GB
            except Exception:
                return None

    def sample(self) -> dict[str, Any]:
        vm = psutil.virtual_memory()
        data: dict[str, Any] = {
            "ts": time.time(),
            "cpu_percent": psutil.cpu_percent(interval=None),
            "ram_used_gb": round((vm.total - vm.available) / _GB, 2),
            "ram_total_gb": round(vm.total / _GB, 2),
            "ram_percent": vm.percent,
            "process_rss_gb": round(self._process.memory_info().rss / _GB, 3),
            "gpu": None,
        }
        if self._handle is not None:
            nv = self._nvml
            with self._lock:
                try:
                    mem = nv.nvmlDeviceGetMemoryInfo(self._handle)
                    util = nv.nvmlDeviceGetUtilizationRates(self._handle)
                    gpu: dict[str, Any] = {
                        "vram_used_gb": round(mem.used / _GB, 2),
                        "vram_total_gb": round(mem.total / _GB, 2),
                        "vram_percent": round(100 * mem.used / mem.total, 1),
                        "util_percent": util.gpu,
                    }
                    try:
                        gpu["temp_c"] = nv.nvmlDeviceGetTemperature(self._handle, nv.NVML_TEMPERATURE_GPU)
                    except Exception:
                        pass
                    try:
                        gpu["power_w"] = round(nv.nvmlDeviceGetPowerUsage(self._handle) / 1000, 1)
                    except Exception:
                        pass
                    data["gpu"] = gpu
                except Exception:
                    data["gpu"] = None
        torch = get_torch()
        if torch is not None and torch.cuda.is_available():
            data["torch_allocated_gb"] = round(torch.cuda.memory_allocated() / _GB, 3)
            data["torch_reserved_gb"] = round(torch.cuda.memory_reserved() / _GB, 3)
        return data


telemetry = HardwareTelemetry()
