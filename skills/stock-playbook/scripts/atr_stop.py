#!/usr/bin/env python3
"""ATR trailing stop (chandelier style, long side): today's rule level, or a historical test.

Usage:
    # (a) level: the rule's stop for the next session, and its path since entry
    python atr_stop.py level --csv data/AMD_daily.csv --entry-date 2026-06-01 --k 3 --period 22
    python atr_stop.py level --csv data/AMD_daily.csv            # entry = latest close
    # (b) test: ATR stop vs no stop (hold H days) vs fixed % stop, over a k x period grid
    python atr_stop.py test --csv data/AMD_daily.csv --adjust --entries trend:50 \
        --k 1.5,2,3,4 --period 14,22 --hold 60 --fixed-pct 8,15 --whipsaw-days 20 \
        --cost-bps 10 --split-date 2021-11-29 --out-md out.md --chart out.png
    python atr_stop.py test --csv data/SPY_daily.csv --entries every:20
    python atr_stop.py test --csv data/AMD_daily.csv --entries-csv my_trades.csv
  Bare test-mode defaults: --entries trend:50, dividend adjustment on (--no-adjust turns it off),
  no split date. Level mode is unadjusted unless --adjust is given.

Input CSV (the format scripts/prices.py writes; extra columns are ignored):
    date,open,high,low,close,adj_close,volume
    2026-11-25,410.1,418.0,405.2,415.3,415.3,31000000
  Required: date (YYYY-MM-DD, strictly ascending), open, high, low, close (> 0, high >= low).
  adj_close is needed only with adjustment on, which multiplies open/high/low/close of each bar
  by f = adj_close/close so a test includes dividends. Without it OHLC are as the CSV gives them
  (Yahoo: split-adjusted, not dividend-adjusted).
Entries CSV (--entries-csv): entry_date (or date) required; entry_price optional (default the
  bar's close, or open if timing=open); timing optional, "close" (default) or "open".
    entry_date,entry_price
    2024-03-04,205.10
  A supplied entry_price (and level mode's --entry-price) is taken as a quoted price and, when
  adjustment is on, multiplied by that bar's factor f so it is on the same basis as the bars.
  A price outside the bar's low-high range (+-0.1%) is kept but warned about.

Rules and formulas:
  True range  TR_t = max(H_t - L_t, |H_t - C_{t-1}|, |L_t - C_{t-1}|); TR_0 = H_0 - L_0
              (the first bar has no prior close).
  Wilder ATR  ATR_{n-1} = mean(TR_0..TR_{n-1}); then ATR_t = (ATR_{t-1} * (n-1) + TR_t) / n
              (Wilder's RMA, an EMA with alpha = 1/n). --atr-method simple: ATR_t = mean of the
              last n TRs. ATR is undefined before bar n-1 (warm-up).
  Anchor      A = highest high since entry (--anchor high, default) or highest close
              (--anchor close). Close-timed entry: A starts at max(entry price, close) (the bar's
              high may predate the fill). Open-timed entry: A starts at the entry price and the
              entry bar's high (or close) is added after that bar's low has been checked.
  Stop        Close-timed entry: first active on bar e+1; no exit on the entry bar.
              Open-timed entry: active from the fill, S_e = entry price - k * ATR_{e-1} (known
              before the open; needs ATR on bar e-1). On every later bar t, using only data
              through bar t-1: S_t = max(S_{t-1}, A_{t-1} - k * ATR_{t-1}); it only ratchets up.
  Exit        open_t < S_t -> exit at open_t (gap through the stop); else low_t <= S_t -> exit
              at S_t; else hold and update A with bar t. On an open-timed entry bar only the
              touch rule applies (the fill was the open). Same-bar ordering is never assumed in
              the trade's favour: a bar's high is added to A only after its low has been checked.
              A stop <= 0 is reported as "no effective stop" in level mode.
  Fixed stop  S = entry price * (1 - p/100), same gap/touch rule and same entry-bar timing.
  Time exit   test mode: every strategy also exits at the close of bar entry+H if still open,
              so all compare over the same horizon. level mode has no time exit.
  Entries     test mode signals are evaluated at a close and filled at the next open
              (--fill next_open, default) or at that close (--fill close).
              every:N = a signal every N bars from the first bar with ATR; trend:M = close
              crosses above its M-day SMA (close_t > SMA_t and close_{t-1} <= SMA_{t-1}).
              Trades may overlap; only entries with H full bars after them are kept, so every
              strategy is scored on the same entries.
  Return      exit / entry - 1 - cost_bps/10000 (round trip). Cash while flat earns 0%; the
              JSON and tables also give the stdev of trade returns and the mean return per bar
              held (sum of returns / sum of bars held), since stopped trades are in the market
              for fewer days than the hold baseline.
  MAE         min over held bars of (adverse price / entry - 1), where adverse price is the
              bar's low, or the exit price on a stop-exit bar; the entry bar counts only for
              open-timed entries.
  Whipsaw     a stop exit at bar x is a whipsaw if any close in bars x+1..x+W exceeds the exit
              price (W = --whipsaw-days); "back above entry" if any close in that window exceeds
              the entry price. The exit bar's own close is not counted. Exits without W bars
              after them are not evaluable. Markdown marks cells with fewer than 30 trades or
              30 evaluable exits with "*" (fragile).
  Overlap     test mode reports how many entries start fewer than H bars after the previous
              one and the most trades open at once under the H-day hold.
  Gaps        data_check lists the three largest open-versus-prior-close gaps down.

Outputs: JSON to stdout (inputs, data check, results); --out-md writes the tables as Markdown;
--chart writes a PNG only if matplotlib can be imported. Levels are rule outputs, not advice.
Deterministic, standard library only; never fills in missing data.
"""
import argparse
import csv
import datetime as dt
import json
import math
import os
import statistics
import sys

