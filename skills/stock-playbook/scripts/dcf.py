#!/usr/bin/env python3
"""Five-year discounted cash flow (DCF) with sensitivity grids and a reverse DCF.

Usage:
    python dcf.py value --input mu_dcf.json --out-md mu_dcf_tables.md [--chart mu_dcf.png]
    python dcf.py value --input mu_dcf.json --cycle mu_cycle.json --cycle-items ebit,d_and_a,capex
    python dcf.py value --input mu_dcf.json --log ./stock-playbook/ledger.jsonl \
        --spy-ref-price 728.32 --spy-csv SPY_daily.csv --stock-csv MU_daily.csv --ref-source "Yahoo Finance daily close" \
        --model claude-opus-5-5
    python dcf.py cycle --revenue rev_old.json rev_new.json --item ebit=oi.json \
        --item d_and_a=da.json --item capex=capex.json [--years 10]
    python dcf.py beta --stock MU_daily.csv --bench SPY_daily.csv --months 60

value: input JSON (money in one unit, e.g. USD millions; shares in the matching unit,
e.g. millions, so equity / shares is a per-share figure). Rates are decimals (0.09, not 9).
Files may be UTF-8 with or without a BOM.
    {
      "ticker": "XYZ", "price": 50.0, "price_date": "2026-11-27",
      "units": {"money": "USD millions", "shares": "millions"},
      "case_name": "base",                                      # optional name of the top-level case
      "base_revenue": 1000, "base_revenue_label": "TTM to 2026-09-30 [S1]",
      "year_labels": ["Y1", "Y2", "Y3", "Y4", "Y5"],          # optional
      "growth": [0.10, 0.08, 0.06, 0.05, 0.04],                 # one per year
      "ebit_margin": 0.20,          # number or list; OR "ebitda_margin" (then EBIT = EBITDA - D&A)
      "da_pct": 0.05, "capex_pct": 0.06,                        # % of revenue, number or list
      "nwc_pct_incremental": 0.10,  # change in NWC = this x (revenue_t - revenue_t-1)
      "tax_rate": 0.21,
      "wacc": 0.09,                 # OR "capm": {"rf", "beta", "erp", "cost_of_debt",
                                    #   "weight_debt" | ("equity_value" and "debt_value"),
                                    #   "tax_rate" (optional, defaults to tax_rate)}
      "terminal_growth": 0.025, "exit_ev_ebitda": 10,           # exit multiple optional
      "mid_year": true,             # optional; default true (cash arrives through the year)
      "cash": 300, "debt": 200,
      "other_claims": [{"name": "customer deposits", "value": -50}],  # signed, added to equity
      "diluted_shares": 100,
      "sensitivity": {"wacc_step": 0.005, "wacc_span": 0.02,
                      "growth_values": [0.015, 0.02, 0.025, 0.03, 0.035, 0.04]},
      "margin_growth_grid": {"margin_shifts": [-0.05, 0, 0.05], "growth_shifts": [-0.05, 0, 0.05]},
      "reverse": {"low": -0.5, "high": 3.0},
      "cases": [{"name": "through-cycle margin", "overrides": {"ebit_margin": 0.25}}]
    }
    "cases" is optional. Each case is the top-level input with its overrides applied
    (shallow merge; overriding "wacc"/"capm" or "ebit_margin"/"ebitda_margin" drops the
    other one of the pair). The first case is the base case (the ledger reading uses it);
    the top-level input itself (named by "case_name", default "base") is the first case
    unless some entry of "cases" carries that name. Case names must be unique.
    --cycle <dcf.py cycle output> appends one more case whose overrides are the cycle
    summary's equal-weighted means for --cycle-items (ebit -> ebit_margin, ebitda ->
    ebitda_margin, d_and_a -> da_pct, capex -> capex_pct); the blocks used are recorded.

Formulas (t = 1..N, R0 = base_revenue):
    R_t = R_{t-1} (1 + g_t);  EBIT_t = R_t m_t  (or R_t e_t - D&A_t with EBITDA margin e_t)
    tax_t = tax_rate x max(EBIT_t, 0)      (no credit for losses; NOLs ignored)
    FCF_t = EBIT_t - tax_t + D&A_t - capex_t - nwc x (R_t - R_{t-1})
    discount factor DF_t = (1 + W)^-t, or (1 + W)^-(t - 0.5) with mid_year
    Terminal year N+1: R_N (1 + g) with year-N ratios; TV = FCF_{N+1} / (W - g), g < W
      enforced; discounted with DF at N (N - 0.5 with mid_year, because the flows it
      capitalises arrive mid-year too).
    Exit-multiple cross-check (a cross-check only; the grids and the reverse DCF are
      Gordon-based): TV_exit = multiple x EBITDA_N, a year-end-N value, discounted at N.
      Implied perpetual growth = the g at which the Gordon PV(TV) equals PV(TV_exit),
      with the Gordon terminal FCF recomputed at g exactly as above: with year-N ratios
      a = after-tax EBIT + D&A - capex per unit of revenue, R = R_N and
      K = TV_exit x (1 + W)^-(N - tv_exponent), g = (K W - R a) / (R (a - nwc) + K).
    Implied exit EV/EBITDA = Gordon TV moved to year-end N, TV x (1 + W)^(N - tv_exponent),
      divided by EBITDA_N (feeding it back as exit_ev_ebitda reproduces the Gordon value).
    EV = sum PV(FCF) + PV(TV);  equity = EV + cash - debt + sum(other_claims)
    value per share = equity / diluted shares.  TV share of EV > 75% is flagged (for the
    Gordon value and for the exit cross-check).
    CAPM: Ke = rf + beta x ERP; WACC = we Ke + wd Kd (1 - t), we = 1 - wd.
    Sensitivity: WACC base +/- span in steps x terminal growth values (cell n/a if g >= W).
    Margin x growth grid: shifts added to every year's margin and growth rate.
    Reverse DCF: bisection for the constant growth g_c (all N years) that makes value per
      share equal the price, every other input held fixed.
    Reading (ledger rule): value/price - 1 >= +15% bullish, <= -15% bearish, else neutral.

cycle: through-cycle ratios to revenue from sec.py --concept outputs (or JSON lists of
    {"end", "val"}). Quarters are grouped into consecutive four-quarter blocks counted
    back from the latest quarter (fiscal years if the latest quarter is a fiscal Q4).
    Prints each block's ratio, the equal-weighted mean of block ratios, the
    revenue-weighted ratio, median, min and max, the blocks each item used and missed,
    and a warning when items were averaged over different blocks.

beta: monthly beta of a stock versus a benchmark from two prices.py CSVs (adj_close at
    the last trading day of each month; the last row counts as its month's end, so the
    last month may be partial). Months must be consecutive. Also reports the OLS
    standard error se = sqrt((1 - rho^2) / (n - 2)) x sd_stock / sd_bench.

Outputs JSON to stdout. --out-md writes the tables as Markdown; --chart writes a PNG only
if matplotlib imports. Standard library only; deterministic; never fills missing data.
"""
import argparse
import copy
import csv
import datetime as dt
import json
import math
import os
import statistics
import subprocess
import sys

