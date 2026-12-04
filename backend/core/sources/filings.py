"""Two filings that pages read and that keep arriving after the seed was built.

Tracker Fund of Hong Kong (02800): the manager files a one-page "Summary Information" workbook on HKEXnews every
dealing day, with NAV per unit, units outstanding, fund size, premium or discount and the creation basket.
HKEXnews title search: https://www1.hkexnews.hk/search/titleSearchServlet.do (stockId 4649 is 02800).

SFC aggregated reportable short positions: one CSV per week, linked from
https://www.sfc.hk/en/Regulatory-functions/Market/Short-position-reporting/Aggregated-reportable-short-positions-of-specified-shares
"""
from __future__ import annotations

import io
import json
import re
import warnings
from datetime import date

import openpyxl
import pandas as pd

from ..http import SourceError, get

HKEXNEWS = "https://www1.hkexnews.hk"
TRAHK_STOCK_ID = "4649"
SFC_SHORT_PAGE = ("https://www.sfc.hk/en/Regulatory-functions/Market/Short-position-reporting/"
                  "Aggregated-reportable-short-positions-of-specified-shares")
SFC_SHORT_CSV = "https://www.sfc.hk/-/media/EN/pdf/spr/{d:%Y/%m/%d}/Short_Position_Reporting_Aggregated_Data_{d:%Y%m%d}.csv"


# ---------------------------------------------------------------- TraHK daily summary
def trahk_filings(d0: date, d1: date) -> list[dict]:
    """HKEXnews filings for 02800 between two dates (at most one month apart)."""
    p = {"sortDir": "0", "sortByOptions": "DateTime", "category": "0", "market": "SEHK", "stockId": TRAHK_STOCK_ID,
         "documentType": "-1", "fromDate": d0.strftime("%Y%m%d"), "toDate": d1.strftime("%Y%m%d"), "title": "",
         "searchType": "0", "t1code": "-2", "t2Gcode": "-2", "t2code": "-2", "rowRange": "100", "lang": "E"}
    r = get(HKEXNEWS + "/search/titleSearchServlet.do", params=p, timeout=60)
    rows = json.loads(r.json().get("result") or "[]")
    return [f for f in rows if f.get("TITLE", "").strip() == "Summary Information" and f.get("FILE_LINK", "").endswith(".xlsx")]


def _num(x):
    if x is None or x == "":
        return None
    if isinstance(x, (int, float)):
        return float(x)
    return float(str(x).replace(",", "").strip())


def _date(x) -> pd.Timestamp:
    if hasattr(x, "year"):
        return pd.Timestamp(x).normalize()
    return pd.to_datetime(str(x).strip(), format="%d%b%Y")


def parse_trahk(content: bytes) -> tuple[dict, pd.DataFrame]:
    """One summary workbook -> (NAV record, creation basket: shares per 1,000,000-unit creation unit)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # the manager's workbook has no default style
        ws = openpyxl.load_workbook(io.BytesIO(content), data_only=True).worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    rec: dict = {}
    basket, on = [], False
    for r in rows:
        k = str(r[0] or "").strip()
        if k.startswith("Date") and "date" not in rec:
            rec["date"] = _date(r[2])
        elif k.startswith("N.A.V. per Unit"):
            rec["nav_per_unit"] = _num(r[2])
        elif k.startswith("Total Units Outstanding (Fund Total)") or (k.startswith("Total Units Outstanding") and "units_outstanding" not in rec):
            rec["units_outstanding"] = _num(r[2])
        elif k.startswith("Asset Under Management (Fund Total)") or (k.startswith("Asset Under Management") and "aum_hkd" not in rec):
            rec["aum_hkd"] = _num(r[2])
        elif k.startswith("Premium / Discount"):
            rec["premium_discount_pct"] = _num(r[2])
        elif k == "Stock Code":
            on = True
        elif on and k and len(r) > 4 and r[4] is not None:
            basket.append({"code": k.zfill(5), "name": r[1], "shares_per_cu": float(r[4])})
        elif on and not k:
            on = False
    if not {"date", "nav_per_unit", "units_outstanding", "aum_hkd"} <= rec.keys():
        raise SourceError("TraHK summary workbook did not have the expected fields")
    return rec, pd.DataFrame(basket)


def trahk_day(d0: date, d1: date) -> list[tuple[dict, pd.DataFrame]]:
    out = []
    for f in trahk_filings(d0, d1):
        url = HKEXNEWS + f["FILE_LINK"]
        rec, b = parse_trahk(get(url, timeout=60).content)
        rec["url"] = url
        out.append((rec, b))
    return out


# ---------------------------------------------------------------- SFC short positions
def sfc_short_dates() -> list[pd.Timestamp]:
    html = get(SFC_SHORT_PAGE, timeout=60).text
    return sorted({pd.Timestamp(d) for d in re.findall(r"Short_Position_Reporting_Aggregated_Data_(\d{8})\.csv", html)})


def sfc_short(d: pd.Timestamp) -> pd.DataFrame:
    r = get(SFC_SHORT_CSV.format(d=d), timeout=60)
    text = r.content.decode("utf-8-sig")
    if not text.startswith("Date"):
        raise SourceError(f"SFC short-position file for {d:%Y-%m-%d} is not a CSV")
    s = pd.read_csv(io.StringIO(text))
    s.columns = ["date", "code", "name", "shares", "value"]
    s["date"] = pd.to_datetime(s["date"], format="%d/%m/%Y")
    s["code"] = s["code"].astype(str).str.zfill(5)
    for c in ("shares", "value"):
        s[c] = pd.to_numeric(s[c], errors="coerce")
    return s.dropna(subset=["shares", "value"]).astype({"shares": "int64", "value": "int64"})
