"""Company financials (last 3 fiscal years + latest stub period) from the RHP text.

Prospectus layouts differ, so instead of finding one specific table this reads every
line that starts with a known row label (Revenue from operations, EBITDA, PAT, Net worth,
Borrowings, EPS, RoNW, operating cash flow, ...) and is followed by 3-5 numbers. The company's own figures repeat
in several sections (KPIs, Basis for offer price, MD&A, restated statements), while peer,
segment and subsidiary tables differ. So:
  1. revenue = the most repeated value set that is consistent with total income;
  2. other rows prefer value sets printed on the same pages as that revenue, then by count;
  3. sanity checks reject impossible values (PAT bigger than revenue, zeros, ...).

Auto-extracted: always check against the RHP page shown. Amounts are converted to Rs crore.
"""
import re
from collections import Counter, defaultdict

# metric -> (label regex anchored at line start, kind)  kind: amount | pct | ratio | rupee
METRICS = {
    "revenue":      (r"revenue\s+from\s+operations?", "amount"),
    "total_income": (r"total\s+income", "amount"),
    "ebitda":       (r"(restated\s+)?ebitda(?!\s*margin)(?!\s*/)", "amount"),
    "ebitda_margin": (r"ebitda\s+margin", "pct"),
    "pat":          (r"(restated\s+)?(net\s+)?(profit\s+after\s+tax|profit\s*/?\s*\(?loss\)?\s+after\s+tax|"
                     r"profit\s*(/\s*\(?loss\)?)?\s+for\s+the\s+(period|year)(\s*/\s*(period|year))?|"
                     r"net\s+profit|pat)(?!\s*margin)", "amount"),
    "pat_margin":   (r"(pat|net\s+profit)\s+margin", "pct"),
    "net_worth":    (r"(total\s+)?net\s*worth", "amount"),
    "borrowings":   (r"total\s+(borrowings|debt)", "amount"),
    "net_debt":     (r"net\s+debt(?!\s*/|\s+to)", "amount"),
    "eps":          (r"((restated\s+)?basic\s+(eps|earnings\s+per\s+(equity\s+)?share)|"
                     r"(restated\s+)?(eps|earnings\s+per\s+(equity\s+)?share)\s*[-–(]?\s*basic|basic\s*\(₹\))", "rupee"),
    "ronw":         (r"(return\s+on\s+(average\s+)?(net\s*worth|equity)|ronw|roe)", "pct"),
    "roce":         (r"(return\s+on\s+capital\s+employed|roce)", "pct"),
    "debt_equity":  (r"(total\s+)?debt\s*[-/ ]?\s*(to\s*)?[-/ ]?\s*equity(\s+ratio)?", "ratio"),
    # "Net cash flows generated from/(used in) operating activities (A)", "Net cash from operating activities"
    "cfo":          (r"net\s+cash\b[a-z\s/()]{0,45}?operating\s+activities", "amount"),
}
LABELS = {
    "revenue": "Revenue from operations", "total_income": "Total income", "ebitda": "EBITDA",
    "ebitda_margin": "EBITDA margin %", "pat": "Profit after tax (PAT)", "pat_margin": "PAT margin %",
    "net_worth": "Net worth", "borrowings": "Total borrowings", "net_debt": "Net debt",
    "eps": "Basic EPS (₹)", "ronw": "Return on net worth %", "roce": "ROCE %",
    "debt_equity": "Debt / equity (x)", "cfo": "Cash from operations (CFO)",
}
_NUM = re.compile(r"(?<![\w.,/])(\(?-?\d[\d,]*(?:\.\d+)?(?:%?\))?)(%?)(?![\w,]|\.\d)")
_SKIP = re.compile(r"(?i)growth|change|increase|decrease|cagr|y-o-y|yoy|per\s+cent\s+of|as\s+a\s+%")
TO_CRORE = {"lakh": 0.01, "million": 0.1, "crore": 1.0}
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
           "october", "november", "december"]
