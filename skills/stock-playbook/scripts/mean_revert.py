#!/usr/bin/env python3
"""Backtest a daily mean-reversion rule with stop-loss, take-profit, costs and an out-of-sample test.

Usage:
    python mean_revert.py --csv data/AMD_daily.csv --benchmark-csv data/SPY_daily.csv
    python mean_revert.py --csv data/AMD_daily.csv --benchmark-csv data/SPY_daily.csv --split 0.7 --grid "sma=10,20,50;entry_z=1.5,2,2.5" --out-json result.json --out-md result.md --chart eq.png
    python mean_revert.py --csv data/SPY_daily.csv --signal rsi --rsi-entry 10 --rsi-exit 70 --trend-sma 200 --stop-pct 5 --tp-pct 0

Input schema (the prices.py CSV; any CSV with these headers works):
    date,open,high,low,close[,adj_close][,volume]
    2016-11-28,10.31,10.40,10.10,10.32,10.32,51234000
  Dates are canonical YYYY-MM-DD (also for --start/--end/--split), strictly increasing, no
  duplicates. open/high/low/close must be positive numbers with low <= high. adj_close is
  optional ("", None, nan count as missing) and is used only for the total-return buy-and-hold
  line; if it is missing on any row of a segment that line is omitted and a warning says so.
  --benchmark-csv (normally SPY) uses the same schema.

Signal (computed on the CLOSE of bar t, using bars <= t only):
  zscore (default): z_t = (C_t - SMA_N,t) / SD_N,t, where SMA and SD (sample, n-1) cover
      the N closes ending at t. Long entry z_t <= -entry_z; long exit z_t >= exit_z.
      Short entry z_t >= entry_z; short exit z_t <= -exit_z.
  rsi: Wilder RSI(p) (first average = simple mean of the first p changes, then
      avg = (prev*(p-1) + x)/p). Long entry RSI <= rsi_entry; exit RSI >= rsi_exit.
      Short entry RSI >= 100 - rsi_entry; exit RSI <= 100 - rsi_exit.
  Optional trend filter --trend-sma M: longs only if C_t > SMA_M,t, shorts only if C_t < SMA_M,t.

Execution rules:
  * Entry fills at the OPEN of bar t+1 (never at the signal bar's close).
  * Stop and target levels are set from the entry bar's open: percent (--stop-pct/--tp-pct,
    in %) or ATR multiples (--stop-atr/--tp-atr) of Wilder ATR(--atr-period) as of bar t
    (the signal bar, so no look-ahead). 0 disables a level. Default: 2 x ATR(14) stop,
    3 x ATR(14) target.
  * From the entry bar onward each bar is checked against its high/low. On bars after the
    entry bar, an open beyond the stop exits at the OPEN (gap: the worse price); an open
    beyond the target exits at the open. If one bar touches BOTH stop and target, the stop
    is assumed to hit first (conservative) and the bar is counted as an "ambiguous bar".
  * Signal exits and the time stop (--max-hold bars, entry bar = 1) are decided on a close
    and fill at the next open. A trade still open at the end of a segment is closed at the
    last close ("end_of_period").
  * bars_held counts the bars on which the position was open after the bar's open: an exit
    filled at an OPEN (signal, time, stop_gap, target_gap) does not count that bar, an
    intrabar or end_of_period exit does. So a time exit shows bars_held = max_hold, and
    sum(bars_held) = exposed bars.
  * One position at a time, 100% of equity, no leverage. Flat cash earns 0.
  * Costs: --cost-bps per side on traded notional, plus --slippage-bps per side applied to
    every fill price against the trader (buy higher, sell lower). Each is capped at 1000 bps.
  * Shorts (--side short|both): no borrow fee and no dividend charged to the short.
  Long trade return = (1-c)^2 * F_exit / F_entry - 1  (c = cost_bps/1e4, F = fill prices).

Metrics (per segment; equity marked at each close, starting at 1.0 on the first bar's close):
  CAGR = (E_end/E_start)^(365.25/calendar_days) - 1;  vol = stdev(daily r, n-1) * sqrt(252);
  Sharpe = mean(r - rf/252) / stdev(r) * sqrt(252);  max drawdown = min(E_t/max(E_<=t) - 1);
  win rate, average win/loss and profit factor (sum of winning trade returns / |sum of losing
  trade returns|) use per-trade net % returns, not currency P&L (with compounding the dollar
  ratio differs); a zero-return trade is neither a win nor a loss; profit factor is null when
  there is no losing trade (for --select profit_factor such a combo scores +inf);
  exposure = bars with a position at any time after the open / bars in segment. Buy-and-hold lines run close-to-close over the same dates
  (price return from close, total return from adj_close), no costs.

Out-of-sample: --split YYYY-MM-DD (first out-of-sample date) or a fraction such as 0.7.
  Indicators use the whole series (past data only), each segment starts flat. --grid
  "key=v1,v2;key=v3" is evaluated ONLY on the in-sample part; the best combination (by
  --select, among combos with >= --grid-min-trades trades) is then reported out-of-sample.
  The number of combinations tried is printed with a multiple-testing warning.
  Grid keys: sma, entry_z, exit_z, rsi_period, rsi_entry, rsi_exit, trend_sma, stop_pct,
  tp_pct, stop_atr, tp_atr, atr_period, max_hold.

Outputs: JSON on stdout (inputs, parameters, data fingerprint, metrics per segment, buy-and-
hold of the ticker and the benchmark, trades, exit-reason counts, ambiguous-bar count,
warnings). Optional --out-json (the same JSON as plain UTF-8; prefer it to shell '>'),
--out-md (Markdown tables), --equity-csv, --trades-csv, --chart PNG (only if matplotlib is
installed). Standard library only; deterministic; never fills data.
"""
import argparse
import csv
import datetime as dt
import hashlib
import itertools
import json
import math
import os
import sys