VERSION = "1.1"


# ---------------------------------------------------------------- data

class DataError(ValueError):
    pass


def _num(v, field, date):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise DataError(f"{date}: {field} is not a number: {v!r}")
    if not math.isfinite(x) or x <= 0:
        raise DataError(f"{date}: {field} must be a positive number, got {v!r}")
    return x


def load_bars(path, adjust=False):
    """Read an OHLC CSV. Returns (bars, check) where bars is a list of dicts."""
    if not os.path.isfile(path):
        raise DataError(f"CSV not found: {path}")
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise DataError(f"{path}: no rows")
    cols = {c.strip().lower() for c in rows[0].keys() if c}
    need = {"date", "open", "high", "low", "close"} | ({"adj_close"} if adjust else set())
    miss = sorted(need - cols)
    if miss:
        raise DataError(f"{path}: missing column(s) {miss}; found {sorted(cols)}")
    bars, prev, odd = [], None, []
    for j, r in enumerate(rows, 2):
        if None in r:
            raise DataError(f"{path} line {j}: row has more fields than the header")
        r = _clean_row(r)
        d = r["date"]
        try:
            dt.date.fromisoformat(d)
        except ValueError:
            raise DataError(f"bad date {d!r} (use YYYY-MM-DD)")
        if prev is not None and d <= prev:
            raise DataError(f"dates must be strictly ascending: {prev} then {d}")
        prev = d
        o, h, l, c = (_num(r[x], x, d) for x in ("open", "high", "low", "close"))
        if h < l:
            raise DataError(f"{d}: high {h} < low {l}")
        f_ = 1.0
        if adjust:
            f_ = _num(r["adj_close"], "adj_close", d) / c
            o, h, l, c = o * f_, h * f_, l * f_, c * f_
        if not (l - 1e-9 <= o <= h + 1e-9 and l - 1e-9 <= c <= h + 1e-9):
            odd.append(d)
        bars.append({"date": d, "open": o, "high": h, "low": l, "close": c, "adj_factor": f_})
    gaps = sorted(((bars[i]["open"] / bars[i - 1]["close"] - 1, bars[i]["date"], bars[i]["open"],
                    bars[i - 1]["close"]) for i in range(1, len(bars))))[:3]
    check = {"rows": len(bars), "first": bars[0]["date"], "last": bars[-1]["date"],
             "adjusted_for_dividends": bool(adjust),
             "bars_open_or_close_outside_high_low": len(odd),
             "examples": odd[:5],
             "largest_open_gaps_down": [{"date": d, "gap": g, "open": o, "prior_close": pc}
                                        for g, d, o, pc in gaps if g < 0]}
    return bars, check


def _clean_row(r):
    return {(k or "").strip().lower(): (v if isinstance(v, str) else "").strip()
            for k, v in r.items() if k is not None}


# ---------------------------------------------------------------- indicators

def true_ranges(bars):
    out = []
    for i, b in enumerate(bars):
        if i == 0:
            out.append(b["high"] - b["low"])
        else:
            pc = bars[i - 1]["close"]
            out.append(max(b["high"] - b["low"], abs(b["high"] - pc), abs(b["low"] - pc)))
    return out


def atr_series(bars, period, method="wilder"):
    if period < 1:
        raise ValueError("ATR period must be >= 1")
    tr = true_ranges(bars)
    out = [None] * len(tr)
    if len(tr) < period:
        return out
    if method == "wilder":
        a = sum(tr[:period]) / period
        out[period - 1] = a
        for i in range(period, len(tr)):
            a = (a * (period - 1) + tr[i]) / period
            out[i] = a
    elif method == "simple":
        s = sum(tr[:period])
        out[period - 1] = s / period
        for i in range(period, len(tr)):
            s += tr[i] - tr[i - period]
            out[i] = s / period
    else:
        raise ValueError(f"unknown ATR method {method!r}")
    return out


