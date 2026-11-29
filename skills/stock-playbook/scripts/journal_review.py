#!/usr/bin/env python3
"""Review a trading journal: per-trade P&L and R, win rate with a Wilson interval,
expectancy, profit factor, by-group tables, streaks, and behavioural pattern checks.

The journal stays on this machine. The script reads a local CSV, prints JSON to stdout
and writes only the files you name. It makes no network calls.

Usage:
    python journal_review.py review trades.csv --out-md review.md --chart review.png
    python journal_review.py review broker.csv --map map.json
    python journal_review.py review fills.csv --fills [--fills-mode episode|lot]
    python journal_review.py synth --out-trades syn.csv --out-fills syn_fills.csv \
        --out-truth syn_truth.json --seed 20261129 --n 300

Canonical trade schema (one row per round-trip trade; header names are case-insensitive):
    required: trade_id, symbol, side, entry_time, entry_price, exit_time, exit_price,
              quantity, fees
    optional: setup (alias: tag), planned_stop, planned_target, notes,
              currency (alias: account_currency)
    side is the ENTRY side: long / buy / b / l  or  short / sell / s / ss.
    quantity is positive shares or contracts (the script does not apply option multipliers;
    put the multiplier into quantity). fees are the round-trip total in account currency
    (blank = 0; negative = rebate, warned). Times are ISO 8601 ("2026-11-27 09:41",
    "2026-11-27T09:41:00", "...Z" or "+00:00"), or pass --time-format "%m/%d/%Y %H:%M".
    Times are used as written: no time-zone conversion, so hours and day boundaries are the
    journal's clock. Numbers may use "1,234.50" thousands separators; a decimal comma ("10,5")
    is refused. The file is read as UTF-8 (BOM allowed) unless --encoding is given.

    trade_id,symbol,side,entry_time,entry_price,exit_time,exit_price,quantity,fees,setup,planned_stop,planned_target
    T1,AAPL,long,2026-11-24 09:41,231.10,2026-11-24 10:05,233.00,50,2.00,pullback,229.90,233.50

Fills schema (--fills; one row per execution):
    required: symbol, side (buy/sell), time, price, quantity
    optional: fill_id, fees, setup, planned_stop, planned_target, notes, currency
    Fills are matched FIFO per symbol. --fills-mode episode (default) makes one trade per
    flat-to-flat position (avg entry, avg exit, total quantity; a fill that flips the
    position closes the old trade and opens a new one with the remainder). --fills-mode lot
    makes one trade per FIFO-matched lot piece. Fees are split pro rata by quantity.
    setup / planned_stop / planned_target come from the opening fill. Positions still open
    at the end are excluded and listed in warnings.

Column mapping (--map map.json), canonical name -> your header:
    {"columns": {"symbol": "Ticker", "entry_time": "Open Time", "fees": "Commission"},
     "side_values": {"BOT": "long", "SLD": "short"}, "time_format": "%m/%d/%Y %H:%M"}
    A flat {"symbol": "Ticker", ...} dict is read as "columns".

Rules and formulas (s = +1 long, -1 short):
    gross P&L = s * (exit - entry) * quantity;  net P&L = gross - fees
    win = net > 0, loss = net < 0, scratch = net == 0 (a scratch is not a win)
    planned risk = s * (entry - planned_stop) * quantity, must be > 0, else R is not computed
    R = net P&L / planned risk
    stop overshoot = s * (planned_stop - exit) / (s * (entry - planned_stop)); a stop breach
        is overshoot > --stop-tolerance (default 0.10 = exit worse than the stop by more than
        10% of the planned risk distance)
    target capture (winners) = s * (exit - entry) / (s * (planned_target - entry))
    win rate interval: Wilson score, 95% (z = 1.959964)
    expectancy = mean net P&L per trade, with a percentile bootstrap 95% interval
        (--bootstrap resamples, 0 = off or >= 20, --seed; same seed -> same numbers). The bootstrap
        resamples trades independently; clustered outcomes (same day, after a loss) make the
        intervals too narrow, so read them as approximate.
    target reached = capture >= 1 - --target-tolerance (default 0.05)
    profit factor = sum of net wins / |sum of net losses| (null if there are no losses)
    payoff ratio = mean win / |mean loss|
    max drawdown = largest fall of cumulative net P&L ordered by exit time
    prior trade = the latest trade whose exit_time <= this trade's entry_time (what the
        trader knew when entering); used by streak-conditional rates, revenge and size checks
    groups: setup, symbol, weekday and hour of entry, holding time (<5m, 5-30m, 30m-2h,
        2h-1d, 1-5d, >5d), side, position size (notional terciles). A group with fewer than
        --min-group trades (default 10) is shown but not interpreted.
    pattern checks (each reports evidence and n; "pattern consistent with ...", never a
        diagnosis): disposition effect (holding-time proxy), revenge trading, size increase
        after losses, stop discipline, overtrading days, cutting winners early. Thresholds are
        listed in each check's "rule" field. Status: pattern_consistent (threshold crossed and,
        where the rule uses one, the bootstrap interval excludes no effect), within_noise
        (point estimates cross the threshold but the interval does not exclude no effect),
        not_observed, insufficient_data (too few cases, date-only times for the time-based
        checks, or the interval was needed but bootstrap was off).
    loser profile: groups with n >= --min-group, top 10 by lift; each uses an uncorrected
        95% Wilson interval against the overall loss rate (which includes the group), so with
        ~30 groups one or two can stand out by chance.

Outputs: JSON on stdout (input summary with file name and the SHA-256 of the raw file bytes,
the same value as sha256sum / Get-FileHash, never the full path;
parameters; warnings; summary; R stats; streaks; group tables; loser profile; pattern
checks). --out-md writes the tables as Markdown, --chart a PNG (only if matplotlib is
installed), --trades-out the normalised trades with computed columns.

synth writes a clearly labelled SYNTHETIC journal with planted patterns, for testing only. A
review marks its input synthetic only when every row's notes is exactly "SYNTHETIC".

Standard library only (matplotlib optional). Deterministic. Invalid input stops with a
message naming the row and column; the script never fills in missing values.
"""
import argparse
import bisect
import csv
import datetime as dt
import hashlib
import json
import io
import math
import os
import random
import re
import statistics
import sys
from collections import defaultdict, deque

VERSION = "1.1"
Z95 = 1.959963984540054
EPS = 1e-9

TRADE_REQUIRED = ["trade_id", "symbol", "side", "entry_time", "entry_price", "exit_time",
                  "exit_price", "quantity", "fees"]
TRADE_OPTIONAL = ["setup", "planned_stop", "planned_target", "notes", "currency"]
FILL_REQUIRED = ["symbol", "side", "time", "price", "quantity"]
FILL_OPTIONAL = ["fill_id", "fees", "setup", "planned_stop", "planned_target", "notes", "currency"]
ALIASES = {"tag": "setup", "account_currency": "currency"}

TRADE_SIDES = {"long": "long", "buy": "long", "b": "long", "l": "long", "bot": "long", "bought": "long",
               "short": "short", "sell": "short", "s": "short", "ss": "short", "sell short": "short",
               "sld": "short", "sold": "short"}
FILL_SIDES = {"buy": "buy", "b": "buy", "bot": "buy", "bought": "buy", "buy to cover": "buy",
              "cover": "buy", "btc": "buy", "sell": "sell", "s": "sell", "sld": "sell", "sold": "sell",
              "sell short": "sell", "short": "sell", "ss": "sell", "sto": "sell"}

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
HOLD_BUCKETS = [(5, "<5m"), (30, "5-30m"), (120, "30m-2h"), (1440, "2h-1d"), (7200, "1-5d"),
                (float("inf"), ">5d")]
DIMENSIONS = ["setup", "symbol", "weekday", "entry_hour", "hold_bucket", "side", "size_bucket"]

DISPOSITION_RATIO = 1.5
TARGET_CAPTURE_MEDIAN = 0.7
MIN_WINRATE_GAP = 0.05
SIZE_SHARE_GAP = 0.10
STOP_BREACH_SHARE = 0.10
MIN_BOOT = 20          # fewer bootstrap replicates than this -> no interval
STATUSES = ("pattern_consistent", "within_noise", "not_observed", "insufficient_data")


class InputError(Exception):
    pass


# ---------------------------------------------------------------- statistics helpers

def wilson(wins, n, z=Z95):
    """Wilson score interval for a proportion; (None, None) when n == 0."""
    if n <= 0:
        return (None, None)
    p = wins / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def percentile_ci(stats_list):
    """Percentile 95% interval from bootstrap replicates: sorted[ceil(.025B)-1], sorted[ceil(.975B)-1]
    (for B = 2000: the 50th and 1950th smallest, symmetric). Needs >= MIN_BOOT valid replicates."""
    s = sorted(x for x in stats_list if x is not None)
    if len(s) < MIN_BOOT:
        return (None, None)
    b = len(s)
    return (s[max(0, math.ceil(0.025 * b) - 1)], s[max(0, math.ceil(0.975 * b) - 1)])


def boot_mean_ci(values, b, rng):
    if len(values) < 2 or b <= 0:
        return (None, None)
    n = len(values)
    reps = []
    for _ in range(b):
        reps.append(sum(values[rng.randrange(n)] for _ in range(n)) / n)
    return percentile_ci(reps)


def boot_two_sample_ci(a, c, fn, b, rng):
    """Resample a and c independently, return the percentile interval of fn(a*, c*)."""
    if len(a) < 2 or len(c) < 2 or b <= 0:
        return (None, None)
    reps = []
    na, nc = len(a), len(c)
    for _ in range(b):
        ra = [a[rng.randrange(na)] for _ in range(na)]
        rc = [c[rng.randrange(nc)] for _ in range(nc)]
        reps.append(fn(ra, rc))
    return percentile_ci(reps)


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def spearman(x, y):
    if len(x) < 3:
        return None
    rx, ry = ranks(x), ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return None if den == 0 else num / den


