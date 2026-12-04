"""Findings: what each analysis page found, a few lines each, for the block at the top of the page.

Every figure comes from the same functions the page itself calls, so the block and the page cannot disagree.
"""
from __future__ import annotations

from fastapi import APIRouter, Query

from ..core import experiments
from ..core.http import BadInput
from ..core.trace import L, clean, norm_lang
from .overview import _month, _pm, _safe

router = APIRouter(prefix="/api")
PAGES = ("funds", "trustee", "custody", "connect", "cash", "settlement")


def _item(title: str, text: str, kind: str, outcome: str | None = None, target: str | None = None, tab: str = "results") -> dict:
    """kind: test | replication | measurement | rule. outcome: the comparison's verdict for tests and replications."""
    return {"title": title, "text": text, "tag": {"kind": kind, "outcome": outcome}, "go": {"tab": tab, "id": target} if target else None}


def _exp_target(id_: str) -> str:
    return "exp-" + id_.replace(".", "-")


def _experiments(page: str, lang: str) -> dict:
    try:
        return {e["id"]: e for e in experiments.scorecard(lang, module=page) if e.get("status") == "ok"}
    except Exception:  # noqa: BLE001  - a failing comparison must not take the block down
        return {}


def _v(side: dict | None) -> float | None:
    return side.get("value") if side else None


