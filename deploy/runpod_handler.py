"""RunPod Serverless worker for Morpheus Studio — full precision, no quantization.

Deploy with the root ``Dockerfile`` on a RunPod Serverless endpoint with a big
GPU (A100 80 GB / H100 recommended for the 7B+ models). The studio sends::

    {"input": {"prompt": "<style caption>", "lyrics": "<tagged lyrics>",
               "duration": <seconds>, "bpm": 140, "key": "F# Minor",
               "seed": 42, "mode": "beat|full", "engine": "yue|minimax|ace_step|musicgen",
               "language": "it|en|fr"}}

and gets back ``{"audio_b64": "<flac|wav>", "sample_rate": ..., "format": ...}``.
FLAC is lossless and ~40 % smaller than WAV over the wire; for very long songs
swap it for a presigned URL: the studio client also accepts ``{"audio_url": ...}``.

yue and musicgen run in-process (transformers 4.57.6 stack, warm model cache).
minimax and ace_step have incompatible pins (diffusers wants huggingface-hub>=1.32,
transformers 4.57.6 wants <1.0), so they run in their own interpreter — the same
isolation install_engines.bat uses locally — via the runner strings below.
"""
from __future__ import annotations

import base64
import glob
import io
import json
import os
import subprocess
import tempfile
from typing import Any, Callable

import numpy as np
import soundfile as sf

Progress = Callable[[float, str], None]

YUE_MODEL = os.environ.get("YUE_MODEL", "m-a-p/YuE2-3B")
YUE_VAE = os.environ.get("YUE_VAE", "m-a-p/YuE2-Vae")
MINIMAX_MODEL = os.environ.get("MINIMAX_MODEL", "MiniMaxAI/MiniMax-Music3")
MUSICGEN_MODEL = os.environ.get("MUSICGEN_MODEL", "facebook/musicgen-stereo-large")
_ENGINE_MODELS = {"yue": [YUE_MODEL, YUE_VAE], "minimax": [MINIMAX_MODEL],
                  "musicgen": [MUSICGEN_MODEL]}
ACESTEP_HOME = os.environ.get("ACESTEP_HOME", "/runpod-volume/ACE-Step-1.5")
ACESTEP_DIT = os.environ.get("ACESTEP_DIT", "acestep-v15-base")
ACESTEP_LM = os.environ.get("ACESTEP_LM", "acestep-5Hz-lm-1.7B")
MINIMAX_PYTHON = os.environ.get("MINIMAX_PYTHON", "/opt/venvs/minimax/bin/python")
ACESTEP_PYTHON = os.environ.get("ACESTEP_PYTHON",
                               os.path.join(ACESTEP_HOME, ".venv", "bin", "python"))
# Network volume: model weights download once and persist across every worker
# (MiniMax ~57 GB, YuE2 ~8 GB). Point the HF cache at the volume up front —
# before any huggingface_hub import happens — or keep the image-local path
# when the endpoint has no volume attached.
VOLUME_ROOT = "/runpod-volume"
VOLUME_HF = os.environ.get("VOLUME_HF", os.path.join(VOLUME_ROOT, "hf"))
if os.path.isdir(VOLUME_ROOT):
    os.environ["HF_HOME"] = VOLUME_HF

# Bumped on every handler change so diagnose/output can prove which code ran.
HANDLER_VERSION = "yue-cot-13"
# YuE2 semantic codec: ~25 audio tokens per second of audio.
YUE_TOKENS_PER_S, YUE_TAIL_S, YUE_MAX_TOKENS = 25, 4.0, 20000
YUE_SAMPLING = {"temperature": 0.95, "top_p": 0.92, "repetition_penalty": 1.12}
MINIMAX_MAX_S, MUSICGEN_WINDOW_S, MUSICGEN_CONTEXT_S, MUSICGEN_FRAME_RATE = 300.0, 30.0, 10.0, 50
# RunPod drops oversized job outputs (~10 MB): past this size the audio goes to
# the endpoint's S3 bucket (audio_url) or, without bucket credentials, to a
# compact OGG Vorbis fallback instead of inline base64.
MAX_INLINE_B64 = 8_000_000

