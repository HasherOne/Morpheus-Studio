# Morpheus Studio

[English](README.md)

DAW locale con AI per produzione Rap, Trap e Hip-Hop. Backend **FastAPI** + frontend **React/Tailwind**, costruito attorno a un **Neuromorphic Memory Manager** pensato per far stare modelli generativi grandi su una singola GPU RTX (16 GB VRAM) — e, opzionalmente, un backend **RunPod Serverless** che esegue gli stessi engine su GPU cloud.

## Cosa fa

- **Generazione di brani completi** con engine reali: **YuE2**, **MiniMax-Music3**, **ACE-Step**, **MusicGen** — testi, prompt di stile, BPM/tonalità, seed, controllo per sezione
- **AI Lyricist** — 100% locale via Ollama (`llama3.1:8b` di default): brani interi o singole sezioni, target di sillabe per sottogenere, schemi di rime, ad-libs
- **Studio multitraccia** — stem procedurali per 7 sottogeneri, separazione stem con **Demucs**, editor timeline, mixer con gain/pan/analyser, export WAV 24-bit / MP3
- **Due backend di esecuzione** — *locale* (venv per-engine in `engines/`, GPU gestita dal memory manager) o *cloud* (endpoint RunPod Serverless, selezionabile nel pannello Produzione)

## Installazione (Windows)

Requisiti: driver NVIDIA aggiornato, **Python 3.12** (vanno bene anche 3.10–3.13), **Node.js 20+**.

```bat
install.bat     :: venv, PyTorch CUDA 12.x (cu126), dipendenze, build del frontend
start.bat       :: avvia lo studio su http://127.0.0.1:8000
dev.bat         :: modalità sviluppo (uvicorn --reload + Vite su :5173)
```

Per un canale CUDA diverso: `set MORPHEUS_CUDA=cu128` prima di `install.bat`.
Ogni engine AI viene installato nel proprio venv da `install_engines.bat` (YuE2, MiniMax, ACE-Step, MusicGen, Demucs): i pin delle dipendenze sono incompatibili fra loro, l'isolamento è voluto.

## Esecuzione cloud RunPod

`handler.py` + `Dockerfile` (root del repo) costruiscono l'immagine del worker RunPod Serverless. Il bootstrap del worker (`bootstrap.py`) scarica l'`handler.py` più recente dal repo a ogni cold start: i fix all'handler si pubblicano con un semplice `git push` — per fork privati serve l'env var `HANDLER_TOKEN` (PAT read-only) sull'endpoint.

- I pesi degli engine stanno su un **network volume** montato su `/runpod-volume` (layout cache HF), popolato una volta con `{"input": {"download": "yue"|"minimax"|...}}`
- MiniMax gira in un interprete isolato (`/opt/venvs/minimax`, stack diffusers): i suoi pin confliggono con l'env transformers 4.x principale
- L'audio torna inline in base64 (FLAC ≤ 8 MB, fallback OGG via ffmpeg), oppure via bucket S3 se sono impostate le env `BUCKET_*`
- Il client fa polling su `/status`, decodifica `audio_b64`/`audio_url` e mostra gli stage di generazione live

## Architettura

```
backend/app
├── core/memory_manager.py   Neuromorphic Memory Manager (lazy load → compute → unload → purge)
├── core/nodes.py            Nodi neurali registrati (Test Synth, Tensor Probe, Lyricist, MusicGen, ACE-Step, Demucs)
├── core/telemetry.py        VRAM/GPU via NVML, RAM/CPU via psutil, allocator torch
├── core/events.py, jobs.py  Event bus + job asincroni → WebSocket /ws
├── engines/                 Pipeline di produzione, nodi engine, catena vocale, client RunPod
├── music/                   Preset sottogeneri, teoria musicale, motore DSP per gli stem di test
├── services/                Progetti, mixdown, export WAV 24-bit / MP3 320 kbps
└── api/                     Route REST
backend/workers/             Worker locali per-engine (yue, minimax, acestep)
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
  4. scarica il modello, poi `gc.collect()`, `torch.cuda.synchronize()`, `torch.cuda.empty_cache()`, `torch.cuda.ipc_collect()`,
  5. torna allo stato *dormant*.
- Al boot: TF32 attivo, cuDNN benchmark attivo e un tetto VRAM per processo (`MORPHEUS_VRAM_CEILING`, default 0.92).
- Gli eventi di ciclo di vita (loading / active / releasing / dormant) e la telemetria ogni 0,5 s arrivano alla UI via WebSocket.

## AI Lyricist (Ollama, 100% locale)

Richiede [Ollama](https://ollama.com) in esecuzione e il modello scaricato (`ollama pull llama3.1:8b`, oppure il pulsante *Scarica* nella UI).

- Il nodo `lyricist` segue lo stesso ciclo del Memory Manager: warm-up del modello in VRAM → scrittura in streaming → `keep_alive=0` → purge → *dormant*.
- Genera tutto il brano o una singola sezione (*Rigenera*), con target di sillabe per sottostile, rime finali/interne, ad-libs e una riga `FLOW:` di interpretazione.
- Nella UI si scelgono modello (tutti quelli installati in Ollama), tema, lingua (IT/EN) e creatività.
- Variabili: `OLLAMA_HOST` (default `http://127.0.0.1:11434`), `MORPHEUS_LYRICIST_MODEL`, `MORPHEUS_LYRICIST_CTX`.

## Licenza

**Apache 2.0 + Commons Clause** — vedi [LICENSE](LICENSE). Puoi usare Morpheus Studio liberamente, anche sfruttando commercialmente la musica che produce; non puoi vendere Morpheus Studio stesso né offrirlo come prodotto/servizio a pagamento.

## Stato

- [x] **Step 1**: architettura backend, memory manager, UI completa, stem di test procedurali per 7 sottostili, mixer, export
- [x] **Step 2**: AI Lyricist locale via Ollama (default `llama3.1:8b`, GGUF Q4_K_M)
- [x] **Step 3**: engine reali — MusicGen, ACE-Step, YuE2, MiniMax-Music3, separazione stem Demucs; backend cloud RunPod Serverless
- [ ] **Step 4**: rifiniture — quality gate, mix per-sezione più fine, più sottogeneri