def sma_series(values, n):
    out = [None] * len(values)
    if n < 1 or len(values) < n:
        return out
    s = sum(values[:n])
    out[n - 1] = s / n
    for i in range(n, len(values)):
        s += values[i] - values[i - n]
        out[i] = s / n
    return out


# ---------------------------------------------------------------- one trade

def run_trade(bars, e, entry_price, timing="close", rule=None, max_hold=None, path=False):
    """Simulate one long trade entered on bar e.

    rule: None (no stop), ("fixed", pct) or ("atr", atr_list, k, anchor).
    max_hold: exit at the close of bar e+max_hold if still open (None = no time exit).
    Returns a dict; status is "stop", "time" or "open" (still open at the end of data).
    """
    n = len(bars)
    b0 = bars[e]
    kind = rule[0] if rule else "none"
    adverse = []
    stop = cand0 = A = None
    if kind == "atr":
        _, atrs, k, anchor = rule
        if atrs[e] is None:
            raise ValueError(f"ATR not available on entry bar {b0['date']} (warm-up)")
        if timing == "open":
            if e < 1 or atrs[e - 1] is None:
                raise ValueError(f"open-timed entry on {b0['date']} needs ATR on the prior bar (warm-up)")
            A = entry_price
            cand0 = stop = A - k * atrs[e - 1]
        else:
            A = max(entry_price, b0["close"])
    elif kind == "fixed":
        stop = entry_price * (1 - rule[1] / 100.0)
    rows = []
    if timing == "open":
        # the fill is the open, so the entry bar's low certainly comes after it: the stop is live
        hit = stop is not None and b0["low"] <= stop
        if path:
            rows.append({"date": b0["date"], "event": "entry, stop_touch" if hit else "entry",
                         "entry_price": entry_price, "open": b0["open"], "high": b0["high"],
                         "low": b0["low"], "close": b0["close"], "anchor_prev": A,
                         "atr_prev": atrs[e - 1] if kind == "atr" else None,
                         "candidate": cand0, "stop": stop})
        if hit:
            return _trade(bars, e, e, entry_price, stop, "stop", "stop_touch", [stop], stop, rows)
        adverse.append(b0["low"])
        if kind == "atr":
            A = max(A, b0["high"] if anchor == "high" else b0["close"])
    elif path:
        rows.append({"date": b0["date"], "event": "entry", "entry_price": entry_price,
                     "open": b0["open"], "high": b0["high"], "low": None, "close": b0["close"],
                     "anchor_prev": A, "atr_prev": atrs[e] if kind == "atr" else None,
                     "candidate": None, "stop": None})
    last = n - 1 if max_hold is None else min(n - 1, e + max_hold)
    for t in range(e + 1, last + 1):
        b = bars[t]
        cand = None
        if kind == "atr":
            cand = A - k * atrs[t - 1]
            stop = cand if stop is None else max(stop, cand)
        exit_px = None
        if stop is not None:
            if b["open"] < stop:
                exit_px, how = b["open"], "gap_open"
            elif b["low"] <= stop:
                exit_px, how = stop, "stop_touch"
        if path:
            rows.append({"date": b["date"], "open": b["open"], "high": b["high"], "low": b["low"],
                         "close": b["close"], "anchor_prev": A if kind == "atr" else None,
                         "atr_prev": atrs[t - 1] if kind == "atr" else None,
                         "candidate": cand, "stop": stop,
                         "event": how if exit_px is not None else ""})
        if exit_px is not None:
            adverse.append(exit_px)
            return _trade(bars, e, t, entry_price, exit_px, "stop", how, adverse, stop, rows)
        adverse.append(b["low"])
        if kind == "atr":
            A = max(A, b["high"] if anchor == "high" else b["close"])
        if max_hold is not None and t == e + max_hold:
            return _trade(bars, e, t, entry_price, b["close"], "time", "time_close", adverse, stop, rows)
    # still open at the end of data
    nxt = None
    if kind == "atr":
        cand = A - k * atrs[last]
        nxt = cand if stop is None else max(stop, cand)
    elif kind == "fixed":
        nxt = stop
    res = _trade(bars, e, last, entry_price, None, "open", "", adverse, stop, rows)
    res["next_stop"] = nxt
    res["anchor"] = A if kind == "atr" else None
    return res


def _trade(bars, e, x, entry, exit_px, status, how, adverse, stop, rows):
    mae = min(0.0, min(adverse) / entry - 1) if adverse else 0.0
    d = {"entry_date": bars[e]["date"], "entry_index": e, "entry_price": entry,
         "exit_date": bars[x]["date"] if status != "open" else None, "exit_index": x if status != "open" else None,
         "exit_price": exit_px, "status": status, "exit_type": how, "bars_held": x - e,
         "gross_return": (exit_px / entry - 1) if exit_px is not None else None,
         "mae": mae, "last_stop": stop}
    if rows:
        d["path"] = rows
    return d


