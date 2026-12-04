"""HKMA public API (https://apidocs.hkma.gov.hk). JSON, paginated, no key."""
from __future__ import annotations

import time

import pandas as pd

from .. import cache
from ..http import SourceError, get

BASE = "https://api.hkma.gov.hk/public/"
INTERBANK = "market-data-and-statistics/daily-monetary-statistics/daily-figures-interbank-liquidity"
DEPOSITS_CCY = "market-data-and-statistics/monthly-statistical-bulletin/banking/customer-deposits-by-currency"


def pull(path: str, params: dict | None = None, page: int = 1000, maxrec: int = 200_000) -> list[dict]:
    out, off = [], 0
    while True:
        p = {"pagesize": page, "offset": off, **(params or {})}
        j = get(BASE + path, params=p, timeout=60).json()
        if not j.get("header", {}).get("success"):
            raise SourceError(f"HKMA API {path}: {j.get('header')}")
        recs = j["result"]["records"]
        out += recs
        if len(recs) < page or len(out) >= maxrec:
            return out
        off += page
        time.sleep(0.2)


def interbank_daily() -> pd.DataFrame:
    """Daily interbank liquidity: HIBOR fixings, aggregate balance, base rate. Index: date."""
    def fetch():
        df = pd.DataFrame(pull(INTERBANK))
        df["date"] = pd.to_datetime(df["end_of_date"])
        df = df.drop(columns=["end_of_date"]).set_index("date").sort_index()
        return df.apply(pd.to_numeric, errors="coerce")
    return cache.cached("hkma_interbank_daily", 12, fetch, provider="Hong Kong Monetary Authority",
                        dataset="Daily figures of interbank liquidity (HIBOR, aggregate balance, base rate)",
                        cadence="daily", unit="% p.a.; HK$ million", url=BASE + INTERBANK)


def deposits_by_currency() -> pd.DataFrame:
    """Customer deposits of all authorized institutions by currency, HK$ million. Index: month end."""
    def fetch():
        df = pd.DataFrame(pull(DEPOSITS_CCY))
        df["date"] = pd.to_datetime(df["end_of_month"]) + pd.offsets.MonthEnd(0)
        df = df.drop(columns=["end_of_month"]).set_index("date").sort_index()
        return df.apply(pd.to_numeric, errors="coerce")
    return cache.cached("hkma_deposits_by_currency", 24, fetch, provider="Hong Kong Monetary Authority",
                        dataset="Customer deposits by currency (all authorized institutions)", cadence="monthly",
                        unit="HK$ million", url=BASE + DEPOSITS_CCY)


MSB = "market-data-and-statistics/monthly-statistical-bulletin/"


def _monthly(path: str, col: str, params: dict | None = None) -> pd.Series:
    df = pd.DataFrame(pull(MSB + path, params))
    s = pd.Series(pd.to_numeric(df[col], errors="coerce").values, index=pd.to_datetime(df["end_of_month"].str[:7]) + pd.offsets.MonthEnd(0))
    return s.dropna().groupby(level=0).first().sort_index()


def composite_rate() -> pd.DataFrame:
    """Composite interest rate of retail banks' HKD interest-rate-sensitive liabilities, % p.a., end of month
    (MSB table 6.5). Two segments: the original basis to May 2019 and the IRRBB basis from June 2019, which the
    HKMA says is not strictly comparable. Column `basis` marks the segment."""
    def fetch():
        old = _monthly("er-ir/composite-ir", "interest_rate", {"segment": "old"})
        new = _monthly("er-ir/composite-ir", "interest_rate", {"segment": "new"})
        old = old[old.index < new.index.min()]
        return pd.DataFrame({"rate": pd.concat([old, new]), "basis": ["old"] * len(old) + ["new"] * len(new)})
    return cache.cached("hkma_composite_rate", 24, fetch, provider="Hong Kong Monetary Authority",
                        dataset="Composite interest rate (Monthly Statistical Bulletin table 6.5)", cadence="monthly",
                        unit="% p.a.", url=BASE + MSB + "er-ir/composite-ir")


def hibor_monthly() -> pd.DataFrame:
    """HKAB HIBOR fixings, monthly averages of daily fixings, % p.a. (MSB table 6.3.2)."""
    def fetch():
        df = pd.DataFrame(pull(MSB + "er-ir/hk-interbank-ir-periodaverage", {"segment": "hibor.fixing"}))
        idx = pd.to_datetime(df["end_of_month"].str[:7]) + pd.offsets.MonthEnd(0)
        out = pd.DataFrame({k: pd.to_numeric(df[c], errors="coerce").values for k, c in
                            {"on": "ir_overnight", "1m": "ir_1m", "3m": "ir_3m", "12m": "ir_12m"}.items() if c in df}, index=idx)
        return out.groupby(level=0).first().sort_index()
    return cache.cached("hkma_hibor_monthly", 24, fetch, provider="Hong Kong Monetary Authority",
                        dataset="HIBOR fixings, monthly averages (Monthly Statistical Bulletin table 6.3.2)", cadence="monthly",
                        unit="% p.a.", url=BASE + MSB + "er-ir/hk-interbank-ir-periodaverage")
