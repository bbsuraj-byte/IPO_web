IPO INTELLIGENCE - QUICK START
==============================
Personal research tool. Not investment advice; the author is not a
SEBI-registered adviser. Listing gains are never guaranteed, and collected data
may be wrong - verify against official documents. GMP is not used. The score is
experimental - validate it on the Backtest page before relying on it.
Full disclaimer: DISCLAIMER.md

FIRST-TIME SETUP (new PC)
  Needs Windows 10/11, internet, and Python 3.11+ (3.14 recommended) from
  python.org with "Add python.exe to PATH" ticked.
  Double-click setup.bat. It creates .venv, installs the exact package
  versions from requirements-lock.txt, prepares the database, and offers to
  create the daily scheduled task and load 12 months of history.
  Safe to run again if anything fails.
  When sharing the folder, leave out: .venv, __pycache__, logs, data\backups

OPEN THE DASHBOARD
  Double-click run_dashboard.bat  (or in a VS Code terminal:
      .\.venv\Scripts\Activate.ps1
      streamlit run app.py )
  Then open http://localhost:8501   Stop with Ctrl+C.

DAILY CHECK (already set up)
  Windows Task Scheduler task "IPO Intelligence Daily Monitor" runs
  daily_monitor.py Monday-Friday at 8:00 AM and 5:30 PM (runs on next
  wake/login if missed; nothing runs at weekends - Monday 8:00 AM picks up
  anything published over the weekend). The 5:30 PM run records each day's closing subscription.
  A second task, "IPO Intelligence Hourly Subscription (bidding hours)", fetches
  only subscription every hour 10:50 AM - 3:50 PM on weekdays. On the last
  bidding day this gives the closing-day trend (IPO > Subscription tab: how fast
  QIB / big HNI demand is building) and the 3:30 PM figures you decide on.
  Backtest > "Decision time" tests the score and the trend at that moment
  (needs ~30 listed IPOs, 2-3 months, before the results mean much).
  The PC must be on and you must be logged in.
  Run it by hand any time: double-click run_monitor.bat, or the
  "Run monitor now" button on the Monitor & logs page.
  Output: logs\monitor.log and reports\output\daily_YYYY-MM-DD.md
  Change the time: Win+R > taskschd.msc > the task > Triggers.

HISTORICAL DATA (anchor history, subscription, listing results)
  backfill_history.py loads the last 12 months of mainboard IPOs:
      .\.venv\Scripts\python.exe backfill_history.py            (12 months)
      .\.venv\Scripts\python.exe backfill_history.py --months 6
  Safe to re-run: it resumes and skips what it already has. It loads the
  official NSE "Anchor Allocation Report" for each IPO (PDF copies kept in
  data\anchor_docs\), final subscription, listing prices, and a
  *reconstructed* score at issue close (labelled; no valuation).
  Text PDFs are parsed and every row is checked (shares x price = amount).
  Scanned PDFs are read with Windows' built-in OCR: names and % only, marked
  "OCR - needs review" - check those against the PDF.

WHAT IS AUTOMATIC vs MANUAL
  Automatic (daily):
    - Mainboard IPO list (current + upcoming) from NSE website JSON
    - Official NSE anchor allocation report for IPOs opening in the next/last 7 days
    - Listing date / final issue price from NSE past issues
    - QIB / big HNI / small HNI / Retail / Employee subscription snapshots from NSE
    - RHP (prospectus) for IPOs opening within 7 days: litigation summary
      (criminal / regulatory / SEBI cases vs company, directors, promoters) and
      peer table -> issue P/E vs SAME-SIZE peers, and the last 3 years of
      financials (revenue, EBITDA, profit, margins, net worth, debt, EPS, RoNW)
      -> IPOs page, Financials tab. PDFs kept in data\rhp_docs\
    - Listing-day and latest prices from Yahoo Finance (yfinance)
    - Anchor PDFs you drop into data\anchor_inbox\  (name: SYMBOL_anything.pdf)
    - Watchlist matching, scoring, DB backup (last 28 kept = ~14 days), alerts, report
    - If the internet/NSE is down it waits ~3 min; Task Scheduler retries 3x every 30 min
  Manual (on the IPOs page tabs, or Data entry):
    - Fraud / serious-news flag on promoters           -> IPOs page, Promoter & litigation tab
    - Anchor allocations the NSE report didn't cover (status "needs manual entry")
    - Valuation overrides: EPS, P/E, peers, risks, use of proceeds
    - Any IPO / subscription / listing result the collectors miss

