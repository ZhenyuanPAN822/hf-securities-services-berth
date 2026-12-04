"""Client cash and rates: Hong Kong dollar liquidity, the currency mix of deposits, and how deposit costs follow HIBOR.

  liquidity   overnight and one-month HIBOR, the aggregate balance, the gap to US overnight rates
  deposits    customer deposits by currency (HKMA)
  pass-through  static interest-income sensitivity of a client cash balance to a rate move
  E1r         re-estimate the HKMA's daily overnight-HIBOR regression (Cheung, Luk and Yip, 2026)
  E1          forecast tomorrow's overnight-HIBOR change from the calendar and liquidity, out of sample
  E2          deposit-cost pass-through: ARDL (Dias and Scott, 2025) against a static beta
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from fastapi import APIRouter

from ..core import cache, experiments
from ..core.http import BadInput
from ..core.modelcards import model_card
from ..core.sources import hkma, market
from ..core.trace import L, Trace

router = APIRouter(prefix="/api/cash")
VERSION = "v3"

CHEUNG = {"authors": "Cheung, J., Luk, P. and Yip, R.", "year": 2026, "venue": "HKMA Research Memorandum 04/2026",
          "title": "Fast Interface for New Issuance (FINI) and the Hong Kong Dollar Interbank Market During IPOs",
          "url": "https://www.hkma.gov.hk/media/eng/publication-and-research/research/research-memorandums/2026/RM04.pdf"}
CHEUNG_T3 = {"YE": 38.26, "QE": 21.82, "ME": 17.46, "dlnab_l1": -127.12}    # Table 3, column 1, bp
CHEUNG_EXTRA = {"DIV": 4.50, "FINI": 0.14}                                 # same column, not part of the check
FINI_START = pd.Timestamp("2023-11-22")
DIAS = {"authors": "Dias, D. A. and Scott, S. C.", "year": 2025, "venue": "Finance and Economics Discussion Series 2025-083, Board of Governors of the Federal Reserve System",
        "title": "Monetary Policy and Bank Funding Costs: Patterns and Predictability in the Transmission of the Policy Rate to U.S. Banks' Funding Costs",
        "url": "https://doi.org/10.17016/FEDS.2025.083"}
# Banking NII sensitivity disclosed by the bank that holds CCASS account C00019 (Interim Report 2026, p.74;
# assumptions, 50% pass-through and a static balance sheet, from the footnote in the 3Q 2026 results presentation, p.19): HKD ±100bp, US$m.


def money(x: float, lang: str, signed: bool = False, d: int = 1) -> str:
    sign = "−" if x < 0 else ("+" if signed and x > 0 else "")
    a = abs(x)
    if lang == "zh":
        return f"{sign}{a / 1e12:,.2f} 万亿港元" if a >= 1e12 else f"{sign}{a / 1e8:,.{max(d - 1, 0) if a < 1e10 else 0}f} 亿港元"
    return f"{sign}HK${a / 1e12:,.2f}tn" if a >= 1e12 else f"{sign}HK${a / 1e9:,.{d}f}bn"


def day(d, lang: str) -> str:
    d = pd.Timestamp(d)
    return f"{d.year} 年 {d.month} 月 {d.day} 日" if lang == "zh" else f"{d.day} {d:%b %Y}"


# ---------------------------------------------------------------- daily panel
def us_overnight() -> pd.Series:
    """SOFR from 3 Apr 2018; the effective federal funds rate before that."""
    s = market.sofr()
    e = market.effr()
    return pd.concat([e[e.index < s.index.min()], s]).sort_index()


def daily() -> pd.DataFrame:
    """HK business days: overnight HIBOR (bp), aggregate balance, US overnight rate (bp), calendar flags."""
    def build():
        ib = hkma.interbank_daily()
        df = pd.DataFrame({"hibor": ib["hibor_overnight"] * 100, "hibor1m": ib["hibor_fixing_1m"] * 100, "ab": ib["closing_balance"]}).dropna(subset=["hibor", "ab"])
        df = df[df.index >= "2014-01-01"]
        us = us_overnight().reindex(df.index.union(us_overnight().index)).ffill().reindex(df.index) * 100
        df["us"] = us
        # Calendar terms as Cheung, Luk and Yip define them (footnotes 29 and 30): year-end = last five trading days of
        # December; quarter-end = last three of March, June and September; month-end = last three of other months;
        # dividend season = last three of May, last seven of September, last fifteen of June and July. The month in
        # progress is completed with weekdays so that its last days are known in advance.
        idx = df.index
        ext = pd.bdate_range(idx[-1] + pd.Timedelta(days=1), idx[-1] + pd.offsets.MonthEnd(0))
        full = idx.append(ext)
        ym = full.year * 100 + full.month
        rank = pd.Series(np.arange(len(full)), index=full).groupby(np.asarray(ym)).cumcount(ascending=False).reindex(idx).values
        m = idx.month
        df["YE"] = ((m == 12) & (rank < 5)).astype(float)
        df["QE"] = (np.isin(m, [3, 6, 9]) & (rank < 3)).astype(float)
        df["ME"] = (~np.isin(m, [3, 6, 9, 12]) & (rank < 3)).astype(float)
        df["DIV"] = (((m == 5) & (rank < 3)) | ((m == 9) & (rank < 7)) | (np.isin(m, [6, 7]) & (rank < 15))).astype(float)
        df["FINI"] = (idx >= FINI_START).astype(float)
        df["dh"] = df["hibor"].diff()
        df["dus"] = df["us"].diff()
        df["dlnab"] = np.log(df["ab"]).diff()
        return df
    df = cache.cached(f"cash_daily_{VERSION}", 12, build, kind="frame", registry=False, provider="HKMA", dataset="cash daily panel")
    cache.note_cached("hkma_interbank_daily", "nyfed_sofr", "nyfed_effr")
    return df


# ---------------------------------------------------------------- endpoints
@router.get("/summary")
def summary(lang: str = "en"):
    tr = Trace(lang)
    t = tr.t
    with tr.step(t("Interbank liquidity", "同业流动性"), t("Daily overnight and one-month HIBOR fixings and the aggregate balance (HKMA); SOFR (New York Fed).", "每日隔夜和 1 个月 HIBOR 定盘价、总结余（金管局）；SOFR（纽约联储）。"), "data") as st:
        df = daily()
        last = df.dropna(subset=["hibor"]).iloc[-1]
        d1 = df.index[-1]
        st["facts"][t("latest", "最新")] = d1.date().isoformat()
    with tr.step(t("Deposits by currency", "按币种划分的存款"), t("Customer deposits of all authorised institutions, monthly.", "全部认可机构的客户存款（月度数据）。"), "data") as st:
        dep = hkma.deposits_by_currency()
        shares = pd.DataFrame({"hkd": 100 * dep["deposits_hkd"] / dep["deposits_all"], "usd": 100 * dep["deposits_usd"] / dep["deposits_all"],
                               "other": 100 * dep["deposits_nonusd_fc"] / dep["deposits_all"]}).dropna()
        cross = shares[shares["usd"] > shares["hkd"]].index
        first_cross = cross[0] if len(cross) else None
        st["facts"][t("latest month", "最新月份")] = shares.index[-1].date().isoformat()
    with tr.step(t("Deposit cost and HIBOR", "存款成本和 HIBOR"), t("Composite interest rate of retail banks' HKD funding against one-month HIBOR, monthly.", "零售银行港元资金的综合利率与 1 个月 HIBOR（月度数据）。"), "data") as st:
        comp = hkma.composite_rate()
        hm = hkma.hibor_monthly()
        st["facts"][t("composite rate", "综合利率")] = f"{comp['rate'].iloc[-1]:.2f}%"
    y = df[df.index.year == d1.year]
    gap_ytd = float((y["hibor"] - y["us"]).mean())
    prev = df[df.index.year == d1.year - 1]
    gap_prev = float((prev["hibor"] - prev["us"]).mean())
    spikes = y[y["dh"] >= 25]
    stmt = L(lang, f"On {day(d1, lang)} overnight HIBOR fixed at {last['hibor'] / 100:.2f}% and one-month at {last['hibor1m'] / 100:.2f}%, with an aggregate balance of {money(last['ab'] * 1e6, lang)}. "
                   f"Overnight HIBOR has averaged {gap_ytd:+.0f} bp against US overnight rates this year ({gap_prev:+.0f} bp last year), and rose 25 bp or more in a day {len(spikes)} times. "
                   f"US dollar deposits were {shares['usd'].iloc[-1]:.1f}% of Hong Kong customer deposits in {shares.index[-1]:%B %Y} against {shares['hkd'].iloc[-1]:.1f}% in Hong Kong dollars"
                   + (f"; they first overtook HKD deposits in {first_cross:%B %Y}." if first_cross is not None else "."),
             f"{day(d1, lang)}，隔夜 HIBOR 定盘 {last['hibor'] / 100:.2f}%，1 个月 {last['hibor1m'] / 100:.2f}%，总结余 {money(last['ab'] * 1e6, lang)}。"
                   f"今年以来隔夜 HIBOR 与美元隔夜利率的平均差距为 {gap_ytd:+.0f} 个基点（去年 {gap_prev:+.0f}），单日上升 25 个基点以上的情况有 {len(spikes)} 次。"
                   f"{shares.index[-1].year} 年 {shares.index[-1].month} 月，美元存款占香港客户存款 {shares['usd'].iloc[-1]:.1f}%，港元 {shares['hkd'].iloc[-1]:.1f}%"
                   + (f"；美元存款在 {first_cross.year} 年 {first_cross.month} 月首次超过港元。" if first_cross is not None else "。"))
    recent = df[df.index >= d1 - pd.Timedelta(days=730)]
    data = {
        "statement": stmt,
        "kpis": {"hibor_on": float(last["hibor"]) / 100, "hibor_1m": float(last["hibor1m"]) / 100, "ab": float(last["ab"]) * 1e6, "us": float(last["us"]) / 100,
                 "gap_ytd": gap_ytd, "gap_prev": gap_prev, "spikes_ytd": int(len(spikes)), "usd_share": float(shares["usd"].iloc[-1]), "hkd_share": float(shares["hkd"].iloc[-1]),
                 "dep_month": shares.index[-1].date().isoformat(), "composite": float(comp["rate"].iloc[-1]), "composite_month": comp.index[-1].date().isoformat(),
                 "first_cross": first_cross.date().isoformat() if first_cross is not None else None},
        "daily": {k: [[d.date().isoformat(), None if pd.isna(v) else float(v) / 100] for d, v in recent[c].items()] for k, c in (("hibor", "hibor"), ("hibor1m", "hibor1m"), ("us", "us"))},
        "ab": [[d.date().isoformat(), float(v) * 1e6] for d, v in recent["ab"].items()],
        "period_ends": [d.date().isoformat() for d in recent.index[(recent["YE"] + recent["QE"]) > 0]],
        "shares": {k: [[d.date().isoformat(), float(v)] for d, v in shares[k].items() if d.year >= 2016] for k in shares.columns},
        "composite": [[d.date().isoformat(), float(v)] for d, v in comp["rate"].items() if d.year >= 2006],
        "hibor_m": [[d.date().isoformat(), float(v)] for d, v in hm["1m"].dropna().items() if d.year >= 2006],
        "basis_break": "2019-06-30",
    }
    return tr.finish(data, as_of=d1)


@router.get("/nii")
def nii(balance_bn: float = 100.0, hkd_share: float = 50.0, beta_hkd: float = 50.0, beta_usd: float = 70.0, shock_hkd: float = 100.0, shock_usd: float = 100.0, lang: str = "en"):
    """Static one-year interest-income change on a client cash balance: balance × currency share × (1 − pass-through) × rate move."""
    tr = Trace(lang)
    t = tr.t
    if not balance_bn > 0:
        raise BadInput(t("Enter a balance above zero, in HK$bn.", "请输入大于零的余额（十亿港元）。"))
    for v, en, zh in ((hkd_share, "The HKD share", "港元占比"), (beta_hkd, "HKD pass-through", "港元传导率"), (beta_usd, "USD pass-through", "美元传导率")):
        if not 0 <= v <= 100:
            raise BadInput(t(f"{en} has to be between 0 and 100%.", f"{zh}须在 0 到 100% 之间。"))
    with tr.step(t("Static balance, one year", "静态余额，一年期"), t("Balance and currency mix held constant; the bank keeps the part of each rate move it does not pass to clients.", "余额和币种结构不变；利率变动中没有传导给客户的部分由银行留存。"), "compute") as st:
        b = balance_bn * 1e9
        h, u = b * hkd_share / 100, b * (1 - hkd_share / 100)
        dh = h * (1 - beta_hkd / 100) * shock_hkd / 1e4
        du = u * (1 - beta_usd / 100) * shock_usd / 1e4
        st["facts"]["HKD"] = money(dh, lang, True, 2)
        st["facts"]["USD"] = money(du, lang, True, 2)
    grid = [{"share": s, "total": float(b * s / 100 * (1 - beta_hkd / 100) * shock_hkd / 1e4 + b * (1 - s / 100) * (1 - beta_usd / 100) * shock_usd / 1e4)} for s in range(0, 101, 5)]
    stmt = L(lang, f"On a {money(b, lang)} client cash balance, {hkd_share:.0f}% in Hong Kong dollars, a {shock_hkd:+.0f} bp HKD move with {beta_hkd:.0f}% passed to clients and a {shock_usd:+.0f} bp USD move with {beta_usd:.0f}% passed on "
                   f"change a year's interest income by {money(dh + du, lang, signed=True, d=2)}: {money(dh, lang, signed=True, d=2)} from HKD and {money(du, lang, signed=True, d=2)} from USD.",
             f"客户现金余额 {money(b, lang)}，港元占 {hkd_share:.0f}%：港元利率变动 {shock_hkd:+.0f} 个基点、传给客户 {beta_hkd:.0f}%，美元变动 {shock_usd:+.0f} 个基点、传给客户 {beta_usd:.0f}%，"
                   f"一年利息收入变化 {money(dh + du, lang, True, 2)}，其中港元 {money(dh, lang, True, 2)}，美元 {money(du, lang, True, 2)}。")
    return tr.finish({"statement": stmt, "hkd": dh, "usd": du, "total": dh + du, "grid": grid})


# ---------------------------------------------------------------- E1r and E1
FULL = ["YE", "QE", "ME", "dlnab_l1", "dus", "hibor_l1", "us_l1", "dh_l1"]
FULL_R = FULL + ["DIV", "FINI"]      # E1r: the public terms of Table 3, column 1


def _hac_ols(y: pd.Series, X: pd.DataFrame, lags: int = 5):
    import statsmodels.api as sm
    return sm.OLS(y, sm.add_constant(X)).fit(cov_type="HAC", cov_kwds={"maxlags": lags})


@experiments.experiment("cash.hibor_replication", "cash", order=10, paper=CHEUNG,
                        title={"en": "Period-end and liquidity effects on overnight HIBOR, re-estimated", "zh": "复现期末和流动性对隔夜 HIBOR 的影响"})
def exp_replication(lang: str) -> dict:
    df = daily()
    d = df.assign(dlnab_l1=df["dlnab"].shift(1), hibor_l1=df["hibor"].shift(1), us_l1=df["us"].shift(1), dh_l1=df["dh"].shift(1))
    d = d[(d.index >= "2016-01-04") & (d.index <= "2025-12-31")].dropna(subset=["dh"] + FULL_R)
    res = _hac_ols(d["dh"], d[FULL_R])
    ci = res.conf_int(0.05)
    rows = []
    for k, pub in CHEUNG_T3.items():
        b, lo, hi = float(res.params[k]), float(ci.loc[k, 0]), float(ci.loc[k, 1])
        rows.append({"term": k, "published": pub, "estimate": b, "lo": lo, "hi": hi, "covered": bool(lo <= pub <= hi), "same_sign": bool(np.sign(b) == np.sign(pub))})
    covered, signs = sum(r["covered"] for r in rows), sum(r["same_sign"] for r in rows)
    verdict = "improved" if covered == len(rows) else ("inconclusive" if signs == len(rows) else "not_improved")
    names = {"YE": L(lang, "year-end", "年末"), "QE": L(lang, "quarter-end", "季末"), "ME": L(lang, "month-end", "月末"), "dlnab_l1": L(lang, "aggregate balance, previous day's change (log)", "前一天总结余的变化（对数）"),
             "DIV": L(lang, "dividend season", "派息季"), "FINI": L(lang, "FINI period", "FINI 期间")}
    extra = [{"term": k, "published": pub, "estimate": float(res.params[k]), "lo": float(ci.loc[k, 0]), "hi": float(ci.loc[k, 1])} for k, pub in CHEUNG_EXTRA.items()]
    return {"verdict": verdict, "role": "forecast",
            "question": L(lang, "Does the HKMA memorandum's daily overnight-HIBOR regression give the same period-end and aggregate-balance effects when re-estimated on public data? "
                                "The memorandum's IPO subscription terms (built from Bloomberg and HKEX IPO documents) and the Bloomberg USD/HKD risk reversal are not rebuilt here; nor are the HSI, Southbound and HKEX turnover controls.",
                          "用公开数据重估金管局研究备忘录中的隔夜 HIBOR 日度回归，期末和总结余的影响是否与原文一致？备忘录的 IPO 认购项（取自彭博和港交所 IPO 文件）和彭博的美元兑港元风险逆转没有在这里重建，恒指、南向资金和港交所成交额三项控制变量也没有。"),
            "baseline": {"name": L(lang, "Published (Table 3, col. 1)", "公布值（表 3 第 1 列）"), "value": CHEUNG_T3["YE"], "digits": 1},
            "challenger": {"name": L(lang, "Re-estimated, year-end", "重估：年末"), "value": float(res.params["YE"]), "digits": 1}, "improvement_pct": None,
            "metric": {"name": L(lang, "coefficients, bp; published value inside the 95% interval", "系数（基点）；公布值是否落在 95% 区间内"), "unit": "bp"},
            "sample": L(lang, f"{int(res.nobs)} business days, {d.index[0]:%Y-%m-%d} to {d.index[-1]:%Y-%m-%d}; HAC standard errors (5 lags); period-end and dividend-season days as in the memorandum's footnotes 29 and 30; US rate SOFR (EFFR before April 2018), where the memorandum uses LIBOR before June 2023",
                        f"{int(res.nobs)} 个营业日，{d.index[0]:%Y-%m-%d} 至 {d.index[-1]:%Y-%m-%d}；HAC 标准误（5 阶）；期末和派息季日期按备忘录脚注 29、30；美元利率用 SOFR（2018 年 4 月前用 EFFR），备忘录在 2023 年 6 月前用 LIBOR"),
            "finding": L(lang, " ".join(f"{names[r['term']]}: {r['estimate']:+.1f} bp [{r['lo']:+.1f}, {r['hi']:+.1f}] against {r['published']:+.1f}{'' if r['covered'] else ' (outside)'}." for r in rows)
                         + f" {covered} of {len(rows)} published values inside the interval; {signs} of {len(rows)} signs agree. R² {res.rsquared:.3f}. "
                         + "Also in the regression, not part of the check: " + "; ".join(f"{names[r['term']]} {r['estimate']:+.2f} bp against {r['published']:+.2f}" for r in extra) + ".",
                         " ".join(f"{names[r['term']]}：{r['estimate']:+.1f} 基点 [{r['lo']:+.1f}, {r['hi']:+.1f}]，公布值 {r['published']:+.1f}{'' if r['covered'] else '（在区间外）'}。" for r in rows)
                         + f"{len(rows)} 个公布值中 {covered} 个在区间内，{signs} 个符号一致。R² {res.rsquared:.3f}。"
                         + "回归中另有（不计入对照）：" + "；".join(f"{names[r['term']]} {r['estimate']:+.2f} 基点，公布值 {r['published']:+.2f}" for r in extra) + "。"),
            "coefficients": [{**r, "label": names[r["term"]]} for r in rows], "extra": [{**r, "label": names[r["term"]]} for r in extra], "rsquared": float(res.rsquared)}


experiments.annotate("cash.hibor_replication", evidence="replication")


def _dm(d: np.ndarray, bw: int = 5) -> float:
    """Diebold–Mariano p-value (two-sided) with Newey–West variance and the Harvey–Leybourne–Newbold correction (h = 1)."""
    from scipy import stats
    n = len(d)
    m = d.mean()
    x = d - m
    v = (x @ x) / n
    for k in range(1, bw + 1):
        v += 2 * (1 - k / (bw + 1)) * (x[k:] @ x[:-k]) / n
    if v <= 0:
        return 1.0
    dm = m / np.sqrt(v / n) * np.sqrt((n - 1) / n)
    return float(2 * stats.t.sf(abs(dm), n - 1))


def e1_forecasts() -> pd.DataFrame:
    def build():
        df = daily()
        X = pd.DataFrame({"YE": df["YE"], "QE": df["QE"], "ME": df["ME"],
                          "dlnab": df["dlnab"].shift(1), "dus": df["dus"].shift(1), "hibor": df["hibor"].shift(1), "us": df["us"].shift(1), "dh": df["dh"].shift(1)}, index=df.index)
        y = df["dh"]
        ok = X.notna().all(axis=1) & y.notna() & (df.index >= "2016-01-04")
        X, y = X[ok], y[ok]
        cal_cols = ["YE", "QE", "ME"]
        A_full = np.column_stack([np.ones(len(X)), X.values])
        A_cal = np.column_stack([np.ones(len(X)), X[cal_cols].values])
        yy = y.values
        idx = X.index
        oos = np.where(idx >= pd.Timestamp("2021-01-04"))[0]
        out = []
        for i in oos:
            bf, *_ = np.linalg.lstsq(A_full[:i], yy[:i], rcond=None)
            bc, *_ = np.linalg.lstsq(A_cal[:i], yy[:i], rcond=None)
            rf = yy[:i] - A_full[:i] @ bf
            rc = yy[:i] - A_cal[:i] @ bc
            out.append({"date": idx[i], "y": yy[i], "f_full": float(A_full[i] @ bf), "f_cal": float(A_cal[i] @ bc), "f_zero": 0.0,
                        "q_full": float(A_full[i] @ bf + np.quantile(rf, 0.975)), "q_cal": float(A_cal[i] @ bc + np.quantile(rc, 0.975)), "q_zero": float(np.quantile(yy[:i], 0.975))})
        return pd.DataFrame(out).set_index("date")
    return cache.cached(f"cash_e1_{VERSION}_{daily().index[-1]:%Y%m%d}", 24, build, kind="frame", registry=False, provider="model", dataset="E1 forecasts")


def _pinball(y, q, tau=0.975):
    return np.where(y >= q, tau * (y - q), (1 - tau) * (q - y))


@experiments.experiment("cash.hibor_forecast", "cash", order=11, paper=CHEUNG,
                        title={"en": "Tomorrow's overnight HIBOR change", "zh": "次日隔夜 HIBOR 的变化"})
def exp_forecast(lang: str) -> dict:
    f = e1_forecasts()
    y = f["y"].values
    se = {k: (y - f[f"f_{k}"].values) ** 2 for k in ("full", "cal", "zero")}
    pb = {k: _pinball(y, f[f"q_{k}"].values) for k in ("full", "cal", "zero")}
    rmse = {k: float(np.sqrt(v.mean())) for k, v in se.items()}
    p_cal0, p_full0, p_fullcal = _dm(se["cal"] - se["zero"]), _dm(se["full"] - se["zero"]), _dm(se["full"] - se["cal"])
    adj = experiments.holm({"cal": p_cal0, "full": p_full0})
    test = L(lang, "Diebold–Mariano on daily squared errors, HLN correction, Newey–West bandwidth 5; Holm across the two models against no change", "日度平方误差的 Diebold–Mariano 检验，HLN 修正，Newey–West 带宽 5；两个模型对“不变”做 Holm 校正")
    comps = [
        experiments.comparison("ingredient", L(lang, "Liquidity terms added to the calendar", "在日历项之外加入流动性项"),
                               {"name": L(lang, "Calendar only", "仅含日历项"), "value": rmse["cal"], "digits": 2},
                               {"name": L(lang, "Calendar and liquidity", "日历加流动性"), "value": rmse["full"], "digits": 2}, unit="bp", p_value=p_fullcal,
                               test=L(lang, "Diebold–Mariano, HLN, bandwidth 5 (not adjusted)", "Diebold–Mariano，HLN，带宽 5（未校正）")),
        experiments.comparison("naive", L(lang, "Full model against no change", "完整模型对“不变”"),
                               {"name": L(lang, "No change", "不变"), "value": rmse["zero"], "digits": 2},
                               {"name": L(lang, "Calendar and liquidity", "日历加流动性"), "value": rmse["full"], "digits": 2}, unit="bp", p_value=adj["full"], test=test),
    ]
    head = experiments.headline(comps, "forecast")
    wins = []
    for a, b, lab in (("2021-01-01", "2022-12-31", "2021–22"), ("2023-01-01", "2024-12-31", "2023–24"), ("2025-01-01", "2100-01-01", "2025–")):
        m = (f.index >= a) & (f.index <= b)
        wins.append({"window": lab, "n": int(m.sum()), **{f"rmse_{k}": float(np.sqrt(se[k][m].mean())) for k in se}, **{f"pinball_{k}": float(pb[k][m].mean()) for k in pb},
                     "p_full_zero": _dm(se["full"][m] - se["zero"][m]) if m.sum() > 10 else None})
    spk = f[f["y"] >= 25]
    hits = {th: float((spk["f_full"] >= th).mean()) if len(spk) else None for th in (5, 10, 15)}
    return {**head,
            "question": L(lang, "Do month-, quarter- and year-end flags plus yesterday's liquidity forecast tomorrow's change in overnight HIBOR better than assuming no change?",
                          "月末、季末、年末标记加上前一天的流动性，能否比“不变”更准确地预测次日隔夜 HIBOR 的变化？"),
            "metric": {"name": L(lang, "root mean squared error of the daily change", "日变化的均方根误差"), "unit": "bp"},
            "sample": L(lang, f"{len(f)} trading days out of sample, {f.index[0]:%Y-%m-%d} to {f.index[-1]:%Y-%m-%d}; models re-estimated every day from January 2016",
                        f"样本外 {len(f)} 个交易日，{f.index[0]:%Y-%m-%d} 至 {f.index[-1]:%Y-%m-%d}；模型从 2016 年 1 月起逐日重估"),
            "finding": L(lang, f"RMSE {rmse['full']:.2f} bp for the full model, {rmse['cal']:.2f} for the calendar alone, {rmse['zero']:.2f} for no change. In the upper tail (97.5% pinball loss) the full model {'beats' if pb['full'].mean() < pb['zero'].mean() else 'does not beat'} no change, {pb['full'].mean():.2f} against {pb['zero'].mean():.2f}; the calendar alone scores {pb['cal'].mean():.2f}. "
                               f"On the {len(spk)} days HIBOR rose 25 bp or more, the full model had forecast a rise of at least 10 bp on {100 * (hits[10] or 0):.0f}% of them "
                               f"({100 * (hits[5] or 0):.0f}% at a 5 bp threshold, {100 * (hits[15] or 0):.0f}% at 15 bp).",
                         f"均方根误差：完整模型 {rmse['full']:.2f} 基点，仅含日历项 {rmse['cal']:.2f}，不变 {rmse['zero']:.2f}。在上尾（97.5% 分位损失），完整模型{'胜过' if pb['full'].mean() < pb['zero'].mean() else '没有胜过'}“不变”，{pb['full'].mean():.2f} 对 {pb['zero'].mean():.2f}；仅含日历项为 {pb['cal'].mean():.2f}。"
                               f"在 HIBOR 单日上升 25 个基点以上的 {len(spk)} 天中，完整模型事先预测上升至少 10 个基点的占 {100 * (hits[10] or 0):.0f}%"
                               f"（门槛取 5 个基点为 {100 * (hits[5] or 0):.0f}%，15 个基点为 {100 * (hits[15] or 0):.0f}%）。"),
            "windows": wins, "holm": adj, "family": "H1", "spike_hits": {str(k): v for k, v in hits.items()}, "spike_days": int(len(spk))}


experiments.annotate("cash.hibor_forecast", evidence="oos_panel", family="H1")


# ---------------------------------------------------------------- E2: deposit-cost pass-through
def e2_frame() -> pd.DataFrame:
    comp = hkma.composite_rate()
    hm = hkma.hibor_monthly()
    df = pd.DataFrame({"d": comp["rate"], "h": hm["1m"], "new": (comp["basis"] == "new").astype(float)}).dropna()
    return df[df.index >= "2006-01-31"]


def _e2_fit(df: pd.DataFrame, basis: bool) -> dict:
    """Fit the ARDL and the static beta on data to 2021-12 and forecast later months on the realised HIBOR path.
    basis=True adds a dummy for the HKMA's change of basis in June 2019 (robustness check only)."""
    import statsmodels.api as sm
    tr_ = df[df.index <= "2021-12-31"].copy()
    tr_["h_l1"], tr_["d_l1"] = tr_["h"].shift(1), tr_["d"].shift(1)
    tr_ = tr_.dropna()
    extra = ["new"] if basis else []
    ardl = sm.OLS(tr_["d"], sm.add_constant(tr_[["h", "h_l1", "d_l1"] + extra])).fit()
    stat = sm.OLS(tr_["d"], sm.add_constant(tr_[["h"] + extra])).fit()
    a = ardl.params
    beta = float(stat.params["h"])
    lr = float((a["h"] + a["h_l1"]) / (1 - a["d_l1"]))
    d0, h0 = float(df.loc[:"2021-12-31", "d"].iloc[-1]), float(df.loc[:"2021-12-31", "h"].iloc[-1])
    fc = df[df.index > "2021-12-31"].copy()
    prev_d, prev_h = d0, h0
    pa = []
    for _, r in fc.iterrows():
        v = a["const"] + a["h"] * r["h"] + a["h_l1"] * prev_h + a["d_l1"] * prev_d + (a["new"] * r["new"] if basis else 0.0)
        pa.append(v)
        prev_d, prev_h = v, r["h"]
    fc["ardl"] = pa
    fc["static"] = d0 + beta * (fc["h"] - h0)
    fc["zero"] = d0
    e = {k: ((fc["d"] - fc[k]) * 100).values for k in ("ardl", "static", "zero")}
    return {"train": tr_, "fc": fc, "e": e, "a": a, "beta": beta, "lr": lr,
            "rmse": {k: float(np.sqrt((v ** 2).mean())) for k, v in e.items()},
            "p_as": _dm(e["ardl"] ** 2 - e["static"] ** 2, 3)}


