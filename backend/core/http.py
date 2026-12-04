"""Shared HTTP session with retries."""
import os
import time

import requests

USER_AGENT = "Mozilla/5.0 (compatible; MarketDataClient/1.0)"


class SourceError(RuntimeError):
    """A data provider could not be reached or returned something unusable."""


class NotFound(LookupError):
    """The requested code or date is not in the data (answered with 404 and a readable message)."""


class BadInput(ValueError):
    """A form value the service cannot read (answered with 422 and a readable message)."""


def session() -> requests.Session:
    s = requests.Session()
    # Direct connections by default; BERTH_USE_ENV_PROXY=1 honours HTTP(S)_PROXY.
    s.trust_env = os.environ.get("BERTH_USE_ENV_PROXY") == "1"
    s.headers["User-Agent"] = USER_AGENT
    return s


def get(url: str, *, params=None, headers=None, timeout=45, retries=6, stream=False) -> requests.Response:
    last = None
    for attempt in range(retries):
        try:
            r = session().get(url, params=params, headers=headers, timeout=timeout, stream=stream)
            if r.status_code == 429:  # rate limited: honour Retry-After, otherwise back off exponentially
                last = SourceError(f"HTTP 429 (rate limited) from {url.split('?')[0]}")
                wait = r.headers.get("Retry-After")
                time.sleep(min(float(wait), 60.0) if wait and wait.replace(".", "", 1).isdigit() else min(2.0 ** (attempt + 1), 40.0))
                continue
            if r.status_code in (500, 502, 503, 504):
                last = SourceError(f"HTTP {r.status_code} from {url.split('?')[0]}")
                time.sleep(0.8 * (attempt + 1))
                continue
            if r.status_code != 200:
                raise SourceError(f"HTTP {r.status_code} from {url.split('?')[0]}")
            return r
        except requests.RequestException as exc:
            last = SourceError(f"{type(exc).__name__} from {url.split('?')[0]}")
            time.sleep(0.8 * (attempt + 1))
    raise last or SourceError("request failed")
