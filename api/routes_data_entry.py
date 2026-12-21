"""Data entry page: manual IPO, anchor allocations, subscription, valuation and listing result.

Manual entries are marked 'manually checked' and are not overwritten by the collectors.
"""
from datetime import date

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from analysis.ipo_score import save_score, score_ipo
from api.common import clean, get_ipo, one, q
from collectors.anchor_collector import parse_anchor_text, pdf_to_text, save_allocations
from database import add_alert, get_conn, now, upsert_ipo

router = APIRouter(prefix="/api/data-entry", tags=["data-entry"])


def num(v):
    """0 / empty means 'not entered' (same as the Streamlit form)."""
    return None if v in (None, "", 0) else v


# ------------------------------------------------------------------ IPO picker
@router.get("/ipo-options")
def ipo_options():
    rows = q("SELECT ipo_id, company_name, symbol, open_date FROM ipo ORDER BY COALESCE(open_date,'') DESC")
    return [{"ipo_id": r["ipo_id"],
             "label": f"{r['company_name']} ({r['symbol'] or 'no symbol'}) - {r['open_date'] or 'date?'}"}
            for r in rows]


# ------------------------------------------------------------------ IPO
class IpoIn(BaseModel):
    company_name: str
    symbol: str | None = None
    board: str = "Mainboard"
    open_date: date | None = None
    close_date: date | None = None
    listing_date: date | None = None
    price_band_low: float | None = None
    price_band_high: float | None = None
    issue_price: float | None = None
    issue_size_cr: float | None = None
    lot_size: int | None = None
    source: str = "Manual entry"
    source_url: str | None = None
    notes: str | None = None


@router.post("/ipo")
def save_ipo(body: IpoIn):
    name = body.company_name.strip()
    if not name:
        raise HTTPException(400, "Company name is required")
    if body.board not in ("Mainboard", "SME"):
        raise HTTPException(400, "Board must be Mainboard or SME")
    sym = (body.symbol or "").upper().strip()
    iso = lambda d: d.isoformat() if d else None
    with get_conn() as conn:
        iid, created = upsert_ipo(conn, {
            "company_name": name, "symbol": sym or None, "board": body.board, "exchange": "NSE/BSE",
            "open_date": iso(body.open_date), "close_date": iso(body.close_date),
            "listing_date": iso(body.listing_date), "price_band_low": num(body.price_band_low),
            "price_band_high": num(body.price_band_high), "issue_price": num(body.issue_price),
            "issue_size_cr": num(body.issue_size_cr), "lot_size": num(body.lot_size),
            "status": "Upcoming", "source": body.source, "source_url": body.source_url,
            "verification_status": "manually checked", "notes": body.notes}, overwrite_manual=True)
        if created:
            add_alert(conn, "ipo_new", f"New IPO added manually: {name}", iid)
    return {"ipo_id": iid, "created": created,
            "message": "Created." if created else "Updated existing IPO."}


# ------------------------------------------------------------------ anchor allocations
def _price(ipo: dict):
    return ipo["issue_price"] or ipo["price_band_high"]


class AnchorText(BaseModel):
    ipo_id: int
    text: str


@router.post("/anchors/parse-text")
def parse_text(body: AnchorText):
    ipo = get_ipo(body.ipo_id)
    return clean({"rows": parse_anchor_text(body.text, _price(ipo)) if body.text.strip() else []})


@router.post("/anchors/parse-pdf")
async def parse_pdf(ipo_id: int = Form(...), file: UploadFile = File(...)):
    ipo = get_ipo(ipo_id)
    data = await file.read()
    try:
        text = pdf_to_text(data)
    except Exception as e:     # not a PDF, encrypted, damaged
        raise HTTPException(400, f"Could not read this PDF: {e}")
    return clean({"text": text[:5000], "rows": parse_anchor_text(text, _price(ipo)) if text.strip() else []})


class AnchorRow(BaseModel):
    disclosed_investor_name: str = ""
    shares_allocated: float | None = None
    allocation_percent: float | None = None
    allocation_amount: float | None = None


class AnchorSave(BaseModel):
    ipo_id: int
    rows: list[AnchorRow]
    document_url: str | None = None
    disclosure_date: date | None = None
    verification_status: str = "manually checked"


@router.post("/anchors")
def save_anchors(body: AnchorSave):
    get_ipo(body.ipo_id)
    if body.verification_status not in ("manually checked", "official", "parsed - needs review"):
        raise HTTPException(400, "Unknown verification status")
    recs = [r.model_dump() | {"disclosed_investor_name": r.disclosed_investor_name.strip()}
            for r in body.rows if r.disclosed_investor_name.strip()]
    with get_conn() as conn:
        res = save_allocations(conn, body.ipo_id, recs, body.document_url or None,
                               (body.disclosure_date or date.today()).isoformat(),
                               source="Manual entry", verification_status=body.verification_status)
    return clean({**res, "message": f"Saved {res['inserted']} rows ({res['duplicates']} duplicates skipped). "
                                    f"Watchlist matches: {res['matched'] or 'none'}. "
                                    f"Suggestions to review: {res['suggested'] or 'none'}."})