TV_SHARE_WARN = 0.75
BULL, BEAR = 0.15, -0.15
DEFAULT_G_VALUES = [0.015, 0.02, 0.025, 0.03, 0.035, 0.04]
CYCLE_KEYS = {"ebit": "ebit_margin", "ebitda": "ebitda_margin", "d_and_a": "da_pct", "capex": "capex_pct"}


def caveat(horizon=20):
    return (f"A DCF is a long-horizon valuation under stated assumptions. The {horizon}-trading-day "
            f"ledger horizon only makes it comparable with stock-signal calls; a DCF gap is not "
            f"expected to close in {horizon} days.")


CAVEAT = caveat(20)


class InputError(ValueError):
    pass


def _numlist(v, name, nonempty=True):
    if not isinstance(v, list) or (nonempty and not v):
        raise InputError(f"'{name}' must be a non-empty list of numbers")
    for i, x in enumerate(v):
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
            raise InputError(f"'{name}'[{i}] must be a finite number, got {x!r}")
    return [float(x) for x in v]


def _spec(cfg, key):
    s = cfg.get(key)
    if s is None:
        return None
    if not isinstance(s, dict):
        raise InputError(f"'{key}' must be a JSON object")
    return s


# ---------------------------------------------------------------- validation

def _num(cfg, key, lo=None, hi=None, required=True, default=None, lo_open=False):
    if key not in cfg or cfg[key] is None:
        if required:
            raise InputError(f"missing required input '{key}'")
        return default
    v = cfg[key]
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise InputError(f"'{key}' must be a finite number, got {v!r}")
    if lo is not None and (v <= lo if lo_open else v < lo):
        raise InputError(f"'{key}' = {v} is below the allowed minimum {lo}")
    if hi is not None and v > hi:
        raise InputError(f"'{key}' = {v} is above the allowed maximum {hi} (rates are decimals: 0.09, not 9)")
    return float(v)


def _path(cfg, key, n, lo=None, hi=None, required=True):
    if key not in cfg or cfg[key] is None:
        if required:
            raise InputError(f"missing required input '{key}'")
        return None
    v = cfg[key]
    vals = [v] * n if isinstance(v, (int, float)) and not isinstance(v, bool) else v
    if not isinstance(vals, list) or len(vals) != n:
        raise InputError(f"'{key}' must be a number or a list of {n} numbers (one per year)")
    out = []
    for i, x in enumerate(vals):
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
            raise InputError(f"'{key}'[{i}] must be a finite number, got {x!r}")
        if lo is not None and x < lo:
            raise InputError(f"'{key}'[{i}] = {x} is below {lo}")
        if hi is not None and x > hi:
            raise InputError(f"'{key}'[{i}] = {x} is above {hi} (rates are decimals)")
        out.append(float(x))
    return out


def compute_wacc(cfg, tax_rate):
    if cfg.get("wacc") is not None and cfg.get("capm") is not None:
        raise InputError("give either 'wacc' or 'capm', not both")
    if cfg.get("wacc") is not None:
        w = _num(cfg, "wacc", 0, 0.5, lo_open=True)
        return w, {"method": "given", "wacc": w}
    c = cfg.get("capm")
    if not isinstance(c, dict):
        raise InputError("missing discount rate: give 'wacc' or a 'capm' object")
    rf = _num(c, "rf", -0.05, 0.3)
    beta = _num(c, "beta", -3, 10)
    erp = _num(c, "erp", 0, 0.3)
    kd = _num(c, "cost_of_debt", 0, 0.5)
    t = _num(c, "tax_rate", 0, 0.99, required=False, default=tax_rate)
    if c.get("weight_debt") is not None:
        wd = _num(c, "weight_debt", 0, 1)
        wsrc = "given"
    elif c.get("equity_value") is not None and c.get("debt_value") is not None:
        e = _num(c, "equity_value", 0, lo_open=True)
        d = _num(c, "debt_value", 0)
        wd = d / (e + d)
        wsrc = f"debt_value / (equity_value + debt_value) = {d} / ({e} + {d})"
    else:
        raise InputError("capm needs 'weight_debt', or both 'equity_value' and 'debt_value'")
    ke = rf + beta * erp
    kd_at = kd * (1 - t)
    w = (1 - wd) * ke + wd * kd_at
    if not 0 < w <= 0.5:
        raise InputError(f"CAPM gives WACC = {w:.4f}, outside (0, 0.5]; check the inputs")
    return w, {"method": "CAPM", "rf": rf, "beta": beta, "erp": erp, "cost_of_equity": ke,
               "cost_of_debt_pretax": kd, "tax_rate": t, "cost_of_debt_after_tax": kd_at,
               "weight_debt": wd, "weight_equity": 1 - wd, "weights_from": wsrc, "wacc": w,
               "formula": "Ke = rf + beta x ERP; WACC = we x Ke + wd x Kd x (1 - t)"}


