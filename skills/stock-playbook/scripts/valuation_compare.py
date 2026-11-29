#!/usr/bin/env python3
"""Compare two stocks on five valuation metrics at the same price date (play 4, valuation-compare).

Usage:
    # 0. Save split events (Yahoo chart endpoint, Market data) so history shares can be restated:
    python valuation_compare.py splits MU AMD --range 5y --out-dir data
    # 1. Build each ticker's input JSON from SEC XBRL (sec.py) and a prices.py CSV:
    python valuation_compare.py build --ticker MU --cik 723125 --cache-dir data --splits data/MU_splits.json \
        --prices data/MU_daily.csv --price-date 2026-11-27 --history-quarters 12 --out data/MU_input.json
    python valuation_compare.py build --ticker AMD --cik 2488 --cache-dir data \
        --prices data/AMD_daily.csv --price-date 2026-11-27 \
        --da-concepts OtherDepreciationAndAmortization,AmortizationOfIntangibleAssets --out data/AMD_input.json
    # 2. Check / patch the JSONs against the filings, then compare:
    python valuation_compare.py compare data/MU_input.json data/AMD_input.json \
        --out-md data/result.md --out-json data/result.json [--chart data/chart.png]

`build` never fills a gap: a field it cannot derive is null and listed in "todo".
`compare` refuses to run if the two price dates differ (exit code 2) unless
--allow-date-mismatch is given, in which case the mismatch is flagged.

Input schema (one JSON per ticker; every figure is an object with at least "value"):
    {
      "ticker": "MU", "name": "Micron Technology",
      "price":  {"value": 646.95, "date": "2026-11-27", "source": "S3"},
      "shares": {"value": 1131423212, "as_of": "2026-10-02", "basis": "basic outstanding, cover page", "source": "S1"},
      "cash":   {"value": 38364000000, "as_of": "2026-09-03", "source": "S1"},
      "short_term_investments": {"value": 5070000000, "as_of": "2026-09-03", "source": "S1"},
      "debt":   {"value": 5179000000, "as_of": "2026-09-03", "source": "S1", "note": "current + long-term, incl. finance leases"},
      "equity": {"value": 138378000000, "as_of": "2026-09-03", "source": "S1"},
      "long_term_investments": {"value": 30019000000, "as_of": "2026-09-03", "source": "S1"},   # optional, sensitivity only
      "goodwill_and_intangibles": {"value": 1.6e9, "as_of": "2026-09-03", "source": "S1"},     # optional: tangible P/B line
      "ttm": {                                  # each: value, period_end, optional period_start, basis (GAAP / non-GAAP), how, source
        "eps_diluted": {"value": 74.33, "period_start": "2025-08-29", "period_end": "2026-09-03", "basis": "GAAP"},
        "net_income": {...}, "revenue": {...}, "operating_income": {...}, "d_and_a": {...},
        "operating_cash_flow": {...}, "capex": {...},          # capex as a positive payment
        "ebitda": {...}                                         # optional; overrides operating income + D&A
      },
      "prior_ttm": {"revenue": {...}, "operating_income": {...}},           # optional, for growth context
      "forward": {"eps": {"value": 9.1, "period": "FY2027", "period_end": "2027-09-02", "source": "S9", "label": "Third-party"},
                  "eps_growth_pct": {"value": 25.0, "source": "S9", "label": "Third-party"}},   # optional; growth in %, not a fraction
      "splits": [{"date": "2024-06-10", "ratio": 10}],                       # from the `splits` subcommand; [] = checked, none
      "history": [{"date": "2025-08-28", "price": 120.1, "price_date": "2025-08-28",   # price: split-adjusted close
                   "shares": 1.12e9, "shares_as_of": "2025-10-01",          # shares as filed; restated for later splits
                                                                             # ("shares_split_adjusted": true skips that)
                   "cash_sti": 1.0e10, "debt": 1.4e10, "equity": 5.4e10, "net_income": 8.5e9,
                   "revenue": 3.7e10, "operating_income": 9.8e9, "d_and_a": 8.4e9,
                   "operating_cash_flow": 1.75e10, "capex": 1.59e10}],          # optional, plain numbers
      "notes": ["free text carried to the output"]
    }

Formulas (all labelled Calculation):
    market cap   = price x shares
    EV           = market cap + debt - cash - short-term investments
    P/E          = price / TTM GAAP diluted EPS                (n/m if EPS <= 0)
    EV/EBITDA    = EV / (TTM operating income + TTM D&A)       (n/m if EBITDA <= 0)
    EV/Sales     = EV / TTM revenue
    P/FCF        = market cap / (TTM operating cash flow - TTM capex)   (n/m if FCF <= 0)
    fifth metric = forward P/E (price / forward EPS) or PEG (P/E / EPS growth %) only if BOTH
                   tickers carry a sourced estimate; otherwise P/B = market cap / book equity.
    Lower multiple = "looks cheaper on this metric"; gap = higher / lower - 1; a gap under 0.5%
    is reported as "about equal".
    History (optional): each history row is valued the same way at its quarter-end price, with
    P/E = market cap / TTM net income (the history basis); history shares are restated for
    splits after their shares_as_of date (prices are split-adjusted); the current value is
    recomputed on that same basis, and its percentile = share of valid history values <= current.

Flags: price-date mismatch, fiscal period ends that differ (between tickers and inside one
ticker), balance-sheet date vs TTM end, stale share count, GAAP/non-GAAP mix or unknown basis,
EBITDA given directly on one side only, negative earnings/EBITDA/FCF/equity, TTM windows that
are not ~52 weeks, splits inside the TTM window or after the share-count date, history share
jumps no split explains, EPS x shares inconsistent with net income (per-share basis check),
estimates used and their periods, growth given as a fraction, figures without a source id,
short-term investments missing. Non-finite numbers (NaN, Infinity) are rejected.

Outputs: JSON on stdout (and --out-json), optional Markdown tables (--out-md), optional bar
chart (--chart, only if matplotlib imports). Standard library only; deterministic.
"""
import argparse
import csv
import datetime as dt
import json
import math
import os
import statistics
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))

TTM_KEYS = ["eps_diluted", "net_income", "revenue", "operating_income", "d_and_a", "operating_cash_flow", "capex"]
METRIC_LABELS = {
    "pe": "P/E (TTM, GAAP diluted)",
    "ev_ebitda": "EV/EBITDA (TTM)",
    "ev_sales": "EV/Sales (TTM)",
    "p_fcf": "P/FCF (TTM)",
    "pb": "P/B",
    "forward_pe": "Forward P/E",
    "peg": "PEG",
}
FORMULAS = {
    "pe": "price / TTM diluted EPS",
    "ev_ebitda": "EV / (TTM operating income + TTM D&A)",
    "ev_sales": "EV / TTM revenue",
    "p_fcf": "market cap / (TTM operating cash flow - TTM capex)",
    "pb": "market cap / book equity",
    "forward_pe": "price / forward EPS",
    "peg": "P/E / forward EPS growth (%)",
}


class InputError(Exception):
    pass


# ----------------------------------------------------------------------------- helpers

def _date(s, what):
    try:
        return dt.date.fromisoformat(str(s))
    except (TypeError, ValueError):
        raise InputError(f"{what}: '{s}' is not an ISO date (YYYY-MM-DD)")


def _iso(s, what):
    return _date(s, what).isoformat()


def _num(x, what, positive=False, allow_none=False):
    if x is None:
        if allow_none:
            return None
        raise InputError(f"{what}: missing")
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise InputError(f"{what}: '{x}' is not a number")
    if not math.isfinite(x):
        raise InputError(f"{what}: {x} is not a finite number")
    if positive and x <= 0:
        raise InputError(f"{what}: must be > 0, got {x}")
    return float(x)


def _field(d, key, what, required=True, positive=False):
    """Return (value, obj) for a {"value": ...} object, or (None, None) when optional and absent."""
    obj = d.get(key)
    if obj is None or (isinstance(obj, dict) and obj.get("value") is None):
        if required:
            raise InputError(f"{what}.{key}: missing (required)")
        return None, None
    if not isinstance(obj, dict):
        raise InputError(f"{what}.{key}: expected an object with 'value'")
    obj = dict(obj)
    if obj.get("as_of"):
        obj["as_of"] = _iso(obj["as_of"], f"{what}.{key}.as_of")
    return _num(obj["value"], f"{what}.{key}.value", positive=positive), obj


def _ratio(num, den):
    if num is None or den is None:
        return None
    if den == 0:
        return None
    return num / den


def _r(x, n=4):
    return None if x is None else round(x, n)


# ----------------------------------------------------------------------------- core

