#!/usr/bin/env python3
"""Rank a list of stocks on a weighted blend of value (E/P), growth and RSI(14).

Usage:
    python factor_rank.py --input rows.json
    python factor_rank.py --input rows.json --rsi-mode momentum --weights value=2,growth=1,rsi=1 \
        --winsor pct --sector-neutral --out-md ranking.md --chart ranking.png
    python factor_rank.py --input rows.json --log --closes-verified \
        --ledger ./stock-playbook/ledger.jsonl --spy-csv ./data/SPY_daily.csv --model claude-opus-5-5

Input JSON (paths are relative to the JSON file's folder):
    {
      "as_of": "2026-11-27",                  # optional; every row's price_date must equal it
      "growth_metric": "revenue",             # "revenue" (default) or "eps"; --growth-metric overrides
      "rows": [
        {"ticker": "AAA", "sector": "Semis",                 # sector optional
         "price_date": "2026-11-27",
         "csv": "data/AAA_daily.csv",                        # daily CSV (prices.py format); gives the
                                                             # close on price_date and RSI(14)
         "price": 100.0,                                     # optional if csv given (checked vs csv)
         "eps_ttm": 5.0,                                     # TTM diluted EPS as filed, OR:
         "net_income_ttm": [1.0e9, 1.1e9, 1.2e9, 1.3e9],     # number, or list that is summed
         "diluted_shares": 9.0e8,                            # weighted diluted shares (latest quarter)
         "split_factor": 1,                                  # split after the filings (8 for 8:1). It
                                                             # converts EVERY per-share figure in the
                                                             # row, so enter them as filed: shares x sf,
                                                             # eps_ttm / sf, eps_ttm_prior / sf
         "revenue_ttm": [10, 11, 12, 13],                    # number or list (summed); a list may hold
         "revenue_ttm_prior": [8, 9, 9, 10],                 # signed parts, e.g. [FY, -9M_prev, 9M_cur]
         "eps_ttm_prior": 4.0,                               # growth_metric = "eps" only: as filed, OR
         "net_income_ttm_prior": [0.8e9, 0.9e9, 1.0e9, 1.0e9],   # number or list (summed), with
         "diluted_shares_prior": 9.1e8,                      # the prior year's latest-quarter shares
         "growth": null,                                     # optional: a growth rate given directly
         "rsi": null,                                        # optional: only if no csv is given
         "period_end": "2026-09-30", "notes": "free text"}
      ]
    }
    Every number must be a finite JSON number (strings, NaN and Infinity are rejected). All rows
    must share one price_date unless --allow-mixed-dates is passed (then a warning is printed and
    --log refuses to run).

Rules and formulas:
    Value     E/P = EPS_ttm / price (higher = cheaper = better). E/P instead of P/E so that
              loss-makers sort to the bottom instead of jumping to the top; negative EPS is flagged
              and P/E is shown as null. EPS = eps_ttm / split_factor, or
              sum(net_income_ttm) / (diluted_shares * split_factor). Prior EPS is built the same way.
    Growth    revenue: sum(revenue_ttm) / sum(revenue_ttm_prior) - 1 (prior must be > 0).
              eps: EPS / prior EPS - 1, only when both are > 0 (else missing, flagged).
    RSI(14)   Wilder: first average gain/loss = simple mean of the first 14 close-to-close changes,
              then avg = (avg_prev * 13 + change) / 14; RSI = 100 - 100 / (1 + avg_gain / avg_loss)
              (100 if only avg_loss = 0; undefined -> factor missing, flagged, if both are 0).
              Uses the "close" column up to and including price_date.
              --rsi-mode reversion (default): low RSI scores well. momentum: high RSI scores well.
    Winsorise each raw factor across names before z-scoring:
              mad (default): clip to median +/- 3 * 1.4826 * MAD (skip if MAD = 0);
              pct: clip to the 5th / 95th percentiles (linear interpolation); none.
    z-score   z = (x - mean) / sample std over names that have the factor (needs >= 3 names,
              else the factor is dropped for everyone). std = 0 -> z = 0. With --sector-neutral,
              z is computed within each sector that has >= 3 names with the factor; other names
              keep the cross-sectional z (flagged per name, plus a top-level warning that the
              composites are then not all on one scale).
    Signed z  value and growth: +z. RSI: -z for reversion, +z for momentum.
    Composite sum_f(w_f * signed_z_f) / sum_f(w_f) over the factors the name has; a missing factor
              renormalises that name's weights (flagged). contribution_f = w_f / sum(w) * signed_z_f.
    Rank      composite descending; exact ties broken by ticker (flagged).
    Sensitivity  rerun with each factor's weight doubled (others unchanged); report ranks and moves.
    Buckets   k = n // 3: top k "bullish", bottom k "bearish", the rest "neutral" (vs SPY).
    Ledger    --log writes one line per name via ledger.py (horizon default 20; ledger.py counts it
              in weekdays, so an exchange holiday inside the window shortens it by a trading day);
              it needs >= 6 names, one price date, --closes-verified, --ledger and SPY's close
              (--spy-csv/--spy-price). Everything is checked before the first line is written, and
              if a write fails the ledger is truncated back to its size before the run.

Outputs: JSON on stdout (settings, per-name table with raw values, z, contributions, composite,
rank, bucket, flags; sensitivity; warnings). --out-json writes the same JSON as UTF-8 without a
BOM (use it instead of a shell redirect, which re-encodes on Windows PowerShell). --out-md writes
the tables as Markdown; --chart writes a PNG only if matplotlib is installed.

Standard library only (matplotlib optional). Deterministic. Never fills a missing value.
"""
import argparse
import csv
import datetime as dt
import json
import math
import os
import subprocess
import sys

