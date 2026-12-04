"""Funds and ETFs: the Hong Kong fund market, who holds ETF units, and how an ad valorem trustee fee behaves.

  market        SFC fund statistics D1-D7: authorised funds, NAV and flows by type, HKEX-listed ETFs, ETF Connect
  etf holders   Southbound holdings of every ETF Connect ETF (HKEXnews, daily); units outstanding are implied by
                holding / (Southbound % of units)
  fee engine    a tiered trustee fee charged on daily NAV, applied to the Tracker Fund of Hong Kong (2800)
  E10           do Southbound flows forecast creations and redemptions in ETF Connect ETFs?
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from fastapi import APIRouter, Query

from ..core import cache, experiments, store
from ..core.modelcards import model_card
from ..core.paths import SEED
from ..core.http import BadInput, NotFound
from ..core.sources import sfc_funds
from ..core.trace import L, Trace, clean

router = APIRouter(prefix="/api/funds")
VERSION = "v2"

ETF_RE = re.compile(r"\bETF\b|TRACKER", re.I)
TRAHK = "02800"
# Tracker Fund of Hong Kong: trustee fee tiers, % a year of net asset value (Prospectus 17 Apr 2026, PDF pp.50-51,
# printed pp.40-41; Annual Report 2025, note 7(e)). Accrued daily (note 7(e)); on each day's NAV / 365, or 366 in a
# quarter that falls in a leap year (prospectus (a)), payable quarterly in arrears. Since 19 Sep 2025 each quarter's
# fee is the lower of the tiered amount and average daily NAV x 0.019% x days / 365.
TRAHK_TIERS = [(15e9, 0.045), (15e9, 0.030), (15e9, 0.020), (None, 0.015)]
TRAHK_CAP = 0.019
TRAHK_CAP_FROM = pd.Timestamp("2025-09-19")
TRAHK_TRUSTEE_CHANGE = pd.Timestamp("2025-10-08")   # Deed of retirement and appointment (HKEXnews notice, 15 Sep 2025)
TRAHK_URL = "https://www.trahk.com.hk/content/dam/hsvm/trahk/fund_docs/offering/TraHK_Factsheet-English.pdf"

TYPE_ZH = {"Index": "指数基金", "Money Market": "货币市场基金", "Equity": "股票基金", "Bond": "债券基金", "Mixed": "混合基金",
           "Feeder Funds": "联接基金", "Commodity and Virtual asset": "商品及虚拟资产", "Guaranteed": "保本基金", "Hedge": "对冲基金",
           "Total": "合计", "Sub-total": "小计", "Fixed Income & Currency": "固定收益及货币", "Commodity": "商品",
           "Multi Asset": "多元资产", "Virtual Asset": "虚拟资产"}


def money(x: float, lang: str, ccy: str = "HK$", signed: bool = False, d: int = 1) -> str:
    """HK$ or US$ amount given in units: en 'HK$88.5bn' / '−HK$1.0bn'; zh '885 亿港元'."""
    sign = "−" if x < 0 else ("+" if signed and x > 0 else "")
    a = abs(x)
    if lang == "zh":
        unit = "港元" if ccy == "HK$" else "美元"
        if a >= 1e12:
            return f"{sign}{a / 1e12:,.2f} 万亿{unit}"
        if a >= 1e10:
            return f"{sign}{a / 1e8:,.0f} 亿{unit}"
        if a >= 1e8:
            return f"{sign}{a / 1e8:,.1f} 亿{unit}"
        return f"{sign}{a / 1e4:,.0f} 万{unit}"
    return f"{sign}{ccy}{a / 1e12:,.2f}tn" if a >= 1e12 else (f"{sign}{ccy}{a / 1e9:,.{d}f}bn" if a >= 1e9 else f"{sign}{ccy}{a / 1e6:,.{d}f}m")


def day(d, lang: str) -> str:
    d = pd.Timestamp(d)
    return f"{d.year} 年 {d.month} 月 {d.day} 日" if lang == "zh" else f"{d.day} {d:%b %Y}"


def tlabel(x: str, lang: str) -> str:
    return TYPE_ZH.get(x, x) if lang == "zh" else x


def etf_name(name: str) -> str:
    s = re.sub(r"\s*-\s*HKD (TRADED UNITS|COUNTER)\s*$", "", str(name), flags=re.I)
    s = re.sub(r"\s*-HKD (TRADED UNITS|COUNTER)\s*$", "", s, flags=re.I)
    return store.short_name(s)


# ---------------------------------------------------------------- fee engine
def parse_tiers(spec: str | None, lang: str = "en") -> list[tuple[float | None, float]]:
    """'15:0.045;15:0.030;15:0.020;:0.015' -> [(15e9, 0.045), ..., (None, 0.015)]. Band sizes in HK$bn, rates in % a year."""
    if not spec:
        return list(TRAHK_TIERS)
    out = []
    try:
        for part in spec.split(";"):
            if not part.strip():
                continue
            size, rate = part.split(":")
            size = size.strip()
            out.append((float(size) * 1e9 if size not in ("", "inf", "rest") else None, float(rate)))
    except ValueError:
        raise BadInput(L(lang, "Write each band as size in HK$bn and rate in %, e.g. 15:0.045;15:0.030;:0.015",
                         "每一档写成规模（十亿港元）和费率（%），例如 15:0.045;15:0.030;:0.015")) from None
    if any((sz is not None and sz <= 0) or r < 0 for sz, r in out):
        raise BadInput(L(lang, "Band sizes must be positive and rates not negative.", "档位规模必须大于零，费率不能为负。"))
    if not out or out[-1][0] is not None:
        out.append((None, out[-1][1] if out else 0.0))
    return out


def tiered_fee(nav: float, tiers) -> float:
    """Annual fee in HK$ on a net asset value, each band at its own rate."""
    fee, rem = 0.0, max(float(nav), 0.0)
    for size, rate in tiers:
        amt = rem if size is None else min(rem, size)
        fee += amt * rate / 100
        rem -= amt
        if rem <= 0:
            break
    return fee


def annual_fee(nav: float, tiers, cap: float | None = None) -> float:
    """Annual fee with an optional cap on the average rate (% a year): the lower of the tiered fee and NAV x cap."""
    f = tiered_fee(nav, tiers)
    return min(f, max(float(nav), 0.0) * cap / 100) if cap else f


def cap_binds(nav: float, tiers, cap: float | None) -> bool:
    return bool(cap) and nav > 0 and nav * cap / 100 < tiered_fee(nav, tiers)


def marginal_rate(nav: float, tiers, cap: float | None = None) -> float:
    if cap_binds(nav, tiers, cap):
        return cap
    lo = 0.0
    for size, rate in tiers:
        if size is None or nav < lo + size:
            return rate
        lo += size
    return tiers[-1][1]


def calendar_nav(df: pd.DataFrame) -> pd.Series:
    """NAV on every calendar day: NAV per unit on a dealing day x units after that day's creations and redemptions
    (units are published 'prior to any current day transaction', so they are taken from the next dealing day);
    weekends and holidays carry the last dealing day's NAV."""
    units_after = df["units_outstanding"].shift(-1).fillna(df["units_outstanding"])
    s = (df["nav_per_unit"] * units_after).sort_index()
    return s.reindex(pd.date_range(s.index[0], s.index[-1], freq="D")).ffill()


