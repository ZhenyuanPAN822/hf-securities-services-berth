"""Computation trace and response envelope.

Each analysis records the steps it actually performed (title, what happened, a few intermediate
numbers, elapsed time). The front end replays these steps while results load, and the Methods
panel shows them afterwards, so the path from raw data to result is visible.
"""
from __future__ import annotations

import math
import re
import time
from contextlib import contextmanager
from datetime import date, datetime

import numpy as np
import pandas as pd

from . import cache

LANGS = ("en", "zh", "es")


def L(lang: str, en: str, zh: str | None = None, es: str | None = None) -> str:
    """Pick the string for the request language; English is the fallback."""
    if lang == "zh" and zh is not None:
        return zh
    if lang == "es" and es is not None:
        return es
    return en


def norm_lang(lang: str | None) -> str:
    lang = (lang or "en").lower()
    if lang.startswith("zh"):
        return "zh"
    if lang.startswith("es"):
        return "es"
    return "en"


class Trace:
    def __init__(self, lang: str = "en"):
        self.lang = norm_lang(lang)
        self.steps: list[dict] = []
        self.t0 = time.perf_counter()
        self._collector = cache.collect_sources()
        self.sources = self._collector.__enter__()

    def t(self, en: str, zh: str | None = None, es: str | None = None) -> str:
        return L(self.lang, en, zh, es)

    @contextmanager
    def step(self, title: str, detail: str = "", kind: str = "compute"):
        """kind: data | clean | estimate | simulate | compute | validate. Add numbers via st['facts'][label] = value."""
        st = {"title": title, "detail": detail, "kind": kind, "facts": {}, "ms": 0.0}
        t = time.perf_counter()
        try:
            yield st
        finally:
            st["ms"] = round((time.perf_counter() - t) * 1000, 1)
            self.steps.append(st)

    def finish(self, data: dict, *, entity: dict | None = None, as_of: str | None = None,
               notes: list[str] | None = None) -> dict:
        """Standard envelope returned by every analysis endpoint."""
        self._collector.__exit__(None, None, None)
        srcs = [{k: m.get(k) for k in ("provider", "dataset", "cadence", "unit", "as_of", "retrieved_at",
                                       "status", "url", "rows")} for m in self.sources]
        return clean({"meta": {"entity": entity, "as_of": as_of, "lang": self.lang, "generated_at": cache.now_iso(),
                               "elapsed_ms": round((time.perf_counter() - self.t0) * 1000, 1),
                               "sources": srcs, "trace": self.steps, "notes": notes or []},
                      "data": {**data, "statement": minus(data["statement"])} if isinstance(data, dict) and "statement" in data else data})


_MINUS = re.compile(r"(?:(?<=^)|(?<=[\s(\[$:：（，,=。；、]))-(?=\d)")


def minus(text):
    """Typographic minus before a number in running text ("-1.8%" -> "−1.8%"); dates and ranges are left alone."""
    return _MINUS.sub("\u2212", text) if isinstance(text, str) else text


def clean(obj):
    """Make numpy / pandas objects JSON-safe. NaN and inf become None."""
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        return v if math.isfinite(v) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (pd.Timestamp, datetime, date)):
        return obj.isoformat()[:10] if not isinstance(obj, datetime) or obj.time().isoformat() == "00:00:00" else obj.isoformat()
    if isinstance(obj, dict):
        return {str(k) if not isinstance(k, (pd.Timestamp, datetime, date)) else clean(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [clean(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [clean(v) for v in obj.tolist()]
    if isinstance(obj, pd.Series):
        return [clean(v) for v in obj.tolist()]
    if isinstance(obj, pd.DataFrame):
        return [clean(r) for r in obj.to_dict(orient="records")]
    if obj is pd.NaT:
        return None
    try:
        if pd.isna(obj):
            return None
    except (TypeError, ValueError):
        pass
    return str(obj)


def series_points(s: pd.Series, digits: int | None = None) -> list[list]:
    """[[iso_date, value], ...] for ECharts time axes. NaNs dropped."""
    s = s.dropna()
    vals = s.round(digits) if digits is not None else s
    return [[d.isoformat()[:10], float(v)] for d, v in zip(s.index, vals)]
