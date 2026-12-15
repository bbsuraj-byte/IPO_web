"""Print a quick track-record table for every investor with confirmed participations.
    .venv\\Scripts\\python.exe -m analysis.investor_summary"""
from analysis.anchor_score import investor_history, investor_metrics
from database import get_conn, rows

with get_conn() as c:
    left = rows(c, "SELECT COUNT(*) n FROM anchor_allocation WHERE match_status='suggested'")[0]["n"]
    print("Suggestions still awaiting review:", left)
    b = rows(c, "SELECT AVG(listing_day_return_percent > 0) * 100 hr, "
                "AVG(listing_day_return_percent) avg, COUNT(*) n FROM listing_result "
                "WHERE listing_day_return_percent IS NOT NULL")[0]
    print(f"Baseline, all tracked IPOs: hit rate {b['hr']:.0f}%, avg {b['avg']:.1f}% (n={b['n']})\n")
    for inv in rows(c, "SELECT * FROM investor ORDER BY on_watchlist DESC, canonical_display_name"):
        m = investor_metrics(investor_history(c, inv["investor_id"]))
        if m["participations"]:
            tag = "watchlist" if inv["on_watchlist"] else "optional "
            print(f"{tag} {inv['canonical_display_name']:38s} IPOs {m['participations']:3d} | "
                  f"with result {m['with_listing_result']:3d} | hit {m['hit_rate_pct']}% | "
                  f"avg {m['avg_listing_return_pct']}% | median {m['median_listing_return_pct']}%")