_UNIT_PATS = {u: re.compile(rf"(₹|rs\.?|inr)\s*(in\s+)?{u}s?\b|in\s+(₹\s*)?{u}s?\b|\b{u}s?\)", re.I)
              for u in ("lakh", "million", "crore")}


def _to_float(tok: str):
    neg = (tok.startswith("(") and tok.endswith(")")) or tok.startswith("-")
    try:
        v = float(tok.strip("()-%").replace(",", ""))
    except ValueError:
        return None
    return -v if neg else v


def _row_values(rest: str, kind: str):
    """Numbers after the label -> list of 3-5 values, or None if the row doesn't look like one."""
    # drop note / footnote references right after the label: (A), (C/A), II.I, (3)
    rest = re.sub(r"^\s*((\([A-Z](/[A-Z])?\)|\(\d{1,2}\)|[IVX]+(\.[IVX]+)?|[#*^@]+)\s*)+", " ", rest)
    toks = _NUM.findall(rest)
    # leading note number: "Revenue from operations 27 2,198.25 5,674.99 ..."
    if len(toks) in (4, 5, 6) and re.fullmatch(r"\d{1,2}", toks[0][0]) and all("." in t for t, _ in toks[1:]):
        toks = toks[1:]
    if not 3 <= len(toks) <= 5:
        return None
    leftover = _NUM.sub("", rest)
    if len(re.sub(r"[\s₹%x()NA.,–-]|times|lakhs?|millions?|crores?|in|rs|inr", "", leftover, flags=re.I)) > 6:
        return None
    if kind == "amount" and any(pct or "%" in num for num, pct in toks):
        return None
    vals = [_to_float(num) for num, _ in toks]
    if None in vals:
        return None
    if kind == "pct" and any(abs(v) > 300 for v in vals):
        return None
    return vals


def _unit_on(text: str):
    counts = {u: len(p.findall(text)) for u, p in _UNIT_PATS.items()}
    best = max(counts, key=counts.get)
    return best if counts[best] else None


def _rhp_date(pages):
    for pg in pages[:6]:
        m = re.search(r"(?i)dated:?\s*([A-Z][a-z]+)\s+(\d{1,2}),?\s+(20\d\d)", pg)
        if m and m.group(1).lower() in _MONTHS:
            return int(m.group(3)), _MONTHS.index(m.group(1).lower()) + 1
    return None


def _periods(pages, text, n_cols):
    """Column labels, newest first. Latest fiscal year = last March 31 before the RHP date
    (forecast years quoted from industry reports are ignored)."""
    d = _rhp_date(pages)
    latest = None
    if d:
        guess = d[0] if d[1] > 3 else d[0] - 1
        for y in (guess, guess - 1):
            if len(re.findall(rf"(?i)(fiscal(\s+year)?|fy|march\s+31,?)\s*{y}\b", text)) >= 3:
                latest = y
                break
        latest = latest or guess
    else:
        years = [int(y) for y in re.findall(r"(?i)(?:fiscal|march\s+31,?)\s*(20\d\d)\b", text)]
        latest = Counter(years).most_common(1)[0][0] if years else None
    if not latest:
        return None
    fys = [f"FY{latest - i}" for i in range(3)]
    if n_cols == 3:
        return fys
    ends = Counter((m[0][:3].title(), int(m[1])) for m in re.findall(
        r"(?i)(?:months?|period|quarter)\s+(?:period\s+)?ended\s+(?:on\s+)?([A-Z][a-z]+)\s+\d{1,2},?\s+(20\d\d)", text)
        if m[0].lower() in _MONTHS and int(m[1]) >= latest and m[0].lower() != "march")
    if ends:
        (mon, yr), _ = ends.most_common(1)[0]
        mi = [x[:3].title() for x in _MONTHS].index(mon) + 1
        n = mi - 3 if mi > 3 else mi + 9
        first = [f"{n}M {mon}-{str(yr)[2:]}"]
        if n_cols == 5:
            first.append(f"{n}M {mon}-{str(yr - 1)[2:]}")
    else:
        first = ["Latest period"] + (["Same period last year"] if n_cols == 5 else [])
    return first + fys


