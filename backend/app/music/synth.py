"""Procedural test-stem engine ("Test Synth" neural node).

Renders a genre-aware arrangement (Drums, Bass/808, Melody, Vocals) from the
style panel settings, so the whole DAW can be exercised before the AI audio
engines arrive. Everything is deterministic for a given seed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np

from ..config import SAMPLE_RATE as SR
from . import dsp
from .presets import SUBSTYLES
from .theory import chord, midi_to_hz, scale_midi

ProgressFn = Callable[[float, str], None]


@dataclass
class Section:
    name: str
    type: str
    bars: int
    start_bar: int = 0


@dataclass
class Arrangement:
    bpm: float
    key: str
    substyle: str
    sections: list[Section]
    seed: int = 42
    include_vocals: bool = True
    preset: dict[str, Any] = field(default_factory=dict)

    @property
    def beat_s(self) -> float:
        return 60.0 / self.bpm

    @property
    def bar_s(self) -> float:
        return 4 * self.beat_s

    @property
    def total_bars(self) -> int:
        return sum(s.bars for s in self.sections)

    def section_at(self, bar: int) -> Section:
        for s in self.sections:
            if s.start_bar <= bar < s.start_bar + s.bars:
                return s
        return self.sections[-1]

    def beat_time(self, bar: int, beat: float) -> float:
        return (bar * 4 + beat) * self.beat_s


def build_arrangement(bpm: float, key: str, substyle: str, structure: list[dict[str, Any]], seed: int = 42,
                      include_vocals: bool = True) -> Arrangement:
    sections, cursor = [], 0
    for s in structure:
        bars = int(max(1, min(64, s.get("bars", 4))))
        sections.append(Section(name=s.get("name", s.get("type", "verse")), type=s.get("type", "verse"),
                                bars=bars, start_bar=cursor))
        cursor += bars
    if not sections:
        raise ValueError("Structure is empty")
    return Arrangement(bpm=float(bpm), key=key, substyle=substyle, sections=sections, seed=seed,
                       include_vocals=include_vocals, preset=SUBSTYLES[substyle])


# --------------------------------------------------------------------------- drum kit
class DrumKit:
    def __init__(self, rng: np.random.Generator, style: str) -> None:
        self.rng = rng
        hard = style in {"rage", "drill", "trap"}
        self.samples: dict[str, np.ndarray] = {
            "kick": self._kick(f_start=170 if hard else 140, length=0.45, drive=2.2 if hard else 1.4),
            "snare": self._snare(bright=style not in {"lofi", "boom_bap"}),
            "clap": self._clap(),
            "hat": self._hat(open_=False),
            "ohat": self._hat(open_=True),
            "rim": self._rim(),
        }

    def _noise(self, n: int) -> np.ndarray:
        return self.rng.normal(0, 1, n)

    def _kick(self, f_start: float, length: float, drive: float) -> np.ndarray:
        t = dsp.t_axis(length)
        f = 48 + (f_start - 48) * np.exp(-t * 38)
        body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7.5)
        click = dsp.highpass(self._noise(len(t)), 2000) * np.exp(-t * 500) * 0.35
        return dsp.normalize(dsp.saturate(body + click, drive))

    def _snare(self, bright: bool) -> np.ndarray:
        t = dsp.t_axis(0.32)
        tone = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 28) * 0.6 + np.sin(2 * np.pi * 340 * t) * np.exp(-t * 35) * 0.3
        noise = dsp.bandpass(self._noise(len(t)), 1800 if bright else 900, 10000 if bright else 6000) * np.exp(-t * 17)
        return dsp.normalize(tone + noise * 1.1)

    def _clap(self) -> np.ndarray:
        t = dsp.t_axis(0.35)
        n = dsp.bandpass(self._noise(len(t)), 900, 3200)
        env = np.zeros_like(t)
        for d in (0.0, 0.011, 0.023):
            env += np.where(t >= d, np.exp(-(t - d) * 220), 0)
        env += np.exp(-t * 13) * 0.45
        return dsp.normalize(n * env)

    def _hat(self, open_: bool) -> np.ndarray:
        t = dsp.t_axis(0.45 if open_ else 0.07)
        n = dsp.highpass(self._noise(len(t)), 7000, order=4)
        return dsp.normalize(n * np.exp(-t * (8 if open_ else 60)))

    def _rim(self) -> np.ndarray:
        t = dsp.t_axis(0.08)
        x = np.sin(2 * np.pi * 820 * t) * np.exp(-t * 70) + dsp.bandpass(self._noise(len(t)), 2000, 6000) * np.exp(-t * 120) * 0.4
        return dsp.normalize(x)


# --------------------------------------------------------------------------- patterns
def _hats_eighths(vel: float = 0.55) -> list[tuple[float, str, float]]:
    return [(b * 0.5, "hat", vel if b % 2 == 0 else vel * 0.75) for b in range(8)]


def _roll(start: float, end: float, div: float, vel: float) -> list[tuple[float, str, float]]:
    out, p = [], start
    while p < end - 1e-6:
        out.append((p, "hat", vel * (0.6 + 0.4 * (p - start) / max(1e-6, end - start))))
        p += div
    return out


def drum_bar(style: str, bar: int, sec: Section, local_bar: int, rng: np.random.Generator) -> list[tuple[float, str, float]]:
    ev: list[tuple[float, str, float]] = []
    t = sec.type
    last_of_section = local_bar == sec.bars - 1
    if style in {"trap", "rage", "cloud"}:
        hat_vel = {"trap": 0.5, "rage": 0.55, "cloud": 0.32}[style]
        if style == "rage":
            hats = [(i * 0.25, "hat", hat_vel * (1 if i % 2 == 0 else 0.6)) for i in range(16)]
        else:
            hats = _hats_eighths(hat_vel)
        if style != "cloud" and rng.random() < 0.55:
            cut = 3.0 if rng.random() < 0.5 else 3.5
            hats = [h for h in hats if h[0] < cut] + _roll(cut, 4.0, rng.choice([1 / 6, 0.25, 1 / 8]), hat_vel)
        ev += hats
        if t != "intro":
            ev += [(2.0, "snare", 0.9), (2.0, "clap", 0.7)]
            if t == "chorus":
                ev += [(1.5, "ohat", 0.3), (3.5, "ohat", 0.3)]
        if t in {"verse", "chorus"} or (t == "outro" and local_bar < sec.bars - 2):
            kicks = {
                "trap": [[0, 1.5, 2.75], [0, 0.75, 2.5, 3.25], [0, 2.5], [0, 0.75, 1.5, 3.0]],
                "rage": [[0, 0.5, 1.5, 2.75, 3.25], [0, 0.75, 1.5, 2.5, 3.5]],
                "cloud": [[0, 2.75], [0, 1.5]],
            }[style]
            ev += [(k, "kick", 1.0) for k in kicks[local_bar % len(kicks)]]
    elif style == "drill":
        hats = []
        for b in range(4):
            hats += [(b, "hat", 0.5), (b + 0.5, "hat", 0.35), (b + 5 / 6, "hat", 0.45)]
        if rng.random() < 0.4:
            hats = [h for h in hats if h[0] < 3] + _roll(3.0, 4.0, 1 / 6, 0.5)
        ev += hats
        if t != "intro":
            ev += [(2.0, "snare", 0.95)] + ([(3.75, "snare", 0.6)] if local_bar % 2 else [(1.0, "rim", 0.4)])
        if t in {"verse", "chorus"}:
            ev += [(k, "kick", 1.0) for k in ([0, 1.5] if local_bar % 2 == 0 else [0.5, 2.75, 3.25])]
    else:  # boom_bap, lofi, gfunk
        soft = style == "lofi"
        if style == "gfunk":
            ev += [(i * 0.25, "hat", (0.45 if i % 2 == 0 else 0.25)) for i in range(16)]
            ev += [(3.5, "ohat", 0.3)]
        else:
            ev += _hats_eighths(0.35 if soft else 0.5)
        if t != "intro":
            ev += [(1.0, "snare", 0.75 if soft else 0.95), (3.0, "snare", 0.75 if soft else 0.95)]
            if style == "gfunk":
                ev += [(1.0, "clap", 0.6), (3.0, "clap", 0.6)]
            if soft and rng.random() < 0.4:
                ev.append((3.75, "snare", 0.25))
            kicks = [[0, 0.75, 2.5], [0, 2.25, 2.5]] if style != "gfunk" else [[0, 0.75, 2.5, 2.75], [0, 1.5, 2.5]]
            ev += [(k, "kick", 0.9 if soft else 1.0) for k in kicks[local_bar % 2]]
        if last_of_section and t != "outro" and style == "boom_bap":
            ev.append((3.5, "rim", 0.5))
    return ev


def swing_pos(pos: float, swing: float) -> float:
    frac = pos % 1.0
    if abs(frac - 0.5) < 1e-6:
        return pos + swing * 0.33
    if abs(frac - 0.25) < 1e-6 or abs(frac - 0.75) < 1e-6:
        return pos + swing * 0.165
    return pos


# --------------------------------------------------------------------------- engine
class TestSynthEngine:
    def __init__(self, arr: Arrangement, progress: ProgressFn | None = None) -> None:
        self.arr = arr
        self.p = arr.preset
        self.rng = np.random.default_rng(arr.seed)
        self.progress = progress or (lambda f, m: None)
        self.n = int((arr.total_bars * arr.bar_s + 2.5) * SR)
        self.kit = DrumKit(self.rng, self.p["drums"])
        self.kick_times: list[tuple[int, float]] = []  # (bar, beat)
        self.motifs = self._motif()

    # -- helpers
    def chord_degree(self, bar: int) -> int:
        prog, bpc = self.p["progression"], self.p["bars_per_chord"]
        return prog[(bar // bpc) % len(prog)]

    def _local_bar(self, bar: int, sec: Section) -> int:
        return bar - sec.start_bar

    # -- stems
    def render_drums(self) -> np.ndarray:
        arr, style = self.arr, self.p["drums"]
        buses = {k: np.zeros(self.n) for k in self.kit.samples}
        for bar in range(arr.total_bars):
            sec = arr.section_at(bar)
            for beat, inst, vel in drum_bar(style, bar, sec, self._local_bar(bar, sec), self.rng):
                beat = swing_pos(beat, self.p["swing"])
                if inst == "kick":
                    self.kick_times.append((bar, beat))
                human = self.rng.normal(0, 0.003) if style in {"boom_bap", "lofi"} else 0.0
                dsp.place(buses[inst], self.kit.samples[inst], arr.beat_time(bar, beat) + human, vel)
        pans = {"kick": 0.0, "snare": 0.0, "clap": -0.08, "hat": 0.25, "ohat": -0.3, "rim": 0.35}
        gains = {"kick": 1.0, "snare": 0.75, "clap": 0.55, "hat": 0.35, "ohat": 0.25, "rim": 0.4}
        out = sum(dsp.pan_stereo(buses[k] * gains[k], pans[k]) for k in buses)
        snare_bus = dsp.to_stereo(buses["snare"] * 0.75 + buses["clap"] * 0.55)
        if style in {"cloud", "lofi", "drill"}:
            out = out + (dsp.reverb(snare_bus, 2.6 if style == "cloud" else 1.4, mix=0.6) - snare_bus) * 0.6
        if style == "lofi":
            out = dsp.saturate(dsp.lowpass(out, 5500), 1.6)
        if style == "rage":
            out = dsp.saturate(out, 1.8)
        return dsp.normalize(out, 0.7)

    def _bass_notes(self) -> list[tuple[float, float, int, bool]]:
        """(start_s, dur_s, midi, glide)"""
        arr, style = self.arr, self.p["bass"]
        notes = []
        kicks = sorted(self.kick_times)
        times = [arr.beat_time(b, bt) for b, bt in kicks]
        for i, (bar, beat) in enumerate(kicks):
            start = times[i]
            nxt = times[i + 1] if i + 1 < len(times) else start + 2 * arr.beat_s
            max_len = {"808": 2.0, "808_glide": 2.0, "808_distorted": 1.5}.get(style, 0.85) * arr.beat_s
            dur = min(nxt - start, max_len)
            root = scale_midi(arr.key, self.chord_degree(bar), octave=1)
            while root < 28:
                root += 12
            while root > 41:
                root -= 12
            glide = False
            if style == "808_glide" and self.rng.random() < 0.35:
                root += self.rng.choice([12, 7, -5])
                glide = True
            if style == "funk_bass" and beat % 1 != 0:
                root += self.rng.choice([12, 7, 0])
            notes.append((start, dur, int(root), glide))
        return notes

    def render_bass(self) -> np.ndarray:
        style = self.p["bass"]
        f = np.zeros(self.n)
        amp = np.zeros(self.n)
        prev_f = None
        for start, dur, midi, glide in self._bass_notes():
            i0, i1 = int(start * SR), min(self.n, int((start + dur) * SR))
            if i1 <= i0:
                continue
            target = midi_to_hz(midi)
            seg = np.full(i1 - i0, target)
            if glide and prev_f:
                g = min(len(seg), int(0.09 * SR))
                seg[:g] = prev_f * (target / prev_f) ** np.linspace(0, 1, g)
            f[i0:i1] = seg
            n = i1 - i0
            if style.startswith("808"):
                env = dsp.adsr(n, 0.004, 0.25, 0.75, min(0.06, dur / 3))
            else:
                env = dsp.adsr(n, 0.006, 0.12, 0.55, min(0.05, dur / 3))
            amp[i0:i1] = np.maximum(amp[i0:i1], env)
            prev_f = target
        f[f == 0] = 50.0
        phase = np.cumsum(f) / SR
        if style.startswith("808"):
            x = np.sin(2 * np.pi * phase) + 0.15 * np.sin(4 * np.pi * phase)
            x = dsp.saturate(x * amp, 6.0 if style == "808_distorted" else 2.2)
        elif style == "funk_bass":
            x = dsp.additive(phase, dsp.saw_amps(8, 1.3), 200) * amp
            x = dsp.lowpass(x, 1400)
        else:
            x = (np.sin(2 * np.pi * phase) + 0.3 * np.sin(4 * np.pi * phase) + 0.12 * np.sin(6 * np.pi * phase)) * amp
            x = dsp.lowpass(x, 900)
        return dsp.normalize(dsp.to_stereo(x), 0.7)

    # -- melodic instruments
    def _note(self, inst: str, midi: int, dur: float, vel: float) -> np.ndarray:
        f = midi_to_hz(midi)
        t = dsp.t_axis(dur + (0.25 if inst in {"pluck", "piano", "dark_piano", "rhodes", "bell"} else 0.05))
        phase = f * t
        if inst == "pluck":
            x = dsp.additive(phase, dsp.saw_amps(10), f, [4 + 1.4 * k for k in range(10)], t)
        elif inst in {"piano", "dark_piano"}:
            amps = [1, 0.55, 0.32, 0.2, 0.12, 0.08, 0.05]
            x = dsp.additive(phase, amps, f, [1.6 + 0.9 * k for k in range(7)], t)
            x += dsp.highpass(self.rng.normal(0, 1, len(t)), 3000) * np.exp(-t * 200) * 0.05
        elif inst == "rhodes":
            x = np.sin(2 * np.pi * phase) * np.exp(-t * 1.2) + 0.28 * np.sin(4 * np.pi * phase) * np.exp(-t * 3)
            x += 0.06 * np.sin(2 * np.pi * phase * 7.02) * np.exp(-t * 25)
            x *= 1 + 0.25 * np.sin(2 * np.pi * 4.5 * t)
        elif inst == "bell":
            x = np.sin(2 * np.pi * phase) * np.exp(-t * 2.5) + 0.4 * np.sin(2 * np.pi * phase * 2.76) * np.exp(-t * 4)
            x += 0.2 * np.sin(2 * np.pi * phase * 5.4) * np.exp(-t * 7)
        elif inst == "supersaw":
            x = np.zeros_like(t)
            for det in (-0.19, -0.08, 0.0, 0.07, 0.17):
                x += dsp.additive(phase * 2 ** (det / 12), dsp.saw_amps(18), f * 1.02)
            x = x / 4 * dsp.adsr(len(t), 0.005, 0.15, 0.7, 0.05)
        elif inst in {"pad", "dream_pad"}:
            x = np.zeros_like(t)
            for det in (-0.12, 0.0, 0.11):
                x += dsp.additive(phase * 2 ** (det / 12), dsp.saw_amps(6, 1.6), f * 1.01)
            x = x / 3 * dsp.adsr(len(t), min(0.4, dur / 3), 0.3, 0.8, min(0.5, dur / 3))
        else:
            x = np.sin(2 * np.pi * phase) * dsp.adsr(len(t), 0.01, 0.1, 0.7, 0.05)
        return x * vel

    def _whine_line(self, notes: list[tuple[float, float, int]]) -> np.ndarray:
        """Continuous portamento lead (G-Funk) rendered as one phase curve."""
        f = np.zeros(self.n)
        amp = np.zeros(self.n)
        prev = None
        for start, dur, midi in notes:
            i0, i1 = int(start * SR), min(self.n, int((start + dur) * SR))
            if i1 <= i0:
                continue
            target = midi_to_hz(midi)
            seg = np.full(i1 - i0, target)
            if prev:
                g = min(len(seg), int(0.12 * SR))
                seg[:g] = prev * (target / prev) ** np.linspace(0, 1, g)
            f[i0:i1] = seg
            amp[i0:i1] = dsp.adsr(i1 - i0, 0.03, 0.1, 0.8, 0.08)
            prev = target
        f[f == 0] = 440
        t = np.arange(self.n) / SR
        f = f * 2 ** (0.25 * np.sin(2 * np.pi * 5.5 * t) / 12)
        phase = np.cumsum(f) / SR
        x = (np.sin(2 * np.pi * phase) + 0.18 * np.sin(6 * np.pi * phase)) * amp
        return x

    def render_melody(self) -> np.ndarray:
        arr, lead = self.arr, self.p["lead"]
        main = np.zeros(self.n)
        pad = np.zeros(self.n)
        hook = np.zeros(self.n)
        whine_notes: list[tuple[float, float, int]] = []
        beat = arr.beat_s
        motif = self.motifs
        for bar in range(arr.total_bars):
            sec = arr.section_at(bar)
            local = self._local_bar(bar, sec)
            deg = self.chord_degree(bar)
            size = 4 if lead in {"rhodes", "dream_pad"} else 3
            octave = 3 if lead == "dark_piano" else 4
            notes = chord(arr.key, deg, octave, size)
            t0 = arr.beat_time(bar, 0)
            sw = self.p["swing"]
            intensity = {"intro": 0.6, "verse": 0.85, "chorus": 1.0, "bridge": 0.8, "outro": 0.6}.get(sec.type, 0.85)
            if lead in {"pluck", "dark_piano", "supersaw"}:
                rate = 0.5 if lead != "dark_piano" else 0.75
                if sec.type == "chorus" and lead != "dark_piano":
                    rate = 0.25
                if lead == "supersaw" and sec.type != "chorus":
                    for p in (0, 1.5, 3.0):
                        for m in notes:
                            dsp.place(main, self._note("supersaw", m, beat * 0.4, 0.22 * intensity), t0 + p * beat)
                else:
                    seq = notes + [notes[0] + 12] + notes[1:][::-1]
                    i, p = 0, 0.0
                    while p < 4 - 1e-6:
                        m = seq[i % len(seq)]
                        dsp.place(main, self._note(lead, m, beat * rate * 1.6, 0.4 * intensity), t0 + p * beat)
                        i += 1
                        p += rate
                if lead in {"pluck", "dark_piano"} and (local % self.p["bars_per_chord"] == 0):
                    dur = self.p["bars_per_chord"] * arr.bar_s
                    for m in chord(arr.key, deg, 3, 3):
                        dsp.place(pad, self._note("pad", m, dur, 0.13), t0)
            elif lead == "piano":
                for p in (0.0, 1.5, 2.5):
                    for m in notes:
                        dsp.place(main, self._note("piano", m, beat * 0.9, 0.3 * intensity), t0 + swing_pos(p, sw) * beat)
            elif lead == "rhodes":
                for j, m in enumerate(notes):
                    dsp.place(main, self._note("rhodes", m, arr.bar_s * 0.95, 0.25), t0 + j * 0.018)
            elif lead == "whine":
                for p in (1.0, 3.0):
                    for m in notes:
                        dsp.place(main, self._note("piano", m, beat * 0.5, 0.18), t0 + p * beat)
                if sec.type in {"chorus", "intro"}:
                    for (mp, md, mdeg) in motif[local % 2]:
                        whine_notes.append((t0 + mp * beat, md * beat, scale_midi(arr.key, deg + mdeg, 5)))
            elif lead == "dream_pad":
                if local % self.p["bars_per_chord"] == 0:
                    dur = self.p["bars_per_chord"] * arr.bar_s
                    for m in notes:
                        dsp.place(pad, self._note("dream_pad", m, dur, 0.2), t0)
                for p in (0.0, 1.5, 3.0):
                    m = notes[int(self.rng.integers(0, len(notes)))] + 12
                    dsp.place(main, self._note("bell", m, beat, 0.22), t0 + p * beat)
            if sec.type == "chorus" and lead in {"pluck", "dark_piano", "supersaw"}:
                for (mp, md, mdeg) in motif[local % 2]:
                    inst = "bell" if lead == "dark_piano" else lead
                    m = scale_midi(arr.key, deg + mdeg, 5)
                    dsp.place(hook, self._note(inst, m, md * beat, 0.3), t0 + mp * beat)
        if whine_notes:
            hook += self._whine_line(whine_notes) * 0.35
        main_st = dsp.pan_stereo(main, 0.12)
        hook_st = dsp.pan_stereo(hook, -0.15)
        pad_st = dsp.to_stereo(pad)
        pad_st[:, 1] = np.roll(pad_st[:, 1], int(0.012 * SR))
        mix = main_st + hook_st + pad_st
        if lead in {"pluck", "supersaw", "dark_piano"}:
            mix = dsp.delay(mix, beat * 0.75, 0.4, 0.28)
        verb = {"dream_pad": (3.5, 0.5), "rhodes": (1.6, 0.25), "pluck": (2.2, 0.3), "dark_piano": (2.8, 0.35)}
        dec, wet = verb.get(lead, (1.5, 0.2))
        mix = dsp.reverb(mix, dec, wet)
        if lead == "rhodes":
            mix = dsp.saturate(dsp.lowpass(mix, 4500), 1.4)
            crackle = np.zeros(self.n)
            idx = self.rng.integers(0, self.n, size=int(self.n / SR * 18))
            crackle[idx] = self.rng.uniform(-0.3, 0.3, len(idx))
            mix = mix + dsp.to_stereo(dsp.bandpass(crackle, 800, 6000) + self.rng.normal(0, 0.004, self.n))
        return dsp.normalize(mix, 0.6)

    def _motif(self) -> list[list[tuple[float, float, int]]]:
        """Two one-bar hook motifs: (beat_pos, dur_beats, scale_degree_offset)."""
        out = []
        for _ in range(2):
            pos, notes, deg = 0.0, [], int(self.rng.choice([0, 2, 4]))
            while pos < 4 - 1e-6:
                dur = float(self.rng.choice([0.5, 0.5, 1.0, 0.75, 0.25]))
                if self.rng.random() < 0.8:
                    notes.append((pos, dur, deg))
                deg = int(np.clip(deg + self.rng.choice([-2, -1, 1, 2, 0]), -2, 7))
                pos += dur
            out.append(notes)
        return out

    # -- vocals
    VOWELS = {
        "a": [(800, 1.0), (1150, 0.5), (2900, 0.25)],
        "e": [(400, 1.0), (1600, 0.45), (2700, 0.25)],
        "i": [(300, 1.0), (2200, 0.35), (3000, 0.2)],
        "o": [(450, 1.0), (800, 0.6), (2830, 0.15)],
        "u": [(330, 1.0), (700, 0.4), (2500, 0.1)],
    }

    def _syllable(self, f0: float, dur: float, vowel: str, vel: float, glide: float = 0.0) -> np.ndarray:
        t = dsp.t_axis(dur)
        f = f0 * 2 ** ((glide * t / max(dur, 1e-3)) / 12) * (1 + 0.006 * np.sin(2 * np.pi * 5.2 * t))
        phase = np.cumsum(f) / SR
        src = 2 * (phase % 1.0) - 1.0
        src += self.rng.normal(0, 0.05, len(t))
        x = np.zeros_like(t)
        for fc, g in self.VOWELS[vowel]:
            bw = max(60, fc * 0.12)
            x += dsp.bandpass(src, fc - bw, fc + bw) * g
        x *= dsp.adsr(len(t), 0.012, 0.05, 0.75, min(0.04, dur / 3))
        if self.rng.random() < 0.6:  # consonant burst
            c = int(0.025 * SR)
            x[:c] += dsp.highpass(self.rng.normal(0, 1, min(c, len(x))), 3500)[: len(x[:c])] * 0.25
        return x * vel

    def render_vocals(self) -> np.ndarray:
        arr = self.arr
        lead = np.zeros(self.n)
        adlib = np.zeros(self.n)
        beat = arr.beat_s
        style = self.p["drums"]
        base_f = midi_to_hz(scale_midi(arr.key, 0, 2) + 12)
        while base_f < 100:
            base_f *= 2
        grid = 1 / 3 if style == "drill" else 0.25
        vowels = list(self.VOWELS)
        adlibs_on = style in {"trap", "rage", "drill", "cloud"}
        hook_motifs = self.motifs
        for bar in range(arr.total_bars):
            sec = arr.section_at(bar)
            local = self._local_bar(bar, sec)
            t0 = arr.beat_time(bar, 0)
            deg = self.chord_degree(bar)
            if sec.type == "verse":
                p = 0.0 if local % 4 else grid
                phrase_pos = 0
                while p < 3.5:
                    if self.rng.random() < 0.78:
                        accent = 1.0 if abs(p % 1) < 1e-6 else 0.75
                        decl = 1 - 0.04 * phrase_pos
                        f0 = base_f * decl * 2 ** (self.rng.normal(0, 0.6) / 12)
                        dsp.place(lead, self._syllable(f0, grid * beat * 0.92, str(self.rng.choice(vowels)), 0.5 * accent), t0 + p * beat)
                        phrase_pos += 1
                    p += grid
            elif sec.type == "chorus":
                for (mp, md, mdeg) in hook_motifs[local % 2]:
                    f0 = midi_to_hz(scale_midi(arr.key, deg + mdeg, 3))
                    dsp.place(lead, self._syllable(f0, md * beat * 0.95, str(self.rng.choice(["a", "o", "e"])), 0.55), t0 + mp * beat)
            if adlibs_on and sec.type in {"verse", "chorus"} and local % 2 == 1:
                f0 = base_f * 2
                dsp.place(adlib, self._syllable(f0, beat * 0.45, "e", 0.35, glide=-5), t0 + 3.5 * beat)
        st = dsp.pan_stereo(dsp.highpass(lead, 120), 0.0) + dsp.pan_stereo(adlib, 0.55) + dsp.pan_stereo(adlib, -0.55) * 0.5
        st = dsp.delay(st, beat * 0.5, 0.3, 0.15)
        st = dsp.reverb(st, 1.2, 0.18)
        return dsp.normalize(st, 0.6)

    # -- full render
    def render(self) -> dict[str, np.ndarray]:
        stems: dict[str, np.ndarray] = {}
        self.progress(0.05, "drums: sequencing kick, snare, hats")
        stems["drums"] = self.render_drums()
        self.progress(0.3, "bass: shaping 808")
        stems["bass"] = self.render_bass()
        self.progress(0.5, "melody: voicing chords & hooks")
        stems["melody"] = self.render_melody()
        if self.arr.include_vocals:
            self.progress(0.75, "vocals: formant synthesis guide vocal")
            stems["vocals"] = self.render_vocals()
        self.progress(0.95, "mastering stems")
        return {k: self._level(k, v).astype(np.float32) for k, v in stems.items()}

    RMS_TARGET = {"drums": 0.16, "bass": 0.2, "melody": 0.1, "vocals": 0.075}

    def _level(self, stem: str, x: np.ndarray) -> np.ndarray:
        rms = float(np.sqrt(np.mean(x ** 2))) if x.size else 0.0
        if rms < 1e-6:
            return x
        x = x * (self.RMS_TARGET.get(stem, 0.1) / rms)
        peak = float(np.max(np.abs(x)))
        return dsp.normalize(x, 0.89) if peak > 0.89 else x
