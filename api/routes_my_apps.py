"""My applications: a log of the IPOs you applied for, what you got, and how it turned out.

Each entry keeps what the app said when you applied (score, band, expected listing gain), so the
summary can show whether following the bands helped, compared with every IPO that listed meanwhile.
Profit is gross of tax; enter brokerage/taxes in 'charges' if you want them deducted.
"""
from datetime import date

import re

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import config
from analysis.ipo_score import PROVISIONAL_BAND
from api.common import clean, get_ipo
from database import MY_APPS_SCHEMA, get_conn, now, rows

router = APIRouter(prefix="/api/my-applications", tags=["my applications"])

CATEGORIES = ["Retail", "Small HNI", "Big HNI", "Employee", "Shareholder"]
ALLOTMENT = ["pending", "allotted", "not_allotted", "withdrawn"]


def _ensure(conn):
    conn.executescript(MY_APPS_SCHEMA)   # the table exists even if the server started before it was added


def _snapshot_at(conn, ipo: dict, applied_on: str | None) -> dict:
    """What the app said at the end of the day you applied (or now, if that is earlier)."""
    as_of = min(f"{applied_on}T23:59:59", now()) if applied_on else now()
    s = conn.execute("""SELECT normalized_score, band, rationale, timestamp, model_version FROM score_snapshot
                        WHERE ipo_id=? AND timestamp<=? ORDER BY (model_version=?) DESC, timestamp DESC LIMIT 1""",
                     (ipo["ipo_id"], as_of, config.MODEL_VERSION)).fetchone()
    exp = None
    try:
        from analysis.expected_gain import expected_gain
        e = expected_gain(conn, ipo, as_of=as_of)
        exp = e["estimate"] if e else None
    except Exception:
        pass
    band = s["band"] if s else None
    if s and band == PROVISIONAL_BAND:       # bidding open: keep the band at the figures of that moment
        m = re.search(r"at current figures: ([^\]]+)\]", s["rationale"] or "")
        band = m.group(1).strip() if m else band
    return {"score_at_apply": s["normalized_score"] if s else None, "band_at_apply": band,
            "snapshot_at_apply": s["timestamp"] if s else None, "model_at_apply": s["model_version"] if s else None,
            "expected_at_apply": exp}


class AppIn(BaseModel):
    ipo_id: int
    account: str = "Self"
    category: str = "Retail"
    applied_on: date | None = None
    lots_applied: int = Field(1, ge=1)
    bid_price: float | None = Field(None, gt=0)
    allotment: str = "pending"
    lots_allotted: int | None = Field(None, ge=0)
    sell_date: date | None = None
    sell_price: float | None = Field(None, gt=0)
    charges: float | None = Field(None, ge=0)
    notes: str | None = None


def _check(a: AppIn) -> dict:
    if a.category not in CATEGORIES:
        raise HTTPException(400, f"category must be one of {CATEGORIES}")
    if a.allotment not in ALLOTMENT:
        raise HTTPException(400, f"allotment must be one of {ALLOTMENT}")
    d = a.model_dump()
    d["account"] = (a.account or "Self").strip() or "Self"
    if a.allotment == "allotted":
        d["lots_allotted"] = a.lots_allotted or 1
        if d["lots_allotted"] > a.lots_applied:
            raise HTTPException(400, "Lots allotted can't be more than lots applied")
    else:                                   # nothing allotted: no shares, nothing to sell
        d.update(lots_allotted=None, sell_date=None, sell_price=None)
    if (d["sell_price"] is None) != (d["sell_date"] is None):
        raise HTTPException(400, "Enter both the sell date and the sell price (or neither)")
    for k in ("applied_on", "sell_date"):
        d[k] = d[k].isoformat() if d[k] else None
    d["notes"] = (a.notes or "").strip() or None
    return d


