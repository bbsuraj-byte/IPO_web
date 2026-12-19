"""Offer structure and use of money from the RHP.

1. Fresh issue vs offer for sale (OFS):
   - fresh issue = new shares; the money goes to the company;
   - OFS = existing shareholders (promoters, PE funds) sell; the company gets nothing.
   RHPs give each part either as an amount ("aggregating up to ₹4,250.00 million") or only as a
   share count ("up to 8,835,382 Equity Shares", price left as [●]). Share counts are valued at
   the upper price band, so those figures are estimates.
2. "Objects of the Issue/Offer": what the fresh-issue money will be used for (repay debt,
   capex, working capital, ...), from the chapter's utilisation table.

Heuristic parsing: always check against the RHP page shown.
"""
import re

UNIT_TO_CR = {"million": 0.1, "mn": 0.1, "billion": 100.0, "crore": 1.0, "crores": 1.0, "cr": 1.0,
              "lakh": 0.01, "lakhs": 0.01}
_AMT = re.compile(r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d+)?)\s*(million|mn|billion|crores?|cr|lakhs?)\b", re.I)
_SHARES = re.compile(r"([\d,]{5,})\s*\*?\s*equity\s+shares", re.I)

# what the fresh money is for: (category, label keywords) - first match wins
CATEGORIES = [
    ("Repay debt", r"repay|prepay|borrowing|\bdebt\b|\bloans?\b|redemption"),
    ("Working capital", r"working\s+capital"),
    ("Capex / expansion", r"capital\s+expenditure|capex|machinery|plant|facilit|setting\s+up|construct|"
                          r"equipment|manufactur|expansion|greenfield|brownfield|project|"
                          r"new\s+(stores?|branch|unit|kitchen|banquet)|land|building"),
    ("Acquisitions", r"acqui|inorganic|strategic\s+investment"),
    ("Lending / capital base", r"capital\s+base|onward\s+lending|tier[\s-]*i|capital\s+adequacy"),
    ("Research & development", r"research|r\s*&\s*d\b|development\s+of\s+(new\s+)?products?"),
    ("Marketing / brand", r"marketing|brand|advertis"),
    ("Technology", r"technology|software|\bIT\b|cloud|digital|data\s+cent"),
    ("Invest in subsidiary", r"subsidiar"),
    ("General corporate purposes", r"general\s+corporate"),
]


def _cr(num: str, unit: str) -> float:
    return round(float(num.replace(",", "")) * UNIT_TO_CR[unit.lower()], 2)


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _part(flat: str, head: str, stop: str, price):
    """First '<head> ...' definition that states an amount or a share count.
    Returns (crore, shares, how) or None."""
    for m in re.finditer(head, flat):
        win = flat[m.end(): m.end() + 380]
        cut = re.search(stop, win)
        if cut:
            win = win[:cut.start()]
        a = _AMT.search(win)
        if a:
            return _cr(a.group(1), a.group(2)), None, "amount stated in RHP"
        s = _SHARES.search(win)
        if s:
            n = int(s.group(1).replace(",", ""))
            if n >= 10_000:
                return (round(n * price / 1e7, 2) if price else None), n, "shares × upper price band"
    return None


_COVER = re.compile(r"(?i)details\s+of\s+(?:the\s+)?(?:offer|issue)(?:\s+to\s+the\s+public)?\s+type\b")
_QTY = r"(?:up\s*to\s+)?(?:\[●\]|[\d,]{4,})\*?\s+equity\s+shares"
_CELL_PREFIX = r"(?:(?:fresh\s+issue|offer\s+for\s+sale)\s+of\s+)?"   # cell may read "Fresh issue of up to ..."
_TYPE_VALUE = re.compile(rf"(?i)(fresh\s+issue\s*(?:and|&)\s*offer\s+for\s+sale|fresh\s+issue|offer\s+for\s+sale)\s+"
                         rf"(?={_CELL_PREFIX}(?:{_QTY}|up\s*to\b)|not\s+applicable|nil\b)")
