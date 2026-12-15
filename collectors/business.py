"""Short 'what the company does' text from the RHP's "Our Business" chapter.

Takes the opening sentences of the chapter's overview, as written in the RHP
(company's own description - not verified, not a recommendation).
"""
import re

_HEAD = re.compile(r"(?m)^\s*OUR BUSINESS\s*$")
_START = re.compile(r"\b(We are (?:a|an|one|the|engaged|primarily|India)|We (?:operate|manufacture|provide|offer)\b|"
                    r"Our Company is (?:a|an|one|engaged))")
_SKIP = re.compile(r"(?i)(^No\. |Product Image|➢|S\. ?No\.|set forth below|table below|illustrated below|as follows:|^\*|\*Information|see “|see \"|on page \d|forward-looking|F&S Report\)$|\(Source:|incorporated|certificate of "
                   r"incorporation|special resolution|converted into a public)")


def parse_business(pages, max_sentences=6, max_chars=1100):
    """Return {"text", "page"} or None."""
    start = next((i for i, pg in enumerate(pages) if i > 30 and _HEAD.search(pg)), None)
    if start is None:
        return None
    text = re.sub(r"\s+", " ", " ".join(pages[start:start + 5]))
    text = re.sub(r"\bPage \| \d+\b|\s\d{2,3}\s(?=[A-Z])", " ", text)
    m = _START.search(text)
    if not m:
        return None
    body = text[m.start():m.start() + 6000]
    sents = re.split(r"(?<=[a-z0-9\)”%])\.\s+(?=[A-Z“•(])", body)
    out, size = [], 0
    for s in sents:
        s = s.strip(" •").strip()
        if not s or len(s) < 40 or _SKIP.search(s) or "₹" in s or s.count("%") > 3:
            continue
        if len(s) > 450:
            s = s[:450].rsplit(" ", 1)[0] + "…"
        out.append(s.rstrip(".") + ".")
        size += len(s)
        if len(out) >= max_sentences or size >= max_chars:
            break
    return {"text": " ".join(out), "page": start + 1} if out else None