def rnd(x, nd=4):
    if x is None:
        return None
    if isinstance(x, float) and (math.isinf(x) or math.isnan(x)):
        return None
    return round(x, nd)


def median_or_none(xs):
    return statistics.median(xs) if xs else None


def mean_or_none(xs):
    return sum(xs) / len(xs) if xs else None


# ---------------------------------------------------------------- parsing

def norm_header(h):
    return (h or "").strip().lstrip("﻿").lower().replace(" ", "_").replace("-", "_")


def load_map(path):
    if not path:
        return {}, {}, None
    try:
        with open(path, encoding="utf-8-sig") as f:
            m = json.load(f)
    except (OSError, ValueError) as e:
        raise InputError(f"--map {path}: cannot read JSON ({e})")
    if not isinstance(m, dict):
        raise InputError("--map must be a JSON object")
    if "columns" in m or "side_values" in m or "time_format" in m:
        cols = m.get("columns", {}) or {}
        sides = m.get("side_values", {}) or {}
        tfmt = m.get("time_format")
    else:
        cols, sides, tfmt = m, {}, None
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in cols.items()):
        raise InputError("--map columns must map canonical names to header strings")
    return cols, {str(k).strip().lower(): str(v).strip().lower() for k, v in sides.items()}, tfmt


def resolve_columns(headers, required, optional, colmap):
    """Return canonical -> actual header. Mapping first, then exact/normalised/alias match."""
    by_norm = {}
    for h in headers:
        by_norm.setdefault(norm_header(h), h)
    out = {}
    known = set(required) | set(optional)
    for canon, src in colmap.items():
        c = ALIASES.get(norm_header(canon), norm_header(canon))
        if c not in known:
            raise InputError(f"--map: unknown canonical column '{canon}'. Known: {', '.join(sorted(known))}")
        if src in headers:
            out[c] = src
        elif norm_header(src) in by_norm:
            out[c] = by_norm[norm_header(src)]
        else:
            raise InputError(f"--map: column '{src}' (for {c}) is not in the file. Headers: {', '.join(headers)}")
    for nh, h in by_norm.items():
        c = ALIASES.get(nh, nh)
        if c in known and c not in out:
            out[c] = h
    missing = [c for c in required if c not in out]
    if missing:
        raise InputError("missing required column(s): " + ", ".join(missing)
                         + ". Headers found: " + ", ".join(headers)
                         + ". Use --map to name them.")
    return out


THOUSANDS_RE = re.compile(r"^[-+]?\d{1,3}(,\d{3})+(\.\d+)?$")


def parse_num(raw, field, rowno, blank=None):
    s = (raw or "").strip().replace("$", "").replace(" ", "")
    if s == "":
        if blank is not None:
            return blank
        raise InputError(f"row {rowno}: {field} is blank")
    neg = s.startswith("(") and s.endswith(")")
    if neg:
        s = s[1:-1]
    if "," in s:
        # only well-formed thousands separators (1,234.50); a decimal comma (10,5) is refused, not guessed
        if not THOUSANDS_RE.match(s):
            raise InputError(f"row {rowno}: {field} '{raw}' has an ambiguous comma; use '.' as the decimal "
                             f"point and either no thousands separator or groups of three (1,234.50)")
        s = s.replace(",", "")
    try:
        v = float(s)
    except ValueError:
        raise InputError(f"row {rowno}: {field} '{raw}' is not a number")
    if math.isnan(v) or math.isinf(v):
        raise InputError(f"row {rowno}: {field} '{raw}' is not a finite number")
    return -v if neg else v


def parse_opt_num(raw, field, rowno):
    s = (raw or "").strip()
    if s == "" or s.lower() in ("na", "n/a", "none", "null", "-"):
        return None
    return parse_num(s, field, rowno)


def parse_time(raw, field, rowno, fmt=None):
    s = (raw or "").strip()
    if not s:
        raise InputError(f"row {rowno}: {field} is blank")
    try:
        if fmt:
            return dt.datetime.strptime(s, fmt)
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        try:
            return dt.datetime.fromisoformat(s)
        except ValueError:
            for f in ("%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M", "%Y/%m/%d"):
                try:
                    return dt.datetime.strptime(s, f)
                except ValueError:
                    pass
            raise
    except ValueError:
        raise InputError(f"row {rowno}: {field} '{raw}' is not an ISO 8601 time "
                         f"(e.g. 2026-11-27 09:41); pass --time-format for other layouts")


def read_csv(path, encoding=None):
    """Read a CSV as bytes; SHA-256 is of the raw file bytes (matches sha256sum / Get-FileHash)."""
    name = os.path.basename(path)
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        raise InputError(f"cannot read {name}: {e.strerror or e}")
    enc = encoding or "utf-8-sig"
    try:
        data = raw.decode(enc)
    except LookupError:
        raise InputError(f"--encoding '{encoding}' is not a known text encoding")
    except UnicodeDecodeError as e:
        if encoding:
            raise InputError(f"{name} cannot be decoded as {encoding} (byte {e.start}); check --encoding")
        raise InputError(f"{name} is not UTF-8 (byte {e.start}); re-save it as UTF-8 or pass "
                         f"--encoding cp1252 / gbk / the export's encoding")
    data = data.lstrip("﻿")
    reader = csv.DictReader(io.StringIO(data, newline=""))
    rows = list(reader)
    if not rows:
        raise InputError(f"{name} has no data rows")
    headers = [h for h in (reader.fieldnames or []) if h is not None]
    return headers, rows, hashlib.sha256(raw).hexdigest()


def check_awareness(times):
    kinds = {t.tzinfo is not None for t in times}
    if len(kinds) > 1:
        raise InputError("some times carry a UTC offset and some do not; make them consistent")


def side_of(raw, table, extra, rowno):
    k = (raw or "").strip().lower()
    if k in extra:
        k = extra[k]
    if k in table:
        return table[k]
    raise InputError(f"row {rowno}: side '{raw}' not recognised; expected one of "
                     f"{', '.join(sorted(set(table)))} (or map it with side_values in --map)")


def is_synthetic(records):
    """True only when every record's notes is exactly 'SYNTHETIC' (what `synth` writes)."""
    return bool(records) and all((r.get("notes") or "").strip().upper() == "SYNTHETIC" for r in records)


def load_trades(path, colmap=None, side_values=None, time_fmt=None, encoding=None):
    headers, rows, sha = read_csv(path, encoding)
    cols = resolve_columns(headers, TRADE_REQUIRED, TRADE_OPTIONAL, colmap or {})
    side_values = side_values or {}
    trades, seen, warnings = [], set(), []
    blank_fees = neg_fees = 0
    for i, row in enumerate(rows, start=2):
        g = lambda c: (row.get(cols[c]) if c in cols else None) or ""
        if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue
        tid = g("trade_id").strip()
        if not tid:
            raise InputError(f"row {i}: trade_id is blank")
        if tid in seen:
            raise InputError(f"row {i}: duplicate trade_id '{tid}'")
        seen.add(tid)
        sym = g("symbol").strip().upper()
        if not sym:
            raise InputError(f"row {i}: symbol is blank")
        t = {
            "trade_id": tid, "symbol": sym,
            "side": side_of(g("side"), TRADE_SIDES, side_values, i),
            "entry_time": parse_time(g("entry_time"), "entry_time", i, time_fmt),
            "entry_price": parse_num(g("entry_price"), "entry_price", i),
            "exit_time": parse_time(g("exit_time"), "exit_time", i, time_fmt),
            "exit_price": parse_num(g("exit_price"), "exit_price", i),
            "quantity": parse_num(g("quantity"), "quantity", i),
            "fees": parse_num(g("fees"), "fees", i, blank=0.0),
            "setup": g("setup").strip() or "(none)",
            "planned_stop": parse_opt_num(g("planned_stop"), "planned_stop", i),
            "planned_target": parse_opt_num(g("planned_target"), "planned_target", i),
            "notes": g("notes").strip(),
            "currency": g("currency").strip().upper() or None,
            "row": i,
        }
        if not g("fees").strip():
            blank_fees += 1
        if t["fees"] < 0:
            neg_fees += 1
        validate_trade(t, i)
        trades.append(t)
    if not trades:
        raise InputError("no trades found")
    check_awareness([t["entry_time"] for t in trades] + [t["exit_time"] for t in trades])
    if blank_fees:
        warnings.append(f"{blank_fees} trade(s) had blank fees, read as 0")
    if neg_fees:
        warnings.append(f"{neg_fees} trade(s) have negative fees (rebates)")
    meta = {"file": os.path.basename(path), "sha256": sha, "mode": "trades", "rows": len(rows)}
    if is_synthetic(trades):
        meta["synthetic"] = True
    return trades, meta, warnings


def validate_trade(t, i):
    for f in ("entry_price", "exit_price", "quantity"):
        if t[f] <= 0:
            raise InputError(f"row {i}: {f} must be positive (got {t[f]})")
    for f in ("planned_stop", "planned_target"):
        if t[f] is not None and t[f] <= 0:
            raise InputError(f"row {i}: {f} must be positive when given (got {t[f]})")
    if t["exit_time"] < t["entry_time"]:
        raise InputError(f"row {i}: exit_time is before entry_time")