# ---------------------------------------------------------------- funds and ETFs
def _funds(lang: str, ex: dict) -> list[dict]:
    from . import funds
    from .funds import day, money
    out = []
    fe = _safe(funds.fee, tiers=None, nav_bn=None, move=0.0, since=None, cap=funds.TRAHK_CAP, lang=lang)
    if fe:
        a = fe["at"]
        if a.get("binds"):
            out.append(_item(
                L(lang, f"The largest ETF's trustee fee is {money(a['annual'], lang)} a year and moves one for one with its NAV",
                  f"香港最大 ETF 的受托费每年 {money(a['annual'], lang)}，与资产净值同比例变动"),
                L(lang, f"The {a['cap']:.3f}% cap binds below {money(a['cross'], lang)} and the fund is {money(a['nav'], lang)}, so a 10% fall in NAV is a 10% fall in the fee.",
                  f"资产净值低于 {money(a['cross'], lang)}时 {a['cap']:.3f}% 的上限生效；基金现为 {money(a['nav'], lang)}，资产净值跌 10%，费用也跌 10%。"),
                "rule", target="fee"))
        else:
            out.append(_item(
                L(lang, f"The largest ETF's trustee fee is {money(a['annual'], lang)} a year", f"香港最大 ETF 的受托费每年 {money(a['annual'], lang)}"),
                L(lang, f"At {money(a['nav'], lang)} a 10% larger fund pays about {10 * a['elasticity']:.1f}% more.",
                  f"规模为 {money(a['nav'], lang)} 时，基金规模大 10%，费用约多 {10 * a['elasticity']:.1f}%。"),
                "rule", target="fee"))
        s = fe.get("split")
        if s:
            chg = s["aum1"] - s["aum0"]
            mostly_market = chg < 0 and s["market"] < 0 and abs(s["market"]) > abs(s["flows"])
            title = (L(lang, f"Market moves, not redemptions, account for most of the fund's fall since {day(s['from'], lang)}",
                       f"{day(s['from'], lang)}以来基金规模的下降主要来自市场变动，而不是赎回")
                     if mostly_market else
                     L(lang, f"Since {day(s['from'], lang)} the fund has moved {money(chg, lang, signed=True)}",
                       f"{day(s['from'], lang)}以来基金规模变化 {money(chg, lang, signed=True)}"))
            out.append(_item(title,
                L(lang, f"It went from {money(s['aum0'], lang)} to {money(s['aum1'], lang)}: {money(s['market'], lang, signed=True)} from market moves, "
                        f"{money(s['flows'], lang, signed=True)} from net creations and redemptions and {money(s['interaction'], lang, signed=True)} from the two together. "
                        f"The trustee fee accrued {money(fe['accrued_since'], lang)} over that time.",
                  f"规模从 {money(s['aum0'], lang)}变为 {money(s['aum1'], lang)}：市场变动 {money(s['market'], lang, signed=True)}，"
                  f"净申购赎回 {money(s['flows'], lang, signed=True)}，两者交互 {money(s['interaction'], lang, signed=True)}。同期受托费累计 {money(fe['accrued_since'], lang)}。"),
                "measurement", target="fee"))
    e = ex.get("funds.etf_flows")
    if e and _v(e.get("baseline")) is not None and _v(e.get("challenger")) is not None:
        b, c, v = _v(e["baseline"]), _v(e["challenger"]), e["verdict"]
        cut = next((x for x in e.get("cuts") or [] if abs(x["mae_sb"] - c) < 1e-9), None)
        title = {
            "improved": L(lang, "Southbound buying forecasts next week's ETF creations and redemptions better than assuming none",
                          "南向买卖预测下周 ETF 申购赎回，胜过假设无申赎"),
            "not_improved": L(lang, "Southbound buying does not forecast next week's ETF creations and redemptions better than assuming none",
                              "南向买卖预测下周 ETF 申购赎回，未胜过假设无申赎"),
        }.get(v, L(lang, "Southbound buying against assuming no ETF creations or redemptions next week: too close to call",
                   "南向买卖预测下周 ETF 申购赎回，与假设无申赎难分高下"))
        out.append(_item(title,
            L(lang, f"Mean error {c:.3f}% of units against {b:.3f}% for no change" +
                    (f", over {cut['weeks']} weeks in the {cut['etfs']} ETFs where Southbound investors held a median {cut['cut']:.0f}% of units or more." if cut else "."),
              f"平均误差为份额的 {c:.3f}%，假设不变为 {b:.3f}%" +
              (f"；样本为南向持有份额中位数达 {cut['cut']:.0f}% 的 {cut['etfs']} 只 ETF、{cut['weeks']} 周。" if cut else "。")),
            "test", v, target=_exp_target(e["id"]), tab="models"))
    fu = _safe(funds.summary, lang=lang)
    if fu:
        k = fu["kpis"]
        out.append(_item(
            L(lang, f"Hong Kong-listed ETFs and L&I products were worth {money(k['etf_mcap'], lang)} at {day(k['quarter'], lang)}",
              f"截至 {day(k['quarter'], lang)}，香港上市 ETF 及杠杆反向产品市值 {money(k['etf_mcap'], lang)}"),
            L(lang, f"Net flows were {money(k['etf_flow_ytd'], lang, signed=True)} over the year to date, {money(k['etf_flow_q'], lang, signed=True)} of it in the latest quarter.",
              f"今年以来净流入 {money(k['etf_flow_ytd'], lang, signed=True)}，其中最近一季 {money(k['etf_flow_q'], lang, signed=True)}。"),
            "measurement", target="market"))
    return out


