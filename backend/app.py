"""Berth API. Each analytics module contributes a router; platform endpoints live in modules/platform.py."""
from __future__ import annotations

import importlib
import os
import pkgutil
import traceback

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .core import collector, public, runtime
from .core.http import BadInput, NotFound, SourceError
from .core.paths import ROOT

runtime.preload()  # before any request thread exists
runtime.keep_worker_threads()

app = FastAPI(title="Berth", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.exception_handler(SourceError)
async def source_error(_: Request, exc: SourceError):
    return JSONResponse(status_code=503, content={"error": "source_unavailable", "detail": str(exc)})


@app.exception_handler(NotFound)
async def not_found(_: Request, exc: NotFound):
    return JSONResponse(status_code=404, content={"error": "not_found", "detail": str(exc)})


@app.exception_handler(BadInput)
async def bad_input(_: Request, exc: BadInput):
    return JSONResponse(status_code=422, content={"error": "bad_input", "detail": str(exc)})


@app.exception_handler(Exception)
async def any_error(_: Request, exc: Exception):
    traceback.print_exc()
    return JSONResponse(status_code=500, content={"error": "internal", "detail": f"{type(exc).__name__}: {str(exc)[:300]}"})


@app.on_event("startup")
async def _startup() -> None:
    import anyio
    anyio.to_thread.current_default_thread_limiter().total_tokens = public.THREADS if public.ENABLED else 64
    if public.ENABLED:
        public.start_warmer()
    if public.ENABLED or os.environ.get("BERTH_COLLECT"):
        collector.start()


LOADED: list[str] = []


def _load_modules() -> None:
    from . import modules
    for info in pkgutil.iter_modules(modules.__path__):
        if info.name.startswith("_"):
            continue
        try:
            mod = importlib.import_module(f"{modules.__name__}.{info.name}")
            router = getattr(mod, "router", None)
            if router is not None:
                app.include_router(router)
                LOADED.append(info.name)
        except Exception:  # a broken module must not take the service down
            traceback.print_exc()


_load_modules()

_DIST = ROOT / "dist"
if (_DIST / "index.html").exists() and (public.ENABLED or os.environ.get("BERTH_SERVE_UI")):
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="ui")

if public.ENABLED:
    app.add_middleware(public.Guard)