def load_fills(path, colmap=None, side_values=None, time_fmt=None, encoding=None):
    headers, rows, sha = read_csv(path, encoding)
    cols = resolve_columns(headers, FILL_REQUIRED, FILL_OPTIONAL, colmap or {})
    side_values = side_values or {}
    fills = []
    for i, row in enumerate(rows, start=2):
        g = lambda c: (row.get(cols[c]) if c in cols else None) or ""
        if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue
        f = {
            "fill_id": g("fill_id").strip() or f"row{i}",
            "symbol": g("symbol").strip().upper(),
            "side": side_of(g("side"), FILL_SIDES, side_values, i),
            "time": parse_time(g("time"), "time", i, time_fmt),
            "price": parse_num(g("price"), "price", i),
            "quantity": parse_num(g("quantity"), "quantity", i),
            "fees": parse_num(g("fees"), "fees", i, blank=0.0),
            "setup": g("setup").strip() or None,
            "planned_stop": parse_opt_num(g("planned_stop"), "planned_stop", i),
            "planned_target": parse_opt_num(g("planned_target"), "planned_target", i),
            "notes": g("notes").strip(),
            "currency": g("currency").strip().upper() or None,
            "row": i,
        }
        if not f["symbol"]:
            raise InputError(f"row {i}: symbol is blank")
        if f["price"] <= 0 or f["quantity"] <= 0:
            raise InputError(f"row {i}: price and quantity must be positive")
        fills.append(f)
    if not fills:
        raise InputError("no fills found")
    check_awareness([f["time"] for f in fills])
    meta = {"file": os.path.basename(path), "sha256": sha, "mode": "fills", "rows": len(rows)}
    if is_synthetic(fills):
        meta["synthetic"] = True
    return fills, meta


def fills_to_trades(fills, mode="episode"):
    """FIFO-match fills per symbol. Returns (trades, open_positions)."""
    if mode not in ("episode", "lot"):
        raise InputError("--fills-mode must be episode or lot")
    by_sym = defaultdict(list)
    for f in fills:
        by_sym[f["symbol"]].append(f)
    trades, open_pos = [], []
    for sym in sorted(by_sym):
        lots = deque()
        pos = 0  # +1 long, -1 short, 0 flat
        ep = None
        k = 0
        for f in sorted(by_sym[sym], key=lambda x: (x["time"], x["row"])):
            sgn = 1 if f["side"] == "buy" else -1
            qty = f["quantity"]
            fee_ps = f["fees"] / f["quantity"]
            while qty > EPS and lots and pos == -sgn:
                lot = lots[0]
                m = min(qty, lot["qty"])
                if mode == "lot":
                    k += 1
                    trades.append(make_trade(f"{sym}-L{k}", sym, lot["side"], lot["time"], lot["price"],
                                             f["time"], f["price"], m, lot["fee_ps"] * m + fee_ps * m,
                                             lot["meta"], lot["currency"] or f["currency"]))
                else:
                    ep["exit_qty"] += m
                    ep["exit_value"] += m * f["price"]
                    ep["fees"] += fee_ps * m
                    ep["exit_time"] = f["time"]
                    ep["fills"] += 1
                lot["qty"] -= m
                qty -= m
                if lot["qty"] <= EPS:
                    lots.popleft()
            if not lots and pos != 0:
                if mode == "episode" and ep is not None:
                    k += 1
                    trades.append(make_trade(f"{sym}-E{k}", sym, ep["side"], ep["entry_time"],
                                             ep["entry_value"] / ep["entry_qty"], ep["exit_time"],
                                             ep["exit_value"] / ep["exit_qty"], ep["entry_qty"],
                                             ep["fees"], ep["meta"], ep["currency"]))
                    trades[-1]["fills"] = ep["fills"]
                ep = None
                pos = 0
            if qty > EPS:
                side = "long" if sgn == 1 else "short"
                if pos == 0:
                    pos = sgn
                    meta = {"setup": f["setup"], "planned_stop": f["planned_stop"],
                            "planned_target": f["planned_target"]}
                    ep = {"side": side, "entry_time": f["time"], "entry_qty": 0.0, "entry_value": 0.0,
                          "exit_qty": 0.0, "exit_value": 0.0, "exit_time": None, "fees": 0.0,
                          "meta": meta, "fills": 0, "currency": f["currency"]}
                ep["entry_qty"] += qty
                ep["entry_value"] += qty * f["price"]
                ep["fees"] += fee_ps * qty
                ep["fills"] += 1
                lots.append({"qty": qty, "price": f["price"], "fee_ps": fee_ps, "time": f["time"],
                             "side": side, "meta": ep["meta"], "currency": f["currency"]})
        if lots:
            q = sum(l["qty"] for l in lots)
            avg = sum(l["qty"] * l["price"] for l in lots) / q
            open_pos.append({"symbol": sym, "side": "long" if pos == 1 else "short",
                             "quantity": rnd(q, 6), "avg_price": rnd(avg, 6),
                             "since": lots[0]["time"].isoformat(sep=" ")})
    trades.sort(key=lambda t: (t["entry_time"], t["trade_id"]))
    return trades, open_pos


def make_trade(tid, sym, side, et, ep, xt, xp, q, fees, meta, currency):
    return {"trade_id": tid, "symbol": sym, "side": side, "entry_time": et, "entry_price": ep,
            "exit_time": xt, "exit_price": xp, "quantity": q, "fees": fees,
            "setup": (meta or {}).get("setup") or "(none)",
            "planned_stop": (meta or {}).get("planned_stop"),
            "planned_target": (meta or {}).get("planned_target"),
            "notes": "", "currency": currency, "row": None}


# ---------------------------------------------------------------- per-trade computation

def hold_bucket(minutes):
    for limit, label in HOLD_BUCKETS:
        if minutes < limit:
            return label
    return HOLD_BUCKETS[-1][1]


def compute_trade(t, stop_tol):
    s = 1 if t["side"] == "long" else -1
    t["sign"] = s
    t["gross_pnl"] = s * (t["exit_price"] - t["entry_price"]) * t["quantity"]
    t["net_pnl"] = t["gross_pnl"] - t["fees"]
    t["return_pct"] = s * (t["exit_price"] - t["entry_price"]) / t["entry_price"]
    t["notional"] = t["entry_price"] * t["quantity"]
    t["hold_min"] = (t["exit_time"] - t["entry_time"]).total_seconds() / 60.0
    t["outcome"] = "win" if t["net_pnl"] > EPS else ("loss" if t["net_pnl"] < -EPS else "scratch")
    t["risk_ps"] = t["r"] = t["stop_overshoot"] = t["capture"] = None
    t["stop_valid"] = t["target_valid"] = False
    t["stop_breach"] = False
    if t["planned_stop"] is not None:
        rps = s * (t["entry_price"] - t["planned_stop"])
        if rps > EPS:
            t["stop_valid"] = True
            t["risk_ps"] = rps
            t["r"] = t["net_pnl"] / (rps * t["quantity"])
            t["stop_overshoot"] = s * (t["planned_stop"] - t["exit_price"]) / rps
            t["stop_breach"] = t["stop_overshoot"] > stop_tol + EPS
    if t["planned_target"] is not None:
        dist = s * (t["planned_target"] - t["entry_price"])
        if dist > EPS:
            t["target_valid"] = True
            t["capture"] = s * (t["exit_price"] - t["entry_price"]) / dist
    et = t["entry_time"]
    t["entry_date"] = et.date().isoformat()
    t["weekday"] = WEEKDAYS[et.weekday()]
    t["entry_hour"] = f"{et.hour:02d}"
    t["hold_bucket"] = hold_bucket(t["hold_min"])
    return t


def annotate(trades, stop_tol):
    for t in trades:
        compute_trade(t, stop_tol)
    trades.sort(key=lambda t: (t["entry_time"], t["exit_time"], t["trade_id"]))
    for idx, t in enumerate(trades):
        t["seq"] = idx
    # size terciles by notional
    notionals = sorted(t["notional"] for t in trades)
    if len(notionals) >= 3:
        c1, c2 = statistics.quantiles(notionals, n=3, method="inclusive")
    else:
        c1 = c2 = notionals[-1]
    for t in trades:
        t["size_bucket"] = "S" if t["notional"] <= c1 else ("M" if t["notional"] <= c2 else "L")
    # prior closed trade: latest exit_time <= entry_time. A candidate that exits exactly at this entry
    # time counts only if it comes earlier in entry order (seq), so two trades with the same timestamps
    # (zero-duration or date-only rows) can never be each other's prior.
    by_exit = sorted(trades, key=lambda t: (t["exit_time"], t["seq"]))
    exits = [t["exit_time"] for t in by_exit]
    for t in trades:
        j = bisect.bisect_right(exits, t["entry_time"]) - 1
        prior = None
        while j >= 0:
            u = by_exit[j]
            if u is not t and not (u["exit_time"] == t["entry_time"] and u["seq"] >= t["seq"]):
                prior = u
                break
            j -= 1
        t["prior"] = prior
        t["gap_min"] = (t["entry_time"] - prior["exit_time"]).total_seconds() / 60.0 if prior else None
    # ordinal within the entry day
    day_count = defaultdict(int)
    for t in trades:
        day_count[t["entry_date"]] += 1
        t["day_ordinal"] = day_count[t["entry_date"]]
    return {"S": [notionals[0], c1], "M": [c1, c2], "L": [c2, notionals[-1]]}


# ---------------------------------------------------------------- aggregate statistics

def block(trades):
    n = len(trades)
    nets = [t["net_pnl"] for t in trades]
    wins = [x for x in nets if x > EPS]
    losses = [x for x in nets if x < -EPS]
    rs = [t["r"] for t in trades if t["r"] is not None]
    lo, hi = wilson(len(wins), n)
    gl = -sum(losses)
    return {
        "n": n, "wins": len(wins), "losses": len(losses), "scratches": n - len(wins) - len(losses),
        "win_rate": rnd(len(wins) / n) if n else None,
        "win_rate_ci95": [rnd(lo), rnd(hi)],
        "net_pnl": rnd(sum(nets), 2), "mean_pnl": rnd(mean_or_none(nets), 2),
        "median_pnl": rnd(median_or_none(nets), 2),
        "avg_win": rnd(mean_or_none(wins), 2), "avg_loss": rnd(mean_or_none(losses), 2),
        "payoff_ratio": rnd(mean_or_none(wins) / -mean_or_none(losses), 3) if wins and losses else None,
        "profit_factor": rnd(sum(wins) / gl, 3) if gl > EPS else None,
        "fees": rnd(sum(t["fees"] for t in trades), 2),
        "n_with_r": len(rs), "mean_r": rnd(mean_or_none(rs), 3),
    }