def normalize(cfg):
    if not isinstance(cfg, dict):
        raise InputError("input must be a JSON object")
    g = cfg.get("growth")
    if not isinstance(g, list) or not 1 <= len(g) <= 10:
        raise InputError("'growth' must be a list of 1-10 yearly growth rates (5 for the standard play)")
    n = len(g)
    m = {"n": n}
    m["base_revenue"] = _num(cfg, "base_revenue", 0, lo_open=True)
    m["growth"] = _path(cfg, "growth", n, lo=-0.95, hi=10)
    if (cfg.get("ebit_margin") is None) == (cfg.get("ebitda_margin") is None):
        raise InputError("give exactly one of 'ebit_margin' or 'ebitda_margin'")
    m["margin_kind"] = "ebit" if cfg.get("ebit_margin") is not None else "ebitda"
    m["margin"] = _path(cfg, m["margin_kind"] + "_margin", n, lo=-5, hi=1)
    m["da_pct"] = _path(cfg, "da_pct", n, lo=0, hi=1)
    m["capex_pct"] = _path(cfg, "capex_pct", n, lo=0, hi=2)
    m["nwc_pct"] = _num(cfg, "nwc_pct_incremental", -2, 2)
    m["tax_rate"] = _num(cfg, "tax_rate", 0, 0.99)
    m["wacc"], m["wacc_detail"] = compute_wacc(cfg, m["tax_rate"])
    m["g"] = _num(cfg, "terminal_growth", -0.1, 0.2)
    if m["g"] >= m["wacc"]:
        raise InputError(f"terminal_growth {m['g']} must be below WACC {m['wacc']:.4f} (Gordon growth needs g < WACC)")
    m["exit_mult"] = _num(cfg, "exit_ev_ebitda", 0, 200, required=False, lo_open=True)
    mid = cfg.get("mid_year", True)
    if not isinstance(mid, bool):
        raise InputError("'mid_year' must be true or false")
    m["mid_year"] = mid
    m["cash"] = _num(cfg, "cash", 0)
    m["debt"] = _num(cfg, "debt", 0)
    oc = cfg.get("other_claims") or []
    if not isinstance(oc, list) or any(not isinstance(x, dict) or "name" not in x or "value" not in x for x in oc):
        raise InputError("'other_claims' must be a list of {\"name\", \"value\"} objects (signed: negative reduces equity)")
    m["other_claims"] = [{"name": str(x["name"]), "value": _num(x, "value")} for x in oc]
    m["shares"] = _num(cfg, "diluted_shares", 0, lo_open=True)
    m["price"] = _num(cfg, "price", 0, required=False, lo_open=True)
    labels = cfg.get("year_labels") or [f"Y{i + 1}" for i in range(n)]
    if not isinstance(labels, list) or len(labels) != n:
        raise InputError(f"'year_labels' must be a list of {n} labels")
    m["labels"] = [str(x) for x in labels]
    lab = cfg.get("base_revenue_label")
    m["base_revenue_label"] = None if lab is None else str(lab)
    return m


# ---------------------------------------------------------------- core model

def project(m, wacc=None, g=None, growth=None, margin_shift=0.0, growth_shift=0.0):
    """Run the DCF. Returns a dict with the yearly table, terminal value and bridge."""
    W = m["wacc"] if wacc is None else wacc
    G = m["g"] if g is None else g
    if G >= W:
        raise InputError(f"terminal growth {G} must be below WACC {W}")
    n = m["n"]
    gr = [x + growth_shift for x in (growth if growth is not None else m["growth"])]
    mg = [x + margin_shift for x in m["margin"]]
    rows, prev, pv_sum = [], m["base_revenue"], 0.0
    for t in range(1, n + 1):
        rev = prev * (1 + gr[t - 1])
        da = rev * m["da_pct"][t - 1]
        if m["margin_kind"] == "ebit":
            ebit = rev * mg[t - 1]
            ebitda = ebit + da
        else:
            ebitda = rev * mg[t - 1]
            ebit = ebitda - da
        tax = m["tax_rate"] * max(ebit, 0.0)
        capex = rev * m["capex_pct"][t - 1]
        dnwc = m["nwc_pct"] * (rev - prev)
        fcf = ebit - tax + da - capex - dnwc
        expo = t - 0.5 if m["mid_year"] else t
        df = (1 + W) ** -expo
        pv = fcf * df
        pv_sum += pv
        rows.append({"year": t, "label": m["labels"][t - 1], "revenue": rev, "growth": gr[t - 1],
                     "ebitda": ebitda, "ebit": ebit, "ebit_margin": ebit / rev, "tax": tax, "nopat": ebit - tax,
                     "d_and_a": da, "capex": capex, "change_nwc": dnwc, "fcf": fcf,
                     "discount_exponent": expo, "discount_factor": df, "pv_fcf": pv})
        prev = rev
    # terminal year N+1 at growth G with year-N ratios
    rev1 = prev * (1 + G)
    da1 = rev1 * m["da_pct"][-1]
    ebit1 = rev1 * mg[-1] if m["margin_kind"] == "ebit" else rev1 * mg[-1] - da1
    fcf1 = ebit1 - m["tax_rate"] * max(ebit1, 0.0) + da1 - rev1 * m["capex_pct"][-1] - m["nwc_pct"] * (rev1 - prev)
    tv = fcf1 / (W - G)
    tv_expo = n - 0.5 if m["mid_year"] else n
    pv_tv = tv * (1 + W) ** -tv_expo
    ev = pv_sum + pv_tv
    others = sum(x["value"] for x in m["other_claims"])
    equity = ev + m["cash"] - m["debt"] + others
    vps = equity / m["shares"]
    ebitda_n = rows[-1]["ebitda"]
    out = {"wacc": W, "terminal_growth": G, "rows": rows, "sum_pv_fcf": pv_sum,
           "terminal": {"fcf_next_year": fcf1, "revenue_next_year": rev1, "tv": tv, "discount_exponent": tv_expo,
                        "pv_tv": pv_tv, "tv_share_of_ev": (pv_tv / ev) if ev > 0 else None,
                        "implied_exit_ev_ebitda": (tv * (1 + W) ** (n - tv_expo) / ebitda_n) if ebitda_n > 0 else None},
           "ev": ev, "cash": m["cash"], "debt": m["debt"], "other_claims": m["other_claims"],
           "equity_value": equity, "diluted_shares": m["shares"], "value_per_share": vps}
    if m["price"]:
        out["price"] = m["price"]
        out["value_to_price_minus_1"] = vps / m["price"] - 1
    return out


def exit_cross_check(m, base):
    if not m["exit_mult"]:
        return None
    W, n = base["wacc"], m["n"]
    ebitda_n = base["rows"][-1]["ebitda"]
    tv = m["exit_mult"] * ebitda_n
    pv_tv = tv * (1 + W) ** -n
    ev = base["sum_pv_fcf"] + pv_tv
    equity = ev + m["cash"] - m["debt"] + sum(x["value"] for x in m["other_claims"])
    # Gordon terminal FCF per unit of year-N revenue, before the NWC term (same as project())
    t = m["tax_rate"]
    e = m["margin"][-1] if m["margin_kind"] == "ebit" else m["margin"][-1] - m["da_pct"][-1]
    a = (e * (1 - t) if e > 0 else e) + m["da_pct"][-1] - m["capex_pct"][-1]
    R = base["rows"][-1]["revenue"]
    K = tv * (1 + W) ** -(n - base["terminal"]["discount_exponent"])  # exit TV as a Gordon-timed value
    den = R * (a - m["nwc_pct"]) + K
    implied_g = (K * W - R * a) / den if den != 0 else None
    note = None
    if implied_g is not None and not -1 < implied_g < W:
        note = f"no growth below WACC reproduces this exit value (solution {implied_g:.4f})"
        implied_g = None
    out = {"exit_ev_ebitda": m["exit_mult"], "ebitda_final_year": ebitda_n, "tv": tv, "discount_exponent": n,
           "pv_tv": pv_tv, "ev": ev, "tv_share_of_ev": (pv_tv / ev) if ev > 0 else None,
           "equity_value": equity, "value_per_share": equity / m["shares"],
           "implied_perpetual_growth": implied_g, "implied_growth_note": note,
           "implied_growth_formula": ("g at which the Gordon PV(TV) equals PV(TV_exit): g = (K W - R a) / (R (a - nwc) + K), "
                                      "R = R_N, a = after-tax EBIT + D&A - capex per unit of revenue (year-N ratios), "
                                      "K = TV_exit x (1 + W)^-(N - Gordon discount exponent)")}
    if m["price"]:
        out["value_to_price_minus_1"] = out["value_per_share"] / m["price"] - 1
    return out