def accrue(nav: pd.Series, tiers, cap: float | None = None, cap_from=None) -> pd.Series:
    """Daily accrual on calendar days: each day carries the tiered annual fee on that day's NAV / 365 (366 in a leap
    year). With a cap, each calendar quarter (from cap_from) is scaled down to average NAV x cap x days / 365 when
    that is lower; days in a quarter not yet finished are capped on the days so far."""
    cal = nav.sort_index()
    cal = cal.reindex(pd.date_range(cal.index[0], cal.index[-1], freq="D")).ffill()
    ylen = np.where(cal.index.is_leap_year, 366, 365)
    daily = pd.Series([tiered_fee(v, tiers) for v in cal.values], index=cal.index) / ylen
    if not cap:
        return daily
    start = pd.Timestamp(cap_from) if cap_from is not None else cal.index[0]
    out = daily.copy()
    for _, idx in cal.groupby(cal.index.to_period("Q")).groups.items():
        idx = idx[idx >= start]
        if not len(idx):
            continue
        tiered_q = daily.loc[idx].sum()
        cap_q = float((cal.loc[idx] * cap / 100 / ylen[cal.index.get_indexer(idx)]).sum())
        if cap_q < tiered_q:
            out.loc[idx] = daily.loc[idx] * cap_q / tiered_q
    return out


# ---------------------------------------------------------------- data
def trahk() -> pd.DataFrame:
    """TraHK daily NAV per unit, units outstanding and fund size (HK$), from the daily HKEXnews announcements."""
    def build():
        frames = [pd.read_parquet(SEED / "trahk_nav.parquet"), *store.live_frames("trahk", "*_nav.parquet")]
        df = pd.concat(frames, ignore_index=True)
        df["date"] = pd.to_datetime(df["date"])
        return df.drop_duplicates("date", keep="last").sort_values("date").set_index("date")
    df = store._memo_get("trahk_nav", 600, build)
    cache.note_source({"key": "kept_trahk_nav", "provider": "HKEXnews (daily announcements by the fund's manager)",
                       "dataset": "Tracker Fund of Hong Kong: NAV per unit, units outstanding, fund size", "cadence": "daily",
                       "unit": "HK$; units", "url": "https://www.hkexnews.hk", "as_of": df.index.max().date().isoformat(),
                       "retrieved_at": cache.now_iso(), "status": "ok"})
    return df


def etf_units() -> pd.DataFrame:
    """Southbound holding and share of units for every ETF in the Southbound data; implied units outstanding."""
    sb = store.southbound()
    e = sb[sb["name"].astype(str).str.contains(ETF_RE)].dropna(subset=["pct", "holding"]).copy()
    e = e[e["pct"] > 0]
    e["units"] = e["holding"] / (e["pct"] / 100)
    return e[["date", "code", "name", "holding", "pct", "units"]].reset_index(drop=True)


def sfc() -> pd.DataFrame:
    return sfc_funds.stats()


def _series(df, table, metric, period="point", domicile=None, cats=None, scale=1.0):
    q = df[(df["table"] == table) & (df["metric"] == metric) & (df["period"] == period)]
    if domicile:
        q = q[q["domicile"] == domicile]
    w = q.pivot_table(index="date", columns="category", values="value", aggfunc="last").sort_index() * scale
    return w[[c for c in cats if c in w.columns]] if cats else w


