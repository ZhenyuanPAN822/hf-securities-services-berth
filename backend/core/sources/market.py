"""Market prices from secondary sources and US reference rates.

Daily closes for Hong Kong stocks before the HKEX quotation sheets kept by this service come from the Yahoo
Finance chart API, a secondary source; pages that use them say so. SOFR comes from the Federal Reserve Bank
of New York.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from .. import cache
from ..http import get

SOFR_URL = "https://markets.newyorkfed.org/api/rates/secured/sofr/search.json"


def yahoo_closes(code: str, start: str, end: str) -> pd.DataFrame:
    p1 = int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp())
    p2 = int(datetime.fromisoformat(end).replace(tzinfo=timezone.utc).timestamp())
    sym = f"{int(code):04d}.HK"
    j = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}", params={"period1": p1, "period2": p2, "interval": "1d"},
            headers={"User-Agent": "Mozilla/5.0"}).json()
    r = j["chart"]["result"][0]
    ts, q = r.get("timestamp") or [], r["indicators"]["quote"][0]
    rows = [(datetime.fromtimestamp(t + 8 * 3600, timezone.utc).date().isoformat(), c, v)
            for t, c, v in zip(ts, q.get("close", []), q.get("volume", [])) if c is not None]
    df = pd.DataFrame(rows, columns=["date", "close", "volume"])
    df["date"] = pd.to_datetime(df["date"])
    df["code"] = str(code).zfill(5)
    return df


def sofr() -> pd.Series:
    def fetch():
        j = get(SOFR_URL, params={"startDate": "2015-01-01", "endDate": datetime.now().date().isoformat()}).json()
        df = pd.DataFrame(j["refRates"])[["effectiveDate", "percentRate"]]
        df.columns = ["date", "sofr"]
        df["date"] = pd.to_datetime(df["date"])
        return df.set_index("date").sort_index()
    return cache.cached("nyfed_sofr", 12, fetch, provider="Federal Reserve Bank of New York",
                        dataset="Secured Overnight Financing Rate (SOFR)", cadence="daily", unit="% p.a.", url=SOFR_URL)["sofr"]


EFFR_URL = "https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json"


def effr() -> pd.Series:
    """Effective federal funds rate, % p.a. Used for US overnight rates before SOFR was first published (3 Apr 2018)."""
    def fetch():
        j = get(EFFR_URL, params={"startDate": "2014-01-01", "endDate": "2018-12-31"}).json()
        df = pd.DataFrame(j["refRates"])[["effectiveDate", "percentRate"]]
        df.columns = ["date", "effr"]
        df["date"] = pd.to_datetime(df["date"])
        return df.set_index("date").sort_index()
    return cache.cached("nyfed_effr", 24 * 30, fetch, provider="Federal Reserve Bank of New York",
                        dataset="Effective federal funds rate (EFFR), 2014-2018", cadence="archive (used before April 2018)", unit="% p.a.", url=EFFR_URL)["effr"]
