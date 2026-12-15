"""Central configuration for IPO Intelligence. Edit values here, not in the code."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "ipo_tracker.db"
BACKUP_DIR = DATA_DIR / "backups"
ANCHOR_INBOX = DATA_DIR / "anchor_inbox"          # drop anchor-allocation PDFs here
ANCHOR_PROCESSED = ANCHOR_INBOX / "processed"
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "monitor.log"
REPORT_DIR = BASE_DIR / "reports" / "output"

BACKUPS_TO_KEEP = 28    # 2 runs a day (8 AM + 5:30 PM) -> about 14 days

# Only track mainboard IPOs (exclude SME). Set False to include SME.
MAINBOARD_ONLY = True

# --- Collectors -------------------------------------------------------------
# NSE's public website JSON is used for the IPO list and subscription data.
# NSE does not offer an official free API and may block automated requests or
# change the format at any time; its website terms restrict automated access.
# The monitor makes only a handful of requests once a day. Set to False to
# switch to manual entry only.
ENABLE_NSE_COLLECTOR = True
# Yahoo Finance (via yfinance) for listing-day and later prices.
ENABLE_LISTING_COLLECTOR = True

REQUEST_TIMEOUT = 20
REQUEST_PAUSE_SECONDS = 1.5   # politeness delay between requests

# --- Desktop notifications (Windows pop-ups) --------------------------------
NOTIFICATIONS_ENABLED = True     # watchlist anchor matches always notify when enabled
NOTIFY_NEW_IPOS = True           # also notify when a new mainboard IPO appears

# --- Anchor investor watchlist ---------------------------------------------
# Names exactly as given in the project guide. Aliases are added only after
# manual review in the dashboard (Anchor Investors > Review matches).
WATCHLIST_INITIAL = [
    "PineOak Global Fund",
    "Pinebridge Global Funds",
    "Finavenue Capital",
    "Vikasa India EIF I Fund",
    "3P Investment Managers",
    "Allianz Global Investors",
    "Saint Capital Fund",
]
WATCHLIST_OPTIONAL = [   # stored but marked "optional - verify names"
    "Abakkus",
    "Ashoka India Equity Investment Trust",
    "Neo Prime Fund",
    "WhiteOak Capital",
]
# Auto-approve when the disclosed name begins with the full watchlist name
# (e.g. "Vikasa India EIF I Fund - Share Class P"). Set False to review all.
AUTO_MATCH_PREFIX = True
# Similarity (0-1) above which a disclosed name is *suggested* as a match.
# Suggestions are never counted until you approve them.
FUZZY_SUGGEST_THRESHOLD = 0.82

# --- Scoring (initial model - calibrate with the Backtest page) -------------
MODEL_VERSION = "v4"   # v4: anchor 24 -> 18, QIB 24 -> 30 (12 Dec 2026)
SCORE_WEIGHTS = {            # must add up to 100
    # GMP is no longer used (SEBI's 23 Nov 2026 advisory), removed in v3.
    # v4: QIB subscription predicted listing returns far better than the anchor book in
    # the backtest (rank correlation +0.76 vs +0.18), so 6 points moved from anchor to QIB.
    # Same 126 listed IPOs: score-return rank correlation +0.742 (v3) -> +0.755 (v4).
    "anchor": 18,            # anchor book quality: watchlist + trusted share of the book
    "qib": 30,               # QIB subscription
    "bnii": 18,              # big HNI (bids above Rs 10 lakh); falls back to total NII
    "valuation": 17,         # issue P/E vs SAME-SIZE listed peers (from RHP)
    "governance": 12,        # promoter / company litigation & red flags (from RHP)
    "retail": 5,             # retail subscription
}
# Subscription multiple that earns full points (log scale from 1x).
FULL_POINTS_AT = {"qib": 100.0, "bnii": 75.0, "nii": 50.0, "retail": 20.0}

# --- Anchor book quality -----------------------------------------------------
# "Proven" anchors are found from YOUR history: same disclosed name (normalised)
# in at least PROVEN_MIN_IPOS earlier listed IPOs with hit rate >= PROVEN_MIN_HIT_RATE.
PROVEN_MIN_IPOS = 5
PROVEN_MIN_HIT_RATE = 70
# Share of the anchor book held by trusted investors that earns full points.
TRUSTED_SHARE_FULL_PCT = 60
# Reputed institutions (case-insensitive text found in the disclosed name).
# Your judgement list - edit freely.
TRUSTED_INSTITUTIONS = [
    "SBI MUTUAL", "SBI FUNDS", "HDFC MUTUAL", "HDFC TRUSTEE", "ICICI PRUDENTIAL", "NIPPON LIFE INDIA",
    "KOTAK MAHINDRA", "AXIS MUTUAL", "MIRAE ASSET", "TATA MUTUAL", "DSP ", "UTI ", "ADITYA BIRLA SUN LIFE",
    "MOTILAL OSWAL", "FRANKLIN", "HSBC MUTUAL", "INVESCO", "CANARA ROBECO", "BANDHAN", "PPFAS",
    "LIFE INSURANCE CORPORATION", "SBI LIFE", "HDFC LIFE", "GOVERNMENT OF SINGAPORE",
    "MONETARY AUTHORITY OF SINGAPORE", "ABU DHABI INVESTMENT AUTHORITY", "GOVERNMENT PENSION FUND GLOBAL",
    "NORGES", "NOMURA", "GOLDMAN SACHS", "MORGAN STANLEY", "BLACKROCK", "FIDELITY", "SMALLCAP WORLD",
    "NATIONAL PENSION", "NPS TRUST",
]

# --- Valuation: same-size peers ----------------------------------------------
# A peer counts as "same size" if its revenue is within this multiple of the issuer's.
SAME_SIZE_REVENUE_RANGE = (0.2, 5.0)

# --- Governance penalties (start at 10, subtract; floor 0) --------------------
GOVERNANCE_PENALTY = {
    "criminal_company": 3.0,      # per case, against the company
    "criminal_promoters": 4.0,    # per case, against promoters
    "criminal_directors": 1.0,    # per case, max 3 in total
    "regulatory_promoters": 2.0,  # per statutory/regulatory case against promoters
    "regulatory_company": 1.0,    # per case, max 2 in total
    "tax_each": 0.25,             # per tax case (company + promoters), max 1.5 in total
}
# Any SEBI/exchange disciplinary action against promoters, or a manual fraud
# flag, sets governance to 0 and shows a red flag.
VALUATION_PE_RATIO_BEST = 0.7       # issue P/E / peer median P/E -> full points
VALUATION_PE_RATIO_WORST = 1.5      # -> zero points
# While bidding is open the band is shown as provisional: QIBs and big HNIs bid mostly
# on the last day, so earlier figures understate demand. The band is final from this
# time on the close date (NSE's bidding closes at 5 PM).
BIDDING_FINAL_TIME = "17:00"
# "Decision time" backtest: the score you could act on during the last bidding afternoon.
# Uses the latest subscription figures NSE published on the close date between these times
# (the hourly subscription task collects them). Applications must be in before 5 PM.
DECISION_WINDOW = ("13:00", "16:00")
# Below this share of available weight the score is shown as "Insufficient data".
MIN_WEIGHT_FOR_BAND = 65

SCORE_BANDS = [   # (min normalized score, label)
    (85, "Strong screening candidate"),
    (65, "Watch closely"),
    (45, "Higher risk / weak signal"),
    (0, "Avoid candidate"),
]

DISCLAIMER = (
    "Personal research tool, not investment advice; the author is not a SEBI-registered "
    "adviser. Listing gains are never guaranteed and data may be wrong: verify against official "
    "documents. Anchor allocations, "
    "subscription and financials are signals, not guarantees. Grey market premium (GMP) is not "
    "used (SEBI advisory, Nov 2026). The score is experimental and must be validated "
    "with the backtest before relying on it."
)