# ---------------------------------------------------------------- endpoints
@router.get("/summary")
def summary(lang: str = "en"):
    tr = Trace(lang)
    t = tr.t
    with tr.step(t("Read SFC fund statistics", "读取证监会基金统计"), t("Tables D1–D7: authorised funds, NAV and flows by type, HKEX-listed ETFs, Mutual Recognition of Funds, ETF Connect.",
                                                                       "D1–D7 表：认可基金数量、按类型划分的资产净值和资金流向、港交所上市 ETF、基金互认、ETF 通。"), "data") as st:
        df = sfc()
        st["facts"][t("rows", "行数")] = len(df)
        st["facts"][t("latest quarter", "最新季度")] = df["date"].max().date().isoformat()
    types = ["Index", "Money Market", "Equity", "Bond", "Mixed", "Feeder Funds", "Commodity and Virtual asset"]
    nav = _series(df, "D3a", "nav", cats=types + ["Total"])
    flows = _series(df, "D4", "net_flow", period="3M", cats=types + ["Total"])
    etf_mc = _series(df, "D5", "market_cap", cats=["ETF | Equity", "ETF | Fixed Income & Currency", "ETF | Commodity", "ETF | Virtual Asset", "ETF | Multi Asset", "L&I | Sub-total", "Total"])
    etf_n = _series(df, "D5", "number_of_products", cats=["ETF | Sub-total", "L&I | Sub-total", "Total"])
    etf_flow = _series(df, "D5", "net_flow", period="3M", cats=["Total"])
    conn = df[df["table"] == "D7"].pivot_table(index="date", columns="metric", values="value", aggfunc="last").sort_index()
    mrf = df[(df["table"] == "D6") & (df["period"] == "3M") & (df["metric"] == "net_flow")].pivot_table(index="date", columns="domicile", values="value", aggfunc="last").sort_index()
    q1, q0 = nav.index[-1], nav.index[-2]
    with tr.step(t("Southbound holdings of ETFs", "南向持有的 ETF"), t("Daily HKEXnews Southbound shareholding for every ETF in ETF Connect, valued at closing prices; units outstanding implied by holding ÷ share of units.",
                                                                       "披露易每日南向持股中的全部 ETF 通合资格 ETF，按收盘价估值；流通份额 = 持有份额 ÷ 持有比例。"), "compute") as st:
        e = etf_units()
        last = e["date"].max()
        cur = e[e["date"] == last].copy()
        px = store.prices_on(last)
        cur["price"] = cur["code"].map(px)
        cur["sb_value"] = cur["holding"] * cur["price"]
        cur["aum"] = np.where(cur["pct"] >= 1, cur["units"] * cur["price"], np.nan)
        base = e[e["date"] == e["date"].min()].set_index("code")
        cur["pct_chg"] = cur["pct"] - cur["code"].map(base["pct"])
        cur["units_chg_pct"] = np.where(cur["pct"] >= 5, 100 * (cur["units"] / cur["code"].map(base["units"]) - 1), np.nan)
        cur = cur.sort_values("sb_value", ascending=False)
        sb_total = float(cur["sb_value"].sum())
        st["facts"][t("ETFs", "ETF 数")] = int(len(cur))
        st["facts"][t("Southbound value", "南向持有市值")] = f"HK${sb_total / 1e9:,.1f}bn"
    top = cur.iloc[0]
    q_etf = etf_flow["Total"]
    ytd = float(q_etf[q_etf.index.year == q_etf.index[-1].year].sum())
    mc = float(etf_mc["Total"].iloc[-1]) * 1e6
    navt, navp = float(nav["Total"].iloc[-1]) * 1e6, float(nav["Total"].iloc[-2]) * 1e6
    s1 = L(lang, f"Hong Kong-listed ETFs and leveraged and inverse products were worth {money(mc, lang, d=0)} at {day(etf_mc.index[-1], lang)} (SFC Table D5), "
                 f"after net flows of {money(ytd * 1e9, lang, signed=True)} over the year to date, {money(q_etf.iloc[-1] * 1e9, lang, signed=True)} of it in the latest quarter.",
           f"截至 {day(etf_mc.index[-1], lang)}，港交所上市的 ETF 和杠杆及反向产品市值 {money(mc, lang)}（证监会 D5 表），年初至今净流入 {money(ytd * 1e9, lang, signed=True)}，"
           f"其中最近一个季度 {money(q_etf.iloc[-1] * 1e9, lang, signed=True)}。")
    s2 = L(lang, f"On {day(last, lang)} Southbound investors held {money(sb_total, lang)} of {len(cur)} ETF Connect ETFs, including {top['pct']:.0f}% of the units of {etf_name(top['name'])} ({top['code'][1:]}).",
           f"{day(last, lang)}，南向投资者通过 ETF 通持有 {len(cur)} 只 ETF，共 {money(sb_total, lang)}，其中持有 {etf_name(top['name'])}（{top['code'][1:]}）{top['pct']:.0f}% 的份额。")
    mmf_q = float(flows["Money Market"].iloc[-1]) if "Money Market" in flows else np.nan
    s3 = L(lang, f"Hong Kong-domiciled public funds held {money(navt, lang, 'US$', d=0)} at {day(q1, lang)} (Table D3a), {100 * (navt / navp - 1):+.1f}% on the quarter; "
                 f"money-market funds took {money(mmf_q * 1e6, lang, 'US$')} of net subscriptions in the quarter, the most of any fund type.",
           f"香港注册的公众基金资产净值 {money(navt, lang, 'US$')}（D3a 表，{day(q1, lang)}），环比 {100 * (navt / navp - 1):+.1f}%；货币市场基金当季净认购 {money(mmf_q * 1e6, lang, 'US$')}，各类基金中最多。")
    if not (flows.iloc[-1][[c for c in types if c in flows]].idxmax() == "Money Market"):
        s3 = s3.replace(", the most of any fund type", "").replace("，各类基金中最多", "")
    stmt = " ".join([s1, s2, s3]) if lang != "zh" else s1 + s2 + s3

    def pts(w, col, scale=1.0):
        return [[d.date().isoformat(), float(v) * scale] for d, v in w[col].dropna().items()] if col in w else []
    data = {
        "statement": stmt,
        "kpis": {
            "etf_mcap": float(etf_mc["Total"].iloc[-1]) * 1e6, "etf_mcap_yoy": float(100 * (etf_mc["Total"].iloc[-1] / etf_mc["Total"].iloc[-5] - 1)) if len(etf_mc) > 4 else None,
            "etf_products": int(etf_n["Total"].iloc[-1]), "etf_flow_q": float(q_etf.iloc[-1]) * 1e9, "etf_flow_ytd": ytd * 1e9,
            "fund_nav_usd": float(nav["Total"].iloc[-1]) * 1e6, "fund_nav_qoq": float(100 * (nav["Total"].iloc[-1] / nav["Total"].iloc[-2] - 1)),
            "fund_flow_q_usd": float(flows["Total"].iloc[-1]) * 1e6, "mmf_flow_q_usd": mmf_q * 1e6,
            "sb_etf_value": sb_total, "sb_etf_n": int(len(cur)), "etf_connect_flow_q": float(conn["net_flow"].iloc[-1]) * 1e6 if "net_flow" in conn else None,
            "quarter": q1.date().isoformat(), "sb_date": last.date().isoformat(),
        },
        "nav_by_type": {"types": [{"id": c, "label": tlabel(c, lang)} for c in types if c in nav], "series": {c: pts(nav, c, 1e6) for c in types + ["Total"] if c in nav}},
        "flows_by_type": {"types": [{"id": c, "label": tlabel(c, lang)} for c in types if c in flows], "series": {c: pts(flows, c, 1e6) for c in types + ["Total"] if c in flows}},
        "etf": {"mcap": {c: pts(etf_mc, c, 1e6) for c in etf_mc.columns}, "labels": {c: tlabel(c.split(" | ")[-1], lang) if c.startswith("ETF") else (L(lang, "Leveraged and inverse", "杠杆及反向产品") if c.startswith("L&I") else tlabel(c, lang)) for c in etf_mc.columns},
                "flow": pts(etf_flow, "Total", 1e9), "count": {c: pts(etf_n, c) for c in etf_n.columns}},
        "connect": {m: [[d.date().isoformat(), float(v)] for d, v in conn[m].dropna().items()] for m in conn.columns},
        "mrf": {k: [[d.date().isoformat(), float(v) * 1e6] for d, v in mrf[k].dropna().items()] for k in mrf.columns},
        "etfs": [{"code": r.code, "name": etf_name(r.name), "pct": float(r.pct), "pct_chg": None if pd.isna(r.pct_chg) else float(r.pct_chg),
                  "holding": float(r.holding), "sb_value": None if pd.isna(r.sb_value) else float(r.sb_value), "aum": None if pd.isna(r.aum) else float(r.aum),
                  "units_chg_pct": None if pd.isna(r.units_chg_pct) else float(r.units_chg_pct), "price": None if pd.isna(r.price) else float(r.price)}
                 for r in cur.itertuples()],
        "base_date": e["date"].min().date().isoformat(),
    }
    return tr.finish(data, as_of=last, notes=[L(lang, "Units outstanding are implied by Southbound holding ÷ Southbound share of units and are shown only where that share is at least 1% (5% for changes), because the share is published to two decimals.",
                                                 "流通份额由南向持有份额 ÷ 南向持有比例推算；持有比例只公布到两位小数，因此仅在比例不低于 1% 时显示份额（显示变化时要求不低于 5%）。")])