FACTORS = ("value", "growth", "rsi")
RSI_PERIOD = 14
MIN_NAMES_FOR_Z = 3
MIN_NAMES_TO_LOG = 6
HORIZON_NOTE = ("Horizon mismatch: RSI(14) is a days-to-weeks signal, while E/P and growth move "
                "over quarters to years. The composite mixes both; read it as a screen, not a timing call.")


class InputError(ValueError):
    pass


# ---------- arithmetic helpers ----------

def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def num(v, field, ticker, positive=False):
    """A finite JSON number (not a string, bool, NaN or Infinity)."""
    if not is_number(v):
        raise InputError(f"{ticker}: {field} must be a number, got {v!r}")
    x = float(v)
    if not math.isfinite(x):
        raise InputError(f"{ticker}: {field} must be finite, got {v!r}")
    if positive and x <= 0:
        raise InputError(f"{ticker}: {field} must be positive, got {v!r}")
    return x


def total(v, field, ticker):
    """A number, or a list of numbers that is summed. None stays None."""
    if v is None:
        return None
    if is_number(v):
        return num(v, field, ticker)
    if isinstance(v, list) and v and all(is_number(x) for x in v):
        return float(math.fsum(num(x, field, ticker) for x in v))
    raise InputError(f"{ticker}: {field} must be a number or a non-empty list of numbers")


def wilder_rsi(closes, period=RSI_PERIOD):
    """Wilder RSI; None when undefined (no price change at all over the smoothing window)."""
    if len(closes) < period + 1:
        raise InputError(f"RSI({period}) needs at least {period + 1} closes, got {len(closes)}")
    ch = [b - a for a, b in zip(closes, closes[1:])]
    gains = [max(c, 0.0) for c in ch]
    losses = [max(-c, 0.0) for c in ch]
    ag = sum(gains[:period]) / period
    al = sum(losses[:period]) / period
    for g, l in zip(gains[period:], losses[period:]):
        ag = (ag * (period - 1) + g) / period
        al = (al * (period - 1) + l) / period
    if al == 0:
        return None if ag == 0 else 100.0
    return 100.0 - 100.0 / (1.0 + ag / al)


