"""Trustee oversight: the trustee book of Hong Kong ETFs, investment-limit checks on public holdings, the NAV pricing-error
rule, and a replication of a fund's reported trustee fee.

  book          the 30 largest Hong Kong-domiciled ETFs with the trustee named in each Product Key Facts Statement;
                market value moved forward from 30 Oct 2026 at constant units
  limits        Code on Unit Trusts and Mutual Funds, chapter 7, applied to (a) the Tracker Fund of Hong Kong's daily
                creation basket and (b) the ABF Hong Kong Bond Index Fund's weekly holdings file
  nav error     UT Code 10.2A (report at 0.5% of NAV per unit) and 10.2B (in those cases, compensate the fund, and each investor whose total loss is more than HK$100)
  E6            does a published fee schedule on daily NAV reproduce the trustee fee in the fund's accounts?
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from fastapi import APIRouter, Query

from ..core import cache, experiments, store
from ..core.modelcards import model_card
from ..core.http import BadInput
from ..core.paths import SEED
from ..core.trace import L, Trace
from .funds import TRAHK_CAP, TRAHK_CAP_FROM, TRAHK_TIERS, TRAHK_TRUSTEE_CHANGE, accrue, calendar_nav, day, money, trahk

router = APIRouter(prefix="/api/trustee")
VERSION = "v2"

UT_CODE_URL = ("https://www.sfc.hk/-/media/EN/assets/components/codes/files-current/web/codes/section-ii-code-on-unit-trusts-and-mutual-funds/"
               "Section-II-code-on-unit-trusts-and-mutual-funds.pdf")
ABF_URL = "https://www.assetmanagement.hsbc.com.hk/api/v1/download/document/hk2819031405/hk/en/holdings"
HSI_CAP = 8.0          # Hang Seng Index single-constituent cap, % (Hang Seng Family of Indexes methodology, v2.3, Jul 2023)
CU = 1_000_000         # TraHK creation unit, units

# Companies in the basket that sit in the same consolidated group accounts (UT Code 7.1A, Note 1), whether or not the
# group parent is itself listed or in the index.
# Editable on the page; codes not in the basket are ignored.
GROUPS = {
    "Alibaba": ["09988", "00241"],
    "JD.com": ["09618", "06618", "02618"],
    "Bank of China": ["03988", "02388"],
    "China Resources": ["01109", "00291", "00836", "01209", "01193"],
    "CK Hutchison": ["00001", "01038"],
    "BYD": ["01211", "00285"],
    "China State Construction": ["00688", "03311"],
    "HSBC": ["00005", "00011"],
}

# Trustee fee in the Tracker Fund of Hong Kong's accounts (HK$): statement of comprehensive income and note 7(e).
REPORTED_FEES = [
    {"period": "H1 2024", "period_zh": "2024 年上半年", "start": "2024-01-01", "end": "2024-06-30", "reported": 13_375_044, "source": "Interim Report 2025, PDF p.5 (comparative)"},
    {"period": "FY2024", "period_zh": "2024 年全年", "start": "2024-01-01", "end": "2024-12-31", "reported": 28_962_505, "source": "Annual Report 2025, PDF p.12 (comparative)"},
    {"period": "H1 2025", "period_zh": "2025 年上半年", "start": "2025-01-01", "end": "2025-06-30", "reported": 14_174_861, "source": "Interim Report 2025, PDF p.5"},
    {"period": "FY2025", "period_zh": "2025 年全年", "start": "2025-01-01", "end": "2025-12-31", "reported": 29_611_659, "source": "Annual Report 2025, PDF p.12"},
    {"period": "8 Oct–31 Dec 2025", "period_zh": "2025 年 10 月 8 日至 12 月 31 日", "start": "2025-10-08", "end": "2025-12-31", "reported": 6_441_165, "source": "Annual Report 2025, note 7(e), PDF p.27"},
    {"period": "H1 2026", "period_zh": "2026 年上半年", "start": "2026-01-01", "end": "2026-06-30", "reported": 13_211_619, "source": "Interim Report 2026, PDF p.5"},
]
TOL = 2.0   # % tolerance


def _pct(x, d=1):
    return f"{x:.{d}f}%"


# ---------------------------------------------------------------- trustee book
def etf_book() -> pd.DataFrame:
    def build():
        e = pd.read_parquet(SEED / "etf_trustees.parquet")
        e["code"] = e["code"].astype(str).str.zfill(5)
        return e
    e = store._memo_get("etf_trustees", 3600, build).copy()
    cache.note_source({"key": "kept_etf_trustees", "provider": "HKEXnews (monthly returns, Product Key Facts Statements); HKEX daily quotations",
                       "dataset": "30 largest Hong Kong-domiciled ETFs: units in issue, closing price, trustee", "cadence": "monthly",
                       "unit": "HK$", "url": "https://www.hkexnews.hk", "as_of": str(e["aum_date"].iloc[0]), "retrieved_at": cache.now_iso(), "status": "ok"})
    return e


def book_now() -> tuple[pd.DataFrame, pd.Timestamp, pd.Timestamp]:
    e = etf_book()
    d0 = pd.Timestamp(e["aum_date"].iloc[0])
    w = store.price_wide()
    d1 = w.index.max()
    p0, p1 = store.prices_on(d0), store.prices_on(d1)
    r = (p1.reindex(e["code"]) / p0.reindex(e["code"])).values
    e["move"] = np.where(np.isfinite(r), r - 1, np.nan)
    # Units held at the snapshot, valued at each fund's latest close: the fee base before any creations or redemptions.
    e["aum_now"] = e["aum_hkd"] * (1 + e["move"].fillna(0))
    return e, d0, d1


def _trustee_label(x: str) -> str:
    return re.sub(r"\s+Limited$", "", str(x))


@router.get("/summary")
def summary(lang: str = "en"):
    tr = Trace(lang)
    t = tr.t
    with tr.step(t("Trustee book", "受托人名册"), t("30 largest Hong Kong-domiciled ETFs; trustee from page 1 of each Product Key Facts Statement.", "香港注册规模最大的 30 只 ETF；受托人取自各基金产品资料概要第 1 页。"), "data") as st:
        e, d0, d1 = book_now()
        st["facts"][t("funds", "基金数")] = len(e)
        st["facts"][t("value", "市值")] = money(float(e["aum_hkd"].sum()), lang)
    with tr.step(t("Move to the latest close", "按最新收盘价更新"), t("Units held constant from the monthly return; each fund's price change since the snapshot.", "份额沿用月报数字；按快照日以来各基金的价格变化更新。"), "compute") as st:
        st["facts"][t("from", "自")] = d0.date().isoformat()
        st["facts"][t("to", "至")] = d1.date().isoformat()
    tot0, tot1 = float(e["aum_hkd"].sum()), float(e["aum_now"].sum())
    g = e.assign(trustee=e["trustee_or_ofc_custodian"].map(_trustee_label)).groupby("trustee").agg(
        funds=("code", "size"), aum=("aum_hkd", "sum"), aum_now=("aum_now", "sum"), top=("aum_hkd", "max")).sort_values("aum", ascending=False)
    g["share"] = 100 * g["aum"] / tot0
    g["top_share"] = 100 * g["top"] / g["aum"]
    hhi = {k: float(((e.loc[e["trustee_or_ofc_custodian"].map(_trustee_label) == k, "aum_hkd"] / v) ** 2).sum()) for k, v in g["aum"].items()}
    lead = g.index[0]
    lead_rows = e[e["trustee_or_ofc_custodian"].map(_trustee_label) == lead].sort_values("aum_hkd", ascending=False)
    largest = lead_rows.iloc[0]
    eff_n = 1 / hhi[lead]
    chg = 100 * (tot1 / tot0 - 1)
    stmt = L(lang,
             f"The 30 largest Hong Kong-domiciled ETFs held {money(tot0, lang)} on {day(d0, lang)}. {g.loc[lead, 'funds']} of them name {lead} as trustee, {_pct(g.loc[lead, 'share'])} by value. "
             f"That book is concentrated: {largest['name']} alone is {_pct(100 * largest['aum_hkd'] / g.loc[lead, 'aum'])} of it, and the book behaves like {eff_n:.1f} equal-sized funds. "
             f"At constant units the 30 funds are worth {money(tot1, lang)} at the {day(d1, lang)} close, {chg:+.1f}%, which is the change in an ad valorem fee base before any creations or redemptions.",
             f"{day(d0, lang)}，香港注册规模最大的 30 只 ETF 合计 {money(tot0, lang)}。其中 {g.loc[lead, 'funds']} 只的受托人是 {lead}，按市值占 {_pct(g.loc[lead, 'share'])}。"
             f"该受托名册高度集中：仅 {largest['name']} 一只就占 {_pct(100 * largest['aum_hkd'] / g.loc[lead, 'aum'])}，相当于 {eff_n:.1f} 只等规模基金。"
             f"在份额不变的情况下按 {day(d1, lang)}收盘价计算，这 30 只基金市值为 {money(tot1, lang)}，变化 {chg:+.1f}%，即按资产收费的费基在不计申购和赎回时的变化。")
    rows = [{"rank": int(r["rank"]), "code": r["code"], "name": r["name"], "manager": r["manager"], "trustee": _trustee_label(r["trustee_or_ofc_custodian"]),
             "label": r["kfs_trustee_label"], "custodian": r["custodian_if_separate"] if isinstance(r["custodian_if_separate"], str) else None,
             "form": r["legal_form"], "aum": float(r["aum_hkd"]), "aum_now": float(r["aum_now"]), "move": None if pd.isna(r["move"]) else 100 * float(r["move"]),
             "source": r["trustee_source_url"]} for _, r in e.sort_values("aum_hkd", ascending=False).iterrows()]
    by = [{"trustee": k, "funds": int(v["funds"]), "aum": float(v["aum"]), "aum_now": float(v["aum_now"]), "share": float(v["share"]),
           "top_share": float(v["top_share"]), "eff_n": 1 / hhi[k]} for k, v in g.iterrows()]
    data = {"statement": stmt, "as_of": d0.date().isoformat(), "priced": d1.date().isoformat(), "total": tot0, "total_now": tot1,
            "kpis": {"total": tot0, "lead": lead, "lead_share": float(g.loc[lead, "share"]), "lead_funds": int(g.loc[lead, "funds"]),
                     "largest": largest["name"], "largest_share": float(100 * largest["aum_hkd"] / g.loc[lead, "aum"]), "eff_n": eff_n, "move": chg},
            "by_trustee": by, "rows": rows}
    return tr.finish(data, as_of=d1, notes=[L(lang, "Value is units in issue from each fund's October 2026 monthly return × the 30 Oct 2026 close. Funds that also have unlisted classes are understated. Overseas-domiciled cross-listings are excluded.",
                                              "市值 = 各基金 2026 年 10 月月报的已发行份额 × 2026 年 10 月 30 日收盘价。同时设有非上市类别的基金因此被低估。不计境外注册的跨境上市基金。")])


# ---------------------------------------------------------------- limits: TraHK basket
def basket() -> pd.DataFrame:
    def build():
        b = pd.concat([pd.read_parquet(SEED / "trahk_basket.parquet"), *store.live_frames("trahk", "*_basket.parquet")], ignore_index=True)
        b["filed"] = pd.to_datetime(b["filed"])
        return b.drop_duplicates(["filed", "code"], keep="last")
    return store._memo_get("trahk_basket", 3600, build)


def trahk_weights(filed=None) -> tuple[pd.DataFrame, pd.Timestamp]:
    b = basket()
    w = store.price_wide()
    dates = sorted(d for d in b["filed"].unique() if d >= w.index.min())
    d = pd.Timestamp(filed) if filed is not None else dates[-1]
    d = max(x for x in dates if x <= d)
    x = b[b["filed"] == d].set_index("code")
    px = store.prices_on(d)
    nav = trahk()
    units = float(nav.loc[:d, "units_outstanding"].iloc[-1])
    x = x.assign(close=px.reindex(x.index))
    x["value"] = x["shares_per_cu"] * x["close"]
    x["weight"] = 100 * x["value"] / x["value"].sum()
    x["held"] = x["shares_per_cu"] * units / CU
    iss = store.issued_estimates()
    x["issued"] = iss.reindex(x.index)
    x["of_issued"] = 100 * x["held"] / x["issued"]
    return x, d


def weight_history() -> pd.DataFrame:
    def build():
        b = basket()
        w = store.price_wide()
        rows = []
        for d, g in b[b["filed"] >= w.index.min()].groupby("filed"):
            px = store.prices_on(d).reindex(g["code"]).values
            v = g["shares_per_cu"].values * px
            if np.isnan(v).mean() > 0.05:
                continue
            wt = 100 * v / np.nansum(v)
            i = int(np.nanargmax(wt))
            rows.append({"date": d, "max": float(wt[i]), "code": g["code"].iloc[i], "n": int(len(g))})
        return pd.DataFrame(rows).set_index("date")
    return store._memo_get("trahk_weight_hist", 3600, build)


def parse_groups(spec: str | None, lang: str = "en") -> dict[str, list[str]]:
    if not spec:
        return GROUPS
    out = {}
    spec = spec.translate(str.maketrans({"：": ":", "；": ";", "，": ",", "、": ","}))
    for part in spec.split(";"):
        if ":" not in part:
            continue
        name, codes = part.split(":", 1)
        cs = [c.strip() for c in re.split(r"[,\s]+", codes) if c.strip()]
        bad = [c for c in cs if not c.isdigit() or len(c) > 5]
        if bad:
            raise BadInput(L(lang, f"Stock codes are numbers of up to five digits; check {', '.join(bad)}.",
                             f"股票代码是不超过五位的数字，请检查 {'、'.join(bad)}。"))
        cs = [c.zfill(5) for c in cs]
        if name.strip() and cs:
            out[name.strip()] = cs
    if not out:
        raise BadInput(L(lang, "Write each group as a name, a colon and its stock codes, groups separated by semicolons, e.g. Tencent: 700; Alibaba: 9988, 241",
                         "每个集团写成名称、冒号和股票代码，集团之间用分号隔开，例如 腾讯：700；阿里巴巴：9988, 241"))
    return out


# ---------------------------------------------------------------- limits: ABF HK bond fund
ISSUERS = [  # (pattern, issuer, class)
    (r"^(HONG KONG \(GOVT OF\)|HONG KONG GOVERNMENT|HK GOVT|HONG KONG SER GMTN)", "Hong Kong SAR Government", "government"),
    (r"^HONG KONG MORTGAGE", "Hong Kong Mortgage Corporation", "agency"),
    (r"^AIRPORT AUTHORITY", "Airport Authority Hong Kong", "agency"),
    (r"^URBAN RENEWAL", "Urban Renewal Authority", "agency"),
    (r"^MTR CORP", "MTR Corporation", "agency"),
    (r"^(INTL BK RECON|INTER-AMERICAN|ASIAN DEVELOPMENT|ASIAN INFRASTRUCTURE|NORDIC INVESTMENT|INTL FINANCE CORP|AFRICAN DEVELOPMENT|EUROPEAN INVESTMENT|CORP ANDINA)", None, "multilateral"),
    (r"^(EXPORT-IMPORT BANK KOREA|KOREA )", None, "agency"),
]
# Single-issuer weights listed in the fund's Annual Report for the year to 31 July 2026, note 11(a), PDF p.28 (printed p.26)
ABF_AR = {"date": "2026-07-31", "source": "ABF Hong Kong Bond Index Fund, Annual Report 2026, note 11(a), PDF p.28",
          "rows": {"Hong Kong SAR Government": 25.23, "Hong Kong Mortgage Corporation": 10.69, "Airport Authority Hong Kong": 9.49}}
MULTI = {"INTL BK RECON": "World Bank (IBRD)", "INTER-AMERICAN": "Inter-American Development Bank", "ASIAN DEVELOPMENT": "Asian Development Bank",
         "ASIAN INFRASTRUCTURE": "Asian Infrastructure Investment Bank", "NORDIC INVESTMENT": "Nordic Investment Bank", "INTL FINANCE CORP": "International Finance Corporation",
         "AFRICAN DEVELOPMENT": "African Development Bank", "EUROPEAN INVESTMENT": "European Investment Bank", "CORP ANDINA": "CAF Development Bank of Latin America"}


def _issuer(name: str) -> tuple[str, str]:
    n = str(name).upper().strip()
    for pat, iss, cls in ISSUERS:
        if re.match(pat, n):
            if iss:
                return iss, cls
            if cls == "multilateral":
                return next(v for k, v in MULTI.items() if n.startswith(k)), cls
            base = re.split(r" SER | \(|\s+\d", n)[0].title()
            base = re.sub(r"\bCorp$", "Corporation", re.sub(r"\bCo$", "Co.", base))
            return base, cls
    return str(name).title(), "corporate"


def abf_holdings() -> tuple[pd.DataFrame, pd.Timestamp, float]:
    def build():
        return pd.read_parquet(SEED / "abf2819_holdings.parquet")
    h = store._memo_get("abf2819", 3600, build).copy()
    h = h.dropna(subset=["Security Name"])
    asof = pd.Timestamp("1899-12-30") + pd.to_timedelta(float(h["As of date"].dropna().iloc[0]), unit="D")
    total = float(h["Full Market Value (Base Currency)"].sum())
    bonds = h[h["ISIN"].astype(str).str.len() == 12].copy()
    bonds["value"] = bonds["Full Market Value (Base Currency)"].astype(float)
    bonds["weight"] = 100 * bonds["value"] / total
    iss = bonds["Security Name"].map(_issuer)
    bonds["issuer"], bonds["class"] = iss.str[0], iss.str[1]
    cache.note_source({"key": "kept_abf2819", "provider": "HSBC Asset Management (Hong Kong), fund documents API", "dataset": "ABF Hong Kong Bond Index Fund (2819): full holdings",
                       "cadence": "weekly", "unit": "HK$", "url": ABF_URL, "as_of": asof.date().isoformat(), "retrieved_at": cache.now_iso(), "status": "ok"})
    return bonds, asof, total


@router.get("/limits")
def limits(groups: str | None = None, fund_definition: bool = True, lang: str = "en"):
    """UT Code chapter 7 on two public portfolios: an equity index fund's creation basket and a bond index fund's holdings."""
    tr = Trace(lang)
    t = tr.t
    G = parse_groups(groups, lang)
    with tr.step(t("Equity basket", "股票篮子"), t("TraHK's creation basket for the next dealing day (shares per 1,000,000 units), valued at the latest close.", "盈富基金下一个交易日的申购篮子（每 1,000,000 单位的股数），按最新收盘价估值。"), "data") as st:
        x, d = trahk_weights()
        st["facts"][t("basket for", "篮子日期")] = d.date().isoformat()
        st["facts"][t("stocks", "股票数")] = len(x)
    with tr.step(t("Single issuer, group and share of issuer", "单一发行人、集团和占发行人股本"), t("7.1: 10% of NAV per issuer. 7.1A: 20% per group. 7.2: 10% of an issuer's ordinary shares.", "7.1：每个发行人不超过资产净值 10%。7.1A：每个集团不超过 20%。7.2：不超过发行人普通股的 10%。"), "rule") as st:
        names = store.names()
        top = x.sort_values("weight", ascending=False)
        grp, skipped = [], []
        for gname, codes in G.items():
            inb = [c for c in codes if c in x.index]
            skipped += [c for c in codes if c not in x.index]
            if len(inb) < 1:
                continue
            grp.append({"group": gname, "codes": inb, "weight": float(x.loc[inb, "weight"].sum()), "members": len(inb)})
        grp.sort(key=lambda r: -r["weight"])
        i0 = top.index[0]
        st["facts"][t("largest issuer", "最大发行人")] = f"{i0} {top['weight'].iloc[0]:.2f}%"
        st["facts"][t("largest group", "最大集团")] = f"{grp[0]['group']} {grp[0]['weight']:.2f}%" if grp else "—"
        o = x["of_issued"].dropna()
        st["facts"][t("largest share of an issuer", "占发行人股本最高")] = f"{o.idxmax()} {o.max():.2f}%" if len(o) else "—"
    with tr.step(t("Bond holdings", "债券持仓"), t("ABF Hong Kong Bond Index Fund's weekly holdings file, grouped by issuer.", "ABF 香港创富债券指数基金每周持仓文件，按发行人归类。"), "data") as st:
        bonds, asof, total = abf_holdings()
        st["facts"][t("as of", "截至")] = asof.date().isoformat()
        st["facts"][t("bonds", "债券数")] = len(bonds)
    with tr.step(t("Per issue and per issuer", "按每期和每个发行人"), t("7.4: up to 30% per issue of government and other public securities; 7.5: all assets in such securities only across at least six issues; 7.1: 10% per other issuer.",
                                                                         "7.4：政府及其他公共证券每期最多 30%；7.5：全部投资于这类证券时至少分散于六期；7.1：其他发行人各 10%。"), "rule") as st:
        # The fund's Product Key Facts (p.3) define Government or Other Public Securities to include debt of government agencies,
        # government-sponsored and quasi-government entities and supranationals; the narrow reading keeps only governments and supranationals.
        public = {"government", "multilateral"} | ({"agency"} if fund_definition else set())
        bonds["public"] = bonds["class"].isin(public)
        iss = bonds.groupby(["issuer", "class", "public"]).agg(weight=("weight", "sum"), issues=("ISIN", "nunique"), largest=("weight", "max")).reset_index().sort_values("weight", ascending=False)
        iss["ar"] = iss["issuer"].map(ABF_AR["rows"])
        iss["limit"] = np.where(iss["public"], 30.0, 10.0)
        iss["basis"] = np.where(iss["public"], "7.4", "7.1")
        iss["headroom"] = np.where(iss["public"], 30.0 - iss["largest"], 10.0 - iss["weight"])
        tight = iss.sort_values("headroom").iloc[0]
        pub_issues = int(bonds.loc[bonds["public"], "ISIN"].nunique())
        st["facts"][t("public securities", "公共证券")] = f"{bonds.loc[bonds['public'], 'weight'].sum():.1f}%"
        st["facts"][t("tightest", "最接近限额")] = f"{tight['issuer']} {tight['headroom']:.2f}pp"
    o = x["of_issued"].dropna()
    hist = weight_history()
    above8 = hist[hist["max"] > HSI_CAP]
    above10 = hist[hist["max"] > 10]
    hmax = hist.loc[hist["max"].idxmax()]
    gov_w = float(iss.loc[iss["issuer"] == "Hong Kong SAR Government", "weight"].sum())
    hkmc_w = float(iss.loc[iss["issuer"] == "Hong Kong Mortgage Corporation", "weight"].sum())
    nm = lambda c: store.short_name(names.get(c, c)) if hasattr(names, "get") else c
    stmt = L(lang,
             f"In TraHK's basket for {day(d, lang)} the largest holding is {nm(i0)} at {top['weight'].iloc[0]:.2f}% of the fund, above the index's 8% cap because prices have moved since the last rebalance, and {10 - top['weight'].iloc[0]:.2f} points below the 10% single-issuer limit. "
             f"On {len(above8)} of {len(hist)} basket dates since {day(hist.index[0], lang)} some holding was above 8%" + (f", and on {len(above10)} of them {nm(hmax['code'])} was above 10%, highest {hmax['max']:.2f}% on {day(hmax.name, lang)}. That is the case 8.6(h) provides for: an index fund may hold more than 10% of a constituent that is more than 10% of its index, as long as it holds no more than the index weight, and a fully replicating fund holds the index weight. " if len(above10) else ". ") +
             f"The largest group is {grp[0]['group']} at {grp[0]['weight']:.2f}% against 20%, and the fund holds at most {o.max():.2f}% of any issuer's listed shares against 10%. " +
             (f"Under the bond index fund's own definition (Product Key Facts, p.3), every bond it holds today is a government or other public security, so the binding limits are 30% per issue and at least six issues: its largest issue is {bonds['weight'].max():.2f}% of NAV, across {pub_issues} issues. "
              if fund_definition else f"Read most strictly, with only governments and supranationals as public securities (narrower than the Code's own definition in 7.5 Note (1), which also counts fixed-interest investments of public or local authorities), the tightest line in the bond index fund is {tight['issuer']}: {tight['weight']:.2f}% of NAV against {tight['limit']:.0f}% ({tight['basis']}). ") +
             f"By issuer, {gov_w:.1f}% is the Hong Kong Government and {hkmc_w:.1f}% the Hong Kong Mortgage Corporation; the fund's annual report lists {ABF_AR['rows']['Hong Kong SAR Government']:.2f}% and {ABF_AR['rows']['Hong Kong Mortgage Corporation']:.2f}% for 31 July 2026.",
             f"盈富基金 {day(d, lang)}的篮子中，最大持仓是 {nm(i0)}，占基金 {top['weight'].iloc[0]:.2f}%，因上次调整后的价格变动而高于指数 8% 的上限，距 10% 的单一发行人限额还有 {10 - top['weight'].iloc[0]:.2f} 个百分点。"
             f"自 {day(hist.index[0], lang)}以来的 {len(hist)} 个篮子日期中，有 {len(above8)} 个出现过高于 8% 的持仓" + (f"，其中 {len(above10)} 个日期 {nm(hmax['code'])} 高于 10%，最高为 {day(hmax.name, lang)}的 {hmax['max']:.2f}%。这正是 8.6(h) 所涵盖的情形：成分股占指数 10% 以上时，指数基金可持有超过 10%，只要不超过其指数权重；完全复制的基金持有的正是指数权重。" if len(above10) else "。") +
             f"最大的集团是 {grp[0]['group']}，{grp[0]['weight']:.2f}%，限额 20%；基金持有任一发行人上市股份最多 {o.max():.2f}%，限额 10%。" +
             (f"按债券指数基金自身的定义（产品资料概要第 3 页），其目前持有的每一只债券都属于政府及其他公共证券，因此适用的约束是每期不超过 30%、至少六期：最大一期占资产净值 {bonds['weight'].max():.2f}%，共 {pub_issues} 期。"
              if fund_definition else f"按最严格的界定，只把政府和超国家机构算作公共证券（比守则 7.5 附注 (1) 的定义更窄，守则还包括公营或地方机构发行的定息投资），债券指数基金中最接近限额的是{tight['issuer']}：占资产净值 {tight['weight']:.2f}%，限额 {tight['limit']:.0f}%（{tight['basis']}）。") +
             f"按发行人划分，香港特区政府占 {gov_w:.1f}%，香港按揭证券公司占 {hkmc_w:.1f}%；基金年报所列 2026 年 7 月 31 日的数字为{ABF_AR['rows']['Hong Kong SAR Government']:.2f}% 和 {ABF_AR['rows']['Hong Kong Mortgage Corporation']:.2f}%。")
    eq_rows = [{"code": c, "name": nm(c), "weight": float(r["weight"]), "headroom": 10 - float(r["weight"]), "held": float(r["held"]),
                "of_issued": None if pd.isna(r["of_issued"]) else float(r["of_issued"]), "group": next((g["group"] for g in grp if c in g["codes"]), None)}
               for c, r in top.iterrows()]
    data = {"statement": stmt, "basket_date": d.date().isoformat(), "hsi_cap": HSI_CAP,
            "equity": {"rows": eq_rows, "groups": grp, "skipped": sorted(set(skipped)) if groups else [], "history": [[i.date().isoformat(), float(r["max"]), r["code"]] for i, r in hist.iterrows()],
                       "of_issued_max": float(o.max()) if len(o) else None, "issued_coverage": int(o.size), "n": int(len(x))},
            "bond": {"as_of": asof.date().isoformat(), "total": total, "public_share": float(bonds.loc[bonds["public"], "weight"].sum()), "public_issues": pub_issues,
                     "issuers": [{k: (v.item() if hasattr(v, "item") else v) for k, v in r.items()} for r in iss.to_dict("records")],
                     "bonds": [{"name": r["Security Name"], "isin": r["ISIN"], "issuer": r["issuer"], "class": r["class"], "weight": float(r["weight"])} for _, r in bonds.sort_values("weight", ascending=False).iterrows()]},
            "fund_definition": fund_definition, "annual_report": ABF_AR,
            "above10": [[i.date().isoformat(), float(r["max"]), r["code"]] for i, r in above10.iterrows()]}
    return tr.finish(data, as_of=d, notes=[L(lang, "Limits from the SFC Code on Unit Trusts and Mutual Funds (November 2026 edition), chapter 7. Index funds can hold more of a constituent that is more than 10% of the index (8.6(h)) and, with SFC approval, exceed 7.4 (8.6(i)); a fund's own offering document may record such approvals. The bond fund's Product Key Facts (p.3) define Government or Other Public Securities to include agencies, government-sponsored and quasi-government entities and supranationals. The Code itself (7.5, Note (1)) counts any investment issued or guaranteed by a government, and any fixed-interest investment of its public or local authorities or of multilateral agencies; the strictest reading keeps only governments and supranationals, to show issuer-by-issuer lines.",
                                                    "限额出自证监会《单位信托及互惠基金守则》（2026 年 11 月版）第 7 章。指数基金对占指数 10% 以上的成分股可以多持（8.6(h)），经证监会批准可超过 7.4（8.6(i)）；这类批准会载于基金的销售文件中。债券基金的产品资料概要（第 3 页）把政府机构、政府资助机构、半政府机构和超国家机构发行的债券都算作政府及其他公共证券；守则本身（7.5 附注 (1)）把政府发行或担保的投资，以及其公营或地方机构、多边机构发行的定息投资都算在内；最严格的界定只保留政府和超国家机构，用于按发行人检视 10% 的界线。")])


# ---------------------------------------------------------------- NAV pricing error
@router.get("/nav_error")
def nav_error(nav_unit: float | None = None, error_pct: float = 0.5, days: int = 1, subs_m: float | None = None, reds_m: float | None = None,
              ticket: float | None = None, preset: str = "etf", lang: str = "en"):
    """UT Code 10.2A/10.2B on a pricing error: is it reportable, what does the fund lose, which investors are compensated."""
    tr = Trace(lang)
    t = tr.t
    for v, en, zh in ((nav_unit, "NAV per unit", "每单位资产净值"), (ticket, "The typical deal", "典型交易金额")):
        if v is not None and v <= 0:
            raise BadInput(t(f"{en} has to be above zero.", f"{zh}必须大于零。"))
    for v, en, zh in ((subs_m, "Subscriptions", "认购额"), (reds_m, "Redemptions", "赎回额")):
        if v is not None and v < 0:
            raise BadInput(t(f"{en} cannot be negative.", f"{zh}不能为负。"))
    if days < 1:
        raise BadInput(t("The error has to last at least one dealing day.", "错误至少持续一个交易日。"))
    with tr.step(t("Dealing at NAV", "按资产净值交易"), t("Who deals at the struck NAV: for an ETF, participating dealers creating and redeeming in whole units; for an unlisted class, every subscriber and redeemer.",
                                                         "谁按公布的资产净值交易：ETF 是以完整申购单位进行申购和赎回的参与证券商；非上市类别是每一位认购和赎回的投资者。"), "data") as st:
        df = trahk()
        recent = df.iloc[-61:]
        du = recent["units_outstanding"].diff().shift(-1).dropna()
        nu = recent["nav_per_unit"].iloc[:-1]
        cre = float((du.clip(lower=0) * nu).mean())
        red = float((-du.clip(upper=0) * nu).mean())
        if preset == "etf":
            nav_unit = nav_unit or float(df["nav_per_unit"].iloc[-1])
            subs_m = subs_m if subs_m is not None else cre / 1e6
            reds_m = reds_m if reds_m is not None else red / 1e6
            ticket = ticket or CU * nav_unit
        else:
            nav_unit = nav_unit or 10.0
            subs_m = subs_m if subs_m is not None else 50.0
            reds_m = reds_m if reds_m is not None else 50.0
            ticket = ticket or 10_000.0
        st["facts"][t("NAV per unit", "每单位资产净值")] = f"{nav_unit:,.4f}"
        st["facts"][t("dealing a day", "每日申赎")] = f"HK${subs_m:,.1f}m / HK${reds_m:,.1f}m"
    e = error_pct / 100
    with tr.step(t("Apply 10.2A and 10.2B", "套用 10.2A 和 10.2B"), t("Report at 0.5% of NAV per unit, alone or with other errors added up; in those cases compensate the fund in full and each investor whose total loss is more than HK$100.",
                                                                 "每单位资产净值误差达 0.5%（单独或与其他误差合计）须报告；这类情况下基金全额获补偿，合计损失超过 100 港元的投资者获补偿。"), "rule") as st:
        reportable = abs(error_pct) >= 0.5
        # NAV struck too high (e > 0): subscribers overpay (investor loss), redeemers are overpaid (fund loss). Too low: the reverse.
        fund_loss = (reds_m if e > 0 else subs_m) * 1e6 * abs(e) * days
        inv_loss = (subs_m if e > 0 else reds_m) * 1e6 * abs(e) * days
        # 10.2B(a): an investor is compensated when their total loss over the affected days is above HK$100,
        # i.e. when what they dealt in total at the wrong price is above HK$100 / |e|.
        threshold = 100 / abs(e) if e else None
        per_ticket = ticket * abs(e)
        st["facts"][t("reportable", "须报告")] = t("yes", "是") if reportable else t("no, unless it adds up with other errors", "否，除非与其他误差合计达标")
        st["facts"][t("investor compensated above (total dealt)", "投资者获补偿的合计交易额")] = f"HK${threshold:,.0f}" if threshold else "—"
    side_en = "subscribers who paid too much" if e > 0 else "redeemers who were paid too little"
    side_zh = "多付款项的认购者" if e > 0 else "少收款项的赎回者"
    fund_en = "redemptions paid out too much" if e > 0 else "subscriptions came in too cheap"
    fund_zh = "赎回多付" if e > 0 else "认购少收"
    who_en = "A participating dealer" if preset == "etf" else "An investor"
    who_zh = "参与证券商" if preset == "etf" else "投资者"
    if reportable:
        s1 = L(lang, f"An error of {abs(error_pct):.2f}% of NAV per unit is at or above the 0.5% line, so the trustee and the SFC must be told at once (10.2A).",
               f"每单位资产净值 {abs(error_pct):.2f}% 的误差达到 0.5% 的界线，须立即通知受托人和证监会（10.2A）。")
    else:
        s1 = L(lang, f"An error of {abs(error_pct):.2f}% is below the 0.5% line; it is reportable only if it adds up with other errors to 0.5% or more (10.2A, Note).",
               f"{abs(error_pct):.2f}% 的误差低于 0.5%；只有和其他误差合计达到 0.5% 以上才须报告（10.2A 附注）。")
    s2 = ""
    if threshold:
        loss_en = f"Over {days} dealing day{'s' if days != 1 else ''} the fund loses {money(fund_loss, lang)} because {fund_en}, and {side_en} lose {money(inv_loss, lang)} between them."
        loss_zh = f"在 {days} 个交易日内，由于{fund_zh}，基金损失 {money(fund_loss, lang)}；{side_zh}合计损失 {money(inv_loss, lang)}。"
        if reportable:
            s2 = L(lang, f"{loss_en} Under 10.2B the fund is compensated in full. {who_en} is compensated when {'its' if preset == 'etf' else 'their'} total loss over the affected days is more than HK$100, "
                         f"which at this error means dealing more than HK${threshold:,.0f} in total; one deal of HK${ticket:,.0f} loses HK${per_ticket:,.0f}.",
                   f"{loss_zh}按 10.2B，基金全额获补偿；{who_zh}在受影响各日的合计损失超过 100 港元即获补偿，在此误差下即合计交易额超过 {threshold:,.0f} 港元；"
                   f"一笔 {ticket:,.0f} 港元的交易损失 {per_ticket:,.0f} 港元。")
        else:
            s2 = L(lang, f"{loss_en} Unless the error adds up with others to 0.5%, 10.2B does not apply and no compensation is required. "
                         f"If it does, the fund is compensated in full and so is anyone who dealt more than HK${threshold:,.0f} in total over the affected days.",
                   f"{loss_zh}除非与其他误差合计达到 0.5%，否则 10.2B 不适用，不须补偿；如果合计达标，基金全额获补偿，在受影响各日合计交易额超过 {threshold:,.0f} 港元的投资者也获补偿。")
    grid = [{"error": x, "threshold": 100 / (x / 100), "applies": bool(x >= 0.5)} for x in np.round(np.arange(0.05, 2.001, 0.05), 2)]
    data = {"statement": (s1 + " " + s2).strip(),
            "inputs": {"nav_unit": nav_unit, "error_pct": error_pct, "days": days, "subs_m": subs_m, "reds_m": reds_m, "ticket": ticket, "preset": preset},
            "reportable": reportable, "applies": reportable, "fund_loss": fund_loss, "investor_loss": inv_loss, "threshold": threshold, "per_ticket": per_ticket,
            "trahk": {"creations_m": cre / 1e6, "redemptions_m": red / 1e6, "cu_value": CU * float(df["nav_per_unit"].iloc[-1])}, "grid": grid}
    return tr.finish(data, as_of=df.index.max(), notes=[L(lang, "UT Code 10.2A–10.2B. The manager may set a compensation line lower than HK$100. It may also compensate for errors outside 10.2A, provided every affected investor is compensated on the same basis (10.2B, Note).",
                                                          "《单位信托守则》10.2A–10.2B。管理人可以把补偿界线定得低于 100 港元；也可以对 10.2A 以外的误差作出补偿，但所有受影响的投资者须按同一基准获补偿（10.2B 附注）。")])


# ---------------------------------------------------------------- E6: trustee fee replication
def fee_replication() -> list[dict]:
    def build():
        df = trahk()
        cal = calendar_nav(df)
        cal = cal.reindex(pd.date_range("2024-01-01", cal.index[-1], freq="D")).bfill()
        acc = accrue(cal, TRAHK_TIERS, TRAHK_CAP, TRAHK_CAP_FROM)
        # Basis before 8 Oct 2025 as the fund's notice describes it: the NAV on the last dealing day of each quarter
        qend = pd.Series(index=cal.index, dtype=float)
        for _, idx in cal.groupby(cal.index.to_period("Q")).groups.items():
            old = idx[idx < TRAHK_TRUSTEE_CHANGE]
            if len(old):
                last = cal.loc[old].iloc[-1]
                qend.loc[old] = last
        qend = qend.fillna(cal)
        acc_doc = accrue(qend, TRAHK_TIERS, TRAHK_CAP, TRAHK_CAP_FROM)
        out = []
        for r in REPORTED_FEES:
            m = float(acc.loc[r["start"]:r["end"]].sum())
            m2 = float(acc_doc.loc[r["start"]:r["end"]].sum())
            out.append({**r, "model": m, "error_pct": 100 * (m / r["reported"] - 1), "model_doc": m2, "error_doc_pct": 100 * (m2 / r["reported"] - 1),
                        "regime": "daily" if pd.Timestamp(r["start"]) >= TRAHK_TRUSTEE_CHANGE else ("mixed" if pd.Timestamp(r["end"]) >= TRAHK_TRUSTEE_CHANGE else "quarter_end")})
        return out
    return store._memo_get("trustee_fee_repl", 3600, build)


@experiments.experiment("trustee.fee_replication", "trustee", order=10,
                        title={"en": "A fund's trustee fee, rebuilt from its daily NAV", "zh": "由每日资产净值复算基金的受托费"})
def exp_fee(lang: str) -> dict:
    rows = fee_replication()
    ok = [r for r in rows if abs(r["error_pct"]) <= TOL]
    allin = len(ok) == len(rows)
    last = rows[-1]
    miss = [r for r in rows if abs(r["error_pct"]) > TOL]
    verdict = "improved" if allin else ("not_improved" if len(ok) <= len(rows) / 2 else "inconclusive")
    f_en = " ".join(f"{r['period']}: HK${r['model'] / 1e6:,.2f}m against HK${r['reported'] / 1e6:,.2f}m reported ({r['error_pct']:+.2f}%)." for r in rows)
    f_zh = " ".join(f"{r['period_zh']}：复算 {r['model'] / 1e4:,.0f} 万港元，报告 {r['reported'] / 1e4:,.0f} 万港元（{r['error_pct']:+.2f}%）。" for r in rows)
    daily_n = sum(r["regime"] == "daily" for r in rows)
    doc_ok = [r for r in miss if abs(r["error_doc_pct"]) <= TOL]
    old_miss = bool(miss) and all(r["regime"] == "quarter_end" for r in miss)
    tail_en = (f" {len(ok)} of {len(rows)} periods are inside ±{TOL:.0f}%."
               + (f" The misses ({', '.join(r['period'] for r in miss)}) are all before 8 Oct 2025, when the fee was worked out on the NAV of the last dealing day of each quarter; "
                  + "charged on that rule instead they come to " + ", ".join(f"{r['period']} {r['error_doc_pct']:+.2f}%" for r in miss)
                  + (", all inside the tolerance." if len(doc_ok) == len(miss) else
                     (f", which brings {', '.join(r['period'] for r in doc_ok)} inside but not {', '.join(r['period'] for r in miss if r not in doc_ok)}, so why they miss is not established." if doc_ok else
                      ", still outside, so why they miss is not established."))
                  + f" Only {daily_n} reported period{'s' if daily_n != 1 else ''} fall wholly after the change." if old_miss else ""))
    tail_zh = (f"{len(rows)} 个报告期中有 {len(ok)} 个在 ±{TOL:.0f}% 以内。"
               + (f"未达标的（{'、'.join(r['period_zh'] for r in miss)}）都在 2025 年 10 月 8 日之前，当时费用按每季最后一个交易日的资产净值计算；"
                  + "改用该规则，差距为" +"、".join(f"{r['period_zh']} {r['error_doc_pct']:+.2f}%" for r in miss)
                  + ("，都在容忍度以内。" if len(doc_ok) == len(miss) else
                     (f"，{'、'.join(r['period_zh'] for r in doc_ok)}回到容忍度以内，{'、'.join(r['period_zh'] for r in miss if r not in doc_ok)}没有，偏差原因未查明。" if doc_ok else
                      "，仍未达标，偏差原因未查明。"))
                  + f"完全在按日计费之后的报告期只有 {daily_n} 个。" if old_miss else ""))
    return {"verdict": verdict, "role": "forecast",
            "question": L(lang, "Does the published fee schedule, charged on each day's NAV with the 0.019% cap, add up to the trustee fee in the Tracker Fund of Hong Kong's accounts?",
                          "按每日资产净值收取公布的费率并套用 0.019% 上限，加总后是否与盈富基金账目中的受托费一致？"),
            "baseline": {"name": L(lang, f"Reported, {last['period']}", f"报告值，{last['period_zh']}"), "value": last["reported"] / 1e6, "digits": 2},
            "challenger": {"name": L(lang, "Rebuilt from daily NAV", "由每日资产净值复算"), "value": last["model"] / 1e6, "digits": 2},
            "improvement_pct": None,
            "metric": {"name": L(lang, f"HK$m; tolerance ±{TOL:.0f}% per reported period", f"百万港元；每个报告期容忍度 ±{TOL:.0f}%"), "unit": ""},
            "sample": L(lang, f"{len(rows)} reported periods, Jan 2024 – Jun 2026", f"{len(rows)} 个报告期，2024 年 1 月至 2026 年 6 月"),
            "finding": L(lang, f_en + tail_en, f_zh + tail_zh), "rows": rows}


experiments.annotate("trustee.fee_replication", evidence="replication")


# ---------------------------------------------------------------- model cards
@model_card("trustee.limits", "trustee", order=10)
def card_limits(lang: str) -> dict:
    x, d = trahk_weights()
    return {"name": L(lang, "Investment-limit checks", "投资限额检查"), "kind": "rule", "tier": "baseline",
            "purpose": L(lang, "UT Code chapter 7 limits on a public equity basket and a public bond holdings file, with the headroom to each.", "对公开的股票篮子和债券持仓套用《单位信托守则》第 7 章限额，并给出各项余量。"),
            "spec": [r"w_i=\frac{q_i\,p_i}{\sum_j q_j\,p_j}\le 10\%", r"\sum_{i\in g}w_i\le 20\%", r"\frac{q_i\,U/10^6}{N_i}\le 10\%"],
            "symbols": [[r"q_i", L(lang, "shares per creation unit", "每申购单位股数")], [r"p_i", L(lang, "latest close", "最新收盘价")], [r"U", L(lang, "units outstanding", "流通单位")], [r"N_i", L(lang, "issued shares of the listed class", "上市类别已发行股份")]],
            "estimation": {"method": L(lang, "Arithmetic on published files", "按公开文件计算"), "sample": d.date().isoformat(), "n": len(x)},
            "fit": [{"label": L(lang, "Largest single holding", "最大单一持仓"), "value": float(x["weight"].max()), "digits": 2, "unit": "%"}],
            "limits": L(lang, "The creation basket stands in for the portfolio; group membership and the public-securities class are inputs, not read from each fund's documents.", "以申购篮子代替实际组合；集团归属和公共证券分类为输入项，并非从各基金文件读取。")}


@model_card("trustee.nav_error", "trustee", order=11)
def card_nav(lang: str) -> dict:
    return {"name": L(lang, "Pricing-error rule", "定价误差规则"), "kind": "rule", "tier": "baseline",
            "purpose": L(lang, "Whether a NAV error is reportable, what the fund loses and which investors are owed compensation.", "资产净值误差是否须报告、基金损失多少、哪些投资者须补偿。"),
            "spec": [r"|e|\ge 0.5\%\Rightarrow\text{report; compensate the fund}", r"|e|\ge 0.5\%\ \text{and}\ x\,|e|>\text{HK\$}100\Rightarrow\text{compensate the investor}"],
            "symbols": [[r"e", L(lang, "error as a share of NAV per unit", "误差占每单位资产净值的比例")], [r"x", L(lang, "what one investor dealt in total over the affected days", "一名投资者在受影响各日的合计交易额")]],
            "estimation": {"method": L(lang, "Rule; dealing volumes from TraHK's daily units", "规则；申赎量取自盈富基金每日单位数"), "sample": "", "n": None},
            "fit": [], "limits": L(lang, "Ignores the manager's own lower thresholds and how errors are corrected.", "不含管理人自定的更低界线及误差的更正方式。")}


@model_card("trustee.fee_replication", "trustee", order=12)
def card_fee(lang: str) -> dict:
    rows = fee_replication()
    return {"name": L(lang, "Trustee fee replication", "受托费复算"), "kind": "measurement", "tier": "baseline",
            "purpose": L(lang, "Rebuild the trustee fee in a fund's accounts from its daily NAV and published schedule.", "用基金每日资产净值和公布的费率复算账目中的受托费。"),
            "spec": [r"\text{fee}_q=\min\!\Big(\sum_{d\in q}\tfrac{F(N_d)}{365},\ \bar N_q\,c\,\tfrac{D_q}{365}\Big)"],
            "symbols": [[r"F(N)", L(lang, "tiered annual fee", "分档年费")], [r"c", "0.019%"]],
            "estimation": {"method": L(lang, "No estimation; arithmetic on the published schedule", "无需估计；按公布费率计算"), "sample": "2024-01 → 2026-06", "n": len(rows)},
            "fit": [{"label": L(lang, rows[-1]["period"], rows[-1]["period"]), "value": rows[-1]["error_pct"], "digits": 2, "unit": "%"}],
            "experiment": "trustee.fee_replication",
            "limits": L(lang, "Half-year and full-year figures only; quarters are not reported separately.", "只有半年和全年数字；季度不单独披露。")}


@router.get("/fee_check")
def fee_check(lang: str = "en"):
    """Reported trustee fee per accounting period against the published schedule charged on daily NAV."""
    tr = Trace(lang)
    t = tr.t
    with tr.step(t("Reported fees", "报告的受托费"), t("Trustee fee in the fund's annual and interim accounts.", "基金年报和中期报告中的受托费。"), "data") as st:
        st["facts"][t("periods", "报告期")] = len(REPORTED_FEES)
    with tr.step(t("Rebuild from daily NAV", "由每日资产净值复算"), t("Each calendar day at that day's NAV / 365 under the tiers; each quarter from 19 Sep 2025 held to average NAV × 0.019%.", "每个日历日按当天资产净值和分档费率 / 365；2025 年 9 月 19 日起每季不超过平均资产净值 × 0.019%。"), "compute") as st:
        rows = fee_replication()
        st["facts"][t("within ±2%", "在 ±2% 以内")] = f"{sum(abs(r['error_pct']) <= TOL for r in rows)} / {len(rows)}"
    hs = [r for r in rows if r["regime"] == "daily"]
    mx = [r for r in rows if r["regime"] == "mixed"]
    old = [r for r in rows if r["regime"] == "quarter_end"]
    fmt_en = lambda rs: ", ".join(f"{r['period']} {r['error_pct']:+.2f}%".replace("-", "−") for r in rs)
    fmt_zh = lambda rs: "、".join(f"{r['period_zh']} {r['error_pct']:+.2f}%".replace("-", "−") for r in rs)
    n_out = sum(abs(r["error_pct"]) > TOL for r in old)
    n_ok = sum(abs(r["error_pct"]) <= TOL for r in rows)
    hs_in = all(abs(r["error_pct"]) <= TOL for r in hs)
    mx_in = all(abs(r["error_pct"]) <= TOL for r in mx)
    doc_in = [r for r in old if abs(r["error_pct"]) > TOL and abs(r["error_doc_pct"]) <= TOL]
    doc_out = [r for r in old if abs(r["error_doc_pct"]) > TOL]
    fmt_doc_en = lambda rs: ", ".join(f"{r['period']} {r['error_doc_pct']:+.2f}%".replace("-", "−") for r in rs)
    fmt_doc_zh = lambda rs: "、".join(f"{r['period_zh']} {r['error_doc_pct']:+.2f}%".replace("-", "−") for r in rs)
    names_en = lambda rs: ", ".join(r["period"] for r in rs)
    names_zh = lambda rs: "、".join(r["period_zh"] for r in rs)
    if not doc_out:
        doc_en, doc_zh = f", and charged on the quarter-end rule they come to {fmt_doc_en(old)}, all inside ±{TOL:.0f}%.", f"；改用季末规则，差距为 {fmt_doc_zh(old)}，都在 ±{TOL:.0f}% 以内。"
    else:
        doc_en = (f". Charged on the quarter-end rule instead they come to {fmt_doc_en(old)}, which "
                  + (f"brings {names_en(doc_in)} inside ±{TOL:.0f}% but leaves {names_en(doc_out)} outside" if doc_in else f"leaves {names_en(doc_out)} outside ±{TOL:.0f}%")
                  + ", so the cause is not established.")
        doc_zh = (f"。改用季末规则，差距为 {fmt_doc_zh(old)}："
                  + (f"{names_zh(doc_in)}回到 ±{TOL:.0f}% 以内，{names_zh(doc_out)}仍在 ±{TOL:.0f}% 以外" if doc_in else f"{names_zh(doc_out)}仍在 ±{TOL:.0f}% 以外")
                  + "，原因未查明。")
    worst_hs = max((abs(r["error_pct"]) for r in hs), default=None)
    stmt = L(lang,
             f"Charged on each day's NAV with the 0.019% cap, the published schedule comes within ±{TOL:.0f}% of the trustee fee in the accounts in {n_ok} of {len(rows)} reported periods. "
             + (f"In the {len(hs)} period{'s' if len(hs) != 1 else ''} since the fee moved to a daily basis on 8 Oct 2025 it is {'within' if hs_in else 'not always within'} {worst_hs:.2f}% ({fmt_en(hs)})" if hs else "")
             + (f"; {fmt_en(mx)}, which spans the change, is {'inside' if mx_in else 'outside'} ±{TOL:.0f}%. " if mx else ". ")
             + f"Before the change the fee was worked out on the NAV of each quarter's last dealing day; there the daily rule gives {fmt_en(old)}, {n_out} of {len(old)} outside ±{TOL:.0f}%"
             + (doc_en if n_out else ".")
             + f" With {len(hs)} reported period{'s' if len(hs) != 1 else ''} after the change, the daily rule has not yet been tested on a full year.",
             f"按每日资产净值收取并套用 0.019% 上限，公布的费率在 {len(rows)} 个报告期中有 {n_ok} 个与账目中的受托费相差在 ±{TOL:.0f}% 以内。"
             + (f"2025 年 10 月 8 日改为按日计费以后的 {len(hs)} 个报告期，差距{'都在' if hs_in else '不全在'} {worst_hs:.2f}% 以内（{fmt_zh(hs)}）" if hs else "")
             + (f"；跨越计费方式变更的 {fmt_zh(mx)}{'在' if mx_in else '不在'} ±{TOL:.0f}% 以内。" if mx else "。")
             + f"改为按日计费之前，费用按每季最后一个交易日的资产净值计算；按日规则在这些期间的差距为 {fmt_zh(old)}，{len(old)} 个期间中有 {n_out} 个超出 ±{TOL:.0f}%"
             + (doc_zh if n_out else "。")
             + f"改为按日计费之后只有 {len(hs)} 个报告期，按日规则尚未经过一个完整年度的检验。")
    return tr.finish({"statement": stmt, "rows": rows, "tolerance": TOL}, as_of=pd.Timestamp(rows[-1]["end"]),
                     notes=[L(lang, "Reported figures: Tracker Fund of Hong Kong annual reports 2024–2025 and interim reports 2025–2026 (statement of comprehensive income; note 7(e)).",
                              "报告数字：盈富基金 2024–2025 年年报及 2025–2026 年中报（全面收益表；附注 7(e)）。")])