@router.get("/etf")
def etf(code: str = Query("03033"), lang: str = "en"):
    tr = Trace(lang)
    t = tr.t
    code = str(code).strip().zfill(5)
    with tr.step(t("Southbound holding, daily", "南向每日持有"), t("HKEXnews Southbound shareholding for this ETF on every trading day kept.", "披露易每个交易日该 ETF 的南向持股。"), "data") as st:
        e = etf_units()
        s = e[e["code"] == code].sort_values("date").set_index("date")
        if s.empty:
            raise NotFound(t(f"{code} is not held through Southbound Stock Connect, so there is no daily holding for it.",
                             f"{code} 不在港股通（南向）合资格范围内，没有每日南向持股数据。"))
        st["facts"][t("days", "天数")] = len(s)
    with tr.step(t("Units and value", "份额和市值"), t("Units outstanding = Southbound holding ÷ Southbound share; value at the closing price.", "流通份额 = 南向持有 ÷ 南向占比；按收盘价估值。"), "compute") as st:
        px = store.price_wide()[code] if code in store.price_wide().columns else pd.Series(dtype=float)
        s["price"] = px.reindex(s.index).ffill()
        reliable = s["pct"].median() >= 1
        s["other"] = s["units"] - s["holding"]
        st["facts"][t("median Southbound share", "南向占比中位数")] = f"{s['pct'].median():.2f}%"
    d0, d1 = s.index[0], s.index[-1]
    data = {
        "code": code, "name": etf_name(s["name"].iloc[-1]), "reliable": bool(reliable),
        "series": {k: [[d.date().isoformat(), None if pd.isna(v) else float(v)] for d, v in s[k].items()] for k in ("pct", "holding", "units", "other", "price")},
        "change": {"units_pct": float(100 * (s["units"].iloc[-1] / s["units"].iloc[0] - 1)) if reliable else None,
                   "holding_pct": float(100 * (s["holding"].iloc[-1] / s["holding"].iloc[0] - 1)),
                   "pct_pp": float(s["pct"].iloc[-1] - s["pct"].iloc[0]), "from": d0.date().isoformat(), "to": d1.date().isoformat()},
    }
    return tr.finish(data, as_of=d1)


