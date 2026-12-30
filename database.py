"""SQLite schema and helpers. Safe to call init_db() repeatedly."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS ipo (
    ipo_id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name TEXT NOT NULL,
    symbol TEXT UNIQUE,
    exchange TEXT,
    board TEXT DEFAULT 'Mainboard',
    open_date TEXT,
    close_date TEXT,
    listing_date TEXT,
    price_band_low REAL,
    price_band_high REAL,
    issue_price REAL,
    issue_size_cr REAL,
    lot_size INTEGER,
    status TEXT,
    source TEXT,
    source_url TEXT,
    verification_status TEXT DEFAULT 'secondary',
    notes TEXT,
    retrieved_at TEXT,
    last_updated TEXT
);

CREATE TABLE IF NOT EXISTS investor (
    investor_id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_display_name TEXT NOT NULL UNIQUE,
    aliases TEXT DEFAULT '[]',
    on_watchlist INTEGER DEFAULT 1,
    list_type TEXT DEFAULT 'initial',
    notes TEXT
);

CREATE TABLE IF NOT EXISTS anchor_allocation (
    allocation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ipo_id INTEGER NOT NULL REFERENCES ipo(ipo_id) ON DELETE CASCADE,
    disclosed_investor_name TEXT NOT NULL,
    normalized_investor_id INTEGER REFERENCES investor(investor_id),
    match_status TEXT DEFAULT 'none',
    match_score REAL,
    shares_allocated REAL,
    allocation_amount REAL,
    allocation_percent REAL,
    document_url TEXT,
    disclosure_date TEXT,
    source TEXT,
    verification_status TEXT DEFAULT 'parsed - needs review',
    retrieved_at TEXT,
    notes TEXT,
    UNIQUE(ipo_id, disclosed_investor_name)
);

CREATE TABLE IF NOT EXISTS subscription_snapshot (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ipo_id INTEGER NOT NULL REFERENCES ipo(ipo_id) ON DELETE CASCADE,
    timestamp TEXT NOT NULL,
    retrieved_at TEXT,
    retail_multiple REAL,
    nii_multiple REAL,
    qib_multiple REAL,
    employee_multiple REAL,
    shareholder_multiple REAL,
    total_multiple REAL,
    other_category_values TEXT,
    source TEXT,
    source_url TEXT,
    verification_status TEXT,
    notes TEXT,
    UNIQUE(ipo_id, timestamp, source)
);

CREATE TABLE IF NOT EXISTS gmp_snapshot (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ipo_id INTEGER NOT NULL REFERENCES ipo(ipo_id) ON DELETE CASCADE,
    timestamp TEXT NOT NULL,
    retrieved_at TEXT,
    gmp_value REAL,
    gmp_percent REAL,
    provider TEXT,
    source_url TEXT,
    verification_status TEXT DEFAULT 'unofficial',
    notes TEXT,
    UNIQUE(ipo_id, timestamp, provider)
);

CREATE TABLE IF NOT EXISTS valuation (
    ipo_id INTEGER PRIMARY KEY REFERENCES ipo(ipo_id) ON DELETE CASCADE,
    eps REAL,
    pe_issue REAL,
    pb REAL,
    nav_per_share REAL,
    debt_cr REAL,
    revenue_trend TEXT,
    profit_trend TEXT,
    peer_median_pe REAL,
    peers TEXT,
    manual_rating INTEGER,
    risks TEXT,
    use_of_proceeds TEXT,
    source TEXT,
    notes TEXT,
    last_updated TEXT
);

CREATE TABLE IF NOT EXISTS listing_result (
    ipo_id INTEGER PRIMARY KEY REFERENCES ipo(ipo_id) ON DELETE CASCADE,
    listing_date TEXT,
    issue_price REAL,
    listing_price REAL,
    listing_day_return_percent REAL,
    closing_price_day1 REAL,
    close_day1_return_percent REAL,
    latest_price REAL,
    latest_price_date TEXT,
    latest_return_percent REAL,
    source TEXT,
    verification_status TEXT,
    retrieved_at TEXT
);

CREATE TABLE IF NOT EXISTS score_snapshot (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ipo_id INTEGER NOT NULL REFERENCES ipo(ipo_id) ON DELETE CASCADE,
    timestamp TEXT NOT NULL,
    total_score REAL,
    normalized_score REAL,
    band TEXT,
    anchor_score REAL,
    qib_score REAL,
    nii_score REAL,
    gmp_score REAL,
    valuation_score REAL,
    retail_score REAL,
    available_weight REAL,
    data_confidence REAL,
    inputs TEXT,
    rationale TEXT
);

CREATE TABLE IF NOT EXISTS alert (
    alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT,
    ipo_id INTEGER,
    kind TEXT,
    message TEXT,
    seen INTEGER DEFAULT 0,
    UNIQUE(kind, message)
);

-- Spellings of the same anchor investor (normalised names). 'auto' = OCR typo / spacing only,
-- 'approved' = reviewed by you, 'rejected' = reviewed: different investors, never suggest again.
CREATE TABLE IF NOT EXISTS anchor_name_link (
    variant TEXT NOT NULL,
    canonical TEXT NOT NULL,
    status TEXT NOT NULL,
    similarity REAL,
    created_at TEXT,
    PRIMARY KEY (variant, canonical)
);

-- Plain-language 'What the company does', rewritten from the RHP's "Our Business" chapter.
-- Shown instead of the auto-extracted RHP sentences (rhp_analysis.business) when present.
-- sections = JSON list of [heading, [bullet, ...]]. The monitor never writes this table.
CREATE TABLE IF NOT EXISTS business_summary (
    ipo_id INTEGER PRIMARY KEY REFERENCES ipo(ipo_id),
    one_line TEXT NOT NULL,
    sections TEXT,
    source TEXT,
    written_at TEXT
);

CREATE TABLE IF NOT EXISTS anchor_document (
    ipo_id INTEGER PRIMARY KEY REFERENCES ipo(ipo_id) ON DELETE CASCADE,
    url TEXT,
    local_path TEXT,
    status TEXT,          -- parsed | ocr | needs_manual | not_published | error
    method TEXT,          -- text | ocr
    rows_parsed INTEGER,
    rows_checked INTEGER,
    pct_total REAL,
    message TEXT,
    retrieved_at TEXT
);

CREATE TABLE IF NOT EXISTS monitor_run (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT,
    finished_at TEXT,
    status TEXT,
    summary TEXT
);
"""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect(path=None, timeout=30) -> sqlite3.Connection:
    conn = sqlite3.connect(path or config.DB_PATH, timeout=timeout)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_conn(path=None, timeout=30):
    conn = connect(path, timeout)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


