"""RunPod Serverless client: cloud generation at full precision.

Optional execution backend for the audio engines: the studio posts the same
song parameters it would give a local worker to a RunPod Serverless endpoint
(``deploy/runpod_handler.py``), polls ``/status/{job_id}`` and decodes the
returned WAV. Stem separation with Demucs still runs locally afterwards.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import contextlib
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np
import soundfile as sf

try:
    import httpx
except ModuleNotFoundError:  # the studio venv ships the API-identical httpx2 fork
    import httpx2 as httpx

from .. import config

Progress = Callable[[float, str], None]

DONE = "COMPLETED"
FAILED = {"FAILED", "CANCELLED", "TIMED_OUT"}
_B64_KEYS = ("audio_b64", "audio_base64", "wav_b64", "wav_base64", "audio")
_URL_KEYS = ("audio_url", "wav_url", "url")


class RunPodError(RuntimeError):
    """Endpoint unreachable, job failed or malformed response."""


@dataclass
class RunPodConfig:
    """Endpoint coordinates: base URL of the serverless endpoint + API key."""

    endpoint_url: str
    api_key: str

    @classmethod
    def resolve(cls, endpoint_url: str | None = None, api_key: str | None = None) -> "RunPodConfig":
        """Request fields first, ``RUNPOD_*`` env vars as fallback."""
        url = (endpoint_url or config.RUNPOD_ENDPOINT_URL).strip()
        key = (api_key or config.RUNPOD_API_KEY).strip()
        # Accept a pasted action URL too and keep only the endpoint base.
        for tail in ("/runsync", "/run", "/status", "/cancel"):
            if url.endswith(tail):
                url = url[: -len(tail)]
        url = url.rstrip("/")
        if not url.startswith("http"):
            raise RunPodError(
                "RunPod Endpoint URL mancante o non valido "
                "(es. https://api.runpod.ai/v2/<endpoint_id>)")
        if not key:
            raise RunPodError("RunPod API Key mancante: incollala nel pannello Cloud (RunPod)")
        return cls(url, key)

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}


def _detail(resp: "httpx.Response") -> str:
    try:
        body = resp.json()
    except ValueError:
        return (resp.text or "")[:300]
    if isinstance(body, dict):
        return str(body.get("error") or body.get("detail") or body)[:300]
    return str(body)[:300]


async def _request(client: "httpx.AsyncClient", method: str, url: str, **kw: Any) -> dict[str, Any]:
    try:
        r = await client.request(method, url, **kw)
    except httpx.HTTPError as exc:
        raise RunPodError(f"RunPod non raggiungibile ({exc})") from exc
    if r.status_code >= 400:
        raise RunPodError(f"RunPod HTTP {r.status_code}: {_detail(r)}")
    try:
        return r.json()
    except ValueError as exc:
        raise RunPodError("RunPod: risposta non JSON") from exc


def _audio_url(output: Any) -> str | None:
    """A worker may return a presigned URL instead of inline base64."""
    if isinstance(output, str) and output.startswith("http"):
        return output
    if isinstance(output, dict):
        for key in _URL_KEYS:
            v = output.get(key)
            if isinstance(v, str) and v.startswith("http"):
                return v
    return None


def _decode_audio(output: Any) -> bytes | None:
    """WAV bytes from the worker output (base64, with or without a data: prefix)."""
    raw = output if isinstance(output, str) else (
        next((output[k] for k in _B64_KEYS
              if isinstance(output.get(k), str) and not output[k].startswith("http")), None)
        if isinstance(output, dict) else None)
    if not raw:
        return None
    raw = raw.strip()
    if raw.startswith("data:"):
        raw = raw.split(",", 1)[-1]
    try:
        return base64.b64decode(raw)
    except (binascii.Error, ValueError) as exc:
        raise RunPodError(f"RunPod: audio base64 non decodificabile ({exc})") from exc


async def _download(client: "httpx.AsyncClient", url: str) -> bytes:
    try:
        r = await client.get(url)
    except httpx.HTTPError as exc:
        raise RunPodError(f"RunPod: download audio fallito ({exc})") from exc
    if r.status_code >= 400:
        raise RunPodError(f"RunPod: download audio HTTP {r.status_code}")
    return r.content


async def generate_audio(cfg: RunPodConfig, payload: dict[str, Any], out_dir: str,
                         progress: Progress, client: "httpx.AsyncClient | None" = None,
                         ) -> tuple[np.ndarray, int]:
    """POST ``/run`` + poll ``/status/{id}``; returns the song as (channels, samples) float32."""
    own = client is None
    if own:
        client = httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=30.0),
                                   follow_redirects=True)
    try:
        progress(0.02, "RunPod · invio job")
        job = await _request(client, "POST", f"{cfg.endpoint_url}/run",
                             json={"input": payload}, headers=cfg.headers)
        job_id = job.get("id")
        if not job_id:
            raise RunPodError("RunPod: risposta senza job id")
        status_url = f"{cfg.endpoint_url}/status/{job_id}"
        t0 = time.monotonic()
        status = job.get("status", "IN_QUEUE")
        while status != DONE:
            if status in FAILED:
                msg = str(job.get("error") or "nessun dettaglio")
                if "timed out" in msg.lower():
                    msg += (" — superato il tempo massimo del job sull'endpoint: "
                            "alza 'Max job time' nelle impostazioni RunPod "
                            "(il primo job su un worker freddo scarica ~7 GB di modello)")
                raise RunPodError(f"RunPod job {status}: {msg}")
            if time.monotonic() - t0 > config.RUNPOD_TIMEOUT_S:
                with contextlib.suppress(Exception):
                    await client.post(f"{cfg.endpoint_url}/cancel/{job_id}", headers=cfg.headers)
                raise RunPodError(f"RunPod: timeout oltre {int(config.RUNPOD_TIMEOUT_S)} s")
            await asyncio.sleep(config.RUNPOD_POLL_S)
            job = await _request(client, "GET", status_url, headers=cfg.headers)
            status = job.get("status", status)
            elapsed = time.monotonic() - t0
            eta = max(90.0, float(payload.get("duration") or 120) * 3.0)
            progress(min(0.95, 0.05 + elapsed / eta),
                     f"RunPod · {'in coda' if status == 'IN_QUEUE' else 'in esecuzione'} "
                     f"({int(elapsed)} s)")
        output = job.get("output")
        if isinstance(output, dict) and output.get("error"):
            raise RunPodError(f"RunPod worker: {output['error']}")
        url = _audio_url(output)
        wav = await _download(client, url) if url else _decode_audio(output)
        if not wav:
            if isinstance(output, dict):
                desc = "{" + ", ".join(f"{k}={len(str(v))}B" for k, v in output.items()) + "}"
            elif isinstance(output, str):
                desc = f"str[{len(output)}] {output[:120]!r}"
            else:
                desc = repr(output)[:200]
            raise RunPodError(f"RunPod: output senza audio (output={desc})")
    finally:
        if own:
            await client.aclose()
    progress(0.98, "RunPod · decodifica audio")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fmt = output.get("format") if isinstance(output, dict) else None
    ext = str(fmt).lower() if str(fmt).lower() in {"wav", "flac", "ogg", "mp3", "aiff"} else "wav"
    path = out / f"runpod_{payload.get('engine') or 'song'}.{ext}"
    path.write_bytes(wav)
    try:
        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    except Exception as exc:
        raise RunPodError(f"RunPod: audio illeggibile ({exc})") from exc
    progress(1.0, "RunPod · completato")
    return np.ascontiguousarray(data.T), int(sr)