TRADING_DAYS = 252
GRID_KEYS = {
    "sma": int, "entry_z": float, "exit_z": float, "rsi_period": int, "rsi_entry": float,
    "rsi_exit": float, "trend_sma": int, "stop_pct": float, "tp_pct": float, "stop_atr": float,
    "tp_atr": float, "atr_period": int, "max_hold": int,
}
MAX_GRID = 500
MAX_BPS = 1000  # per side, for cost_bps and slippage_bps each (10%); beyond this fills are meaningless
OPEN_FILL_EXITS = ("signal", "time", "stop_gap", "target_gap")


class InputError(Exception):
    pass


# ---------------------------------------------------------------- data

def _num(v, field, line, path=""):
    where = f"{path} line {line}" if path else f"line {line}"
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise InputError(f"{where}: {field}={v!r} is not a number")
    if not math.isfinite(x):
        raise InputError(f"{where}: {field}={v!r} is not finite")
    return x


MISSING = ("", "None", "none", "nan", "NaN", "NAN", "null")


def iso_date(d, what):
    """Return d if it is a canonical YYYY-MM-DD date, else raise InputError.

    date.fromisoformat also accepts '20161128' and '2017-W08-5'; those would sort wrongly as
    strings, so only the canonical form is allowed (string order then equals date order)."""
    try:
        x = dt.date.fromisoformat(d)
    except (TypeError, ValueError):
        raise InputError(f"{what} {d!r} is not YYYY-MM-DD")
    if x.isoformat() != d:
        raise InputError(f"{what} {d!r} must be written YYYY-MM-DD")
    return d


def load_bars(path, drop_incomplete=False, need_ohlc=True):
    """Read a prices.py-style CSV. Returns (bars, info). Raises InputError on bad data."""
    if not os.path.isfile(path):
        raise InputError(f"{path}: file not found")
    with open(path, "rb") as f:
        raw = f.read()
    sha = hashlib.sha256(raw).hexdigest()
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(text.splitlines())
    cols = [c.strip().lower() for c in (reader.fieldnames or [])]
    reader.fieldnames = cols
    need = ["date", "close"] + (["open", "high", "low"] if need_ohlc else [])
    missing = [c for c in need if c not in cols]
    if missing:
        raise InputError(f"{path}: missing column(s) {missing}; need {need}")
    bars, dropped, warn_open, adj_missing = [], [], 0, 0
    prev = None
    for i, r in enumerate(reader, start=2):
        d = (r.get("date") or "").strip()
        iso_date(d, f"{path} line {i}: date")
        blank = [c for c in need if (r.get(c) is None or str(r.get(c)).strip() in MISSING)]
        if blank:
            if drop_incomplete:
                dropped.append(d)
                continue
            raise InputError(f"{path} line {i} ({d}): empty {blank}; fix the data or pass --drop-incomplete")
        b = {"date": d, "close": _num(r["close"], "close", i, path)}
        if need_ohlc:
            for c in ("open", "high", "low"):
                b[c] = _num(r[c], c, i, path)
        else:
            b["open"] = b["high"] = b["low"] = b["close"]
        a = r.get("adj_close")
        a = None if a is None or str(a).strip() in MISSING else a
        b["adj_close"] = None if a is None else _num(a, "adj_close", i, path)
        if b["adj_close"] is not None and b["adj_close"] <= 0:
            raise InputError(f"{path} line {i} ({d}): adj_close must be > 0, got {b['adj_close']}")
        if "adj_close" in cols and b["adj_close"] is None:
            adj_missing += 1
        for c in ("open", "high", "low", "close"):
            if b[c] <= 0:
                raise InputError(f"{path} line {i} ({d}): {c} must be > 0, got {b[c]}")
        if b["low"] > b["high"]:
            raise InputError(f"{path} line {i} ({d}): low {b['low']} > high {b['high']}")
        if not (b["low"] <= b["open"] <= b["high"]) or not (b["low"] <= b["close"] <= b["high"]):
            warn_open += 1
        if prev is not None and d <= prev:
            raise InputError(f"{path} line {i}: date {d} not after previous {prev} (sort and de-duplicate)")
        prev = d
        bars.append(b)
    if not bars:
        raise InputError(f"{path}: no data rows")
    info = {"file": os.path.abspath(path), "sha256": sha, "rows": len(bars),
            "first": bars[0]["date"], "last": bars[-1]["date"], "dropped_incomplete": dropped,
            "bars_open_or_close_outside_range": warn_open, "adj_close_missing_rows": adj_missing}
    return bars, info


# ---------------------------------------------------------------- indicators

def rolling_mean_sd(x, n):
    """SMA and sample SD (n-1) of the n values ending at i; None before index n-1."""
    m, s = [None] * len(x), [None] * len(x)
    for i in range(n - 1, len(x)):
        w = x[i - n + 1:i + 1]
        mu = math.fsum(w) / n
        m[i] = mu
        s[i] = math.sqrt(math.fsum((v - mu) ** 2 for v in w) / (n - 1)) if n > 1 else 0.0
    return m, s


def zscore(closes, n):
    m, s = rolling_mean_sd(closes, n)
    return [None if m[i] is None or s[i] == 0 else (closes[i] - m[i]) / s[i] for i in range(len(closes))]


