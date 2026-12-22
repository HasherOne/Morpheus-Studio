from __future__ import annotations

import random
import re
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response
import soundfile as sf
from starlette.concurrency import run_in_threadpool

from .. import config
from ..core.events import bus
from ..core.jobs import Job, jobs
from ..core.memory_manager import memory_manager
from ..core.telemetry import telemetry
from ..core.torch_utils import configure_ada_lovelace
from ..engines import phonetic_ai, pipeline, runpod_client
from ..music import lyricist, presets
from ..music.synth import build_arrangement
from ..services import mixdown, ollama, projects
from .schemas import (
    ExportRequest,
    GenerateRequest,
    LyricsRequest,
    ProbeRequest,
    ProjectCreate,
    ProjectUpdate,
    PullRequest,
    StyleSettings,
)

router = APIRouter(prefix="/api")
_TORCH_INFO: dict = {}


def _project_or_404(pid: str) -> dict:
    try:
        return projects.load(pid)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "Project not found")


def _settings_dict(s: StyleSettings) -> dict:
    d = s.model_dump()
    if not d["structure"]:
        d["structure"] = presets.DEFAULT_STRUCTURE
    if s.substyle not in presets.SUBSTYLES:
        raise HTTPException(400, f"Unknown substyle {s.substyle}")
    return d


@router.get("/health")
async def health() -> dict:
    return {"ok": True, "app": "Morpheus Studio"}


@router.get("/system")
async def system() -> dict:
    global _TORCH_INFO
    if not _TORCH_INFO:
        _TORCH_INFO = await run_in_threadpool(configure_ada_lovelace)
    return {**telemetry.static_info(), "torch": _TORCH_INFO}


@router.get("/catalog")
async def catalog() -> dict:
    return presets.catalog()


@router.get("/nodes")
async def nodes() -> dict:
    return {**memory_manager.snapshot(), "history": list(memory_manager.history)[:50]}


@router.post("/nodes/tensor_probe/fire")
async def fire_probe(req: ProbeRequest) -> dict:
    node = memory_manager.get("tensor_probe")
    if not node.available:
        raise HTTPException(400, node.availability_reason())
    node.size_gb = req.size_gb
    node.spec.est_vram_gb = req.size_gb

    async def runner(job: Job):
        jobs.update(job, 0.1, "loading fp16 weights into VRAM")
        async with memory_manager.activate("tensor_probe") as n:
            jobs.update(job, 0.5, "running Tensor-Core GEMM")
            memory_manager.set_stage("GEMM fp16/fp8")
            result = await run_in_threadpool(n.run)
        result["free_vram_after_gb"] = memory_manager.free_vram_gb()
        return result

    return jobs.submit("tensor_probe", runner).public()


# --------------------------------------------------------------- AI Lyricist
@router.get("/lyricist/status")
async def lyricist_status() -> dict:
    node = memory_manager.get("lyricist")
    ver = await run_in_threadpool(ollama.version)
    models: list[dict] = []
    loaded: list[dict] = []
    if ver:
        try:
            models = await run_in_threadpool(ollama.list_models)
            loaded = await run_in_threadpool(ollama.loaded_models)
        except ollama.OllamaError:
            pass
    available, reason = await run_in_threadpool(node.status, True)
    return {
        "ollama": ver is not None,
        "version": ver,
        "host": config.OLLAMA_HOST,
        "model": node.model,
        "default_model": config.LYRICIST_MODEL,
        "models": models,
        "loaded": loaded,
        "available": available,
        "reason": reason,
    }


@router.post("/lyricist/pull")
async def lyricist_pull(req: PullRequest) -> dict:
    if not await run_in_threadpool(ollama.version):
        raise HTTPException(400, "Ollama non è in esecuzione")

    async def runner(job: Job):
        loop_job = job

        def progress(frac: float, status: str) -> None:
            jobs.update(loop_job, frac, f"{req.model}: {status}")

        await run_in_threadpool(ollama.pull, req.model, progress)
        await run_in_threadpool(memory_manager.get("lyricist").status, True)
        return {"model": req.model}

    return jobs.submit("lyricist_pull", runner).public()


