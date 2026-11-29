#!/usr/bin/env python3
"""Design and analyse a poor man's covered call (PMCC) / call diagonal spread from an option chain.

A PMCC is one long deep-in-the-money, long-dated call plus one short out-of-the-money,
near-dated call on the same underlying. This script screens a chain for candidate pairs,
then reports, per candidate, the net debit, max loss, breakeven(s) at the short expiry,
a P/L table, IV-shift scenarios, position greeks, quote-quality, dividend and
early-assignment flags and a comparison with buying 100 shares. Research only: it never
places, stages or previews orders.

Usage:
    python pmcc.py analyze CHAIN.json --rate 0.0423 [--div-yield 0] [--out-md out.md] [--chart out.png]
    python pmcc.py analyze CHAIN.json --rate-from-discount-yield 4.153 [--discount-days 91]
    python pmcc.py analyze CHAIN.csv --spot 424.54 --valuation-date 2026-11-27 \\
        --quote-time "2026-11-27T13:00:00-05:00" --source "broker export" --underlying AMD --rate 0.0423
    python pmcc.py analyze CHAIN.json --rate 0.0423 --pair "2027-06-17:330" "2027-01-15:500"
    python pmcc.py from-moomoo RAW_SNAPSHOTS.json --out CHAIN.json [--spot 424.54] [--source "..."]

Input schema (JSON; a CSV holds just the "options" rows with the same column names and the
top-level fields come from the command line, which also overrides JSON values):
    {
      "underlying": "AMD",
      "spot": 424.54,                       # underlying price the chain was quoted against
      "valuation_date": "2026-11-27",       # date of the quotes; time to expiry counts from here
      "quote_time": "2026-11-27T13:00:00-05:00",   # time of the underlying quote, with offset
      "source": "moomoo CLI snapshot, read-only quote",
      "rate": 0.0423,                       # optional here; else --rate (continuous, decimal)
      "div_yield": 0.0,                     # optional continuous yield (decimal); default 0
      "dividends": [{"ex_date": "2027-02-10", "amount": 0.55}],   # optional discrete cash dividends
      "earnings_dates": ["2027-02-03"],     # optional; flagged if inside the short leg's life
      "options": [
        {"expiry": "2027-06-17", "strike": 330, "type": "call", "bid": 117.1, "ask": 119.3,
         "last": 118.0, "iv": 0.62, "open_interest": 812, "volume": 40, "delta": 0.81,
         "quote_time_utc": "2027-11-27T17:55:00+00:00"}
      ]
    }
    iv is a decimal (0.62 = 62%). delta, iv, last, volume, open_interest and the per-row quote
    time (quote_time_utc or quote_time, ISO with offset) are optional. Use either div_yield or
    dividends, not both. Rows expiring on or before valuation_date are skipped and counted.
    Duplicate rows (same expiry, strike and type) are an input error.

Rules (defaults; all configurable by flags):
    long leg : call, days to expiry >= 180 (~6 months), delta in [0.75, 0.85]
    short leg: call, days to expiry in [20, 60], delta in [0.20, 0.35], expiry before the long leg
    liquidity: both legs bid > 0, (ask - bid) / mid <= 10%, open interest >= 100, and (with
               --iv-source mid) an IV solved from the leg's own mid
    pair     : short strike > long strike + net debit (mid). Otherwise an assignment at the
               short strike, or a large rally, ends in a loss of about debit - width; such
               pairs are dropped (or kept and flagged with --keep-unsafe). The check is
               repeated at the natural debit and reported.
    quotes   : a leg quote more than --max-quote-age-min (30) minutes away from the underlying
               quote or from the other leg, outside 09:30-16:00 New York time, or with zero
               volume is flagged; --reject-stale drops such legs in screen mode.
    Delta for screening is the chain's delta if given, otherwise Black-Scholes delta.

Formulas:
    Black-Scholes-Merton with continuous yield q; N() via math.erf. Discrete dividends use the
    escrowed model: S_eff = S - sum(D * exp(-r * t_ex)) for ex-dates before the expiry.
    T = calendar days / 365 from valuation_date to expiry. Prices are European; for calls on a
    non-dividend payer this equals the American price, otherwise it is an approximation.
    Rate from a T-bill discount yield y (percent, D days): r = -ln(1 - y/100 * D/360) / (D/365).
    IV per leg: solved by bisection from the mid (default, --iv-source mid; falls back to the
    chain IV if the mid is outside no-arbitrage bounds, and the leg is then rejected in screen
    mode and flagged in pair mode), or the chain IV (--iv-source chain). Whenever a leg's BS
    value differs from its mid, the gap is reported and flagged: the P/L table then contains
    an instant model-vs-market gain or loss.
    mid = (bid + ask) / 2; natural debit = long ask - short bid; mid debit = long mid - short mid.
    Max loss ~= net debit: at the short expiry the long call is worth at least
    S - K_long * e^(-r tau) (less dividends to its expiry), so the spread value stays >= 0
    whether or not the pair rule holds. Excludes fees, exit spread and early assignment.
    At the short expiry the long leg is valued with BS at the same IV and rate, remaining time
    T_long - T_short (ASSUMPTION: IV and rate unchanged; exit at model value, no bid-ask); the
    short leg is worth its intrinsic. IV-shift scenarios re-value the long leg at IV + shift.
    Breakeven(s): roots of long_value(S) - max(S - K_short, 0) - debit = 0, by grid + bisection.
    100-share P/L = (P - S + cash dividends with ex-date in (valuation_date, short expiry]) x 100.
    Position greeks = (long - short) BS greeks x 100: delta in shares, gamma per $1,
    theta per calendar day ($), vega per 1 vol point ($).
    Early-assignment flag: an ex-dividend date falls on or before the short expiry and the short
    call's extrinsic value (mid - intrinsic, at current spot) is below the dividend.
    Probabilities: only model outputs (BS delta and N(d2) of the short call), labelled as such.

Outputs: JSON on stdout (inputs echo, rules, filter counts, ranked candidates with all tables),
optional JSON file (--out-json), optional Markdown tables (--out-md) and an optional P/L chart (--chart; needs matplotlib).
Standard library only. Deterministic. It never invents quotes; missing fields stay null.
"""
import argparse
import csv
import datetime as dt
import json
import math
import os
import re
import sys

DAYS_PER_YEAR = 365.0
DEFAULT_MOVES = [-30, -20, -15, -10, -5, 0, 5, 10, 15, 20, 30]
DEFAULT_IV_SHIFTS = [-10, -5, 5, 10]


class InputError(ValueError):
    pass


# ---------------------------------------------------------------- Black-Scholes core

def ncdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def npdf(x):
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def bs(S, K, T, r, q, sigma, kind="call"):
    """Black-Scholes-Merton price and greeks. theta per calendar day, vega per 1 vol point."""
    if S <= 0 or K <= 0:
        raise InputError("bs: S and K must be > 0")
    call = kind == "call"
    if T <= 0:
        intr = max(S - K, 0.0) if call else max(K - S, 0.0)
        itm = (S > K) if call else (S < K)
        return {"price": intr, "delta": (1.0 if itm else 0.0) * (1 if call else -1), "gamma": 0.0,
                "theta": 0.0, "vega": 0.0, "d1": None, "d2": None, "n_d2": 1.0 if itm else 0.0}
    dq, dr = math.exp(-q * T), math.exp(-r * T)
    if sigma <= 0:
        fwd = S * dq - K * dr
        p = max(fwd, 0.0) if call else max(-fwd, 0.0)
        itm = fwd > 0 if call else fwd < 0
        return {"price": p, "delta": (dq if itm else 0.0) * (1 if call else -1), "gamma": 0.0,
                "theta": 0.0, "vega": 0.0, "d1": None, "d2": None, "n_d2": 1.0 if itm else 0.0}
    sq = math.sqrt(T)
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / (sigma * sq)
    d2 = d1 - sigma * sq
    gamma = dq * npdf(d1) / (S * sigma * sq)
    vega = S * dq * npdf(d1) * sq / 100.0
    decay = -S * dq * npdf(d1) * sigma / (2 * sq)
    if call:
        price = S * dq * ncdf(d1) - K * dr * ncdf(d2)
        delta = dq * ncdf(d1)
        theta = decay - r * K * dr * ncdf(d2) + q * S * dq * ncdf(d1)
        n_d2 = ncdf(d2)
    else:
        price = K * dr * ncdf(-d2) - S * dq * ncdf(-d1)
        delta = -dq * ncdf(-d1)
        theta = decay + r * K * dr * ncdf(-d2) - q * S * dq * ncdf(-d1)
        n_d2 = ncdf(-d2)
    return {"price": price, "delta": delta, "gamma": gamma, "theta": theta / DAYS_PER_YEAR,
            "vega": vega, "d1": d1, "d2": d2, "n_d2": n_d2}


def implied_vol(price, S, K, T, r, q, kind="call", lo=1e-4, hi=5.0, tol=1e-8):
    """IV by bisection. Returns None if price is outside [BS(lo), BS(hi)] or T <= 0."""
    if price is None or T <= 0 or price <= 0:
        return None
    plo, phi = bs(S, K, T, r, q, lo, kind)["price"], bs(S, K, T, r, q, hi, kind)["price"]
    if price < plo - 1e-10 or price > phi + 1e-10:
        return None
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        if bs(S, K, T, r, q, mid, kind)["price"] < price:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    return 0.5 * (lo + hi)


def pv_dividends(dividends, t_from, t_to, r, val_date):
    """PV at t_from (years) of dividends with ex-date in (t_from, t_to]."""
    tot = 0.0
    for d in dividends:
        t = (d["ex_date"] - val_date).days / DAYS_PER_YEAR
        if t_from < t <= t_to:
            tot += d["amount"] * math.exp(-r * (t - t_from))
    return tot


def rate_from_discount_yield(yield_pct, days=91):
    """Continuous rate equivalent to a T-bill discount yield (percent) over `days`."""
    y = yield_pct / 100.0
    if not 0 <= y * days / 360.0 < 1:
        raise InputError(f"discount yield {yield_pct} with {days} days is not usable")
    return -math.log(1 - y * days / 360.0) / (days / DAYS_PER_YEAR)


# ---------------------------------------------------------------- times

