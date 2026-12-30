"""Official NSE 'Anchor Allocation Report' (ANCHOR_<SYMBOL>.zip on nsearchives).

For each IPO: download the zip, extract the PDF (kept in data/anchor_docs/),
parse the anchor table and save the rows.
  - Text PDFs: rows are kept when they reconcile (shares x price = amount);
    status 'parsed', verification 'official doc - parsed'.
  - Scanned PDFs: Windows OCR; names + % only; status 'ocr', verification
    'OCR - needs review'. Check these against the PDF before relying on them.
  - Nothing usable: status 'needs_manual' - enter rows on the Data entry page.
"""
import io
import logging
import re
import zipfile
from datetime import datetime

import config
from collectors import nse_client as nse
from collectors import ocr
from collectors.anchor_collector import parse_anchor_text, parse_quality, pdf_to_text, save_allocations
from database import now

log = logging.getLogger(__name__)
DOC_DIR = config.DATA_DIR / "anchor_docs"
URL = "https://nsearchives.nseindia.com/content/ipo/ANCHOR_{sym}.zip"
DONE = ("parsed", "ocr", "needs_manual")


def _doc_date(text):
    m = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)"
                  r"\s+(\d{1,2}),?\s*(20\d\d)", text or "")
    if m:
        try:
            return datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", "%B %d %Y").date().isoformat()
        except ValueError:
            pass
    return None


def _record(conn, ipo_id, **kw):
    kw.setdefault("retrieved_at", now())
    cols = ["ipo_id", *kw]
    conn.execute(f"INSERT OR REPLACE INTO anchor_document({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                 [ipo_id, *kw.values()])


def fetch_anchor_report(conn, ipo: dict, use_ocr=True, alerts=True) -> str:
    sym = ipo["symbol"]
    url = URL.format(sym=sym)
    r = nse.get(url, timeout=60)
    if r.status_code == 404 or not r.content.startswith(b"PK"):
        _record(conn, ipo["ipo_id"], url=url, status="not_published",
                message=f"HTTP {r.status_code}: no anchor report on NSE")
        return f"{sym}: no anchor report published"
    r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content))
    pdfs = [n for n in z.namelist() if n.lower().endswith(".pdf")]
    if not pdfs:
        _record(conn, ipo["ipo_id"], url=url, status="needs_manual", message="zip has no PDF")
        return f"{sym}: zip contains no PDF"
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    data = z.read(pdfs[0])
    local = DOC_DIR / f"{sym}.pdf"
    local.write_bytes(data)

    price = ipo.get("issue_price") or ipo.get("price_band_high")
    text = pdf_to_text(data)
    rows = parse_anchor_text(text, price)
    q = parse_quality(rows)
    method, status = "text", "parsed"
    if not q["good"]:
        if use_ocr and ocr.available():
            text = ocr.pdf_ocr_text(data)
            rows = parse_anchor_text(text, ocr=True)
            q = parse_quality(rows)
            method, status = "ocr", ("ocr" if rows else "needs_manual")
        else:
            status = "needs_manual"
            rows = []
    if method == "text":
        for row in rows:
            row["verification_status"] = ("official doc - parsed" if row.get("amount_check")
                                          else "official doc - amount check failed")
    else:
        for row in rows:
            row["verification_status"] = "OCR - needs review"
    res = save_allocations(conn, ipo["ipo_id"], rows, document_url=url,
                           disclosure_date=_doc_date(text),
                           source="NSE Anchor Allocation Report", alerts=alerts) if rows else {"inserted": 0, "matched": [],
                                                                                "suggested": []}
    _record(conn, ipo["ipo_id"], url=url, local_path=str(local), status=status, method=method,
            rows_parsed=q["rows"], rows_checked=q["checked"], pct_total=q["pct_total"],
            message=f"{res['inserted']} new rows; matched {res['matched']}; suggested {res['suggested']}")
    # an anchor book adds up to ~100%; far off means rows were misread (usually OCR)
    bad_total = rows and not (90 <= (q["pct_total"] or 0) <= 110)
    if bad_total and alerts:
        from database import add_alert
        add_alert(conn, "anchor_check",
                  f"{ipo.get('company_name') or sym}: anchor rows add up to {q['pct_total']}% of the anchor "
                  f"book (should be ~100%) - check against the PDF and re-enter on the Data entry page",
                  ipo["ipo_id"])
    return (f"{sym}: {status} via {method}, {q['rows']} rows ({q['checked']} reconciled, "
            f"{q['pct_total']}% of anchor book), watchlist matched {res['matched'] or '-'}, "
            f"suggested {res['suggested'] or '-'}"
            + (" - CHECK: total should be ~100%, rows were probably misread" if bad_total else ""))


def collect_current(conn) -> list[str]:
    """Daily: fetch reports for IPOs opening soon / open now that don't have one yet.
    The report is normally published the working day before the issue opens."""
    from datetime import date, timedelta
    today = date.today()
    ipos = [dict(r) for r in conn.execute(
        """SELECT i.* FROM ipo i LEFT JOIN anchor_document d ON d.ipo_id = i.ipo_id
           WHERE i.symbol IS NOT NULL AND i.open_date BETWEEN ? AND ?
             AND COALESCE(d.status, '') NOT IN ('parsed', 'ocr', 'needs_manual')""",
        ((today - timedelta(days=7)).isoformat(), (today + timedelta(days=7)).isoformat()))]
    if not ipos:
        return ["No IPOs waiting for an anchor report"]
    out = []
    for ipo in ipos:
        try:
            out.append(fetch_anchor_report(conn, ipo))
        except Exception as e:
            log.exception("anchor report failed for %s", ipo["symbol"])
            _record(conn, ipo["ipo_id"], url=URL.format(sym=ipo["symbol"]), status="error", message=str(e))
            out.append(f"{ipo['symbol']}: ERROR {e}")
    return out
