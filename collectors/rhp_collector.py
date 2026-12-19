"""Red Herring Prospectus (RHP) analysis from NSE (RHP_<SYMBOL>.zip).

Extracts two things every SEBI-format RHP contains:
  1. "Summary of outstanding litigation": criminal / tax / regulatory / SEBI
     disciplinary cases against the company, directors and promoters.
  2. "Comparison with listed industry peers": peers' revenue, EPS, P/E, so the
     issue P/E can be compared with SAME-SIZE peers (revenue within a range).

Results go to the rhp_analysis table, and (unless you entered valuation data
manually) into the valuation table. Parsing is heuristic: the dashboard shows
the extracted rows next to a link to the PDF so you can check them.
"""
import io
import json
from pathlib import Path
import logging
import re
import statistics
import zipfile

import config
from collectors import nse_client as nse
from database import now

log = logging.getLogger(__name__)
URL = "https://nsearchives.nseindia.com/content/ipo/RHP_{sym}.zip"
DOC_DIR = config.DATA_DIR / "rhp_docs"

# ------------------------------------------------------------------ litigation
_CELL = re.compile(r"^(nil|na|n\.a\.?|-|—|\d[\d,]*(\.\d+)?)$", re.I)


def _cells(text, n=6):
    """Table cells that start IMMEDIATELY after a row label: 'Nil', numbers, 'Not applicable'.
    Returns [] if the label is followed by words (e.g. it was part of a column header)."""
    t = re.sub(r"not\s+applicable", "NA", text, flags=re.I)
    t = re.sub(r"not\s+quantifiable", "NA", t, flags=re.I)
    out = []
    for tok in t.split():
        tok = re.sub(r"[^\w.,\-—]", "", tok)       # drop footnote marks like ^ $ * #
        tok = re.sub(r"(?<=\d)[A-Za-z]+$", "", tok)
        if not tok:
            continue
        if _CELL.match(tok):
            low = tok.lower()
            out.append(0 if low in ("nil", "-", "—") else (None if low.startswith("n") else
                                                            float(tok.replace(",", ""))))
            if len(out) == n:
                break
        else:
            break
    return out


def parse_litigation(text):
    """Find the SEBI-format litigation summary table (a 'Criminal Proceedings' header
    followed by 'Against the Company' / 'Against the Directors' / 'Against the Promoters'
    rows). Returns {'company'|'directors'|'promoters': [criminal, tax, statutory/regulatory,
    SEBI disciplinary, material civil, amount]}."""
    flat = re.sub(r"\s+", " ", text)
    for h in re.finditer(r"Criminal\s+Proceedings", flat, re.I):
        block = flat[h.start(): h.start() + 3500]
        res = {}
        for key, pat in (("company", r"Against (?:our |the )?Company"),
                         ("directors", r"Against (?:our |the )?Directors?"),
                         ("promoters", r"Against (?:our |the )?Promoters?(?: Group)?")):
            for mm in re.finditer(pat + r"\s*[#*^$]*\s+(?=(.{0,200}))", block, re.I):   # zero-width: don't swallow later rows
                cells = _cells(mm.group(1))
                if len(cells) >= 5:
                    res[key] = cells
                    break
        if "company" in res:
            return res
    return None


# ------------------------------------------------------------------ peers
_PEER_HEAD = re.compile(r"comparison\s+(?:of\s+(?:key\s+)?accounting\s+ratios\s+)?with\s+(?:the\s+)?(?:listed\s+)?"
                       r"(?:indian\s+)?(?:industry\s+)?peers?|(?:listed\s+)?industry\s+peers?\s+comparison|"
                       r"comparison\s+with\s+(?:listed\s+)?(?:industry\s+)?peer\s+group", re.I)
_MARK = r"[*#^$@†‡]*x?[*#^$@†‡]*"
_NUMCELL = re.compile(r"^\(?-?[\d,]+(\.\d+)?\)?%?" + _MARK + r"$|^(-|—|–|NA|N\.A\.?|NM|N\.M\.?|Nil|\[●\]|\[•\]|\[\])"
                     + _MARK + r"$", re.I)