MIGRATIONS = {   # table -> {column: type}; added if missing (safe on existing databases)
    "subscription_snapshot": {"bnii_multiple": "REAL", "snii_multiple": "REAL"},
    "score_snapshot": {"bnii_score": "REAL", "governance_score": "REAL", "model_version": "TEXT"},
    "valuation": {"fraud_flag": "INTEGER DEFAULT 0", "fraud_note": "TEXT"},
    "rhp_analysis": {"financials": "TEXT", "business": "TEXT", "offer": "TEXT", "parser_version": "INTEGER"},
}

RHP_SCHEMA = """
CREATE TABLE IF NOT EXISTS rhp_analysis (
    ipo_id INTEGER PRIMARY KEY REFERENCES ipo(ipo_id) ON DELETE CASCADE,
    status TEXT, local_path TEXT, pages INTEGER,
    litigation TEXT, peers TEXT, eps REAL, issue_pe REAL,
    peer_median_pe_all REAL, peer_median_pe_same_size REAL, same_size_peers TEXT,
    red_flags TEXT, message TEXT, retrieved_at TEXT
);
"""


MY_APPS_SCHEMA = """
-- Your own IPO applications (My applications page). Written only by you; the monitor never touches it.
-- The *_at_apply columns record what the app said when you applied, so you can later see
-- whether following its bands helped.
CREATE TABLE IF NOT EXISTS my_application (
    app_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ipo_id INTEGER NOT NULL REFERENCES ipo(ipo_id) ON DELETE CASCADE,
    account TEXT DEFAULT 'Self',        -- whose PAN / demat (Self, Spouse, ...)
    category TEXT DEFAULT 'Retail',     -- Retail | Small HNI | Big HNI | Employee | Shareholder
    applied_on TEXT,
    lots_applied INTEGER,
    bid_price REAL,
    allotment TEXT DEFAULT 'pending',   -- pending | allotted | not_allotted | withdrawn
    lots_allotted INTEGER,
    sell_date TEXT,
    sell_price REAL,
    charges REAL,                       -- brokerage, taxes etc. (optional, rupees)
    score_at_apply REAL,
    band_at_apply TEXT,
    expected_at_apply REAL,
    snapshot_at_apply TEXT,             -- time of the score / subscription figures used
    model_at_apply TEXT,
    notes TEXT,
    created_at TEXT,
    updated_at TEXT
);
"""


