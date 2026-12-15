"""Approve suggested anchor matches where the watchlist name genuinely appears
in the disclosed name (checked by token containment after normalisation).

    .venv\\Scripts\\python.exe -m analysis.approve_suggestions          # dry run
    .venv\\Scripts\\python.exe -m analysis.approve_suggestions --apply

- Clean names (the disclosed name starts with the investor's name) are approved
  and saved as reviewed aliases, so they match automatically next time.
- OCR rows where several investors were merged into one line are approved as
  participation only; their allocation % is cleared (it may belong to a
  neighbouring investor) and the alias is not saved.
"""
import argparse
import json

from analysis.anchor_score import normalize, rematch_all
from database import get_aliases, get_conn, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    with get_conn() as conn:
        sug = rows(conn, """SELECT a.*, v.canonical_display_name, v.investor_id AS inv_id
                            FROM anchor_allocation a JOIN investor v ON v.investor_id = a.normalized_investor_id
                            WHERE a.match_status = 'suggested'""")
        invs = {i["investor_id"]: i for i in rows(conn, "SELECT * FROM investor")}
        new_aliases = {}
        counts = {"clean": 0, "merged": 0, "skipped": 0}
        for s in sug:
            canon = [t for t in normalize(s["canonical_display_name"]).split() if len(t) > 1]
            disc = normalize(s["disclosed_investor_name"])
            dtoks = [t for t in disc.split() if len(t) > 1]
            if not set(canon) <= set(dtoks):
                # fuzzy-only (e.g. OCR typo 'saint ca ital fund'): approve if very similar
                if (s["match_score"] or 0) < 0.93:
                    counts["skipped"] += 1
                    print("SKIP   ", s["canonical_display_name"], "<=", s["disclosed_investor_name"][:90])
                    continue
            clean = dtoks[:1] == canon[:1] and len(s["disclosed_investor_name"]) <= 90
            kind = "clean" if clean else "merged"
            counts[kind] += 1
            print(f"{kind.upper():7s}", s["canonical_display_name"], "<=", s["disclosed_investor_name"][:90])
            if not args.apply:
                continue
            if clean:
                conn.execute("UPDATE anchor_allocation SET match_status='matched', "
                             "notes=COALESCE(notes,'') || ' [reviewed]' WHERE allocation_id=?",
                             (s["allocation_id"],))
                new_aliases.setdefault(s["inv_id"], set()).add(s["disclosed_investor_name"])
            else:
                conn.execute("UPDATE anchor_allocation SET match_status='matched', allocation_percent=NULL, "
                             "notes=COALESCE(notes,'') || ' [reviewed] [merged OCR row: % not attributable]' "
                             "WHERE allocation_id=?", (s["allocation_id"],))
        if args.apply:
            for iid, names in new_aliases.items():
                al = get_aliases(invs[iid])
                al += sorted(n for n in names if n not in al)
                conn.execute("UPDATE investor SET aliases=? WHERE investor_id=?", (json.dumps(al), iid))
            rematch_all(conn)
        print("\n", counts, "(applied)" if args.apply else "(dry run - add --apply)")


if __name__ == "__main__":
    main()
