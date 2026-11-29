#!/usr/bin/env python3
"""Log a playbook result as a scoreable call versus SPY, and settle past calls.

Only modules that end in a directional reading log calls (factor-rank; dcf, the
rule-based `dcf.py auto`; dcf-manual, `dcf.py value` with judgment inputs; and the
baselines.py baselines baseline-momentum / baseline-bullish).
Settle a ledger shared with stock-signal with this script, not stock-signal's settle.py:
only these settled lines carry "source", which compare.py needs.
The ledger line has the same shape as the stock-signal skill's ledger, plus
"source_skill" and "module", so both skills can share one ledger and be compared later.
compare.py summarises readings, agreement and settled results per method.

Log:
    python ledger.py log --ledger ./stock-playbook/ledger.jsonl --module dcf --ticker MU \
        --reading bullish --horizon 20 --ref-date 2026-11-27 --ref-price 646.95 \
        --spy-ref-price 728.32 --ref-source "Yahoo Finance daily close" --model claude-opus-5-5 \
        --detail '{"base_value_per_share": 700, "margin_of_safety": 0.08}'

    --reading is bullish | neutral | bearish versus SPY, decided by the module's fixed
    rule (never by the writer's judgment). It maps to the stock-signal labels
    "Leaning bullish" / "Neutral" / "Leaning bearish".
    --reading none --reason "<why>" records that the method gave no reading (for example
    missing data); the line is labelled "No reading" and is never settleable.

    settle_after = the reference date plus --horizon NYSE trading days (weekends and the
    regular NYSE full-day holidays are skipped: New Year's Day, MLK Day, Presidents' Day,
    Good Friday, Memorial Day, Juneteenth from 2022, Independence Day, Labor Day,
    Thanksgiving, Christmas, with Saturday->Friday and Sunday->Monday observance; New
    Year's Day falling on a Saturday is not observed on the prior Friday, as NYSE does).
    Unscheduled closures (for example national days of mourning) are not known in
    advance; settle uses the first close on or after settle_after that exists for both.

Settle:
    python ledger.py settle --ledger ./stock-playbook/ledger.jsonl --prices prices.json
    prices.json: {"MU": {"2026-12-28": 700.1}, "SPY": {"2026-12-28": 735.0}}
    End date = first date on or after settle_after with closes for both the ticker and
    SPY. Bullish is a hit if the ticker beat SPY, bearish if it lagged; neutral is not
    scored. Results are grouped by source_skill / module (stock-signal lines without
    those fields count as "stock-signal/four-factor").

Standard library only. Prints first, then writes, so a console encoding problem
cannot leave a half-logged call.
"""
import argparse
import datetime as dt
import json
import math
import os
import sys
from collections import defaultdict

LABEL = {"bullish": "Leaning bullish", "neutral": "Neutral", "bearish": "Leaning bearish"}