@router.post("")
def create(a: AppIn):
    ipo = get_ipo(a.ipo_id)
    d = _check(a)
    with get_conn() as conn:
        _ensure(conn)
        d |= _snapshot_at(conn, ipo, d["applied_on"])
        d |= {"created_at": now(), "updated_at": now()}
        cols = list(d)
        cur = conn.execute(f"INSERT INTO my_application({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                           [d[c] for c in cols])
    return {"app_id": cur.lastrowid, "message": f"Saved your application for {ipo['company_name']}."}


@router.put("/{app_id}")
def update(app_id: int, a: AppIn):
    ipo = get_ipo(a.ipo_id)
    d = _check(a)
    with get_conn() as conn:
        _ensure(conn)
        old = conn.execute("SELECT * FROM my_application WHERE app_id=?", (app_id,)).fetchone()
        if not old:
            raise HTTPException(404, "Application not found")
        if old["ipo_id"] != d["ipo_id"] or old["applied_on"] != d["applied_on"]:
            d |= _snapshot_at(conn, ipo, d["applied_on"])     # different IPO or date: re-record what the app said
        d["updated_at"] = now()
        conn.execute(f"UPDATE my_application SET {', '.join(f'{c}=?' for c in d)} WHERE app_id=?",
                     [*d.values(), app_id])
    return {"message": f"Updated your application for {ipo['company_name']}."}


@router.delete("/{app_id}")
def delete(app_id: int):
    with get_conn() as conn:
        _ensure(conn)
        n = conn.execute("DELETE FROM my_application WHERE app_id=?", (app_id,)).rowcount
    if not n:
        raise HTTPException(404, "Application not found")
    return {"message": "Deleted."}


def _row(r: dict, today: str) -> dict:
    lot = r["lot_size"] or 0
    issue = r["issue_price"] or r["l_issue"] or r["price_band_high"]
    bid = r["bid_price"] or r["price_band_high"]
    shares = (r["lots_allotted"] or 0) * lot if r["allotment"] == "allotted" else 0
    out = {**r, "issue_used": issue, "issue_assumed": not (r["issue_price"] or r["l_issue"]),
           "amount_applied": r["lots_applied"] * lot * bid if lot and bid else None,
           "shares": shares, "invested": shares * issue if shares and issue else None,
           "realized": None, "unrealized": None, "pnl": None, "ret_pct": None,
           "at_open": None, "at_close1": None, "exit_vs_open": None}
    listed = r["listing_price"] is not None
    if r["allotment"] == "withdrawn":
        status = "Withdrawn"
    elif r["allotment"] == "not_allotted":
        status = "Not allotted"
    elif r["allotment"] == "pending":
        status = "Allotment not entered" if listed or (r["close_date"] and r["close_date"] < today and
                                                       r["listing_date"] and r["listing_date"] <= today) \
            else "Awaiting allotment"
    elif r["sell_price"] is not None:
        status = "Sold"
    elif listed:
        status = "Holding"
    else:
        status = "Allotted – awaiting listing"
    out["status"] = status
    if shares and issue:
        if listed:
            out["at_open"] = (r["listing_price"] - issue) * shares
            if r["closing_price_day1"] is not None:
                out["at_close1"] = (r["closing_price_day1"] - issue) * shares
        if status == "Sold":
            out["realized"] = (r["sell_price"] - issue) * shares - (r["charges"] or 0)
            out["pnl"] = out["realized"]
            if out["at_open"] is not None:
                out["exit_vs_open"] = out["realized"] - out["at_open"]
        elif status == "Holding" and r["latest_price"] is not None:
            out["unrealized"] = (r["latest_price"] - issue) * shares - (r["charges"] or 0)
            out["pnl"] = out["unrealized"]
        if out["pnl"] is not None and out["invested"]:
            out["ret_pct"] = 100 * out["pnl"] / out["invested"]
    out["blocked"] = out["amount_applied"] if status == "Awaiting allotment" else None
    # where the stock is now (latest close the monitor fetched), for every listed IPO
    latest = r["latest_price"]
    out["now_pct"] = 100 * (latest / issue - 1) if latest and issue else None
    out["current_value"] = latest * shares if latest and shares and status == "Holding" else None
    # sold: what the same shares would be worth today, compared with what you got
    out["if_held"] = (latest - issue) * shares if latest and shares and issue and status == "Sold" else None
    out["held_vs_sold"] = (out["if_held"] - out["realized"]) if out["if_held"] is not None and out["realized"] is not None else None
    snap = r["snapshot_at_apply"]
    out["provisional_at_apply"] = bool(snap and r["close_date"] and snap < f"{r['close_date']}T17:00")
    return out


def _final_bands(conn) -> pd.DataFrame:
    """Every listed IPO with its last current-model band before listing (what the app said at the close)."""
    df = pd.DataFrame(rows(conn, """
        SELECT i.ipo_id, i.company_name, i.symbol, l.listing_date, l.listing_day_return_percent AS gain,
               (SELECT s.band FROM score_snapshot s WHERE s.ipo_id=i.ipo_id AND s.model_version=?
                  AND s.timestamp < l.listing_date ORDER BY s.timestamp DESC LIMIT 1) AS band
        FROM ipo i JOIN listing_result l USING(ipo_id) WHERE l.listing_day_return_percent IS NOT NULL""",
                           (config.MODEL_VERSION,)))
    return df


@router.get("")
def list_all():
    today = date.today().isoformat()
    with get_conn() as conn:
        _ensure(conn)
        raw = rows(conn, """
            SELECT a.*, i.company_name, i.symbol, i.lot_size, i.issue_price, i.price_band_low, i.price_band_high,
                   i.open_date, i.close_date, i.listing_date, i.status AS ipo_status,
                   l.issue_price AS l_issue, l.listing_price, l.listing_day_return_percent AS listing_gain,
                   l.closing_price_day1, l.close_day1_return_percent AS close1_gain,
                   l.latest_price, l.latest_price_date
            FROM my_application a JOIN ipo i USING(ipo_id) LEFT JOIN listing_result l USING(ipo_id)
            ORDER BY COALESCE(i.open_date, a.applied_on, '') DESC, a.app_id DESC""")
        fb = _final_bands(conn) if raw else pd.DataFrame()
    out = [_row(r, today) for r in raw]
    df = pd.DataFrame(out)

    summary = {"applications": len(out), "ipos": len({r["ipo_id"] for r in out})}
    if out:
        st = df["status"].value_counts().to_dict()
        allotted = int((df["allotment"] == "allotted").sum())
        decided = allotted + int((df["allotment"] == "not_allotted").sum())
        sold = df[df["status"] == "Sold"]
        summary |= {
            "by_status": st, "allotted": allotted, "decided": decided,
            "allotment_rate": 100 * allotted / decided if decided else None,
            "invested": df["invested"].sum(min_count=1),
            "realized": df["realized"].sum(min_count=1), "unrealized": df["unrealized"].sum(min_count=1),
            "pnl": df["pnl"].sum(min_count=1),
            "sold": len(sold), "wins": int((sold["realized"] > 0).sum()),
            "exit_vs_open": sold["exit_vs_open"].sum(min_count=1),
            "blocked": df["blocked"].sum(min_count=1),
            "pending_allotment": int((df["status"] == "Allotment not entered").sum()),
            "holding_value": df["current_value"].sum(min_count=1),
            "holding_cost": df.loc[df["status"] == "Holding", "invested"].sum(min_count=1),
            "held_vs_sold": df["held_vs_sold"].sum(min_count=1),
            "prices_as_of": df["latest_price_date"].dropna().max() if df["latest_price_date"].notna().any() else None,
        }

    # by the band the app showed when you applied
    by_band = []
    if out:
        df["band_at_apply"] = df["band_at_apply"].fillna("No score yet")
        order = [b for _, b in config.SCORE_BANDS] + [config.RED_FLAG_BAND, PROVISIONAL_BAND,
                                                      config.WAITING_BAND, "Insufficient data", "No score yet"]
        for band, g in df.groupby("band_at_apply", sort=False):
            by_band.append({"band": band, "applications": len(g), "allotted": int((g["allotment"] == "allotted").sum()),
                            "listing_gain_avg": g.drop_duplicates("ipo_id")["listing_gain"].mean(),
                            "pnl": g["pnl"].sum(min_count=1), "meaning": config.BAND_MEANING.get(band)})
        by_band.sort(key=lambda r: order.index(r["band"]) if r["band"] in order else 99)

    # applied vs skipped: every IPO that listed since your first application, by its band at the close
    compare = []
    if out and not fb.empty:
        first = min((r["applied_on"] or r["open_date"] or today) for r in out)
        mine = {r["ipo_id"] for r in out if r["allotment"] != "withdrawn"}
        f = fb[(fb["listing_date"] >= first) & fb["band"].notna()].copy()
        f["applied"] = f["ipo_id"].isin(mine)
        for band in [b for _, b in config.SCORE_BANDS] + [config.RED_FLAG_BAND]:
            g = f[f["band"] == band]
            if g.empty:
                continue
            a, s = g[g["applied"]], g[~g["applied"]]
            compare.append({"band": band, "listed": len(g), "median_all": g["gain"].median(),
                            "applied": len(a), "median_applied": a["gain"].median() if len(a) else None,
                            "skipped": len(s), "median_skipped": s["gain"].median() if len(s) else None,
                            "best_skipped": (s.sort_values("gain", ascending=False).head(3)[["company_name", "gain"]]
                                             .to_dict("records") if len(s) else [])})
        summary["compare_since"] = first
    return clean({"rows": out, "summary": summary, "by_band": by_band, "compare": compare,
                  "categories": CATEGORIES, "allotment_options": ALLOTMENT})
