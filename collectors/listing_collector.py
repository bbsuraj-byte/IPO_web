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


def collect_listings(conn) -> list[str]:
    msgs = []
    today = date.today().isoformat()
    # IPOs that have closed and have no listing result yet
    pending = rows(conn, """SELECT * FROM ipo WHERE symbol IS NOT NULL AND close_date IS NOT NULL
                            AND close_date < ? AND ipo_id NOT IN (SELECT ipo_id FROM listing_result)""",
                   (today,))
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
            conn.execute(
                """INSERT OR REPLACE INTO listing_result
                   (ipo_id, listing_date, issue_price, listing_price, listing_day_return_percent,
                    closing_price_day1, close_day1_return_percent, latest_price, latest_price_date,
                    latest_return_percent, source, verification_status, retrieved_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?, 'Yahoo Finance (yfinance)', 'secondary', ?)""",
                (ipo["ipo_id"], ldate, issue, round(float(first["Open"]), 2),
                 _ret(float(first["Open"]), issue), round(float(first["Close"]), 2),
                 _ret(float(first["Close"]), issue), round(float(last["Close"]), 2),
                 df.index[-1].date().isoformat(), _ret(float(last["Close"]), issue), now()))
            conn.execute("UPDATE ipo SET listing_date=COALESCE(listing_date, ?), status='Listed', "
                         "last_updated=? WHERE ipo_id=?", (ldate, now(), ipo["ipo_id"]))
            note = "" if ipo["issue_price"] else " (issue price assumed = upper price band)"
            msgs.append(f"{ipo['symbol']}: listed {ldate}, listing return "
                        f"{_ret(float(first['Open']), issue)}%{note}")
        except Exception as e:
            log.exception("listing fetch failed for %s", ipo["symbol"])
            msgs.append(f"{ipo['symbol']}: ERROR {e}")

    # refresh later performance for recently listed IPOs: one batch request, once per day
    since = (date.today() - timedelta(days=365)).isoformat()
    recent = rows(conn, """SELECT l.*, i.symbol FROM listing_result l JOIN ipo i USING(ipo_id)
                           WHERE i.symbol IS NOT NULL AND l.listing_date >= ?
                           AND COALESCE(substr(l.retrieved_at, 1, 10), '') < ?""", (since, today))
    if recent:
        try:
            import yfinance as yf
            tickers = [f"{r['symbol']}.NS" for r in recent]
            data = yf.download(tickers, period="10d", group_by="ticker", auto_adjust=False,
                               progress=False, threads=True)
            updated = 0
            for r in recent:
                try:
                    closes = data[f"{r['symbol']}.NS"]["Close"].dropna() if len(tickers) > 1 \
                        else data["Close"].dropna()
                except KeyError:
                    continue
                if closes.empty:
                    continue
                last = float(closes.iloc[-1])
                conn.execute("UPDATE listing_result SET latest_price=?, latest_price_date=?, "
                             "latest_return_percent=?, retrieved_at=? WHERE ipo_id=?",
                             (round(last, 2), closes.index[-1].date().isoformat(),
                              _ret(last, r["issue_price"]), now(), r["ipo_id"]))
                updated += 1
            if updated == 0:
                msgs.append(f"ERROR Yahoo Finance returned no prices for {len(recent)} IPOs "
                            "(connection problem?) - will retry next run")
            else:
                msgs.append(f"Latest price refreshed for {updated} of {len(recent)} listed IPO(s)")
        except Exception as e:
            msgs.append(f"ERROR latest-price refresh failed: {e}")
    return msgs