_state: dict[str, Any] = {}


def _progress(job: dict, frac: float, msg: str) -> None:
    try:
        import runpod
        runpod.serverless.progress_update(job, f"{frac:.0%} {msg}")
    except Exception:  # progress is best-effort only
        pass


# ------------------------------------------------------------------ loaders
def _load(engine: str, inp: dict | None = None):
    """Lazy per-engine model cache: weights are loaded once per warm worker.

    YuE2 also keys on the AR quantization: ``"quant": "fp8"`` in the input (or
    the ``YUE_QUANT`` env) loads the FP8 AR stage — same draw family as the
    local worker, which uses fp8. bf16 and fp8 pipes can coexist in VRAM."""
    quant = ((inp or {}).get("quant") or os.environ.get("YUE_QUANT") or "none") \
        if engine == "yue" else "none"
    key = engine if quant == "none" else f"{engine}:{quant}"
    if key not in _state:
        _state[key] = _LOADERS[engine](quant)
    return _state[key]


def _snapshot_dir(repo: str) -> str | None:
    """Latest on-disk snapshot of a repo inside the HF cache (or volume)."""
    pat = os.path.join(os.environ["HF_HOME"], "hub",
                       "models--" + repo.replace("/", "--"), "snapshots", "*")
    snaps = sorted(glob.glob(pat), key=os.path.getmtime)
    return snaps[-1] if snaps else None


def _entry_kind(p: str) -> str:
    return ("dir" if os.path.isdir(p) else "link" if os.path.islink(p)
            else "file" if os.path.isfile(p) else "missing")


_FILE_SUFFIXES = (".json", ".txt", ".jinja", ".md", ".model", ".tiktoken",
                  ".wav", ".pth", ".safetensors", ".bin", ".pt", ".jsonl")


def _heal_snapshot(repo: str, snap: str) -> dict:
    """Deep-verify a snapshot dir: network volumes can leave entries that list
    fine but aren't regular files (dir stubs, dangling links, LFS pointers)
    which silently break loaders. Re-materializes bad entries over plain HTTP
    and validates every JSON. Returns fixed/dead/big_bad lists."""
    import json as _json, shutil, urllib.request

    def _fetch(rel: str, p: str) -> None:
        data = urllib.request.urlopen(
            f"https://huggingface.co/{repo}/resolve/main/{rel}", timeout=300).read()
        if os.path.isdir(p):
            shutil.rmtree(p)
        elif os.path.lexists(p):
            os.remove(p)
        with open(p, "wb") as f:
            f.write(data)

    fixed, dead, big_bad = [], [], []
    for dirpath, dirs, files in os.walk(snap):
        for name in dirs:  # a file-looking name that is actually a directory
            if not name.endswith(_FILE_SUFFIXES):
                continue
            p, rel = os.path.join(dirpath, name), os.path.relpath(
                os.path.join(dirpath, name), snap)
            try:
                _fetch(rel, p)
                (fixed if os.path.isfile(p) else dead).append(rel)
            except Exception as exc:
                dead.append(f"{rel}: {type(exc).__name__}")
        for name in files:
            p, rel = os.path.join(dirpath, name), os.path.relpath(
                os.path.join(dirpath, name), snap)
            bad = not (os.path.isfile(p) and os.path.getsize(p) > 0)
            if not bad and name.endswith(".json"):
                try:
                    _json.loads(open(p, encoding="utf-8").read())
                except Exception:
                    bad = True
            if not bad:
                continue
            try:
                if not os.path.isfile(p) and name.endswith(
                        (".safetensors", ".pth", ".bin", ".pt")):
                    big_bad.append(rel)
                    continue
                _fetch(rel, p)
                (fixed if os.path.isfile(p) else dead).append(rel)
            except Exception as exc:
                dead.append(f"{rel}: {type(exc).__name__}")
    return {"fixed": fixed[:60], "dead": dead[:40], "big_bad": big_bad[:40]}


