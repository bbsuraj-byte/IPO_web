"""FastAPI server for the React dashboard.

Run:  .venv\\Scripts\\python.exe -m uvicorn api.main:app --port 8000
Serves the JSON API under /api and, once built (web\\dist), the React app itself at /.
"""
import sys
from contextlib import asynccontextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, HTTPException        # noqa: E402
from fastapi.middleware.gzip import GZipMiddleware  # noqa: E402
from fastapi.responses import FileResponse        # noqa: E402
from fastapi.staticfiles import StaticFiles       # noqa: E402

from api import (routes_anchors, routes_backtest, routes_data_entry, routes_ipos,  # noqa: E402
                 routes_monitor, routes_my_apps)
from database import init_db                      # noqa: E402

@asynccontextmanager
async def lifespan(_app):
    try:
        init_db(timeout=2)
    except Exception:          # monitor writing right now: tables already exist
        pass
    yield


app = FastAPI(title="IPO Intelligence API", version="1.0", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.include_router(routes_ipos.router)
app.include_router(routes_anchors.router)
app.include_router(routes_data_entry.router)
app.include_router(routes_backtest.router)
app.include_router(routes_monitor.router)
app.include_router(routes_my_apps.router)


@app.get("/api/health")
def health():
    return {"ok": True}


DIST = ROOT / "web" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path == "api" or path.startswith("api/"):   # unknown API path: say so, don't serve the page
            raise HTTPException(404, f"No API endpoint /{path}. If it was added recently, restart the server.")
        f = DIST / path
        return FileResponse(f if path and f.is_file() else DIST / "index.html")
