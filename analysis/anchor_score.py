"""Watchlist matching and investor-level historical statistics.

Rules (from the project guide):
- The disclosed name is always stored exactly as disclosed.
- Exact match on the canonical name or a *reviewed* alias -> 'matched'.
- A similar name -> 'suggested' only. Suggestions do not count anywhere until
  you approve them (which also saves the disclosed name as a reviewed alias).
- Participation is a signal only; it does not imply causation.
"""
import re
import statistics
from difflib import SequenceMatcher

import config
from database import get_aliases, rows

_DROP = {"ltd", "limited", "pvt", "private", "the", "llp", "inc", "plc", "co",
         "a", "c", "ac"}


def normalize(name: str) -> str:
    s = (name or "").lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(t for t in s.split() if t not in _DROP)


def match_investor(disclosed: str, investors: list[dict], canon: dict | None = None):
    """Return (investor_id or None, status, score). `canon` (name_links.canon_map) makes
    linked spellings of the same investor count as an exact match."""
    canon = canon or {}
    n = normalize(disclosed)
    if not n:
        return None, "none", 0.0
    n_group = canon.get(n, n)
    best = (None, 0.0)
    for inv in investors:
        names = [inv["canonical_display_name"], *get_aliases(inv)]
        for nm in names:
            k = normalize(nm)
            if k == n or canon.get(k, k) == n_group:
                return inv["investor_id"], "matched", 1.0
        cn = normalize(inv["canonical_display_name"])
        # Disclosed name *starts with* the full watchlist name, e.g.
        # "PINEBRIDGE GLOBAL FUNDS - PINEBRIDGE INDIA EQUITY FUND" -> auto-match.
        if config.AUTO_MATCH_PREFIX and len(cn.split()) >= 2 and n.startswith(cn + " "):
            return inv["investor_id"], "matched", 0.99
        ratio = SequenceMatcher(None, n, cn).ratio()
        # canonical name fully contained in disclosed name (e.g. a fund under it)
        # ignore one-letter tokens ("EIF I Fund"): OCR often drops them
        ctoks = {t for t in cn.split() if len(t) > 1}
        dtoks = {t for t in n.split() if len(t) > 1}
        if len(ctoks) >= 2 and ctoks <= dtoks:
            ratio = max(ratio, 0.9)
        if ratio > best[1]:
            best = (inv["investor_id"], ratio)
    if best[1] >= config.FUZZY_SUGGEST_THRESHOLD:
        return best[0], "suggested", round(best[1], 3)
    return None, "none", round(best[1], 3)


def rematch_all(conn) -> int:
    """Re-run matching for allocations that are not already reviewed.
    Approved ('matched' via review) and 'rejected' rows are left alone."""
    from analysis.name_links import canon_map
    investors = rows(conn, "SELECT * FROM investor")
    canon = canon_map(conn)
    allocs = rows(conn, "SELECT allocation_id, disclosed_investor_name, match_status "
                        "FROM anchor_allocation WHERE match_status IN ('none','suggested','matched') "
                        "AND COALESCE(notes,'') NOT LIKE '%[reviewed]%'")
    changed = 0
    for a in allocs:
        inv_id, status, score = match_investor(a["disclosed_investor_name"], investors, canon)
        cur = conn.execute(
            "UPDATE anchor_allocation SET normalized_investor_id=?, match_status=?, match_score=? "
            "WHERE allocation_id=? AND (COALESCE(normalized_investor_id,-1)!=COALESCE(?,-1) "
            "OR match_status!=? OR COALESCE(match_score,-1)!=?)",
            (inv_id if status != "none" else None, status, score, a["allocation_id"],
             inv_id if status != "none" else None, status, score))
        changed += cur.rowcount
    return changed