def whipsaw(bars, trade, days):
    """(evaluable, whipsaw, back_above_entry) for a stopped trade."""
    x = trade["exit_index"]
    if trade["status"] != "stop" or x is None:
        return (False, False, False)
    if x + days > len(bars) - 1:
        return (False, False, False)
    if days < 1:
        return (False, False, False)
    closes = [bars[i]["close"] for i in range(x + 1, x + days + 1)]
    return (True, max(closes) > trade["exit_price"], max(closes) > trade["entry_price"])


# ---------------------------------------------------------------- entries

def gen_entries(bars, spec, warm, hold, fill):
    """Return list of (entry_index, entry_price, timing) and a note dict."""
    n = len(bars)
    sig = []
    kind, _, arg = spec.partition(":")
    try:
        val = int(arg)
    except ValueError:
        raise SystemExit(f"--entries must be every:N or trend:M, got {spec!r}")
    if val < 1:
        raise SystemExit("--entries number must be >= 1")
    if kind == "every":
        sig = list(range(warm, n, val))
    elif kind == "trend":
        sm = sma_series([b["close"] for b in bars], val)
        for s in range(max(val, warm), n):
            if sm[s] is not None and sm[s - 1] is not None and \
                    bars[s]["close"] > sm[s] and bars[s - 1]["close"] <= sm[s - 1]:
                sig.append(s)
    else:
        raise SystemExit(f"--entries must be every:N or trend:M, got {spec!r}")
    out, skipped = [], 0
    for s in sig:
        if fill == "next_open":
            e, px, tm = s + 1, None, "open"
            if e >= n:
                skipped += 1
                continue
            px = bars[e]["open"]
        else:
            e, px, tm = s, bars[s]["close"], "close"
        if e < warm or e + hold > n - 1:
            skipped += 1
            continue
        out.append((e, px, tm))
    return out, {"signals": len(sig), "kept": len(out), "skipped_no_full_window_or_warmup": skipped}


def csv_entries(bars, path, warm, hold):
    if not os.path.isfile(path):
        raise SystemExit(f"entries CSV not found: {path}")
    idx = {b["date"]: i for i, b in enumerate(bars)}
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise SystemExit(f"{path}: no rows")
    out, skipped, warn = [], [], []
    scaled = 0
    for j, r in enumerate(rows, 1):
        if None in r:
            raise SystemExit(f"{path} row {j}: row has more fields than the header")
        r = _clean_row(r)
        d = r.get("entry_date") or r.get("date")
        if not d:
            raise SystemExit(f"{path} row {j}: needs entry_date (or date)")
        if d not in idx:
            raise SystemExit(f"{path} row {j}: {d} is not a bar in the price CSV")
        e = idx[d]
        tm = (r.get("timing") or "close").lower()
        if tm not in ("open", "close"):
            raise SystemExit(f"{path} row {j}: timing must be open or close")
        px = r.get("entry_price")
        if px:
            try:
                px = float(px)
            except ValueError:
                raise SystemExit(f"{path} row {j}: entry_price not a number: {px!r}")
            if not math.isfinite(px) or px <= 0:
                raise SystemExit(f"{path} row {j}: entry_price must be a finite number > 0")
            px, w = quoted_price(bars[e], px)
            scaled += bars[e]["adj_factor"] != 1.0
            if w:
                warn.append(w)
        else:
            px = bars[e]["open"] if tm == "open" else bars[e]["close"]
        # an open-timed entry uses the prior bar's ATR for its first stop
        if e < warm + (1 if tm == "open" else 0) or e + hold > len(bars) - 1:
            skipped.append(d)
            continue
        out.append((e, px, tm))
    out.sort()
    return out, {"rows": len(rows), "kept": len(out), "skipped_no_full_window_or_warmup": skipped,
                 "entry_prices_scaled_by_adj_factor": scaled, "warnings": warn}


def quoted_price(b, px):
    """Put a user's quoted price on the bars' basis (x adj_factor); warn if outside low-high."""
    q = px * b["adj_factor"]
    w = None
    if not (b["low"] * 0.999 <= q <= b["high"] * 1.001):
        w = (f"{b['date']}: entry price {px:g} (on the bars' basis {q:.4f}) is outside that bar's "
             f"low-high {b['low']:.4f}-{b['high']:.4f}")
    return q, w


# ---------------------------------------------------------------- stats