_PART_START = re.compile(rf"(?i){_QTY}|not\s+applicable|\bnil\b")
_PART_END = re.compile(r"(?i)the\s+(offer|issue)\s+is\s+being\s+made|regulation\s+6|eligib")


def _part_value(seg: str, price):
    """One cell of the cover table -> (crore, shares, basis); (None, None, None) if not disclosed."""
    if re.match(r"(?i)\s*(not\s+applicable|nil)\b", seg):
        return 0.0, None, "not applicable"
    a = _AMT.search(seg)
    if a:
        return _cr(a.group(1), a.group(2)), None, "amount stated in RHP"
    s = _SHARES.search(seg)
    if s:
        n = int(s.group(1).replace(",", ""))
        return (round(n * price / 1e7, 2) if price else None), n, "shares × upper price band"
    return None, None, None


def _cover_table(flat: str, price):
    """SEBI cover-page table: TYPE | FRESH ISSUE SIZE | OFFER FOR SALE SIZE | TOTAL SIZE | ELIGIBILITY."""
    m = _COVER.search(flat)
    if not m:
        return None
    t = _TYPE_VALUE.search(flat, m.end(), m.end() + 1500)
    if not t:
        return None
    body = flat[t.end(): t.end() + 1200]
    end = _PART_END.search(body)
    body = body[:end.start()] if end else body
    starts = [p.start() for p in _PART_START.finditer(body)][:3]
    parts = [body[a:b] for a, b in zip(starts, starts[1:] + [len(body)])]
    if len(parts) < 2:
        return None
    kind = re.sub(r"\s+", " ", t.group(1)).lower()
    fresh, ofs = _part_value(parts[0], price), _part_value(parts[1], price)
    total = _part_value(parts[2], price) if len(parts) > 2 else (None, None, None)
    if "offer for sale" not in kind:          # pure fresh issue
        ofs = (0.0, None, "no offer for sale")
    if "fresh" not in kind:                   # pure offer for sale
        fresh = (0.0, None, "no fresh issue")
    # derive the missing part from the total when the RHP states it
    if total[0] and ofs[0] is None and fresh[0] is not None and total[0] >= fresh[0]:
        ofs = (round(total[0] - fresh[0], 2), None, "total minus fresh issue")
    if total[0] and fresh[0] is None and ofs[0] is not None and total[0] >= ofs[0]:
        fresh = (round(total[0] - ofs[0], 2), None, "total minus offer for sale")
    return fresh, ofs, kind


def parse_structure(pages: list[str], price=None) -> dict:
    flat = _flat(" ".join(pages[:160]))
    cover = _cover_table(_flat(" ".join(pages[:8])), price)
    if cover:
        fresh, ofs, kind = cover
        source = "RHP cover page (Details of the Offer)"
    else:                                     # fallback: definitions in the text
        kind, source = None, "RHP text"
        fresh = _part(flat, r"(?i)\bfresh\s+issue\b(?:\s*\(\d\))?", r"(?i)offer\s+for\s+sale|selling\s+shareholder", price)
        ofs = _part(flat, r"(?i)\boffer\s+for\s+sale\b(?:\s*\(\d\))?", r"(?i)fresh\s+issue|\bemployee\s+reservation", price)
        if ofs is None and not re.search(r"(?i)selling\s+shareholder", flat):
            ofs = (0.0, None, "no selling shareholders")
        fresh, ofs = fresh or (None, None, None), ofs or (None, None, None)
    out = {"type": kind, "source": source,
           "fresh_cr": fresh[0], "fresh_shares": fresh[1], "fresh_basis": fresh[2],
           "ofs_cr": ofs[0], "ofs_shares": ofs[1], "ofs_basis": ofs[2], "price_used": price}
    if out["fresh_cr"] is not None and out["ofs_cr"] is not None and (out["fresh_cr"] + out["ofs_cr"]) > 0:
        tot = out["fresh_cr"] + out["ofs_cr"]
        out["total_cr"] = round(tot, 2)
        out["ofs_pct"] = round(100 * out["ofs_cr"] / tot, 1)
    return out