# ---------------------------------------------------------------- trustee oversight
def _trustee(lang: str, ex: dict) -> list[dict]:
    from . import trustee
    from .funds import day, money
    out = []
    tb = _safe(trustee.summary, lang=lang)
    if tb:
        k = tb["kpis"]
        out.append(_item(
            L(lang, f"{k['lead_share']:.1f}% of the value of the 30 largest Hong Kong ETFs sits with one trustee",
              f"香港最大 30 只 ETF 的市值中，{k['lead_share']:.1f}% 由同一受托人负责"),
            L(lang, f"{k['lead_funds']} of the 30, {money(tb['total'], lang)} in all on {day(tb['as_of'], lang)}, name {k['lead']}. "
                    f"At constant units the 30 have since moved {_pm(k['move'])}%, the change in a fee charged on value before any creations or redemptions.",
              f"30 只中有 {k['lead_funds']} 只的受托人是 {k['lead']}；30 只在 {day(tb['as_of'], lang)}合计 {money(tb['total'], lang)}。"
              f"份额不变时，此后市值变化 {_pm(k['move'])}%，即按市值收费的费基在申购赎回之前的变化。"),
            "measurement", target="book"))
    fc = _safe(trustee.fee_check, lang=lang)
    if fc and fc.get("rows"):
        rows, tol = fc["rows"], fc.get("tolerance", 2.0)
        daily = [r for r in rows if r["regime"] == "daily"]
        n_ok = sum(abs(r["error_pct"]) <= tol for r in rows)
        miss = [r for r in rows if abs(r["error_pct"]) > tol]
        e = ex.get("trustee.fee_replication")
        outcome = e["verdict"] if e else ("improved" if n_ok == len(rows) else "inconclusive" if n_ok > len(rows) / 2 else "not_improved")
        if daily:
            worst = max(abs(r["error_pct"]) for r in daily)
            title = L(lang, f"Rebuilt from daily NAV, the trustee fee comes within {worst:.2f}% of the accounts since the fee moved to a daily basis",
                      f"用每日资产净值复算，改按每日计费后的受托费与账目相差在 {worst:.2f}% 以内")
        else:
            title = L(lang, f"Rebuilt from daily NAV, {n_ok} of {len(rows)} reported trustee fees are within ±{tol:.0f}% of the accounts",
                      f"用每日资产净值复算，{len(rows)} 个报告期中有 {n_ok} 个受托费与账目相差在 ±{tol:.0f}% 以内")
        text_en = f"{n_ok} of {len(rows)} reported periods are inside ±{tol:.0f}%."
        text_zh = f"{len(rows)} 个报告期中 {n_ok} 个在 ±{tol:.0f}% 以内。"
        if miss and all(r["regime"] == "quarter_end" for r in miss):
            text_en += f" The {'one' if len(miss) == 1 else 'ones'} outside ({', '.join(r['period'] for r in miss)}) {'is' if len(miss) == 1 else 'are all'} from before the fee moved to daily NAV."
            text_zh += f"超出的（{'、'.join(r['period_zh'] for r in miss)}）都在改按每日计费之前。"
        out.append(_item(title, L(lang, text_en, text_zh), "replication", outcome, target="fee-check"))
    li = _safe(trustee.limits, groups=None, fund_definition=True, lang=lang)
    if li and li.get("equity") and li["equity"].get("rows"):
        eq = li["equity"]
        now = max(r["weight"] for r in eq["rows"])
        hist = eq.get("history") or []
        above = li.get("above10") or []
        if now <= 10:
            title = L(lang, f"The Tracker Fund's largest holding is {now:.2f}% of the fund, {10 - now:.2f} points under the 10% single-issuer limit",
                      f"盈富基金最大单一持仓占基金 {now:.2f}%，距 10% 的单一发行人限额 {10 - now:.2f} 个百分点")
        else:
            title = L(lang, f"The Tracker Fund's largest holding is {now:.2f}% of the fund, above the 10% single-issuer limit",
                      f"盈富基金最大单一持仓占基金 {now:.2f}%，高于 10% 的单一发行人限额")
        if above and hist:
            top = max(above, key=lambda r: r[1])
            text = L(lang, f"It was above 10% on {len(above)} of {len(hist)} basket dates since {day(hist[0][0], lang)}, highest {top[1]:.2f}% on {day(top[0], lang)}. "
                           "UT Code 8.6(h) allows that for an index fund, up to the constituent's index weight.",
                     f"自 {day(hist[0][0], lang)}以来的 {len(hist)} 个篮子日期中有 {len(above)} 个超过 10%，最高为 {day(top[0], lang)}的 {top[1]:.2f}%；"
                     "守则 8.6(h) 容许指数基金在成分股的指数权重以内超过 10%。")
        else:
            text = L(lang, f"No holding was above 10% on any of the {len(hist)} stored basket dates.", f"已保存的 {len(hist)} 个篮子日期中没有持仓超过 10%。")
        out.append(_item(title, text, "rule", target="limits"))
    nv = _safe(trustee.nav_error, lang=lang)
    if nv and nv.get("threshold"):
        err = nv["inputs"]["error_pct"]
        out.append(_item(
            L(lang, f"At a {err:.1f}% pricing error, an investor is owed compensation once they have dealt more than HK${nv['threshold']:,.0f} in total",
              f"定价误差为 {err:.1f}% 时，投资者合计交易超过 {nv['threshold']:,.0f} 港元即须获补偿"),
            L(lang, "The fund is compensated in full and the trustee and the SFC must be told at once (UT Code 10.2A, 10.2B). "
                    "Below 0.5%, unless errors add up to 0.5%, 10.2B does not apply.",
              "基金全额获补偿，并须即时通知受托人和证监会（守则 10.2A、10.2B）。误差低于 0.5% 时，除非与其他误差合计达 0.5%，10.2B 不适用。"),
            "rule", target="nav-error"))
    return out


