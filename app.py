"""IPO Intelligence dashboard.   Run:  streamlit run app.py"""
import html
import json
import sqlite3
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


@st.cache_resource
def _loaded_mtimes() -> dict:
    """Module name -> file modification time when this dashboard last (re)loaded it."""
    return {}


def _reload_changed_project_modules():
    """Streamlit keeps imported modules in memory for as long as the dashboard runs. Without
    this, edits to config.py or the scoring code only apply after a restart, and buttons such as
    'Run monitor now' keep scoring with the old model. Reload this project's modules when one of
    their files changed (and once after the dashboard code itself was updated)."""
    import importlib
    import sys
    base = Path(__file__).resolve().parent
    mods = []
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if not f:
            continue
        p = Path(f).resolve()
        if base not in p.parents or ".venv" in p.parts or p.name == "app.py" or not p.exists():
            continue      # not ours, or its file was deleted (e.g. the old gmp_collector.py)
        mods.append((name, mod, p))
    loaded = _loaded_mtimes()
    now_mt = {}
    for name, _mod, p in mods:
        try:
            now_mt[name] = p.stat().st_mtime
        except OSError:
            continue
    # a module we never reloaded ourselves may be older than its file, so reload it once too
    if not any(loaded.get(n) != m for n, m in now_mt.items()):
        return
    rank = lambda n: (0 if n == "config" else 1 if n == "database" else 2 if n.startswith("collectors")
                      else 3 if n.startswith("analysis") else 4, n)
    for _round in range(2):      # twice, so "from x import y" picks up the reloaded y
        for name, mod, _p in sorted(mods, key=lambda t: rank(t[0])):
            try:
                importlib.reload(mod)
            except Exception:    # one broken module must not take the whole dashboard down
                pass
    loaded.update(now_mt)        # only after the reload actually happened


_reload_changed_project_modules()

import config
from analysis.anchor_score import anchor_book_summary, investor_history, investor_metrics, rematch_all
from analysis.backtest import backtest_frame, band_summary
from analysis.ipo_score import save_score, score_ipo
from collectors.anchor_collector import parse_anchor_text, pdf_to_text, save_allocations
from database import add_alert, get_aliases, get_conn, init_db, now, rows, upsert_ipo

st.set_page_config(page_title="IPO Intelligence", page_icon="📈", layout="wide")


@st.cache_resource(show_spinner=False)
def _init_db_once():
    """Create/upgrade tables once per dashboard start, not on every click (only success is cached)."""
    init_db(timeout=2)
    return True


try:
    _init_db_once()
except sqlite3.OperationalError as _e:   # daily monitor writing right now: tables already exist, carry on
    if "locked" not in str(_e):
        raise

# ---- light, colourful look --------------------------------------------------
PASTELS = ["#8EC5FC", "#F9A8D4", "#A7F3D0", "#FDE68A", "#C4B5FD", "#FDBA74", "#99F6E4", "#FCA5A5"]
BAND_COLORS = {
    "Strong demand": "#D1FAE5",                # model v5
    "Good demand": "#DBEAFE",
    "Modest demand": "#FEF3C7",
    "Weak demand": "#FFEDD5",
    "Red flag – check first": "#FFE4E6",
    "Waiting for bidding data": "#F3F4F6",
    "Strong screening candidate": "#D1FAE5",   # model v4 (older snapshots)
    "Watch closely": "#DBEAFE",                # sky
    "Higher risk / weak signal": "#FEF3C7",    # butter
    "Avoid candidate": "#FFE4E6",              # blush
    "Insufficient data": "#F3F4F6",            # mist
    "Bidding open – provisional": "#EDE9FE",   # lavender
}
px.defaults.template = "plotly_white"
px.defaults.color_discrete_sequence = PASTELS
st.markdown("""
<style>
[data-testid="stSidebar"] { background: linear-gradient(180deg, #E0EAFF 0%, #FCE7F3 55%, #E6FFFA 100%); }
h1 { background: linear-gradient(90deg, #6D8DF0, #E879B9 60%, #34C3A0);
     -webkit-background-clip: text; background-clip: text; color: transparent !important; }
h2, h3 { color: #5B6FB8 !important; }
[data-testid="stMetric"] { border-radius: 14px; padding: 12px 16px; border: 1px solid #E5E9F5; }
/* long values (e.g. "₹2,830 cr") shrink and wrap instead of being cut off */
[data-testid="stMetricValue"] { font-size: clamp(1.05rem, 1.45vw, 1.75rem); }
[data-testid="stMetricValue"] > div, [data-testid="stMetricValue"] * {
    overflow: visible !important; text-overflow: clip !important; white-space: normal !important;
    overflow-wrap: anywhere; line-height: 1.25; }
div[data-testid="stHorizontalBlock"] > div:nth-child(6n+1) [data-testid="stMetric"] { background: #EAF2FF; }
div[data-testid="stHorizontalBlock"] > div:nth-child(6n+2) [data-testid="stMetric"] { background: #FDEBF5; }
div[data-testid="stHorizontalBlock"] > div:nth-child(6n+3) [data-testid="stMetric"] { background: #E7FAF3; }
div[data-testid="stHorizontalBlock"] > div:nth-child(6n+4) [data-testid="stMetric"] { background: #FFF8E1; }
div[data-testid="stHorizontalBlock"] > div:nth-child(6n+5) [data-testid="stMetric"] { background: #F1ECFF; }
div[data-testid="stHorizontalBlock"] > div:nth-child(6n+6) [data-testid="stMetric"] { background: #FFF0E5; }
.stButton > button { border-radius: 999px; border: 1px solid #C7D4FA; background: #F3F6FF; color: #4256A8; }
.stButton > button:hover { background: #E3EAFF; border-color: #9DB2F7; color: #34479A; }
.stTabs [data-baseweb="tab"] { background: #F3F6FF; border-radius: 10px 10px 0 0; margin-right: 4px; padding: 6px 14px; }
.stTabs [aria-selected="true"] { background: #E0E8FF; }
</style>
""", unsafe_allow_html=True)


def render_ipo_history(h: pd.DataFrame, who: str):
    """IPOs an investor anchored, one row per IPO, with listing gains."""
    if h.empty:
        st.info(f"No confirmed anchor participations recorded for {who} yet.")
        return
    g = (h.groupby("ipo_id", as_index=False)
          .agg(company_name=("company_name", "first"), symbol=("symbol", "first"),
               listing_date=("listing_date", "first"), issue_price=("issue_price", "first"),
               listing_price=("listing_price", "first"),
               listing_gain=("listing_day_return_percent", "first"),
               close_gain=("close_day1_return_percent", "first"),
               latest_gain=("latest_return_percent", "first"),
               amount=("allocation_amount", lambda s: s.sum(min_count=1)),
               pct=("allocation_percent", lambda s: s.sum(min_count=1)),
               names=("disclosed_investor_name", lambda s: "; ".join(dict.fromkeys(s)))))
    g = g.sort_values("listing_date", ascending=False, na_position="first")
    r = g["listing_gain"].dropna()
    st.markdown(f"#### {who}: {len(g)} IPO(s) anchored")
    c = st.columns(6)
    c[0].metric("IPOs anchored", len(g))
    c[1].metric("Listed positive", int((r > 0).sum()))
    c[2].metric("Listed negative", int((r < 0).sum()))
    c[3].metric("Hit rate", f"{100 * (r > 0).mean():.0f}%" if len(r) else "–")
    c[4].metric("Avg listing gain", f"{r.mean():+.1f}%" if len(r) else "–")
    c[5].metric("Median listing gain", f"{r.median():+.1f}%" if len(r) else "–")
    if len(r):
        best, worst = g.loc[g["listing_gain"].idxmax()], g.loc[g["listing_gain"].idxmin()]
        st.caption(f"Best: {best['company_name']} {best['listing_gain']:+.1f}% · "
                   f"Worst: {worst['company_name']} {worst['listing_gain']:+.1f}% · "
                   f"Not listed yet / no price: {int(g['listing_gain'].isna().sum())}")
    show = pd.DataFrame({
        "IPO": g["company_name"], "Symbol": g["symbol"], "Listing date": g["listing_date"],
        "Issue ₹": g["issue_price"], "Listing open ₹": g["listing_price"],
        "Listing gain %": g["listing_gain"].round(2), "Day-1 close %": g["close_gain"].round(2),
        "Latest %": g["latest_gain"].round(2),
        "Anchor amount ₹ cr": (g["amount"] / 1e7).round(2), "% of anchor book": g["pct"].round(2),
        "Name as disclosed": g["names"].str.slice(0, 120)})

    def tint(v):
        if pd.isna(v):
            return ""
        return "background-color: #D1FAE5" if v > 0 else ("background-color: #FFE4E6" if v < 0 else "")
    st.dataframe(show.style.map(tint, subset=["Listing gain %", "Day-1 close %", "Latest %"])
                 .format(precision=2, na_rep="–"), hide_index=True, width="stretch")
    ch = g.dropna(subset=["listing_gain"]).sort_values("listing_date")
    if not ch.empty:
        ch["result"] = ch["listing_gain"].map(lambda v: "gain" if v > 0 else "loss")
        fig = px.bar(ch, x="company_name", y="listing_gain", color="result",
                     color_discrete_map={"gain": "#86EFAC", "loss": "#FDA4AF"},
                     labels={"company_name": "", "listing_gain": "Listing-day gain %"},
                     hover_data={"listing_date": True, "symbol": True, "result": False},
                     title="Listing-day gain by IPO (oldest → newest)")
        fig.add_hline(y=0, line_color="#CBD5E1")
        fig.update_layout(showlegend=False, height=340, margin=dict(l=0, r=0, t=40, b=0))
        st.plotly_chart(fig, width="stretch")
    st.caption("Listing gain = listing-day open vs issue price. Day-1 close and latest price are shown separately. "
               "Past participation is a signal only, and small samples can mislead.")


def band_style(df, col="band"):
    """Colour the band column with soft pastel backgrounds."""
    if df.empty or col not in df.columns:
        return df
    return df.style.map(lambda v: f"background-color: {BAND_COLORS.get(v, '')}; color: #374151"
                        if v in BAND_COLORS else "", subset=[col])


def q(sql, params=()):
    with get_conn() as conn:
        return pd.DataFrame(rows(conn, sql, params))


@st.cache_data(show_spinner="Comparing anchor names…")
def _pending_name_links(sig) -> list[dict]:
    """Look-alike anchor names awaiting review. Recomputed only when allocations or links change."""
    from analysis.name_links import find_links
    with get_conn() as conn:
        return find_links(conn, save=False)["suggestions"]


def ipo_options():
    df = q("SELECT ipo_id, company_name, symbol, open_date FROM ipo ORDER BY COALESCE(open_date,'') DESC")
    return {f"{r.company_name} ({r.symbol or 'no symbol'}) - {r.open_date or 'date?'}": r.ipo_id
            for r in df.itertuples()} if not df.empty else {}


def num(v):
    return None if v in (None, "", 0) else v


st.sidebar.title("📈 IPO Intelligence")
page = st.sidebar.radio("Page", ["IPOs", "Anchor investors", "Data entry", "Backtest", "Monitor & logs"])
st.sidebar.caption(config.DISCLAIMER)

def nse_page(sym: str) -> str:
    return f"https://www.nseindia.com/market-data/issue-information?symbol={sym}&series=EQ&type=Active"


def render_anchor_name(disclosed_name: str, investor_id=None, watch_name=None):
    """Same view as Anchor investors > Discover: every IPO where this anchor name
    (normalised) appeared, with listing gains. Watchlist investors use their reviewed
    aliases too, so all their fund/scheme names are included."""
    from analysis.anchor_score import normalize
    if investor_id is not None and watch_name:
        with get_conn() as conn:
            h = pd.DataFrame(investor_history(conn, int(investor_id)))
        render_ipo_history(h, f"⭐ {watch_name}")
        return
    key = normalize(disclosed_name)
    h = q("""SELECT i.ipo_id, i.company_name, i.symbol, a.disclosed_investor_name,
                    a.allocation_amount, a.allocation_percent,
                    l.listing_date, l.issue_price, l.listing_price, l.listing_day_return_percent,
                    l.close_day1_return_percent, l.latest_return_percent
             FROM anchor_allocation a JOIN ipo i ON i.ipo_id = a.ipo_id
             LEFT JOIN listing_result l ON l.ipo_id = i.ipo_id""")
    h = h[h["disclosed_investor_name"].map(normalize) == key]
    render_ipo_history(h, disclosed_name)