def _load_yue(quant: str = "none"):
    import torch  # noqa: F401
    from yue2 import YuE2Pipeline

    for repo in (YUE_MODEL, YUE_VAE):  # same FS disease as MiniMax — heal first
        snap = _snapshot_dir(repo)
        if snap:
            _heal_snapshot(repo, snap)
    # BF16 weights resident on the cloud GPU; the AR stage can run fp8 (like the
    # local worker) — a different numeric family, so a different draw per seed.
    return YuE2Pipeline.from_pretrained(YUE_MODEL, device="cuda", quantization=quant,
                                        low_vram=False, progress=True)


def _load_musicgen(quant: str = "none"):
    import torch
    from transformers import AutoProcessor, MusicgenForConditionalGeneration

    snap = _snapshot_dir(MUSICGEN_MODEL)
    if snap:
        _heal_snapshot(MUSICGEN_MODEL, snap)
    processor = AutoProcessor.from_pretrained(MUSICGEN_MODEL)
    model = MusicgenForConditionalGeneration.from_pretrained(
        MUSICGEN_MODEL, torch_dtype=torch.bfloat16).to("cuda").eval()
    return processor, model, int(model.config.audio_encoder.sampling_rate)


_LOADERS = {"yue": _load_yue, "musicgen": _load_musicgen}


# ------------------------------------------------------------------ renderers
def _semantic_budget(duration: float | None) -> dict:
    if not duration:
        return dict(YUE_SAMPLING)
    tokens = int(round((float(duration) + YUE_TAIL_S) * YUE_TOKENS_PER_S))
    return {**YUE_SAMPLING, "max_tokens": min(YUE_MAX_TOKENS, max(400, tokens))}


_YUE_STAGES = {"nar": (0.4, 0.4, "sintesi acustica"), "vae": (0.8, 0.15, "decodifica VAE")}


def _render_yue(pipe, inp: dict, progress: Progress):
    def on_progress(stage: str, done: int, total: int) -> None:
        base, span, label = _YUE_STAGES.get(stage, (0.1, 0.3, stage))
        progress(base + span * done / max(1, total), f"YuE2 · {label} {done}/{total}")

    sampling = _semantic_budget(inp.get("duration"))
    if inp.get("temperature"):
        sampling["temperature"] = float(inp["temperature"])
    extra = {"cfg_scale": float(inp["guidance"])} if inp.get("guidance") else {}
    if inp.get("cot"):
        extra["cot"] = inp["cot"]
    song = pipe(style=inp["prompt"], lyrics=inp.get("lyrics") or "", seed=int(inp["seed"]),
                semantic_sampling=sampling,
                on_progress=on_progress, **extra)
    return np.asarray(song.audio, dtype=np.float32), int(song.sample_rate)


def _render_musicgen(state, inp: dict, progress: Progress):
    """Windowed continuation like the local node: ~30 s passes, 10 s of audio context."""
    import torch

    processor, model, sr = state
    torch.manual_seed(int(inp["seed"]))
    seconds = max(8.0, float(inp.get("duration") or 30))
    chunks, done = [], 0.0
    while done < seconds - 0.5:
        span = min(MUSICGEN_WINDOW_S if not chunks else MUSICGEN_WINDOW_S - MUSICGEN_CONTEXT_S,
                   seconds - done)
        context = (np.concatenate(chunks, axis=-1)[:, -int(MUSICGEN_CONTEXT_S * sr):]
                   if chunks else None)
        kw: dict[str, Any] = {"text": [inp["prompt"]], "padding": True, "return_tensors": "pt"}
        if context is not None:
            kw.update(audio=[context], sampling_rate=sr)
        inputs = processor(**kw).to("cuda")
        if "input_values" in inputs:
            inputs["input_values"] = inputs["input_values"].to(model.dtype)
        ctx_s = 0.0 if context is None else context.shape[-1] / sr
        with torch.inference_mode():
            out = model.generate(**inputs, do_sample=True, guidance_scale=3.0,
                                 max_new_tokens=int((span + ctx_s) * MUSICGEN_FRAME_RATE))
        new = out[0].float().cpu().numpy()[:, 0 if context is None else context.shape[-1]:]
        if new.shape[-1] < sr:
            break
        chunks.append(new)
        done = sum(c.shape[-1] for c in chunks) / sr
        progress(done / seconds, f"MusicGen {done:.0f}/{seconds:.0f}s")
    return np.concatenate(chunks, axis=-1)[:, : int(seconds * sr)], sr


