#!/usr/bin/env python3
"""Rate-shock simulator: how higher interest rates change a company's interest bill,
interest coverage, free cash flow and leverage, tranche by tranche.

Usage:
    python rate_shock.py inputs.json
    python rate_shock.py inputs.json --shocks-bp 100,200,300 --horizon-years 3 \
        --out-md result.md --out result.json --chart shock.png
    python rate_shock.py inputs.json --refi-rate 0.095      # one refinancing rate for all maturing debt

Input (JSON, UTF-8). Either one company object, a list of them, or
{"companies": [...], "scenarios": {...}}. Every amount is in the company's own
"units" (for example "USD millions"); every rate is a DECIMAL (0.0575 = 5.75%).

    {
      "scenarios": {"shocks_bp": [100, 200, 300], "horizon_years": 3},   # optional; CLI overrides
      "companies": [{
        "name": "EXAMPLE", "units": "USD millions", "as_of": "2026-09-30",
        "reference_rate": {"name": "SOFR", "value": 0.039, "as_of": "2026-09-30", "source": "S3"},
        "tranches": [
          {"name": "Term loan B", "type": "floating", "principal": 600.0,
           "spread": 0.0375, "csa": 0.0011, "floor": 0.0075, "maturity": "2028-04-30",
           "hedges": [{"kind": "cap", "notional": 200.0, "strike": 0.0275,
                       "start": "2026-07-31", "end": "2027-07-30", "strike_basis": "index"}],
           "repayments": [{"date": "2026-12-31", "amount": 30.0}],
           "refi_spread": 0.0575, "at_maturity": "refinance", "source": "S1"},
          {"name": "Senior notes", "type": "fixed", "principal": 300.0, "coupon": 0.06,
           "maturity": "2027-06-15", "market_yield": 0.08, "source": "S1"}
        ],
        "revolver": {"capacity": 100.0, "drawn": 0.0, "commitment_fee": 0.0025,
                     "spread": 0.04, "floor": 0.0, "maturity": "2029-12-03"},
        "cash": 90.0, "cash_rate": 0.040, "cash_beta": 1.0,
        "other_interest_expense": 7.1, "other_interest_noncash": true,
        "ttm_ebitda": 185.8, "ttm_interest_expense": 70.1, "ttm_fcf": 25.6,
        "ttm_interest_income": 4.2, "ttm_noncash_interest": 7.1,           # optional
        "tax_rate": 0.0, "repayment_funding": "cash", "reconcile": true,
        "refi_rate": null, "refi_spread": null, "refi_csa": null, "market_yield": null,
        "sources": {"S1": "10-Q debt footnote ..."}
      }]
    }

Tranche fields: name, type ("fixed" | "floating"), principal (> 0), maturity (ISO date,
after as_of). Fixed: coupon. Floating: spread, optional csa (credit spread adjustment,
default 0) and floor (on the reference rate; default none). Optional: hedges, repayments
(scheduled amortisation or mandatory prepayments), at_maturity ("refinance" default, or
"repay"), refi_rate (absolute), refi_spread and refi_csa (floating), market_yield (fixed),
source. Hedge kinds: "cap" (strike compared with reference+csa when strike_basis="index",
the default, or with the bare reference when "reference"), "pay_fixed_swap" (fixed_rate
replaces the reference on the notional; spread and csa still paid; the swap is assumed
unfloored), "receive_fixed_swap" (on a fixed tranche: the notional pays reference +
float_spread instead of the coupon). Each hedge has notional, start (default as_of) and
end (exclusive: the last hedged day is the day before).
Company fields: ttm_interest_income (optional) enables "FCF after (vs TTM interest)";
ttm_noncash_interest (default other_interest_expense when it is non-cash, else 0) is the
non-cash part of reported TTM interest; other_interest_noncash (default true) removes
other_interest_expense from cash interest coverage and the vs-TTM FCF; reconcile: false
marks the TTM interest as built from the same terms as the model (reconciliation n/a).

Rules and formulas (r = reference rate, s = shock in decimal, one value for the horizon):
    floating all-in   = max(r + s, floor) + csa + spread
    cap, hedged part  = min(max(r + s, floor) + csa, strike) + spread     (strike_basis=index)
    pay-fixed swap    = fixed_rate + csa + spread + max(0, floor - (r + s))   (unfloored swap)
    fixed             = coupon
    cash yield        = max(cash_rate + cash_beta * s, 0), on max(cash - extra after-tax
                        interest paid in earlier horizon years, 0)
    commitment fee    = (capacity - drawn) * commitment_fee
    interest expense  = sum of tranche interest + commitment fee + other_interest_expense
    The horizon is split into years from as_of; interest accrues day by day and each
    year's total is normalised so a constant balance and rate give principal * rate.
    Scenarios:
      base         s = 0; maturing debt rolls over on its current terms.
      +N bp        s = N/10000 from day one, for the whole horizon (parallel shock);
                   maturing debt rolls over on its current terms (floating debt resets).
      HFL +N bp    "higher for longer": as +N bp, and every tranche maturing inside the
                   horizon refinances, unhedged. Rate (refi_rate looked up on the tranche,
                   then the company, then --refi-rate):
                     fixed:    refi_rate as given (absolute; the shock is NOT added, and a
                               warning says so), else market_yield + s; with neither, it
                               keeps its coupon and the result warns (no invented rate).
                     floating: refi_rate + (max(r + s, floor) - max(r, floor)) if given (the
                               rate at today's reference; the new loan still floats), else
                               max(r + s, floor) + refi_csa (default 0) + refi_spread
                               (default its current spread).
    Run-rate (today)  = annualised interest at as_of with s = 0.
    Delta net interest (year k) = (expense_k - income_k) - (run-rate expense - run-rate income)
                        (includes scheduled changes such as hedge expiry and repayments)
    Of which shock    = scenario net interest - its own zero-shock case in the same year
                        (base for parallel rows, HFL +0bp for HFL rows)
    Vs parallel base  = scenario net interest - base in the same year (HFL rows: shock plus
                        the refinancing effect)
    FCF after         = ttm_fcf - delta * (1 - tax_rate)        (EBITDA held at TTM)
    FCF after (vs TTM interest) = ttm_fcf - ((expense_k - noncash - income_k)
                        - (ttm_interest_expense - ttm_noncash_interest - ttm_interest_income))
                        * (1 - tax_rate); null without ttm_interest_income. Use it when the
                        run-rate does not reconcile with TTM (e.g. a post-period refinancing).
    FCF change %      = (FCF after - ttm_fcf) / |ttm_fcf|      (null when ttm_fcf = 0)
    Coverage          = ttm_ebitda / interest expense; net coverage uses expense - income;
                        cash coverage leaves out non-cash other_interest_expense; all null
                        when EBITDA <= 0
    Net debt (end k)  = debt principal today - cash today + cumulative delta * (1 - tax_rate)
                        (the extra interest is paid out of cash; repayments do not change
                        net debt in either funding mode; base FCF is not assumed to pay
                        down debt)
    Liquidity (end k) = cash_end - cumulative after-tax delta + undrawn revolver
    Reconciliation    = run-rate expense vs ttm_interest_expense; warning if off by >15%
                        (tolerance set with --reconcile-tolerance, 0..1).
    repayment_funding "cash" lowers cash by each repayment (and by debt repaid at
    maturity); "external" leaves cash unchanged: the repayment is funded outside the model
    (new borrowing, or base FCF that the model does not track), so net debt is unchanged.

Outputs (JSON on stdout): per company, the reconciliation, the maturity wall (per tranche
and by calendar year), each scenario's per-year results, the tranche drivers of the change
in the final horizon year, warnings, and a batch summary table across companies.
--out-md writes the same tables as Markdown; --chart writes a PNG only if matplotlib
imports. Deterministic; standard library only.
"""
import argparse
import datetime as dt
import json
import math
import sys

