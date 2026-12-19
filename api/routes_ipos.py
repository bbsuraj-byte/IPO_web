"""IPOs page: list, overview (header) and the 9 detail tabs."""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import config
from analysis.anchor_score import anchor_book_summary, investor_history, investor_metrics
from analysis.ipo_score import save_score, score_ipo
from api.common import (clean, expected_test, get_ipo, in10, jload, listing_sig, nse_page, one, q,
                        similar_test)
from database import get_conn, now

router = APIRouter(prefix="/api", tags=["ipos"])

VIEWS = {
    "open": "i.ipo_id NOT IN (SELECT ipo_id FROM listing_result) "
            "AND (i.close_date IS NULL OR i.close_date >= date('now','-5 day'))",
    "recent": "l.listing_date >= date('now','-60 day')",
    "all": "1=1",
}
SCORE_LABELS = {"anchor": "Anchor book quality", "qib": "QIB subscription", "bnii": "Big HNI (>₹10L)",
                "valuation": "P/E vs same-size peers", "governance": "Promoter / litigation",
                "retail": "Retail subscription"}


def _live_score(conn, ipo: dict) -> dict:
    """Current score; for a listed IPO, the score as of its last snapshot before listing."""
    listed = conn.execute("SELECT 1 FROM listing_result WHERE ipo_id=?", (ipo["ipo_id"],)).fetchone()
    if not listed:
        return score_ipo(conn, ipo)
    last = conn.execute("SELECT timestamp FROM score_snapshot WHERE ipo_id=? ORDER BY timestamp DESC LIMIT 1",
                        (ipo["ipo_id"],)).fetchone()
    return score_ipo(conn, ipo, as_of=last["timestamp"]) if last else score_ipo(conn, ipo)


def _expected(conn, ipo: dict):
    """Expected listing gain, plus the actual gain if listed (then estimated as at its close)."""
    from analysis.expected_gain import expected_gain, odds_words
    act = conn.execute("SELECT listing_day_return_percent FROM listing_result WHERE ipo_id=?",
                       (ipo["ipo_id"],)).fetchone()
    as_of = f"{ipo['close_date']}T23:59" if act and ipo.get("close_date") else None
    e = expected_gain(conn, ipo, as_of=as_of)
    if not e:
        return None
    actual = act[0] if act else None
    return e | {"actual": actual, "odds": odds_words(e["p_profit"]), "in10": in10(e["p_profit"]),
                "inside": (e["low"] <= actual <= e["high"]) if actual is not None else None}


def _rhp(ipo_id):
    return one("SELECT * FROM rhp_analysis WHERE ipo_id=?", (ipo_id,))


# ------------------------------------------------------------------ meta & alerts
@router.get("/meta")
def meta():
    return {"disclaimer": config.DISCLAIMER, "model_version": config.MODEL_VERSION,
            "weights": config.SCORE_WEIGHTS, "score_labels": SCORE_LABELS,
            "bands": [{"min": lo, "band": b, "meaning": config.BAND_MEANING.get(b)} for lo, b in config.SCORE_BANDS],
            "min_weight_for_band": config.MIN_WEIGHT_FOR_BAND, "bidding_final_time": config.BIDDING_FINAL_TIME}


@router.get("/alerts")
def alerts():
    return q("SELECT * FROM alert WHERE seen=0 ORDER BY alert_id DESC LIMIT 50")


@router.post("/alerts/mark-seen")
def alerts_seen():
    with get_conn() as conn:
        n = conn.execute("UPDATE alert SET seen=1 WHERE seen=0").rowcount
    return {"marked": n}