def wacc_growth_grid(m, spec):
    spec = spec or {}
    step = _num(spec, "wacc_step", 0, 0.1, required=False, default=0.005, lo_open=True)
    span = _num(spec, "wacc_span", 0, 0.2, required=False, default=0.02)
    if span / step > 50:
        raise InputError("sensitivity wacc_span / wacc_step gives more than 101 rows")
    gv = _numlist(spec["growth_values"], "growth_values") if spec.get("growth_values") is not None else DEFAULT_G_VALUES
    k = int(round(span / step))
    waccs = [round(m["wacc"] + i * step, 10) for i in range(-k, k + 1)]
    gs = sorted(set([round(x, 10) for x in gv] + [round(m["g"], 10)]))
    cells = []
    for w in waccs:
        row = []
        for gv in gs:
            row.append(None if (w <= 0 or gv >= w) else project(m, wacc=w, g=gv)["value_per_share"])
        cells.append(row)
    return {"rows_wacc": waccs, "cols_terminal_growth": gs, "value_per_share": cells,
            "note": "n/a where terminal growth >= WACC"}


def margin_growth_grid(m, spec):
    if spec is None:
        return None
    ms = _numlist(spec["margin_shifts"], "margin_shifts") if spec.get("margin_shifts") is not None \
        else [-0.05, -0.025, 0, 0.025, 0.05]
    gs = _numlist(spec["growth_shifts"], "growth_shifts") if spec.get("growth_shifts") is not None \
        else [-0.05, -0.025, 0, 0.025, 0.05]
    cells = []
    for dm in ms:
        row = []
        for dg in gs:
            if max(x + dm for x in m["margin"]) > 1 or min(x + dg for x in m["growth"]) <= -0.95:
                row.append(None)
            else:
                row.append(project(m, margin_shift=dm, growth_shift=dg)["value_per_share"])
        cells.append(row)
    return {"rows_margin_shift": ms, "cols_growth_shift": gs, "value_per_share": cells,
            "margin_kind": m["margin_kind"],
            "note": ("shifts are added to every year's margin / growth; n/a where a margin would exceed 100% "
                     "or a growth rate would be at or below -95%")}


def reverse_dcf(m, spec):
    if not m["price"]:
        return {"status": "skipped: no price given"}
    spec = spec or {}
    lo = _num(spec, "low", required=False, default=-0.5)
    hi = _num(spec, "high", required=False, default=3.0)
    if not -0.95 < lo < hi <= 10:
        raise InputError("reverse bracket needs -0.95 < low < high <= 10")
    n, P = m["n"], m["price"]

    def f(gc):
        return project(m, growth=[gc] * n)["value_per_share"] - P

    def solved(gc, it, note=None):
        return {"status": "solved", "implied_constant_growth": gc, "iterations": it,
                "implied_final_year_revenue": m["base_revenue"] * (1 + gc) ** n,
                "assumed_path_cagr": (math.prod(1 + x for x in m["growth"])) ** (1 / n) - 1, "note": note}

    samples = [lo + (hi - lo) * i / 60 for i in range(61)]
    vals = [f(x) for x in samples]
    monotone = all(b >= a for a, b in zip(vals, vals[1:])) or all(b <= a for a, b in zip(vals, vals[1:]))
    flo, fhi = vals[0], vals[-1]
    base = {"bracket": [lo, hi], "value_per_share_at_low": flo + P, "value_per_share_at_high": fhi + P,
            "monotone_in_bracket": monotone, "price": P,
            "holds_fixed": "margins, D&A %, capex %, NWC %, tax, WACC, terminal growth, net cash, shares"}
    multi = None if monotone else "value is not monotone in growth inside the bracket; another root may exist"
    if flo == 0:
        return {**base, **solved(lo, 0, multi)}
    if fhi == 0:
        return {**base, **solved(hi, 0, multi)}
    if (flo > 0) == (fhi > 0):
        return {**base, "status": f"no solution in [{lo}, {hi}]: the price is outside the value range of that bracket"}
    a, b, fa, it = lo, hi, flo, 0
    while it < 200 and b - a > 1e-9:
        it += 1
        c = (a + b) / 2
        fc = f(c)
        if fc == 0:
            a = b = c
            break
        if (fc > 0) == (fa > 0):
            a, fa = c, fc
        else:
            b = c
    return {**base, **solved((a + b) / 2, it, multi)}


def reading_rule(upside):
    if upside is None:
        return None
    return "bullish" if upside >= BULL else "bearish" if upside <= BEAR else "neutral"


def run_case(cfg, name, source=None):
    m = normalize(cfg)
    sens, mgrid, rev = _spec(cfg, "sensitivity"), _spec(cfg, "margin_growth_grid"), _spec(cfg, "reverse")
    base = project(m)
    warnings = []
    share = base["terminal"]["tv_share_of_ev"]
    if share is None:
        warnings.append("EV is not positive; the TV share and the per-share value are not meaningful")
    elif share > TV_SHARE_WARN:
        warnings.append(f"terminal value is {share:.1%} of EV (> 75%): the result rests mostly on the terminal assumptions")
    xc = exit_cross_check(m, base)
    if xc and xc["tv_share_of_ev"] is not None and xc["tv_share_of_ev"] > TV_SHARE_WARN:
        warnings.append(f"exit-multiple cross-check: terminal value is {xc['tv_share_of_ev']:.1%} of EV (> 75%)")
    if base["terminal"]["fcf_next_year"] <= 0:
        warnings.append("terminal-year FCF is not positive, so the Gordon terminal value is negative or zero")
    if base["equity_value"] <= 0:
        warnings.append("equity value is not positive under these assumptions")
    if any(r["fcf"] < 0 for r in base["rows"]):
        warnings.append("at least one forecast year has negative FCF")
    out = {"case": name, "margin_kind": m["margin_kind"], "mid_year": m["mid_year"], "wacc_detail": m["wacc_detail"],
           "inputs_used": {k: m[k] for k in ("base_revenue", "base_revenue_label", "growth", "margin", "da_pct",
                                             "capex_pct", "nwc_pct", "tax_rate", "g", "exit_mult", "labels")},
           "base": base, "exit_multiple_cross_check": xc,
           "sensitivity_wacc_x_terminal_growth": wacc_growth_grid(m, sens),
           "sensitivity_margin_x_growth": margin_growth_grid(m, mgrid),
           "reverse_dcf": reverse_dcf(m, rev), "warnings": warnings}
    if source is not None:
        out["case_source"] = source
    return out