def summarize(bars, trades, cost, wdays):
    rets = [t["gross_return"] - cost for t in trades]
    if not rets:
        return {"n": 0}
    stopped = [t for t in trades if t["status"] == "stop"]
    ev = wh = ba = 0
    for t in stopped:
        a, w, b = whipsaw(bars, t, wdays)
        ev += a
        wh += a and w
        ba += a and b
    maes = [t["mae"] for t in trades]
    held = sum(t["bars_held"] for t in trades)
    return {"n": len(rets), "mean": statistics.fmean(rets), "median": statistics.median(rets),
            "stdev": statistics.stdev(rets) if len(rets) > 1 else None,
            "return_per_bar_held": (sum(rets) / held) if held else None,
            "worst": min(rets), "best": max(rets),
            "win_rate": sum(r > 0 for r in rets) / len(rets),
            "mean_mae": statistics.fmean(maes), "worst_mae": min(maes),
            "stopped_pct": len(stopped) / len(trades),
            "gap_exits": sum(t["exit_type"] == "gap_open" for t in stopped),
            "avg_bars_held": statistics.fmean(t["bars_held"] for t in trades),
            "whipsaw_evaluable": ev, "whipsaw_n": wh,
            "whipsaw_rate": (wh / ev) if ev else None,
            "back_above_entry_rate": (ba / ev) if ev else None}


def _r(x, nd=6):
    if isinstance(x, float):
        return round(x, nd)
    if isinstance(x, dict):
        return {k: _r(v, nd) for k, v in x.items()}
    if isinstance(x, list):
        return [_r(v, nd) for v in x]
    return x


def parse_list(s, cast, name):
    try:
        vals = [cast(v) for v in str(s).split(",") if v.strip()]
    except ValueError:
        raise SystemExit(f"--{name}: could not parse {s!r}")
    if not vals:
        raise SystemExit(f"--{name}: empty")
    if any(not math.isfinite(v) or v <= 0 for v in vals):
        raise SystemExit(f"--{name}: values must be finite and > 0")
    return vals


# ---------------------------------------------------------------- modes

def mode_level(a, bars, check):
    ks = parse_list(a.k or "3", float, "k")
    ps = parse_list(a.period or "22", int, "period")
    idx = {b["date"]: i for i, b in enumerate(bars)}
    d = a.entry_date or bars[-1]["date"]
    if d not in idx:
        raise SystemExit(f"--entry-date {d} is not a bar in the CSV ({check['first']}..{check['last']})")
    e = idx[d]
    tm = a.entry_timing
    warn = []
    if a.entry_price is not None:
        if not math.isfinite(a.entry_price) or a.entry_price <= 0:
            raise SystemExit("--entry-price must be a finite number > 0")
        px, w = quoted_price(bars[e], a.entry_price)
        if w:
            warn.append(w)
    else:
        px = bars[e]["open"] if tm == "open" else bars[e]["close"]
    last_close = bars[-1]["close"]
    combos = []
    first = None
    for p in ps:
        atrs = atr_series(bars, p, a.atr_method)
        need = e - 1 if tm == "open" else e
        if need < 0 or atrs[need] is None:
            ei = p if tm == "open" else p - 1
            raise SystemExit(f"entry {d} ({tm}) is inside the ATR({p}) warm-up; earliest {tm} entry "
                             f"{bars[ei]['date']}" if ei < len(bars)
                             else f"only {len(bars)} bars; ATR({p}) needs {ei + 1}")
        for k in ks:
            tr = run_trade(bars, e, px, tm, ("atr", atrs, k, a.anchor), None, path=first is None)
            nxt = tr.get("next_stop")
            no_stop = nxt is not None and nxt <= 0
            if no_stop:
                nxt = None
            atr_used = atrs[tr["exit_index"] - 1] if tr["status"] == "stop" else atrs[-1]
            row = {"k": k, "period": p, "atr_last": atrs[-1],
                   "atr_used": atr_used,
                   "atr_used_is": "ATR of the bar before the exit bar" if tr["status"] == "stop" else "ATR of the last bar",
                   "atr_pct_of_last_close": (atrs[-1] / last_close) if tr["status"] == "open" else None,
                   "status": tr["status"],
                   "next_stop": nxt, "no_effective_stop": no_stop, "anchor": tr.get("anchor"),
                   "stop_pct_below_last_close": (1 - nxt / last_close) if nxt is not None else None,
                   "exit_date": tr["exit_date"], "exit_price": tr["exit_price"], "exit_type": tr["exit_type"],
                   "return_to_exit_or_last_close": (tr["exit_price"] if tr["exit_price"] is not None else last_close) / px - 1,
                   "bars_since_entry": tr["bars_held"], "mae": tr["mae"]}
            combos.append(row)
            if first is None:
                first = tr
    return {"mode": "level", "entry": {"date": d, "price": px, "timing": tm,
                                       "quoted_price": a.entry_price, "warnings": warn},
            "last_bar": {"date": bars[-1]["date"], "close": last_close},
            "applies_to": "the session after " + bars[-1]["date"],
            "results": combos, "path_for": {"k": ks[0], "period": ps[0]},
            "path": first.get("path", [])}


