"""Shared helpers: database access, JSON-safe conversion, cached tests."""
import json
import math
from datetime import date, datetime
from functools import lru_cache

import numpy as np
import pandas as pd
from fastapi import HTTPException

from database import get_conn, rows


def clean(o):
    """Make any result JSON-safe: DataFrames -> records, NaN/inf -> None, numpy -> Python."""
    if isinstance(o, pd.DataFrame):
        return [clean(r) for r in o.to_dict(orient="records")]
    if isinstance(o, pd.Series):
        return clean(o.to_list())
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, (datetime, date, pd.Timestamp)):
        return o.isoformat()
    if o is pd.NA or o is pd.NaT:
        return None
    return o


def q(sql, params=()) -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in rows(conn, sql, params)]


def one(sql, params=()) -> dict | None:
    r = q(sql, params)
    return r[0] if r else None


def jload(s, default=None):
    if not s:
        return default
    try:
        return json.loads(s)
    except (TypeError, ValueError):
        return default


def get_ipo(ipo_id: int) -> dict:
    ipo = one("SELECT * FROM ipo WHERE ipo_id=?", (ipo_id,))
    if not ipo:
        raise HTTPException(404, f"IPO {ipo_id} not found")
    return ipo


def listing_sig() -> tuple:
    # the sum of returns makes a corrected listing price (same count and date) refresh the caches too
    r = one("SELECT COUNT(*) AS n, MAX(listing_date) AS d, "
            "ROUND(SUM(COALESCE(listing_day_return_percent, 0)), 4) AS s FROM listing_result")
    return (r["n"], r["d"], r["s"])


def nse_page(sym: str) -> str:
    return f"https://www.nseindia.com/market-data/issue-information?symbol={sym}&series=EQ&type=Active"


@lru_cache(maxsize=4)
def similar_test(sig):
    """Leave-one-out test of the similar-IPO estimate (recomputed when listings change)."""
    from analysis.similar_ipos import leave_one_out
    with get_conn() as conn:
        lo = leave_one_out(conn)
    if lo.empty:
        return None
    inside = ((lo.actual >= lo.estimate_low) & (lo.actual <= lo.estimate_high)).mean() * 100
    return {"n": len(lo), "corr": lo[["estimate_median", "actual"]].corr(method="spearman").iloc[0, 1],
            "inside": inside}


@lru_cache(maxsize=4)
def expected_test(sig):
    """Time-ordered test of the expected-listing-gain estimate (recomputed when listings change)."""
    from analysis.expected_gain import leave_one_out, test_summary
    with get_conn() as conn:
        lo = leave_one_out(conn)
    return test_summary(lo) if not lo.empty else None


def in10(p: float) -> str:
    if p >= 0.95:
        return "more than 9 in 10"
    if p < 0.05:
        return "less than 1 in 10"
    return f"about {round(p * 10)} in 10"