@experiments.experiment("cash.passthrough", "cash", order=12, paper=DIAS,
                        title={"en": "Hong Kong dollar deposit cost through the rate cycle", "zh": "港元存款成本在利率周期中的变化"})
def exp_passthrough(lang: str) -> dict:
    df = e2_frame()
    m_ = _e2_fit(df, basis=False)                  # the equations used for the verdict
    rb = _e2_fit(df, basis=True)                   # robustness: with the basis dummy
    tr_, fc, e, a, beta, lr, rmse, p_as = m_["train"], m_["fc"], m_["e"], m_["a"], m_["beta"], m_["lr"], m_["rmse"], m_["p_as"]
    comps = [
        experiments.comparison("ingredient", L(lang, "Lagged adjustment against a static beta", "滞后调整对静态 beta"),
                               {"name": L(lang, "Static beta", "静态 beta"), "value": rmse["static"], "digits": 1},
                               {"name": "ARDL", "value": rmse["ardl"], "digits": 1}, unit="bp", p_value=p_as,
                               test=L(lang, "Diebold–Mariano on monthly squared errors, HLN correction, bandwidth 3", "月度平方误差的 Diebold–Mariano 检验，HLN 修正，带宽 3")),
        experiments.comparison("naive", L(lang, "ARDL against no change: holds almost by construction once rates move, so not a test", "ARDL 对“不变”：利率一旦变动，结果几乎按构造成立，不算检验"),
                               {"name": L(lang, "No change", "不变"), "value": rmse["zero"], "digits": 1},
                               {"name": "ARDL", "value": rmse["ardl"], "digits": 1}, unit="bp", by_construction=True,
                               test=L(lang, "Not tested", "不做检验")),
    ]
    head = experiments.headline(comps, "what_if")
    wins = []
    for s0, s1, lab in (("2022-01-01", "2023-12-31", L(lang, "2022–23 hikes", "2022–23 加息")), ("2024-01-01", "2100-01-01", L(lang, "2024 onwards", "2024 年以后"))):
        m = (fc.index >= s0) & (fc.index <= s1)
        wins.append({"window": lab, "n": int(m.sum()), **{f"rmse_{k}": float(np.sqrt((e[k][m] ** 2).mean())) for k in e},
                     "p_ardl_static": _dm(e["ardl"][m] ** 2 - e["static"][m] ** 2, 3)})
    better = [w for w in wins if w["rmse_ardl"] < w["rmse_static"]]
    worse = [w for w in wins if w["rmse_ardl"] >= w["rmse_static"]]
    wtxt_en = "; ".join(f"{w['window']}: ARDL {w['rmse_ardl']:.1f} against static {w['rmse_static']:.1f} bp (p {w['p_ardl_static']:.2f})" for w in wins)
    wtxt_zh = "；".join(f"{w['window']}：ARDL {w['rmse_ardl']:.1f}，静态 {w['rmse_static']:.1f} 个基点（p {w['p_ardl_static']:.2f}）" for w in wins)
    split_en = " The two windows point opposite ways." if better and worse else ""
    split_zh = "两个时段的结果方向相反。" if better and worse else ""
    return {**head,
            "question": L(lang, "Given the HIBOR path that actually happened, does a model with lagged adjustment track Hong Kong banks' deposit cost better than a fixed pass-through ratio?",
                          "给定实际发生的 HIBOR 路径，带滞后调整的模型能否比固定传导比例更准确地跟踪香港银行的存款成本？"),
            "metric": {"name": L(lang, "RMSE of the dynamic forecast of the composite interest rate", "综合利率动态预测的均方根误差"), "unit": "bp"},
            "sample": L(lang, f"Trained on {tr_.index[0]:%Y-%m} to 2021-12 ({len(tr_)} months; the composite rate is monthly from January 2006); forecast {fc.index[0]:%Y-%m} to {fc.index[-1]:%Y-%m} ({len(fc)} months) on the realised HIBOR path",
                        f"训练 {tr_.index[0]:%Y-%m} 至 2021-12（{len(tr_)} 个月；综合利率 2006 年 1 月起才有月度数据）；按实际 HIBOR 路径预测 {fc.index[0]:%Y-%m} 至 {fc.index[-1]:%Y-%m}（{len(fc)} 个月）"),
            "finding": L(lang, f"RMSE {rmse['ardl']:.1f} bp for the ARDL, {rmse['static']:.1f} for the static beta ({beta:.2f}) (p {p_as:.2f}), and {rmse['zero']:.1f} for no change, which is not a test. "
                               f"By window: {wtxt_en}.{split_en} Long-run pass-through in the ARDL {lr:.2f}; {100 * a['h']:.0f}% of a HIBOR move reaches the deposit cost in the same month. "
                               f"With a dummy for the HKMA's June 2019 change of basis, as a robustness check: ARDL {rb['rmse']['ardl']:.1f}, static {rb['rmse']['static']:.1f} bp (p {rb['p_as']:.2f}).",
                         f"均方根误差：ARDL {rmse['ardl']:.1f} 个基点，静态 beta（{beta:.2f}）{rmse['static']:.1f}（p {p_as:.2f}），“不变”{rmse['zero']:.1f}（不算检验）。"
                               f"分时段：{wtxt_zh}。{split_zh}ARDL 的长期传导 {lr:.2f}；HIBOR 变动当月有 {100 * a['h']:.0f}% 传导至存款成本。"
                               f"稳健性检验：加入金管局 2019 年 6 月统计口径变更的虚拟变量后，ARDL {rb['rmse']['ardl']:.1f}，静态 {rb['rmse']['static']:.1f} 个基点（p {rb['p_as']:.2f}）。"),
            "path": [[d.date().isoformat(), float(r["d"]), float(r["ardl"]), float(r["static"]), float(r["h"])] for d, r in fc.iterrows()],
            "windows": wins, "long_run": lr, "beta_static": beta, "family": "H2",
            "robustness": {"basis_dummy": {"rmse_ardl": rb["rmse"]["ardl"], "rmse_static": rb["rmse"]["static"], "p": rb["p_as"]}}}