def rsi_wilder(closes, p):
    out = [None] * len(closes)
    if len(closes) <= p:
        return out
    ch = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    ag = math.fsum(max(c, 0.0) for c in ch[:p]) / p
    al = math.fsum(max(-c, 0.0) for c in ch[:p]) / p

    def val(g, l):
        if l == 0:
            return 50.0 if g == 0 else 100.0
        return 100.0 - 100.0 / (1.0 + g / l)
    out[p] = val(ag, al)
    for i in range(p + 1, len(closes)):
        c = ch[i - 1]
        ag = (ag * (p - 1) + max(c, 0.0)) / p
        al = (al * (p - 1) + max(-c, 0.0)) / p
        out[i] = val(ag, al)
    return out


def atr_wilder(highs, lows, closes, n):
    """TR_t = max(H-L, |H-C_{t-1}|, |L-C_{t-1}|) for t >= 1; ATR_n = mean(TR_1..TR_n), then Wilder."""
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    tr = [None] + [max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
                   for i in range(1, len(closes))]
    a = math.fsum(tr[1:n + 1]) / n
    out[n] = a
    for i in range(n + 1, len(closes)):
        a = (a * (n - 1) + tr[i]) / n
        out[i] = a
    return out


def sma(x, n):
    return rolling_mean_sd(x, n)[0] if n > 1 else list(x)


# ---------------------------------------------------------------- signals

def build_signals(bars, P, cache=None):
    """Boolean arrays decided at each bar's close, plus ATR. Uses only data up to that bar."""
    cache = {} if cache is None else cache
    C = [b["close"] for b in bars]

    def get(key, fn):
        if key not in cache:
            cache[key] = fn()
        return cache[key]
    n = len(bars)
    if P["signal"] == "zscore":
        z = get(("z", P["sma"]), lambda: zscore(C, P["sma"]))
        le = [z[i] is not None and z[i] <= -P["entry_z"] for i in range(n)]
        lx = [z[i] is not None and z[i] >= P["exit_z"] for i in range(n)]
        se = [z[i] is not None and z[i] >= P["entry_z"] for i in range(n)]
        sx = [z[i] is not None and z[i] <= -P["exit_z"] for i in range(n)]
    else:
        r = get(("rsi", P["rsi_period"]), lambda: rsi_wilder(C, P["rsi_period"]))
        le = [r[i] is not None and r[i] <= P["rsi_entry"] for i in range(n)]
        lx = [r[i] is not None and r[i] >= P["rsi_exit"] for i in range(n)]
        se = [r[i] is not None and r[i] >= 100 - P["rsi_entry"] for i in range(n)]
        sx = [r[i] is not None and r[i] <= 100 - P["rsi_exit"] for i in range(n)]
    if P.get("trend_sma"):
        t = get(("sma", P["trend_sma"]), lambda: sma(C, P["trend_sma"]))
        le = [le[i] and t[i] is not None and C[i] > t[i] for i in range(n)]
        se = [se[i] and t[i] is not None and C[i] < t[i] for i in range(n)]
    atr = None
    if P.get("stop_atr") or P.get("tp_atr"):
        atr = get(("atr", P["atr_period"]), lambda: atr_wilder([b["high"] for b in bars],
                                                              [b["low"] for b in bars], C, P["atr_period"]))
        le = [le[i] and atr[i] is not None for i in range(n)]
        se = [se[i] and atr[i] is not None for i in range(n)]
    side = P["side"]
    if side == "long":
        se = [False] * n
    elif side == "short":
        le = [False] * n
    return {"long_entry": le, "long_exit": lx, "short_entry": se, "short_exit": sx, "atr": atr}


# ---------------------------------------------------------------- engine

