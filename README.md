# Morpheus Studio

[Italiano](README.it.md)

AI-powered local DAW for Rap, Trap and Hip-Hop production. FastAPI backend + React/Tailwind frontend, built around a **Neuromorphic Memory Manager** designed to fit large generative models on a single RTX-class GPU (16 GB VRAM) — and, optionally, a **RunPod Serverless** backend that runs the same engines on cloud GPUs.

## What it does

- **Full-song generation** with real engines: **YuE2**, **MiniMax-Music3**, **ACE-Step**, **MusicGen** — lyrics, style prompts, BPM/key, seeds, per-section control
- **AI Lyricist** — 100% local via Ollama (`llama3.1:8b` by default): whole songs or single sections, syllable targets per subgenre, rhyme schemes, ad-libs
- **Multitrack studio** — procedural test stems for 7 subgenres, stem separation with **Demucs**, timeline editor, mixer with gain/pan/analyser, WAV 24-bit / MP3 export
- **Two execution backends** — *local* (per-engine venvs under `engines/`, GPU managed by the memory manager) or *cloud* (RunPod Serverless endpoint, selectable per project in the Production panel)

## Install (Windows)

Requirements: recent NVIDIA driver, **Python 3.12** (3.10–3.13 work), **Node.js 20+**.

```bat
install.bat     :: venv, PyTorch CUDA 12.x (cu126), dependencies, frontend build
start.bat       :: starts the studio on http://127.0.0.1:8000
dev.bat         :: dev mode (uvicorn --reload + Vite on :5173)
```

For a different CUDA channel: `set MORPHEUS_CUDA=cu128` before `install.bat`.
Each AI engine is installed into its own venv by `install_engines.bat` (YuE2, MiniMax, ACE-Step, MusicGen, Demucs) — they have mutually incompatible dependency pins, so isolation is intentional.

## RunPod cloud execution

`handler.py` + `Dockerfile` (repo root) build a RunPod Serverless worker image. The worker bootstrap (`bootstrap.py`) fetches the latest `handler.py` from this repo at every cold start, so handler fixes ship with a plain `git push` — private forks need a `HANDLER_TOKEN` env var (read-only PAT) on the endpoint.

- Engine weights live on a **network volume** mounted at `/runpod-volume` (HF cache layout), hydrated once with `{"input": {"download": "yue"|"minimax"|...}}`
- MiniMax runs in an isolated interpreter (`/opt/venvs/minimax`, diffusers stack) since its pins conflict with the main transformers 4.x env
- Audio comes back inline as base64 (FLAC ≤ 8 MB, OGG fallback via ffmpeg), or via an S3 bucket if `BUCKET_*` env vars are set
- The studio client polls `/status`, decodes `audio_b64`/`audio_url`, and reports live generation stages

## Architecture

```
backend/app
├── core/memory_manager.py   Neuromorphic Memory Manager (lazy load → compute → unload → purge)
├── core/nodes.py            Registered neural nodes (Test Synth, Tensor Probe, Lyricist, MusicGen, ACE-Step, Demucs)
├── core/telemetry.py        VRAM/GPU via NVML, RAM/CPU via psutil, torch allocator
├── core/events.py, jobs.py  Event bus + async jobs → WebSocket /ws
├── engines/                 Production pipeline, engine nodes, vocal chain, RunPod client
├── music/                   Subgenre presets, music theory, DSP engine for test stems
├── services/                Projects, mixdown, WAV 24-bit / MP3 320 kbps export
└── api/                     REST routes
backend/workers/             Per-engine local workers (yue, minimax, acestep)
frontend/src
├── store/useStudio.ts       Zustand state + live WebSocket
├── lib/audioEngine.ts       Web Audio multitrack engine (gain → pan → analyser → master → limiter)
└── components/              Header + telemetry, style panel, Wavesurfer timeline, mixer, lyric editor, nodes
```

### Neuromorphic Memory Manager

- No model stays resident in VRAM. Every action calls `memory.activate(node)`, which:
  1. takes a global GPU lock (one active node at a time),
  2. loads the model on the chosen device (CUDA if VRAM is free, else CPU) at the configured precision (`fp16`/`bf16`/`fp8`/`int8`/`int4`),
  3. runs the computation,
  4. unloads, then `gc.collect()`, `torch.cuda.synchronize()`, `torch.cuda.empty_cache()`, `torch.cuda.ipc_collect()`,
  5. returns to *dormant*.
- At boot: TF32 on, cuDNN benchmark on, per-process VRAM ceiling (`MORPHEUS_VRAM_CEILING`, default 0.92).
- Lifecycle events (loading / active / releasing / dormant) and 0.5 s telemetry stream to the UI over WebSocket.

## AI Lyricist (Ollama, 100% local)

Requires [Ollama](https://ollama.com) running and the model pulled (`ollama pull llama3.1:8b`, or the *Download* button in the UI).

- Follows the same Memory Manager lifecycle: model warm-up → streaming generation → `keep_alive=0` → purge → *dormant*.
- Generates a whole song or a single section (*Regenerate*), with per-subgenre syllable targets, end/internal rhymes, ad-libs and a `FLOW:` interpretation line.
- UI picks model (any installed Ollama model), theme, language (IT/EN) and creativity.
- Env vars: `OLLAMA_HOST` (default `http://127.0.0.1:11434`), `MORPHEUS_LYRICIST_MODEL`, `MORPHEUS_LYRICIST_CTX`.

## License

**Apache 2.0 + Commons Clause** — see [LICENSE](LICENSE). You may freely use Morpheus Studio, including commercially exploiting the music it produces; you may not sell Morpheus Studio itself or offer it as a paid product/service.

## Status

- [x] **Step 1**: backend architecture, memory manager, full UI, procedural test stems for 7 subgenres, mixer, export
- [x] **Step 2**: local AI Lyricist via Ollama (default `llama3.1:8b`, GGUF Q4_K_M)
- [x] **Step 3**: real engines — MusicGen, ACE-Step, YuE2, MiniMax-Music3, Demucs stem separation; RunPod Serverless cloud backend
- [ ] **Step 4**: polish — quality gates, finer per-section mixing, more subgenres