def max_drawdown(trades):
    cum = peak = 0.0
    dd = 0.0
    for t in sorted(trades, key=lambda t: (t["exit_time"], t["seq"])):
        cum += t["net_pnl"]
        peak = max(peak, cum)
        dd = max(dd, peak - cum)
    return dd


def streaks(trades):
    best = {"win": 0, "loss": 0}
    cur_type, cur_len = None, 0
    for t in trades:
        o = t["outcome"]
        if o == cur_type:
            cur_len += 1
        else:
            cur_type, cur_len = o, 1
        if o in best:
            best[o] = max(best[o], cur_len)
    after = {"loss": [], "win": []}
    for t in trades:
        p = t["prior"]
        if p is not None and p["outcome"] in after:
            after[p["outcome"]].append(t)
    out = {"longest_win_streak": best["win"], "longest_loss_streak": best["loss"],
           "current": {"type": cur_type, "length": cur_len}, "order": "entry_time"}
    for k, lst in after.items():
        w = sum(1 for t in lst if t["outcome"] == "win")
        lo, hi = wilson(w, len(lst))
        out[f"after_{k}"] = {"n": len(lst), "win_rate": rnd(w / len(lst)) if lst else None,
                             "win_rate_ci95": [rnd(lo), rnd(hi)]}
    return out


def group_tables(trades, min_group):
    order = {"weekday": WEEKDAYS, "hold_bucket": [b for _, b in HOLD_BUCKETS], "size_bucket": ["S", "M", "L"]}
    out = {}
    for dim in DIMENSIONS:
        g = defaultdict(list)
        for t in trades:
            g[t[dim]].append(t)
        if dim in order:
            keys = [k for k in order[dim] if k in g]
        elif dim == "entry_hour":
            keys = sorted(g)
        else:
            keys = sorted(g, key=lambda k: (-len(g[k]), k))
        rows = []
        for k in keys:
            b = block(g[k])
            b = {"group": k, **b, "interpreted": b["n"] >= min_group}
            rows.append(b)
        out[dim] = rows
    return out


def loser_profile(trades, min_group, top=10):
    """Returns (rows, info). rows: groups with lift > 1, top `top` by lift. info: how many groups were
    tested (n >= min_group), how many had lift > 1, whether the list was cut, how many stand out."""
    n = len(trades)
    nl = sum(1 for t in trades if t["outcome"] == "loss")
    if n == 0 or nl == 0:
        return [], {"groups_tested": 0, "groups_above_overall": 0, "listed": 0, "truncated": False,
                    "groups_ci_above_overall": 0}
    base = nl / n
    rows = []
    for dim in DIMENSIONS:
        g = defaultdict(list)
        for t in trades:
            g[t[dim]].append(t)
        if len(g) < 2:
            continue
        for k, lst in g.items():
            if len(lst) < min_group:
                continue
            l = sum(1 for t in lst if t["outcome"] == "loss")
            rest = n - len(lst)
            rest_l = nl - l
            lo, hi = wilson(l, len(lst))
            rows.append({"dimension": dim, "group": k, "n": len(lst), "losses": l,
                         "loss_rate": rnd(l / len(lst)), "loss_rate_ci95": [rnd(lo), rnd(hi)],
                         "loss_rate_rest": rnd(rest_l / rest) if rest else None,
                         "lift": rnd((l / len(lst)) / base, 3),
                         "share_of_all_losses": rnd(l / nl),
                         "mean_pnl": rnd(mean_or_none([t["net_pnl"] for t in lst]), 2),
                         "ci_excludes_overall": lo is not None and lo > base})
    rows.sort(key=lambda r: (-r["lift"], -r["n"], r["dimension"], str(r["group"])))
    above = [r for r in rows if r["lift"] > 1]
    info = {"groups_tested": len(rows), "groups_above_overall": len(above), "listed": min(top, len(above)),
            "truncated": len(above) > top,
            "groups_ci_above_overall": sum(1 for r in rows if r["ci_excludes_overall"]),
            "overall_loss_rate": rnd(base)}
    return above[:top], info


# ---------------------------------------------------------------- pattern checks

def pat(check, title, status, n, evidence, statement, rule, other):
    return {"check": check, "title": title, "status": status, "n": n, "evidence": evidence,
            "statement": statement, "rule": rule, "other_explanations": other}


def insufficient(check, title, n, why, rule, other):
    return pat(check, title, "insufficient_data", n, {"reason": why},
               f"Not interpreted: {why}.", rule, other)


NO_INTERVAL = f"bootstrap off or fewer than {MIN_BOOT} resamples, so the interval this check needs was not computed"


def decide(name, point_ok, ci_ok):
    """Status and statement prefix. point_ok: the point estimates cross the threshold. ci_ok: the bootstrap
    interval excludes 'no effect' (None = interval not computed). Returns (status, prefix)."""
    if not point_ok:
        return "not_observed", f"No pattern consistent with {name} at this threshold: "
    if ci_ok is None:
        return "insufficient_data", f"Not interpreted ({NO_INTERVAL}); point estimates only: "
    if ci_ok:
        return "pattern_consistent", f"Pattern consistent with {name}: "
    return "within_noise", (f"Point estimates lean towards {name}, but the bootstrap interval includes "
                            f"no difference (within noise): ")


def check_disposition(trades, p, rng):
    title = "Losers held longer than winners (disposition effect, holding-time proxy)"
    rule = (f"median hold of losers / median hold of winners >= {DISPOSITION_RATIO} and the bootstrap "
            f"95% interval of that ratio lies above 1; needs >= {p['min_group']} winners and losers and "
            f"intraday times. A holding-time proxy, not the realisation-rate (PGR/PLR) measure")
    other = ["losing setups may need more time by design (e.g. swing vs scalp)",
             "stop and target distances shape hold times: a far target and near stop shorten losers, "
             "the reverse lengthens them",
             "time stops or end-of-day exits cut winners and losers differently",
             "one or two very long holds can drive the gap; see the means"]
    w = [t["hold_min"] for t in trades if t["outcome"] == "win"]
    l = [t["hold_min"] for t in trades if t["outcome"] == "loss"]
    n = len(w) + len(l)
    if p.get("date_only"):
        return insufficient("disposition_effect", title, n,
                            "times are dates only, so holding time is measured in whole days", rule, other)
    if len(w) < p["min_group"] or len(l) < p["min_group"]:
        return insufficient("disposition_effect", title, n,
                            f"{len(w)} winners and {len(l)} losers, fewer than {p['min_group']} of one",
                            rule, other)
    mw, ml = statistics.median(w), statistics.median(l)
    ratio = ml / mw if mw > EPS else None
    fn = lambda a, c: (statistics.median(a) / statistics.median(c)) if statistics.median(c) > EPS else None
    lo, hi = boot_two_sample_ci(l, w, fn, p["bootstrap"], rng)
    status, prefix = decide("the disposition effect", ratio is not None and ratio >= DISPOSITION_RATIO,
                            None if lo is None else lo > 1)
    ev = {"winners": len(w), "losers": len(l), "median_hold_min_winners": rnd(mw, 1),
          "median_hold_min_losers": rnd(ml, 1), "mean_hold_min_winners": rnd(mean_or_none(w), 1),
          "mean_hold_min_losers": rnd(mean_or_none(l), 1), "ratio_of_medians": rnd(ratio, 3),
          "ratio_ci95": [rnd(lo, 3), rnd(hi, 3)]}
    txt = (f"median hold {rnd(ml, 1)} min for {len(l)} losers vs {rnd(mw, 1)} min for {len(w)} winners "
           f"(ratio {rnd(ratio, 2)}, bootstrap 95% interval {rnd(lo, 2)}-{rnd(hi, 2)})")
    return pat("disposition_effect", title, status, n, ev, prefix + txt + ".", rule, other)


def compare_sets(a, b):
    return {"n": len(a), "win_rate": rnd(sum(1 for t in a if t["outcome"] == "win") / len(a)) if a else None,
            "mean_pnl": rnd(mean_or_none([t["net_pnl"] for t in a]), 2),
            "net_pnl": rnd(sum(t["net_pnl"] for t in a), 2),
            "mean_r": rnd(mean_or_none([t["r"] for t in a if t["r"] is not None]), 3)}, \
           {"n": len(b), "win_rate": rnd(sum(1 for t in b if t["outcome"] == "win") / len(b)) if b else None,
            "mean_pnl": rnd(mean_or_none([t["net_pnl"] for t in b]), 2),
            "net_pnl": rnd(sum(t["net_pnl"] for t in b), 2),
            "mean_r": rnd(mean_or_none([t["r"] for t in b if t["r"] is not None]), 3)}


def worse(sa, sb):
    return (sa["mean_pnl"] is not None and sb["mean_pnl"] is not None and sa["mean_pnl"] < sb["mean_pnl"]
            and sa["win_rate"] is not None and sb["win_rate"] is not None
            and sa["win_rate"] <= sb["win_rate"] - MIN_WINRATE_GAP)


def mean_diff(a, c):
    return sum(a) / len(a) - sum(c) / len(c)


