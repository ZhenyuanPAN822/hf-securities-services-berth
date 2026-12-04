"""Holdings and price history: the seed shipped with the repository plus observations collected since.

The HKEXnews search only looks back about twelve months and the HKEX quotation sheet about one month, so the
service keeps what it collects. Each day's files go to data/live/<dataset>/; readers merge them with the seed.
A day collected live replaces the same day in the seed.

Participant groups used across pages:
  CSDC      A00003, A00004   China Securities Depository and Clearing, holding for Southbound investors
  C00019    C00019           The Hongkong and Shanghai Banking Corporation (one custodian participant account)
  CUST      other custodian participants (C-prefixed IDs)
  BROKER    broker participants (B-prefixed IDs)
  OTHER_A   other A-prefixed participants (clearing houses, e.g. CSDC accounts for converted H shares)
  INVESTOR  investor participants (individuals and corporates holding directly in CCASS)
  OUTSIDE   issued shares of the listed class not held in CCASS (registered holders)
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from . import cache
from .http import NotFound, SourceError
from .paths import LIVE, SEED
from .sources import filings, hkex

GROUPS = ["C00019", "CSDC", "CUST", "BROKER", "OTHER_A", "INVESTOR", "OUTSIDE"]
CSDC_IDS = ("A00003", "A00004")
_lock = threading.RLock()
_memo: dict[str, tuple[float, object]] = {}


def _memo_get(key: str, ttl: float, fn):
    with _lock:
        hit = _memo.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    val = fn()
    with _lock:
        _memo[key] = (time.time(), val)
    return val


_KEPT = {
    "southbound": ("HKEX (HKEXnews)", "Stock Connect Southbound shareholding (all eligible securities)", "daily", "shares; % of issued",
                   "https://www3.hkexnews.hk/sdw/search/mutualmarket.aspx?t=hk"),
    "ccass": ("HKEX (HKEXnews)", "CCASS participant shareholding", "weekly and month end (tracked stocks); on request", "shares; % of issued",
              "https://www3.hkexnews.hk/sdw/search/searchsdw.aspx"),
    "prices": ("HKEX daily quotations; Yahoo Finance (secondary) before collection began", "Daily closing prices", "daily", "HK$",
               "https://www.hkex.com.hk/Market-Data/Statistics/Consolidated-Reports/Securities-Statistics-Archive/Trading_Value_Volume_And_Number_Of_Deals?sc_lang=en"),
}


def _note_kept(kind: str, last) -> None:
    prov, ds, cad, unit, url = _KEPT[kind]
    cache.note_source({"key": f"kept_{kind}", "provider": prov, "dataset": ds, "cadence": cad, "unit": unit, "url": url,
                       "as_of": pd.Timestamp(last).date().isoformat() if last is not None else None,
                       "retrieved_at": cache.now_iso(), "status": "ok"})


def invalidate() -> None:
    with _lock:
        _memo.clear()


def group_of(pid: str) -> str:
    if pid in CSDC_IDS:
        return "CSDC"
    if pid == "C00019":
        return "C00019"
    if pid.startswith("C"):
        return "CUST"
    if pid.startswith("B"):
        return "BROKER"
    if pid.startswith("A"):
        return "OTHER_A"
    return "INVESTOR"


# ---------------------------------------------------------------- prices
def prices() -> pd.DataFrame:
    """Long frame date, code, close, source ('hkex' or 'yahoo'). HKEX quotation sheets win over the secondary source."""
    def build():
        seed = pd.read_parquet(SEED / "prices.parquet").assign(source="yahoo")
        live = [pd.read_parquet(f) for f in sorted((LIVE / "quotes").glob("*.parquet"))] if (LIVE / "quotes").exists() else []
        hk = pd.read_parquet(SEED / "quotes.parquet") if (SEED / "quotes.parquet").exists() else pd.DataFrame()
        frames = [seed[["date", "code", "close", "source"]]]
        for x in ([hk] if len(hk) else []) + live:
            frames.append(x.assign(source="hkex")[["date", "code", "close", "source"]])
        df = pd.concat(frames, ignore_index=True)
        df["date"] = pd.to_datetime(df["date"])
        df = df.dropna(subset=["close"])
        df["rank"] = (df["source"] == "hkex").astype(int)
        df = df.sort_values(["code", "date", "rank"]).drop_duplicates(["code", "date"], keep="last").drop(columns="rank")
        return df.reset_index(drop=True)
    df = _memo_get("prices", 600, build)
    _note_kept("prices", df["date"].max())
    return df


def price_wide() -> pd.DataFrame:
    return _memo_get("price_wide", 600, lambda: prices().pivot(index="date", columns="code", values="close").sort_index())


def prices_on(d) -> pd.Series:
    """Last close on or before d for every code (stale by at most 10 calendar days)."""
    w = price_wide()
    d = pd.Timestamp(d)
    sub = w.loc[(w.index <= d) & (w.index > d - pd.Timedelta(days=10))]
    return sub.ffill().iloc[-1] if len(sub) else pd.Series(dtype=float)


def price_source_note(d) -> str:
    p = prices()
    sub = p[p["date"] == pd.Timestamp(d)]
    return "hkex" if len(sub) and (sub["source"] == "hkex").mean() > 0.5 else "yahoo"


# ---------------------------------------------------------------- Southbound
def southbound() -> pd.DataFrame:
    """Long frame date, code, name, holding, pct (of issued shares of the class)."""
    def build():
        frames = [pd.read_parquet(SEED / "southbound.parquet")]
        d = LIVE / "southbound"
        if d.exists():
            frames += [pd.read_parquet(f) for f in sorted(d.glob("*.parquet"))]
        df = pd.concat(frames, ignore_index=True)
        df["date"] = pd.to_datetime(df["date"])
        return df.drop_duplicates(["date", "code"], keep="last").sort_values(["date", "code"]).reset_index(drop=True)
    df = _memo_get("southbound", 600, build)
    _note_kept("southbound", df["date"].max())
    return df


def collect_southbound(day: date | None = None) -> int:
    """Fetch one day of Southbound shareholding and store it. Returns rows stored (0 if the day was already stored)."""
    day = day or date.today()
    shown, rows = hkex.southbound(day.strftime("%Y/%m/%d"))
    if not rows or not shown:
        raise SourceError("Southbound shareholding: empty result")
    d = datetime.strptime(shown, "%Y/%m/%d").date()
    out = LIVE / "southbound" / f"{d:%Y%m%d}.parquet"
    if out.exists():
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows).assign(date=pd.Timestamp(d))
    df.to_parquet(out)
    invalidate()
    return len(df)


# ---------------------------------------------------------------- CCASS
def ccass() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(participants, summary). participants: date, code, pid, pname, shares, pct.
    summary: date, code, issued, intermediaries, investor_consenting, investor_nonconsenting, total_ccass."""
    def build():
        parts = [pd.read_parquet(SEED / "ccass.parquet")]
        summ = [pd.read_parquet(SEED / "ccass_summary.parquet")]
        d = LIVE / "ccass"
        if d.exists():
            for f in sorted(d.glob("*/*.json")):
                try:
                    j = json.loads(f.read_text())
                except ValueError:
                    continue
                day = pd.Timestamp(datetime.strptime(j["shown"], "%Y/%m/%d"))
                parts.append(pd.DataFrame(j["participants"]).assign(date=day, code=j["code"]))
                summ.append(pd.DataFrame([{k: j.get(k) for k in ("code", "issued", "intermediaries", "investor_consenting",
                                                                  "investor_nonconsenting", "total_ccass")}]).assign(date=day))
        p = pd.concat(parts, ignore_index=True)
        s = pd.concat(summ, ignore_index=True)
        p["date"], s["date"] = pd.to_datetime(p["date"]), pd.to_datetime(s["date"])
        p = p.drop_duplicates(["date", "code", "pid"], keep="last")
        s = s.drop_duplicates(["date", "code"], keep="last")
        return p.reset_index(drop=True), s.reset_index(drop=True)
    out = _memo_get("ccass", 600, build)
    _note_kept("ccass", out[1]["date"].max())
    return out