@router.post("/projects/{pid}/lyrics/generate")
async def generate_lyrics(pid: str, req: LyricsRequest) -> dict:
    _project_or_404(pid)
    node = memory_manager.get("lyricist")
    previous = node.model
    if req.model and req.model != node.model:
        if memory_manager.active_node == "lyricist":
            raise HTTPException(409, "AI Lyricist occupato")
        node.model = req.model
    available, reason = await run_in_threadpool(node.status, True)
    if not available:
        if req.model and node.model != previous:
            node.model = previous
            await run_in_threadpool(node.status, True)
        raise HTTPException(400, reason or "AI Lyricist non disponibile")
    settings = _settings_dict(req.settings)
    structure = settings["structure"]
    sections = [s.model_dump() for s in req.sections]
    for i, sec in enumerate(structure):
        if i >= len(sections):
            sections.append({"name": sec["name"], "type": sec["type"], "text": "", "flow": ""})
    targets = [i for i in (req.targets if req.targets is not None else range(len(structure))) if 0 <= i < len(structure)]
    if not targets:
        raise HTTPException(400, "Nessuna sezione da scrivere")
    ctx = lyricist.SongContext(
        substyle=settings["substyle"], genre=settings["genre"], bpm=settings["bpm"], key=settings["key"],
        prompt=settings["prompt"] or presets.SUBSTYLES[settings["substyle"]]["prompt"],
        theme=req.theme.strip(), language=req.language,
        sections=[{**sections[i], "bars": structure[i]["bars"]} for i in range(len(structure))],
    )
    if req.complete:
        tasks = {i: lyricist.complete_task(i, structure[i]["name"], structure[i]["type"], structure[i]["bars"],
                                           sections[i].get("text", "")) for i in targets}
        targets = [i for i in targets if tasks[i]]
        copies: dict[int, int] = {}
        if not targets:
            raise HTTPException(400, "Sezione già completa: nessuna barra mancante")
    else:
        targets, copies = lyricist.hook_plan([s["type"] for s in structure], targets)
        tasks = {i: lyricist.SectionTask(i, structure[i]["name"], structure[i]["type"],
                                         lyricist.section_bars(structure[i]["type"], structure[i]["bars"]),
                                         sections[i].get("text", "")) for i in targets}

    async def runner(job: Job):
        jobs.update(job, 0.02, "risveglio AI Lyricist")
        stats = {"tokens": 0, "seconds": 0.0}
        async with memory_manager.activate("lyricist") as n:
            for k, idx in enumerate(targets):
                sec, task = structure[idx], tasks[idx]
                bars = task.bars
                label = f"{'completo' if task.keep else 'scrivo'} {sec['name']} ({bars} barre)"
                memory_manager.set_stage(label)
                jobs.update(job, 0.05 + 0.9 * k / len(targets), label)
                last = [0.0]

                def on_token(text: str, idx: int = idx) -> None:
                    now = time.monotonic()
                    if now - last[0] > 0.08:
                        last[0] = now
                        bus.publish({"type": "lyrics_stream", "job": job.id, "project": pid, "section": idx,
                                     "text": lyricist.live_preview(text, task.keep)})

                msgs = lyricist.messages(ctx, task)
                code = ctx.language
                lines: list[str] = []
                flow = ""
                for attempt in range(2):
                    raw, final = await run_in_threadpool(
                        n.write, msgs, on_token,
                        temperature=req.temperature, top_p=0.92, repeat_penalty=1.12, num_predict=48 * bars + 160,
                    )
                    stats["tokens"] += final.get("eval_count", 0)
                    stats["seconds"] += final.get("eval_duration", 0) / 1e9
                    got, got_flow = lyricist.parse(raw, bars)
                    if not attempt or lyricist.score(task, got, code) > lyricist.score(task, lines, code):
                        lines, flow = got, got_flow
                    # off-format, refused or couplets that do not rhyme: show the answer and ask again, once
                    fix = lyricist.retry_prompt(ctx, task, got)
                    if fix is None:
                        break
                    msgs = msgs + [{"role": "assistant", "content": raw}, {"role": "user", "content": fix}]
                if not lines:
                    raise RuntimeError(f"Il modello non ha prodotto barre valide per {sec['name']}: riprova o cambia modello")
                text = "\n".join([*task.keep, *lines])
                if task.keep and not flow:
                    flow = ctx.sections[idx].get("flow", "")
                # later choruses get the same hook as the first one
                for i in [idx, *(c for c, src in copies.items() if src == idx)]:
                    ctx.sections[i]["text"], ctx.sections[i]["flow"] = text, flow
                    bus.publish({"type": "lyrics_section", "job": job.id, "project": pid, "section": i,
                                 "text": text, "flow": flow})
            jobs.update(job, 0.97, "rilascio VRAM")
        out = [{k: s.get(k, "") for k in ("name", "type", "text", "flow")} for s in ctx.sections]
        p = projects.load(pid)
        p["lyrics"] = {"sections": out, "language": req.language}
        projects.save(p)
        tps = round(stats["tokens"] / stats["seconds"], 1) if stats["seconds"] else None
        return {"sections": out, "targets": targets + list(copies), "model": node.model, "tokens": stats["tokens"], "tokens_per_s": tps}

    return jobs.submit("lyrics", runner).public()


