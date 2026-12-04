"""SFC fund statistics, Tables D1-D7, as one tidy frame.

Source page: https://www.sfc.hk/en/Published-resources/Statistics
Files: https://www.sfc.hk/-/media/EN/files/SOM/MarketStatistics/d0{1..5}x.xlsx  (quarterly)
       https://www.sfc.hk/-/media/files/PCIP/Statistics/Table-D6_YYYYMMDD.xlsx / Table-D7_YYYYMMDD.xlsx

Every parser returns columns: table, date, period, domicile, category, metric, value, unit, footnote.
`date` is the period end. `period` is "point" for stocks (counts, NAV, market cap) and "3M"/"9M"/"12M"
for flows. The SFC types footnote markers into numeric cells as superscript text (e.g. '316,017' with a
superscript '4'); reading the cells as rich text separates the marker from the number.
"""
from __future__ import annotations

import html
import os
import re
import sys
from pathlib import Path

import openpyxl
import pandas as pd

from .. import cache
from ..http import get
from ..paths import DATA, SEED

STATS_PAGE = "https://www.sfc.hk/en/Published-resources/Statistics"
DEFAULT_DIR = DATA / "sfc"
SEED_DIR = SEED / "sfc"
COLS = ["table", "date", "period", "domicile", "category", "metric", "value", "unit", "footnote"]
CJK = re.compile(r"[　-〿一-鿿＀-￯╱]+")
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