PAIRS = (("capm", "wacc"), ("ebit_margin", "ebitda_margin"))


def run(cfg):
    if not isinstance(cfg, dict):
        raise InputError("input must be a JSON object")
    cases = cfg.get("cases")
    top = {k: v for k, v in cfg.items() if k != "cases"}
    first = str(cfg.get("case_name", "base"))
    if not cases:
        specs = [(first, top, None)]
    else:
        if not isinstance(cases, list) or any(not isinstance(c, dict) or "name" not in c for c in cases):
            raise InputError("'cases' must be a list of {\"name\", \"overrides\"} objects")
        names = [str(c["name"]) for c in cases]
        if len(set(names)) != len(names):
            raise InputError(f"case names must be unique, got {names}")
        specs = [] if first in names else [(first, top, None)]
        for c in cases:
            ov = c.get("overrides") or {}
            if not isinstance(ov, dict):
                raise InputError(f"case '{c['name']}': 'overrides' must be a JSON object")
            merged = copy.deepcopy(top)
            merged.update(ov)
            for x, y in PAIRS:
                if x in ov and y not in ov:
                    merged.pop(y, None)
                if y in ov and x not in ov:
                    merged.pop(x, None)
            specs.append((str(c["name"]), merged, c.get("source")))
    results = []
    for name, c, src in specs:
        try:
            results.append(run_case(c, name, src))
        except InputError as e:
            raise InputError(f"case '{name}': {e}")
    b = results[0]["base"]
    up = b.get("value_to_price_minus_1")
    return {"ticker": cfg.get("ticker"), "price": cfg.get("price"), "price_date": cfg.get("price_date"),
            "units": cfg.get("units"), "wording": "value under these assumptions (not fair value, not a target)",
            "cases": results,
            "ledger_reading": {"rule": "value/price - 1 >= +15% bullish, <= -15% bearish, else neutral (base case)",
                               "base_case": results[0]["case"], "value_to_price_minus_1": up,
                               "reading": reading_rule(up), "default_horizon_trading_days": 20, "caveat": CAVEAT}}


def cycle_case(cycle_path, items=("ebit", "d_and_a", "capex"), stat="equal_weighted_mean"):
    """Build a case dict from a dcf.py cycle output file."""
    with open(cycle_path, encoding="utf-8-sig") as f:
        d = json.load(f)
    summ = d.get("summary") if isinstance(d, dict) else None
    if not isinstance(summ, dict):
        raise InputError(f"{cycle_path}: not a dcf.py cycle output (no 'summary')")
    if "ebit" in items and "ebitda" in items:
        raise InputError("--cycle-items: give ebit or ebitda, not both")
    ov, used = {}, {}
    for it in items:
        if it not in CYCLE_KEYS:
            raise InputError(f"--cycle-items: unknown item '{it}' (use {', '.join(CYCLE_KEYS)})")
        s = summ.get(it)
        if not s or not s.get("blocks_used") or s.get(stat) is None:
            raise InputError(f"{cycle_path}: no usable '{it}' ratio in the cycle summary")
        ov[CYCLE_KEYS[it]] = s[stat]
        used[it] = {k: s.get(k) for k in ("blocks_used", "blocks_total", "window", "blocks_used_ends", "missing_blocks")}
    wins = [u["window"] for u in used.values() if u.get("window")]
    span = f"{min(w[0] for w in wins)}..{max(w[1] for w in wins)}" if wins else "cycle"
    return {"name": f"through-cycle ratios ({span}, {stat.replace('_', '-')})", "overrides": ov,
            "source": {"file": os.path.abspath(cycle_path), "statistic": stat, "items": used,
                       "warnings": d.get("warnings", [])}}


# ---------------------------------------------------------------- cycle helper

def _load_series(path):
    with open(path, encoding="utf-8-sig") as f:
        d = json.load(f)
    q = d.get("quarters") if isinstance(d, dict) else d
    if not isinstance(q, list):
        raise InputError(f"{path}: expected sec.py --concept output or a list of {{end, val}}")
    out = {}
    for x in q:
        if "end" not in x or "val" not in x:
            raise InputError(f"{path}: every entry needs 'end' and 'val'")
        out[x["end"]] = {"val": float(x["val"]), "start": x.get("start")}
    return out


def _merge(paths):
    merged, conflicts = {}, []
    for p in paths:
        for end, v in _load_series(p).items():
            if end in merged and abs(merged[end]["val"] - v["val"]) > 0.005 * max(abs(v["val"]), 1):
                conflicts.append(f"{end}: {merged[end]['val']} vs {v['val']} ({os.path.basename(p)} kept)")
            merged[end] = v
    return merged, conflicts


