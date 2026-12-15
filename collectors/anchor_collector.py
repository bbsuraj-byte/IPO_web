"""Anchor allocation parsing.

Anchor allocations are published as exchange notices / PDFs, in formats that
vary by issuer and lead manager, so fully automatic discovery is unreliable.
This module:
  1. Parses an anchor-allocation PDF or pasted table text into rows
     (investor name, shares, % of anchor portion, amount).
  2. Saves rows with the disclosed name exactly as written, marked
     'parsed - needs review', and runs watchlist matching.
  3. Processes PDFs dropped into data/anchor_inbox/. Name each file starting
     with the NSE symbol, e.g.  ABCLTD_anchor.pdf  so it can be linked to the IPO.
Always check parsed rows in the dashboard - PDF text extraction can split or
merge lines.
"""
import io
import logging
import re
import shutil
from pathlib import Path

import config
from analysis.anchor_score import match_investor
from database import add_alert, now, rows

log = logging.getLogger(__name__)

_NUM = re.compile(r"^\(?-?[\d,]+(\.\d+)?\)?%?$")
_SKIP_WORDS = ("total", "name of", "sr. no", "sr no", "s. no", "s.no", "anchor investor",
               "bid price", "no. of", "allocated", "page ", "particulars")


def _to_float(tok):
    try:
        return float(tok.strip("()%").replace(",", ""))
    except ValueError:
        return None


_SERIAL = re.compile(r"^\s*(\d{1,3})\s*[.)]?(?:\s+(.*))?$")
_NUMTOK = re.compile(r"^(?:Rs\.?|₹)?\(?-?\d[\d,]*(?:\.\d+)?\)?(?:%|/-)?$", re.I)
_INV_TYPES = {"FPI", "FII", "MF", "AIF", "IC", "PF", "IF", "NBFC", "QIB", "FPIS", "MFS", "AIFS",
              "BANK", "PENSION", "INSURANCE", "CAT", "I", "II", "III", "CATEGORY", "-"}


def _ocr_name(toks):
    """OCR text: names wrap around the numbers, so take every word token."""
    words = [t for t in toks if re.search(r"[A-Za-z]{2,}", t) and not _NUMTOK.match(t)
             and t.upper().strip("().,") not in _INV_TYPES]
    name = " ".join(words)
    name = re.sub(r"[^A-Za-z0-9&().,'/ \-—–]", "", name).replace("—", "-").replace("–", "-")
    return re.sub(r"\s+", " ", name).strip(" -.,")


def _record_rows(text: str, issue_price=None, ocr=False) -> list[dict]:
    """Row parser for SEBI-format anchor tables (as in NSE 'Anchor Allocation
    Report' PDFs): each investor starts with a serial number 1, 2, 3...; the
    name may wrap over several lines; numbers follow (shares, %, price, amount).
    Only the first table is used (the second one repeats MF schemes)."""
    records, cur, expected, done = [], None, 1, False
    for raw in (text or "").replace("�", "-").splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _SERIAL.match(line)
        if m and int(m.group(1)) == expected:
            if cur:
                records.append(cur)
            cur, expected = [m.group(2) or ""], expected + 1
            continue
        if cur is None:
            continue
        low = line.lower()
        # real total row ("Total 48,83,605 100%"), not a repeated header ("Total Amount Allocated")
        if re.match(r"^(grand\s+)?total\b(?!\s+amount)", low) and re.search(r"\d", low):
            records.append(cur)
            cur, done = None, True
            break
        cur.append(line)
    if cur and not done:
        records.append(cur)

    out = []
    for rec in records:
        toks = " ".join(rec).split()
        isnum = lambda t: bool(_NUMTOK.match(t) and re.search(r"\d", t))
        first_num = None
        for k, t in enumerate(toks):
            if not isnum(t):
                continue
            has_name_before = any(re.search(r"[A-Za-z]", x) for x in toks[:k])
            nxt = toks[k + 1] if k + 1 < len(toks) else None
            # a number inside the name ("360 ONE", "FUND 1 AIF") is followed by a word
            if has_name_before and (nxt is None or isnum(nxt)):
                first_num = k
                break
        if first_num is None:
            if not ocr:
                continue
            first_num = next((k for k, t in enumerate(toks) if isnum(t)), len(toks))
        if ocr:
            name = _ocr_name(toks)
        else:
            name_toks = toks[:first_num]
            while name_toks and name_toks[-1].upper().strip("().,") in _INV_TYPES:
                name_toks.pop()
            name = " ".join(name_toks).strip(" -:,")
            name = re.sub(r"\s*-\s*", " - ", name).strip(" -")
        if not re.search(r"[A-Za-z]{3,}", name):
            continue
        nums, pct, price = [], None, None
        for t in toks[first_num:]:
            if not _NUMTOK.match(t) or not re.search(r"\d", t):
                if nums:   # stop at trailing junk (page headers etc.)
                    break
                continue
            v = _to_float(re.sub(r"^(Rs\.?|₹)", "", t, flags=re.I).replace("/-", ""))
            if v is None:
                continue
            if t.endswith("%") and pct is None:
                pct = v
            elif t.endswith("/-") and price is None:
                price = v
            else:
                nums.append(v)
        if ocr:
            # OCR numbers are unreliable: keep share/amount only if they reconcile
            nums_ok = len(nums) >= 2 and price and abs(max(nums) - nums[0] * price) <= 0.01 * max(nums)
            if pct is not None and pct > 100:
                pct = None
            out.append({"disclosed_investor_name": name,
                        "shares_allocated": nums[0] if nums_ok else None,
                        "allocation_percent": pct,
                        "allocation_amount": max(nums) if nums_ok else None,
                        "bid_price": price, "amount_check": bool(nums_ok)})
            continue
        if not nums:
            continue
        shares = nums[0]
        rest = nums[1:]
        if pct is None:
            pct = next((n for n in rest if n <= 100 and n != int(n)), None)
            if pct is not None:
                rest.remove(pct)
        amount = max(rest) if rest and max(rest) > shares else None
        if price is None:
            price = next((n for n in rest if n != amount and n < shares), None)
        check = None
        if amount and price:
            check = abs(amount - shares * price) <= 0.01 * amount
        elif issue_price and amount is None:
            amount = shares * issue_price
        out.append({"disclosed_investor_name": name, "shares_allocated": shares,
                    "allocation_percent": pct, "allocation_amount": amount,
                    "bid_price": price, "amount_check": check})
    return out