# most specific first: their text is masked before the generic patterns run
_COLSPEC = [
    ("mcap_rev", r"market\s*capitali[sz]ation\s*/\s*(revenue|total\s+income|sales)|m[-\s]?cap\s*/\s*(revenue|sales)"),
    ("ev_ebitda", r"EV\s*/\s*EBITDA"),
    ("pb", r"P\s*/\s*B\b|P\s*/\s*BV\b|price\s*/?\s*(to\s+)?book(\s+value)?(\s+ratio)?"),
    ("pe", r"P\s*/\s*E\b(\s*ratio)?(\s*\(?(based\s+on|on)\s+(basic|diluted)\s+EPS\)?)?|price\s*/?\s*(to\s+)?earnings?"
           r"(\s+ratio)?|\bPE\s+ratio"),
    ("eps", r"\bEPS\b|earnings?\s+per\s+(equity\s+)?share"),
    ("ronw", r"RoNW|return\s+on\s+(average\s+)?net\s*worth|\bRoAE\b|\bRoE\b|return\s+on\s+(average\s+)?equity"),
    ("nav", r"\bNAV\b|net\s+asset\s+value|book\s+value\s+per"),
    ("networth", r"net\s*worth"),
    ("face", r"face\s*value"),
    ("cmp", r"\bCMP\b|closing\s+(market\s+)?price|market\s+price|share\s+price"),
    ("mcap", r"market\s*capitali[sz]ation|\bm[-\s]?cap\b"),
    ("revenue", r"revenue|total\s+income|income\s+from\s+operations|\bsales\b"),
    ("pat", r"\bPAT\b|profit\s+after\s+tax|net\s+profit"),
]
_NOT_A_NAME = re.compile(r"^(january|february|march|april|may|june|july|august|september|october|november|"
                        r"december|fiscal|fy|for the|period|as at|as on|weighted|total|average|highest|"
                        r"lowest|median|particulars|financial\s+year|year\s+ended|three\s+months|six\s+months|"
                        r"nine\s+months)\b", re.I)


def _prose(line):
    """A sentence (notes, explanations), not a table line."""
    if _HEADER_START.match(line):
        return False
    words = len(re.findall(r"\b(the|of|and|is|has|been|in|for|to|as|by|on)\b", line, re.I))
    return len(line) > 100 and words >= 5


def _num(tok):
    tok = re.sub(_MARK + "$", "", tok)
    if re.match(r"^(-|—|–|NA|N\.A\.?|NM|N\.M\.?|Nil|\[●\]|\[•\]|\[\])$", tok, re.I):
        return None
    neg = tok.startswith("(") or tok.startswith("-")
    try:
        v = float(tok.strip("()%-").replace(",", ""))
    except ValueError:
        return None
    return -v if neg else v


def _header_columns(htxt):
    """Column keys in left-to-right order (pypdf gives header cells column by column)."""
    t = htxt
    found = []
    for key, pat in _COLSPEC:
        for m in re.finditer(pat, t, re.I):
            found.append((m.start(), key))
        t = re.sub(pat, lambda m: " " * len(m.group(0)), t, flags=re.I)
    found.sort()
    cols = []
    for _, k in found:
        if k == "eps" and "eps" in cols:
            k = "eps_diluted"
        if k in cols:
            continue
        cols.append(k)
    if "eps" in cols and "eps_diluted" not in cols and re.search(r"basic", htxt, re.I) \
            and re.search(r"diluted", htxt, re.I) and not re.search(r"basic\s*(&|and|/)\s*diluted", htxt, re.I):
        i = cols.index("eps")
        cols[i + 1:i + 1] = ["eps_diluted"]
    return cols


def _close(a, b, tol=0.08):
    return a is not None and b is not None and b != 0 and abs(a - b) / abs(b) <= tol


