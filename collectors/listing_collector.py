"""Listing-day and later prices via Yahoo Finance (yfinance), NSE symbol + '.NS'.

Listing day = first trading day on/after the IPO close date with price data.
Listing price = that day's open; day-1 close also stored. Later performance
(latest price) is refreshed for IPOs listed in the last 365 days and kept
separate from the listing-day return.
Secondary source - verify important numbers against NSE/BSE.
"""
import logging
from datetime import date, datetime, timedelta

from database import now, rows

log = logging.getLogger(__name__)


def _history(symbol, start, end=None):
    import yfinance as yf
    t = yf.Ticker(f"{symbol}.NS")
    df = t.history(start=start, end=end, auto_adjust=False)
    return df if df is not None and not df.empty else None


def _ret(price, base):
    return round(100 * (price - base) / base, 2) if price and base else None


def _listing_open(symbol, df):
    """Listing-day open price. Yahoo's daily bar sometimes shows Open = 0 on the
    listing day (the price is set in the special pre-open session). In that case
    use the first 5-minute bar with trades, which is the pre-open price.
    Returns None if no valid price is found (the next run tries again)."""
    o = float(df.iloc[0]["Open"])
    if o == o and o > 0:          # o == o filters NaN
        return o
    try:
        import yfinance as yf
        d0 = df.index[0].date()
        intra = yf.Ticker(f"{symbol}.NS").history(
            start=d0.isoformat(), end=(d0 + timedelta(days=1)).isoformat(),
            interval="5m", auto_adjust=False)
        if intra is not None and not intra.empty:
            traded = intra[(intra["Volume"] > 0) & (intra["Open"] > 0)]
            if not traded.empty:
                return float(traded.iloc[0]["Open"])
    except Exception:
        log.exception("intraday listing price fetch failed for %s", symbol)
    return None


