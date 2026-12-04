"""Overview: the market strip and the page summary assembled from the other modules."""
from __future__ import annotations

from fastapi import APIRouter

from ..core import store
from ..core.sources import hkma
from ..core.trace import clean

router = APIRouter(prefix="/api/overview")


def southbound_share_latest() -> float | None:
    """Southbound holdings as % of the market value of eligible stocks on the latest day (latest prices)."""
    sb = store.southbound()
    d = sb["date"].max()
    day = sb[sb["date"] == d].set_index("code")
    px = store.prices_on(d)
    iss = store.issued_estimates()
    codes = day.index.intersection(px.dropna().index).intersection(iss.index)
    if not len(codes):
        return None
    held = (day.loc[codes, "holding"] * px[codes]).sum()
    mcap = (iss[codes] * px[codes]).sum()
    return float(100 * held / mcap) if mcap else None


@router.get("/strip")
def strip(lang: str = "en"):
    ib = hkma.interbank_daily()
    last = ib.dropna(subset=["hibor_overnight"]).iloc[-1]
    return clean({"as_of": ib.dropna(subset=["hibor_overnight"]).index[-1], "hibor_on": last.get("hibor_overnight"),
                  "hibor_1m": last.get("hibor_fixing_1m"), "aggregate_balance": float(last.get("closing_balance")) * 1e6,
                  "southbound_share": southbound_share_latest()})


# ---------------------------------------------------------------- page summary
def _safe(fn, *a, **k):
    try:
        return fn(*a, **k)["data"]
    except Exception:  # noqa: BLE001  - one failing module must not take the overview down
        return None


def _pm(x: float, d: int = 1) -> str:
    return f"{x:+.{d}f}".replace("-", "−")


def _month(d, lang: str) -> str:
    import pandas as pd
    d = pd.Timestamp(d)
    return f"{d.year} 年 {d.month} 月" if lang == "zh" else f"{d:%B %Y}"


