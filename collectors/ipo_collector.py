"""IPO list from NSE: current issues, upcoming issues, and recent past issues
(past issues give the listing date and final issue price)."""
import logging
import re
from datetime import date, timedelta

import config
from collectors import nse_client as nse
from database import add_alert, now, upsert_ipo

log = logging.getLogger(__name__)

SRC_CURRENT = "https://www.nseindia.com/market-data/all-upcoming-issues-ipo"
SRC_PAST = "https://www.nseindia.com/market-data/all-upcoming-issues-ipo (past issues)"


def _board(series, segment=None):
    """'SME', 'Mainboard' (equity), or None for debt/REIT/InvIT issues."""
    txt = f"{series or ''} {segment or ''}".upper()
    if "SME" in txt:
        return "SME"
    if "EQ" in txt.split() or "EQUITY" in txt:
        return "Mainboard"
    return None


def _from_current(item, status_default):
    lo, hi = nse.parse_price_band(item.get("issuePrice"))
    shares = nse.to_float(item.get("issueSize"))
    return {
        "company_name": (item.get("companyName") or "").strip(),
        "symbol": (item.get("symbol") or "").strip().upper() or None,
        "exchange": "NSE",
        "board": _board(item.get("series"), item.get("segment")),
        "open_date": nse.parse_date(item.get("issueStartDate") or item.get("orderStartDate")),
        "close_date": nse.parse_date(item.get("issueEndDate") or item.get("orderEndDate")),
        "price_band_low": lo, "price_band_high": hi,
        "status": item.get("status") or status_default,
        "source": "NSE", "source_url": SRC_CURRENT,
        "verification_status": "official",
        "notes": f"NSE shares offered (excl. anchor portion): {int(shares):,}" if shares else None,
        "retrieved_at": now(),
    }


_UNIT_TO_CR = {"million": 0.1, "mn": 0.1, "billion": 100, "bn": 100, "crore": 1, "crores": 1,
               "cr": 1, "lakh": 0.01, "lakhs": 0.01}


def _segment_value_cr(seg, price):
    m = re.search(r"(?:Rs\.?|₹|INR)\s*([\d.]+)\s*(million|mn|billion|bn|crores?|cr|lakhs?)\b", seg, re.I)
    if m:
        return float(m.group(1)) * _UNIT_TO_CR[m.group(2).lower()]
    m = re.search(r"([\d]{4,})\s+equity shares", seg, re.I)
    if m and price:
        return int(m.group(1)) * price / 1e7
    return None


def parse_issue_size_cr(text, price):
    """NSE 'Issue Size' text -> total issue size in Rs crore (OFS valued at `price`).
    E.g. 'Fresh issue aggregating up to Rs. 1920 million and Offer for Sale of up to
    8,835,382 Equity Shares (Anchor ... )' -> 192 + 8835382*price/1e7."""
    if not text:
        return None
    t = text.replace(",", "")
    parts = re.split(r"(?i)(fresh issue|offer for sale)", t)
    total, found = 0.0, False
    for i in range(1, len(parts) - 1, 2):
        seg = re.split(r"[(]", parts[i + 1])[0]
        v = _segment_value_cr(seg, price)
        if v is not None:
            total, found = total + v, True
    if not found:
        v = _segment_value_cr(re.split(r"[(]", t)[0], price)
        if v is not None:
            total, found = v, True
    return round(total, 2) if found else None