# ---------------------------------------------------------------- custody
def _custody(lang: str, ex: dict) -> list[dict]:
    from . import custody
    from .funds import day, money
    out = []
    cu = _safe(custody.summary, lang=lang)
    if cu:
        k = cu["kpis"]
        lg = [x for x in (cu.get("league") or []) if x.get("pid") != "C00019"]
        nxt = lg[0]["share"] if lg else None
        out.append(_item(
            L(lang, f"The C00019 account holds {money(k['focus_value'], lang)} of the {cu['stocks']} largest stocks, {k['focus_share']:.1f}% of their value",
              f"C00019 账户持有最大 {cu['stocks']} 只股票中的 {money(k['focus_value'], lang)}，占其市值 {k['focus_share']:.1f}%"),
            L(lang, f"On {day(cu['date'], lang)} it is the largest single participant in these stocks" + (f"; the next largest holds {nxt:.1f}%." if nxt is not None else "."),
              f"{day(cu['date'], lang)}，它是这些股票中持股最多的单一参与者" + (f"；第二大参与者占 {nxt:.1f}%。" if nxt is not None else "。")),
            "measurement", target="share"))
        f, m = k["focus_change_pct"], k["market_change_pct"]
        gap = f - m
        drags = [d["name"] for d in (cu.get("drags") or []) if d.get("contrib", 0) < 0][:3]
        if f < 0 and m < 0:
            title = L(lang, f"Since {day(cu['base'], lang)} the account's holdings fell {-f:.1f}%, against {-m:.1f}% for the same stocks",
                      f"{day(cu['base'], lang)}以来该账户持股市值下跌 {-f:.1f}%，同一批股票下跌 {-m:.1f}%")
        else:
            title = L(lang, f"Since {day(cu['base'], lang)} the account's holdings changed {_pm(f)}%, against {_pm(m)}% for the same stocks",
                      f"{day(cu['base'], lang)}以来该账户持股市值变化 {_pm(f)}%，同一批股票 {_pm(m)}%")
        out.append(_item(title,
            L(lang, f"On the {cu['stocks_common']} stocks tracked on both dates. Of the {_pm(gap)}-point gap, {_pm(k['gap_mix'])} points come from the mix of stocks it holds "
                    f"and {_pm(k['gap_flows'])} from shares moving in or out" + (f"; {', '.join(drags[:-1])} and {drags[-1]} weighed most." if len(drags) > 1 else "."),
              f"按两个日期都在名单里的 {cu['stocks_common']} 只股票计。{_pm(gap)} 个百分点的差距中，持仓结构贡献 {_pm(k['gap_mix'])}，"
              f"股份流入流出贡献 {_pm(k['gap_flows'])}" + (f"；拖累最大的是 {'、'.join(drags)}。" if drags else "。")),
            "measurement", target="decomposition"))
    dp = _safe(custody.displacement_endpoint, lang=lang)
    if dp:
        g = {x["group"]: x for x in dp["rows"]}.get("C00019")
        if g:
            out.append(_item(
                L(lang, f"For each point of a stock's shares that Southbound investors add, C00019 gives up about {-g['beta']:.2f} points",
                  f"南向投资者每增持一只股票已发行股份的 1 个百分点，C00019 平均让出约 {-g['beta']:.2f} 个百分点"),
                L(lang, f"95% interval {-g['hi']:.2f} to {-g['lo']:.2f} points, estimated across {dp['stocks']} stocks and {dp['periods']} intervals between CCASS snapshots.",
                  f"95% 区间为 {-g['hi']:.2f} 至 {-g['lo']:.2f} 个百分点；按 {dp['stocks']} 只股票、CCASS 快照之间的 {dp['periods']} 个期间估计。"),
                "measurement", target="displacement"))
    e = ex.get("custody.share_forecast")
    if e and _v(e.get("baseline")) is not None and _v(e.get("challenger")) is not None:
        b, c, v = _v(e["baseline"]), _v(e["challenger"]), e["verdict"]
        per = e.get("periods") or []
        won = sum(p["mae_model"] < p["mae_naive"] for p in per)
        imp = e.get("improvement_pct") or 0.0
        title = {
            "improved": L(lang, f"Forecasting C00019's share of each stock from that pattern beats assuming no change, by {imp:.1f}%",
                          f"用这一关系预测 C00019 在每只股票的持股比例，胜过假设不变，误差低 {imp:.1f}%"),
            "not_improved": L(lang, "Forecasting C00019's share of each stock from that pattern does not beat assuming no change",
                              "用这一关系预测 C00019 在每只股票的持股比例，未胜过假设不变"),
        }.get(v, L(lang, "Forecasting C00019's share of each stock from that pattern: too close to call against no change",
                   "用这一关系预测 C00019 在每只股票的持股比例，与假设不变难分高下"))
        out.append(_item(title,
            L(lang, f"Mean error {c:.3f} against {b:.3f} points of issued shares" + (f", lower in {won} of {len(per)} periods." if per else "."),
              f"平均误差 {c:.3f} 对 {b:.3f} 个百分点" + (f"，{len(per)} 期中 {won} 期更低。" if per else "。")),
            "test", v, target=_exp_target(e["id"]), tab="models"))
    return out


