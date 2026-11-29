#!/usr/bin/env python3
"""Fetch daily OHLCV bars from Yahoo Finance's public chart endpoint and save them as CSV.

Usage:
    python prices.py AMD SPY --range 5y --out-dir ./stock-playbook/data
    python prices.py AMD --start 2021-01-01 --end 2026-11-27 --out-dir ./data

Writes <out-dir>/<TICKER>_daily.csv with columns
    date,open,high,low,close,adj_close,volume
plus <out-dir>/<TICKER>_splits.json ([{date, numerator, denominator}]) when the range
contains splits, and prints a JSON summary (rows, first/last date, last close, source
URL, warnings) that you can cite as a "Market data" source. Prices are as Yahoo reports
them; adj_close adjusts for splits and dividends, the OHLC columns adjust for splits
only. adj_close can change on a later download (new dividends), so reproduce a run from
the saved CSV, not a fresh fetch. Warnings flag rows with no close and a last bar older
than Yahoo's latest market time.

Other modules read this CSV format, so a CSV exported from any other source works too
as long as it has at least date and close (open/high/low are needed for stops).

Standard library only. If the request fails (rate limit, no network, bad ticker) the
script exits with an error. It never invents or fills in prices.
"""
import argparse
import csv
import datetime as dt
import json
import os
import sys
import urllib.request

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{t}?{q}&interval=1d&events=div%2Csplit&includeAdjustedClose=true"
UA = "Mozilla/5.0 (stock-playbook research script)"


def fetch(ticker, rng=None, start=None, end=None):
    if start:
        p1 = int(dt.datetime.combine(dt.date.fromisoformat(start), dt.time(), dt.timezone.utc).timestamp())
        e = dt.date.fromisoformat(end) + dt.timedelta(days=1) if end else dt.date.today() + dt.timedelta(days=1)
        p2 = int(dt.datetime.combine(e, dt.time(), dt.timezone.utc).timestamp())
        q = f"period1={p1}&period2={p2}"
    else:
        q = f"range={rng or '5y'}"
    url = URL.format(t=ticker, q=q)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    err = data.get("chart", {}).get("error")
    if err:
        raise SystemExit(f"{ticker}: Yahoo error {err}")
    res = data["chart"]["result"][0]
    tz = dt.timezone(dt.timedelta(seconds=res["meta"].get("gmtoffset", 0)))
    ts = res.get("timestamp") or []
    q0 = res["indicators"]["quote"][0]
    adj = (res["indicators"].get("adjclose") or [{}])[0].get("adjclose") or [None] * len(ts)
    rows, dropped = [], 0
    for i, t in enumerate(ts):
        c = q0["close"][i]
        if c is None:
            dropped += 1
            continue
        d = dt.datetime.fromtimestamp(t, tz).date().isoformat()
        rows.append({
            "date": d, "open": q0["open"][i], "high": q0["high"][i], "low": q0["low"][i],
            "close": c, "adj_close": adj[i] if adj[i] is not None else c, "volume": q0["volume"][i],
        })
    if end:
        rows = [r for r in rows if r["date"] <= end]
    splits = []
    for s in (res.get("events", {}).get("splits") or {}).values():
        splits.append({"date": dt.datetime.fromtimestamp(s["date"], tz).date().isoformat(),
                       "numerator": s.get("numerator"), "denominator": s.get("denominator")})
    splits.sort(key=lambda s: s["date"])
    warnings = []
    if dropped:
        warnings.append(f"dropped {dropped} rows with no close")
    rmt = res["meta"].get("regularMarketTime")
    if rmt and rows and not end:
        last_mkt = dt.datetime.fromtimestamp(rmt, tz).date().isoformat()
        if rows[-1]["date"] < last_mkt:
            warnings.append(f"last bar {rows[-1]['date']} is older than the latest market time {last_mkt}; "
                            "the latest session may be missing or still in progress")
    return rows, url, res["meta"].get("currency"), splits, warnings, dropped


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tickers", nargs="+")
    p.add_argument("--range", default="5y", help="1y, 2y, 5y, 10y, max (ignored if --start is given)")
    p.add_argument("--start", default=None)
    p.add_argument("--end", default=None)
    p.add_argument("--out-dir", default=".")
    a = p.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    summary = []
    for t in a.tickers:
        t = t.upper()
        rows, url, cur, splits, warnings, dropped = fetch(t, a.range, a.start, a.end)
        if not rows:
            raise SystemExit(f"{t}: no rows returned")
        path = os.path.join(a.out_dir, f"{t}_daily.csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        item = {
            "ticker": t, "currency": cur, "rows": len(rows), "first": rows[0]["date"], "last": rows[-1]["date"],
            "last_close": round(rows[-1]["close"], 4), "csv": path, "source": url,
            "retrieved": dt.date.today().isoformat(), "dropped_null_rows": dropped, "warnings": warnings,
        }
        if splits:
            sp = os.path.join(a.out_dir, f"{t}_splits.json")
            with open(sp, "w", encoding="utf-8") as f:
                json.dump(splits, f, indent=2)
            item["splits"] = splits
            item["splits_json"] = sp
        summary.append(item)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
