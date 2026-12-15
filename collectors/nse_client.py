"""Minimal, polite client for NSE website JSON (no official public API).
NSE needs a browser-like session cookie, obtained by loading a page first."""
import time
from datetime import datetime

import requests

import config

BASE = "https://www.nseindia.com"
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": f"{BASE}/market-data/all-upcoming-issues-ipo",
}

_session = None
_down_reason = None      # set when NSE is unreachable, so the rest of the run skips quickly


class NSEUnavailable(Exception):
    pass


def session():
    global _session
    if _session is None:
        s = requests.Session()
        s.headers.update(HEADERS)
        s.get(f"{BASE}/market-data/all-upcoming-issues-ipo", timeout=config.REQUEST_TIMEOUT)
        _session = s
    return _session


def _reset():
    global _session
    _session = None


def get(url, timeout=None, retries=3):
    """GET with retries (pauses 5s, 20s) and a fresh session after failures.
    After repeated connection failures NSE is marked down for this run."""
    global _down_reason
    if _down_reason:
        raise NSEUnavailable(f"NSE unreachable earlier in this run ({_down_reason})")
    last = None
    for attempt in range(retries):
        try:
            time.sleep(config.REQUEST_PAUSE_SECONDS)
            r = session().get(url, timeout=timeout or config.REQUEST_TIMEOUT)
            if r.status_code in (401, 403) and attempt < retries - 1:   # stale cookie
                _reset()
                continue
            return r
        except (requests.ConnectionError, requests.Timeout) as e:
            last = e
            _reset()
            if attempt < retries - 1:
                time.sleep((5, 20)[min(attempt, 1)])
    _down_reason = type(last).__name__
    raise NSEUnavailable(f"NSE not reachable after {retries} attempts: {last}")


def get_json(path):
    r = get(BASE + path)
    r.raise_for_status()
    return r.json()


def website_blocked(timeout=20):
    """Return a reason if NSE's website refuses automated requests (bot protection), else None.
    Since Dec 2026 www.nseindia.com redirects to www.nseindia.in, which answers 403 "Access Denied"
    to scripts. The archive server (nsearchives.nseindia.com: RHP / anchor files) still works."""
    try:
        r = requests.get(f"{BASE}/market-data/all-upcoming-issues-ipo", headers=HEADERS, timeout=timeout)
    except requests.RequestException:
        return None                      # network problem, handled elsewhere
    if r.status_code in (401, 403):
        host = r.url.split("/")[2]
        return f"NSE website ({host}) answers {r.status_code} Access Denied to automated requests"
    return None


def is_up(timeout=8) -> bool:
    try:
        return requests.get(BASE, headers=HEADERS, timeout=timeout).status_code < 500
    except requests.RequestException:
        return False


def parse_date(s):
    """'26-Nov-2026', '23-NOV-2026', '2026-11-26 00:00:00' -> '2026-11-26'."""
    if not s:
        return None
    s = str(s).strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d-%m-%Y", "%d %b %Y"):
        try:
            return datetime.strptime(s.title() if "%b" in fmt else s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def to_float(s):
    try:
        return float(str(s).replace(",", "").replace("Rs.", "").strip())
    except (TypeError, ValueError):
        return None


def parse_price_band(s):
    """'Rs.181 to Rs.191' -> (181, 191); 'Rs.99' -> (99, 99)."""
    if not s:
        return None, None
    parts = [to_float(p) for p in str(s).replace("Rs.", "").split("to")]
    parts = [p for p in parts if p is not None]
    if not parts:
        return None, None
    return min(parts), max(parts)
