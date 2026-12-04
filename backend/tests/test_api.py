"""Endpoint, unit and consistency tests. Run from berth/: .venv/bin/python -m pytest -q backend/tests"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.modules import funds, settlement, trustee

client = TestClient(app)

PAGES = [
    ("overview/summary", {}), ("funds/summary", {}), ("funds/fee", {}), ("funds/etf", {"code": "03033"}),
    ("trustee/summary", {}), ("trustee/fee_check", {}), ("trustee/limits", {}), ("trustee/limits", {"fund_definition": False}),
    ("trustee/nav_error", {}), ("trustee/nav_error", {"preset": "retail", "error_pct": -0.8, "days": 3}),
    ("custody/summary", {}), ("connect/summary", {}), ("cash/summary", {}), ("cash/nii", {}),
    ("settlement/summary", {}), ("settlement/t1", {}), ("settlement/t1", {"weekday": 4, "season": "summer"}),
]


@pytest.mark.parametrize("path,params", PAGES)
@pytest.mark.parametrize("lang", ["en", "zh"])
def test_endpoint_envelope(path, params, lang):
    r = client.get(f"/api/{path}", params={**params, "lang": lang})
    assert r.status_code == 200, r.text[:500]
    j = r.json()
    assert "data" in j and "meta" in j
    stmt = j["data"].get("statement")
    if stmt is not None:
        assert stmt.strip() and "nan" not in stmt.lower().split() and "None" not in stmt
    assert j["meta"]["lang"] == lang


# ---------------------------------------------------------------- fee engine
def test_tiered_fee_bands():
    t = funds.TRAHK_TIERS
    assert funds.tiered_fee(15e9, t) == pytest.approx(15e9 * 0.045 / 100)
    assert funds.tiered_fee(45e9, t) == pytest.approx(6.75e6 + 4.5e6 + 3e6)
    assert funds.tiered_fee(100e9, t) == pytest.approx(14.25e6 + 55e9 * 0.015 / 100)


def test_cap_crossover_at_187_5bn():
    t, c = funds.TRAHK_TIERS, funds.TRAHK_CAP
    assert funds.cap_binds(187.0e9, t, c) and not funds.cap_binds(188.0e9, t, c)
    assert funds.annual_fee(127.6e9, t, c) == pytest.approx(127.6e9 * 0.019 / 100)
    assert funds.marginal_rate(127.6e9, t, c) == c


def test_quarterly_cap_scales_accrual():
    idx = pd.date_range("2026-01-01", "2026-03-31", freq="D")
    nav = pd.Series(120e9, index=idx)
    acc = funds.accrue(nav, funds.TRAHK_TIERS, funds.TRAHK_CAP, funds.TRAHK_CAP_FROM)
    assert acc.sum() == pytest.approx(120e9 * 0.019 / 100 * len(idx) / 365, rel=1e-9)
    raw = funds.accrue(nav, funds.TRAHK_TIERS)
    assert raw.sum() > acc.sum()


def test_fee_replication_periods():
    rows = trustee.fee_replication()
    assert len(rows) == len(trustee.REPORTED_FEES)
    daily = [r for r in rows if r["regime"] == "daily"]
    assert daily and all(abs(r["error_pct"]) <= trustee.TOL for r in daily)


# ---------------------------------------------------------------- limits and pricing error
def test_basket_weights_sum_to_100():
    x, _ = trustee.trahk_weights()
    assert x["weight"].sum() == pytest.approx(100, abs=1e-6)
    assert (x["weight"] > 0).all()


def test_bond_issuers_cover_all_bonds():
    b, _, total = trustee.abf_holdings()
    assert b["issuer"].notna().all() and 80 <= len(b) <= 120
    assert 95 < b["weight"].sum() < 101


def test_nav_error_threshold():
    j = client.get("/api/trustee/nav_error", params={"preset": "retail", "error_pct": 0.5}).json()["data"]
    assert j["threshold"] == pytest.approx(20_000)
    assert j["reportable"] is True
    j = client.get("/api/trustee/nav_error", params={"preset": "retail", "error_pct": 0.4}).json()["data"]
    assert j["reportable"] is False


# ---------------------------------------------------------------- T+1 hours
def test_working_hours_counts_only_local_day():
    hk = ZoneInfo("Asia/Hong_Kong")
    a = datetime(2027, 1, 12, 16, 10, tzinfo=hk)
    b = datetime(2027, 1, 13, 15, 45, tzinfo=hk)
    assert settlement.working_hours(a, b, hk) == pytest.approx(110 / 60 + 6.75)


def test_t1_cuts_hours_everywhere():
    w = pd.DataFrame(settlement.windows(1, "winter")["rows"])
    p = w.pivot_table(index=["deadline", "zone"], columns="regime", values="hours")
    assert (p["T+1"] < p["T+2"]).all()
    assert p.loc[("fx", "ny"), "T+1"] == pytest.approx(9.0)


def test_friday_trade_settles_monday():
    w = settlement.windows(4, "winter")
    s = {r["regime"]: r["settle"] for r in w["rows"]}
    assert pd.Timestamp(s["T+1"]).weekday() == 0 and pd.Timestamp(s["T+2"]).weekday() == 1


# ---------------------------------------------------------------- consistency: overview cards agree with the pages
def test_overview_matches_pages():
    ov = client.get("/api/overview/summary").json()["data"]["cards"]
    tb = client.get("/api/trustee/summary").json()["data"]["kpis"]
    card = next(c for c in ov if c["page"] == "trustee")
    assert card["value"] == f"{tb['lead_share']:.1f}%"
    fee = client.get("/api/funds/fee").json()["data"]["at"]
    assert any(c["value"] == funds.money(fee["annual"], "en") for c in ov)


# ---------------------------------------------------------------- consistency: model cards agree with the pages and the lab
def test_model_cards_match_pages_and_lab():
    from backend.core import experiments
    first = client.get("/api/models/cards").json()["cards"]
    linked = {c["experiment"] for c in first if c.get("experiment") in experiments.ids()}
    for eid in linked:
        experiments.run(eid, "en")
    cards = {c["id"]: c for c in client.get("/api/models/cards").json()["cards"]}
    fit = lambda cid, i=0: cards[cid]["fit"][i]["value"]
    k = client.get("/api/custody/summary").json()["data"]["kpis"]
    assert fit("custody.footprint") == pytest.approx(k["focus_share"])
    assert fit("connect.share") == pytest.approx(client.get("/api/connect/summary").json()["data"]["kpis"]["share"])
    assert fit("funds.fee_engine") == pytest.approx(client.get("/api/funds/fee").json()["data"]["at"]["annual"] / 1e6)
    eq = client.get("/api/trustee/limits").json()["data"]["equity"]
    assert fit("trustee.limits") == pytest.approx(max(r["weight"] for r in eq["rows"]))
    rows = client.get("/api/custody/displacement").json()["data"]["rows"]
    assert fit("custody.displacement") == pytest.approx(next(r["beta"] for r in rows if r["group"] == "C00019"))
    # a card's validation block is the lab's result for the same experiment, not a copy made at another time
    checked = 0
    for c in cards.values():
        v = c.get("validation")
        if not v:
            continue
        assert v["status"] == "ok", (c["id"], v)
        res = client.get("/api/lab/experiment", params={"id": v["id"]}).json()
        for key in ("verdict", "baseline", "challenger", "comparisons", "sample"):
            assert v[key] == res.get(key), (c["id"], key)
        checked += 1
    assert checked == len(linked) >= 8


def test_calendar_flags_follow_cheung_luk_yip():
    from backend.modules import cash
    df = cash.daily()
    y = df[df.index.year == 2024]
    for month, flag, n in ((12, "YE", 5), (3, "QE", 3), (6, "QE", 3), (9, "QE", 3), (1, "ME", 3), (11, "ME", 3)):
        days = y[y.index.month == month]
        assert days[flag].sum() == n and days[flag].iloc[-n:].eq(1).all(), (month, flag)
    assert y[["YE", "QE", "ME"]].sum(axis=1).max() == 1
    for month, n in ((5, 3), (6, 15), (7, 15), (9, 7)):
        assert y[y.index.month == month]["DIV"].sum() == n
    assert df.loc[:"2023-11-21", "FINI"].eq(0).all() and df.loc["2023-11-22":, "FINI"].eq(1).all()


def test_scorecard_runs():
    r = client.get("/api/lab/scorecard").json()
    ids = {e["id"] for e in r["experiments"]}
    for x in ("trustee.fee_replication", "connect.replication", "settlement.t1_hours", "funds.etf_flows", "cash.hibor_forecast"):
        assert x in ids
    assert all(e["status"] in ("ok", "not_run") for e in r["experiments"]), [(e["id"], e.get("error")) for e in r["experiments"] if e["status"] == "error"]


# ---------------------------------------------------------------- collectors parse the published formats
def test_trahk_summary_parser_on_seed_file():
    import glob, os
    files = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "..", "..", "research", "sources", "funds", "trahk", "daily", "*.xlsx")))
    if not files:
        pytest.skip("research files not present")
    from backend.core.sources import filings
    with open(files[-1], "rb") as fh:
        rec, b = filings.parse_trahk(fh.read())
    assert rec["nav_per_unit"] > 0 and rec["units_outstanding"] > 1e9 and rec["aum_hkd"] > 1e10
    assert len(b) > 50 and b["code"].str.len().eq(5).all()


def test_live_files_merge_with_seed(tmp_path, monkeypatch):
    from backend.core import store
    t = funds.trahk()
    last = t.index.max()
    extra = pd.DataFrame([{"date": last + pd.Timedelta(days=3), "nav_per_unit": 1.0, "units_outstanding": 1.0, "aum_hkd": 1.0,
                           "premium_discount_pct": 0.0, "url": "x"}])
    (tmp_path / "trahk").mkdir()
    extra.to_parquet(tmp_path / "trahk" / "x_nav.parquet")
    monkeypatch.setattr(store, "LIVE", tmp_path)
    store.invalidate()
    try:
        assert funds.trahk().index.max() == last + pd.Timedelta(days=3)
    finally:
        monkeypatch.undo()
        store.invalidate()


# ---------------------------------------------------------------- bad input gets a readable 4xx, not a 500
@pytest.mark.parametrize("path,params,code", [
    ("funds/etf", {"code": "02823"}, 404),
    ("funds/fee", {"tiers": "abc"}, 422),
    ("funds/fee", {"move": -100}, 422),
    ("funds/fee", {"since": "xx"}, 422),
    ("trustee/limits", {"groups": "garbage;;"}, 422),
])
def test_bad_input_is_explained(path, params, code):
    r = TestClient(app, raise_server_exceptions=False).get(f"/api/{path}", params=params)
    assert r.status_code == code and r.json()["detail"]


# ---------------------------------------------------------------- rules and panel construction
def test_pricing_error_rule_applies_only_from_half_a_percent():
    below = client.get("/api/trustee/nav_error", params={"error_pct": 0.2}).json()["data"]
    at = client.get("/api/trustee/nav_error", params={"error_pct": 0.5}).json()["data"]
    assert below["reportable"] is False and below["applies"] is False
    assert "does not apply" in below["statement"] and "Under 10.2B" not in below["statement"]
    assert at["applies"] is True and "compensated in full" in at["statement"]
    assert all(g["applies"] == (g["error"] >= 0.5) for g in at["grid"])


def test_weekly_snapshots_merge_into_monthly_periods():
    from backend.modules import custody
    monthly = pd.to_datetime(["2026-01-30", "2026-02-27", "2026-03-31"])
    weekly = monthly.append(pd.to_datetime(["2026-02-06", "2026-02-13", "2026-03-06", "2026-03-13", "2026-03-20", "2026-04-03"]))
    kept = custody.period_dates(weekly)
    assert kept[:3] == list(monthly)                       # month-end snapshots still bound the periods
    assert all((b - a).days >= 14 for a, b in zip(kept, kept[1:]))
    assert len(custody.period_dates(weekly)) >= len(custody.period_dates(monthly))


def test_custody_changes_use_the_same_stocks_on_both_dates():
    d = client.get("/api/custody/summary").json()["data"]
    assert d["stocks_common"] <= d["stocks"]
    dec = d["decomposition"]["focus"]
    assert d["kpis"]["focus_change_pct"] == pytest.approx(100 * (dec["v1"] / dec["v0"] - 1))
    assert d["kpis"]["focus_value"] >= dec["v1"]           # the headline value covers every stock tracked today


def test_client_cash_inputs_are_checked():
    assert client.get("/api/cash/nii", params={"hkd_share": 150}).status_code == 422
    assert client.get("/api/cash/nii", params={"balance_bn": 0}).status_code == 422
