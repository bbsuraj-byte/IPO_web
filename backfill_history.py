"""One-off historical backfill (safe to re-run - it resumes and skips duplicates).

    .venv\\Scripts\\python.exe backfill_history.py            # last 12 months
    .venv\\Scripts\\python.exe backfill_history.py --months 6
    .venv\\Scripts\\python.exe backfill_history.py --no-ocr   # skip scanned PDFs (faster)

For every MAINBOARD IPO listed on NSE in the period:
  1. IPO record (dates, price band, final issue price, listing date) - NSE past issues
  2. Final category-wise subscription - NSE IPO detail
  3. Official Anchor Allocation Report - parsed (text) or OCR (scanned)
  4. Listing-day and latest prices - Yahoo Finance
  5. A *reconstructed* score as of the close date (final subscription + anchors
     only; no valuation), clearly labelled, so the backtest has history.
"""
import argparse
import json
import logging
import time
from datetime import date, timedelta

import config
from analysis.ipo_score import save_score, score_ipo
from collectors import anchor_report_collector as arc
from collectors import nse_client as nse
from collectors.listing_collector import collect_listings
from collectors.subscription_collector import parse_categories
from daily_monitor import backup_db, setup_logging
from database import get_conn, init_db, now, rows, upsert_ipo

RECON = "[Reconstructed at close from final subscription + anchors; no valuation] "