@router.get("/summary")
def summary(lang: str = "en"):
    from ..core.trace import L, Trace
    from . import cash, connect, custody, funds, settlement, trustee
    from .funds import day, money
    tr = Trace(lang)
    t = tr.t
    with tr.step(t("Collect", "汇总"), t("Headline figures from each page, computed by the same code the pages use.", "各页的核心数字，用和各页相同的代码计算。"), "compute") as st:
        fu, tb, fe, fc = _safe(funds.summary, lang=lang), _safe(trustee.summary, lang=lang), _safe(funds.fee, tiers=None, nav_bn=None, move=0.0, since=None, cap=funds.TRAHK_CAP, lang=lang), _safe(trustee.fee_check, lang=lang)
        li, cu, co = _safe(trustee.limits, groups=None, fund_definition=True, lang=lang), _safe(custody.summary, lang=lang), _safe(connect.summary, window=20, lang=lang)
        ca, se, t1 = _safe(cash.summary, lang=lang), _safe(settlement.summary, lang=lang), _safe(settlement.t1, weekday=1, season="winter", lang=lang)
        dp = _safe(custody.displacement_endpoint, lang=lang)
        st["facts"][t("pages", "页面")] = sum(x is not None for x in (fu, tb, fe, fc, li, cu, co, ca, se, t1, dp))
    cards, said = [], []

    # 1. the trustee fee on the largest ETF and how well it rebuilds from public NAV
    if fe and fc:
        a = fe["at"]
        rows = fc["rows"]
        tol = fc.get("tolerance", 2.0)
        hs = [r for r in rows if r["regime"] == "daily"]
        n_ok = sum(abs(r["error_pct"]) <= tol for r in rows)
        rep_en = ("reproduced" if n_ok == len(rows) else "partly reproduced" if n_ok > len(rows) / 2 else "not reproduced")
        rep_zh = ("复现" if n_ok == len(rows) else "部分复现" if n_ok > len(rows) / 2 else "未复现")
        worst = max(abs(r["error_pct"]) for r in hs) if hs else None
        binds = bool(a.get("binds"))
        cards.append({"page": "funds", "value": money(a["annual"], lang),
                      "label": L(lang, "a year in trustee fees on Hong Kong's largest ETF" + (", moving one for one with its NAV" if binds else ""),
                                 "香港最大 ETF 每年的受托费" + ("，与资产净值同比例变动" if binds else "")),
                      "text": L(lang, (f"The {a['cap']:.3f}% cap binds at today's size. " if binds else "") +
                                (f"Rebuilt from daily NAV, it is within {worst:.2f}% of the accounts in the {len(hs)} periods since the fee moved to daily NAV ({n_ok} of {len(rows)} periods within ±{tol:.0f}%: {rep_en})." if hs else
                                 f"Rebuilt from daily NAV, {n_ok} of {len(rows)} reported periods are within ±{tol:.0f}% of the accounts ({rep_en})."),
                                (f"在现有规模下 {a['cap']:.3f}% 的上限生效。" if binds else "") +
                                (f"用每日资产净值复算，改按每日资产净值计费后的 {len(hs)} 个报告期与账目相差在 {worst:.2f}% 以内（{len(rows)} 期中 {n_ok} 期在 ±{tol:.0f}% 以内：{rep_zh}）。" if hs else
                                 f"用每日资产净值复算，{len(rows)} 个报告期中有 {n_ok} 个与账目相差在 ±{tol:.0f}% 以内（{rep_zh}）。"))})
        said.append(L(lang, f"The trustee fee on Hong Kong's largest ETF is {money(a['annual'], lang)} a year" +
                      (f" and, with its {a['cap']:.3f}% cap binding, moves one for one with the fund's NAV" if binds else "") +
                      (f"; rebuilt from public daily NAV it comes within {worst:.2f}% of the accounts." if hs else "."),
                      f"香港最大 ETF 的受托费每年 {money(a['annual'], lang)}" + (f"，{a['cap']:.3f}% 的上限生效，费用与基金资产净值同比例变动" if binds else "") +
                      (f"；用公开的每日资产净值复算，与账目相差在 {worst:.2f}% 以内。" if hs else "。")))

    # 2. T+1 and the FX leg
    if t1:
        r = {(x["deadline"], x["zkey"]): x for x in t1["rows"]}
        hk_, sg_, ln_, ny_ = r.get(("fx", "hk")), r.get(("fx", "sg")), r.get(("fx", "ldn")), r.get(("fx", "ny"))
        if hk_ and ny_:
            far = max(x["t1"] for x in (ln_, ny_) if x)
            cards.append({"page": "settlement", "value": L(lang, f"{hk_['t2']:.1f} → {hk_['t1']:.1f} h", f"{hk_['t2']:.1f} → {hk_['t1']:.1f} 小时"),
                          "label": L(lang, "working hours a Hong Kong client has to get the FX leg into CLS after a trade: T+2 now, T+1 proposed",
                                     "香港客户交易后向 CLS 提交外汇指令的工作时间：现行 T+2，拟议 T+1"),
                          "text": L(lang, f"A client in London or New York keeps a full working day ({far:.0f} hours) under T+1; one in Singapore has the same {sg_['t1']:.1f} hours as Hong Kong." if sg_ else
                                    f"A client in London or New York keeps a full working day ({far:.0f} hours) under T+1.",
                                    f"T+1 下伦敦或纽约的客户仍有一整个工作日（{far:.0f} 小时）；新加坡客户和香港一样只有 {sg_['t1']:.1f} 小时。" if sg_ else
                                    f"T+1 下伦敦或纽约的客户仍有一整个工作日（{far:.0f} 小时）。")})
            said.append(L(lang, f"Under the proposed T+1 a client in Hong Kong{' or Singapore' if sg_ else ''} has {hk_['t1']:.1f} working hours after the trade to get the FX leg into CLS, against {far:.0f} in London or New York.",
                          f"在拟议的 T+1 下，香港{'或新加坡' if sg_ else ''}的客户交易后只有 {hk_['t1']:.1f} 个工作小时向 CLS 提交外汇指令，伦敦或纽约的客户有 {far:.0f} 小时。"))

    # 3. Southbound buying and the largest custody account
    if dp:
        g = {x["group"]: x for x in dp["rows"]}
        f = g.get("C00019")
        if f and f["hi"] < 0:
            cards.append({"page": "custody", "value": f"{f['beta']:.2f}".replace("-", "−"),
                          "label": L(lang, "points of a stock's issued shares the C00019 account gives up for each point Southbound investors add",
                                     "南向投资者每增持一只股票已发行股份的 1 个百分点，C00019 账户让出的百分点"),
                          "text": L(lang, f"95% interval {-f['hi']:.2f} to {-f['lo']:.2f} points given up, over {dp['stocks']} stocks and {dp['periods']} intervals between CCASS snapshots.",
                                    f"95% 区间为让出 {-f['hi']:.2f} 至 {-f['lo']:.2f} 个百分点；样本为 {dp['stocks']} 只股票、CCASS 快照之间的 {dp['periods']} 个期间。")})
            said.append(L(lang, f"And for each point of a stock's issued shares that Southbound investors add, the C00019 account, which holds the largest share of the biggest stocks, gives up about {-f['beta']:.2f} points.",
                          f"南向投资者每增持一只股票已发行股份的 1 个百分点，在大型股中持股占比最高的 C00019 账户平均让出约 {-f['beta']:.2f} 个百分点。"))

    # 4. the trustee book
    if tb:
        k = tb["kpis"]
        cards.append({"page": "trustee", "value": f"{k['lead_share']:.1f}%", "label": L(lang, "of the value of the 30 largest Hong Kong ETFs sits with one trustee", "最大 30 只香港 ETF 的市值中由同一受托人负责的比例"),
                      "text": L(lang, f"{k['lead_funds']} of the 30 name {k['lead']}; {k['largest']} alone is {k['largest_share']:.0f}% of that book.",
                                f"30 只中有 {k['lead_funds']} 只的受托人是 {k['lead']}；其中 {k['largest']} 一只就占 {k['largest_share']:.0f}%。")})

    # 5. investment limits: today first, the peak as context
    if li and li.get("equity"):
        now = max(r["weight"] for r in li["equity"]["rows"])
        above = li.get("above10") or []
        if above:
            top = max(above, key=lambda r: r[1])
            ctx_en = (f"It was above 10% on {len(above)} basket dates, peaking at {top[1]:.2f}% on {day(top[0], lang)}; "
                      f"UT Code 8.6(h) allows an index fund to hold more than 10% of a constituent that is more than 10% of the index, up to the index weight.")
            ctx_zh = (f"有 {len(above)} 个篮子日期超过 10%，最高为 {day(top[0], lang)}的 {top[1]:.2f}%；"
                      f"成分股占指数 10% 以上时，守则 8.6(h) 允许指数基金持有超过 10%，以指数权重为限。")
        else:
            ctx_en, ctx_zh = "No holding has been above 10% in the stored baskets.", "已保存的篮子里没有持仓超过 10%。"
        cards.append({"page": "trustee", "value": f"{now:.2f}%",
                      "label": L(lang, f"largest single holding in the Tracker Fund on {day(li['basket_date'], lang)}, against the 10% single-issuer limit",
                                 f"{day(li['basket_date'], lang)}盈富基金最大的单一持仓，单一发行人上限为 10%"),
                      "text": L(lang, ctx_en, ctx_zh)})

    # 6. the C00019 share of the largest stocks
    if cu:
        k = cu["kpis"]
        cards.append({"page": "custody", "value": f"{k['focus_share']:.1f}%", "label": L(lang, "of the 150 largest stocks' value sits in CCASS account C00019", "最大 150 只股票的市值在 CCASS 账户 C00019"),
                      "text": L(lang, f"Since {day(cu['base'], lang)}, on the {cu['stocks_common']} stocks tracked throughout, its value changed {_pm(k['focus_change_pct'], 1)}% against {_pm(k['market_change_pct'], 1)}% for those stocks; "
                                      f"which stocks it holds accounts for {_pm(k['gap_mix'], 1)} points, shares moving in or out for {_pm(k['gap_flows'], 1)}.",
                                f"自 {day(cu['base'], lang)}以来，按一直在跟踪名单里的 {cu['stocks_common']} 只股票计，该账户市值变化 {_pm(k['focus_change_pct'], 1)}%，这些股票整体 {_pm(k['market_change_pct'], 1)}%；"
                                f"所持股票的结构贡献 {_pm(k['gap_mix'], 1)} 个百分点，股份流入流出贡献 {_pm(k['gap_flows'], 1)} 个。")})

    # 7. Southbound share of the market
    if co:
        k = co["kpis"]
        cards.append({"page": "connect", "value": f"{k['share']:.1f}%", "label": L(lang, "of eligible market value held through Southbound Stock Connect", "港股通（南向）持股占合资格股票市值的比例"),
                      "text": L(lang, f"{money(k['value'], lang)} in all. Since {day(co['dates']['start'], lang)} the share moved {_pm(k['share_chg'], 2)} points at actual prices and {_pm(k['share_const_chg'], 2)} at constant prices, which count only shares changing hands.",
                                f"合计 {money(k['value'], lang)}。{day(co['dates']['start'], lang)}以来占比按实际价格变化 {_pm(k['share_chg'], 2)} 个百分点，按只反映股份易手的不变价格变化 {_pm(k['share_const_chg'], 2)} 个百分点。")})

    # 8. client cash
    if ca:
        k = ca["kpis"]
        cards.append({"page": "cash", "value": f"{k['usd_share']:.1f}%", "label": L(lang, "of Hong Kong customer deposits are in US dollars", "香港客户存款中美元的占比"),
                      "text": L(lang, f"Against {k['hkd_share']:.1f}% in Hong Kong dollars; US dollars first overtook in {_month(k['first_cross'], lang)}. Overnight HIBOR is {k['hibor_on']:.2f}%.",
                                f"港元占 {k['hkd_share']:.1f}%；美元在 {_month(k['first_cross'], lang)}首次超过港元。隔夜 HIBOR 为 {k['hibor_on']:.2f}%。")})

    # 9. the ETF market
    if fu:
        k = fu["kpis"]
        cards.append({"page": "funds", "value": money(k["etf_mcap"], lang), "label": L(lang, "in Hong Kong-listed ETFs and L&I products", "香港上市 ETF 及杠杆反向产品市值"),
                      "text": L(lang, f"Net flows were {money(k['etf_flow_ytd'], lang, signed=True)} this year to {day(k['quarter'], lang)}; the latest quarter alone was {money(k['etf_flow_q'], lang, signed=True)}.",
                                f"截至 {day(k['quarter'], lang)}，今年净流入 {money(k['etf_flow_ytd'], lang, signed=True)}；仅最近一季为 {money(k['etf_flow_q'], lang, signed=True)}。")})

    # 10. short positions against custodian holdings
    if se:
        k = se["kpis"]
        cards.append({"page": "settlement", "value": f"{k['ratio']:.1f}%", "label": L(lang, "reportable short positions as a share of custodian holdings in the largest stocks", "申报淡仓占大型股托管持股的比例"),
                      "text": L(lang, f"Reportable short positions total {money(k['short'], lang)}. CCASS settled {k['sday']:.2f}% of stock positions on the due day.",
                                f"申报淡仓合计 {money(k['short'], lang)}。CCASS 到期日交收率 {k['sday']:.2f}%。")})

    stmt = (" " if lang != "zh" else "").join(said) or L(lang, "Hong Kong's fund, custody and settlement business from public filings.", "用公开披露数据看香港的基金、托管和结算业务。")
    note = custody.NOTE_C00019["zh" if lang == "zh" else "en"]
    return tr.finish({"statement": stmt, "cards": cards, "note": note})