# ---------------------------------------------------------------- Stock Connect
def _connect(lang: str, ex: dict) -> list[dict]:
    from . import connect
    from .funds import day, money
    out = []
    co = _safe(connect.summary, window=20, lang=lang)
    if co:
        k = co["kpis"]
        out.append(_item(
            L(lang, f"Southbound investors hold {money(k['value'], lang)}, {k['share']:.1f}% of the market value of the stocks they can buy",
              f"南向投资者持有 {money(k['value'], lang)}，占可买入股票市值的 {k['share']:.1f}%"),
            L(lang, f"Since {day(co['dates']['start'], lang)} the share moved {_pm(k['share_chg'], 2)} points at actual prices and {_pm(k['share_const_chg'], 2)} at constant prices, which count only shares changing hands.",
              f"{day(co['dates']['start'], lang)}以来占比按实际价格变化 {_pm(k['share_chg'], 2)} 个百分点，按只反映股份易手的不变价格变化 {_pm(k['share_const_chg'], 2)} 个百分点。"),
            "measurement", target="share"))
    e = ex.get("connect.replication")
    if e and e.get("rows"):
        rows = e["rows"]
        worst = max(abs(r["error_pct"]) for r in rows)
        out.append(_item(
            L(lang, f"HKEX's published Southbound portfolio value is rebuilt from daily holdings within {worst:.2f}%",
              f"由每日持股复算港交所公布的南向组合市值，误差在 {worst:.2f}% 以内"),
            L(lang, f"At {len(rows)} quarter-ends from {day(rows[0]['date'], lang)} to {day(rows[-1]['date'], lang)}, against a ±1% tolerance.",
              f"{day(rows[0]['date'], lang)}至 {day(rows[-1]['date'], lang)}的 {len(rows)} 个季末，容忍度 ±1%。"),
            "replication", e["verdict"], target="replication"))
    e = ex.get("connect.persistence")
    if e and _v(e.get("baseline")) is not None and _v(e.get("challenger")) is not None:
        b, c, v = _v(e["baseline"]), _v(e["challenger"]), e["verdict"]
        per = e.get("periods") or []
        won = sum(p["mae_persist"] < p["mae_zero"] for p in per)
        title = {
            "improved": L(lang, "A stock's own Southbound trend forecasts its Southbound share a month ahead better than assuming no change",
                          "用个股自身的南向趋势预测下月持股比例，胜过假设不变"),
            "not_improved": L(lang, "A stock's own Southbound trend does not forecast its Southbound share a month ahead better than assuming no change",
                              "用个股自身的南向趋势预测下月持股比例，未胜过假设不变"),
        }.get(v, L(lang, "A stock's own Southbound trend against assuming no change, a month ahead: too close to call",
                   "用个股自身的南向趋势预测下月持股比例，与假设不变难分高下"))
        out.append(_item(title,
            L(lang, f"Mean error {c:.4f} against {b:.4f} points of issued shares" + (f", lower in {won} of {len(per)} periods." if per else "."),
              f"平均误差 {c:.4f} 对 {b:.4f} 个百分点" + (f"，{len(per)} 期中 {won} 期更低。" if per else "。")),
            "test", v, target=_exp_target(e["id"]), tab="models"))
    return out