def render_financials(rhp, ipo):
    """Company financials for the last 3 fiscal years (+ latest part-year) from the RHP."""
    from collectors.financials import LABELS
    fin = None
    if rhp and rhp.get("financials"):
        try:
            fin = json.loads(rhp["financials"])
        except ValueError:
            fin = None
    if not fin:
        why = ("the prospectus hasn't been downloaded yet (it is read when the IPO opens within 7 days)"
               if not rhp else "the financial tables could not be read automatically from this prospectus"
               if rhp.get("financials") else "it will be read on the next daily run")
        st.info(f"No financials yet: {why}.")
        if ipo.get("symbol"):
            st.markdown(f"[Open the RHP (prospectus)](https://nsearchives.nseindia.com/content/ipo/RHP_{ipo['symbol']}.zip)"
                        " — see *Summary of financial information* / *Restated financial information*.")
        return
    per, m = fin["periods"], fin["metrics"]
    n_fy = 3
    fy_idx = list(range(len(per) - n_fy, len(per)))
    latest = fy_idx[0]

    def val(k, i):
        v = m.get(k, {}).get("values") or []
        return v[i] if i < len(v) else None

    def fmt_cr(x):
        return "–" if x is None else f"₹{x:,.0f} cr" if abs(x) >= 100 else f"₹{x:,.1f} cr"

    def delta(k):
        a, b = val(k, latest), val(k, latest + 1)
        if a is None or b is None or b <= 0:
            return None
        return f"{100 * (a / b - 1):+.0f}% vs {per[latest + 1]}"

    st.markdown(f"#### Last 3 fiscal years — latest full year **{per[latest]}**")
    c = st.columns(6)
    c[0].metric(f"Revenue {per[latest]}", fmt_cr(val("revenue", latest)), delta("revenue"))
    c[1].metric(f"Profit (PAT) {per[latest]}", fmt_cr(val("pat", latest)), delta("pat"))
    pm = val("pat_margin", latest)
    c[2].metric("PAT margin", f"{pm:.1f}%" if pm is not None else "–")
    c[3].metric("Revenue growth / yr", f"{fin['revenue_cagr_2y']:+.1f}%" if fin.get("revenue_cagr_2y") is not None else "–",
                help=f"Compound annual growth {per[-1]} → {per[latest]}")
    ro = val("ronw", latest)
    c[4].metric("Return on net worth", f"{ro:.1f}%" if ro is not None else "–")
    de = val("debt_equity", latest)
    c[5].metric("Debt / equity", f"{de:.2f}x" if de is not None else "–")

    # cash flow: does the profit actually arrive as cash?
    c = st.columns(6)
    cfo = val("cfo", latest)
    c[0].metric(f"Cash from operations {per[latest]}", fmt_cr(cfo), delta("cfo"),
                help="Net cash generated from operating activities (restated cash flow statement).")
    conv = fin.get("cash_conversion_3y")
    c[1].metric("Cash conversion (3 yrs)", f"{conv:.0f}%" if conv is not None else "–",
                help="Operating cash flow ÷ profit after tax, summed over the last 3 fiscal years. "
                     "Around 80–100%+ is healthy: profits arrive as cash. Well below 50% means profit is "
                     "tied up in receivables or inventory, or comes from non-cash items.")
    if fin.get("lender"):
        c[2].caption("🏦 Lender (bank / NBFC): loans given out count as operating cash flow, so negative "
                     "cash from operations is normal while the loan book grows. Cash checks are skipped.")
    elif "cfo" not in m:
        c[2].caption("Cash flow statement not found in the prospectus text.")

    flags = fin.get("flags") or []
    if flags:
        st.markdown("<div style='background:#FFF8DB;border:1px solid #FDE68A;border-radius:12px;padding:10px 16px;"
                    "margin:6px 0;color:#374151'><b>⚠ Things to check</b><br>" + "<br>".join(f"• {f}" for f in flags)
                    + "</div>", unsafe_allow_html=True)
    else:
        st.success("No warning signs in the 3-year numbers (profit, growth, debt).")

    # chart: revenue and profit for the 3 full fiscal years (one axis, same unit)
    rows = []
    for i in reversed(fy_idx):
        for k, name in (("revenue", "Revenue"), ("pat", "Profit after tax"), ("cfo", "Cash from operations")):
            if val(k, i) is not None:
                rows.append({"Year": per[i], "Measure": name, "₹ crore": val(k, i)})
    if rows:
        cd = pd.DataFrame(rows)
        fig = px.bar(cd, x="Year", y="₹ crore", color="Measure", barmode="group",
                     color_discrete_map={"Revenue": "#257de0", "Profit after tax": "#f47230",
                                         "Cash from operations": "#2fa36b"},
                     title="Revenue, profit and operating cash flow, full fiscal years (₹ crore)")
        fig.update_traces(marker_cornerradius=4, hovertemplate="%{x}<br>%{fullData.name}: ₹%{y:,.1f} cr<extra></extra>")
        fig.update_layout(height=320, bargap=0.35, bargroupgap=0.06, margin=dict(l=0, r=0, t=50, b=0),
                          legend=dict(orientation="h", y=1.02, x=0, title=None),
                          plot_bgcolor="#FFFFFF", paper_bgcolor="rgba(0,0,0,0)",
                          yaxis=dict(gridcolor="#EEF1F6", zerolinecolor="#C9D1DE", title=None),
                          xaxis=dict(title=None))
        st.plotly_chart(fig, width="stretch")

    # full table
    order = ["revenue", "total_income", "ebitda", "ebitda_margin", "pat", "pat_margin", "eps", "cfo",
             "net_worth", "borrowings", "net_debt", "debt_equity", "ronw", "roce"]
    table = []
    for k in order:
        if k not in m:
            continue
        d = m[k]
        row = {"Item": LABELS[k]}
        for i, pname in enumerate(per):
            v = d["values"][i] if i < len(d["values"]) else None
            if v is None:
                row[pname] = "–"
            elif k.endswith("margin") or k in ("ronw", "roce"):
                row[pname] = f"{v:.2f}%"
            elif k in ("eps",):
                row[pname] = f"₹{v:,.2f}"
            elif k == "debt_equity":
                row[pname] = f"{v:.2f}x"
            else:
                row[pname] = f"{v:,.2f}"
        row["Source"] = (f"RHP p.{d['page']}" if d.get("page") else "calculated")
        table.append(row)
    st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
    part = [p for p in per if not p.startswith("FY")]
    st.caption(
        "Amounts in ₹ crore (converted from the ₹ lakh / ₹ million used in the prospectus). "
        + (f"**{', '.join(part)}** is a part-year, so don't compare it directly with full years. " if part else "")
        + "Read automatically from the RHP's restated financials and KPI tables — check important numbers "
          "against the RHP page shown in *Source*. 'calculated' = derived from the other rows.")


@st.cache_data(show_spinner=False)
def _similar_test(sig):
    """Leave-one-out test of the similar-IPO estimate (recomputed when listings change)."""
    from analysis.similar_ipos import leave_one_out
    with get_conn() as conn:
        lo = leave_one_out(conn)
    if lo.empty:
        return None
    inside = ((lo.actual >= lo.estimate_low) & (lo.actual <= lo.estimate_high)).mean() * 100
    return {"n": len(lo), "corr": lo[["estimate_median", "actual"]].corr(method="spearman").iloc[0, 1],
            "inside": inside, "frame": lo}


@st.cache_data(show_spinner=False)
def _expected_test(sig):
    """Time-ordered test of the expected-listing-gain estimate (recomputed when listings change)."""
    from analysis.expected_gain import leave_one_out, test_summary
    with get_conn() as conn:
        lo = leave_one_out(conn)
    return (test_summary(lo) | {"frame": lo}) if not lo.empty else None


def _expected_for(ipo):
    """Estimate for this IPO, plus its actual listing gain if listed (then estimated as at its close)."""
    from analysis.expected_gain import expected_gain
    with get_conn() as conn:
        act = conn.execute("SELECT listing_day_return_percent FROM listing_result WHERE ipo_id=?",
                           (ipo["ipo_id"],)).fetchone()
        as_of = f"{ipo['close_date']}T23:59" if act and ipo.get("close_date") else None
        return expected_gain(conn, ipo, as_of=as_of), (act[0] if act else None)


def _in10(p):
    if p >= 0.95:
        return "more than 9 in 10"
    if p < 0.05:
        return "less than 1 in 10"
    return f"about {round(p * 10)} in 10"


def render_expected_banner(ipo):
    from analysis.expected_gain import odds_words
    e, actual = _expected_for(ipo)
    if not e:
        return
    col = "#DCFCE7" if e["estimate"] >= 10 else ("#FEF9C3" if e["estimate"] >= 0 else "#FFE4E6")
    when = ("final subscription" if e["final"]
            else "partial figures so far, read as “if it closed now”")
    act = ""
    if actual is not None:
        inside = e["low"] <= actual <= e["high"]
        act = (f" &nbsp;·&nbsp; <b>Actual: {actual:+.1f}%</b> "
               f"({'inside' if inside else 'outside'} the range)")
    st.markdown(
        f"<div style='background:{col};border-radius:12px;padding:10px 16px;margin:6px 0;color:#374151'>"
        f"🎯 <b>Expected listing gain: {e['estimate']:+.0f}%</b> &nbsp;·&nbsp; likely range "
        f"{e['low']:+.0f}% to {e['high']:+.0f}% &nbsp;·&nbsp; chance of listing in profit: "
        f"<b>{odds_words(e['p_profit'])}</b> ({_in10(e['p_profit'])}){act}<br>"
        f"<span style='color:#6B7280;font-size:0.85em'>From {when}; {e['method']}, "
        f"learned from {e['n_train']} listed IPOs. About 2 in 3 past IPOs listed inside the range. "
        f"Not in it: market mood on listing day, valuation, news. Details in the <i>Similar past IPOs</i> tab."
        f"</span></div>", unsafe_allow_html=True)


def _listing_sig():
    return tuple(q("SELECT COUNT(*) AS n, MAX(listing_date) AS d FROM listing_result").iloc[0])


def render_similar(ipo):
    from analysis.similar_ipos import similar_ipos, K
    with get_conn() as conn:
        res = similar_ipos(conn, ipo)
    if not res:
        st.info("No subscription figures yet — similar IPOs are found from the subscription pattern "
                "(QIB, big HNI, retail) and issue size.")
        return
    s, t = res["summary"], res["this"]
    fmt = lambda v: f"{v:.2f}×" if v is not None else "–"
    e, actual = _expected_for(ipo)
    if e:
        st.markdown("##### 🎯 Expected listing gain")
        c = st.columns(4)
        c[0].metric("Estimate", f"{e['estimate']:+.1f}%",
                    help="Average of the formula and the similar IPOs' median.")
        c[1].metric("Likely range", f"{e['low']:+.0f}% to {e['high']:+.0f}%",
                    help="About 2 in 3 past IPOs listed inside the range.")
        c[2].metric("Chance of profit", f"{e['p_profit'] * 100:.0f}%")
        c[3].metric("Actual" if actual is not None else "Formula / similar median",
                    f"{actual:+.1f}%" if actual is not None else
                    f"{e['formula']:+.0f}% / {e['similar_median']:+.0f}%" if e["formula"] is not None
                    and e["similar_median"] is not None else "–")
        et = _expected_test(_listing_sig())
        st.caption(
            "How it's made: (1) a formula fitted on past IPOs: listing gain from QIB, big HNI and retail "
            "subscription and issue size; (2) the median gain of the similar IPOs below. The estimate is their "
            "average. Only IPOs that listed before are used."
            + (f" Tested in time order on {et['n']} past IPOs: right about gain or loss {et['direction'] * 100:.0f}% of "
               f"the time, typical miss ±{et['mae']:.0f} points (guessing the average: ±{et['mae_naive']:.0f}), "
               f"{et['in_range'] * 100:.0f}% listed inside the range." if et else ""))
        st.markdown("##### 🔍 Similar past IPOs")
    st.write(f"**This IPO** ({'final figures' if res['final'] else 'figures as of ' + res['as_of'][:16].replace('T', ' ')}): "
             f"QIB {fmt(t['qib'])} · big HNI {fmt(t['bhni'])} · retail {fmt(t['retail'])} · total {fmt(t['total'])}"
             + (f" · issue ₹{t['size']:,.0f} cr" if t.get("size") else ""))
    if not res["final"]:
        st.warning("Bidding is still open, so these figures are partial (big investors bid mostly on the last day). "
                   "Past IPOs are compared on their *final* figures: read this as “if it closed at today's figures”.")
    c = st.columns(4)
    c[0].metric("Listed in profit", f"{s['in_profit']} of {s['n']}")
    c[1].metric("Median listing gain", f"{s['median']:+.1f}%")
    c[2].metric("Range", f"{s['low']:+.0f}% to {s['high']:+.0f}%")
    c[3].metric("Match quality", s["match"], help="How close the pattern is on average: close ≈ each figure "
                "within about 2× of this IPO's; rough = up to about 4×; weak = treat with care.")
    nb = res["neighbours"].copy()
    nb["similarity"] = (100 * (1 - nb["distance"].clip(upper=1))).round(0).astype(int).astype(str) + "%"
    show = nb[["company_name", "close_date", "issue_size_cr", "qib", "bhni", "retail", "total", "ret", "similarity"]]
    show = show.rename(columns={"company_name": "IPO", "close_date": "closed", "issue_size_cr": "size ₹ cr",
                                "qib": "QIB ×", "bhni": "big HNI ×", "retail": "retail ×", "total": "total ×",
                                "ret": "listing gain %"})
    st.dataframe(show.round(2), hide_index=True, width="stretch")
    fig = px.bar(nb.sort_values("ret"), x="ret", y="company_name", orientation="h",
                 labels={"ret": "Listing-day gain %", "company_name": ""},
                 color=nb.sort_values("ret")["ret"] > 0, color_discrete_map={True: "#34D399", False: "#F9A8D4"})
    fig.update_layout(showlegend=False, height=60 + 32 * len(nb))
    st.plotly_chart(fig, width="stretch")
    test = _similar_test(_listing_sig())
    cap = (f"The {K} listed IPOs with the closest QIB / big-HNI / retail subscription and issue size (log scale). "
           "A reference from history, not a prediction; market mood on listing day can change the result.")
    if test:
        cap += (f" Tested on {test['n']} past IPOs (each using only IPOs listed before it): the median of similar "
                f"IPOs ranks actual listing gains with correlation {test['corr']:+.2f}, and {test['inside']:.0f}% "
                f"listed inside the similar IPOs' range.")
    st.caption(cap)