def load_ticker(d):
    """Validate one ticker's input and return a normalised dict."""
    if not isinstance(d, dict):
        raise InputError("input must be a JSON object")
    t = d.get("ticker")
    if not t or not isinstance(t, str):
        raise InputError("ticker: missing")
    w = t
    price, pobj = _field(d, "price", w, positive=True)
    pdate = _date(pobj.get("date"), f"{w}.price.date")
    shares, sobj = _field(d, "shares", w, positive=True)
    cash, cobj = _field(d, "cash", w)
    sti, stobj = _field(d, "short_term_investments", w, required=False)
    debt, dobj = _field(d, "debt", w)
    equity, eobj = _field(d, "equity", w, required=False)
    lti, ltobj = _field(d, "long_term_investments", w, required=False)
    gwi, gwobj = _field(d, "goodwill_and_intangibles", w, required=False)
    for v, k in ((cash, "cash"), (debt, "debt"), (sti, "short_term_investments"), (lti, "long_term_investments"),
                 (gwi, "goodwill_and_intangibles")):
        if v is not None and v < 0:
            raise InputError(f"{w}.{k}: must be >= 0, got {v}")
    ttm_in = d.get("ttm") or {}
    if not isinstance(ttm_in, dict):
        raise InputError(f"{w}.ttm: expected an object")
    ttm = {}
    for k in TTM_KEYS + ["ebitda"]:
        v, obj = _field(ttm_in, k, f"{w}.ttm", required=(k == "revenue"))
        if v is None:
            continue
        if not obj.get("period_end"):
            raise InputError(f"{w}.ttm.{k}.period_end: missing (every TTM figure needs its period end)")
        obj["period_end"] = _iso(obj["period_end"], f"{w}.ttm.{k}.period_end")
        if obj.get("period_start"):
            obj["period_start"] = _iso(obj["period_start"], f"{w}.ttm.{k}.period_start")
        if k == "revenue" and v <= 0:
            raise InputError(f"{w}.ttm.revenue: must be > 0")
        if k == "capex" and v < 0:
            raise InputError(f"{w}.ttm.capex: give capex as a positive payment, got {v}")
        ttm[k] = {"value": v, **{kk: vv for kk, vv in obj.items() if kk != "value"}}
    prior = {}
    for k, obj in (d.get("prior_ttm") or {}).items():
        if isinstance(obj, dict) and obj.get("value") is not None:
            prior[k] = {"value": _num(obj["value"], f"{w}.prior_ttm.{k}"), **{kk: vv for kk, vv in obj.items() if kk != "value"}}
    fwd = {}
    for k, obj in (d.get("forward") or {}).items():
        if isinstance(obj, dict) and obj.get("value") is not None:
            if not obj.get("source"):
                raise InputError(f"{w}.forward.{k}.source: an estimate without a source is not allowed")
            fwd[k] = {"value": _num(obj["value"], f"{w}.forward.{k}"), **{kk: vv for kk, vv in obj.items() if kk != "value"}}
            if fwd[k].get("period_end"):
                fwd[k]["period_end"] = _iso(fwd[k]["period_end"], f"{w}.forward.{k}.period_end")
    splits = []
    for i, s in enumerate(d.get("splits") or []):
        if not isinstance(s, dict):
            raise InputError(f"{w}.splits[{i}]: expected an object with date and ratio")
        splits.append({"date": _iso(s.get("date"), f"{w}.splits[{i}].date"),
                       "ratio": _num(s.get("ratio"), f"{w}.splits[{i}].ratio", positive=True),
                       **({"source": s["source"]} if s.get("source") else {})})
    splits.sort(key=lambda s: s["date"])
    hist, seen = [], set()
    for i, h in enumerate(d.get("history") or []):
        if not isinstance(h, dict):
            raise InputError(f"{w}.history[{i}]: expected an object")
        row = {"date": _iso(h.get("date"), f"{w}.history[{i}].date")}
        if row["date"] in seen:
            raise InputError(f"{w}.history[{i}].date: {row['date']} appears more than once")
        seen.add(row["date"])
        for k in ("price", "shares"):
            row[k] = _num(h.get(k), f"{w}.history[{i}].{k}", positive=True, allow_none=True)
        for k in ("cash_sti", "debt", "equity", "net_income", "revenue", "operating_income", "d_and_a",
                  "operating_cash_flow", "capex"):
            row[k] = _num(h.get(k), f"{w}.history[{i}].{k}", allow_none=True)
        row["price_date"] = h.get("price_date")
        # History prices are split-adjusted closes (prices.py); shares are as filed at shares_as_of.
        # Restate shares onto the price basis: multiply by every split after shares_as_of up to the price date.
        row["shares_as_of"] = _iso(h["shares_as_of"], f"{w}.history[{i}].shares_as_of") if h.get("shares_as_of") else None
        row["split_factor"], row["split_ambiguous"] = 1.0, False
        if row["shares"] is not None and not h.get("shares_split_adjusted"):
            ref = row["shares_as_of"] or row["date"]
            for s in splits:
                if ref < s["date"] <= pdate.isoformat():
                    row["split_factor"] *= s["ratio"]
            if not row["shares_as_of"] and any(s["date"] > row["date"] for s in splits):
                row["split_ambiguous"] = True
            row["shares_as_filed"] = row["shares"]
            row["shares"] = row["shares"] * row["split_factor"]
        hist.append(row)
    hist.sort(key=lambda r: r["date"])
    notes = d.get("notes") or []
    if isinstance(notes, str):
        notes = [notes]
    if not isinstance(notes, list):
        raise InputError(f"{w}.notes: expected a list of strings")
    return {
        "ticker": t.upper(), "name": d.get("name") or t.upper(),
        "price": price, "price_obj": pobj, "price_date": pdate.isoformat(),
        "shares": shares, "shares_obj": sobj, "cash": cash, "cash_obj": cobj,
        "sti": sti, "sti_obj": stobj, "debt": debt, "debt_obj": dobj,
        "equity": equity, "equity_obj": eobj, "lti": lti, "lti_obj": ltobj, "gwi": gwi, "gwi_obj": gwobj,
        "ttm": ttm, "prior": prior, "forward": fwd, "splits": splits, "history": hist,
        "notes": [str(n) for n in notes],
    }


def values(t):
    """Market cap, EV and derived TTM aggregates for one ticker (Calculation)."""
    g = lambda k: t["ttm"].get(k, {}).get("value")
    mcap = t["price"] * t["shares"]
    cash_sti = t["cash"] + (t["sti"] or 0.0)
    ev = mcap + t["debt"] - cash_sti
    if "ebitda" in t["ttm"]:
        ebitda, ebitda_how = g("ebitda"), t["ttm"]["ebitda"].get("how", "given directly")
    elif g("operating_income") is not None and g("d_and_a") is not None:
        ebitda, ebitda_how = g("operating_income") + g("d_and_a"), "Calculation: operating income + D&A"
    else:
        ebitda, ebitda_how = None, "missing operating income or D&A"
    fcf = g("operating_cash_flow") - g("capex") if g("operating_cash_flow") is not None and g("capex") is not None else None
    out = {"market_cap": mcap, "cash_and_sti": cash_sti, "debt": t["debt"], "enterprise_value": ev,
           "ebitda_ttm": ebitda, "ebitda_how": ebitda_how, "fcf_ttm": fcf,
           "revenue_ttm": g("revenue"), "eps_diluted_ttm": g("eps_diluted"), "net_income_ttm": g("net_income"),
           "book_equity": t["equity"]}
    if t["lti"] is not None:
        out["enterprise_value_incl_lt_investments"] = ev - t["lti"]
    if t["gwi"] is not None:
        out["goodwill_and_intangibles"] = t["gwi"]
    return out


def metric(key, t, v):
    """Return {value, status, reason, numerator, denominator} for one metric."""
    def res(num, den, what_den, nonpos_reason):
        if num is None or den is None:
            return {"value": None, "status": "n/a", "reason": f"input missing ({what_den})", "numerator": num, "denominator": den}
        if den <= 0:
            return {"value": None, "status": "n/m", "reason": nonpos_reason, "numerator": num, "denominator": den}
        return {"value": num / den, "status": "ok", "reason": None, "numerator": num, "denominator": den}
    if key == "pe":
        return res(t["price"], v["eps_diluted_ttm"], "TTM diluted EPS", "TTM diluted EPS <= 0: P/E not meaningful")
    if key == "ev_ebitda":
        if v["enterprise_value"] <= 0:
            return {"value": None, "status": "n/m", "reason": "EV <= 0 (net cash exceeds market cap + debt)",
                    "numerator": v["enterprise_value"], "denominator": v["ebitda_ttm"]}
        return res(v["enterprise_value"], v["ebitda_ttm"], "EBITDA", "TTM EBITDA <= 0: EV/EBITDA not meaningful")
    if key == "ev_sales":
        if v["enterprise_value"] <= 0:
            return {"value": None, "status": "n/m", "reason": "EV <= 0", "numerator": v["enterprise_value"], "denominator": v["revenue_ttm"]}
        return res(v["enterprise_value"], v["revenue_ttm"], "revenue", "revenue <= 0")
    if key == "p_fcf":
        return res(v["market_cap"], v["fcf_ttm"], "operating cash flow or capex", "TTM FCF <= 0: P/FCF not meaningful")
    if key == "pb":
        return res(v["market_cap"], v["book_equity"], "book equity", "book equity <= 0: P/B not meaningful")
    if key == "forward_pe":
        fe = t["forward"].get("eps", {}).get("value")
        return res(t["price"], fe, "forward EPS", "forward EPS <= 0: forward P/E not meaningful")
    if key == "peg":
        pe = metric("pe", t, v)
        gr = t["forward"].get("eps_growth_pct", {}).get("value")
        if pe["status"] != "ok":
            return {"value": None, "status": pe["status"], "reason": "P/E " + (pe["reason"] or ""), "numerator": None, "denominator": gr}
        return res(pe["value"], gr, "EPS growth estimate", "growth <= 0: PEG not meaningful")
    raise ValueError(key)