# ------------------------------------------------------------------ list
@router.get("/ipos")
def list_ipos(view: str = "open"):
    if view not in VIEWS:
        raise HTTPException(400, f"view must be one of {list(VIEWS)}")
    where = VIEWS[view] + (" AND COALESCE(i.board,'Mainboard')='Mainboard'" if config.MAINBOARD_ONLY else "")
    rows = q(f"""
        SELECT i.ipo_id, i.company_name, i.symbol, i.status, i.open_date, i.close_date, i.listing_date,
               i.price_band_low, i.price_band_high, i.issue_size_cr,
               s.normalized_score, s.available_weight, s.band,
               (SELECT COUNT(DISTINCT v.investor_id) FROM anchor_allocation a JOIN investor v
                  ON v.investor_id=a.normalized_investor_id
                 WHERE a.ipo_id=i.ipo_id AND a.match_status='matched' AND v.on_watchlist=1) AS stars,
               r.red_flags, vv.fraud_flag, l.listing_day_return_percent AS gain
        FROM ipo i
        LEFT JOIN score_snapshot s ON s.snapshot_id =
            (SELECT snapshot_id FROM score_snapshot WHERE ipo_id=i.ipo_id
             ORDER BY (model_version = ?) DESC, timestamp DESC LIMIT 1)
        LEFT JOIN listing_result l ON l.ipo_id=i.ipo_id
        LEFT JOIN rhp_analysis r ON r.ipo_id=i.ipo_id
        LEFT JOIN valuation vv ON vv.ipo_id=i.ipo_id
        WHERE {where}
        ORDER BY COALESCE(i.open_date,'9999') DESC""", (config.MODEL_VERSION,))
    for r in rows:
        r["flags"] = len(jload(r.pop("red_flags"), [])) + (1 if r.pop("fraud_flag") == 1 else 0)
        r["nse_url"] = nse_page(r["symbol"]) if r["symbol"] else None
    return clean(rows)


# ------------------------------------------------------------------ overview (header above the tabs)
@router.get("/ipos/{ipo_id}")
def overview(ipo_id: int):
    from analysis.closing_trend import closing_trend
    from analysis.similar_ipos import similar_ipos
    ipo = get_ipo(ipo_id)
    with get_conn() as conn:
        live = _live_score(conn, ipo)
        rhp = conn.execute("SELECT * FROM rhp_analysis WHERE ipo_id=?", (ipo_id,)).fetchone()
        rhp = dict(rhp) if rhp else None
        summ = conn.execute("SELECT * FROM business_summary WHERE ipo_id=?", (ipo_id,)).fetchone()
        val = conn.execute("SELECT fraud_flag, fraud_note FROM valuation WHERE ipo_id=?", (ipo_id,)).fetchone()
        trend = closing_trend(conn, ipo) if live.get("provisional_band") else None
        expected = _expected(conn, ipo)
        sim = similar_ipos(conn, ipo)
    biz = jload(rhp.get("business")) if rhp else None
    business = None
    if summ:
        business = {"kind": "summary", "one_line": summ["one_line"], "sections": jload(summ["sections"], []),
                    "source": f"RHP “Our Business”, p.{biz['page']}" if biz else "the RHP"}
    elif biz:
        business = {"kind": "extract", "text": biz["text"], "source": f"RHP “Our Business”, p.{biz['page']}"}
    flags = jload(rhp.get("red_flags"), []) if rhp else []
    if val and val["fraud_flag"]:
        flags.insert(0, f"Manual flag: {val['fraud_note'] or 'fraud / serious concern'}")
    price = ipo["issue_price"] or ipo["price_band_high"]
    sym = ipo.get("symbol")
    return clean({
        "ipo": ipo,
        "min_investment": ipo["lot_size"] * price if ipo["lot_size"] and price else None,
        "links": {"nse": nse_page(sym), "rhp": f"https://nsearchives.nseindia.com/content/ipo/RHP_{sym}.zip",
                  "anchor": f"https://nsearchives.nseindia.com/content/ipo/ANCHOR_{sym}.zip"} if sym else None,
        "score": {k: live.get(k) for k in ("normalized_score", "band", "available_weight", "provisional_band",
                                           "stage", "timestamp", "model_version", "band_meaning")},
        "business": business,
        "flags": flags,
        "closing_trend_summary": trend["summary"] if trend else None,
        "expected": expected,
        "similar_summary": (sim["summary"] | {"final": sim["final"]}) if sim and sim.get("summary") else None,
    })