def render_closing_trend(ipo):
    """Last bidding day: how fast demand is building (hourly snapshots). Indicator, not in the score."""
    from analysis.closing_trend import closing_trend
    with get_conn() as conn:
        tr = closing_trend(conn, ipo)
    st.markdown(f"#### Closing-day trend ({ipo['close_date']})")
    if not tr:
        st.caption("Shown on the last bidding day, from the hourly subscription updates "
                   "(weekdays 10:50 AM – 3:50 PM, just after NSE's refreshes). No figures for the close date yet.")
        return
    st.write(tr["summary"])
    c = st.columns(4)
    for i, (k, v) in enumerate(tr["cats"].items()):
        prev = f"{v['prev_close']:.2f}×" if v["prev_close"] is not None else "–"
        now_ = f"{v['now']:.2f}×" if v["now"] is not None else "–"
        delta = (f"{v['jump_today']:.1f}× jump on last day" if v["jump_today"] else None)
        c[i].metric(f"{k} (prev. day {prev})", now_, delta, delta_color="off" if not delta else "normal",
                    help=None if v["per_hour_recent"] is None else
                    f"Latest pace: {v['per_hour_recent']:+.2f}× per hour")
    pts = tr["points"].melt(id_vars=["timestamp"], value_vars=["QIB", "Big HNI", "Retail", "Total"],
                            var_name="category", value_name="times").dropna()
    pts["times"] = pts["times"].astype(float)
    if pts["timestamp"].nunique() > 1:
        st.plotly_chart(px.line(pts, x="timestamp", y="times", color="category", markers=True,
                                title="Previous day's close → today, hour by hour"), width="stretch")
    st.caption("Indicator only, not part of the score: a steep QIB / big-HNI rise in the afternoon usually means "
               "institutions are still coming in and the final figure will be much higher than now. "
               "Not yet backtested — Backtest → Decision time records it for each IPO.")


def render_offer(rhp, ipo):
    """Fresh issue vs offer for sale, and what the company will do with the fresh money (RHP)."""
    offer = None
    if rhp and rhp.get("offer"):
        try:
            offer = json.loads(rhp["offer"])
        except ValueError:
            offer = None
    if not offer:
        why = ("the prospectus hasn't been downloaded yet (it is read when the IPO opens within 7 days)"
               if not rhp else "it will be read on the next daily run (a few saved prospectuses per run)"
               if (rhp.get("parser_version") or 1) < 2 else "it could not be read automatically from this prospectus")
        st.info(f"No offer details yet: {why}.")
        if ipo.get("symbol"):
            st.markdown(f"[Open the RHP (prospectus)](https://nsearchives.nseindia.com/content/ipo/RHP_{ipo['symbol']}.zip)"
                        " — see the cover page (*Details of the Offer*) and the *Objects of the Offer* chapter.")
        return
    s = offer.get("structure") or {}

    def fmt_cr(x):
        return "–" if x is None else f"₹{x:,.0f} cr" if abs(x) >= 100 else f"₹{x:,.1f} cr"

    st.markdown("#### Who gets the money?")
    c = st.columns(4)
    c[0].metric("Fresh issue → company", fmt_cr(s.get("fresh_cr")),
                help="New shares. This money goes to the company. " + (s.get("fresh_basis") or ""))
    c[1].metric("Offer for sale → sellers", fmt_cr(s.get("ofs_cr")),
                help="Existing shareholders (promoters, PE/VC funds) sell their shares. The company gets "
                     "nothing from this part. " + (s.get("ofs_basis") or ""))
    pct = s.get("ofs_pct")
    c[2].metric("OFS share of the issue", f"{pct:.0f}%" if pct is not None else "–")
    c[3].metric("Total (estimate)", fmt_cr(s.get("total_cr")))
    if pct is not None:
        fig = go.Figure()
        fig.add_bar(y=[""], x=[100 - pct], orientation="h", name="Fresh issue (to the company)",
                    marker_color="#2fa36b", hovertemplate="Fresh issue: %{x:.0f}%<extra></extra>")
        fig.add_bar(y=[""], x=[pct], orientation="h", name="Offer for sale (to sellers)",
                    marker_color="#f47230", hovertemplate="Offer for sale: %{x:.0f}%<extra></extra>")
        fig.update_layout(barmode="stack", height=110, margin=dict(l=0, r=0, t=10, b=0),
                          xaxis=dict(range=[0, 100], ticksuffix="%", showgrid=False),
                          legend=dict(orientation="h", y=-0.6, x=0), plot_bgcolor="#FFFFFF")
        st.plotly_chart(fig, width="stretch")
    est = [n for n, b in (("fresh issue", s.get("fresh_basis")), ("offer for sale", s.get("ofs_basis")))
           if b and "price band" in b]
    if est:
        st.caption(f"The RHP gives only the number of shares for the {' and '.join(est)}, so the amount is "
                   f"estimated at ₹{s.get('price_used')} per share (upper price band / issue price).")

    flags = offer.get("flags") or []
    if flags:
        st.markdown("<div style='background:#FFF8DB;border:1px solid #FDE68A;border-radius:12px;padding:10px 16px;"
                    "margin:6px 0;color:#374151'><b>⚠ Things to check</b><br>" + "<br>".join(f"• {f}" for f in flags)
                    + "</div>", unsafe_allow_html=True)

    st.markdown("#### What the company will do with the fresh money (Objects of the Issue)")
    ob = offer.get("objects")
    if s.get("fresh_cr") == 0:
        st.write("Nothing: there is no fresh issue, so the company itself raises no money in this IPO.")
        return
    if not ob:
        st.info("The *Objects of the Issue* table could not be read automatically — see the RHP.")
        return
    tbl = pd.DataFrame([{"Use": r["object"], "Type": r["category"],
                         "₹ crore": "not fixed yet" if r["amount_cr"] is None else f"{r['amount_cr']:,.1f}",
                         "% of fresh issue": (f"{100 * r['amount_cr'] / s['fresh_cr']:.0f}%"
                                              if r["amount_cr"] and s.get("fresh_cr") else "–"),
                         "Source": f"RHP p.{r['page']}"} for r in ob["rows"]])
    st.dataframe(tbl, hide_index=True, width="stretch")
    split = ob.get("split_pct_of_fresh") or {}
    if split:
        sd = pd.DataFrame([{"Type": k, "%": v} for k, v in sorted(split.items(), key=lambda kv: -kv[1])])
        fig = px.bar(sd, x="%", y="Type", orientation="h", color="Type", text="%",
                     title="Share of the fresh issue by use (named amounts)")
        fig.update_traces(texttemplate="%{x:.0f}%", hovertemplate="%{y}: %{x:.0f}%<extra></extra>")
        fig.update_layout(showlegend=False, height=60 + 42 * len(sd), margin=dict(l=0, r=0, t=40, b=0),
                          xaxis=dict(ticksuffix="%", title=None), yaxis=dict(title=None), plot_bgcolor="#FFFFFF")
        st.plotly_chart(fig, width="stretch")
    st.caption("“General corporate purposes” is fixed only in the final prospectus and can be up to 25% of the "
               "fresh issue. Repaying debt strengthens the balance sheet; capex / expansion funds growth; a large "
               "offer for sale means existing owners are cashing out. Read automatically — check against the RHP.")