def data_stamp() -> str:
    """Short fingerprint of the stored CCASS and Southbound data. Cache keys of results built on them include it,
    so a filled-in snapshot or a new day recomputes the pages, the comparisons and the model cards together."""
    _, s = ccass()
    sb = southbound()
    return f"c{len(s)}_{s['date'].max():%Y%m%d}_s{sb['date'].max():%Y%m%d}"


def ccass_dates() -> list[pd.Timestamp]:
    """Dates with a full snapshot of the tracked universe (at least 90% of it)."""
    _, s = ccass()
    n = len(universe())
    counts = s.groupby("date")["code"].nunique()
    return sorted(counts[counts >= 0.9 * n].index)


def universe() -> pd.DataFrame:
    """Tracked stocks: the 150 largest Southbound-eligible stocks by market value at the 3 Dec 2026 close; the list is fixed."""
    return _memo_get("universe", 3600, lambda: pd.read_parquet(SEED / "universe.parquet"))


def ccass_groups(dates=None, codes=None) -> pd.DataFrame:
    """Shares by date, code and participant group; groups sum to the issued shares of the listed class."""
    p, s = ccass()
    if dates is not None:
        dates = pd.to_datetime(list(dates))
        p, s = p[p["date"].isin(dates)], s[s["date"].isin(dates)]
    if codes is not None:
        p, s = p[p["code"].isin(codes)], s[s["code"].isin(codes)]
    p = p.assign(group=[group_of(x) for x in p["pid"]])
    g = p.groupby(["date", "code", "group"], as_index=False)["shares"].sum()
    inv = s.assign(group="INVESTOR", shares=s[["investor_consenting", "investor_nonconsenting"]].fillna(0).sum(axis=1))
    out = s.assign(group="OUTSIDE", shares=(s["issued"] - s["total_ccass"].fillna(0)).clip(lower=0))
    g = pd.concat([g, inv[["date", "code", "group", "shares"]], out[["date", "code", "group", "shares"]]], ignore_index=True)
    g = g.groupby(["date", "code", "group"], as_index=False)["shares"].sum()
    return g.merge(s[["date", "code", "issued"]], on=["date", "code"], how="left")