DEFAULT_SHOCKS = [100, 200, 300]
DEFAULT_HORIZON = 3
DEFAULT_TOLERANCE = 0.15
RATE_LIMIT = 0.5          # rates above 50% are almost certainly percent typed as numbers


class InputError(ValueError):
    pass


# ----------------------------------------------------------------- helpers
def _date(v, where):
    if not isinstance(v, str):
        raise InputError(f"{where}: expected an ISO date string like 2026-09-30, got {v!r}")
    try:
        return dt.date.fromisoformat(v)
    except ValueError:
        raise InputError(f"{where}: {v!r} is not an ISO date (YYYY-MM-DD)")


def _num(v, where, lo=None, hi=None, allow_none=False):
    if v is None:
        if allow_none:
            return None
        raise InputError(f"{where}: missing (required number)")
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise InputError(f"{where}: expected a finite number, got {v!r}")
    if lo is not None and v < lo:
        raise InputError(f"{where}: {v} is below the minimum {lo}")
    if hi is not None and v > hi:
        raise InputError(f"{where}: {v} is above the maximum {hi}")
    return float(v)


def _rate(v, where, allow_none=False, lo=-0.05):
    x = _num(v, where, allow_none=allow_none)
    if x is None:
        return None
    if x > RATE_LIMIT or x < lo:
        raise InputError(f"{where}: {v} does not look like a decimal rate; give 5.75% as 0.0575")
    return x


