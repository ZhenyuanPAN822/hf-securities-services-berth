"""Model cards: one record per quantitative model, stating what it is, how it was estimated and how well it holds up.

A module registers a card with @model_card(...). The function receives (lang) and returns the fields below,
computed from live estimates (not typed in by hand):

  name          str   what the model is, as a noun phrase
  kind          str   estimation | valuation | simulation | forecast | measurement | rule
  tier          str   baseline | reference | enhanced
  purpose       str   one sentence: what it produces and where the page uses it
  spec          list[str]   one to three equations in LaTeX
  symbols       list[[tex, meaning]]
  estimation    dict  {"method": str, "sample": str, "n": int | None}
  coefficients  list[dict]  {"name", "tex"?, "value", "se"?, "t"?, "p"?, "unit"?}
  fit           list[dict]  headline statistics: {"label", "value", "digits"?, "unit"?, "baseline"?, "baseline_label"?, "note"?}
  diagnostics   list[dict]  {"label", "value", "digits"?, "unit"?, "note"?}
  chart         dict  {"type": "scatter"|"line"|"bar", "title", "x_label"?, "y_label"?, "series": [{"name", "data"}], "identity"?}
  experiment    str   id of the registered comparison that scores it
  source        dict  {"authors", "year", "title", "venue", "url"}
  limits        str   one sentence on what the model does not capture
"""
from __future__ import annotations

import traceback
from typing import Callable

from . import cache, experiments
from .trace import clean, norm_lang

_REGISTRY: dict[str, dict] = {}
VERSION = "1"


def model_card(id_: str, module: str, order: int = 100):
    def wrap(fn: Callable[[str], dict]):
        _REGISTRY[id_] = {"id": id_, "module": module, "order": order, "fn": fn}
        return fn
    return wrap


def ids(module: str | None = None) -> list[str]:
    rows = [r for r in _REGISTRY.values() if module in (None, r["module"])]
    return [r["id"] for r in sorted(rows, key=lambda r: (r["module"], r["order"], r["id"]))]


def _attach_experiment(card: dict, lang: str) -> None:
    eid = card.get("experiment")
    if not eid or eid not in experiments.ids():
        return
    if cache.read_meta(experiments.cache_key(eid, lang)) is None:
        card["validation"] = {"id": eid, "status": "not_run"}
        return
    res = experiments.run(eid, lang)
    card["validation"] = {k: res.get(k) for k in ("status", "verdict", "title", "metric", "baseline", "challenger",
                                                  "improvement_pct", "sample", "evidence", "comparisons", "role")}
    card["validation"]["id"] = eid


def card(id_: str, lang: str = "en", force: bool = False) -> dict:
    lang = norm_lang(lang)
    spec = _REGISTRY[id_]

    def fetch():
        try:
            out = dict(spec["fn"](lang) or {})
            out["status"] = "ok"
        except Exception as exc:
            traceback.print_exc()
            out = {"status": "error", "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
        out.update({"id": id_, "module": spec["module"]})
        return clean(out)
    from .store import data_stamp
    import sys
    module_version = getattr(sys.modules.get(spec["fn"].__module__), "VERSION", "v0")   # the defining module's code version
    out = dict(cache.cached(cache.safe_key("modelcard", VERSION, id_, lang, data_stamp(), module_version), 12, fetch, kind="json", registry=False,
                            provider="Models", dataset=id_, force=force, family=cache.safe_key("modelcard", id_, lang)))
    _attach_experiment(out, lang)
    return out


def cards(lang: str = "en", module: str | None = None, force: bool = False) -> list[dict]:
    return [card(i, lang, force) for i in ids(module)]