# ---------------------------------------------------------------- IPOs (list + details)
if page == "IPOs":
    st.title("Mainboard IPOs")
    alerts = q("SELECT * FROM alert WHERE seen=0 ORDER BY alert_id DESC LIMIT 50")
    if not alerts.empty:
        with st.expander(f"🔔 {len(alerts)} new alert(s)", expanded=False):
            for a in alerts.itertuples():
                st.write(f"**{a.kind}** · {a.created_at[:16]} · {a.message}")
            if st.button("Mark all as seen"):
                with get_conn() as conn:
                    conn.execute("UPDATE alert SET seen=1 WHERE seen=0")
                st.rerun()

    view = st.radio("Show", ["Open & upcoming", "Recently listed (60 days)", "All"], horizontal=True,
                    label_visibility="collapsed")
    where = {"Open & upcoming": "i.ipo_id NOT IN (SELECT ipo_id FROM listing_result) "
                                "AND (i.close_date IS NULL OR i.close_date >= date('now','-5 day'))",
             "Recently listed (60 days)": "l.listing_date >= date('now','-60 day')",
             "All": "1=1"}[view]
    if config.MAINBOARD_ONLY:
        where += " AND COALESCE(i.board,'Mainboard')='Mainboard'"
    lst = q(f"""
        SELECT i.ipo_id, i.company_name, i.symbol, i.status, i.open_date, i.close_date,
               i.price_band_low, i.price_band_high, s.normalized_score, s.available_weight, s.band,
               (SELECT COUNT(DISTINCT v.investor_id) FROM anchor_allocation a JOIN investor v
                  ON v.investor_id=a.normalized_investor_id
                 WHERE a.ipo_id=i.ipo_id AND a.match_status='matched' AND v.on_watchlist=1) AS stars,
               r.red_flags, vv.fraud_flag, l.listing_day_return_percent AS gain
        FROM ipo i
        LEFT JOIN score_snapshot s ON s.snapshot_id =
            (SELECT snapshot_id FROM score_snapshot WHERE ipo_id=i.ipo_id
             ORDER BY (model_version = '{config.MODEL_VERSION}') DESC, timestamp DESC LIMIT 1)
        LEFT JOIN listing_result l ON l.ipo_id=i.ipo_id
        LEFT JOIN rhp_analysis r ON r.ipo_id=i.ipo_id
        LEFT JOIN valuation vv ON vv.ipo_id=i.ipo_id
        WHERE {where}
        ORDER BY COALESCE(i.open_date,'9999') DESC""")
    if lst.empty:
        st.info("No IPOs in this view. Try **All**, run the monitor, or add one under **Data entry**.")
        st.stop()

    def _nflags(row):
        rf = row["red_flags"]
        n = len(json.loads(rf)) if isinstance(rf, str) and rf else 0
        return n + (1 if pd.notna(row["fraud_flag"]) and row["fraud_flag"] == 1 else 0)

    for col in ("gain", "normalized_score", "price_band_low", "price_band_high", "stars"):
        lst[col] = pd.to_numeric(lst[col], errors="coerce")

    lst["flags"] = lst.apply(_nflags, axis=1)
    table = pd.DataFrame({
        "⭐": lst["stars"].map(lambda n: "⭐" * int(n) if n else ""),
        "IPO": lst["company_name"].str.replace(" Limited", "", regex=False),
        "Status": lst["status"],
        "Dates": lst["open_date"].fillna("?").str[5:] + " → " + lst["close_date"].fillna("?").str[5:],
        "Price ₹": lst.apply(lambda r: f"{r['price_band_low']:g}–{r['price_band_high']:g}"
                             if pd.notna(r["price_band_high"]) else "", axis=1),
        "Score": lst["normalized_score"],
        "Band": lst.apply(lambda r: r["band"] if pd.notna(r["band"]) else "", axis=1),
        "⚠ Flags": lst["flags"].map(lambda n: f"⚠ {n}" if n else ""),
        "Listing gain %": lst["gain"].round(1),
        "NSE page": lst["symbol"].map(lambda s: nse_page(s) if isinstance(s, str) and s else None),
    })
    st.caption("👆 Click an IPO to see its details below.")
    ev = st.dataframe(band_style(table, "Band"), hide_index=True, width="stretch", on_select="rerun",
                      selection_mode="single-row", key=f"ipo_list_{view}",
                      column_config={"Score": st.column_config.ProgressColumn(
                          "Score", min_value=0, max_value=100, format="%.0f"),
                          "NSE page": st.column_config.LinkColumn("NSE page", display_text="🔗 Open")})
    picked = ev.selection.rows if ev and ev.selection else []
    ipo_id = int(lst.iloc[picked[0] if picked else 0]["ipo_id"])

    # ------------------------------------------------------------ details
    with get_conn() as conn:
        ipo = dict(conn.execute("SELECT * FROM ipo WHERE ipo_id=?", (ipo_id,)).fetchone())
        live = score_ipo(conn, ipo) if ipo_id not in set(q("SELECT ipo_id FROM listing_result")
                                                         .get("ipo_id", pd.Series(dtype=int))) else None
        if live is None:   # listed: show the last score recorded before listing
            last = conn.execute("SELECT * FROM score_snapshot WHERE ipo_id=? ORDER BY timestamp DESC LIMIT 1",
                                (ipo_id,)).fetchone()
            live = score_ipo(conn, ipo, as_of=last["timestamp"]) if last else score_ipo(conn, ipo)
        rhp = conn.execute("SELECT * FROM rhp_analysis WHERE ipo_id=?", (ipo_id,)).fetchone()
        rhp = dict(rhp) if rhp else None
        summ = conn.execute("SELECT * FROM business_summary WHERE ipo_id=?", (ipo_id,)).fetchone()
        valrow = conn.execute("SELECT * FROM valuation WHERE ipo_id=?", (ipo_id,)).fetchone()
        valrow = dict(valrow) if valrow else {}

    st.divider()
    st.header(ipo["company_name"])
    if ipo.get("symbol"):
        sym = ipo["symbol"]
        st.markdown(f"🔗 [NSE issue page]({nse_page(sym)}) · "
                    f"[RHP (prospectus)](https://nsearchives.nseindia.com/content/ipo/RHP_{sym}.zip) · "
                    f"[Anchor allocation report](https://nsearchives.nseindia.com/content/ipo/ANCHOR_{sym}.zip)")
    price = ipo["issue_price"] or ipo["price_band_high"]
    c = st.columns(6)
    c[0].metric("Bidding", f"{(ipo['open_date'] or '?')[5:]} → {(ipo['close_date'] or '?')[5:]}")
    c[1].metric("Price band ₹", f"{ipo['price_band_low'] or '-'}–{ipo['price_band_high'] or '-'}")
    c[2].metric("Lot", f"{ipo['lot_size']} sh" if ipo["lot_size"] else "-")
    c[3].metric("Min. investment", f"₹{ipo['lot_size'] * price:,.0f}" if ipo["lot_size"] and price else "-")
    c[4].metric("Issue size", f"₹{ipo['issue_size_cr']:,.0f} cr" if ipo["issue_size_cr"] else "-")
    c[5].metric("Status", ipo["status"] or "-")
    biz = json.loads(rhp["business"]) if rhp and rhp.get("business") else None
    if summ:
        e = html.escape
        cols = "".join(
            f"<div style='flex:1 1 260px;min-width:240px'><div style='font-weight:600;color:#1E3A8A;"
            f"margin-top:6px'>{e(h)}</div><ul style='margin:2px 0 0 0;padding-left:18px'>"
            + "".join(f"<li>{e(b)}</li>" for b in bullets) + "</ul></div>"
            for h, bullets in json.loads(summ["sections"] or "[]"))
        src = f"RHP “Our Business”, p.{biz['page']}" if biz else "the RHP"
        st.markdown("<div style='background:#F0F7FF;border:1px solid #BFDBFE;border-radius:12px;padding:10px 16px;"
                    "color:#374151'><b>🏢 What the company does</b><div style='font-size:1.05em;margin:4px 0'>"
                    + e(summ["one_line"]) + "</div><div style='display:flex;flex-wrap:wrap;gap:4px 24px'>"
                    + cols + f"</div><span style='color:#6B7280;font-size:0.85em'>Summarised in plain words from "
                    f"{src}: the company's own claims, not verified.</span></div>", unsafe_allow_html=True)
    elif biz:
        st.markdown("<div style='background:#F0F7FF;border:1px solid #BFDBFE;border-radius:12px;padding:10px 16px;"
                    "color:#374151'><b>🏢 What the company does</b><br>" + html.escape(biz["text"]) +
                    f"<br><span style='color:#6B7280;font-size:0.85em'>From the company's own description in the RHP "
                    f"(“Our Business”, p.{biz['page']}) — not verified.</span></div>", unsafe_allow_html=True)

    flags = (json.loads(rhp["red_flags"]) if rhp and rhp["red_flags"] else [])
    if valrow.get("fraud_flag"):
        flags.insert(0, f"Manual flag: {valrow.get('fraud_note') or 'fraud / serious concern'}")
    sc = live["normalized_score"]
    st.markdown(
        f"<div style='background:{BAND_COLORS.get(live['band'], '#F3F4F6')};border-radius:14px;padding:12px 18px;"
        f"margin:6px 0;color:#374151'><span style='font-size:1.6em;font-weight:700'>"
        f"{'–' if sc is None else f'{sc:.0f}'}</span> / 100 &nbsp;·&nbsp; <b>{live['band']}</b> &nbsp;·&nbsp; "
        + (f"{live['band_meaning']} &nbsp;·&nbsp; " if live.get("band_meaning") else "")
        + (f"data for {live['available_weight']:.0f}% of the model &nbsp;·&nbsp; " if sc is not None
           else "scored once QIB and big-HNI figures are out &nbsp;·&nbsp; ")
        + "<span style='font-size:0.9em'>screening label, not investment advice</span></div>",
        unsafe_allow_html=True)
    if live.get("provisional_band"):
        st.info(f"**Bidding is still open.** At the current subscription figures this would be "
                f"**{live['provisional_band']}**, but QIBs and big HNIs (>₹10 lakh) usually bid mostly on the "
                f"**last day**, so scores normally rise sharply on the closing day. The band is final after "
                f"{config.BIDDING_FINAL_TIME} on the close date ({ipo['close_date']}). For a near-final read while "
                f"you can still apply, update subscription in the afternoon of the last day "
                f"(Monitor & logs → 🔄 Update subscription only).")
        from analysis.closing_trend import closing_trend
        with get_conn() as conn:
            _tr = closing_trend(conn, ipo)
        if _tr:
            st.info(f"📈 **Closing-day trend:** {_tr['summary']} (details in the Subscription tab)")
    if flags:
        st.markdown("<div style='background:#FFE4E6;border:1px solid #FDA4AF;border-radius:12px;padding:10px 16px;"
                    "color:#374151'><b>⚠ Red flags</b><br>" + "<br>".join(f"• {f}" for f in flags) + "</div>",
                    unsafe_allow_html=True)

    render_expected_banner(ipo)
    from analysis.similar_ipos import similar_ipos as _sim
    with get_conn() as conn:
        _s = _sim(conn, ipo)
    if _s:
        ss = _s["summary"]
        st.markdown(f"🔍 **Similar past IPOs** ({ss['match']} match{'' if _s['final'] else ', at current partial figures'}): "
                    f"**{ss['in_profit']} of {ss['n']}** listed in profit · median **{ss['median']:+.1f}%** · "
                    f"range {ss['low']:+.0f}% to {ss['high']:+.0f}% — details in the *Similar past IPOs* tab.")

    t_score, t_similar, t_fin, t_offer, t_anchor, t_sub, t_val, t_gov, t_list = st.tabs(
        ["📊 Score", "🔍 Similar past IPOs", "💰 Financials", "🎯 Offer & use of money", "⚓ Anchor book",
         "📈 Subscription", "⚖️ Valuation & peers", "🧑‍⚖️ Promoter & litigation", "🏁 Listing"])

    with t_similar:
        render_similar(ipo)

    with t_fin:
        render_financials(rhp, ipo)

    with t_offer:
        render_offer(rhp, ipo)

    with t_score:
        W = config.SCORE_WEIGHTS
        labels = {"anchor": "Anchor book quality", "qib": "QIB subscription", "bnii": "Big HNI (>₹10L)",
                  "valuation": "P/E vs same-size peers", "governance": "Promoter / litigation",
                  "retail": "Retail subscription"}
        brk = pd.DataFrame([{"Part": labels.get(k, k), "Points": live["components"].get(k), "Max": W[k],
                             "Why": live["notes"][k]} for k in W])
        fig = go.Figure()
        fig.add_bar(y=brk["Part"], x=brk["Max"], orientation="h", marker_color="#EEF2FB", name="max")
        fig.add_bar(y=brk["Part"], x=brk["Points"].fillna(0), orientation="h", marker_color=PASTELS[:len(brk)],
                    name="earned")
        fig.update_layout(barmode="overlay", height=300, margin=dict(l=0, r=0, t=10, b=0), showlegend=False)
        st.plotly_chart(fig, width="stretch")
        brk["Points"] = brk["Points"].map(lambda v: "data gap" if v is None or pd.isna(v) else f"{v:.1f}")
        st.dataframe(brk, hide_index=True, width="stretch")
        st.caption(f"Score ({config.MODEL_VERSION}) = points earned ÷ points with data × 100. It measures demand, "
                   "which is what predicted listing gains in the backtest. Data gaps are not counted as zero; "
                   f"no score until parts worth {config.MIN_WEIGHT_FOR_BAND}% of the model (QIB, big HNI) have "
                   "figures. Weights and thresholds: D:\\IPO\\config.py.")
        st.markdown("**Checks** (shown beside the score, not added to it)")
        icon = {"ok": "✅", "caution": "⚠️", "red flag": "🚩", "no data": "—"}
        st.dataframe(pd.DataFrame([{"Check": labels.get(k, k), "Status": f"{icon.get(c['status'], '')} {c['status']}",
                                    "Why": c["note"]} for k, c in live["checks"].items()]),
                     hide_index=True, width="stretch")
        st.caption("Valuation and litigation come from the RHP, analysed for only ~15 listed IPOs: too few to test, "
                   "so they are not scored. A governance red flag (your fraud flag, or SEBI action against "
                   "promoters) replaces the band with “Red flag – check first”.")
        st.dataframe(pd.DataFrame([{"Band": b, "Score from": lo, "Past listing results": config.BAND_MEANING.get(b)}
                                   for lo, b in config.SCORE_BANDS]), hide_index=True, width="stretch")
        if st.button("Recalculate & save score now"):
            with get_conn() as conn:
                save_score(conn, score_ipo(conn, ipo))
            st.rerun()
        hist = q("SELECT timestamp, normalized_score FROM score_snapshot WHERE ipo_id=? "
                 "AND COALESCE(model_version, ?) = ? ORDER BY timestamp",
                 (ipo_id, config.MODEL_VERSION, config.MODEL_VERSION))
        if len(hist) > 1:
            st.plotly_chart(px.line(hist, x="timestamp", y="normalized_score", markers=True, title="Score history"),
                            width="stretch")

    with t_anchor:
        with get_conn() as conn:
            summ = anchor_book_summary(conn, ipo_id, live["timestamp"])
        doc = q("SELECT * FROM anchor_document WHERE ipo_id=?", (ipo_id,))
        if not doc.empty:
            d = doc.iloc[0]
            label_ = {"parsed": "✅ read from the official NSE report (rows reconciled)",
                      "ocr": "⚠️ scanned report read by OCR — names/% only, check the PDF",
                      "needs_manual": "✍️ report could not be read — enter rows under Data entry",
                      "not_published": "— no anchor report on NSE yet", "error": "❌ download error"}.get(d["status"], d["status"])
            st.caption(f"Anchor report: {label_}")
            if d["local_path"] and Path(d["local_path"]).exists():
                st.download_button("📄 Original anchor allocation PDF", Path(d["local_path"]).read_bytes(),
                                   file_name=Path(d["local_path"]).name, mime="application/pdf")
        if not summ:
            st.info("No anchor data yet. Anchors are allotted one working day before the IPO opens; "
                    "the daily check fetches the NSE report automatically.")
        else:
            al = pd.DataFrame(summ["allocs"])
            amt = al["allocation_amount"].sum(skipna=True)
            c = st.columns(5)
            c[0].metric("Anchors", summ["count"])
            c[1].metric("Anchor book", f"₹{amt / 1e7:,.0f} cr" if amt else "n/a (OCR)")
            c[2].metric("Trusted share", f"{summ['share_trusted']:.0f}%")
            c[3].metric("⭐ Watchlist", f"{len(summ['watch_ids'])} · {summ['share_watch']:.0f}%")
            c[4].metric("✔ Proven anchors", f"{summ['share_proven']:.0f}%")
            st.caption(f"Shares are {summ['basis']}. Trusted = ⭐ your watchlist + ✔ proven anchors "
                       f"(≥{config.PROVEN_MIN_IPOS} earlier IPOs, ≥{config.PROVEN_MIN_HIT_RATE}% listed positive) "
                       f"+ 🏛 reputed institutions (editable list in config.py). Reputed share: "
                       f"{summ['share_reputed']:.0f}%.")
            if summ["watch_ids"]:
                lines = []
                with get_conn() as conn:
                    for iid in summ["watch_ids"]:
                        g = al[al["normalized_investor_id"] == iid]
                        m = investor_metrics(investor_history(conn, int(iid), before=ipo["open_date"]))
                        track = (f"{m['with_listing_result']} earlier IPOs, {m['hit_rate_pct']}% positive, "
                                 f"avg {m['avg_listing_return_pct']}%" if m["with_listing_result"] else "no earlier record")
                        pct = g["allocation_percent"].sum(skipna=True)
                        lines.append(f"⭐ <b>{g['canonical_display_name'].iloc[0]}</b>"
                                     f"{f' — {pct:.2f}% of book' if pct else ''} · {track}")
                st.markdown("<div style='background:#FFF8DB;border:1px solid #FDE68A;border-radius:12px;"
                            "padding:10px 16px;margin:6px 0;color:#374151'>" + "<br>".join(lines) + "</div>",
                            unsafe_allow_html=True)
            else:
                st.info("None of your watchlist investors is in this anchor book.")
            if summ["proven_names"]:
                st.write("✔ **Proven anchors in this book:** " + "; ".join(summ["proven_names"][:12]))
            al["Type"] = al.apply(lambda r: "⭐ watchlist" if r["is_watch"] else ("✔ proven" if r["proven"] else
                                  ("🏛 reputed" if r["is_reputed"] else "other")), axis=1)
            al = al.sort_values("allocation_percent", ascending=False, na_position="last")
            ch = al.dropna(subset=["allocation_percent"]).head(15)
            if not ch.empty:
                fig = px.bar(ch.iloc[::-1], x="allocation_percent", y=ch.iloc[::-1]["disclosed_investor_name"].str[:45],
                             color="Type", orientation="h",
                             color_discrete_map={"⭐ watchlist": "#FCD34D", "✔ proven": "#86EFAC",
                                                 "🏛 reputed": "#C4B5FD", "other": "#BFDBFE"},
                             labels={"allocation_percent": "% of anchor book", "y": ""}, title="Largest anchors")
                fig.update_layout(height=max(260, 26 * len(ch)), margin=dict(l=0, r=0, t=40, b=0))
                st.plotly_chart(fig, width="stretch")
            show = pd.DataFrame({"Type": al["Type"], "Investor (as disclosed)": al["disclosed_investor_name"],
                                 "Amount ₹ cr": (al["allocation_amount"] / 1e7).round(2),
                                 "% of book": al["allocation_percent"], "Data quality": al["verification_status"]})
            tint = {"⭐ watchlist": "#FFF8DB", "✔ proven": "#E7FAF3", "🏛 reputed": "#F1ECFF"}
            st.write("👆 **Click an anchor** to see every IPO it anchored and the listing gains.")
            al = al.reset_index(drop=True)
            aev = st.dataframe(show.reset_index(drop=True).style.apply(
                                   lambda r: [f"background-color: {tint.get(r['Type'], '')}" for _ in r], axis=1),
                               hide_index=True, width="stretch", on_select="rerun",
                               selection_mode="single-row", key=f"anchor_book_{ipo_id}")
            arows = aev.selection.rows if aev and aev.selection else []
            if arows:
                r = al.iloc[arows[0]]
                with st.container(border=True):
                    render_anchor_name(r["disclosed_investor_name"],
                                       r["normalized_investor_id"] if r["is_watch"] else None,
                                       r["canonical_display_name"] if r["is_watch"] else None)

    with t_sub:
        sub = q("SELECT timestamp, qib_multiple AS QIB, bnii_multiple AS \"Big HNI\", snii_multiple AS \"Small HNI\", "
                "nii_multiple AS \"NII total\", retail_multiple AS Retail, employee_multiple AS Employee, "
                "total_multiple AS Total, source FROM subscription_snapshot WHERE ipo_id=? ORDER BY timestamp",
                (ipo_id,))
        if sub.empty:
            st.info("No subscription data yet (NSE publishes it while bidding is open, 10 AM–5 PM).")
        else:
            last = sub.iloc[-1]
            c = st.columns(5)
            for i, k in enumerate(["QIB", "Big HNI", "Small HNI", "Retail", "Total"]):
                c[i].metric(k, f"{last[k]:.2f}×" if pd.notna(last[k]) else "-")
            st.caption(f"As of {last['timestamp']} ({last['source']})")
            render_closing_trend(ipo)
            st.markdown("#### All days")
            long = sub.melt(id_vars=["timestamp"], value_vars=["QIB", "Big HNI", "Retail", "Total"],
                            var_name="category", value_name="times").dropna()
            if sub["timestamp"].nunique() > 1:
                st.plotly_chart(px.line(long, x="timestamp", y="times", color="category", markers=True),
                                width="stretch")
            st.dataframe(sub, hide_index=True, width="stretch")

    with t_val:
        peers = json.loads(rhp["peers"]) if rhp and rhp.get("peers") else None
        c = st.columns(4)
        c[0].metric("Issue P/E", f"{valrow.get('pe_issue'):.1f}" if valrow.get("pe_issue") else "-")
        c[1].metric("Same-size peers P/E", f"{rhp['peer_median_pe_same_size']:.1f}"
                    if rhp and rhp.get("peer_median_pe_same_size") else "-")
        c[2].metric("All peers P/E", f"{rhp['peer_median_pe_all']:.1f}" if rhp and rhp.get("peer_median_pe_all") else "-")
        c[3].metric("EPS ₹", f"{valrow.get('eps'):.2f}" if valrow.get("eps") else "-")
        st.write("**How it's scored:** " + live["notes"]["valuation"])
        chk = (peers or {}).get("check") or {}
        if chk.get("status") == "verified":
            st.success(f"✅ Peer table read verified: {chk.get('reason')}.")
        elif chk.get("status") == "needs_check":
            st.warning(f"⚠️ Peer P/E **needs checking** — {chk.get('reason')}. It is not used in the score; "
                       "check the table in the RHP and enter the peer P/E on Data entry → Valuation.")
        if chk.get("stated"):
            s_ = chk["stated"]
            st.caption("RHP's own peer P/E summary: " + ", ".join(f"{k} {v}" for k, v in s_.items() if v is not None)
                       + f" · read from the table: high {chk.get('parsed_high')}, low {chk.get('parsed_low')}, "
                         f"average {chk.get('parsed_avg')}")
        if peers and peers.get("eps_source"):
            st.caption(f"EPS ₹{valrow.get('eps')} from the {peers['eps_source']}. The RHP leaves the issue P/E blank "
                       "until the price band is fixed, so it is computed the way the price-band advert does: "
                       "upper price band ÷ basic EPS of the latest full year.")
        if peers and peers.get("no_peers"):
            st.info("The RHP says there are no comparable listed peers, so valuation can't be benchmarked.")
        elif peers and peers.get("peers"):
            comp = peers["company"]
            lo_, hi_ = config.SAME_SIZE_REVENUE_RANGE
            rows_ = [{"Company": f"{ipo['company_name']} (this IPO)", "Revenue": comp.get("revenue"),
                      "EPS": comp.get("eps"), "P/E": valrow.get("pe_issue"), "Size vs IPO": "1.0×",
                      "Same size?": ""}]
            for p_ in peers["peers"]:
                ratio = p_["revenue"] / comp["revenue"] if p_.get("revenue") and comp.get("revenue") else None
                rows_.append({"Company": p_["name"], "Revenue": p_.get("revenue"), "EPS": p_.get("eps"),
                              "P/E": p_.get("pe"), "Size vs IPO": f"{ratio:.1f}×" if ratio else "-",
                              "Same size?": "✅" if ratio and lo_ <= ratio <= hi_ else ""})
            st.dataframe(pd.DataFrame(rows_), hide_index=True, width="stretch")
            st.caption(f"Peers and figures from the RHP (revenue in the RHP's units). Same size = revenue "
                       f"{lo_}×–{hi_}× the issuer's. Issue P/E = upper price band ÷ EPS.")
        elif not valrow:
            st.info("Not analysed yet — the daily check reads the RHP for IPOs opening within a week.")
        if valrow.get("risks") or valrow.get("use_of_proceeds"):
            st.write(f"**Risks:** {valrow.get('risks') or '-'}")
            st.write(f"**Use of proceeds:** {valrow.get('use_of_proceeds') or '-'}")
        if rhp and rhp.get("local_path") and Path(rhp["local_path"]).exists():
            st.download_button("📄 Red Herring Prospectus (PDF)", Path(rhp["local_path"]).read_bytes(),
                               file_name=Path(rhp["local_path"]).name, mime="application/pdf")
        st.caption("To override peers / P/E manually, use Data entry → Valuation.")

    with t_gov:
        lit = json.loads(rhp["litigation"]) if rhp and rhp.get("litigation") else None
        st.write("**How it's scored:** " + live["notes"]["governance"])
        if lit:
            names = {"company": "Against the company", "directors": "Against directors",
                     "promoters": "Against promoters"}
            fmt = lambda v: "NA" if v is None else (str(int(v)) if float(v).is_integer() else f"{v:g}")
            tbl = pd.DataFrame([{"": names[k], "Criminal": fmt(v[0]), "Tax": fmt(v[1]), "Regulatory": fmt(v[2]),
                                 "SEBI action": fmt(v[3]), "Civil": fmt(v[4]),
                                 "Amount involved": fmt(v[5]) if len(v) > 5 else "-"}
                                for k, v in lit.items() if k in names])

            def red(v):
                return "background-color: #FFE4E6" if str(v).replace(".", "", 1).isdigit() and float(v) > 0 else ""
            st.dataframe(tbl.style.map(red, subset=["Criminal", "Regulatory", "SEBI action"]),
                         hide_index=True, width="stretch")
            st.caption("From the RHP's 'Summary of outstanding litigation' (amounts in the RHP's units). "
                       "These are pending cases, not convictions — read the details in the RHP.")
        else:
            st.info("Litigation summary not available yet (the RHP is read for IPOs opening within a week).")
        st.markdown("**Fraud / news check (manual).** The RHP only shows disclosed cases. If you find a fraud "
                    "case, SEBI order, wilful-defaulter listing or serious news about the promoters, flag it here — "
                    "it sets the governance score to 0 and shows a red flag.")
        with st.form(f"fraud_{ipo_id}"):
            ff = st.checkbox("Serious concern / fraud found", value=bool(valrow.get("fraud_flag")))
            fn = st.text_input("What and where (source link)", value=valrow.get("fraud_note") or "")
            if st.form_submit_button("Save"):
                with get_conn() as conn:
                    conn.execute("INSERT OR IGNORE INTO valuation(ipo_id, last_updated) VALUES (?, ?)", (ipo_id, now()))
                    conn.execute("UPDATE valuation SET fraud_flag=?, fraud_note=?, last_updated=? WHERE ipo_id=?",
                                 (int(ff), fn, now(), ipo_id))
                    save_score(conn, score_ipo(conn, ipo))
                st.rerun()

    with t_list:
        lr = q("SELECT * FROM listing_result WHERE ipo_id=?", (ipo_id,))
        if lr.empty:
            expected = f" (expected {ipo['listing_date']})" if ipo["listing_date"] else ""
            st.info(f"Not listed yet{expected}.")
        else:
            r_ = lr.iloc[0]
            c = st.columns(4)
            c[0].metric("Listed on", r_["listing_date"])
            c[1].metric("Listing gain", f"{r_['listing_day_return_percent']:+.1f}%")
            c[2].metric("Day-1 close", f"{r_['close_day1_return_percent']:+.1f}%"
                        if pd.notna(r_["close_day1_return_percent"]) else "-")
            c[3].metric("Latest", f"{r_['latest_return_percent']:+.1f}%" if pd.notna(r_["latest_return_percent"]) else "-")
            st.caption(f"Issue ₹{r_['issue_price']} · listing open ₹{r_['listing_price']} · latest ₹{r_['latest_price']} "
                       f"({r_['latest_price_date']}) · source {r_['source']}")

