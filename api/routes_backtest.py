"""Backtest page: score vs listing-day return, decision-time view, and the estimate / signal tests."""
from functools import lru_cache

import pandas as pd
from fastapi import APIRouter, HTTPException

import config
from analysis.backtest import backtest_frame, band_summary
from api.common import clean, listing_sig, q
from database import get_conn

router = APIRouter(prefix="/api/backtest", tags=["backtest"])

DECISION_NEED = 30        # IPOs needed before the decision-time bands mean much
TREND_MIN = 10            # IPOs with a closing-day trend before the correlation is shown
GAIN_BUCKETS = ([-1000, 0, 10, 25, 1000], ["0% or less", "0–10%", "10–25%", "above 25%"])
INCLUDE = {"all", "live", "reconstructed"}


def _bucket_table(frame: pd.DataFrame, col: str, extremes: bool) -> list[dict]:
    """Group tested IPOs by their estimate (0% or less / 0–10% / 10–25% / above 25%) vs what happened."""
    bins, labels = GAIN_BUCKETS
    d = frame.copy()
    d["bucket"] = pd.cut(d[col], bins, labels=labels)
    g = d.groupby("bucket", observed=True)["actual"]
    out = pd.DataFrame({"ipos": g.size(), "in_profit_pct": g.apply(lambda r: round(100 * (r > 0).mean())),
                        "avg": g.mean().round(1), "median": g.median().round(1)})
    if extremes:
        out["worst"] = g.min().round(1)
        out["best"] = g.max().round(1)
    out = out.reset_index()
    out["bucket"] = out["bucket"].astype(str)
    return clean(out)


@lru_cache(maxsize=4)
def _expected_test(sig):
    """Time-ordered test of the expected-listing-gain estimate, with every tested IPO."""
    from analysis.expected_gain import leave_one_out, test_summary
    with get_conn() as conn:
        lo = leave_one_out(conn)
    if lo.empty:
        return None
    return clean(test_summary(lo) | {"buckets": _bucket_table(lo, "estimate", True),
                                     "frame": lo})


@lru_cache(maxsize=4)
def _similar_test(sig):
    """Leave-one-out test of the similar-IPO estimate, with every tested IPO."""
    from analysis.similar_ipos import leave_one_out
    with get_conn() as conn:
        lo = leave_one_out(conn)
    if lo.empty:
        return None
    inside = ((lo.actual >= lo.estimate_low) & (lo.actual <= lo.estimate_high)).mean() * 100
    return clean({"n": len(lo), "corr": lo[["estimate_median", "actual"]].corr(method="spearman").iloc[0, 1],
                  "inside": inside,
                  "buckets": _bucket_table(lo, "estimate_median", False),
                  "frame": lo})


@router.get("/final")
def final(include: str = "all"):
    """Last score recorded before each listing (after bidding closed) vs listing-day return."""
    if include not in INCLUDE:
        raise HTTPException(400, f"include must be one of {sorted(INCLUDE)}")
    with get_conn() as conn:
        df = backtest_frame(conn)
    if df.empty:
        return {"available": False, "has_any": False}
    recon = {r["ipo_id"] for r in q("SELECT DISTINCT ipo_id FROM score_snapshot WHERE rationale LIKE '[Reconstructed%'")}
    df["reconstructed"] = df["ipo_id"].isin(recon)
    if include == "live":
        df = df[~df["reconstructed"]]
    elif include == "reconstructed":
        df = df[df["reconstructed"]]
    return clean({"available": not df.empty, "has_any": True, "summary": band_summary(df), "rows": df})


@router.get("/decision")
def decision():
    """Score as seen on the last bidding afternoon (config.DECISION_WINDOW) vs listing-day return."""
    from analysis.backtest import decision_frame
    with get_conn() as conn:
        ddf = decision_frame(conn)
    out = {"need": DECISION_NEED, "trend_min": TREND_MIN, "window": config.DECISION_WINDOW, "n": len(ddf)}
    if ddf.empty:
        return clean(out | {"available": False})
    same = float((ddf["band"] == ddf["final_band"]).mean() * 100)
    tdf = ddf.dropna(subset=["qib_jump_today", "listing_day_return_percent"])
    trend = {"n": len(tdf)}
    if len(tdf) >= TREND_MIN:
        cor = lambda col: tdf[[col, "listing_day_return_percent"]].corr(method="spearman").iloc[0, 1]
        trend |= {"level_corr": cor("qib_at_decision"), "jump_corr": cor("qib_jump_today")}
    return clean(out | {"available": True, "summary": band_summary(ddf), "band_unchanged_pct": same,
                        "trend": trend, "rows": ddf.drop(columns=["ipo_id"])})


@router.post("/rebuild")
def rebuild():
    """Rebuild reconstructed (historical) scores, e.g. after approving anchor matches."""
    from backfill_history import rescore_reconstructed
    with get_conn() as conn:
        n = rescore_reconstructed(conn)
    return {"rebuilt": n}


@router.get("/expected-test")
def expected_test():
    return {"result": _expected_test(listing_sig())}


@router.get("/similar-test")
def similar_test():
    return {"result": _similar_test(listing_sig())}


@router.get("/checks")
def checks():
    """Cash-flow and OFS checks (not in the score yet): flagged vs not flagged, relative to the score band."""
    from analysis.signal_test import check_frame, check_summary
    with get_conn() as conn:
        cf = check_frame(conn)
    if cf.empty:
        return {"available": False}
    return clean({"available": True, "summary": check_summary(cf), "rows": cf.drop(columns=["ipo_id"])})
