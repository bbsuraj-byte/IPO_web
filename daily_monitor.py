"""Daily monitor - run manually or from Windows Task Scheduler.

    .venv\\Scripts\\python.exe daily_monitor.py
    .venv\\Scripts\\python.exe daily_monitor.py --subscription-only    (hourly task, bidding hours)

Steps: backup DB -> IPO list -> subscription -> anchor inbox
-> listing prices -> re-match anchors -> score -> daily report.
Every step is isolated: one failure is logged and the rest still run.
Safe to run more than once a day (duplicates are ignored).
"""
import logging
import shutil
import sqlite3
import sys
import traceback
from datetime import datetime
from logging.handlers import RotatingFileHandler

import config
from database import get_conn, init_db, now


def setup_logging():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not root.handlers:
        fh = RotatingFileHandler(config.LOG_FILE, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
        fh.setFormatter(fmt)
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        root.addHandler(fh)
        root.addHandler(sh)
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)   # we log our own summary instead
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.CRITICAL)


def wait_for_internet(log, tries=6, pause=30) -> bool:
    """After sleep/boot the network may take a minute: wait up to ~3 minutes for NSE."""
    from collectors import nse_client
    for i in range(tries):
        if nse_client.is_up():
            return True
        log.info("NSE not reachable yet (attempt %d/%d) - waiting %ds", i + 1, tries, pause)
        import time
        time.sleep(pause)
    return False


def backup_db():
    if not config.DB_PATH.exists():
        return "No database yet - skipped backup"
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dest = config.BACKUP_DIR / f"ipo_tracker_{datetime.now():%Y%m%d_%H%M%S}.db"
    src = sqlite3.connect(config.DB_PATH)
    dst = sqlite3.connect(dest)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    backups = sorted(config.BACKUP_DIR.glob("ipo_tracker_*.db"))
    for old in backups[:-config.BACKUPS_TO_KEEP]:
        old.unlink()
    return f"Backup saved: {dest.name}"


def run(steps=None) -> list[str]:
    """Run the monitor. Returns the list of messages (also logged)."""
    setup_logging()
    log = logging.getLogger("monitor")
    init_db()
    messages = []
    errors = 0
    started = now()

    def step(name, fn):
        nonlocal errors
        if steps and name not in steps:
            return
        log.info("--- %s ---", name)
        try:
            with get_conn() as conn:
                out = fn(conn)
            out = out if isinstance(out, list) else [out]
            for m in out:
                if m:
                    log.info("%s: %s", name, m)
                    messages.append(f"{name}: {m}")
        except Exception as e:
            errors += 1
            log.error("%s FAILED: %s\n%s", name, e, traceback.format_exc())
            messages.append(f"{name}: ERROR {e}")

    step("backup", lambda conn: backup_db())

    nse_ok = True
    if config.ENABLE_NSE_COLLECTOR:
        nse_ok = wait_for_internet(log)
        if not nse_ok:
            errors += 1
            messages.append("network: ERROR NSE not reachable for ~3 minutes - NSE steps skipped "
                            "(Task Scheduler will retry)")
    if config.ENABLE_NSE_COLLECTOR and nse_ok:
        from collectors import ipo_collector, subscription_collector
        from collectors import nse_client
        blocked = nse_client.website_blocked()
        if blocked:
            errors += 1
            log.warning("nse_website: %s", blocked)
            messages.append(f"nse_website: ERROR {blocked} - IPO list and subscription not updated. "
                            "Enter subscription on the Data entry page; prospectus and anchor files "
                            "(nsearchives) are still downloaded.")
        else:
            step("ipo_list", ipo_collector.collect_ipos)
            step("subscription", subscription_collector.collect_subscriptions)
        from collectors import anchor_report_collector
        step("anchor_reports", anchor_report_collector.collect_current)
        from collectors import rhp_collector
        step("rhp", rhp_collector.collect_current)
    elif not config.ENABLE_NSE_COLLECTOR:
        messages.append("NSE collector disabled in config.py")

    from collectors import rhp_collector as _rhp
    step("rhp_financials", lambda conn: [_rhp.fill_missing_financials(conn)])   # uses saved PDFs, no network

    from collectors import anchor_collector
    step("anchor_inbox", lambda conn: anchor_collector.process_inbox(conn) or ["inbox empty"])


    if config.ENABLE_LISTING_COLLECTOR:
        from collectors import listing_collector
        step("listings", lambda conn: listing_collector.collect_listings(conn) or ["nothing pending"])

    from analysis.anchor_score import rematch_all
    from analysis.ipo_score import score_active_ipos
    from analysis.name_links import find_links

    def _names(conn):
        r = find_links(conn)
        return (f"{r['auto_new']} new spelling link(s); {len(r['suggestions'])} look-alike pair(s) "
                "to review (Anchor investors > Name spellings)")
    step("anchor_names", _names)
    step("anchor_rematch", lambda conn: f"{rematch_all(conn)} allocation match(es) updated")
    step("scoring", lambda conn: f"{score_active_ipos(conn)} new score snapshot(s)")

    if config.NOTIFICATIONS_ENABLED:
        import notifier
        step("notify", lambda conn: f"{notifier.notify_new_alerts(conn, started)} notification(s) shown")

    inner = sum(1 for m in messages if "ERROR" in m)
    status = "ok" if errors == 0 and inner == 0 else \
        f"{errors} step(s) failed, {inner} error message(s) - see log"
    from reports.daily_report import write_report
    with get_conn() as conn:
        path = write_report(conn, messages)
        messages.append(f"report: {path}")
        conn.execute("INSERT INTO monitor_run(started_at, finished_at, status, summary) VALUES (?,?,?,?)",
                     (started, now(), status, "\n".join(messages)))
    log.info("Monitor finished: %s. Report: %s", status, path)
    return messages


