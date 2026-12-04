"""HKEX public data: CCASS participant shareholding, Stock Connect Southbound shareholding, daily quotations.

CCASS and Southbound come from the HKEXnews shareholding disclosure search (an ASP.NET form). The search looks
back about twelve months; one request returns one stock on one day (CCASS) or every eligible stock on one day
(Southbound). A date that is not a trading day returns the previous trading day, which is read back from the form.
The daily quotation sheet keeps about one month of files.
"""
from __future__ import annotations

import html
import random
import re
import threading
import time

import requests
from bs4 import BeautifulSoup

from ..http import SourceError

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"}
CCASS_URL = "https://www3.hkexnews.hk/sdw/search/searchsdw.aspx"
SB_URL = "https://www3.hkexnews.hk/sdw/search/mutualmarket.aspx?t=hk"
QUOTE_URL = "https://www.hkex.com.hk/eng/stat/smstat/dayquot/d{yymmdd}e.htm"
_gate = threading.Semaphore(2)   # at most two searches in flight from this process


def _num(s: str | None) -> float | None:
    if s is None:
        return None
    s = s.replace(",", "").replace("%", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _cell(td) -> str:
    m = td.select_one(".mobile-list-body")
    return (m or td).get_text(" ", strip=True)


class Search:
    """One session against the disclosure search. Not shared between threads."""

    def __init__(self, pause: float = 0.6):
        self.s = requests.Session()
        self.s.trust_env = False
        self.s.headers.update(UA)
        self.pause = pause
        self.forms: dict[str, dict] = {}

    def _form(self, url: str) -> dict:
        if url not in self.forms:
            r = self.s.get(url, timeout=60)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "lxml")
            self.forms[url] = {i.get("name"): i.get("value", "") for i in soup.select("input[name]")}
        return dict(self.forms[url])

    def post(self, url: str, fields: dict) -> BeautifulSoup:
        last = None
        for attempt in range(4):
            try:
                with _gate:
                    form = self._form(url)
                    form.update(fields)
                    form["__EVENTTARGET"] = "btnSearch"
                    r = self.s.post(url, data=form, timeout=90)
                    r.raise_for_status()
                    time.sleep(self.pause + random.random() * 0.3)
                return BeautifulSoup(r.text, "lxml")
            except Exception as exc:  # network hiccup or expired form state: fetch a fresh form and retry
                last = exc
                self.forms.pop(url, None)
                time.sleep(2 * (attempt + 1))
        raise SourceError(f"HKEXnews search: {type(last).__name__}")


def _shown(soup) -> str | None:
    el = soup.select_one("#txtShareholdingDate")
    return el.get("value") if el else None


def southbound(date: str, search: Search | None = None) -> tuple[str | None, list[dict]]:
    """date 'YYYY/MM/DD' -> (date shown, [{code, name, holding, pct}]) for every Southbound-eligible security."""
    search = search or Search()
    soup = search.post(SB_URL, {"txtShareholdingDate": date})
    rows = []
    for tr in soup.select("#mutualmarket-result tbody tr") or soup.select("tbody tr"):
        tds = tr.select("td")
        if len(tds) < 4:
            continue
        rows.append({"code": _cell(tds[0]).zfill(5), "name": _cell(tds[1]), "holding": _num(_cell(tds[2])),
                     "pct": _num(_cell(tds[3]))})
    return _shown(soup), rows


def ccass(code: str, date: str, search: Search | None = None) -> dict:
    """One stock on one day: participants with holdings, plus the summary block (issued, investor participants)."""
    search = search or Search()
    soup = search.post(CCASS_URL, {"txtShareholdingDate": date, "txtStockCode": str(code).zfill(5)})
    summ = {}
    for blk in soup.select(".ccass-search-summary-table .ccass-search-datarow"):
        cat = blk.select_one(".summary-category")
        vals = [v.get_text(" ", strip=True) for v in blk.select(".value")]
        if cat:
            summ[cat.get_text(" ", strip=True)] = vals
    issued = soup.select_one(".summary-value")
    rows = []
    for tr in soup.select("#pnlResultNormal tbody tr") or soup.select("tbody tr"):
        tds = tr.select("td")
        if len(tds) < 5:
            continue
        rows.append({"pid": _cell(tds[0]), "pname": _cell(tds[1]), "shares": _num(_cell(tds[3])),
                     "pct": _num(_cell(tds[4]))})
    name = soup.select_one("#txtStockName")
    first = lambda k: _num(summ[k][0]) if summ.get(k) else None
    return {"code": str(code).zfill(5), "shown": _shown(soup), "name": name.get("value") if name else None,
            "issued": _num(issued.get_text(" ", strip=True)) if issued else None,
            "intermediaries": first("Market Intermediaries"), "investor_consenting": first("Consenting Investor Participants"),
            "investor_nonconsenting": first("Non-consenting Investor Participants"), "total_ccass": first("Total"),
            "participants": rows}


# ---------------------------------------------------------------- daily quotations
_L1 = re.compile(r"^[ *#]{0,3}\s*(\d{1,5})\s+(.{1,16}?)\s+([A-Z]{3})\s+(\S+)\s+(\S+)\s+(\S+)\s+([\d,\-]+)\s*$")
_L2 = re.compile(r"^\s+(\S+)\s+(\S+)\s+(\S+)\s+([\d,\-]+)\s*$")


def parse_quotes(text: str) -> dict[str, dict]:
    """Quotation section of dYYMMDDe.htm -> {code: {name, currency, prev_close, close, shares_traded, turnover}}.
    Each security takes two lines: code, name, currency, previous close, ask, high, shares traded; then close, bid, low, turnover."""
    text = html.unescape(text)
    start = text.find('name = "quotations"')
    end = text.find("SALES RECORD", start)
    lines = text[start:end if end > 0 else None].splitlines()
    out = {}
    for i, ln in enumerate(lines[:-1]):
        m = _L1.match(ln)
        if not m:
            continue
        m2 = _L2.match(lines[i + 1])
        if not m2:
            continue
        out[m.group(1).zfill(5)] = {"name": m.group(2).strip(), "currency": m.group(3), "prev_close": _num(m.group(4)),
                                    "close": _num(m2.group(1)), "shares_traded": _num(m.group(7)), "turnover": _num(m2.group(4))}
    return out


def quotes(yymmdd: str) -> dict[str, dict]:
    r = requests.get(QUOTE_URL.format(yymmdd=yymmdd), headers=UA, timeout=120)
    if r.status_code != 200 or len(r.content) < 100_000:   # missing days come back as a small error page
        raise SourceError(f"HKEX daily quotations {yymmdd}: not available")
    q = parse_quotes(r.text)
    if len(q) < 500:
        raise SourceError(f"HKEX daily quotations {yymmdd}: unexpected layout")
    return q