_OCR_SERIAL = re.compile(r"^\s*[\dIlO]{1,3}\s*[.)]?\s+(?=[A-Za-z])")
_OCR_PCT = re.compile(r"(?<![\d,])(\d{1,3}\.\d{1,2})\s*%?(?![\d,])")


def _ocr_rows(text: str) -> list[dict]:
    """OCR text: serial numbers are often lost, so rows are keyed on the
    percentage column. A word-only line that starts with a serial begins the
    next row's name; one without a serial continues the current name (or the
    pending one, when a serial-started name is waiting for its numbers)."""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    start = next((i for i, l in enumerate(lines) if "name of" in l.lower()), None)
    if start is None:
        return []
    rows_, pending, cur = [], [], None
    for line in lines[start + 1:]:
        low = line.lower()
        if re.match(r"^(grand\s+)?total\b(?!\s+amount)", low) and re.search(r"\d", low):
            break
        m = _OCR_PCT.search(line)
        pct = float(m.group(1)) if m and float(m.group(1)) <= 100 else None
        words = _ocr_name(re.sub(_OCR_SERIAL, "", line).split())
        words = " ".join(w for w in words.split() if not re.search(r"\d", w) or w.isupper())
        if pct is not None:
            name = " ".join(pending + ([words] if words else []))
            cur = {"name": name, "pct": pct}
            rows_.append(cur)
            pending = []
        elif words and len(re.sub(r"[^A-Za-z]", "", words)) >= 3:
            if _OCR_SERIAL.match(line) or pending:
                pending.append(words)
            elif cur is not None:
                cur["name"] = f"{cur['name']} {words}".strip()
    out = []
    for r in rows_:
        name = re.sub(r"\s+", " ", r["name"]).strip(" -.,")
        if re.search(r"[A-Za-z]{3,}", name):
            out.append({"disclosed_investor_name": name, "shares_allocated": None,
                        "allocation_percent": r["pct"], "allocation_amount": None,
                        "bid_price": None, "amount_check": False})
    return out


def parse_quality(rows_: list[dict]) -> dict:
    n = len(rows_)
    ok = sum(1 for r in rows_ if r.get("amount_check"))
    pct = sum(r.get("allocation_percent") or 0 for r in rows_)
    return {"rows": n, "checked": ok, "pct_total": round(pct, 2),
            "good": n > 0 and ok / n >= 0.8}


