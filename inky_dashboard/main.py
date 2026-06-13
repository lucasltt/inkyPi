from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import load_config, save_config
from .display import DisplayUnavailable, VALID_REFRESH_MODES, clear_with_timeout, sleep_with_timeout, update_with_timeout
from .logs import log
from .plugins import discover_plugins
from .rendering import render_dashboard, save_preview
from .scheduler import scheduler


ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"

app = FastAPI(title="Inky Dashboard")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.on_event("startup")
def start_scheduler() -> None:
    scheduler.start()


@app.on_event("shutdown")
def stop_scheduler() -> None:
    scheduler.stop()


class ConfigPayload(BaseModel):
    config: dict[str, Any]


class RefreshPayload(BaseModel):
    mode: str = "full"
    partial_box: tuple[int, int, int, int] | None = None


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
def status() -> dict[str, Any]:
    config = load_config()
    return {
        "config": config,
        "plugins": [
            {
                "id": plugin.plugin_id,
                "name": plugin.name,
                "description": plugin.description,
                "default_config": plugin.default_config,
            }
            for plugin in discover_plugins()
        ],
        "auto_update": scheduler.state(),
        "logs": log.items(),
    }


@app.put("/api/config")
def update_config(payload: ConfigPayload) -> dict[str, Any]:
    save_config(payload.config)
    log.add("info", "Configuração salva.")
    return {"config": load_config()}


@app.post("/api/render")
def render_preview() -> dict[str, Any]:
    try:
        image, metadata = render_dashboard(load_config())
        path = save_preview(image)
    except Exception as exc:
        log.add("error", f"Falha ao renderizar: {exc}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    log.add("info", "Preview renderizado.")
    return {"preview": "/api/preview", "metadata": metadata, "path": str(path)}


@app.get("/api/preview")
def preview() -> FileResponse:
    path = ROOT / "data" / "renders" / "latest.png"
    if not path.exists():
        image, _ = render_dashboard(load_config())
        save_preview(image)
    return FileResponse(path)


@app.post("/api/display/update")
def update_display(payload: RefreshPayload) -> dict[str, Any]:
    if payload.mode not in VALID_REFRESH_MODES:
        raise HTTPException(status_code=400, detail=f"Modo inválido: {payload.mode}")
    try:
        image, metadata = render_dashboard(load_config())
        save_preview(image)
        effective_mode = update_with_timeout(image, payload.mode, payload.partial_box)
    except DisplayUnavailable as exc:
        log.add("error", str(exc))
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        log.add("error", f"Falha no display: {exc}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    log.add("info", f"Display atualizado em modo {effective_mode}.")
    return {"mode": effective_mode, "metadata": metadata}


@app.post("/api/display/clear")
def clear_display() -> dict[str, str]:
    try:
        clear_with_timeout()
    except DisplayUnavailable as exc:
        log.add("error", str(exc))
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        log.add("error", f"Falha ao limpar display: {exc}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    log.add("info", "Display limpo.")
    return {"status": "ok"}


@app.post("/api/display/sleep")
def sleep_display() -> dict[str, str]:
    try:
        sleep_with_timeout()
    except DisplayUnavailable as exc:
        log.add("error", str(exc))
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        log.add("error", f"Falha ao colocar display em sleep: {exc}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    log.add("info", "Display em sleep.")
    return {"status": "ok"}
