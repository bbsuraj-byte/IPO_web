"""Transparent IPO screening score (model v4; weights in config.SCORE_WEIGHTS).

Components (weights in config.SCORE_WEIGHTS):
  anchor      anchor book quality - watchlist investors + share held by trusted investors
  qib         QIB subscription
  bnii        big-HNI subscription (bids > Rs 10 lakh); falls back to total NII
  (Grey market premium is not used: SEBI's Nov 2026 advisory; gmp_score stays empty)
  valuation   issue P/E vs same-size listed peers (RHP)
  governance  litigation / red flags against company, directors, promoters (RHP + manual flag)
  retail      retail subscription

Each component uses only data that existed at scoring time. Missing components
are data gaps (not zero): normalized score = points / available weight x 100.
QIB, HNI and retail subscription are correlated - keep that in mind.
"""
import json
import math

import config
from analysis.anchor_score import anchor_component
from analysis.valuation import valuation_component
from database import now, rows


def _log_points(x, full_at, weight):
    if x is None:
        return None
    if x <= 1:
        return 0.0
    return round(weight * min(1.0, math.log10(x) / math.log10(full_at)), 2)


PROVISIONAL_BAND = "Bidding open – provisional"


def bidding_stage(ipo: dict, as_of: str) -> str:
    """'before' bidding, 'open' (until 5 PM on the close date), 'closed', or 'unknown'."""
    close = ipo.get("close_date")
    if not close:
        return "unknown"
    if as_of >= f"{close}T{config.BIDDING_FINAL_TIME}":
        return "closed"
    if ipo.get("open_date") and as_of < ipo["open_date"]:
        return "before"
    return "open"


def band_for(normalized, available_weight):
    if normalized is None or available_weight < config.MIN_WEIGHT_FOR_BAND:
        return "Insufficient data"
    for lo, label in config.SCORE_BANDS:
        if normalized >= lo:
            return label
    return config.SCORE_BANDS[-1][1]


def governance_component(conn, ipo):
    """Start at full points; subtract for litigation found in the RHP summary table.
    SEBI disciplinary action against promoters or a manual fraud flag -> 0."""
    w = config.SCORE_WEIGHTS["governance"]
    P = config.GOVERNANCE_PENALTY
    val = conn.execute("SELECT fraud_flag, fraud_note FROM valuation WHERE ipo_id=?", (ipo["ipo_id"],)).fetchone()
    if val and val["fraud_flag"]:
        return 0.0, f"RED FLAG (manual): {val['fraud_note'] or 'fraud / serious concern flagged'}", {"manual_flag": 1}
    r = conn.execute("SELECT litigation FROM rhp_analysis WHERE ipo_id=?", (ipo["ipo_id"],)).fetchone()
    if not r or not r["litigation"]:
        return None, "Litigation summary not available (RHP not analysed)", {}
    lit = json.loads(r["litigation"])

    def cell(who, i):
        v = lit.get(who) or []
        return (v[i] or 0) if i < len(v) else 0

    if cell("promoters", 3) > 0:
        return 0.0, f"RED FLAG: {int(cell('promoters', 3))} SEBI/exchange disciplinary action(s) against promoters", lit
    pen = {
        "criminal vs company": P["criminal_company"] * cell("company", 0),
        "criminal vs promoters": P["criminal_promoters"] * cell("promoters", 0),
        "criminal vs directors": min(3.0, P["criminal_directors"] * cell("directors", 0)),
        "regulatory vs promoters": P["regulatory_promoters"] * cell("promoters", 2),
        "regulatory vs company": min(2.0, P["regulatory_company"] * cell("company", 2)),
        "tax cases": min(1.5, P["tax_each"] * (cell("company", 1) + cell("promoters", 1))),
    }
    pts = max(0.0, w - sum(pen.values()))
    parts = [f"{k} -{v:g}" for k, v in pen.items() if v]
    note = "Clean litigation summary" if not parts else "Litigation: " + ", ".join(parts)
    return round(pts, 2), note, lit


