"""'Expected listing gain': a rough estimate, a likely range and the chance of listing in profit.

Estimate = average of two methods, both using only IPOs that listed before the date of the estimate:
  1. a formula fitted on past IPOs: listing gain ~ log QIB + log big HNI + log retail + log issue size
     (past gains capped at -40% / +80% while fitting, so a few extreme listings don't pull it around);
  2. the median listing gain of the 8 most similar past IPOs (analysis/similar_ipos.py).
Likely range = estimate + the formula's 15th-85th percentile misses on past IPOs: about 2 in 3 past
IPOs listed inside it. Chance of profit = share of past misses that, added to the formula, stay above 0.

Tested in time order (each IPO estimated only from IPOs listed before it closed), on the Backtest page.
While bidding is open the figures are partial: read it as "if it closed at today's figures".
A reference, not a prediction: market mood, valuation and news on listing day are not in it.
"""
import numpy as np
import pandas as pd

from analysis.similar_ipos import listed_pool, _neighbours, _features, summarize, K
from database import now

CLIP = (-40.0, 80.0)
RANGE_Q = (0.15, 0.85)
MIN_TRAIN = 30


def _x(qib, bhni, retail, size) -> np.ndarray | None:
    vals = [qib, bhni, retail, size]
    if any(v is None or pd.isna(v) or v < 0 for v in vals) or not size:
        return None
    return np.array([1.0, np.log10(1 + qib), np.log10(1 + bhni), np.log10(1 + retail), np.log10(size)])


def _train(pool: pd.DataFrame):
    t = pool.dropna(subset=["qib", "bhni", "retail", "issue_size_cr", "ret"])
    t = t[t["issue_size_cr"] > 0]
    if len(t) < MIN_TRAIN:
        return None
    X = np.column_stack([np.ones(len(t)), np.log10(1 + t.qib.astype(float)), np.log10(1 + t.bhni.astype(float)),
                         np.log10(1 + t.retail.astype(float)), np.log10(t.issue_size_cr.astype(float))])
    y = t.ret.astype(float).values
    b = np.linalg.lstsq(X, np.clip(y, *CLIP), rcond=None)[0]
    return b, y - X @ b, len(t)


def _estimate(x, nb_summary, fit) -> dict | None:
    """Combine the formula and the similar-IPO median."""
    sim = nb_summary["median"] if nb_summary else None
    if fit is None or x is None:
        if sim is None:
            return None
        return {"estimate": sim, "low": nb_summary["low"], "high": nb_summary["high"], "formula": None,
                "similar_median": sim, "p_profit": nb_summary["in_profit"] / nb_summary["n"], "method": "similar only"}
    b, res, _ = fit
    f = float(x @ b)
    est = (f + sim) / 2 if sim is not None else f
    lo, hi = np.quantile(res, RANGE_Q)
    return {"estimate": round(est, 1), "low": round(float(est + lo), 1), "high": round(float(est + hi), 1),
            "formula": round(f, 1), "similar_median": sim, "p_profit": float(((f + res) > 0).mean()),
            "method": "formula + similar IPOs" if sim is not None else "formula only"}


def expected_gain(conn, ipo: dict, as_of: str | None = None, pool=None) -> dict | None:
    """Estimate for this IPO from its latest subscription figures (up to as_of)."""
    as_of = as_of or now()
    sub = conn.execute("SELECT * FROM subscription_snapshot WHERE ipo_id=? AND timestamp<=? "
                       "ORDER BY timestamp DESC LIMIT 1", (ipo["ipo_id"], as_of)).fetchone()
    if not sub:
        return None
    bhni = sub["bnii_multiple"] if sub["bnii_multiple"] is not None else sub["nii_multiple"]
    size = ipo.get("issue_size_cr")
    pool = listed_pool(conn) if pool is None else pool
    pool = pool[(pool["ipo_id"] != ipo["ipo_id"]) & (pool["listing_date"] < as_of[:10])]
    nb = _neighbours(_features(sub["qib_multiple"], bhni, sub["retail_multiple"], size), pool, K)
    out = _estimate(_x(sub["qib_multiple"], bhni, sub["retail_multiple"], size), summarize(nb), _train(pool))
    if out:
        out.update(as_of=sub["timestamp"], final=sub["timestamp"] >= f"{ipo.get('close_date')}T17:00",
                   n_train=len(pool))
    return out


def leave_one_out(conn) -> pd.DataFrame:
    """Each listed IPO estimated from the IPOs that listed before it closed, vs what happened."""
    pool = listed_pool(conn)
    rows = []
    for r in pool.itertuples():
        earlier = pool[pool["listing_date"] < r.close_date]
        fit = _train(earlier)
        if fit is None:
            continue
        nb = _neighbours(_features(r.qib, r.bhni, r.retail, r.issue_size_cr), earlier, K)
        e = _estimate(_x(r.qib, r.bhni, r.retail, r.issue_size_cr), summarize(nb), fit)
        if e:
            rows.append({"company_name": r.company_name, "close_date": r.close_date, "estimate": e["estimate"],
                         "low": e["low"], "high": e["high"], "p_profit": round(e["p_profit"], 2),
                         "actual": r.ret})
    return pd.DataFrame(rows)


def test_summary(d: pd.DataFrame) -> dict:
    if d.empty:
        return {}
    err = (d.actual - d.estimate).abs()
    return {"n": len(d), "mae": round(err.mean(), 1),
            "mae_naive": round((d.actual - d.actual.mean()).abs().mean(), 1),
            "direction": round(((d.estimate > 0) == (d.actual > 0)).mean(), 2),
            "in_range": round(((d.actual >= d.low) & (d.actual <= d.high)).mean(), 2),
            "rank_corr": round(d.estimate.rank().corr(d.actual.rank()), 3)}


def odds_words(p: float) -> str:
    if p >= 0.85:
        return "high"
    if p >= 0.7:
        return "fairly high"
    if p >= 0.5:
        return "about even"
    return "low"