def choose_fifth(a, b, requested):
    has = lambda t, k: k in t["forward"]
    both_fe = has(a, "eps") and has(b, "eps")
    both_g = has(a, "eps_growth_pct") and has(b, "eps_growth_pct")
    if requested == "forward_pe":
        if not both_fe:
            raise InputError("--fifth forward_pe needs a sourced forward.eps for both tickers")
        return "forward_pe", "requested; both tickers carry a sourced forward EPS"
    if requested == "peg":
        if not both_g:
            raise InputError("--fifth peg needs a sourced forward.eps_growth_pct for both tickers")
        return "peg", "requested; both tickers carry a sourced EPS growth estimate"
    if requested == "pb":
        return "pb", "requested"
    if both_fe:
        return "forward_pe", "auto: both tickers carry a sourced forward EPS estimate"
    return "pb", "auto: no sourced forward estimate for both tickers, so P/B (book equity is reported) is the fifth metric"


def _days(a, b):
    return abs((_date(a, "date") - _date(b, "date")).days)


def _basis_class(b):
    """Normalise a basis string: 'GAAP', 'non-GAAP', 'other:<text>' or None when not stated."""
    s = str(b or "").strip().lower()
    if not s:
        return None
    if ("non" in s and "gaap" in s) or "adjust" in s or "pro forma" in s or "proforma" in s:
        return "non-GAAP"
    if "gaap" in s:
        return "GAAP"
    return "other:" + s


SOURCED_FIELDS = (("price", "price_obj"), ("shares", "shares_obj"), ("cash", "cash_obj"), ("debt", "debt_obj"),
                  ("equity", "equity_obj"), ("short_term_investments", "sti_obj"))


def check_flags(a, b, allow_mismatch, fifth):
    flags = []
    add = lambda code, msg, ticker=None, severity="warn": flags.append(
        {"code": code, "ticker": ticker, "severity": severity, "message": msg})
    if a["price_date"] != b["price_date"]:
        if not allow_mismatch:
            raise InputError(f"price dates differ: {a['ticker']} {a['price_date']} vs {b['ticker']} {b['price_date']}. "
                             "Use prices from the same close, or pass --allow-date-mismatch to compare anyway (flagged).")
        add("DATE_MISMATCH_ALLOWED", f"price dates differ ({a['ticker']} {a['price_date']}, {b['ticker']} {b['price_date']}); "
            "the comparison mixes two market days", severity="high")
    # fiscal period ends between tickers
    for k in TTM_KEYS + ["ebitda"]:
        ea = a["ttm"].get(k, {}).get("period_end")
        eb = b["ttm"].get(k, {}).get("period_end")
        if ea and eb and ea != eb:
            n = _days(ea, eb)
            add("FISCAL_PERIOD_MISMATCH", f"TTM {k} ends {ea} for {a['ticker']} vs {eb} for {b['ticker']} ({n} days apart)"
                + ("; more than a month apart, the windows cover materially different conditions" if n > 45 else ""),
                severity="high" if n > 45 else "warn")
            break  # one line is enough; per-item detail is in the inputs table
    for t in (a, b):
        ends = sorted({o.get("period_end") for o in t["ttm"].values() if o.get("period_end")})
        if len(ends) > 1:
            add("INTERNAL_PERIOD_MISMATCH", f"TTM figures end on different dates: {', '.join(ends)}", t["ticker"], "high")
        main_end = t["ttm"]["revenue"]["period_end"]
        for k, o in (("cash", t["cash_obj"]), ("debt", t["debt_obj"]), ("equity", t["equity_obj"]),
                     ("short_term_investments", t["sti_obj"])):
            if o and o.get("as_of") and o["as_of"] != main_end:
                add("BALANCE_DATE_MISMATCH", f"{k} is as of {o['as_of']}, TTM revenue ends {main_end}", t["ticker"])
        if t["sti_obj"] is None:
            add("STI_MISSING", "short-term investments not given; treated as 0 in EV", t["ticker"])
        unsourced = [k for k, ok in SOURCED_FIELDS if t[ok] is not None and not t[ok].get("source")]
        unsourced += [f"ttm.{k}" for k, o in t["ttm"].items() if not o.get("source")]
        if unsourced:
            add("SOURCE_MISSING", f"no source id on: {', '.join(unsourced)} (common.md: every figure needs one)", t["ticker"])
        so = t["shares_obj"].get("as_of")
        if so and _days(so, t["price_date"]) > 120:
            add("STALE_SHARES", f"share count is as of {so}, {_days(so, t['price_date'])} days before/after the price date", t["ticker"])
        # TTM window length (52 vs 53 weeks)
        for k, o in t["ttm"].items():
            if o.get("period_start"):
                n = (_date(o["period_end"], "e") - _date(o["period_start"], "s")).days + 1
                if not 357 <= n <= 366:
                    add("TTM_LENGTH", f"TTM {k} covers {n} days ({o['period_start']}..{o['period_end']}), not ~52 weeks; "
                        f"its flows are about {(n / 364 - 1) * 100:+.1f}% versus a 364-day window", t["ticker"])
                    break
        # GAAP basis
        unknown = [k for k, o in t["ttm"].items() if _basis_class(o.get("basis")) is None]
        nongaap = [k for k, o in t["ttm"].items() if _basis_class(o.get("basis")) == "non-GAAP"]
        if unknown:
            add("BASIS_UNKNOWN", f"GAAP/non-GAAP basis not stated for: {', '.join(unknown)}", t["ticker"])
        if nongaap:
            add("NON_GAAP", f"non-GAAP figures used for: {', '.join(nongaap)}", t["ticker"], "high")
        # negative values
        v = values(t)
        if v["eps_diluted_ttm"] is not None and v["eps_diluted_ttm"] <= 0:
            add("NEGATIVE_EARNINGS", "TTM diluted EPS <= 0: P/E not meaningful", t["ticker"], "high")
        if v["ebitda_ttm"] is not None and v["ebitda_ttm"] <= 0:
            add("NEGATIVE_EBITDA", "TTM EBITDA <= 0: EV/EBITDA not meaningful", t["ticker"], "high")
        if v["fcf_ttm"] is not None and v["fcf_ttm"] <= 0:
            add("NEGATIVE_FCF", "TTM FCF <= 0: P/FCF not meaningful", t["ticker"], "high")
        if v["book_equity"] is not None and v["book_equity"] <= 0:
            add("NEGATIVE_EQUITY", "book equity <= 0: P/B not meaningful", t["ticker"], "high")
        # per-share basis: splits (whether or not EPS is given; the share count drives every metric)
        eps = t["ttm"].get("eps_diluted")
        win = eps or t["ttm"]["revenue"]
        w_end = _date(win["period_end"], "e")
        w_start = _date(win["period_start"], "s") if win.get("period_start") else w_end - dt.timedelta(days=364)
        what = "EPS" if eps else "TTM revenue"
        for s in t["splits"]:
            sd = _date(s["date"], "split")
            if w_start <= sd <= _date(t["price_date"], "p"):
                add("SPLIT_IN_WINDOW", f"{s['ratio']:g}-for-1 split on {s['date']} falls between the {what} window start and the "
                    "price date; check that per-share figures, shares and price are on the same post-split basis", t["ticker"], "high")
        if so:
            for s in t["splits"]:
                if so < s["date"] <= t["price_date"]:
                    add("SHARES_PRE_SPLIT", f"share count ({so}) predates the {s['date']} split", t["ticker"], "high")
        if eps and v["net_income_ttm"] and v["net_income_ttm"] > 0 and eps["value"] > 0:
            ratio = eps["value"] * t["shares"] / v["net_income_ttm"]
            if not 0.8 <= ratio <= 1.25:
                add("PER_SHARE_CHECK", f"EPS x shares / net income = {ratio:.2f} (expected ~1); a split, a share-count "
                    "error or a big share-count change may put EPS and price on different bases", t["ticker"], "high")
        # history share counts: after restating for known splits, a big jump means a missing split or a data error
        seq = [(h["date"], h["shares"]) for h in t["history"] if h.get("shares")] + [(so or t["price_date"], t["shares"])]
        for (d0, s0), (d1, s1) in zip(seq, seq[1:]):
            r = s1 / s0
            if r > 1.4 or r < 1 / 1.4:
                add("HISTORY_SHARE_JUMP", f"share count moves x{r:.2f} between {d0} and {d1} after restating for the splits "
                    "given; a split may be missing from `splits` (history prices are split-adjusted, filed shares are not)",
                    t["ticker"], "high")
                break
        amb = [h["date"] for h in t["history"] if h.get("split_ambiguous")]
        if amb:
            add("HISTORY_SHARES_DATE_MISSING", f"history rows {', '.join(amb)} have no shares_as_of and a split follows them; "
                "shares were restated from the row date, which may be wrong", t["ticker"], "high")
        if t["forward"]:
            labs = sorted({str(o.get("label", "unlabelled")) for o in t["forward"].values()})
            add("ESTIMATE_USED", f"forward estimates present ({', '.join(labs)}); they are not reported figures", t["ticker"])
            g = t["forward"].get("eps_growth_pct", {}).get("value")
            if g is not None and 0 < g < 1:
                add("GROWTH_UNITS", f"eps_growth_pct is {g}; it is read as percent (PEG divides by it), so a fraction such as "
                    "0.25 for 25% makes PEG 100x too high", t["ticker"], "high")
    if fifth in ("forward_pe", "peg"):
        add("FIFTH_IS_ESTIMATE", f"fifth metric {METRIC_LABELS[fifth]} rests on estimates, not reported results")
        fk = "eps" if fifth == "forward_pe" else "eps_growth_pct"
        fa, fb = a["forward"].get(fk, {}), b["forward"].get(fk, {})
        if fa.get("period_end") and fb.get("period_end"):
            n = _days(fa["period_end"], fb["period_end"])
            if n > 45:
                add("FORWARD_PERIOD_MISMATCH", f"forward {fk} periods end {fa['period_end']} ({a['ticker']}) vs "
                    f"{fb['period_end']} ({b['ticker']}), {n} days apart", severity="high")
        elif fa.get("period") and fb.get("period") and str(fa["period"]).strip().lower() != str(fb["period"]).strip().lower():
            add("FORWARD_PERIOD_MISMATCH", f"forward {fk} periods differ: {fa['period']} ({a['ticker']}) vs {fb['period']} "
                f"({b['ticker']})", severity="high")
        else:
            add("FORWARD_PERIOD_UNVERIFIED", f"forward {fk} has no period_end for both tickers; the same fiscal-year label "
                "can cover windows months apart when fiscal years end in different months")
    # GAAP mix across tickers
    for k in TTM_KEYS + ["ebitda"]:
        ca, cb = _basis_class(a["ttm"].get(k, {}).get("basis")), _basis_class(b["ttm"].get(k, {}).get("basis"))
        if ca and cb and ca != cb:
            add("GAAP_MIX", f"{k}: {a['ticker']} is {a['ttm'][k]['basis']}, {b['ticker']} is {b['ttm'][k]['basis']}; "
                "the metric compares different definitions", severity="high")
    ga, gb = "ebitda" in a["ttm"], "ebitda" in b["ttm"]
    if ga != gb:
        given, derived = (a, b) if ga else (b, a)
        add("EBITDA_DEFINITION_MIX", f"{given['ticker']} EBITDA is given directly "
            f"({given['ttm']['ebitda'].get('how', 'no definition stated')}); {derived['ticker']} EBITDA is operating income + D&A",
            severity="high")
    elif ga and gb and str(a["ttm"]["ebitda"].get("how", "")).strip().lower() != str(b["ttm"]["ebitda"].get("how", "")).strip().lower():
        add("EBITDA_DEFINITION_MIX", f"EBITDA definitions differ: {a['ticker']} '{a['ttm']['ebitda'].get('how')}', "
            f"{b['ticker']} '{b['ttm']['ebitda'].get('how')}'")
    return flags