# ---------------------------------------------------------------- client cash and rates
def _cash(lang: str, ex: dict) -> list[dict]:
    from . import cash
    out = []
    e = ex.get("cash.hibor_forecast")
    if e and _v(e.get("baseline")) is not None and _v(e.get("challenger")) is not None:
        b, c, v = _v(e["baseline"]), _v(e["challenger"]), e["verdict"]
        title = {
            "improved": L(lang, f"Tomorrow's overnight HIBOR change: the calendar and liquidity model beats assuming no change, {c:.2f} against {b:.2f} bp",
                          f"预测次日隔夜 HIBOR 变化：日历加流动性模型胜过假设不变，{c:.2f} 对 {b:.2f} 个基点"),
            "not_improved": L(lang, f"Tomorrow's overnight HIBOR change: the calendar and liquidity model does not beat assuming no change, {c:.2f} against {b:.2f} bp",
                              f"预测次日隔夜 HIBOR 变化：日历加流动性模型未胜过假设不变，{c:.2f} 对 {b:.2f} 个基点"),
        }.get(v, L(lang, f"Tomorrow's overnight HIBOR change: the calendar and liquidity model against no change is too close to call, {c:.2f} against {b:.2f} bp",
                   f"预测次日隔夜 HIBOR 变化：日历加流动性模型与假设不变难分高下，{c:.2f} 对 {b:.2f} 个基点"))
        parts_en, parts_zh = [], []
        w = e.get("windows") or []
        n = sum(x["n"] for x in w)
        if n:
            tm = sum(x["pinball_full"] * x["n"] for x in w) / n
            tz = sum(x["pinball_zero"] * x["n"] for x in w) / n
            if tm < tz:
                parts_en.append(f"It also does better in the upper tail ({tm:.2f} against {tz:.2f})")
                parts_zh.append(f"上尾（97.5% 分位损失）也更好，{tm:.2f} 对 {tz:.2f}")
            else:
                parts_en.append(f"Not in the upper tail ({tm:.2f} against {tz:.2f})")
                parts_zh.append(f"上尾（97.5% 分位损失）没有胜过，{tm:.2f} 对 {tz:.2f}")
        hits, days = e.get("spike_hits") or {}, e.get("spike_days")
        if days and "10" in hits:
            parts_en.append(f"on the {days} days HIBOR rose 25 bp or more, it had forecast a rise of at least 10 bp on {100 * hits['10']:.0f}% of them")
            parts_zh.append(f"在 HIBOR 单日上升 25 个基点以上的 {days} 天中，事先预测上升至少 10 个基点的占 {100 * hits['10']:.0f}%")
        out.append(_item(title, L(lang, ", and ".join(parts_en) + "." if parts_en else "", "；".join(parts_zh) + "。" if parts_zh else ""),
                         "test", v, target=_exp_target(e["id"]), tab="models"))
    e = ex.get("cash.hibor_replication")
    if e and e.get("coefficients"):
        co = e["coefficients"]
        k = sum(bool(x.get("covered")) for x in co)
        lab = {"YE": ("year-end", "年末"), "QE": ("quarter-end", "季末"), "ME": ("month-end", "月末")}
        cal = [x for x in co if x.get("term") in lab]
        en = "; ".join(f"{lab[x['term']][0]} {_pm(x['estimate'])} bp against {_pm(x['published'])} published" for x in cal)
        out.append(_item(
            L(lang, f"The published period-end and liquidity effects on overnight HIBOR are reproduced: {k} of {len(co)} inside the 95% interval",
              f"已公布的期末和流动性对隔夜 HIBOR 的影响得到复现：{len(co)} 个系数中 {k} 个落在 95% 区间内"),
            L(lang, (en[:1].upper() + en[1:] + ".") if en else "",
              ("；".join(f"{lab[x['term']][1]} {_pm(x['estimate'])} 个基点，已公布 {_pm(x['published'])}" for x in cal) + "。") if cal else ""),
            "replication", e["verdict"], target=_exp_target(e["id"]), tab="models"))
    e = ex.get("cash.passthrough")
    if e and _v(e.get("baseline")) is not None and _v(e.get("challenger")) is not None:
        b, c, v = _v(e["baseline"]), _v(e["challenger"]), e["verdict"]
        title = {
            "improved": L(lang, "Hong Kong dollar deposit cost through the rate cycle: lagged adjustment beats a static pass-through",
                          "港元存款成本在利率周期中的变化：滞后调整胜过静态传导"),
            "not_improved": L(lang, "Hong Kong dollar deposit cost through the rate cycle: lagged adjustment does not beat a static pass-through",
                              "港元存款成本在利率周期中的变化：滞后调整未胜过静态传导"),
        }.get(v, L(lang, "Hong Kong dollar deposit cost through the rate cycle: lagged adjustment against a static pass-through is too close to call",
                   "港元存款成本在利率周期中的变化：滞后调整与静态传导难分高下"))
        text_en = f"Forecast error {c:.1f} bp against {b:.1f} bp" + (f" for a static beta of {e['beta_static']:.2f}" if e.get("beta_static") is not None else "")
        text_zh = f"预测误差 {c:.1f} 对 {b:.1f} 个基点" + (f"（静态 beta 为 {e['beta_static']:.2f}）" if e.get("beta_static") is not None else "")
        if e.get("long_run") is not None:
            text_en += f"; in the lagged model {e['long_run']:.2f} of a HIBOR move reaches the deposit cost in the long run."
            text_zh += f"；滞后模型中 HIBOR 变动长期有 {e['long_run']:.2f} 传到存款成本。"
        else:
            text_en += "."
            text_zh += "。"
        out.append(_item(title, L(lang, text_en, text_zh), "test", v, target=_exp_target(e["id"]), tab="models"))
    ca = _safe(cash.summary, lang=lang)
    if ca:
        k = ca["kpis"]
        gap = k.get("gap_ytd")
        extra_en = (f" Overnight HIBOR has averaged {abs(gap):.0f} bp {'below' if gap < 0 else 'above'} US overnight rates this year." if gap is not None else "")
        extra_zh = (f"今年隔夜 HIBOR 平均比美国隔夜利率{'低' if gap < 0 else '高'} {abs(gap):.0f} 个基点。" if gap is not None else "")
        out.append(_item(
            L(lang, f"US dollars are {k['usd_share']:.1f}% of Hong Kong customer deposits, Hong Kong dollars {k['hkd_share']:.1f}%",
              f"香港客户存款中美元占 {k['usd_share']:.1f}%，港元占 {k['hkd_share']:.1f}%"),
            L(lang, f"In {_month(k['dep_month'], lang)}; US dollars first overtook in {_month(k['first_cross'], lang)}." + extra_en,
              f"{_month(k['dep_month'], lang)}数据；美元在 {_month(k['first_cross'], lang)}首次超过港元。" + extra_zh),
            "measurement", target="deposits"))
    return out