def cycle(revenue_paths, items, years=None):
    rev, conflicts = _merge(revenue_paths)
    if len(rev) < 4:
        raise InputError("need at least four quarters of revenue")
    ends = sorted(rev)
    # walk back from the latest quarter while quarters are consecutive
    seq = [ends[-1]]
    for e in reversed(ends[:-1]):
        gap = (dt.date.fromisoformat(seq[-1]) - dt.date.fromisoformat(e)).days
        if not 75 <= gap <= 105:
            break
        seq.append(e)
    seq.reverse()
    nblocks = len(seq) // 4
    blocks = [seq[len(seq) - 4 * (i + 1): len(seq) - 4 * i] for i in range(nblocks)][::-1]
    if years:
        blocks = blocks[-years:]
    series = {}
    for name, paths in items.items():
        series[name], c = _merge(paths)
        conflicts += [f"{name} {x}" for x in c]
    table = []
    for b in blocks:
        r = sum(rev[e]["val"] for e in b)
        row = {"first_quarter_end": b[0], "last_quarter_end": b[-1], "revenue": r}
        for name, s in series.items():
            if all(e in s for e in b):
                v = sum(s[e]["val"] for e in b)
                row[name] = v
                row[name + "_pct"] = v / r if r else None
            else:
                row[name] = row[name + "_pct"] = None
        table.append(row)
    summary, sets = {}, {}
    for name in series:
        used = [x for x in table if x[name + "_pct"] is not None]
        ratios = [x[name + "_pct"] for x in used]
        missing = [x["last_quarter_end"] for x in table if x[name + "_pct"] is None]
        sets[name] = tuple(x["last_quarter_end"] for x in used)
        if not ratios:
            summary[name] = {"blocks_used": 0, "blocks_total": len(table), "missing_blocks": missing}
            continue
        summary[name] = {"blocks_used": len(used), "blocks_total": len(table),
                         "equal_weighted_mean": statistics.fmean(ratios),
                         "revenue_weighted": sum(x[name] for x in used) / sum(x["revenue"] for x in used),
                         "median": statistics.median(ratios), "min": min(ratios), "max": max(ratios),
                         "window": [used[0]["first_quarter_end"], used[-1]["last_quarter_end"]],
                         "window_contiguous": not missing or all(e < used[0]["last_quarter_end"] or e > used[-1]["last_quarter_end"] for e in missing),
                         "blocks_used_ends": list(sets[name]), "missing_blocks": missing}
    warnings = []
    for name, s in summary.items():
        if s.get("missing_blocks"):
            warnings.append(f"{name}: {len(s['missing_blocks'])} of {s['blocks_total']} blocks missing "
                            f"(block ends {', '.join(s['missing_blocks'])}); its window is not fully covered")
    if len(set(sets.values())) > 1:
        warnings.append("items were averaged over different blocks (" +
                        ", ".join(f"{k} {len(v)}" for k, v in sets.items()) +
                        "); ratios combined from them (e.g. EBIT + D&A) mix periods")
    return {"blocks": table, "summary": summary, "warnings": warnings, "conflicts": conflicts,
            "consecutive_quarters": len(seq), "earliest_quarter_used": blocks[0][0] if blocks else None,
            "note": ("Blocks are four consecutive quarters counted back from the latest quarter. The equal-weighted "
                     "mean gives each year the same weight; the revenue-weighted ratio lets boom years dominate.")}


# ---------------------------------------------------------------- beta helper

def _month_ends(path, end=None):
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows or "date" not in rows[0]:
        raise InputError(f"{path}: expected a CSV with date and adj_close (or close) columns")
    col = "adj_close" if "adj_close" in rows[0] else "close"
    me = {}
    for r in rows:
        if end and r["date"] > end:
            continue
        if r.get(col) in (None, ""):
            continue
        me[r["date"][:7]] = (r["date"], float(r[col]))
    return me


def beta(stock_csv, bench_csv, months=60, end=None):
    s, b = _month_ends(stock_csv, end), _month_ends(bench_csv, end)
    keys = sorted(set(s) & set(b))
    if len(keys) < months + 1:
        raise InputError(f"need {months + 1} common month-ends, found {len(keys)}")
    keys = keys[-(months + 1):]

    def nxt(k):
        y, mo = int(k[:4]), int(k[5:7])
        return f"{y + mo // 12}-{mo % 12 + 1:02d}"

    for k1, k2 in zip(keys, keys[1:]):
        if nxt(k1) != k2:
            raise InputError(f"month gap between {k1} and {k2}: one series lacks a month-end; "
                             f"each monthly return must span one calendar month")
    rs = [s[k2][1] / s[k1][1] - 1 for k1, k2 in zip(keys, keys[1:])]
    rb = [b[k2][1] / b[k1][1] - 1 for k1, k2 in zip(keys, keys[1:])]
    ms, mb = statistics.fmean(rs), statistics.fmean(rb)
    cov = sum((x - ms) * (y - mb) for x, y in zip(rs, rb)) / (months - 1)
    var = sum((y - mb) ** 2 for y in rb) / (months - 1)
    vs = statistics.variance(rs)
    if var == 0 or vs == 0:
        raise InputError("a return series has zero variance; beta is undefined")
    corr = cov / math.sqrt(var * vs)
    bt = cov / var
    se = math.sqrt(max(1 - corr ** 2, 0.0) / (months - 2)) * math.sqrt(vs / var) if months > 2 else None
    return {"beta": bt, "beta_standard_error": se, "correlation": corr, "months": months,
            "first_month_end": s[keys[0]][0], "last_month_end": s[keys[-1]][0],
            "method": "simple monthly returns on adj_close at each month's last trading day; beta = cov / var (sample)",
            "note": ("the last observation is the latest row, so the last month may be partial; "
                     "se = sqrt((1 - rho^2) / (n - 2)) x sd_stock / sd_bench (OLS slope standard error)")}


# ---------------------------------------------------------------- output

def _fm(x, nd=None):
    if x is None:
        return "n/a"
    if nd is None:
        nd = 2 if abs(x) < 100 else 0
    return f"{x:,.{nd}f}"


def _fp(x, nd=1):
    return "n/a" if x is None else f"{x * 100:.{nd}f}%"


