from __future__ import annotations

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_ALIASES = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}

SCALES: dict[str, list[int]] = {
    "Minor": [0, 2, 3, 5, 7, 8, 10],
    "Major": [0, 2, 4, 5, 7, 9, 11],
    "Harmonic Minor": [0, 2, 3, 5, 7, 8, 11],
    "Phrygian": [0, 1, 3, 5, 7, 8, 10],
    "Dorian": [0, 2, 3, 5, 7, 9, 10],
}


def all_keys() -> list[str]:
    return [f"{n} {s}" for s in SCALES for n in NOTE_NAMES]


def parse_key(key: str) -> tuple[int, str]:
    """'F# Minor' -> (6, 'Minor')."""
    parts = key.strip().split(" ", 1)
    root = FLAT_ALIASES.get(parts[0], parts[0])
    mode = parts[1] if len(parts) > 1 else "Minor"
    if root not in NOTE_NAMES:
        raise ValueError(f"Unknown key root: {parts[0]}")
    if mode not in SCALES:
        raise ValueError(f"Unknown scale: {mode}")
    return NOTE_NAMES.index(root), mode


def scale_midi(key: str, degree: int, octave: int = 4) -> int:
    """MIDI note of a (possibly negative / >6) scale degree."""
    root, mode = parse_key(key)
    steps = SCALES[mode]
    o, d = divmod(degree, len(steps))
    return 12 * (octave + 1 + o) + root + steps[d]


def chord(key: str, degree: int, octave: int = 4, size: int = 3) -> list[int]:
    return [scale_midi(key, degree + 2 * i, octave) for i in range(size)]


def midi_to_hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)