# ---------------------------------------------------------------- Anchor investors
elif page == "Anchor investors":
    st.title("Anchor investor intelligence")
    st.caption("Participation is a signal only — an anchor investor does not cause or guarantee listing gains. "
               "Only confirmed ('matched') allocations count.")
    cov = q("SELECT status, COUNT(*) AS n FROM anchor_document GROUP BY status")
    if not cov.empty:
        c = dict(zip(cov["status"], cov["n"]))
        cols = st.columns(5)
        cols[0].metric("Reports parsed", c.get("parsed", 0))
        cols[1].metric("Scanned (OCR)", c.get("ocr", 0))
        cols[2].metric("Need manual entry", c.get("needs_manual", 0))
        cols[3].metric("Not on NSE", c.get("not_published", 0))
        cols[4].metric("Allocation rows", int(q("SELECT COUNT(*) AS n FROM anchor_allocation").iloc[0]["n"]))
    tab1, tab2, tab3, tab4, tab5 = st.tabs(["Watchlist & track record", "Review suggested matches",
                                            "Discover investors", "Manage watchlist", "Name spellings"])

    with tab5:
        from analysis.name_links import find_links, groups_frame, set_link
        st.write("Anchor reports — especially scanned ones — spell the same fund in different ways "
                 "('MUTUL FUND', 'UITY FUND', 'INNOV ATION', 'MIDCAP' / 'MID CAP'). Linked spellings count as "
                 "one investor for watchlist matches and for the 'proven anchor' record.")
        st.caption("Linked automatically: spacing, filler words (MF, A/C, &) and small letter typos only. "
                   "Never linked automatically: a different word or ending (LARGE CAP / LARGE MID CAP, "
                   "SERIES V / SERIES VI, HDFC / IDFC) — those wait for your review below.")
        if st.button("🔎 Find new spellings", help="Run after new anchor reports (the daily monitor also does this)."):
            with get_conn() as conn:
                res = find_links(conn)
                n = rematch_all(conn)
                from analysis.ipo_score import score_active_ipos
                score_active_ipos(conn)
            st.success(f"{res['auto_new']} new spelling link(s) made automatically; {n} allocation(s) re-matched.")
        with get_conn() as conn:
            sig = (conn.execute("SELECT COUNT(*) FROM anchor_allocation").fetchone()[0],
                   tuple(conn.execute("SELECT COUNT(*), MAX(created_at) FROM anchor_name_link").fetchone()))
            groups = groups_frame(conn)
        pending = _pending_name_links(sig)
        st.markdown(f"#### Review look-alike names ({len(pending)})")
        if not pending:
            st.success("Nothing to review.")
        else:
            st.caption("Tick **Same investor** or **Different** for the pairs you are sure about, then save. "
                       "Unticked pairs stay here. Typical traps: different scheme sizes (large / mid / small "
                       "cap), series numbers, one-letter fund-house changes (UTI / ITI is usually OCR, "
                       "HDFC / IDFC is not).")
            show = st.slider("Pairs to show", 20, max(20, len(pending)), min(60, len(pending)), step=20)
            pdf = pd.DataFrame(pending[:show])
            pdf.insert(0, "Same investor", False)
            pdf.insert(1, "Different", False)
            ed = st.data_editor(pdf[["Same investor", "Different", "name_a", "name_b", "similarity", "uses_a",
                                     "uses_b"]], hide_index=True, width="stretch", key="link_editor",
                                disabled=["name_a", "name_b", "similarity", "uses_a", "uses_b"])
            if st.button("💾 Save decisions"):
                same = ed.index[ed["Same investor"] & ~ed["Different"]]
                diff = ed.index[ed["Different"] & ~ed["Same investor"]]
                with get_conn() as conn:
                    for i in same:
                        set_link(conn, pdf.at[i, "key_a"], pdf.at[i, "key_b"], "approved", pdf.at[i, "similarity"])
                    for i in diff:
                        set_link(conn, pdf.at[i, "key_a"], pdf.at[i, "key_b"], "rejected", pdf.at[i, "similarity"])
                    n = rematch_all(conn)
                    from analysis.ipo_score import score_active_ipos
                    score_active_ipos(conn)
                st.success(f"Saved: {len(same)} linked, {len(diff)} marked different; {n} allocation(s) re-matched. "
                           "Past scores update with Backtest → Rebuild reconstructed scores.")
                st.rerun()
        st.markdown(f"#### Linked spellings ({len(groups)} groups)")
        if not groups.empty:
            st.dataframe(groups, hide_index=True, width="stretch")

    with tab1:
        with get_conn() as conn:
            invs = rows(conn, "SELECT * FROM investor ORDER BY on_watchlist DESC, canonical_display_name")
            table = []
            for inv in invs:
                m = investor_metrics(investor_history(conn, inv["investor_id"]))
                table.append({"investor": inv["canonical_display_name"],
                              "watchlist": "yes" if inv["on_watchlist"] else "no",
                              "list": inv["list_type"], **{k: v for k, v in m.items() if k != "shrunk_hit_rate"}})
        tdf = pd.DataFrame(table).rename(columns={
            "participations": "IPOs", "with_listing_result": "listed", "positive_listings": "positive",
            "negative_listings": "negative", "hit_rate_pct": "hit rate %",
            "avg_listing_return_pct": "avg gain %", "median_listing_return_pct": "median gain %"})
        st.write("👆 **Click an investor** to see every IPO they anchored and its listing gain.")
        event = st.dataframe(tdf, hide_index=True, width="stretch", on_select="rerun",
                             selection_mode="single-row", key="inv_table")
        picked = event.selection.rows if event and event.selection else []
        if picked:
            inv = invs[picked[0]]
            with get_conn() as conn:
                h = pd.DataFrame(investor_history(conn, inv["investor_id"]))
            render_ipo_history(h, inv["canonical_display_name"])
            st.caption(f"Names counted as {inv['canonical_display_name']} (reviewed aliases): "
                       f"{'; '.join(get_aliases(inv)) or 'only the exact name'}")

    with tab2:
        sug = q("""SELECT a.allocation_id, i.company_name, a.disclosed_investor_name,
                          v.canonical_display_name AS suggested_investor, a.match_score, a.normalized_investor_id
                   FROM anchor_allocation a JOIN ipo i USING(ipo_id)
                   LEFT JOIN investor v ON v.investor_id=a.normalized_investor_id
                   WHERE a.match_status='suggested' ORDER BY a.match_score DESC""")
        if sug.empty:
            st.success("No suggestions awaiting review.")
        else:
            st.write(f"**{len(sug)} suggestion(s).** Check each disclosed name really is the same entity — "
                     "a manager's brand name is not the same as each of its funds.")
            bulk = st.selectbox("Bulk approve all suggestions for one investor (optional)",
                                ["—"] + sorted(sug["suggested_investor"].dropna().unique().tolist()))
            if bulk != "—":
                names = sug[sug.suggested_investor == bulk]["disclosed_investor_name"].unique().tolist()
                st.write("Will approve: " + "; ".join(names))
                if st.button(f"Approve these {len(names)} name(s) for {bulk}"):
                    with get_conn() as conn:
                        inv = dict(conn.execute("SELECT * FROM investor WHERE canonical_display_name=?",
                                                (bulk,)).fetchone())
                        al = get_aliases(inv)
                        al += [n for n in names if n not in al]
                        conn.execute("UPDATE investor SET aliases=? WHERE investor_id=?",
                                     (json.dumps(al), inv["investor_id"]))
                        rematch_all(conn)
                    st.rerun()
        sug = sug.head(60)
        for r in sug.itertuples():
            c1, c2, c3 = st.columns([6, 1, 1])
            c1.write(f"**{r.disclosed_investor_name}** (in {r.company_name}) → *{r.suggested_investor}*? "
                     f"similarity {r.match_score:.2f}")
            if c2.button("Approve", key=f"ap{r.allocation_id}"):
                with get_conn() as conn:
                    inv = dict(conn.execute("SELECT * FROM investor WHERE investor_id=?",
                                            (r.normalized_investor_id,)).fetchone())
                    al = get_aliases(inv)
                    if r.disclosed_investor_name not in al:
                        al.append(r.disclosed_investor_name)
                    conn.execute("UPDATE investor SET aliases=? WHERE investor_id=?",
                                 (json.dumps(al), inv["investor_id"]))
                    conn.execute("UPDATE anchor_allocation SET match_status='matched', "
                                 "notes=COALESCE(notes,'')||' [reviewed]' WHERE allocation_id=?",
                                 (r.allocation_id,))
                    rematch_all(conn)
                st.rerun()
            if c3.button("Reject", key=f"rj{r.allocation_id}"):
                with get_conn() as conn:
                    conn.execute("UPDATE anchor_allocation SET match_status='none', normalized_investor_id=NULL, "
                                 "notes=COALESCE(notes,'')||' [reviewed]' WHERE allocation_id=?",
                                 (r.allocation_id,))
                st.rerun()
        st.divider()
        st.write("**Manually link a disclosed name to an investor** (also saves it as a reviewed alias)")
        un = q("""SELECT a.allocation_id, a.disclosed_investor_name, i.company_name FROM anchor_allocation a
                  JOIN ipo i USING(ipo_id) WHERE a.match_status='none' ORDER BY i.company_name""")
        invs_all = q("SELECT investor_id, canonical_display_name FROM investor ORDER BY canonical_display_name")
        if not un.empty:
            pick = st.selectbox("Disclosed name", [f"{r.allocation_id}: {r.disclosed_investor_name} ({r.company_name})"
                                                   for r in un.itertuples()])
            target = st.selectbox("Investor", invs_all["canonical_display_name"].tolist())
            if st.button("Link"):
                aid = int(pick.split(":")[0])
                tid = int(invs_all.loc[invs_all.canonical_display_name == target, "investor_id"].iloc[0])
                name = un.loc[un.allocation_id == aid, "disclosed_investor_name"].iloc[0]
                with get_conn() as conn:
                    inv = dict(conn.execute("SELECT * FROM investor WHERE investor_id=?", (tid,)).fetchone())
                    al = get_aliases(inv)
                    if name not in al:
                        al.append(name)
                    conn.execute("UPDATE investor SET aliases=? WHERE investor_id=?", (json.dumps(al), tid))
                    conn.execute("UPDATE anchor_allocation SET match_status='matched', normalized_investor_id=?, "
                                 "notes=COALESCE(notes,'')||' [reviewed]' WHERE allocation_id=?", (tid, aid))
                    rematch_all(conn)
                st.success(f"Linked '{name}' → {target}")

    with tab3:
        st.write("Every disclosed anchor name across all collected IPOs, grouped by exact normalized name. "
                 "Use this to find candidates for the watchlist — then verify the exact legal entity.")
        from analysis.anchor_score import normalize
        allr = q("""SELECT a.disclosed_investor_name, a.ipo_id, a.verification_status, i.company_name,
                           l.listing_day_return_percent AS ret
                    FROM anchor_allocation a JOIN ipo i USING(ipo_id)
                    LEFT JOIN listing_result l USING(ipo_id)""")
        if allr.empty:
            st.info("No anchor data yet.")
        else:
            allr["key"] = allr["disclosed_investor_name"].map(normalize)
            allr = allr.drop_duplicates(["key", "ipo_id"])   # count each IPO once per name
            c1, c2 = st.columns(2)
            min_n = c1.slider("Minimum IPOs with listing result", 1, 15, 4)
            contains = c2.text_input("Name contains (optional)").strip().lower()
            g = allr.groupby("key").agg(
                example_name=("disclosed_investor_name", "first"),
                ipos=("ipo_id", "nunique"),
                with_result=("ret", "count"),
                hit_rate_pct=("ret", lambda s: round(100 * (s.dropna() > 0).mean(), 1) if s.notna().any() else None),
                avg_return_pct=("ret", lambda s: round(s.mean(), 2) if s.notna().any() else None),
                median_return_pct=("ret", lambda s: round(s.median(), 2) if s.notna().any() else None),
                ocr_rows=("verification_status", lambda s: int((s == "OCR - needs review").sum())),
            ).reset_index()
            g = g[g["with_result"] >= min_n]
            if contains:
                g = g[g["example_name"].str.lower().str.contains(contains, regex=False)]
            base_rate = allr.drop_duplicates("ipo_id")["ret"].dropna()
            if not base_rate.empty:
                st.caption(f"Baseline across all collected IPOs: hit rate "
                           f"{100 * (base_rate > 0).mean():.1f}%, median listing return {base_rate.median():.2f}% "
                           f"(n={len(base_rate)}). Compare investors against this, and mind small samples.")
            g = g.sort_values(["hit_rate_pct", "with_result"], ascending=False).reset_index(drop=True)
            st.write("👆 **Click a name** to see its IPOs and listing gains.")
            ev = st.dataframe(g.drop(columns=["key"]), hide_index=True, width="stretch",
                              on_select="rerun", selection_mode="single-row", key="disc_table")
            sel_rows = ev.selection.rows if ev and ev.selection else []
            if sel_rows:
                render_anchor_name(g.iloc[sel_rows[0]]["example_name"])

    with tab4:
        invs_df = q("SELECT investor_id, canonical_display_name, on_watchlist, list_type, aliases, notes "
                    "FROM investor ORDER BY canonical_display_name")
        invs_df["on_watchlist"] = invs_df["on_watchlist"].astype(bool)
        edited = st.data_editor(invs_df, hide_index=True, width="stretch",
                                disabled=["investor_id", "canonical_display_name"],
                                column_config={"aliases": st.column_config.TextColumn(
                                    help='JSON list of reviewed aliases, e.g. ["Name A", "Name B"]')})
        if st.button("Save watchlist changes"):
            bad = []
            with get_conn() as conn:
                for r in edited.itertuples():
                    try:
                        al = json.dumps(json.loads(r.aliases or "[]"))
                    except ValueError:
                        bad.append(r.canonical_display_name)
                        continue
                    conn.execute("UPDATE investor SET on_watchlist=?, list_type=?, aliases=?, notes=? "
                                 "WHERE investor_id=?", (int(r.on_watchlist), r.list_type, al, r.notes,
                                                         r.investor_id))
                rematch_all(conn)
            st.success("Saved." + (f" Invalid alias JSON for: {', '.join(bad)}" if bad else ""))
        with st.form("add_inv"):
            nm = st.text_input("Add investor (exact disclosed legal name)")
            note = st.text_input("Evidence / notes")
            if st.form_submit_button("Add") and nm.strip():
                with get_conn() as conn:
                    conn.execute("INSERT OR IGNORE INTO investor(canonical_display_name, list_type, on_watchlist, notes) "
                                 "VALUES (?, 'added', 1, ?)", (nm.strip(), note))
                    rematch_all(conn)
                st.rerun()

