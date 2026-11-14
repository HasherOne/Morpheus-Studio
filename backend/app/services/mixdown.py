"""Offline mixdown + export (WAV 24-bit / MP3 320 kbps)."""
from __future__ import annotations

import io
import math
from typing import Any

import numpy as np
import soundfile as sf

from ..config import SAMPLE_RATE
from . import projects


def _gain_curve(volume: float) -> float:
    # UI fader 0..1.25 where 0.8 == 0 dB (unity), cubic taper like a console fader.
    if volume <= 0:
        return 0.0
    return (volume / 0.8) ** 3 if volume < 0.8 else 10 ** ((volume - 0.8) / 0.45 * 6 / 20)


def _stereo_pan(data: np.ndarray, pan: float) -> np.ndarray:
    """Exact WebAudio StereoPannerNode algorithm (stereo input) for UI/export parity."""
    x = pan + 1 if pan <= 0 else pan
    gl, gr = math.cos(x * math.pi / 2), math.sin(x * math.pi / 2)
    l, r = data[:, 0], data[:, 1]
    if pan <= 0:
        return np.stack([l + r * gl, r * gr], axis=1)
    return np.stack([l * gl, r + l * gr], axis=1)


def render_mix(project: dict[str, Any], mixer: dict[str, dict[str, Any]], master: float = 0.8) -> np.ndarray:
    tracks = project["tracks"]
    if not tracks:
        raise ValueError("Project has no tracks")
    any_solo = any({**t["mixer"], **mixer.get(t["id"], {})}.get("solo") for t in tracks)
    buffers = []
    for t in tracks:
        m = {**t["mixer"], **mixer.get(t["id"], {})}
        if m.get("mute") or (any_solo and not m.get("solo")):
            continue
        data, _sr = sf.read(projects.audio_path(project["id"], t["file"]), always_2d=True, dtype="float32")
        g = _gain_curve(float(m.get("volume", 0.8)))
        pan = float(np.clip(m.get("pan", 0.0), -1, 1))
        data = _stereo_pan(data * g, pan)
        buffers.append(data)
    n = max((len(b) for b in buffers), default=SAMPLE_RATE)
    mix = np.zeros((n, 2), dtype=np.float32)
    for b in buffers:
        mix[: len(b)] += b
    mix *= _gain_curve(master)
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > 0.989:  # transparent brickwall-ish safety: soft knee above -0.1 dBFS
        mix = np.tanh(mix / 0.989) * 0.989
    return mix


def encode(mix: np.ndarray, fmt: str, bitrate: int = 320) -> tuple[bytes, str]:
    if fmt == "wav":
        buf = io.BytesIO()
        sf.write(buf, mix, SAMPLE_RATE, subtype="PCM_24", format="WAV")
        return buf.getvalue(), "audio/wav"
    if fmt == "mp3":
        import lameenc

        enc = lameenc.Encoder()
        enc.set_bit_rate(bitrate)
        enc.set_in_sample_rate(SAMPLE_RATE)
        enc.set_channels(2)
        enc.set_quality(2)  # 2 = high quality
        pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2").tobytes()
        return bytes(enc.encode(pcm) + enc.flush()), "audio/mpeg"
    raise ValueError(f"Unsupported format: {fmt}")