SCORE (model v5, weights in config.py)
  QIB 50 | Big HNI (>Rs 10 lakh) 30 | Retail 10 | Anchor book quality 10
  It measures demand, which is what predicted listing gains (tested on 134 listed IPOs).
  Missing data is a gap, not zero: score = points earned / points with data x 100.
  No score until QIB and big-HNI figures exist ("Waiting for bidding data").
  Bands (score at bidding close; past listing results):
    80+    Strong demand   9 in 10 listed in profit, median +31%
    60-80  Good demand     8 in 10 in profit, median +15%
    20-60  Modest demand   7 in 10 in profit, median +5%
    0-20   Weak demand     3 in 10 in profit, median 0%; 3 in 10 lost 5% or more
  CHECKS beside the score, not added to it: P/E vs same-size peers, promoter/litigation
  (from the RHP; too few listed IPOs have them to test). A red flag (your fraud flag, or
  SEBI action against promoters) shows the band "Red flag - check first".
  GMP is not used (SEBI advisory of 23 Nov 2026 against publishing grey market premiums).
  After changing weights or bands, raise MODEL_VERSION and run
    .venv\Scripts\python.exe -m analysis.ipo_score --rescore
  to re-score the history under the new model.

ANCHOR MATCHING
  - Disclosed names are stored exactly as written.
  - Exact match to a watchlist name or reviewed alias = "matched" (counts).
  - Similar names = "suggested" - they do NOT count until you approve them on
    Anchor investors > Review suggested matches. Approving saves the alias.
  - Watchlist & aliases: Anchor investors > Manage watchlist.
  - Spellings of the same fund (OCR typos, spacing, MF / A/C / &) are linked
    automatically; look-alikes that may be different funds (LARGE CAP / LARGE
    MID CAP, SERIES V / VI, HDFC / IDFC) wait for you on
    Anchor investors > Name spellings. The daily monitor links new spellings.

SIMILAR PAST IPOs  (IPO page > Similar past IPOs tab)
  The 8 listed IPOs with the closest QIB / big HNI / retail subscription and
  issue size, with their listing gains (range, median, how many in profit).
  Tested on past IPOs on the Backtest page. A reference, not a prediction.

EXPECTED LISTING GAIN  (IPO page, green/yellow/pink line above the tabs)
  Estimate, likely range and chance of listing in profit. Average of (1) a formula
  fitted on past IPOs (QIB, big HNI, retail subscription and issue size) and (2) the
  similar past IPOs' median. Uses only IPOs listed before. Backtest page shows the
  time-ordered test (about 8 in 10 right on gain vs loss, typical miss +/-13 points,
  about 2 in 3 inside the range). Market mood, valuation and news are not in it.

SETTINGS  (config.py)
  MAINBOARD_ONLY, collector on/off switches, watchlist, score weights,
  full-points thresholds, score bands.

DATA SOURCE NOTES
  NSE has no official free API; the monitor reads the same JSON its IPO pages
  use, a few requests once a day. NSE may block or change it, and its website
  terms restrict automated access - set ENABLE_NSE_COLLECTOR = False to go
  manual-only. Yahoo Finance prices are secondary - verify important numbers.

FILES
  app.py               dashboard
  daily_monitor.py     daily job
  config.py            settings
  database.py          SQLite schema (data\ipo_tracker.db)
  collectors\          nse_client, ipo, subscription, anchor, rhp, financials, listing
  analysis\            anchor_score (matching + investor stats), ipo_score,
                       valuation, backtest
  reports\             daily report writer