def investor_history(conn, investor_id: int, before: str | None = None) -> list[dict]:
    """IPOs where this investor's allocation is a confirmed match, with listing results.
    `before` (ISO date) restricts to listings strictly before that date (no look-ahead)."""
    sql = """
        SELECT i.ipo_id, i.company_name, i.symbol, a.disclosed_investor_name,
               a.allocation_amount, a.allocation_percent, a.shares_allocated,
               a.disclosure_date, a.document_url, a.verification_status,
               l.listing_date, l.issue_price, l.listing_price,
               l.listing_day_return_percent, l.closing_price_day1,
               l.close_day1_return_percent, l.latest_price, l.latest_return_percent
        FROM anchor_allocation a
        JOIN ipo i ON i.ipo_id = a.ipo_id
        LEFT JOIN listing_result l ON l.ipo_id = i.ipo_id
        WHERE a.normalized_investor_id = ? AND a.match_status = 'matched'
    """
    params = [investor_id]
    if before:
        sql += " AND l.listing_date IS NOT NULL AND l.listing_date < ?"
        params.append(before)
    sql += " ORDER BY COALESCE(l.listing_date, i.open_date) DESC"
    return rows(conn, sql, params)


def investor_metrics(history: list[dict]) -> dict:
    # one entry per IPO: an investor often bids through several funds/schemes in the same IPO
    by_ipo = {}
    for h in history:
        by_ipo.setdefault(h["ipo_id"], h)
    history = list(by_ipo.values())
    rets = [h["listing_day_return_percent"] for h in history
            if h.get("listing_day_return_percent") is not None]
    pos = sum(1 for r in rets if r > 0)
    neg = sum(1 for r in rets if r < 0)
    return {
        "participations": len(history),
        "with_listing_result": len(rets),
        "positive_listings": pos,
        "negative_listings": neg,
        "hit_rate_pct": round(100 * pos / len(rets), 1) if rets else None,
        "avg_listing_return_pct": round(statistics.mean(rets), 2) if rets else None,
        "median_listing_return_pct": round(statistics.median(rets), 2) if rets else None,
        # Bayesian-shrunk hit rate (prior 1 win / 1 loss) to dampen tiny samples
        "shrunk_hit_rate": (pos + 1) / (len(rets) + 2),
    }


def proven_anchor_keys(conn, before: str, exclude_ipo=None, canon: dict | None = None) -> dict:
    """Anchor names (normalised, linked spellings grouped) with a strong record in IPOs listed
    BEFORE `before` (no look-ahead): >= PROVEN_MIN_IPOS listings and hit rate >= PROVEN_MIN_HIT_RATE."""
    if canon is None:
        from analysis.name_links import canon_map
        canon = canon_map(conn)
    data = rows(conn,"""SELECT a.disclosed_investor_name n, a.ipo_id, l.listing_day_return_percent r
                         FROM anchor_allocation a JOIN listing_result l ON l.ipo_id = a.ipo_id
                         WHERE l.listing_date < ? AND l.listing_day_return_percent IS NOT NULL
                           AND a.ipo_id != ?""", (before, exclude_ipo or -1))
    per = {}
    for d in data:
        k = normalize(d["n"])
        per.setdefault(canon.get(k, k), {})[d["ipo_id"]] = d["r"]
    out = {}
    for k, ipos in per.items():
        rets = list(ipos.values())
        if len(rets) >= config.PROVEN_MIN_IPOS:
            hr = 100 * sum(r > 0 for r in rets) / len(rets)
            if hr >= config.PROVEN_MIN_HIT_RATE:
                out[k] = {"ipos": len(rets), "hit_rate": round(hr, 1),
                          "avg": round(statistics.mean(rets), 2)}
    return out