@router.get("/fee")
def fee(tiers: str | None = None, nav_bn: float | None = None, move: float = 0.0, since: str | None = None, cap: float | None = TRAHK_CAP, lang: str = "en"):
    """Tiered trustee fee: at a chosen fund size, along TraHK's actual NAV, and the split of TraHK's change in size."""
    tr = Trace(lang)
    t = tr.t
    tt = parse_tiers(tiers, lang)
    with tr.step(t("Fee schedule", "费率档位"), t("Each band of net asset value is charged at its own annual rate.", "资产净值的每一档按各自的年费率收取。"), "rule") as st:
        st["facts"][t("bands", "档数")] = len(tt)
        st["facts"][t("rates", "费率")] = " / ".join(f"{r:.3f}%" for _, r in tt)
        cap = cap if cap and cap > 0 else None
        st["facts"][t("cap on the average rate", "平均费率上限")] = f"{cap:.3f}%" if cap else t("none", "无")
    with tr.step(t("TraHK daily NAV", "盈富基金每日资产净值"), t("NAV per unit, units outstanding and fund size from the manager's daily HKEXnews announcements.", "管理人每日在披露易公布的每单位资产净值、流通份额和基金规模。"), "data") as st:
        df = trahk()
        st["facts"][t("days", "天数")] = len(df)
        st["facts"][t("latest", "最新")] = df.index.max().date().isoformat()
    latest_aum = float(df["aum_hkd"].iloc[-1])
    if nav_bn is not None and not nav_bn > 0:
        raise BadInput(t("Enter a fund size above zero, in HK$bn.", "请输入大于零的基金规模（十亿港元）。"))
    nav = (nav_bn * 1e9 if nav_bn else latest_aum) * (1 + move / 100)
    if not nav > 0:
        raise BadInput(t("The fund size after the market move has to be above zero.", "市场变动后的基金规模必须大于零。"))
    with tr.step(t("Fee at the chosen size", "所选规模下的费用"), t("Annual fee, effective rate and the rate on the next dollar.", "年费、平均费率和边际费率。"), "compute") as st:
        annual = annual_fee(nav, tt, cap)
        binds = cap_binds(nav, tt, cap)
        eff = 100 * annual / nav if nav else None
        marg = marginal_rate(nav, tt, cap)
        elastic = marg / eff if eff else None
        st["facts"][t("annual fee", "年费")] = f"HK${annual / 1e6:,.1f}m"
        st["facts"][t("effective rate", "平均费率")] = f"{eff:.4f}%"
        st["facts"][t("cap binds", "上限生效")] = t("yes", "是") if binds else t("no", "否")
    with tr.step(t("Accrue along the actual NAV", "按实际资产净值计提"), t("Calendar-day accrual on each day's NAV / 365; each quarter is held to the cap on its average NAV when the cap is lower.", "按日历日计提，每天按当天资产净值的年费除以 365；季度合计高于按平均资产净值计算的上限时，按上限收取。"), "compute") as st:
        acc = accrue(calendar_nav(df), tt, cap, TRAHK_CAP_FROM if cap else None)
        try:
            start = pd.Timestamp(since) if since else TRAHK_TRUSTEE_CHANGE
        except ValueError:
            raise BadInput(t("Write the start date as YYYY-MM-DD.", "起算日请按 YYYY-MM-DD 格式填写。")) from None
        start = min(max(start, df.index.min()), df.index.max())
        since_acc = float(acc[acc.index >= start].sum())
        monthly = acc.resample("ME").sum()
        st["facts"][t("accrued since", "起算日")] = start.date().isoformat()
        st["facts"][t("accrued", "已计提")] = f"HK${since_acc / 1e6:,.1f}m"
    with tr.step(t("Split the change in fund size", "拆分基金规模变化"), t("Units × change in NAV per unit (market), NAV per unit × change in units (creations and redemptions), and their product.",
                                                                       "份额 × 每单位资产净值变化（市场），每单位资产净值 × 份额变化（申购和赎回），以及两者的乘积。"), "compute") as st:
        a = df[df.index >= start].iloc[0]
        b = df.iloc[-1]
        dn, du = b["nav_per_unit"] - a["nav_per_unit"], b["units_outstanding"] - a["units_outstanding"]
        split = {"from": df[df.index >= start].index[0].date().isoformat(), "to": df.index[-1].date().isoformat(),
                 "aum0": float(a["aum_hkd"]), "aum1": float(b["aum_hkd"]), "market": float(a["units_outstanding"] * dn),
                 "flows": float(a["nav_per_unit"] * du), "interaction": float(du * dn), "units0": float(a["units_outstanding"]), "units1": float(b["units_outstanding"])}
        fee0, fee1 = annual_fee(split["aum0"], tt, cap), annual_fee(split["aum1"], tt, cap)
        split["fee0"], split["fee1"] = fee0, fee1
        st["facts"][t("market", "市场")] = f"HK${split['market'] / 1e9:+,.1f}bn"
        st["facts"][t("creations − redemptions", "申购 − 赎回")] = f"HK${split['flows'] / 1e9:+,.1f}bn"
    cross = None
    if cap:
        lo_, hi_ = 1e6, 1e13
        if cap_binds(lo_, tt, cap) and not cap_binds(hi_, tt, cap):
            for _ in range(80):
                mid = (lo_ + hi_) / 2
                lo_, hi_ = (mid, hi_) if cap_binds(mid, tt, cap) else (lo_, mid)
            cross = lo_
    curve_max = max(2.0 * latest_aum, nav * 1.3, 60e9, (cross or 0) * 1.25)
    grid = np.linspace(0, curve_max, 121)
    capnote_en = (f"The {cap:.3f}% cap binds below {money(cross, lang)}, so at this size the fee moves one for one with the fund: a 10% fall in NAV is a 10% fall in the fee. " if binds and cross else
                  (f"The cap does not bind at this size; it would below {money(cross, lang)}. " if cross else ""))
    capnote_zh = (f"{cap:.3f}% 的上限在规模低于 {money(cross, lang)}时生效，因此在此规模下费用与基金规模同比例变动：资产净值下跌 10%，费用也减少 10%。" if binds and cross else
                  (f"在此规模下上限不生效；规模低于 {money(cross, lang)}时才生效。" if cross else ""))
    stmt = L(lang, f"At {money(nav, lang)} the schedule charges {money(annual, lang)} a year, an average {eff:.4f}%; the next dollar pays {marg:.3f}%, so a 10% larger fund pays about {10 * elastic:.1f}% more. " + capnote_en +
                   f"Along TraHK's published NAV the fee accrued {money(since_acc, lang)} from {day(start, lang)} to {day(df.index[-1], lang)}; "
                   f"over that time the fund went from {money(split['aum0'], lang)} to {money(split['aum1'], lang)}: {money(split['market'], lang, signed=True)} from market moves, "
                   + f"{money(split['flows'], lang, signed=True)} from net " + ("redemptions" if split["flows"] < 0 else "creations")
                   + f" and {money(split['interaction'], lang, signed=True)} from the two together.",
             f"在 {money(nav, lang)}的规模下，这套费率每年收取 {annual / 1e4:,.0f} 万港元，平均费率 {eff:.4f}%；新增每一元按 {marg:.3f}% 收费，因此基金规模增加 10% 时，费用约增加 {10 * elastic:.1f}%。" + capnote_zh +
                   f"按盈富基金公布的每日资产净值，{day(start, lang)}至 {day(df.index[-1], lang)}累计计提 {since_acc / 1e4:,.0f} 万港元；"
                   f"同期基金规模从 {money(split['aum0'], lang)}变为 {money(split['aum1'], lang)}，其中市场 {money(split['market'], lang, signed=True)}，"
                   + (f"净赎回 {money(-split['flows'], lang)}" if split["flows"] < 0 else f"净申购 {money(split['flows'], lang)}")
                   + f"，两者的交叉 {money(split['interaction'], lang, signed=True)}。")
    data = {
        "statement": stmt,
        "tiers": [{"size": s_, "rate": r} for s_, r in tt],
        "at": {"nav": nav, "annual": annual, "effective": eff, "marginal": marg, "elasticity": elastic, "latest_aum": latest_aum, "move": move, "cap": cap, "binds": binds, "cross": cross},
        "curve": [[float(x), annual_fee(x, tt, cap), 100 * annual_fee(x, tt, cap) / x if x else None, tiered_fee(x, tt)] for x in grid],
        "path": [[d.date().isoformat(), float(r.aum_hkd), float(r.nav_per_unit), float(r.units_outstanding), annual_fee(r.aum_hkd, tt, cap if d >= TRAHK_CAP_FROM else None)] for d, r in df.iterrows()],
        "monthly": [[d.date().isoformat(), float(v)] for d, v in monthly.items()],
        "accrued_since": since_acc, "since": start.date().isoformat(), "trustee_change": TRAHK_TRUSTEE_CHANGE.date().isoformat(),
        "split": split,
    }
    return tr.finish(data, as_of=df.index.max(), notes=[L(lang, "Fee schedule and cap from the TraHK prospectus (17 Apr 2026, printed pp.40–41, PDF pp.50–51) and Annual Report 2025 (note 7(e)); HSBC Institutional Trust Services (Asia) Limited has been trustee since 8 Oct 2025.",
                                                          "费率和上限出自盈富基金销售文件（2026 年 4 月 17 日，印刷页第 40–41 页，PDF 第 50–51 页）和 2025 年年报附注 7(e)；汇丰机构信托服务（亚洲）有限公司自 2025 年 10 月 8 日起任受托人。")])