def simulate(bars, sig, P, a, b):
    """Run the rules on bars[a..b] (inclusive). Returns dict with curve, trades, counts."""
    c = P["cost_bps"] / 1e4
    s = P["slippage_bps"] / 1e4
    eq = 1.0
    pos = None
    pending_entry = None
    pending_exit = None
    curve, trades, exposed = [], [], 0
    ambiguous = 0
    last_bar_signal = None

    def fill(side, px, buy):
        return px * (1 + s) if buy else px * (1 - s)

    def open_trade(side, t):
        nonlocal eq, pos
        o = bars[t]["open"]
        f = fill(side, o, buy=(side == "long"))
        eq0 = eq
        shares = eq * (1 - c) / f
        stop = tgt = None
        sgn = 1 if side == "long" else -1
        atr = sig["atr"][t - 1] if sig.get("atr") is not None and t - 1 >= 0 else None
        if P.get("stop_pct"):
            stop = o * (1 - sgn * P["stop_pct"] / 100)
        elif P.get("stop_atr"):
            stop = o - sgn * P["stop_atr"] * atr
        if P.get("tp_pct"):
            tgt = o * (1 + sgn * P["tp_pct"] / 100)
        elif P.get("tp_atr"):
            tgt = o + sgn * P["tp_atr"] * atr
        if stop is not None and stop <= 0:
            stop = None
        if tgt is not None and tgt <= 0:
            tgt = None
        pos = {"side": side, "i": t, "fill": f, "shares": shares, "stop": stop, "target": tgt,
               "eq0": eq0, "atr": atr}

    def value(px):
        if pos["side"] == "long":
            return pos["shares"] * px
        return pos["shares"] * (2 * pos["fill"] - px)

    def close_trade(t, px, reason):
        nonlocal eq, pos
        f = fill(pos["side"], px, buy=(pos["side"] == "short"))
        eq = value(f) - c * pos["shares"] * f
        # bars held = bars on which the position was open after the open; an exit filled at a
        # bar's OPEN (signal, time, gaps) does not count that bar. sum(bars_held) == exposed bars.
        held = t - pos["i"] + (0 if reason in OPEN_FILL_EXITS else 1)
        trades.append({
            "side": pos["side"], "entry_date": bars[pos["i"]]["date"], "entry_open": bars[pos["i"]]["open"],
            "entry_fill": round(pos["fill"], 6), "exit_date": bars[t]["date"], "exit_level": round(px, 6),
            "exit_fill": round(f, 6), "reason": reason, "bars_held": held,
            "stop": None if pos["stop"] is None else round(pos["stop"], 6),
            "target": None if pos["target"] is None else round(pos["target"], 6),
            "ret_pct": round((eq / pos["eq0"] - 1) * 100, 6),
        })
        pos = None

    for t in range(a, b + 1):
        bar = bars[t]
        o, h, l, cl = bar["open"], bar["high"], bar["low"], bar["close"]
        if pos is not None and pending_exit:
            close_trade(t, o, pending_exit)
            pending_exit = None
        if pos is None and pending_entry:
            open_trade(pending_entry, t)
            pending_entry = None
        if pos is not None:
            st, tg, lg = pos["stop"], pos["target"], pos["side"] == "long"
            done = False
            if t > pos["i"]:
                if st is not None and (o <= st if lg else o >= st):
                    close_trade(t, o, "stop_gap")
                    done = True
                elif tg is not None and (o >= tg if lg else o <= tg):
                    close_trade(t, o, "target_gap")
                    done = True
            if not done:
                exposed += 1
                hs = st is not None and (l <= st if lg else h >= st)
                ht = tg is not None and (h >= tg if lg else l <= tg)
                if hs and ht:
                    ambiguous += 1
                    close_trade(t, st, "stop_ambiguous")
                elif hs:
                    close_trade(t, st, "stop")
                elif ht:
                    close_trade(t, tg, "target")
        if t == b:
            if pos is not None:
                close_trade(t, cl, "end_of_period")
            else:
                if sig["long_entry"][t]:
                    last_bar_signal = "long"
                elif sig["short_entry"][t]:
                    last_bar_signal = "short"
            curve.append((bar["date"], eq))
            break
        if pos is not None:
            xs = sig["long_exit"] if pos["side"] == "long" else sig["short_exit"]
            if xs[t]:
                pending_exit = "signal"
            elif P.get("max_hold") and t - pos["i"] + 1 >= P["max_hold"]:
                pending_exit = "time"
            curve.append((bar["date"], value(cl)))
        else:
            if sig["long_entry"][t]:
                pending_entry = "long"
            elif sig["short_entry"][t]:
                pending_entry = "short"
            curve.append((bar["date"], eq))
    return {"curve": curve, "trades": trades, "ambiguous_bars": ambiguous, "exposed_bars": exposed,
            "bars": b - a + 1, "last_bar_signal": last_bar_signal}


# ---------------------------------------------------------------- metrics

def curve_metrics(curve, rf=0.0):
    eqs = [e for _, e in curve]
    d0, d1 = dt.date.fromisoformat(curve[0][0]), dt.date.fromisoformat(curve[-1][0])
    days = (d1 - d0).days
    total = eqs[-1] / eqs[0] - 1
    cagr = None
    if days > 0:
        cagr = -1.0 if eqs[-1] <= 0 else (eqs[-1] / eqs[0]) ** (365.25 / days) - 1
    r = [eqs[i] / eqs[i - 1] - 1 for i in range(1, len(eqs)) if eqs[i - 1] > 0]
    vol = sharpe = None
    if len(r) >= 2:
        mu = math.fsum(r) / len(r)
        sd = math.sqrt(math.fsum((x - mu) ** 2 for x in r) / (len(r) - 1))
        vol = sd * math.sqrt(TRADING_DAYS)
        if sd > 0:
            sharpe = (mu - rf / TRADING_DAYS) / sd * math.sqrt(TRADING_DAYS)
    peak, mdd, peak_d, trough_d, best = eqs[0], 0.0, curve[0][0], curve[0][0], (curve[0][0], curve[0][0])
    for (d, e) in curve:
        if e > peak:
            peak, peak_d = e, d
        dd = e / peak - 1 if peak > 0 else -1.0
        if dd < mdd:
            mdd, best = dd, (peak_d, d)
    return {"start": curve[0][0], "end": curve[-1][0], "calendar_days": days, "total_return": total,
            "cagr": cagr, "ann_vol": vol, "sharpe": sharpe, "max_drawdown": mdd,
            "max_dd_peak": best[0], "max_dd_trough": best[1]}


def trade_metrics(trades):
    rets = [t["ret_pct"] / 100 for t in trades]
    wins = [x for x in rets if x > 0]
    losses = [x for x in rets if x < 0]  # a zero-return trade is neither a win nor a loss
    gl = -math.fsum(losses)
    return {
        "trades": len(rets),
        "win_rate": len(wins) / len(rets) if rets else None,
        "avg_win": math.fsum(wins) / len(wins) if wins else None,
        "avg_loss": math.fsum(losses) / len(losses) if losses else None,
        "avg_trade": math.fsum(rets) / len(rets) if rets else None,
        "profit_factor": (math.fsum(wins) / gl) if gl > 0 else None,
        "avg_bars_held": math.fsum(t["bars_held"] for t in trades) / len(trades) if trades else None,
    }


def reason_counts(trades):
    out = {}
    for t in trades:
        out[t["reason"]] = out.get(t["reason"], 0) + 1
    return dict(sorted(out.items()))


def bh_curve(bars, a, b, field):
    vals = [bars[i][field] for i in range(a, b + 1)]
    if any(v is None for v in vals):
        return None
    return [(bars[i]["date"], bars[i][field] / vals[0]) for i in range(a, b + 1)]


def benchmark_curve(bench, start, end, field):
    rows = [r for r in bench if start <= r["date"] <= end]
    if len(rows) < 2 or any(r[field] is None for r in rows):
        return None, None
    note = None
    if rows[0]["date"] != start or rows[-1]["date"] != end:
        note = f"benchmark dates {rows[0]['date']}..{rows[-1]['date']} differ from segment {start}..{end}"
    return [(r["date"], r[field] / rows[0][field]) for r in rows], note