def context(t, v):
    g = lambda k: t["ttm"].get(k, {}).get("value")
    rev = g("revenue")
    c = {
        "operating_margin_pct": _r(_ratio(g("operating_income"), rev) * 100, 2) if g("operating_income") is not None else None,
        "fcf_margin_pct": _r(_ratio(v["fcf_ttm"], rev) * 100, 2) if v["fcf_ttm"] is not None else None,
        "capex_to_revenue_pct": _r(_ratio(g("capex"), rev) * 100, 2) if g("capex") is not None else None,
        "net_cash_to_market_cap_pct": _r((v["cash_and_sti"] - v["debt"]) / v["market_cap"] * 100, 2),
        "revenue_growth_pct": None, "operating_income_growth_pct": None,
        "history_operating_margin_min_pct": None, "history_operating_margin_max_pct": None,
    }
    pr = t["prior"].get("revenue", {}).get("value")
    if pr and pr > 0:
        c["revenue_growth_pct"] = _r((rev / pr - 1) * 100, 2)
    po = t["prior"].get("operating_income", {}).get("value")
    if po and po > 0 and g("operating_income") is not None:
        c["operating_income_growth_pct"] = _r((g("operating_income") / po - 1) * 100, 2)
    oms = [h["operating_income"] / h["revenue"] * 100 for h in t["history"]
           if h.get("operating_income") is not None and h.get("revenue")]
    if oms:
        c["history_operating_margin_min_pct"] = _r(min(oms), 2)
        c["history_operating_margin_max_pct"] = _r(max(oms), 2)
        c["history_quarters"] = len(oms)
    if t["gwi"] is not None and t["equity"] and t["equity"] > 0:
        c["goodwill_intangibles_to_equity_pct"] = _r(t["gwi"] / t["equity"] * 100, 2)
    return c


def fairness_notes(a, b, ca, cb, rows):
    notes = []
    A, B = a["ticker"], b["ticker"]
    def gap(k):
        x, y = ca.get(k), cb.get(k)
        return None if x is None or y is None else x - y
    comparable = [r for r in rows if r["looks_cheaper"] in (A, B)]
    gg = gap("revenue_growth_pct")
    if gg is not None and abs(gg) >= 20:
        fast = A if gg > 0 else B
        n_fast = sum(1 for r in comparable if r["looks_cheaper"] == fast)
        txt = (f"Growth: TTM revenue growth {ca['revenue_growth_pct']}% ({A}) vs {cb['revenue_growth_pct']}% ({B}). "
               "Trailing multiples freeze both companies at one point; a faster grower normally carries the higher trailing multiple.")
        if comparable and n_fast * 2 > len(comparable):
            txt += (f" Here the faster grower ({fast}) is the cheaper one on {n_fast} of {len(comparable)} comparable metrics, "
                    "so the growth gap does not explain the result; the multiples gap runs the other way from what growth alone suggests.")
        else:
            txt += " Here the slower grower looks cheaper on most metrics, which is partly what the growth gap predicts."
        notes.append(txt)
    mg = gap("operating_margin_pct")
    if mg is not None and abs(mg) >= 15:
        hi_m, lo_m = (A, B) if mg > 0 else (B, A)
        txt = (f"Margins: TTM operating margin {ca['operating_margin_pct']}% ({A}) vs {cb['operating_margin_pct']}% ({B}). "
               "EV/Sales normally favours the low-margin company on paper, because a sales dollar is worth less when less of it becomes profit.")
        evs = next((r for r in rows if r["key"] == "ev_sales"), None)
        if evs and evs["looks_cheaper"] == hi_m:
            txt += (f" Here the higher-margin company ({hi_m}) has the lower EV/Sales anyway, so the margin gap does not explain "
                    "that result.")
        elif evs and evs["looks_cheaper"] == lo_m:
            txt += f" Here the lower-margin company ({lo_m}) has the lower EV/Sales, which is partly what the margin gap predicts."
        notes.append(txt)
    for t, c in ((a, ca), (b, cb)):
        lo, hi = c.get("history_operating_margin_min_pct"), c.get("history_operating_margin_max_pct")
        if lo is not None and hi is not None and hi - lo >= 25:
            cur = c.get("operating_margin_pct")
            where = ""
            if cur is not None:
                where = f" and is {cur}% now" + (" (above every history quarter)" if cur > hi else
                                                 " (below every history quarter)" if cur < lo else "")
            notes.append(f"Cyclicality: {t['ticker']}'s TTM operating margin ranged {lo}% to {hi}% over the "
                         f"{c.get('history_quarters')} history quarters{where}. Earnings-based multiples of a cyclical look lowest "
                         "near peak earnings and highest near the trough; a low trailing P/E at a margin peak is not by itself cheap. "
                         "This rule cannot say whether the current quarter is a peak.")
    ra, rb = ca.get("goodwill_intangibles_to_equity_pct"), cb.get("goodwill_intangibles_to_equity_pct")
    if ra is not None and rb is not None and max(ra, rb) >= 30 and abs(ra - rb) >= 20:
        heavy = A if ra > rb else B
        notes.append(f"Acquisition accounting: goodwill + intangibles are {ra}% of book equity ({A}) vs {rb}% ({B}). "
                     f"P/B compares {heavy}'s acquisition-inflated book with a mainly tangible one; tangible P/B is in the sensitivity lines.")
    cg = gap("capex_to_revenue_pct")
    if cg is not None and abs(cg) >= 10:
        heavy = A if cg > 0 else B
        notes.append(f"Capital intensity: capex is {ca['capex_to_revenue_pct']}% of revenue ({A}) vs {cb['capex_to_revenue_pct']}% ({B}). "
                     f"EBITDA ignores capex, so EV/EBITDA flatters {heavy}; P/FCF charges for it.")
    for t, c in ((a, ca), (b, cb)):
        nc = c.get("net_cash_to_market_cap_pct")
        if nc is not None and abs(nc) >= 10:
            notes.append(f"Balance sheet: {t['ticker']} net cash (cash + short-term investments - debt) is {nc}% of market cap. "
                         "P/E and P/FCF include that cash in the price; EV-based metrics remove it.")
    for t in (a, b):
        for n in t["notes"]:
            notes.append(f"{t['ticker']}: {n}")
    return notes