def _descending(text: str) -> bool:
    """Most RHP tables put the newest period first; check header lines to be sure."""
    desc = asc = 0
    for line in text.splitlines():
        ys = [int(y) for y in re.findall(r"(?i)(?:fiscal|fy|march\s+31,?)\s*(20\d\d)", line)]
        if len(ys) >= 3:
            if ys == sorted(ys, reverse=True):
                desc += 1
            elif ys == sorted(ys):
                asc += 1
    return desc >= asc


# Tables of ANOTHER company (an acquired business, a subsidiary on its own) sit right after text like
# "Garg Duplex has, in the past, incurred losses ... prior to the Acquisition. The following table sets out
# Garg Duplex's ...". Rows within this distance after such text are not the issuer's figures.
_OTHER_ENTITY = re.compile(r"(?i)\bacquisition\b|\bacquired\b|\bour\s+(?:material\s+)?subsidiar(?:y|ies)\b(?!\s+and\b)")
_OTHER_ENTITY_WINDOW = 350


def _collect(pages, desc):
    doc_unit = _unit_on("\n".join(pages)) or "million"
    cand = defaultdict(list)   # metric -> [(values, page, unit)]
    for pno, pg in enumerate(pages, start=1):
        page_unit = _unit_on(pg) or doc_unit
        pos = 0
        for raw in pg.splitlines():
            start, pos = pos, pos + len(raw) + 1
            line = re.sub(r"\s{2,}", " ", raw.strip())
            if _SKIP.search(line[:70]):
                continue
            if _OTHER_ENTITY.search(pg[max(0, start - _OTHER_ENTITY_WINDOW):start]):
                continue
            for key, (pat, kind) in METRICS.items():
                lab = re.match(rf"(?i){pat}(?![a-z])", line)
                if not lab:
                    continue
                # allow words / "(₹ million)" between the label and the numbers, but not digits
                gap = re.match(r"(?:[^0-9(\-]|\([^)0-9]{0,30}\))*", line[lab.end():])
                if gap.end() > 45:
                    break
                vals = _row_values(line[lab.end() + gap.end():], kind)
                if vals:
                    if not desc:
                        vals = vals[::-1]
                    cand[key].append((tuple(vals), pno, _unit_on(line) or page_unit))
                break
    return cand


def _fy(v):
    return tuple(v[-3:])