def check_revenge(trades, p, rng):
    x = p["revenge_minutes"]
    title = f"New trade within {x:g} min after a loss (revenge trading)"
    rule = (f"trades entered <= {x:g} min after the exit of a losing prior trade (n >= {p['min_group']}) have "
            f"a lower mean net P&L, a win rate at least {int(MIN_WINRATE_GAP * 100)} points lower than all other "
            f"trades (n >= {p['min_group']}), and the bootstrap 95% interval of the difference in mean net P&L "
            f"lies below 0; needs intraday times")
    other = ["a fast re-entry can be a planned second attempt at the same setup",
             "busy market periods produce both losses and quick re-entries",
             "the prior trade is the last one closed, on any symbol"]
    if p.get("date_only"):
        return insufficient("revenge_trading", title, 0,
                            "times are dates only, so minutes between trades are unknown", rule, other)
    rev = [t for t in trades if t["prior"] and t["prior"]["outcome"] == "loss" and 0 <= t["gap_min"] <= x + EPS]
    ids = {id(t) for t in rev}
    rest = [t for t in trades if id(t) not in ids]
    after_loss = [t for t in trades if t["prior"] and t["prior"]["outcome"] == "loss"]
    after_win = [t for t in trades if t["prior"] and t["prior"]["outcome"] == "win"]
    quick = lambda lst: sum(1 for t in lst if 0 <= t["gap_min"] <= x + EPS)
    ev_rate = {"quick_reentry_rate_after_loss": rnd(quick(after_loss) / len(after_loss)) if after_loss else None,
               "quick_reentry_rate_after_win": rnd(quick(after_win) / len(after_win)) if after_win else None}
    if len(rev) < p["min_group"] or len(rest) < p["min_group"]:
        why = (f"only {len(rev)} trades entered within {x:g} min of a loss" if len(rev) < p["min_group"] else
               f"too few comparison trades ({len(rest)} not entered within {x:g} min of a loss)")
        r = insufficient("revenge_trading", title, len(rev), why, rule, other)
        r["evidence"].update(ev_rate)
        return r
    sa, sb = compare_sets(rev, rest)
    lo, hi = boot_two_sample_ci([t["net_pnl"] for t in rev], [t["net_pnl"] for t in rest], mean_diff,
                                p["bootstrap"], rng)
    status, prefix = decide("revenge trading", worse(sa, sb), None if hi is None else hi < 0)
    ev = {"quick_after_loss": sa, "all_other": sb, "mean_pnl_diff_ci95": [rnd(lo, 2), rnd(hi, 2)], **ev_rate}
    txt = (f"{sa['n']} trades entered within {x:g} min of a loss won {sa['win_rate']:.0%} with mean net P&L "
           f"{sa['mean_pnl']}, vs {sb['win_rate']:.0%} and {sb['mean_pnl']} for the other {sb['n']} "
           f"(difference in means, bootstrap 95% interval {rnd(lo, 2)} to {rnd(hi, 2)})")
    return pat("revenge_trading", title, status, len(rev), ev, prefix + txt + ".", rule, other)


def check_size_after_loss(trades, p, rng):
    k = p["size_up"]
    title = "Position size increased after losses"
    rule = (f"share of trades sized >= {k:g}x the prior trade's notional is at least "
            f"{int(SIZE_SHARE_GAP * 100)} points higher after a loss than after a win; needs >= {p['min_group']} of each")
    other = ["notional is not risk: a wider or tighter stop changes risk at the same size",
             "cheaper or pricier symbols change notional without a sizing decision",
             "planned scaling rules (e.g. fixed fractional) also move size",
             "the baseline is the prior trade's notional: if loss rates differ by size bucket, regression to "
             "the mean moves the ratio without a sizing decision; compare the size_bucket table"]
    al =[t for t in trades if t["prior"] and t["prior"]["outcome"] == "loss"]
    aw = [t for t in trades if t["prior"] and t["prior"]["outcome"] == "win"]
    if len(al) < p["min_group"] or len(aw) < p["min_group"]:
        return insufficient("size_after_loss", title, len(al) + len(aw),
                            f"{len(al)} trades after a loss and {len(aw)} after a win", rule, other)
    ratio = lambda t: t["notional"] / t["prior"]["notional"]
    rl, rw = [ratio(t) for t in al], [ratio(t) for t in aw]
    upl = sum(1 for r in rl if r >= k - EPS) / len(rl)
    upw = sum(1 for r in rw if r >= k - EPS) / len(rw)
    sized_up = [t for t in al if ratio(t) >= k - EPS]
    up_ids = {id(t) for t in sized_up}
    others = [t for t in trades if id(t) not in up_ids]
    sa, sb = compare_sets(sized_up, others)
    ok = upl >= upw + SIZE_SHARE_GAP
    ev = {"after_loss": {"n": len(rl), "median_size_ratio": rnd(statistics.median(rl), 3),
                         "share_sized_up": rnd(upl)},
          "after_win": {"n": len(rw), "median_size_ratio": rnd(statistics.median(rw), 3),
                        "share_sized_up": rnd(upw)},
          "sized_up_after_loss_results": sa, "all_other_results": sb}
    txt = (f"{upl:.0%} of {len(rl)} trades after a loss were >= {k:g}x the prior trade's notional vs "
           f"{upw:.0%} of {len(rw)} after a win (median size ratio {rnd(statistics.median(rl), 2)} vs "
           f"{rnd(statistics.median(rw), 2)}); the {sa['n']} sized-up trades after a loss had mean net P&L "
           f"{sa['mean_pnl']}")
    st = ("Pattern consistent with increasing size after losses: " if ok else
          "No pattern consistent with increasing size after losses at this threshold: ") + txt + "."
    return pat("size_after_loss", title, "pattern_consistent" if ok else "not_observed", len(al) + len(aw),
               ev, st, rule, other)


def check_stops(trades, p, rng):
    tol = p["stop_tolerance"]
    title = "Exits beyond the planned stop (stop discipline)"
    rule = (f"breach = exit worse than planned_stop by more than {tol:g} x planned risk; flagged when >= 3 "
            f"breaches and they are >= {int(STOP_BREACH_SHARE * 100)}% of losing trades with a stop; "
            f"needs >= {p['min_group']} trades with a valid stop")
    other = ["gaps and fast markets can fill beyond a stop without a decision to wait",
             "the planned stop may have been moved deliberately and the journal not updated",
             "slippage on illiquid symbols"]
    ws = [t for t in trades if t["stop_valid"]]
    if len(ws) < p["min_group"]:
        return insufficient("stop_discipline", title, len(ws),
                            f"only {len(ws)} trades with a valid planned_stop", rule, other)
    lws = [t for t in ws if t["outcome"] == "loss"]
    br = [t for t in ws if t["stop_breach"]]
    share = len(br) / len(lws) if lws else 0.0
    cost = sum(t["sign"] * (t["planned_stop"] - t["exit_price"]) * t["quantity"] for t in br)
    ok = len(br) >= 3 and share >= STOP_BREACH_SHARE
    ev = {"trades_with_stop": len(ws), "losing_with_stop": len(lws), "breaches": len(br),
          "breach_share_of_losers": rnd(share),
          "mean_r_breaches": rnd(mean_or_none([t["r"] for t in br]), 3),
          "mean_r_other_losers": rnd(mean_or_none([t["r"] for t in lws if not t["stop_breach"]]), 3),
          "worst_r": rnd(min((t["r"] for t in ws), default=None), 3),
          "extra_loss_beyond_stop": rnd(cost, 2)}
    txt = (f"{len(br)} of {len(lws)} losing trades with a planned stop ({share:.0%}) exited beyond it; their mean "
           f"R was {ev['mean_r_breaches']} vs {ev['mean_r_other_losers']} for the other losers, and the extra loss "
           f"beyond the stop totals {ev['extra_loss_beyond_stop']} (a positive amount lost, before fees)")
    st = ("Pattern consistent with weak stop discipline: " if ok else
          "No pattern consistent with weak stop discipline at this threshold: ") + txt + "."
    return pat("stop_discipline", title, "pattern_consistent" if ok else "not_observed", len(ws), ev, st, rule, other)


def check_overtrading(trades, p, rng):
    c = p["day_cutoff"]
    title = f"Results after trade #{c} of the day (overtrading days)"
    rule = (f"trades numbered > {c} within their entry day (n >= {p['min_group']}) have a lower mean net P&L, "
            f"a win rate at least {int(MIN_WINRATE_GAP * 100)} points lower than trades 1-{c} (n >= {p['min_group']}), "
            f"and the bootstrap 95% interval of the difference in mean net P&L lies below 0")
    other = ["busy days may be volatile days, which hurt any trade",
             "late-day trades differ by time of day as well as by count; see the hour table",
             "a planned strategy may simply trade more on some days"]
    late = [t for t in trades if t["day_ordinal"] > c]
    early = [t for t in trades if t["day_ordinal"] <= c]
    days = defaultdict(list)
    for t in trades:
        days[t["entry_date"]].append(t)
    counts = [len(v) for v in days.values()]
    dpnl = [sum(t["net_pnl"] for t in v) for v in days.values()]
    busy = [d for d, v in days.items() if len(v) > c]
    calm = [d for d, v in days.items() if len(v) <= c]
    day_ev = {"days": len(days), "busy_days": len(busy), "other_days": len(calm),
              "mean_day_pnl_busy": rnd(mean_or_none([sum(t["net_pnl"] for t in days[d]) for d in busy]), 2),
              "mean_day_pnl_other": rnd(mean_or_none([sum(t["net_pnl"] for t in days[d]) for d in calm]), 2),
              "spearman_trades_vs_day_pnl": rnd(spearman(counts, dpnl), 3) if len(days) >= p["min_group"] else None,
              "max_trades_in_a_day": max(counts)}
    if len(late) < p["min_group"] or len(early) < p["min_group"]:
        why = (f"only {len(late)} trades after trade #{c} of a day" if len(late) < p["min_group"] else
               f"too few comparison trades ({len(early)} numbered 1-{c} in their day)")
        r = insufficient("overtrading", title, len(late), why, rule, other)
        r["evidence"].update(day_ev)
        return r
    sa, sb = compare_sets(late, early)
    lo, hi = boot_two_sample_ci([t["net_pnl"] for t in late], [t["net_pnl"] for t in early], mean_diff,
                                p["bootstrap"], rng)
    status, prefix = decide("overtrading", worse(sa, sb), None if hi is None else hi < 0)
    ev = {"later_trades": sa, "first_trades": sb, "mean_pnl_diff_ci95": [rnd(lo, 2), rnd(hi, 2)], **day_ev}
    txt = (f"{sa['n']} trades after trade #{c} of the day won {sa['win_rate']:.0%} with mean net P&L {sa['mean_pnl']}, "
           f"vs {sb['win_rate']:.0%} and {sb['mean_pnl']} for the first {c} ({sb['n']} trades; difference in means, "
           f"bootstrap 95% interval {rnd(lo, 2)} to {rnd(hi, 2)}); {len(busy)} of {len(days)} days had more than {c} trades")
    return pat("overtrading", title, status, len(late), ev, prefix + txt + ".", rule, other)