# ---------------------------------------------------------------- Data entry
elif page == "Data entry":
    st.title("Manual data entry")
    st.caption("Manual entries are marked 'manually checked' and are not overwritten by the collectors.")
    t_ipo, t_anc, t_sub, t_val, t_lst = st.tabs(
        ["IPO", "Anchor allocations", "Subscription", "Valuation", "Listing result"])
    opts = ipo_options()

    with t_ipo:
        with st.form("ipo"):
            c1, c2, c3 = st.columns(3)
            name = c1.text_input("Company name *")
            sym = c2.text_input("NSE symbol (needed for automation)").upper().strip()
            board = c3.selectbox("Board", ["Mainboard", "SME"])
            c1, c2, c3 = st.columns(3)
            od = c1.date_input("Open date", value=None)
            cd = c2.date_input("Close date", value=None)
            ld = c3.date_input("Listing date (if known)", value=None)
            c1, c2, c3, c4, c5 = st.columns(5)
            lo = c1.number_input("Price band low", min_value=0.0, value=0.0)
            hi = c2.number_input("Price band high", min_value=0.0, value=0.0)
            ip = c3.number_input("Final issue price", min_value=0.0, value=0.0)
            size = c4.number_input("Issue size (₹ cr)", min_value=0.0, value=0.0)
            lot = c5.number_input("Lot size", min_value=0, value=0)
            c1, c2 = st.columns(2)
            src = c1.text_input("Source", value="Manual entry")
            url = c2.text_input("Source URL / document reference")
            notes = st.text_area("Notes")
            if st.form_submit_button("Save IPO") and name.strip():
                with get_conn() as conn:
                    iid, created = upsert_ipo(conn, {
                        "company_name": name.strip(), "symbol": sym or None, "board": board, "exchange": "NSE/BSE",
                        "open_date": od and od.isoformat(), "close_date": cd and cd.isoformat(),
                        "listing_date": ld and ld.isoformat(), "price_band_low": num(lo), "price_band_high": num(hi),
                        "issue_price": num(ip), "issue_size_cr": num(size), "lot_size": num(lot),
                        "status": "Upcoming", "source": src, "source_url": url,
                        "verification_status": "manually checked", "notes": notes}, overwrite_manual=True)
                    if created:
                        add_alert(conn, "ipo_new", f"New IPO added manually: {name.strip()}", iid)
                st.success("Created." if created else "Updated existing IPO.")

    with t_anc:
        if not opts:
            st.info("Add an IPO first.")
        else:
            lbl = st.selectbox("IPO", list(opts), key="anc_ipo")
            iid = opts[lbl]
            src = st.radio("Input", ["Paste table text", "Upload PDF", "Type rows"], horizontal=True)
            text = ""
            if src == "Paste table text":
                text = st.text_area("Paste rows from the anchor allocation document "
                                    "(name, shares, %, amount — one investor per line)", height=200)
            elif src == "Upload PDF":
                f = st.file_uploader("Anchor allocation PDF", type=["pdf"])
                if f:
                    text = pdf_to_text(f.getvalue())
                    with st.expander("Extracted text"):
                        st.text(text[:5000])
            with get_conn() as conn:
                ipo = dict(conn.execute("SELECT * FROM ipo WHERE ipo_id=?", (iid,)).fetchone())
            parsed = parse_anchor_text(text, ipo["issue_price"] or ipo["price_band_high"]) if text else []
            base = pd.DataFrame(parsed or [{"disclosed_investor_name": "", "shares_allocated": None,
                                            "allocation_percent": None, "allocation_amount": None}])
            st.write("**Review and correct before saving** (names are stored exactly as written here):")
            edited = st.data_editor(base, num_rows="dynamic", width="stretch", key=f"anc_ed_{len(parsed)}")
            c1, c2, c3 = st.columns(3)
            durl = c1.text_input("Document URL / reference")
            ddate = c2.date_input("Disclosure date", value=date.today())
            vstat = c3.selectbox("Verification", ["manually checked", "official", "parsed - needs review"])
            if st.button("Save anchor allocations"):
                recs = [r for r in edited.to_dict("records") if (r.get("disclosed_investor_name") or "").strip()]
                for r in recs:
                    for k in ("shares_allocated", "allocation_percent", "allocation_amount"):
                        r[k] = None if pd.isna(r.get(k)) else float(r[k])
                with get_conn() as conn:
                    res = save_allocations(conn, iid, recs, durl or None, ddate.isoformat(),
                                           source="Manual entry", verification_status=vstat)
                st.success(f"Saved {res['inserted']} rows ({res['duplicates']} duplicates skipped). "
                           f"Watchlist matches: {res['matched'] or 'none'}. "
                           f"Suggestions to review: {res['suggested'] or 'none'}.")

    with t_sub:
        if opts:
            with st.form("sub"):
                lbl = st.selectbox("IPO", list(opts), key="sub_ipo")
                st.caption("Copy the 'times subscribed' figures from the NSE or BSE IPO page "
                           "(leave 0 if a category is not shown).")
                c1, c2, c3, c4 = st.columns(4)
                qib = c1.number_input("QIB ×", min_value=0.0, step=0.01)
                nii = c2.number_input("NII / HNI total ×", min_value=0.0, step=0.01)
                bnii = c3.number_input("Big HNI (> ₹10 lakh) ×", min_value=0.0, step=0.01)
                snii = c4.number_input("Small HNI (₹2–10 lakh) ×", min_value=0.0, step=0.01)
                c1, c2, c3 = st.columns(3)
                ret = c1.number_input("Retail ×", min_value=0.0, step=0.01)
                emp = c2.number_input("Employee ×", min_value=0.0, step=0.01)
                tot = c3.number_input("Total ×", min_value=0.0, step=0.01)
                c1, c2, c3 = st.columns(3)
                d = c1.date_input("Data date", value=date.today())
                t = c2.time_input("Data time", value=datetime.now().time().replace(second=0, microsecond=0))
                src = c3.text_input("Source", value="Manual (NSE/BSE website)")
                if st.form_submit_button("Save snapshot"):
                    with get_conn() as conn:
                        conn.execute("""INSERT OR IGNORE INTO subscription_snapshot
                            (ipo_id, timestamp, retrieved_at, qib_multiple, nii_multiple, bnii_multiple,
                             snii_multiple, retail_multiple, employee_multiple, total_multiple, source,
                             verification_status)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?, 'manually checked')""",
                                     (opts[lbl], f"{d.isoformat()}T{t.strftime('%H:%M:%S')}", now(),
                                      num(qib), num(nii), num(bnii), num(snii), num(ret), num(emp), num(tot), src))
                        ipo_row = conn.execute("SELECT * FROM ipo WHERE ipo_id=?", (opts[lbl],)).fetchone()
                        save_score(conn, score_ipo(conn, dict(ipo_row)))
                    st.success("Saved, and the score was recalculated.")

    with t_val:
        if opts:
            lbl = st.selectbox("IPO", list(opts), key="val_ipo")
            existing = q("SELECT * FROM valuation WHERE ipo_id=?", (opts[lbl],))
            ev = existing.iloc[0].to_dict() if not existing.empty else {}
            g = lambda k, d=None: ev.get(k) if ev.get(k) is not None and not pd.isna(ev.get(k)) else d
            with st.form("val"):
                c1, c2, c3, c4, c5 = st.columns(5)
                eps = c1.number_input("EPS (₹, latest FY)", value=float(g("eps", 0.0)))
                pe = c2.number_input("Issue P/E (blank=compute)", value=float(g("pe_issue", 0.0)))
                pb = c3.number_input("P/B", value=float(g("pb", 0.0)))
                debt = c4.number_input("Debt (₹ cr)", value=float(g("debt_cr", 0.0)))
                rating = c5.selectbox("Manual rating (fallback)", [None, 1, 2, 3, 4, 5],
                                      index=[None, 1, 2, 3, 4, 5].index(g("manual_rating")) if g("manual_rating") else 0)
                peers = st.text_area("Peers, one per line as 'Name: P/E'", value=g("peers", ""))
                c1, c2 = st.columns(2)
                rev = c1.text_input("Revenue trend", value=g("revenue_trend", ""))
                prof = c2.text_input("Profit trend", value=g("profit_trend", ""))
                risks = st.text_area("Key risks (from RHP)", value=g("risks", ""))
                use = st.text_area("Use of proceeds", value=g("use_of_proceeds", ""))
                src = st.text_input("Source (RHP page / link)", value=g("source", ""))
                if st.form_submit_button("Save valuation"):
                    with get_conn() as conn:
                        # keep fields set elsewhere (auto peer median from the RHP, fraud flag)
                        conn.execute("""INSERT OR REPLACE INTO valuation(ipo_id, eps, pe_issue, pb, debt_cr,
                            revenue_trend, profit_trend, peers, manual_rating, risks, use_of_proceeds, source,
                            peer_median_pe, notes, fraud_flag, fraud_note, last_updated)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                     (opts[lbl], eps if eps != 0 else None, num(pe), num(pb), num(debt), rev, prof,
                                      peers, rating, risks, use, src, g("peer_median_pe"), g("notes"),
                                      int(g("fraud_flag", 0) or 0), g("fraud_note"), now()))
                    st.success("Saved.")

    with t_lst:
        if opts:
            with st.form("lst"):
                lbl = st.selectbox("IPO", list(opts), key="lst_ipo")
                c1, c2, c3, c4 = st.columns(4)
                ld = c1.date_input("Listing date", value=date.today())
                ip = c2.number_input("Issue price", min_value=0.0)
                lp = c3.number_input("Listing (open) price", min_value=0.0)
                cp = c4.number_input("Day-1 close", min_value=0.0)
                src = st.text_input("Source", value="Manual (NSE/BSE)")
                if st.form_submit_button("Save listing result") and ip and lp:
                    r = lambda p: round(100 * (p - ip) / ip, 2) if p else None
                    with get_conn() as conn:
                        conn.execute("""INSERT OR REPLACE INTO listing_result(ipo_id, listing_date, issue_price,
                            listing_price, listing_day_return_percent, closing_price_day1, close_day1_return_percent,
                            source, verification_status, retrieved_at) VALUES (?,?,?,?,?,?,?,?, 'manually checked', ?)""",
                                     (opts[lbl], ld.isoformat(), ip, lp, r(lp), num(cp), r(cp), src, now()))
                        conn.execute("UPDATE ipo SET listing_date=?, status='Listed' WHERE ipo_id=?",
                                     (ld.isoformat(), opts[lbl]))
                    st.success("Saved.")

# ---------------------------------------------------------------- Backtest
elif page == "Backtest":
    st.title("Backtest: score vs listing-day return")
    st.caption("Uses only the last score recorded *before* each listing date (no look-ahead). "
               "Small samples, survivorship and selection bias apply — don't trust bands until the sample is large.")
    when = st.radio("Score taken at", ["After bidding closed (final figures)",
                                       "Decision time (last day, ~3:30 PM figures)"], horizontal=True,
                    help="Final figures include the last-hour rush of QIB / big-HNI bids, which you can't "
                         "see when you apply. Decision time uses only figures published on the last day "
                         f"between {config.DECISION_WINDOW[0]} and {config.DECISION_WINDOW[1]} — "
                         "what you actually decide on.")
    if when.startswith("Decision"):
        from analysis.backtest import decision_frame
        with get_conn() as conn:
            ddf = decision_frame(conn)
        need = 30
        st.caption("Collected by the 3:30 PM scheduled run (or the 🔄 Update subscription only button) on the "
                   "last bidding day. The PC must be on at that time.")
        if ddf.empty:
            st.info(f"No listed IPOs with last-afternoon figures yet. This fills up by itself; "
                    f"about {need} IPOs are needed before the bands mean much (2–3 months).")
        else:
            if len(ddf) < need:
                st.warning(f"Only {len(ddf)} IPO(s) so far — about {need} needed before trusting these bands.")
            st.dataframe(band_style(band_summary(ddf)), hide_index=True, width="stretch")
            same = (ddf["band"] == ddf["final_band"]).mean() * 100
            st.metric("Band unchanged between decision time and close", f"{same:.0f}%",
                      help="Low = the last-hour bids often change the picture, so the 3:30 PM band is less certain.")
            tdf = ddf.dropna(subset=["qib_jump_today", "listing_day_return_percent"])
            st.markdown("**Closing-day trend test** — does the QIB jump on the last day (up to decision time) "
                        "tell you more than the QIB level alone?")
            if len(tdf) < 10:
                st.caption(f"{len(tdf)} IPO(s) with a trend so far; the comparison appears at 10+ "
                           f"(trust it at {need}+). Collected by the hourly subscription task.")
            else:
                cor = lambda col: tdf[[col, "listing_day_return_percent"]].corr(method="spearman").iloc[0, 1]
                c = st.columns(2)
                c[0].metric("QIB level at decision time ↔ listing return", f"{cor('qib_at_decision'):+.2f}")
                c[1].metric("QIB jump today ↔ listing return", f"{cor('qib_jump_today'):+.2f}")
                st.caption(f"Rank correlation on {len(tdf)} IPOs (1 = perfect order, 0 = no link). "
                           "If the jump is close to or above the level, the trend is worth adding to the score.")
            st.dataframe(ddf.drop(columns=["ipo_id"]), hide_index=True, width="stretch")
        st.stop()
    with get_conn() as conn:
        df = backtest_frame(conn)
    if df.empty:
        st.info("No IPOs yet with both a pre-listing score and a listing result. "
                "This fills up automatically as the daily monitor scores IPOs before they list.")
    else:
        df["reconstructed"] = df["ipo_id"].isin(
            q("SELECT ipo_id FROM score_snapshot WHERE rationale LIKE '[Reconstructed%'")["ipo_id"]
            if not q("SELECT 1 FROM score_snapshot WHERE rationale LIKE '[Reconstructed%' LIMIT 1").empty else [])
        which = st.radio("Scores to include", ["All", "Live (recorded before listing by the monitor)",
                                               "Reconstructed (historical backfill)"], horizontal=True)
        if which.startswith("Live"):
            df = df[~df["reconstructed"]]
        elif which.startswith("Recon"):
            df = df[df["reconstructed"]]
        st.caption("Reconstructed scores use only data available at issue close (final subscription + "
                   "anchors) — no valuation — so they test part of the model, not all of it.")
        if st.button("Rebuild reconstructed scores (after approving anchor matches)"):
            from backfill_history import rescore_reconstructed
            with get_conn() as conn:
                n = rescore_reconstructed(conn)
            st.success(f"Rebuilt {n} reconstructed scores.")
            st.rerun()
        st.dataframe(band_style(band_summary(df)), hide_index=True, width="stretch")
        st.plotly_chart(px.scatter(df, x="normalized_score", y="listing_day_return_percent", color="band",
                                   color_discrete_map={"Strong demand": "#34D399", "Good demand": "#60A5FA",
                                                       "Modest demand": "#FBBF24", "Weak demand": "#FB923C",
                                                       "Red flag – check first": "#F87171",
                                                       "Strong screening candidate": "#34D399",
                                                       "Watch closely": "#60A5FA",
                                                       "Higher risk / weak signal": "#FBBF24",
                                                       "Avoid candidate": "#F9A8D4",
                                                       "Insufficient data": "#CBD5E1",
                                                       "Bidding open – provisional": "#A78BFA"},
                                   hover_name="company_name", title="Score vs listing-day return"),
                        width="stretch")
        st.dataframe(df, hide_index=True, width="stretch")

    st.subheader("Test: “Expected listing gain” estimate")
    et = _expected_test(_listing_sig())
    if not et:
        st.info("Not enough listed IPOs yet (each test needs 30+ IPOs that listed before it).")
    else:
        c = st.columns(4)
        c[0].metric("IPOs tested", et["n"])
        c[1].metric("Right about gain or loss", f"{et['direction'] * 100:.0f}%")
        c[2].metric("Typical miss", f"±{et['mae']:.0f} pts", help=f"Guessing the average every time: ±{et['mae_naive']:.0f}")
        c[3].metric("Listed inside the likely range", f"{et['in_range'] * 100:.0f}%")
        el = et["frame"].copy()
        el["estimate band"] = pd.cut(el["estimate"], [-1000, 0, 10, 25, 1000],
                                     labels=["0% or less", "0–10%", "10–25%", "above 25%"])
        g = el.groupby("estimate band", observed=True)["actual"]
        st.dataframe(pd.DataFrame({"IPOs": g.size(), "listed in profit %": g.apply(lambda r: round(100 * (r > 0).mean())),
                                   "avg actual gain %": g.mean().round(1), "median actual gain %": g.median().round(1),
                                   "worst %": g.min().round(1), "best %": g.max().round(1)}).reset_index(),
                     hide_index=True, width="stretch")
        st.caption("Each past IPO is estimated only from IPOs that had listed before it closed. Uses final "
                   "subscription figures, so it is a little optimistic compared with deciding at 3:30 PM.")
        with st.expander("Every tested IPO"):
            st.dataframe(el.drop(columns=["estimate band"]), hide_index=True, width="stretch")

    st.subheader("Test: “Similar past IPOs” estimate")
    test = _similar_test(_listing_sig())
    if not test:
        st.info("Not enough listed IPOs yet (each test needs 20+ IPOs that listed before it).")
    else:
        c = st.columns(3)
        c[0].metric("IPOs tested", test["n"])
        c[1].metric("Rank correlation with actual gain", f"{test['corr']:+.2f}")
        c[2].metric("Listed inside the similar IPOs' range", f"{test['inside']:.0f}%")
        lo = test["frame"].copy()
        lo["similar IPOs' median gain"] = pd.cut(lo["estimate_median"], [-1000, 0, 10, 25, 1000],
                                                  labels=["0% or less", "0–10%", "10–25%", "above 25%"])
        g = lo.groupby("similar IPOs' median gain", observed=True)["actual"]
        st.dataframe(pd.DataFrame({"IPOs": g.size(), "listed in profit %": g.apply(lambda r: round(100 * (r > 0).mean())),
                                   "avg actual gain %": g.mean().round(1), "median actual gain %": g.median().round(1)}
                                  ).reset_index(), hide_index=True, width="stretch")
        st.caption("Each past IPO is compared only with IPOs that had listed before it closed — what the panel "
                   "would have shown you at the time. Uses final subscription figures, so like the main backtest "
                   "it is a little optimistic compared with deciding at 3:30 PM.")
        with st.expander("Every tested IPO"):
            st.dataframe(lo.drop(columns=["similar IPOs' median gain"]), hide_index=True, width="stretch")

    st.subheader("Test: cash-flow and OFS checks (not in the score yet)")
    st.caption("For listed IPOs whose prospectus was read, each check splits them into flagged / not flagged. "
               "**vs band** = listing return minus the average return of IPOs in the same score band: it shows "
               "whether a check tells you something the score doesn't already. A check should earn points "
               "only when both sides have enough IPOs and the flagged side is clearly worse vs band.")
    from analysis.signal_test import check_frame, check_summary
    with get_conn() as conn:
        cf = check_frame(conn)
    if cf.empty:
        st.info("No listed IPOs with a prospectus read yet.")
    else:
        st.dataframe(check_summary(cf), hide_index=True, width="stretch")
        with st.expander(f"IPOs in this test ({len(cf)})"):
            st.dataframe(cf.drop(columns=["ipo_id"]), hide_index=True, width="stretch")

# ---------------------------------------------------------------- Monitor
elif page == "Monitor & logs":
    st.title("Daily monitor")
    st.write("Runs automatically every day via Windows Task Scheduler. You can also run it now.")
    c1, c2 = st.columns(2)
    if c1.button("▶ Run monitor now"):
        import daily_monitor
        with st.spinner("Collecting…"):
            msgs = daily_monitor.run()
        st.code("\n".join(msgs))
    if c2.button("🔄 Update subscription only",
                 help="Fetch the latest subscription figures for IPOs open for bidding. "
                      "Then recalculates scores. Skips backup, other collectors and the daily report."):
        import importlib
        import daily_monitor
        importlib.reload(daily_monitor)   # pick up code changes without restarting the dashboard
        with st.spinner("Fetching subscription…"):
            msgs = daily_monitor.update_subscriptions()
        st.code("\n".join(msgs))
    runs = q("SELECT run_id, started_at, finished_at, status, summary FROM monitor_run ORDER BY run_id DESC LIMIT 20")
    if not runs.empty:
        last = runs.iloc[0]
        if last["status"] == "ok":
            st.success(f"✅ Latest run {last['started_at'].replace('T', ' ')[:16]}: all steps OK")
        else:
            st.warning(f"⚠ Latest run {last['started_at'].replace('T', ' ')[:16]}: {last['status']}")
    st.subheader("Recent runs (history, newest first)")
    show_runs = runs.drop(columns=["summary"]).copy()
    show_runs["status"] = show_runs["status"].map(lambda s: "✅ ok" if s == "ok" else f"⚠ {s}")
    st.dataframe(show_runs.style.apply(
        lambda r: ["background-color: #FFE4E6" if r["status"].startswith("⚠") else "" for _ in r], axis=1),
        hide_index=True, width="stretch")
    failed = runs[runs["status"] != "ok"]
    for r in failed.itertuples():
        errs = [ln for ln in (r.summary or "").splitlines() if "ERROR" in ln]
        with st.expander(f"Why run #{r.run_id} ({r.started_at.replace('T', ' ')[:16]}) failed"):
            st.code("\n".join(errs) or "(no error lines recorded)")
    reports = sorted(config.REPORT_DIR.glob("daily_*.md"), reverse=True)
    if reports:
        st.subheader(f"Latest report ({reports[0].name})")
        st.markdown(reports[0].read_text(encoding="utf-8"))
    if config.LOG_FILE.exists():
        st.subheader("Log (last 80 lines)")
        st.code("\n".join(config.LOG_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()[-80:]))
