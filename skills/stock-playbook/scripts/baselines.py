#!/usr/bin/env python3
"""Two baseline methods for the method comparison, from prices.py CSVs.

Usage:
    python baselines.py NVDA AMD MU --ref-date 2026-11-27 --csv-dir ./data \
        --out-json baselines.json --out-md baselines.md
    python baselines.py NVDA AMD MU --ref-date 2026-11-27 --csv-dir ./data \
        --log ./signals/ledger.jsonl --spy-ref-price 728.32 --ref-source "Yahoo Finance daily close" \
        --model claude-opus-5-5 [--methods momentum,bullish]

Inputs: <csv-dir>/<TICKER>_daily.csv and <csv-dir>/SPY_daily.csv (prices.py format; only
date and close are used). --csv TICKER=path overrides one file; --spy-csv overrides SPY's.

baseline-momentum (rule version "baseline-momentum v1"):
    Take the dates that both the ticker CSV and the SPY CSV have, up to and including
    --ref-date; the ref date itself must be one of them. Use the last 21 of those dates
    (20 trading-day returns), d0 .. d20 = ref date.
    r = close(d20) / close(d0) - 1 for the ticker and for SPY (the "close" column, the same
    price basis that ledger.py settles on; dividends are ignored on both sides).
    excess = r_ticker - r_SPY;  excess > +5% bullish, excess < -5% bearish, else neutral
    (excess rounded to 10 decimals before the comparison, so exactly +/-5% is neutral).
    No reading when: there are fewer than 21 common dates (a recent listing), or the 21
    common dates are not the same as the last 21 dates of each CSV up to the ref date (one
    file is missing a session). A window whose length in NYSE trading days (ledger.py
    calendar) is not 20 is flagged, not refused, because unscheduled closures are not in
    that calendar.
baseline-bullish (rule version "baseline-bullish v1"):
    Always bullish. Its hit rate is the share of names that beat SPY, the yardstick for
    every bullish call.
Input errors, not "no reading" (exit 2, nothing computed or logged): a ticker or SPY CSV
is missing or has no close on the ref date (a wrong date, a holiday, or a stale file),
and --log with a ref date that is not an NYSE trading day. Download the file or drop the
ticker; a wrong input must not become a permanent "no reading" call.

--log LEDGER writes one line per ticker and method via ledger.py log (modules
"baseline-momentum" and "baseline-bullish", horizon default 20 NYSE trading days).
Reference closes are read from the CSVs; --spy-ref-price is required and must match the
SPY CSV close on the ref date within 0.01, which guards against a wrong date or file.
A ticker without a reading is logged as reading "none" with the reason (not settleable).
Everything is computed and checked before the first line is written; if a write fails,
the ledger is truncated back to its size before the run.

Outputs JSON on stdout; --out-json writes the same JSON (UTF-8, no BOM; use it instead of
a shell redirect); --out-md writes a Markdown table. Standard library only; deterministic;
never fills a missing price.
"""
import argparse
import csv
import datetime as dt
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ledger  # noqa: E402

LOOKBACK = 20
THRESHOLD = 0.05
VERSIONS = {"momentum": "baseline-momentum v1", "bullish": "baseline-bullish v1"}
MODULES = {"momentum": "baseline-momentum", "bullish": "baseline-bullish"}


class InputError(ValueError):
    pass


def read_closes(path, upto):
    """[(date, close)] sorted, rows up to and including upto with a usable close."""
    out = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        if not rd.fieldnames or "date" not in rd.fieldnames or "close" not in rd.fieldnames:
            raise InputError(f"{path}: expected a CSV with date and close columns")
        for r in rd:
            d, c = (r.get("date") or "").strip(), (r.get("close") or "").strip()
            if not d or not c or d > upto:
                continue
            try:
                v = float(c)
            except ValueError:
                continue
            if v > 0:
                out[d] = v
    return sorted(out.items())