def parse_time(s):
    """ISO timestamp with offset -> aware UTC datetime; None if missing or naive."""
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(str(s).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        return None
    return t.astimezone(dt.timezone.utc)


def ny_time(t_utc):
    """UTC -> naive New York local time (US DST rule since 2007)."""
    y = t_utc.year
    mar8 = dt.date(y, 3, 8)
    dst_start = dt.datetime.combine(mar8 + dt.timedelta(days=(6 - mar8.weekday()) % 7), dt.time(7), dt.timezone.utc)
    nov1 = dt.date(y, 11, 1)
    dst_end = dt.datetime.combine(nov1 + dt.timedelta(days=(6 - nov1.weekday()) % 7), dt.time(6), dt.timezone.utc)
    off = -4 if dst_start <= t_utc < dst_end else -5
    return (t_utc + dt.timedelta(hours=off)).replace(tzinfo=None)


def ny_label(t_utc):
    return None if t_utc is None else ny_time(t_utc).strftime("%Y-%m-%d %H:%M ET")


# ---------------------------------------------------------------- input handling

def _num(v, field, row, required=False, allow_zero=True):
    if v is None or (isinstance(v, str) and v.strip() == ""):
        if required:
            raise InputError(f"row {row}: '{field}' is required")
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise InputError(f"row {row}: '{field}' is not a number: {v!r}")
    if math.isnan(x) or math.isinf(x):
        raise InputError(f"row {row}: '{field}' must be a finite number, got {v!r}")
    if x < 0 or (x == 0 and not allow_zero):
        raise InputError(f"row {row}: '{field}' must be {'>' if not allow_zero else '>='} 0, got {v!r}")
    return x


def _float(v, what):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise InputError(f"{what} is not a number: {v!r}")
    if math.isnan(x) or math.isinf(x):
        raise InputError(f"{what} must be finite, got {v!r}")
    return x


def _date(v, what):
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        raise InputError(f"{what}: not an ISO date (YYYY-MM-DD): {v!r}")


def load_chain(path, overrides):
    if not os.path.exists(path):
        raise InputError(f"chain file not found: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as f:
            meta = {"options": list(csv.DictReader(f))}
    else:
        with open(path, encoding="utf-8-sig") as f:
            try:
                meta = json.load(f)
            except json.JSONDecodeError as e:
                raise InputError(f"chain file is not valid JSON: {e}")
        if not isinstance(meta, dict) or not isinstance(meta.get("options"), list):
            raise InputError("JSON chain must be an object with an 'options' list")
    for k, v in overrides.items():
        if v is not None:
            meta[k] = v
    for k in ("spot", "valuation_date", "rate"):
        if meta.get(k) in (None, ""):
            raise InputError(f"missing '{k}': give it in the chain file or with --{k.replace('_', '-')}")
    spot = _num(meta["spot"], "spot", "meta", True, allow_zero=False)
    rate = _float(meta["rate"], "rate")
    if not -0.05 <= rate <= 0.25:
        raise InputError(f"rate {rate} looks wrong: give a decimal such as 0.0415 for 4.15%")
    q = _float(meta.get("div_yield") or 0.0, "div_yield")
    if not 0 <= q <= 0.25:
        raise InputError(f"div_yield {q} looks wrong: give a decimal such as 0.012")
    vdate = _date(meta["valuation_date"], "valuation_date")
    divs = []
    for i, d in enumerate(meta.get("dividends") or []):
        if not isinstance(d, dict):
            raise InputError(f"dividends[{i}] must be an object with ex_date and amount")
        divs.append({"ex_date": _date(d.get("ex_date"), f"dividends[{i}].ex_date"),
                     "amount": _num(d.get("amount"), "amount", f"dividends[{i}]", True, allow_zero=False)})
    if divs and q > 0:
        raise InputError("give either div_yield or a dividends list, not both (double counting)")
    earn = [_date(e, "earnings_dates") for e in (meta.get("earnings_dates") or [])]
    warnings = []
    if not meta.get("source"):
        warnings.append("source not given: output is not citable until the quote source is stated")
    qt_utc = parse_time(meta.get("quote_time"))
    if not meta.get("quote_time"):
        warnings.append("quote_time not given: quote ages cannot be checked and the output is not citable as timed market data")
    elif qt_utc is None:
        warnings.append(f"quote_time {meta.get('quote_time')!r} has no time zone offset: quote ages not checked")
    opts, seen, skipped = [], set(), 0
    for i, o in enumerate(meta["options"], start=1):
        if not isinstance(o, dict):
            raise InputError(f"row {i}: each option row must be an object")
        kind = str(o.get("type", "")).strip().lower()
        kind = {"c": "call", "p": "put"}.get(kind, kind)
        if kind not in ("call", "put"):
            raise InputError(f"row {i}: type must be call or put, got {o.get('type')!r}")
        exp = _date(o.get("expiry"), f"row {i} expiry")
        if exp <= vdate:
            skipped += 1
            continue
        strike = _num(o.get("strike"), "strike", i, True, allow_zero=False)
        key = (exp, strike, kind)
        if key in seen:
            raise InputError(f"row {i}: duplicate contract {exp} {strike:g} {kind}")
        seen.add(key)
        bid = _num(o.get("bid"), "bid", i)
        ask = _num(o.get("ask"), "ask", i)
        crossed = bid is not None and ask is not None and bid > ask
        iv = _num(o.get("iv"), "iv", i)
        if iv is not None and iv > 5:
            raise InputError(f"row {i}: iv {iv} looks like a percent; give a decimal (0.62 = 62%)")
        delta = o.get("delta")
        if delta in (None, ""):
            delta = None
        else:
            delta = _float(delta, f"row {i}: 'delta'")
            if not -1 <= delta <= 1:
                raise InputError(f"row {i}: delta {delta} outside [-1, 1]")
        qraw = o.get("quote_time_utc") or o.get("quote_time") or None
        opts.append({"expiry": exp, "strike": strike,
                     "type": kind, "bid": bid, "ask": ask, "last": _num(o.get("last"), "last", i),
                     "iv_chain": iv, "open_interest": _num(o.get("open_interest"), "open_interest", i),
                     "volume": _num(o.get("volume"), "volume", i), "delta_chain": delta, "crossed": crossed,
                     "id": o.get("id") or None, "quote_time_raw": qraw, "quote_time_utc": parse_time(qraw)})
    if not opts:
        raise InputError("the chain has no option rows expiring after valuation_date"
                         + (f" ({skipped} expired/same-day rows skipped)" if skipped else ""))
    return {"underlying": meta.get("underlying") or "UNDERLYING", "spot": spot, "rate": rate, "q": q,
            "valuation_date": vdate, "quote_time": meta.get("quote_time"), "quote_time_utc": qt_utc,
            "source": meta.get("source"), "dividends": divs, "earnings_dates": earn, "options": opts,
            "rows_skipped_expired": skipped, "warnings": warnings}


# ---------------------------------------------------------------- leg enrichment

def enrich(o, ch, iv_source):
    S, r, q, vd = ch["spot"], ch["rate"], ch["q"], ch["valuation_date"]
    T = (o["expiry"] - vd).days / DAYS_PER_YEAR
    S_eff = S - pv_dividends(ch["dividends"], 0.0, T, r, vd)
    o = dict(o)
    o["dte"] = (o["expiry"] - vd).days
    o["T"] = T
    o["S_eff"] = S_eff
    o["key"] = f"{o['expiry'].isoformat()}:{o['strike']:g}"
    o["label"] = o["id"] or f"{ch['underlying']} {o['expiry'].isoformat()} {o['strike']:g}{'C' if o['type'] == 'call' else 'P'}"
    bid, ask = o["bid"], o["ask"]
    o["mid"] = (bid + ask) / 2 if bid is not None and ask is not None and not o["crossed"] else None
    o["spread_pct"] = ((ask - bid) / o["mid"] * 100) if o["mid"] else None
    intr = max(S - o["strike"], 0.0) if o["type"] == "call" else max(o["strike"] - S, 0.0)
    o["intrinsic"] = intr
    o["extrinsic"] = (o["mid"] - intr) if o["mid"] is not None else None
    iv_mid = implied_vol(o["mid"], S_eff, o["strike"], T, r, q, o["type"]) if o["mid"] else None
    o["iv_mid"] = iv_mid
    if iv_source == "chain":
        iv, src = (o["iv_chain"], "chain") if o["iv_chain"] else (iv_mid, "mid")
    else:
        iv, src = (iv_mid, "mid") if iv_mid else (o["iv_chain"], "chain")
    o["iv"], o["iv_used_source"] = iv, (src if iv else None)
    o["bs"] = bs(S_eff, o["strike"], T, r, q, iv, o["type"]) if iv else None
    o["model_minus_mid"] = (o["bs"]["price"] - o["mid"]) if o["bs"] and o["mid"] is not None else None
    if o["delta_chain"] is not None:
        o["delta_screen"], o["delta_screen_source"] = o["delta_chain"], "chain"
    elif o["bs"]:
        o["delta_screen"], o["delta_screen_source"] = o["bs"]["delta"], "bs"
    else:
        o["delta_screen"], o["delta_screen_source"] = None, None
    return o


def liquidity_ok(o, rules):
    why = []
    if o["crossed"]:
        why.append(f"crossed quote (bid {o['bid']} > ask {o['ask']})")
    elif o["mid"] is None:
        why.append("no bid/ask")
    else:
        if not o["bid"] or o["bid"] <= 0:
            why.append("bid is 0")
        if o["spread_pct"] is not None and o["spread_pct"] > rules["max_spread_pct"]:
            why.append(f"spread {o['spread_pct']:.1f}% > {rules['max_spread_pct']}%")
    if o["open_interest"] is None:
        if rules["min_oi"] > 0:
            why.append("open interest missing")
    elif o["open_interest"] < rules["min_oi"]:
        why.append(f"OI {o['open_interest']:g} < {rules['min_oi']}")
    if o["iv"] is None:
        why.append("no IV (mid outside BS bounds and no chain IV)")
    elif rules.get("iv_source", "mid") == "mid" and o["iv_used_source"] != "mid" and o["mid"] is not None:
        why.append("IV not solvable from the mid (mid outside BS bounds); chain IV would mark the leg away from its market")
    return why


def quote_issues(o, ch, rules):
    """Quote-quality problems of one leg: age vs the underlying quote, session hours, volume."""
    why = []
    max_age = rules.get("max_quote_age_min", 30)
    t = o["quote_time_utc"]
    if t is None:
        if o["quote_time_raw"]:
            why.append(f"quote time {o['quote_time_raw']!r} unreadable or without offset")
    else:
        u = ch.get("quote_time_utc")
        if u is not None:
            gap = (u - t).total_seconds() / 60.0
            if abs(gap) > max_age:
                why.append(f"quote {abs(gap):.0f} min {'older' if gap > 0 else 'newer'} than the underlying quote")
        ny = ny_time(t)
        hm = ny.hour * 60 + ny.minute
        if ny.weekday() >= 5 or hm < 9 * 60 + 30 or hm > 16 * 60:
            why.append(f"quote time {ny.strftime('%H:%M')} ET is outside the 09:30-16:00 options session")
    if o["volume"] is None:
        why.append("volume not reported (no trades recorded?)")
    elif o["volume"] == 0:
        why.append("no volume on the quote day")
    return why


# ---------------------------------------------------------------- pair analysis

def r4(x):
    return None if x is None else round(x, 4)


def long_value_at(ch, lg, S_T, t_short, iv=None):
    """BS value of the long leg at the short expiry for underlying S_T (same rate; IV given or unchanged)."""
    tau = lg["T"] - t_short
    S_eff = S_T - pv_dividends(ch["dividends"], t_short, lg["T"], ch["rate"], ch["valuation_date"])
    if S_eff <= 0:
        return 0.0
    return bs(S_eff, lg["strike"], tau, ch["rate"], ch["q"], lg["iv"] if iv is None else iv, "call")["price"]


def breakevens(ch, lg, sh, debit, iv=None):
    t_s = sh["T"]
    f = lambda S: long_value_at(ch, lg, S, t_s, iv) - max(S - sh["strike"], 0.0) - debit
    lo, hi, n = 0.05 * ch["spot"], 4.0 * ch["spot"], 2000
    xs = [lo + (hi - lo) * i / n for i in range(n + 1)]
    roots = []
    prev_x, prev_f = xs[0], f(xs[0])
    for x in xs[1:]:
        fx = f(x)
        if prev_f == 0:
            roots.append(prev_x)
        elif prev_f * fx < 0:
            a, b, fa = prev_x, x, prev_f
            for _ in range(100):
                m = 0.5 * (a + b)
                fm = f(m)
                if fa * fm <= 0:
                    b = m
                else:
                    a, fa = m, fm
            roots.append(0.5 * (a + b))
        prev_x, prev_f = x, fx
    return roots


def analyze_pair(ch, lg, sh, rules, moves, iv_shifts=None):
    S = ch["spot"]
    iv_shifts = DEFAULT_IV_SHIFTS if iv_shifts is None else iv_shifts
    debit_mid = lg["mid"] - sh["mid"]
    debit_nat = lg["ask"] - sh["bid"]
    width = sh["strike"] - lg["strike"]
    be_mid = breakevens(ch, lg, sh, debit_mid)
    be_nat = breakevens(ch, lg, sh, debit_nat)
    t_s = sh["T"]
    div_cash = sum(d["amount"] for d in ch["dividends"] if ch["valuation_date"] < d["ex_date"] <= sh["expiry"])
    prices = sorted(set([round(S * (1 + m / 100.0), 2) for m in moves] + [sh["strike"]] + [round(b, 2) for b in be_mid]))
    table = []
    for P in prices:
        lv = long_value_at(ch, lg, P, t_s)
        sv = max(P - sh["strike"], 0.0)
        pl = (lv - sv - debit_mid) * 100
        sh_pl = (P - S + div_cash) * 100
        table.append({"price": round(P, 2), "move_pct": r4((P / S - 1) * 100), "long_value": r4(lv),
                      "short_value": r4(sv), "spread_value": r4(lv - sv),
                      "pl_mid_entry": round(pl, 2), "pl_natural_entry": round(pl - (debit_nat - debit_mid) * 100, 2),
                      "pl_pct_of_debit_mid": r4(pl / (debit_mid * 100) * 100) if debit_mid > 0 else None,
                      "shares_pl": round(sh_pl, 2), "shares_pl_pct": r4(sh_pl / (S * 100) * 100)})
    flat = (long_value_at(ch, lg, S, t_s) - max(S - sh["strike"], 0.0) - debit_mid)
    # long leg at the short expiry, price unchanged: vega and IV-shift scenarios (short leg has expired)
    S_eff_ts = S - pv_dividends(ch["dividends"], t_s, lg["T"], ch["rate"], ch["valuation_date"])
    lg_ts = bs(S_eff_ts, lg["strike"], lg["T"] - t_s, ch["rate"], ch["q"], lg["iv"], "call") if S_eff_ts > 0 else None
    iv_rows = []
    for pts in iv_shifts:
        iv2 = lg["iv"] + pts / 100.0
        if iv2 <= 0:
            iv_rows.append({"long_iv_shift_pts": pts, "long_iv": None, "pl_if_unchanged": None,
                            "change_vs_base": None, "breakevens_mid": []})
            continue
        fl2 = long_value_at(ch, lg, S, t_s, iv2) - max(S - sh["strike"], 0.0) - debit_mid
        iv_rows.append({"long_iv_shift_pts": pts, "long_iv": r4(iv2), "pl_if_unchanged": round(fl2 * 100, 2),
                        "change_vs_base": round((fl2 - flat) * 100, 2),
                        "breakevens_mid": [round(b, 2) for b in breakevens(ch, lg, sh, debit_mid, iv2)]})
    gl, gs = lg["bs"], sh["bs"]
    greeks = {k: r4((gl[k] - gs[k]) * 100) for k in ("delta", "gamma", "theta", "vega")}
    flags = []
    cushion_mid, cushion_nat = width - debit_mid, width - debit_nat
    if cushion_mid <= 0:
        flags.append(f"ASSIGNMENT LOSS: short strike - long strike ({width:g}) <= mid debit ({debit_mid:.2f}); "
                     f"a big rally or an assignment ends in a loss of about {debit_mid - width:.2f} per share")
    elif cushion_nat <= 0:
        flags.append(f"assignment check fails at natural debit ({debit_nat:.2f} >= width {width:g})")
    if sh["intrinsic"] > 0:
        flags.append("short call is already in the money")
    for leg, name in ((lg, "long"), (sh, "short")):
        why = liquidity_ok(leg, rules)
        if why:
            flags.append(f"{name} leg liquidity: " + "; ".join(why))
        if leg["model_minus_mid"] is not None and abs(leg["model_minus_mid"]) > 0.01:
            flags.append(f"{name} leg valued with {leg['iv_used_source']} IV: BS {leg['bs']['price']:.2f} vs mid {leg['mid']:.2f}; "
                         "the P/L table includes this model-vs-market gap")
        qi = quote_issues(leg, ch, rules)
        if qi:
            flags.append(f"{name} leg quote: " + "; ".join(qi))
    gap_entry = None
    if lg["model_minus_mid"] is not None and sh["model_minus_mid"] is not None:
        gap_entry = (lg["model_minus_mid"] - sh["model_minus_mid"]) * 100
    tl, ts = lg["quote_time_utc"], sh["quote_time_utc"]
    leg_gap_min = None
    if tl is not None and ts is not None:
        leg_gap_min = abs((tl - ts).total_seconds()) / 60.0
        if leg_gap_min > rules.get("max_quote_age_min", 30):
            flags.append(f"legs quoted {leg_gap_min:.0f} min apart (long {ny_label(tl)}, short {ny_label(ts)})")
    elif tl is None or ts is None:
        flags.append("leg quote time(s) not given: staleness not checked")
    div_rows = []
    for d in ch["dividends"]:
        if ch["valuation_date"] < d["ex_date"] <= sh["expiry"]:
            risk = sh["extrinsic"] is not None and sh["extrinsic"] < d["amount"]
            div_rows.append({"ex_date": d["ex_date"].isoformat(), "days_to_ex": (d["ex_date"] - ch["valuation_date"]).days,
                             "amount": d["amount"], "short_extrinsic_now": r4(sh["extrinsic"]),
                             "early_assignment_risk": risk})
            if risk:
                flags.append(f"EARLY ASSIGNMENT RISK: ex-dividend {d['ex_date']} before short expiry and short extrinsic "
                             f"{sh['extrinsic']:.2f} < dividend {d['amount']:.2f}")
    if not ch["dividends"]:
        div_note = ("no discrete dividends in the input" + (f"; continuous yield {ch['q']:.4f} used, ex-dates unknown, "
                    "early-assignment check not possible" if ch["q"] > 0 else ""))
    else:
        div_note = (f"{len(div_rows)} ex-dividend date(s) on or before the short expiry; "
                    f"100-share P/L includes {div_cash:.2f} per share of cash dividends")
    earn = [e.isoformat() for e in ch["earnings_dates"] if ch["valuation_date"] < e <= sh["expiry"]]
    if earn:
        flags.append("earnings date(s) inside the short leg's life: " + ", ".join(earn))
    if lg["extrinsic"] is not None and lg["mid"] and lg["extrinsic"] / lg["mid"] > 0.25:
        flags.append(f"long leg is {lg['extrinsic'] / lg['mid'] * 100:.0f}% time value (deeper ITM would cost less extrinsic)")

    def leg_out(o):
        return {"label": o["label"], "expiry": o["expiry"].isoformat(), "dte": o["dte"], "strike": o["strike"],
                "bid": o["bid"], "ask": o["ask"], "mid": r4(o["mid"]), "last": o["last"],
                "spread_pct": r4(o["spread_pct"]), "open_interest": o["open_interest"], "volume": o["volume"],
                "quote_time_utc": o["quote_time_utc"].isoformat() if o["quote_time_utc"] else None,
                "quote_time_ny": ny_label(o["quote_time_utc"]),
                "iv_chain": r4(o["iv_chain"]), "iv_from_mid": r4(o["iv_mid"]), "iv_used": r4(o["iv"]),
                "iv_used_source": o["iv_used_source"], "delta_chain": r4(o["delta_chain"]),
                "delta_bs": r4(o["bs"]["delta"]), "intrinsic": r4(o["intrinsic"]), "extrinsic": r4(o["extrinsic"]),
                "bs_value": r4(o["bs"]["price"]), "bs_minus_mid": r4(o["model_minus_mid"])}

    return {
        "long": leg_out(lg), "short": leg_out(sh),
        "net_debit_mid": r4(debit_mid), "net_debit_natural": r4(debit_nat),
        "capital_per_spread_mid": round(debit_mid * 100, 2), "capital_per_spread_natural": round(debit_nat * 100, 2),
        "max_loss_mid": round(debit_mid * 100, 2), "max_loss_natural": round(debit_nat * 100, 2),
        "max_loss_note": ("~ net debit x 100 (upper bound at the short expiry; excludes fees, exit spread and "
                          "early-assignment handling); the pair rule governs the upside/assignment outcome, not max loss"),
        "strike_width": width, "assignment_cushion_mid": r4(cushion_mid), "assignment_cushion_natural": r4(cushion_nat),
        "assignment_safe_mid": cushion_mid > 0, "assignment_safe_natural": cushion_nat > 0,
        "model_minus_market_at_entry_per_spread": None if gap_entry is None else round(gap_entry, 2),
        "leg_quote_gap_min": None if leg_gap_min is None else round(leg_gap_min, 1),
        "breakevens_at_short_expiry_mid": [round(b, 2) for b in be_mid],
        "breakevens_at_short_expiry_natural": [round(b, 2) for b in be_nat],
        "breakeven_assumption": ("long leg valued with Black-Scholes at the short expiry, same IV and rate as today, "
                                 "exit at model value (no bid-ask); short leg at intrinsic"),
        "pl_if_unchanged_at_short_expiry": round(flat * 100, 2),
        "return_if_unchanged_pct_of_debit": r4(flat / debit_mid * 100) if debit_mid > 0 else None,
        "short_premium_pct_of_debit": r4(sh["mid"] / debit_mid * 100) if debit_mid > 0 else None,
        "long_leg_at_short_expiry_if_unchanged": None if lg_ts is None else {
            "value": r4(lg_ts["price"]), "delta": r4(lg_ts["delta"]), "vega_per_pt_per_spread": r4(lg_ts["vega"] * 100),
            "days_left": lg["dte"] - sh["dte"]},
        "iv_shift_scenarios_at_short_expiry": iv_rows,
        "iv_shift_note": "long leg IV shifted by the given vol points at the short expiry, price unchanged; the short leg has expired and has no vega",
        "position_greeks_per_spread": greeks,
        "model_probabilities": {
            "short_call_bs_delta": r4(gs["delta"]),
            "short_call_bs_N_d2_finish_itm": r4(gs["n_d2"]),
            "label": "Black-Scholes model outputs (risk-neutral, lognormal); not forecasts",
        },
        "shares_comparison": {"capital_100_shares": round(S * 100, 2),
                              "capital_ratio_spread_to_shares": r4(debit_mid / S),
                              "delta_shares_equivalent": greeks["delta"],
                              "dividends_received_by_shares_per_share": r4(div_cash)},
        "dividends": div_rows, "dividend_note": div_note, "earnings_inside_short": earn,
        "pl_table_at_short_expiry": table, "flags": flags,
    }


SORT_KEYS = {
    "flat_return": lambda c: ((-c["return_if_unchanged_pct_of_debit"]) if c["return_if_unchanged_pct_of_debit"] is not None else 1e9,),
    "breakeven": lambda c: ((c["breakevens_at_short_expiry_mid"] or [1e18])[0],),
    "debit": lambda c: (c["net_debit_mid"],),
    "cushion": lambda c: (-c["assignment_cushion_mid"],),
}


def run(ch, rules, moves, iv_source="mid", pairs=None, top=5, sort="flat_return", keep_unsafe=False, iv_shifts=None):
    legs = [enrich(o, ch, iv_source) for o in ch["options"] if o["type"] == "call"]
    if not legs:
        raise InputError("no call rows in the chain")
    by_key = {o["key"]: o for o in legs}
    counts = {"rows_skipped_expired": ch.get("rows_skipped_expired", 0), "calls_in_chain": len(legs)}
    if pairs:
        out = []
        for lk, sk in pairs:
            for k in (lk, sk):
                if k not in by_key:
                    raise InputError(f"--pair leg {k!r} not in the chain (use EXPIRY:STRIKE, e.g. 2027-06-17:330)")
            lg, sh = by_key[lk], by_key[sk]
            if sh["expiry"] >= lg["expiry"] or sh["strike"] <= lg["strike"]:
                raise InputError(f"--pair {lk} {sk}: short leg must expire earlier and have a higher strike")
            for leg in (lg, sh):
                if leg["mid"] is None or leg["iv"] is None:
                    raise InputError(f"--pair leg {leg['key']}: needs bid, ask and a usable IV")
            out.append(analyze_pair(ch, lg, sh, rules, moves, iv_shifts))
        return {"mode": "pairs", "counts": counts, "candidates": out, "candidates_total": len(out)}

    def in_band(o, band):
        return o["delta_screen"] is not None and band[0] <= o["delta_screen"] <= band[1]

    longs = [o for o in legs if o["dte"] >= rules["long_min_days"] and in_band(o, rules["long_delta"])]
    shorts = [o for o in legs if rules["short_days"][0] <= o["dte"] <= rules["short_days"][1] and in_band(o, rules["short_delta"])]
    counts["long_delta_dte_ok"], counts["short_delta_dte_ok"] = len(longs), len(shorts)
    rejected, rejected_q = [], []
    for name, group in (("long", longs), ("short", shorts)):
        keep = []
        for o in group:
            why = liquidity_ok(o, rules)
            if why:
                rejected.append({"leg": name, "contract": o["label"], "reasons": why})
            else:
                keep.append(o)
        group[:] = keep
    counts["long_liquid"], counts["short_liquid"] = len(longs), len(shorts)
    stale = 0
    for name, group in (("long", longs), ("short", shorts)):
        keep = []
        for o in group:
            qi = quote_issues(o, ch, rules)
            if qi:
                stale += 1
                rejected_q.append({"leg": name, "contract": o["label"], "quote_time_ny": ny_label(o["quote_time_utc"]),
                                   "reasons": qi, "dropped": bool(rules.get("reject_stale"))})
                if rules.get("reject_stale"):
                    continue
            keep.append(o)
        group[:] = keep
    counts["liquid_legs_with_quote_issues"] = stale
    if rules.get("reject_stale"):
        counts["long_after_quote_check"], counts["short_after_quote_check"] = len(longs), len(shorts)
    cands, unsafe = [], 0
    for lg in longs:
        for sh in shorts:
            if sh["expiry"] >= lg["expiry"] or sh["strike"] <= lg["strike"]:
                continue
            if sh["strike"] - lg["strike"] <= lg["mid"] - sh["mid"]:
                unsafe += 1
                if not keep_unsafe:
                    continue
            cands.append(analyze_pair(ch, lg, sh, rules, moves, iv_shifts))
    counts["pairs_failing_assignment_check"] = unsafe
    counts["pairs_kept"] = len(cands)
    keyf = SORT_KEYS[sort]
    cands.sort(key=lambda c: keyf(c) + (c["short"]["expiry"], c["long"]["expiry"], c["long"]["strike"], c["short"]["strike"]))
    return {"mode": "screen", "counts": counts, "rejected_for_liquidity": rejected,
            "quote_quality_issues": rejected_q, "candidates": cands[:top], "candidates_total": len(cands)}


# ---------------------------------------------------------------- Markdown / chart

def _f(x, nd=2):
    if x is None:
        return "n/a"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, (int, float)):
        if abs(x) < 0.5 * 10 ** (-nd):
            x = 0.0  # no "-0.00"
        return f"{x:,.{nd}f}"
    return str(x)


def to_markdown(res):
    L = []
    inp = res["inputs"]
    L.append(f"## PMCC screen: {inp['underlying']} (spot {inp['spot']}, quotes {inp.get('quote_time_ny') or inp['quote_time'] or inp['valuation_date']})\n")
    L.append(f"Source: {inp['source'] or 'not given'}. Rate {inp['rate']}"
             + (f" ({inp['rate_derivation']})" if inp.get("rate_derivation") else "")
             + f", dividend yield {inp['div_yield']}, IV source: {res['rules']['iv_source']}.\n")
    for w in inp.get("warnings") or []:
        L.append(f"WARNING: {w}\n")
    L.append("Labels: bid/ask/OI/volume/quote times = Market data; debit, width - debit, greeks = Calculation; "
             "breakevens, P/L tables and IV shifts = Scenario (BS, stated assumptions); BS delta and N(d2) = model output.\n")
    L.append("| Filter step | Count |\n| --- | --- |")
    for k, v in res["result"]["counts"].items():
        L.append(f"| {k} | {v} |")
    L.append("")
    cs = res["result"]["candidates"]
    if not cs:
        L.append(("No pair passed the rules.\n" if not res["result"].get("candidates_total")
                  else f"{res['result']['candidates_total']} pairs passed but none are shown.\n"))
        return "\n".join(L)
    if res["result"].get("candidates_total", len(cs)) > len(cs):
        L.append(f"Showing the top {len(cs)} of {res['result']['candidates_total']} pairs kept.\n")
    L.append("| # | Long leg | Short leg | Debit mid | Debit natural | Width - debit | Breakeven (mid) | P/L if unchanged | Short BS delta |")
    L.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for i, c in enumerate(cs, 1):
        L.append(f"| {i} | {c['long']['label']} | {c['short']['label']} | {_f(c['net_debit_mid'])} | {_f(c['net_debit_natural'])} | "
                 f"{_f(c['assignment_cushion_mid'])} | {', '.join(_f(b) for b in c['breakevens_at_short_expiry_mid']) or 'none'} | "
                 f"{_f(c['pl_if_unchanged_at_short_expiry'])} | {_f(c['model_probabilities']['short_call_bs_delta'], 3)} |")
    L.append("")
    for i, c in enumerate(cs, 1):
        L.append(f"### Candidate {i}: long {c['long']['label']} / short {c['short']['label']}\n")
        L.append("| Leg | DTE | Strike | Bid | Ask | Mid | Spread % | OI | Volume | Quote time | IV used | Delta (chain) | Delta (BS) | Extrinsic |")
        L.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for nm in ("long", "short"):
            g = c[nm]
            L.append(f"| {nm} | {g['dte']} | {_f(g['strike'])} | {_f(g['bid'])} | {_f(g['ask'])} | {_f(g['mid'])} | "
                     f"{_f(g['spread_pct'], 1)} | {_f(g['open_interest'], 0)} | {_f(g['volume'], 0)} | {g['quote_time_ny'] or 'n/a'} | "
                     f"{_f(g['iv_used'], 4)} | {_f(g['delta_chain'], 3)} | {_f(g['delta_bs'], 3)} | {_f(g['extrinsic'])} |")
        gk = c["position_greeks_per_spread"]
        sc = c["shares_comparison"]
        lt = c["long_leg_at_short_expiry_if_unchanged"] or {}
        L.append("")
        L.append("| Item | Value |\n| --- | --- |")
        rows = [("Net debit, mid / natural ($ per spread)", f"{_f(c['capital_per_spread_mid'])} / {_f(c['capital_per_spread_natural'])}"),
                ("Max loss, mid / natural ($; upper bound at short expiry, excl. fees and exit spread)", f"{_f(c['max_loss_mid'])} / {_f(c['max_loss_natural'])}"),
                ("Strike width - debit, mid / natural", f"{_f(c['assignment_cushion_mid'])} / {_f(c['assignment_cushion_natural'])}"),
                ("Breakeven at short expiry, mid entry", ", ".join(_f(b) for b in c["breakevens_at_short_expiry_mid"]) or "none"),
                ("Breakeven at short expiry, natural entry", ", ".join(_f(b) for b in c["breakevens_at_short_expiry_natural"]) or "none"),
                ("P/L at short expiry if price unchanged ($)", _f(c["pl_if_unchanged_at_short_expiry"])),
                ("Model minus market at entry ($ per spread)", _f(c["model_minus_market_at_entry_per_spread"])),
                ("Short premium as % of debit", _f(c["short_premium_pct_of_debit"])),
                ("Position delta (shares) / gamma / theta $/day / vega $/pt (today)", f"{_f(gk['delta'])} / {_f(gk['gamma'], 4)} / {_f(gk['theta'])} / {_f(gk['vega'])}"),
                ("Long leg at short expiry if unchanged: value / delta / vega $/pt", f"{_f(lt.get('value'))} / {_f(lt.get('delta'), 3)} / {_f(lt.get('vega_per_pt_per_spread'))}"),
                ("Short call BS delta / N(d2) (model output)", f"{_f(c['model_probabilities']['short_call_bs_delta'], 3)} / {_f(c['model_probabilities']['short_call_bs_N_d2_finish_itm'], 3)}"),
                ("Capital for 100 shares ($) / spread as % of it", f"{_f(sc['capital_100_shares'])} / {_f(sc['capital_ratio_spread_to_shares'] * 100)}%"),
                ("Legs quoted apart (min)", _f(c["leg_quote_gap_min"], 0)),
                ("Dividends", c["dividend_note"])]
        for a, b in rows:
            L.append(f"| {a} | {b} |")
        L.append("")
        L.append("| Long-leg IV shift at short expiry (pts) | Long IV | P/L if price unchanged ($) | Change vs base ($) | Breakeven (mid) |")
        L.append("| --- | --- | --- | --- | --- |")
        for s in c["iv_shift_scenarios_at_short_expiry"]:
            L.append(f"| {s['long_iv_shift_pts']:+g} | {_f(s['long_iv'], 4)} | {_f(s['pl_if_unchanged'])} | {_f(s['change_vs_base'])} | "
                     f"{', '.join(_f(b) for b in s['breakevens_mid']) or 'none'} |")
        L.append("")
        L.append("| Price at short expiry | Move % | Long value | Short value | P/L mid entry | P/L natural entry | P/L % of debit | 100 shares P/L (incl. dividends) | Shares % |")
        L.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for t in c["pl_table_at_short_expiry"]:
            L.append(f"| {_f(t['price'])} | {_f(t['move_pct'], 1)} | {_f(t['long_value'])} | {_f(t['short_value'])} | {_f(t['pl_mid_entry'])} | "
                     f"{_f(t['pl_natural_entry'])} | {_f(t['pl_pct_of_debit_mid'], 1)} | {_f(t['shares_pl'])} | {_f(t['shares_pl_pct'], 1)} |")
        L.append("")
        L.append("Flags: " + ("; ".join(c["flags"]) if c["flags"] else "none") + "\n")
    L.append(f"Assumption: {cs[0]['breakeven_assumption']}. Research only; no orders.\n")
    return "\n".join(L)


def make_chart(res, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return "matplotlib not available; chart skipped"
    cs = res["result"]["candidates"]
    if not cs:
        return "no candidates; chart skipped"
    c = cs[0]
    t = c["pl_table_at_short_expiry"]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot([r["price"] for r in t], [r["pl_mid_entry"] for r in t], marker="o", label="PMCC (1 spread, mid entry)")
    ax.plot([r["price"] for r in t], [r["shares_pl"] for r in t], linestyle="--", label="100 shares")
    ax.axhline(0, color="grey", linewidth=0.8)
    ax.set_xlabel("Underlying price at short expiry")
    ax.set_ylabel("P/L ($)")
    ax.set_title(f"{res['inputs']['underlying']} PMCC #1 at short expiry (BS, IV unchanged)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


# ---------------------------------------------------------------- moomoo converter

CODE_RE = re.compile(r"^[A-Z]+\.(?P<root>[A-Z.]+?)(?P<ymd>\d{6})(?P<cp>[CP])\d+$")


def from_moomoo(raw, spot=None, source=None, underlying=None):
    snaps = raw.get("snapshots") or raw.get("snapshot_list")
    if not snaps:
        raise InputError("moomoo raw file needs a 'snapshots' or 'snapshot_list' list")
    uq = raw.get("underlying_quote")
    if isinstance(uq, list) and uq:
        uq = uq[0]
    if spot is None:
        if not uq or uq.get("last_price") is None:
            raise InputError("no underlying quote in the raw file: pass --spot")
        spot = uq["last_price"]
    vdate = (uq or {}).get("data_date") or snaps[0].get("data_date")
    qt = None
    if uq and uq.get("data_time"):
        qt = dt.datetime.fromtimestamp(uq["data_time"] / 1000, dt.timezone.utc).isoformat()
    opts = []
    for s in snaps:
        m = CODE_RE.match(s.get("code", ""))
        if not m:
            raise InputError(f"cannot parse option code {s.get('code')!r}")
        y = m.group("ymd")
        iv = s.get("option_implied_volatility")
        opts.append({"id": s["code"], "expiry": f"20{y[:2]}-{y[2:4]}-{y[4:]}", "strike": s.get("option_strike_price"),
                     "type": "call" if m.group("cp") == "C" else "put", "bid": s.get("bid_price"), "ask": s.get("ask_price"),
                     "last": s.get("last_price"), "iv": (iv / 100.0) if iv is not None else None,
                     "open_interest": s.get("option_open_interest"), "volume": s.get("volume"), "delta": s.get("delta"),
                     "quote_time_utc": dt.datetime.fromtimestamp(s["update_time"] / 1000, dt.timezone.utc).isoformat()
                     if s.get("update_time") else None})
    opts.sort(key=lambda o: (o["expiry"], o["type"], o["strike"]))
    return {"underlying": underlying or (uq or {}).get("code", "").split(".")[-1] or None, "spot": spot,
            "valuation_date": vdate, "quote_time": qt, "source": source or "moomoo CLI snapshot (read-only quote)",
            "options": opts}


# ---------------------------------------------------------------- CLI

def build_rules(a):
    return {"long_delta": a.long_delta, "long_min_days": a.long_min_days, "short_delta": a.short_delta,
            "short_days": a.short_days, "max_spread_pct": a.max_spread_pct, "min_oi": a.min_oi,
            "iv_source": a.iv_source, "sort": a.sort, "keep_unsafe": a.keep_unsafe,
            "max_quote_age_min": a.max_quote_age_min, "reject_stale": a.reject_stale}


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    an = sub.add_parser("analyze", help="screen a chain or analyse given pairs")
    an.add_argument("chain")
    an.add_argument("--underlying")
    an.add_argument("--spot", type=float)
    an.add_argument("--valuation-date")
    an.add_argument("--quote-time")
    an.add_argument("--source")
    an.add_argument("--rate", type=float, help="continuous risk-free rate, decimal (required unless in the file)")
    an.add_argument("--rate-from-discount-yield", type=float, metavar="PCT",
                    help="derive the continuous rate from a T-bill discount yield in percent (e.g. ^IRX 4.153)")
    an.add_argument("--discount-days", type=int, default=91, help="days to maturity of that T-bill (default 91)")
    an.add_argument("--div-yield", type=float)
    an.add_argument("--long-delta", type=float, nargs=2, default=[0.75, 0.85])
    an.add_argument("--long-min-days", type=int, default=180)
    an.add_argument("--short-delta", type=float, nargs=2, default=[0.20, 0.35])
    an.add_argument("--short-days", type=int, nargs=2, default=[20, 60])
    an.add_argument("--max-spread-pct", type=float, default=10.0)
    an.add_argument("--min-oi", type=float, default=100)
    an.add_argument("--iv-source", choices=["mid", "chain"], default="mid")
    an.add_argument("--sort", choices=["flat_return", "breakeven", "debit", "cushion"], default="flat_return")
    an.add_argument("--top", type=int, default=5)
    an.add_argument("--keep-unsafe", action="store_true", help="keep pairs failing short strike > long strike + debit (flagged)")
    an.add_argument("--max-quote-age-min", type=float, default=30.0,
                    help="flag a leg quote this many minutes away from the underlying quote or the other leg")
    an.add_argument("--reject-stale", action="store_true", help="in screen mode, drop legs with quote-quality issues")
    an.add_argument("--pair", nargs=2, action="append", metavar=("LONG", "SHORT"), help="EXPIRY:STRIKE of each leg")
    an.add_argument("--moves", type=float, nargs="+", default=DEFAULT_MOVES, help="price moves in % for the P/L table")
    an.add_argument("--iv-shifts", type=float, nargs="+", default=DEFAULT_IV_SHIFTS,
                    help="long-leg IV shifts in vol points for the scenario table at the short expiry")
    an.add_argument("--out-md")
    an.add_argument("--out-json", help="also write the JSON result to this file (UTF-8)")
    an.add_argument("--chart")
    mm = sub.add_parser("from-moomoo", help="convert raw moomoo snapshot JSON to the chain schema")
    mm.add_argument("raw")
    mm.add_argument("--out", required=True)
    mm.add_argument("--spot", type=float)
    mm.add_argument("--source")
    mm.add_argument("--underlying")
    a = p.parse_args(argv)
    try:
        if a.cmd == "from-moomoo":
            if not os.path.exists(a.raw):
                raise InputError(f"raw file not found: {a.raw}")
            with open(a.raw, encoding="utf-8-sig") as f:
                raw = json.load(f)
            chain = from_moomoo(raw, a.spot, a.source, a.underlying)
            with open(a.out, "w", encoding="utf-8") as f:
                json.dump(chain, f, ensure_ascii=False, indent=1)
            print(json.dumps({"written": a.out, "options": len(chain["options"]), "spot": chain["spot"],
                              "valuation_date": chain["valuation_date"], "quote_time": chain["quote_time"]}, ensure_ascii=False, indent=2))
            return 0
        for lo, hi, nm in ((*a.long_delta, "long-delta"), (*a.short_delta, "short-delta")):
            if not 0 < lo <= hi < 1:
                raise InputError(f"--{nm} must be two numbers with 0 < low <= high < 1")
        if a.short_days[0] > a.short_days[1] or a.short_days[0] < 1:
            raise InputError("--short-days must be MIN MAX with 1 <= MIN <= MAX")
        if a.top < 1:
            raise InputError("--top must be >= 1")
        if any(m <= -100 for m in a.moves):
            raise InputError("--moves must all be > -100 (a price cannot fall below zero)")
        if a.max_quote_age_min <= 0:
            raise InputError("--max-quote-age-min must be > 0")
        rate_derivation = None
        if a.rate_from_discount_yield is not None:
            if a.rate is not None:
                raise InputError("give --rate or --rate-from-discount-yield, not both")
            if a.discount_days < 1:
                raise InputError("--discount-days must be >= 1")
            a.rate = round(rate_from_discount_yield(a.rate_from_discount_yield, a.discount_days), 6)
            rate_derivation = (f"continuous equivalent of a {a.rate_from_discount_yield}% discount yield on a "
                               f"{a.discount_days}-day bill: -ln(1 - y*{a.discount_days}/360)/({a.discount_days}/365)")
        ch = load_chain(a.chain, {"underlying": a.underlying, "spot": a.spot, "valuation_date": a.valuation_date,
                                  "quote_time": a.quote_time, "source": a.source, "rate": a.rate, "div_yield": a.div_yield})
        rules = build_rules(a)
        result = run(ch, rules, a.moves, a.iv_source, a.pair, a.top, a.sort, a.keep_unsafe, a.iv_shifts)
    except (InputError, json.JSONDecodeError) as e:
        print(f"input error: {e}", file=sys.stderr)
        return 2
    res = {"module": "pmcc", "research_only": True,
           "inputs": {"underlying": ch["underlying"], "spot": ch["spot"], "valuation_date": ch["valuation_date"].isoformat(),
                      "quote_time": ch["quote_time"], "quote_time_ny": ny_label(ch["quote_time_utc"]),
                      "source": ch["source"], "rate": ch["rate"], "rate_derivation": rate_derivation, "div_yield": ch["q"],
                      "dividends": [{"ex_date": d["ex_date"].isoformat(), "amount": d["amount"]} for d in ch["dividends"]],
                      "earnings_dates": [e.isoformat() for e in ch["earnings_dates"]], "chain_file": a.chain,
                      "day_count": "calendar days / 365", "warnings": ch["warnings"]},
           "rules": rules, "result": result,
           "notice": "Research and scenario analysis from public data. Not investment advice, not a recommendation to buy "
                     "or sell, and not a price target. Model probabilities are Black-Scholes outputs, not forecasts."}
    if a.out_md:
        with open(a.out_md, "w", encoding="utf-8") as f:
            f.write(to_markdown(res))
        res["out_md"] = a.out_md
    if a.chart:
        res["chart"] = make_chart(res, a.chart)
    if a.out_json:
        with open(a.out_json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
