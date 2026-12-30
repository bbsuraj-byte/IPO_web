# IPO Intelligence

> **Disclaimer:** a personal research tool, **not investment advice**. The author is not a
> SEBI-registered adviser. Scores are experimental, data may be wrong, and listing gains are never
> guaranteed. Read [DISCLAIMER.md](DISCLAIMER.md) before use.

A local Streamlit dashboard and a scheduled monitor for Indian **mainboard IPOs**, built to study
**listing-gain** signals:

- Daily collection of the IPO list, anchor allocation reports, subscription by category
  (QIB / big HNI / small HNI / retail), RHP financials, peer valuation and litigation, and listing
  results.
- An hourly subscription feed during bidding, which gives the **closing-day trend**.
- A weighted **demand score (model v5)**: QIB, big HNI, retail and anchor book quality, with bands
  set from actual listing gains. Valuation (P/E against same-size peers) and promoter/litigation are
  shown beside it as checks; a governance red flag overrides the band.
- **Similar past IPOs**: the listing gains of the 8 listed IPOs with the closest subscription
  pattern and issue size.
- Anchor investor history, with spelling variants of the same fund linked together.

## Quick start (Windows)

1. Install Python 3.11+ and tick "Add python.exe to PATH".
2. Run `setup.bat`. It creates `.venv`, installs `requirements-lock.txt`, creates the database
   and offers to register the scheduled tasks and load 12 months of history.
3. Run `run_dashboard.bat`, then open http://localhost:8501.

## New web app (React + Material UI, in progress)

A React + Material UI front end (`web/`) with a FastAPI backend (`api/`) is replacing the
Streamlit pages one at a time. It reads the same database and uses the same Python analysis code.
All five pages are done: **IPOs** (list, detail, all 9 tabs), **Anchor investors**, **Data entry**,
**Backtest** and **Monitor & logs**, with a light/dark theme toggle. The Streamlit dashboard still works
alongside it.

**My applications** (web app only) is a log of the IPOs you applied for: account, category, lots,
allotment result and sell price. Each entry records what the app said when you applied (band,
score, expected listing gain), and the page shows your profit, how your exits compared with selling at
the listing-day open, and whether the IPOs you applied for or skipped did better, band by band.
Stored in the `my_application` table of the local database, which is never committed.

- Run `run_web.bat`, then open http://127.0.0.1:8000. FastAPI serves the API under `/api` and
  the built React app.
- Building the front end needs Node.js 20+ (only for building): `cd web`, `npm install`,
  `npm run build`. Rebuild after changing anything in `web/src`.
- Front-end development with live reload: run `run_web.bat`, then `npm run dev` in `web/` and open
  http://localhost:5173 (it forwards `/api` to port 8000).
- API docs (every endpoint, try-it-out): http://127.0.0.1:8000/docs.

The database, downloaded PDFs, logs and reports are **not** in the repository (see `.gitignore`).
`backfill_history.py` rebuilds the history locally.

See [README.txt](README.txt) for full usage notes, schedules, settings and data-source notes.