def score_ipo(conn, ipo: dict, as_of: str | None = None) -> dict:
    as_of = as_of or now()
    W = config.SCORE_WEIGHTS
    comps, notes, inputs = {}, {}, {}

    sub = conn.execute("SELECT * FROM subscription_snapshot WHERE ipo_id=? AND timestamp<=? "
                       "ORDER BY timestamp DESC LIMIT 1", (ipo["ipo_id"], as_of)).fetchone()
    sub = dict(sub) if sub else None
    src = f"as of {sub['timestamp']}, {sub['source']}" if sub else ""
    for key, col in (("qib", "qib_multiple"), ("retail", "retail_multiple")):
        x = sub.get(col) if sub else None
        comps[key] = _log_points(x, config.FULL_POINTS_AT[key], W[key])
        notes[key] = f"{x:.2f}x ({src})" if x is not None else "No subscription data"
        inputs[col] = x
    b = sub.get("bnii_multiple") if sub else None
    if b is not None:
        comps["bnii"] = _log_points(b, config.FULL_POINTS_AT["bnii"], W["bnii"])
        notes["bnii"] = f"Big HNI (> Rs 10 lakh) {b:.2f}x ({src})"
    elif sub and sub.get("nii_multiple") is not None:
        comps["bnii"] = _log_points(sub["nii_multiple"], config.FULL_POINTS_AT["nii"], W["bnii"])
        notes["bnii"] = f"Total NII {sub['nii_multiple']:.2f}x (big-HNI split not available) ({src})"
    else:
        comps["bnii"], notes["bnii"] = None, "No subscription data"
    inputs["bnii_multiple"] = b

    comps["anchor"], notes["anchor"], inputs["anchor"] = anchor_component(conn, ipo["ipo_id"], as_of)
    val = conn.execute("SELECT * FROM valuation WHERE ipo_id=?", (ipo["ipo_id"],)).fetchone()
    comps["valuation"], notes["valuation"], inputs["valuation"] = valuation_component(
        dict(val) if val else None, ipo.get("issue_price") or ipo.get("price_band_high"))
    if val and val["notes"] and comps["valuation"] is not None:
        notes["valuation"] += f" [{val['notes']}]"
    comps["governance"], notes["governance"], inputs["governance"] = governance_component(conn, ipo)

    available = sum(W[k] for k, v in comps.items() if v is not None)
    total = round(sum(v for v in comps.values() if v is not None), 2)
    normalized = round(100 * total / available, 1) if available else None
    band = band_for(normalized, available)
    stage = bidding_stage(ipo, as_of)
    provisional = None
    if stage == "open" and sub:
        # QIBs and big HNIs bid mostly on the last day, so mid-bidding figures understate demand.
        # The real band is set once bidding closes; until then show what it would be right now.
        provisional, band = band, PROVISIONAL_BAND
    gaps = [k for k, v in comps.items() if v is None]
    rationale = "; ".join(f"{k.upper()}: {notes[k]}" for k in W)
    if gaps:
        rationale += f" | Data gaps: {', '.join(gaps)}"
    if provisional:
        rationale = f"[Bidding open - at current figures: {provisional}] " + rationale
    return {
        "ipo_id": ipo["ipo_id"], "timestamp": as_of, "total_score": total,
        "normalized_score": normalized, "band": band,
        "anchor_score": comps["anchor"], "qib_score": comps["qib"], "nii_score": None,
        "bnii_score": comps["bnii"], "gmp_score": None, "valuation_score": comps["valuation"],
        "governance_score": comps["governance"], "retail_score": comps["retail"],
        "available_weight": available, "data_confidence": round(available / 100, 2),
        "inputs": json.dumps(inputs, default=str), "rationale": rationale,
        "model_version": config.MODEL_VERSION, "notes": notes, "components": comps,
        "stage": stage, "provisional_band": provisional,
    }


SNAP_COLS = ["ipo_id", "timestamp", "total_score", "normalized_score", "band", "anchor_score",
             "qib_score", "nii_score", "bnii_score", "gmp_score", "valuation_score", "governance_score",
             "retail_score", "available_weight", "data_confidence", "inputs", "rationale", "model_version"]


def save_score(conn, result: dict) -> bool:
    """Save a snapshot only if something changed since the last one (no duplicates)."""
    last = conn.execute("SELECT * FROM score_snapshot WHERE ipo_id=? ORDER BY timestamp DESC LIMIT 1",
                        (result["ipo_id"],)).fetchone()
    if last and all(last[c] == result[c] for c in SNAP_COLS if c not in ("timestamp",)):
        return False
    conn.execute(f"INSERT INTO score_snapshot({', '.join(SNAP_COLS)}) VALUES ({', '.join('?' * len(SNAP_COLS))})",
                 [result[c] for c in SNAP_COLS])
    return True


def score_active_ipos(conn) -> int:
    """Score IPOs that have not listed yet (scores are frozen once listed)."""
    today = now()[:10]
    ipos = rows(conn, "SELECT * FROM ipo WHERE (listing_date IS NULL OR listing_date > ?) "
                      "AND ipo_id NOT IN (SELECT ipo_id FROM listing_result)", (today,))
    saved = 0
    for ipo in ipos:
        if save_score(conn, score_ipo(conn, ipo)):
            saved += 1
    return saved