def to_markdown(res):
    L = [f"# DCF tables: {res.get('ticker') or ''} (value under these assumptions)", ""]
    u = res.get("units") or {}
    if u:
        L.append(f"Units: money in {u.get('money', '?')}, shares in {u.get('shares', '?')}; per-share values in currency units.")
        L.append("")
    for c in res["cases"]:
        b = c["base"]
        iu = c["inputs_used"]
        L += [f"## Case: {c['case']}", "", f"WACC {_fp(b['wacc'], 2)} ({c['wacc_detail']['method']}), terminal growth {_fp(b['terminal_growth'], 2)}, "
              f"{'mid-year' if c['mid_year'] else 'end-year'} discounting, margin input: {c['margin_kind'].upper()}.", "",
              f"Base revenue {_fm(iu['base_revenue'])}" + (f" ({iu['base_revenue_label']})" if iu.get("base_revenue_label") else "") + ".", ""]
        cs = c.get("case_source")
        if isinstance(cs, dict) and cs.get("file"):
            L += [f"Case built from {os.path.basename(cs['file'])} ({cs.get('statistic')}): " + "; ".join(
                f"{k} {v.get('blocks_used')}/{v.get('blocks_total')} blocks" for k, v in (cs.get("items") or {}).items()) + ".", ""]
        wd = c["wacc_detail"]
        if wd["method"] == "CAPM":
            L += ["| CAPM item | Value |", "| --- | --- |", f"| Risk-free rate | {_fp(wd['rf'], 2)} |", f"| Beta | {wd['beta']:.2f} |",
                  f"| Equity risk premium | {_fp(wd['erp'], 2)} |", f"| Cost of equity | {_fp(wd['cost_of_equity'], 2)} |",
                  f"| Cost of debt (pre-tax / after-tax) | {_fp(wd['cost_of_debt_pretax'], 2)} / {_fp(wd['cost_of_debt_after_tax'], 2)} |",
                  f"| Weights equity / debt | {_fp(wd['weight_equity'], 2)} / {_fp(wd['weight_debt'], 2)} |", f"| WACC | {_fp(wd['wacc'], 2)} |", ""]
        hdr = "| Item | " + " | ".join(r["label"] for r in b["rows"]) + " |"
        L += [hdr, "| --- |" + " --- |" * len(b["rows"])]
        for key, lab, pct in [("revenue", "Revenue", False), ("growth", "Growth", True), ("ebit", "EBIT", False),
                              ("ebit_margin", "EBIT margin", True), ("tax", "Tax", False), ("d_and_a", "D&A", False),
                              ("capex", "Capex", False), ("change_nwc", "Change in NWC", False), ("fcf", "FCF", False),
                              ("discount_factor", "Discount factor", None), ("pv_fcf", "PV of FCF", False)]:
            vals = [(_fp(r[key]) if pct else f"{r[key]:.4f}" if pct is None else _fm(r[key])) for r in b["rows"]]
            L.append(f"| {lab} | " + " | ".join(vals) + " |")
        t = b["terminal"]
        L += ["", "| Bridge | Value |", "| --- | --- |", f"| Sum of PV of FCF | {_fm(b['sum_pv_fcf'])} |",
              f"| Terminal FCF (year N+1) | {_fm(t['fcf_next_year'])} |", f"| Terminal value (Gordon) | {_fm(t['tv'])} |",
              f"| PV of terminal value | {_fm(t['pv_tv'])} |", f"| TV share of EV | {_fp(t['tv_share_of_ev'])} |",
              f"| Implied exit EV/EBITDA (TV at year-end N) | {_fm(t['implied_exit_ev_ebitda'], 1)}{'' if t['implied_exit_ev_ebitda'] is None else 'x'} |",
              f"| Enterprise value | {_fm(b['ev'])} |",
              f"| + Cash and investments | {_fm(b['cash'])} |", f"| - Debt | {_fm(b['debt'])} |"]
        for o in b["other_claims"]:
            L.append(f"| {'+' if o['value'] >= 0 else '-'} {o['name']} | {_fm(abs(o['value']))} |")
        L += [f"| Equity value | {_fm(b['equity_value'])} |", f"| Diluted shares | {_fm(b['diluted_shares'])} |",
              f"| **Value per share under these assumptions** | **{_fm(b['value_per_share'], 2)}** |"]
        if "price" in b:
            L += [f"| Price | {_fm(b['price'], 2)} |", f"| Value / price - 1 | {_fp(b['value_to_price_minus_1'])} |"]
        L.append("")
        x = c["exit_multiple_cross_check"]
        if x:
            L += [f"Exit-multiple cross-check ({x['exit_ev_ebitda']}x final-year EBITDA {_fm(x['ebitda_final_year'])}): TV {_fm(x['tv'])}, "
                  f"EV {_fm(x['ev'])}, value per share {_fm(x['value_per_share'], 2)}"
                  + (f" ({_fp(x.get('value_to_price_minus_1'))} vs price)" if x.get("value_to_price_minus_1") is not None else "")
                  + f", TV share {_fp(x['tv_share_of_ev'])}, implied perpetual growth {_fp(x['implied_perpetual_growth'], 2)}"
                  + (f" ({x['implied_growth_note']})" if x.get("implied_growth_note") else "") + ".", ""]
        s = c["sensitivity_wacc_x_terminal_growth"]
        L += ["Value per share: WACC (rows) x terminal growth (columns)", "",
              "| WACC \\ g | " + " | ".join(_fp(g, 1) for g in s["cols_terminal_growth"]) + " |",
              "| --- |" + " --- |" * len(s["cols_terminal_growth"])]
        for w, row in zip(s["rows_wacc"], s["value_per_share"]):
            L.append(f"| {_fp(w, 2)} | " + " | ".join(_fm(v, 0) if v is not None and abs(v) >= 100 else _fm(v) for v in row) + " |")
        L.append("")
        mg = c["sensitivity_margin_x_growth"]
        if mg:
            L += [f"Value per share: {mg['margin_kind'].upper()} margin shift (rows) x revenue growth shift (columns), pp added to every year", "",
                  "| Margin \\ growth | " + " | ".join(f"{d * 100:+.1f}pp" for d in mg["cols_growth_shift"]) + " |",
                  "| --- |" + " --- |" * len(mg["cols_growth_shift"])]
            for d, row in zip(mg["rows_margin_shift"], mg["value_per_share"]):
                L.append(f"| {d * 100:+.1f}pp | " + " | ".join(_fm(v, 0) if v is not None and abs(v) >= 100 else _fm(v) for v in row) + " |")
            L.append("")
        r = c["reverse_dcf"]
        if r.get("status") == "solved":
            L += [f"Reverse DCF: the price {_fm(r['price'], 2)} equals the value under these assumptions at a constant "
                  f"{_fp(r['implied_constant_growth'], 2)} yearly revenue growth for {len(b['rows'])} years "
                  f"(assumed path CAGR {_fp(r['assumed_path_cagr'], 2)}; final-year revenue {_fm(r['implied_final_year_revenue'])}).", ""]
        else:
            L += [f"Reverse DCF: {r.get('status')}.", ""]
        if r.get("note"):
            L += [f"Reverse DCF note: {r['note']}.", ""]
        for w in c["warnings"]:
            L.append(f"- Warning: {w}")
        if c["warnings"]:
            L.append("")
    lr = res["ledger_reading"]
    L += [f"Ledger rule reading (base case '{lr['base_case']}'): {lr['reading']} "
          f"(value / price - 1 = {_fp(lr['value_to_price_minus_1'])}). {lr['caveat']}", ""]
    return "\n".join(L)