def mode_test(a, bars, check):
    ks = parse_list(a.k or "1.5,2,3,4", float, "k")
    ps = parse_list(a.period or "14,22", int, "period")
    fx = parse_list(a.fixed_pct, float, "fixed-pct") if a.fixed_pct else []
    if any(v >= 100 for v in fx):
        raise SystemExit("--fixed-pct values must be < 100")
    H, W, cost = a.hold, a.whipsaw_days, a.cost_bps / 10000.0
    if H < 1 or W < 0:
        raise SystemExit("--hold must be >= 1 and --whipsaw-days >= 0")
    warm = max(ps) - 1
    if len(bars) < warm + H + 2:
        raise SystemExit(f"only {len(bars)} bars; need at least {warm + H + 2} for ATR({max(ps)}) and hold {H}")
    if a.entries_csv:
        ent, enote = csv_entries(bars, a.entries_csv, warm, H)
        espec = "csv:" + os.path.basename(a.entries_csv)
    else:
        ent, enote = gen_entries(bars, a.entries, warm, H, a.fill)
        espec = a.entries
    if not ent:
        raise SystemExit("no usable entries (check warm-up, --hold and the data range)")
    atr_by_p = {p: atr_series(bars, p, a.atr_method) for p in ps}
    strategies = [("no_stop", {"hold": H}, None)]
    strategies += [("fixed_pct", {"pct": v}, ("fixed", v)) for v in fx]
    strategies += [("atr", {"k": k, "period": p}, ("atr", atr_by_p[p], k, a.anchor)) for p in ps for k in ks]
    segs = [("all", lambda d: True)]
    if a.split_date:
        try:
            dt.date.fromisoformat(a.split_date)
        except ValueError:
            raise SystemExit("--split-date must be YYYY-MM-DD")
        segs += [("before_" + a.split_date, lambda d: d < a.split_date),
                 ("from_" + a.split_date, lambda d: d >= a.split_date)]
    out_rows = []
    trades_dump = {}
    for name, params, rule in strategies:
        trades = [run_trade(bars, e, px, tm, rule, H) for e, px, tm in ent]
        for t in trades:
            if t["status"] == "open":  # cannot happen when e + H <= last index
                raise RuntimeError("unexpected open trade")
        label = name if name == "no_stop" else (f"fixed {params['pct']:g}%" if name == "fixed_pct"
                                                 else f"ATR k={params['k']:g} n={params['period']}")
        for sname, f in segs:
            sub = [t for t in trades if f(t["entry_date"])]
            out_rows.append({"segment": sname, "strategy": name, "label": label, **params,
                             **summarize(bars, sub, cost, W)})
        if a.dump_trades:
            trades_dump[label] = [{k: t[k] for k in ("entry_date", "entry_price", "exit_date", "exit_price",
                                                     "exit_type", "bars_held", "gross_return", "mae")} for t in trades]
    eis = sorted(e for e, _, _ in ent)
    within = sum(1 for i in range(1, len(eis)) if eis[i] - eis[i - 1] < H)
    conc = max(sum(1 for j in eis if j <= i < j + H) for i in eis)
    res = {"mode": "test", "entries": espec, "entry_note": enote,
           "entry_dates": {"first": bars[eis[0]]["date"], "last": bars[eis[-1]]["date"]},
           "overlap": {"entries_within_hold_of_previous": within, "of": len(eis),
                       "max_open_at_once_hold": conc},
           "params": {"hold_days": H, "whipsaw_days": W, "cost_bps_round_trip": a.cost_bps,
                      "fill": "csv timing" if a.entries_csv else a.fill, "anchor": a.anchor,
                      "atr_method": a.atr_method, "k": ks, "period": ps, "fixed_pct": fx},
           "results": out_rows,
           "overlap_note": "Entries can overlap in time; trades are not independent observations.",
           "cash_note": "Cash earns 0% while flat; mean trade return is per trade, not per unit of time."}
    if trades_dump:
        res["trades"] = trades_dump
    return res


# ---------------------------------------------------------------- output

def pct(x, nd=2):
    return "n/a" if x is None else f"{x * 100:.{nd}f}%"


def fmt(x, nd=2):
    return "n/a" if x is None else f"{x:,.{nd}f}"


