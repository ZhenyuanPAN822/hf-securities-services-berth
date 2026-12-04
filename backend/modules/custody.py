"""Custody market: who holds Hong Kong equities in CCASS, how participant shares move, and why.

Data: HKEXnews CCASS participant shareholding for the tracked universe (the 150 largest Southbound-eligible
stocks by market value), valued at closing prices.

Measures
  footprint       value held by each participant group / market value of the tracked stocks
  decomposition   change in a participant's held value split into a price effect, a holdings effect and their
                  interaction (exact identity, not a test)
  active return   the participant book's price return against the tracked market, split by stock as
                  (w_book - w_market) x r (stock-level allocation, Brinson-type)
  displacement    for each group g: d share_g = beta_g x d share_CSDC + stock effect + period effect, period-clustered
                  standard errors. The betas over all groups sum to -1 by construction (shares sum to 100%).
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from fastapi import APIRouter, Query

from ..core import cache, experiments, store
from ..core.http import BadInput, NotFound
from ..core.modelcards import model_card
from ..core.trace import L, Trace, clean

router = APIRouter(prefix="/api/custody")
VERSION = "v3"
FOCUS = "C00019"
GROUP_LABEL = {
    "en": {"C00019": "C00019 account", "CSDC": "Southbound (CSDC)", "CUST": "Other custodians", "BROKER": "Brokers",
           "OTHER_A": "Other clearing accounts", "INVESTOR": "Investor participants", "OUTSIDE": "Outside CCASS"},
    "zh": {"C00019": "C00019 账户", "CSDC": "南向（中国结算）", "CUST": "其他托管行", "BROKER": "券商",
           "OTHER_A": "其他结算账户", "INVESTOR": "投资者户口持有人", "OUTSIDE": "不在 CCASS"},
}
NOTE_C00019 = {
    "en": "The C00019 account (The Hongkong and Shanghai Banking Corporation) holds shares for custody and sub-custody clients and for the bank's own retail and wealth clients, and public data does not split them. Its figures are not a custodian's custody book or its assets under custody.",
    "zh": "C00019 账户（香港上海汇丰银行）中既有托管和次托管客户的持股，也有该行零售和财富管理客户的持股，公开数据无法区分。其数字并不是任何一家托管行的托管账簿或托管资产规模。",
}


def glabel(g: str, lang: str) -> str:
    return GROUP_LABEL.get(lang, GROUP_LABEL["en"]).get(g, g)


# ---------------------------------------------------------------- core panel
def panel() -> dict:
    """Group shares and values for every full snapshot date, at actual and constant (latest) prices."""
    def build():
        dates = store.ccass_dates()
        codes = list(store.universe()["code"])
        g = store.ccass_groups(dates=dates, codes=codes)
        last = dates[-1]
        p_last = store.prices_on(last)
        rows = []
        for d in dates:
            px = store.prices_on(d)
            sub = g[g["date"] == d].copy()
            sub["px"] = sub["code"].map(px)
            sub["px_const"] = sub["code"].map(p_last)
            rows.append(sub)
        df = pd.concat(rows, ignore_index=True).dropna(subset=["px", "px_const"])
        # A snapshot whose participant table came back empty leaves only the "outside CCASS" share; groups then
        # no longer add up to the issued shares. Such stock-dates are treated as not observed.
        tot = df.assign(pct=100 * df["shares"] / df["issued"]).groupby(["code", "date"])["pct"].transform("sum")
        df = df[(tot - 100).abs() <= 1].copy()
        df["value"] = df["shares"] * df["px"]
        df["value_const"] = df["shares"] * df["px_const"]
        return {"df": df, "dates": [d.isoformat()[:10] for d in dates]}
    out = cache.cached(f"custody_panel_{VERSION}_{store.data_stamp()}", 24, lambda: build()["df"],
                       kind="frame", registry=False, provider="HKEX", dataset="CCASS group panel", family="custody_panel")
    return {"df": out, "dates": sorted(out["date"].unique())}


def participants_value(day) -> pd.DataFrame:
    """Value held by each participant ID on one day (actual prices), with share of tracked market value."""
    p, s = store.ccass()
    codes = list(store.universe()["code"])
    day = pd.Timestamp(day)
    sub = p[(p["date"] == day) & (p["code"].isin(codes))].copy()
    px = store.prices_on(day)
    sub["value"] = sub["shares"] * sub["code"].map(px)
    ss = s[(s["date"] == day) & (s["code"].isin(codes))].copy()
    mkt = float((ss["issued"] * ss["code"].map(px)).sum())
    v = sub.groupby(["pid"], as_index=False).agg(pname=("pname", "first"), value=("value", "sum"), stocks=("code", "nunique"))
    v["share"] = 100 * v["value"] / mkt
    return v.sort_values("value", ascending=False).reset_index(drop=True), mkt


def footprint(df: pd.DataFrame, const: bool) -> pd.DataFrame:
    col = "value_const" if const else "value"
    v = df.groupby(["date", "group"])[col].sum().unstack("group").fillna(0)
    return 100 * v.div(v.sum(axis=1), axis=0)


def common_codes(df: pd.DataFrame, d0, d1) -> pd.Index:
    """Stocks in the panel on both dates. A stock that joins the panel later is left out of changes rather than counted as bought from zero."""
    c0 = set(df.loc[df["date"] == d0, "code"])
    c1 = set(df.loc[df["date"] == d1, "code"])
    return pd.Index(sorted(c0 & c1))


def decomposition(df: pd.DataFrame, group: str, d0, d1) -> dict:
    """Exact split of the change in held value between d0 and d1, over the stocks in the panel on both dates:
    sum q0*dp + sum p0*dq + sum dq*dp."""
    idx = common_codes(df, d0, d1)
    a = df[(df["date"] == d0) & (df["group"] == group)].set_index("code")
    b = df[(df["date"] == d1) & (df["group"] == group)].set_index("code")
    q0, q1 = a["shares"].reindex(idx).fillna(0), b["shares"].reindex(idx).fillna(0)
    p0 = a["px"].reindex(idx).fillna(store.prices_on(d0).reindex(idx))
    p1 = b["px"].reindex(idx).fillna(store.prices_on(d1).reindex(idx))
    ok = p0.notna() & p1.notna()
    q0, q1, p0, p1 = q0[ok], q1[ok], p0[ok], p1[ok]
    dq, dp = q1 - q0, p1 - p0
    price, hold, inter = float((q0 * dp).sum()), float((p0 * dq).sum()), float((dq * dp).sum())
    v0, v1 = float((q0 * p0).sum()), float((q1 * p1).sum())
    by_stock = pd.DataFrame({"price": q0 * dp, "holdings": p0 * dq, "inter": dq * dp, "v0": q0 * p0, "v1": q1 * p1})
    return {"v0": v0, "v1": v1, "price": price, "holdings": hold, "interaction": inter, "check": v1 - v0 - price - hold - inter,
            "by_stock": by_stock, "stocks": int(ok.sum())}


def market_values(d) -> pd.Series:
    """Market value (issued x price) per tracked code on day d."""
    _, s = store.ccass()
    ss = s[(s["date"] == pd.Timestamp(d)) & (s["code"].isin(store.universe()["code"]))].set_index("code")
    return (ss["issued"] * store.prices_on(d).reindex(ss.index)).dropna()


def active_return(df: pd.DataFrame, group: str, d0, d1) -> pd.DataFrame:
    """Per stock: book weight, market weight and price return between d0 and d1; contribution (w_b - w_m) x r."""
    a = df[(df["date"] == d0) & (df["group"] == group)].set_index("code")
    mv = market_values(d0)
    idx = a.index.intersection(mv.index)
    r = (store.prices_on(d1).reindex(idx) / store.prices_on(d0).reindex(idx) - 1)
    wb = (a.loc[idx, "value"] / a.loc[idx, "value"].sum())
    wm = mv[idx] / mv[idx].sum()
    out = pd.DataFrame({"w_book": wb, "w_mkt": wm, "ret": r}).dropna()
    out["contrib"] = (out["w_book"] - out["w_mkt"]) * out["ret"]
    return out


# ---------------------------------------------------------------- displacement regression (E8)
def period_dates(dates) -> list[pd.Timestamp]:
    """Snapshot dates that bound the change periods: the first snapshot and the last one in each calendar month,
    keeping a date only when it is at least 14 days after the previous one kept. Weekly snapshots therefore merge into
    monthly periods instead of being dropped, and a month's last snapshot replaces an earlier one as the month goes on."""
    ds = sorted(pd.Timestamp(d) for d in dates)
    if not ds:
        return []
    month_end = pd.Series(ds).groupby([d.to_period("M") for d in ds]).max().tolist()
    cand = sorted(set([ds[0]] + month_end))
    keep = [cand[0]]
    for d in cand[1:]:
        if (d - keep[-1]).days >= 14:
            keep.append(d)
    return keep


