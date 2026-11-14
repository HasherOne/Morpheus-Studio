from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = Path(os.environ.get("MORPHEUS_DATA_DIR", BACKEND_DIR / "data"))
PROJECTS_DIR = DATA_DIR / "projects"
MODELS_DIR = Path(os.environ.get("MORPHEUS_MODELS_DIR", DATA_DIR / "models"))
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

SAMPLE_RATE = 44100
TELEMETRY_INTERVAL_S = float(os.environ.get("MORPHEUS_TELEMETRY_INTERVAL", "0.5"))

# Hard ceiling of VRAM a single neural node may claim (fraction of the card).
VRAM_CEILING_FRACTION = float(os.environ.get("MORPHEUS_VRAM_CEILING", "0.92"))

for _d in (DATA_DIR, PROJECTS_DIR, MODELS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# AI Lyricist (Step 2): local LLM served by Ollama.
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
if not OLLAMA_HOST.startswith("http"):
    OLLAMA_HOST = f"http://{OLLAMA_HOST}"
LYRICIST_MODEL = os.environ.get("MORPHEUS_LYRICIST_MODEL", "llama3.1:8b")
LYRICIST_NUM_CTX = int(os.environ.get("MORPHEUS_LYRICIST_CTX", "4096"))