# ---------------------------------------------------------------- E10: do Southbound flows forecast creations and redemptions?
TRAIN_END = pd.Timestamp("2026-05-29")
OOS_START = pd.Timestamp("2026-06-01")
STEP = 5


CUT = 5.0                          # entry rule: median Southbound share of at least 5% before June 2026
CUTS = (3.0, 5.0, 10.0, 20.0)      # the same comparison at other cuts, as a check on the threshold


def flow_panel(cut: float = CUT) -> pd.DataFrame:
    """Non-overlapping 5-trading-day periods per ETF: past Southbound change, past own change, next change (all % of units)."""
    e = etf_units()
    med = e[e["date"] <= TRAIN_END].groupby("code")["pct"].median()
    codes = med[med >= cut].index
    sel = e[e["code"].isin(codes)]
    U = sel.pivot_table(index="date", columns="code", values="units", aggfunc="last").sort_index()
    H = sel.pivot_table(index="date", columns="code", values="holding", aggfunc="last").sort_index()
    dates = U.index
    rows = []
    for i in range(STEP, len(dates) - STEP, STEP):
        tp, t0, tn = dates[i - STEP], dates[i], dates[i + STEP]
        u_p, u_0, u_n = U.loc[tp], U.loc[t0], U.loc[tn]
        x_sb = 100 * (H.loc[t0] - H.loc[tp]) / u_p
        x_own = 100 * (u_0 - u_p) / u_p
        y = 100 * (u_n - u_0) / u_0
        f = pd.DataFrame({"x_sb": x_sb, "x_own": x_own, "y": y}).dropna()
        f["date"], f["known"] = t0, tn
        rows.append(f.rename_axis("code").reset_index())
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def _ols(x, y):
    X = np.column_stack([np.ones(len(x)), x])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    return b


def _e10_losses(p: pd.DataFrame) -> pd.DataFrame:
    periods = sorted(p.loc[p["date"] >= OOS_START, "date"].unique())
    out = []
    for d in periods:
        train = p[p["known"] <= d]
        if train["date"].nunique() < 10:
            continue
        b_sb = _ols(train["x_sb"].values, train["y"].values)
        b_own = _ols(train["x_own"].values, train["y"].values)
        cur = p[p["date"] == d]
        e_sb = (cur["y"] - (b_sb[0] + b_sb[1] * cur["x_sb"])).abs()
        e_own = (cur["y"] - (b_own[0] + b_own[1] * cur["x_own"])).abs()
        e_0 = cur["y"].abs()
        out.append({"date": pd.Timestamp(d).date().isoformat(), "n": int(len(cur)), "mae_sb": float(e_sb.mean()), "mae_own": float(e_own.mean()), "mae_zero": float(e_0.mean()),
                    "rmse_sb": float(np.sqrt(((cur["y"] - (b_sb[0] + b_sb[1] * cur["x_sb"])) ** 2).mean())), "rmse_zero": float(np.sqrt((cur["y"] ** 2).mean())),
                    "b_sb": float(b_sb[1]), "b_own": float(b_own[1])})
    return pd.DataFrame(out)


