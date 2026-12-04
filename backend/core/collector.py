"""Daily collection of the datasets whose public history is short (HKEXnews looks back 12 months; HKEX keeps
about one month of quotation sheets). Runs in one background thread on the public site, or when BERTH_COLLECT=1.

Schedule (Hong Kong time): quotation sheet, Southbound shareholding and the Tracker Fund's daily summary every
weekday evening, plus any SFC short-position week not yet held; the CCASS snapshot of the tracked universe on the
last weekday of each month and every Friday.
"""
from __future__ import annotations

import threading
import time
import traceback
from datetime import datetime, timedelta, timezone

from . import store

HKT = timezone(timedelta(hours=8))
_started = False
LOG: list[dict] = []


def _note(job: str, ok: bool, detail: str) -> None:
    LOG.append({"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "job": job, "ok": ok, "detail": detail})
    del LOG[:-50]


def run_once(now: datetime | None = None) -> None:
    now = now or datetime.now(HKT)
    day = now.date() if now.hour >= 19 else (now - timedelta(days=1)).date()
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    jobs = (("quotes", lambda: store.collect_quotes(day)), ("southbound", lambda: store.collect_southbound(day)),
            ("trahk", lambda: store.collect_trahk(now.date())), ("short_positions", store.collect_shorts))
    for job, fn in jobs:
        try:
            _note(job, True, f"{day}: {fn()} rows")
        except Exception as exc:
            _note(job, False, f"{day}: {type(exc).__name__}: {str(exc)[:120]}")
    next_day = day + timedelta(days=1)
    month_end = next_day.month != day.month or (day.weekday() == 4 and (day + timedelta(days=3)).month != day.month)
    if day.weekday() == 4 or month_end:
        try:
            _note("ccass", True, f"{day}: {store.collect_ccass_snapshot(day)} stocks")
        except Exception as exc:
            traceback.print_exc()
            _note("ccass", False, f"{day}: {type(exc).__name__}: {str(exc)[:120]}")


def _loop() -> None:
    time.sleep(60)
    while True:
        run_once()
        time.sleep(6 * 3600)


def start() -> None:
    global _started
    if not _started:
        threading.Thread(target=_loop, name="berth-collect", daemon=True).start()
        _started = True