_RENDERERS = {"yue": _render_yue, "musicgen": _render_musicgen}


# ------------------------------------------------- isolated engines (own venv)
# Each runner writes a ``song.wav`` inside the work dir passed as argv[2].
_MINIMAX_RUNNER = """
import glob, json, os, sys
import numpy as np
import soundfile as sf
import torch
from diffusers import ComponentsManager, ModularPipeline

inp, out_dir = json.loads(sys.argv[1]), sys.argv[2]
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
def _stage(m):
    print(f"STAGE: {m}", file=sys.stderr, flush=True)
model = os.environ["MINIMAX_MODEL"]
if not os.path.isdir(model):
    # Resolve the repo id to the on-disk snapshot: the repo ships
    # modular_model_index.json + all component subfolders, so passing the
    # absolute path skips hub resolution entirely (offline-proof).
    pat = os.path.join(os.environ["HF_HOME"], "hub",
                       "models--" + model.replace("/", "--"), "snapshots", "*")
    snaps = sorted(glob.glob(pat), key=os.path.getmtime)
    assert snaps, f"{model} non trovato in {pat} — lancia prima un job download"
    model = snaps[-1]
# Self-heal: the volume FS can leave entries that list fine but aren't real
# files (dir stubs, LFS pointers, dangling links) — from_pretrained finds
# them yet components come back empty. Walk the snapshot, fix every entry
# that fails isfile/json-parse by re-fetching it over plain HTTP.
import shutil, urllib.request
repo = os.environ["MINIMAX_MODEL"]
_stage("verifico lo snapshot sul volume")
def _fetch(rel, dest):
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    elif os.path.lexists(dest):
        os.remove(dest)
    data = urllib.request.urlopen(
        f"https://huggingface.co/{repo}/resolve/main/{rel}", timeout=300).read()
    with open(dest, "wb") as f:
        f.write(data)
for dirpath, dirs, files in os.walk(model):
    for n in list(dirs):
        if n.endswith((".json", ".txt", ".jinja", ".md", ".model")):
            p = os.path.join(dirpath, n)
            try:
                _fetch(os.path.relpath(p, model), p)
            except Exception:
                pass
    for n in files:
        p = os.path.join(dirpath, n)
        bad = not (os.path.isfile(p) and os.path.getsize(p) > 0)
        if not bad and n.endswith(".json"):
            try:
                json.loads(open(p, encoding="utf-8").read())
            except Exception:
                bad = True
        if bad:
            try:
                _fetch(os.path.relpath(p, model), p)
            except Exception:
                pass
_stage("carico i componenti (24 GB dal volume)")
manager = ComponentsManager()
manager.enable_auto_cpu_offload(device="cuda")
pipe = ModularPipeline.from_pretrained(model, components_manager=manager)
pipe.load_components(dtype=torch.bfloat16, low_cpu_mem_usage=True)  # no quantization_config
generator = torch.Generator("cuda").manual_seed(int(inp["seed"]))
_stage("generazione")
out = pipe(prompt=inp["prompt"], lyrics=inp.get("lyrics") or "",
           audio_duration=min(float(inp.get("duration") or 120), 300.0),
           generator=generator, guidance_scale=7.5, num_inference_steps=50, output="audios")
raw = out[0] if isinstance(out, (list, tuple)) else out
if hasattr(raw, "detach"):
    raw = raw.detach().cpu().float().numpy()
# Pipeline returns (batch, channels, samples) — soundfile wants (samples, 2).
audio = np.squeeze(np.asarray(raw, np.float32))
if audio.ndim == 1:
    audio = np.stack([audio, audio], axis=-1)
elif audio.ndim == 2 and audio.shape[0] <= 8 and audio.shape[1] > 8:
    audio = audio.T
_stage("scrittura wav")
sf.write(os.path.join(out_dir, "song.wav"), audio[:, :2],
         int(getattr(pipe, "sampling_rate", 44100)), subtype="PCM_24")
"""

