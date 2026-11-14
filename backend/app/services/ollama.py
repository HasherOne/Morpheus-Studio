"""Minimal blocking client for the local Ollama server (stdlib only).

Calls are made from worker threads by the Lyricist node, so plain urllib keeps
the dependency footprint small."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Iterator

from .. import config


class OllamaError(RuntimeError):
    pass


def _request(path: str, body: dict | None = None, timeout: float = 10.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{config.OLLAMA_HOST}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        try:
            detail = json.loads(detail).get("error", detail)
        except ValueError:
            pass
        raise OllamaError(f"Ollama {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        raise OllamaError(f"Ollama non raggiungibile su {config.OLLAMA_HOST} ({exc})") from exc


def _json(path: str, body: dict | None = None, timeout: float = 10.0) -> dict[str, Any]:
    with _request(path, body, timeout) as r:
        return json.loads(r.read() or b"{}")


def _stream(path: str, body: dict, timeout: float) -> Iterator[dict[str, Any]]:
    with _request(path, body, timeout) as r:
        for raw in r:
            raw = raw.strip()
            if not raw:
                continue
            msg = json.loads(raw)
            if msg.get("error"):
                raise OllamaError(msg["error"])
            yield msg


def version(timeout: float = 1.5) -> str | None:
    try:
        return _json("/api/version", timeout=timeout).get("version")
    except OllamaError:
        return None


def list_models() -> list[dict[str, Any]]:
    models = _json("/api/tags").get("models", [])
    return [
        {
            "name": m["name"],
            "size_gb": round(m.get("size", 0) / 1024 ** 3, 2),
            "family": m.get("details", {}).get("family"),
            "params": m.get("details", {}).get("parameter_size"),
            "quant": m.get("details", {}).get("quantization_level"),
        }
        for m in models
    ]


def loaded_models() -> list[dict[str, Any]]:
    return [
        {"name": m["name"], "vram_gb": round(m.get("size_vram", 0) / 1024 ** 3, 2)}
        for m in _json("/api/ps").get("models", [])
    ]


def has_model(name: str) -> bool:
    names = {m["name"] for m in list_models()}
    return name in names or f"{name}:latest" in names


def warm(model: str, options: dict[str, Any], keep_alive: str = "10m") -> None:
    """Load the model weights (empty prompt = load only)."""
    _json("/api/generate", {"model": model, "prompt": "", "keep_alive": keep_alive, "options": options}, timeout=600)


def unload(model: str, wait_s: float = 15.0) -> None:
    """Evict the model from VRAM and wait until Ollama confirms it is gone."""
    _json("/api/generate", {"model": model, "prompt": "", "keep_alive": 0}, timeout=60)
    deadline = time.time() + wait_s
    while time.time() < deadline:
        if not any(m["name"] in (model, f"{model}:latest") for m in loaded_models()):
            return
        time.sleep(0.2)


def chat(
    model: str,
    messages: list[dict[str, str]],
    options: dict[str, Any],
    on_token: Callable[[str], None] | None = None,
    keep_alive: str = "10m",
) -> tuple[str, dict[str, Any]]:
    body = {"model": model, "messages": messages, "options": options, "stream": True, "keep_alive": keep_alive}
    out: list[str] = []
    final: dict[str, Any] = {}
    for msg in _stream("/api/chat", body, timeout=600):
        piece = msg.get("message", {}).get("content", "")
        if piece:
            out.append(piece)
            if on_token:
                on_token("".join(out))
        if msg.get("done"):
            final = msg
    return "".join(out), final


def pull(model: str, on_progress: Callable[[float, str], None]) -> None:
    for msg in _stream("/api/pull", {"model": model, "stream": True}, timeout=3600):
        total, done = msg.get("total"), msg.get("completed")
        frac = done / total if total and done else 0.0
        on_progress(frac, msg.get("status", ""))