def changes_panel(df: pd.DataFrame) -> pd.DataFrame:
    """Per stock and consecutive pair of period dates: change in each group's share of issued shares (pp).
    A stock missing from one period date has no change for the two periods around the gap, rather than a
    two-period change booked to one period."""
    keep = period_dates(df["date"].unique())
    sub = df[df["date"].isin(keep)]
    sh = sub.assign(pct=100 * sub["shares"] / sub["issued"]).pivot_table(index=["code", "date"], columns="group", values="pct", aggfunc="sum").fillna(0)
    sh = sh.sort_index()
    d = sh.groupby(level="code").diff()
    d = d.reset_index()
    d["prev_own"] = d.groupby("code")["date"].shift(1)
    nxt = {keep[i]: keep[i - 1] for i in range(1, len(keep))}
    d["prev"] = d["date"].map(nxt)
    d = d.dropna(subset=["prev", "prev_own"])
    d = d[d["prev_own"] == d["prev"]].drop(columns=["prev_own"])
    return d.set_index(["code", "date"])


def displacement(df: pd.DataFrame) -> dict:
    from linearmodels.panel import PanelOLS
    from scipy import stats
    ch = changes_panel(df)
    periods = int(ch.index.get_level_values("date").nunique())
    crit = float(stats.t.ppf(0.975, max(periods - 1, 1)))   # few clusters: t with G - 1 degrees of freedom
    out = {}
    groups = [g for g in ["C00019", "CUST", "BROKER", "INVESTOR", "OUTSIDE", "OTHER_A"] if g in ch.columns]
    for g in groups:
        y = ch[g]
        X = ch[["CSDC"]]
        mod = PanelOLS(y, X, entity_effects=True, time_effects=True)
        res = mod.fit(cov_type="clustered", cluster_time=True)
        b, se = float(res.params["CSDC"]), float(res.std_errors["CSDC"])
        tt = b / se if se else None
        out[g] = {"beta": b, "se": se, "t": tt, "p": float(2 * stats.t.sf(abs(tt), max(periods - 1, 1))) if tt is not None else None,
                  "lo": b - crit * se, "hi": b + crit * se, "n": int(res.nobs), "r2_within": float(res.rsquared_within)}
    gaps = (pd.to_datetime(ch.reset_index()["date"]) - pd.to_datetime(ch.reset_index()["prev"])).dt.days
    return {"groups": out, "periods": periods, "stocks": int(ch.index.get_level_values("code").nunique()),
            "sum_beta": float(sum(v["beta"] for v in out.values())), "crit": crit, "dof": max(periods - 1, 1),
            "median_days": int(gaps.median()) if len(gaps) else None}


