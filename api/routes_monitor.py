"""Monitor & logs page: run the daily monitor or a subscription update, run history, latest report, log tail."""
import importlib
import threading
import traceback

from fastapi import APIRouter, HTTPException

import config
from api.common import clean, q
from database import now

router = APIRouter(prefix="/api/monitor", tags=["monitor"])

# One job at a time. A run takes minutes, so it runs in a thread and the page polls /job.
_lock = threading.Lock()
_job: dict = {"kind": None, "running": False, "started_at": None, "finished_at": None, "messages": [], "error": None}


def _work(kind: str):
    try:
        import daily_monitor
        importlib.reload(daily_monitor)   # pick up code changes without restarting the server
        msgs = daily_monitor.run() if kind == "full" else daily_monitor.update_subscriptions()
        _job["messages"] = list(msgs or [])
    except Exception as e:                 # report it on the page instead of losing it in the thread
        _job["error"] = f"{e}\n{traceback.format_exc(limit=5)}"
    finally:
        _job["running"] = False
        _job["finished_at"] = now()


@router.post("/run/{kind}")
def start(kind: str):
    if kind not in ("full", "subscription"):
        raise HTTPException(400, "kind must be 'full' or 'subscription'")
    with _lock:
        if _job["running"]:
            raise HTTPException(409, f"A {'monitor run' if _job['kind'] == 'full' else 'subscription update'} "
                                     "is already running")
        _job.update(kind=kind, running=True, started_at=now(), finished_at=None, messages=[], error=None)
    threading.Thread(target=_work, args=(kind,), daemon=True).start()
    return dict(_job)


@router.get("/job")
def job():
    return dict(_job)


@router.get("/status")
def status():
    runs = q("SELECT run_id, started_at, finished_at, status, summary FROM monitor_run ORDER BY run_id DESC LIMIT 20")
    for r in runs:
        r["errors"] = [ln for ln in (r.pop("summary") or "").splitlines() if "ERROR" in ln]
    reports = sorted(config.REPORT_DIR.glob("daily_*.md"), reverse=True)
    report = {"name": reports[0].name, "text": reports[0].read_text(encoding="utf-8")} if reports else None
    log = None
    if config.LOG_FILE.exists():
        log = "\n".join(config.LOG_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()[-80:])
    return clean({"runs": runs, "report": report, "log": log})
