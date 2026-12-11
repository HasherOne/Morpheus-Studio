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

# Keep every downloaded weight (HF hub + torch hub/Demucs) inside the studio folder.
os.environ.setdefault("HF_HOME", str(MODELS_DIR / "hf"))
os.environ.setdefault("TORCH_HOME", str(MODELS_DIR / "torch"))

# AI Lyricist (Step 2): local LLM served by Ollama.
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
if not OLLAMA_HOST.startswith("http"):
    OLLAMA_HOST = f"http://{OLLAMA_HOST}"
LYRICIST_MODEL = os.environ.get("MORPHEUS_LYRICIST_MODEL", "llama3.1:8b")
LYRICIST_NUM_CTX = int(os.environ.get("MORPHEUS_LYRICIST_CTX", "4096"))

# Audio engines (Step 3).
# Peak VRAM budget for any single audio node (user requirement: < 14 GB on a 16 GB card).
VRAM_PEAK_GB = float(os.environ.get("MORPHEUS_VRAM_PEAK_GB", "14"))
ENGINES_DIR = Path(os.environ.get("MORPHEUS_ENGINES_DIR", ROOT_DIR / "engines"))
WORKERS_DIR = BACKEND_DIR / "workers"
MUSICGEN_MODEL = os.environ.get("MORPHEUS_MUSICGEN_MODEL", "facebook/musicgen-stereo-large")
MUSICGEN_MAX_S = float(os.environ.get("MORPHEUS_MUSICGEN_MAX_S", "120"))
DEMUCS_MODEL = os.environ.get("MORPHEUS_DEMUCS_MODEL", "htdemucs_ft")
ACESTEP_DIT = os.environ.get("MORPHEUS_ACESTEP_DIT", "acestep-v15-base")
ACESTEP_LM = os.environ.get("MORPHEUS_ACESTEP_LM", "acestep-5Hz-lm-1.7B")
ACESTEP_LM_BACKEND = os.environ.get("MORPHEUS_ACESTEP_LM_BACKEND", "pt")
YUE_MODEL = os.environ.get("MORPHEUS_YUE_MODEL", "m-a-p/YuE2-3B")
YUE_QUANT = os.environ.get("MORPHEUS_YUE_QUANT", "fp8")
MINIMAX_DIR = Path(os.environ.get("MORPHEUS_MINIMAX_DIR", ENGINES_DIR / "minimax" / "model_fp8"))
MINIMAX_MODEL = os.environ.get("MORPHEUS_MINIMAX_MODEL", "MiniMaxAI/MiniMax-Music3 (FP8 locale)")

# Cloud execution (optional): RunPod Serverless endpoint running the
# full-precision worker in deploy/. Empty = feature not configured; the
# credentials typed in the Production panel take precedence over these.
RUNPOD_ENDPOINT_URL = os.environ.get("RUNPOD_ENDPOINT_URL", "").strip()
RUNPOD_API_KEY = os.environ.get("RUNPOD_API_KEY", "").strip()
RUNPOD_TIMEOUT_S = float(os.environ.get("RUNPOD_TIMEOUT_S", "2400"))
RUNPOD_POLL_S = float(os.environ.get("RUNPOD_POLL_S", "5"))