def stock_snapshot(code: str, day: str) -> dict:
    """Participants of one stock on one day, from the stored history or fetched from HKEXnews and kept."""
    code = str(code).zfill(5)
    d = pd.Timestamp(day)
    p, s = ccass()
    hit = s[(s["code"] == code) & (s["date"] == d)]
    if len(hit):
        r = hit.iloc[0]
        parts = p[(p["code"] == code) & (p["date"] == d)]
        return {"code": code, "shown": d.strftime("%Y/%m/%d"), "issued": r["issued"], "total_ccass": r["total_ccass"],
                "investor_consenting": r["investor_consenting"], "investor_nonconsenting": r["investor_nonconsenting"],
                "intermediaries": r["intermediaries"], "participants": parts[["pid", "pname", "shares", "pct"]].to_dict("records"),
                "stored": True}

    def fetch():
        j = hkex.ccass(code, d.strftime("%Y/%m/%d"))
        if not j["participants"]:
            raise NotFound(f"HKEXnews has no CCASS holdings for {code} on {d.date()}.")
        shown = datetime.strptime(j["shown"], "%Y/%m/%d")
        f = LIVE / "ccass" / f"{shown:%Y%m%d}" / f"{code}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(j))
        invalidate()
        return j
    j = cache.cached(cache.safe_key("ccass_stock", code, d.strftime("%Y%m%d")), 24 * 365, fetch, kind="json", registry=False,
                     provider="HKEX", dataset=f"CCASS shareholding {code}")
    return dict(j, stored=False)


def collect_ccass_snapshot(day: date | None = None, codes: list[str] | None = None, pause: float = 0.8) -> int:
    """Fetch the tracked universe for one day (about two requests a second at most). Resumable."""
    day = day or date.today()
    search = hkex.Search(pause=pause)
    codes = codes or list(universe()["code"])
    n = 0
    for c in codes:
        j = hkex.ccass(c, day.strftime("%Y/%m/%d"), search)
        if not j["shown"] or not j["participants"]:
            continue
        shown = datetime.strptime(j["shown"], "%Y/%m/%d")
        f = LIVE / "ccass" / f"{shown:%Y%m%d}" / f"{c}.json"
        if f.exists():
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(j))
        n += 1
    invalidate()
    return n


def collect_quotes(day: date | None = None) -> int:
    day = day or date.today()
    q = hkex.quotes(day.strftime("%y%m%d"))
    df = pd.DataFrame([{"code": k, **v} for k, v in q.items()]).assign(date=pd.Timestamp(day))
    out = LIVE / "quotes" / f"{day:%Y%m%d}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out)
    invalidate()
    return len(df)


