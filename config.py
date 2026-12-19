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
MODEL_VERSION = "v5"   # v5: the score measures demand; valuation & governance became checks (19 Dec 2026)
SCORE_WEIGHTS = {            # must add up to 100
    # v5 (19 Dec 2026), tested on 134 listed IPOs (Nov 2025 - Dec 2026):
    # - Subscription is what predicted listing gains: rank correlation with the listing-day return
    #   QIB +0.76, big HNI +0.70, retail +0.64; the anchor book adds a little beyond them (+0.19).
    # - Valuation and governance were in the RHP for only ~15 listed IPOs, so they could not be
    #   tested, and they moved scores both ways at random (Atomberg/Lalbaba got 0 of 17 for
    #   valuation and listed +31%/+26%). They are now CHECKS shown next to the score, not points;
    #   a governance red flag (manual fraud flag, SEBI action against promoters) overrides the band.
    # - Issue size was tested too: once the multiples are known it adds nothing (-0.01).
    # Rank correlation of the score with listing gains: v4 +0.748 -> v5 +0.773; bands below.
    # v4 weights were anchor 18, qib 30, bnii 18, valuation 17, governance 12, retail 5.
    "qib": 50,               # QIB subscription
    "bnii": 30,              # big HNI (bids above Rs 10 lakh); falls back to total NII
    "retail": 10,            # retail subscription
    "anchor": 10,            # anchor book quality: watchlist + trusted share of the book
}
# Point scales of the two checks shown beside the score (not added to it).
CHECK_SCALE = {"valuation": 17, "governance": 12}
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
# Below this share of available weight there is no score: QIB and big-HNI figures are needed.
MIN_WEIGHT_FOR_BAND = 80

# Bands set from the listing results (v5 score at bidding close, 134 listed IPOs; the same
# pattern held in Nov 2025-Sep 2026 and Sep-Dec 2026):
#   >= 80: listed in profit 90%, median +31%, gain >= 15% in 80%
#   60-80: profit 80%, median +15%, gain >= 15% in half
#   20-60: profit 70%, median +5%, gain >= 15% almost never
#   <  20: profit 30%, median 0%, a loss of 5% or more in 30%
SCORE_BANDS = [   # (min normalized score, label)
    (80, "Strong demand"),
    (60, "Good demand"),
    (20, "Modest demand"),
    (0, "Weak demand"),
]
BAND_MEANING = {
    "Strong demand": "past IPOs here: 9 in 10 listed in profit, median gain +31%",
    "Good demand": "past IPOs here: 8 in 10 listed in profit, median gain +15%",
    "Modest demand": "past IPOs here: 7 in 10 listed in profit, but small gains (median +5%)",
    "Weak demand": "past IPOs here: 3 in 10 listed in profit, median 0%; 3 in 10 lost 5% or more",
}
RED_FLAG_BAND = "Red flag – check first"
WAITING_BAND = "Waiting for bidding data"

DISCLAIMER = (
    "Personal research tool, not investment advice; the author is not a SEBI-registered "
    "adviser. Listing gains are never guaranteed and data may be wrong: verify against official "
    "documents. Anchor allocations, "
    "subscription and financials are signals, not guarantees. Grey market premium (GMP) is not "
    "used (SEBI advisory, Nov 2026). The score is experimental and must be validated "
    "with the backtest before relying on it."
)