experiments.annotate("cash.passthrough", evidence="oos_panel", family="H2")


# ---------------------------------------------------------------- model cards
@model_card("cash.hibor", "cash", order=10)
def card_hibor(lang: str) -> dict:
    return {"name": L(lang, "Overnight HIBOR: calendar and liquidity", "隔夜 HIBOR：日历和流动性"), "kind": "forecast", "tier": "enhanced",
            "purpose": L(lang, "Daily change in overnight HIBOR from period-end flags, the aggregate balance and US overnight rates.", "用期末标记、总结余和美元隔夜利率解释隔夜 HIBOR 的日变化。"),
            "spec": [r"\Delta h_t=c+\gamma_{Y}YE_t+\gamma_{Q}QE_t+\gamma_{M}ME_t+\lambda\,\Delta\ln AB_{t-1}+\theta\,\Delta u_t+\alpha\,(h_{t-1}-\delta u_{t-1})+\phi\,\Delta h_{t-1}+\varepsilon_t"],
            "symbols": [[r"h_t", L(lang, "overnight HIBOR, bp", "隔夜 HIBOR，基点")], [r"u_t", L(lang, "SOFR (EFFR before April 2018), bp", "SOFR（2018 年 4 月前用 EFFR），基点")], [r"AB_t", L(lang, "aggregate balance", "总结余")],
                        [r"YE,\ QE,\ ME", L(lang, "last five trading days of December; last three of March, June and September; last three of other months", "12 月最后五个交易日；3、6、9 月最后三个交易日；其他月份最后三个交易日")]],
            "estimation": {"method": L(lang, "OLS, HAC standard errors; out of sample, re-estimated daily", "OLS，HAC 标准误；样本外逐日重估"), "sample": "2016-01 →", "n": None},
            "fit": [], "experiment": "cash.hibor_forecast",
            "limits": L(lang, "Leaves out the memorandum's IPO subscription terms (built from Bloomberg and HKEX IPO documents), the Bloomberg USD/HKD risk reversal and its HSI, Southbound and HKEX turnover controls; uses SOFR where the memorandum uses LIBOR before June 2023.",
                        "不含备忘录中的 IPO 认购项（取自彭博和港交所 IPO 文件）、彭博的美元兑港元风险逆转，也不含恒指、南向资金和港交所成交额控制变量；美元利率用 SOFR，备忘录在 2023 年 6 月前用 LIBOR。")}


