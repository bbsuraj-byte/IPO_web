"""Anchor investors page: coverage, watchlist & track record, suggested matches, discover, watchlist editor,
name spellings. Same behaviour as the Streamlit page (app.py, "Anchor investors")."""
import json
from functools import lru_cache

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from analysis.anchor_score import investor_history, investor_metrics, normalize, rematch_all
from api.common import clean, one, q
from database import get_aliases, get_conn

router = APIRouter(prefix="/api/anchors", tags=["anchors"])


def _rescore(conn) -> None:
    from analysis.ipo_score import score_active_ipos
    score_active_ipos(conn)


def _add_alias(conn, investor_id: int, names: list[str]) -> dict:
    row = conn.execute("SELECT * FROM investor WHERE investor_id=?", (investor_id,)).fetchone()
    if not row:
        raise HTTPException(404, f"Investor {investor_id} not found")
    inv = dict(row)
    al = get_aliases(inv)
    al += [n for n in names if n not in al]
    conn.execute("UPDATE investor SET aliases=? WHERE investor_id=?", (json.dumps(al), investor_id))
    return inv


# ------------------------------------------------------------------ coverage (metrics above the tabs)
@router.get("/coverage")
def coverage():
    c = {r["status"]: r["n"] for r in q("SELECT status, COUNT(*) AS n FROM anchor_document GROUP BY status")}
    return {"has_documents": bool(c), "parsed": c.get("parsed", 0), "ocr": c.get("ocr", 0),
            "needs_manual": c.get("needs_manual", 0), "not_published": c.get("not_published", 0),
            "allocations": one("SELECT COUNT(*) AS n FROM anchor_allocation")["n"]}


# ------------------------------------------------------------------ Watchlist & track record
@router.get("/investors")
def investors():
    with get_conn() as conn:
        invs = [dict(r) for r in conn.execute(
            "SELECT * FROM investor ORDER BY on_watchlist DESC, canonical_display_name")]
        out = []
        for inv in invs:
            m = investor_metrics(investor_history(conn, inv["investor_id"]))
            m.pop("shrunk_hit_rate", None)
            out.append({"investor_id": inv["investor_id"], "investor": inv["canonical_display_name"],
                        "watchlist": bool(inv["on_watchlist"]), "list": inv["list_type"],
                        "aliases": get_aliases(inv), **m})
    return clean(out)


# ------------------------------------------------------------------ Review suggested matches
@router.get("/suggestions")
def suggestions():
    sug = q("""SELECT a.allocation_id, i.company_name, a.disclosed_investor_name,
                      v.canonical_display_name AS suggested_investor, a.match_score, a.normalized_investor_id
               FROM anchor_allocation a JOIN ipo i USING(ipo_id)
               LEFT JOIN investor v ON v.investor_id=a.normalized_investor_id
               WHERE a.match_status='suggested' ORDER BY a.match_score DESC""")
    unmatched = q("""SELECT a.allocation_id, a.disclosed_investor_name, i.company_name FROM anchor_allocation a
                     JOIN ipo i USING(ipo_id) WHERE a.match_status='none' ORDER BY i.company_name""")
    invs = q("SELECT investor_id, canonical_display_name FROM investor ORDER BY canonical_display_name")
    return clean({"suggestions": sug, "unmatched": unmatched, "investors": invs})


class AllocationId(BaseModel):
    allocation_id: int


@router.post("/suggestions/approve")
def approve_suggestion(body: AllocationId):
    with get_conn() as conn:
        a = conn.execute("SELECT disclosed_investor_name, normalized_investor_id FROM anchor_allocation "
                         "WHERE allocation_id=?", (body.allocation_id,)).fetchone()
        if not a or a["normalized_investor_id"] is None:
            raise HTTPException(404, "Suggestion not found")
        _add_alias(conn, a["normalized_investor_id"], [a["disclosed_investor_name"]])
        conn.execute("UPDATE anchor_allocation SET match_status='matched', "
                     "notes=COALESCE(notes,'')||' [reviewed]' WHERE allocation_id=?", (body.allocation_id,))
        rematch_all(conn)
    return {"ok": True}