def _checks(rec):
    """How many relationships between the cells hold (P/E = price / EPS, P/B = price / NAV, ...)."""
    ok = bad = 0
    cmp_ = rec.get("cmp")
    if cmp_ and rec.get("pe") and rec["pe"] > 0:
        e = [x for x in (rec.get("eps_diluted"), rec.get("eps")) if x and x > 0]
        if e:
            if any(_close(cmp_ / x, rec["pe"]) for x in e):
                ok += 2
            else:
                bad += 1
    if cmp_ and rec.get("pb") and rec.get("nav") and rec["nav"] > 0:
        ok, bad = (ok + 2, bad) if _close(cmp_ / rec["nav"], rec["pb"]) else (ok, bad + 1)
    f = rec.get("face")
    if f is not None:
        ok, bad = (ok + 1, bad) if f in (0.1, 0.5, 1, 2, 4, 5, 10, 100) else (ok, bad + 1)
    r = rec.get("ronw")
    if r is not None and abs(r) > 150:
        bad += 1
    return ok - 2 * bad


def _assign(cells, cols):
    return dict(zip(cols, cells))


def _candidates(cols, n):
    """Column lists to try for rows with n numbers."""
    out = [cols] if len(cols) == n else []
    if len(cols) > n:                      # an extra label was picked up: drop one
        if len(cols) == n + 1:
            out += [cols[:i] + cols[i + 1:] for i in range(len(cols))]
        out += [cols[-n:], cols[:n]]
    elif len(cols) < n:                    # an unrecognised column: try it at every position
        pad = n - len(cols)
        if pad == 1:
            out += [cols[:i] + ["_x"] + cols[i:] for i in range(len(cols) + 1)]
        out += [["_x"] * pad + cols, cols + ["_x"] * pad]
    return [c for c in out if len(c) == n]


_HEADER_START = re.compile(r"^(name\s+of|particulars\b|name\b|company\s+name\b|s\.?\s*no\b|sr\.?\s*no\b|peer)", re.I)
_HEADERISH = re.compile(r"[₹%]|\bmillion\b|\bcrore|\blakh|\btimes\b|\bbasic\b|\bdiluted\b|^\(", re.I)
_ROW_STOP = re.compile(r"^(notes?\b|sources?\b|\*|\^|#|\$|@|†|\(i+\)|key performance|i\.\s|\d{1,2}\.\s+[A-Z])", re.I)