def collect_trahk(day: date | None = None, lookback: int = 7) -> int:
    """Tracker Fund summary workbooks filed in the last `lookback` days that are not stored yet: NAV record and
    creation basket per dealing day, in data/live/trahk/."""
    day = day or date.today()
    folder = LIVE / "trahk"
    folder.mkdir(parents=True, exist_ok=True)
    n = 0
    for rec, b in filings.trahk_day(day - timedelta(days=lookback), day):
        d = rec["date"]
        f = folder / f"{d:%Y%m%d}_nav.parquet"
        if f.exists():
            continue
        if not b.empty:
            b.assign(filed=d)[["filed", "code", "name", "shares_per_cu"]].to_parquet(folder / f"{d:%Y%m%d}_basket.parquet")
        pd.DataFrame([rec])[["date", "nav_per_unit", "units_outstanding", "aum_hkd", "premium_discount_pct", "url"]].to_parquet(f)
        n += 1
    invalidate()
    return n


def collect_shorts() -> int:
    """SFC weekly short-position files after the latest week held, in data/live/short/."""
    have = set(pd.read_parquet(SEED / "short_positions.parquet", columns=["date"])["date"].unique())
    folder = LIVE / "short"
    folder.mkdir(parents=True, exist_ok=True)
    have |= {pd.Timestamp(f.stem) for f in folder.glob("*.parquet")}
    latest = max(have)
    n = 0
    for d in filings.sfc_short_dates():
        if d <= latest or d in have:
            continue
        filings.sfc_short(d).to_parquet(folder / f"{d:%Y%m%d}.parquet")
        n += 1
    invalidate()
    return n


def live_frames(sub: str, pattern: str = "*.parquet") -> list[pd.DataFrame]:
    folder = LIVE / sub
    return [pd.read_parquet(f) for f in sorted(folder.glob(pattern))] if folder.exists() else []


# ---------------------------------------------------------------- derived
def issued_estimates() -> pd.Series:
    """Issued shares of the listed class per code: CCASS summary where available (latest), otherwise implied by
    Southbound holding / percentage at the observation with the largest percentage (smallest rounding error;
    percentages are published to two decimals, so codes never above 0.5% are left out)."""
    def build():
        sb = southbound()
        ok = sb[sb["pct"] > 0].assign(issued=lambda x: x["holding"] / (x["pct"] / 100))
        best = ok.sort_values("pct").groupby("code").tail(1).set_index("code")
        est = best.loc[best["pct"] >= 0.5, "issued"]
        _, s = ccass()
        latest = s.sort_values("date").groupby("code").tail(1).set_index("code")["issued"].dropna()
        est = est.drop(latest.index, errors="ignore")
        return pd.concat([latest, est])
    return _memo_get("issued", 600, build)


def names() -> pd.Series:
    def build():
        sb = southbound().sort_values("date").groupby("code").tail(1).set_index("code")["name"]
        u = universe().set_index("code")["name"]
        return pd.concat([sb, u[~u.index.isin(sb.index)]])
    return _memo_get("names", 3600, build)


def ago(days: int) -> date:
    return date.today() - timedelta(days=days)


_ACRONYMS = {"HSBC", "BOCI", "UBS", "BNP", "AIA", "BYD", "CK", "CLP", "HKEX", "CNOOC", "ICBC", "CCB", "BOC", "CITIC", "JD", "NIO", "XPENG", "ZTE", "CMB", "CSPC", "SMIC",
             "HK", "PICC", "CPIC", "WH", "ENN", "BOCHK", "CR", "CM", "CSOP", "ETF", "HSI", "HS", "MTR", "SITC", "GCL", "TCL", "CGN", "BBMG", "SF", "SH", "SZ", "ANTA",
             "MSCI", "FTSE", "CSI", "ESG", "AI", "US", "APAC", "ASEAN", "AAC", "SCE", "CMOC", "CRRC", "COSCO", "CSSC", "CIMC", "CMGE", "CNGR", "COFCO", "CMBC",
             "FIH", "EC", "DFZQ", "BAIC", "CALB", "BOE", "AK", "CIG", "ASMPT", "HKBN", "PCCW", "IGG", "IFBH", "SICC", "TVB", "MMG", "MGM", "KWG", "KLN", "HKR",
             "HBM", "HC", "SG", "SJM", "SSY", "SY", "JST", "JW", "JS", "JF", "DL", "DPC", "FWD", "GF", "CF", "CTF", "CTG", "XLX", "CSC", "CMS", "TYK", "REIT",
             "HKD", "USD", "RMB", "II", "III", "HQVT", "SDMC", "JNBY", "MOG", "BOCOM", "KE", "IMAX", "HUTCHMED", "GOGOX", "CNC", "HSCEI", "UBS", "CICC"}