def anchor_book_summary(conn, ipo_id: int, as_of: str) -> dict | None:
    """Classify every anchor in the book: watchlist / proven (history) / reputed (config list)."""
    allocs = rows(conn, """SELECT a.*, v.on_watchlist, v.canonical_display_name
                           FROM anchor_allocation a LEFT JOIN investor v ON v.investor_id = a.normalized_investor_id
                           WHERE a.ipo_id = ? AND a.match_status != 'rejected'""", (ipo_id,))
    if not allocs:
        return None
    from analysis.name_links import canon_map
    canon = canon_map(conn)
    proven = proven_anchor_keys(conn, as_of[:10], exclude_ipo=ipo_id, canon=canon)
    reputed_kw = [k.upper() for k in config.TRUSTED_INSTITUTIONS]
    for a in allocs:
        name_u = (a["disclosed_investor_name"] or "").upper()
        a["is_watch"] = bool(a["match_status"] == "matched" and a["on_watchlist"])
        k = normalize(a["disclosed_investor_name"])
        a["proven"] = proven.get(canon.get(k, k))
        a["is_reputed"] = any(k in name_u for k in reputed_kw)
        a["is_trusted"] = a["is_watch"] or bool(a["proven"]) or a["is_reputed"]
    with_pct = [a for a in allocs if a.get("allocation_percent")]
    total_pct = sum(a["allocation_percent"] for a in with_pct)
    if total_pct >= 50:   # use % of book when the report gives it
        share = lambda f: 100 * sum(a["allocation_percent"] for a in with_pct if f(a)) / total_pct
        basis = "% of anchor book"
    else:                 # OCR rows without %: fall back to head-count share
        share = lambda f: 100 * sum(1 for a in allocs if f(a)) / len(allocs)
        basis = "share of anchor investors (no % available)"
    return {
        "allocs": allocs, "count": len(allocs), "basis": basis,
        "watch_ids": sorted({a["normalized_investor_id"] for a in allocs if a["is_watch"]}),
        "watch_names": sorted({a["canonical_display_name"] for a in allocs if a["is_watch"]}),
        "share_watch": round(share(lambda a: a["is_watch"]), 1),
        "share_proven": round(share(lambda a: bool(a["proven"])), 1),
        "share_reputed": round(share(lambda a: a["is_reputed"]), 1),
        "share_trusted": round(share(lambda a: a["is_trusted"]), 1),
        "proven_names": sorted({a["disclosed_investor_name"] for a in allocs if a["proven"]}),
        "pending": sum(1 for a in allocs if a["match_status"] == "suggested"),
    }


def anchor_component(conn, ipo_id: int, as_of: str):
    """Anchor book quality (0-20): up to 10 for watchlist investors (count + their
    past record), up to 10 for the share of the book taken by trusted investors."""
    weight = config.SCORE_WEIGHTS["anchor"]
    s = anchor_book_summary(conn, ipo_id, as_of)
    if not s:
        return None, "No anchor allocation data yet", {}
    half = weight / 2
    watch_pts, q = 0.0, None
    if s["watch_ids"]:
        quality = [investor_metrics(investor_history(conn, iid, before=as_of[:10]))["shrunk_hit_rate"]
                   for iid in s["watch_ids"]]
        q = statistics.mean(quality)
        watch_pts = half * (0.6 * min(len(s["watch_ids"]), 3) / 3 + 0.4 * q)
    trusted_pts = half * min(1.0, s["share_trusted"] / config.TRUSTED_SHARE_FULL_PCT)
    pts = round(min(weight, watch_pts + trusted_pts), 2)
    note = (f"{s['count']} anchors; trusted investors hold {s['share_trusted']}% "
            f"({s['basis']}: watchlist {s['share_watch']}%, proven {s['share_proven']}%, "
            f"reputed {s['share_reputed']}%) -> {trusted_pts:.1f} pts; "
            + (f"watchlist: {', '.join(s['watch_names'])} (record quality {q:.2f}) -> {watch_pts:.1f} pts"
               if s["watch_ids"] else "no watchlist investor -> 0 pts"))
    if s["pending"]:
        note += f"; {s['pending']} suggested match(es) not counted"
    return pts, note, {k: s[k] for k in ("count", "share_watch", "share_proven", "share_reputed",
                                          "share_trusted")} | {"watchlist": s["watch_names"]}