def _e10_tests(r: pd.DataFrame) -> dict:
    from scipy import stats
    from .cash import _dm
    res = {}
    bw = max(1, int(len(r) ** (1 / 3)))
    for k, ref in (("zero", "mae_zero"), ("own", "mae_own")):
        diff = r["mae_sb"] - r[ref]
        se = float(diff.std(ddof=1) / np.sqrt(len(diff)))
        res[k] = {"p": float(stats.ttest_1samp(diff, 0.0).pvalue), "p_dm": _dm(diff.values, bw), "wins": int((diff < 0).sum())}
    adj = experiments.holm({k: v["p"] for k, v in res.items()})
    adj_dm = experiments.holm({k: v["p_dm"] for k, v in res.items()})
    for k in res:
        res[k]["p_adj"], res[k]["p_dm_adj"] = adj[k], adj_dm[k]
    res["bw"] = bw
    return res


def _word(lo_better: bool, p: float, lang: str) -> str:
    if not lo_better:
        return L(lang, "does not beat it", "未胜过")
    return L(lang, "beats it", "胜过") if p < experiments.LEVEL else L(lang, "too close to call", "难分高下")


@experiments.experiment("funds.etf_flows", "funds", order=10,
                        title={"en": "ETF creations and redemptions, one week ahead", "zh": "ETF 申购和赎回：预测下一周"})
def exp_etf_flows(lang: str) -> dict:
    p = flow_panel(CUT)
    if p.empty:
        raise ValueError("no ETF passes the Southbound-share filter")
    r = _e10_losses(p)
    if len(r) < 3:
        raise ValueError("not enough out-of-sample periods")
    res = _e10_tests(r)
    test = L(lang, f"paired t-test on period mean losses, Holm-adjusted across the two comparisons; Diebold–Mariano with the HLN correction (bandwidth {res['bw']}) as a check",
             f"按期平均损失差的配对 t 检验，两项比较做 Holm 校正；以 HLN 修正的 Diebold–Mariano 检验（带宽 {res['bw']}）复核")
    comps = [
        experiments.comparison("ingredient", L(lang, "Southbound flow against the ETF's own past flow", "南向流量对自身过去流量"),
                               {"name": L(lang, "Own past change in units", "自身过去的份额变化"), "value": float(r["mae_own"].mean()), "digits": 3},
                               {"name": L(lang, "Past Southbound change", "过去的南向变化"), "value": float(r["mae_sb"].mean()), "digits": 3},
                               unit="%", p_value=res["own"]["p_adj"], test=test),
        experiments.comparison("naive", L(lang, "Southbound flow against no creations or redemptions", "南向流量对“无申赎”"),
                               {"name": L(lang, "No change in units", "份额不变"), "value": float(r["mae_zero"].mean()), "digits": 3},
                               {"name": L(lang, "Past Southbound change", "过去的南向变化"), "value": float(r["mae_sb"].mean()), "digits": 3},
                               unit="%", p_value=res["zero"]["p_adj"], test=test),
    ]
    head = experiments.headline(comps, "forecast")
    n_etf = p["code"].nunique()
    sens = []
    for c in CUTS:
        pc = flow_panel(c) if c != CUT else p
        rc = _e10_losses(pc) if not pc.empty else pd.DataFrame()
        if len(rc) < 3:
            continue
        tc = _e10_tests(rc)
        sens.append({"cut": c, "etfs": int(pc["code"].nunique()), "weeks": int(len(rc)), "mae_sb": float(rc["mae_sb"].mean()), "mae_own": float(rc["mae_own"].mean()),
                     "mae_zero": float(rc["mae_zero"].mean()), "p_own": tc["own"]["p_adj"], "p_zero": tc["zero"]["p_adj"]})
    s_en = "; ".join(f"{x['cut']:.0f}% ({x['etfs']} ETFs): {x['mae_sb']:.3f} against {x['mae_own']:.3f} own, {_word(x['mae_sb'] < x['mae_own'], x['p_own'], 'en')}; against {x['mae_zero']:.3f} no change, {_word(x['mae_sb'] < x['mae_zero'], x['p_zero'], 'en')}" for x in sens)
    s_zh = "；".join(f"{x['cut']:.0f}%（{x['etfs']} 只）：{x['mae_sb']:.3f} 对自身 {x['mae_own']:.3f}，{_word(x['mae_sb'] < x['mae_own'], x['p_own'], 'zh')}；对“不变”{x['mae_zero']:.3f}，{_word(x['mae_sb'] < x['mae_zero'], x['p_zero'], 'zh')}" for x in sens)
    return {**head,
            "question": L(lang, "For ETFs that Southbound investors own in size, does last week's Southbound buying or selling forecast next week's creations and redemptions better than assuming none, and better than the ETF's own last week?",
                          "对南向持有比例高的 ETF，上周的南向买卖能否比“无申赎”和“沿用自身上周变化”更准确地预测下周的申购和赎回？"),
            "metric": {"name": L(lang, "mean absolute error of the 5-day change in units outstanding, % of units", "5 日流通份额变化的平均绝对误差，占份额 %"), "unit": "%"},
            "sample": L(lang, f"{len(r)} non-overlapping weekly periods from {r['date'].iloc[0]} to {r['date'].iloc[-1]}, {n_etf} ETFs with a median Southbound share of at least {CUT:.0f}% before June 2026",
                        f"{r['date'].iloc[0]} 至 {r['date'].iloc[-1]} 的 {len(r)} 个互不重叠的周度期间，{n_etf} 只 2026 年 6 月前南向占比中位数不低于 {CUT:.0f}% 的 ETF"),
            "finding": L(lang, f"Error {r['mae_sb'].mean():.3f}% against {r['mae_zero'].mean():.3f}% for no change (lower in {res['zero']['wins']} of {len(r)} weeks; Holm p {res['zero']['p_adj']:.2f}, DM check {res['zero']['p_dm_adj']:.2f}) "
                               f"and {r['mae_own'].mean():.3f}% for the ETF's own last week (lower in {res['own']['wins']}; Holm p {res['own']['p_adj']:.2f}, DM check {res['own']['p_dm_adj']:.2f}). "
                               f"The latest slope on Southbound flow is {r['b_sb'].iloc[-1]:+.2f}. At other inclusion cuts: {s_en}.",
                         f"误差 {r['mae_sb'].mean():.3f}%，“不变”为 {r['mae_zero'].mean():.3f}%（{len(r)} 周中有 {res['zero']['wins']} 周更低；Holm p {res['zero']['p_adj']:.2f}，DM 复核 {res['zero']['p_dm_adj']:.2f}），"
                               f"自身上周变化为 {r['mae_own'].mean():.3f}%（{res['own']['wins']} 周更低；Holm p {res['own']['p_adj']:.2f}，DM 复核 {res['own']['p_dm_adj']:.2f}）。最近一次估计的南向斜率为 {r['b_sb'].iloc[-1]:+.2f}。"
                               f"在其他入选门槛下：{s_zh}。"),
            "periods": r.to_dict("records"), "family": "H4", "cuts": sens}


