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
- A weighted **score (model v4)**: anchor book quality, QIB, big HNI, P/E against same-size peers,
  promoter/litigation and retail. It is backtested against actual listing gains.
- **Similar past IPOs**: the listing gains of the 8 listed IPOs with the closest subscription
  pattern and issue size.
- Anchor investor history, with spelling variants of the same fund linked together.

## Quick start (Windows)

1. Install Python 3.11+ and tick "Add python.exe to PATH".
2. Run `setup.bat`. It creates `.venv`, installs `requirements-lock.txt`, creates the database
   and offers to register the scheduled tasks and load 12 months of history.
3. Run `run_dashboard.bat`, then open http://localhost:8501.

The database, downloaded PDFs, logs and reports are **not** in the repository (see `.gitignore`).
`backfill_history.py` rebuilds the history locally.

See [README.txt](README.txt) for full usage notes, schedules, settings and data-source notes.
