"""Closing-day subscription trend: how fast demand builds on the LAST bidding day.

QIBs and big HNIs put most of their bids in on the last day, often in the last hours. The level at
3:30 PM alone can mislead (3x may finish at 40x), so the trend adds:
  - jump today:   multiple now / multiple at the end of the previous bidding day
  - last hour:    change between the two latest snapshots today, per hour
Figures come from the hourly subscription task. Indicator only - not part of the score until the
decision-time backtest shows it helps.
"""
import pandas as pd

import config
from database import now

PACE_MIN_GAP = pd.Timedelta(minutes=45)
CATS = {"QIB": "qib_multiple", "Big HNI": "bnii_multiple", "Retail": "retail_multiple", "Total": "total_multiple"}


def _ratio(a, b):
    if a is None or b is None or pd.isna(a) or pd.isna(b) or b <= 0:
        return None
    return round(a / b, 1)


def closing_trend(conn, ipo: dict, as_of: str | None = None) -> dict | None:
    """None if there are no snapshots on the close date (up to as_of)."""
    close = ipo.get("close_date")
    if not close:
        return None
    as_of = as_of or now()
    snaps = pd.read_sql_query(
        "SELECT timestamp, " + ", ".join(CATS.values()) + " FROM subscription_snapshot "
        "WHERE ipo_id=? AND timestamp<=? ORDER BY timestamp", conn, params=(ipo["ipo_id"], as_of))
    if snaps.empty:
        return None
    today = snaps[snaps["timestamp"].str[:10] == close]
    before = snaps[snaps["timestamp"].str[:10] < close]
    if today.empty:
        return None
    prev = before.iloc[-1] if not before.empty else None
    cur = today.iloc[-1]
    final_at = f"{close}T{config.BIDDING_FINAL_TIME}"
    # Pace: latest figure while bidding was open vs one at least PACE_MIN_GAP earlier (NSE's later
    # evening updates only restate the final numbers, so they would show a false 'flat').
    open_pts = today[today["timestamp"] <= final_at]
    pace_pair = None
    if len(open_pts) >= 2:
        b = open_pts.iloc[-1]
        tb = pd.Timestamp(b["timestamp"])
        earlier = open_pts[pd.to_datetime(open_pts["timestamp"]) <= tb - PACE_MIN_GAP]
        if not earlier.empty:
            pace_pair = (earlier.iloc[-1], b)
    out = {"close_date": close, "as_of": cur["timestamp"], "closed": cur["timestamp"] >= final_at,
           "prev_close_as_of": prev["timestamp"] if prev is not None else None,
           "pace_window": (pace_pair[0]["timestamp"], pace_pair[1]["timestamp"]) if pace_pair else None,
           "cats": {}}
    for label, col in CATS.items():
        p = prev[col] if prev is not None else None
        c = cur[col]
        hourly = None
        if pace_pair:
            a, b = pace_pair
            hrs = (pd.Timestamp(b["timestamp"]) - pd.Timestamp(a["timestamp"])).total_seconds() / 3600
            if pd.notna(a[col]) and pd.notna(b[col]):
                hourly = round((b[col] - a[col]) / hrs, 2)
        out["cats"][label] = {"prev_close": None if p is None or pd.isna(p) else float(p),
                              "now": None if pd.isna(c) else float(c),
                              "jump_today": _ratio(c, p), "per_hour_recent": hourly}
    pts = today.rename(columns={v: k for k, v in CATS.items()})
    if prev is not None:   # start the line at the previous day's close
        start = prev.rename({v: k for k, v in CATS.items()}).to_frame().T
        pts = pd.concat([start, pts], ignore_index=True)
    out["points"] = pts
    q = out["cats"]["QIB"]
    out["summary"] = describe(q, out["closed"], out["pace_window"])
    return out


def describe(q: dict, closed: bool = False, window=None) -> str:
    """Plain-language reading of the QIB trend (descriptive only, no thresholds tested yet)."""
    if q["now"] is None:
        return "No QIB figure yet today."
    when = "at close" if closed else "now"
    if q["prev_close"] is None:
        return f"QIB {q['now']:.2f}× {when} (no previous-day figure to compare)."
    added = q["now"] - q["prev_close"]
    s = f"QIB {q['prev_close']:.2f}× at the previous day's close → {q['now']:.2f}× {when} (+{added:.2f}× on the last day"
    s += f", {q['jump_today']:.1f}× jump)" if q["jump_today"] else ")"
    if q["per_hour_recent"] is not None and window:
        s += (f"; pace {q['per_hour_recent']:+.2f}× per hour between "
              f"{window[0][11:16]} and {window[1][11:16]}")
    return s + "."