def _parse_peer_section(sec, company_name=""):
    if re.search(r"no (other )?(listed )?compan(y|ies).{0,120}(comparable|similar|peer)", sec[:1500], re.I | re.S) \
            or re.search(r"no listed (industry )?peers|not\s+(have\s+)?any\s+listed\s+(industry\s+)?peers|"
                         r"there\s+are\s+no\s+(listed\s+)?(industry\s+)?peers", sec[:1500], re.I):
        return {"no_peers": True, "rows": []}
    lines = [l.strip() for l in sec.splitlines() if l.strip()]
    # the table starts at its header ('Name of the company' / 'Particulars'); the text extractor
    # sometimes puts the notes before the table, so don't cut at 'Notes' until rows were read
    def _is_row(l):
        t = l.split()
        k = len(t)
        while k > 0 and _NUMCELL.match(t[k - 1]):
            k -= 1
        return not _prose(l) and sum(1 for c in t[k:] if re.search(r"\d", c)) >= 3
    first_row = next((i for i, l in enumerate(lines) if _is_row(l)), len(lines))
    # header start: the last 'Name of / Particulars' line before the first data row
    starts = [i for i, l in enumerate(lines[:first_row]) if _HEADER_START.match(l)]
    start = starts[-1] if starts else 0
    rows_, header, pending = [], [], []
    for line in lines[start:]:
        if rows_ and (_ROW_STOP.match(line) or _prose(line)):
            break
        if not rows_ and _prose(line):              # prose between heading and table
            continue
        toks = line.split()
        k = len(toks)
        while k > 0 and _NUMCELL.match(toks[k - 1]):
            k -= 1
        name, cells = " ".join(toks[:k]), toks[k:]
        has_digit = sum(1 for c in cells if re.search(r"\d", c))
        if has_digit >= 3 and re.search(r"[A-Za-z]{3,}", " ".join(pending + [name])):
            if not rows_ and pending:                  # wrapped name lines were taken as header
                header = header[: len(header) - len(pending)]
            full = " ".join(pending + [name]).strip(" *#")
            full = re.sub(r"^(listed\s+)?(indian\s+)?(industry\s+)?peers?(\s+group)?\b[*:#]*\s*(\([^)]*\))?\s*",
                          "", full, flags=re.I)
            pending = []
            if _NOT_A_NAME.match(full):
                continue
            rows_.append({"name": full, "cells": [_num(c) for c in cells]})
        elif re.search(r"[A-Za-z]{3,}", line) and not has_digit and len(line) < 70 and not _HEADER_START.match(line):
            if not rows_:
                header.append(line)
            if _HEADERISH.search(line):
                pending = []
            else:
                pending.append(line)
        elif not rows_:
            header.append(line)
            pending = []
    if not rows_:
        return None
    htxt = " ".join(header)
    cols = _header_columns(htxt)
    # rows of the table normally have the same count; use the most common
    counts = statistics.multimode([len(r["cells"]) for r in rows_])
    n = max(counts)
    best, best_score = None, None
    for cand in _candidates(cols, n):
        score = sum(_checks(_assign(r["cells"][-n:], cand)) for r in rows_ if len(r["cells"]) >= n)
        if best_score is None or score > best_score:
            best, best_score = cand, score
    out = []
    for r in rows_:
        rec = {"name": r["name"]}
        if best and len(r["cells"]) >= n:
            rec.update({k: v for k, v in _assign(r["cells"][-n:], best).items() if not k.startswith("_")})
        elif best and len(r["cells"]) == n - 1:      # company row often lacks one cell
            rec.update({k: v for k, v in _assign(r["cells"], best[1:]).items() if not k.startswith("_")})
        out.append(rec)
    key = re.sub(r"[^a-z]", "", (company_name or "").lower())[:8]
    ci = next((i for i, r in enumerate(out) if re.match(r"^(our\s+company|the\s+company)\b", r["name"], re.I)), None)
    if ci is None:
        ci = next((i for i, r in enumerate(out) if key and key in re.sub(r"[^a-z]", "", r["name"].lower())), 0)
    company = out[ci]
    peers = [r for i, r in enumerate(out) if i != ci and not re.match(r"^peers?$", r["name"], re.I)]
    verified = 0
    for p in peers:
        e = [x for x in (p.get("eps_diluted"), p.get("eps")) if x and x > 0]
        if p.get("cmp") and e:
            if p.get("pe"):
                verified += any(_close(p["cmp"] / x, p["pe"], 0.15) for x in e)
            else:
                p["pe"] = round(p["cmp"] / e[0], 2)
    return {"no_peers": False, "columns": best or cols, "header_columns": cols, "company": company,
            "peers": peers, "pe_checked": verified}


def parse_peers(text, company_name=""):
    best = None
    for m in _PEER_HEAD.finditer(text):
        res = _parse_peer_section(text[m.end(): m.end() + 6000], company_name)
        if not res:
            continue
        if res.get("no_peers"):
            best = best or res
            continue
        if res.get("peers") and any(p.get("pe") for p in res["peers"]):
            if best is None or best.get("no_peers") or res["pe_checked"] > best.get("pe_checked", -1):
                best = res
    return best


def stated_eps(text):
    """Latest full-year basic / diluted EPS from the 'Basic and diluted EPS' table (the weight-3 row)."""
    for m in re.finditer(r"(basic\s+and\s+diluted\s+)?earnings?\s+per\s+(equity\s+)?share|\bEPS\b", text, re.I):
        sec = text[m.start(): m.start() + 2500]
        if not re.search(r"\bweight", sec, re.I):
            continue
        for line in sec.splitlines():
            mm = re.search(r"(\(?-?[\d,]*\.\d+\)?)" + _MARK + r"\s+(?:(\(?-?[\d,]*\.\d+\)?)" + _MARK + r"\s+)?3\s*$",
                           line.strip())
            if mm:
                b = _num(mm.group(1))
                d = _num(mm.group(2)) if mm.group(2) else b
                return {"basic": b, "diluted": d, "line": line.strip()[:120]}
    return None