_ACESTEP_RUNNER = """
import json, os, shutil, sys
import torch

inp, out_dir = json.loads(sys.argv[1]), sys.argv[2]
home = os.environ["ACESTEP_HOME"]
os.chdir(home)
sys.path.insert(0, home)
from acestep.handler import AceStepHandler
from acestep.llm_inference import LLMHandler
from acestep.model_downloader import ensure_lm_model
from acestep.inference import GenerationConfig, GenerationParams, generate_music

dit = AceStepHandler()
msg, ok = dit.initialize_service(project_root=home, config_path=os.environ["ACESTEP_DIT"],
                                 device="cuda", offload_to_cpu=False,
                                 offload_dit_to_cpu=False, quantization=None,
                                 compile_model=False)
assert ok, f"ACE-Step DiT: {msg}"
ckpt = os.path.join(home, "checkpoints")
ok, msg = ensure_lm_model(os.environ["ACESTEP_LM"], checkpoints_dir=ckpt)
assert ok, f"ACE-Step LM: {msg}"
lm = LLMHandler()
msg, ok = lm.initialize(checkpoint_dir=ckpt, lm_model_path=os.environ["ACESTEP_LM"],
                        backend="pt", device="cuda", offload_to_cpu=False,
                        dtype=torch.bfloat16)
assert ok, f"ACE-Step LM: {msg}"
instrumental = not inp.get("lyrics")
params = GenerationParams(
    caption=inp["prompt"], lyrics=inp.get("lyrics") or "[Instrumental]",
    instrumental=instrumental, bpm=int(inp.get("bpm", 140)),
    keyscale=inp.get("key", "C Minor"), timesignature="4",
    duration=float(inp.get("duration") or 120), seed=int(inp["seed"]),
    vocal_language=inp.get("language", "it") if not instrumental else "unknown",
    inference_steps=35, guidance_scale=6.0, shift=3.0)
cfg = GenerationConfig(batch_size=1, use_random_seed=False,
                       seeds=[int(inp["seed"])], audio_format="wav")
result = generate_music(dit, lm, params, cfg, save_dir=out_dir)
assert result.success and result.audios, (result.error or result.status_message or "nessun audio")
shutil.copy(result.audios[0]["path"], os.path.join(out_dir, "song.wav"))
"""

_ISOLATED = {"minimax": (MINIMAX_PYTHON, _MINIMAX_RUNNER),
             "ace_step": (ACESTEP_PYTHON, _ACESTEP_RUNNER)}


def _run_isolated(engine: str, python: str, runner: str, inp: dict,
                  progress: Progress) -> tuple[np.ndarray, int]:
    """Run an engine with conflicting pins in its own interpreter (cold per job:
    weights are loaded each time); the mix comes back as song.wav on disk."""
    if not os.path.exists(python):
        raise RuntimeError(
            f"{engine}: interprete non trovato ({python}) — installa l'env come da Dockerfile")
    env = dict(os.environ)
    if os.path.isdir(VOLUME_ROOT):  # big weights persist on the network volume
        env["HF_HOME"] = VOLUME_HF
    # The runner resolves these from os.environ — inject the module defaults.
    env.update(MINIMAX_MODEL=MINIMAX_MODEL, ACESTEP_HOME=ACESTEP_HOME,
               ACESTEP_DIT=ACESTEP_DIT, ACESTEP_LM=ACESTEP_LM)
    work = tempfile.mkdtemp(prefix=f"{engine}_")
    progress(0.1, f"{engine} · worker isolato in esecuzione")
    # Stream the subprocess output live: STAGE: lines become progress updates
    # so a hang shows exactly which phase it died in instead of a black box.
    proc = subprocess.Popen([python, "-u", "-c", runner, json.dumps(inp), work],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, env=env)
    err_lines: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        err_lines.append(line)
        if line.startswith("STAGE: "):
            progress(0.2, f"{engine} · {line[7:]}")
    if proc.wait() != 0:
        tail = "\n".join(err_lines)[-1500:] or "nessun output"
        raise RuntimeError(f"{engine} worker: {tail}")
    data, sr = sf.read(os.path.join(work, "song.wav"), dtype="float32", always_2d=True)
    return data, int(sr)


