# Morpheus Studio

DAW locale con AI per Rap, Trap e Hip-Hop. Backend **FastAPI** + frontend **React/Tailwind**, con un **Neuromorphic Memory Manager** pensato per RTX 4070 Ti SUPER (16 GB VRAM).

## Installazione (Windows)

Requisiti: driver NVIDIA aggiornato, **Python 3.12** (vanno bene anche 3.10–3.13), **Node.js 20+**.

```bat
install.bat     :: venv, PyTorch CUDA 12.x (cu126), dipendenze, build del frontend
start.bat       :: avvia lo studio su http://127.0.0.1:8000
dev.bat         :: modalità sviluppo (uvicorn --reload + Vite su :5173)
```

Per un canale CUDA diverso: `set MORPHEUS_CUDA=cu128` prima di `install.bat`.

## Architettura

```
backend/app
├── core/memory_manager.py   Neuromorphic Memory Manager (lazy load → compute → unload → purge)
├── core/nodes.py            Nodi neurali registrati (Test Synth, Tensor Probe, Lyricist, MusicGen, ACE-Step, Demucs)
├── core/telemetry.py        VRAM/GPU via NVML, RAM/CPU via psutil, allocator torch
├── core/events.py, jobs.py  Event bus + job asincroni → WebSocket /ws
├── music/                   Preset sottogeneri, teoria musicale, motore DSP per gli stem di test
├── services/                Progetti, mixdown, export WAV 24-bit / MP3 320 kbps
└── api/                     Route REST
frontend/src
├── store/useStudio.ts       Stato Zustand + WebSocket live
├── lib/audioEngine.ts       Motore Web Audio multitraccia (gain → pan → analyser → master → limiter)
└── components/              Header + telemetria, pannello stile, timeline Wavesurfer, mixer, editor testi, nodi
```

### Neuromorphic Memory Manager
- Nessun modello resta in VRAM. Ogni azione chiama `memory.activate(node)`, che:
  1. acquisisce un lock globale sulla GPU (un solo nodo attivo alla volta),
  2. carica il modello sul device scelto (CUDA se c'è VRAM libera, altrimenti CPU) nella precisione configurata (`fp16`/`bf16`/`fp8`/`int8`/`int4`),
  3. esegue il calcolo,
  4. scarica il modello, poi chiama `gc.collect()`, `torch.cuda.synchronize()`, `torch.cuda.empty_cache()`, `torch.cuda.ipc_collect()`,
  5. torna allo stato *dormant*.
- Al boot: TF32 attivo, cuDNN benchmark attivo e un tetto VRAM per processo (`MORPHEUS_VRAM_CEILING`, default 0.92).
- Gli eventi di ciclo di vita (loading / active / releasing / dormant) e la telemetria ogni 0,5 s arrivano alla UI via WebSocket.

## AI Lyricist (Ollama, 100% locale)

Richiede [Ollama](https://ollama.com) in esecuzione e il modello scaricato (`ollama pull llama3.1:8b`, oppure il pulsante *Scarica* nella UI).

- Il nodo `lyricist` segue lo stesso ciclo del Memory Manager: warm-up del modello in VRAM → scrittura in streaming → `keep_alive=0` (Ollama scarica i pesi) → purge → *dormant*.
- Genera tutto il brano o una singola sezione (*Rigenera*), con target di sillabe per sottostile, rime finali/interne, ad-libs e una riga `FLOW:` di interpretazione.
- Nella UI si scelgono modello (tutti quelli installati in Ollama), tema, lingua (IT/EN) e creatività.
- Variabili: `OLLAMA_HOST` (default `http://127.0.0.1:11434`), `MORPHEUS_LYRICIST_MODEL`, `MORPHEUS_LYRICIST_CTX`.

## Stato

- [x] **Step 1**: architettura backend, memory manager, UI completa, stem di test procedurali per 7 sottostili, mixer, export
- [x] **Step 2**: AI Lyricist locale via Ollama (default `llama3.1:8b`, GGUF Q4_K_M)
- [ ] **Step 3**: MusicGen-Large, ACE-Step / YuE, separazione stem con Demucs