def rescore_reconstructed(conn) -> int:
    """Rebuild reconstructed (historical) scores, e.g. after approving anchor
    matches. Live scores recorded by the daily monitor are never touched."""
    from analysis.anchor_score import rematch_all
    rematch_all(conn)
    conn.execute("DELETE FROM score_snapshot WHERE rationale LIKE '[Reconstructed%'")
    made = 0
    todo = rows(conn, """SELECT * FROM ipo WHERE source='NSE past issues' AND close_date IS NOT NULL
                         AND ipo_id NOT IN (SELECT ipo_id FROM score_snapshot) ORDER BY close_date""")
    for ipo in todo:
        res = score_ipo(conn, ipo, as_of=f"{ipo['close_date']}T18:00:00")
        res["rationale"] = RECON + res["rationale"]
        made += save_score(conn, res)
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--no-ocr", action="store_true")
    ap.add_argument("--rescore", action="store_true", help="only rebuild reconstructed scores")
    args = ap.parse_args()
    setup_logging()
    if args.rescore:
        init_db()
        with get_conn() as conn:
            print("Reconstructed scores rebuilt:", rescore_reconstructed(conn))
        return
    log = logging.getLogger("backfill")
    init_db()
    log.info(backup_db())
    cutoff = (date.today() - timedelta(days=int(args.months * 30.5))).isoformat()

    past = nse.get_json("/api/public-past-issues")
    items, seen = [], set()
    allowed = {"EQUITY"} if config.MAINBOARD_ONLY else {"EQUITY", "SME"}
    for p in past:
        if (p.get("securityType") or "").upper() not in allowed:   # skips DEBT, REIT, InvIT
            continue
        sym = (p.get("symbol") or "").strip().upper()
        ldate = nse.parse_date(p.get("listingDate"))
        if not sym or sym in seen or not ldate or ldate < cutoff or ldate > date.today().isoformat():
            continue
        seen.add(sym)
        items.append((ldate, p))
    items.sort(key=lambda x: x[0])
    log.info("Backfill: %d mainboard IPOs listed since %s", len(items), cutoff)

    stats = {"ipos": 0, "subs": 0, "parsed": 0, "ocr": 0, "needs_manual": 0, "not_published": 0, "error": 0}
    for n, (ldate, p) in enumerate(items, 1):
        sym = (p.get("symbol") or "").strip().upper()
        lo, hi = nse.parse_price_band(p.get("priceRange"))
        rec = {
            "company_name": (p.get("companyName") or p.get("company") or sym).strip(),
            "symbol": sym, "exchange": "NSE", "board": "Mainboard",
            "open_date": nse.parse_date(p.get("ipoStartDate")),
            "close_date": nse.parse_date(p.get("ipoEndDate")),
            "listing_date": ldate, "issue_price": nse.to_float(p.get("issuePrice")),
            "price_band_low": lo, "price_band_high": hi, "status": "Listed",
            "source": "NSE past issues", "source_url": arc.URL.format(sym=sym).rsplit("/", 1)[0],
            "verification_status": "official", "retrieved_at": now(),
        }
        try:
            with get_conn() as conn:
                ipo_id, _ = upsert_ipo(conn, rec)
                stats["ipos"] += 1
                ipo = dict(conn.execute("SELECT * FROM ipo WHERE ipo_id=?", (ipo_id,)).fetchone())

                has_sub = conn.execute("SELECT 1 FROM subscription_snapshot WHERE ipo_id=?", (ipo_id,)).fetchone()
                if not has_sub:
                    d = nse.get_json(f"/api/ipo-detail?symbol={sym}&series=EQ")
                    vals, other = parse_categories(d.get("bidDetails") or [])
                    if any(v is not None for v in vals.values()):
                        conn.execute(
                            """INSERT OR IGNORE INTO subscription_snapshot
                               (ipo_id, timestamp, retrieved_at, retail_multiple, nii_multiple, qib_multiple,
                                employee_multiple, shareholder_multiple, total_multiple, other_category_values,
                                source, source_url, verification_status, notes)
                               VALUES (?,?,?,?,?,?,?,?,?,?, 'NSE (final, backfill)', ?, 'official',
                                       'Final subscription at issue close')""",
                            (ipo_id, f"{ipo['close_date']}T17:00:00", now(), vals["retail_multiple"],
                             vals["nii_multiple"], vals["qib_multiple"], vals["employee_multiple"],
                             vals["shareholder_multiple"], vals["total_multiple"], json.dumps(other),
                             f"https://www.nseindia.com/api/ipo-detail?symbol={sym}&series=EQ"))
                        stats["subs"] += 1

                doc = conn.execute("SELECT status FROM anchor_document WHERE ipo_id=?", (ipo_id,)).fetchone()
                if doc and doc["status"] in arc.DONE + ("not_published",):
                    msg = f"anchor report already processed ({doc['status']})"
                    stats[doc["status"]] += 1
                else:
                    msg = arc.fetch_anchor_report(conn, ipo, use_ocr=not args.no_ocr, alerts=False)
                    st = conn.execute("SELECT status FROM anchor_document WHERE ipo_id=?", (ipo_id,)).fetchone()
                    stats[st["status"] if st else "error"] += 1
            log.info("[%d/%d] %s %s: %s", n, len(items), ldate, sym, msg)
        except Exception as e:
            stats["error"] += 1
            log.exception("[%d/%d] %s failed: %s", n, len(items), sym, e)
            time.sleep(3)

    log.info("Fetching listing prices (Yahoo Finance)...")
    with get_conn() as conn:
        for m in collect_listings(conn):
            if "ERROR" in m or "no price" in m:
                log.info("listing: %s", m)

    log.info("Reconstructing pre-listing scores...")
    made = 0
    with get_conn() as conn:
        todo = rows(conn, """SELECT * FROM ipo WHERE source='NSE past issues' AND close_date IS NOT NULL
                             AND ipo_id NOT IN (SELECT ipo_id FROM score_snapshot) ORDER BY close_date""")
        for ipo in todo:
            res = score_ipo(conn, ipo, as_of=f"{ipo['close_date']}T18:00:00")
            res["rationale"] = RECON + res["rationale"]
            if save_score(conn, res):
                made += 1
    log.info("Backfill done: %s; reconstructed scores: %d", stats, made)
    print("\nSUMMARY:", stats, "reconstructed scores:", made)


if __name__ == "__main__":
    main()
