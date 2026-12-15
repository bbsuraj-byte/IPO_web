"""Windows desktop notifications (toast pop-ups) for important alerts.
Shown by the daily monitor for alerts created during that run:
  - a watchlist investor appears in an anchor book   (always)
  - a possible watchlist match needs review           (always)
  - a new mainboard IPO is announced                  (NOTIFY_NEW_IPOS)
Clicking the notification opens the dashboard."""
import logging

import config

log = logging.getLogger(__name__)
DASHBOARD_URL = "http://localhost:8501"


def toast(title: str, message: str, launch: str = DASHBOARD_URL) -> bool:
    try:
        from winotify import Notification, audio
        n = Notification(app_id="IPO Intelligence", title=title, msg=message[:250], launch=launch,
                         duration="long")
        n.set_audio(audio.Default, loop=False)
        n.add_actions(label="Open dashboard", launch=launch)
        n.show()
        return True
    except Exception as e:   # never let a notification break the monitor
        log.warning("notification failed: %s", e)
        return False


def notify_new_alerts(conn, since: str) -> int:
    kinds = ["anchor_match", "anchor_suggested"] + (["ipo_new"] if config.NOTIFY_NEW_IPOS else [])
    q = ",".join("?" * len(kinds))
    alerts = [dict(r) for r in conn.execute(
        f"SELECT * FROM alert WHERE created_at >= ? AND kind IN ({q}) ORDER BY alert_id", (since, *kinds))]
    sent = 0
    for a in [a for a in alerts if a["kind"] == "anchor_match"]:
        sent += toast("⭐ Watchlist anchor investor", a["message"])
    sug = [a for a in alerts if a["kind"] == "anchor_suggested"]
    if sug:
        sent += toast(f"🔎 {len(sug)} possible watchlist match(es) to review",
                      "; ".join(a["message"] for a in sug[:3]))
    new = [a for a in alerts if a["kind"] == "ipo_new"]
    if new:
        sent += toast(f"🆕 {len(new)} new mainboard IPO(s)", "; ".join(a["message"] for a in new[:3]))
    return sent