# ------------------------------------------------------------------ tabs
@router.get("/ipos/{ipo_id}/score")
def score_tab(ipo_id: int):
    ipo = get_ipo(ipo_id)
    with get_conn() as conn:
        live = _live_score(conn, ipo)
    parts = [{"key": k, "label": SCORE_LABELS.get(k, k), "points": live["components"].get(k), "max": w,
              "why": live["notes"].get(k)} for k, w in config.SCORE_WEIGHTS.items()]
    hist = q("SELECT timestamp, normalized_score FROM score_snapshot WHERE ipo_id=? "
             "AND COALESCE(model_version, ?) = ? ORDER BY timestamp",
             (ipo_id, config.MODEL_VERSION, config.MODEL_VERSION))
    checks = [{"key": k, "label": SCORE_LABELS.get(k, k)} | c for k, c in live["checks"].items()]
    bands = [{"min": lo, "band": b, "meaning": config.BAND_MEANING.get(b)} for lo, b in config.SCORE_BANDS]
    return clean({"parts": parts, "checks": checks, "bands": bands, "history": hist,
                  "model_version": config.MODEL_VERSION, "min_weight_for_band": config.MIN_WEIGHT_FOR_BAND})


@router.post("/ipos/{ipo_id}/score/recalculate")
def score_recalc(ipo_id: int):
    ipo = get_ipo(ipo_id)
    with get_conn() as conn:
        saved = save_score(conn, score_ipo(conn, ipo))
    return {"saved": bool(saved)}


@router.get("/ipos/{ipo_id}/similar")
def similar_tab(ipo_id: int):
    from analysis.similar_ipos import K, similar_ipos
    ipo = get_ipo(ipo_id)
    with get_conn() as conn:
        res = similar_ipos(conn, ipo)
        expected = _expected(conn, ipo)
    if not res:
        return {"available": False}
    nb = res["neighbours"].copy()
    nb["similarity"] = (100 * (1 - nb["distance"].clip(upper=1))).round(0)
    sig = listing_sig()
    return clean({"available": True, "k": K, "as_of": res["as_of"], "final": res["final"], "this": res["this"],
                  "summary": res["summary"], "neighbours": nb, "expected": expected,
                  "expected_test": expected_test(sig), "similar_test": similar_test(sig)})


@router.get("/ipos/{ipo_id}/financials")
def financials_tab(ipo_id: int):
    from collectors.financials import LABELS
    ipo = get_ipo(ipo_id)
    rhp = _rhp(ipo_id)
    fin = jload(rhp.get("financials")) if rhp else None
    if not fin:
        why = ("the prospectus hasn't been downloaded yet (it is read when the IPO opens within 7 days)"
               if not rhp else "the financial tables could not be read automatically from this prospectus"
               if rhp.get("financials") else "it will be read on the next daily run")
        return {"available": False, "why": why, "symbol": ipo.get("symbol")}
    return clean({"available": True, "labels": LABELS, **fin})


@router.get("/ipos/{ipo_id}/offer")
def offer_tab(ipo_id: int):
    ipo = get_ipo(ipo_id)
    rhp = _rhp(ipo_id)
    offer = jload(rhp.get("offer")) if rhp else None
    if not offer:
        why = ("the prospectus hasn't been downloaded yet (it is read when the IPO opens within 7 days)"
               if not rhp else "it will be read on the next daily run (a few saved prospectuses per run)"
               if (rhp.get("parser_version") or 1) < 2 else "it could not be read automatically from this prospectus")
        return {"available": False, "why": why, "symbol": ipo.get("symbol")}
    return clean({"available": True, **offer})


@router.get("/ipos/{ipo_id}/anchors")
def anchors_tab(ipo_id: int):
    ipo = get_ipo(ipo_id)
    doc = one("SELECT status, method, rows_parsed, pct_total, message, local_path FROM anchor_document WHERE ipo_id=?",
              (ipo_id,))
    with get_conn() as conn:
        live = _live_score(conn, ipo)
        summ = anchor_book_summary(conn, ipo_id, live["timestamp"])
        watch = []
        if summ:
            for iid in summ["watch_ids"]:
                mine = [a for a in summ["allocs"] if a["normalized_investor_id"] == iid]
                m = investor_metrics(investor_history(conn, int(iid), before=ipo["open_date"]))
                watch.append({"investor_id": iid, "name": mine[0]["canonical_display_name"] if mine else None,
                              "pct": sum(a["allocation_percent"] or 0 for a in mine) or None, "metrics": m})
    if doc:
        lp = doc.pop("local_path")
        doc["has_pdf"] = bool(lp and Path(lp).exists())
    if not summ:
        return clean({"available": False, "document": doc})
    for a in summ["allocs"]:
        a["type"] = ("watchlist" if a["is_watch"] else "proven" if a["proven"] else
                     "reputed" if a["is_reputed"] else "other")
    total = sum(a["allocation_amount"] or 0 for a in summ["allocs"])
    return clean({"available": True, "document": doc, "summary": summ, "watch": watch,
                  "book_cr": total / 1e7 if total else None,
                  "proven_min_ipos": config.PROVEN_MIN_IPOS, "proven_min_hit_rate": config.PROVEN_MIN_HIT_RATE})


