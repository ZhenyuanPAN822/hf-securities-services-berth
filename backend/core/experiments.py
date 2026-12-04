"""Registry of model-comparison experiments (baseline vs challenger, scored on realised data).

A module registers an experiment with @experiment(...). The function receives (lang) and returns
the fields listed in RESULT_KEYS. Results are cached on disk because several experiments download
bank panels and re-estimate models; the scorecard reads the cache and can force a re-run.

Verdict rules are fixed here so every module reports on the same scale:
  improved       challenger better on the stated metric AND the interval / test excludes "no difference"
  inconclusive   challenger better, but the difference is not distinguishable from zero
  not_improved   challenger no better than the baseline
  not_a_test     the comparison is a model-based comparison or a measurement, which carries no verdict

A result may also carry `comparisons`, the two questions most comparisons answer, each with its own outcome:
  ingredient    the model with the paper's addition against the same model without it
  naive         the full model against a naive alternative (no change, last value, a historical mean)
and `role`: "forecast" when the model's job is to forecast (the single verdict follows the naive comparison) or
"what_if" when its job is to answer a scenario question (the single verdict follows the ingredient comparison).
Build each entry with `comparison(...)` so outcomes are decided by the same rule as the verdict, and take `verdict`,
`baseline`, `challenger` and `improvement_pct` from `headline(...)` so they follow the primary entry.

Every comparison states what kind of evidence it is:
  oos_panel     forecasts scored out of sample over many periods
  oos_event     prediction of one historical episode from data before it
  replication   re-estimation of a published coefficient
  model_based   policies or models compared inside a simulation model
  measurement   an accounting decomposition or other measurement
"""
from __future__ import annotations

import time
import traceback
from typing import Callable

from . import cache
from .trace import clean, minus, norm_lang

RESULT_KEYS = ("question", "baseline", "challenger", "metric", "sample", "finding")
EVIDENCE = ("oos_panel", "oos_event", "replication", "model_based", "measurement")
TESTED = ("oos_panel", "oos_event", "replication")        # kinds of evidence that carry a verdict
LEVEL = 0.10                                               # significance level behind every verdict
_REGISTRY: dict[str, dict] = {}
_NOTES: dict[str, dict] = {}


def annotate(id_: str, evidence: str | None = None, family: str | None = None) -> None:
    """Record the kind of evidence behind a comparison and, where several challengers are scored on the same
    data, the family they belong to."""
    if evidence is not None and evidence not in EVIDENCE:
        raise ValueError(f"unknown evidence type {evidence!r}")
    note = _NOTES.setdefault(id_, {})
    if evidence is not None:
        note["evidence"] = evidence
    if family is not None:
        note["family"] = family


def _apply_notes(res: dict, lang: str) -> dict:
    note = _NOTES.get(res.get("id"), {})
    out = dict(res)
    out["evidence"] = note.get("evidence") or out.get("evidence") or "oos_panel"
    if note.get("family"):
        out["family"] = note["family"]
    for k in ("finding", "sample"):
        if isinstance(out.get(k), str):
            out[k] = minus(out[k])
    if out.get("status") == "ok" and out["evidence"] not in TESTED:
        out["verdict_within_model"] = out.get("verdict")
        out["verdict"] = "not_a_test"
    return out


def experiment(id_: str, module: str, title: dict, paper: dict | None = None, order: int = 100):
    """title: {'en':..,'zh':..,'es':..}. paper: {'authors','title','venue','year','url'} when the challenger
    comes from a specific publication."""
    def wrap(fn: Callable[[str], dict]):
        _REGISTRY[id_] = {"id": id_, "module": module, "title": title, "paper": paper, "fn": fn, "order": order}
        return fn
    return wrap


def verdict(baseline_value: float, challenger_value: float, lower_is_better: bool,
            ci: tuple | None = None, p_value: float | None = None) -> str:
    """ci is the interval of (challenger - baseline) on the metric; p_value from a paired test."""
    if baseline_value is None or challenger_value is None:
        return "inconclusive"
    better = challenger_value < baseline_value if lower_is_better else challenger_value > baseline_value
    if not better:
        return "not_improved"
    if ci is not None and ci[0] is not None and ci[1] is not None:
        excludes_zero = ci[1] < 0 if lower_is_better else ci[0] > 0
        return "improved" if excludes_zero else "inconclusive"
    if p_value is not None:
        return "improved" if p_value < 0.10 else "inconclusive"
    return "inconclusive"