def stated_industry_pe(text):
    """'Industry peer group P/E' as stated in the RHP: highest / lowest / average (or 'composite')."""
    labels = {"highest": r"highest", "lowest": r"lowest", "average": r"(?:industry\s+)?(?:average|composite)",
              "median": r"median"}
    for m in re.finditer(r"industry\s+(peer\s+)?(group\s+)?P\s*/\s*E|peer\s+group\s+P\s*/\s*E", text, re.I):
        sec = text[m.start(): m.start() + 1400]
        out = {}
        for k, lab in labels.items():
            mm = re.search(rf"(?<!weighted )\b{lab}\b[^\n\d(-]{{0,40}}(\(?-?[\d,]*\.?\d+\)?)", sec, re.I)
            if mm and not re.search(r"\bRoNW|return\s+on", sec[max(0, mm.start() - 300): mm.start()], re.I):
                out[k] = _num(mm.group(1))
        if out:
            return out
        if re.search(r"no\s+(other\s+)?listed\s+compan|not\s+possible\s+to\s+provide|no\s+listed\s+(industry\s+)?peer",
                     sec[:500], re.I):
            return {"none": True}
    return None

PE_SANE = (3.0, 300.0)       # a peer median P/E outside this range is almost surely a misread


def _peer_check(parsed, industry):
    """Is the table read right? 'verified' if price / EPS = P/E for at least half of the peers,
    or the P/Es match the RHP's own stated peer summary (highest & lowest, or average)."""
    pes = [p["pe"] for p in parsed["peers"] if p.get("pe") and p["pe"] > 0]
    if not pes:
        return {"status": "needs_check", "reason": "no peer P/E could be read"}
    arith = parsed.get("pe_checked", 0)
    with_inputs = sum(1 for p in parsed["peers"] if p.get("pe") and p.get("cmp"))
    stated_ok = None
    if industry and not industry.get("none"):
        hi, lo, avg = industry.get("highest"), industry.get("lowest"), industry.get("average")
        hl = hi is not None and lo is not None and abs(max(pes) - hi) <= 0.01 * hi + 0.05 \
            and abs(min(pes) - lo) <= 0.01 * abs(lo) + 0.05
        av = avg is not None and avg > 0 and abs(statistics.mean(pes) - avg) <= 0.03 * avg
        stated_ok = hl or av
    med = statistics.median(pes)
    info = {"parsed_avg": round(statistics.mean(pes), 2), "parsed_high": max(pes), "parsed_low": min(pes),
            "price_eps_checks": f"{arith}/{with_inputs}" if with_inputs else "no price column",
            "stated": industry if industry and not industry.get("none") else None}
    if not PE_SANE[0] <= med <= PE_SANE[1]:
        return {"status": "needs_check", "reason": f"peer median P/E {med:.1f} is implausible", **info}
    if (with_inputs and arith >= max(1, with_inputs / 2)) or stated_ok:
        how = []
        if with_inputs and arith >= max(1, with_inputs / 2):
            how.append(f"price / EPS = P/E for {arith} of {with_inputs} peers")
        if stated_ok:
            how.append("matches the RHP's stated peer P/E summary")
        return {"status": "verified", "reason": "; ".join(how), **info}
    reason = "P/E could not be cross-checked"
    if stated_ok is False:
        reason = (f"read P/Es (avg {info['parsed_avg']}, {min(pes)}–{max(pes)}) don't match the RHP's stated "
                  f"summary {industry}")
    return {"status": "needs_check", "reason": reason, **info}


def summarize_peers(parsed, issue_price, eps_stated=None, industry=None):
    """Issue P/E (price ÷ the company's latest full-year basic EPS from the RHP's EPS table), peer medians,
    and whether the peer table read is verified. Unverified peer P/Es are reported, never scored."""
    eps = (eps_stated or {}).get("basic")
    eps_src = "RHP EPS table (latest full year, basic)" if eps is not None else None
    comp = (parsed or {}).get("company") or {}
    if eps is None and comp.get("eps") is not None:
        eps, eps_src = comp["eps"], "peer table, company row"
    issue_pe = round(issue_price / eps, 2) if issue_price and eps and eps > 0 else None
    out = {"eps": eps, "eps_source": eps_src, "issue_pe": issue_pe, "loss_making": eps is not None and eps <= 0}
    if not parsed or parsed.get("no_peers"):
        out["check"] = {"status": "no_peers" if parsed else "not_found",
                        "reason": "RHP says there are no comparable listed peers" if parsed
                        else "peer table not found in the RHP"}
        return out
    peers = parsed["peers"]
    pes = [p["pe"] for p in peers if p.get("pe") and p["pe"] > 0]
    lo, hi = config.SAME_SIZE_REVENUE_RANGE
    same = []
    if comp.get("revenue"):
        same = [p for p in peers if p.get("revenue") and p.get("pe") and p["pe"] > 0
                and lo <= p["revenue"] / comp["revenue"] <= hi]
    out.update({"peer_median_pe_all": round(statistics.median(pes), 2) if pes else None,
                "peer_median_pe_same_size": round(statistics.median([p["pe"] for p in same]), 2) if same else None,
                "same_size_peers": [p["name"] for p in same],
                "check": _peer_check(parsed, industry)})
    return out