def run_segment(bars, P, a, b, bench, rf, cache):
    sig = build_signals(bars, P, cache)
    sim = simulate(bars, sig, P, a, b)
    m = curve_metrics(sim["curve"], rf)
    m.update(trade_metrics(sim["trades"]))
    m["exposure"] = sim["exposed_bars"] / sim["bars"]
    m["bars"] = sim["bars"]
    m["ambiguous_bars"] = sim["ambiguous_bars"]
    m["exit_reasons"] = reason_counts(sim["trades"])
    seg = {"strategy": m, "trades": sim["trades"], "curve": sim["curve"],
           "last_bar_signal": sim["last_bar_signal"], "benchmarks": {}, "notes": []}
    start, end = bars[a]["date"], bars[b]["date"]
    for name, field in (("buy_hold_price", "close"), ("buy_hold_total_return", "adj_close")):
        cv = bh_curve(bars, a, b, field)
        if cv:
            seg["benchmarks"][name] = curve_metrics(cv, rf)
            if name == "buy_hold_price":
                seg["bh_curve"] = cv
        elif field == "adj_close":
            nmiss = sum(1 for i in range(a, b + 1) if bars[i]["adj_close"] is None)
            seg["notes"].append(f"ticker total-return line omitted: adj_close missing on {nmiss} of {b - a + 1} rows")
    if bench is not None:
        for name, field in (("benchmark_price", "close"), ("benchmark_total_return", "adj_close")):
            cv, note = benchmark_curve(bench, start, end, field)
            if cv:
                seg["benchmarks"][name] = curve_metrics(cv, rf)
                if name == "benchmark_price":
                    seg["bench_curve"] = cv
            else:
                rows = [r for r in bench if start <= r["date"] <= end]
                nmiss = sum(1 for r in rows if r[field] is None)
                what = "price" if field == "close" else "total-return"
                why = f"{field} missing on {nmiss} of {len(rows)} rows" if nmiss else f"only {len(rows)} benchmark rows in segment"
                seg["notes"].append(f"benchmark {what} line omitted: {why}")
            if note and note not in seg["notes"]:
                seg["notes"].append(note)
    return seg


# ---------------------------------------------------------------- grid / split

def parse_grid(text):
    combos_axes = []
    for part in [p.strip() for p in text.split(";") if p.strip()]:
        if "=" not in part:
            raise InputError(f"grid part {part!r} needs key=v1,v2")
        k, vs = part.split("=", 1)
        k = k.strip()
        if k not in GRID_KEYS:
            raise InputError(f"grid key {k!r} not allowed; use one of {sorted(GRID_KEYS)}")
        try:
            vals = [GRID_KEYS[k](v.strip()) for v in vs.split(",") if v.strip()]
        except ValueError:
            raise InputError(f"grid key {k}: values {vs!r} must be {GRID_KEYS[k].__name__}")
        if not vals:
            raise InputError(f"grid key {k}: no values")
        combos_axes.append((k, vals))
    keys = [k for k, _ in combos_axes]
    if len(set(keys)) != len(keys):
        raise InputError("grid repeats a key")
    combos = [dict(zip(keys, vals)) for vals in itertools.product(*[v for _, v in combos_axes])]
    if len(combos) > MAX_GRID:
        raise InputError(f"grid has {len(combos)} combinations; limit is {MAX_GRID}")
    return combos


def apply_combo(P, combo):
    Q = dict(P)
    Q.update(combo)
    if "stop_pct" in combo:
        Q["stop_atr"] = 0.0
    if "stop_atr" in combo:
        Q["stop_pct"] = 0.0
    if "tp_pct" in combo:
        Q["tp_atr"] = 0.0
    if "tp_atr" in combo:
        Q["tp_pct"] = 0.0
    validate_params(Q)
    return Q


def split_index(bars, split):
    if split is None:
        return None
    try:
        f = float(split)
        is_frac = "-" not in split
    except ValueError:
        is_frac = False
    if is_frac:
        if not 0 < f < 1:
            raise InputError("--split fraction must be between 0 and 1")
        k = int(math.floor(len(bars) * f))
    else:
        try:
            iso_date(split, "--split")
        except InputError:
            raise InputError("--split must be a fraction (0.7) or a date (YYYY-MM-DD)")
        k = next((i for i, b in enumerate(bars) if b["date"] >= split), None)
        if k is None:
            raise InputError(f"--split {split} is after the last bar {bars[-1]['date']}")
    if k < 2 or k > len(bars) - 2:
        raise InputError("--split leaves fewer than 2 bars in one segment")
    return k


def validate_params(P):
    if P["signal"] not in ("zscore", "rsi"):
        raise InputError("--signal must be zscore or rsi")
    if P["side"] not in ("long", "short", "both"):
        raise InputError("--side must be long, short or both")
    if P["sma"] < 2:
        raise InputError("--sma must be >= 2")
    if P["entry_z"] <= 0:
        raise InputError("--entry-z must be > 0")
    if P["rsi_period"] < 1:
        raise InputError("--rsi-period must be >= 1")
    if not (0 <= P["rsi_entry"] <= 100 and 0 <= P["rsi_exit"] <= 100):
        raise InputError("RSI thresholds must be within 0..100")
    if P["atr_period"] < 1:
        raise InputError("--atr-period must be >= 1")
    for k in ("stop_pct", "tp_pct", "stop_atr", "tp_atr", "cost_bps", "slippage_bps"):
        if P.get(k) is not None and P[k] < 0:
            raise InputError(f"{k} must be >= 0")
    for k in ("cost_bps", "slippage_bps"):
        if P.get(k) is not None and P[k] > MAX_BPS:
            raise InputError(f"{k} must be <= {MAX_BPS} bps per side; larger values give impossible fills")
    if P.get("stop_pct") and P["stop_pct"] >= 100:
        raise InputError("--stop-pct must be < 100")
    if P.get("stop_pct") and P.get("stop_atr"):
        raise InputError("give either --stop-pct or --stop-atr, not both")
    if P.get("tp_pct") and P.get("tp_atr"):
        raise InputError("give either --tp-pct or --tp-atr, not both")
    if P.get("max_hold") is not None and P["max_hold"] < 0:
        raise InputError("--max-hold must be >= 0 (0 = no limit)")
    if P.get("trend_sma") is not None and P["trend_sma"] not in (0,) and P["trend_sma"] < 2:
        raise InputError("--trend-sma must be 0 (off) or >= 2")