# ---------------------------------------------------------------- settlement and lending
def _settlement(lang: str, ex: dict) -> list[dict]:
    from . import settlement
    from .funds import day, money
    out = []
    t1 = _safe(settlement.t1, weekday=1, season="winter", lang=lang)
    if t1:
        r = {(x["deadline"], x["zkey"]): x for x in t1["rows"]}
        hk, sg, ln, ny = r.get(("fx", "hk")), r.get(("fx", "sg")), r.get(("fx", "ldn")), r.get(("fx", "ny"))
        if hk:
            far = [x for x in (ln, ny) if x]
            text_en, text_zh = [], []
            if sg and abs(sg["t1"] - hk["t1"]) < 0.05:
                text_en.append(f"A client in Singapore has the same {sg['t1']:.1f} hours")
                text_zh.append(f"新加坡客户同样只有 {sg['t1']:.1f} 小时")
            if far:
                f = max(far, key=lambda x: x["t1"])
                text_en.append(f"one in London or New York keeps a full working day ({f['t1']:.1f} hours, from {f['t2']:.1f})")
                text_zh.append(f"伦敦或纽约的客户仍有一整个工作日（{f['t1']:.1f} 小时，现行 {f['t2']:.1f}）")
            out.append(_item(
                L(lang, f"Under T+1 a client in Hong Kong has {hk['t1']:.1f} working hours after the trade to get FX into CLS, down from {hk['t2']:.1f}",
                  f"T+1 下，香港客户交易后只有 {hk['t1']:.1f} 个工作小时向 CLS 提交外汇指令，现行为 {hk['t2']:.1f} 小时"),
                L(lang, ("; ".join(text_en) + ".") if text_en else "", ("；".join(text_zh) + "。") if text_zh else ""),
                "measurement", target="t1"))
        cuts = {round(x["cut"], 1) for x in t1["rows"] if x.get("cut") is not None}
        st = r.get(("stock", "hk"))
        if len(cuts) == 1 and st:
            cut = cuts.pop()
            out.append(_item(
                L(lang, f"Every deadline before settlement loses {cut:.1f} working hours, wherever the client is",
                  f"结算前的每个截止时间都少 {cut:.1f} 个工作小时，客户在哪里都一样"),
                L(lang, f"Stock has to be in place for the last CNS batch run at 15:45: {st['t1']:.1f} working hours in Hong Kong, from {st['t2']:.1f}.",
                  f"股票须在 15:45 最后一次 CNS 批量交收前到位：香港客户有 {st['t1']:.1f} 个工作小时，现行 {st['t2']:.1f}。"),
                "measurement", target="t1"))
    se = _safe(settlement.summary, lang=lang)
    if se:
        k = se["kpis"]
        out.append(_item(
            L(lang, f"Reportable short positions equal {k['ratio']:.1f}% of what custodian participants hold in the 150 largest stocks",
              f"申报淡仓相当于托管参与者在最大 150 只股票中持股市值的 {k['ratio']:.1f}%"),
            L(lang, f"{money(k['short'], lang)} on {day(k['short_date'], lang)}, {_pm(k['short_yoy'], 0)}% on a year earlier. Custodian holdings are the pool agency lenders lend from.",
              f"{day(k['short_date'], lang)}为 {money(k['short'], lang)}，比一年前 {_pm(k['short_yoy'], 0)}%。托管持股是代理借券的出借来源。"),
            "measurement", target="lending"))
    return out


BUILD = {"funds": _funds, "trustee": _trustee, "custody": _custody, "connect": _connect, "cash": _cash, "settlement": _settlement}


@router.get("/findings")
def findings(page: str = Query(...), lang: str = "en"):
    if page not in BUILD:
        raise BadInput(f"Unknown page: {page}")
    lang = norm_lang(lang)
    ex = _experiments(page, lang) if page in ("funds", "trustee", "custody", "connect", "cash") else {}
    items = [i for i in BUILD[page](lang, ex) if i["title"]]
    note = None
    if page == "custody":
        from .custody import NOTE_C00019
        note = NOTE_C00019[lang if lang in NOTE_C00019 else "en"]
    return clean({"page": page, "items": items, "note": note})