@router.get("/anchor-history")
def anchor_history(name: str, investor_id: int | None = None):
    """Every IPO this anchor (normalised name, or a watchlist investor with its aliases) anchored."""
    from analysis.anchor_score import normalize
    if investor_id is not None:
        with get_conn() as conn:
            h = investor_history(conn, investor_id)
    else:
        key = normalize(name)
        h = [r for r in q("""SELECT i.ipo_id, i.company_name, i.symbol, a.disclosed_investor_name,
                    a.allocation_amount, a.allocation_percent,
                    l.listing_date, l.issue_price, l.listing_price, l.listing_day_return_percent,
                    l.close_day1_return_percent, l.latest_return_percent
             FROM anchor_allocation a JOIN ipo i ON i.ipo_id = a.ipo_id
             LEFT JOIN listing_result l ON l.ipo_id = i.ipo_id""") if normalize(r["disclosed_investor_name"]) == key]
    by = {}
    for r in h:
        g = by.setdefault(r["ipo_id"], {**r, "amount": 0.0, "pct": 0.0, "names": []})
        g["amount"] += r.get("allocation_amount") or 0
        g["pct"] += r.get("allocation_percent") or 0
        if r["disclosed_investor_name"] not in g["names"]:
            g["names"].append(r["disclosed_investor_name"])
    ipos = sorted(by.values(), key=lambda r: r.get("listing_date") or "9999", reverse=True)
    gains = [r["listing_day_return_percent"] for r in ipos if r.get("listing_day_return_percent") is not None]
    stats = {"ipos": len(ipos), "positive": sum(g > 0 for g in gains), "negative": sum(g < 0 for g in gains),
             "hit_rate": 100 * sum(g > 0 for g in gains) / len(gains) if gains else None,
             "avg": sum(gains) / len(gains) if gains else None,
             "median": sorted(gains)[len(gains) // 2] if gains else None}
    return clean({"name": name, "stats": stats, "ipos": ipos})


@router.get("/ipos/{ipo_id}/subscription")
def subscription_tab(ipo_id: int):
    from analysis.closing_trend import closing_trend
    ipo = get_ipo(ipo_id)
    snaps = q("SELECT timestamp, qib_multiple AS qib, bnii_multiple AS bhni, snii_multiple AS shni, "
              "nii_multiple AS nii, retail_multiple AS retail, employee_multiple AS employee, "
              "total_multiple AS total, source FROM subscription_snapshot WHERE ipo_id=? ORDER BY timestamp",
              (ipo_id,))
    with get_conn() as conn:
        tr = closing_trend(conn, ipo)
    return clean({"snapshots": snaps, "close_date": ipo["close_date"], "trend": tr})


@router.get("/ipos/{ipo_id}/valuation")
def valuation_tab(ipo_id: int):
    ipo = get_ipo(ipo_id)
    rhp = _rhp(ipo_id)
    val = one("SELECT * FROM valuation WHERE ipo_id=?", (ipo_id,)) or {}
    with get_conn() as conn:
        live = _live_score(conn, ipo)
    peers = jload(rhp.get("peers")) if rhp else None
    table = None
    if peers and peers.get("peers"):
        comp = peers.get("company") or {}
        lo, hi = config.SAME_SIZE_REVENUE_RANGE
        table = [{"name": f"{ipo['company_name']} (this IPO)", "revenue": comp.get("revenue"), "eps": comp.get("eps"),
                  "pe": val.get("pe_issue"), "size_ratio": 1.0, "same_size": None, "is_issuer": True}]
        for p in peers["peers"]:
            ratio = p["revenue"] / comp["revenue"] if p.get("revenue") and comp.get("revenue") else None
            table.append({"name": p["name"], "revenue": p.get("revenue"), "eps": p.get("eps"), "pe": p.get("pe"),
                          "size_ratio": ratio, "same_size": bool(ratio and lo <= ratio <= hi), "is_issuer": False})
    return clean({
        "pe_issue": val.get("pe_issue"), "eps": val.get("eps"),
        "peer_pe_same_size": rhp.get("peer_median_pe_same_size") if rhp else None,
        "peer_pe_all": rhp.get("peer_median_pe_all") if rhp else None,
        "note": live["notes"].get("valuation"),
        "check": (peers or {}).get("check"), "eps_source": (peers or {}).get("eps_source"),
        "no_peers": bool((peers or {}).get("no_peers")), "peers": table,
        "same_size_range": config.SAME_SIZE_REVENUE_RANGE, "analysed": bool(val or peers),
        "risks": val.get("risks"), "use_of_proceeds": val.get("use_of_proceeds"),
        "has_pdf": bool(rhp and rhp.get("local_path") and Path(rhp["local_path"]).exists()),
    })


@router.get("/ipos/{ipo_id}/governance")
def governance_tab(ipo_id: int):
    ipo = get_ipo(ipo_id)
    rhp = _rhp(ipo_id)
    val = one("SELECT fraud_flag, fraud_note FROM valuation WHERE ipo_id=?", (ipo_id,)) or {}
    with get_conn() as conn:
        live = _live_score(conn, ipo)
    lit = jload(rhp.get("litigation")) if rhp else None
    names = {"company": "Against the company", "directors": "Against directors", "promoters": "Against promoters"}
    rows = None
    if lit:
        rows = [{"who": names[k], "criminal": v[0], "tax": v[1], "regulatory": v[2], "sebi": v[3], "civil": v[4],
                 "amount": v[5] if len(v) > 5 else None} for k, v in lit.items() if k in names]
    return clean({"note": live["notes"].get("governance"), "litigation": rows,
                  "fraud_flag": bool(val.get("fraud_flag")), "fraud_note": val.get("fraud_note") or ""})


class FraudFlag(BaseModel):
    fraud_flag: bool
    fraud_note: str = ""


@router.put("/ipos/{ipo_id}/fraud-flag")
def set_fraud_flag(ipo_id: int, body: FraudFlag):
    ipo = get_ipo(ipo_id)
    with get_conn() as conn:
        conn.execute("INSERT OR IGNORE INTO valuation(ipo_id, last_updated) VALUES (?, ?)", (ipo_id, now()))
        conn.execute("UPDATE valuation SET fraud_flag=?, fraud_note=?, last_updated=? WHERE ipo_id=?",
                     (int(body.fraud_flag), body.fraud_note, now(), ipo_id))
        save_score(conn, score_ipo(conn, ipo))
    return {"ok": True}


@router.get("/ipos/{ipo_id}/listing")
def listing_tab(ipo_id: int):
    ipo = get_ipo(ipo_id)
    return clean({"listing": one("SELECT * FROM listing_result WHERE ipo_id=?", (ipo_id,)),
                  "expected_date": ipo.get("listing_date")})


# ------------------------------------------------------------------ PDFs
@router.get("/ipos/{ipo_id}/rhp.pdf")
def rhp_pdf(ipo_id: int):
    r = one("SELECT local_path FROM rhp_analysis WHERE ipo_id=?", (ipo_id,))
    if not r or not r["local_path"] or not Path(r["local_path"]).exists():
        raise HTTPException(404, "RHP PDF not saved")
    return FileResponse(r["local_path"], media_type="application/pdf", filename=Path(r["local_path"]).name)


@router.get("/ipos/{ipo_id}/anchor.pdf")
def anchor_pdf(ipo_id: int):
    r = one("SELECT local_path FROM anchor_document WHERE ipo_id=?", (ipo_id,))
    if not r or not r["local_path"] or not Path(r["local_path"]).exists():
        raise HTTPException(404, "Anchor PDF not saved")
    return FileResponse(r["local_path"], media_type="application/pdf", filename=Path(r["local_path"]).name)