def update_subscriptions() -> list[str]:
    """Refresh only the subscription figures for IPOs open for bidding.
    Then recalculates scores. No backup, no other collectors, no report and no monitor_run entry."""
    setup_logging()
    log = logging.getLogger("monitor")
    init_db()
    if not config.ENABLE_NSE_COLLECTOR:
        return ["NSE collector disabled in config.py"]
    from collectors import nse_client, subscription_collector
    if not nse_client.is_up():
        return ["subscription: ERROR NSE not reachable - try again in a minute"]
    blocked = nse_client.website_blocked()
    if blocked:
        log.warning("nse_website: %s", blocked)
        return [f"subscription: ERROR {blocked} - enter subscription on the Data entry page instead"]
    log.info("--- subscription (manual refresh) ---")
    try:
        with get_conn() as conn:
            out = subscription_collector.collect_subscriptions(conn)
    except Exception as e:
        log.error("subscription FAILED: %s\n%s", e, traceback.format_exc())
        return [f"subscription: ERROR {e}"]
    msgs = [f"subscription: {m}" for m in (out if isinstance(out, list) else [out]) if m]
    try:   # scores use subscription, so refresh them too (local calculation, no network)
        from analysis.ipo_score import score_active_ipos
        with get_conn() as conn:
            msgs.append(f"scoring: {score_active_ipos(conn)} new score snapshot(s)")
    except Exception as e:
        log.error("scoring FAILED: %s\n%s", e, traceback.format_exc())
        msgs.append(f"scoring: ERROR {e}")
    for m in msgs:
        log.info(m)
    return msgs


def subscription_only_with_retry(tries: int = 4, pause: int = 120) -> list[str]:
    """Hourly run in bidding hours (closing-day trend + the ~3:30 PM figures you decide on).
    NSE is often slow then, so retry a few times (about 6 minutes) rather than miss the snapshot."""
    import time
    msgs = []
    for attempt in range(tries):
        msgs = update_subscriptions()
        if not any("ERROR" in m for m in msgs):
            break
        if attempt < tries - 1:
            logging.getLogger("monitor").warning("subscription-only: retry in %ss: %s", pause, msgs)
            time.sleep(pause)
    return msgs


if __name__ == "__main__":
    if "--subscription-only" in sys.argv:
        msgs = subscription_only_with_retry()
        print("\n".join(msgs))
        sys.exit(1 if any("ERROR" in m for m in msgs) else 0)
    msgs = run()
    sys.exit(1 if any("ERROR" in m for m in msgs) else 0)
