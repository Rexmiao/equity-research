#!/usr/bin/env python3
"""Point-in-time historical backtest of the factor-rank rule, with a one-month momentum baseline.

Usage:
    python factor_backtest.py --universe universe.json --facts-dir companyfacts --prices-dir prices \
        --start 2018-01-02 --out-json result.json --out-md result.md

Inputs:
    --universe     JSON list [{"ticker": "NVDA", "cik": 1045810, "sector": "Semis"}, ...]. "cik" may be a
                   list (successor first, predecessors after, e.g. [1730168, 1649338]); their facts are
                   merged, and for one (start, end) period the most recently filed value wins.
    --facts-dir    folder with companyfacts_<cik>.json files (what sec.py --cache-dir saves).
    --prices-dir   folder with <TICKER>_daily.csv files from prices.py, including SPY_daily.csv
                   (--spy-csv overrides), plus optional <TICKER>_splits.json.

Calendar and dates:
    SPY's CSV rows are the NYSE trading calendar. The first rebalance is the first SPY date >= --start;
    then every --interval rows (default 20). Only rebalances whose forward window (--horizon rows,
    default 20) ends on or before SPY's last row are kept, so every call is settled. With
    interval == horizon the holding windows do not overlap.

Point-in-time rule (the key property of this backtest):
    For a rebalance date D, a name uses ONLY XBRL facts whose "filed" date is < D, i.e. filed on
    D-1 or earlier (10-Q, 10-K and their amendments, as sec.py keeps them). A filing dated D can be
    accepted after D's close, at which the call is entered, so it is first used on the next
    rebalance. Restatements filed on or after D are not seen. Quarters are derived with sec.py's own
    logic (direct 75-105 day values, YTD differences, FY minus 9M), run on those facts; before that,
    a YTD / fiscal-year entry whose start is 1-3 days off its 9M partner's start (a tagging slip, e.g.
    IBM's 2010-11 10-Ks) is snapped to that start so Q4 can be derived (snap_ytd_starts). Prices: the close on D, and RSI(14) on the last --rsi-lookback closes up to
    and including D (default 504, about the 2 years the live module downloads).

Factors (same definitions and defaults as factor_rank.py, whose run() does the ranking):
    EPS TTM    sum of the latest 4 quarters of net income / weighted diluted shares of the latest
               quarter. A Q4 has no separately filed share count, so the fiscal-year weighted diluted
               count ending on that date is used (flagged). Shares are split-adjusted to the price CSV
               by the product of splits dated after the share fact's filed date (from <T>_splits.json).
    Value      E/P = EPS TTM / close on D.
    Growth     TTM revenue / prior TTM revenue (the 4 quarters ending about one year earlier) - 1.
    RSI(14)    Wilder, from factor_rank.wilder_rsi; reversion mode by default (low RSI scores well).
    Revenue and net income merge the candidate concepts of sec.py (companies switch tags, e.g. from
    SalesRevenueNet to RevenueFromContractWithCustomer... in 2018): the concept with the newest data
    is primary and older quarter ends are filled from the others. A TTM whose latest quarter ended
    more than --max-stale-days (default 200) before D is treated as missing.
    Winsorising (mad), equal weights, z-scores, renormalisation for a missing factor and the tercile
    buckets (k = n // 3) are factor_rank.run() unchanged. A name needs at least --min-factors factors
    (default 1, as in the live module) to be ranked. If fewer than --min-names names (default 6, the
    live module's logging minimum) are ranked on D, factor-rank makes no calls on D.

Baselines on the same dates:
    baseline-momentum  20-row trailing return minus SPY's: > +5% bullish, < -5% bearish, else neutral
                       (excess rounded to 10 decimals first; no reading unless the ticker has a close
                       on every one of the last 21 SPY sessions, as in live baselines.py).
    baseline-bullish   every name with a price bullish (its hit rate = share of names beating SPY).

Scoring:
    excess = close(D+h)/close(D) - 1 - (SPY close(D+h)/SPY close(D) - 1), closes split-adjusted, not
    dividend-adjusted (as ledger.py settles). A bullish call hits when excess > 0, a bearish one when
    excess < 0; neutral calls are not scored. Per method: hits/scored, mean excess of bullish calls and
    of bearish calls (pooled), and per-rebalance spread = mean bullish excess - mean bearish excess on
    dates that have both; its mean, sample std, and t = mean / (std / sqrt(n dates)). By-year rows use
    the rebalance date's year.

Outputs: JSON on stdout (settings, per-rebalance rows with every call, summary, by-year, coverage,
warnings); --out-json writes it as UTF-8 without BOM; --out-md writes the tables.

Standard library only. Deterministic. Never fills a missing value.
"""
import argparse
import csv
import datetime as dt
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import factor_rank as fr  # noqa: E402
import sec  # noqa: E402