# ------------------------------------------------------------------ red flags & storage
def red_flags(lit):
    flags = []
    if not lit:
        return flags
    names = {"company": "the company", "directors": "directors", "promoters": "promoters"}
    for who, cells in lit.items():
        crim, tax, reg, sebi = (cells + [None] * 4)[:4]
        if crim:
            flags.append(f"{int(crim)} criminal case(s) against {names[who]}")
        if who == "promoters" and sebi:
            flags.append(f"{int(sebi)} SEBI/stock-exchange disciplinary action(s) against promoters")
        if who in ("promoters", "company") and reg:
            flags.append(f"{int(reg)} statutory/regulatory proceeding(s) against {names[who]}")
    return flags


def analyze_ipo(conn, ipo: dict) -> str:
    sym = ipo["symbol"]
    r = nse.get(URL.format(sym=sym), timeout=240)
    if r.status_code == 404 or not r.content.startswith(b"PK"):
        _save(conn, ipo["ipo_id"], status="not_published", message=f"HTTP {r.status_code}")
        return f"{sym}: RHP not on NSE"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    pdfs = sorted([n for n in z.namelist() if n.lower().endswith(".pdf")], key=lambda n: -z.getinfo(n).file_size)
    if not pdfs:
        _save(conn, ipo["ipo_id"], status="error", message="zip has no PDF")
        return f"{sym}: RHP zip has no PDF"
    data = z.read(pdfs[0])
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    local = DOC_DIR / f"{sym}_RHP.pdf"
    local.write_bytes(data)
    return analyze_pdf(conn, ipo, local)


def analyze_pdf(conn, ipo: dict, local) -> str:
    sym = ipo["symbol"]
    from pypdf import PdfReader
    pages = [(p.extract_text() or "") for p in PdfReader(str(local)).pages]
    text = "\n".join(pages)
    lit = None
    for i, pg in enumerate(pages[:250]):
        if re.search(r"criminal\s+proceedings", pg, re.I):
            lit = parse_litigation(pg + "\n" + (pages[i + 1] if i + 1 < len(pages) else ""))
            if lit:
                break
    price = ipo.get("issue_price") or ipo.get("price_band_high")
    peers, summ = _valuation_from_text(text, ipo)
    flags = red_flags(lit)
    fin = _financials(pages)
    biz = _business(pages)
    offer = _offer(pages, price)
    if peers and peers.get("no_peers"):
        flags.append("No comparable listed peers (valuation cannot be benchmarked)")
    _save(conn, ipo["ipo_id"], status="parsed", local_path=str(local), pages=len(pages),
          litigation=json.dumps(lit) if lit else None, peers=json.dumps(peers) if peers else None,
          eps=summ.get("eps"), issue_pe=summ.get("issue_pe"),
          peer_median_pe_all=summ.get("peer_median_pe_all"),
          peer_median_pe_same_size=summ.get("peer_median_pe_same_size"),
          same_size_peers=json.dumps(summ.get("same_size_peers") or []),
          red_flags=json.dumps(flags), financials=json.dumps(fin) if fin else None,
          business=json.dumps(biz) if biz else None,
          offer=json.dumps(offer) if offer else None, parser_version=PARSER_VERSION,
          message=f"litigation {'found' if lit else 'not found'}, "
                  f"peers {'none listed' if peers and peers.get('no_peers') else (len(peers['peers']) if peers else 'not found')}, "
                  f"financials {'found' if fin else 'not found'}")
    _fill_valuation(conn, ipo["ipo_id"], summ, peers)
    return (f"{sym}: RHP read ({len(pages)} pages); red flags: {flags or 'none'}; "
            f"issue P/E {summ.get('issue_pe')}, peers all {summ.get('peer_median_pe_all')}, "
            f"same-size {summ.get('peer_median_pe_same_size')}")