def _stereo(audio: np.ndarray) -> np.ndarray:
    """Any engine output -> (samples, <=2 channels) float32."""
    x = np.squeeze(np.asarray(audio, dtype=np.float32))
    if x.ndim == 1:
        x = np.stack([x, x], axis=-1)
    elif x.ndim == 2 and x.shape[0] <= 8 and x.shape[1] > 8:
        x = x.T
    return np.ascontiguousarray(x[:, :2])


def _diagnose() -> dict:
    """Env probe for the RunPod console: {"input": {"diagnose": true}} returns
    versions, GPU visibility and HF cache contents in seconds — no models load."""
    import sys
    info: dict[str, Any] = {"python": sys.version.split()[0],
                            "handler_version": HANDLER_VERSION}
    try:
        import torch, transformers, huggingface_hub
        info.update(torch=torch.__version__, transformers=transformers.__version__,
                    hf_hub=huggingface_hub.__version__,
                    cuda_available=bool(torch.cuda.is_available()))
        if torch.cuda.is_available():
            info["cuda_device"] = torch.cuda.get_device_name(0)
            info["cuda_mem_gb"] = round(torch.cuda.get_device_properties(0).total_memory / 2**30, 1)
            try:
                torch.zeros(8, device="cuda")  # real compute, not just visibility
                info["cuda_smoke"] = "ok"
            except Exception as exc:
                info["cuda_smoke"] = repr(exc)
    except Exception as exc:
        info["torch_transformers"] = repr(exc)
    for label, stmt in (("pretrained_model", "from transformers import PreTrainedModel"),
                        ("yue2_pipeline", "from yue2 import YuE2Pipeline"),
                        ("musicgen", "from transformers import MusicgenForConditionalGeneration")):
        try:
            exec(stmt, {})
            info[label] = "ok"
        except Exception as exc:
            info[label] = f"{type(exc).__name__}: {exc}"
    home = os.environ.get("HF_HOME", "/opt/hf")
    hub = os.path.join(home, "hub")
    info["hf_home"] = home
    info["hf_cache"] = sorted(os.listdir(hub)) if os.path.isdir(hub) else "MISSING"
    info["volume"] = os.path.isdir(VOLUME_ROOT)
    if info["volume"]:
        vhub = os.path.join(VOLUME_HF, "hub")
        info["volume_hf"] = sorted(os.listdir(vhub)) if os.path.isdir(vhub) else "empty"
        try:
            import shutil
            info["volume_free_gb"] = round(shutil.disk_usage(VOLUME_ROOT).free / 2**30, 1)
        except Exception:
            pass
        import glob
        pat = os.path.join(vhub, "models--" + MINIMAX_MODEL.replace("/", "--"),
                           "snapshots", "*", "modular_model_index.json")
        hits = sorted(glob.glob(pat))
        info["minimax_index"] = hits[-1] if hits else "MISSING"
    return info


def _bucket_url(data: bytes, fmt: str, job: dict) -> str | None:
    """Upload the rendered file to the endpoint's S3-compatible bucket and get
    a presigned download URL. Requires BUCKET_ENDPOINT_URL / BUCKET_ACCESS_KEY_ID /
    BUCKET_SECRET_ACCESS_KEY configured on the endpoint; returns None otherwise.
    Without the env, rp_upload "uploads" to a local folder and returns a disk
    path the client cannot fetch — only accept a real http(s) URL back."""
    if not os.environ.get("BUCKET_ENDPOINT_URL"):
        return None
    try:
        from runpod.serverless.utils import rp_upload
        name = f"morpheus_{job.get('id', 'job')}.{fmt}"
        url = rp_upload.upload_file_to_bucket(name, data)
        return url if isinstance(url, str) and url.startswith("http") else None
    except Exception:
        return None


