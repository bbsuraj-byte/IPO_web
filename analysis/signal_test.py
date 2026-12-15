"""Test the RHP checks (cash flow, OFS share, debt repayment) BEFORE they count in the score.

For every listed IPO whose RHP was read, each check is either flagged or not. Two questions:
  1. Did flagged IPOs list worse?                 (raw hit rate / average return)
  2. Did they list worse THAN THEIR SCORE SAID?   ("vs band": listing return minus the average
     return of IPOs in the same score band). Only this second number shows that a check adds
     information the score doesn't already have - which is what earning points would need.
A check is only worth adding to the score when there are enough IPOs on both sides and the
flagged group did clearly worse vs band. Nothing here changes any score.
"""
import json
import re

import pandas as pd

from analysis.backtest import backtest_frame

MIN_GROUP = 10        # IPOs needed on each side before judging a check
CLEAR_GAP_PP = 5.0    # "vs band" difference (percentage points) that counts as a real effect


def _cash_flags(fin):
    """(latest FY negative, negative in >=2 of 3 yrs, conversion < 50%) or Nones if not testable."""
    if not fin or fin.get("lender"):       # negative CFO is normal for lenders
        return None, None, None
    m, periods = fin.get("metrics") or {}, fin.get("periods") or []
    cfo = [x for x in (m.get("cfo", {}).get("values") or [])[-3:]]
    latest = neg2 = None
    if len(cfo) == 3 and None not in cfo:
        latest = cfo[0] < 0
        neg2 = sum(x < 0 for x in cfo) >= 2
    conv = fin.get("cash_conversion_3y")
    low_conv = None if conv is None else conv < 50
    return latest, neg2, low_conv


CHECKS = {
    "ofs_75": "Mostly OFS (OFS ≥ 75% of the issue)",
    "ofs_100": "Entire issue is OFS",
    "debt_50": "≥ 50% of fresh money repays debt",
    "cfo_neg_latest": "Operating cash flow negative in latest FY",
    "cfo_neg_2of3": "Operating cash flow negative in 2+ of last 3 FYs",
    "cash_conv_low": "Cash conversion (3 yrs) below 50%",
}


def check_frame(conn) -> pd.DataFrame:
    """One row per listed IPO with an RHP read: score band, listing return, each check True/False/None."""
    bt = backtest_frame(conn)
    if bt.empty:
        return pd.DataFrame()
    band_avg = bt.groupby("band")["listing_day_return_percent"].transform("mean")
    bt["vs_band"] = bt["listing_day_return_percent"] - band_avg
    rhp = {r["ipo_id"]: r for r in conn.execute(
        "SELECT ipo_id, financials, offer FROM rhp_analysis WHERE financials IS NOT NULL OR offer IS NOT NULL")}
    out = []
    for _, b in bt.iterrows():
        r = rhp.get(b["ipo_id"])
        if r is None:
            continue
        fin = json.loads(r["financials"]) if r["financials"] else None
        offer = json.loads(r["offer"]) if r["offer"] else None
        s = (offer or {}).get("structure") or {}
        pct = s.get("ofs_pct")
        debt = any(re.search(r"of the fresh money repays debt", f) for f in (offer or {}).get("flags") or [])
        latest, neg2, low = _cash_flags(fin)
        out.append({
            "ipo_id": b["ipo_id"], "company_name": b["company_name"], "band": b["band"],
            "listing_day_return_percent": b["listing_day_return_percent"], "vs_band": b["vs_band"],
            "ofs_pct": pct, "cash_conversion_3y": (fin or {}).get("cash_conversion_3y"),
            "ofs_75": None if pct is None else pct >= 75,
            "ofs_100": None if pct is None else pct >= 99.5,
            # only judgeable when the uses of the money were read (or there's no fresh issue)
            "debt_50": debt if (offer or {}).get("objects") or s.get("fresh_cr") == 0 else None,
            "cfo_neg_latest": latest, "cfo_neg_2of3": neg2, "cash_conv_low": low,
        })
    return pd.DataFrame(out)


def _stats(g):
    r = g["listing_day_return_percent"]
    return len(g), round(100 * (r > 0).mean(), 1), round(r.mean(), 1), round(g["vs_band"].mean(), 1)


def check_summary(cf: pd.DataFrame) -> pd.DataFrame:
    if cf.empty:
        return pd.DataFrame()
    out = []
    for key, label in CHECKS.items():
        d = cf[cf[key].notna()]
        yes, no = d[d[key] == True], d[d[key] == False]   # noqa: E712 (pandas object column)
        ny, hy, ay, vy = _stats(yes) if len(yes) else (0, None, None, None)
        nn, hn, an, vn = _stats(no) if len(no) else (0, None, None, None)
        if min(ny, nn) < MIN_GROUP:
            verdict = f"Not enough data yet (need {MIN_GROUP}+ IPOs on each side)"
        else:
            gap = vy - vn
            if gap <= -CLEAR_GAP_PP:
                verdict = f"Useful: flagged IPOs listed {abs(gap):.1f} pts worse than their score suggested"
            elif gap >= CLEAR_GAP_PP:
                verdict = f"Opposite: flagged IPOs did {gap:.1f} pts better – don't penalise"
            else:
                verdict = "No extra information beyond the score (difference under 5 pts)"
        out.append({"check": label, "flagged": ny, "hit_rate_flagged_pct": hy, "avg_return_flagged_pct": ay,
                    "vs_band_flagged_pts": vy, "not_flagged": nn, "hit_rate_not_flagged_pct": hn,
                    "avg_return_not_flagged_pct": an, "vs_band_not_flagged_pts": vn, "verdict": verdict})
    return pd.DataFrame(out)
