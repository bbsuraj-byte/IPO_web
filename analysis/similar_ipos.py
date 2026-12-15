"""'Similar past IPOs': the listed IPOs whose subscription pattern was closest to this one.

Pattern = QIB, big HNI (total NII when the split is missing), retail subscription and issue size,
compared on a log scale (3x -> 6x counts as much as 30x -> 60x). Past IPOs are compared on
their final figures. While bidding is open this IPO's figures are partial, so read the result
as "if it closed at today's figures". Only IPOs that had listed before the comparison date are
used (no look-ahead). A listing-gain reference, not a prediction.
"""
import math
import statistics

import pandas as pd

from database import now

K = 8
WEIGHTS = {"qib": 1.0, "bhni": 0.8, "retail": 0.5, "size": 0.5}
CLOSE_DIST = 0.30      # average distance below this = close matches (about 2x apart on each figure)
LOOSE_DIST = 0.60      # above this = weak matches


def _lg(x):
    return math.log10(1 + x) if x is not None and not pd.isna(x) and x >= 0 else None


def _features(qib, bhni, retail, size):
    return {"qib": _lg(qib), "bhni": _lg(bhni), "retail": _lg(retail),
            "size": math.log10(size) if size and size > 0 else None}


def _dist(a, b):
    num = den = 0.0
    for k, w in WEIGHTS.items():
        if a.get(k) is None or b.get(k) is None:
            continue
        num += w * (a[k] - b[k]) ** 2
        den += w
    if den < WEIGHTS["qib"] + WEIGHTS["bhni"]:     # need at least QIB + HNI to compare
        return None
    return math.sqrt(num / den)


def listed_pool(conn) -> pd.DataFrame:
    """Every listed IPO with its final subscription figures."""
    return pd.read_sql_query("""
        SELECT i.ipo_id, i.company_name, i.symbol, i.close_date, i.issue_size_cr, l.listing_date,
               s.qib_multiple qib, COALESCE(s.bnii_multiple, s.nii_multiple) bhni,
               s.retail_multiple retail, s.total_multiple total, l.listing_day_return_percent ret
        FROM listing_result l JOIN ipo i ON i.ipo_id = l.ipo_id
        JOIN subscription_snapshot s ON s.snapshot_id = (
            SELECT snapshot_id FROM subscription_snapshot WHERE ipo_id = i.ipo_id
              AND substr(timestamp, 1, 10) <= i.close_date ORDER BY timestamp DESC LIMIT 1)
        WHERE l.listing_day_return_percent IS NOT NULL""", conn)


def _neighbours(target: dict, pool: pd.DataFrame, k=K) -> pd.DataFrame:
    if pool.empty:
        return pool
    d = [_dist(target, _features(r.qib, r.bhni, r.retail, r.issue_size_cr)) for r in pool.itertuples()]
    out = pool.assign(distance=d).dropna(subset=["distance"]).sort_values("distance").head(k)
    return out


def summarize(nb: pd.DataFrame) -> dict | None:
    if nb.empty:
        return None
    r = nb["ret"].tolist()
    md = float(nb["distance"].mean())
    return {"n": len(r), "in_profit": sum(x > 0 for x in r), "avg": round(statistics.mean(r), 1),
            "median": round(statistics.median(r), 1), "low": round(min(r), 1), "high": round(max(r), 1),
            "mean_distance": round(md, 2),
            "match": "close" if md < CLOSE_DIST else ("rough" if md < LOOSE_DIST else "weak")}


def similar_ipos(conn, ipo: dict, as_of: str | None = None, k=K, pool=None) -> dict | None:
    """Nearest listed IPOs to this IPO's latest subscription (up to as_of)."""
    as_of = as_of or now()
    sub = conn.execute("SELECT * FROM subscription_snapshot WHERE ipo_id=? AND timestamp<=? "
                       "ORDER BY timestamp DESC LIMIT 1", (ipo["ipo_id"], as_of)).fetchone()
    if not sub:
        return None
    bhni = sub["bnii_multiple"] if sub["bnii_multiple"] is not None else sub["nii_multiple"]
    target = _features(sub["qib_multiple"], bhni, sub["retail_multiple"], ipo.get("issue_size_cr"))
    pool = listed_pool(conn) if pool is None else pool
    pool = pool[(pool["ipo_id"] != ipo["ipo_id"]) & (pool["listing_date"] < as_of[:10])]
    nb = _neighbours(target, pool, k)
    if nb.empty:
        return None
    return {"as_of": sub["timestamp"], "final": sub["timestamp"] >= f"{ipo.get('close_date')}T17:00",
            "this": {"qib": sub["qib_multiple"], "bhni": bhni, "retail": sub["retail_multiple"],
                     "total": sub["total_multiple"], "size": ipo.get("issue_size_cr")},
            "neighbours": nb, "summary": summarize(nb)}


def leave_one_out(conn, k=K, min_pool=20) -> pd.DataFrame:
    """For each listed IPO: the median listing gain of its most similar IPOs among those
    that listed BEFORE it closed (what the panel would have shown), vs what actually happened."""
    pool = listed_pool(conn)
    out = []
    for r in pool.itertuples():
        earlier = pool[pool["listing_date"] < r.close_date]
        if len(earlier) < min_pool:
            continue
        nb = _neighbours(_features(r.qib, r.bhni, r.retail, r.issue_size_cr), earlier, k)
        s = summarize(nb)
        if s:
            out.append({"company_name": r.company_name, "close_date": r.close_date,
                        "estimate_median": s["median"], "estimate_low": s["low"], "estimate_high": s["high"],
                        "similar_in_profit": f"{s['in_profit']}/{s['n']}", "match": s["match"],
                        "actual": r.ret})
    return pd.DataFrame(out)