def parse_anchor_text(text: str, issue_price: float | None = None, ocr: bool = False) -> list[dict]:
    """Try the SEBI-format row parser first; fall back to one-row-per-line."""
    if ocr:
        return _ocr_rows(text)
    recs = _record_rows(text, issue_price)
    if recs:
        return recs
    out = []
    for raw in (text or "").splitlines():
        line = raw.replace("\t", " ").replace("|", " ").strip()
        toks = line.split()
        if len(toks) < 2:
            continue
        i = 1 if re.fullmatch(r"\d{1,3}[.)]?", toks[0]) else 0
        j = len(toks)
        while j > i and _NUM.match(toks[j - 1]):
            j -= 1
        name = " ".join(toks[i:j]).strip(" -:")
        nums = [n for n in (_to_float(t) for t in toks[j:]) if n is not None]
        if not name or not nums or not re.search(r"[A-Za-z]{3,}", name):
            continue
        if any(w in name.lower() for w in _SKIP_WORDS) and len(name) < 60:
            continue
        shares = nums[0]
        pct = next((n for n in nums[1:] if n <= 100 and n != int(n)), None)
        big = [n for n in nums[1:] if n > shares]
        amount = max(big) if big else None
        if amount is None and issue_price:
            amount = shares * issue_price
        out.append({"disclosed_investor_name": name, "shares_allocated": shares,
                    "allocation_percent": pct, "allocation_amount": amount})
    return out


def pdf_to_text(data: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((p.extract_text() or "") for p in reader.pages)


def save_allocations(conn, ipo_id: int, allocs: list[dict], document_url=None,
                     disclosure_date=None, source="Anchor allocation document",
                     verification_status="parsed - needs review", alerts=True) -> dict:
    """Insert rows (ignoring duplicates) and run watchlist matching.
    Returns counts and a list of matched/suggested names."""
    investors = rows(conn, "SELECT * FROM investor")
    watch = {i["investor_id"] for i in investors if i["on_watchlist"]}
    ipo = conn.execute("SELECT company_name FROM ipo WHERE ipo_id=?", (ipo_id,)).fetchone()
    result = {"inserted": 0, "duplicates": 0, "matched": [], "suggested": []}
    for a in allocs:
        name = (a.get("disclosed_investor_name") or "").strip()
        if not name:
            continue
        inv_id, status, score = match_investor(name, investors)
        cur = conn.execute(
            """INSERT OR IGNORE INTO anchor_allocation
               (ipo_id, disclosed_investor_name, normalized_investor_id, match_status, match_score,
                shares_allocated, allocation_amount, allocation_percent, document_url,
                disclosure_date, source, verification_status, retrieved_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (ipo_id, name, inv_id if status != "none" else None, status, score,
             a.get("shares_allocated"), a.get("allocation_amount"), a.get("allocation_percent"),
             document_url, disclosure_date, source,
             a.get("verification_status") or verification_status, now()))
        if cur.rowcount == 0:
            result["duplicates"] += 1
            continue
        result["inserted"] += 1
        if status == "matched":
            result["matched"].append(name)
            if alerts and inv_id in watch:
                add_alert(conn, "anchor_match",
                          f"{ipo['company_name']}: watchlist investor '{name}' in anchor book", ipo_id)
        elif status == "suggested":
            result["suggested"].append(name)
            if alerts and inv_id in watch:
                add_alert(conn, "anchor_suggested",
                          f"{ipo['company_name']}: possible watchlist match '{name}' - needs review", ipo_id)
    if result["inserted"] and alerts:
        add_alert(conn, "anchor_new",
                  f"{ipo['company_name']}: {result['inserted']} anchor allocation rows added", ipo_id)
    return result


def process_inbox(conn) -> list[str]:
    """Parse PDFs/TXT in data/anchor_inbox named '<SYMBOL>_...'. Returns messages."""
    msgs = []
    inbox: Path = config.ANCHOR_INBOX
    for f in sorted(inbox.iterdir()):
        if not f.is_file() or f.suffix.lower() not in (".pdf", ".txt", ".csv"):
            continue
        symbol = re.split(r"[_\-\s.]", f.stem)[0].upper()
        ipo = conn.execute("SELECT * FROM ipo WHERE upper(symbol)=?", (symbol,)).fetchone()
        if not ipo:
            msgs.append(f"SKIP {f.name}: no IPO with symbol '{symbol}' (rename file to SYMBOL_anything.pdf)")
            continue
        try:
            text = pdf_to_text(f.read_bytes()) if f.suffix.lower() == ".pdf" else f.read_text(errors="ignore")
            price = ipo["issue_price"] or ipo["price_band_high"]
            allocs = parse_anchor_text(text, price)
            if not allocs:
                msgs.append(f"WARN {f.name}: no rows recognised - enter manually in the dashboard")
                continue
            res = save_allocations(conn, ipo["ipo_id"], allocs, document_url=f"file:{f.name}",
                                   source=f"Inbox file {f.name}")
            msgs.append(f"OK {f.name}: {res['inserted']} rows, matched={res['matched']}, "
                        f"suggested={res['suggested']}")
            shutil.move(str(f), config.ANCHOR_PROCESSED / f"{now()[:10]}_{f.name}")
        except Exception as e:  # keep processing other files
            log.exception("Inbox file %s failed", f.name)
            msgs.append(f"ERROR {f.name}: {e}")
    return msgs
