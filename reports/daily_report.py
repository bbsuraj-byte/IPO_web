"""Writes a plain-text/markdown daily summary to reports/output/daily_YYYY-MM-DD.md."""
from datetime import date

import config
from database import rows


def build_report(conn, run_messages: list[str]) -> str:
    today = date.today().isoformat()
    lines = [f"# IPO Intelligence - daily report {today}", "", f"_{config.DISCLAIMER}_", ""]

    alerts = rows(conn, "SELECT * FROM alert WHERE substr(created_at,1,10)=? ORDER BY alert_id", (today,))
    lines.append("## New alerts today")
    lines += [f"- [{a['kind']}] {a['message']}" for a in alerts] or ["- none"]
    lines.append("")

    lines.append("## Open / upcoming IPOs (latest score)")
    ipos = rows(conn, """
        SELECT i.company_name, i.symbol, i.open_date, i.close_date, i.price_band_low, i.price_band_high,
               s.normalized_score, s.total_score, s.available_weight, s.band
        FROM ipo i LEFT JOIN score_snapshot s ON s.snapshot_id =
            (SELECT snapshot_id FROM score_snapshot WHERE ipo_id=i.ipo_id ORDER BY timestamp DESC LIMIT 1)
        WHERE i.ipo_id NOT IN (SELECT ipo_id FROM listing_result)
          AND (i.close_date IS NULL OR i.close_date >= date('now','-7 day'))
        ORDER BY i.open_date""")
    if not ipos:
        lines.append("- none tracked")
    for i in ipos:
        score = (f"{i['normalized_score']}/100 on {i['available_weight']:.0f}% of weight - {i['band']}"
                 if i["normalized_score"] is not None else "not scored")
        lines.append(f"- **{i['company_name']}** ({i['symbol'] or '-'}) {i['open_date']} to {i['close_date']}, "
                     f"band {i['price_band_low']}-{i['price_band_high']}: {score}")
    lines.append("")
    lines.append("## Monitor log")
    lines += [f"- {m}" for m in run_messages]
    return "\n".join(lines)


def write_report(conn, run_messages) -> str:
    config.REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = config.REPORT_DIR / f"daily_{date.today().isoformat()}.md"
    path.write_text(build_report(conn, run_messages), encoding="utf-8")
    return str(path)