def add_years(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:          # 29 February
        return d.replace(year=d.year + n, day=28)


def rnd(x, n=4):
    return None if x is None else round(x, n)


# ----------------------------------------------------------------- validation
def validate_company(c, idx, cli):
    where = f"companies[{idx}]"
    if not isinstance(c, dict):
        raise InputError(f"{where}: expected an object")
    name = c.get("name") or f"company_{idx + 1}"
    where = f"{where} ({name})"
    as_of = _date(c.get("as_of"), f"{where}.as_of")
    out = {"name": name, "units": c.get("units", "units not stated"), "as_of": as_of,
           "sources": c.get("sources", {}), "notes": c.get("notes")}
    ref = c.get("reference_rate")
    tranches_in = c.get("tranches", [])
    if not isinstance(tranches_in, list):
        raise InputError(f"{where}.tranches: expected a list")
    needs_ref = any(t.get("type") == "floating" for t in tranches_in if isinstance(t, dict)) or \
        any(isinstance(h, dict) and h.get("kind") == "receive_fixed_swap"
            for t in tranches_in if isinstance(t, dict)
            for h in (t.get("hedges", []) if isinstance(t.get("hedges", []), list) else []) or [])
    rv = c.get("revolver") or None
    if rv is not None and not isinstance(rv, dict):
        raise InputError(f"{where}.revolver: expected an object with capacity, drawn, commitment_fee")
    if rv and _num(rv.get("drawn", 0), f"{where}.revolver.drawn", lo=0) > 0:
        needs_ref = True
    if ref is None:
        if needs_ref:
            raise InputError(f"{where}.reference_rate: required when there is floating-rate debt")
        out["ref"] = 0.0
        out["ref_meta"] = {"name": "none (no floating exposure)", "value": None}
    else:
        if not isinstance(ref, dict):
            raise InputError(f"{where}.reference_rate: expected an object with name and value")
        out["ref"] = _rate(ref.get("value"), f"{where}.reference_rate.value")
        out["ref_meta"] = {k: ref.get(k) for k in ("name", "value", "as_of", "source")}

    tranches = []
    names = set()
    for j, t in enumerate(tranches_in):
        tw = f"{where}.tranches[{j}]"
        if not isinstance(t, dict):
            raise InputError(f"{tw}: expected an object")
        tn = t.get("name") or f"tranche_{j + 1}"
        if tn in names:
            raise InputError(f"{tw}: duplicate tranche name {tn!r}")
        names.add(tn)
        tw = f"{tw} ({tn})"
        typ = t.get("type")
        if typ not in ("fixed", "floating"):
            raise InputError(f"{tw}.type: must be 'fixed' or 'floating', got {typ!r}")
        principal = _num(t.get("principal"), f"{tw}.principal", lo=0)
        if principal <= 0:
            raise InputError(f"{tw}.principal: must be > 0 (leave undrawn facilities out, or use 'revolver')")
        mat = _date(t.get("maturity"), f"{tw}.maturity")
        if mat <= as_of:
            raise InputError(f"{tw}.maturity {mat} is not after as_of {as_of}; drop matured debt")
        tr = {"name": tn, "type": typ, "principal": principal, "maturity": mat,
              "source": t.get("source"), "at_maturity": t.get("at_maturity", "refinance")}
        if tr["at_maturity"] not in ("refinance", "repay"):
            raise InputError(f"{tw}.at_maturity: 'refinance' or 'repay'")
        if typ == "fixed":
            tr["coupon"] = _rate(t.get("coupon"), f"{tw}.coupon")
        else:
            tr["spread"] = _rate(t.get("spread"), f"{tw}.spread")
            tr["csa"] = _rate(t.get("csa", 0.0), f"{tw}.csa")
            tr["floor"] = _rate(t.get("floor"), f"{tw}.floor", allow_none=True)
        tr["refi_rate"] = _rate(t.get("refi_rate"), f"{tw}.refi_rate", allow_none=True)
        tr["refi_spread"] = _rate(t.get("refi_spread"), f"{tw}.refi_spread", allow_none=True)
        tr["refi_csa"] = _rate(t.get("refi_csa"), f"{tw}.refi_csa", allow_none=True)
        tr["market_yield"] = _rate(t.get("market_yield"), f"{tw}.market_yield", allow_none=True)
        reps = []
        reps_in = t.get("repayments", []) or []
        if not isinstance(reps_in, list):
            raise InputError(f"{tw}.repayments: expected a list")
        hedges_in = t.get("hedges", []) or []
        if not isinstance(hedges_in, list):
            raise InputError(f"{tw}.hedges: expected a list")
        for k, r in enumerate(reps_in):
            rw = f"{tw}.repayments[{k}]"
            if not isinstance(r, dict):
                raise InputError(f"{rw}: expected {{date, amount}}")
            rd = _date(r.get("date"), f"{rw}.date")
            ra = _num(r.get("amount"), f"{rw}.amount", lo=0)
            if rd <= as_of:
                raise InputError(f"{rw}: date {rd} is not after as_of; reduce principal instead")
            if rd >= mat:
                raise InputError(f"{rw}: date {rd} is on/after maturity {mat}; the balance is due at maturity anyway")
            reps.append((rd, ra))
        reps.sort()
        if sum(a for _, a in reps) > principal + 1e-9:
            raise InputError(f"{tw}.repayments: total {sum(a for _, a in reps)} exceeds principal {principal}")
        tr["repayments"] = reps
        hedges = []
        for k, h in enumerate(hedges_in):
            hw = f"{tw}.hedges[{k}]"
            if not isinstance(h, dict):
                raise InputError(f"{hw}: expected an object")
            kind = h.get("kind")
            hh = {"kind": kind, "notional": _num(h.get("notional"), f"{hw}.notional", lo=0),
                  "start": _date(h["start"], f"{hw}.start") if h.get("start") else as_of,
                  "end": _date(h.get("end"), f"{hw}.end")}
            if hh["end"] <= hh["start"]:
                raise InputError(f"{hw}: end must be after start")
            if kind == "cap":
                if typ != "floating":
                    raise InputError(f"{hw}: a cap only applies to a floating tranche")
                hh["strike"] = _rate(h.get("strike"), f"{hw}.strike")
                hh["strike_basis"] = h.get("strike_basis", "index")
                if hh["strike_basis"] not in ("index", "reference"):
                    raise InputError(f"{hw}.strike_basis: 'index' (reference+csa) or 'reference'")
            elif kind == "pay_fixed_swap":
                if typ != "floating":
                    raise InputError(f"{hw}: a pay-fixed swap only applies to a floating tranche")
                hh["fixed_rate"] = _rate(h.get("fixed_rate"), f"{hw}.fixed_rate")
            elif kind == "receive_fixed_swap":
                if typ != "fixed":
                    raise InputError(f"{hw}: a receive-fixed swap only applies to a fixed tranche")
                hh["float_spread"] = _rate(h.get("float_spread"), f"{hw}.float_spread")
            else:
                raise InputError(f"{hw}.kind: 'cap', 'pay_fixed_swap' or 'receive_fixed_swap', got {kind!r}")
            hedges.append(hh)
        tr["hedges"] = hedges
        tranches.append(tr)

    if rv:
        rw = f"{where}.revolver"
        cap_ = _num(rv.get("capacity"), f"{rw}.capacity", lo=0)
        drawn = _num(rv.get("drawn", 0.0), f"{rw}.drawn", lo=0)
        if drawn > cap_ + 1e-9:
            raise InputError(f"{rw}: drawn {drawn} exceeds capacity {cap_}")
        out["revolver"] = {"capacity": cap_, "drawn": drawn,
                           "commitment_fee": _rate(rv.get("commitment_fee", 0.0), f"{rw}.commitment_fee"),
                           "maturity": rv.get("maturity")}
        if drawn > 0:
            if "Revolver (drawn)" in names:
                raise InputError(f"{rw}: a tranche is already named 'Revolver (drawn)'")
            tranches.append({"name": "Revolver (drawn)", "type": "floating", "principal": drawn,
                             "maturity": _date(rv.get("maturity"), f"{rw}.maturity (required when drawn > 0)"),
                             "spread": _rate(rv.get("spread"), f"{rw}.spread"),
                             "csa": _rate(rv.get("csa", 0.0), f"{rw}.csa"),
                             "floor": _rate(rv.get("floor"), f"{rw}.floor", allow_none=True),
                             "refi_rate": None, "refi_spread": None, "refi_csa": None, "market_yield": None,
                             "repayments": [], "hedges": [], "at_maturity": "refinance",
                             "source": rv.get("source")})
            if tranches[-1]["maturity"] <= as_of:
                raise InputError(f"{rw}.maturity is not after as_of")
    else:
        out["revolver"] = None
    out["tranches"] = tranches

    out["cash"] = _num(c.get("cash", 0.0), f"{where}.cash", lo=0)
    out["cash_rate"] = _rate(c.get("cash_rate", 0.0), f"{where}.cash_rate")
    if cli.get("cash_beta") is not None:
        out["cash_beta"] = _num(cli["cash_beta"], "--cash-beta", lo=0, hi=2)
    else:
        out["cash_beta"] = _num(c.get("cash_beta", 1.0), f"{where}.cash_beta", lo=0, hi=2)
    out["other_interest"] = _num(c.get("other_interest_expense", 0.0), f"{where}.other_interest_expense")
    out["other_noncash"] = bool(c.get("other_interest_noncash", True))
    out["ebitda"] = _num(c.get("ttm_ebitda"), f"{where}.ttm_ebitda")
    out["ttm_interest"] = _num(c.get("ttm_interest_expense"), f"{where}.ttm_interest_expense", lo=0)
    out["ttm_income"] = _num(c.get("ttm_interest_income"), f"{where}.ttm_interest_income", lo=0, allow_none=True)
    default_nc = out["other_interest"] if out["other_noncash"] else 0.0
    out["ttm_noncash"] = _num(c.get("ttm_noncash_interest", default_nc), f"{where}.ttm_noncash_interest", lo=0)
    out["ttm_fcf"] = _num(c.get("ttm_fcf"), f"{where}.ttm_fcf")
    rec_flag = c.get("reconcile", True)
    if not isinstance(rec_flag, bool):
        raise InputError(f"{where}.reconcile: true or false")
    out["reconcile"] = rec_flag
    tax = c.get("tax_rate") if cli.get("tax_rate") is None else cli["tax_rate"]
    out["tax_rate"] = _num(0.0 if tax is None else tax, f"{where}.tax_rate", lo=0, hi=0.99)
    out["repayment_funding"] = c.get("repayment_funding", "cash")
    if out["repayment_funding"] not in ("cash", "external"):
        raise InputError(f"{where}.repayment_funding: 'cash' or 'external'")
    out["refi_rate"] = _rate(c.get("refi_rate"), f"{where}.refi_rate", allow_none=True)
    out["refi_spread"] = _rate(c.get("refi_spread"), f"{where}.refi_spread", allow_none=True)
    out["refi_csa"] = _rate(c.get("refi_csa"), f"{where}.refi_csa", allow_none=True)
    out["market_yield"] = _rate(c.get("market_yield"), f"{where}.market_yield", allow_none=True)
    return out


# ----------------------------------------------------------------- rate engine
def floating_index(ref, s, floor):
    x = ref + s
    return x if floor is None else max(x, floor)


def tranche_rate_parts(tr, comp, s, day, refinanced, hfl, principal, warn):
    """Return a list of (amount, annual rate) pieces for one tranche on one day."""
    ref = comp["ref"]
    if refinanced and hfl:
        rr = tr["refi_rate"] if tr["refi_rate"] is not None else comp["refi_rate"]
        if rr is None:
            rr = comp.get("cli_refi_rate")
        if tr["type"] == "floating":
            if rr is not None:
                # an absolute rate for floating debt is its all-in rate at today's reference rate;
                # the new loan still floats, so the shock passes through (subject to the floor)
                move = floating_index(ref, s, tr["floor"]) - floating_index(ref, 0.0, tr["floor"])
                return [(principal, rr + move)]
            sp = tr["refi_spread"] if tr["refi_spread"] is not None else comp["refi_spread"]
            sp = tr["spread"] if sp is None else sp
            csa = tr["refi_csa"] if tr["refi_csa"] is not None else comp["refi_csa"]
            csa = 0.0 if csa is None else csa      # new SOFR loans carry no CSA unless stated
            return [(principal, floating_index(ref, s, tr["floor"]) + csa + sp)]
        if rr is not None:
            if s != 0:
                warn.add(f"{tr['name']}: refinances at the supplied absolute refi_rate {rr:.4%} in every "
                         f"higher-for-longer case; the shock is not added to it (use market_yield for yield + shock)")
            return [(principal, rr)]
        my = tr["market_yield"] if tr["market_yield"] is not None else comp["market_yield"]
        if my is not None:
            return [(principal, my + s)]
        warn.add(f"{tr['name']}: matures inside the horizon but has no refi_rate or market_yield; "
                 f"the higher-for-longer case keeps its {tr['coupon']:.4%} coupon (supply a rate)")
        return [(principal, tr["coupon"])]
    pieces, left = [], principal
    if not refinanced or not hfl:
        for h in tr["hedges"]:
            if not (h["start"] <= day < h["end"]) or left <= 0:
                continue
            n = min(h["notional"], left)
            left -= n
            if h["kind"] == "cap":
                idx = floating_index(ref, s, tr["floor"])
                if h["strike_basis"] == "index":
                    r = min(idx + tr["csa"], h["strike"]) + tr["spread"]
                else:
                    r = min(idx, h["strike"]) + tr["csa"] + tr["spread"]
            elif h["kind"] == "pay_fixed_swap":
                # the swap is assumed unfloored: if the loan floor binds, the borrower pays the
                # floor on the loan but receives only the bare reference on the swap
                gap = 0.0 if tr["floor"] is None else max(0.0, tr["floor"] - (ref + s))
                r = h["fixed_rate"] + tr["csa"] + tr["spread"] + gap
            else:  # receive_fixed_swap on a fixed tranche
                r = ref + s + h["float_spread"]
            pieces.append((n, r))
    if left > 0:
        if tr["type"] == "fixed":
            pieces.append((left, tr["coupon"]))
        else:
            pieces.append((left, floating_index(ref, s, tr["floor"]) + tr["csa"] + tr["spread"]))
    return pieces


def principal_on(tr, day):
    """Outstanding principal on `day` (repayments take effect on their date) and whether
    the tranche has passed maturity."""
    p = tr["principal"] - sum(a for d, a in tr["repayments"] if d <= day)
    matured = day >= tr["maturity"]
    if matured and tr["at_maturity"] == "repay":
        p = 0.0
    return max(p, 0.0), matured


def cash_on(comp, day):
    c = comp["cash"]
    if comp["repayment_funding"] == "cash":
        for tr in comp["tranches"]:
            c -= sum(a for d, a in tr["repayments"] if d <= day)
            if tr["at_maturity"] == "repay" and day >= tr["maturity"]:
                c -= tr["principal"] - sum(a for _, a in tr["repayments"])
    return c


def fixed_costs(comp):
    rv = comp["revolver"]
    fee = (rv["capacity"] - rv["drawn"]) * rv["commitment_fee"] if rv else 0.0
    return fee, comp["other_interest"]


def run_rate(comp):
    """Annualised interest at as_of with no shock."""
    day = comp["as_of"]
    per = {}
    warn = set()
    for tr in comp["tranches"]:
        p, _ = principal_on(tr, day)
        per[tr["name"]] = sum(a * r for a, r in tranche_rate_parts(tr, comp, 0.0, day, False, False, p, warn))
    fee, other = fixed_costs(comp)
    income = max(comp["cash"], 0.0) * max(comp["cash_rate"], 0.0)
    expense = sum(per.values()) + fee + other
    return {"tranche_interest": per, "commitment_fee": fee, "other_interest": other,
            "interest_expense": expense, "interest_income": income, "net_interest": expense - income}


def simulate(comp, shock_bp, hfl, horizon):
    s = shock_bp / 10000.0
    start = comp["as_of"]
    fee, other = fixed_costs(comp)
    base = comp["_run_rate"]
    warn = set()
    years, cum_delta = [], 0.0
    debt0 = sum(tr["principal"] for tr in comp["tranches"])
    noncash = other if comp["other_noncash"] else 0.0
    ttm_cash_net = None
    if comp["ttm_income"] is not None:
        ttm_cash_net = comp["ttm_interest"] - comp["ttm_noncash"] - comp["ttm_income"]
    for k in range(1, horizon + 1):
        cum_prev = cum_delta      # extra after-tax interest paid in earlier years no longer earns interest
        y0, y1 = add_years(start, k - 1), add_years(start, k)
        ndays = (y1 - y0).days
        per = {tr["name"]: 0.0 for tr in comp["tranches"]}
        income = 0.0
        neg_cash = False
        d = y0
        while d < y1:
            for tr in comp["tranches"]:
                p, matured = principal_on(tr, d)
                if p <= 0:
                    continue
                refinanced = matured and tr["at_maturity"] == "refinance"
                parts = tranche_rate_parts(tr, comp, s, d, refinanced, hfl, p, warn)
                per[tr["name"]] += sum(a * r for a, r in parts) / ndays
            c = cash_on(comp, d)
            if c < 0:
                neg_cash = True
            income += max(c - cum_prev, 0.0) * max(comp["cash_rate"] + comp["cash_beta"] * s, 0.0) / ndays
            d += dt.timedelta(days=1)
        if neg_cash:
            warn.add("repayments funded from cash exceed the cash balance; interest income is floored at "
                     "zero cash (set repayment_funding to 'external' if they come from FCF or new debt)")
        expense = sum(per.values()) + fee + other
        net = expense - income
        delta = net - base["net_interest"]
        after_tax_delta = delta * (1 - comp["tax_rate"])
        cum_delta += after_tax_delta
        fcf_after = comp["ttm_fcf"] - after_tax_delta
        fcf_pct = None if comp["ttm_fcf"] == 0 else (fcf_after - comp["ttm_fcf"]) / abs(comp["ttm_fcf"])
        fcf_vs_ttm = None
        if ttm_cash_net is not None:
            fcf_vs_ttm = comp["ttm_fcf"] - ((expense - noncash - income) - ttm_cash_net) * (1 - comp["tax_rate"])
        end_day = y1 - dt.timedelta(days=1)
        debt_end = sum(principal_on(tr, end_day)[0] for tr in comp["tranches"])
        cash_end = cash_on(comp, end_day)
        # repayments either come out of cash (debt and cash fall together) or are funded outside
        # the model; neither changes net debt, so only the extra interest moves it
        net_debt = debt0 - comp["cash"] + cum_delta
        e = comp["ebitda"]
        rv = comp["revolver"]
        undrawn = (rv["capacity"] - rv["drawn"]) if rv else 0.0
        liquidity = cash_end - cum_delta + undrawn
        cash_exp = expense - noncash
        years.append({
            "year": k, "period": f"{y0.isoformat()}..{(y1 - dt.timedelta(days=1)).isoformat()}",
            "tranche_interest": {n: rnd(v) for n, v in per.items()},
            "interest_expense": rnd(expense), "interest_income": rnd(income), "net_interest": rnd(net),
            "delta_net_interest_vs_run_rate": rnd(delta),
            "coverage_ebitda_to_interest": rnd(e / expense, 2) if expense > 0 and e > 0 else None,
            "coverage_ebitda_to_net_interest": rnd(e / net, 2) if net > 0 and e > 0 else None,
            "coverage_ebitda_to_cash_interest": rnd(e / cash_exp, 2) if cash_exp > 0 and e > 0 else None,
            "fcf_after": rnd(fcf_after), "fcf_change_pct": rnd(fcf_pct, 4),
            "fcf_after_vs_ttm_interest": rnd(fcf_vs_ttm),
            "debt_end": rnd(debt_end), "cash_end": rnd(cash_end), "net_debt_end": rnd(net_debt),
            "net_debt_to_ebitda": rnd(net_debt / e, 2) if e > 0 else None,
            "liquidity_end": rnd(liquidity),
            "years_of_liquidity_if_fcf_negative": rnd(liquidity / -fcf_after, 2) if fcf_after < 0 else None,
            "_per_raw": per, "_income_raw": income,
        })
    # drivers: final year versus today's run-rate
    last = years[-1]
    drivers = []
    for tr in comp["tranches"]:
        ch = last["_per_raw"][tr["name"]] - base["tranche_interest"][tr["name"]]
        drivers.append({"item": tr["name"], "run_rate": rnd(base["tranche_interest"][tr["name"]]),
                        "final_year": rnd(last["_per_raw"][tr["name"]]), "change": rnd(ch)})
    drivers.append({"item": "Cash interest income (offset)", "run_rate": rnd(-base["interest_income"]),
                    "final_year": rnd(-last["_income_raw"]),
                    "change": rnd(-(last["_income_raw"] - base["interest_income"]))})
    total = sum(x["change"] for x in drivers)
    for x in drivers:
        x["share_of_change"] = rnd(x["change"] / total, 4) if abs(total) > 1e-9 else None
    drivers.sort(key=lambda x: -abs(x["change"]))
    for y in years:
        y.pop("_per_raw")
        y.pop("_income_raw")
    label = ("HFL " if hfl else "") + ("base" if shock_bp == 0 and not hfl else f"{shock_bp:+d}bp")
    return {"scenario": label, "shock_bp": shock_bp, "higher_for_longer": hfl, "years": years,
            "drivers_final_year": drivers, "warnings": sorted(warn)}


def maturity_wall(comp, horizon):
    rows, buckets = [], {}
    end = add_years(comp["as_of"], horizon)
    warn = set()
    for tr in sorted(comp["tranches"], key=lambda t: t["maturity"]):
        p0 = tr["principal"]
        at_mat = tr["principal"] - sum(a for _, a in tr["repayments"])
        parts = tranche_rate_parts(tr, comp, 0.0, comp["as_of"], False, False, p0, warn)
        rate = sum(a * r for a, r in parts) / p0
        rows.append({"tranche": tr["name"], "type": tr["type"], "principal_now": rnd(p0),
                     "due_at_maturity": rnd(at_mat), "maturity": tr["maturity"].isoformat(),
                     "inside_horizon": tr["maturity"] < end, "all_in_rate_now": rnd(rate, 6),
                     "hedged_now": rnd(min(sum(h["notional"] for h in tr["hedges"]
                                               if h["start"] <= comp["as_of"] < h["end"]), p0)),
                     "hedge_ends": [h["end"].isoformat() for h in tr["hedges"]],
                     "source": tr.get("source")})
        for d, a in tr["repayments"]:
            buckets[d.year] = buckets.get(d.year, 0.0) + a
        buckets[tr["maturity"].year] = buckets.get(tr["maturity"].year, 0.0) + at_mat
    y0 = comp["as_of"].year
    by_year = []
    for y in range(y0, y0 + 6):
        by_year.append({"year": str(y), "amount_due": rnd(buckets.get(y, 0.0))})
    later = sum(v for y, v in buckets.items() if y >= y0 + 6)
    by_year.append({"year": f"{y0 + 6}+", "amount_due": rnd(later)})
    return rows, by_year


def analyse(comp, shocks, horizon, tol, hfl_on):
    comp["_run_rate"] = rr = run_rate(comp)
    warnings = []
    rec = {"modelled_run_rate_interest": rnd(rr["interest_expense"]),
           "reported_ttm_interest": rnd(comp["ttm_interest"]), "tolerance": tol}
    if not comp["reconcile"]:
        rec["gap_pct"] = rnd((rr["interest_expense"] - comp["ttm_interest"]) / comp["ttm_interest"], 4) \
            if comp["ttm_interest"] > 0 else None
        rec["within_tolerance"] = None
        rec["note"] = ("not informative: the input says ttm_interest_expense is built from the same terms "
                       "as the model (reconcile: false)")
    elif comp["ttm_interest"] > 0:
        gap = (rr["interest_expense"] - comp["ttm_interest"]) / comp["ttm_interest"]
        rec["gap_pct"] = rnd(gap, 4)
        rec["within_tolerance"] = abs(gap) <= tol
        if not rec["within_tolerance"]:
            warnings.append(f"modelled run-rate interest {rr['interest_expense']:.2f} differs from reported TTM "
                            f"{comp['ttm_interest']:.2f} by {gap:+.1%} (> {tol:.0%}): check tranches, rates, fees, "
                            f"capitalised interest and whether debt changed during the TTM period")
            warnings.append("fcf_after is measured from the modelled run-rate, not from the interest in TTM FCF; "
                            + ("read fcf_after_vs_ttm_interest as well" if comp["ttm_income"] is not None else
                               "give ttm_interest_income to get fcf_after_vs_ttm_interest"))
    else:
        rec["gap_pct"] = None
        rec["within_tolerance"] = rr["interest_expense"] <= 1e-9
        if rr["interest_expense"] > 1e-9:
            warnings.append("reported TTM interest is zero but the model has interest expense")
    floating = sum(t["principal"] for t in comp["tranches"] if t["type"] == "floating")
    total = sum(t["principal"] for t in comp["tranches"])
    scen = [simulate(comp, 0, False, horizon)]
    for sbp in shocks:
        scen.append(simulate(comp, sbp, False, horizon))
    if hfl_on:
        for sbp in [0] + list(shocks):
            scen.append(simulate(comp, sbp, True, horizon))
    hfl0 = next((s for s in scen if s["higher_for_longer"] and s["shock_bp"] == 0), None)
    for s in scen:
        # the shock's own effect: scenario minus its own zero-shock case in the same year
        # (base for parallel rows, HFL +0bp for HFL rows); vs_base also includes HFL refinancing
        ref_s = hfl0 if s["higher_for_longer"] else scen[0]
        for y, b, b0 in zip(s["years"], ref_s["years"], scen[0]["years"]):
            y["delta_net_interest_vs_base_same_year"] = rnd(y["net_interest"] - b["net_interest"])
            y["delta_net_interest_vs_parallel_base_same_year"] = rnd(y["net_interest"] - b0["net_interest"])
    for s in scen:
        for w in s["warnings"]:
            if w not in warnings:
                warnings.append(w)
    rows, by_year = maturity_wall(comp, horizon)
    rv = comp["revolver"]
    return {
        "name": comp["name"], "units": comp["units"], "as_of": comp["as_of"].isoformat(),
        "reference_rate": comp["ref_meta"],
        "inputs_echo": {"ttm_ebitda": comp["ebitda"], "ttm_interest_expense": comp["ttm_interest"],
                        "ttm_interest_income": comp["ttm_income"], "ttm_noncash_interest": comp["ttm_noncash"],
                        "ttm_fcf": comp["ttm_fcf"], "cash": comp["cash"], "cash_rate": comp["cash_rate"],
                        "cash_beta": comp["cash_beta"], "tax_rate": comp["tax_rate"],
                        "other_interest_expense": comp["other_interest"],
                        "other_interest_noncash": comp["other_noncash"],
                        "repayment_funding": comp["repayment_funding"],
                        "revolver": rv},
        "debt_today": {"total": rnd(total), "floating": rnd(floating),
                       "floating_share": rnd(floating / total, 4) if total else None,
                       "net_debt": rnd(total - comp["cash"]),
                       "net_debt_to_ebitda": rnd((total - comp["cash"]) / comp["ebitda"], 2) if comp["ebitda"] > 0 else None,
                       "net_cash": total < comp["cash"]},
        "run_rate": {k: (rnd(v) if not isinstance(v, dict) else {n: rnd(x) for n, x in v.items()})
                     for k, v in rr.items()},
        "reconciliation": rec, "maturity_wall": rows, "maturity_by_year": by_year,
        "scenarios": scen, "warnings": warnings, "sources": comp["sources"], "notes": comp["notes"],
    }


def summary_table(results):
    out = []
    for r in results:
        for s in r["scenarios"]:
            y = s["years"][-1]
            out.append({"company": r["name"], "scenario": s["scenario"], "final_year": y["year"],
                        "interest_expense": y["interest_expense"], "interest_income": y["interest_income"],
                        "delta_net_interest": y["delta_net_interest_vs_run_rate"],
                        "delta_vs_base": y["delta_net_interest_vs_base_same_year"],
                        "delta_vs_parallel_base": y["delta_net_interest_vs_parallel_base_same_year"],
                        "coverage": y["coverage_ebitda_to_interest"], "fcf_after": y["fcf_after"],
                        "fcf_after_vs_ttm_interest": y["fcf_after_vs_ttm_interest"],
                        "fcf_change_pct": y["fcf_change_pct"], "net_debt_to_ebitda": y["net_debt_to_ebitda"],
                        "reconciled": r["reconciliation"]["within_tolerance"]})
    return out


# ----------------------------------------------------------------- output
def _f(x, nd=1, pct=False):
    if x is None:
        return "n/a"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if pct:
        return f"{x * 100:+.1f}%"
    return f"{x:,.{nd}f}"


def _cov(x):
    if x is None:
        return "n/a"
    return ">100x" if x > 100 else f"{x:,.2f}x"


def _share(x):
    return "n/a" if x is None else f"{x * 100:.0f}%"


def _x(x):
    return "n/a" if x is None else f"{x:,.2f}x"


TABLE_NOTE = ("\"of which shock\" = scenario minus its own zero-shock case in the same year (base for parallel "
              "rows, HFL +0bp for HFL rows). \"vs parallel base\" also includes the HFL refinancing effect. "
              "\"FCF after\" starts from TTM FCF and subtracts the change from the modelled run-rate; "
              "\"FCF after (vs TTM interest)\" subtracts the change in cash net interest from the TTM level "
              "(n/a without ttm_interest_income). Coverage is n/a when EBITDA <= 0.")


def to_markdown(res):
    L = [f"# Rate-shock results (horizon {res['horizon_years']} years; shocks {res['shocks_bp']} bp)", ""]
    L += ["## Summary (final horizon year)", "", TABLE_NOTE, "",
          "| Company | Scenario | Interest expense | Interest income | Δ net interest vs run-rate | of which shock | vs parallel base | EBITDA / interest | FCF after | FCF after (vs TTM interest) | FCF change | Net debt / EBITDA | Reconciled |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for s in res["summary"]:
        L.append(f"| {s['company']} | {s['scenario']} | {_f(s['interest_expense'])} | {_f(s['interest_income'])} | "
                 f"{_f(s['delta_net_interest'])} | {_f(s['delta_vs_base'])} | {_f(s['delta_vs_parallel_base'])} | "
                 f"{_cov(s['coverage'])} | {_f(s['fcf_after'])} | {_f(s['fcf_after_vs_ttm_interest'])} | "
                 f"{_f(s['fcf_change_pct'], pct=True)} | {_x(s['net_debt_to_ebitda'])} | {_f(s['reconciled'])} |")
    for r in res["companies"]:
        L += ["", f"## {r['name']} ({r['units']}, as of {r['as_of']})", ""]
        rr, rec, dtd = r["run_rate"], r["reconciliation"], r["debt_today"]
        ref = r["reference_rate"]
        L += [f"Reference rate: {ref.get('name')} {_f(ref.get('value') * 100 if ref.get('value') is not None else None, 2)}% "
              f"({ref.get('as_of')}). Debt {_f(dtd['total'])}, of which floating {_f(dtd['floating'])} "
              f"({_share(dtd['floating_share'])}). "
              f"Net debt {_f(dtd['net_debt'])}; net debt / EBITDA {_x(dtd['net_debt_to_ebitda'])}.", ""]
        L += ["### Reconciliation", "", "| Modelled run-rate interest | Reported TTM interest | Gap | Within tolerance |",
              "| --- | --- | --- | --- |",
              f"| {_f(rec['modelled_run_rate_interest'])} | {_f(rec['reported_ttm_interest'])} | "
              f"{_f(rec['gap_pct'], pct=True)} | {_f(rec['within_tolerance'])} (±{rec['tolerance']:.0%}) |", ""]
        if rec.get("note"):
            L += [f"Reconciliation {rec['note']}.", ""]
        L += ["### Maturity wall", "", "| Tranche | Type | Principal now | Due at maturity | Maturity | Inside horizon | All-in rate now | Hedged now |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for m in r["maturity_wall"]:
            L.append(f"| {m['tranche']} | {m['type']} | {_f(m['principal_now'])} | {_f(m['due_at_maturity'])} | {m['maturity']} | "
                     f"{_f(m['inside_horizon'])} | {_f(m['all_in_rate_now'] * 100, 2)}% | {_f(m['hedged_now'])} |")
        L += ["", "| " + " | ".join(b["year"] for b in r["maturity_by_year"]) + " |",
              "| " + " | ".join("---" for _ in r["maturity_by_year"]) + " |",
              "| " + " | ".join(_f(b["amount_due"]) for b in r["maturity_by_year"]) + " |", ""]
        e0 = r["inputs_echo"]["ttm_ebitda"]
        ie = rr["interest_expense"]
        cash_ie = ie - (r["inputs_echo"]["other_interest_expense"] if r["inputs_echo"]["other_interest_noncash"] else 0.0)
        L += ["### Scenarios by year", "",
              "| Scenario | Year | Interest expense | Interest income | Δ net interest vs run-rate | of which shock | vs parallel base | EBITDA / interest | EBITDA / cash interest | FCF after | FCF after (vs TTM interest) | FCF change | Net debt / EBITDA |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
              f"| run-rate today | 0 | {_f(ie)} | {_f(rr['interest_income'])} | 0.0 | 0.0 | 0.0 | "
              f"{_cov(e0 / ie if ie > 0 and e0 > 0 else None)} | {_cov(e0 / cash_ie if cash_ie > 0 and e0 > 0 else None)} | "
              f"{_f(r['inputs_echo']['ttm_fcf'])} | {_f(r['inputs_echo']['ttm_fcf'])} | +0.0% | {_x(dtd['net_debt_to_ebitda'])} |"]
        for s in r["scenarios"]:
            for y in s["years"]:
                L.append(f"| {s['scenario']} | {y['year']} | {_f(y['interest_expense'])} | {_f(y['interest_income'])} | "
                         f"{_f(y['delta_net_interest_vs_run_rate'])} | {_f(y['delta_net_interest_vs_base_same_year'])} | "
                         f"{_f(y['delta_net_interest_vs_parallel_base_same_year'])} | "
                         f"{_cov(y['coverage_ebitda_to_interest'])} | {_cov(y['coverage_ebitda_to_cash_interest'])} | "
                         f"{_f(y['fcf_after'])} | {_f(y['fcf_after_vs_ttm_interest'])} | "
                         f"{_f(y['fcf_change_pct'], pct=True)} | {_x(y['net_debt_to_ebitda'])} |")
        shown = [s for s in r["scenarios"] if s["shock_bp"] == max(res["shocks_bp"] or [0])]
        for s in shown:
            L += ["", f"### What drives the change: {s['scenario']}, final year vs run-rate", "",
                  "| Item | Run-rate | Final year | Change | Share |", "| --- | --- | --- | --- | --- |"]
            for d in s["drivers_final_year"]:
                L.append(f"| {d['item']} | {_f(d['run_rate'])} | {_f(d['final_year'])} | {_f(d['change'])} | "
                         f"{_share(d['share_of_change'])} |")
        if r["warnings"]:
            L += ["", "### Warnings", ""] + [f"- {w}" for w in r["warnings"]]
    return "\n".join(L) + "\n"


def make_chart(res, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return "matplotlib not available; no chart written"
    fig, ax = plt.subplots(figsize=(9, 4.5))
    comps = res["companies"]
    labels = [s["scenario"] for s in comps[0]["scenarios"]]
    w = 0.8 / max(len(comps), 1)
    for i, r in enumerate(comps):
        vals = [s["years"][-1]["delta_net_interest_vs_run_rate"] for s in r["scenarios"]]
        ax.bar([x + i * w for x in range(len(vals))], vals, width=w, label=r["name"])
    ax.set_xticks([x + w * (len(comps) - 1) / 2 for x in range(len(labels))])
    ax.set_xticklabels(labels, rotation=30, ha="right")
    ax.axhline(0, color="#888", lw=0.8)
    ax.set_ylabel("Δ net interest vs run-rate, final year")
    ax.set_title("Rate shock: change in net interest (scenario, not forecast)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    return f"chart written to {path}"


# ----------------------------------------------------------------- CLI
def parse_shocks(text):
    try:
        vals = [int(x) for x in str(text).split(",") if x.strip() != ""]
    except ValueError:
        raise InputError(f"--shocks-bp: expected comma-separated integers, got {text!r}")
    return clean_shocks(vals)


def clean_shocks(vals):
    out = []
    for v in vals:
        if isinstance(v, bool) or not isinstance(v, int):
            raise InputError(f"shocks_bp: expected integers in basis points, got {v!r}")
        if not -500 <= v <= 1000:
            raise InputError(f"shocks_bp: {v} bp is outside -500..1000")
        if v != 0 and v not in out:
            out.append(v)
    return out


def run(data, shocks=None, horizon=None, refi_rate=None, tol=DEFAULT_TOLERANCE, hfl=True,
        cash_beta=None, tax_rate=None):
    if isinstance(data, list):
        comps, sc = data, {}
    elif isinstance(data, dict) and "companies" in data:
        comps, sc = data["companies"], data.get("scenarios", {}) or {}
    elif isinstance(data, dict):
        comps, sc = [data], {}
    else:
        raise InputError("input must be a company object, a list, or {'companies': [...]}")
    if not isinstance(comps, list) or not comps:
        raise InputError("no companies in the input")
    if shocks is None:
        shocks = clean_shocks(sc.get("shocks_bp", DEFAULT_SHOCKS))
    if horizon is None:
        horizon = sc.get("horizon_years", DEFAULT_HORIZON)
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= 3:
        raise InputError(f"horizon_years: must be 1, 2 or 3, got {horizon!r}")
    if refi_rate is None and sc.get("refi_rate") is not None:
        refi_rate = sc["refi_rate"]
    if refi_rate is not None:
        refi_rate = _rate(refi_rate, "refi_rate")
    tol = _num(tol, "--reconcile-tolerance", lo=0, hi=1)
    if cash_beta is not None:
        cash_beta = _num(cash_beta, "--cash-beta", lo=0, hi=2)
    if tax_rate is not None:
        tax_rate = _num(tax_rate, "--tax-rate", lo=0, hi=0.99)
    cli = {"cash_beta": cash_beta, "tax_rate": tax_rate}
    results = []
    seen = set()
    for i, c in enumerate(comps):
        comp = validate_company(c, i, cli)
        if comp["name"] in seen:
            raise InputError(f"duplicate company name {comp['name']!r}")
        seen.add(comp["name"])
        comp["cli_refi_rate"] = refi_rate
        results.append(analyse(comp, shocks, horizon, tol, hfl))
    return {"horizon_years": horizon, "shocks_bp": shocks, "refi_rate_override": refi_rate,
            "reconcile_tolerance": tol, "companies": results, "summary": summary_table(results),
            "labels": {"inputs": "Reported / Assumption as given in the input file",
                       "outputs": "Scenario (calculation on reported inputs and stated assumptions)"}}


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", help="JSON input file (UTF-8)")
    p.add_argument("--shocks-bp", default=None, help="comma-separated parallel shocks in bp (default 100,200,300)")
    p.add_argument("--horizon-years", type=int, default=None, help="1, 2 or 3 (default 3)")
    p.add_argument("--refi-rate", type=float, default=None,
                   help="absolute refinancing rate (decimal) for all debt maturing inside the horizon (HFL cases)")
    p.add_argument("--cash-beta", type=float, default=None, help="pass-through of the shock to the cash yield (default 1.0)")
    p.add_argument("--tax-rate", type=float, default=None, help="override every company's tax_rate (default from input, else 0)")
    p.add_argument("--reconcile-tolerance", type=float, default=DEFAULT_TOLERANCE)
    p.add_argument("--no-hfl", action="store_true", help="skip the higher-for-longer scenarios")
    p.add_argument("--out", "--out-json", dest="out", default=None, help="also write the JSON result here (UTF-8, no BOM)")
    p.add_argument("--out-md", default=None, help="write the result tables as Markdown")
    p.add_argument("--chart", default=None, help="PNG path for a chart (only if matplotlib imports)")
    a = p.parse_args(argv)
    try:
        with open(a.input, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(json.dumps({"error": f"cannot read {a.input}: {e}"}), file=sys.stderr)
        return 2
    try:
        shocks = parse_shocks(a.shocks_bp) if a.shocks_bp is not None else None
        res = run(data, shocks, a.horizon_years, a.refi_rate, a.reconcile_tolerance, not a.no_hfl,
                  a.cash_beta, a.tax_rate)
    except InputError as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 2
    if a.chart:
        res["chart"] = make_chart(res, a.chart)
    text = json.dumps(res, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    if a.out_md:
        with open(a.out_md, "w", encoding="utf-8") as f:
            f.write(to_markdown(res))
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