def history_basis(row):
    """Value one history row (or the current inputs) on the history basis."""
    p, s = row.get("price"), row.get("shares")
    if p is None or s is None:
        return {}
    mcap = p * s
    ev = None
    if row.get("debt") is not None and row.get("cash_sti") is not None:
        ev = mcap + row["debt"] - row["cash_sti"]
    def ok(num, den):
        if num is None or den is None or den <= 0 or (num is not None and num <= 0):
            return None
        return num / den
    ebitda = None
    if row.get("operating_income") is not None and row.get("d_and_a") is not None:
        ebitda = row["operating_income"] + row["d_and_a"]
    fcf = None
    if row.get("operating_cash_flow") is not None and row.get("capex") is not None:
        fcf = row["operating_cash_flow"] - row["capex"]
    return {"pe": ok(mcap, row.get("net_income")), "ev_ebitda": ok(ev, ebitda), "ev_sales": ok(ev, row.get("revenue")),
            "p_fcf": ok(mcap, fcf), "pb": ok(mcap, row.get("equity"))}


def history_stats(t, v, keys):
    if not t["history"]:
        return None
    g = lambda k: t["ttm"].get(k, {}).get("value")
    cur_row = {"price": t["price"], "shares": t["shares"], "cash_sti": v["cash_and_sti"], "debt": t["debt"],
               "equity": t["equity"], "net_income": g("net_income"), "revenue": g("revenue"),
               "operating_income": g("operating_income"), "d_and_a": g("d_and_a"),
               "operating_cash_flow": g("operating_cash_flow"), "capex": g("capex")}
    cur = history_basis(cur_row)
    rows = [(h["date"], history_basis(h)) for h in t["history"]]
    out = {"dates": [r[0] for r in rows], "basis": "quarter-end close x shares; P/E = market cap / TTM net income", "metrics": {}}
    for k in keys:
        if k not in cur:
            continue
        vals = [m[k] for _, m in rows if m.get(k) is not None]
        excluded = sum(1 for _, m in rows if m.get(k) is None)
        c = cur[k]
        st = {"current_same_basis": _r(c, 2), "n": len(vals), "excluded_n_m_or_missing": excluded,
              "min": _r(min(vals), 2) if vals else None, "median": _r(statistics.median(vals), 2) if vals else None,
              "max": _r(max(vals), 2) if vals else None, "percentile": None}
        if vals and c is not None:
            st["percentile"] = round(100.0 * sum(1 for x in vals if x <= c) / len(vals), 1)
        if len(vals) < 8:
            st["note"] = f"only {len(vals)} valid quarters: the range is fragile"
        out["metrics"][k] = st
    return out


def compare(a_raw, b_raw, allow_mismatch=False, fifth_req="auto"):
    a, b = load_ticker(a_raw), load_ticker(b_raw)
    if a["ticker"] == b["ticker"]:
        raise InputError("the two inputs are the same ticker")
    fifth, fifth_reason = choose_fifth(a, b, fifth_req)
    flags = check_flags(a, b, allow_mismatch, fifth)
    va, vb = values(a), values(b)
    keys = ["pe", "ev_ebitda", "ev_sales", "p_fcf", fifth]
    rows = []
    for k in keys:
        ma, mb = metric(k, a, va), metric(k, b, vb)
        row = {"key": k, "label": METRIC_LABELS[k], "formula": FORMULAS[k],
               a["ticker"]: {**ma, "value": _r(ma["value"], 2)}, b["ticker"]: {**mb, "value": _r(mb["value"], 2)},
               "looks_cheaper": None, "gap_pct": None}
        if ma["status"] == "ok" and mb["status"] == "ok":
            lo, hi = sorted([ma["value"], mb["value"]])
            gp = (hi / lo - 1) * 100
            row["gap_pct"] = _r(gp, 1)
            if gp < 0.5:
                row["looks_cheaper"] = "about equal"
            else:
                row["looks_cheaper"] = a["ticker"] if ma["value"] < mb["value"] else b["ticker"]
        else:
            bad = [t["ticker"] for t, m in ((a, ma), (b, mb)) if m["status"] != "ok"]
            row["looks_cheaper"] = "not comparable (" + ", ".join(bad) + " " + "/".join(
                sorted({m["status"] for m in (ma, mb) if m["status"] != "ok"})) + ")"
        rows.append(row)
    ca, cb = context(a, va), context(b, vb)
    hist = {t["ticker"]: history_stats(t, v, keys) for t, v in ((a, va), (b, vb))}
    sens = {}
    for t, v in ((a, va), (b, vb)):
        s = {}
        if "enterprise_value_incl_lt_investments" in v and v["ebitda_ttm"] and v["ebitda_ttm"] > 0:
            ev2 = v["enterprise_value_incl_lt_investments"]
            if ev2 > 0:
                s.update({"ev_incl_lt_investments": _r(ev2, 0),
                          "ev_ebitda_incl_lt_investments": _r(ev2 / v["ebitda_ttm"], 2),
                          "ev_sales_incl_lt_investments": _r(ev2 / v["revenue_ttm"], 2),
                          "note": "EV also subtracting long-term marketable investments (sensitivity, not the default)"})
        if t["gwi"] is not None and t["equity"] is not None:
            tb = t["equity"] - t["gwi"]
            s["tangible_book"] = _r(tb, 0)
            s["tangible_pb"] = _r(v["market_cap"] / tb, 2) if tb > 0 else None
            s["tangible_pb_note"] = ("market cap / (book equity - goodwill - intangibles)" if tb > 0
                                     else "tangible book <= 0: tangible P/B not meaningful")
        if s:
            sens[t["ticker"]] = s
    def inputs_view(t, v):
        out = {"price": t["price"], "price_date": t["price_date"], "price_source": t["price_obj"].get("source"),
               "shares": t["shares"], "shares_as_of": t["shares_obj"].get("as_of"), "shares_basis": t["shares_obj"].get("basis"),
               **{k: (_r(x, 4) if isinstance(x, float) else x) for k, x in v.items()},
               "ttm_period_ends": {k: o.get("period_end") for k, o in t["ttm"].items()}}
        return out
    return {
        "module": "valuation-compare", "tickers": [a["ticker"], b["ticker"]], "price_date": a["price_date"]
        if a["price_date"] == b["price_date"] else [a["price_date"], b["price_date"]],
        "fifth_metric": {"key": fifth, "label": METRIC_LABELS[fifth], "reason": fifth_reason},
        "metrics": rows, "cheaper_count": {t: sum(1 for r in rows if r["looks_cheaper"] == t) for t in (a["ticker"], b["ticker"])},
        "inputs": {a["ticker"]: inputs_view(a, va), b["ticker"]: inputs_view(b, vb)},
        "context": {a["ticker"]: ca, b["ticker"]: cb}, "fairness_notes": fairness_notes(a, b, ca, cb, rows),
        "history": hist, "ev_sensitivity": sens, "flags": flags,
        "label": "Calculation (inputs: Reported + Market data; estimates only if the fifth metric says so)",
    }


# ----------------------------------------------------------------------------- output

def _fmt(x, nd=2):
    if x is None:
        return "-"
    if abs(x) >= 1e9:
        return f"{x / 1e9:,.2f}B"
    return f"{x:,.{nd}f}"