def _pf_score(m):
    """Profit factor for selection: a combo with winning trades and no losing trades scores +inf."""
    if m["profit_factor"] is not None:
        return m["profit_factor"]
    return math.inf if m["avg_win"] is not None and m["avg_loss"] is None else None


SELECT = {"sharpe": lambda m: m["sharpe"], "cagr": lambda m: m["cagr"],
          "profit_factor": _pf_score, "total_return": lambda m: m["total_return"]}
ROW_KEY = {"sharpe": "is_sharpe", "cagr": "is_cagr", "profit_factor": "is_pf_score", "total_return": "is_total_return"}


def run(bars, P, split=None, grid=None, bench=None, rf=0.0, select="sharpe", grid_min_trades=10):
    validate_params(P)
    cache = {}
    out = {"params": P, "warnings": []}
    k = split_index(bars, split)
    if grid and k is None:
        raise InputError("--grid needs --split: parameters chosen on the whole sample would be reported in-sample")
    if k is None:
        out["segments"] = {"full": run_segment(bars, P, 0, len(bars) - 1, bench, rf, cache)}
    else:
        chosen = P
        if grid:
            combos = parse_grid(grid)
            rows, best, best_score = [], None, None
            for combo in combos:
                Q = apply_combo(P, combo)
                seg = run_segment(bars, Q, 0, k - 1, None, rf, cache)
                m = seg["strategy"]
                score = SELECT[select](m)
                ok = m["trades"] >= grid_min_trades and score is not None
                rows.append({"combo": combo, "is_trades": m["trades"], "is_sharpe": m["sharpe"],
                             "is_cagr": m["cagr"], "is_total_return": m["total_return"],
                             "is_profit_factor": m["profit_factor"],
                             "is_no_losing_trades": m["trades"] > 0 and m["avg_loss"] is None,
                             "is_max_drawdown": m["max_drawdown"], "eligible": ok})
                if ok and (best_score is None or score > best_score):
                    best, best_score = (combo, Q), score
            out["grid"] = {"combinations_tried": len(combos), "select": select,
                           "min_trades": grid_min_trades, "eligible": sum(r["eligible"] for r in rows),
                           "best_combo": best[0] if best else None, "results": rows}
            out["warnings"].append(
                f"Multiple testing: {len(combos)} parameter combinations were tried on the in-sample part. "
                "The best in-sample result is biased upward; judge the rule on the out-of-sample segment only.")
            if best is None:
                raise InputError(f"no grid combination had >= {grid_min_trades} in-sample trades and a defined {select}")
            chosen = best[1]
            out["params"] = chosen
        out["segments"] = {
            "in_sample": run_segment(bars, chosen, 0, k - 1, bench, rf, cache),
            "out_of_sample": run_segment(bars, chosen, k, len(bars) - 1, bench, rf, cache),
        }
    for name, seg in out["segments"].items():
        n = seg["strategy"]["trades"]
        if n < 30:
            out["warnings"].append(f"{name}: only {n} trades; statistics are fragile (fewer than 30).")
        if seg["strategy"]["ambiguous_bars"]:
            out["warnings"].append(f"{name}: {seg['strategy']['ambiguous_bars']} bar(s) touched both stop and target; "
                                   "the stop was assumed to hit first.")
        for note in seg["notes"]:
            out["warnings"].append(f"{name}: {note}")
    return out


# ---------------------------------------------------------------- output

def pct(x, nd=2):
    return "n/a" if x is None else f"{x * 100:.{nd}f}%"


def num(x, nd=2):
    return "n/a" if x is None else f"{x:.{nd}f}"