def displacement_cached() -> dict:
    p = panel()
    key = f"custody_displacement_{VERSION}_{store.data_stamp()}"
    return cache.cached(key, 24, lambda: displacement(p["df"]), kind="json", registry=False, family="custody_displacement")


# ---------------------------------------------------------------- endpoints
def _parse_day(value, lang: str = "en") -> pd.Timestamp:
    try:
        return pd.Timestamp(value)
    except (ValueError, TypeError):
        raise BadInput(L(lang, f"Enter a date as YYYY-MM-DD (got \"{str(value)[:12]}\").", f"请按 YYYY-MM-DD 输入日期（输入的是\u201c{str(value)[:12]}\u201d）。"))


def _date_choice(dates, value, default_idx, lang: str = "en"):
    ds = [pd.Timestamp(d) for d in dates]
    if value:
        v = _parse_day(value, lang)
        cand = [d for d in ds if d <= v]
        return cand[-1] if cand else ds[0]
    return ds[default_idx]


@router.get("/summary")
def summary(lang: str = "en", base: str | None = None, date: str | None = None):
    tr = Trace(lang)
    t = tr.t
    with tr.step(t("Load CCASS holdings", "读取 CCASS 持股"), t("Participant shareholding for the tracked stocks on every stored snapshot date, grouped into participant types.",
                                                              "读取每个已保存快照日期的跟踪股票参与者持股，按参与者类型归组。"), "data") as st:
        p = panel()
        df, dates = p["df"], p["dates"]
        st["facts"][t("snapshot dates", "快照日期")] = len(dates)
        st["facts"][t("stocks", "股票")] = int(df["code"].nunique())
    d1 = _date_choice(dates, date, -1, lang)
    d0 = _date_choice(dates, base, 0, lang)
    if d0 >= d1:
        d0 = pd.Timestamp(dates[0])
    with tr.step(t("Value holdings at closing prices", "按收盘价估值"), t("Shares held x closing price on each date; also at the latest prices, so that changes reflect holdings only.",
                                                                       "每个日期的持股数 × 当日收盘价；另按最新价格估值，使变化只反映持股变化。"), "compute") as st:
        fp_act, fp_const = footprint(df, False), footprint(df, True)
        tot = df.groupby("date")["value"].sum()
        st["facts"][t("tracked market value", "跟踪市值")] = f"HK${tot.loc[d1] / 1e12:.2f}tn"
        common = common_codes(df, d0, d1)
        tot_c = df[df["code"].isin(common)].groupby("date")["value"].sum()
        focus_now = float(df[(df["date"] == d1) & (df["group"] == FOCUS)]["value"].sum())
        st["facts"][t("C00019 share", "C00019 持股占比")] = f"{fp_act.loc[d1, FOCUS]:.2f}%"
    with tr.step(t("Split the change in held value", "拆分持有市值的变化"), t("Price effect, holdings effect and interaction for the C00019 account and for the tracked market, over the stocks tracked on both dates.",
                                                                             "对 C00019 账户和整个跟踪市场分别拆出价格效应、持股效应和交叉项，只用两个日期均在跟踪名单中的股票。"), "compute") as st:
        dec = decomposition(df, FOCUS, d0, d1)
        mkt0, mkt1 = float(tot_c.loc[d0]), float(tot_c.loc[d1])
        st["facts"][t("stocks on both dates", "两个日期都有的股票")] = len(common)
        whole = df.groupby(["date", "code"], as_index=False).agg(shares=("shares", "sum"), px=("px", "first")).assign(group="ALL")
        mdec = decomposition(whole, "ALL", d0, d1)
        st["facts"][t("C00019 change", "C00019 变化")] = f"{100 * (dec['v1'] / dec['v0'] - 1):.1f}%"
        st["facts"][t("market change", "市场变化")] = f"{100 * (mkt1 / mkt0 - 1):.1f}%"
        st["facts"][t("identity residual", "恒等式残差")] = f"{dec['check']:.0f}"
    with tr.step(t("Attribute the gap to stocks", "将差距归因到个股"), t("(book weight − market weight) × price return, stock by stock, using weights on the start date.",
                                                                        "逐股计算（账户权重 − 市场权重）× 价格回报，权重取起始日。"), "compute") as st:
        ar = active_return(df, FOCUS, d0, d1)
        book_ret = float((ar["w_book"] * ar["ret"]).sum())
        mkt_ret = float((ar["w_mkt"] * ar["ret"]).sum())
        st["facts"][t("book price return", "账户价格回报")] = f"{100 * book_ret:.1f}%"
        st["facts"][t("market price return", "市场价格回报")] = f"{100 * mkt_ret:.1f}%"
    with tr.step(t("Rank participants", "参与者排名"), t("Value held by each participant ID on the end date.", "终止日每个参与者编号持有的市值。"), "compute"):
        league, mkt_day = participants_value(d1)
        league0, _ = participants_value(d0)
    names = store.names()
    top = ar.sort_values("contrib").head(8)
    bottom = ar.sort_values("contrib", ascending=False).head(4)
    hold_pct = 100 * dec["holdings"] / dec["v0"]
    focus_chg, mkt_chg = 100 * (dec["v1"] / dec["v0"] - 1), 100 * (mkt1 / mkt0 - 1)
    gap = focus_chg - mkt_chg
    mix = 100 * (book_ret - mkt_ret)                       # price-mix part of the gap
    flows = hold_pct - 100 * mdec["holdings"] / mdec["v0"]  # holdings part, relative to new issuance in the market
    main_mix = abs(mix) >= abs(flows)
    drags = ", ".join(store.short_name(names.get(c, c)) for c in top.index[:3])
    drags_zh = "、".join(store.short_name(names.get(c, c)) for c in top.index[:3])
    n_now = int(df.loc[df["date"] == d1, "code"].nunique())
    s1 = L(lang, f"On {d1.day} {d1:%b %Y} the C00019 account held {fmt_hkd(focus_now, lang)} of the {n_now} tracked stocks, {fp_act.loc[d1, FOCUS]:.1f}% of their market value.",
           f"{d1:%Y 年 %-m 月 %-d 日}，C00019 账户持有跟踪的 {n_now} 只股票共 {fmt_hkd(focus_now, lang)}，占这些股票市值的 {fp_act.loc[d1, FOCUS]:.1f}%。")
    s2 = L(lang, f"Since {d0.day} {d0:%b %Y}, on the {len(common)} stocks tracked on both dates, the account's value changed {focus_chg:+.1f}% against {mkt_chg:+.1f}% for those stocks as a whole.",
           f"自 {d0:%Y 年 %-m 月 %-d 日}以来，按两个日期均在跟踪名单中的 {len(common)} 只股票计，该账户的市值变化 {focus_chg:+.1f}%，这些股票整体变化 {mkt_chg:+.1f}%。")
    if main_mix:
        s3 = L(lang, f"Of the {gap:+.1f}-point gap, {mix:+.1f} points come from the mix of stocks the account holds, {flows:+.1f} from shares moving in or out and {gap - mix - flows:+.1f} from the two together; the largest drags were {drags}.",
               f"{gap:+.1f} 个百分点的差距中，{mix:+.1f} 个来自账户持仓的股票结构，{flows:+.1f} 个来自股份流入流出，{gap - mix - flows:+.1f} 个来自两者的交叉；拖累最大的是 {drags_zh}。")
    else:
        s3 = L(lang, f"Of the {gap:+.1f}-point gap, {flows:+.1f} points come from shares moving in or out of the account, {mix:+.1f} from the mix of stocks it holds and {gap - mix - flows:+.1f} from the two together.",
               f"{gap:+.1f} 个百分点的差距中，{flows:+.1f} 个来自股份流入流出该账户，{mix:+.1f} 个来自持仓的股票结构，{gap - mix - flows:+.1f} 个来自两者的交叉。")
    stmt = (s1 + " " + s2 + " " + s3) if lang != "zh" else (s1 + s2 + s3)
    series = {
        "actual": {g: [[d.isoformat()[:10], float(v)] for d, v in fp_act[g].items()] for g in fp_act.columns},
        "constant": {g: [[d.isoformat()[:10], float(v)] for d, v in fp_const[g].items()] for g in fp_const.columns},
    }
    def lrow(r):
        prev = league0[league0["pid"] == r.pid]
        return {"pid": r.pid, "name": store.short_name(r.pname), "group": store.group_of(r.pid), "value": r.value, "share": r.share, "stocks": int(r.stocks),
                "share_prev": float(prev["share"].iloc[0]) if len(prev) else None}
    data = {
        "statement": stmt, "note": NOTE_C00019[lang if lang in NOTE_C00019 else "en"],
        "dates": [str(d)[:10] for d in dates], "base": d0, "date": d1, "stocks": n_now, "stocks_common": len(common),
        "kpis": {"focus_value": focus_now, "focus_share": float(fp_act.loc[d1, FOCUS]), "focus_change_pct": focus_chg,
                 "market_change_pct": mkt_chg, "holdings_change_pct": hold_pct, "gap_mix": mix, "gap_flows": flows, "csdc_share": float(fp_act.loc[d1, "CSDC"]),
                 "focus_share_const_change": float(fp_const.loc[d1, FOCUS] - fp_const.loc[d0, FOCUS]),
                 "csdc_share_const_change": float(fp_const.loc[d1, "CSDC"] - fp_const.loc[d0, "CSDC"]),
                 "market_value": mkt1, "book_return_pct": 100 * book_ret, "market_return_pct": 100 * mkt_ret},
        "groups": [{"id": g, "label": glabel(g, lang)} for g in store.GROUPS if g in fp_act.columns],
        "series": series,
        "decomposition": {"focus": {k: dec[k] for k in ("v0", "v1", "price", "holdings", "interaction")},
                          "market": {k: mdec[k] for k in ("v0", "v1", "price", "holdings", "interaction")}},
        "drags": [{"code": c, "name": store.short_name(names.get(c, c)), "w_book": r.w_book * 100, "w_mkt": r.w_mkt * 100, "ret": r.ret * 100, "contrib": r.contrib * 100}
                  for c, r in pd.concat([top, bottom]).iterrows()],
        "league": [lrow(r) for r in league.head(15).itertuples()],
    }
    return tr.finish(data, as_of=d1, notes=[NOTE_C00019[lang if lang in NOTE_C00019 else "en"]])


