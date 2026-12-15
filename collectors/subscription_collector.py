"""Category-wise subscription from NSE for IPOs currently open (or closed in the
last 2 days, to capture the final figure). One snapshot per NSE update time."""
import json
import logging
from datetime import date, datetime, timedelta

from collectors import nse_client as nse
from database import now, rows

log = logging.getLogger(__name__)


def _parse_update_time(s):
    # 'Updated as on 27-Nov-2026 17:03:00'
    s = (s or "").replace("Updated as on", "").strip()
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M"):
        try:
            return datetime.strptime(s.title(), fmt).isoformat(timespec="seconds")
        except ValueError:
            pass
    return None


def parse_categories(data_list):
    out = {"qib_multiple": None, "nii_multiple": None, "retail_multiple": None,
           "employee_multiple": None, "shareholder_multiple": None, "total_multiple": None}
    other = {}
    for r in data_list:
        cat = (r.get("category") or "").strip()
        val = nse.to_float(r.get("noOfTotalMeant") if r.get("noOfTotalMeant") not in (None, "") else r.get("noOfTime"))
        if val is None or cat.lower() == "category":
            continue
        c = cat.lower()
        sr = str(r.get("srNo") or "")
        if c.startswith("qualified institutional"):
            out["qib_multiple"] = val
        elif c == "non institutional investors":
            out["nii_multiple"] = val
        elif c.startswith("retail individual"):
            out["retail_multiple"] = val
        elif "employee" in c:
            out["employee_multiple"] = val
        elif "shareholder" in c:
            out["shareholder_multiple"] = val
        elif c == "total":
            out["total_multiple"] = val
        else:
            other[f"{sr} {cat}".strip()] = round(val, 4)
            if "more than ten lakh" in c:
                out["bnii_multiple"] = val      # big HNI: bids above Rs 10 lakh
            elif "upto ten lakh" in c:
                out["snii_multiple"] = val      # small HNI: Rs 2-10 lakh
    out.setdefault("bnii_multiple", None)
    out.setdefault("snii_multiple", None)
    return out, other


def collect_subscriptions(conn) -> list[str]:
    today = date.today()
    ipos = rows(conn, """SELECT ipo_id, symbol, company_name FROM ipo WHERE symbol IS NOT NULL
                         AND open_date <= ? AND close_date >= ?""",
                (today.isoformat(), (today - timedelta(days=2)).isoformat()))
    if not ipos:
        return ["No IPOs open for bidding right now"]
    msgs = []
    for ipo in ipos:
        try:
            d = nse.get_json(f"/api/ipo-active-category?symbol={ipo['symbol']}")
            vals, other = parse_categories(d.get("dataList") or [])
            if all(v is None for v in vals.values()):
                msgs.append(f"{ipo['symbol']}: no subscription data published")
                continue
            ts = _parse_update_time(d.get("updateTime")) or now()
            cur = conn.execute(
                """INSERT OR IGNORE INTO subscription_snapshot
                   (ipo_id, timestamp, retrieved_at, retail_multiple, nii_multiple, qib_multiple,
                    employee_multiple, shareholder_multiple, total_multiple, other_category_values,
                    bnii_multiple, snii_multiple, source, source_url, verification_status)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'NSE', ?, 'official')""",
                (ipo["ipo_id"], ts, now(), vals["retail_multiple"], vals["nii_multiple"],
                 vals["qib_multiple"], vals["employee_multiple"], vals["shareholder_multiple"],
                 vals["total_multiple"], json.dumps(other), vals["bnii_multiple"], vals["snii_multiple"],
                 f"https://www.nseindia.com/api/ipo-active-category?symbol={ipo['symbol']}"))
            fmt = lambda v: f"{v:.2f}x" if v is not None else "-"
            msgs.append(f"{ipo['symbol']} @ {ts}: QIB {fmt(vals['qib_multiple'])}, "
                        f"big HNI {fmt(vals['bnii_multiple'])}, NII {fmt(vals['nii_multiple'])}, "
                        f"Retail {fmt(vals['retail_multiple'])}, Total {fmt(vals['total_multiple'])}"
                        + ("" if cur.rowcount else " (unchanged, skipped)"))
        except Exception as e:
            log.exception("subscription failed for %s", ipo["symbol"])
            msgs.append(f"{ipo['symbol']}: ERROR {e}")
    return msgs