experiments.annotate("funds.etf_flows", evidence="oos_panel", family="H4")


# ---------------------------------------------------------------- model cards
@model_card("funds.market", "funds", order=10)
def card_market(lang: str) -> dict:
    df = sfc()
    d5 = _series(df, "D5", "market_cap", cats=["Total"])
    nav = _series(df, "D3a", "nav", cats=["Total"])
    return {"name": L(lang, "Hong Kong fund market", "香港基金市场"), "kind": "measurement", "tier": "baseline",
            "purpose": L(lang, "Authorised funds, NAV and flows by type, and HKEX-listed ETFs, from the SFC's quarterly tables.", "证监会季度统计中的认可基金、按类型划分的资产净值和资金流向，以及港交所上市 ETF。"),
            "spec": [r"\text{SFC Tables D1–D7}"],
            "estimation": {"method": L(lang, "Published figures, footnote markers separated from numbers", "公布数字；脚注标记与数字分开"), "sample": f"{d5.index[-1]:%Y-%m-%d}", "n": None},
            "fit": [{"label": L(lang, "ETF and L&I market value", "ETF 及杠杆反向产品市值"), "value": float(d5["Total"].iloc[-1]) / 1e3, "digits": 0, "unit": "HK$bn"},
                    {"label": L(lang, "HK-domiciled fund NAV", "香港注册基金资产净值"), "value": float(nav["Total"].iloc[-1]) / 1e3, "digits": 0, "unit": "US$bn"}],
            "limits": L(lang, "Quarterly, about seven weeks after quarter end; no fund-level detail.", "季度数据，季末后约七周公布；没有单只基金的明细。")}


@model_card("funds.fee_engine", "funds", order=11)
def card_fee(lang: str) -> dict:
    df = trahk()
    aum = float(df["aum_hkd"].iloc[-1])
    annual = annual_fee(aum, TRAHK_TIERS, TRAHK_CAP)
    return {"name": L(lang, "Tiered trustee fee engine", "分档受托费引擎"), "kind": "rule", "tier": "baseline",
            "purpose": L(lang, "Trustee fee on a fund's daily NAV under a banded schedule with a cap on the average rate, accrued on calendar days.", "按分档费率并设平均费率上限，对基金每日资产净值收取的受托费，按日历日计提。"),
            "spec": [r"F(N)=\sum_k r_k\,\min\!\left(\max(N-L_k,0),\,S_k\right)", r"\text{fee}_q=\min\!\Big(\sum_{d\in q}F(N_d)/365,\ \bar N_q\,c\,\tfrac{D_q}{365}\Big)"],
            "symbols": [[r"N", L(lang, "net asset value", "资产净值")], [r"L_k,\ S_k,\ r_k", L(lang, "lower bound, size and annual rate of band k", "第 k 档的下限、档位规模和年费率")],
                        [r"c", L(lang, "cap on the average rate (0.019% a year since 19 Sep 2025)", "平均费率上限（2025 年 9 月 19 日起每年 0.019%）")], [r"\bar N_q,\ D_q", L(lang, "average daily NAV and days in quarter q", "季度 q 的平均每日资产净值和天数")]],
            "estimation": {"method": L(lang, "Published schedule; no estimation", "公布的费率；无需估计"), "sample": f"{df.index[-1]:%Y-%m-%d}", "n": len(df)},
            "fit": [{"label": L(lang, "TraHK annual fee at latest NAV", "按最新资产净值的年费"), "value": annual / 1e6, "digits": 1, "unit": "HK$m"},
                    {"label": L(lang, "Effective rate", "平均费率"), "value": 100 * annual / aum, "digits": 4, "unit": "%"}],
            "limits": L(lang, "The fund's accounts are the reference: the published schedule may carry minimums or transaction charges not modelled here.", "以基金账目为准：公布的费率之外可能还有最低收费或交易费，本模型未予考虑。")}


@model_card("funds.etf_flows", "funds", order=12)
def card_flows(lang: str) -> dict:
    return {"name": L(lang, "ETF creation and redemption forecast", "ETF 申购和赎回预测"), "kind": "forecast", "tier": "enhanced",
            "purpose": L(lang, "Next week's change in units outstanding from last week's Southbound buying or selling.", "用上周的南向买卖预测下周的流通份额变化。"),
            "spec": [r"\frac{U_{t+5}-U_t}{U_t}=a+b\,\frac{H_t-H_{t-5}}{U_{t-5}}+\varepsilon"],
            "symbols": [[r"U_t", L(lang, "units outstanding, implied by Southbound holding ÷ share", "流通份额，由南向持有 ÷ 占比推算")], [r"H_t", L(lang, "units held through Southbound", "南向持有份额")]],
            "estimation": {"method": L(lang, "Pooled OLS, expanding window, re-estimated every week", "合并 OLS，扩展窗口，每周重估"), "sample": "", "n": None},
            "fit": [], "experiment": "funds.etf_flows",
            "limits": L(lang, "Only ETFs with a large Southbound share can be measured this way; a creation by a Southbound holder and a sale to one look alike until settlement.", "只有南向占比高的 ETF 能用这种方法测算；南向投资者参与的申购与从二级市场买入，在交收前无法区分。")}
