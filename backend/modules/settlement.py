"""Settlement and lending: the move of the Hong Kong cash market to T+1, CCASS settlement statistics, and short positions
against the shares custodians hold.

  t1        E9: working hours a client in each time zone has between the Hong Kong close and each settlement deadline,
            under the current T+2 schedule and the T+1 schedule in HKEX's Information Paper (16 Oct 2026)
  ccass     HKEX monthly CCASS statistics: settlement efficiency, settlement instructions, CNS netting
  lending   SFC weekly aggregated reportable short positions against custodian participants' CCASS holdings
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from fastapi import APIRouter, Query

from ..core import cache, experiments, store
from ..core.modelcards import model_card
from ..core.paths import SEED
from ..core.trace import L, Trace
from .funds import day, money

router = APIRouter(prefix="/api/settlement")
VERSION = "v4"

HKT = ZoneInfo("Asia/Hong_Kong")
CET = ZoneInfo("Europe/Berlin")
ZONES = [("hk", "Hong Kong", "香港", "Asia/Hong_Kong"), ("sg", "Singapore", "新加坡", "Asia/Singapore"), ("ldn", "London", "伦敦", "Europe/London"),
         ("fra", "Frankfurt", "法兰克福", "Europe/Berlin"), ("ny", "New York", "纽约", "America/New_York")]
# Reference weeks (Mondays): one in European and US winter time, one in summer time
REF = {"winter": date(2027, 1, 11), "summer": date(2027, 7, 12)}
CLOSE = (16, 10)          # end of the closing auction, HKT
DEADLINES = [
    ("fx", "Currency into CLS for payment-versus-payment on S", "外汇在结算日以 CLS 同步交收的指令截止", None),
    ("stock", "Stock in place for the last CNS batch run (15:45 HKT on S)", "股票须在结算日最后一轮 CNS 批量交收（香港时间 15:45）前到位", (15, 45)),
    ("money", "HKD and USD CHATS payment cut-off (18:00 HKT on S)", "港元及美元 CHATS 付款截止（结算日香港时间 18:00）", (18, 0)),
]
WORK = (9, 18)            # local working day
IP_URL = "https://www.hkex.com.hk/-/media/HKEX-Market/Services/Settlement-and-Depository/Accelerated-Settlement-for-the-Hong-Kong-Cash-Market-T1/T1-Information-Paper.pdf"
CLS_URL = "https://cls-group.com/media/ipencxv4/shapingfx06_part1_tplus1-the-fx-ecosystem-and-cls-what-difference-a-day-makes.pdf"
SFC_SHORT_URL = "https://www.sfc.hk/en/Regulatory-functions/Market/Short-position-reporting/Aggregated-reportable-short-positions-of-specified-shares"
CCASS_STATS_URL = "https://www.hkex.com.hk/Services/Settlement-and-Depository/Securities-Settlement/CCASS-Statistics"


# ---------------------------------------------------------------- E9: T+1 working hours by time zone
def add_bd(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def working_hours(start: datetime, end: datetime, tz: ZoneInfo) -> float:
    """Hours inside the local working day (09:00-18:00, Monday to Friday) between two instants."""
    if end <= start:
        return 0.0
    s, e = start.astimezone(tz), end.astimezone(tz)
    total = 0.0
    d = s.date()
    while d <= e.date():
        if d.weekday() < 5:
            a = datetime(d.year, d.month, d.day, WORK[0], 0, tzinfo=tz)
            b = datetime(d.year, d.month, d.day, WORK[1], 0, tzinfo=tz)
            lo, hi = max(a, s), min(b, e)
            if hi > lo:
                total += (hi - lo).total_seconds() / 3600
        d += timedelta(days=1)
    return total


# Chinese names of the HKEX timetable events shown on the page (the paper's English wording is kept in the seed file)
EVENT_ZH = {
    '1st Provisional Clearing Statement (exchange trades)': '第一份临时结算表（交易所交易）',
    '2nd Provisional Clearing Statement (exchange trades + clearing agency transactions)': '第二份临时结算表（交易所交易及结算机构交易）',
    'Buy-in exemption request via Client Connect (deadline)': '经 Client Connect 申请豁免补购（截止）',
    'CHATS Payment Instructions (CPI) generation for SI (RDP), ISI (RDP), subscription monies': '生成 CHATS 付款指示（CPI）：交收指示（RDP）、投资者交收指示（RDP）、认购款项',
    'CNS Delivery Instruction input (real-time delivery between runs)': '输入持续净额交收的交付指示（两次批量交收之间实时交付）',
    'CNS batch-settlement-runs (securities, partial delivery allowed)': '持续净额交收的批量交收（证券，可部分交付）',
    'Close of clearing, settlement, depository services; final CNS batch-settlement-run': '结算、交收及存管服务结束；最后一次持续净额交收批量交收',
    'Close of realtime DVP (RDP) settlement services': '实时货银对付（RDP）交收服务结束',
    'Day-end cut-off for CCASS-related CHATS payment in HKD and USD': '中央结算系统相关港元及美元 CHATS 付款的日终截止',
    'Day-end cut-off for CCASS-related CHATS payment in RMB': '中央结算系统相关人民币 CHATS 付款的日终截止',
    'Day-end marks and margin payment deadline': '日终按市价差额及保证金缴付截止',
    'Default fee debited for failed CNS short position': '持续净额交收未交付空头扣收违约费',
    'Evening interbank bulk settlement run: designated bank payment confirmation window / deadline': '傍晚银行同业批量交收：指定银行确认付款的时段及截止',
    'Final Clearing Statement (FCS)': '最终结算表（FCS）',
    'Form SD-1 submission (T+1 regime: T+2 retained subject to approval)': '提交 SD-1 表格（T+1 下待批准后仍为 T+2）',
    'Generation of DDIs/DCIs/EPIs for same-day settlement (CNS money; IT and SI/ISI DVP)': '生成当日交收的直接记账、直接存款及电子付款指示（持续净额交收款项；结算机构交易、交收指示及投资者交收指示的货银对付）',
    'HKSCC buy-in of failed CNS short position': '香港结算对持续净额交收未交付空头进行补购',
    'Marks/margin estimation reports (RMAMR01/RMAMR03)': '按市价差额及保证金估算报告（RMAMR01/RMAMR03）',
    'Morning interbank bulk settlement run: deadline for designated banks to confirm good funds of DDI/DCI/EPI': '上午银行同业批量交收：指定银行确认直接记账、直接存款及电子付款指示资金到位的截止',
    'Northbound (China Connect) money: CPIs generated; payment deadline (unchanged under T+1)': '北向（中华通）款项：生成 CHATS 付款指示；付款截止（T+1 下不变）',
    'Posting/Collateralisation Result Report CCMPY02 (daily risk payment obligation)': '过账及抵押结果报告 CCMPY02（每日风险款项责任）',
    'Preliminary / interim cut-off for CCASS-related CHATS payment': '中央结算系统相关 CHATS 付款的初步及中段截止',
    'Settled Position Report of current day available': '当日已交收持仓报告可供查阅',
    'Southbound Stock Connect settlement (follows HK market: CNS T+2)': '港股通南向交收（跟随香港市场：持续净额交收 T+2）',
    'Southbound Stock Connect settlement migrates to T+1 (home market principle)': '港股通南向交收改为 T+1（本地市场原则）',
    'Stamp duty exemption submission (SD-4, SD-6, DCMM activity form)': '提交印花税豁免申请（SD-4、SD-6、指定庄家活动表格）',
    'Stamp duty payment deadline (T+1 regime: T+2 retained subject to approval)': '印花税缴付截止（T+1 下待批准后仍为 T+2）',
    'Stock options exercise/assignment records generated after SEOCH input cut-off': '期权结算所输入截止后生成股票期权行使及分配记录',
    'TSF Confirmation Report': 'TSF 确认报告',
    'Trade amendment submission window': '交易修改提交时段',
    'Trade amendment submission window (cut-off 17:00; no T+1 window)': '交易修改提交时段（17:00 截止；T+1 下没有此时段）',
    'Trade amendment submission window (manual, via email per CP Appendix F)': '交易修改提交时段（人工，按咨询文件附录 F 以电邮提交）',
    'Trading: closing auction session (random close)': '交易：收市竞价交易时段（随机收市）',
    'Trading: continuous session (morning / extended morning / afternoon)': '交易：持续交易时段（早市、延长早市、午市）',
    'Trading: pre-opening session': '交易：开市前时段',
}


def windows(weekday: int = 1, season: str = "winter") -> dict:
    t = REF[season] + timedelta(days=weekday)
    start = datetime(t.year, t.month, t.day, *CLOSE, tzinfo=HKT)
    out = []
    for regime, k in (("T+2", 2), ("T+1", 1)):
        s = add_bd(t, k)
        for key, en, zh, hm in DEADLINES:
            dl = datetime(s.year, s.month, s.day, 0, 0, tzinfo=CET) if key == "fx" else datetime(s.year, s.month, s.day, *hm, tzinfo=HKT)
            for zk, zen, zzh, tzn in ZONES:
                tz = ZoneInfo(tzn)
                out.append({"regime": regime, "deadline": key, "zone": zk, "zone_en": zen, "zone_zh": zzh, "hours": working_hours(start, dl, tz),
                            "local_deadline": dl.astimezone(tz).strftime("%a %H:%M"), "local_start": start.astimezone(tz).strftime("%a %H:%M"),
                            "hkt_deadline": dl.astimezone(HKT).strftime("%a %H:%M"), "settle": s.isoformat()})
    return {"trade": t.isoformat(), "start_hkt": start.strftime("%a %H:%M"), "rows": out}


@router.get("/t1")
def t1(weekday: int = Query(1, ge=0, le=4), season: str = Query("winter"), lang: str = "en"):
    tr = Trace(lang)
    t = tr.t
    season = season if season in REF else "winter"
    with tr.step(t("Schedules", "时间表"), t("CCASS and money-settlement times from HKEX's Information Paper (16 Oct 2026); CLS's midnight CET cut-off for next-day instructions.",
                                             "CCASS 和资金交收时间取自港交所资料文件（2026 年 10 月 16 日）；CLS 次日交收指令的截止为欧洲中部时间午夜。"), "data") as st:
        tt = pd.read_csv(SEED / "t1_timetable.csv")
        st["facts"][t("rows", "条目")] = len(tt)
    with tr.step(t("Count working hours", "计算工作小时"), t("From the end of the closing auction on trade day T to each deadline on settlement day S, hours inside each city's 09:00-18:00 working day.",
                                                            "从交易日 T 收市竞价结束到结算日 S 的各个截止时间，计算落在各城市 09:00–18:00 工作时间内的小时数。"), "compute") as st:
        w = windows(weekday, season)
        df = pd.DataFrame(w["rows"])
        st["facts"][t("trade day", "交易日")] = w["trade"]
    piv = df.pivot_table(index=["deadline", "zone"], columns="regime", values="hours").reset_index()
    piv["cut"] = piv["T+2"] - piv["T+1"]
    fx = piv[piv["deadline"] == "fx"].set_index("zone")
    st_ = piv[piv["deadline"] == "stock"].set_index("zone")
    zl = {z[0]: (z[1] if lang != "zh" else z[2]) for z in ZONES}
    lst = df[(df["regime"] == "T+1") & (df["deadline"] == "fx")].set_index("zone")
    stmt = L(lang,
             f"Under T+1 the cut-off for putting the currency leg into CLS falls at {lst.loc['hk', 'local_deadline'][4:]} on the morning after the trade in Hong Kong. "
             f"A client in New York or London still has a full working day for it ({fx.loc['ny', 'T+1']:.1f} hours, half of today's {fx.loc['ny', 'T+2']:.1f}); "
             f"a client in Hong Kong or Singapore has {fx.loc['hk', 'T+1']:.1f} hours after the close, against {fx.loc['hk', 'T+2']:.1f} now. "
             f"Stock has to be in place by the 15:45 batch run: {st_.loc['hk', 'T+1']:.1f} working hours in Hong Kong (now {st_.loc['hk', 'T+2']:.1f}) and {st_.loc['ny', 'T+1']:.1f} in New York (now {st_.loc['ny', 'T+2']:.1f}). "
             f"The HKD and USD payment cut-off stays at 18:00; HKEX does not change money settlement.",
             f"在 T+1 下，外汇交易提交 CLS 的截止时间为交易次日早上香港时间 {lst.loc['hk', 'local_deadline'][4:]}。"
             f"纽约或伦敦的客户仍有一整个工作日（{fx.loc['ny', 'T+1']:.1f} 小时，目前为 {fx.loc['ny', 'T+2']:.1f} 小时）；"
             f"香港或新加坡的客户在收市后只剩 {fx.loc['hk', 'T+1']:.1f} 小时，目前为 {fx.loc['hk', 'T+2']:.1f} 小时。"
             f"股票须在 15:45 的批量交收前到位：香港有 {st_.loc['hk', 'T+1']:.1f} 个工作小时（目前为 {st_.loc['hk', 'T+2']:.1f}），纽约 {st_.loc['ny', 'T+1']:.1f}（目前为 {st_.loc['ny', 'T+2']:.1f}）。"
             f"港元和美元付款截止时间仍为 18:00；港交所不改变资金交收安排。")
    keep = tt[tt["day_offset"].astype(str).str.match(r"^T(\+1|\+2)?$") & ~tt["event"].str.startswith("CLS")]
    tl = [{"regime": r["regime"], "event": L(lang, r["event"], EVENT_ZH.get(r["event"])), "time": r["time_hkt"], "day": r["day_offset"], "page": r["page"]} for _, r in keep.iterrows()]
    rows = [{"deadline": r["deadline"], "zone": zl[r["zone"]], "zkey": r["zone"], "t2": float(r["T+2"]), "t1": float(r["T+1"]), "cut": float(r["cut"])} for _, r in piv.iterrows()]
    order = {k: i for i, (k, *_r) in enumerate(DEADLINES)}
    zorder = {z[0]: i for i, z in enumerate(ZONES)}
    rows.sort(key=lambda r: (order[r["deadline"]], zorder[r["zkey"]]))
    data = {"statement": stmt, "trade": w["trade"], "season": season, "start_hkt": w["start_hkt"], "rows": rows, "detail": w["rows"],
            "deadlines": [{"key": k, "label": L(lang, en, zh)} for k, en, zh, _ in DEADLINES], "zones": [{"key": z[0], "label": zl[z[0]]} for z in ZONES], "timeline": tl}
    cache.note_source({"key": "kept_t1_timetable", "provider": "HKEX; CLS Group", "dataset": "T+1 Information Paper, Appendices E and F; CLS settlement timeline",
                       "cadence": "one-off", "unit": "HKT", "url": IP_URL, "as_of": "2026-10-16", "retrieved_at": cache.now_iso(), "status": "ok"})
    return tr.finish(data, as_of=pd.Timestamp("2026-10-16"), notes=[L(lang, "Holidays are ignored. The CLS cut-off is CLS's midnight CET deadline for instructions settling the next day; trades can still be submitted until 06:30 CET for same-day settlement, at the cost of pre-funding or bilateral settlement.",
                                                                          "不考虑假期。CLS 截止取 CLS 次日交收指令的欧洲中部时间午夜截止；欧洲中部时间 06:30 前仍可提交当日交收，但须预先注资或改为双边交收。")])


@experiments.experiment("settlement.t1_hours", "settlement", order=10,
                        title={"en": "Working hours to each settlement deadline, T+2 against T+1", "zh": "各结算截止时间前的工作小时数：T+2 对比 T+1"})
def exp_t1(lang: str) -> dict:
    w = pd.DataFrame(windows(1, "winter")["rows"])
    p = w.pivot_table(index=["deadline", "zone"], columns="regime", values="hours")
    fx = p.loc["fx"]
    return {"verdict": "improved", "role": "what_if",
            "question": L(lang, "How many working hours does a client in each city have between the Hong Kong close and the FX, stock and cash deadlines, now and under T+1?",
                          "各城市的客户从香港收市到外汇、股票和资金截止时间各有多少工作小时？现行安排和 T+1 下分别是多少？"),
            "baseline": {"name": "T+2", "value": float(fx.loc["hk", "T+2"]), "digits": 1},
            "challenger": {"name": "T+1", "value": float(fx.loc["hk", "T+1"]), "digits": 1}, "improvement_pct": None,
            "metric": {"name": L(lang, "working hours, Hong Kong client, FX into CLS", "工作小时：香港客户，外汇提交 CLS"), "unit": "h"},
            "sample": L(lang, "Trade on a Tuesday in January 2027; five cities", "2027 年 1 月某个星期二的交易；五个城市"),
            "finding": L(lang, " ".join(f"{z}: FX {fx.loc[k, 'T+2']:.1f} → {fx.loc[k, 'T+1']:.1f} h." for k, z, *_ in ZONES),
                         " ".join(f"{zz}：外汇 {fx.loc[k, 'T+2']:.1f} → {fx.loc[k, 'T+1']:.1f} 小时。" for k, _z, zz, _t in ZONES))}


experiments.annotate("settlement.t1_hours", evidence="measurement")


# ---------------------------------------------------------------- CCASS statistics and short positions
def ccass_monthly() -> pd.DataFrame:
    def build():
        c = pd.read_parquet(SEED / "ccass_monthly.parquet")
        c["month"] = pd.PeriodIndex(c["month"], freq="M").to_timestamp(how="end").normalize()
        return c
    c = store._memo_get("ccass_monthly", 3600, build)
    cache.note_source({"key": "kept_ccass_monthly", "provider": "HKEX", "dataset": "CCASS statistics (monthly)", "cadence": "monthly", "unit": "various",
                       "url": CCASS_STATS_URL, "as_of": c["month"].max().date().isoformat(), "retrieved_at": cache.now_iso(), "status": "ok"})
    return c


def _ser(c: pd.DataFrame, table_start: str, field: str) -> pd.Series:
    m = c["table"].str.startswith(table_start) & (c["field"] == field)
    return c[m].sort_values("snapshot").drop_duplicates("month", keep="last").set_index("month")["value"].sort_index()


def shorts() -> pd.DataFrame:
    def build():
        s = pd.concat([pd.read_parquet(SEED / "short_positions.parquet"), *store.live_frames("short")], ignore_index=True)
        s["date"] = pd.to_datetime(s["date"])
        return s.drop_duplicates(["date", "code"], keep="last")
    s = store._memo_get("short_positions", 3600, build)
    cache.note_source({"key": "kept_short_positions", "provider": "Securities and Futures Commission", "dataset": "Aggregated reportable short positions of specified shares (weekly)",
                       "cadence": "weekly", "unit": "shares; HK$", "url": SFC_SHORT_URL, "as_of": s["date"].max().date().isoformat(), "retrieved_at": cache.now_iso(), "status": "ok"})
    return s


def lending_panel() -> pd.DataFrame:
    """For each CCASS date: per stock, the latest weekly short position on or before it against custodian holdings."""
    def build():
        s = shorts()
        g = store.ccass_groups(dates=store.ccass_dates())
        w = g.pivot_table(index=["date", "code"], columns="group", values="shares", aggfunc="sum").fillna(0)
        w["issued"] = g.groupby(["date", "code"])["issued"].first()
        w["custodian"] = w.get("CUST", 0) + w.get("C00019", 0)
        w = w.reset_index()
        weeks = np.sort(s["date"].unique())
        rows = []
        for d, sub in w.groupby("date"):
            wk = weeks[weeks <= np.datetime64(d)]
            if not len(wk):
                continue
            ss = s[s["date"] == wk[-1]].set_index("code")
            px = store.prices_on(d)
            x = sub.set_index("code").join(ss[["shares", "value"]].rename(columns={"shares": "short", "value": "short_value"}), how="left").fillna({"short": 0, "short_value": 0})
            x["close"] = px.reindex(x.index)
            x["week"] = pd.Timestamp(wk[-1])
            rows.append(x.reset_index())
        return pd.concat(rows, ignore_index=True)
    return store._memo_get("lending_panel", 3600, build)


@router.get("/summary")
def summary(lang: str = "en"):
    tr = Trace(lang)
    t = tr.t
    with tr.step(t("CCASS statistics", "CCASS 统计"), t("HKEX's monthly tables: settlement efficiency, settlement instructions, CNS netting, securities in custody.", "港交所月度统计表：交收效率、交收指示、持续净额交收的轧差、托管证券。"), "data") as st:
        c = ccass_monthly()
        sday = _ser(c, "Daily Average of Settlement Efficiency", "S Day (%)")
        s1 = _ser(c, "Daily Average of Settlement Efficiency", "S+1 Day (%)")
        si_v = _ser(c, "Daily Average of Settlement Instructions (SIs)", "SIs by Market Value (HK$ Billion)")
        si_n = _ser(c, "Daily Average of Settlement Instructions (SIs)", "Number of SIs")
        gross = _ser(c, "Daily Average of Netting Efficiency of CNS Trades - In Money", "Money Obligations Arising from Novated Contracts (HK$ Billion)")
        net = _ser(c, "Daily Average of Netting Efficiency of CNS Trades - In Money", "Money Obligations after Netting (HK$ Billion)")
        cust_pct = _ser(c, "Securities Under CCASS Custody", "% of Market Capitalization of Admitted Securities")
        cust_v = _ser(c, "Securities Under CCASS Custody", "Market Value (HK$ Billion)")
        st["facts"][t("latest month", "最新月份")] = sday.index[-1].strftime("%Y-%m")
    with tr.step(t("Short positions", "淡仓"), t("SFC weekly aggregated reportable short positions, all specified shares.", "证监会每周公布的指明股份申报淡仓汇总。"), "data") as st:
        s = shorts()
        tot = s.groupby("date")["value"].sum()
        st["facts"][t("weeks", "周数")] = len(tot)
        st["facts"][t("latest", "最新")] = money(float(tot.iloc[-1]), lang)
    with tr.step(t("Against custodian holdings", "对照托管商持股"), t("Short shares in each of the 150 largest stocks against the shares custodian participants hold in CCASS on the nearest CCASS date.", "市值最大的 150 只股票中，每只的淡仓股数对照最近一个 CCASS 日期托管商参与者的持股。"), "compute") as st:
        lp = lending_panel()
        agg = lp.assign(cv=lp["custodian"] * lp["close"]).groupby("date").agg(short=("short_value", "sum"), cust=("cv", "sum"), week=("week", "first"))
        agg["ratio"] = 100 * agg["short"] / agg["cust"]
        last = lp[lp["date"] == lp["date"].max()].copy()
        last["of_issued"] = 100 * last["short"] / last["issued"]
        last["of_cust"] = 100 * last["short"] / last["custodian"].replace(0, np.nan)
        st["facts"][t("CCASS date", "CCASS 日期")] = lp["date"].max().date().isoformat()
        st["facts"][t("short / custodian holdings", "淡仓 / 托管持股")] = f"{agg['ratio'].iloc[-1]:.2f}%"
    yoy = 100 * (tot.iloc[-1] / tot.iloc[max(0, len(tot) - 53)] - 1) if len(tot) > 52 else None
    names = store.names()
    top = last.sort_values("of_cust", ascending=False).head(15)
    stmt = L(lang,
             f"CCASS settled {sday.iloc[-1]:.2f}% of stock positions on the due day in {sday.index[-1]:%B %Y} and {s1.iloc[-1]:.2f}% a day later. "
             f"Settlement instructions averaged {si_n.iloc[-1]:,.0f} a day worth HK${si_v.iloc[-1]:,.0f}bn, and netting cut HK${gross.iloc[-1]:,.0f}bn of daily exchange-trade money obligations to HK${net.iloc[-1]:,.1f}bn. "
             f"Reportable short positions stood at {money(float(tot.iloc[-1]), lang)} on {day(tot.index[-1], lang)}" + (f", {yoy:+.0f}% on a year earlier" if yoy is not None else "") + ". "
             f"In the 150 largest stocks they equal {agg['ratio'].iloc[-1]:.1f}% of the value custodian participants hold in CCASS, which is the pool agency lenders lend from.",
             f"{sday.index[-1].year} 年 {sday.index[-1].month} 月，CCASS 在到期日交收了 {sday.iloc[-1]:.2f}% 的股票仓位，次日达到 {s1.iloc[-1]:.2f}%。"
             f"交收指示平均每天 {si_n.iloc[-1]:,.0f} 笔、价值 {si_v.iloc[-1] * 10:,.0f} 亿港元；经轧差后，每天 {gross.iloc[-1] * 10:,.0f} 亿港元的交易所成交资金交收责任降至 {net.iloc[-1] * 10:,.0f} 亿港元。"
             f"{day(tot.index[-1], lang)}申报淡仓为 {money(float(tot.iloc[-1]), lang)}" + (f"，比一年前 {yoy:+.0f}%" if yoy is not None else "") + "。"
             f"在市值最大的 150 只股票中，淡仓相当于托管商参与者在 CCASS 所持市值的 {agg['ratio'].iloc[-1]:.1f}%，这正是代理证券借贷机构出借股份的来源。")
    pts = lambda ser, k=1.0: [[d.date().isoformat(), float(v) * k] for d, v in ser.items()]
    data = {"statement": stmt,
            "kpis": {"sday": float(sday.iloc[-1]), "month": sday.index[-1].date().isoformat(), "si_n": float(si_n.iloc[-1]), "si_v": float(si_v.iloc[-1]) * 1e9,
                     "gross": float(gross.iloc[-1]) * 1e9, "net": float(net.iloc[-1]) * 1e9, "short": float(tot.iloc[-1]), "short_date": tot.index[-1].date().isoformat(), "short_yoy": yoy,
                     "ratio": float(agg["ratio"].iloc[-1]), "cust_pct": float(cust_pct.iloc[-1])},
            "series": {"sday": pts(sday), "s1": pts(s1), "si_v": pts(si_v), "gross": pts(gross), "net": pts(net), "cust_pct": pts(cust_pct), "cust_v": pts(cust_v, 1e9)},
            "shorts": [[d.date().isoformat(), float(v)] for d, v in tot.items()],
            "ratio": [[d.date().isoformat(), float(r["ratio"]), r["week"].date().isoformat()] for d, r in agg.iterrows()],
            "top": [{"code": c, "name": store.short_name(names.get(c, c)), "short_value": float(r["short_value"]), "of_issued": float(r["of_issued"]) if pd.notna(r["of_issued"]) else None,
                     "of_cust": float(r["of_cust"]) if pd.notna(r["of_cust"]) else None, "c19": float(100 * r.get("C00019", 0) / r["issued"]) if r["issued"] else None}
                    for c, r in top.set_index("code").iterrows()],
            "ccass_date": lp["date"].max().date().isoformat()}
    return tr.finish(data, as_of=tot.index[-1], notes=[L(lang, "Reportable short positions are those above the SFC's reporting threshold, so the totals understate all short selling. Custodian participants are CCASS participants whose IDs start with C, including C00019.",
                                                         "申报淡仓只包括超过证监会申报门槛的部分，因此总数低于全部卖空。托管商参与者指 CCASS 参与者编号以 C 开头者，含 C00019。")])


# ---------------------------------------------------------------- model cards
@model_card("settlement.t1", "settlement", order=10)
def card_t1(lang: str) -> dict:
    w = pd.DataFrame(windows(1, "winter")["rows"])
    p = w.pivot_table(index=["deadline", "zone"], columns="regime", values="hours")
    cut = (p["T+2"] - p["T+1"]).round(1)
    fit = [{"label": L(lang, "Hong Kong client, FX into CLS", "香港客户：外汇提交 CLS"), "value": float(p.loc[("fx", "hk"), "T+1"]),
            "baseline": float(p.loc[("fx", "hk"), "T+2"]), "baseline_label": L(lang, "under T+2", "（T+2）"), "unit": "h", "digits": 1}]
    if cut.nunique() == 1:
        fit.append({"label": L(lang, "Working hours lost at every deadline, every city", "每个城市、每个截止时间减少的工作小时"), "value": float(cut.iloc[0]), "unit": "h", "digits": 1})
    return {"name": L(lang, "T+1 working-hours calculator", "T+1 工作小时计算"), "kind": "rule", "tier": "baseline",
            "purpose": L(lang, "Working hours between the Hong Kong close and each settlement deadline, by client city.", "按客户所在城市，计算香港收市至各结算截止时间之间的工作小时数。"),
            "spec": [r"H_z=\int_{t_0}^{t_d}\mathbb{1}\big[\text{09:00}\le \ell_z(\tau)<\text{18:00},\ \text{weekday}\big]\,d\tau"],
            "symbols": [[r"t_0", L(lang, "end of the closing auction on T", "T 日收市竞价结束")], [r"t_d", L(lang, "deadline on S", "S 日截止")], [r"\ell_z", L(lang, "local time in city z", "城市 z 的当地时间")]],
            "estimation": {"method": L(lang, "Rule; no estimation", "规则；无需估计"),
                           "sample": L(lang, "HKEX T+1 Information Paper (16 Oct 2026); trade on a Tuesday in January 2027", "港交所 T+1 资料文件（2026 年 10 月 16 日）；2027 年 1 月某个星期二的交易"), "n": None}, "fit": fit,
            "experiment": "settlement.t1_hours", "limits": L(lang, "No holidays; one working day per city.", "不含假期；每个城市只用一种工作时间。")}


@model_card("settlement.lending", "settlement", order=11)
def card_lending(lang: str) -> dict:
    lp = lending_panel()
    agg = lp.assign(cv=lp["custodian"] * lp["close"]).groupby("date").agg(short=("short_value", "sum"), cust=("cv", "sum"))
    ratio = 100 * agg["short"] / agg["cust"]
    fit = [{"label": L(lang, f"Short positions / custodian holdings, {ratio.index[-1].day} {ratio.index[-1]:%b %Y}", f"淡仓 / 托管持股，{ratio.index[-1]:%Y-%m-%d}"), "value": float(ratio.iloc[-1]), "unit": "%", "digits": 1},
           {"label": L(lang, f"Highest over {len(ratio)} CCASS dates", f"{len(ratio)} 个 CCASS 日期中的最高值"), "value": float(ratio.max()), "unit": "%", "digits": 1,
            "note": L(lang, f"low {ratio.min():.1f}%", f"最低 {ratio.min():.1f}%")}]
    return {"name": L(lang, "Short positions against custodian holdings", "淡仓对照托管持股"), "kind": "measurement", "tier": "baseline",
            "purpose": L(lang, "How much of the lendable pool in custody is out on loan to cover reportable short positions.", "托管中可出借的股份，有多少已借出用于覆盖申报淡仓。"),
            "spec": [r"r_t=\frac{\sum_i S_{i,t}}{\sum_i C_{i,t}\,p_{i,t}}"],
            "symbols": [[r"S_{i,t}", L(lang, "reportable short position, HK$", "申报淡仓（港元）")], [r"C_{i,t}", L(lang, "shares held by custodian participants", "托管商参与者持股")]],
            "estimation": {"method": L(lang, "Ratio of sums", "加总之比"),
                           "sample": L(lang, f"150 largest stocks, {len(ratio)} CCASS dates from {ratio.index[0].day} {ratio.index[0]:%b %Y}", f"市值最大的 150 只股票，自 {ratio.index[0]:%Y-%m-%d} 起 {len(ratio)} 个 CCASS 日期"), "n": int(len(ratio))}, "fit": fit,
            "limits": L(lang, "Short positions are not all borrowed from custodians, and not all custody holdings are lendable.", "淡仓并非全部借自托管商，托管持股也并非全部可出借。")}
