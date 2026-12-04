"""Stock Connect Southbound: how much of the Hong Kong market mainland investors hold, where they are adding, and
whether the published totals can be rebuilt from the daily holdings.

  share       Southbound holding value / market value of the same securities, daily, at actual and constant prices
  buying      net buying by stock over a window, valued at constant prices (change in shares x latest close)
  E3          does a stock's recent Southbound share change persist over the next month?
  E5          rebuild HKEX's published Southbound portfolio value from holdings x closing prices
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from fastapi import APIRouter

from ..core import cache, experiments, store
from ..core.modelcards import model_card
from ..core.trace import L, Trace

_ETF = re.compile(r"\bETF\b|TRACKER", re.I)   # same test as the funds page uses for ETF names

router = APIRouter(prefix="/api/connect")
VERSION = "v5"

# Published by HKEX: "Portfolio value of Southbound Trading" (HK$ bn). Source of each figure is kept with it.
HKEX_PUBLISHED = [
    {"date": "2025-12-31", "value_bn": 6202.0, "source": "HKEX, 2025 Final Results announcement (26 Feb 2026), p.17", "source_zh": "港交所 2025 年全年业绩公告（2026 年 2 月 26 日），第 17 页",
     "url": "https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0226/2026022600166.pdf"},
    {"date": "2026-03-31", "value_bn": 6144.0, "source": "HKEX, Quarterly Results for the three months ended 31 March 2026 (29 Apr 2026), p.7", "source_zh": "港交所截至 2026 年 3 月 31 日止三个月业绩（2026 年 4 月 29 日），第 7 页",
     "url": "https://www.hkexgroup.com/-/media/HKEX-Group-Site/ssd/Investor-Relations/annouce/documents/2026/260429_1qtr_e.pdf"},
    {"date": "2026-06-30", "value_bn": 5683.0, "source": "HKEX, 2026 Interim Results announcement (19 Aug 2026), p.12", "source_zh": "港交所 2026 年中期业绩公告（2026 年 8 月 19 日），第 12 页",
     "url": "https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0819/2026081900213.pdf"},
    {"date": "2026-09-30", "value_bn": 6048.0, "source": "HKEX, Quarterly Results for the nine months ended 30 September 2026 (6 Nov 2026), p.9", "source_zh": "港交所截至 2026 年 9 月 30 日止九个月业绩（2026 年 11 月 6 日），第 9 页",
     "url": "https://www.hkexgroup.com/-/media/HKEX-Group-Site/ssd/Investor-Relations/annouce/documents/2026/261106_3qtr_e.pdf"},
]


def money(x: float, lang: str, signed: bool = False, d: int = 1) -> str:
    sign = "−" if x < 0 else ("+" if signed and x > 0 else "")
    a = abs(x)
    if lang == "zh":
        return f"{sign}{a / 1e12:,.2f} 万亿港元" if a >= 1e12 else f"{sign}{a / 1e8:,.0f} 亿港元"
    return f"{sign}HK${a / 1e12:,.2f}tn" if a >= 1e12 else f"{sign}HK${a / 1e9:,.{d}f}bn"


def day(d, lang: str) -> str:
    d = pd.Timestamp(d)
    return f"{d.year} 年 {d.month} 月 {d.day} 日" if lang == "zh" else f"{d.day} {d:%b %Y}"


def wide() -> dict:
    """Holding, pct and price as date x code frames, aligned on Southbound dates."""
    def build():
        sb = store.southbound()
        H = sb.pivot_table(index="date", columns="code", values="holding", aggfunc="last").sort_index()
        P = sb.pivot_table(index="date", columns="code", values="pct", aggfunc="last").sort_index()
        px = store.price_wide().reindex(columns=H.columns)
        px = px.reindex(px.index.union(H.index)).sort_index().ffill(limit=7).reindex(H.index)
        return {"H": H, "P": P, "px": px}
    return store._memo_get("connect_wide", 600, build)


def daily_series() -> pd.DataFrame:
    """Per day: Southbound value (all securities with a price), and share of market value of the securities with a
    reliable issued-share estimate, at actual and at constant (latest) prices."""
    def build():
        w = wide()
        H, px = w["H"], w["px"]
        iss = store.issued_estimates()
        codes = [c for c in H.columns if c in iss.index]
        last_px = px.ffill().iloc[-1]
        val = (H * px).sum(axis=1, min_count=1)
        cov = (H.notna() & px.notna()).sum(axis=1) / H.notna().sum(axis=1)
        Hs, ps = H[codes], px[codes]
        mcap = ps.mul(iss[codes], axis=1)
        ok = Hs.notna() & ps.notna()
        share = 100 * (Hs * ps).where(ok).sum(axis=1) / mcap.where(ok).sum(axis=1)
        const_mcap = (iss[codes] * last_px[codes]).dropna()
        cc = const_mcap.index
        share_const = 100 * (Hs[cc].fillna(0) * last_px[cc]).sum(axis=1) / const_mcap.sum()
        return pd.DataFrame({"value": val, "price_coverage": cov, "share": share, "share_const": share_const})
    return store._memo_get("connect_daily", 600, build)


def buying(d0, d1) -> pd.DataFrame:
    """Net buying per stock between two dates at the latest close; change in Southbound % of issued."""
    w = wide()
    H, P, px = w["H"], w["P"], w["px"]
    last_px = px.ffill().iloc[-1]
    dh = H.loc[d1].fillna(0) - H.loc[d0].fillna(0)
    out = pd.DataFrame({"net_buy": dh * last_px, "pct0": P.loc[d0], "pct1": P.loc[d1], "value1": H.loc[d1] * px.loc[d1]})
    out["pct_chg"] = out["pct1"] - out["pct0"]
    return out.dropna(subset=["net_buy"])


# ---------------------------------------------------------------- endpoints
@router.get("/summary")
def summary(window: int = 20, lang: str = "en"):
    tr = Trace(lang)
    t = tr.t
    with tr.step(t("Southbound holdings, every trading day", "南向持股，逐个交易日"), t("HKEXnews shareholding of CSDC's Shanghai and Shenzhen Connect accounts in every eligible security.",
                                                                                         "披露易公布的中国结算沪股通、深股通账户在每只合资格证券中的持股。"), "data") as st:
        sb = store.southbound()
        st["facts"][t("days", "天数")] = int(sb["date"].nunique())
        st["facts"][t("securities", "证券")] = int(sb["code"].nunique())
    with tr.step(t("Value and share of market value", "市值和占比"), t("Holding × closing price; share of the market value of the same securities, with issued shares from CCASS or implied by the Southbound percentage.",
                                                                       "持股 × 收盘价；占同一批证券市值的比例，已发行股份取自 CCASS，或由南向持股比例推出。"), "compute") as st:
        ds = daily_series()
        d1 = ds.index[-1]
        d0 = ds.index[0]
        st["facts"][t("value", "市值")] = money(float(ds["value"].iloc[-1]), lang)
        st["facts"][t("price coverage", "有价格的比例")] = f"{100 * ds['price_coverage'].iloc[-1]:.1f}%"
    window = int(min(max(window, 5), len(ds) - 1))
    with tr.step(t("Where Southbound is adding", "南向资金增持哪些股票"), t(f"Change in shares held over the last {window} trading days and since the first stored day, valued at the latest close.",
                                                                     f"最近 {window} 个交易日和自首个保存日以来的持股变化，按最新收盘价估值。"), "compute") as st:
        dw = ds.index[-1 - window]
        bw, ball = buying(dw, d1), buying(d0, d1)
        names = store.names()
        st["facts"][t("net buying, window", "时段内净买入")] = money(float(bw["net_buy"].sum()), lang, True)
    top = bw.sort_values("net_buy", ascending=False)
    rows = lambda b: [{"code": c, "name": store.short_name(names.get(c, c)), "etf": bool(_ETF.search(str(names.get(c, "")))), "net_buy": float(r.net_buy), "pct1": None if pd.isna(r.pct1) else float(r.pct1),
                       "pct_chg": None if pd.isna(r.pct_chg) else float(r.pct_chg), "value": None if pd.isna(r.value1) else float(r.value1)} for c, r in b.iterrows()]
    sh_chg = float(ds["share_const"].iloc[-1] - ds["share_const"].iloc[0])
    act_chg = float(ds["share"].iloc[-1] - ds["share"].iloc[0])
    px_part = act_chg - sh_chg
    nm = lambda c: store.short_name(names.get(c, c))
    buys_en = " and ".join(f"{nm(c)} ({money(float(r.net_buy), lang)})" for c, r in top.head(2).iterrows())
    buys_zh = "和".join(f"{nm(c)}（{money(float(r.net_buy), lang)}）" for c, r in top.head(2).iterrows())
    sale = top.iloc[-1]
    sale_en = f"{nm(sale.name)} ({money(-float(sale.net_buy), lang)})"
    sale_zh = f"{nm(sale.name)}（{money(-float(sale.net_buy), lang)}）"
    stmt = L(lang, f"On {day(d1, lang)} Southbound investors held {money(float(ds['value'].iloc[-1]), lang)} of Hong Kong securities, {ds['share'].iloc[-1]:.1f}% of the market value of the stocks they can buy. "
                   f"Since {day(d0, lang)} their share moved {act_chg:+.2f} points at actual prices and {sh_chg:+.2f} at constant prices. The constant-price figure counts only shares changing hands, so "
                   f"price moves account for {px_part:+.2f} points. "
                   f"Net buying over the last {window} trading days was {money(float(bw['net_buy'].sum()), lang, True)} across all stocks. The largest purchases were {buys_en}; the largest sale was {sale_en}.",
             f"{day(d1, lang)}，南向投资者持有港股 {money(float(ds['value'].iloc[-1]), lang)}，占其可买股票市值的 {ds['share'].iloc[-1]:.1f}%。"
                   f"自 {day(d0, lang)}以来，其占比按当日价格计算变化 {act_chg:+.2f} 个百分点，按不变价格计算变化 {sh_chg:+.2f} 个百分点。不变价格只反映股份易手，因此股价变动带来的变化为 {px_part:+.2f} 个百分点。"
                   f"最近 {window} 个交易日，全部股票合计净买入 {money(float(bw['net_buy'].sum()), lang, True)}。净买入最多的是 {buys_zh}；净卖出最多的是 {sale_zh}。")
    pub = [{**p, "source": L(lang, p["source"], p["source_zh"]), "rebuilt_bn": float(ds["value"].loc[:pd.Timestamp(p["date"])].iloc[-1]) / 1e9 if pd.Timestamp(p["date"]) >= d0 else None} for p in HKEX_PUBLISHED]
    data = {
        "statement": stmt,
        "kpis": {"value": float(ds["value"].iloc[-1]), "share": float(ds["share"].iloc[-1]), "share_const_chg": sh_chg, "share_chg": float(ds["share"].iloc[-1] - ds["share"].iloc[0]),
                 "buy_window": float(bw["net_buy"].sum()), "buy_all": float(ball["net_buy"].sum()), "window": window, "breadth": int((bw["net_buy"] > 0).sum()), "n": int(bw["net_buy"].ne(0).sum())},
        "series": {k: [[d.date().isoformat(), None if pd.isna(v) else float(v)] for d, v in ds[k].items()] for k in ("value", "share", "share_const")},
        "published": pub,
        "top_buy": rows(top.head(15)), "top_sell": rows(top.tail(10).iloc[::-1]),
        "since": rows(ball.sort_values("net_buy", ascending=False).head(15)),
        "dates": {"start": d0.date().isoformat(), "window_start": dw.date().isoformat(), "end": d1.date().isoformat()},
    }
    return tr.finish(data, as_of=d1, notes=[L(lang, "Closing prices before the HKEX quotation sheets were collected come from a secondary source.", "开始保存港交所报价表之前的收盘价来自次级来源。")])


# ---------------------------------------------------------------- E3: persistence of Southbound share changes
def e3_panel(h: int = 20) -> tuple[pd.DataFrame, list[int]]:
    """E3 pairs: for each non-overlapping h-day anchor, each stock's past h-day change in Southbound % of issued (x),
    its next h-day change (y), market-value weight (w), the anchor date and the date y is known."""
    def build():
        w = wide()
        P, px = w["P"], w["px"]
        iss = store.issued_estimates()
        dates = P.index
        anchors = list(range(h, len(dates) - h, h))
        pairs = []
        for i in anchors:
            tp, t0, tn = dates[i - h], dates[i], dates[i + h]
            x = P.loc[t0] - P.loc[tp]
            y = P.loc[tn] - P.loc[t0]
            mv = (iss.reindex(P.columns) * px.loc[t0]).rename("w")
            f = pd.DataFrame({"x": x, "y": y, "w": mv}).dropna()
            f = f[f["w"] > 0]
            f["date"], f["known"] = t0, tn
            pairs.append(f)
        return pd.concat(pairs), anchors
    return store._memo_get(f"connect_e3_panel_{h}", 600, build)


def persistence_beta(asof, h: int = 20) -> float | None:
    """The E3 persistence slope as it stood on `asof`: pooled over pairs whose outcome was known by then."""
    panel, _ = e3_panel(h)
    train = panel[panel["known"] <= pd.Timestamp(asof)]
    if train.empty or not (train["x"] ** 2).sum():
        return None
    return float((train["x"] * train["y"]).sum() / (train["x"] ** 2).sum())


def _e3(h: int, lang: str) -> dict:
    from scipy import stats
    panel, anchors = e3_panel(h)
    dates = wide()["P"].index
    out = []
    for i in anchors:
        t0 = dates[i]
        train = panel[panel["known"] <= t0]
        if train["date"].nunique() < 1:
            continue
        beta = float((train["x"] * train["y"]).sum() / (train["x"] ** 2).sum())
        cur = panel[panel["date"] == t0]
        wt = cur["w"] / cur["w"].sum()
        drift = float((wt * cur["x"]).sum())
        e_p = (cur["y"] - beta * cur["x"]).abs()
        e_d = (cur["y"] - drift).abs()
        e_0 = cur["y"].abs()
        out.append({"date": t0.date().isoformat(), "n": int(len(cur)), "beta": beta, "mae_persist": float((wt * e_p).sum()),
                    "mae_drift": float((wt * e_d).sum()), "mae_zero": float((wt * e_0).sum())})
    r = pd.DataFrame(out)
    if len(r) < 3:
        raise ValueError("not enough periods")
    def test(a, b):
        diff = r[a] - r[b]
        return float(stats.ttest_1samp(diff, 0.0).pvalue), int((diff < 0).sum())
    p_pz, w_pz = test("mae_persist", "mae_zero")
    p_dz, w_dz = test("mae_drift", "mae_zero")
    p_pd, w_pd = test("mae_persist", "mae_drift")
    adj = experiments.holm({"persist": p_pz, "drift": p_dz})
    return {"r": r, "p": {"pz": adj["persist"], "dz": adj["drift"], "pd": p_pd, "pz_raw": p_pz, "dz_raw": p_dz}, "wins": {"pz": w_pz, "dz": w_dz, "pd": w_pd}}


@experiments.experiment("connect.persistence", "connect", order=10,
                        title={"en": "Southbound share of each stock, one month ahead", "zh": "南向在每只股票中的持股比例：预测下一个月"})
def exp_persistence(lang: str) -> dict:
    a, b = _e3(20, lang), _e3(5, lang)
    r, p, wn = a["r"], a["p"], a["wins"]
    test = L(lang, "paired t-test on period losses; Holm-adjusted across persistence and common drift against no change", "按期损失差的配对 t 检验；持续性、共同漂移对“不变”两项做 Holm 校正")
    comps = [
        experiments.comparison("ingredient", L(lang, "Stock's own past change against the market's average change", "个股自身过去变化对全市场平均变化"),
                               {"name": L(lang, "Common drift", "共同漂移"), "value": float(r["mae_drift"].mean()), "digits": 4},
                               {"name": L(lang, "Persistence", "持续性"), "value": float(r["mae_persist"].mean()), "digits": 4}, unit="pp", p_value=p["pd"],
                               test=L(lang, "paired t-test on period losses (not adjusted)", "按期损失差的配对 t 检验（未校正）")),
        experiments.comparison("naive", L(lang, "Persistence against no change", "持续性对“不变”"),
                               {"name": L(lang, "No change", "不变"), "value": float(r["mae_zero"].mean()), "digits": 4},
                               {"name": L(lang, "Persistence", "持续性"), "value": float(r["mae_persist"].mean()), "digits": 4}, unit="pp", p_value=p["pz"], test=test),
    ]
    head = experiments.headline(comps, "forecast")
    r5 = b["r"]
    return {**head,
            "question": L(lang, "If Southbound investors raised their share of a stock over the past month, will they keep raising it next month? Scored against no change and against the market's average change.",
                          "如果南向过去一个月提高了在某只股票中的持股比例，下个月会继续提高吗？对照“不变”和全市场平均变化。"),
            "metric": {"name": L(lang, "value-weighted mean absolute error of the change in Southbound % of issued shares", "按市值加权的南向持股比例变化的平均绝对误差"), "unit": "pp"},
            "sample": L(lang, f"{len(r)} non-overlapping 20-day periods, about {int(r['n'].median())} stocks each, {r['date'].iloc[0]} to {r['date'].iloc[-1]}; 5-day horizon: {len(r5)} periods",
                        f"{len(r)} 个互不重叠的 20 日期间，每期约 {int(r['n'].median())} 只股票，{r['date'].iloc[0]} 至 {r['date'].iloc[-1]}；5 日期限：{len(r5)} 期"),
            "finding": L(lang, f"20 days: persistence {r['mae_persist'].mean():.4f}, common drift {r['mae_drift'].mean():.4f}, no change {r['mae_zero'].mean():.4f} pp; persistence lower than no change in {wn['pz']} of {len(r)} periods "
                               f"(Holm p {p['pz']:.2f}); latest β {r['beta'].iloc[-1]:+.2f}. 5 days: persistence {r5['mae_persist'].mean():.4f}, no change {r5['mae_zero'].mean():.4f} pp.",
                         f"20 日：持续性 {r['mae_persist'].mean():.4f}，共同漂移 {r['mae_drift'].mean():.4f}，不变 {r['mae_zero'].mean():.4f} 个百分点；{len(r)} 期中持续性有 {wn['pz']} 期低于“不变”"
                               f"（Holm p {p['pz']:.2f}）；最新 β {r['beta'].iloc[-1]:+.2f}。5 日：持续性 {r5['mae_persist'].mean():.4f}，不变 {r5['mae_zero'].mean():.4f} 个百分点。"),
            "periods": r.to_dict("records"), "family": "H3"}


experiments.annotate("connect.persistence", evidence="oos_panel", family="H3")


# ---------------------------------------------------------------- E5: rebuild the published total
@experiments.experiment("connect.replication", "connect", order=11,
                        title={"en": "HKEX's Southbound portfolio value, rebuilt", "zh": "复算港交所公布的南向组合市值"})
def exp_replication(lang: str) -> dict:
    ds = daily_series()
    rows = []
    for p in HKEX_PUBLISHED:
        d = pd.Timestamp(p["date"])
        if d < ds.index[0] or d > ds.index[-1]:
            continue
        sub = ds.loc[:d].iloc[-1]
        rebuilt = float(sub["value"]) / 1e9
        rows.append({"date": p["date"], "published_bn": p["value_bn"], "rebuilt_bn": rebuilt, "error_pct": 100 * (rebuilt / p["value_bn"] - 1),
                     "price_coverage": float(sub["price_coverage"]), "source": L(lang, p["source"], p["source_zh"])})
    if not rows:
        raise ValueError("no published figure inside the stored history")
    err = max(abs(r["error_pct"]) for r in rows)
    ok = err <= 1.0
    return {"verdict": "improved" if ok else "not_improved", "role": "forecast",
            "question": L(lang, "Do the daily HKEXnews Southbound holdings, valued at closing prices, add up to the portfolio value HKEX publishes?",
                          "将披露易每日南向持股按收盘价估值并加总，结果是否与港交所公布的组合市值一致？"),
            "baseline": {"name": L(lang, "Published by HKEX", "港交所公布"), "value": rows[-1]["published_bn"], "digits": 0},
            "challenger": {"name": L(lang, "Rebuilt from holdings", "由持股复算"), "value": rows[-1]["rebuilt_bn"], "digits": 0},
            "improvement_pct": None,
            "metric": {"name": L(lang, "HK$ bn; tolerance ±1%", "十亿港元；容忍度 ±1%"), "unit": ""},
            "sample": L(lang, f"{len(rows)} published quarter-end figure" + ("" if len(rows) == 1 else "s"), f"{len(rows)} 个公布的季末数字"),
            "finding": L(lang, " ".join(f"{r['date']}: rebuilt HK${r['rebuilt_bn']:,.0f}bn against HK${r['published_bn']:,.0f}bn published ({r['error_pct']:+.2f}%, prices for {100 * r['price_coverage']:.1f}% of stocks held)." for r in rows),
                         " ".join(f"{r['date']}：复算 {r['rebuilt_bn'] * 10:,.0f} 亿港元，公布 {r['published_bn'] * 10:,.0f} 亿港元（{r['error_pct']:+.2f}%，{100 * r['price_coverage']:.1f}% 的所持股票有价格）。" for r in rows)),
            "rows": rows}


experiments.annotate("connect.replication", evidence="replication")


# ---------------------------------------------------------------- model cards
@model_card("connect.share", "connect", order=10)
def card_share(lang: str) -> dict:
    ds = daily_series()
    return {"name": L(lang, "Southbound share of market value", "南向持股占市值比例"), "kind": "measurement", "tier": "baseline",
            "purpose": L(lang, "How much of the eligible Hong Kong market mainland investors hold, at actual and constant prices.", "内地投资者持有可买港股市值的比例，分别按当日价格和不变价格计算。"),
            "spec": [r"s_t=\frac{\sum_i H_{i,t}\,p_{i,t}}{\sum_i N_i\,p_{i,t}}", r"s^{c}_t=\frac{\sum_i H_{i,t}\,p_{i,T}}{\sum_i N_i\,p_{i,T}}"],
            "symbols": [[r"H_{i,t}", L(lang, "shares held through Southbound", "南向持股")], [r"N_i", L(lang, "issued shares", "已发行股份")], [r"p_{i,T}", L(lang, "latest close", "最新收盘价")]],
            "estimation": {"method": L(lang, "Sum over eligible securities", "对合资格证券加总"), "sample": f"{ds.index[0]:%Y-%m-%d} → {ds.index[-1]:%Y-%m-%d}", "n": int(len(ds))},
            "fit": [{"label": L(lang, "Share, latest", "最新占比"), "value": float(ds["share"].iloc[-1]), "digits": 2, "unit": "%"},
                    {"label": L(lang, "Change at constant prices", "按不变价格计算的变化"), "value": float(ds["share_const"].iloc[-1] - ds["share_const"].iloc[0]), "digits": 2, "unit": "pp"}],
            "experiment": "connect.replication",
            "limits": L(lang, "Issued shares for stocks outside the CCASS sample are implied from the Southbound percentage, published to two decimals.", "CCASS 样本以外股票的已发行股份由南向持股比例推出，该比例只有两位小数。")}


@model_card("connect.persistence", "connect", order=11)
def card_persist(lang: str) -> dict:
    return {"name": L(lang, "Southbound persistence", "南向持股变化的持续性"), "kind": "forecast", "tier": "enhanced",
            "purpose": L(lang, "Next month's change in each stock's Southbound share from its change over the past month.", "用过去一个月的变化预测下个月每只股票的南向持股比例变化。"),
            "spec": [r"\widehat{s}_{i,t+h}-s_{i,t}=\beta\,(s_{i,t}-s_{i,t-h})"],
            "symbols": [[r"s_{i,t}", L(lang, "Southbound % of issued shares", "南向占已发行股份 %")], [r"\beta", L(lang, "pooled slope from earlier periods", "此前各期合并估计的斜率")]],
            "estimation": {"method": L(lang, "Expanding window, no intercept", "扩展窗口，无截距"), "sample": "", "n": None},
            "fit": [], "experiment": "connect.persistence",
            "limits": L(lang, "About ten monthly periods in twelve months of history; the test has little power.", "十二个月的历史只能分成约十期（每期一个月），检验功效低。")}
