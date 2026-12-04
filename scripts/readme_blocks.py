"""Rewrite the figures in README.md from the product itself.

Every block between <!-- name:start --> and <!-- name:end --> is regenerated; the text around the blocks is
left alone. The API runs in this process through FastAPI's TestClient (no server needed); like the app, it reads
data/seed and data/live and writes results to data/cache. Run from the repository root:

    .venv/bin/python scripts/readme_blocks.py            # rewrite README.md
    .venv/bin/python scripts/readme_blocks.py --dry-run  # print the blocks, change nothing
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

ARGS = argparse.ArgumentParser(description="Rewrite the generated blocks in README.md from the product's own API.")
ARGS.add_argument("--dry-run", action="store_true", help="print the blocks instead of writing README.md")
OPTS = ARGS.parse_args()

from fastapi.testclient import TestClient  # noqa: E402

from backend.app import app  # noqa: E402

client = TestClient(app)


def get(path: str, **params) -> dict:
    r = client.get(f"/api/{path}", params=params)
    r.raise_for_status()
    return r.json()


def d(path: str, **params) -> dict:
    return get(path, **params)["data"]


def day(x) -> str:
    x = date.fromisoformat(str(x)[:10])
    return f"{x.day} {x:%B %Y}"


def bn(x: float) -> str:
    return f"HK${x / 1e9:,.1f}bn"


def pm(x: float, digits: int = 1) -> str:
    return f"{x:+.{digits}f}".replace("-", "−")


# ---------------------------------------------------------------- collect
fee = d("funds/fee")
fc = d("trustee/fee_check")
lim = d("trustee/limits")
book = d("trustee/summary")
cus = d("custody/summary")
con = d("connect/summary")
cash = d("cash/summary")
fun = d("funds/summary")
t1 = d("settlement/t1")
st = d("settlement/summary")
strip = get("overview/strip")
sc = get("lab/scorecard")["experiments"]
E = {e["id"]: e for e in sc}
cards = get("models/cards")
n_cards = len(cards.get("cards", cards if isinstance(cards, list) else []))

fk, bk, ck, ak, sk = fee["at"], book["kpis"], cus["kpis"], cash["kpis"], st["kpis"]
daily_rows = [r for r in fc["rows"] if r["regime"] == "daily"]
old_rows = [r for r in fc["rows"] if r["regime"] != "daily"]
fx = {}
for r in t1["rows"]:
    fx[(r["deadline"], r["zkey"], "T+2")], fx[(r["deadline"], r["zkey"], "T+1")] = r["t2"], r["t1"]


from backend.modules import funds as F  # noqa: E402

T = F.TRAHK_TIERS
el_bands = F.marginal_rate(fee["at"]["nav"], T) / (F.tiered_fee(fee["at"]["nav"], T) / fee["at"]["nav"] * 100)


def blocks() -> dict[str, str]:
    b = {}
    b["glance"] = (f"Figures in this file were generated on {day(date.today())} from the product's own calculations, with market data "
                   f"through {day(get('cash/summary')['meta']['as_of'])}.")

    worst = max(abs(r["error_pct"]) for r in daily_rows)
    a10 = lim["above10"]
    peak = max(a10, key=lambda r: r[1])
    top = max(r["weight"] for r in lim["equity"]["rows"])
    miss_old = sum(abs(r["error_pct"]) > 2 for r in old_rows)
    last10 = max(r[0] for r in a10) if a10 else None
    fee_asof = get("funds/fee")["meta"]["as_of"]
    n_baskets = len(lim["equity"]["history"])   # basket dates with prices, the ones the limit check runs on
    lost = ck["focus_change_pct"] < ck["market_change_pct"]
    miss = [r for r in old_rows if abs(r["error_pct"]) > 2]
    qe = "; ".join(f"{r['period']} {pm(r['error_pct'], 2)}% → {pm(r['error_doc_pct'], 2)}%" for r in miss if r.get("error_doc_pct") is not None)
    page = lambda name: f"<sub>Page: {name}</sub>"  # noqa: E731
    b["highlights"] = "\n".join([
        "### The trustee fee on the largest ETF moves one for one with the fund",
        "",
        f"The Tracker Fund of Hong Kong pays its trustee on a banded schedule: {T[0][1]:.3f}% a year on the first HK${T[0][0] / 1e9:.0f}bn, "
        f"falling to {T[-1][1]:.3f}% above HK${sum(x[0] for x in T[:-1]) / 1e9:.0f}bn. Since 19 September 2025 the average rate is also capped "
        f"at {fk['cap']:.3f}%. Below {bn(fk['cross'])} the cap is the binding rule, and the fund is at {bn(fk['nav'])} on {day(fee_asof)}. "
        f"So the fee, about **HK${fk['annual'] / 1e6:,.1f}m a year**, falls 10% when the fund falls 10%, not the {10 * el_bands:.0f}% the bands "
        "alone would give.",
        "",
        f"Rebuilt from the manager's daily NAV filings, the fee comes within **{worst:.2f}%** of the trustee fee in the fund's accounts in "
        f"the {len(daily_rows)} reported periods since it moved to daily NAV in October 2025. In the {len(old_rows)} earlier periods, "
        f"{miss_old} miss by more than 2%. Charging the earlier quarter-end rule instead moves them in opposite directions ({qe}), "
        "so it does not explain them.",
        "",
        page("Funds and ETFs; Trustee oversight"),
        "",
        "### How close an index fund runs to the 10% line",
        "",
        f"Berth runs the Code on Unit Trusts limits on the Tracker Fund's daily creation basket. Its largest holding is **{top:.2f}%** "
        f"of the fund on {day(lim['basket_date'])}. On {len(a10)} of {n_baskets} daily baskets it was "
        f"above 10%, the highest **{peak[1]:.2f}%** on {day(peak[0])}" + (f" and the last on {day(last10)}" if last10 and last10 != peak[0] else "") + ". "
        "That is allowed: an index fund may hold more than 10% of a constituent that is more than 10% of its index, up to the "
        "constituent's index weight (Code on Unit Trusts 8.6(h)). The same "
        f"checks on the ABF Hong Kong Bond Index Fund find {lim['bond']['public_issues']} issues, the largest "
        f"{max(x['weight'] for x in lim['bond']['bonds']):.2f}% of NAV against a 30% limit.",
        "",
        page("Trustee oversight"),
        "",
        "### One trustee is named for most of the ETF book",
        "",
        f"The 30 largest Hong Kong-domiciled ETFs held **{bn(bk['total'])}** on {day(book['as_of'])}. One trustee is named in "
        f"{bk['lead_funds']} of their offering documents, {bk['lead_share']:.1f}% by value. The largest fund is {bk['largest_share']:.0f}% of "
        f"that book, which behaves like {bk['eff_n']:.1f} equal-sized funds.",
        "",
        page("Trustee oversight"),
        "",
        "### T+1 takes the working day away from Asian clients",
        "",
        f"Hong Kong's cash market moves from T+2 to T+1, targeted for the second half of 2028. Counting working hours between the close "
        f"and CLS's cut-off for the currency leg, a client in Hong Kong "
        f"or Singapore goes from **{fx[('fx', 'hk', 'T+2')]:.1f} to {fx[('fx', 'hk', 'T+1')]:.1f} hours**; one in New York or London from "
        f"{fx[('fx', 'ny', 'T+2')]:.1f} to {fx[('fx', 'ny', 'T+1')]:.1f}.",
        "",
        page("Settlement and lending"),
        "",
        "### The largest custody account's holdings " + ("fell more than the market" if lost else "held up better than the market"),
        "",
        f"CCASS account C00019 held **{ck['focus_share']:.1f}%** of the value of the 150 tracked Southbound-eligible stocks on "
        f"{day(cus['date'])}. Since {day(cus['base'])}, on the {cus['stocks_common']} stocks tracked on both dates, its holdings "
        f"changed {pm(ck['focus_change_pct'])}% against {pm(ck['market_change_pct'])}% for those stocks as a whole; "
        f"{pm(ck['gap_mix'])} points of the gap come from which stocks the account holds, {pm(ck['gap_flows'])} from shares moving in or out.",
        "",
        "C00019 is one participant account in CCASS. It holds client securities of several kinds, so it is not the same thing as a "
        "custodian's book.",
        "",
        page("Custody"),
    ])
    b["pages"] = pages()
    b["research"] = research()
    b["validation"], b["scorecard"] = validation()
    return b


# ---------------------------------------------------------------- pages
def pages() -> str:
    sk = st["kpis"]
    con_k = con["kpis"]
    fk_ = fun["kpis"]
    src = get("sources")
    n_fc = sum(1 for e in sc if e.get("evidence") == "oos_panel")
    n_rep = sum(1 for e in sc if e.get("evidence") == "replication")
    n_meas = sum(1 for e in sc if e.get("evidence") == "measurement")
    rows = [
        ("Overview", "Cards from each page with their latest figures, the results of every model comparison, and a strip of the day's rates "
         "and Southbound share across the top.",
         f"{len(d('overview/summary')['cards'])} cards; every figure matches the page it links to."),
        ("Funds and ETFs", "The Hong Kong fund market from SFC statistics, Southbound holdings of ETFs, and the trustee fee of the largest ETF "
         "worked out day by day from its published schedule. You can change the bands, the cap, the fund size and the market move.",
         f"{bn(fk_['etf_mcap'])} of listed ETFs and leveraged products at {day(fk_['quarter'])}. The trustee fee on the largest ETF is "
         f"HK${fk['annual'] / 1e6:,.1f}m a year at {bn(fk['nav'])}."),
        ("Trustee oversight", "Who is trustee of the 30 largest Hong Kong ETFs and what their book is worth each day; Code on Unit Trusts "
         "limits run on two index funds' daily holdings; the reporting and compensation thresholds for a pricing error; and the trustee fee "
         "rebuilt from daily NAV against the fund's accounts.",
         f"Largest single holding {max(r['weight'] for r in lim['equity']['rows']):.2f}% of the fund on {day(lim['basket_date'])}, "
         f"against a 10% limit. One trustee is named for {bk['lead_share']:.1f}% of the book by value."),
        ("Custody", "Holdings of each CCASS participant group in 150 Southbound-eligible stocks (the largest at the 3 December 2026 close): share of market value, how the "
         "value changed and why, and where Southbound buying comes from.",
         f"Account C00019 holds {ck['focus_share']:.1f}% of the value on {day(cus['date'])}; on the {cus['stocks_common']} stocks tracked "
         f"since {day(cus['base'])} its holdings changed {pm(ck['focus_change_pct'])}% against {pm(ck['market_change_pct'])}%. "
         "C00019 is one participant account, not a custodian's book."),
        ("Stock Connect", "Southbound holdings stock by stock, their share of each company, net buying, and a check against the portfolio "
         "value HKEX publishes.",
         f"HK${con_k['value'] / 1e12:,.2f}tn held, {con_k['share']:.1f}% of the market value Southbound investors can buy, on "
         f"{day(strip['as_of'])}."),
        ("Client cash and rates", "HIBOR, the aggregate balance and period-end effects; how fast Hong Kong deposit rates follow HIBOR; the "
         "currency mix of deposits; and what a change in rates does to interest earned on a client cash balance you enter.",
         f"Overnight HIBOR {ak['hibor_on']:.2f}%; US dollar deposits {ak['usd_share']:.1f}% of customer deposits against "
         f"{ak['hkd_share']:.1f}% in Hong Kong dollars ({datetime_month(ak['dep_month'])})."),
        ("Settlement and lending", "CCASS settlement rates, instructions and netting; working hours left to each deadline for clients in "
         "five cities, now and under T+1; and short positions against the pool custodians hold.",
         f"{sk['sday']:.2f}% settled on the due day in {datetime_month(sk['month'])}. Under T+1 a Hong Kong client has "
         f"{fx[('fx', 'hk', 'T+1')]:.1f} working hours to fund the currency leg, down from {fx[('fx', 'hk', 'T+2')]:.1f}."),
        ("Model lab", "Every model with its formula, estimates and limits, and every comparison with its baseline and result.",
         f"{n_cards} models; {len(sc)} comparisons: {n_fc} forecast tests, {n_rep} rebuilds of published figures and {n_meas} measurements."),
        ("Data sources", "Every dataset with its provider, link, latest date and when it was fetched, the history the site keeps, and the "
         "documents the rules come from.",
         f"{src['count']} live datasets, {len(src.get('kept', []))} stored histories and {len(src.get('documents', []))} documents."),
    ]
    out = ["| Page | What it does | Example today |", "|---|---|---|"]
    out += [f"| **{a}** | {b_} | {c} |" for a, b_, c in rows]
    return "\n".join(out)


def datetime_month(x) -> str:
    x = date.fromisoformat(str(x)[:10])
    return f"{x:%B %Y}"


# ---------------------------------------------------------------- research
def research() -> str:
    hr, hf, pt = E["cash.hibor_replication"], E["cash.hibor_forecast"], E["cash.passthrough"]
    ps, ef, sf = E["connect.persistence"], E["funds.etf_flows"], E["custody.share_forecast"]
    dp, cr = E["custody.displacement"], E["connect.replication"]
    co = hr["coefficients"]
    inside = sum(c["covered"] for c in co)
    signs = sum(c["same_sign"] for c in co)
    ye = next(c for c in co if c["term"] == "YE")
    naive = lambda e: next(c for c in e["comparisons"] if c["kind"] == "naive")  # noqa: E731
    ingr = lambda e: next(c for c in e["comparisons"] if c["kind"] == "ingredient")  # noqa: E731
    f1 = naive(hf)
    cal = ingr(hf)["reference"]["value"]
    pm_ = re.search(r"pinball loss\) the full model .*?(\d+\.\d+) against (\d+\.\d+); the calendar alone scores (\d+\.\d+)", hf["finding"])
    pin = [float(pm_.group(1)), float(pm_.group(3)), float(pm_.group(2))]   # full model, calendar alone, no change
    hit = hf["spike_hits"]
    rep_rows = [abs(float(re.search(r"\(([−+-][\d.]+)%", s_).group(1).replace("−", "-"))) for s_ in cr["finding"].split(". ") if "published (" in s_]
    daily_err = max(abs(r["error_pct"]) for r in daily_rows)
    p2 = re.search(r"static beta \([\d.]+\) \(p (\d+\.\d+)\)", pt["finding"])
    win = re.findall(r"(\d{4}[–-]\d+ [a-z]+|\d{4} onwards): ARDL (\d+\.\d) against static (\d+\.\d)", pt["finding"])
    sfn, sfi = naive(sf), ingr(sf)
    sf_p = re.search(r"lower in (\d+) of (\d+) periods, p (\d+\.\d+)", sf["finding"])
    dp_lo, dp_hi = re.search(r"95% interval ([−+-]?[\d.]+) to ([−+-]?[\d.]+)", dp["finding"]).groups()
    dp_lo, dp_hi = dp_lo.replace("−", "-"), dp_hi.replace("−", "-")
    rep_word = {"improved": "Reproduced", "inconclusive": "Partly reproduced", "not_improved": "Not reproduced"}
    word = {"improved": "beats", "inconclusive": "too close to call against", "not_improved": "loses to"}
    rows = [
        ("Do period ends and the aggregate balance move overnight HIBOR as much as the HKMA found?",
         "Re-estimates the daily HIBOR regression of Cheung, Luk and Yip (HKMA Research Memorandum 04/2026) on public data, with the "
         "memorandum's own period-end and dividend-season definitions. It leaves out the IPO subscription terms and the USD/HKD risk "
         "reversal, which the memorandum builds from Bloomberg and HKEX IPO documents.",
         f"{rep_word[hr['verdict']]}: {inside} of {len(co)} published coefficients fall inside the 95% interval and {signs} of {len(co)} signs "
         f"agree. The year-end effect comes out at {pm(ye['estimate'])} bp against {pm(ye['published'])} published."),
        ("Can the same terms forecast tomorrow's change in overnight HIBOR?",
         "Re-estimates the model every day from 2016 and forecasts one day ahead, against assuming no change.",
         f"Typical miss {f1['model']['value']:.2f} bp against {f1['reference']['value']:.2f} for no change and {cal:.2f} for the calendar "
         f"alone: it {word[f1['outcome']]} no change. Not in the upper tail: its 97.5% quantile loss is {pin[0]:.2f} against {pin[2]:.2f} for "
         f"no change and {pin[1]:.2f} for the calendar alone. On the {hf['spike_days']} days HIBOR rose 25 bp or more, it had forecast a rise of at least 10 bp on {100 * hit['10']:.0f}% "
         f"of them ({100 * hit['5']:.0f}% at 5 bp, {100 * hit['15']:.0f}% at 15 bp)."),
        ("How fast do Hong Kong deposit rates follow HIBOR?",
         "Fits a lagged-adjustment model of the composite interest rate, as Dias and Scott (Federal Reserve FEDS 2025-083) do for US "
         "banks, and forecasts 2022–2026 on the HIBOR path that happened.",
         f"Too close to call: {pt['challenger']['value']:.1f} bp against {pt['baseline']['value']:.1f} for a fixed pass-through ratio"
         + (f" (p {p2.group(1)})" if p2 else "") + ". "
         + ("By window the two disagree: " + "; ".join(f"{w} {a_} against {b_}" for w, a_, b_ in win) + "." if win else "")),
        ("Does the portfolio value HKEX publishes for Southbound add up from the daily holdings?",
         "Values each stock's Southbound holding at the close and adds them up.",
         f"{rep_word[cr['verdict']]}: all {len(rep_rows)} quarter-end figures within {max(rep_rows):.2f}%."),
        ("When Southbound investors raise their share of a stock, do they keep raising it?",
         "Forecasts each stock's Southbound share a month ahead from its own last month. For context, Ding, Song, Bian and Zhang "
         "(Pacific-Basin Finance Journal, 2025) study what Southbound flows predict for returns; this asks whether the flows persist.",
         f"Too close to call: {ps['challenger']['value']:.4f} points against {ps['baseline']['value']:.4f} for no change."),
        ("Who gives up shares when Southbound buys?",
         "Regresses each CCASS participant group's change in share on the Southbound change, on custodian-level CCASS holdings, the kind "
         "of data He, Wang and Zhu (working paper, 2026) use for Northbound.",
         f"Account C00019 (one CCASS participant account, not a custodian's book) gives up {abs(dp['baseline']['value']):.2f} points for "
         f"each point Southbound gains (95% interval {abs(float(dp_hi)):.2f} to {abs(float(dp_lo)):.2f}). As a forecast of the account's "
         f"share one CCASS date ahead it {word[sfn['outcome']]} no change by {sfn['change_pct']:.1f}%: {sfn['model']['value']:.3f} against "
         f"{sfn['reference']['value']:.3f} points" + (f", lower in {sf_p.group(1)} of {sf_p.group(2)} periods (p {sf_p.group(3)})" if sf_p else "") + "."),
        ("Does Southbound buying of an ETF forecast its creations and redemptions?",
         "One-week-ahead flow forecast for 11 ETFs with large Southbound ownership, scored against zero flow, a baseline Fausch, Frigg, "
         "Ruenzi and Weigert (working paper, 2025) use for fund flows, and against the fund's own last week.",
         f"No. It misses by {ef['challenger']['value']:.3f}% of units against {ef['baseline']['value']:.3f}% for assuming no creations or "
         "redemptions, at every inclusion cut tried (a minimum Southbound share of "
         + ", ".join(f"{c}%" for c in re.findall(r"(\d+)% \(\d+ ETFs\)", ef["finding"])) + "). Against the fund's own last week it "
         "gains at the " + " and ".join(f"{c}%" for c in re.findall(r"(\d+)% \(\d+ ETFs\): [\d.]+ against [\d.]+ own, gain", ef["finding"]))
         + " cuts and is too close to call at the others."),
        ("Does the fee schedule in the prospectus add up to the trustee fee in the accounts?",
         "Charges the banded schedule and the 0.019% cap on each day's published NAV.",
         f"Partly reproduced: {sum(abs(r['error_pct']) <= 2 for r in fc['rows'])} of {len(fc['rows'])} reported periods within 2%, including "
         f"both periods since the fee moved to daily NAV (within {daily_err:.2f}%). Why two earlier periods miss is not established."),
        ("How many working hours does T+1 leave clients in other time zones?",
         "Counts working hours to each deadline in HKEX's T+1 paper and CLS's cut-off. For context, Corkum, Ta, Yang and Redman "
         "(Ontario Securities Commission, 2025) measure how settlement fails changed with Canada's move.",
         f"For the currency leg: Hong Kong and Singapore {fx[('fx', 'hk', 'T+2')]:.1f} → {fx[('fx', 'hk', 'T+1')]:.1f} hours; London and "
         f"New York {fx[('fx', 'ny', 'T+2')]:.1f} → {fx[('fx', 'ny', 'T+1')]:.1f}."),
    ]
    out = ["| Question | What Berth does | What came out |", "|---|---|---|"]
    out += [f"| {a_} | {b_} | {c} |" for a_, b_, c in rows]
    return "\n".join(out)


# ---------------------------------------------------------------- validation and scorecard
WORD = {"improved": "beats it", "inconclusive": "too close to call", "not_improved": "does not beat it"}
RWORD = {"improved": "reproduced", "inconclusive": "partly reproduced", "not_improved": "not reproduced"}


def _num(x: dict, unit: str) -> str:
    return f"{x['value']:,.{x.get('digits', 2)}f}{(' ' + unit) if unit and unit != '%' else unit}"


def validation() -> tuple[str, str]:
    tests = [e for e in sc if e.get("evidence") == "oos_panel"]
    reps = [e for e in sc if e.get("evidence") == "replication"]
    meas = [e for e in sc if e.get("evidence") == "measurement"]
    cnt = {k: sum(e["verdict"] == k for e in tests) for k in WORD}
    rcnt = {k: sum(e["verdict"] == k for e in reps) for k in RWORD}
    v = "\n".join([
        "Every forecasting model was tested the same way. Before running it, write down the baseline it has to beat, the measure of "
        "error and the test. Use only data available at the time, make the forecast, compare it with what happened, and do the same "
        "for the baseline.",
        "",
        f"Out of {len(tests)} such tests, read at the 10% level, the model beat its baseline in **{cnt['improved']}**"
        + (" (by " + " and ".join(f"{e['improvement_pct']:.1f}%" for e in tests if e['verdict'] == 'improved') + " in the error measure)"
           if cnt['improved'] else "") + f". In {cnt['inconclusive']} the result was too close to call. In {cnt['not_improved']} the model lost.",
        "",
        f"Separately, {len(reps)} checks rebuild a published figure from public data: {rcnt['improved']} reproduced, "
        f"{rcnt['inconclusive']} partly. {len(meas)} more are measurements with no baseline.",
        "",
        "The Model lab page shows each one with its numbers, whichever way it went.",
    ])
    rows = []
    for e in sorted(sc, key=lambda e: ("oos_panel", "replication", "measurement").index(e.get("evidence", "measurement"))):
        unit = (e.get("metric") or {}).get("unit", "")
        if e.get("evidence") == "oos_panel":
            n = next((c for c in e.get("comparisons", []) if c.get("primary")), None)
            by = ""
            if n and n["outcome"] == "improved" and n.get("change_pct") is not None:
                pv = re.search(r"\bp (0\.\d+)\)", e.get("finding", ""))
                by = f" by {n['change_pct']:.1f}%" + (f" (p {pv.group(1)})" if pv else "")
            res = (f"{_num(n['reference'], n['unit'])} → {_num(n['model'], n['unit'])}, {WORD[n['outcome']]}{by}" if n else
                   f"{_num(e['baseline'], unit)} → {_num(e['challenger'], unit)}, {WORD[e['verdict']]}")
            base = n["reference"]["name"] if n else e["baseline"]["name"]
            kind = "Forecast test"
        elif e.get("evidence") == "replication":
            res, base, kind = RWORD[e["verdict"]].capitalize(), e["baseline"]["name"], "Replication"
        else:
            res, base, kind = "—", "—", "Measurement"
        rows.append(f"| {e['title']} | {kind} | {base} | {res} |")
    s = "\n".join(["| Comparison | Kind | Baseline | Result |", "|---|---|---|---|", *rows, "",
                   "C00019 is one CCASS participant account holding securities for custody, wealth and retail clients; its figures are "
                   "not a custodian's book."])
    return v, s


def fill(text: str, b: dict[str, str]) -> str:
    for k, v in b.items():
        pat = re.compile(rf"(<!-- {k}:start -->)\n.*?(<!-- {k}:end -->)", re.S)
        if pat.search(text):
            text = pat.sub(lambda m: m.group(1) + "\n" + v + "\n" + m.group(2), text)
    return text


if __name__ == "__main__":
    b = blocks()
    for name in ("README.md",):
        p = ROOT / name
        if p.exists() and not OPTS.dry_run:
            p.write_text(fill(p.read_text(encoding="utf-8"), b), encoding="utf-8")
            print("updated", name)
        else:
            print("\n\n".join(f"== {k}\n{v}" for k, v in b.items()))