REVENUE = sec.FLOW["revenue"]
# Older filings by some companies tag total revenue only as goods or services revenue. These are
# used last, only for periods that no total-revenue concept covers.
REVENUE_FALLBACK = ["SalesRevenueGoodsNet", "SalesRevenueServicesNet"]
REVENUE_TIERS = [REVENUE, REVENUE_FALLBACK]
NET_INCOME_TIERS = [["NetIncomeLoss"], ["ProfitLoss"]]
SHARES = "WeightedAverageNumberOfDilutedSharesOutstanding"
SHARES_BASIC_AND_DILUTED = "WeightedAverageNumberOfShareOutstandingBasicAndDiluted"  # loss periods
EPS_DILUTED = "EarningsPerShareDiluted"
NEEDED = set(REVENUE) | set(REVENUE_FALLBACK) | {"NetIncomeLoss", "ProfitLoss", SHARES, SHARES_BASIC_AND_DILUTED, EPS_DILUTED}
FORMS = ("10-Q", "10-K", "10-Q/A", "10-K/A")
METHODS = ("factor-rank", "baseline-momentum", "baseline-bullish")


class InputError(ValueError):
    pass


# ---------- data loading ----------

def _d(s):
    return dt.date.fromisoformat(s)


def load_facts(ciks, facts_dir):
    """Merge the needed us-gaap concepts of one or more companyfacts files into a small facts dict."""
    merged = {}
    found = False
    for cik in ciks:
        path = os.path.join(facts_dir, f"companyfacts_{int(cik)}.json")
        if not os.path.exists(path):
            continue
        found = True
        with open(path, encoding="utf-8-sig") as f:
            facts = json.load(f)
        gaap = facts.get("facts", {}).get("us-gaap", {})
        for c in NEEDED:
            node = gaap.get(c)
            if not node:
                continue
            for unit, entries in node.get("units", {}).items():
                dst = merged.setdefault(c, {}).setdefault(unit, [])
                dst.extend(e for e in entries if e.get("form") in FORMS and e.get("filed"))
    if not found:
        return None
    return {"facts": {"us-gaap": {c: {"units": u} for c, u in merged.items()}}}


def filed_dates(mini):
    out = set()
    for node in mini["facts"]["us-gaap"].values():
        for entries in node["units"].values():
            out.update(e["filed"] for e in entries)
    return sorted(out)


def facts_asof(mini, date):
    """Only the entries filed on or before date (the point-in-time view)."""
    g = {}
    for c, node in mini["facts"]["us-gaap"].items():
        units = {u: [e for e in es if e["filed"] <= date] for u, es in node["units"].items()}
        units = {u: es for u, es in units.items() if es}
        if units:
            g[c] = {"units": units}
    return {"facts": {"us-gaap": g}}


def read_series(path):
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        if not r.fieldnames or "date" not in r.fieldnames or "close" not in r.fieldnames:
            raise InputError(f"{path}: needs 'date' and 'close' columns")
        for row in r:
            if not row.get("close"):
                continue
            c = float(row["close"])
            if not math.isfinite(c) or c <= 0:
                raise InputError(f"{path}: bad close {row['close']!r} on {row['date']}")
            rows.append((row["date"][:10], c))
    rows.sort()
    for a, b in zip(rows, rows[1:]):
        if a[0] == b[0]:
            raise InputError(f"{path}: duplicate date {a[0]}")
    return rows