@router.get("/jobs/{job_id}")
async def get_job(job_id: str) -> dict:
    job = jobs.jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job.public()


# ----------------------------------------------------------------------------- projects
@router.get("/projects")
async def list_projects() -> list:
    return projects.list_all()


@router.post("/projects")
async def create_project(req: ProjectCreate) -> dict:
    return projects.create(req.name, _settings_dict(req.settings))


@router.get("/projects/{pid}")
async def get_project(pid: str) -> dict:
    return _project_or_404(pid)


@router.put("/projects/{pid}")
async def update_project(pid: str, req: ProjectUpdate) -> dict:
    p = _project_or_404(pid)
    if req.name is not None:
        p["name"] = req.name
    if req.settings is not None:
        p["settings"] = _settings_dict(req.settings)
    if req.lyrics is not None:
        p["lyrics"] = req.lyrics
    if req.mixer:
        for t in p["tracks"]:
            if t["id"] in req.mixer:
                t["mixer"].update({k: v for k, v in req.mixer[t["id"]].items() if k in t["mixer"]})
    return projects.save(p)


@router.delete("/projects/{pid}")
async def delete_project(pid: str) -> dict:
    _project_or_404(pid)
    projects.delete(pid)
    return {"ok": True}


def _engine_project(p: dict, req: GenerateRequest) -> dict:
    """Engine inputs read exclusively from the current request: the BPM/key slider state and
    the text in the editor at the moment "Genera Traccia" is pressed (never lyric-creation time)."""
    settings = _settings_dict(req.settings) if req.settings is not None else p["settings"]
    lyrics = p.get("lyrics") or {"sections": []}
    if req.lyrics is not None:
        lyrics = {"sections": [x.model_dump() for x in req.lyrics],
                  "language": req.language or lyrics.get("language", "it")}
    return {"settings": settings, "lyrics": lyrics}


def _submit_ai_generation(p: dict, req: GenerateRequest) -> dict:
    """Step 3: real engines -> VRAM purge -> Demucs -> timeline stems.

    With ``execution == "cloud"`` the render phase is delegated to a RunPod
    Serverless endpoint (full-precision weights); Demucs still runs locally."""
    seed = req.seed if req.seed is not None else random.randint(0, 2 ** 31 - 1)
    engine_src = _engine_project(p, req)
    try:
        plan = pipeline.plan(req.engine, req.mode, engine_src, seed, req.guidance,
                             req.vocal_temperature, req.vocal_cot)
    except pipeline.PipelineError as exc:
        raise HTTPException(400, str(exc)) from exc
    runpod_cfg = None
    if req.execution == "cloud":
        try:
            runpod_cfg = runpod_client.RunPodConfig.resolve(req.runpod_endpoint_url,
                                                            req.runpod_api_key)
        except runpod_client.RunPodError as exc:
            raise HTTPException(400, str(exc)) from exc
    needed = ([] if runpod_cfg else [pipeline.ENGINE_NODES[req.engine]]) + (
        ["stem_splitter"] if req.separate_stems else [])
    for name in needed:
        node = memory_manager.get(name)
        if not node.available:
            raise HTTPException(400, node.availability_reason() or f"{node.spec.label} non disponibile")
    take = f"take{len(p.get('renders', [])) + 1}"
    out_dir = str(projects.render_dir(p["id"], f"{take}_{req.engine}"))

    async def runner(job: Job):
        def update(frac: float, msg: str) -> None:
            jobs.update(job, frac, msg)

        async def save_mix(mix) -> None:
            await run_in_threadpool(sf.write, projects.audio_path(p["id"], f"{take}_mix.wav"),
                                    mix, config.SAMPLE_RATE, subtype="PCM_24")

        engine_plan, phonetic_note = plan, ""
        if req.phonetic_ai and plan.lyrics and plan.language == "it":
            engine_project, phonetic_note = await phonetic_ai.accent_project(engine_src,
                                                                             req.lyricist_model, update)
            engine_plan = pipeline.plan(req.engine, req.mode, engine_project, seed, req.guidance,
                                        req.vocal_temperature, req.vocal_cot)
            if phonetic_note:
                update(0.03, phonetic_note)
        stems = await pipeline.produce(engine_plan, engine_src["settings"], out_dir, update,
                                       req.separate_stems, save_mix, quality_gate=req.quality_gate,
                                       runpod=runpod_cfg, takes=req.takes)
        memory_manager.set_stage("writing 24-bit stems")
        jobs.update(job, 0.93, "scrittura stem 24-bit nella timeline")
        await run_in_threadpool(projects.write_stems, p, stems, req.engine, take)
        peaks = {n: memory_manager.runtime(n).last_peak_vram_gb
                 for n in needed + (["lyricist"] if phonetic_note.startswith("Fonetica Pro:") else [])}
        p.setdefault("renders", []).append({
            "take": take, "engine": req.engine, "mode": req.mode, "seed": seed,
            "execution": req.execution,
            "separated": req.separate_stems, "planned_seconds": round(plan.seconds, 2),
            "seconds": round(len(next(iter(stems.values()))) / config.SAMPLE_RATE, 2),
            "vocals_from_lyricist": bool(plan.lyrics), "peak_vram_gb": peaks,
            "engine_lyrics": engine_plan.lyrics, "phonetic": phonetic_note,
            "take_scores": engine_plan.take_scores, "take_seed": engine_plan.take_seed,
        })
        projects.save(p)
        return {"project": p, "seed": seed, "peak_vram_gb": peaks}

    return jobs.submit("generate", runner).public()