def momentum(tk, spy, ref_date, lookback=LOOKBACK, threshold=THRESHOLD):
    """tk, spy: [(date, close)] up to ref_date. Returns a result dict (reading may be None)."""
    base = {"method": "momentum", "module": MODULES["momentum"], "rule_version": VERSIONS["momentum"],
            "lookback_trading_days": lookback, "threshold": threshold}
    td, sd = dict(tk), dict(spy)
    if ref_date not in td:
        return {**base, "reading": None, "reason": f"no close on {ref_date} in the ticker CSV"}
    if ref_date not in sd:
        return {**base, "reading": None, "reason": f"no close on {ref_date} in the SPY CSV"}
    common = sorted(set(td) & set(sd))
    if len(common) < lookback + 1:
        return {**base, "reading": None, "reason": f"only {len(common)} common dates up to {ref_date}; need {lookback + 1}"}
    win = common[-(lookback + 1):]
    if [d for d, _ in tk[-(lookback + 1):]] != win or [d for d, _ in spy[-(lookback + 1):]] != win:
        return {**base, "reading": None,
                "reason": "the ticker and SPY CSVs do not have the same last 21 sessions (a session is missing in one file)"}
    r = td[win[-1]] / td[win[0]] - 1
    rs = sd[win[-1]] / sd[win[0]] - 1
    ex = r - rs
    exr = round(ex, 10)  # so that exactly +/-5% (e.g. 105 / 100 - 1) is neutral despite float noise
    reading = "bullish" if exr > threshold else "bearish" if exr < -threshold else "neutral"
    flags = []
    n = 0
    d = dt.date.fromisoformat(win[0])
    end = dt.date.fromisoformat(win[-1])
    while d < end:
        d += dt.timedelta(days=1)
        n += ledger.is_trading_day(d)
    if n != lookback:
        flags.append(f"window {win[0]}..{win[-1]} spans {n} NYSE trading days by the ledger.py calendar, not {lookback}")
    return {**base, "reading": reading, "start_date": win[0], "ref_date": win[-1],
            "start_close": td[win[0]], "ref_close": td[win[-1]], "spy_start_close": sd[win[0]], "spy_ref_close": sd[win[-1]],
            "return": r, "spy_return": rs, "excess": ex, "flags": flags,
            "rule": f"excess 20-day return vs SPY > +{threshold:.0%} bullish, < -{threshold:.0%} bearish, else neutral"}


def bullish(tk, ref_date):
    base = {"method": "bullish", "module": MODULES["bullish"], "rule_version": VERSIONS["bullish"],
            "rule": "always bullish"}
    td = dict(tk)
    if ref_date not in td:
        return {**base, "reading": None, "reason": f"no close on {ref_date} in the ticker CSV"}
    return {**base, "reading": "bullish", "ref_date": ref_date, "ref_close": td[ref_date]}


def run(tickers, ref_date, csvs, spy_csv, methods=("momentum", "bullish")):
    try:
        dt.date.fromisoformat(ref_date)
    except ValueError:
        raise InputError(f"--ref-date must be YYYY-MM-DD, got {ref_date!r}")
    if not os.path.exists(spy_csv):
        raise InputError(f"SPY CSV not found: {spy_csv}")
    spy = read_closes(spy_csv, ref_date)
    spy_close = dict(spy).get(ref_date)
    # Operator errors (wrong date or file, stale download) stop the run; they are never logged as "no reading".
    errors = [] if spy_close is not None else [f"SPY CSV {spy_csv} has no close on {ref_date}"]
    series = {}
    for t in tickers:
        path = csvs[t]
        if not os.path.exists(path):
            errors.append(f"{t}: CSV not found: {path}")
            continue
        series[t] = read_closes(path, ref_date)
        if ref_date not in dict(series[t]):
            errors.append(f"{t}: no close on {ref_date} in {path}")
    if errors:
        raise InputError("; ".join(errors) + " (wrong --ref-date, a market holiday, or a missing / stale CSV; "
                         "download it with prices.py or drop the ticker)")
    rows = []
    for t in tickers:
        tk = series[t]
        res = {"ticker": t, "csv": os.path.abspath(csvs[t]), "results": []}
        for m in methods:
            res["results"].append(momentum(tk, spy, ref_date) if m == "momentum" else bullish(tk, ref_date))
        rows.append(res)
    return {"ref_date": ref_date, "spy_csv": os.path.abspath(spy_csv), "spy_close_on_ref_date": spy_close,
            "methods": list(methods), "tickers": rows,
            "note": "Baselines for the method comparison; readings are relative to SPY over 20 NYSE trading days."}


def _r(x, nd=6):
    return None if x is None else round(x, nd)