def check_targets(trades, p, rng):
    title = "Winners closed before the planned target (cutting winners early)"
    tt = p["target_tolerance"]
    rule = (f"median target capture of winners < {TARGET_CAPTURE_MEDIAN} and fewer than half reach the target "
            f"(capture >= {1 - tt:g}, i.e. within {tt:g} of the target distance); "
            f"needs >= {p['min_group']} winners with a valid planned_target")
    other = ["trailing or discretionary exits can be part of the plan",
             "targets set too far away make any exit look early",
             "news or a time stop may have forced the exit"]
    ww = [t for t in trades if t["target_valid"] and t["outcome"] == "win"]
    if len(ww) < p["min_group"]:
        return insufficient("winners_cut_early", title, len(ww),
                            f"only {len(ww)} winning trades with a valid planned_target", rule, other)
    caps = [t["capture"] for t in ww]
    reached = sum(1 for x in caps if x >= 1 - tt - EPS) / len(caps)
    med = statistics.median(caps)
    ok = med < TARGET_CAPTURE_MEDIAN and reached < 0.5
    wr = [t["r"] for t in trades if t["outcome"] == "win" and t["r"] is not None]
    lr = [t["r"] for t in trades if t["outcome"] == "loss" and t["r"] is not None]
    ev = {"winners_with_target": len(ww), "median_capture": rnd(med, 3), "mean_capture": rnd(mean_or_none(caps), 3),
          "share_reaching_target": rnd(reached), "mean_r_winners": rnd(mean_or_none(wr), 3),
          "mean_r_losers": rnd(mean_or_none(lr), 3),
          "median_planned_reward_to_risk": rnd(median_or_none(
              [t["sign"] * (t["planned_target"] - t["entry_price"]) / t["risk_ps"]
               for t in trades if t["target_valid"] and t["stop_valid"]]), 3)}
    txt = (f"{len(ww)} winners with a planned target captured a median {med:.0%} of the distance to it and "
           f"{reached:.0%} reached it; mean R of winners {ev['mean_r_winners']} vs losers {ev['mean_r_losers']}")
    st = ("Pattern consistent with cutting winners early: " if ok else
          "No pattern consistent with cutting winners early at this threshold: ") + txt + "."
    return pat("winners_cut_early", title, "pattern_consistent" if ok else "not_observed", len(ww), ev, st, rule, other)


CHECKS = [check_disposition, check_revenge, check_size_after_loss, check_stops, check_overtrading, check_targets]


# ---------------------------------------------------------------- analysis

def analyze(trades, params, warnings=None):
    """trades: list of dicts with the canonical fields (parsed). Returns the result dict."""
    p = {"min_group": 10, "revenge_minutes": 30.0, "stop_tolerance": 0.10, "target_tolerance": 0.05,
         "day_cutoff": 3, "size_up": 1.25, "bootstrap": 2000, "seed": 7}
    p.update({k: v for k, v in (params or {}).items() if v is not None and k != "date_only"})
    floats = ("revenge_minutes", "stop_tolerance", "target_tolerance", "size_up")
    if not all(isinstance(p[k], (int, float)) and math.isfinite(p[k]) for k in floats) \
            or p["min_group"] < 1 or p["revenge_minutes"] < 0 or p["stop_tolerance"] < 0 \
            or not 0 <= p["target_tolerance"] < 1 or p["day_cutoff"] < 1 or p["size_up"] <= 0 \
            or p["bootstrap"] < 0 or 0 < p["bootstrap"] < MIN_BOOT:
        raise InputError(f"parameters out of range (finite numbers; min-group >= 1, revenge-minutes >= 0, "
                         f"stop-tolerance >= 0, 0 <= target-tolerance < 1, day-cutoff >= 1, size-up > 0, "
                         f"bootstrap 0 (off) or >= {MIN_BOOT})")
    warnings = list(warnings or [])
    if not trades:
        raise InputError("no trades to analyse")
    curr = sorted({t.get("currency") for t in trades if t.get("currency")})
    if len(curr) > 1:
        raise InputError(f"trades are in several currencies ({', '.join(curr)}); split the file by currency first")
    if any(t.get("currency") is None for t in trades) and curr:
        warnings.append(f"some trades have no currency; assumed {curr[0]}")
    cuts = annotate(trades, p["stop_tolerance"])
    n = len(trades)
    if n < 30:
        warnings.append(f"only {n} trades: every statistic here is fragile")
    date_only = all(t["entry_time"].time() == dt.time(0, 0) and t["exit_time"].time() == dt.time(0, 0)
                    for t in trades)
    if date_only:
        warnings.append("times are dates only: the hour and holding-time tables are not meaningful, and the "
                        "disposition and revenge checks are not run")
    if p["bootstrap"] == 0:
        warnings.append("bootstrap off: no intervals; checks that need one report insufficient_data when "
                        "their point estimates cross the threshold")
    p["date_only"] = date_only
    bad_stop = sum(1 for t in trades if t["planned_stop"] is not None and not t["stop_valid"])
    bad_tgt = sum(1 for t in trades if t["planned_target"] is not None and not t["target_valid"])
    if bad_stop:
        warnings.append(f"{bad_stop} trade(s) have planned_stop on the profit side of entry (or equal); R not computed")
    if bad_tgt:
        warnings.append(f"{bad_tgt} trade(s) have planned_target on the loss side of entry (or equal); ignored")
    rng = random.Random(p["seed"])
    summ = block(trades)
    nets = [t["net_pnl"] for t in trades]
    lo, hi = boot_mean_ci(nets, p["bootstrap"], rng)
    summ["expectancy"] = summ["mean_pnl"]
    summ["expectancy_ci95_bootstrap"] = [rnd(lo, 2), rnd(hi, 2)]
    summ["gross_pnl"] = rnd(sum(t["gross_pnl"] for t in trades), 2)
    summ["max_drawdown"] = rnd(max_drawdown(trades), 2)
    summ["median_hold_min"] = rnd(statistics.median([t["hold_min"] for t in trades]), 1)
    summ["trading_days"] = len({t["entry_date"] for t in trades})
    summ["first_entry"] = min(t["entry_time"] for t in trades).isoformat(sep=" ")
    summ["last_exit"] = max(t["exit_time"] for t in trades).isoformat(sep=" ")
    summ["currency"] = curr[0] if curr else None
    rs = [t["r"] for t in trades if t["r"] is not None]
    rstats = {"n_with_r": len(rs), "coverage": rnd(len(rs) / n)}
    if rs:
        rlo, rhi = boot_mean_ci(rs, p["bootstrap"], rng)
        rstats.update({"mean_r": rnd(mean_or_none(rs), 3), "mean_r_ci95_bootstrap": [rnd(rlo, 3), rnd(rhi, 3)],
                       "median_r": rnd(statistics.median(rs), 3), "total_r": rnd(sum(rs), 2),
                       "min_r": rnd(min(rs), 3), "max_r": rnd(max(rs), 3),
                       "histogram": r_histogram(rs)})
    pats = []
    for i, fn in enumerate(CHECKS):
        pats.append(fn(trades, p, random.Random(p["seed"] * 1000 + i + 1)))
    lp, lp_info = loser_profile(trades, p["min_group"])
    return {
        "parameters": p,
        "warnings": warnings,
        "summary": summ,
        "r_multiple": rstats,
        "streaks": streaks(trades),
        "size_bucket_bounds": {k: [rnd(v[0], 2), rnd(v[1], 2)] for k, v in cuts.items()},
        "groups": group_tables(trades, p["min_group"]),
        "loser_profile": lp,
        "loser_profile_info": lp_info,
        "loser_profile_truncated": lp_info["truncated"],
        "patterns": pats,
        "patterns_consistent": [x["check"] for x in pats if x["status"] == "pattern_consistent"],
        "patterns_within_noise": [x["check"] for x in pats if x["status"] == "within_noise"],
    }


def r_histogram(rs):
    edges = [-math.inf, -2, -1.5, -1, -0.5, 0, 0.5, 1, 1.5, 2, math.inf]
    labels = ["<-2", "-2..-1.5", "-1.5..-1", "-1..-0.5", "-0.5..0", "0..0.5", "0.5..1", "1..1.5", "1.5..2", ">=2"]
    counts = [0] * len(labels)
    for r in rs:
        for i in range(len(labels)):
            if edges[i] <= r < edges[i + 1]:
                counts[i] += 1
                break
    return dict(zip(labels, counts))


# ---------------------------------------------------------------- output

def fmt(v, kind="num"):
    if v is None:
        return "n/a"
    if kind == "pct":
        return f"{v * 100:.1f}%"
    if kind == "ci":
        return "n/a" if v[0] is None else f"{v[0] * 100:.1f}-{v[1] * 100:.1f}%"
    if isinstance(v, float):
        return f"{v:,.2f}"
    return str(v)


