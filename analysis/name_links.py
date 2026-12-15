"""Link different spellings of the same anchor investor.

Anchor reports (especially scanned ones read by OCR) spell one fund in many ways:
'MUTUL FUND', 'UITY FUND' (equity), 'INNOV ATION', 'MIDCAP' vs 'MID CAP', 'EDELWEISS MF ...'.
Split spellings undercount an investor's record ('proven' anchors) and its watchlist matches.

Two tiers, following the project rule that similar names never count unreviewed:
  auto      only OCR-type damage: spacing / filler words, letter typos inside a word,
            or a few missing letters. Never a changed digit, a changed letter that makes a
            different word (HDFC / IDFC), or an extra ending (SERIES V / SERIES VI, FUND / FUND I).
  suggested other look-alikes (similarity >= SUGGEST_MIN): listed for you to approve or reject.
Links are stored on normalised names (anchor_score.normalize); the disclosed names stay unchanged.
"""
from collections import Counter
from difflib import SequenceMatcher

from database import now

FILLER = {"mf", "nc", "wc", "mc", "and"}   # MF = mutual fund; nc/wc/mc = OCR of A/C; "&" vs nothing
SUGGEST_MIN = 0.90
MAX_NAME_LEN = 120                     # longer 'names' are OCR rows merged with page text
TOKEN_TYPO_MIN = 0.8
MAX_MISSING_CHARS = 2


def _tokens(key: str) -> list[str]:
    return [t for t in key.split() if t not in FILLER]


def compact(key: str) -> str:
    return "".join(_tokens(key))


def _token_typo(a: str, b: str) -> bool:
    """Same words, some with letter typos (ADIIYA / ADITYA, EDELWIESS / EDELWEISS)."""
    ta, tb = _tokens(a), _tokens(b)
    if len(ta) != len(tb):
        return False
    diff = [(x, y) for x, y in zip(ta, tb) if x != y]
    return bool(diff) and all(
        not any(ch.isdigit() for ch in x + y) and SequenceMatcher(None, x, y).ratio() >= TOKEN_TYPO_MIN
        for x, y in diff)


def _missing_letters(a: str, b: str) -> bool:
    """The shorter spelling only lacks up to 2 letters inside words (UITY / EQUITY, CA ITAL /
    CAPITAL). Rejected: any swapped letter (HDFC / IDFC, TAURUS / TRUST), a missing whole word
    (LARGE CAP / LARGE MID CAP, LIC MANUFACTURING / MANUFACTURING), a missing ending
    (SERIES V / SERIES VI), digits."""
    if len(compact(a)) < len(compact(b)):
        a, b = b, a                                   # a = longer spelling
    ca, cb = compact(a), compact(b)
    if len(cb) < 15:
        return False
    starts, ends, pos = set(), set(), 0              # token boundaries inside the compact string
    for t in _tokens(a):
        starts.add(pos)
        pos += len(t)
        ends.add(pos)
    missing = 0
    for op, i1, i2, j1, j2 in SequenceMatcher(None, ca, cb, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if op != "delete" or i2 == len(ca):
            return False
        chunk = ca[i1:i2]
        if any(ch.isdigit() for ch in chunk) or (i1 in starts and i2 in ends):
            return False
        missing += len(chunk)
    return 0 < missing <= MAX_MISSING_CHARS


def same_by_ocr(a: str, b: str) -> bool:
    return a != b and (compact(a) == compact(b) or _token_typo(a, b) or _missing_letters(a, b))


def _key_counts(conn):
    from analysis.anchor_score import normalize
    cnt, display = Counter(), {}
    for (name,) in conn.execute("SELECT disclosed_investor_name FROM anchor_allocation"):
        k = normalize(name)
        if k:
            cnt[k] += 1
            display.setdefault(k, Counter())[name] += 1
    return cnt, {k: c.most_common(1)[0][0] for k, c in display.items()}


def find_links(conn, save: bool = True) -> dict:
    """Save 'auto' links for OCR-type variants (save=False: only report them); return the
    look-alike pairs still waiting for review (never saved here)."""
    cnt, display = _key_counts(conn)
    keys = sorted(k for k in cnt if len(k) <= MAX_NAME_LEN)
    known = {(r[0], r[1]) for r in conn.execute("SELECT variant, canonical FROM anchor_name_link")}
    known |= {(b, a) for a, b in known}
    group = canon_map(conn)
    auto, suggest = [], []
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if abs(len(a) - len(b)) > 12 or (a, b) in known:
                continue
            if a in group and group.get(a) == group.get(b):   # already linked through other spellings
                continue
            sm = SequenceMatcher(None, a, b, autojunk=False)
            if sm.real_quick_ratio() < SUGGEST_MIN or sm.quick_ratio() < SUGGEST_MIN:
                if compact(a) != compact(b):
                    continue
            r = sm.ratio()
            if same_by_ocr(a, b):
                auto.append((a, b, r))
            elif r >= SUGGEST_MIN:
                suggest.append((a, b, r))
    if save:
        ts = now()
        for a, b, r in auto:
            conn.execute("INSERT OR IGNORE INTO anchor_name_link VALUES (?,?,'auto',?,?)",
                         (a, b, round(r, 3), ts))
    suggest.sort(key=lambda t: -t[2])
    return {"auto_new": len(auto),
            "suggestions": [{"name_a": display[a], "name_b": display[b], "key_a": a, "key_b": b,
                             "similarity": round(r, 3), "uses_a": cnt[a], "uses_b": cnt[b]}
                            for a, b, r in suggest]}


def set_link(conn, key_a: str, key_b: str, status: str, similarity=None):
    """Record your decision on a suggested pair: 'approved' or 'rejected'."""
    conn.execute("INSERT OR REPLACE INTO anchor_name_link VALUES (?,?,?,?,?)",
                 (key_a, key_b, status, similarity, now()))


def canon_map(conn) -> dict:
    """Normalised name -> the key of its group (the group's most used spelling)."""
    links = conn.execute("SELECT variant, canonical FROM anchor_name_link "
                         "WHERE status IN ('auto','approved')").fetchall()
    if not links:
        return {}
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in links:
        parent[find(a)] = find(b)
    cnt, _ = _key_counts(conn)
    groups = {}
    for k in list(parent):
        groups.setdefault(find(k), []).append(k)
    out = {}
    for members in groups.values():
        root = max(members, key=lambda k: (cnt.get(k, 0), -len(k), k))
        for m in members:
            out[m] = root
    return out


def groups_frame(conn):
    """Linked groups for display: main spelling, other spellings, allocations."""
    import pandas as pd
    cm = canon_map(conn)
    if not cm:
        return pd.DataFrame()
    cnt, display = _key_counts(conn)
    g = {}
    for k, root in cm.items():
        g.setdefault(root, []).append(k)
    data = [{"main spelling": display.get(root, root),
             "other spellings": " | ".join(display.get(k, k) for k in sorted(ks) if k != root),
             "spellings": len(ks), "allocations": sum(cnt.get(k, 0) for k in ks)}
            for root, ks in g.items()]
    return pd.DataFrame(data).sort_values("allocations", ascending=False)