def _easter(y):
    """Gregorian Easter Sunday (anonymous algorithm)."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(y, month, day)


def _nth_weekday(y, month, weekday, n):
    d = dt.date(y, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def _last_weekday(y, month, weekday):
    d = dt.date(y + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - weekday) % 7)


def _observed(d):
    if d.weekday() == 5:
        return d - dt.timedelta(days=1)
    if d.weekday() == 6:
        return d + dt.timedelta(days=1)
    return d


def nyse_holidays(y):
    h = set()
    ny = dt.date(y, 1, 1)
    if ny.weekday() != 5:  # NYSE does not observe a Saturday New Year's Day on Dec 31
        h.add(_observed(ny))
    h.add(_nth_weekday(y, 1, 0, 3))          # MLK Day
    h.add(_nth_weekday(y, 2, 0, 3))          # Presidents' Day
    h.add(_easter(y) - dt.timedelta(days=2))  # Good Friday
    h.add(_last_weekday(y, 5, 0))            # Memorial Day
    if y >= 2022:
        h.add(_observed(dt.date(y, 6, 19)))  # Juneteenth
    h.add(_observed(dt.date(y, 7, 4)))       # Independence Day
    h.add(_nth_weekday(y, 9, 0, 1))          # Labor Day
    h.add(_nth_weekday(y, 11, 3, 4))         # Thanksgiving
    h.add(_observed(dt.date(y, 12, 25)))     # Christmas
    return h


def is_trading_day(d):
    return d.weekday() < 5 and d not in nyse_holidays(d.year)


def add_trading_days(start, n):
    d, added = start, 0
    while added < n:
        d += dt.timedelta(days=1)
        if is_trading_day(d):
            added += 1
    return d


def _read_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def cmd_log(a):
    reading = a.reading.strip().lower()
    if reading in ("none", "no reading", "no-reading"):
        reading = "none"
        if not (a.reason or "").strip():
            raise SystemExit("--reading none needs --reason (why the method gave no reading)")
    elif reading not in LABEL:
        raise SystemExit("--reading must be bullish, neutral, bearish or none")
    if a.horizon <= 0:
        raise SystemExit("--horizon must be positive")
    for name in ("ref_price", "spy_ref_price"):
        v = getattr(a, name)
        if v is not None and (not math.isfinite(v) or v <= 0):
            raise SystemExit(f"--{name.replace('_', '-')} must be a positive finite number")
    detail = json.loads(a.detail) if a.detail else None
    settle_after = add_trading_days(dt.date.fromisoformat(a.ref_date), a.horizon).isoformat() if a.ref_date else None
    settleable = None not in (a.ref_date, a.ref_price, a.spy_ref_price) and reading != "none"
    summary = {"label": LABEL.get(reading, "No reading"), "reading": reading}
    if reading == "none":
        summary["reason"] = a.reason.strip()
    entry = {
        "logged_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "source_skill": "stock-playbook",
        "module": a.module,
        "ticker": a.ticker.upper(),
        "horizon_days": a.horizon,
        "horizon_basis": "NYSE trading days",
        "benchmark": "SPY",
        "ref_date": a.ref_date,
        "ref_price": a.ref_price,
        "spy_ref_price": a.spy_ref_price,
        "ref_source": a.ref_source,
        "settle_after": settle_after,
        "settleable": settleable,
        "model": a.model,
        "summary": summary,
        "detail": detail,
    }
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    os.makedirs(os.path.dirname(os.path.abspath(a.ledger)), exist_ok=True)
    with open(a.ledger, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def cmd_settle(a):
    raw = _read_json(a.prices)
    warnings = []
    prices = {}
    for t, s in raw.items():
        clean = {}
        for d, p in s.items():
            try:
                v = float(p)
                day = dt.date.fromisoformat(d)
            except (TypeError, ValueError):
                warnings.append(f"skipped bad price {t} {d}={p!r}")
                continue
            if not math.isfinite(v) or v <= 0:
                warnings.append(f"skipped non-positive or non-finite price {t} {d}={p!r}")
                continue
            clean[day] = v
        prices[t.upper()] = clean
    spy = prices.get("SPY", {})
    today = dt.date.today()
    results, pending, unsettleable, missing = [], 0, 0, []
    with open(a.ledger, encoding="utf-8-sig") as f:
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
            target = dt.date.fromisoformat(e["settle_after"])
            end = next((d for d in sorted(set(series) & set(spy)) if d >= target), None)
            if end is None:
                missing.append(f'{e["ticker"]} {e["ref_date"]}: need closes for ticker and SPY on/after {e["settle_after"]}')
                continue
            r = series[end] / float(e["ref_price"]) - 1
            rs = spy[end] / float(e["spy_ref_price"]) - 1
            ex = r - rs
            label = e["summary"]["label"]
            outcome = ("hit" if ex > 0 else "miss") if label == "Leaning bullish" else \
                      ("hit" if ex < 0 else "miss") if label == "Leaning bearish" else "not scored"
            results.append({"source": f'{e.get("source_skill", "stock-signal")}/{e.get("module", "four-factor")}',
                            "ticker": e["ticker"], "ref_date": e["ref_date"], "end_date": end.isoformat(),
                            "label": label, "return": round(r, 4), "spy_return": round(rs, 4),
                            "excess": round(ex, 4), "outcome": outcome})
    groups = defaultdict(lambda: {"scored": 0, "hits": 0, "not_scored": 0})
    for r in results:
        g = groups[r["source"]]
        if r["outcome"] == "not scored":
            g["not_scored"] += 1
        else:
            g["scored"] += 1
            g["hits"] += r["outcome"] == "hit"
    out_path = a.out or os.path.join(os.path.dirname(os.path.abspath(a.ledger)), "settled.jsonl")
    print(json.dumps({"by_source": groups, "pending": pending, "unsettleable": unsettleable,
                      "missing_prices": missing, "warnings": warnings, "written_to": out_path,
                      "caution": "Report hits as counts with the sample size. A handful of calls proves nothing."},
                     ensure_ascii=False, indent=2))
    with open(out_path, "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("log")
    l.add_argument("--ledger", required=True)
    l.add_argument("--module", required=True)
    l.add_argument("--ticker", required=True)
    l.add_argument("--reading", required=True)
    l.add_argument("--horizon", type=int, default=20, help="NYSE trading days")
    l.add_argument("--ref-date")
    l.add_argument("--ref-price", type=float)
    l.add_argument("--spy-ref-price", type=float)
    l.add_argument("--ref-source")
    l.add_argument("--model")
    l.add_argument("--detail", help="JSON object with the module's key numbers")
    l.add_argument("--reason", help="required with --reading none: why there is no reading")
    s = sub.add_parser("settle")
    s.add_argument("--ledger", required=True)
    s.add_argument("--prices", required=True)
    s.add_argument("--out")
    a = p.parse_args()
    cmd_log(a) if a.cmd == "log" else cmd_settle(a)


if __name__ == "__main__":
    main()