def chart(res, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return "matplotlib not available; no chart written"
    c = res["cases"][0]
    b = c["base"]
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    labels = [r["label"] for r in b["rows"]] + ["TV"]
    ax[0].bar(labels, [r["pv_fcf"] for r in b["rows"]] + [b["terminal"]["pv_tv"]], color="#4C78A8")
    ax[0].set_title(f"{res.get('ticker') or ''} {c['case']}: PV of FCF and terminal value")
    s = c["sensitivity_wacc_x_terminal_growth"]
    for j, g in enumerate(s["cols_terminal_growth"]):
        ax[1].plot([w * 100 for w in s["rows_wacc"]], [row[j] for row in s["value_per_share"]], marker="o", label=f"g {g * 100:.1f}%")
    if res.get("price"):
        ax[1].axhline(res["price"], color="grey", linestyle="--", label="price")
    ax[1].set_xlabel("WACC %")
    ax[1].set_title("Value per share under these assumptions")
    ax[1].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    return f"chart written to {path}"


def _close_on(path, date):
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r.get("date") == date and r.get("close") not in (None, ""):
                return float(r["close"])
    return None


def log_reading(res, a):
    lr = res["ledger_reading"]
    if lr["reading"] is None:
        raise InputError("--log needs a price in the input")
    if a.spy_ref_price is None or not res.get("price_date"):
        raise InputError("--log needs --spy-ref-price and a price_date in the input (log only verified closes)")
    checked = []
    for flag, path, want, what in (("--spy-csv", a.spy_csv, a.spy_ref_price, "SPY"),
                                   ("--stock-csv", a.stock_csv, res["price"], res.get("ticker") or "stock")):
        if not path:
            raise InputError(f"--log needs {flag} so the {what} reference close can be verified "
                             "(common.md §7: log only verified closes)")
        close = _close_on(path, res["price_date"])
        if close is None:
            raise InputError(f"{flag}: no close on {res['price_date']} in {path}")
        if abs(close - want) > 0.01:
            raise InputError(f"{flag}: {what} close on {res['price_date']} is {close:.4f}, not {want} (tolerance 0.01)")
        checked.append(f"{what} close {close:.2f} on {res['price_date']} matches {os.path.basename(path)}")
    b = res["cases"][0]
    detail = {"base_case": b["case"], "base_value_per_share": round(b["base"]["value_per_share"], 4),
              "value_to_price_minus_1": round(lr["value_to_price_minus_1"], 4), "wacc": round(b["base"]["wacc"], 6),
              "terminal_growth": b["base"]["terminal_growth"],
              "reverse_dcf_growth": b["reverse_dcf"].get("implied_constant_growth"), "caveat": caveat(a.horizon),
              "reference_closes_checked": checked}
    here = os.path.dirname(os.path.abspath(__file__))
    cmd = [sys.executable, os.path.join(here, "ledger.py"), "log", "--ledger", a.log, "--module", "dcf",
           "--ticker", res.get("ticker") or "", "--reading", lr["reading"], "--horizon", str(a.horizon),
           "--ref-date", res["price_date"], "--ref-price", str(res["price"]), "--spy-ref-price", str(a.spy_ref_price),
           "--detail", json.dumps(detail)]
    if a.ref_source:
        cmd += ["--ref-source", a.ref_source]
    if a.model:
        cmd += ["--model", a.model]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        raise InputError(f"ledger.py failed: {p.stderr.strip()}")
    return json.loads(p.stdout)


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("value", help="run the DCF")
    v.add_argument("--input", required=True)
    v.add_argument("--out", "--out-json", dest="out", help="also write the JSON result here (UTF-8, no BOM)")
    v.add_argument("--out-md", help="write the result tables as Markdown")
    v.add_argument("--chart", help="write a PNG chart (only if matplotlib is installed)")
    v.add_argument("--log", metavar="LEDGER", help="log the base-case reading to this ledger (ledger.py)")
    v.add_argument("--cycle", help="dcf.py cycle output: append a through-cycle case built from it")
    v.add_argument("--cycle-items", default="ebit,d_and_a,capex",
                   help="comma list of cycle items to use (ebit|ebitda, d_and_a, capex); default ebit,d_and_a,capex")
    v.add_argument("--spy-ref-price", type=float)
    v.add_argument("--spy-csv", help="prices.py CSV for SPY: --log checks --spy-ref-price against its close on price_date")
    v.add_argument("--stock-csv", help="prices.py CSV for the ticker: --log checks the input price against it")
    v.add_argument("--ref-source")
    v.add_argument("--model")
    v.add_argument("--horizon", type=int, default=20)
    c = sub.add_parser("cycle", help="through-cycle ratios to revenue")
    c.add_argument("--revenue", nargs="+", required=True, help="sec.py --concept outputs; later files win on overlap")
    c.add_argument("--item", action="append", default=[], help="name=file[,file2] (e.g. ebit=oi.json)")
    c.add_argument("--years", type=int, default=None, help="use only the latest N four-quarter blocks")
    c.add_argument("--out", "--out-json", dest="out")
    bt = sub.add_parser("beta", help="monthly beta versus a benchmark")
    bt.add_argument("--stock", required=True)
    bt.add_argument("--bench", required=True)
    bt.add_argument("--months", type=int, default=60)
    bt.add_argument("--end", default=None)
    bt.add_argument("--out", "--out-json", dest="out")
    a = p.parse_args(argv)
    try:
        if a.cmd == "value":
            with open(a.input, encoding="utf-8-sig") as f:
                cfg = json.load(f)
            if a.cycle:
                if not isinstance(cfg, dict):
                    raise InputError("input must be a JSON object")
                cc = cycle_case(a.cycle, tuple(x.strip() for x in a.cycle_items.split(",") if x.strip()))
                cfg = dict(cfg, cases=list(cfg.get("cases") or []) + [cc])
            res = run(cfg)
            res["input_file"] = os.path.abspath(a.input)
            if a.out_md:
                with open(a.out_md, "w", encoding="utf-8") as f:
                    f.write(to_markdown(res))
                res["markdown_written"] = a.out_md
            if a.chart:
                res["chart"] = chart(res, a.chart)
            if a.log:
                res["ledger_entry"] = log_reading(res, a)
        elif a.cmd == "cycle":
            items = {}
            for it in a.item:
                if "=" not in it:
                    raise InputError("--item must look like name=file.json")
                k, fs = it.split("=", 1)
                items[k] = fs.split(",")
            res = cycle(a.revenue, items, a.years)
        else:
            res = beta(a.stock, a.bench, a.months, a.end)
    except (InputError, FileNotFoundError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except (ValueError, TypeError, KeyError, AttributeError) as e:  # backstop: malformed input not caught above
        print(f"error: malformed input ({type(e).__name__}: {e})", file=sys.stderr)
        return 2
    text = json.dumps(res, ensure_ascii=False, indent=2)
    if getattr(a, "out", None):
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