# Brand spellings that title case gets wrong.
_SPECIAL = {"ISHARES": "iShares", "CHINAAMC": "ChinaAMC", "PETROCHINA": "PetroChina", "NETEASE": "NetEase", "NETDRAGON": "NetDragon",
            "SMARTONE": "SmarTone", "SUNEVISION": "SUNeVision", "MIXC": "MixC", "JD.COM": "JD.com", "FS.COM": "FS.com", "HK.AI": "HK.ai",
            "AVICHINA": "AviChina", "ASIAINFO": "AsiaInfo", "MICROPORT": "MicroPort", "IDREAMSKY": "iDreamSky", "SENSETIME": "SenseTime",
            "INNOCARE": "InnoCare", "GENSCRIPT": "GenScript", "ROBOSENSE": "RoboSense", "BEONE": "BeOne", "CANSINO": "CanSino", "CARSGEN": "CARsgen",
            "MEDSCI": "MedSci", "NAGACORP": "NagaCorp", "OMNIVISION": "OmniVision", "GIGADEVICE": "GigaDevice", "ITECH": "iTech", "SOES": "SOEs",
            "SKY": "Sky", "XIAOMI": "Xiaomi", "HONGKONG": "Hongkong", "CO.LTD": "", "S&P": "S&P"}
_SMALL = {"AND", "OF", "THE", "FOR", "IN", "ON", "WITH", "AT", "DE", "TO"}
_SUFFIXES = (" - H SHARES", " -H SHARES", " CO., LTD.", " CO.,LTD.", " CO., LTD", " CO.,LTD", " CO.LTD", " CO., LIMITED",
             " COMPANY LIMITED", " LIMITED", " LTD.", " LTD", " INC.", " INC", " PLC", " -SW", " -W", " -B", " -S", " -R", " - SW", " - W", " - B", " - S", " CO")
_TRAILERS = re.compile(r"(\s*-\s*HKD (TRADED (UNITS|SHARES)|COUNTER)|\s*-\s*(OLD|TEMPORARY COUNTER|\d+)|\s*,\s*THE)\s*$")


def _word(part: str, first: bool) -> str:
    """One word (or one side of a hyphen) of an upper-case HKEX name, in the case it is usually written."""
    core = part.strip("().,'")
    if not core:
        return part
    lead, trail = part[: part.index(core)], part[part.index(core) + len(core):]
    if core in _SPECIAL:
        w = _SPECIAL[core]
    elif core in _ACRONYMS or re.fullmatch(r"([A-Z]\.)+[A-Z]?\.?", core) or ("&" in core and len(core) <= 5):
        w = core
    elif len(core) <= 3 and core.isalpha() and not any(v in core for v in "AEIOU"):
        w = core
    elif core in _SMALL and not first:
        w = core.lower()
    else:
        i = next((k for k, ch in enumerate(core) if ch.isalpha()), 0)
        w = core[:i] + core[i:].capitalize()
    return lead + w + trail


def short_name(name: str) -> str:
    """Readable company or fund name: legal suffixes and counter labels dropped, title case with the usual spelling of
    acronyms and brands (HSBC, MSCI, iShares, ChinaAMC), and "and" / "of" in lower case."""
    if not isinstance(name, str) or not name:
        return str(name)
    n = name.strip().upper().replace(" LTD '", " '")
    changed = True
    while changed:
        changed = False
        m = _TRAILERS.search(n)
        if m and m.start() > 0:
            n = n[: m.start()].strip()
            changed = True
        for suf in _SUFFIXES:
            if n.endswith(suf):
                n = n[: -len(suf)].strip()
                changed = True
        if n != n.rstrip(" ,."):
            n = n.rstrip(" ,.")
            changed = True
    words = []
    for k, w in enumerate(n.split()):
        parts = w.split("-")
        words.append("-".join(_word(p, first=(k == 0 and j == 0)) for j, p in enumerate(parts)))
    out = " ".join(x for x in words if x)
    return out + "." if out.endswith(" N.A") else out
