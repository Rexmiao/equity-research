#!/usr/bin/env python3
"""Tally factor views for the stock-signal skill and optionally append a ledger entry.

Input: a JSON file containing a list of factor objects, each with at least
    {"factor": "fundamentals|valuation|momentum|risk", "view": "bullish|neutral|bearish|abstain"}
Optional "sample": 1, 2, ... when the same factor brief was run more than once.
(The older key "analyst" is still accepted in place of "factor".)

Rules (fixed so the same views always give the same label; all views are relative to SPY):
1. Samples of the same factor are collapsed first: the factor's view is the most
   common non-abstain view among its samples. A tie between different views makes
   that factor "split", which counts as an abstention. Each factor gets one vote.
2. valid = factors with a bullish, neutral or bearish vote.
3. Label:
   - "Insufficient"     if valid < 3
   - "Split"            if bullish == bearish > 0 and neutral votes are fewer than bullish + bearish
                        (e.g. 2/0/2 or 1/1/1), or the most common view holds < 50% of valid votes
   - "Leaning bullish"  if (bullish - bearish) / valid >= 1/3
   - "Leaning bearish"  if (bullish - bearish) / valid <= -1/3
   - "Neutral"          otherwise
Unknown view strings are treated as abstain and reported in "warnings".

Settle-after date = reference date + horizon weekdays (exchange holidays are not
excluded; settle.py uses the first close on or after that date found for both the
ticker and SPY).

Standard library only. Prints JSON to stdout first, then appends to the ledger, so a
console encoding problem can never leave a half-logged call.
"""
import argparse
import datetime as dt
import json
import os
import sys
from collections import Counter, OrderedDict

VALID = ("bullish", "neutral", "bearish")
LABEL_ZH = {
    "Leaning bullish": "偏多",
    "Neutral": "中性",
    "Leaning bearish": "偏空",
    "Split": "分歧",
    "Insufficient": "有效票不足",
}


def add_weekdays(start, n):
    d, added = start, 0
    while added < n:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            added += 1
    return d


def normalize(view, warnings, who):
    v = str(view or "").strip().lower()
    if v in VALID or v == "abstain":
        return v
    warnings.append(f"{who}: unknown view {view!r} treated as abstain")
    return "abstain"


def collapse(views, warnings):
    by_factor = OrderedDict()
    for i, item in enumerate(views):
        if not isinstance(item, dict):
            raise SystemExit(f"item {i} is not an object: {item!r}")
        who = str(item.get("factor") or item.get("analyst") or f"factor_{i + 1}").strip().lower()
        by_factor.setdefault(who, []).append(normalize(item.get("view"), warnings, who))
    result = OrderedDict()
    for who, vs in by_factor.items():
        counts = Counter(v for v in vs if v != "abstain")
        if not counts:
            final, agree = "abstain", None
        else:
            top = counts.most_common()
            if len(top) > 1 and top[0][1] == top[1][1]:
                final = "abstain"
                warnings.append(f"{who}: samples split {dict(counts)}, counted as abstain")
            else:
                final = top[0][0]
            agree = f"{top[0][1]}/{len(vs)}"
        result[who] = {"view": final, "samples": len(vs), "sample_agreement": agree, "raw": vs}
    return result


def label_for(n_bull, n_neu, n_bear):
    valid = n_bull + n_neu + n_bear
    if valid < 3:
        return "Insufficient", 0.0
    net = (n_bull - n_bear) / valid
    top_share = max(n_bull, n_neu, n_bear) / valid
    opposed = n_bull == n_bear and n_bull > 0 and n_neu < n_bull + n_bear
    if opposed or top_share < 0.5:
        return "Split", net
    if net >= 1 / 3 - 1e-9:
        return "Leaning bullish", net
    if net <= -1 / 3 + 1e-9:
        return "Leaning bearish", net
    return "Neutral", net


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("views_json")
    p.add_argument("--ticker", required=True)
    p.add_argument("--horizon", type=int, default=20, help="trading days (positive)")
    p.add_argument("--ref-date", default=None, help="YYYY-MM-DD of the reference close")
    p.add_argument("--ref-price", type=float, default=None, help="ticker close on ref-date")
    p.add_argument("--spy-ref-price", type=float, default=None, help="SPY close on ref-date")
    p.add_argument("--ref-source", default=None, help="where the closes came from (outlet/URL)")
    p.add_argument("--model", default=None)
    p.add_argument("--thesis", default=None)
    p.add_argument("--ledger", default=None, help="append a JSON line to this ledger file")
    a = p.parse_args()
    if a.horizon <= 0:
        raise SystemExit("--horizon must be a positive number of trading days")

    with open(a.views_json, encoding="utf-8") as f:
        views = json.load(f)
    if not isinstance(views, list) or not views:
        raise SystemExit("views_json must contain a non-empty JSON list")

    warnings = []
    factors = collapse(views, warnings)
    c = Counter(v["view"] for v in factors.values())
    n_bull, n_neu, n_bear, n_abs = c["bullish"], c["neutral"], c["bearish"], c["abstain"]
    label, net = label_for(n_bull, n_neu, n_bear)

    settle_after = add_weekdays(dt.date.fromisoformat(a.ref_date), a.horizon).isoformat() if a.ref_date else None
    settleable = None not in (a.ref_date, a.ref_price, a.spy_ref_price)

    summary = {
        "ticker": a.ticker.upper(),
        "horizon_days": a.horizon,
        "benchmark": "SPY",
        "n_factors": len(factors),
        "n_bullish": n_bull,
        "n_neutral": n_neu,
        "n_bearish": n_bear,
        "n_abstain": n_abs,
        "votes_text": f"{n_bull} bullish / {n_neu} neutral / {n_bear} bearish / {n_abs} abstained",
        "votes_text_zh": f"偏多 {n_bull}／中性 {n_neu}／偏空 {n_bear}／弃权 {n_abs}",
        "label": label,
        "label_zh": LABEL_ZH[label],
        "net_score": round(net, 2),
        "factors": {k: {kk: vv for kk, vv in v.items() if kk != "raw"} for k, v in factors.items()},
        "settle_after": settle_after,
        "settleable": settleable,
        "warnings": warnings,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    if a.ledger:
        folder = os.path.dirname(os.path.abspath(a.ledger))
        os.makedirs(folder, exist_ok=True)
        entry = {
            "logged_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "ticker": a.ticker.upper(),
            "horizon_days": a.horizon,
            "benchmark": "SPY",
            "ref_date": a.ref_date,
            "ref_price": a.ref_price,
            "spy_ref_price": a.spy_ref_price,
            "ref_source": a.ref_source,
            "settle_after": settle_after,
            "settleable": settleable,
            "model": a.model,
            "thesis": a.thesis,
            "summary": {k: summary[k] for k in ("n_bullish", "n_neutral", "n_bearish", "n_abstain", "net_score", "label")},
            "factors": {k: v["view"] for k, v in factors.items()},
        }
        with open(a.ledger, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
