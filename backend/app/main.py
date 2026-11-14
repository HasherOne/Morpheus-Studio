from __future__ import annotations

import asyncio
import contextlib
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .api.routes import router
from .core.events import bus
from .core.memory_manager import memory_manager
from .core.nodes import register_all
from .core.telemetry import telemetry


async def _telemetry_pump() -> None:
    loop = asyncio.get_running_loop()
    while True:
        sample = await loop.run_in_executor(None, telemetry.sample)
        bus.publish({
            "type": "telemetry",
            **sample,
            "active_node": memory_manager.active_node,
            "stage": memory_manager.snapshot()["stage"],
        })
        await asyncio.sleep(config.TELEMETRY_INTERVAL_S)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    bus.bind_loop(asyncio.get_running_loop())
    register_all()
    pump = asyncio.create_task(_telemetry_pump())
    yield
    pump.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await pump


app = FastAPI(title="Morpheus Studio", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
app.mount("/media/projects", StaticFiles(directory=config.PROJECTS_DIR), name="media")


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    q = bus.subscribe()
    try:
        await ws.send_json({"type": "hello", "nodes": memory_manager.snapshot()})
        while True:
            msg = await q.get()
            await ws.send_json(msg)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        bus.unsubscribe(q)


if config.FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        target = config.FRONTEND_DIST / path
        if path and target.is_file():
            return FileResponse(target)
        return FileResponse(config.FRONTEND_DIST / "index.html")