def fmt_hkd(x: float, lang: str) -> str:
    sign = "−" if x < 0 else ""
    a = abs(x)
    if lang == "zh":
        return sign + (f"{a / 1e12:.2f} 万亿港元" if a >= 1e12 else f"{a / 1e8:,.0f} 亿港元")
    return sign + (f"HK${a / 1e12:.2f}tn" if a >= 1e12 else f"HK${a / 1e9:,.0f}bn")


@router.get("/stock")
def stock(code: str = Query("00700"), date: str | None = None, lang: str = "en"):
    tr = Trace(lang)
    t = tr.t
    raw = str(code).strip()
    if not re.fullmatch(r"\d{1,5}", raw):
        raise BadInput(t(f"Enter a stock code of up to five digits, e.g. 700 or 00700 (got \"{raw[:12]}\").",
                         f"请输入最多五位数字的股票代码，例如 700 或 00700（输入的是\u201c{raw[:12]}\u201d）。"))
    code = raw.zfill(5)
    dates = store.ccass_dates()
    day = _parse_day(date, lang) if date else dates[-1]
    with tr.step(t("Fetch participant list", "读取参与者名单"), t("From the stored history, or from the HKEXnews search if this stock and date are not stored yet.",
                                                                "先查询已保存的历史数据；如无记录，则即时从披露易读取并保存。"), "data") as st:
        try:
            snap = store.stock_snapshot(code, day.strftime("%Y-%m-%d"))
        except NotFound:
            raise NotFound(t(f"HKEXnews has no CCASS holdings for {code} on {day.day} {day:%b %Y}. Check the code.",
                             f"披露易在 {day.year} 年 {day.month} 月 {day.day} 日没有 {code} 的 CCASS 持股记录，请检查代码。")) from None
        st["facts"][t("participants", "参与者")] = len(snap["participants"])
        st["facts"][t("source", "来源")] = t("stored", "已保存") if snap.get("stored") else "HKEXnews"
    with tr.step(t("Group and value", "归组和估值"), t("Participant types, share of issued shares, value at the closing price.", "按参与者类型归组，计算占已发行股份的比例和按收盘价计算的市值。"), "compute") as st:
        parts = pd.DataFrame(snap["participants"])
        issued = snap.get("issued") or np.nan
        shown = pd.Timestamp(snap["shown"].replace("/", "-"))
        px = store.prices_on(shown).get(code)
        parts["group"] = [store.group_of(p) for p in parts["pid"]]
        parts["value"] = parts["shares"] * (px if px is not None else np.nan)
        grp = parts.groupby("group")["shares"].sum()
        inv = (snap.get("investor_consenting") or 0) + (snap.get("investor_nonconsenting") or 0)
        grp["INVESTOR"] = grp.get("INVESTOR", 0) + inv
        grp["OUTSIDE"] = max(issued - (snap.get("total_ccass") or 0), 0) if issued == issued else 0
        st["facts"][t("issued shares", "已发行股份")] = f"{issued:,.0f}" if issued == issued else "—"
    with tr.step(t("History of group shares", "各组持股比例的历史"), t("The same stock on every stored snapshot date.", "同一只股票在每个已保存快照日期的情况。"), "compute"):
        g = store.ccass_groups(codes=[code])
        hist = g.assign(pct=100 * g["shares"] / g["issued"]).pivot_table(index="date", columns="group", values="pct", aggfunc="sum").fillna(0)
    names = store.names()
    data = {
        "code": code, "name": snap.get("name") or names.get(code, code), "date": shown, "issued": issued, "price": px,
        "groups": [{"id": k, "label": glabel(k, lang), "pct": 100 * float(v) / issued if issued == issued and issued else None, "shares": float(v)}
                   for k, v in grp.items() if v > 0],
        "participants": parts.sort_values("shares", ascending=False).head(20)[["pid", "pname", "group", "shares", "pct", "value"]].to_dict("records"),
        "history": {k: [[d.isoformat()[:10], float(v)] for d, v in hist[k].items()] for k in hist.columns},
        "dates": [d.isoformat()[:10] for d in dates],
    }
    return tr.finish(data, as_of=shown, notes=[NOTE_C00019[lang if lang in NOTE_C00019 else "en"]])


