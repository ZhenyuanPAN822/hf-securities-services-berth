"""Platform endpoints: health, data registry, model cards, comparison scorecard."""
from __future__ import annotations

from fastapi import APIRouter, Query

from ..core import cache, collector, experiments, modelcards, public, store
from ..core.trace import L, clean, norm_lang

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    from ..app import LOADED
    return {"status": "ok", "modules": sorted(LOADED), "public": public.ENABLED, "refresh_queue": public.queued()}


@router.get("/sources")
def sources(lang: str = "en", module: str | None = None):
    """Every dataset the service has retrieved, plus the history it keeps itself and the documents figures come from.
    With module, only the stored history and documents that page uses."""
    reg = cache.registry()
    by_provider: dict[str, list] = {}
    for m in reg:
        by_provider.setdefault(m.get("provider") or "Other", []).append(m)
    sb, (cp, cs), px = store.southbound(), store.ccass(), store.prices()
    kept = [
        {"dataset": L(lang, "Stock Connect Southbound shareholding", "港股通南向持股"), "provider": L(lang, "HKEX (HKEXnews)", "港交所（披露易）"), "first": sb["date"].min(), "last": sb["date"].max(),
         "days": int(sb["date"].nunique()), "rows": int(len(sb)), "url": "https://www3.hkexnews.hk/sdw/search/mutualmarket.aspx?t=hk", "modules": ["connect", "custody", "funds"]},
        {"dataset": L(lang, "CCASS participant shareholding (tracked universe)", "CCASS 参与者持股（跟踪股票池）"), "provider": L(lang, "HKEX (HKEXnews)", "港交所（披露易）"), "first": cs["date"].min(),
         "last": cs["date"].max(), "days": int(cs["date"].nunique()), "rows": int(len(cp)), "url": "https://www3.hkexnews.hk/sdw/search/searchsdw.aspx", "modules": ["custody", "connect", "settlement"]},
        {"dataset": L(lang, "Daily closing prices", "每日收盘价"), "provider": L(lang, "HKEX daily quotations; Yahoo Finance before they were collected", "港交所每日报价表；开始保存之前采用 Yahoo Finance"), "first": px["date"].min(),
         "last": px["date"].max(), "days": int(px["date"].nunique()), "rows": int(len(px)), "modules": ["custody", "connect", "trustee", "funds", "settlement"],
         "url": "https://www.hkex.com.hk/Market-Data/Statistics/Consolidated-Reports/Securities-Statistics-Archive/Trading_Value_Volume_And_Number_Of_Deals?sc_lang=en"},
    ]
    from . import connect, funds, settlement, trustee
    tn, sh = funds.trahk(), settlement.shorts()
    kept += [
        {"dataset": L(lang, "Tracker Fund of Hong Kong: NAV, units outstanding, creation basket", "盈富基金：资产净值、已发行单位、申购篮子"), "provider": L(lang, "HKEXnews (manager's daily summary)", "披露易（基金经理每日概要）"),
         "first": tn.index.min(), "last": tn.index.max(), "days": int(len(tn)), "rows": int(len(tn) + len(trustee.basket())), "url": "https://www.hkexnews.hk", "modules": ["funds", "trustee"]},
        {"dataset": L(lang, "Aggregated reportable short positions", "淡仓申报汇总"), "provider": L(lang, "Securities and Futures Commission", "证监会"), "first": sh["date"].min(),
         "last": sh["date"].max(), "days": int(sh["date"].nunique()), "rows": int(len(sh)), "url": settlement.SFC_SHORT_URL, "modules": ["settlement"]},
    ]
    hkex = "https://www1.hkexnews.hk/listedco/listconews/sehk/"
    docs = []
    for build in (
        lambda: {"dataset": L(lang, "30 largest Hong Kong-domiciled ETFs: trustee from each Product Key Facts Statement, units in issue from the monthly return", "30 只最大的香港注册 ETF：受托人取自各自的产品资料概要，已发行单位取自月报表"),
                 "provider": L(lang, "HKEXnews", "披露易"), "as_of": str(trustee.etf_book()["aum_date"].iloc[0]), "url": "https://www.hkexnews.hk", "modules": ["trustee"]},
        lambda: {"dataset": L(lang, "ABF Hong Kong Bond Index Fund (2819): full holdings", "ABF 香港创富债券指数基金（2819）：全部持仓"), "provider": L(lang, "Fund manager's holdings file", "基金经理的持仓文件"),
                 "as_of": trustee.abf_holdings()[1].date().isoformat(), "url": trustee.ABF_URL, "modules": ["trustee"]},
        lambda: {"dataset": L(lang, "Tracker Fund of Hong Kong, Prospectus: fee schedule and cap (printed pp.40–41)", "盈富基金销售文件：费率表和上限（印刷页第 40–41 页）"),
                 "provider": L(lang, "HKEXnews", "披露易"), "as_of": "2026-04-17", "url": hkex + "2026/0417/2026041700318.pdf", "modules": ["funds", "trustee"]},
        lambda: {"dataset": L(lang, "Tracker Fund of Hong Kong, Annual Report 2025: trustee fee, note 7(e)", "盈富基金 2025 年年报：受托费，附注 7(e)"),
                 "provider": L(lang, "HKEXnews", "披露易"), "as_of": "2026-04-17", "url": hkex + "2026/0417/2026041700972.pdf", "modules": ["funds", "trustee"]},
        lambda: {"dataset": L(lang, "Tracker Fund of Hong Kong, Interim Report 2026: trustee fee", "盈富基金 2026 年中期报告：受托费"),
                 "provider": L(lang, "HKEXnews", "披露易"), "as_of": "2026-08-21", "url": hkex + "2026/0821/2026082100887.pdf", "modules": ["trustee"]},
        lambda: {"dataset": L(lang, "Tracker Fund of Hong Kong, notice to unitholders: fee basis from quarter-end to daily NAV (section 3)", "盈富基金致单位持有人通告：费用基准由季末改为每日资产净值（第 3 节）"),
                 "provider": L(lang, "HKEXnews", "披露易"), "as_of": "2025-09-15", "url": hkex + "2025/0915/2025091500355.pdf", "modules": ["funds", "trustee"]},
        lambda: {"dataset": L(lang, "Code on Unit Trusts and Mutual Funds: chapter 7 limits, 8.6, 10.2A–10.2B", "《单位信托及互惠基金守则》：第 7 章限额、8.6、10.2A–10.2B"), "provider": L(lang, "Securities and Futures Commission", "证监会"),
                 "as_of": L(lang, "November 2026 edition", "2026 年 11 月版"), "url": trustee.UT_CODE_URL, "modules": ["trustee"]},
        lambda: {"dataset": L(lang, "Hang Seng Family of Indexes methodology: 8% constituent cap", "恒生指数系列编算方法：成分股 8% 上限"), "provider": L(lang, "Hang Seng Indexes", "恒生指数公司"),
                 "as_of": L(lang, "v2.3, July 2023", "第 2.3 版，2023 年 7 月"), "url": "https://www.hsi.com.hk/static/uploads/contents/en/dl_centre/methodologies/IM_hsie.pdf", "modules": ["trustee"]},
        lambda: {"dataset": L(lang, "HKEX results announcements: Southbound portfolio value at each quarter end", "港交所业绩公告：各季末南向持股市值"), "provider": L(lang, "HKEX", "港交所"),
                 "as_of": max(x["date"] for x in connect.HKEX_PUBLISHED), "url": connect.HKEX_PUBLISHED[-1]["url"], "modules": ["connect"]},
        lambda: {"dataset": L(lang, "HKMA Research Memorandum 04/2026: overnight HIBOR regression (Table 3)", "金管局研究备忘录 04/2026：隔夜 HIBOR 回归（表 3）"), "provider": L(lang, "Hong Kong Monetary Authority", "香港金融管理局"),
                 "as_of": "2026-07-08", "url": "https://www.hkma.gov.hk/media/eng/publication-and-research/research/research-memorandums/2026/RM04.pdf", "modules": ["cash"]},
        lambda: {"dataset": L(lang, "CCASS statistics (monthly)", "CCASS 统计（月度）"), "provider": L(lang, "HKEX", "港交所"), "as_of": settlement.ccass_monthly()["month"].max().date().isoformat(),
                 "url": settlement.CCASS_STATS_URL, "modules": ["settlement"]},
        lambda: {"dataset": L(lang, "T+1 Information Paper, Appendices E and F", "T+1 资料文件附录 E 和 F"), "provider": L(lang, "HKEX", "港交所"), "as_of": "2026-10-16", "url": settlement.IP_URL, "modules": ["settlement"]},
        lambda: {"dataset": L(lang, "T+1 consultation conclusions: target of 2H 2028 (para. 24)", "T+1 咨询总结：目标 2028 年下半年（第 24 段）"), "provider": L(lang, "HKEX", "港交所"),
                 "as_of": L(lang, "October 2026", "2026 年 10 月"), "url": "https://www.hkex.com.hk/-/media/HKEX-Market/Services/Settlement-and-Depository/Accelerated-Settlement-for-the-Hong-Kong-Cash-Market-T1/T1ConsultationConclusion.pdf", "modules": ["settlement"]},
        lambda: {"dataset": L(lang, "T+1, the FX ecosystem and CLS (CLS cut-offs)", "T+1、外汇生态与 CLS（CLS 截止时间）"), "provider": "CLS Group", "as_of": L(lang, "Shaping FX 06, October 2024", "Shaping FX 06，2024 年 10 月"), "url": settlement.CLS_URL, "modules": ["settlement"]},
    ):
        try:
            docs.append(build())
        except Exception:  # noqa: BLE001 - a missing file hides one row, not the page
            pass
    if module:
        return clean({"lang": norm_lang(lang), "kept": [k for k in kept if module in k["modules"]], "documents": [x for x in docs if module in x["modules"]]})
    return clean({"lang": norm_lang(lang), "count": len(reg), "providers": by_provider, "kept": kept, "documents": docs,
                  "collector": collector.LOG[-10:]})


@router.get("/models/cards")
def model_cards(lang: str = "en", module: str | None = None, force: bool = False):
    return clean({"cards": modelcards.cards(lang, module, force)})


@router.get("/lab/scorecard")
def scorecard(lang: str = "en", force: bool = False, cached_only: bool = False, module: str | None = None):
    rows = experiments.scorecard(lang, force, only_cached=cached_only, module=module)
    return clean({"experiments": rows})


@router.get("/lab/experiment")
def experiment(id: str = Query(...), lang: str = "en", force: bool = False):
    return clean(experiments.run(id, lang, force))