def log_all(res, a):
    if a.spy_ref_price is None:
        raise InputError("--log needs --spy-ref-price (checked against the SPY CSV close on the ref date)")
    if not ledger.is_trading_day(dt.date.fromisoformat(res["ref_date"])):
        raise InputError(f"--log: {res['ref_date']} is not an NYSE trading day (ledger.py calendar); nothing logged")
    spy = res["spy_close_on_ref_date"]
    if spy is None:
        raise InputError(f"--log: the SPY CSV has no close on {res['ref_date']}")
    if abs(spy - a.spy_ref_price) > 0.01:
        raise InputError(f"--spy-ref-price {a.spy_ref_price} does not match the SPY CSV close {spy:.4f} on {res['ref_date']}")
    cmds = []
    for row in res["tickers"]:
        for r in row["results"]:
            detail = {"rule_version": r["rule_version"], "rule": r.get("rule"),
                      "csv": os.path.basename(row["csv"]), "spy_csv": os.path.basename(res["spy_csv"])}
            cmd = [sys.executable, os.path.join(HERE, "ledger.py"), "log", "--ledger", a.log, "--module", r["module"],
                   "--ticker", row["ticker"], "--horizon", str(a.horizon), "--ref-date", res["ref_date"]]
            if r["reading"] is None:
                detail["reason"] = r["reason"]
                cmd += ["--reading", "none", "--reason", r["reason"]]
            else:
                if r["method"] == "momentum":
                    detail.update({k: _r(r[k]) for k in ("return", "spy_return", "excess")})
                    detail.update({"start_date": r["start_date"], "start_close": r["start_close"],
                                   "spy_start_close": r["spy_start_close"], "flags": r["flags"]})
                detail["reference_closes_checked"] = (f"{row['ticker']} close {r['ref_close']} and SPY close {spy} on "
                                                      f"{res['ref_date']} read from the CSVs; SPY matches --spy-ref-price")
                cmd += ["--reading", r["reading"], "--ref-price", str(round(r["ref_close"], 4)),
                        "--spy-ref-price", str(round(a.spy_ref_price, 4))]
            cmd += ["--detail", json.dumps(detail)]
            if a.ref_source:
                cmd += ["--ref-source", a.ref_source]
            if a.model:
                cmd += ["--model", a.model]
            cmds.append((row["ticker"], r["module"], cmd))
    led = os.path.abspath(a.log)
    os.makedirs(os.path.dirname(led), exist_ok=True)
    size = os.path.getsize(led) if os.path.exists(led) else 0
    with open(led, "ab"):
        pass
    written = []
    try:
        for t, mod, cmd in cmds:
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
            if p.returncode != 0:
                raise InputError(f"ledger.py failed for {t} {mod}: {p.stderr.strip()}")
            written.append(json.loads(p.stdout))
    except Exception:
        with open(led, "r+b") as f:
            f.truncate(size)
        raise
    return {"ledger": a.log, "lines_written": len(written), "spy_ref_price": a.spy_ref_price, "horizon_days": a.horizon}


def _fp(x):
    return "n/a" if x is None else f"{x * 100:+.2f}%"


def to_markdown(res):
    L = [f"# Baselines on {res['ref_date']} (vs SPY, 20 NYSE trading days)", "",
         "| Ticker | Method | Reading | 20-day return | SPY 20-day | Excess | Note |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in res["tickers"]:
        for r in row["results"]:
            note = r.get("reason") or "; ".join(r.get("flags") or []) or ""
            L.append(f"| {row['ticker']} | {r['module']} | {r['reading'] or 'no reading'} | {_fp(r.get('return'))} | "
                     f"{_fp(r.get('spy_return'))} | {_fp(r.get('excess'))} | {note} |")
    L += ["", "Rules: baseline-momentum v1: excess > +5% bullish, < -5% bearish, else neutral, on close-to-close "
          "returns over the last 21 common sessions; baseline-bullish v1: always bullish.", ""]
    return "\n".join(L)


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tickers", nargs="+")
    p.add_argument("--ref-date", required=True)
    p.add_argument("--csv-dir", default=".")
    p.add_argument("--csv", action="append", default=[], help="TICKER=path override")
    p.add_argument("--spy-csv")
    p.add_argument("--methods", default="momentum,bullish", help="comma list of momentum, bullish")
    p.add_argument("--out", "--out-json", dest="out")
    p.add_argument("--out-md")
    p.add_argument("--log", metavar="LEDGER")
    p.add_argument("--spy-ref-price", type=float)
    p.add_argument("--ref-source")
    p.add_argument("--model")
    p.add_argument("--horizon", type=int, default=20)
    a = p.parse_args(argv)
    try:
        methods = tuple(m.strip() for m in a.methods.split(",") if m.strip())
        bad = [m for m in methods if m not in VERSIONS]
        if bad or not methods:
            raise InputError(f"--methods: unknown {bad}; use momentum, bullish")
        tickers = []
        for t in a.tickers:
            t = t.upper()
            if t not in tickers:
                tickers.append(t)
        over = {}
        for x in a.csv:
            if "=" not in x:
                raise InputError("--csv must look like TICKER=path")
            k, v = x.split("=", 1)
            over[k.strip().upper()] = v
        csvs = {t: over.get(t, os.path.join(a.csv_dir, f"{t}_daily.csv")) for t in tickers}
        spy_csv = a.spy_csv or os.path.join(a.csv_dir, "SPY_daily.csv")
        res = run(tickers, a.ref_date, csvs, spy_csv, methods)
        if a.out_md:
            with open(a.out_md, "w", encoding="utf-8") as f:
                f.write(to_markdown(res))
            res["markdown_written"] = a.out_md
        if a.log:
            res["ledger"] = log_all(res, a)
    except (InputError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    text = json.dumps(res, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