def parse_financials(pages: list[str], lender: bool | None = None) -> dict | None:
    text = "\n".join(pages)
    if lender is None:
        lender = is_lender(pages)
    cand = _collect(pages, _descending(text))
    if "revenue" not in cand:
        return None

    def ranked(key):
        return Counter(_fy(v) for v, _, _ in cand.get(key, [])).most_common()

    # 1) revenue, cross-checked with total income (revenue <= total income <= 1.35 x revenue)
    best, best_score = None, -1
    ti_rank = ranked("total_income")
    for r, rv in ranked("revenue"):
        if any(x <= 0 for x in r):
            continue
        score = rv
        for t, tv in ti_rank:
            if all(ri <= ti <= ri * 1.35 for ri, ti in zip(r, t)):
                score += tv + 2
                break
        if score > best_score:
            best, best_score = r, score
    if best is None:
        return None
    rev_rows = [(v, p, u) for v, p, u in cand["revenue"] if _fy(v) == best]
    rev_pages = {p for _, p, _ in rev_rows}
    n_cols = Counter(len(v) for v, _, _ in rev_rows).most_common(1)[0][0]

    def plausible(key, fy):
        kind = METRICS[key][1]
        if kind == "amount" and any(x == 0 for x in fy):
            return False
        if kind == "amount" and key not in ("pat", "net_debt", "ebitda", "net_worth", "cfo") and any(x < 0 for x in fy):
            return False
        if key == "total_income":
            return all(r <= t <= r * 1.35 for r, t in zip(best, fy))
        if key in ("pat", "ebitda", "cfo"):
            return all(abs(x) <= r * 1.5 for r, x in zip(best, fy))
        if key == "eps":
            return all(abs(x) < 5000 for x in fy)
        return True

    out = {}

    def fyv(k):
        return out[k]["values"][-3:] if k in out else None

    def close(x, y, tol_abs, tol_rel=0.0):
        return x is not None and y is not None and abs(x - y) <= max(tol_abs, tol_rel * abs(y))

    def consistent(key, fy):
        """Cross-checks against figures already chosen (amounts in crore, ratios in %)."""
        rev, ti, pat, ebitda = fyv("revenue"), fyv("total_income"), fyv("pat"), fyv("ebitda")
        if key in ("pat_margin", "ebitda_margin"):
            base = pat if key == "pat_margin" else ebitda
            if base is None:
                return True
            return all(any(close(mg, 100 * bv / d, 2.0) for d in (r, t) if d)
                       for mg, bv, r, t in zip(fy, base, rev, ti or rev))
        if key == "net_worth" and pat:
            if all(x < 0 for x in fy) and all(x > 0 for x in pat):
                return False
            ronw = fyv("ronw")
            if ronw and fy[0] > 0:
                return close(100 * pat[0] / fy[0], ronw[0], 6.0, 0.5)
        if key == "borrowings":
            nd, de, nw = fyv("net_debt"), fyv("debt_equity"), fyv("net_worth")
            if nd and nd[0] > 0 and fy[0] < 0.9 * nd[0]:
                return False
            if de and nw and nw[0] > 0 and de[0] > 0.05:
                return close(fy[0], de[0] * nw[0], 0.0, 0.4)
        return True

    order = ["revenue", "total_income", "pat", "ebitda", "ronw", "net_debt", "debt_equity", "net_worth",
             "borrowings", "ebitda_margin", "pat_margin", "eps", "roce", "cfo"]
    for key in order:
        kind = METRICS[key][1]
        rows = rev_rows if key == "revenue" else [(v, p, u) for v, p, u in cand.get(key, [])
                                                  if plausible(key, _fy(v))]
        if not rows:
            continue
        votes = Counter(_fy(v) for v, _, _ in rows)
        near = Counter(_fy(v) for v, p, _ in rows if {p - 1, p, p + 1} & rev_pages)
        for fy in sorted(votes, key=lambda t: (near.get(t, 0) > 0, near.get(t, 0) + votes[t]), reverse=True):
            sel = [(v, p, u) for v, p, u in rows if _fy(v) == fy]
            unit = Counter(u for _, _, u in sel).most_common(1)[0][0]
            f = TO_CRORE[unit] if kind == "amount" else 1
            if not consistent(key, [x * f for x in fy]):
                continue
            full = next((v for v, _, _ in sel if len(v) == n_cols), None)
            vals = list(full) if full else [None] * (n_cols - 3) + list(fy)
            if kind == "amount":
                vals = [None if x is None else round(x * f, 2) for x in vals]
            out[key] = {"values": vals, "page": min(p for _, p, _ in sel), "votes": len(sel),
                        "unit_disclosed": unit if kind == "amount" else None}
            break

    periods = _periods(pages, text, n_cols)
    if not periods:
        return None

    def col(k):
        return out[k]["values"] if k in out else [None] * n_cols
    rev, pat = col("revenue"), col("pat")
    if "pat_margin" not in out and "pat" in out:
        out["pat_margin"] = {"values": [round(100 * p / r, 2) if p is not None and r else None
                                        for p, r in zip(pat, rev)], "page": None, "votes": 0, "derived": True}
    if "ebitda_margin" not in out and "ebitda" in out:
        out["ebitda_margin"] = {"values": [round(100 * e / r, 2) if e is not None and r else None
                                           for e, r in zip(col("ebitda"), rev)],
                                "page": None, "votes": 0, "derived": True}
    if "debt_equity" not in out and "borrowings" in out and "net_worth" in out:
        out["debt_equity"] = {"values": [round(b / w, 2) if b is not None and w and w > 0 else None
                                         for b, w in zip(col("borrowings"), col("net_worth"))],
                              "page": None, "votes": 0, "derived": True}

    def cagr(v):
        a, b = v[-3], v[-1]
        return round(100 * ((a / b) ** 0.5 - 1), 1) if a and b and a > 0 and b > 0 else None
    return {"periods": periods, "metrics": out, "revenue_cagr_2y": cagr(rev), "pat_cagr_2y": cagr(pat),
            "cash_conversion_3y": None if lender else cash_conversion(out), "lender": lender,
            "unit": "₹ crore", "flags": financial_flags(periods, out, lender)}


