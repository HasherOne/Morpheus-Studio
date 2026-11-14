from __future__ import annotations

import random
import re
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from ..core.jobs import Job, jobs
from ..core.memory_manager import memory_manager
from ..core.telemetry import telemetry
from ..core.torch_utils import configure_ada_lovelace
from ..music import presets
from ..music.synth import build_arrangement
from ..services import mixdown, projects
from .schemas import ExportRequest, GenerateRequest, ProbeRequest, ProjectCreate, ProjectUpdate, StyleSettings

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


@router.post("/projects/{pid}/generate")
async def generate(pid: str, req: GenerateRequest) -> dict:
    p = _project_or_404(pid)
    if req.settings is not None:
        p["settings"] = _settings_dict(req.settings)
        projects.save(p)
    if req.engine != "test_synth":
        raise HTTPException(400, f"Engine '{req.engine}' arriva nello Step 3. Usa 'test_synth'.")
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