def read_splits(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as f:
        sp = json.load(f)
    out = []
    for s in sp:
        num, den = float(s["numerator"]), float(s["denominator"])
        if num > 0 and den > 0:
            out.append((s["date"][:10], num / den))
    return sorted(out)


def split_factor_after(splits, date):
    f = 1.0
    for d, r in splits:
        if d > date:
            f *= r
    return f


# ---------- point-in-time fundamentals ----------

def merged_quarters(facts, tiers):
    """Quarters from several candidate concepts, merged at the level of the filed values so that a
    Q4 (FY minus 9M) can be derived across a tag switch. tiers is a list of concept lists; within a
    tier the concept with the newest period end has priority, and every concept of an earlier tier
    has priority over later tiers. A lower-priority concept only contributes (start, end) periods
    that no higher-priority concept has. Returns (quarters, primary concept)."""
    order = []
    for tier in tiers:
        ranked = []
        for c in tier:
            entries, unit = sec.raw_entries(facts, c)
            if entries and unit == "USD":
                ranked.append((max(e["end"] for e in entries), c, entries))
        ranked.sort(key=lambda x: x[0], reverse=True)
        order += ranked
    if not order:
        return [], None
    seen, merged = set(), []
    for _, c, entries in order:
        add = [dict(e, concept=c) for e in entries if (e.get("start"), e["end"]) not in seen]
        seen.update((e.get("start"), e["end"]) for e in entries)
        merged += add
    merged = snap_ytd_starts(merged)
    syn = {"facts": {"us-gaap": {"_merged": {"units": {"USD": merged}}}}}
    qs, _ = sec.quarters(syn, "_merged")
    sec.WARNINGS.clear()
    return qs, order[0][1]


def snap_ytd_starts(entries):
    """Repair a 1-3 day start-date tagging slip on year-to-date / fiscal-year entries (e.g. IBM's
    2010-11 10-Ks tag the fiscal year from Dec 31 while the 9M YTD starts Jan 1), so that the Q4
    (FY minus 9M) derivation in sec.quarters, which needs an exact start match, can run.
    An entry longer than a quarter (start S, end E) is snapped to start S' only when
    - no entry with start S ends 75-105 days before E (the derivation would already work),
    - an entry with start S' (1-3 days from S) does end 75-105 days before E, and
    - no entry already covers (S', E).
    The snapped entry keeps its value and records the original start in 'start_snapped_from'."""
    keys = {(e.get("start"), e["end"]) for e in entries}
    starts = {}
    for e in entries:
        if e.get("start"):
            starts.setdefault(e["start"], []).append(_d(e["end"]))

    def has_ytd_partner(s, E):
        return any(75 <= (E - pe).days <= 105 for pe in starts.get(s, []))

    out = []
    for e in entries:
        s = e.get("start")
        if not s:
            out.append(e)
            continue
        S, E = _d(s), _d(e["end"])
        if (E - S).days <= 105 or has_ytd_partner(s, E):
            out.append(e)
            continue
        snapped = None
        for off in (1, -1, 2, -2, 3, -3):
            s2 = (S + dt.timedelta(days=off)).isoformat()
            if (s2, e["end"]) not in keys and has_ytd_partner(s2, E):
                snapped = s2
                break
        if snapped:
            keys.add((snapped, e["end"]))
            out.append(dict(e, start=snapped, start_snapped_from=s))
        else:
            out.append(e)
    return out


def _consecutive(qs):
    return all(75 <= (_d(b["end"]) - _d(a["end"])).days <= 105 for a, b in zip(qs, qs[1:]))


def ttm_pair(qs):
    """(latest TTM, prior TTM ending about a year earlier); each None if not available."""
    if len(qs) < 4 or not _consecutive(qs[-4:]):
        return None, None
    cur = {"val": math.fsum(q["val"] for q in qs[-4:]), "end": qs[-1]["end"],
           "quarters": [q["end"] for q in qs[-4:]]}
    E = _d(qs[-1]["end"])
    idx = [i for i, q in enumerate(qs) if 353 <= (E - _d(q["end"])).days <= 377]
    prior = None
    if idx:
        i = idx[-1]
        win = qs[i - 3:i + 1] if i >= 3 else []
        if len(win) == 4 and _consecutive(win) and _consecutive([win[-1], qs[-4]]):
            prior = {"val": math.fsum(q["val"] for q in win), "end": win[-1]["end"],
                     "quarters": [q["end"] for q in win]}
    return cur, prior


def diluted_shares_at(facts, end):
    """Weighted diluted shares for the quarter ending on end: the quarterly value, else the
    fiscal-year value ending on that date (Q4). The diluted concept is tried first, then the
    basic-and-diluted one that loss-making companies use. Returns (value, filed, how) or Nones."""
    for concept in (SHARES, SHARES_BASIC_AND_DILUTED):
        r = _shares_from(facts, end, concept)
        if r[0] is not None:
            return r
    return None, None, None


def _shares_from(facts, end, concept):
    entries, _ = sec.raw_entries(facts, concept)
    if not entries:
        return None, None, None
    best = sec._dedupe([e for e in entries if e.get("start")], concept=concept)
    sec.WARNINGS.clear()
    E = _d(end)
    cands = [v for (s, e), v in best.items() if e == end]
    q = [v for v in cands if 75 <= (E - _d(v["start"])).days <= 105]
    if q:
        v = max(q, key=lambda x: x["filed"])
        return float(v["val"]), v["filed"], f"quarterly {concept}"
    fy = [v for v in cands if 350 <= (E - _d(v["start"])).days <= 372]
    if fy:
        v = max(fy, key=lambda x: x["filed"])
        return float(v["val"]), v["filed"], f"fiscal-year {concept} (Q4 has no separate count)"
    return None, None, None


def implied_shares_at(facts, end, ni_concept):
    """Fallback when no undimensioned diluted share count is tagged (e.g. multi-class issuers):
    net income / diluted EPS for the quarter ending on end, else for the fiscal year ending on end."""
    eps, _ = sec.raw_entries(facts, EPS_DILUTED)
    ni, _ = sec.raw_entries(facts, ni_concept) if ni_concept else (None, None)
    if not eps or not ni:
        return None, None, None
    be = sec._dedupe([e for e in eps if e.get("start")], concept=EPS_DILUTED)
    bn = sec._dedupe([e for e in ni if e.get("start")], concept=ni_concept)
    sec.WARNINGS.clear()
    E = _d(end)
    for lo, hi, label in ((75, 105, "quarter"), (350, 372, "fiscal year")):
        ks = [k for k in be if k[1] == end and lo <= (E - _d(k[0])).days <= hi and k in bn]
        for k in ks:
            e, n = be[k]["val"], bn[k]["val"]
            if abs(e) >= 0.05 and n != 0 and (e > 0) == (n > 0):
                filed = max(be[k]["filed"], bn[k]["filed"])
                return n / e, filed, f"implied: {label} net income / diluted EPS (no share count tagged)"
    return None, None, None


def fundamentals(facts):
    """Point-in-time snapshot from facts already filtered by filed date."""
    rev_q, rev_c = merged_quarters(facts, REVENUE_TIERS)
    ni_q, ni_c = merged_quarters(facts, NET_INCOME_TIERS)
    rev, rev_prior = ttm_pair(rev_q)
    ni, _ = ttm_pair(ni_q)
    out = {"revenue_ttm": rev, "revenue_ttm_prior": rev_prior, "revenue_concept": rev_c,
           "net_income_ttm": ni, "net_income_concept": ni_c, "shares": None}
    if ni:
        sh, filed, how = diluted_shares_at(facts, ni["end"])
        if sh is None:
            sh, filed, how = implied_shares_at(facts, ni["end"], ni_c)
        if sh is not None and sh > 0:
            out["shares"] = {"val": sh, "filed": filed, "how": how}
    return out


class Company:
    def __init__(self, ticker, ciks, sector, facts_dir, prices_dir):
        self.ticker, self.ciks, self.sector = ticker, ciks, sector
        self.mini = load_facts(ciks, facts_dir)
        self.filed = filed_dates(self.mini) if self.mini else []
        p = os.path.join(prices_dir, f"{ticker}_daily.csv")
        self.series = read_series(p) if os.path.exists(p) else []
        self.close = dict(self.series)
        self.dates = [d for d, _ in self.series]
        self.pos = {d: i for i, d in enumerate(self.dates)}
        self.splits = read_splits(os.path.join(prices_dir, f"{ticker}_splits.json"))
        self._cache = {}

    def snapshot(self, date):
        """Fundamentals as filed strictly before date, cached by the latest filing date < date.
        A filing dated D can be accepted after D's 16:00 close, and calls are entered at D's
        close, so only filings dated D-1 or earlier are visible on D."""
        if not self.mini:
            return None, None
        lo, hi = 0, len(self.filed)
        while lo < hi:
            mid = (lo + hi) // 2
            if self.filed[mid] < date:
                lo = mid + 1
            else:
                hi = mid
        if lo == 0:
            return None, None
        key = self.filed[lo - 1]
        if key not in self._cache:
            self._cache[key] = fundamentals(facts_asof(self.mini, key))
        return self._cache[key], key


# ---------- one rebalance ----------

def build_name(co, date, max_stale_days, rsi_lookback):
    """A name dict for factor_rank.run(), or (None, reason) when there is no price on date."""
    if date not in co.close:
        return None, "no close on date"
    i = co.pos[date]
    closes = [c for _, c in co.series[max(0, i + 1 - rsi_lookback):i + 1]]
    price = co.close[date]
    flags = []
    rsi = None
    if len(closes) >= fr.RSI_PERIOD + 1:
        rsi = fr.wilder_rsi(closes)
        if rsi is None:
            flags.append("RSI undefined (no price change)")
        if len(closes) < 100:
            flags.append(f"only {len(closes)} closes for RSI")
    else:
        flags.append(f"only {len(closes)} closes: RSI missing")
    snap, last_filed = co.snapshot(date)
    ep = g = eps = None
    info = {"last_filed": last_filed}
    D = _d(date)
    if snap:
        ni, sh = snap["net_income_ttm"], snap["shares"]
        if ni and (D - _d(ni["end"])).days > max_stale_days:
            flags.append(f"net income TTM ends {ni['end']}, older than {max_stale_days} days: value missing")
            ni = None
        if ni and sh:
            sf = split_factor_after(co.splits, sh["filed"])
            eps = ni["val"] / (sh["val"] * sf)
            ep = eps / price
            info.update({"ni_ttm_end": ni["end"], "shares_how": sh["how"], "split_factor": sf})
            if sf != 1:
                flags.append(f"shares x{sf:g} for splits after {sh['filed']}")
            if "fiscal-year" in sh["how"]:
                flags.append("Q4: fiscal-year diluted share count used")
            elif sh["how"].startswith("implied"):
                flags.append(sh["how"])
        elif ni:
            flags.append("no diluted share count for the latest quarter: value missing")
        rv, rp = snap["revenue_ttm"], snap["revenue_ttm_prior"]
        if rv and (D - _d(rv["end"])).days > max_stale_days:
            flags.append(f"revenue TTM ends {rv['end']}, older than {max_stale_days} days: growth missing")
            rv = None
        if rv and rp:
            if rp["val"] > 0:
                g = rv["val"] / rp["val"] - 1
                info["rev_ttm_end"] = rv["end"]
            else:
                flags.append("prior revenue <= 0: growth missing")
        elif rv:
            flags.append("no prior-year TTM revenue: growth missing")
        if ni and rv and ni["end"] != rv["end"]:
            flags.append(f"net income TTM ends {ni['end']}, revenue TTM ends {rv['end']}")
    else:
        flags.append("no XBRL facts filed by this date")
    if ep is None:
        flags.append("value factor missing")
    if g is None:
        flags.append("growth factor missing")
    nm = {"ticker": co.ticker, "sector": co.sector, "price": price, "price_date": date, "eps_ttm": eps,
          "raw": {"value": ep, "growth": g, "rsi": rsi}, "flags": flags, "info": info}
    return nm, None


def fwd_excess(co, spy, date, fdate):
    if date not in co.close or fdate not in co.close:
        return None
    return (co.close[fdate] / co.close[date] - 1) - (spy[fdate] / spy[date] - 1)


def rebalance(companies, spy, cal, i, args, weights):
    date, fdate = cal[i], cal[i + args.horizon]
    pdate = cal[i - args.momentum_days] if i >= args.momentum_days else None
    names, missing = [], {}
    for co in companies:
        nm, why = build_name(co, date, args.max_stale_days, args.rsi_lookback)
        if nm is None:
            missing[co.ticker] = why
            continue
        names.append(nm)
    calls = {m: [] for m in METHODS}
    # factor-rank
    eligible = [nm for nm in names if sum(v is not None for v in nm["raw"].values()) >= args.min_factors]
    for nm in names:
        if nm not in eligible:
            missing.setdefault(nm["ticker"], f"fewer than {args.min_factors} factors")
    fr_note = None
    if len(eligible) >= args.min_names:
        res = fr.run(eligible, weights, args.winsor, False, args.rsi_mode)
        n_ranked = len(res["ranks"])
        if n_ranked >= args.min_names:
            for nm in eligible:
                t = nm["ticker"]
                if t not in res["ranks"]:
                    continue
                co = next(c for c in companies if c.ticker == t)
                calls["factor-rank"].append({
                    "ticker": t, "reading": res["buckets"][t], "rank": res["ranks"][t], "n": n_ranked,
                    "composite": round(res["composite"][t][0], 6),
                    "raw": {k: (None if v is None else round(v, 6)) for k, v in nm["raw"].items()},
                    "excess": _r(fwd_excess(co, spy, date, fdate))})
            calls["factor-rank"].sort(key=lambda c: c["rank"])
        else:
            fr_note = f"only {n_ranked} names ranked (< {args.min_names}): no factor-rank calls"
    else:
        fr_note = f"only {len(eligible)} names eligible (< {args.min_names}): no factor-rank calls"
    # baselines
    for nm in names:
        co = next(c for c in companies if c.ticker == nm["ticker"])
        ex = _r(fwd_excess(co, spy, date, fdate))
        calls["baseline-bullish"].append({"ticker": co.ticker, "reading": "bullish", "excess": ex})
        # As in live baselines.py: no reading unless the ticker has every one of the last
        # momentum_days + 1 SPY sessions, and the excess is rounded to 10 decimals so that
        # exactly +/-band is neutral despite float noise.
        if pdate and all(cal[j] in co.close for j in range(i - args.momentum_days, i + 1)):
            past = (co.close[date] / co.close[pdate] - 1) - (spy[date] / spy[pdate] - 1)
            pr = round(past, 10)
            reading = "bullish" if pr > args.momentum_band else ("bearish" if pr < -args.momentum_band else "neutral")
            calls["baseline-momentum"].append({"ticker": co.ticker, "reading": reading,
                                               "past_excess": round(past, 6), "excess": ex})
    nm_by = {nm["ticker"]: nm for nm in names}
    cov = {"universe": len(companies), "with_price": len(names),
           "no_price": sorted(t for t, w in missing.items() if w == "no close on date"),
           "missing_value": sorted(t for t, nm in nm_by.items() if nm["raw"]["value"] is None),
           "missing_growth": sorted(t for t, nm in nm_by.items() if nm["raw"]["growth"] is None),
           "missing_rsi": sorted(t for t, nm in nm_by.items() if nm["raw"]["rsi"] is None),
           "no_forward_close": sorted(c["ticker"] for c in calls["baseline-bullish"] if c["excess"] is None)}
    cov["names_with_missing_data"] = len(set(cov["no_price"]) | set(cov["missing_value"]) |
                                         set(cov["missing_growth"]) | set(cov["missing_rsi"]))
    return {"date": date, "forward_date": fdate, "spy_return": _r(spy[fdate] / spy[date] - 1),
            "coverage": cov, "factor_rank_note": fr_note, "calls": calls,
            "flags": {t: nm["flags"] for t, nm in nm_by.items() if nm["flags"]}}


def _r(x, nd=6):
    return None if x is None else round(x, nd)


# ---------- statistics ----------

def mean(xs):
    return math.fsum(xs) / len(xs) if xs else None


def sd(xs):
    if len(xs) < 2:
        return None
    m = mean(xs)
    return math.sqrt(math.fsum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def summarise(rows, method):
    hits = scored = neutral = unsettled = 0
    bull, bear, spreads = [], [], []
    for row in rows:
        b, s = [], []
        for c in row["calls"][method]:
            if c["reading"] == "neutral":
                neutral += 1
                continue
            if c["excess"] is None:
                unsettled += 1
                continue
            scored += 1
            if (c["reading"] == "bullish" and c["excess"] > 0) or (c["reading"] == "bearish" and c["excess"] < 0):
                hits += 1
            (b if c["reading"] == "bullish" else s).append(c["excess"])
        bull += b
        bear += s
        if b and s:
            spreads.append(mean(b) - mean(s))
    m, s = mean(spreads), sd(spreads)
    t = (m / (s / math.sqrt(len(spreads)))) if (s and len(spreads) >= 2) else None
    return {"method": method, "rebalances_with_calls": sum(1 for r in rows if r["calls"][method]),
            "hits": hits, "scored": scored, "neutral": neutral, "unsettled": unsettled,
            "n_bullish": len(bull), "n_bearish": len(bear),
            "mean_excess_bullish": _r(mean(bull)), "mean_excess_bearish": _r(mean(bear)),
            "spread_dates": len(spreads), "mean_spread": _r(m), "sd_spread": _r(s), "t_stat": _r(t, 3)}


def by_year(rows, method):
    years = sorted({r["date"][:4] for r in rows})
    return [dict(summarise([r for r in rows if r["date"][:4] == y], method), year=y) for y in years]


# ---------- main run ----------

def parse_universe(path):
    with open(path, encoding="utf-8-sig") as f:
        u = json.load(f)
    if not isinstance(u, list) or not u:
        raise InputError("universe must be a non-empty JSON list")
    out, seen = [], set()
    for i, x in enumerate(u):
        t = str(x.get("ticker", "")).strip().upper()
        if not t or t in seen:
            raise InputError(f"universe row {i}: missing or duplicate ticker")
        seen.add(t)
        ciks = x.get("cik")
        ciks = ciks if isinstance(ciks, list) else [ciks]
        if not ciks or not all(isinstance(c, int) and not isinstance(c, bool) for c in ciks):
            raise InputError(f"{t}: cik must be an integer or a list of integers")
        out.append((t, ciks, x.get("sector")))
    return out


def backtest(args):
    weights = fr.parse_weights(args.weights)
    uni = parse_universe(args.universe)
    spy_rows = read_series(args.spy_csv or os.path.join(args.prices_dir, "SPY_daily.csv"))
    spy = dict(spy_rows)
    cal = [d for d, _ in spy_rows]
    companies = [Company(t, c, s, args.facts_dir, args.prices_dir) for t, c, s in uni]
    warnings = []
    for co in companies:
        if not co.mini:
            warnings.append(f"{co.ticker}: no companyfacts file for CIK {co.ciks}")
        if not co.series:
            warnings.append(f"{co.ticker}: no price CSV")
    i0 = next((i for i, d in enumerate(cal) if d >= args.start), None)
    if i0 is None:
        raise InputError("no SPY date on or after --start")
    end = args.end or cal[-1]
    idx = []
    i = i0
    while i + args.horizon < len(cal) and cal[i + args.horizon] <= end:
        idx.append(i)
        i += args.interval
    if not idx:
        raise InputError("no rebalance date with a settled forward window")
    rows = [rebalance(companies, spy, cal, i, args, weights) for i in idx]
    summary = [summarise(rows, m) for m in METHODS]
    years = {m: by_year(rows, m) for m in METHODS}
    names_seen = {}
    for r in rows:
        for c in r["calls"]["baseline-bullish"]:
            names_seen.setdefault(c["ticker"], [r["date"], r["date"]])[1] = r["date"]
    fr_dates = [r["date"] for r in rows if r["calls"]["factor-rank"]]
    if args.interval < args.horizon:
        warnings.append("interval < horizon: holding windows overlap, so the t-stat overstates significance")
    warnings.append("Universe chosen with today's knowledge (survivorship bias); no costs; closes are not "
                    "dividend-adjusted; GAAP net income includes one-off items.")
    return {
        "module": "factor-backtest",
        "label": "Backtest",
        "settings": {"universe": [t for t, _, _ in uni], "start": cal[idx[0]], "last_rebalance": cal[idx[-1]],
                     "last_forward_date": cal[idx[-1] + args.horizon], "interval": args.interval,
                     "horizon": args.horizon, "weights": weights, "rsi_mode": args.rsi_mode,
                     "winsor": args.winsor, "growth_metric": "revenue", "min_names": args.min_names,
                     "min_factors": args.min_factors, "max_stale_days": args.max_stale_days,
                     "rsi_lookback": args.rsi_lookback, "momentum_days": args.momentum_days,
                     "momentum_band": args.momentum_band, "point_in_time": "XBRL facts with filed <= rebalance date",
                     "calendar": "SPY CSV rows"},
        "n_rebalances": len(rows),
        "factor_rank_dates": {"n": len(fr_dates), "first": fr_dates[0] if fr_dates else None,
                              "last": fr_dates[-1] if fr_dates else None},
        "name_coverage": {t: {"first": v[0], "last": v[1]} for t, v in sorted(names_seen.items())},
        "summary": summary,
        "by_year": years,
        "rebalances": rows,
        "warnings": warnings,
    }


# ---------- markdown ----------

def pct(x, nd=2):
    return "n/a" if x is None else f"{x * 100:+.{nd}f}%"


def f3(x):
    return "n/a" if x is None else f"{x:.2f}"


def to_markdown(res):
    s = res["settings"]
    L = [f"Backtest. Universe: {', '.join(s['universe'])}. Rebalances: {res['n_rebalances']} "
         f"({s['start']} to {s['last_rebalance']}, last forward close {s['last_forward_date']}), every "
         f"{s['interval']} trading days, horizon {s['horizon']} trading days vs SPY. factor-rank: weights "
         f"value {s['weights']['value']:g} / growth {s['weights']['growth']:g} / rsi {s['weights']['rsi']:g}, "
         f"RSI {s['rsi_mode']}, winsor {s['winsor']}, min names {s['min_names']}, min factors {s['min_factors']}; "
         f"factor-rank made calls on {res['factor_rank_dates']['n']} dates"
         + (f" ({res['factor_rank_dates']['first']} to {res['factor_rank_dates']['last']})." if res['factor_rank_dates']['n'] else "."), ""]
    L += ["| Method | Dates with calls | Hits / scored | Neutral | Bullish n | Mean excess bullish | Bearish n | "
          "Mean excess bearish | Spread dates | Mean spread | t-stat |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for m in res["summary"]:
        L.append(f"| {m['method']} | {m['rebalances_with_calls']} | {m['hits']} / {m['scored']} | {m['neutral']} | "
                 f"{m['n_bullish']} | {pct(m['mean_excess_bullish'])} | {m['n_bearish']} | {pct(m['mean_excess_bearish'])} | "
                 f"{m['spread_dates']} | {pct(m['mean_spread'])} | {f3(m['t_stat'])} |")
    for meth in ("factor-rank", "baseline-momentum"):
        L += ["", f"By year, {meth}:", "",
              "| Year | Dates with calls | Hits / scored | Mean excess bullish | Mean excess bearish | Spread dates | Mean spread | t-stat |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for y in res["by_year"][meth]:
            L.append(f"| {y['year']} | {y['rebalances_with_calls']} | {y['hits']} / {y['scored']} | "
                     f"{pct(y['mean_excess_bullish'])} | {pct(y['mean_excess_bearish'])} | {y['spread_dates']} | "
                     f"{pct(y['mean_spread'])} | {f3(y['t_stat'])} |")
    L += ["", "Per rebalance (factor-rank bullish / bearish; spread = mean bullish excess - mean bearish excess; "
          "missing = names without a price, value, growth or RSI on the date):", "",
          "| Date | Ranked | Missing | FR bullish | FR bearish | FR spread | Mom. bull / bear | Mom. spread | SPY 20d |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in res["rebalances"]:
        fc = r["calls"]["factor-rank"]
        bu = [c for c in fc if c["reading"] == "bullish"]
        be = [c for c in fc if c["reading"] == "bearish"]
        sp = _spread(bu, be)
        mc = r["calls"]["baseline-momentum"]
        mb = [c for c in mc if c["reading"] == "bullish"]
        ms = [c for c in mc if c["reading"] == "bearish"]
        L.append(f"| {r['date']} | {len(fc) or '-'} | {r['coverage']['names_with_missing_data']} | "
                 f"{' '.join(c['ticker'] for c in bu) or '-'} | {' '.join(c['ticker'] for c in be) or '-'} | "
                 f"{pct(sp)} | {len(mb)} / {len(ms)} | {pct(_spread(mb, ms))} | {pct(r['spy_return'])} |")
    L += ["", "Warnings:", ""] + [f"- {w}" for w in res["warnings"]]
    return "\n".join(L) + "\n"


def _spread(b, s):
    b = [c["excess"] for c in b if c["excess"] is not None]
    s = [c["excess"] for c in s if c["excess"] is not None]
    return (mean(b) - mean(s)) if b and s else None


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--universe", required=True)
    p.add_argument("--facts-dir", required=True)
    p.add_argument("--prices-dir", required=True)
    p.add_argument("--spy-csv", default=None)
    p.add_argument("--start", required=True, help="YYYY-MM-DD; first rebalance = first SPY date on or after it")
    p.add_argument("--end", default=None, help="last forward date allowed (default: SPY's last row)")
    p.add_argument("--interval", type=int, default=20)
    p.add_argument("--horizon", type=int, default=20)
    p.add_argument("--weights", default=None)
    p.add_argument("--rsi-mode", choices=["reversion", "momentum"], default="reversion")
    p.add_argument("--winsor", choices=["mad", "pct", "none"], default="mad")
    p.add_argument("--min-names", type=int, default=6)
    p.add_argument("--min-factors", type=int, default=1, choices=[1, 2, 3])
    p.add_argument("--max-stale-days", type=int, default=200)
    p.add_argument("--rsi-lookback", type=int, default=504)
    p.add_argument("--momentum-days", type=int, default=20)
    p.add_argument("--momentum-band", type=float, default=0.05)
    p.add_argument("--out-json", default=None)
    p.add_argument("--out-md", default=None)
    p.add_argument("--quiet", action="store_true", help="print only the summary to stdout")
    a = p.parse_args(argv)
    try:
        dt.date.fromisoformat(a.start)
        if a.interval <= 0 or a.horizon <= 0 or a.min_names < 3:
            raise InputError("--interval and --horizon must be positive; --min-names >= 3")
        res = backtest(a)
        text = json.dumps(res, ensure_ascii=False, indent=2, allow_nan=False)
    except (ValueError, OSError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps({"summary": res["summary"], "n_rebalances": res["n_rebalances"]}, indent=2) if a.quiet else text)
    if a.out_json:
        with open(a.out_json, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
    if a.out_md:
        with open(a.out_md, "w", encoding="utf-8", newline="\n") as f:
            f.write(to_markdown(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