def to_markdown(res):
    A, B = res["tickers"]
    L = [f"### Valuation comparison: {A} vs {B} (price date {res['price_date']})", "",
         f"| Metric | {A} | {B} | Looks cheaper | Gap | Formula |", "| --- | --- | --- | --- | --- | --- |"]
    for r in res["metrics"]:
        cell = lambda m: _fmt(m["value"]) + "x" if m["status"] == "ok" else f"{m['status']} ({m['reason']})"
        gap = "-" if r["gap_pct"] is None else f"{r['gap_pct']:.1f}%"
        L.append(f"| {r['label']} | {cell(r[A])} | {cell(r[B])} | {r['looks_cheaper']} | {gap} | {r['formula']} |")
    L += ["", f"Fifth metric: {res['fifth_metric']['label']} ({res['fifth_metric']['reason']}).", "",
          "#### Inputs (Calculation on Reported and Market data)", "", f"| Item | {A} | {B} |", "| --- | --- | --- |"]
    ia, ib = res["inputs"][A], res["inputs"][B]
    for k, lab in (("price", "Price"), ("price_date", "Price date"), ("shares", "Shares"), ("shares_as_of", "Shares as of"),
                   ("market_cap", "Market cap"), ("cash_and_sti", "Cash + short-term investments"), ("debt", "Debt"),
                   ("enterprise_value", "Enterprise value"), ("revenue_ttm", "Revenue TTM"), ("ebitda_ttm", "EBITDA TTM"),
                   ("fcf_ttm", "FCF TTM"), ("eps_diluted_ttm", "Diluted EPS TTM"), ("net_income_ttm", "Net income TTM"),
                   ("book_equity", "Book equity"), ("goodwill_and_intangibles", "Goodwill + intangibles")):
        f = lambda x: x if isinstance(x, str) or x is None else _fmt(x)
        L.append(f"| {lab} | {f(ia.get(k))} | {f(ib.get(k))} |")
    L.append(f"| TTM period end (revenue) | {ia['ttm_period_ends'].get('revenue')} | {ib['ttm_period_ends'].get('revenue')} |")
    L += ["", "#### Context", "", f"| Item | {A} | {B} |", "| --- | --- | --- |"]
    ca, cb = res["context"][A], res["context"][B]
    for k, lab in (("revenue_growth_pct", "Revenue growth vs prior TTM, %"), ("operating_income_growth_pct", "Operating income growth, %"),
                   ("operating_margin_pct", "Operating margin TTM, %"), ("fcf_margin_pct", "FCF margin TTM, %"),
                   ("capex_to_revenue_pct", "Capex / revenue, %"), ("net_cash_to_market_cap_pct", "Net cash / market cap, %"),
                   ("history_operating_margin_min_pct", "History op. margin min, %"), ("history_operating_margin_max_pct", "History op. margin max, %"),
                   ("goodwill_intangibles_to_equity_pct", "Goodwill + intangibles / equity, %")):
        if ca.get(k) is None and cb.get(k) is None and k == "goodwill_intangibles_to_equity_pct":
            continue
        L.append(f"| {lab} | {_fmt(ca.get(k))} | {_fmt(cb.get(k))} |")
    if any(res["history"].values()):
        L += ["", "#### Own history (quarter-end values, history basis)", "",
              "Basis: quarter-end close (split-adjusted) x cover-page shares restated for splits after their date; P/E here = "
              "market cap / TTM net income. Percentile = share of valid history quarters at or below the current value "
              "(0 = below every quarter). n < 8 is marked fragile. The quarters are at most 12 overlapping TTM windows, so "
              "the percentile is descriptive only; n/m quarters (losses, negative FCF) are left out, which lowers today's "
              "percentile on that metric; each quarter's fundamentals are matched to its quarter-end price, before they "
              "were published.", "",
              "| Ticker | Metric | Current (same basis) | Min | Median | Max | Percentile | n |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for t in (A, B):
            h = res["history"].get(t)
            if not h:
                continue
            for k, st in h["metrics"].items():
                pct = "-" if st["percentile"] is None else f"{st['percentile']:.0f}"
                L.append(f"| {t} | {METRIC_LABELS[k]} | {_fmt(st['current_same_basis'])} | {_fmt(st['min'])} | {_fmt(st['median'])} | "
                         f"{_fmt(st['max'])} | {pct} | {st['n']} (+{st['excluded_n_m_or_missing']} n/m or missing)"
                         f"{' fragile' if st.get('note') else ''} |")
    if res["ev_sensitivity"]:
        L += ["", "#### Sensitivity (not the default)", ""]
        for t, s in res["ev_sensitivity"].items():
            if "ev_incl_lt_investments" in s:
                L.append(f"- {t}: EV incl. long-term investments {_fmt(s['ev_incl_lt_investments'])}, EV/EBITDA "
                         f"{s['ev_ebitda_incl_lt_investments']:.2f}x, EV/Sales {s['ev_sales_incl_lt_investments']:.2f}x ({s['note']}).")
            if "tangible_book" in s:
                tpb = "n/m" if s["tangible_pb"] is None else f"{s['tangible_pb']:.2f}x"
                L.append(f"- {t}: tangible book {_fmt(s['tangible_book'])}, tangible P/B {tpb} ({s['tangible_pb_note']}).")
    L += ["", "#### Why the comparison may be unfair", ""] + [f"- {n}" for n in res["fairness_notes"] or ["(no rule triggered)"]]
    L += ["", "#### Flags", ""] + [f"- [{f['severity']}] {f['code']}{' (' + f['ticker'] + ')' if f['ticker'] else ''}: {f['message']}"
                                   for f in res["flags"] or [{"severity": "-", "code": "none", "ticker": None, "message": "no flags"}]]
    return "\n".join(L) + "\n"


def chart(res, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return "matplotlib not available; chart skipped"
    A, B = res["tickers"]
    rows = [r for r in res["metrics"] if r[A]["status"] == "ok" and r[B]["status"] == "ok"]
    if not rows:
        return "no metric comparable for both; chart skipped"
    fig, axes = plt.subplots(1, len(rows), figsize=(3 * len(rows), 3.2))
    if len(rows) == 1:
        axes = [axes]
    for ax, r in zip(axes, rows):
        ax.bar([A, B], [r[A]["value"], r[B]["value"]], color=["#4C78A8", "#F58518"])
        ax.set_title(r["label"], fontsize=9)
        for i, val in enumerate([r[A]["value"], r[B]["value"]]):
            ax.text(i, val, f"{val:.1f}x", ha="center", va="bottom", fontsize=8)
    fig.suptitle(f"{A} vs {B}, price date {res['price_date']} (Calculation)", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


# ----------------------------------------------------------------------------- build

DEBT_COMBOS = [["DebtAndCapitalLeaseObligations"], ["DebtLongtermAndShorttermCombinedAmount"],
               ["LongTermDebtNoncurrent", "LongTermDebtCurrent", "CommercialPaper", "ShortTermBorrowings"],
               ["LongTermDebt", "CommercialPaper", "ShortTermBorrowings"]]


def _debt_at(sec, facts, end, concepts=None, strict=False, required=()):
    """Sum a debt combo at `end`. With `concepts`, only that combo is tried. Components missing at `end`
    are recorded in `missing`; with strict=True any missing component, and otherwise any missing component
    listed in `required`, makes the result None."""
    combos = [concepts] if concepts else DEBT_COMBOS
    for combo in combos:
        first = sec.instant(facts, combo[0], on=end)
        if not first:
            if concepts:
                return None
            continue
        total, parts, present, missing = first["val"], [f"{combo[0]}={first['val']}"], [combo[0]], []
        for c in combo[1:]:
            v = sec.instant(facts, c, on=end)
            if v:
                total += v["val"]
                parts.append(f"{c}={v['val']}")
                present.append(c)
            elif strict or c in required:
                return None
            else:
                missing.append(c)
        how = "Reported: " + " + ".join(parts)
        if missing:
            how += f"; not tagged at {end}, treated as 0: {', '.join(missing)}"
        return {"value": total, "as_of": end, "how": how, "accn": first["accn"], "combo": combo,
                "present": present, "missing": missing}
    return None


NONNEG_FLOWS = {"revenue", "d_and_a", "capex"}
LEVEL_CHECKED_FLOWS = {"d_and_a"}   # flows that should not jump to > LEVEL_MULT x their latest quarterly level
LEVEL_MULT = 2.0


def _flow_ttm_at(sec, facts, concepts, end, nonneg=False, level_ref_end=None):
    """TTM sum of 4 quarters for each concept, summed. nonneg rejects a negative derived quarter. With
    level_ref_end, a quarter more than LEVEL_MULT x the median of that concept's 4 quarters to level_ref_end
    is rejected too: a level shift means the concept changed meaning (e.g. it once included amortization)."""
    total, how = 0.0, []
    start = None
    for c in concepts:
        allq, _ = sec.quarters(facts, c)
        qs = [q for q in allq if q["end"] <= end]
        if not qs or qs[-1]["end"] != end:
            return None
        t = sec.ttm(qs)
        if not t:
            return None
        if nonneg and any(q["val"] < 0 for q in qs[-4:]):
            return None  # a negative derived quarter means the concept changed meaning; do not use it
        if level_ref_end and level_ref_end != end:
            ref = [q["val"] for q in allq if q["end"] <= level_ref_end][-4:]
            med = statistics.median(ref) if len(ref) == 4 else None
            if med and med > 0 and any(q["val"] > LEVEL_MULT * med for q in qs[-4:]):
                return None
        total += t["val"]
        start = t["start"]
        how.append(c)
    return {"value": total, "period_start": start, "period_end": end, "how": "TTM: sum of 4 quarters of " + " + ".join(how)}


def _eps_ttm(sec, facts, end):
    entries, _ = sec.raw_entries(facts, "EarningsPerShareDiluted")
    if not entries:
        return None
    best = sec._dedupe([e for e in entries if e.get("start")])
    dur = lambda e: (sec._d(e["end"]) - sec._d(e["start"])).days
    at_end = [e for (s, en), e in best.items() if en == end]
    fy = [e for e in at_end if 357 <= dur(e) <= 371]
    if fy:
        e = max(fy, key=lambda x: x.get("filed", ""))
        return {"value": e["val"], "period_start": e["start"], "period_end": end, "basis": "GAAP",
                "how": "Reported: fiscal-year diluted EPS (TTM = fiscal year)", "accn": e["accn"]}
    for cur in sorted(at_end, key=dur, reverse=True):
        S = sec._d(cur["start"])
        prev_fy = [e for e in best.values() if 357 <= dur(e) <= 371 and 0 <= (S - sec._d(e["end"])).days <= 7]
        if not prev_fy:
            continue
        pf = max(prev_fy, key=lambda x: x["end"])
        py = [e for e in best.values() if e["start"] == pf["start"] and abs(dur(e) - dur(cur)) <= 7]
        if not py:
            continue
        p = py[0]
        val = round(pf["val"] - p["val"] + cur["val"], 4)
        ps = (sec._d(p["end"]) + dt.timedelta(days=1)).isoformat()
        return {"value": val, "period_start": ps, "period_end": end, "basis": "GAAP",
                "how": f"derived: FY {pf['val']} ({pf['start']}..{pf['end']}) - prior YTD {p['val']} (..{p['end']}) + current YTD "
                       f"{cur['val']} ({cur['start']}..{end}); per-share figures are not exactly additive", "accn": cur["accn"]}
    qs, _ = sec.quarters(facts, "EarningsPerShareDiluted")
    qs = [q for q in qs if q["end"] <= end]
    if len(qs) >= 4 and qs[-1]["end"] == end:
        t = sec.ttm(qs)
        if t:
            return {"value": round(t["val"], 4), "period_start": t["start"], "period_end": end, "basis": "GAAP",
                    "how": "derived: sum of 4 reported quarterly diluted EPS"}
    return None


def _dei_shares_after(sec, facts, end, max_days=80):
    entries, _ = sec.raw_entries(facts, "EntityCommonStockSharesOutstanding", taxonomy="dei")
    if not entries:
        return None
    E = sec._d(end)
    c = [e for e in entries if 0 < (sec._d(e["end"]) - E).days <= max_days]
    if not c:
        return None
    e = min(c, key=lambda x: (x["end"], x.get("filed", "")))
    return {"value": e["val"], "as_of": e["end"], "accn": e.get("accn")}


def _read_prices(path):
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r.get("close") in (None, ""):
                continue
            try:
                x = float(r["close"])
            except ValueError:
                raise InputError(f"{path}: close '{r['close']}' on {r.get('date')} is not a number")
            if not math.isfinite(x) or x <= 0:
                raise InputError(f"{path}: close {r['close']} on {r.get('date')} is not a finite positive number")
            rows.append((r["date"], x))
    rows.sort()
    if not rows:
        raise InputError(f"{path}: no price rows")
    return rows


SPLITS_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{t}?range={r}&interval=1d&events=split"


def fetch_splits(ticker, rng="5y"):
    """Split events from Yahoo's public chart endpoint (Market data). Returns a dict ready to save."""
    url = SPLITS_URL.format(t=ticker, r=rng)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research script)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    err = data.get("chart", {}).get("error")
    if err:
        raise InputError(f"{ticker}: Yahoo error {err}")
    res = data["chart"]["result"][0]
    tz = dt.timezone(dt.timedelta(seconds=res["meta"].get("gmtoffset", 0)))
    ts = res.get("timestamp") or []
    if not ts:
        raise InputError(f"{ticker}: no bars returned, so split coverage is unknown")
    day = lambda x: dt.datetime.fromtimestamp(x, tz).date().isoformat()
    splits = []
    for ev in sorted((res.get("events") or {}).get("splits", {}).values(), key=lambda e: e["date"]):
        num, den = ev.get("numerator"), ev.get("denominator")
        if num and den:
            splits.append({"date": day(ev["date"]), "ratio": num / den, "label": ev.get("splitRatio")})
    return {"ticker": ticker.upper(), "covers": [day(ts[0]), day(ts[-1])], "splits": splits, "source": url,
            "retrieved": dt.date.today().isoformat(), "label": "Market data"}


def _read_splits(path):
    """A file from `valuation_compare.py splits`, a bare JSON list, or a CSV with date,ratio."""
    if path.lower().endswith(".csv"):
        with open(path, encoding="utf-8-sig") as f:
            sp = [{"date": r["date"], "ratio": float(r["ratio"])} for r in csv.DictReader(f)]
        return sp, None, f"split events from {os.path.basename(path)}"
    with open(path, encoding="utf-8-sig") as f:
        d = json.load(f)
    if isinstance(d, list):
        return d, None, f"split events from {os.path.basename(path)}"
    return d.get("splits") or [], d.get("covers"), f"split events from {os.path.basename(path)} ({d.get('source')})"


def build(a):
    sys.path.insert(0, HERE)
    import sec  # noqa: E402  (shared helper in the same folder)
    facts, url, mode = sec.fetch_facts(a.cik, a.cache_dir)
    s = sec.summary(facts)
    end = s["latest_quarter_end"]
    prices = _read_prices(a.prices)
    pmap = dict(prices)
    if a.price_date not in pmap:
        raise InputError(f"{a.prices}: no row for {a.price_date} (last row {prices[-1][0]}); never substitute another day")
    todo = []
    src = f"SEC XBRL companyfacts CIK {a.cik} ({url}, {mode})"
    flows, bal = s["flows"], s["balance"]
    def flow(key, concepts=None):
        if concepts:
            r = _flow_ttm_at(sec, facts, concepts, end, nonneg=key in NONNEG_FLOWS)
            if r:
                return {**r, "basis": "GAAP", "source": src}
            todo.append(f"ttm.{key}: could not derive from {concepts}")
            return None
        f = flows.get(key)
        if not f or not f.get("ttm") or f["ttm"]["end"] != end:
            todo.append(f"ttm.{key}: missing or stale in companyfacts ({s['stale'].get(key, 'not found')}); read it from the filing")
            return None
        t = f["ttm"]
        return {"value": t["val"], "period_start": t["start"], "period_end": t["end"], "basis": "GAAP",
                "how": f"{t['how']} of {f['concept']}", "source": src}
    ttm = {"revenue": flow("revenue"), "operating_income": flow("operating_income"), "net_income": flow("net_income"),
           "d_and_a": flow("d_and_a", a.da_concepts.split(",") if a.da_concepts else None),
           "operating_cash_flow": flow("operating_cash_flow"), "capex": flow("capex")}
    eps = _eps_ttm(sec, facts, end)
    if eps:
        ttm["eps_diluted"] = {**eps, "source": src}
    else:
        todo.append("ttm.eps_diluted: could not derive TTM diluted EPS; read it from the filings")
    def balance(key):
        b = bal.get(key)
        if not b or b.get("end") != end:
            todo.append(f"{key}: no value at {end}")
            return None
        return {"value": b["val"], "as_of": b["end"], "how": f"Reported: {b.get('concept')}", "source": src}
    user_debt = a.debt_concepts.split(",") if a.debt_concepts else None
    debt = _debt_at(sec, facts, end, user_debt, strict=bool(user_debt))
    if debt:
        if debt["missing"]:
            todo.append(f"debt: {', '.join(debt['missing'])} not tagged at {end} (treated as 0); confirm on the balance sheet")
        debt_combo, debt_present = debt.pop("combo"), debt.pop("present")
        debt.pop("missing")
        debt["source"] = src
    else:
        debt_combo, debt_present = user_debt, ()
        todo.append(f"debt: no total-debt concept at {end}; read current + long-term debt from the balance sheet")
    gw = sec.instant(facts, "Goodwill", on=end)
    ia = sec.instant(facts, "IntangibleAssetsNetExcludingGoodwill", on=end)
    gwi = None
    if gw or ia:
        parts = [f"{n}={x['val']}" for n, x in (("Goodwill", gw), ("IntangibleAssetsNetExcludingGoodwill", ia)) if x]
        gwi = {"value": (gw["val"] if gw else 0) + (ia["val"] if ia else 0), "as_of": end,
               "how": "Reported: " + " + ".join(parts), "source": src}
        if not (gw and ia):
            todo.append("goodwill_and_intangibles: only " + " + ".join(parts) + " tagged; check the balance sheet")
    sh = bal.get("shares_outstanding")
    shares = {"value": sh["val"], "as_of": sh["end"], "basis": "basic shares outstanding, cover page (dei)", "source": src} if sh else None
    if not shares:
        todo.append("shares: not found")
    prior = {}
    for key in ("revenue", "operating_income"):
        concept = flows.get(key, {}).get("concept")
        if concept:
            qs, _ = sec.quarters(facts, concept)
            idx = [i for i, q in enumerate(qs) if q["end"] == end]
            if idx and idx[0] >= 7:
                t = sec.ttm(qs[: idx[0] - 3])
                if t:
                    prior[key] = {"value": t["val"], "period_start": t["start"], "period_end": t["end"], "basis": "GAAP",
                                  "how": f"{t['how']} of {concept}", "source": src}
    splits, covers = [], None
    if a.splits:
        raw, covers, ssrc = _read_splits(a.splits)
        splits = [{"date": x["date"], "ratio": x["ratio"], "source": ssrc} for x in raw]
    else:
        todo.append("splits: not checked; run `valuation_compare.py splits <TICKER>` and pass --splits, or the history "
                    "(split-adjusted prices x as-filed shares) may be off by the split ratio")
    out = {
        "ticker": a.ticker.upper(), "name": s.get("entity"), "cik": a.cik,
        "price": {"value": pmap[a.price_date], "date": a.price_date, "source": f"Market data: close from {os.path.basename(a.prices)}"},
        "shares": shares, "cash": balance("cash"), "short_term_investments": balance("short_term_investments"),
        "debt": debt, "equity": balance("equity"),
        **({"goodwill_and_intangibles": gwi} if gwi else {}),
        "ttm": {k: v for k, v in ttm.items() if v}, "prior_ttm": prior, "forward": {}, "splits": splits,
        "history": [], "notes": [], "todo": todo,
        "built": {"by": "valuation_compare.py build", "sec_mode": mode, "latest_quarter_end": end,
                  "stale": s.get("stale"), "missing": s.get("missing"), "splits_file": a.splits, "splits_cover": covers},
    }
    if a.history_quarters:
        rev_concept = flows.get("revenue", {}).get("concept")
        qs, _ = sec.quarters(facts, rev_concept) if rev_concept else ([], None)
        ends = [q["end"] for q in qs if q["end"] <= end][-(a.history_quarters + 1):-1] if qs else []
        conc = {k: [flows[k]["concept"]] for k in ("revenue", "operating_income", "net_income", "operating_cash_flow", "capex") if k in flows}
        if a.da_concepts:
            conc["d_and_a"] = a.da_concepts.split(",")
        elif "d_and_a" in flows:
            conc["d_and_a"] = [flows["d_and_a"]["concept"]]
        first_price = prices[0][0]
        if covers and ends and covers[0] > ends[0]:
            todo.append(f"splits: the splits file covers {covers[0]}..{covers[1]}, after the first history quarter {ends[0]}; "
                        "fetch a longer range")
        prev = None
        for qe in ends:
            px = [p for p in prices if p[0] <= qe]
            if not px or qe < first_price:
                continue
            row = {"date": qe, "price_date": px[-1][0], "price": px[-1][1]}
            shr = _dei_shares_after(sec, facts, qe)
            row["shares"] = shr["value"] if shr else None
            row["shares_as_of"] = shr["as_of"] if shr else None
            cash = sec.instant(facts, bal["cash"]["concept"], on=qe) if "cash" in bal else None
            sti = sec.instant(facts, bal["short_term_investments"]["concept"], on=qe) if "short_term_investments" in bal else None
            row["cash_sti"] = (cash["val"] + (sti["val"] if sti else 0)) if cash else None
            # same debt combo as the latest quarter, and every component present then must be present here
            d = _debt_at(sec, facts, qe, debt_combo, strict=bool(user_debt), required=debt_present) if debt_combo else None
            row["debt"] = d["value"] if d else None
            if d is None:
                todo.append(f"history {qe} debt: the combo used at {end} ({debt_combo}) is not complete at this date; left null")
            eq = sec.instant(facts, bal["equity"]["concept"], on=qe) if "equity" in bal else None
            row["equity"] = eq["val"] if eq else None
            for k, cs in conc.items():
                r = _flow_ttm_at(sec, facts, cs, qe, nonneg=k in NONNEG_FLOWS,
                                 level_ref_end=end if k in LEVEL_CHECKED_FLOWS else None)
                row[k] = r["value"] if r else None
                if r is None:
                    todo.append(f"history {qe} {k}: not derivable from {cs} (missing quarter, negative derived quarter, or a "
                                f"quarter above {LEVEL_MULT:g}x the latest level); left null")
            if row["shares"] and prev and prev["shares"]:
                cover = [x for x in splits if prev["shares_as_of"] < x["date"] <= row["shares_as_of"]]
                f = 1.0
                for x in cover:
                    f *= x["ratio"]
                r = row["shares"] / (prev["shares"] * f)
                if r > 1.4 or r < 1 / 1.4:
                    todo.append(f"history {qe} shares: x{r:.2f} versus {prev['date']} after known splits; check for a missing split")
            if row["shares"]:
                prev = row
            out["history"].append(row)
        out["history_note"] = ("quarter-end close from the prices CSV (split-adjusted, as Yahoo reports it), dei cover-page "
                               "shares as filed (shares_as_of; compare restates them for later splits in `splits`), balance "
                               "items at the quarter end, TTM flows as sums of 4 quarters; P/E on this basis = market cap / "
                               "TTM net income")
    return out


# ----------------------------------------------------------------------------- CLI

def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compare", help="compare two ticker input JSONs")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--allow-date-mismatch", action="store_true")
    c.add_argument("--fifth", choices=["auto", "forward_pe", "peg", "pb"], default="auto")
    c.add_argument("--out-md", default=None)
    c.add_argument("--out-json", default=None)
    c.add_argument("--chart", default=None, help="PNG path; drawn only if matplotlib imports")
    bp = sub.add_parser("build", help="build one ticker's input JSON from sec.py + a prices.py CSV")
    bp.add_argument("--ticker", required=True)
    bp.add_argument("--cik", required=True, type=int)
    bp.add_argument("--cache-dir", default=None)
    bp.add_argument("--prices", required=True, help="prices.py CSV (date, close, ...)")
    bp.add_argument("--price-date", required=True)
    bp.add_argument("--history-quarters", type=int, default=12)
    bp.add_argument("--da-concepts", default=None, help="comma-separated us-gaap concepts summed as D&A")
    bp.add_argument("--debt-concepts", default=None, help="comma-separated us-gaap instant concepts summed as debt")
    bp.add_argument("--splits", default=None, help="split events: a file from the `splits` subcommand, a JSON list or a date,ratio CSV")
    bp.add_argument("--out", required=True)
    sp = sub.add_parser("splits", help="save split events from Yahoo's chart endpoint to <out-dir>/<TICKER>_splits.json")
    sp.add_argument("tickers", nargs="+")
    sp.add_argument("--range", default="5y")
    sp.add_argument("--out-dir", default=".")
    a = p.parse_args(argv)
    try:
        if a.cmd == "splits":
            summary = []
            for tk in a.tickers:
                d = fetch_splits(tk, a.range)
                path = os.path.join(a.out_dir, f"{tk.upper()}_splits.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(d, f, ensure_ascii=False, indent=2)
                summary.append({"ticker": d["ticker"], "splits": d["splits"], "covers": d["covers"], "out": path,
                                "source": d["source"], "retrieved": d["retrieved"]})
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0
        if a.cmd == "build":
            res = build(a)
            with open(a.out, "w", encoding="utf-8") as f:
                json.dump(res, f, ensure_ascii=False, indent=2, allow_nan=False)
            print(json.dumps({"out": a.out, "todo": res["todo"], "ttm": {k: v["value"] for k, v in res["ttm"].items()},
                              "history_rows": len(res["history"])}, ensure_ascii=False, indent=2))
            return 0
        loads = []
        for path in (a.a, a.b):
            with open(path, encoding="utf-8-sig") as f:   # -sig: accept a BOM (PowerShell 5.1 / Notepad edits)
                loads.append(json.load(f))
        res = compare(loads[0], loads[1], a.allow_date_mismatch, a.fifth)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.chart:
        res["chart"] = chart(res, a.chart)
    text = json.dumps(res, ensure_ascii=False, indent=2, allow_nan=False)
    if a.out_json:
        with open(a.out_json, "w", encoding="utf-8") as f:
            f.write(text)
    if a.out_md:
        with open(a.out_md, "w", encoding="utf-8") as f:
            f.write(to_markdown(res))
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
