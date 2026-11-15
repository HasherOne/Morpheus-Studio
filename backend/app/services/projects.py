from __future__ import annotations

import json
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

from ..config import PROJECTS_DIR, SAMPLE_RATE

STEM_META = {
    "drums": {"name": "Drums", "color": "#f472b6"},
    "bass": {"name": "Bass / 808", "color": "#a855f7"},
    "melody": {"name": "Melody", "color": "#22d3ee"},
    "vocals": {"name": "Vocals", "color": "#facc15"},
    "mix": {"name": "Full Mix", "color": "#8b5cf6"},
}


def _dir(pid: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{12}", pid):
        raise ValueError("Invalid project id")
    return PROJECTS_DIR / pid


def _manifest_path(pid: str) -> Path:
    return _dir(pid) / "project.json"


def load(pid: str) -> dict[str, Any]:
    p = _manifest_path(pid)
    if not p.exists():
        raise FileNotFoundError(pid)
    return json.loads(p.read_text(encoding="utf-8"))


def save(project: dict[str, Any]) -> dict[str, Any]:
    project["updated"] = time.time()
    d = _dir(project["id"])
    d.mkdir(parents=True, exist_ok=True)
    _manifest_path(project["id"]).write_text(json.dumps(project, indent=2, ensure_ascii=False), encoding="utf-8")
    return project


def create(name: str, settings: dict[str, Any]) -> dict[str, Any]:
    pid = uuid.uuid4().hex[:12]
    (PROJECTS_DIR / pid / "audio").mkdir(parents=True, exist_ok=True)
    return save({
        "id": pid,
        "name": name,
        "created": time.time(),
        "settings": settings,
        "lyrics": {"sections": []},
        "tracks": [],
        "renders": [],
    })


def list_all() -> list[dict[str, Any]]:
    out = []
    for p in sorted(PROJECTS_DIR.glob("*/project.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            out.append({k: data.get(k) for k in ("id", "name", "created", "updated", "settings")})
        except Exception:
            continue
    return out


def delete(pid: str) -> None:
    shutil.rmtree(_dir(pid), ignore_errors=True)


def render_dir(pid: str, name: str) -> Path:
    """Scratch folder for raw engine output (kept next to the project's audio)."""
    if not re.fullmatch(r"[\w\-]+", name):
        raise ValueError("Invalid render name")
    path = _dir(pid) / "renders" / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def audio_path(pid: str, filename: str) -> Path:
    if not re.fullmatch(r"[\w\-]+\.(wav|mp3|flac|ogg)", filename):
        raise ValueError("Invalid file name")
    return _dir(pid) / "audio" / filename


def media_url(pid: str, filename: str) -> str:
    return f"/media/projects/{pid}/audio/{filename}"


def write_stems(project: dict[str, Any], stems: dict[str, np.ndarray], source: str, take: str) -> list[dict[str, Any]]:
    """Write stems as 24-bit WAV and replace the project's track list."""
    pid = project["id"]
    tracks = []
    for key, audio in stems.items():
        fname = f"{take}_{key}.wav"
        sf.write(audio_path(pid, fname), audio, SAMPLE_RATE, subtype="PCM_24")
        meta = STEM_META.get(key, {"name": key.title(), "color": "#94a3b8"})
        tracks.append({
            "id": f"{take}_{key}",
            "stem": key,
            "name": meta["name"],
            "color": meta["color"],
            "file": fname,
            "url": media_url(pid, fname) + f"?v={int(time.time())}",
            "duration": round(len(audio) / SAMPLE_RATE, 3),
            "source": source,
            "mixer": {"volume": 0.8, "pan": 0.0, "mute": False, "solo": False},
        })
    project["tracks"] = tracks
    return tracks


def add_imported_track(project: dict[str, Any], src: Path, original_name: str) -> dict[str, Any]:
    data, sr = sf.read(src, always_2d=True, dtype="float32")
    if sr != SAMPLE_RATE:
        from scipy.signal import resample_poly
        from math import gcd

        g = gcd(sr, SAMPLE_RATE)
        data = resample_poly(data, SAMPLE_RATE // g, sr // g, axis=0).astype("float32")
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    data = data[:, :2]
    tid = f"imp{uuid.uuid4().hex[:6]}"
    fname = f"{tid}.wav"
    sf.write(audio_path(project["id"], fname), data, SAMPLE_RATE, subtype="PCM_24")
    track = {
        "id": tid,
        "stem": "import",
        "name": Path(original_name).stem[:28] or "Audio",
        "color": "#34d399",
        "file": fname,
        "url": media_url(project["id"], fname),
        "duration": round(len(data) / SAMPLE_RATE, 3),
        "source": "import",
        "mixer": {"volume": 0.8, "pan": 0.0, "mute": False, "solo": False},
    }
    project["tracks"].append(track)
    return track
