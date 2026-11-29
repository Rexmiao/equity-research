#!/usr/bin/env python3
"""Read reported financials from SEC XBRL "companyfacts" (data.sec.gov) and derive
quarterly and trailing-twelve-month (TTM) figures.

Usage:
    python sec.py --cik 2488 --summary --out amd_fundamentals.json
    python sec.py --cik 2488 --concept Revenues --quarters 8

Find a company's CIK with a web fetch of
https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&company=<name> or the
EDGAR company search page (www.sec.gov often refuses scripts; data.sec.gov does not).

--summary prints, for the latest reported quarter: revenue, operating income, net
income, diluted EPS, D&A, EBITDA (operating income + D&A, labelled Calculation),
operating cash flow, capex, free cash flow, interest expense (each as last quarter and
TTM), plus balance-sheet items at the quarter end (cash, short-term investments, debt,
equity, shares outstanding). Every figure carries the filing form, accession number,
period start/end and how it was derived ("reported", "derived: YTD difference",
"derived: FY minus 9M", "TTM: sum of 4 quarters").

Why the derivation matters: 10-Q cash-flow statements are year-to-date, and Q4 is
never filed on its own; it is the 10-K full year minus the 9-month YTD. Quarters are
recognised by duration (75-105 days; 14-week quarters are about 98 days).

Concept names differ between companies; the script tries a list of common names and
reports which one it used. If a value is missing, it says so; it never fills gaps.
SEC asks automated clients to send a descriptive User-Agent. A generic one is used;
do not put a personal email here unless the user asks.

Standard library only.
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.request

UA = "stock-playbook research script"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"

FLOW = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax"],
    "gross_profit": ["GrossProfit"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "eps_diluted": ["EarningsPerShareDiluted"],
    "d_and_a": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
                "DepreciationAmortizationAndAccretionNet", "Depreciation"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "interest_expense": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt",
                         "InterestAndDebtExpense"],
    "interest_income": ["InvestmentIncomeInterest", "InterestIncomeOther", "InvestmentIncomeInterestAndDividend"],
    "diluted_shares_weighted": ["WeightedAverageNumberOfDilutedSharesOutstanding"],
}
# Used only when no single D&A total is current: depreciation-type line + intangible amortization.
DA_COMPONENTS = (["OtherDepreciationAndAmortization", "Depreciation"], ["AmortizationOfIntangibleAssets"])
INSTANT = {
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "short_term_investments": ["ShortTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
                               "MarketableSecuritiesCurrent", "DebtSecuritiesCurrent"],
    "long_term_investments": ["LongTermInvestments", "MarketableSecuritiesNoncurrent",
                              "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent", "DebtSecuritiesNoncurrent"],
    "debt_noncurrent": ["LongTermDebtNoncurrent"],
    "debt_current": ["LongTermDebtCurrent", "DebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
    "commercial_paper": ["CommercialPaper"],
    "short_term_borrowings": ["ShortTermBorrowings"],
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "goodwill": ["Goodwill"],
    "intangibles_ex_goodwill": ["IntangibleAssetsNetExcludingGoodwill", "FiniteLivedIntangibleAssetsNet"],
    "receivables": ["AccountsReceivableNetCurrent"],
    "other_receivables": ["ReceivablesNetCurrent"],
    "inventory": ["InventoryNet"],
    "payables": ["AccountsPayableCurrent"],
    "accrued_liabilities": ["AccruedLiabilitiesCurrent"],
}
# Total debt: first of these that has a value at the latest quarter end (order matters).
DEBT_TOTAL_ORDER = ["DebtAndCapitalLeaseObligations", "DebtLongtermAndShorttermCombinedAmount"]
# Not added to cash anywhere: long_term_investments is reported for the user to decide.
PER_SHARE_OR_COUNT = {"eps_diluted", "diluted_shares_weighted"}  # never summed across quarters


def fetch_facts(cik, cache_dir=None):
    path = os.path.join(cache_dir, f"companyfacts_{int(cik)}.json") if cache_dir else None
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f), FACTS_URL.format(cik=int(cik)), "cache"
    url = FACTS_URL.format(cik=int(cik))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
    if path:
        os.makedirs(cache_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
    return data, url, "live"


def _d(s):
    return dt.date.fromisoformat(s)


def raw_entries(facts, concept, taxonomy="us-gaap"):
    node = facts.get("facts", {}).get(taxonomy, {}).get(concept)
    if not node:
        return None, None
    units = node.get("units", {})
    for u in ("USD", "USD/shares", "shares"):
        if u in units:
            return units[u], u
    k = next(iter(units), None)
    return (units[k], k) if k else (None, None)


WARNINGS = []  # collected during one summary() / CLI run


def _roundness(v):
    """Trailing zeros of an integer-valued amount (more zeros = more rounded)."""
    try:
        n = int(abs(v))
    except (TypeError, ValueError, OverflowError):
        return 0
    if n == 0 or n != abs(v):
        return 0
    z = 0
    while n % 10 == 0:
        n //= 10
        z += 1
    return z


def _dedupe(entries, forms=("10-Q", "10-K", "10-Q/A", "10-K/A", "20-F", "40-F"), concept=None):
    """Keep one value per (start, end): the most recently filed one. If one filing
    carries two different values for the same period (for example a rounded figure in
    a note and the exact one in a statement), keep the less rounded value and warn."""
    best = {}
    for e in entries:
        if e.get("form") not in forms:
            continue
        key = (e.get("start"), e["end"])
        cur = best.get(key)
        if cur is None or e.get("filed", "") > cur.get("filed", ""):
            best[key] = e
        elif e.get("filed", "") == cur.get("filed", "") and e.get("accn") == cur.get("accn") and e["val"] != cur["val"]:
            keep, drop = (e, cur) if _roundness(e["val"]) < _roundness(cur["val"]) else (cur, e)
            best[key] = keep
            msg = (f"{concept or 'concept'} {key[0] or ''}..{key[1]}: filing {e.get('accn')} has two values "
                   f"{keep['val']} and {drop['val']}; kept the less rounded {keep['val']}")
            if msg not in WARNINGS:
                WARNINGS.append(msg)
    return best


def quarters(facts, concept):
    """Return a list of quarterly values (oldest first) for a duration concept."""
    entries, unit = raw_entries(facts, concept)
    if not entries:
        return [], unit
    best = _dedupe([e for e in entries if e.get("start")], concept=concept)
    by_end = {}
    for (s, e), v in best.items():
        by_end.setdefault(e, []).append(v)
    out = {}
    for end, cands in by_end.items():
        E = _d(end)
        direct = [c for c in cands if 75 <= (E - _d(c["start"])).days <= 105]
        if direct:
            c = max(direct, key=lambda x: x.get("filed", ""))
            out[end] = {"start": c["start"], "end": end, "val": c["val"], "form": c["form"], "accn": c["accn"],
                        "filed": c.get("filed"), "fy": c.get("fy"), "fp": c.get("fp"), "how": "reported"}
            continue
        if concept in PER_SHARE_OR_COUNT or unit not in ("USD",):
            continue
        for c in sorted(cands, key=lambda x: (E - _d(x["start"])).days):
            S = c["start"]
            prev = [(k, v) for k, v in best.items() if k[0] == S and 75 <= (E - _d(k[1])).days <= 105]
            if prev:
                (ps, pe), pv = max(prev, key=lambda kv: kv[0][1])
                how = "derived: FY minus 9M YTD" if c["form"].startswith("10-K") else "derived: YTD difference"
                qs = (_d(pe) + dt.timedelta(days=1)).isoformat()
                out[end] = {"start": qs, "end": end, "val": c["val"] - pv["val"], "form": c["form"], "accn": c["accn"],
                            "filed": c.get("filed"), "fy": c.get("fy"), "fp": c.get("fp"), "how": how,
                            "from": [f'{S}..{end}={c["val"]}', f'{S}..{pe}={pv["val"]}']}
                break
    return [out[k] for k in sorted(out)], unit


def ttm(qs):
    """Sum of the latest four consecutive quarters, or None."""
    if len(qs) < 4:
        return None
    last4 = qs[-4:]
    for a, b in zip(last4, last4[1:]):
        gap = (_d(b["end"]) - _d(a["end"])).days
        if not 75 <= gap <= 105:
            return None
    return {"val": sum(q["val"] for q in last4), "start": last4[0]["start"], "end": last4[-1]["end"],
            "how": "TTM: sum of 4 quarters", "quarters": [q["end"] for q in last4]}


def instant(facts, concept, on=None, taxonomy="us-gaap"):
    entries, unit = raw_entries(facts, concept, taxonomy)
    if not entries:
        return None
    best = _dedupe([e for e in entries if not e.get("start")], concept=concept)
    vals = sorted(best.values(), key=lambda e: (e["end"], e.get("filed", "")))
    if on:
        vals = [v for v in vals if v["end"] == on]
    if not vals:
        return None
    v = vals[-1]
    return {"val": v["val"], "end": v["end"], "form": v["form"], "accn": v["accn"], "filed": v.get("filed"),
            "how": "reported", "unit": unit}


def eps_ttm(facts, latest_end, concept="EarningsPerShareDiluted"):
    """TTM diluted EPS = latest FY - prior-year YTD + current YTD (or the FY itself when
    the latest quarter ends the fiscal year). EPS is not additive across share-count
    changes, so this is an approximation; the result says so."""
    entries, _ = raw_entries(facts, concept)
    if not entries or not latest_end:
        return None
    best = _dedupe([e for e in entries if e.get("start")], concept=concept)
    E = _d(latest_end)
    cur = [v for (s, e), v in best.items() if e == latest_end]
    if not cur:
        return None
    annual = [v for v in cur if 350 <= (E - _d(v["start"])).days <= 372]
    if annual:
        a = max(annual, key=lambda x: x.get("filed", ""))
        return {"val": a["val"], "end": latest_end, "how": "reported: fiscal-year EPS", "accn": a["accn"]}
    ytd = max(cur, key=lambda v: (E - _d(v["start"])).days)
    dur = (E - _d(ytd["start"])).days
    prior = [v for (s, e), v in best.items()
             if abs((E - _d(e)).days - 364) <= 10 and abs((_d(e) - _d(s)).days - dur) <= 10]
    fy = [v for (s, e), v in best.items()
          if 350 <= (_d(e) - _d(s)).days <= 372 and 0 < (E - _d(e)).days < 364]
    if not prior or not fy:
        return None
    p = max(prior, key=lambda x: x["end"])
    f = max(fy, key=lambda x: x["end"])
    if not _d(p["end"]) < _d(f["end"]):
        return None
    val = round(f["val"] - p["val"] + ytd["val"], 4)
    return {"val": val, "end": latest_end, "how": "derived (FY - prior YTD + YTD)",
            "from": [f'FY {f["start"]}..{f["end"]}={f["val"]}', f'prior YTD {p["start"]}..{p["end"]}={p["val"]}',
                     f'YTD {ytd["start"]}..{ytd["end"]}={ytd["val"]}'],
            "caveat": "EPS is not additive across share-count changes; approximation"}


def _latest_end(r):
    if isinstance(r, list):
        return r[-1]["end"] if r else ""
    return r.get("end", "") if r else ""


def first_available(facts, names, fn):
    """Among candidate concept names, use the one with the most recent data
    (companies switch concept names over time; an old name may stop years ago)."""
    best_n, best_r = None, None
    for n in names:
        r = fn(n)
        if r and (best_r is None or _latest_end(r) > _latest_end(best_r)):
            best_n, best_r = n, r
    return best_n, best_r


def summary(facts):
    out = {"entity": facts.get("entityName"), "cik": facts.get("cik"), "flows": {}, "balance": {}, "missing": []}
    latest_end = None
    for key, names in FLOW.items():
        concept, qs = first_available(facts, names, lambda n: quarters(facts, n)[0])
        if not qs:
            out["missing"].append(key)
            continue
        item = {"concept": concept, "last_quarter": qs[-1], "quarters": qs[-8:]}
        if key not in PER_SHARE_OR_COUNT:
            item["ttm"] = ttm(qs)
        out["flows"][key] = item
        if key == "revenue":
            latest_end = qs[-1]["end"]
    out["latest_quarter_end"] = latest_end
    # A concept whose newest value is far older than the latest quarter is stale (the
    # company moved to another tag, often a custom one that companyfacts does not carry).
    out["stale"] = {}
    if latest_end:
        for key in list(out["flows"]):
            le = out["flows"][key]["last_quarter"]["end"]
            if (_d(latest_end) - _d(le)).days > 120:
                out["stale"][key] = f'{out["flows"][key]["concept"]} last reported for {le}; read this line from the filing itself'
                del out["flows"][key]
                out["missing"].append(key)
    if "d_and_a" not in out["flows"] and latest_end:
        parts = []
        for names in DA_COMPONENTS:
            c, qs = first_available(facts, names, lambda n: quarters(facts, n)[0])
            if qs and qs[-1]["end"] == latest_end:
                parts.append((c, qs))
        if len(parts) == len(DA_COMPONENTS):
            by_end = [{q["end"]: q for q in qs} for _, qs in parts]
            common = sorted(set.intersection(*[set(m) for m in by_end]))
            qsum = [{"start": by_end[0][e]["start"], "end": e, "val": sum(m[e]["val"] for m in by_end),
                     "how": "Calculation: sum of " + " + ".join(c for c, _ in parts)} for e in common]
            if qsum:
                out["flows"]["d_and_a"] = {
                    "concept": " + ".join(c for c, _ in parts), "last_quarter": qsum[-1], "quarters": qsum[-8:],
                    "ttm": ttm(qsum),
                    "note": "No single current D&A total in companyfacts; summed components. Check against the "
                            "cash-flow statement for double counting or omissions."}
                out["missing"].remove("d_and_a")
    if "eps_diluted" in out["flows"]:
        out["flows"]["eps_diluted"]["ttm"] = eps_ttm(facts, latest_end)
    for key, names in INSTANT.items():
        concept, v = first_available(facts, names, lambda n: instant(facts, n, on=latest_end) or None)
        if not v:
            concept, v = first_available(facts, names, lambda n: instant(facts, n))
            if v and latest_end and v["end"] != latest_end:
                if (_d(latest_end) - _d(v["end"])).days > 120:
                    out["stale"][key] = f"{concept} last reported for {v['end']}; read this line from the filing itself"
                    v = None
                else:
                    v["note"] = f"latest value is at {v['end']}, not the latest quarter end {latest_end}"
        if v:
            out["balance"][key] = {"concept": concept, **v}
        else:
            out["missing"].append(key)
    b = out["balance"]
    # Total debt, in order of preference, all at the latest quarter end.
    debt = None
    for n in DEBT_TOTAL_ORDER:
        v = instant(facts, n, on=latest_end) if latest_end else None
        if v:
            debt = {"concept": n, **v}
            break
    if not debt and "debt_noncurrent" in b and b["debt_noncurrent"]["end"] == latest_end:
        parts, absent = [("debt_noncurrent", b["debt_noncurrent"]["val"])], []
        for k in ("debt_current", "commercial_paper", "short_term_borrowings"):
            if b.get(k, {}).get("end") == latest_end:
                parts.append((k, b[k]["val"]))
            else:
                absent.append(k)
        debt = {"val": sum(v for _, v in parts), "end": latest_end,
                "how": "Calculation: " + " + ".join(k for k, _ in parts),
                "note": ("not found (treated as 0): " + ", ".join(absent)) if absent else None}
    if not debt and latest_end:
        v = instant(facts, "LongTermDebt", on=latest_end)
        if v:
            debt = {"concept": "LongTermDebt", **v, "note": "LongTermDebt may include or exclude the current portion; check the balance sheet"}
    if debt:
        b["debt_total"] = debt
    else:
        out["missing"].append("debt_total")
    if latest_end and b.get("goodwill", {}).get("end") == latest_end and b.get("intangibles_ex_goodwill", {}).get("end") == latest_end:
        b["goodwill_and_intangibles"] = {"val": b["goodwill"]["val"] + b["intangibles_ex_goodwill"]["val"], "end": latest_end,
                                         "how": "Calculation: goodwill + intangibles excluding goodwill"}
    forms = {e.get("form") for t in facts.get("facts", {}).values() for c in t.values()
             for u in c.get("units", {}).values() for e in u}
    if "10-Q" not in forms and forms & {"20-F", "40-F", "6-K"}:
        out["note"] = "Foreign private issuer: files 20-F/40-F/6-K, so there is no quarterly XBRL; TTM figures are not available here."
    shares = instant(facts, "EntityCommonStockSharesOutstanding", taxonomy="dei")
    if shares:
        out["balance"]["shares_outstanding"] = {"concept": "dei:EntityCommonStockSharesOutstanding", **shares,
                                                "note": "as of the cover-page date, usually after the quarter end"}
    else:
        out["missing"].append("shares_outstanding")
    f = out["flows"]
    if "operating_income" in f and "d_and_a" in f:
        oi, da = f["operating_income"], f["d_and_a"]
        e = {"how": "Calculation: operating income + D&A (EBITDA proxy, not company-defined)"}
        if oi["last_quarter"]["end"] == da["last_quarter"]["end"]:
            e["last_quarter"] = {"val": oi["last_quarter"]["val"] + da["last_quarter"]["val"], "end": oi["last_quarter"]["end"]}
        if oi.get("ttm") and da.get("ttm") and oi["ttm"]["end"] == da["ttm"]["end"]:
            e["ttm"] = {"val": oi["ttm"]["val"] + da["ttm"]["val"], "end": oi["ttm"]["end"]}
        f["ebitda"] = e
    if "operating_cash_flow" in f and "capex" in f:
        o, c = f["operating_cash_flow"], f["capex"]
        e = {"how": "Calculation: operating cash flow - capex"}
        if o["last_quarter"]["end"] == c["last_quarter"]["end"]:
            e["last_quarter"] = {"val": o["last_quarter"]["val"] - c["last_quarter"]["val"], "end": o["last_quarter"]["end"]}
        if o.get("ttm") and c.get("ttm") and o["ttm"]["end"] == c["ttm"]["end"]:
            e["ttm"] = {"val": o["ttm"]["val"] - c["ttm"]["val"], "end": o["ttm"]["end"]}
        f["free_cash_flow"] = e
    out["warnings"] = list(WARNINGS)
    out["check_reminder"] = ("Concept choice and derivations are mechanical. Cross-check the figures your conclusion "
                             "depends on against the filing; also check for an 8-K Item 2.02 (results) filed after the "
                             "latest 10-Q/10-K, which companyfacts does not include until the next periodic report.")
    return out


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cik", required=True, type=int)
    p.add_argument("--summary", action="store_true")
    p.add_argument("--concept", default=None, help="print quarterly values for one us-gaap concept")
    p.add_argument("--quarters", type=int, default=8)
    p.add_argument("--cache-dir", default=None, help="save/reuse the companyfacts JSON here")
    p.add_argument("--out", default=None, help="also write the JSON result to this file")
    a = p.parse_args()
    facts, url, mode = fetch_facts(a.cik, a.cache_dir)
    if a.concept:
        qs, unit = quarters(facts, a.concept)
        result = {"concept": a.concept, "unit": unit, "quarters": qs[-a.quarters:], "ttm": ttm(qs)}
    else:
        result = summary(facts)
    result["source"] = {"url": url, "retrieved": dt.date.today().isoformat(), "mode": mode,
                        "type": "Reported (SEC XBRL companyfacts)"}
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)


if __name__ == "__main__":
    main()