def to_markdown(res, ticker, bench_name, max_trades=40):
    L = [f"# Mean-reversion backtest: {ticker}", ""]
    P = res["params"]
    L += ["## Parameters", "", "| Parameter | Value |", "| --- | --- |"]
    for k in ("signal", "side", "sma", "entry_z", "exit_z", "rsi_period", "rsi_entry", "rsi_exit", "trend_sma",
              "stop_pct", "stop_atr", "tp_pct", "tp_atr", "atr_period", "max_hold", "cost_bps", "slippage_bps"):
        L.append(f"| {k} | {P.get(k)} |")
    L.append("")
    if "grid" in res:
        g = res["grid"]
        L += ["## Parameter grid (in-sample only)", "",
              f"Combinations tried: **{g['combinations_tried']}**; eligible (>= {g['min_trades']} trades): {g['eligible']}; "
              f"selected by in-sample {g['select']}: `{json.dumps(g['best_combo'])}`.", "",
              f"Sorted by in-sample {g['select']}; profit factor is 'inf' when a combo had no losing trade.", "",
              "| Combo | IS trades | IS Sharpe | IS CAGR | IS total return | IS profit factor | IS max DD | Eligible |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        rk = ROW_KEY[g["select"]]

        def sort_key(r):
            if rk == "is_pf_score":
                v = r["is_profit_factor"] if r["is_profit_factor"] is not None else (
                    math.inf if r.get("is_no_losing_trades") and r["is_trades"] else None)
            else:
                v = r[rk]
            return (0 if r["eligible"] else 1, -(v if v is not None else -1e300))
        for r in sorted(g["results"], key=sort_key)[:15]:
            pf = "inf" if r["is_profit_factor"] is None and r.get("is_no_losing_trades") else num(r["is_profit_factor"])
            L.append(f"| {json.dumps(r['combo'])} | {r['is_trades']} | {num(r['is_sharpe'])} | {pct(r['is_cagr'])} | "
                     f"{pct(r['is_total_return'])} | {pf} | {pct(r['is_max_drawdown'])} | "
                     f"{'yes' if r['eligible'] else 'no'} |")
        L.append("")
    for name, seg in res["segments"].items():
        m, B = seg["strategy"], seg["benchmarks"]
        L += [f"## Segment: {name} ({m['start']} to {m['end']}, {m['bars']} bars)", "",
              f"| Metric | Strategy | {ticker} buy & hold (price) | {ticker} buy & hold (total return) | "
              f"{bench_name} (price) | {bench_name} (total return) |",
              "| --- | --- | --- | --- | --- | --- |"]
        cols = [m, B.get("buy_hold_price"), B.get("buy_hold_total_return"), B.get("benchmark_price"),
                B.get("benchmark_total_return")]

        def row(label, key, f):
            return f"| {label} | " + " | ".join(f(c.get(key)) if c else "n/a" for c in cols) + " |"
        L += [row("Total return", "total_return", pct), row("CAGR", "cagr", pct), row("Annualised vol", "ann_vol", pct),
              row("Sharpe", "sharpe", num), row("Max drawdown", "max_drawdown", pct), ""]
        L += ["| Trade statistic | Value |", "| --- | --- |",
              f"| Trades | {m['trades']} |", f"| Win rate | {pct(m['win_rate'], 1)} |",
              f"| Average win | {pct(m['avg_win'])} |", f"| Average loss | {pct(m['avg_loss'])} |",
              f"| Average trade | {pct(m['avg_trade'], 3)} |",
              f"| Profit factor | {num(m['profit_factor'])} |", f"| Exposure | {pct(m['exposure'], 1)} |",
              f"| Average bars held | {num(m['avg_bars_held'], 1)} |",
              f"| Ambiguous bars (stop assumed first) | {m['ambiguous_bars']} |",
              f"| Exit reasons | {', '.join(f'{k} {v}' for k, v in m['exit_reasons'].items()) or 'none'} |",
              f"| Max drawdown window | {m['max_dd_peak']} to {m['max_dd_trough']} |", ""]
        tr = seg["trades"]
        if tr:
            shown = tr[-max_trades:]
            L += [f"Trades ({'last ' + str(len(shown)) + ' of ' if len(shown) < len(tr) else ''}{len(tr)}):", "",
                  "| Side | Entry date | Entry fill | Exit date | Exit fill | Reason | Bars | Return |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- |"]
            for t in shown:
                L.append(f"| {t['side']} | {t['entry_date']} | {t['entry_fill']:.2f} | {t['exit_date']} | "
                         f"{t['exit_fill']:.2f} | {t['reason']} | {t['bars_held']} | {t['ret_pct']:.2f}% |")
            L.append("")
    if res["warnings"]:
        L += ["## Warnings", ""] + [f"- {w}" for w in res["warnings"]] + [""]
    return "\n".join(L)


def make_chart(res, path, ticker, bench_name):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return "matplotlib not available; chart skipped"
    segs = list(res["segments"].items())
    fig, axes = plt.subplots(len(segs), 1, figsize=(10, 4 * len(segs)), squeeze=False)
    for ax, (name, seg) in zip(axes[:, 0], segs):
        for cv, lab in ((seg["curve"], "Strategy"), (seg.get("bh_curve"), f"{ticker} buy & hold"),
                        (seg.get("bench_curve"), f"{bench_name} buy & hold")):
            if cv:
                ax.plot([dt.date.fromisoformat(d) for d, _ in cv], [e for _, e in cv], label=lab, linewidth=1)
        ax.set_title(f"{name}: growth of 1 (backtest, price return)")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return None


def round_floats(o, nd=6):
    if isinstance(o, float):
        return round(o, nd)
    if isinstance(o, dict):
        return {k: round_floats(v, nd) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [round_floats(v, nd) for v in o]
    return o


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--csv", required=True, help="daily OHLCV CSV of the ticker (prices.py format)")
    p.add_argument("--ticker", default=None, help="name for output (default: from file name)")
    p.add_argument("--benchmark-csv", default=None, help="benchmark CSV, normally SPY")
    p.add_argument("--benchmark-name", default=None)
    p.add_argument("--start", default=None, help="first date to use (YYYY-MM-DD); earlier rows dropped")
    p.add_argument("--end", default=None, help="last date to use")
    p.add_argument("--signal", default="zscore", choices=["zscore", "rsi"])
    p.add_argument("--side", default="long", choices=["long", "short", "both"])
    p.add_argument("--sma", type=int, default=20)
    p.add_argument("--entry-z", type=float, default=2.0)
    p.add_argument("--exit-z", type=float, default=0.0)
    p.add_argument("--rsi-period", type=int, default=2)
    p.add_argument("--rsi-entry", type=float, default=10.0)
    p.add_argument("--rsi-exit", type=float, default=70.0)
    p.add_argument("--trend-sma", type=int, default=0, help="0 = no trend filter")
    p.add_argument("--stop-pct", type=float, default=None)
    p.add_argument("--stop-atr", type=float, default=None)
    p.add_argument("--tp-pct", type=float, default=None)
    p.add_argument("--tp-atr", type=float, default=None)
    p.add_argument("--atr-period", type=int, default=14)
    p.add_argument("--max-hold", type=int, default=10, help="bars, entry bar = 1; 0 = no limit")
    p.add_argument("--cost-bps", type=float, default=5.0)
    p.add_argument("--slippage-bps", type=float, default=5.0)
    p.add_argument("--rf", type=float, default=0.0, help="annual risk-free rate as decimal, for Sharpe")
    p.add_argument("--split", default=None, help="first out-of-sample date or fraction, e.g. 0.7")
    p.add_argument("--grid", default=None, help='e.g. "sma=10,20;entry_z=1.5,2" (needs --split)')
    p.add_argument("--select", default="sharpe", choices=sorted(SELECT))
    p.add_argument("--grid-min-trades", type=int, default=10)
    p.add_argument("--drop-incomplete", action="store_true", help="drop rows with empty OHLC instead of failing")
    p.add_argument("--out-md", default=None)
    p.add_argument("--equity-csv", default=None)
    p.add_argument("--trades-csv", default=None)
    p.add_argument("--chart", default=None, help="PNG path; needs matplotlib")
    p.add_argument("--include-equity", action="store_true", help="put equity curves in the JSON")
    p.add_argument("--out-json", default=None,
                   help="also write the JSON to this path as plain UTF-8 (use instead of shell '>', which "
                        "writes a BOM or UTF-16 in Windows PowerShell)")
    a = p.parse_args(argv)
    try:
        if a.start:
            iso_date(a.start, "--start")
        if a.end:
            iso_date(a.end, "--end")
        if a.start and a.end and a.start > a.end:
            raise InputError(f"--start {a.start} is after --end {a.end}")
        bars, info = load_bars(a.csv, a.drop_incomplete)
        if a.start:
            bars = [b for b in bars if b["date"] >= a.start]
        if a.end:
            bars = [b for b in bars if b["date"] <= a.end]
        if len(bars) < 30:
            raise InputError(f"only {len(bars)} bars after date filters; need at least 30")
        bench = binfo = None
        if a.benchmark_csv:
            bench, binfo = load_bars(a.benchmark_csv, a.drop_incomplete, need_ohlc=False)
        stop_pct, stop_atr, tp_pct, tp_atr = a.stop_pct, a.stop_atr, a.tp_pct, a.tp_atr
        if stop_pct is None and stop_atr is None:
            stop_atr = 2.0
        if tp_pct is None and tp_atr is None:
            tp_atr = 3.0
        P = {"signal": a.signal, "side": a.side, "sma": a.sma, "entry_z": a.entry_z, "exit_z": a.exit_z,
             "rsi_period": a.rsi_period, "rsi_entry": a.rsi_entry, "rsi_exit": a.rsi_exit,
             "trend_sma": a.trend_sma, "stop_pct": stop_pct or 0.0, "stop_atr": stop_atr or 0.0,
             "tp_pct": tp_pct or 0.0, "tp_atr": tp_atr or 0.0, "atr_period": a.atr_period,
             "max_hold": a.max_hold, "cost_bps": a.cost_bps, "slippage_bps": a.slippage_bps}
        res = run(bars, P, a.split, a.grid, bench, a.rf, a.select, a.grid_min_trades)
    except InputError as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        sys.exit(2)
    if info.get("adj_close_missing_rows"):
        res["warnings"].append(f"{info['adj_close_missing_rows']} ticker rows have no adj_close")
    ticker = a.ticker or os.path.basename(a.csv).split("_daily")[0].split(".")[0].upper()
    bname = a.benchmark_name or (os.path.basename(a.benchmark_csv).split("_daily")[0].split(".")[0].upper()
                                 if a.benchmark_csv else "benchmark")
    if info["dropped_incomplete"]:
        res["warnings"].append(f"dropped {len(info['dropped_incomplete'])} incomplete rows: {info['dropped_incomplete'][:10]}")
    if info["bars_open_or_close_outside_range"]:
        res["warnings"].append(f"{info['bars_open_or_close_outside_range']} bars have open or close outside high-low")
    out = {"module": "mean-revert", "ticker": ticker, "benchmark": bname if bench else None,
           "data": {"ticker": info, "benchmark": binfo, "used_first": bars[0]["date"], "used_last": bars[-1]["date"],
                    "used_rows": len(bars)},
           "rf": a.rf, "split": a.split, **{k: v for k, v in res.items() if k != "segments"}, "segments": {}}
    for name, seg in res["segments"].items():
        s = {"strategy": seg["strategy"], "benchmarks": seg["benchmarks"], "last_bar_signal": seg["last_bar_signal"],
             "trades": seg["trades"]}
        if a.include_equity:
            s["equity_curve"] = seg["curve"]
        out["segments"][name] = s
    if a.out_md:
        with open(a.out_md, "w", encoding="utf-8") as f:
            f.write(to_markdown(round_floats(res), ticker, bname))
    if a.equity_csv:
        with open(a.equity_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["segment", "date", "equity"])
            for name, seg in res["segments"].items():
                for d, e in seg["curve"]:
                    w.writerow([name, d, f"{e:.8f}"])
    if a.trades_csv:
        with open(a.trades_csv, "w", newline="", encoding="utf-8") as f:
            rows = [dict(segment=n, **t) for n, s in res["segments"].items() for t in s["trades"]]
            if rows:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)
    if a.chart:
        msg = make_chart(res, a.chart, ticker, bname)
        out["chart"] = msg or os.path.abspath(a.chart)
    text = json.dumps(round_floats(out), ensure_ascii=False, indent=2)
    if a.out_json:
        with open(a.out_json, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