def _ogg_bytes(raw: bytes, fmt: str) -> bytes | None:
    """Re-encode the rendered audio as OGG Vorbis via an ffmpeg child process.

    Runs out-of-process on purpose: a C-level crash in the encoder (the
    exit-139 the worker kept dying with right after rp_upload) kills the
    child, not the worker — so the job can still return a clean error."""
    try:
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, f"in.{fmt}")
            dst = os.path.join(td, "out.ogg")
            with open(src, "wb") as fh:
                fh.write(raw)
            proc = subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-i", src,
                 "-vn", "-c:a", "libvorbis", "-q:a", "4", dst],
                capture_output=True, timeout=300)
            if proc.returncode == 0 and os.path.isfile(dst):
                with open(dst, "rb") as fh:
                    return fh.read()
    except Exception:
        pass
    return None


# ------------------------------------------------------------------ handler
def handler(job: dict) -> dict:
    out = _handle(job)
    if isinstance(out, dict):
        out.setdefault("handler_version", HANDLER_VERSION)
    return out


def _handle(job: dict) -> dict:
    inp = job.get("input") or {}
    if inp.get("diagnose"):
        return _diagnose()
    if inp.get("download"):
        # One-time weight fetch onto the network volume — network-bound only,
        # no GPU work: {"input": {"download": "minimax"}} (or a raw repo id).
        if not os.path.isdir(VOLUME_ROOT):
            return {"error": "nessun network volume su /runpod-volume — attaccalo all'endpoint"}
        models = _ENGINE_MODELS.get(inp["download"], [inp["download"]])
        try:
            from huggingface_hub import snapshot_download
            paths = {m: snapshot_download(m, cache_dir=os.path.join(VOLUME_HF, "hub"))
                     for m in models}
            return {"cached": models, "paths": paths}
        except Exception as exc:
            import traceback
            return {"error": f"{type(exc).__name__}: {exc}",
                    "trace": traceback.format_exc()[-2000:]}
    if inp.get("repair"):
        # Deep-verify the on-volume snapshots for the engine (all its repos):
        # entries that list fine but aren't regular files break loaders
        # silently. See _heal_snapshot for the fix strategy.
        if not os.path.isdir(VOLUME_ROOT):
            return {"error": "nessun network volume su /runpod-volume"}
        models = _ENGINE_MODELS.get(inp["repair"], [inp["repair"]])
        out: dict[str, Any] = {}
        for repo in models:
            snap = _snapshot_dir(repo)
            if not snap:
                out[repo] = {"error": "nessuno snapshot — lancia prima download"}
                continue
            rep = _heal_snapshot(repo, snap)
            rep["snapshot"] = snap
            rep["root_types"] = {n: _entry_kind(os.path.join(snap, n))
                                 for n in sorted(os.listdir(snap))}
            rep["index_ok"] = os.path.isfile(
                os.path.join(snap, "modular_model_index.json"))
            out[repo] = rep
        return out[models[0]] if len(out) == 1 else out
    if inp.get("cleanup"):
        # Free the volume: healed snapshots hold real files now, so the old
        # blobs/ dirs (one full copy of every repo) are dead weight — except
        # entries still symlinked into blobs, which get materialized first.
        if not os.path.isdir(VOLUME_ROOT):
            return {"error": "nessun network volume su /runpod-volume"}
        import shutil
        hub = os.path.join(VOLUME_HF, "hub")
        materialized, link_errors = 0, 0
        for snap in glob.glob(os.path.join(hub, "models--*", "snapshots", "*")):
            for dirpath, _dirs, files in os.walk(snap):
                for name in files:
                    p = os.path.join(dirpath, name)
                    if not os.path.islink(p):
                        continue
                    try:
                        tgt = os.readlink(p)
                        if not os.path.isabs(tgt):
                            tgt = os.path.normpath(os.path.join(dirpath, tgt))
                        if os.path.isfile(tgt):
                            tmp = p + ".materializing"
                            with open(tgt, "rb") as s, open(tmp, "wb") as d:
                                shutil.copyfileobj(s, d)
                            os.replace(tmp, p)
                            materialized += 1
                        else:
                            link_errors += 1
                    except Exception:
                        link_errors += 1
        freed, removed = 0, 0
        for blobs in glob.glob(os.path.join(hub, "models--*", "blobs")):
            try:
                sz = sum(os.path.getsize(os.path.join(dp, f))
                         for dp, _ds, fs in os.walk(blobs) for f in fs)
                shutil.rmtree(blobs)
                freed, removed = freed + sz, removed + 1
            except Exception:
                pass
        for stale in glob.glob(os.path.join(hub, "models--*", ".no_exist")):
            try:
                shutil.rmtree(stale)
            except Exception:
                pass
        return {"materialized_links": materialized,
                "dead_links": link_errors,
                "blobs_removed": removed,
                "freed_gb": round(freed / 1e9, 1)}
    engine = inp.get("engine") or os.environ.get("RUNPOD_ENGINE", "yue")
    try:
        progress: Progress = lambda f, m: _progress(job, f, m)  # noqa: E731
        if engine in _LOADERS:
            audio, sr = _RENDERERS[engine](_load(engine, inp), inp, progress)
        elif engine in _ISOLATED:
            audio, sr = _run_isolated(engine, *_ISOLATED[engine], inp, progress)
        else:
            return {"error": f"engine sconosciuto: {engine}"}
        audio = _stereo(audio)
        buf = io.BytesIO()
        try:
            sf.write(buf, audio, sr, format="FLAC", subtype="PCM_24")
            fmt = "flac"
        except Exception:
            buf = io.BytesIO()
            sf.write(buf, audio, sr, format="WAV", subtype="PCM_24")
            fmt = "wav"
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        if len(b64) > MAX_INLINE_B64:
            url = _bucket_url(buf.getvalue(), fmt, job)
            if url:
                return {"audio_url": url, "sample_rate": int(sr), "format": fmt,
                        "engine": engine, "seconds": round(len(audio) / int(sr), 2)}
            # No bucket credentials: lossy but ~10x smaller transport codec,
            # encoded in a child so a libvorbis segv can't kill the worker.
            ogg = _ogg_bytes(buf.getvalue(), fmt)
            if ogg is None:
                return {"error": "audio troppo grande per l'output RunPod e "
                                 "encode OGG fallita sul worker — configura il "
                                 "bucket S3 dell'endpoint (BUCKET_*) o riduci la durata"}
            fmt = "ogg"
            b64 = base64.b64encode(ogg).decode("ascii")
            if len(b64) > MAX_INLINE_B64:
                return {"error": f"audio troppo grande per l'output RunPod "
                                 f"({len(b64) // 10**6} MB base64) — configura il "
                                 "bucket S3 dell'endpoint (BUCKET_*) o riduci la durata"}
    except Exception as exc:
        import traceback
        # runpod drops `output` on FAILED jobs, so the innermost chained cause
        # (e.g. the real missing module behind a lazy transformers re-export)
        # must live inside the `error` string itself.
        cause = exc
        while cause.__cause__ is not None:
            cause = cause.__cause__
        err = f"{type(exc).__name__}: {exc}"
        if cause is not exc:
            err += f" <- {type(cause).__name__}: {cause}"
        return {"error": err, "trace": traceback.format_exc()[-2000:]}
    return {"audio_b64": b64,
            "sample_rate": int(sr), "format": fmt, "engine": engine,
            "seconds": round(len(audio) / int(sr), 2)}


if __name__ == "__main__":
    import runpod

    runpod.serverless.start({"handler": handler})