# --------------------------------------------------------------------------- download
def download(dest: str | Path = DEFAULT_DIR) -> list[Path]:
    """Scrape the SFC statistics page for the D-table xlsx links and save them."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    page = get(STATS_PAGE, timeout=60)
    links = re.findall(r'href="([^"]*(?:MarketStatistics/d0\dx\.xlsx|Statistics/Table-D\d_[^"]*\.xlsx)[^"]*)"',
                       page.text)
    out = []
    for u in dict.fromkeys(html.unescape(x) for x in links):
        name = u.split("/")[-1].split("?")[0]
        if u.startswith("/"):
            u = "https://www.sfc.hk" + u
        r = get(u, timeout=60)
        p = dest / name
        p.write_bytes(r.content)
        out.append(p)
    return out


def find_file(src: str | Path, table: str) -> Path:
    """Locate the newest file for table 'd01'..'d05' or 'D6'/'D7' in src."""
    src = Path(src)
    if table.lower().startswith("d0"):
        p = src / f"{table.lower()}x.xlsx"
        if p.exists():
            return p
    cands = sorted(src.glob(f"Table-{table.upper()}_*.xlsx"))
    if not cands:
        raise FileNotFoundError(f"{table} not found in {src}")
    return cands[-1]


# --------------------------------------------------------------------------- cell helpers
def split_cell(v):
    """Return (text_without_superscripts, footnote_markers) for any openpyxl cell value."""
    if v is None:
        return None, ""
    if hasattr(v, "__iter__") and type(v).__name__ == "CellRichText":
        main, notes = [], []
        for run in v:
            if isinstance(run, str):
                main.append(run)
            else:
                f = getattr(run, "font", None)
                (notes if f is not None and f.vertAlign == "superscript" else main).append(run.text)
        return "".join(main), "".join(notes).strip()
    return v, ""


def to_number(v):
    """SFC numeric cell -> float (NaN for n.a.; 0 for '-'). Accepts '1,234', '(627)', ' -  '."""
    if v is None:
        return float("nan")
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(" ", "")
    if s in ("", "n.a.", "n.a", "N/A"):
        return float("nan")
    if s in ("-", "–"):
        return 0.0
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace(",", "")
    x = float(s)
    return -x if neg else x


def label(v) -> str:
    """English part of a bilingual header/label, with footnote digits removed."""
    text, _ = split_cell(v)
    if text is None:
        return ""
    parts = []
    for line in str(text).split("\n"):
        line = line.strip()
        if not line or CJK.match(line):
            if parts:
                break  # English part ends where the Chinese line starts
            continue
        parts.append(CJK.split(line)[0].strip())
        if CJK.search(line):
            break
    t = " ".join(parts).replace("\u2013", "-")
    t = re.sub(r"(?<=[A-Za-z\)])[\d,]+\s*$", "", t.strip())  # 'Mixed1,3' -> 'Mixed'
    return re.sub(r"\s+", " ", t).strip()


def month_end(y: int, m: int) -> pd.Timestamp:
    return pd.Timestamp(year=y, month=m, day=1) + pd.offsets.MonthEnd(0)


def parse_date(v) -> pd.Timestamp | None:
    """'9/2026', datetime(2026,9,1), 'Sep-26 26年9月', '30.9.2026', '2026.9.30' -> month-end."""
    text, _ = split_cell(v)
    if text is None:
        return None
    if hasattr(text, "year"):
        return month_end(text.year, text.month)
    s = str(text).strip()
    m = re.match(r"^(\d{1,2})/(\d{4})$", s)
    if m:
        return month_end(int(m.group(2)), int(m.group(1)))
    m = re.match(r"^([A-Za-z]{3})-(\d{2})\b", s)
    if m and m.group(1).lower() in MONTHS:
        return month_end(2000 + int(m.group(2)), MONTHS[m.group(1).lower()])
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)  # 30.9.2026
    if m:
        return month_end(int(m.group(3)), int(m.group(2)))
    m = re.match(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})", s)  # 2026.9.30
    if m:
        return month_end(int(m.group(1)), int(m.group(2)))
    return None


def _wb(path):
    return openpyxl.load_workbook(path, rich_text=True, data_only=True)


def _rows(ws):
    return [list(r) for r in ws.iter_rows(values_only=True)]


def _rec(table, date, period, domicile, category, metric, raw, unit):
    text, note = split_cell(raw)
    return dict(table=table, date=date, period=period, domicile=domicile, category=category,
                metric=metric, value=to_number(text), unit=unit, footnote=note)


def _block(rows, header_idx, first_col_header_re, table, domicile, metric, unit, out):
    """Parse a block: header row at header_idx, data rows below until a non-date first column."""
    hdr = rows[header_idx]
    cats = {j: label(c) for j, c in enumerate(hdr) if j > 0 and label(c)}
    i = header_idx + 1
    while i < len(rows):
        first = rows[i][0]
        d = parse_date(first)
        if d is None:
            t = label(first)
            if t == "" or re.fullmatch(r"\d{4}", t) or CJK.fullmatch(str(split_cell(first)[0] or "").strip()):
                i += 1
                continue  # blank, year separator or Chinese header line
            break
        for j, cat in cats.items():
            if j < len(rows[i]) and rows[i][j] is not None:
                out.append(_rec(table, d, "point", domicile, cat, metric, rows[i][j], unit))
        i += 1
    return i


# --------------------------------------------------------------------------- D1
def parse_d1(path) -> pd.DataFrame:
    """D1: number of authorised collective investment schemes by scheme type (quarterly from 3/2018)."""
    ws = _wb(path).worksheets[0]
    rows = _rows(ws)
    h = next(i for i, r in enumerate(rows) if label(r[0]).startswith("As at end"))
    out = []
    _block(rows, h, None, "D1", "all", "number_of_schemes", "count", out)
    return pd.DataFrame(out, columns=COLS)


# --------------------------------------------------------------------------- D2 / D3
_DOM = {"D2a": "HK", "D2b": "non-HK", "D2c": "all", "D3a": "HK", "D3b": "non-HK", "D3c": "all"}


def _parse_by_type(path, prefix, metric, unit):
    out = []
    for ws in _wb(path).worksheets:
        rows = _rows(ws)
        current = None
        for i, r in enumerate(rows):
            t = label(r[0])
            m = re.match(rf"Table ({prefix}[a-c])\b", t)
            if m:
                current = m.group(1)
            if t.startswith("As at end") and current:
                _block(rows, i, None, current, _DOM[current], metric, unit, out)
    return pd.DataFrame(out, columns=COLS)


def parse_d2(path) -> pd.DataFrame:
    """D2a/b: number of authorised UT&MF by type, HK vs non-HK domiciled (quarterly from 12/2020);
    D2c: all authorised UT&MF, annual 2012-2019 (old classification)."""
    return _parse_by_type(path, "D2", "number_of_funds", "count")


def parse_d3(path) -> pd.DataFrame:
    """D3a/b: NAV of authorised UT&MF by type, HK vs non-HK domiciled, US$ million (quarterly from 12/2020);
    D3c: all authorised UT&MF, annual 2012-2019."""
    return _parse_by_type(path, "D3", "nav", "USD mn")


# --------------------------------------------------------------------------- D4
def parse_d4(path) -> pd.DataFrame:
    """D4: HK-domiciled authorised UT&MF fund flows by type, US$ million.
    Sheet 'Annual net fund flows' (2019-, current year YTD) and 'Qtly sub and redemption YYYY'."""
    out = []
    wb = _wb(path)
    for ws in wb.worksheets:
        rows = _rows(ws)
        if ws.title.lower().startswith("annual"):
            h = next(i for i, r in enumerate(rows) if label(r[0]).startswith("For the year"))
            cats = {j: label(c) for j, c in enumerate(rows[h]) if j > 0 and label(c)}
            for r in rows[h + 1:]:
                t, _ = split_cell(r[0])
                m = re.match(r"\s*(\d{4})", str(t or ""))
                if not m:
                    break
                d = parse_date(t)  # 'up to nine months ended 30.09.2026'
                period = "12M"
                if d is None:
                    d = month_end(int(m.group(1)), 12)
                else:
                    period = f"{d.month}M"
                for j, cat in cats.items():
                    if r[j] is not None:
                        out.append(_rec("D4", d, period, "HK", cat, "net_flow", r[j], "USD mn"))
        else:
            # row 3: period labels (merged across 3 cols); row 4: Subscription/Redemption/Net
            hp = next(i for i, r in enumerate(rows) if any("months ended" in str(label(c)) for c in r))
            plabels, cur = {}, None
            for j, c in enumerate(rows[hp]):
                if label(c):
                    cur = label(c)
                plabels[j] = cur
            metrics = {}
            for j, c in enumerate(rows[hp + 1]):
                t = label(c).lower()
                if t.startswith("subscription"):
                    metrics[j] = "subscriptions"
                elif t.startswith("redemption"):
                    metrics[j] = "redemptions"
                elif t.startswith("net"):
                    metrics[j] = "net_flow"
            for r in rows[hp + 2:]:
                cat = label(r[0])
                if not cat or cat.startswith(("Remark", "Source")) or re.match(r"^\d\.", cat):
                    if cat.startswith(("Remark", "Source")):
                        break
                    continue
                for j, met in metrics.items():
                    pl = plabels.get(j) or ""
                    d = parse_date(pl)
                    if d is None or r[j] is None:
                        continue
                    period = "12M" if pl.lower().startswith("twelve") else "3M"
                    out.append(_rec("D4", d, period, "HK", cat, met, r[j], "USD mn"))
    df = pd.DataFrame(out, columns=COLS)
    # the 12M columns repeat the annual sheet; keep both but drop exact duplicates
    return df.drop_duplicates(subset=["date", "period", "category", "metric"], keep="first")


# --------------------------------------------------------------------------- D5
def parse_d5(path) -> pd.DataFrame:
    """D5: authorised ETFs and L&I products listed on HKEX: number of products, market cap (HK$ million)
    by asset class; quarterly net fund flow (HK$ billion, total only). One sheet per year (2022 Q2-)."""
    out = []
    for ws in _wb(path).worksheets:
        rows = _rows(ws)
        ncol = max(len(r) for r in rows)
        # build column categories from rows 3-5 (1-based) = idx 2-4
        group, cats = None, {}
        for j in range(2, ncol):
            g = str(split_cell(rows[2][j])[0] or "").replace("\n", " ") if j < len(rows[2]) else ""
            if g and "Sub-total" not in g:
                group = "ETF" if g.startswith("Exchange") else "L&I"
            r4 = label(rows[3][j]) if j < len(rows[3]) else ""
            r5raw = rows[4][j] if j < len(rows[4]) else None
            r5 = label(r5raw)
            r5text = str(split_cell(r5raw)[0] or "")
            if "Sub-total" in g:
                cats[j] = ("ETF" if g.startswith("Exchange") else "L&I") + " | Sub-total"
            elif r4 == "Total" or "總值" in r5text:
                cats[j] = "Total"
            elif r5:
                cats[j] = f"{group} | {r5}"
        section = None
        for r in rows[5:]:
            b = r[1] if len(r) > 1 else None
            t = label(b)
            if t.startswith("Number of Products"):
                section = ("number_of_products", "count")
                continue
            if t.startswith("Market capitalisation"):
                section = ("market_cap", "HKD mn")
                continue
            if t.startswith("Net fund flow"):
                section = ("net_flow", "HKD bn")
                continue
            if t.startswith(("Source", "Remarks")):
                break
            d = parse_date(b)
            if d is None or section is None:
                continue
            if section[0] == "net_flow":
                vals = [(j, v) for j, v in enumerate(r) if j > 1 and v is not None]
                for j, v in vals:
                    out.append(_rec("D5", d, "3M", "listed in HK", "Total", "net_flow", v, "HKD bn"))
            else:
                for j, cat in cats.items():
                    if j < len(r) and r[j] is not None:
                        out.append(_rec("D5", d, "point", "listed in HK", cat, section[0], r[j], section[1]))
    return pd.DataFrame(out, columns=COLS).sort_values(["date", "metric", "category"]).reset_index(drop=True)


# --------------------------------------------------------------------------- D6 / D7
def parse_d6(path) -> pd.DataFrame:
    """D6A/B: Mainland-HK Mutual Recognition of Funds flows (RMB million), quarterly 2016-.
    domicile='Mainland' (northbound-sold HK funds are D6B 'HK')."""
    out = []
    for ws in _wb(path).worksheets:
        rows = _rows(ws)
        dom = "Mainland" if "D6A" in label(rows[0][0]) else "HK"
        hp = next(i for i, r in enumerate(rows) if label(r[0]).startswith("For the year"))
        qcols, cur = {}, None
        for j, c in enumerate(rows[hp]):
            if j == 0:
                continue
            if label(c):
                cur = label(c)
            qcols[j] = cur
        metrics = {}
        for j, c in enumerate(rows[hp + 1]):
            t = label(c).lower()
            if t:
                metrics[j] = "subscriptions" if t.startswith("sub") else "redemptions" if t.startswith("red") else "net_flow"
        for r in rows[hp + 2:]:
            y = str(split_cell(r[0])[0] or "").strip()
            if not re.fullmatch(r"\d{4}", y):
                if y.startswith(("Remark", "Source")):
                    break
                continue
            y = int(y)
            last_q = None
            for j, met in metrics.items():
                q = qcols.get(j) or ""
                if r[j] is None:
                    continue
                m = re.search(r"ended (\d{1,2})\.(\d{1,2})", q)
                if m:
                    d, period = month_end(y, int(m.group(2))), "3M"
                    last_q = d
                elif q.startswith("Total") and last_q is not None:
                    d, period = last_q, f"{last_q.month}M"  # year-to-date total
                else:
                    continue
                out.append(_rec("D6", d, period, dom, "MRF funds", met, r[j], "RMB mn"))
    return pd.DataFrame(out, columns=COLS)


def parse_d7(path) -> pd.DataFrame:
    """D7: Southbound ETF Connect, quarterly from Q3 2022 (HK$ million)."""
    ws = _wb(path).worksheets[0]
    rows = _rows(ws)
    hp = next(i for i, r in enumerate(rows) if label(r[0]).startswith("For the quarter"))
    spec = {1: ("number_of_eligible_etfs", "count"), 2: ("market_cap", "HKD mn"),
            3: ("southbound_adt", "HKD mn"), 4: ("southbound_share_of_turnover", "ratio"),
            5: ("net_flow", "HKD mn")}
    out = []
    for r in rows[hp + 1:]:
        d = parse_date(r[0])
        if d is None:
            continue
        for j, (met, unit) in spec.items():
            if r[j] is not None:
                out.append(_rec("D7", d, "3M" if met in ("southbound_adt", "net_flow") else "point",
                                "eligible HK ETFs", "Southbound ETF Connect", met, r[j], unit))
    return pd.DataFrame(out, columns=COLS)


# --------------------------------------------------------------------------- convenience
def load_all(src: str | Path = DEFAULT_DIR) -> pd.DataFrame:
    parts = [parse_d1(find_file(src, "d01")), parse_d2(find_file(src, "d02")), parse_d3(find_file(src, "d03")),
             parse_d4(find_file(src, "d04")), parse_d5(find_file(src, "d05"))]
    for t, f in (("D6", parse_d6), ("D7", parse_d7)):
        try:
            parts.append(f(find_file(src, t)))
        except FileNotFoundError:
            pass
    return pd.concat(parts, ignore_index=True)


def latest(df: pd.DataFrame) -> pd.DataFrame:
    """Rows at the latest date of each (table, metric, period)."""
    keep = df.groupby(["table", "metric", "period"])["date"].transform("max") == df["date"]
    return df[keep].sort_values(["table", "metric", "domicile", "category"])


def stats() -> pd.DataFrame:
    """All D tables, tidy. Downloads the current files; falls back to the copy shipped with the service."""
    def fetch():
        try:
            download(DEFAULT_DIR)
            return load_all(DEFAULT_DIR)
        except Exception:
            if (DEFAULT_DIR / "d01x.xlsx").exists():
                return load_all(DEFAULT_DIR)
            return load_all(SEED_DIR)
    df = cache.cached("sfc_fund_statistics", 24 * 7, fetch, provider="Securities and Futures Commission",
                      dataset="Fund statistics, Tables D1-D7 (authorised funds, NAV, flows, ETFs, MRF, ETF Connect)",
                      cadence="quarterly", unit="count; US$ million; HK$ million; RMB million", url=STATS_PAGE)
    df["date"] = pd.to_datetime(df["date"])
    return df