@router.get("/displacement")
def displacement_endpoint(lang: str = "en"):
    tr = Trace(lang)
    t = tr.t
    with tr.step(t("Changes in group shares", "各组持股比例的变化"), t("For each stock and each pair of consecutive snapshot dates (at least two weeks apart): change in each group's share of issued shares.",
                                                                  "每只股票、每对相邻快照日期（间隔至少两周）：各组占已发行股份比例的变化。"), "clean") as st:
        res = displacement_cached()
        st["facts"][t("periods", "期数")] = res["periods"]
        st["facts"][t("stocks", "股票")] = res["stocks"]
    with tr.step(t("Panel regression", "面板回归"), t("Change in each group's share on the change in the Southbound share, with stock and period effects; standard errors clustered by period.",
                                                       "各组持股比例的变化对南向持股比例的变化回归，含股票和期间固定效应；标准误差按期间聚类。"), "estimate") as st:
        for g, v in res["groups"].items():
            st["facts"][glabel(g, lang)] = f"{v['beta']:+.3f}"
    rows = [{"group": g, "label": glabel(g, lang), **v} for g, v in res["groups"].items()]
    focus = res["groups"].get(FOCUS, {})
    cust = res["groups"].get("CUST", {})
    nan = float("nan")
    b, lo, hi = focus.get("beta", nan), focus.get("lo", nan), focus.get("hi", nan)
    if hi < 0:  # the whole interval is a loss: say it as points given up
        en_move, zh_move = f"gives up about {-b:.2f} points (95% interval {-hi:.2f} to {-lo:.2f})", f"平均让出约 {-b:.2f} 个百分点（95% 区间 {-hi:.2f} 至 {-lo:.2f}）"
    else:
        en_move, zh_move = f"changes by {b:+.2f} points (95% interval {lo:+.2f} to {hi:+.2f})", f"平均变化 {b:+.2f} 个百分点（95% 区间 {lo:+.2f} 至 {hi:+.2f}）"
    stmt = L(lang,
             f"When Southbound investors add one percentage point of a stock's issued shares, the C00019 account {en_move}. "
             f"Other custodian participants together move by {cust.get('beta', nan):+.2f} points, over {res['stocks']} stocks and {res['periods']} intervals between CCASS snapshots (median {res['median_days']} days).",
             f"南向投资者对一只股票的持股每增加已发行股份的 1 个百分点，C00019 账户{zh_move}。"
             f"其他托管参与者合计变化 {cust.get('beta', nan):+.2f} 个百分点；样本为 {res['stocks']} 只股票、CCASS 快照之间的 {res['periods']} 个期间（中位数 {res['median_days']} 天）。")
    dof_note = L(lang, f"The 95% interval uses t with {res['dof']} degrees of freedom because there are only {res['periods']} intervals.",
                 f"只有 {res['periods']} 个期间，95% 区间用自由度 {res['dof']} 的 t 分布。")
    return tr.finish({"statement": stmt, "rows": rows, "sum_beta": res["sum_beta"], "periods": res["periods"], "stocks": res["stocks"], "dof": res["dof"]},
                     notes=[dof_note])