def to_md(res, ticker):
    L = []
    if res["mode"] == "level":
        en = res["entry"]
        L.append(f"### {ticker} ATR trailing stop - rule level (applies to {res['applies_to']})\n")
        L.append(f"Entry {en['date']} at {fmt(en['price'])} ({en['timing']}); last bar {res['last_bar']['date']} "
                 f"close {fmt(res['last_bar']['close'])}.\n")
        for w in en.get("warnings") or []:
            L.append(f"Warning: {w}\n")
        L.append("| k | ATR period | ATR used (at exit / last) | ATR / last close | Status | Rule stop, next session | Below last close | Exit date | Exit price | Return to exit / last close | MAE |")
        L.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for r in res["results"]:
            ns = "no effective stop (<= 0)" if r.get("no_effective_stop") else fmt(r["next_stop"])
            L.append(f"| {r['k']:g} | {r['period']} | {fmt(r['atr_used'])} | {pct(r['atr_pct_of_last_close'])} | "
                     f"{r['status']} | {ns} | "
                     f"{pct(r['stop_pct_below_last_close'])} | {r['exit_date'] or '-'} | {fmt(r['exit_price'])} | "
                     f"{pct(r['return_to_exit_or_last_close'])} | {pct(r['mae'])} |")
        pf = res["path_for"]
        path = res["path"]
        L.append(f"\nPath (k={pf['k']:g}, period={pf['period']}; last 15 rows; full path in JSON):\n")
        L.append("| Date | Low | Close | Highest since entry (prev) | ATR (prev) | Candidate | Stop | Event |")
        L.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for r in path[-15:]:
            dash = lambda x: "-" if x is None else fmt(x)  # noqa: E731
            L.append(f"| {r['date']} | {dash(r['low'])} | {fmt(r['close'])} | {dash(r['anchor_prev'])} | "
                     f"{dash(r['atr_prev'])} | {dash(r['candidate'])} | {dash(r['stop'])} | {r['event']} |")
        return "\n".join(L) + "\n"
    p = res["params"]
    L.append(f"### {ticker} ATR stop test - entries {res['entries']}, hold {p['hold_days']} days, "
             f"cost {p['cost_bps_round_trip']:g} bps round trip\n")
    L.append(f"Entries kept: {res['entry_note'].get('kept')} ({res['entry_dates']['first']} to "
             f"{res['entry_dates']['last']}); fill {p['fill']}; anchor {p['anchor']}; ATR {p['atr_method']}; "
             f"whipsaw window {p['whipsaw_days']} days.\n")
    ov = res["overlap"]
    L.append(f"Overlap: {ov['entries_within_hold_of_previous']} of {ov['of']} entries start fewer than "
             f"{p['hold_days']} bars after the previous one; up to {ov['max_open_at_once_hold']} trades open at once "
             f"under the {p['hold_days']}-day hold. Cash earns 0% while flat.\n")
    gaps = res["data_check"].get("largest_open_gaps_down") or []
    if gaps:
        L.append("Largest open-vs-prior-close gaps down (open / prior close - 1, on these bars): " +
                 "; ".join(f"{g['date']} {pct(g['gap'])} ({fmt(g['open'])} vs {fmt(g['prior_close'])})" for g in gaps)
                 + ".\n")
    segs = []
    for r in res["results"]:
        if r["segment"] not in segs:
            segs.append(r["segment"])
    fragile = False
    for s in segs:
        L.append(f"\n**Segment: {s}**\n")
        L.append("| Strategy | Trades | Mean | Median | Stdev | Mean per day held | Worst | Win rate | Mean MAE | Worst MAE | Stopped | Gap exits | Avg days | Whipsaw (n/evaluable) | Back above entry |")
        L.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for r in res["results"]:
            if r["segment"] != s:
                continue
            if r["n"] == 0:
                L.append(f"| {r['label']} | 0 | | | | | | | | | | | | | |")
                continue
            nmark = "*" if r["n"] < 30 else ""
            wmark = "*" if r["whipsaw_evaluable"] < 30 else ""
            fragile = fragile or bool(nmark) or (bool(wmark) and r["strategy"] != "no_stop")
            ws = "-" if r["strategy"] == "no_stop" else \
                f"{pct(r['whipsaw_rate'], 1)} ({r['whipsaw_n']}/{r['whipsaw_evaluable']}){wmark}"
            ba = "-" if r["strategy"] == "no_stop" else pct(r["back_above_entry_rate"], 1) + wmark
            L.append(f"| {r['label']} | {r['n']}{nmark} | {pct(r['mean'])} | {pct(r['median'])} | {pct(r['stdev'])} | "
                     f"{pct(r['return_per_bar_held'], 3)} | {pct(r['worst'])} | "
                     f"{pct(r['win_rate'], 1)} | {pct(r['mean_mae'])} | {pct(r['worst_mae'])} | {pct(r['stopped_pct'], 1)} | "
                     f"{r['gap_exits']} | {fmt(r['avg_bars_held'], 1)} | {ws} | {ba} |")
    if fragile:
        L.append("\n\\* fewer than 30 trades, or fewer than 30 evaluable stop exits for the whipsaw and "
                 "back-above-entry rates: fragile.")
    return "\n".join(L) + "\n"


