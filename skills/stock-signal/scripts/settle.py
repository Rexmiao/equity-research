#!/usr/bin/env python3
"""Score past stock-signal calls against SPY.

Usage:
    python settle.py ledger.jsonl prices.json [--out settled.jsonl]

prices.json: closing prices you looked up and can cite, keyed by ticker then date.
    {
      "NVDA": {"2026-12-28": 190.10, "2026-12-29": 188.00},
      "SPY":  {"2026-12-28": 655.50, "2026-12-29": 654.10}
    }
Start prices come from the ledger (ref_price, spy_ref_price, recorded at call time).
End date = the first date on or after settle_after that has a close for BOTH the
ticker and SPY, so the two returns always cover the same window.

Scoring (all views are relative to SPY):
    excess = ticker return - SPY return
    "Leaning bullish" is a hit if excess > 0; "Leaning bearish" is a hit if excess < 0.
    "Neutral", "Split" and "Insufficient" are listed but not scored.

Standard library only. Small samples prove nothing.
"""
import argparse
import datetime as dt
import json
import os
import sys


def load_prices(path):
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    prices = {}
    for ticker, series in raw.items():
        clean = {}
        for d, px in series.items():
            try:
                clean[dt.date.fromisoformat(d)] = float(px)
            except (TypeError, ValueError):
                print(f"warning: skipped bad price {ticker} {d}={px!r}", file=sys.stderr)
        prices[ticker.upper()] = clean
    return prices


def common_end(t_series, s_series, settle_after):
    target = dt.date.fromisoformat(settle_after)
    for d in sorted(set(t_series) & set(s_series)):
        if d >= target:
            return d
    return None


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ledger")
    p.add_argument("prices")
    p.add_argument("--out", default=None)
    a = p.parse_args()

    prices = load_prices(a.prices)
    spy = prices.get("SPY", {})
    today = dt.date.today()
    out_path = a.out or os.path.join(os.path.dirname(os.path.abspath(a.ledger)), "settled.jsonl")

    results, pending, unsettleable, missing = [], 0, 0, []
    with open(a.ledger, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            e = json.loads(line)
            if not e.get("settleable") or not e.get("settle_after"):
                unsettleable += 1
                continue
            if dt.date.fromisoformat(e["settle_after"]) > today:
                pending += 1
                continue
            series = prices.get(e["ticker"].upper(), {})
            end = common_end(series, spy, e["settle_after"])
            if end is None:
                missing.append(f'{e["ticker"]} {e["ref_date"]}: need closes for ticker and SPY on/after {e["settle_after"]}')
                continue
            r = series[end] / float(e["ref_price"]) - 1
            rs = spy[end] / float(e["spy_ref_price"]) - 1
            excess = r - rs
            label = e["summary"]["label"]
            if label == "Leaning bullish":
                outcome = "hit" if excess > 0 else "miss"
            elif label == "Leaning bearish":
                outcome = "hit" if excess < 0 else "miss"
            else:
                outcome = "not scored"
            results.append({
                "ticker": e["ticker"], "ref_date": e["ref_date"], "end_date": end.isoformat(),
                "label": label, "model": e.get("model"),
                "return": round(r, 4), "spy_return": round(rs, 4), "excess": round(excess, 4),
                "outcome": outcome,
            })

    with open(out_path, "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    scored = [r for r in results if r["outcome"] in ("hit", "miss")]
    hits = sum(r["outcome"] == "hit" for r in scored)
    print(json.dumps({
        "settled": len(results),
        "scored": len(scored),
        "hits": hits,
        "misses": len(scored) - hits,
        "pending": pending,
        "unsettleable": unsettleable,
        "missing_prices": missing,
        "written_to": out_path,
        "caution": "Report hits as a count with the sample size. A handful of calls proves nothing; dozens across different market conditions are needed.",
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
