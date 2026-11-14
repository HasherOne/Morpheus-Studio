"""Small vectorised DSP toolkit used by the procedural test-stem engine."""
from __future__ import annotations

import numpy as np
from scipy import signal

from ..config import SAMPLE_RATE as SR


def t_axis(dur: float) -> np.ndarray:
    return np.arange(max(1, int(dur * SR))) / SR


def normalize(x: np.ndarray, peak: float = 1.0) -> np.ndarray:
    m = float(np.max(np.abs(x))) if x.size else 0.0
    return x * (peak / m) if m > 1e-9 else x


def place(buf: np.ndarray, x: np.ndarray, pos_s: float, gain: float = 1.0) -> None:
    i = int(round(pos_s * SR))
    if i < 0 or i >= len(buf):
        return
    n = min(len(x), len(buf) - i)
    buf[i : i + n] += x[:n] * gain


def _sos(kind: str, freq, order: int = 2):
    return signal.butter(order, freq, btype=kind, fs=SR, output="sos")


def lowpass(x: np.ndarray, f: float, order: int = 2) -> np.ndarray:
    return signal.sosfilt(_sos("lowpass", min(f, SR / 2 - 100), order), x, axis=0)


def highpass(x: np.ndarray, f: float, order: int = 2) -> np.ndarray:
    return signal.sosfilt(_sos("highpass", f, order), x, axis=0)


def bandpass(x: np.ndarray, lo: float, hi: float, order: int = 2) -> np.ndarray:
    return signal.sosfilt(_sos("bandpass", [lo, min(hi, SR / 2 - 100)], order), x, axis=0)


def additive(phase: np.ndarray, amps: list[float], f0_max: float, decays: list[float] | None = None,
             t: np.ndarray | None = None) -> np.ndarray:
    """Sum of harmonics sin(2*pi*k*phase) skipping partials above Nyquist."""
    out = np.zeros_like(phase)
    for k, a in enumerate(amps, start=1):
        if k * f0_max >= SR / 2 * 0.95 or a == 0:
            continue
        partial = np.sin(2 * np.pi * k * phase) * a
        if decays is not None and t is not None:
            partial *= np.exp(-t * decays[k - 1])
        out += partial
    return out


def saw_amps(n: int, rolloff: float = 1.0) -> list[float]:
    return [1.0 / (k ** rolloff) for k in range(1, n + 1)]


def adsr(n: int, a: float, d: float, s: float, r: float) -> np.ndarray:
    a_n, d_n, r_n = int(a * SR), int(d * SR), int(r * SR)
    env = np.full(n, s, dtype=np.float64)
    a_n = min(a_n, n)
    env[:a_n] = np.linspace(0, 1, a_n, endpoint=False) if a_n else env[:a_n]
    d_end = min(n, a_n + d_n)
    if d_end > a_n:
        env[a_n:d_end] = np.linspace(1, s, d_end - a_n, endpoint=False)
    r_n = min(r_n, n)
    if r_n:
        env[n - r_n :] *= np.linspace(1, 0, r_n)
    return env


def pan_stereo(x: np.ndarray, pan: float) -> np.ndarray:
    """Equal-power pan, pan in [-1, 1]."""
    ang = (pan + 1) * np.pi / 4
    return np.stack([x * np.cos(ang), x * np.sin(ang)], axis=1)


def to_stereo(x: np.ndarray) -> np.ndarray:
    return x if x.ndim == 2 else np.stack([x, x], axis=1)


def delay(x: np.ndarray, time_s: float, feedback: float = 0.35, mix: float = 0.3, taps: int = 5,
          pingpong: bool = True) -> np.ndarray:
    x = to_stereo(x)
    d = int(time_s * SR)
    wet = np.zeros_like(x)
    for k in range(1, taps + 1):
        if d * k >= len(x):
            break
        g = feedback ** (k - 1)
        src = x[: len(x) - d * k].copy()
        if pingpong and k % 2 == 1:
            src = src[:, ::-1]
        wet[d * k :] += src * g
    return x + lowpass(wet, 6000) * mix


_IR_CACHE: dict[tuple[float, int], np.ndarray] = {}


def reverb(x: np.ndarray, decay_s: float = 2.0, mix: float = 0.25, predelay_s: float = 0.02,
           seed: int = 7) -> np.ndarray:
    x = to_stereo(x)
    key = (round(decay_s, 2), seed)
    if key not in _IR_CACHE:
        rng = np.random.default_rng(seed)
        t = t_axis(decay_s * 1.2)
        env = np.exp(-t * 6.9 / decay_s)
        ir = rng.normal(size=(len(t), 2)) * env[:, None]
        ir = lowpass(ir, 7000)
        ir[: int(predelay_s * SR)] = 0
        _IR_CACHE[key] = ir / np.sqrt(np.sum(ir ** 2, axis=0, keepdims=True))
    ir = _IR_CACHE[key]
    wet = np.stack([signal.fftconvolve(x[:, c], ir[:, c])[: len(x)] for c in range(2)], axis=1)
    return x * (1 - mix * 0.5) + wet * mix


def saturate(x: np.ndarray, drive: float = 2.0) -> np.ndarray:
    return np.tanh(x * drive) / np.tanh(drive)


def soft_limit(x: np.ndarray, ceiling: float = 0.98) -> np.ndarray:
    peak = float(np.max(np.abs(x))) if x.size else 0
    if peak <= ceiling:
        return x
    return np.tanh(x / ceiling) * ceiling if peak < ceiling * 1.6 else normalize(x, ceiling)