@model_card("cash.passthrough", "cash", order=11)
def card_pass(lang: str) -> dict:
    return {"name": L(lang, "Deposit-cost pass-through (ARDL)", "存款成本传导（ARDL）"), "kind": "what_if", "tier": "enhanced",
            "purpose": L(lang, "How the composite interest rate on HKD funding follows one-month HIBOR, with lagged adjustment.", "港元资金综合利率如何跟随 1 个月 HIBOR，含滞后调整。"),
            "spec": [r"d_t=a+b_0h_t+b_1h_{t-1}+\rho\,d_{t-1}", r"\beta_{LR}=\frac{b_0+b_1}{1-\rho}"],
            "symbols": [[r"d_t", L(lang, "composite interest rate, %", "综合利率，%")], [r"h_t", L(lang, "one-month HIBOR, monthly average, %", "1 个月 HIBOR 月均，%")]],
            "estimation": {"method": L(lang, "OLS on 2006–2021, dynamic forecast thereafter", "2006–2021 OLS，之后动态预测"), "sample": "2006-01 → 2021-12", "n": None},
            "fit": [], "experiment": "cash.passthrough",
            "limits": L(lang, "The composite rate covers retail banks' HKD liabilities as a whole, not custody client cash; the HKMA changed its basis in June 2019.", "综合利率涵盖零售银行的全部港元负债，并非托管客户现金；金管局于 2019 年 6 月作出统计口径变更。")}