@router.post("/projects/{pid}/generate")
async def generate(pid: str, req: GenerateRequest) -> dict:
    p = _project_or_404(pid)
    if req.settings is not None:
        p["settings"] = _settings_dict(req.settings)
        projects.save(p)
    if req.lyrics is not None:
        p["lyrics"] = {"sections": [x.model_dump() for x in req.lyrics],
                       "language": req.language or p.get("lyrics", {}).get("language", "it")}
        projects.save(p)
    if req.engine != "test_synth":
        return _submit_ai_generation(p, req)
    s = p["settings"]
    seed = req.seed if req.seed is not None else random.randint(0, 2 ** 31 - 1)
    arrangement = build_arrangement(s["bpm"], s["key"], s["substyle"], s["structure"], seed=seed,
                                    include_vocals=req.mode == "full")

    async def runner(job: Job):
        def progress(frac: float, msg: str) -> None:
            memory_manager.set_stage(msg)
            jobs.update(job, 0.05 + frac * 0.85, msg)

        jobs.update(job, 0.02, "activating Test Synth node")
        async with memory_manager.activate("test_synth") as node:
            stems = await run_in_threadpool(node.render, arrangement, progress)
            memory_manager.set_stage("writing 24-bit stems")
            jobs.update(job, 0.93, "writing 24-bit stems")
            take = f"take{len(p.get('renders', [])) + 1}"
            await run_in_threadpool(projects.write_stems, p, stems, "test_synth", take)
        p.setdefault("renders", []).append({"take": take, "engine": req.engine, "mode": req.mode, "seed": seed})
        projects.save(p)
        return {"project": p, "seed": seed}

    return jobs.submit("generate", runner).public()


@router.post("/projects/{pid}/tracks")
async def import_track(pid: str, file: UploadFile = File(...)) -> dict:
    p = _project_or_404(pid)
    suffix = Path(file.filename or "audio.wav").suffix.lower()
    if suffix not in {".wav", ".flac", ".ogg", ".mp3", ".aiff", ".aif"}:
        raise HTTPException(400, "Formato non supportato")
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = Path(tmp.name)
    try:
        track = await run_in_threadpool(projects.add_imported_track, p, tmp_path, file.filename or "audio")
    except Exception as exc:
        raise HTTPException(400, f"Impossibile leggere il file audio: {exc}")
    finally:
        tmp_path.unlink(missing_ok=True)
    projects.save(p)
    return {"track": track, "project": p}


@router.delete("/projects/{pid}/tracks/{tid}")
async def delete_track(pid: str, tid: str) -> dict:
    p = _project_or_404(pid)
    p["tracks"] = [t for t in p["tracks"] if t["id"] != tid]
    return projects.save(p)


@router.post("/projects/{pid}/export")
async def export(pid: str, req: ExportRequest) -> Response:
    p = _project_or_404(pid)
    mixer = {k: v.model_dump() for k, v in req.mixer.items()}
    try:
        mix = await run_in_threadpool(mixdown.render_mix, p, mixer, req.master)
        data, mime = await run_in_threadpool(mixdown.encode, mix, req.format, req.bitrate)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    safe = re.sub(r"[^\w\-]+", "_", p["name"]).strip("_") or "morpheus"
    ext = "wav" if req.format == "wav" else "mp3"
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{safe}_mix.{ext}"'})