# ---------------------------------------------------------------- comparison E4 and measurements E7/E8
@experiments.experiment("custody.share_forecast", "custody", order=20,
                        title={"en": "C00019 share of each stock, one period ahead", "zh": "C00019 在每只股票中的持股比例：预测下一期"})
def exp_share_forecast(lang: str) -> dict:
    """E4: the change in the C00019 share = gamma x the forecast Southbound change, gamma from the
    displacement regression on earlier periods and the Southbound forecast from the E3 persistence model (its slope
    as it stood at the start of the period, applied over the same number of trading days as the period ahead)."""
    from scipy import stats
    from .connect import persistence_beta, wide
    p = panel()
    ch = changes_panel(p["df"]).reset_index()
    ch["date"], ch["prev"] = pd.to_datetime(ch["date"]), pd.to_datetime(ch["prev"])
    periods = sorted(ch["date"].unique())
    prev_of = ch.groupby("date")["prev"].first()
    sbw = store.southbound().pivot_table(index="date", columns="code", values="pct", aggfunc="last").sort_index()
    days = sbw.index
    cw = wide()
    iss = store.issued_estimates()

    def twoway(df, col):
        return df[col] - df.groupby("code")[col].transform("mean") - df.groupby("date")[col].transform("mean") + df[col].mean()

    rows = []
    for k in range(3, len(periods)):
        t1 = pd.Timestamp(periods[k])
        t0 = pd.Timestamp(prev_of[t1])
        past = ch[ch["date"] < t1]
        x, y = twoway(past, "CSDC"), twoway(past, FOCUS)
        gamma = float((x * y).sum() / (x * x).sum()) if (x * x).sum() else 0.0
        beta = persistence_beta(t0)
        i0 = days.searchsorted(t0, side="right") - 1
        n = int(((days > t0) & (days <= t1)).sum())
        if beta is None or i0 - n < 0 or n == 0:
            continue
        x_now = sbw.iloc[i0] - sbw.iloc[i0 - n]
        mv = (iss.reindex(x_now.index) * cw["px"].loc[:days[i0]].iloc[-1].reindex(x_now.index)).where(lambda v: v > 0)
        ok = x_now.notna() & mv.notna()
        drift = float((x_now[ok] * mv[ok]).sum() / mv[ok].sum())
        cur = ch[ch["date"] == t1].set_index("code")
        xs = x_now.reindex(cur.index).fillna(0.0)
        pred_p = gamma * beta * xs
        pred_d = pd.Series(gamma * drift, index=cur.index)
        w = market_values(t0).reindex(cur.index).fillna(0.0)
        if w.sum() <= 0:
            continue
        w = w / w.sum()
        rows.append({"date": str(t1)[:10], "start": str(t0)[:10], "days": n, "mae_model": float((w * (cur[FOCUS] - pred_p).abs()).sum()),
                     "mae_drift": float((w * (cur[FOCUS] - pred_d).abs()).sum()), "mae_naive": float((w * cur[FOCUS].abs()).sum()),
                     "gamma": gamma, "beta": beta, "n": int(len(cur))})
    r = pd.DataFrame(rows)
    if len(r) < 2:
        raise ValueError("not enough snapshot periods for an out-of-sample comparison")

    def paired(a, b):
        diff = r[a] - r[b]
        se = float(diff.std(ddof=1) / np.sqrt(len(diff)))
        q = float(stats.t.ppf(0.95, len(diff) - 1))     # 90% interval, matching the 10% level
        return float(stats.ttest_1samp(diff, 0.0).pvalue), (float(diff.mean() - q * se), float(diff.mean() + q * se)), int((diff < 0).sum())
    p_n, ci_n, w_n = paired("mae_model", "mae_naive")
    p_i, ci_i, w_i = paired("mae_model", "mae_drift")
    test = L(lang, "paired t-test on period losses; 90% interval from the t distribution", "按期损失差的配对 t 检验；90% 区间按 t 分布")
    model = {"name": L(lang, "Southbound persistence × displacement", "南向持续性 × 让出系数"), "value": float(r["mae_model"].mean()), "digits": 3}
    comps = [experiments.comparison("ingredient", L(lang, "Each stock's own Southbound trend against the market's average trend", "个股自身的南向趋势对全市场平均趋势"),
                                    {"name": L(lang, "Common drift × displacement", "共同漂移 × 让出系数"), "value": float(r["mae_drift"].mean()), "digits": 3},
                                    model, unit="pp", ci=ci_i, p_value=p_i, test=test),
             experiments.comparison("naive", L(lang, "Displacement forecast against no change", "让出模型对“不变”"),
                                    {"name": L(lang, "No change", "不变"), "value": float(r["mae_naive"].mean()), "digits": 3},
                                    model, unit="pp", ci=ci_n, p_value=p_n, test=test)]
    head = experiments.headline(comps, "forecast")
    d0, d1 = pd.Timestamp(p["dates"][0]), pd.Timestamp(p["dates"][-1])
    return {**head, "question": L(lang, "Does the Southbound change forecast by the persistence model, passed through the estimated displacement slope, forecast the next change in the C00019 account's share of each stock better than assuming no change?",
                                  "用持续性模型预测的南向变化乘以估计的让出系数，能否比“不变”更准确地预测下一期 C00019 账户在每只股票中的持股比例变化？"),
            "metric": {"name": L(lang, "value-weighted mean absolute error of the change in share of issued shares", "按市值加权的持股比例变化平均绝对误差"), "unit": "pp"},
            "sample": L(lang, f"{len(r)} out-of-sample periods between CCASS snapshots (median {int(r['days'].median())} trading days), about {int(r['n'].median())} stocks each; snapshots {d0:%Y-%m-%d} to {d1:%Y-%m-%d}",
                        f"CCASS 快照之间的 {len(r)} 个样本外期间（中位数 {int(r['days'].median())} 个交易日），每期约 {int(r['n'].median())} 只股票；快照 {d0:%Y-%m-%d} 至 {d1:%Y-%m-%d}"),
            "finding": L(lang, f"Mean error {r['mae_model'].mean():.3f} pp against {r['mae_naive'].mean():.3f} for no change (lower in {w_n} of {len(r)} periods, p {p_n:.2f}) "
                               f"and {r['mae_drift'].mean():.3f} with the market's average trend in place of each stock's own (lower in {w_i}, p {p_i:.2f}).",
                         f"平均误差 {r['mae_model'].mean():.3f} 个百分点，“不变”为 {r['mae_naive'].mean():.3f}（{len(r)} 期中 {w_n} 期更低，p {p_n:.2f}）；"
                               f"把个股自身趋势换成全市场平均趋势为 {r['mae_drift'].mean():.3f}（{w_i} 期更低，p {p_i:.2f}）。"),
            "periods": rows}


