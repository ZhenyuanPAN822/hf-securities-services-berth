"""Disk cache with per-dataset freshness metadata.

Every dataset is stored as <key>.parquet (frames) or <key>.json (objects) plus <key>.meta.json.
The meta files are the single registry behind the Data page: provider, dataset, cadence,
when it was retrieved, the latest observation it contains, and whether the last refresh failed.
A failed refresh never discards the previous copy; the copy is served and marked stale.
"""
from __future__ import annotations

import contextvars
import hashlib
import json
import os
import re
import threading
from datetime import datetime, timezone
from typing import Any, Callable

import pandas as pd

from . import public
from .http import BadInput, NotFound, SourceError
from .paths import CACHE

_locks: dict[str, threading.RLock] = {}  # re-entrant: a fetch may read its own key without hanging
_locks_guard = threading.Lock()
_used: contextvars.ContextVar[list | None] = contextvars.ContextVar("berth_used_sources", default=None)


def _lock(key: str) -> threading.RLock:
    with _locks_guard:
        return _locks.setdefault(key, threading.RLock())


def safe_key(*parts: Any) -> str:
    raw = "__".join(str(p) for p in parts)
    clean = re.sub(r"[^A-Za-z0-9_.-]+", "-", raw)[:110]
    if clean != raw:
        clean += "-" + hashlib.sha1(raw.encode()).hexdigest()[:10]
    return clean


def fields_hash(fields) -> str:
    return hashlib.sha1(",".join(sorted(fields)).encode()).hexdigest()[:10]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _age_hours(meta: dict) -> float:
    try:
        t = datetime.fromisoformat(meta["retrieved_at"])
        return (datetime.now(timezone.utc) - t).total_seconds() / 3600
    except Exception:
        return 1e9


def _write_atomic(path, writer: Callable[[str], None]) -> None:
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    writer(tmp)
    os.replace(tmp, path)


def read_meta(key: str) -> dict | None:
    p = CACHE / f"{key}.meta.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _note(meta: dict | None) -> None:
    bucket = _used.get()
    if bucket is not None and meta is not None and meta.get("registry", True):  # internal panels are not sources
        if not any(m.get("key") == meta.get("key") for m in bucket):
            bucket.append(meta)


