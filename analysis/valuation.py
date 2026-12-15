"""Valuation helpers. Missing values are flagged, never guessed."""
import statistics

import config


def pe_from_price(price, eps):
    if price and eps and eps > 0:
        return round(price / eps, 2)
    return None


def peer_median(peer_pes):
    vals = [p for p in peer_pes if p and p > 0]
    return round(statistics.median(vals), 2) if vals else None


def parse_peers(text):
    """Peers as lines 'Name: PE' or 'Name, PE'. Returns list of (name, pe)."""
    out = []
    for line in (text or "").splitlines():
        for sep in (":", ",", "\t"):
            if sep in line:
                name, _, val = line.rpartition(sep)
                try:
                    out.append((name.strip(), float(val.strip())))
                except ValueError:
                    pass
                break
    return out


def valuation_component(val: dict | None, issue_price=None):
    """Return (points or None, note, inputs)."""
    w = config.SCORE_WEIGHTS["valuation"]
    if not val:
        return None, "No valuation data entered (data gap)", {}
    eps = val.get("eps")
    pe = val.get("pe_issue") or pe_from_price(issue_price, eps)
    peer = val.get("peer_median_pe") or peer_median([p for _, p in parse_peers(val.get("peers"))])
    gaps = [n for n, v in (("issue P/E", pe), ("peer median P/E", peer)) if not v]
    inputs = {"pe_issue": pe, "peer_median_pe": peer, "eps": eps}
    if pe and peer:
        ratio = pe / peer
        best, worst = config.VALUATION_PE_RATIO_BEST, config.VALUATION_PE_RATIO_WORST
        frac = max(0.0, min(1.0, (worst - ratio) / (worst - best)))
        pts = w * frac
        note = f"Issue P/E {pe:.1f} vs peer median {peer:.1f} (ratio {ratio:.2f})"
        if eps is not None and eps <= 0:
            pts = min(pts, 3)
            note += "; loss-making (EPS <= 0), capped at 3"
        inputs["pe_ratio_vs_peers"] = round(ratio, 3)
        return round(pts, 2), note, inputs
    if val.get("manual_rating"):
        r = int(val["manual_rating"])
        return round(w * (r - 1) / 4, 2), f"Manual valuation rating {r}/5 (missing: {', '.join(gaps)})", inputs
    if eps is not None and eps <= 0:
        return 0.0, "Loss-making (EPS <= 0); no peer P/E available", inputs
    return None, f"Insufficient valuation data (missing: {', '.join(gaps)})", inputs