@experiments.experiment("custody.decomposition", "custody", order=21,
                        title={"en": "C00019 held value: price, holdings and interaction", "zh": "C00019 持有市值：价格、持股和交叉项"})
def exp_decomposition(lang: str) -> dict:
    p = panel()
    d0, d1 = p["dates"][0], p["dates"][-1]
    dec = decomposition(p["df"], FOCUS, d0, d1)
    chg = dec["v1"] - dec["v0"]
    return {"question": L(lang, "How much of the change in the C00019 account's held value comes from prices and how much from holdings?", "C00019 账户持有市值的变化，多少来自价格、多少来自持股？"),
            "metric": {"name": L(lang, "share of the change", "占变化的比例"), "unit": "%"},
            "baseline": {"name": L(lang, "Price effect", "价格效应"), "value": 100 * dec["price"] / chg, "digits": 1},
            "challenger": {"name": L(lang, "Holdings effect", "持股效应"), "value": 100 * dec["holdings"] / chg, "digits": 1},
            "verdict": "not_a_test", "sample": f"{pd.Timestamp(d0):%Y-%m-%d} → {pd.Timestamp(d1):%Y-%m-%d}",
            "finding": L(lang, f"Over the {dec['stocks']} stocks tracked on both dates: price effect {fmt_hkd(dec['price'], lang)}, holdings effect {fmt_hkd(dec['holdings'], lang)}, interaction {fmt_hkd(dec['interaction'], lang)}. The three add up to the change exactly.",
                         f"按两个日期均在跟踪名单中的 {dec['stocks']} 只股票计：价格效应 {fmt_hkd(dec['price'], lang)}，持股效应 {fmt_hkd(dec['holdings'], lang)}，交叉项 {fmt_hkd(dec['interaction'], lang)}，三者之和恰好等于变化。")}


@experiments.experiment("custody.displacement", "custody", order=22,
                        title={"en": "Where Southbound gains come from", "zh": "南向增持的股份从何而来"})
def exp_displacement(lang: str) -> dict:
    res = displacement_cached()
    f = res["groups"][FOCUS]
    return {"question": L(lang, "For each point of issued shares Southbound gains, how many points does each participant group give up?", "南向每增持已发行股份的 1 个百分点，各类参与者分别让出多少？"),
            "metric": {"name": L(lang, "slope on the change in the Southbound share", "对南向持股比例变化的斜率"), "unit": ""},
            "baseline": {"name": L(lang, "C00019 slope", "C00019 斜率"), "value": f["beta"], "digits": 3},
            "challenger": {"name": L(lang, "Standard error (period-clustered)", "标准误（按期间聚类）"), "value": f["se"], "digits": 3},
            "verdict": "not_a_test", "sample": L(lang, f"{res['periods']} periods between CCASS snapshots, {res['stocks']} stocks; standard errors clustered by period", f"CCASS 快照之间的 {res['periods']} 期，{res['stocks']} 只股票；标准误按期间聚类"),
            "finding": L(lang, f"C00019 slope {f['beta']:+.3f}, 95% interval {f['lo']:+.2f} to {f['hi']:+.2f} (t with {res['dof']} degrees of freedom). "
                               f"Slopes across all groups sum to {res['sum_beta']:+.3f}; −1 holds by construction because group shares add up to 100%.",
                         f"C00019 斜率 {f['beta']:+.3f}，95% 区间 {f['lo']:+.2f} 至 {f['hi']:+.2f}（自由度 {res['dof']} 的 t 分布）。各组斜率之和为 {res['sum_beta']:+.3f}；由于各组持股比例之和恒为 100%，−1 由恒等式决定。")}


experiments.annotate("custody.share_forecast", evidence="oos_panel")
experiments.annotate("custody.decomposition", evidence="measurement")
experiments.annotate("custody.displacement", evidence="measurement")


# ---------------------------------------------------------------- model cards
@model_card("custody.footprint", "custody", order=10)
def card_footprint(lang: str) -> dict:
    p = panel()
    fp = footprint(p["df"], False)
    d1 = fp.index[-1]
    return {"name": L(lang, "CCASS custody footprint", "CCASS 持股分布"), "kind": "measurement", "tier": "baseline",
            "purpose": L(lang, "Value held by each participant group as a share of the tracked stocks' market value.", "各类参与者持有市值占跟踪股票市值的比例。"),
            "spec": [r"s_{g,t}=\frac{\sum_i q_{g,i,t}\,p_{i,t}}{\sum_i N_{i,t}\,p_{i,t}}"],
            "symbols": [[r"q_{g,i,t}", L(lang, "shares of stock i held by group g", "g 组持有股票 i 的股数")], [r"N_{i,t}", L(lang, "issued shares of the listed class", "上市类别的已发行股份")], [r"p_{i,t}", L(lang, "closing price", "收盘价")]],
            "estimation": {"method": L(lang, "Sum over the tracked stocks", "对跟踪股票加总"), "sample": f"{d1:%Y-%m-%d}", "n": int(p['df']['code'].nunique())},
            "fit": [{"label": L(lang, "C00019 share", "C00019 持股占比"), "value": float(fp.loc[d1, FOCUS]), "digits": 2, "unit": "%"},
                    {"label": L(lang, "Southbound share", "南向持股占比"), "value": float(fp.loc[d1, "CSDC"]), "digits": 2, "unit": "%"}],
            "limits": NOTE_C00019[lang if lang in NOTE_C00019 else "en"]}


