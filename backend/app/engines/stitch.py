"""Joining and finishing raw engine renders (pure numpy, (channels, samples) arrays)."""
from __future__ import annotations

import numpy as np

CROSSFADE_MS = 80
FADE_OUT_S = 1.5


def _stereo(x: np.ndarray, channels: int) -> np.ndarray:
    x = np.atleast_2d(np.asarray(x, dtype=np.float32))
    return np.repeat(x, channels, axis=0) if x.shape[0] == 1 and channels > 1 else x[:channels]


def crossfade_concat(chunks: list[np.ndarray], sr: int, ms: float = CROSSFADE_MS) -> np.ndarray:
    """Concatenate renders with an equal-power crossfade of ``ms`` at every seam.

    The full length of every chunk is kept apart from the overlap itself, so
    nothing sung at the end of a section is cut off."""
    if not chunks:
        raise ValueError("no audio to join")
    channels = max(np.atleast_2d(c).shape[0] for c in chunks)
    out = _stereo(chunks[0], channels)
    for nxt in chunks[1:]:
        nxt = _stereo(nxt, channels)
        n = int(sr * ms / 1000)
        n = max(0, min(n, out.shape[1], nxt.shape[1]))
        if n == 0:
            out = np.concatenate([out, nxt], axis=1)
            continue
        t = np.linspace(0.0, np.pi / 2, n, dtype=np.float32)
        seam = out[:, -n:] * np.cos(t) + nxt[:, :n] * np.sin(t)
        out = np.concatenate([out[:, :-n], seam, nxt[:, n:]], axis=1)
    return out


def fade_out(audio: np.ndarray, sr: int, seconds: float = FADE_OUT_S) -> np.ndarray:
    """Gentle cosine fade on the last ``seconds``; length is never changed."""
    x = np.array(audio, dtype=np.float32, copy=True)
    n = min(int(sr * seconds), x.shape[-1])
    if n > 0:
        x[..., -n:] *= (0.5 * (1 + np.cos(np.linspace(0.0, np.pi, n)))).astype(np.float32)
    return x