def to_markdown(res, meta):
    s = res["summary"]
    L = [f"# Journal review tables ({meta['file']})", "",
         f"Mode: {meta['mode']}. Trades: {s['n']}. Period: {s['first_entry']} to {s['last_exit']}. "
         f"Currency: {s['currency'] or 'not given'}. SHA-256: `{meta['sha256'][:16]}...`", ""]
    if res["warnings"]:
        L += ["**Warnings**", ""] + [f"- {w}" for w in res["warnings"]] + [""]
    L += ["## Summary", "", "| Metric | Value |", "| --- | --- |"]
    for label, key, kind in [("Trades", "n", "num"), ("Wins / losses / scratches", None, None),
                             ("Win rate", "win_rate", "pct"), ("Win rate 95% CI (Wilson)", "win_rate_ci95", "ci"),
                             ("Net P&L", "net_pnl", "num"), ("Fees", "fees", "num"),
                             ("Expectancy (mean net P&L per trade)", "expectancy", "num"),
                             ("Expectancy 95% CI (bootstrap)", "expectancy_ci95_bootstrap", None),
                             ("Average win", "avg_win", "num"), ("Average loss", "avg_loss", "num"),
                             ("Payoff ratio", "payoff_ratio", "num"), ("Profit factor", "profit_factor", "num"),
                             ("Max drawdown (cumulative net P&L)", "max_drawdown", "num"),
                             ("Median holding time (min)", "median_hold_min", "num"),
                             ("Trading days", "trading_days", "num")]:
        if key is None and label.startswith("Wins"):
            val = f"{s['wins']} / {s['losses']} / {s['scratches']}"
        elif key == "expectancy_ci95_bootstrap":
            c = s[key]
            val = "n/a" if c[0] is None else f"{c[0]:,.2f} to {c[1]:,.2f}"
        else:
            val = fmt(s[key], kind)
        L.append(f"| {label} | {val} |")
    r = res["r_multiple"]
    L += ["", "## R-multiple", "", "| Metric | Value |", "| --- | --- |",
          f"| Trades with a valid planned stop | {r['n_with_r']} ({fmt(r['coverage'], 'pct')}) |"]
    if r.get("mean_r") is not None:
        c = r["mean_r_ci95_bootstrap"]
        L += [f"| Mean R | {r['mean_r']} |",
              f"| Mean R 95% CI (bootstrap) | {'n/a' if c[0] is None else f'{c[0]} to {c[1]}'} |",
              f"| Median R | {r['median_r']} |", f"| Total R | {r['total_r']} |",
              f"| Min / max R | {r['min_r']} / {r['max_r']} |", "",
              "| R bin | Trades |", "| --- | --- |"] + [f"| {k} | {v} |" for k, v in r["histogram"].items()]
    st = res["streaks"]
    L += ["", "## Streaks (entry order)", "", "| Metric | Value |", "| --- | --- |",
          f"| Longest win streak | {st['longest_win_streak']} |",
          f"| Longest loss streak | {st['longest_loss_streak']} |",
          f"| Current streak | {st['current']['length']} {st['current']['type']} |",
          f"| Win rate after a loss | {fmt(st['after_loss']['win_rate'], 'pct')} (n={st['after_loss']['n']}, "
          f"CI {fmt(st['after_loss']['win_rate_ci95'], 'ci')}) |",
          f"| Win rate after a win | {fmt(st['after_win']['win_rate'], 'pct')} (n={st['after_win']['n']}, "
          f"CI {fmt(st['after_win']['win_rate_ci95'], 'ci')}) |"]
    L += ["", "## Behavioural pattern checks", "", "| Check | Status | n | Evidence |", "| --- | --- | --- | --- |"]
    for x in res["patterns"]:
        L.append(f"| {x['title']} | {x['status']} | {x['n']} | {x['statement']} |")
    L += ["", "Rules:", ""] + [f"- {x['check']}: {x['rule']}" for x in res["patterns"]]
    li = res["loser_profile_info"]
    L += ["", "## What losing trades have in common (groups over-represented among losses)", "",
          f"Top {li['listed']} groups by lift among the {li['groups_above_overall']} groups with a loss rate above "
          f"the overall {fmt(li.get('overall_loss_rate'), 'pct')} ({li['groups_tested']} groups with n >= "
          f"{res['parameters']['min_group']} tested{'; list cut at 10' if li['truncated'] else ''}). "
          f"lift = group loss rate / overall loss rate. 'CI above overall' uses an uncorrected 95% Wilson interval "
          f"per group: with {li['groups_tested']} groups, up to about {li['groups_tested'] * 0.025:.1f} can stand "
          f"out by chance alone. {li['groups_ci_above_overall']} stand out here.", "",
          "| Dimension | Group | n | Loss rate | 95% CI | Loss rate elsewhere | Lift | Share of all losses | CI above overall |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for x in res["loser_profile"]:
        L.append(f"| {x['dimension']} | {x['group']} | {x['n']} | {fmt(x['loss_rate'], 'pct')} | "
                 f"{fmt(x['loss_rate_ci95'], 'ci')} | {fmt(x['loss_rate_rest'], 'pct')} | {x['lift']} | "
                 f"{fmt(x['share_of_all_losses'], 'pct')} | {'yes' if x['ci_excludes_overall'] else 'no'} |")
    b = res["size_bucket_bounds"]
    L += ["", "## By group", "",
          f"Groups under {res['parameters']['min_group']} trades are marked *small* and are not interpreted. "
          f"Size terciles by notional: S {b['S'][0]:,.0f}-{b['S'][1]:,.0f}, M to {b['M'][1]:,.0f}, "
          f"L to {b['L'][1]:,.0f}."]
    for dim, rows in res["groups"].items():
        L += ["", f"### {dim}", "", "| Group | n | Win rate | 95% CI | Net P&L | Mean P&L | Mean R | Profit factor |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for g in rows:
            name = g["group"] if g["interpreted"] else f"{g['group']} *small*"
            L.append(f"| {name} | {g['n']} | {fmt(g['win_rate'], 'pct')} | {fmt(g['win_rate_ci95'], 'ci')} | "
                     f"{fmt(g['net_pnl'])} | {fmt(g['mean_pnl'])} | {fmt(g['mean_r'])} | {fmt(g['profit_factor'])} |")
    return "\n".join(L) + "\n"


def write_chart(trades, path, label=None):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return "matplotlib not installed; chart skipped"
    seq = sorted(trades, key=lambda t: (t["exit_time"], t["seq"]))
    cum, c = [], 0.0
    for t in seq:
        c += t["net_pnl"]
        cum.append(c)
    rs = [t["r"] for t in trades if t["r"] is not None]
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    ax[0].plot(range(1, len(cum) + 1), cum, color="#3060a0")
    ax[0].axhline(0, color="#888", lw=0.8)
    ax[0].set_title("Cumulative net P&L by exit order")
    ax[0].set_xlabel("trade #")
    if rs:
        ax[1].hist(rs, bins=24, color="#a05030")
        ax[1].axvline(0, color="#888", lw=0.8)
        ax[1].set_title(f"R-multiple distribution (n={len(rs)})")
    else:
        ax[1].text(0.5, 0.5, "no planned stops: R not available", ha="center")
    if label:
        fig.suptitle(label, color="#a00000")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return None


TRADE_OUT_COLS = ["trade_id", "symbol", "side", "entry_time", "entry_price", "exit_time", "exit_price", "quantity",
                  "fees", "setup", "planned_stop", "planned_target", "gross_pnl", "net_pnl", "return_pct", "r",
                  "outcome", "hold_min", "notional", "size_bucket", "day_ordinal", "gap_min", "stop_breach", "capture"]


def write_trades(trades, path):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(TRADE_OUT_COLS)
        for t in trades:
            row = []
            for c in TRADE_OUT_COLS:
                v = t.get(c)
                if isinstance(v, dt.datetime):
                    v = v.isoformat(sep=" ")
                elif isinstance(v, float):
                    v = round(v, 6)
                row.append("" if v is None else v)
            w.writerow(row)


# ---------------------------------------------------------------- synthetic journal

SYN_SETUPS = {"pullback": 0.56, "vwap-reclaim": 0.52, "gap-fade": 0.47, "breakout-chase": 0.34}
SYN_SYMBOLS = {"SYN1": 42.0, "SYN2": 118.0, "SYN3": 23.5, "SYN4": 310.0, "SYN5": 76.0, "SYN6": 9.8}
SYN_HOLIDAYS = {dt.date(2026, 5, 25), dt.date(2026, 6, 19), dt.date(2026, 7, 3), dt.date(2026, 9, 7),
                dt.date(2026, 11, 26)}
SYN_TRUTH = {
    "label": "SYNTHETIC journal generated by journal_review.py synth; not real trades",
    "planted": {
        "disposition_effect": "loser hold ~ lognormal median 45 min, winner median 15 min",
        "revenge_trading": "after a loss, 55% chance the next entry comes 1-12 min later; such trades have "
                           "win probability lowered by 0.20",
        "size_after_loss": "after a losing prior trade, 65% chance notional x1.4-1.9",
        "stop_discipline": "22% of losing trades exit at -1.35R to -2.6R (beyond the stop), others -0.85R to -1.03R",
        "winners_cut_early": "85% of winners exit at 20-70% of the 2R target distance; 15% at the target",
        "overtrading": "~12% of days are planned with 6-9 trades (the 15:40 entry cutoff and holding times limit "
                       "realised days to about 6); trades after the 3rd of a day have win probability lowered by 0.15",
        "setup": "breakout-chase base win prob 0.34 vs 0.47-0.56 for the other setups",
    },
    "not_planted": ["side (long/short)", "symbol", "weekday", "entry hour"],
}


def make_synthetic(seed=20261129, n=300):
    rng = random.Random(seed)
    prices = dict(SYN_SYMBOLS)
    trades = []
    day = dt.date(2026, 5, 4)
    last_net = None
    last_exit = None
    while len(trades) < n:
        for s in prices:
            prices[s] = prices[s] * math.exp(rng.gauss(0, 0.015))
        if day.weekday() < 5 and day not in SYN_HOLIDAYS:
            planned = rng.choice([1, 1, 2, 2, 2, 3, 3, 4])
            if rng.random() < 0.12:
                planned = rng.randint(6, 9)
            t = dt.datetime.combine(day, dt.time(9, 30)) + dt.timedelta(minutes=rng.randint(1, 45))
            close = dt.datetime.combine(day, dt.time(15, 59))
            for k in range(1, planned + 1):
                if len(trades) >= n or t > dt.datetime.combine(day, dt.time(15, 40)):
                    break
                sym = rng.choice(sorted(prices))
                setup = rng.choice(sorted(SYN_SETUPS))
                side = "long" if rng.random() < 0.7 else "short"
                sg = 1 if side == "long" else -1
                entry = round(prices[sym] * (1 + rng.gauss(0, 0.003)), 2)
                risk = max(0.02, round(entry * rng.uniform(0.004, 0.012), 2))
                stop = round(entry - sg * risk, 2)
                target = round(entry + sg * 2 * risk, 2)
                risk = sg * (entry - stop)
                revenge = last_net is not None and last_net < 0 and last_exit is not None and \
                    (t - last_exit).total_seconds() <= 30 * 60
                pwin = SYN_SETUPS[setup] - (0.20 if revenge else 0) - (0.15 if k > 3 else 0)
                pwin = min(0.95, max(0.05, pwin))
                u = rng.random()
                if u < pwin:
                    rr = 2.0 if rng.random() < 0.15 else 2.0 * rng.uniform(0.2, 0.7)
                    hold = rng.lognormvariate(math.log(15), 0.6)
                elif u < pwin + 0.03:
                    rr = rng.uniform(-0.05, 0.05)
                    hold = rng.lognormvariate(math.log(25), 0.6)
                else:
                    rr = -rng.uniform(1.35, 2.6) if rng.random() < 0.22 else -rng.uniform(0.85, 1.03)
                    hold = rng.lognormvariate(math.log(45), 0.6)
                exitp = target if rr == 2.0 else round(entry + sg * rr * risk, 2)
                if exitp <= 0:
                    exitp = 0.01
                notional = rng.uniform(8000, 12000)
                if last_net is not None and last_net < 0 and rng.random() < 0.65:
                    notional *= rng.uniform(1.4, 1.9)
                qty = max(1, int(round(notional / entry)))
                fees = round(2 * max(1.0, 0.005 * qty), 2)
                xt = t + dt.timedelta(minutes=max(1, int(round(hold))))
                if xt > close:
                    xt = close
                net = sg * (exitp - entry) * qty - fees
                trades.append({"trade_id": f"SYN-{len(trades) + 1:04d}", "symbol": sym, "side": side,
                               "entry_time": t, "entry_price": entry, "exit_time": xt, "exit_price": exitp,
                               "quantity": qty, "fees": fees, "setup": setup, "planned_stop": stop,
                               "planned_target": target, "notes": "SYNTHETIC", "currency": "USD"})
                last_net, last_exit = net, xt
                if net < 0 and rng.random() < 0.55:
                    gap = rng.uniform(1, 12)
                else:
                    gap = rng.uniform(25, 90)
                t = xt + dt.timedelta(minutes=max(1, int(round(gap))))
        day += dt.timedelta(days=1)
    return trades


def synthetic_fills(trades, seed):
    rng = random.Random(seed + 1)
    fills = []
    for t in trades:
        buy_first = t["side"] == "long"
        for leg, (side, tm, px) in enumerate([("buy" if buy_first else "sell", t["entry_time"], t["entry_price"]),
                                              ("sell" if buy_first else "buy", t["exit_time"], t["exit_price"])]):
            q = t["quantity"]
            fee = round(t["fees"] / 2, 2) if leg == 0 else round(t["fees"] - round(t["fees"] / 2, 2), 2)
            parts = [q]
            if q >= 4 and rng.random() < 0.3:
                q1 = int(q // 2)
                parts = [q1, q - q1]
            f1 = round(fee * parts[0] / q, 2)
            fees_parts = [f1, round(fee - f1, 2)] if len(parts) == 2 else [fee]
            for qq, ff in zip(parts, fees_parts):
                fills.append({"fill_id": f"F{len(fills) + 1:05d}", "symbol": t["symbol"], "side": side,
                              "time": tm, "price": px, "quantity": qq, "fees": ff,
                              "setup": t["setup"] if leg == 0 else "",
                              "planned_stop": t["planned_stop"] if leg == 0 else "",
                              "planned_target": t["planned_target"] if leg == 0 else "", "currency": "USD",
                              "notes": "SYNTHETIC"})
    return fills


def write_rows(path, cols, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            out = []
            for c in cols:
                v = r.get(c)
                if isinstance(v, dt.datetime):
                    v = v.strftime("%Y-%m-%d %H:%M")
                out.append("" if v is None else v)
            w.writerow(out)


# ---------------------------------------------------------------- CLI

def cmd_review(a):
    colmap, side_values, mfmt = load_map(a.map)
    tfmt = a.time_format or mfmt
    warnings = []
    if a.fills:
        fills, meta = load_fills(a.journal, colmap, side_values, tfmt, a.encoding)
        trades, open_pos = fills_to_trades(fills, a.fills_mode)
        meta["fills_mode"] = a.fills_mode
        meta["fills"] = len(fills)
        if open_pos:
            warnings.append(f"{len(open_pos)} position(s) still open at the end of the fills were excluded: "
                            + "; ".join(f"{o['side']} {o['quantity']:g} {o['symbol']} @ {o['avg_price']:g} since {o['since']}"
                                        for o in open_pos))
        if not trades:
            raise InputError("the fills contain no completed round trips")
    else:
        trades, meta, warnings = load_trades(a.journal, colmap, side_values, tfmt, a.encoding)
    meta["trades"] = len(trades)
    if a.encoding:
        meta["encoding"] = a.encoding
    params = {"min_group": a.min_group, "revenge_minutes": a.revenge_minutes, "stop_tolerance": a.stop_tolerance,
              "target_tolerance": a.target_tolerance, "day_cutoff": a.day_cutoff, "size_up": a.size_up,
              "bootstrap": a.bootstrap, "seed": a.seed}
    res = analyze(trades, params, warnings)
    out = {"tool": "journal_review", "version": VERSION, "input": meta, **res}
    if a.chart:
        msg = write_chart(trades, a.chart, "SYNTHETIC journal - not real trades" if meta.get("synthetic") else None)
        out["chart"] = msg or os.path.basename(a.chart)
    text = json.dumps(out, ensure_ascii=False, indent=2)
    if a.out_json:
        with open(a.out_json, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)
    if a.out_md:
        with open(a.out_md, "w", encoding="utf-8") as f:
            f.write(to_markdown(res, meta))
    if a.trades_out:
        write_trades(trades, a.trades_out)


def cmd_synth(a):
    if a.n < 1:
        raise InputError("--n must be at least 1")
    trades = make_synthetic(a.seed, a.n)
    cols = TRADE_REQUIRED + TRADE_OPTIONAL
    write_rows(a.out_trades, cols, trades)
    summary = {"synthetic": True, "seed": a.seed, "trades": len(trades), "out_trades": os.path.basename(a.out_trades),
               "first_entry": trades[0]["entry_time"].isoformat(sep=" "),
               "last_exit": trades[-1]["exit_time"].isoformat(sep=" ")}
    if a.out_fills:
        fills = synthetic_fills(trades, a.seed)
        write_rows(a.out_fills, ["fill_id", "symbol", "side", "time", "price", "quantity", "fees", "setup",
                                 "planned_stop", "planned_target", "currency", "notes"], fills)
        summary["fills"] = len(fills)
    if a.out_truth:
        with open(a.out_truth, "w", encoding="utf-8") as f:
            json.dump({**SYN_TRUTH, "seed": a.seed, "trades": len(trades)}, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def build_parser():
    ap = argparse.ArgumentParser(description="Review a local trading journal (see the module docstring).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("review", help="analyse a trade log or fills CSV")
    r.add_argument("journal", help="trades CSV (canonical schema) or fills CSV with --fills")
    r.add_argument("--map", help="JSON column mapping (see docstring)")
    r.add_argument("--fills", action="store_true", help="input is executions; rebuild trades FIFO")
    r.add_argument("--fills-mode", default="episode", choices=["episode", "lot"])
    r.add_argument("--time-format", help="strptime format for times, e.g. %%m/%%d/%%Y %%H:%%M")
    r.add_argument("--encoding", help="text encoding of the CSV if not UTF-8, e.g. cp1252 or gbk")
    r.add_argument("--min-group", type=int, default=10, help="smallest group that is interpreted (default 10)")
    r.add_argument("--revenge-minutes", type=float, default=30.0, help="re-entry window after a loss (default 30)")
    r.add_argument("--stop-tolerance", type=float, default=0.10, help="stop overshoot tolerance in R (default 0.10)")
    r.add_argument("--target-tolerance", type=float, default=0.05,
                   help="a winner within this fraction of the target distance counts as reaching it (default 0.05)")
    r.add_argument("--day-cutoff",type=int, default=3, help="trades after this number in a day are 'late' (default 3)")
    r.add_argument("--size-up", type=float, default=1.25, help="size ratio vs prior trade counted as an increase")
    r.add_argument("--bootstrap", type=int, default=2000,
                   help=f"bootstrap resamples: 0 = off (no intervals), else >= {MIN_BOOT} (default 2000)")
    r.add_argument("--seed", type=int, default=7, help="bootstrap seed")
    r.add_argument("--out-md", help="write result tables as Markdown")
    r.add_argument("--out-json", help="also write the JSON result here (UTF-8, no BOM)")
    r.add_argument("--chart", help="write a PNG chart (needs matplotlib)")
    r.add_argument("--trades-out", help="write normalised trades with computed columns as CSV")
    s = sub.add_parser("synth", help="write a SYNTHETIC journal with planted patterns (testing only)")
    s.add_argument("--out-trades", required=True)
    s.add_argument("--out-fills")
    s.add_argument("--out-truth")
    s.add_argument("--seed", type=int, default=20261129)
    s.add_argument("--n", type=int, default=300)
    return ap


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    a = build_parser().parse_args(argv)
    try:
        if a.cmd == "review":
            cmd_review(a)
        else:
            cmd_synth(a)
    except InputError as e:
        sys.stderr.write(f"journal_review: error: {e}\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