@model_card("custody.decomposition", "custody", order=11)
def card_decomposition(lang: str) -> dict:
    p = panel()
    d0, d1 = p["dates"][0], p["dates"][-1]
    dec = decomposition(p["df"], FOCUS, d0, d1)
    return {"name": L(lang, "Held-value decomposition", "持有市值分解"), "kind": "measurement", "tier": "enhanced",
            "purpose": L(lang, "Splits the change in the C00019 account's held value into prices, holdings and their interaction.", "将 C00019 账户持有市值的变化拆分为价格、持股和交叉项。"),
            "spec": [r"\Delta V=\underbrace{\sum_i q_{i,0}\,\Delta p_i}_{\text{price}}+\underbrace{\sum_i p_{i,0}\,\Delta q_i}_{\text{holdings}}+\underbrace{\sum_i \Delta q_i\,\Delta p_i}_{\text{interaction}}"],
            "estimation": {"method": L(lang, "Exact identity", "精确恒等式"), "sample": f"{pd.Timestamp(d0):%Y-%m-%d} → {pd.Timestamp(d1):%Y-%m-%d}", "n": None},
            "fit": [{"label": L(lang, "Price effect", "价格效应"), "value": dec["price"] / 1e9, "digits": 0, "unit": "HK$bn"},
                    {"label": L(lang, "Holdings effect", "持股效应"), "value": dec["holdings"] / 1e9, "digits": 0, "unit": "HK$bn"}],
            "experiment": "custody.decomposition",
            "limits": L(lang, "Prices before the HKEX quotation sheets were collected come from a secondary source.", "开始保存港交所报价表之前的价格来自次级来源。")}


@model_card("custody.displacement", "custody", order=12)
def card_displacement(lang: str) -> dict:
    res = displacement_cached()
    return {"name": L(lang, "Southbound displacement regression", "南向增持与其他参与者减持的回归"), "kind": "estimation", "tier": "enhanced",
            "purpose": L(lang, "How each participant group's share responds when Southbound investors buy a stock.", "南向买入一只股票时，各类参与者的持股比例如何变化。"),
            "spec": [r"\Delta s_{g,i,t}=\beta_g\,\Delta s_{\mathrm{CSDC},i,t}+\alpha_i+\tau_t+\varepsilon_{g,i,t}"],
            "symbols": [[r"\Delta s", L(lang, "change in share of issued shares, pp", "占已发行股份比例的变化，百分点")], [r"\alpha_i,\tau_t", L(lang, "stock and period effects", "股票和期间固定效应")]],
            "estimation": {"method": L(lang, "Panel OLS, standard errors clustered by period", "面板 OLS，按期间聚类标准误"), "sample": L(lang, f"{res['periods']} periods × {res['stocks']} stocks", f"{res['periods']} 期 × {res['stocks']} 只股票"),
                           "n": res["groups"][FOCUS]["n"]},
            "coefficients": [{"name": glabel(g, lang), "tex": rf"\beta_{{\mathrm{{{g}}}}}", "value": v["beta"], "se": v["se"], "t": v["t"], "p": v["p"]} for g, v in res["groups"].items()],
            "fit": [{"label": L(lang, "C00019 slope", "C00019 斜率"), "value": res["groups"][FOCUS]["beta"], "digits": 3},
                    {"label": L(lang, "Share of variation explained (within stocks)", "可解释的股票内变动比例（组内 R²）"), "value": res["groups"][FOCUS]["r2_within"], "digits": 3}],
            "experiment": "custody.displacement",
            "limits": L(lang, "Association, not a causal estimate: a client switching custodian at the same time as Southbound buying would load on the slope.", "这是相关关系，并非因果估计：与南向买入同期发生的客户更换托管行，也会反映在斜率中。")}


@model_card("custody.forecast", "custody", order=13)
def card_forecast(lang: str) -> dict:
    return {"name": L(lang, "C00019 share of each stock, next CCASS date", "C00019 持股占比预测：下一个 CCASS 统计日"), "kind": "forecast", "tier": "enhanced",
            "purpose": L(lang, "Next period's change in the C00019 share of each stock from the forecast Southbound change.", "用预测的南向变化预测下一期 C00019 在每只股票中的持股比例变化。"),
            "spec": [r"\widehat{\Delta s}_{\mathrm{C00019},i,(t_0,t_1]}=\hat\gamma\,\hat\beta\,\big(s_{\mathrm{SB},i,t_0}-s_{\mathrm{SB},i,t_0-n}\big)"],
            "symbols": [[r"\hat\gamma", L(lang, "displacement slope from earlier periods", "此前各期估计的让出斜率")], [r"\hat\beta", L(lang, "Southbound persistence slope (the 20-day model) as it stood at t₀", "t₀ 时点的南向持续性斜率（20 日模型）")],
                        [r"n", L(lang, "trading days from t₀ to the next snapshot t₁", "t₀ 到下一个快照 t₁ 的交易日数")]],
            "estimation": {"method": L(lang, "Expanding window; every coefficient uses earlier periods only", "扩展窗口；每个系数只用此前各期"), "sample": "", "n": None},
            "fit": [], "experiment": "custody.share_forecast",
            "limits": L(lang, "Few periods between snapshots are available, so the comparison has little power.", "快照之间的期数较少，比较的检验功效低。")}