def _valuation_from_text(text, ipo):
    """Peer table, the company's stated EPS and the stated peer P/E summary -> (peers JSON, summary)."""
    price = ipo.get("issue_price") or ipo.get("price_band_high")
    peers = parse_peers(text, ipo["company_name"])
    summ = summarize_peers(peers, price, stated_eps(text), stated_industry_pe(text))
    if peers is not None:
        peers = {**peers, "check": summ.get("check"), "eps_source": summ.get("eps_source")}
    return peers, summ


def _save_valuation(conn, ipo_id, peers, summ):
    conn.execute("""UPDATE rhp_analysis SET peers=?, eps=?, issue_pe=?, peer_median_pe_all=?,
                    peer_median_pe_same_size=?, same_size_peers=? WHERE ipo_id=?""",
                 (json.dumps(peers) if peers else None, summ.get("eps"), summ.get("issue_pe"),
                  summ.get("peer_median_pe_all"), summ.get("peer_median_pe_same_size"),
                  json.dumps(summ.get("same_size_peers") or []), ipo_id))
    _fill_valuation(conn, ipo_id, summ, peers)


def refresh_valuation(conn, ipo: dict, text: str | None = None) -> str:
    """Re-read only the valuation part (peer table, EPS) of a saved RHP."""
    if text is None:
        r = conn.execute("SELECT local_path FROM rhp_analysis WHERE ipo_id=?", (ipo["ipo_id"],)).fetchone()
        if not r or not r["local_path"] or not Path(r["local_path"]).exists():
            return f"{ipo['symbol']}: no saved RHP"
        from pypdf import PdfReader
        text = "\n".join((pg.extract_text() or "") for pg in PdfReader(r["local_path"]).pages)
    peers, summ = _valuation_from_text(text, ipo)
    _save_valuation(conn, ipo["ipo_id"], peers, summ)
    chk = summ.get("check") or {}
    return (f"{ipo['symbol']}: EPS {summ.get('eps')}, issue P/E {summ.get('issue_pe')}, peer median "
            f"{summ.get('peer_median_pe_same_size') or summ.get('peer_median_pe_all')} ({chk.get('status')})")


def _financials(pages):
    from collectors.financials import parse_financials
    try:
        return parse_financials(pages)
    except Exception:          # never let the financials parser break the RHP step
        return None


def _business(pages):
    from collectors.business import parse_business
    try:
        return parse_business(pages)
    except Exception:          # never let this parser break the RHP step
        return None


def _offer(pages, price):
    from collectors.offer import parse_offer
    try:
        return parse_offer(pages, price)
    except Exception:          # never let this parser break the RHP step
        log.exception("offer parsing failed")
        return None


# Bump when the financials / offer parsers improve: saved RHPs are then read again
# (a few per daily run) by fill_missing_financials. 2 = cash flow + offer structure / objects.
PARSER_VERSION = 2


