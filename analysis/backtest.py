"""Backtest score bands against actual listing-day returns.

Only the last score snapshot recorded BEFORE the listing date is used, so the
backtest never uses information from listing day or later (no look-ahead).
Snapshots from the current model version (config.MODEL_VERSION) are preferred;
an older version is used only when an IPO has no current-version snapshot.
Caveats: small samples, survivorship (only IPOs you tracked), and selection
bias (manually entered IPOs may not be representative).
"""
import statistics

import pandas as pd

import config
from database import rows


def backtest_frame(conn) -> pd.DataFrame:
    data = rows(conn, """
        SELECT i.ipo_id, i.company_name, i.symbol, l.listing_date,
               l.listing_day_return_percent, l.close_day1_return_percent,
               s.timestamp AS score_time, s.normalized_score, s.total_score,
               s.available_weight, s.band, s.model_version
        FROM listing_result l
        JOIN ipo i ON i.ipo_id = l.ipo_id
        JOIN score_snapshot s ON s.snapshot_id = (
            SELECT s2.snapshot_id FROM score_snapshot s2
            WHERE s2.ipo_id = l.ipo_id AND substr(s2.timestamp, 1, 10) < l.listing_date
            ORDER BY (s2.model_version = ?) DESC, s2.timestamp DESC LIMIT 1)
        WHERE l.listing_day_return_percent IS NOT NULL
        ORDER BY l.listing_date DESC
    """, (config.MODEL_VERSION,))
    return pd.DataFrame(data)


def decision_frame(conn) -> pd.DataFrame:
    """Score each listed IPO as you would have seen it on the last bidding afternoon (no look-ahead):
    only subscription figures published on the close date inside config.DECISION_WINDOW.
    IPOs without such a snapshot are left out. 'final_band' is the band after bidding closed,
    so you can see how often the band changed in the last hour."""
    from analysis.closing_trend import closing_trend
    from analysis.ipo_score import score_ipo
    lo, hi = config.DECISION_WINDOW
    ipos = rows(conn, """
        SELECT i.*, l.listing_day_return_percent,
               (SELECT MAX(s.timestamp) FROM subscription_snapshot s WHERE s.ipo_id = i.ipo_id
                  AND s.timestamp BETWEEN i.close_date || 'T' || ? AND i.close_date || 'T' || ?) AS decision_ts
        FROM listing_result l JOIN ipo i ON i.ipo_id = l.ipo_id
        WHERE l.listing_day_return_percent IS NOT NULL AND i.close_date IS NOT NULL
        ORDER BY l.listing_date DESC""", (lo, hi + ":59"))
    final = backtest_frame(conn)
    final_band = dict(zip(final["ipo_id"], final["band"])) if not final.empty else {}
    out = []
    for ipo in ipos:
        if not ipo["decision_ts"]:
            continue
        r = score_ipo(conn, ipo, as_of=ipo["decision_ts"])
        q = ((closing_trend(conn, ipo, as_of=ipo["decision_ts"]) or {}).get("cats") or {}).get("QIB") or {}
        fin = conn.execute("SELECT qib_multiple FROM subscription_snapshot WHERE ipo_id=? AND "
                           "substr(timestamp,1,10) <= ? ORDER BY timestamp DESC LIMIT 1",
                           (ipo["ipo_id"], ipo["close_date"])).fetchone()
        out.append({"ipo_id": ipo["ipo_id"], "company_name": ipo["company_name"], "symbol": ipo["symbol"],
                    "listing_date": ipo["listing_date"], "figures_as_of": ipo["decision_ts"],
                    "normalized_score": r["normalized_score"],
                    "band": r["provisional_band"] or r["band"],      # band at the figures of that moment
                    "final_band": final_band.get(ipo["ipo_id"]),
                    # closing-day trend at decision time (indicator under test, not in the score)
                    "qib_prev_day_close": q.get("prev_close"), "qib_at_decision": q.get("now"),
                    "qib_jump_today": q.get("jump_today"), "qib_pace_per_hour": q.get("per_hour_recent"),
                    "qib_final": fin[0] if fin else None,
                    "listing_day_return_percent": ipo["listing_day_return_percent"]})
    return pd.DataFrame(out)


def band_summary(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    from analysis.ipo_score import PROVISIONAL_BAND
    order = [b for _, b in config.SCORE_BANDS] + [config.RED_FLAG_BAND, "Insufficient data",
                                                 config.WAITING_BAND, PROVISIONAL_BAND]
    order += [b for b in df["band"].dropna().unique() if b not in order]   # bands of older models
    out = []
    for band in order:
        g = df[df["band"] == band]["listing_day_return_percent"].tolist()
        if not g:
            continue
        positive_band = band in (config.SCORE_BANDS[0][1], config.SCORE_BANDS[1][1])
        out.append({
            "band": band,
            "sample_size": len(g),
            "hit_rate_pct": round(100 * sum(r > 0 for r in g) / len(g), 1),
            "avg_return_pct": round(statistics.mean(g), 2),
            "median_return_pct": round(statistics.median(g), 2),
            "false_positives": sum(r <= 0 for r in g) if positive_band else None,
        })
    return pd.DataFrame(out)