# ------------------------------------------------------------------ objects of the issue
_CHAPTER = re.compile(r"(?m)^\s*OBJECTS\s+OF\s+THE\s+(?:OFFER|ISSUE)\s*$")
_TRIGGER = re.compile(r"(?i)utili[sz]ation\s+of\s+(the\s+)?net\s+proceeds|requirement\s+of\s+funds|"
                      r"proposed\s+to\s+be\s+(utili[sz]ed|deployed|used)|propose[sd]?\s+to\s+utili[sz]e|"
                      r"following\s+objects|in\s+the\s+following\s+manner")
_HEADER = re.compile(r"(?i)^\s*((s|sr)\.?\s*)?(no\.?\s*)?particulars\b")
_PLACEHOLDER = re.compile(r"\[\s*[●•]?\s*\]")          # "[●]" = not disclosed until the final prospectus
_AMOUNT_TOKEN = re.compile(r"(\[\s*[●•]?\s*\]|\(?[\d,]*\d(?:\.\d+)?\)?)[*^#]*(?:\(\d\))*[*^#]*")
_SUBITEM = re.compile(r"(?i)^\s*([a-h]\.|\([a-h]\)|\([ivx]+\))\s")
_PAGENO = re.compile(r"(?i)(page\s*\|?\s*)?\d{1,4}")
_STOP = re.compile(r"(?i)^(proposed\s+schedule|schedule\s+of\s+(implementation|deployment)|means\s+of\s+financ)")
_SKIP_LINE = re.compile(r"(?i)\(?(₹|rs\.?|in)[^)]{0,25}\)?|amount.*|estimated.*|\(?in\s+₹.*|"
                        r"(to\s+be\s+)?funded\s+from.*|(from\s+)?the\s+net\s+proceeds.*")
_FOOT = re.compile(r"^\s*(\(\d{1,2}\)|[*^#@]+|notes?:|\d\.\s*to be finali[sz]ed)", re.I)


def _unit_near(text: str):
    m = re.search(r"(?i)(?:₹|rs\.?|inr)\s*(?:in\s+)?(million|crores?|lakhs?|billion)|"
                  r"in\s+(?:₹|rs\.?)\s*(million|crores?|lakhs?|billion)", text)
    return (m.group(1) or m.group(2)).lower() if m else None


def _category(label: str) -> str:
    for name, pat in CATEGORIES:
        if re.search(pat, label, re.I):
            return name
    return "Other"


def _split_row(line: str):
    """'Repayment ... our Company 900.00 900.00 -' -> ('Repayment ... our Company', '900.00').
    The first amount after the label is the utilisation amount; later ones are schedule columns."""
    toks = line.split()

    def footnote(x):                         # "(1)", "*", or a bare "1" left over from a superscript
        return re.fullmatch(r"\(\d\)|[*^#@]+|\d", x) is not None

    def cell(x):
        return footnote(x) or x in ("-", "–", "—", "Nil") or _AMOUNT_TOKEN.fullmatch(x) is not None

    i = len(toks)
    while i > 0 and cell(toks[i - 1]):       # trailing run of table cells
        i -= 1
    for j in range(i, len(toks)):
        if not footnote(toks[j]) and toks[j] not in ("-", "–", "—", "Nil"):
            return " ".join(toks[:i]), _AMOUNT_TOKEN.fullmatch(toks[j]).group(1)
    return line, None