@router.post("/suggestions/reject")
def reject_suggestion(body: AllocationId):
    with get_conn() as conn:
        conn.execute("UPDATE anchor_allocation SET match_status='none', normalized_investor_id=NULL, "
                     "notes=COALESCE(notes,'')||' [reviewed]' WHERE allocation_id=?", (body.allocation_id,))
    return {"ok": True}


class BulkApprove(BaseModel):
    investor: str          # canonical display name


@router.post("/suggestions/bulk-approve")
def bulk_approve(body: BulkApprove):
    names = [r["disclosed_investor_name"] for r in q(
        """SELECT DISTINCT a.disclosed_investor_name FROM anchor_allocation a
           JOIN investor v ON v.investor_id=a.normalized_investor_id
           WHERE a.match_status='suggested' AND v.canonical_display_name=?""", (body.investor,))]
    with get_conn() as conn:
        row = conn.execute("SELECT investor_id FROM investor WHERE canonical_display_name=?",
                           (body.investor,)).fetchone()
        if not row:
            raise HTTPException(404, f"Investor {body.investor!r} not found")
        _add_alias(conn, row["investor_id"], names)
        rematch_all(conn)
    return {"approved": names}


class ManualLink(BaseModel):
    allocation_id: int
    investor_id: int


@router.post("/link")
def manual_link(body: ManualLink):
    with get_conn() as conn:
        a = conn.execute("SELECT disclosed_investor_name FROM anchor_allocation WHERE allocation_id=?",
                         (body.allocation_id,)).fetchone()
        if not a:
            raise HTTPException(404, "Allocation not found")
        inv = _add_alias(conn, body.investor_id, [a["disclosed_investor_name"]])
        conn.execute("UPDATE anchor_allocation SET match_status='matched', normalized_investor_id=?, "
                     "notes=COALESCE(notes,'')||' [reviewed]' WHERE allocation_id=?",
                     (body.investor_id, body.allocation_id))
        rematch_all(conn)
    return {"name": a["disclosed_investor_name"], "investor": inv["canonical_display_name"]}


# ------------------------------------------------------------------ Discover investors
@router.get("/discover")
def discover(min_n: int = 4, contains: str = ""):
    allr = pd.DataFrame(q("""SELECT a.disclosed_investor_name, a.ipo_id, a.verification_status, i.company_name,
                                    l.listing_day_return_percent AS ret
                             FROM anchor_allocation a JOIN ipo i USING(ipo_id)
                             LEFT JOIN listing_result l USING(ipo_id)"""))
    if allr.empty:
        return {"available": False, "rows": [], "baseline": None}
    allr["ret"] = pd.to_numeric(allr["ret"], errors="coerce")
    allr["key"] = allr["disclosed_investor_name"].map(normalize)
    allr = allr.drop_duplicates(["key", "ipo_id"])          # count each IPO once per name
    g = allr.groupby("key").agg(
        example_name=("disclosed_investor_name", "first"),
        ipos=("ipo_id", "nunique"),
        with_result=("ret", "count"),
        hit_rate_pct=("ret", lambda s: round(100 * (s.dropna() > 0).mean(), 1) if s.notna().any() else None),
        avg_return_pct=("ret", lambda s: round(s.mean(), 2) if s.notna().any() else None),
        median_return_pct=("ret", lambda s: round(s.median(), 2) if s.notna().any() else None),
        ocr_rows=("verification_status", lambda s: int((s == "OCR - needs review").sum())),
    ).reset_index()
    g = g[g["with_result"] >= min_n]
    c = contains.strip().lower()
    if c:
        g = g[g["example_name"].str.lower().str.contains(c, regex=False)]
    g = g.sort_values(["hit_rate_pct", "with_result"], ascending=False).reset_index(drop=True)
    base = allr.drop_duplicates("ipo_id")["ret"].dropna()
    baseline = ({"hit_rate": 100 * (base > 0).mean(), "median": base.median(), "n": len(base)}
                if not base.empty else None)
    return clean({"available": True, "rows": g.drop(columns=["key"]), "baseline": baseline})