def cash_conversion(m) -> float | None:
    """Operating cash flow / profit after tax over the last 3 fiscal years, in %.
    Near or above 100% = profits arrive as cash; well below = profit is tied up in receivables,
    inventory or non-cash items."""
    cfo = (m.get("cfo", {}).get("values") or [])[-3:]
    pat = (m.get("pat", {}).get("values") or [])[-3:]
    if len(cfo) < 3 or len(pat) < 3 or None in cfo or None in pat or sum(pat) <= 0:
        return None
    return round(100 * sum(cfo) / sum(pat), 0)


def financial_flags(periods, m, lender: bool = False) -> list[str]:
    flags = []

    def v(k):
        return m.get(k, {}).get("values") or []
    pat, rev = v("pat"), v("revenue")
    p3, r3 = pat[-3:], rev[-3:]
    if any(p is not None and p < 0 for p in p3):
        flags.append("Loss in at least one of the last 3 fiscal years")
    if len(pat) > 3 and pat[0] is not None and pat[0] < 0:
        flags.append(f"Loss in the latest period ({periods[0]})")
    if len(p3) == 3 and None not in p3 and p3[0] < p3[1] < p3[2]:
        flags.append("Profit fell two years in a row")
    if len(r3) == 3 and None not in r3 and r3[0] < r3[1]:
        flags.append("Revenue fell in the latest fiscal year")
    de = [x for x in v("debt_equity") if x is not None]
    if de and de[0] > 1.5:
        flags.append(f"High debt: debt/equity {de[0]:.2f}x")
    if len(p3) == 3 and None not in p3 and p3[2] > 0 and p3[1] > 0 and p3[0] > 4 * p3[2]:
        flags.append("Profit jumped more than 4x in 2 years just before the IPO (check if it can last)")
    if lender:   # loans given out are operating cash flow for lenders: negative CFO is normal while growing
        return flags
    c3 = v("cfo")[-3:]
    fy = periods[-3:]
    if len(c3) == 3 and c3[0] is not None and c3[0] < 0:
        flags.append(f"Operating cash flow negative in {fy[0]} (₹{c3[0]:,.0f} cr)"
                     + (" while profit was positive" if p3 and p3[0] is not None and p3[0] > 0 else ""))
    neg = sum(1 for x in c3 if x is not None and x < 0)
    if neg >= 2:
        flags.append(f"Operating cash flow negative in {neg} of the last 3 fiscal years")
    conv = cash_conversion(m)
    if conv is not None and 0 <= conv < 50:
        flags.append(f"Only {conv:.0f}% of the last 3 years' profit came in as operating cash "
                     "(check receivables / inventory build-up)")
    elif conv is not None and conv < 0:
        flags.append("Operating cash flow over the last 3 years was negative although the company was profitable")
    return flags


_LENDER = re.compile(r"(?i)\bNBFC|non[\s-]*banking\s+financ|housing\s+finance\s+compan|microfinance|"
                     r"small\s+finance\s+bank|scheduled\s+commercial\s+bank")


def is_lender(pages: list[str]) -> bool:
    """Banks / NBFCs / HFCs: lending is their operating activity, so cash-flow checks don't apply."""
    # ordinary companies mention NBFCs a few times (as lenders to them); real lenders dozens of times
    return len(_LENDER.findall(" ".join(pages[:80]))) >= 25