def _migrate(conn):
    conn.executescript(RHP_SCHEMA)
    conn.executescript(MY_APPS_SCHEMA)
    for table, cols in MIGRATIONS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for col, typ in cols.items():
            if col not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    # back-fill big/small HNI from stored NSE category JSON
    for r in conn.execute("SELECT snapshot_id, other_category_values FROM subscription_snapshot "
                          "WHERE bnii_multiple IS NULL AND other_category_values IS NOT NULL").fetchall():
        try:
            other = json.loads(r[1] or "{}")
        except ValueError:
            continue
        b = next((v for k, v in other.items() if "more than ten lakh" in k.lower()), None)
        s = next((v for k, v in other.items() if "upto ten lakh" in k.lower()), None)
        if b is not None or s is not None:
            conn.execute("UPDATE subscription_snapshot SET bnii_multiple=?, snii_multiple=? WHERE snapshot_id=?",
                         (b, s, r[0]))


def init_db(path=None, timeout=30):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    for d in (config.BACKUP_DIR, config.ANCHOR_INBOX, config.ANCHOR_PROCESSED,
              config.LOG_DIR, config.REPORT_DIR):
        d.mkdir(parents=True, exist_ok=True)
    with get_conn(path, timeout) as conn:
        # WAL: the dashboard can keep reading while the daily monitor writes (setting is stored in the file)
        try:
            if conn.execute("PRAGMA journal_mode").fetchone()[0].lower() != "wal":
                conn.execute("PRAGMA journal_mode=WAL")
        except sqlite3.OperationalError:
            pass                                  # busy right now; switched on a later start
        conn.executescript(SCHEMA)
        _migrate(conn)
        for name in config.WATCHLIST_INITIAL:
            conn.execute(
                "INSERT OR IGNORE INTO investor(canonical_display_name, list_type, on_watchlist) "
                "VALUES (?, 'initial', 1)", (name,))
        for name in config.WATCHLIST_OPTIONAL:
            conn.execute(
                "INSERT OR IGNORE INTO investor(canonical_display_name, list_type, on_watchlist, notes) "
                "VALUES (?, 'optional', 0, 'Optional - verify exact disclosed names before enabling')",
                (name,))


def rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def add_alert(conn, kind, message, ipo_id=None) -> bool:
    cur = conn.execute(
        "INSERT OR IGNORE INTO alert(created_at, ipo_id, kind, message) VALUES (?,?,?,?)",
        (now(), ipo_id, kind, message))
    return cur.rowcount > 0


def get_aliases(investor_row) -> list:
    try:
        return json.loads(investor_row.get("aliases") or "[]")
    except (ValueError, TypeError):
        return []


def find_ipo(conn, symbol=None, company_name=None):
    if symbol:
        r = conn.execute("SELECT * FROM ipo WHERE symbol = ?", (symbol,)).fetchone()
        if r:
            return dict(r)
    if company_name:
        r = conn.execute("SELECT * FROM ipo WHERE lower(company_name) = lower(?)",
                         (company_name.strip(),)).fetchone()
        if r:
            return dict(r)
    return None


IPO_FIELDS = ["company_name", "symbol", "exchange", "board", "open_date", "close_date",
              "listing_date", "price_band_low", "price_band_high", "issue_price",
              "issue_size_cr", "lot_size", "status", "source", "source_url",
              "verification_status", "notes", "retrieved_at"]


def upsert_ipo(conn, data: dict, overwrite_manual=False):
    """Insert or update an IPO. Returns (ipo_id, created: bool).
    Fields already set by a manual entry are not overwritten by collectors
    unless overwrite_manual=True. Empty incoming values never erase data."""
    existing = find_ipo(conn, data.get("symbol"), data.get("company_name"))
    clean = {k: v for k, v in data.items() if k in IPO_FIELDS and v not in (None, "")}
    if existing is None:
        clean.setdefault("retrieved_at", now())
        clean["last_updated"] = now()
        cols = ", ".join(clean)
        q = ", ".join("?" for _ in clean)
        cur = conn.execute(f"INSERT INTO ipo({cols}) VALUES ({q})", list(clean.values()))
        return cur.lastrowid, True
    protected = existing.get("verification_status") == "manually checked" and not overwrite_manual
    updates = {}
    for k, v in clean.items():
        if protected and existing.get(k) not in (None, "") and k not in ("status", "retrieved_at"):
            continue
        if existing.get(k) != v:
            updates[k] = v
    if updates:
        updates["last_updated"] = now()
        sets = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(f"UPDATE ipo SET {sets} WHERE ipo_id = ?", [*updates.values(), existing["ipo_id"]])
    return existing["ipo_id"], False