def chart(res, bars, path, ticker):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return "matplotlib not available; no chart written"
    fig, ax = plt.subplots(figsize=(9, 4.5))
    if res["mode"] == "level":
        ds = [r["date"] for r in res["path"]]
        ax.plot(range(len(ds)), [r["close"] for r in res["path"]], label="close")
        st = [(i, r["stop"]) for i, r in enumerate(res["path"]) if r["stop"] is not None]
        ax.plot([i for i, _ in st], [s for _, s in st], label="rule stop", drawstyle="steps-post")
        step = max(1, len(ds) // 8)
        ax.set_xticks(range(0, len(ds), step))
        ax.set_xticklabels(ds[::step], rotation=30, fontsize=7)
        ax.set_title(f"{ticker} chandelier stop path (k={res['path_for']['k']:g}, n={res['path_for']['period']})")
    else:
        rows = [r for r in res["results"] if r["segment"] == "all"]
        base = [r for r in rows if r["strategy"] != "atr"]
        for p in res["params"]["period"]:
            rr = [r for r in rows if r["strategy"] == "atr" and r["period"] == p]
            ax.plot([r["k"] for r in rr], [r["mean"] * 100 for r in rr], marker="o", label=f"ATR n={p}")
        styles = ["--", ":", "-."]
        greys = ["#333333", "#777777", "#aaaaaa"]
        for i, r in enumerate(base):
            ax.axhline(r["mean"] * 100, linestyle=styles[i % 3], linewidth=1.2, label=r["label"],
                       color=greys[min(i, 2)])
        ax.set_xlabel("k (ATR multiple)")
        ax.set_ylabel("mean trade return, %")
        ax.set_title(f"{ticker} mean return by stop rule (backtest, {res['entries']})")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=["level", "test"])
    p.add_argument("--csv", required=True, help="daily OHLC CSV (scripts/prices.py format)")
    p.add_argument("--ticker", default=None, help="label for output (default from file name)")
    p.add_argument("--k", default=None, help="ATR multiple(s), comma list (level default 3; test default 1.5,2,3,4)")
    p.add_argument("--period", default=None, help="ATR period(s), comma list (level default 22; test default 14,22)")
    p.add_argument("--atr-method", choices=["wilder", "simple"], default="wilder")
    p.add_argument("--anchor", choices=["high", "close"], default="high", help="highest high or highest close since entry")
    p.add_argument("--adjust", dest="adjust", action="store_true", default=None,
                   help="scale OHLC by adj_close/close (dividends); default on in test mode, off in level mode")
    p.add_argument("--no-adjust", dest="adjust", action="store_false", help="use OHLC as given")
    p.add_argument("--entry-date", default=None, help="level: entry bar date (default latest bar)")
    p.add_argument("--entry-price", type=float, default=None, help="level: entry price (default that bar's close/open)")
    p.add_argument("--entry-timing", choices=["close", "open"], default="close", help="level: entry at the bar's close or open")
    p.add_argument("--entries", default="trend:50", help="test: every:N or trend:M (default trend:50)")
    p.add_argument("--entries-csv", default=None, help="test: CSV of entries (overrides --entries)")
    p.add_argument("--fill", choices=["next_open", "close"], default="next_open", help="test: fill for generated entries")
    p.add_argument("--hold", type=int, default=60, help="test: max holding bars for every strategy")
    p.add_argument("--fixed-pct", default="8,15", help="test: fixed stop %% below entry, comma list ('' for none)")
    p.add_argument("--whipsaw-days", type=int, default=20)
    p.add_argument("--cost-bps", type=float, default=10.0, help="test: round-trip cost in bps")
    p.add_argument("--split-date", default=None, help="test: also report entries before / from this date")
    p.add_argument("--dump-trades", action="store_true", help="test: include every trade in the JSON")
    p.add_argument("--out-md", default=None)
    p.add_argument("--out-json", default=None, help="also write the JSON result here (UTF-8, no BOM)")
    p.add_argument("--chart", default=None, help="PNG path (needs matplotlib)")
    a = p.parse_args(argv)
    if not math.isfinite(a.cost_bps) or a.cost_bps < 0:
        raise SystemExit("--cost-bps must be a finite number >= 0")
    if a.adjust is None:
        a.adjust = a.mode == "test"
    try:
        bars, check = load_bars(a.csv, a.adjust)
    except DataError as ex:
        raise SystemExit(f"data error: {ex}")
    ticker = a.ticker or os.path.basename(a.csv).split("_")[0].split(".")[0].upper()
    res = mode_level(a, bars, check) if a.mode == "level" else mode_test(a, bars, check)
    res = {"script": "atr_stop.py", "version": VERSION, "ticker": ticker, "csv": a.csv,
           "data_check": check, **res,
           "notice": "Rule outputs and backtests from public data; not advice, not a forecast."}
    if a.out_md:
        with open(a.out_md, "w", encoding="utf-8") as f:
            f.write(to_md(res, ticker))
        res["out_md"] = a.out_md
    if a.chart:
        res["chart"] = chart(res, bars, a.chart, ticker)
    text = json.dumps(_r(res), ensure_ascii=False, indent=2, allow_nan=False)
    if a.out_json:
        with open(a.out_json, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)


if __name__ == "__main__":
    main()