# ------------------------------------------------------------------ subscription
class SubIn(BaseModel):
    ipo_id: int
    qib: float | None = None
    nii: float | None = None
    bnii: float | None = None
    snii: float | None = None
    retail: float | None = None
    employee: float | None = None
    total: float | None = None
    data_date: date
    data_time: str              # HH:MM or HH:MM:SS
    source: str = "Manual (NSE/BSE website)"


@router.post("/subscription")
def save_subscription(body: SubIn):
    get_ipo(body.ipo_id)
    t = body.data_time.strip()
    if len(t) == 5:
        t += ":00"
    if len(t) != 8 or t[2] != ":" or t[5] != ":":
        raise HTTPException(400, "Data time must be HH:MM")
    for k in ("qib", "nii", "bnii", "snii", "retail", "employee", "total"):
        v = getattr(body, k)
        if v is not None and v < 0:
            raise HTTPException(400, f"{k} cannot be negative")
    with get_conn() as conn:
        conn.execute("""INSERT OR IGNORE INTO subscription_snapshot
            (ipo_id, timestamp, retrieved_at, qib_multiple, nii_multiple, bnii_multiple,
             snii_multiple, retail_multiple, employee_multiple, total_multiple, source,
             verification_status)
            VALUES (?,?,?,?,?,?,?,?,?,?,?, 'manually checked')""",
                     (body.ipo_id, f"{body.data_date.isoformat()}T{t}", now(),
                      num(body.qib), num(body.nii), num(body.bnii), num(body.snii), num(body.retail),
                      num(body.employee), num(body.total), body.source))
        ipo_row = conn.execute("SELECT * FROM ipo WHERE ipo_id=?", (body.ipo_id,)).fetchone()
        save_score(conn, score_ipo(conn, dict(ipo_row)))
    return {"message": "Saved, and the score was recalculated."}


# ------------------------------------------------------------------ valuation
@router.get("/valuation/{ipo_id}")
def get_valuation(ipo_id: int):
    get_ipo(ipo_id)
    return clean(one("SELECT * FROM valuation WHERE ipo_id=?", (ipo_id,)) or {})


class ValIn(BaseModel):
    eps: float | None = None
    pe_issue: float | None = None
    pb: float | None = None
    debt_cr: float | None = None
    manual_rating: int | None = None
    peers: str = ""
    revenue_trend: str = ""
    profit_trend: str = ""
    risks: str = ""
    use_of_proceeds: str = ""
    source: str = ""


@router.put("/valuation/{ipo_id}")
def save_valuation(ipo_id: int, body: ValIn):
    get_ipo(ipo_id)
    if body.manual_rating is not None and body.manual_rating not in (1, 2, 3, 4, 5):
        raise HTTPException(400, "Manual rating must be 1-5")
    ev = one("SELECT * FROM valuation WHERE ipo_id=?", (ipo_id,)) or {}
    with get_conn() as conn:
        # keep fields set elsewhere (auto peer median from the RHP, fraud flag)
        conn.execute("""INSERT OR REPLACE INTO valuation(ipo_id, eps, pe_issue, pb, debt_cr,
            revenue_trend, profit_trend, peers, manual_rating, risks, use_of_proceeds, source,
            peer_median_pe, notes, fraud_flag, fraud_note, last_updated)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (ipo_id, body.eps if body.eps not in (None, 0) else None, num(body.pe_issue), num(body.pb),
                      num(body.debt_cr), body.revenue_trend, body.profit_trend, body.peers, body.manual_rating,
                      body.risks, body.use_of_proceeds, body.source, ev.get("peer_median_pe"), ev.get("notes"),
                      int(ev.get("fraud_flag") or 0), ev.get("fraud_note"), now()))
    return {"message": "Saved."}


# ------------------------------------------------------------------ listing result
class ListingIn(BaseModel):
    ipo_id: int
    listing_date: date
    issue_price: float
    listing_price: float
    close_price: float | None = None
    source: str = "Manual (NSE/BSE)"


@router.post("/listing")
def save_listing(body: ListingIn):
    get_ipo(body.ipo_id)
    ip, lp = body.issue_price, body.listing_price
    if not ip or not lp or ip <= 0 or lp <= 0:
        raise HTTPException(400, "Issue price and listing price are required")
    r = lambda p: round(100 * (p - ip) / ip, 2) if p else None
    cp = num(body.close_price)
    with get_conn() as conn:
        conn.execute("""INSERT OR REPLACE INTO listing_result(ipo_id, listing_date, issue_price,
            listing_price, listing_day_return_percent, closing_price_day1, close_day1_return_percent,
            source, verification_status, retrieved_at) VALUES (?,?,?,?,?,?,?,?, 'manually checked', ?)""",
                     (body.ipo_id, body.listing_date.isoformat(), ip, lp, r(lp), cp, r(cp), body.source, now()))
        conn.execute("UPDATE ipo SET listing_date=?, status='Listed' WHERE ipo_id=?",
                     (body.listing_date.isoformat(), body.ipo_id))
    return {"message": "Saved.", "listing_gain": r(lp), "close_gain": r(cp)}