def note_cached(*keys: str) -> None:
    """Record datasets already on disk as sources of the current request (for panels built from them)."""
    for key in keys:
        try:
            _note(json.loads((CACHE / f"{key}.meta.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass


def note_source(meta: dict) -> None:
    """Record a source by hand (used after thread pools, where the context is not inherited)."""
    _note(meta)


class collect_sources:
    """with collect_sources() as used: ...  -> list of meta dicts touched by the block."""

    def __enter__(self):
        self.bucket: list = []
        self.token = _used.set(self.bucket)
        return self.bucket

    def __exit__(self, *exc):
        _used.reset(self.token)
        return False


def _as_of_frame(df: pd.DataFrame) -> str | None:
    try:
        if isinstance(df.index, pd.DatetimeIndex) and len(df.index):
            return df.index.max().date().isoformat()
        for col in ("date", "REPDTE", "end"):
            if col in df.columns and len(df):
                v = pd.to_datetime(df[col].astype(str), errors="coerce").max()
                if pd.notna(v):
                    return v.date().isoformat()
    except Exception:
        pass
    return None


def _latest_in_family(family: str, kind: str):
    """Most recent stored copy whose meta names this family (the same result under an earlier data stamp or version)."""
    best = None
    for mp in CACHE.glob("*.meta.json"):
        try:
            m = json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if m.get("family") != family or not m.get("key"):
            continue
        dp = CACHE / (f"{m['key']}.parquet" if kind == "frame" else f"{m['key']}.json")
        if dp.exists() and (best is None or str(m.get("retrieved_at", "")) > str(best[0].get("retrieved_at", ""))):
            best = (m, dp)
    return best


def cached(key: str, ttl_hours: float, fetch: Callable[[], Any], *, kind: str = "frame",
           provider: str = "", dataset: str = "", cadence: str = "", url: str = "",
           unit: str = "", force: bool = False, as_of: Callable[[Any], str | None] | None = None,
           registry: bool = True, family: str = "") -> Any:
    """Return a cached frame/object, refreshing it when older than ttl_hours.

    kind: "frame" (parquet) or "json". registry=False hides internal shards from the Data page.
    family: results whose key embeds a data stamp or code version share a family. On the public site, when a new
    key has no copy yet, the latest copy in the family is served and the new key is computed in the background.
    """
    data_path = CACHE / (f"{key}.parquet" if kind == "frame" else f"{key}.json")
    meta_path = CACHE / f"{key}.meta.json"
    lock = _lock(key)
    if not lock.acquire(timeout=0.25):
        # Another request is refreshing this dataset. Serve the copy on disk instead of queueing behind
        # it, so a slow refresh cannot tie up every worker thread; wait only when there is no copy yet.
        meta = read_meta(key)
        if not force and meta and data_path.exists():
            try:
                obj = _load(data_path, kind)
                _note(meta)
                return obj
            except Exception:
                pass
        lock.acquire()
    try:
        meta = read_meta(key)
        if not force and meta and data_path.exists() and _age_hours(meta) < ttl_hours and meta.get("status") == "ok":
            _note(meta)
            return _load(data_path, kind)
        if public.ENABLED and not force and not public.refreshing.get() and meta and data_path.exists():
            # Public site: serve the copy on disk now and refresh it in the background.
            try:
                obj = _load(data_path, kind)
            except Exception:
                obj = None
            if obj is not None:
                last = meta.get("last_attempt")
                recent_failure = bool(last) and _age_hours({"retrieved_at": last}) < public.RETRY_HOURS
                if not recent_failure:
                    public.schedule(key, lambda: cached(key, ttl_hours, fetch, kind=kind, provider=provider, dataset=dataset,
                                                        cadence=cadence, url=url, unit=unit, force=True, as_of=as_of,
                                                        registry=registry))
                _note(meta)
                return obj
        if public.ENABLED and family and not force and not public.refreshing.get() and not data_path.exists():
            prev = _latest_in_family(family, kind)
            if prev is not None:
                try:
                    obj = _load(prev[1], kind)
                except Exception:
                    obj = None
                if obj is not None:
                    public.schedule(key, lambda: cached(key, ttl_hours, fetch, kind=kind, provider=provider, dataset=dataset,
                                                        cadence=cadence, url=url, unit=unit, force=True, as_of=as_of,
                                                        registry=registry, family=family))
                    _note(prev[0])
                    return obj
        try:
            obj = fetch()
            if kind == "frame":
                if not isinstance(obj, pd.DataFrame) or obj.empty:
                    raise SourceError(f"{dataset or key}: empty result")
                _write_atomic(data_path, lambda p: obj.to_parquet(p))
                rows = int(len(obj))
                asof = as_of(obj) if as_of else _as_of_frame(obj)
            else:
                _write_atomic(data_path, lambda p: open(p, "w", encoding="utf-8").write(json.dumps(obj)))
                rows = len(obj) if hasattr(obj, "__len__") else 1
                asof = as_of(obj) if as_of else None
            meta = {"key": key, "provider": provider, "dataset": dataset, "cadence": cadence, "url": url,
                    "unit": unit, "retrieved_at": now_iso(), "as_of": asof, "rows": rows, "status": "ok",
                    "ttl_hours": ttl_hours, "registry": registry, "error": None, "family": family or None}
            _write_atomic(meta_path, lambda p: open(p, "w", encoding="utf-8").write(json.dumps(meta)))
            _note(meta)
            return obj
        except Exception as exc:  # serve the previous copy if there is one
            if meta and data_path.exists():
                meta = dict(meta, status="stale", error=f"{type(exc).__name__}: {str(exc)[:160]}",
                            last_attempt=now_iso())
                _write_atomic(meta_path, lambda p: open(p, "w", encoding="utf-8").write(json.dumps(meta)))
                _note(meta)
                return _load(data_path, kind)
            if isinstance(exc, (SourceError, NotFound, BadInput)):
                raise
            raise SourceError(f"{dataset or key}: {type(exc).__name__}: {str(exc)[:200]}") from exc
    finally:
        lock.release()


def _load(path, kind):
    if kind == "frame":
        return pd.read_parquet(path)
    return json.loads(path.read_text(encoding="utf-8"))


def registry() -> list[dict]:
    """All datasets visible on the Data page, newest retrieval first, with computed age."""
    out = []
    for p in CACHE.glob("*.meta.json"):
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not m.get("registry", True):
            continue
        age = _age_hours(m)
        m["age_hours"] = round(age, 2)
        m["fresh"] = m.get("status") == "ok" and age < float(m.get("ttl_hours") or 0) * 2 + 1
        out.append(m)
    out.sort(key=lambda m: m.get("retrieved_at") or "", reverse=True)
    return out