def enrich_issue_info(conn, limit=200) -> str:
    """Fill lot size, issue size and lead managers from NSE IPO detail
    for IPOs that are missing them (one request per IPO, only once)."""
    todo = conn.execute("""SELECT * FROM ipo WHERE symbol IS NOT NULL
                           AND (lot_size IS NULL OR issue_size_cr IS NULL)
                           AND COALESCE(notes,'') NOT LIKE '%[issue info checked]%'
                           ORDER BY COALESCE(open_date,'9999') DESC LIMIT ?""", (limit,)).fetchall()
    filled = 0
    for ipo in todo:
        ipo = dict(ipo)
        try:
            d = nse.get_json(f"/api/ipo-detail?symbol={ipo['symbol']}&series=EQ")
        except Exception as e:
            log.warning("issue info failed for %s: %s", ipo["symbol"], e)
            continue
        info = {(r.get("title") or "").strip(): str(r.get("value") or "").strip('" ')
                for r in (d.get("issueInfo") or {}).get("dataList", [])}
        lot = None
        m = re.search(r"([\d,]+)\s*Equity Shares", info.get("Bid Lot", ""), re.I)
        if m:
            lot = int(m.group(1).replace(",", ""))
        price = ipo.get("issue_price") or ipo.get("price_band_high")
        size = parse_issue_size_cr(info.get("Issue Size"), price)
        notes = (ipo.get("notes") or "")
        if info.get("Book Running Lead Managers") and "Lead managers:" not in notes:
            notes += f" Lead managers: {info['Book Running Lead Managers']}."
        if size and "Issue size" not in notes:
            notes += f" Issue size estimated at Rs {price} (upper band/issue price) from NSE text."
        notes = (notes + " [issue info checked]").strip()
        conn.execute("UPDATE ipo SET lot_size=COALESCE(lot_size, ?), issue_size_cr=COALESCE(issue_size_cr, ?), "
                     "notes=?, last_updated=? WHERE ipo_id=?", (lot, size, notes, now(), ipo["ipo_id"]))
        filled += 1 if (lot or size) else 0
    return f"Issue info (lot/issue size) filled for {filled} of {len(todo)} IPO(s)"


def collect_ipos(conn) -> list[str]:
    msgs, new, updated = [], 0, 0
    items = []
    for path, status in (("/api/ipo-current-issue", "Active"),
                         ("/api/all-upcoming-issues?category=ipo", "Upcoming")):
        data = nse.get_json(path)
        data = data if isinstance(data, list) else data.get("data", [])
        items += [_from_current(i, status) for i in data]
    for rec in items:
        if not rec["company_name"] or rec["board"] is None:   # skip debt / REIT / InvIT
            continue
        if config.MAINBOARD_ONLY and rec["board"] != "Mainboard":
            continue
        ipo_id, created = upsert_ipo(conn, rec)
        if created:
            new += 1
            add_alert(conn, "ipo_new", f"New mainboard IPO: {rec['company_name']} ({rec['symbol']}) "
                                       f"{rec['open_date']} to {rec['close_date']}, band "
                                       f"{rec['price_band_low']}-{rec['price_band_high']}", ipo_id)
        else:
            updated += 1
    msgs.append(f"{len(items)} current/upcoming issues from NSE; {new} new, {updated} existing (mainboard only)"
                if config.MAINBOARD_ONLY else f"{len(items)} issues; {new} new")

    # Past issues: fill listing date / final issue price for IPOs we track
    past = nse.get_json("/api/public-past-issues")
    past = past if isinstance(past, list) else past.get("data", [])
    cutoff = (date.today() - timedelta(days=60)).isoformat()
    filled = 0
    for p in past:
        sym = (p.get("symbol") or "").strip().upper()
        ldate = nse.parse_date(p.get("listingDate"))
        if not sym or not ldate or ldate < cutoff:
            continue
        row = conn.execute("SELECT ipo_id, listing_date, issue_price, verification_status FROM ipo "
                           "WHERE symbol=?", (sym,)).fetchone()
        if not row:
            continue
        price = nse.to_float(p.get("issuePrice"))
        changes = {}
        if not row["listing_date"]:
            changes["listing_date"] = ldate
        if price and not row["issue_price"]:
            changes["issue_price"] = price
        if changes:
            sets = ", ".join(f"{k}=?" for k in changes)
            conn.execute(f"UPDATE ipo SET {sets}, last_updated=? WHERE ipo_id=?",
                         [*changes.values(), now(), row["ipo_id"]])
            filled += 1
    msgs.append(f"Past issues checked; listing date/issue price filled for {filled} tracked IPO(s)")
    conn.execute("UPDATE ipo SET status='Closed', last_updated=? WHERE close_date < ? "
                 "AND status IN ('Active','Forthcoming','Upcoming')", (now(), date.today().isoformat()))
    msgs.append(enrich_issue_info(conn))
    return msgs