def parse_objects(pages: list[str], fresh_cr=None) -> dict | None:
    start = next((i for i, pg in enumerate(pages) if i > 20 and _CHAPTER.search(pg)), None)
    if start is None:
        return None
    chunk = pages[start:start + 12]
    lines = []
    for off, pg in enumerate(chunk):
        pl = [ln.strip() for ln in pg.splitlines() if ln.strip()]
        # drop page numbers printed at the top / bottom of the page ("134", "Page | 114")
        while pl and _PAGENO.fullmatch(pl[0]):
            pl = pl[1:]
        while pl and _PAGENO.fullmatch(pl[-1]):
            pl = pl[:-1]
        lines += [(start + off + 1, ln) for ln in pl]
    unit = _unit_near("\n".join(ln for _, ln in lines[:400])) or "million"
    for ti, (_, tl) in enumerate(lines):
        if not _TRIGGER.search(tl):
            continue
        hi = next((j for j in range(ti + 1, min(ti + 14, len(lines))) if _HEADER.search(lines[j][1])), None)
        if hi is None:
            continue
        tbl_unit = _unit_near(" ".join(ln for _, ln in lines[max(0, hi - 3): hi + 3])) or unit
        rows_, pending, top_numbered = [], [], False
        for pno, ln in lines[hi + 1: hi + 45]:
            if (_FOOT.match(ln) and rows_) or _STOP.match(ln):
                break
            if _HEADER.search(ln) or re.fullmatch(r"(?i)(s|sr)\.?|no\.?", ln):   # header repeated after a page break
                pending = []
                continue
            if _SKIP_LINE.fullmatch(ln):
                continue
            label, amt = _split_row(ln)
            if amt is None:
                if rows_ and not pending and ln[:1].islower() and not _SUBITEM.match(ln):   # row continued
                    rows_[-1]["object"] += " " + ln
                    rows_[-1]["category"] = _category(rows_[-1]["object"])
                    continue
                pending.append(ln)
                if len(pending) > 4:          # not a table row: prose after the table
                    break
                continue
            label = " ".join(pending + [label]).strip()
            pending = []
            # "a. / b." lines that break down a numbered row: the parent row already has the total
            if rows_ and top_numbered and _SUBITEM.match(label):
                continue
            if re.match(r"^\s*\d{1,2}\.?\s", label):
                top_numbered = True
            label = re.sub(r"^\s*(\d{1,2}\.?|\([a-z]{1,3}\)|[a-z]\))\s+", "", label, flags=re.I)
            label = re.sub(r"[*^#]+|\(\d\)", "", label).strip()
            label = re.sub(r"(?i)^proceeds\s+", "", label)
            if re.match(r"(?i)((grand\s+)?total|net\s+proceeds)\b", label):
                break
            if re.match(r"(?i)gross\s+proceeds|\(less\)|less:|issue\s+related|offer\s+related", label):
                rows_ = []
                break
            if not label:
                continue
            val = None if _PLACEHOLDER.fullmatch(amt) else _cr(amt.strip("()"), tbl_unit)
            rows_.append({"object": label, "amount_cr": val, "category": _category(label), "page": pno})
        if rows_:
            known = sum(r["amount_cr"] or 0 for r in rows_)
            split = {}
            for r in rows_:
                if r["amount_cr"]:
                    split[r["category"]] = round(split.get(r["category"], 0) + r["amount_cr"], 2)
            base = fresh_cr if fresh_cr and fresh_cr >= known else known
            return {"rows": rows_, "page": rows_[0]["page"], "known_cr": round(known, 2),
                    "split_pct_of_fresh": {k: round(100 * v / base, 1) for k, v in split.items()} if base else {},
                    "basis": "fresh issue (gross)" if base == fresh_cr else "amounts listed"}
    return None


def offer_flags(offer: dict) -> list[str]:
    flags = []
    s = offer.get("structure") or {}
    pct = s.get("ofs_pct")
    if s.get("fresh_cr") == 0 and s.get("ofs_cr"):
        flags.append("Entire IPO is an offer for sale: the company receives no money, existing shareholders are selling")
    elif pct is not None and pct >= 75:
        flags.append(f"Mostly an offer for sale ({pct:.0f}% of the issue): most money goes to selling shareholders")
    split = (offer.get("objects") or {}).get("split_pct_of_fresh") or {}
    debt = split.get("Repay debt", 0)
    if debt >= 50:
        flags.append(f"{debt:.0f}% of the fresh money repays debt (cleans up the balance sheet, but doesn't fund growth)")
    return flags


def parse_offer(pages: list[str], price=None) -> dict | None:
    structure = parse_structure(pages, price)
    objects = parse_objects(pages, structure.get("fresh_cr"))
    if not objects and structure.get("fresh_cr") is None and structure.get("ofs_cr") is None:
        return None
    out = {"structure": structure, "objects": objects}
    out["flags"] = offer_flags(out)
    return out