# ------------------------------------------------------------------ Manage watchlist
class InvestorEdit(BaseModel):
    investor_id: int
    on_watchlist: bool
    list_type: str | None = None
    aliases: str = "[]"        # JSON list text, as typed
    notes: str | None = None


@router.put("/watchlist")
def save_watchlist(body: list[InvestorEdit]):
    bad = []
    with get_conn() as conn:
        for r in body:
            try:
                al = json.loads(r.aliases or "[]")
                if not isinstance(al, list):
                    raise ValueError
            except ValueError:
                name = conn.execute("SELECT canonical_display_name FROM investor WHERE investor_id=?",
                                    (r.investor_id,)).fetchone()
                bad.append(name[0] if name else str(r.investor_id))
                continue
            conn.execute("UPDATE investor SET on_watchlist=?, list_type=?, aliases=?, notes=? WHERE investor_id=?",
                         (int(r.on_watchlist), r.list_type, json.dumps(al), r.notes, r.investor_id))
        rematch_all(conn)
    return {"ok": True, "invalid_aliases": bad}


@router.get("/watchlist")
def watchlist():
    return clean(q("SELECT investor_id, canonical_display_name, on_watchlist, list_type, aliases, notes "
                   "FROM investor ORDER BY canonical_display_name"))


class NewInvestor(BaseModel):
    name: str
    notes: str = ""


@router.post("/investors")
def add_investor(body: NewInvestor):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Name is required")
    with get_conn() as conn:
        cur = conn.execute("INSERT OR IGNORE INTO investor(canonical_display_name, list_type, on_watchlist, notes) "
                           "VALUES (?, 'added', 1, ?)", (name, body.notes))
        rematch_all(conn)
    return {"added": cur.rowcount > 0}


# ------------------------------------------------------------------ Name spellings
def _links_sig(conn) -> tuple:
    return (conn.execute("SELECT COUNT(*) FROM anchor_allocation").fetchone()[0],
            tuple(conn.execute("SELECT COUNT(*), MAX(created_at) FROM anchor_name_link").fetchone()))


@lru_cache(maxsize=4)
def _pending_links(sig) -> tuple:
    """Look-alike names awaiting review. Recomputed only when allocations or links change."""
    from analysis.name_links import find_links
    with get_conn() as conn:
        return tuple(find_links(conn, save=False)["suggestions"])


@router.get("/name-links")
def name_links():
    from analysis.name_links import groups_frame
    with get_conn() as conn:
        sig = _links_sig(conn)
        groups = groups_frame(conn)
    if not groups.empty:
        groups = groups.rename(columns={"main spelling": "main", "other spellings": "others"})
    return clean({"pending": list(_pending_links(sig)), "groups": groups})


@router.post("/name-links/find")
def find_name_links():
    from analysis.name_links import find_links
    with get_conn() as conn:
        res = find_links(conn)
        n = rematch_all(conn)
        _rescore(conn)
    return {"auto_new": res["auto_new"], "rematched": n}


class LinkDecision(BaseModel):
    key_a: str
    key_b: str
    similarity: float | None = None
    same: bool


@router.post("/name-links/decide")
def decide_name_links(body: list[LinkDecision]):
    from analysis.name_links import set_link
    with get_conn() as conn:
        for d in body:
            set_link(conn, d.key_a, d.key_b, "approved" if d.same else "rejected", d.similarity)
        n = rematch_all(conn)
        _rescore(conn)
    return {"linked": sum(d.same for d in body), "different": sum(not d.same for d in body), "rematched": n}