def fill_missing_financials(conn, limit: int = 3) -> str:
    """Read financials, the business summary and the offer structure from RHP PDFs already on
    disk that were analysed before these features existed or by an older parser version
    ('null' = looked, not found)."""
    from pypdf import PdfReader
    todo = conn.execute("""SELECT r.ipo_id, r.local_path, r.financials, r.business, r.parser_version,
                                  i.symbol, i.issue_price, i.price_band_high
                           FROM rhp_analysis r JOIN ipo i USING(ipo_id)
                           WHERE (r.financials IS NULL OR r.business IS NULL
                                  OR COALESCE(r.parser_version, 1) < ?) AND r.local_path IS NOT NULL
                           ORDER BY i.open_date DESC LIMIT ?""", (PARSER_VERSION, limit)).fetchall()
    done = []
    for t in todo:
        path = Path(t["local_path"])
        if not path.exists():
            conn.execute("UPDATE rhp_analysis SET financials=COALESCE(financials,'null'), "
                         "business=COALESCE(business,'null'), parser_version=? WHERE ipo_id=?",
                         (PARSER_VERSION, t["ipo_id"]))
            continue
        pages = [(pg.extract_text() or "") for pg in PdfReader(str(path)).pages]
        outdated = (t["parser_version"] or 1) < PARSER_VERSION
        fin = _financials(pages) if outdated or t["financials"] is None else json.loads(t["financials"])
        biz = json.loads(t["business"]) if t["business"] is not None else _business(pages)
        offer = _offer(pages, t["issue_price"] or t["price_band_high"])
        conn.execute("UPDATE rhp_analysis SET financials=?, business=?, offer=?, parser_version=? WHERE ipo_id=?",
                     (json.dumps(fin), json.dumps(biz), json.dumps(offer), PARSER_VERSION, t["ipo_id"]))
        done.append(f"{t['symbol']} financials {'ok' if fin else 'not found'}, "
                    f"offer {'ok' if offer else 'not found'}")
    return f"Read from saved RHPs: {'; '.join(done)}" if done else "No saved RHPs need reading"


def _save(conn, ipo_id, **kw):
    kw["retrieved_at"] = now()
    cols = ["ipo_id", *kw]
    conn.execute(f"INSERT OR REPLACE INTO rhp_analysis({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                 [ipo_id, *kw.values()])


def _fill_valuation(conn, ipo_id, summ, peers):
    """Write auto values into valuation unless the user entered valuation manually.
    A peer table that could not be verified is shown, but its P/E is not written (so not scored)."""
    cur = conn.execute("SELECT source FROM valuation WHERE ipo_id=?", (ipo_id,)).fetchone()
    if cur and cur["source"] and not str(cur["source"]).startswith("RHP (auto)"):
        return
    if not summ:
        return
    chk = summ.get("check") or {}
    peer_lines = "\n".join(f"{p['name']}: {p['pe']}" for p in (peers or {}).get("peers", []) if p.get("pe"))
    if chk.get("status") == "verified":
        peer_pe = summ.get("peer_median_pe_same_size") or summ.get("peer_median_pe_all")
        basis = "same-size peers" if summ.get("peer_median_pe_same_size") else "all listed peers"
        note = f"Peer median P/E from {basis} (verified: {chk.get('reason')})"
    else:
        peer_pe, peer_lines = None, None
        note = {"no_peers": "No comparable listed peers in the RHP",
                "not_found": "Peer table not found in the RHP - enter peer P/E manually"}.get(
            chk.get("status"), f"Peer P/E needs checking: {chk.get('reason')} - enter it manually")
    if summ.get("eps") is not None:
        note += f"; EPS {summ['eps']} from {summ.get('eps_source')}"
    conn.execute("""INSERT OR REPLACE INTO valuation(ipo_id, eps, pe_issue, peer_median_pe, peers, source, notes,
                    last_updated) VALUES (?,?,?,?,?,?,?,?)""",
                 (ipo_id, summ.get("eps"), summ.get("issue_pe"), peer_pe, peer_lines,
                  "RHP (auto)", note, now()))


def collect_current(conn) -> list[str]:
    """Daily: analyse RHPs for IPOs open now or opening within 7 days, once each.
    An RHP that wasn't on NSE yet (or failed) is tried again on every run until the issue closes."""
    from datetime import date, timedelta
    today = date.today()
    ipos = [dict(r) for r in conn.execute(
        """SELECT i.* FROM ipo i LEFT JOIN rhp_analysis r ON r.ipo_id = i.ipo_id
           WHERE i.symbol IS NOT NULL AND i.close_date >= ? AND i.open_date <= ?
             AND (r.ipo_id IS NULL OR r.status IN ('not_published', 'error'))""",
        (today.isoformat(), (today + timedelta(days=7)).isoformat()))]
    if not ipos:
        return ["No new RHPs to analyse"]
    out = []
    for ipo in ipos:
        try:
            out.append(analyze_ipo(conn, ipo))
        except Exception as e:
            log.exception("RHP analysis failed for %s", ipo["symbol"])
            out.append(f"{ipo['symbol']}: ERROR RHP analysis: {e}")
    return out
