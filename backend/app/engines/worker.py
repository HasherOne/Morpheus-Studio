"""Neural nodes backed by an isolated worker process.

ACE-Step 1.5 and YuE2 pin torch/transformers versions that conflict with each
other and with the studio, so each lives in its own virtualenv under
``engines/<name>/.venv``. ``load`` spawns the worker (weights -> VRAM),
``unload`` stops it: process exit hands every byte of VRAM back to the driver,
then the manager's regular purge runs."""
from __future__ import annotations

import json
import os
import subprocess
import threading
from collections import deque
from pathlib import Path
from typing import Any, Callable

from .. import config
from ..core.memory_manager import NeuralNode, memory_manager

PREFIX = "@@MORPHEUS "
Progress = Callable[[float, str], None]


class WorkerError(RuntimeError):
    pass


def venv_python(env_dir: Path) -> Path:
    sub = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    return env_dir.joinpath(".venv", *sub)


class WorkerNode(NeuralNode):
    env_name: str = ""
    script: str = ""
    install_hint: str = ""

    @property
    def env_dir(self) -> Path:
        return config.ENGINES_DIR / self.env_name

    @property
    def python(self) -> Path:
        return venv_python(self.env_dir)

    @property
    def available(self) -> bool:
        """True once install_engines.bat finished and verified this engine's venv."""
        return self.python.exists() and (self.env_dir / ".venv" / "morpheus_ready").exists()

    def availability_reason(self) -> str | None:
        return None if self.available else self.install_hint

    def worker_env(self) -> dict[str, str]:
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        env["MORPHEUS_VRAM_PEAK_GB"] = str(config.VRAM_PEAK_GB)
        env["MORPHEUS_ENGINE_HOME"] = str(self.env_dir)
        env["HF_HOME"] = env.get("HF_HOME", str(config.MODELS_DIR / "hf"))
        return env

    # ------------------------------------------------------------------ process
    def _spawn(self) -> None:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.proc = subprocess.Popen(
            [str(self.python), str(config.WORKERS_DIR / self.script)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=str(self.env_dir), env=self.worker_env(), text=True, encoding="utf-8",
            errors="replace", bufsize=1, creationflags=flags,
        )
        self.stderr_tail: deque[str] = deque(maxlen=40)
        threading.Thread(target=self._drain_stderr, daemon=True).start()

    def _drain_stderr(self) -> None:
        for line in self.proc.stderr:
            self.stderr_tail.append(line.rstrip()[:300])

    def _next(self, progress: Progress | None = None) -> dict[str, Any]:
        """Read protocol messages until a terminal event (ready/result/error)."""
        for line in self.proc.stdout:
            if not line.startswith(PREFIX):
                continue
            msg = json.loads(line[len(PREFIX):])
            ev = msg.get("event")
            if ev == "progress":
                if progress:
                    progress(msg.get("frac", 0.0), msg.get("msg", ""))
                continue
            if ev == "error":
                raise WorkerError(msg.get("error") or "worker error")
            if msg.get("peak_vram_gb") is not None:
                self.external_vram_gb = max(self.external_vram_gb or 0.0, msg["peak_vram_gb"])
            return msg
        tail = " | ".join(list(self.stderr_tail)[-4:])
        raise WorkerError(f"{self.spec.label}: il worker si è chiuso inaspettatamente. {tail}")

    def load(self) -> None:
        self.external_vram_gb = None
        self._spawn()
        self._next(lambda _frac, msg: memory_manager.set_stage(msg))

    def call(self, request: dict[str, Any], progress: Progress | None = None) -> dict[str, Any]:
        self.proc.stdin.write(json.dumps(request) + "\n")
        self.proc.stdin.flush()
        return self._next(progress)

    def unload(self) -> None:
        proc = getattr(self, "proc", None)
        if proc is not None and proc.poll() is None:
            try:
                proc.stdin.write(json.dumps({"cmd": "exit"}) + "\n")
                proc.stdin.flush()
                proc.wait(timeout=30)
            except Exception:  # noqa: BLE001
                pass
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
        super().unload()