def median(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def percentile(xs, p):
    s = sorted(xs)
    if len(s) == 1:
        return s[0]
    k = (len(s) - 1) * p
    lo = math.floor(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def winsor_bounds(xs, method, k=3.0, pct=(0.05, 0.95)):
    if method == "none" or len(xs) < 3:
        return None
    if method == "mad":
        m = median(xs)
        mad = median([abs(x - m) for x in xs])
        if mad == 0:
            return None
        s = 1.4826 * mad
        return (m - k * s, m + k * s)
    if method == "pct":
        return (percentile(xs, pct[0]), percentile(xs, pct[1]))
    raise InputError(f"unknown winsor method {method}")


def zscores(xs):
    n = len(xs)
    m = sum(xs) / n
    if n < 2:
        return [0.0] * n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    if sd == 0:
        return [0.0] * n
    return [(x - m) / sd for x in xs]


# ---------- data loading ----------

def read_closes(path, upto):
    if not os.path.exists(path):
        raise InputError(f"CSV not found: {path}")
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        if not r.fieldnames or "date" not in r.fieldnames or "close" not in r.fieldnames:
            raise InputError(f"{path}: needs 'date' and 'close' columns")
        for row in r:
            if not row.get("close"):
                continue
            d = row["date"][:10]
            if d <= upto:
                try:
                    c = float(row["close"])
                except ValueError:
                    raise InputError(f"{path}: close {row['close']!r} on {d} is not a number")
                if not math.isfinite(c) or c <= 0:
                    raise InputError(f"{path}: close {row['close']!r} on {d} must be finite and positive")
                rows.append((d, c))
    rows.sort()
    for a, b in zip(rows, rows[1:]):
        if a[0] == b[0]:
            raise InputError(f"{path}: duplicate date {a[0]}")
    return rows


def eps_of(r, t, sf, suffix=""):
    """(EPS, how) from eps_ttm<suffix> or net_income_ttm<suffix> / diluted_shares<suffix>; split-adjusted."""
    e_key, ni_key, sh_key = "eps_ttm" + suffix, "net_income_ttm" + suffix, "diluted_shares" + suffix
    adj = " / split_factor" if sf != 1 else ""
    if r.get(e_key) is not None:
        return num(r[e_key], e_key, t) / sf, f"{e_key} as filed{adj}"
    ni = total(r.get(ni_key), ni_key, t)
    sh = r.get(sh_key)
    if ni is None and sh is None:
        return None, None
    if ni is None or sh is None:
        raise InputError(f"{t}: give both {ni_key} and {sh_key} (or {e_key})")
    sh = num(sh, sh_key, t, positive=True)
    return ni / (sh * sf), f"{ni_key} / ({sh_key} x split_factor)"


def load_rows(spec, base_dir, growth_metric, allow_mixed_dates=False):
    rows = spec.get("rows")
    if not isinstance(rows, list) or not rows:
        raise InputError("input needs a non-empty 'rows' list")
    as_of = spec.get("as_of")
    out, seen = [], set()
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            raise InputError(f"row {i}: must be an object")
        t = str(r.get("ticker", "")).strip().upper()
        if not t:
            raise InputError(f"row {i}: missing ticker")
        if t in seen:
            raise InputError(f"duplicate ticker {t}")
        seen.add(t)
        flags = []
        pdate = r.get("price_date")
        if not pdate:
            raise InputError(f"{t}: price_date is required")
        try:
            dt.date.fromisoformat(pdate)
        except ValueError:
            raise InputError(f"{t}: price_date {pdate!r} is not YYYY-MM-DD")
        if as_of and pdate != as_of:
            raise InputError(f"{t}: price_date {pdate} differs from as_of {as_of}; use one price date for all names")
        price = r.get("price")
        if price is not None:
            price = num(price, "price", t, positive=True)
        rsi = r.get("rsi")
        n_closes = None
        if r.get("csv"):
            path = r["csv"] if os.path.isabs(r["csv"]) else os.path.join(base_dir, r["csv"])
            closes = read_closes(path, pdate)
            if not closes or closes[-1][0] != pdate:
                raise InputError(f"{t}: CSV has no close on {pdate} (last row: {closes[-1][0] if closes else 'none'})")
            csv_close = closes[-1][1]
            if price is None:
                price = csv_close
            elif abs(price / csv_close - 1) > 0.005:
                flags.append(f"price {price} differs from CSV close {csv_close:.4f} by more than 0.5%")
            if rsi is not None:
                flags.append("rsi given and CSV given: RSI recomputed from CSV, given value ignored")
            vals = [c for _, c in closes]
            rsi = wilder_rsi(vals)
            n_closes = len(vals)
            if rsi is None:
                flags.append("zero price change over the RSI window: RSI undefined, factor missing")
            if n_closes < 100:
                flags.append(f"only {n_closes} closes for RSI; Wilder smoothing has not fully converged")
        elif rsi is not None:
            rsi = num(rsi, "rsi", t)
            if not 0 <= rsi <= 100:
                raise InputError(f"{t}: rsi must be within 0..100")
            flags.append("RSI supplied directly, not computed from a CSV")
        if price is None:
            raise InputError(f"{t}: needs price or csv")
        # earnings (split_factor converts every per-share filing figure in the row)
        sf = r.get("split_factor")
        sf = 1.0 if sf is None else num(sf, "split_factor", t, positive=True)
        eps, eps_how = eps_of(r, t, sf)
        if sf != 1:
            flags.append(f"per-share filing figures adjusted for split factor {sf:g} (shares x{sf:g}, EPS /{sf:g})")
        ep = pe = None
        if eps is not None:
            ep = eps / price
            if eps > 0:
                pe = price / eps
            else:
                flags.append("negative or zero earnings: P/E not meaningful; E/P kept so it ranks low")
        else:
            flags.append("value factor missing (no EPS or net income/shares)")
        # growth
        g = r.get("growth")
        g_how = None
        if g is not None:
            g = num(g, "growth", t)
            g_how = "growth given directly"
        elif growth_metric == "revenue":
            cur = total(r.get("revenue_ttm"), "revenue_ttm", t)
            prev = total(r.get("revenue_ttm_prior"), "revenue_ttm_prior", t)
            if cur is not None and prev is not None:
                if prev <= 0:
                    flags.append("prior revenue <= 0: growth not meaningful")
                else:
                    g = cur / prev - 1
                    g_how = "revenue_ttm / revenue_ttm_prior - 1"
        else:
            prev, prev_how = eps_of(r, t, sf, "_prior")
            if eps is not None and prev is not None:
                if eps > 0 and prev > 0:
                    g = eps / prev - 1
                    g_how = f"EPS / prior EPS - 1 (prior: {prev_how})"
                else:
                    flags.append("EPS growth not meaningful with a negative or zero base")
        if g is None:
            flags.append("growth factor missing")
        if rsi is None:
            flags.append("rsi factor missing")
        out.append({"ticker": t, "sector": r.get("sector"), "price": price, "price_date": pdate,
                    "eps_ttm": eps, "eps_how": eps_how, "pe": pe, "raw": {"value": ep, "growth": g, "rsi": rsi},
                    "growth_how": g_how, "rsi_closes": n_closes, "period_end": r.get("period_end"),
                    "notes": r.get("notes"), "flags": flags})
    dates = sorted({nm["price_date"] for nm in out})
    if len(dates) > 1 and not allow_mixed_dates:
        raise InputError(f"rows use different price dates {dates}; use one price date for all names "
                         "(or pass --allow-mixed-dates to rank anyway, with a warning and no logging)")
    return out


# ---------- core ranking ----------

def parse_weights(s):
    w = {f: 1.0 for f in FACTORS}
    if not s:
        return w
    for part in s.split(","):
        if "=" not in part:
            raise InputError(f"bad weight {part!r}; use value=1,growth=1,rsi=1")
        k, v = part.split("=", 1)
        k = k.strip().lower()
        if k not in w:
            raise InputError(f"unknown factor {k!r}; factors are {', '.join(FACTORS)}")
        try:
            v = float(v)
        except ValueError:
            raise InputError(f"bad weight {part!r}; the value must be a number")
        if not math.isfinite(v) or v < 0:
            raise InputError("weights must be finite and >= 0")
        w[k] = v
    if sum(w.values()) <= 0:
        raise InputError("at least one weight must be positive")
    return w


def standardise(names, winsor="mad", sector_neutral=False, rsi_mode="reversion"):
    """Fill name['wins'][f], name['z'][f] (signed). Returns factor-level notes."""
    notes = {}
    for nm in names:
        nm["wins"], nm["z"] = {}, {}
    for f in FACTORS:
        have = [nm for nm in names if nm["raw"][f] is not None]
        if len(have) < MIN_NAMES_FOR_Z:
            notes[f] = f"dropped: only {len(have)} names have it (need {MIN_NAMES_FOR_Z})"
            for nm in have:
                nm["flags"].append(f"{f} not scored: too few names have it")
            continue
        xs = [nm["raw"][f] for nm in have]
        b = winsor_bounds(xs, winsor)
        clipped = 0
        for nm in have:
            x = nm["raw"][f]
            if b:
                y = min(max(x, b[0]), b[1])
                if y != x:
                    clipped += 1
                    nm["flags"].append(f"{f} winsorised from {x:.6g} to {y:.6g}")
                x = y
            nm["wins"][f] = x
        notes[f] = {"bounds": [round(b[0], 6), round(b[1], 6)] if b else None, "clipped": clipped, "n": len(have)}
        sign = -1.0 if (f == "rsi" and rsi_mode == "reversion") else 1.0
        zs = dict(zip([nm["ticker"] for nm in have], zscores([nm["wins"][f] for nm in have])))
        if sector_neutral:
            by = {}
            for nm in have:
                by.setdefault(nm.get("sector"), []).append(nm)
            within = 0
            for sec, grp in by.items():
                if sec and len(grp) >= MIN_NAMES_FOR_Z:
                    zs.update(dict(zip([nm["ticker"] for nm in grp], zscores([nm["wins"][f] for nm in grp]))))
                    within += len(grp)
                else:
                    for nm in grp:
                        nm["flags"].append(f"{f}: sector {sec!r} has < {MIN_NAMES_FOR_Z} names; cross-sectional z used")
            notes[f]["sector_neutral"] = {"within_sector": within, "cross_sectional": len(have) - within}
        for nm in have:
            nm["z"][f] = sign * zs[nm["ticker"]]
    return notes


def composite(names, weights):
    """Return {ticker: (composite, {f: contribution})}."""
    out = {}
    for nm in names:
        avail = [f for f in FACTORS if f in nm["z"] and weights[f] > 0]
        tw = sum(weights[f] for f in avail)
        if tw <= 0:
            out[nm["ticker"]] = (None, {})
            continue
        contrib = {f: weights[f] / tw * nm["z"][f] for f in avail}
        out[nm["ticker"]] = (math.fsum(contrib.values()), contrib)
    return out


def rank_of(comp):
    scored = [(t, c[0]) for t, c in comp.items() if c[0] is not None]
    scored.sort(key=lambda tc: (-round(tc[1], 12), tc[0]))
    ranks = {t: i + 1 for i, (t, _) in enumerate(scored)}
    ties = []
    for (a, ca), (b, cb) in zip(scored, scored[1:]):
        if round(ca, 12) == round(cb, 12):
            ties.append([a, b])
    return ranks, ties


def buckets(ranks):
    n = len(ranks)
    k = n // 3
    out = {}
    for t, r in ranks.items():
        out[t] = "bullish" if r <= k else ("bearish" if r > n - k else "neutral")
    return out


def run(names, weights, winsor="mad", sector_neutral=False, rsi_mode="reversion"):
    notes = standardise(names, winsor, sector_neutral, rsi_mode)
    base = composite(names, weights)
    ranks, ties = rank_of(base)
    bk = buckets(ranks)
    for nm in names:
        missing = [f for f in FACTORS if weights[f] > 0 and f not in nm["z"]]
        if missing and nm["ticker"] in ranks:
            nm["flags"].append("weights renormalised: missing " + ", ".join(missing))
        if nm["ticker"] not in ranks:
            nm["flags"].append("no factor available: not ranked")
    sens = []
    for f in FACTORS:
        if weights[f] == 0:
            continue
        w2 = dict(weights)
        w2[f] = weights[f] * 2
        r2, _ = rank_of(composite(names, w2))
        moves = {t: ranks[t] - r2[t] for t in ranks}  # positive = moved up
        sens.append({"scenario": f"{f} weight x2", "weights": w2, "ranks": r2, "moves": moves,
                     "max_abs_move": max(abs(m) for m in moves.values()) if moves else 0,
                     "top_unchanged": bool(ranks) and min(ranks, key=ranks.get) == min(r2, key=r2.get)})
    return {"factor_notes": notes, "composite": base, "ranks": ranks, "ties": ties, "buckets": bk,
            "sensitivity": sens}


# ---------- output ----------

def r6(x):
    return None if x is None else round(x, 6)


def build_result(names, res, weights, args, growth_metric):
    table = []
    for nm in sorted(names, key=lambda n: res["ranks"].get(n["ticker"], 10 ** 6)):
        t = nm["ticker"]
        comp, contrib = res["composite"][t]
        table.append({
            "rank": res["ranks"].get(t), "ticker": t, "sector": nm["sector"], "bucket": res["buckets"].get(t),
            "price": r6(nm["price"]), "price_date": nm["price_date"], "eps_ttm": r6(nm["eps_ttm"]),
            "pe": r6(nm["pe"]), "earnings_yield": r6(nm["raw"]["value"]), "growth": r6(nm["raw"]["growth"]),
            "rsi14": r6(nm["raw"]["rsi"]),
            "winsorised": {f: r6(v) for f, v in nm["wins"].items()},
            "z_signed": {f: r6(v) for f, v in nm["z"].items()},
            "contribution": {f: r6(v) for f, v in contrib.items()},
            "composite": r6(comp), "eps_how": nm["eps_how"], "growth_how": nm["growth_how"],
            "rsi_closes": nm["rsi_closes"], "period_end": nm["period_end"], "flags": nm["flags"],
        })
    warnings = [HORIZON_NOTE]
    n = len(res["ranks"])
    if n < 10:
        warnings.append(f"Only {n} names: z-scores and terciles are fragile; one name can move the mean and std a lot.")
    if res["ties"]:
        warnings.append(f"Exact ties broken alphabetically: {res['ties']}")
    if args.sector_neutral:
        mixed = {f: v["sector_neutral"] for f, v in res["factor_notes"].items()
                 if isinstance(v, dict) and "sector_neutral" in v}
        if any(v["within_sector"] and v["cross_sectional"] for v in mixed.values()):
            k = max(v["within_sector"] for v in mixed.values())
            warnings.append(f"Sector-neutral z applied to {k} of {n} names; the rest keep the cross-sectional z, "
                            "so the composites are not all on one scale.")
        elif mixed and not any(v["within_sector"] for v in mixed.values()):
            warnings.append("Sector-neutral requested, but no sector has 3 or more names: every z is cross-sectional.")
    dates = sorted({nm["price_date"] for nm in names})
    if len(dates) > 1:
        warnings.append(f"Mixed price dates {dates} (--allow-mixed-dates): names are not compared at one close; "
                        "this run cannot be logged.")
    return {
        "module": "factor-rank",
        "settings": {"weights": weights, "rsi_mode": args.rsi_mode, "rsi_period": RSI_PERIOD,
                     "growth_metric": growth_metric, "winsor": args.winsor, "sector_neutral": args.sector_neutral,
                     "z": "cross-sectional, sample std" + (" (within sector where >= 3 names)" if args.sector_neutral else ""),
                     "buckets": "k = n // 3: top k bullish, bottom k bearish, rest neutral (vs SPY)",
                     "price_dates": dates},
        "factor_notes": res["factor_notes"],
        "table": table,
        "sensitivity": [{"scenario": s["scenario"], "weights": s["weights"], "max_abs_move": s["max_abs_move"],
                         "top_unchanged": s["top_unchanged"],
                         "ranks": dict(sorted(s["ranks"].items(), key=lambda kv: kv[1])),
                         "moves": s["moves"]} for s in res["sensitivity"]],
        "warnings": warnings,
    }


def fmt(x, nd=2, pct=False):
    if x is None:
        return "n/a"
    return f"{x * 100:.{nd}f}%" if pct else f"{x:.{nd}f}"


def to_markdown(result):
    s = result["settings"]
    L = [f"Weights: value {s['weights']['value']:g}, growth {s['weights']['growth']:g}, rsi {s['weights']['rsi']:g}; "
         f"RSI mode: {s['rsi_mode']}; growth: {s['growth_metric']}; winsor: {s['winsor']}; "
         f"sector-neutral: {s['sector_neutral']}; price date(s): {', '.join(s['price_dates'])}", ""]
    L.append("| Rank | Ticker | Bucket | Price | EPS TTM | P/E | E/P | Growth | RSI(14) | z value | z growth | z RSI | Composite |")
    L.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in result["table"]:
        z = r["z_signed"]
        L.append(f"| {r['rank'] or '-'} | {r['ticker']} | {r['bucket'] or '-'} | {fmt(r['price'])} | {fmt(r['eps_ttm'])} | "
                 f"{fmt(r['pe'], 1)} | {fmt(r['earnings_yield'], 2, True)} | {fmt(r['growth'], 1, True)} | {fmt(r['rsi14'], 1)} | "
                 f"{fmt(z.get('value'))} | {fmt(z.get('growth'))} | {fmt(z.get('rsi'))} | {fmt(r['composite'], 3)} |")
    L += ["", "Contributions (weight share x signed z):", "",
          "| Ticker | Value | Growth | RSI | Composite |", "| --- | --- | --- | --- | --- |"]
    for r in result["table"]:
        c = r["contribution"]
        L.append(f"| {r['ticker']} | {fmt(c.get('value'), 3)} | {fmt(c.get('growth'), 3)} | {fmt(c.get('rsi'), 3)} | {fmt(r['composite'], 3)} |")
    if result["sensitivity"]:
        tick = [r["ticker"] for r in result["table"] if r["rank"]]
        L += ["", "Weight sensitivity (rank; move vs base, + = up):", "",
              "| Ticker | Base | " + " | ".join(x["scenario"] for x in result["sensitivity"]) + " |",
              "| --- | --- | " + " | ".join("---" for _ in result["sensitivity"]) + " |"]
        base = {r["ticker"]: r["rank"] for r in result["table"]}
        for t in tick:
            cells = [f"{x['ranks'][t]} ({x['moves'][t]:+d})" for x in result["sensitivity"]]
            L.append(f"| {t} | {base[t]} | " + " | ".join(cells) + " |")
    flagged = [r for r in result["table"] if r["flags"]]
    if flagged:
        L += ["", "Flags:", ""]
        for r in flagged:
            L.append(f"- {r['ticker']}: " + "; ".join(r["flags"]))
    L += ["", "Warnings:", ""] + [f"- {w}" for w in result["warnings"]]
    return "\n".join(L) + "\n"


def make_chart(result, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return "matplotlib not installed: no chart"
    rows = [r for r in result["table"] if r["rank"]][::-1]
    fig, ax = plt.subplots(figsize=(7, 0.5 * len(rows) + 1.5))
    colors = {"value": "#4C78A8", "growth": "#59A14F", "rsi": "#E15759"}
    for f in FACTORS:
        pos_left = [0.0] * len(rows)
        neg_left = [0.0] * len(rows)
        for prev in FACTORS[:FACTORS.index(f)]:
            for i, r in enumerate(rows):
                v = r["contribution"].get(prev) or 0
                if v >= 0:
                    pos_left[i] += v
                else:
                    neg_left[i] += v
        vals = [r["contribution"].get(f) or 0 for r in rows]
        lefts = [pos_left[i] if v >= 0 else neg_left[i] for i, v in enumerate(vals)]
        ax.barh([r["ticker"] for r in rows], vals, left=lefts, color=colors[f], label=f)
    ax.scatter([r["composite"] for r in rows], [r["ticker"] for r in rows], color="black", zorder=3, label="composite")
    ax.axvline(0, color="grey", lw=0.8)
    ax.set_xlabel("contribution to composite (weighted signed z)")
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def spy_close(args, date):
    if args.spy_price is not None:
        return float(args.spy_price)
    if args.spy_csv:
        rows = read_closes(args.spy_csv, date)
        if rows and rows[-1][0] == date:
            return rows[-1][1]
        raise InputError(f"SPY CSV has no close on {date}")
    raise InputError("--log needs --spy-csv or --spy-price")


def log_calls(result, args):
    ranked = [r for r in result["table"] if r["rank"]]
    if len(ranked) < MIN_NAMES_TO_LOG:
        raise InputError(f"--log needs at least {MIN_NAMES_TO_LOG} ranked names, got {len(ranked)}")
    if not args.closes_verified:
        raise InputError("--log needs --closes-verified: confirm the reference closes for every name and SPY first")
    if not args.ledger:
        raise InputError("--log needs --ledger")
    dates = result["settings"]["price_dates"]
    if len(dates) != 1:
        raise InputError("--log needs one common price date")
    spy = spy_close(args, dates[0])
    if not math.isfinite(spy) or spy <= 0:
        raise InputError("SPY reference close must be finite and positive")
    ledger_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ledger.py")
    if not os.path.exists(ledger_py):
        raise InputError(f"ledger.py not found next to factor_rank.py: {ledger_py}")
    # Validate every name and build every command before writing anything.
    cmds = []
    for r in ranked:
        if r["bucket"] not in ("bullish", "neutral", "bearish"):
            raise InputError(f"{r['ticker']}: no bucket")
        if r["composite"] is None or not math.isfinite(r["composite"]) or not math.isfinite(r["price"]) or r["price"] <= 0:
            raise InputError(f"{r['ticker']}: composite and price must be finite before logging")
        detail = {"rank": r["rank"], "n": len(ranked), "composite": r["composite"], "weights": result["settings"]["weights"],
                  "rsi_mode": result["settings"]["rsi_mode"]}
        cmd = [sys.executable, ledger_py, "log", "--ledger", args.ledger, "--module", "factor-rank",
               "--ticker", r["ticker"], "--reading", r["bucket"], "--horizon", str(args.horizon),
               "--ref-date", dates[0], "--ref-price", repr(r["price"]), "--spy-ref-price", repr(spy),
               "--ref-source", args.ref_source, "--detail", json.dumps(detail, allow_nan=False)]
        if args.model:
            cmd += ["--model", args.model]
        cmds.append((r, cmd))
    led = os.path.abspath(args.ledger)
    existed = os.path.exists(led)
    os.makedirs(os.path.dirname(led), exist_ok=True)
    with open(led, "ab"):  # fails here, before any line, if the ledger is not writable
        pass
    size0 = os.path.getsize(led) if existed else 0
    logged = []
    try:
        for r, cmd in cmds:
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
            if p.returncode != 0:
                raise InputError(f"ledger.py failed for {r['ticker']}: {p.stderr.strip()}")
            logged.append({"ticker": r["ticker"], "reading": r["bucket"]})
    except BaseException:
        # Roll back: ledger.py only appends, so truncating to the old size removes this run's lines.
        if existed:
            with open(led, "r+b") as f:
                f.truncate(size0)
        elif os.path.exists(led):
            os.remove(led)
        raise
    return {"ledger": args.ledger, "spy_ref_price": spy, "horizon_days": args.horizon,
            "horizon_note": "ledger.py counts the horizon in weekdays; exchange holidays are not skipped",
            "logged": logged}


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--input", required=True, help="JSON file with rows (see above)")
    p.add_argument("--weights", default=None, help="e.g. value=1,growth=1,rsi=1 (default equal)")
    p.add_argument("--rsi-mode", choices=["reversion", "momentum"], default="reversion")
    p.add_argument("--growth-metric", choices=["revenue", "eps"], default=None)
    p.add_argument("--winsor", choices=["mad", "pct", "none"], default="mad")
    p.add_argument("--sector-neutral", action="store_true")
    p.add_argument("--allow-mixed-dates", action="store_true",
                   help="rank rows with different price_date values (warns; --log then refuses)")
    p.add_argument("--out-json", default=None, help="also write the JSON result here (UTF-8, no BOM)")
    p.add_argument("--out-md", default=None)
    p.add_argument("--chart", default=None, help="PNG path (needs matplotlib)")
    p.add_argument("--log", action="store_true", help="log terciles to the ledger via ledger.py")
    p.add_argument("--closes-verified", action="store_true")
    p.add_argument("--ledger", default=None)
    p.add_argument("--spy-csv", default=None)
    p.add_argument("--spy-price", type=float, default=None)
    p.add_argument("--horizon", type=int, default=20)
    p.add_argument("--ref-source", default="daily close from the input CSVs")
    p.add_argument("--model", default=None)
    a = p.parse_args(argv)
    try:
        with open(a.input, encoding="utf-8-sig") as f:
            spec = json.load(f)
        if not isinstance(spec, dict):
            raise InputError("input must be a JSON object with 'rows'")
        gm = a.growth_metric or spec.get("growth_metric", "revenue")
        if gm not in ("revenue", "eps"):
            raise InputError("growth_metric must be 'revenue' or 'eps'")
        weights = parse_weights(a.weights)
        if a.horizon <= 0:
            raise InputError("--horizon must be positive")
        if a.spy_price is not None and (not math.isfinite(a.spy_price) or a.spy_price <= 0):
            raise InputError("--spy-price must be finite and positive")
        names = load_rows(spec, os.path.dirname(os.path.abspath(a.input)), gm, a.allow_mixed_dates)
        res = run(names, weights, a.winsor, a.sector_neutral, a.rsi_mode)
        result = build_result(names, res, weights, a, gm)
        text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)  # NaN can never reach output
        if a.chart:
            result["chart"] = make_chart(result, a.chart)
        if a.log:
            result["ledger"] = log_calls(result, a)
        text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    except (ValueError, OSError) as e:  # InputError and JSONDecodeError are ValueErrors
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(text)
    if a.out_json:
        with open(a.out_json, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
    if a.out_md:
        with open(a.out_md, "w", encoding="utf-8") as f:
            f.write(to_markdown(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
