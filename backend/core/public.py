"""Running the service as a public website (set BERTH_PUBLIC=1).

Two things change when the platform faces the open internet:

* Visitors never wait for a refresh. When a cached result has aged out, the copy on disk is served at once
  and the refresh is queued; one background thread works through the queue, one dataset at a time.
* A warmer thread requests every page in both languages shortly after start-up and every few hours after that,
  so the results a visitor is most likely to open are always on disk.

The query parameters that force a recomputation (force, run) are ignored.
"""
from __future__ import annotations

import contextvars
import os
import queue
import secrets
import threading
import time
import traceback
import urllib.request
from datetime import date

ENABLED = os.environ.get("BERTH_PUBLIC", "") not in ("", "0")
PORT = int(os.environ.get("BERTH_PORT", "8771"))
THREADS = int(os.environ.get("BERTH_THREADS", "12"))
WARM_HOURS = float(os.environ.get("BERTH_WARM_HOURS", "6"))
RETRY_HOURS = 1.0  # a failed refresh is not retried sooner than this

WARM_TOKEN = secrets.token_hex(16)
# True while the current request or thread is the one that should recompute (warmer, refresh queue)
refreshing: contextvars.ContextVar[bool] = contextvars.ContextVar("berth_refreshing", default=False)

# ---------------------------------------------------------------- background refresh queue
_q: "queue.Queue[tuple[str, object]]" = queue.Queue()
_pending: set[str] = set()
_pending_lock = threading.Lock()
_worker_started = False


def _worker() -> None:
    while True:
        key, job = _q.get()
        token = refreshing.set(True)
        try:
            job()
        except Exception:
            traceback.print_exc()
        finally:
            refreshing.reset(token)
            with _pending_lock:
                _pending.discard(key)


def schedule(key: str, job) -> None:
    """Queue a refresh of one cache key, once, however many visitors asked for it meanwhile."""
    global _worker_started
    with _pending_lock:
        if key in _pending:
            return
        _pending.add(key)
        if not _worker_started:
            threading.Thread(target=_worker, name="berth-refresh", daemon=True).start()
            _worker_started = True
    _q.put((key, job))


def queued() -> int:
    with _pending_lock:
        return len(_pending)


# ---------------------------------------------------------------- ASGI guard
_DROP = (b"force", b"run")


class Guard:
    """Strip recompute parameters and mark warmer requests."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        qs = scope.get("query_string") or b""
        if qs:
            kept = [p for p in qs.split(b"&") if p.split(b"=", 1)[0] not in _DROP]
            scope = dict(scope, query_string=b"&".join(kept))
        token = None
        for k, v in scope.get("headers") or []:
            if k == b"x-berth-warm" and v.decode(errors="ignore") == WARM_TOKEN:
                token = refreshing.set(True)
        try:
            await self.app(scope, receive, send)
        finally:
            if token is not None:
                refreshing.reset(token)


# ---------------------------------------------------------------- warmer
# Every request the pages make on load, with their default settings.
WARM_PATHS = [
    "overview/strip", "overview/summary", "funds/summary", "funds/fee", "trustee/summary", "trustee/fee_check", "trustee/limits",
    "trustee/nav_error", "custody/summary", "custody/displacement", "connect/summary", "cash/summary", "cash/nii",
    "settlement/summary", "settlement/t1", "sources", "models/cards", "lab/scorecard",
] + [f"findings?page={p}" for p in ("funds", "trustee", "custody", "connect", "cash", "settlement")]


def _warm_once() -> tuple[int, int, float]:
    t0, ok, failed = time.time(), 0, 0
    for lang in ("en", "zh"):
        for path in WARM_PATHS:
            sep = "&" if "?" in path else "?"
            req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/{path}{sep}lang={lang}",
                                         headers={"X-Berth-Warm": WARM_TOKEN})
            try:
                with urllib.request.urlopen(req, timeout=300) as r:   # a slow source must not hold up the rest of the pass
                    r.read()
                ok += 1
            except Exception as exc:
                failed += 1
                print(f"[warm] {path} {lang}: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
    return ok, failed, time.time() - t0


def _warm_loop() -> None:
    time.sleep(20)
    while True:
        ok, failed, secs = _warm_once()
        print(f"[warm] {ok} requests served, {failed} failed, {secs:.0f}s", flush=True)
        time.sleep(WARM_HOURS * 3600)


def start_warmer() -> None:
    threading.Thread(target=_warm_loop, name="berth-warm", daemon=True).start()