def collect_listings(conn) -> list[str]:
    msgs = []
    today = date.today().isoformat()
    # IPOs that have closed and have no listing result yet, plus recent listings whose
    # listing price is still missing (bad data from the source on listing day)
    retry_since = (date.today() - timedelta(days=30)).isoformat()
    pending = rows(conn, """SELECT * FROM ipo WHERE symbol IS NOT NULL AND close_date IS NOT NULL
                            AND close_date < ? AND (ipo_id NOT IN (SELECT ipo_id FROM listing_result)
                              OR ipo_id IN (SELECT ipo_id FROM listing_result
                                            WHERE COALESCE(listing_price, 0) <= 0
                                            AND listing_date >= ?))""",
                   (today, retry_since))
    for ipo in pending:
        try:
            if ipo["listing_date"] and ipo["listing_date"] > today:
                msgs.append(f"{ipo['symbol']}: lists on {ipo['listing_date']}")
                continue
            start = ipo["listing_date"] or (date.fromisoformat(ipo["close_date"]) + timedelta(days=1)).isoformat()
            df = _history(ipo["symbol"], start)
            if df is None:
                msgs.append(f"{ipo['symbol']}: not listed yet / no price data")
                continue
            first = df.iloc[0]
            ldate = df.index[0].date().isoformat()
            issue = ipo["issue_price"] or ipo["price_band_high"]
            last = df.iloc[-1]
            lopen = _listing_open(ipo["symbol"], df)
            conn.execute(
                """INSERT OR REPLACE INTO listing_result
                   (ipo_id, listing_date, issue_price, listing_price, listing_day_return_percent,
                    closing_price_day1, close_day1_return_percent, latest_price, latest_price_date,
                    latest_return_percent, source, verification_status, retrieved_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?, 'Yahoo Finance (yfinance)', 'secondary', ?)""",
                (ipo["ipo_id"], ldate, issue, round(lopen, 2) if lopen else None,
                 _ret(lopen, issue), round(float(first["Close"]), 2),
                 _ret(float(first["Close"]), issue), round(float(last["Close"]), 2),
                 df.index[-1].date().isoformat(), _ret(float(last["Close"]), issue), now()))
            conn.execute("UPDATE ipo SET listing_date=COALESCE(listing_date, ?), status='Listed', "
                         "last_updated=? WHERE ipo_id=?", (ldate, now(), ipo["ipo_id"]))
            note = "" if ipo["issue_price"] else " (issue price assumed = upper price band)"
            if lopen is None:
                msgs.append(f"{ipo['symbol']}: listed {ldate}, but the source has no valid listing "
                            f"price yet - will retry next run")
            else:
                msgs.append(f"{ipo['symbol']}: listed {ldate}, listing return "
                            f"{_ret(lopen, issue)}%{note}")
        except Exception as e:
            log.exception("listing fetch failed for %s", ipo["symbol"])
            msgs.append(f"{ipo['symbol']}: ERROR {e}")

    # refresh later performance for recently listed IPOs: one batch request, then a per-stock retry
    # for any the batch left behind. Runs once before the close and once after it (so the 5:30 PM
    # run picks up that day's closing price).
    since = (date.today() - timedelta(days=365)).isoformat()
    after_close = datetime.now().strftime("%H:%M") >= "15:45"
    cutoff = f"{today}T15:45" if after_close else today
    recent = rows(conn, """SELECT l.*, i.symbol FROM listing_result l JOIN ipo i USING(ipo_id)
                           WHERE i.symbol IS NOT NULL AND l.listing_date >= ?
                           AND COALESCE(l.retrieved_at, '') < ?""", (since, cutoff))
    if recent:
        try:
            import pandas as pd
            import yfinance as yf
            tickers = [f"{r['symbol']}.NS" for r in recent]
            data = yf.download(tickers, period="10d", group_by="ticker", auto_adjust=False,
                               progress=False, threads=True)

            def batch_closes(sym):
                try:
                    s = data[f"{sym}.NS"]["Close"] if len(tickers) > 1 else data["Close"]
                    return s.dropna()
                except KeyError:
                    return pd.Series(dtype=float)

            found = {r["symbol"]: batch_closes(r["symbol"]) for r in recent}
            newest = max((s.index[-1] for s in found.values() if not s.empty), default=None)
            retried = 0
            for sym, s in found.items():      # the batch often returns stale rows for some stocks
                if newest is not None and (s.empty or s.index[-1] < newest):
                    one = _history(sym, (date.today() - timedelta(days=12)).isoformat())
                    if one is not None and not one["Close"].dropna().empty:
                        c1 = one["Close"].dropna()
                        c1.index = c1.index.tz_localize(None) if c1.index.tz is not None else c1.index
                        found[sym] = c1
                        retried += 1
            updated = stale = 0
            newest_day = newest.date() if newest is not None else None
            for r in recent:
                closes = found[r["symbol"]]
                if closes.empty:
                    continue
                last, last_day = float(closes.iloc[-1]), closes.index[-1].date()
                fresh = newest_day is None or last_day >= newest_day
                # stale even after the retry: store the price but leave retrieved_at so the next run tries again
                conn.execute("UPDATE listing_result SET latest_price=?, latest_price_date=?, "
                             "latest_return_percent=?" + (", retrieved_at=?" if fresh else "") + " WHERE ipo_id=?",
                             (round(last, 2), last_day.isoformat(), _ret(last, r["issue_price"]),
                              *((now(),) if fresh else ()), r["ipo_id"]))
                updated += 1
                stale += 0 if fresh else 1
            if updated == 0:
                msgs.append(f"ERROR Yahoo Finance returned no prices for {len(recent)} IPOs "
                            "(connection problem?) - will retry next run")
            else:
                msgs.append(f"Latest price refreshed for {updated} of {len(recent)} listed IPO(s)"
                            + (f" (as of {newest_day})" if newest_day else "")
                            + (f"; {retried} re-fetched one by one" if retried else "")
                            + (f"; {stale} still behind, retried next run" if stale else ""))
        except Exception as e:
            msgs.append(f"ERROR latest-price refresh failed: {e}")
    return msgs