def comparison(kind: str, label: str, reference: dict, model: dict, unit: str = "", lower_is_better: bool = True,
               ci: tuple | None = None, p_value: float | None = None, test: str | None = None,
               by_construction: bool = False) -> dict:
    """One entry of `comparisons`. kind: "ingredient" or "naive". reference and model: {"name", "value", "digits"?}.
    ci is the interval of (model - reference) on the metric; p_value comes from a paired test. by_construction marks a
    comparison the model wins almost by construction: it is shown with its numbers and outcome "not_a_test"."""
    if kind not in ("ingredient", "naive"):
        raise ValueError(f"unknown comparison kind {kind!r}")
    return {"kind": kind, "label": label, "reference": reference, "model": model, "unit": unit,
            "lower_is_better": lower_is_better, "test": test,
            "outcome": "not_a_test" if by_construction else verdict(reference.get("value"), model.get("value"), lower_is_better, ci=ci, p_value=p_value),
            "change_pct": improvement_pct(reference.get("value"), model.get("value"), lower_is_better)}


def primary(comparisons: list[dict] | None, role: str = "forecast") -> dict | None:
    """The entry of `comparisons` that carries the single verdict: the naive entry for a forecast, the last
    ingredient entry for a what-if model; where a result has entries of one kind only, the last of those."""
    comps = list(comparisons or [])
    want = "ingredient" if role == "what_if" else "naive"
    pick = [c for c in comps if c.get("kind") == want] or comps
    return pick[-1] if pick else None


def headline(comparisons: list[dict], role: str = "forecast") -> dict:
    """Result fields that follow from `comparisons` and `role`: both of them, with the primary entry marked, and
    `verdict`, `baseline`, `challenger` and `improvement_pct` taken from that entry."""
    if role not in ("forecast", "what_if"):
        raise ValueError(f"unknown role {role!r}")
    p = primary(comparisons, role)
    if p is None:
        raise ValueError("no comparison to take the verdict from")
    return {"comparisons": [dict(c, primary=c is p) for c in comparisons], "role": role, "verdict": p["outcome"],
            "baseline": p["reference"], "challenger": p["model"], "improvement_pct": p["change_pct"]}


def improvement_pct(baseline_value: float, challenger_value: float, lower_is_better: bool) -> float | None:
    if not baseline_value:
        return None
    change = (baseline_value - challenger_value) / abs(baseline_value)
    return float(100 * (change if lower_is_better else -change))


def ids() -> list[str]:
    return [e["id"] for e in sorted(_REGISTRY.values(), key=lambda e: (e["order"], e["id"]))]


def cache_key(id_: str, lang: str) -> str:
    """Stored result of one comparison; the key changes when the stored market data changes or when the module that
    defines the comparison changes its VERSION."""
    import sys
    from .store import data_stamp
    module = _REGISTRY[id_]["fn"].__module__ if id_ in _REGISTRY else ""
    version = getattr(sys.modules.get(module), "VERSION", "v0")
    return cache.safe_key("experiment", id_, norm_lang(lang), data_stamp(), version)


def run(id_: str, lang: str = "en", force: bool = False) -> dict:
    lang = norm_lang(lang)
    spec = _REGISTRY[id_]

    def fetch():
        t = time.perf_counter()
        try:
            res = spec["fn"](lang) or {}
            res["status"] = "ok"
        except Exception as exc:
            traceback.print_exc()
            res = {"status": "error", "error": f"{type(exc).__name__}: {str(exc)[:240]}"}
        res.update({"id": id_, "module": spec["module"], "title": spec["title"].get(lang, spec["title"]["en"]),
                    "paper": spec["paper"], "run_at": cache.now_iso(),
                    "elapsed_s": round(time.perf_counter() - t, 1)})
        return clean(res)
    res = cache.cached(cache_key(id_, lang), 24 * 3, fetch, kind="json", registry=False,
                       provider="Model lab", dataset=id_, force=force, family=cache.safe_key("experiment", id_, norm_lang(lang)))
    res = dict(res)
    res["title"] = spec["title"].get(lang, spec["title"]["en"])
    return _apply_notes(res, lang)


def scorecard(lang: str = "en", force: bool = False, only_cached: bool = False, module: str | None = None) -> list[dict]:
    out = []
    for id_ in ids():
        if module and _REGISTRY[id_]["module"] != module:
            continue
        if only_cached and cache.read_meta(cache_key(id_, lang)) is None:
            spec = _REGISTRY[id_]
            out.append(_apply_notes({"id": id_, "module": spec["module"], "status": "not_run", "paper": spec["paper"],
                                     "title": spec["title"].get(norm_lang(lang), spec["title"]["en"])}, norm_lang(lang)))
            continue
        out.append(run(id_, lang, force))
    return out


def holm(p_values: dict[str, float | None]) -> dict[str, float | None]:
    """Holm step-down adjustment for a family of comparisons scored on the same data. Returns adjusted p-values."""
    items = sorted(((k, v) for k, v in p_values.items() if v is not None), key=lambda kv: kv[1])
    m, out, running = len(items), {k: None for k in p_values}, 0.0
    for j, (k, v) in enumerate(items):
        running = max(running, min(1.0, (m - j) * v))
        out[k] = running
    return out
