#!/usr/bin/env python3
"""Compare methods in one ledger: readings, agreement, and (after settlement) hits.

Usage:
    python compare.py --ledger ./signals/ledger.jsonl [--settled ./signals/settled.jsonl] \
        --out-json compare.json --out-md compare.md

Reads a ledger that mixes stock-signal lines and stock-playbook lines (ledger.py log) and,
optionally, the settled.jsonl that `ledger.py settle` writes.

Method key ("source/module"): source_skill/module; a line without those fields is a
stock-signal line, "stock-signal/four-factor".
Reading of a line: summary.reading if it is bullish / neutral / bearish / none; otherwise
from summary.label, as stock-signal's aggregate.py and ledger.py write it: "Leaning bullish"
-> bullish, "Neutral" -> neutral, "Leaning bearish" -> bearish, "Split" (as many bullish
as bearish votes) -> neutral, because it is a non-directional reading that was given and
settle scores it like Neutral; "Insufficient" (fewer than 3 valid votes), "No reading", a
missing label, or anything else -> "no reading". (Plain "Bullish" / "Bearish" are also
accepted although no current script writes them.)
Round = ref_date. A call is one (method, ticker, ref_date); if the ledger has several lines
for the same call, the last one in file order counts and the duplicates are reported.

Per method, overall and per round:
    calls; readings (bullish / neutral / bearish / no reading);
    neutral share = neutral / (bullish + neutral + bearish), no-reading share = no reading / calls;
    after settlement (settled.jsonl lines matched on method, ticker, ref_date):
    scored = settled bullish + bearish calls, hits (bullish and ticker beat SPY, or bearish
    and it lagged; taken from the settled line's "outcome" when it has one, so a rounded
    excess of 0.0000 cannot disagree with settle), "hits/scored" as a count with the sample size (never a percentage),
    mean excess return (ticker minus SPY) of settled bullish calls, of settled bearish calls,
    and their difference (bullish minus bearish; null unless both groups have a call),
    settled neutral calls (not scored).
Pairwise agreement, for every pair of methods, on the (ticker, ref_date) pairs where both
gave a reading (no reading excluded): n, same reading, opposite (bullish vs bearish), and
one-neutral; agreement = same / n. Calls only one method made are counted per pair.
Before settlement the report gives readings and agreement only and says so.

Settle a shared ledger only with `ledger.py settle`: its lines carry "source". stock-signal's
settle.py writes lines without "source" (and would key playbook lines as four-factor), so
when the ledger has stock-playbook lines a settled line without "source" is refused.

Outputs JSON on stdout; --out-json writes it (UTF-8, no BOM); --out-md writes Markdown
tables. Standard library only; deterministic. A round's names move together, so
independent observations are far fewer than calls; the report repeats this.
"""
import argparse
import itertools
import json
import os
import statistics
import sys
from collections import OrderedDict, defaultdict

READINGS = ("bullish", "neutral", "bearish", "no reading")
CAUTION = ("Calls in one round move together, so independent observations are far fewer than calls. "
           "Report hits as counts with the sample size; a few rounds prove nothing.")


class InputError(ValueError):
    pass


def method_of(e):
    if e.get("source"):
        return str(e["source"])
    return f'{e.get("source_skill") or "stock-signal"}/{e.get("module") or "four-factor"}'


def reading_of(e):
    s = e.get("summary") if isinstance(e.get("summary"), dict) else {}
    r = str(s.get("reading") or "").strip().lower()
    if r in ("bullish", "neutral", "bearish"):
        return r
    if r in ("none", "no reading", "no-reading"):
        return "no reading"
    lab = str(s.get("label") or e.get("label") or "").strip().lower()
    if lab in ("leaning bullish", "bullish"):
        return "bullish"
    if lab in ("neutral", "split"):
        return "neutral"
    if lab in ("leaning bearish", "bearish"):
        return "bearish"
    return "no reading"


def _lines(path):
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for i, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError as ex:
                raise InputError(f"{path} line {i}: not JSON ({ex})")
            if not isinstance(e, dict):
                raise InputError(f"{path} line {i}: not a JSON object")
            out.append((i, e))
    return out


def load_calls(ledger_path):
    calls, dups = OrderedDict(), []
    for i, e in _lines(ledger_path):
        t, d = str(e.get("ticker") or "").upper(), e.get("ref_date")
        if not t or not d:
            raise InputError(f"{ledger_path} line {i}: needs ticker and ref_date")
        k = (method_of(e), t, d)
        if k in calls:
            dups.append(f"{k[0]} {t} {d}: line {i} replaces line {calls[k]['line']}")
        reason = (e.get("summary") or {}).get("reason") if isinstance(e.get("summary"), dict) else None
        calls[k] = {"method": k[0], "ticker": t, "ref_date": d, "reading": reading_of(e), "line": i,
                    "reason": reason}
    return calls, dups


def load_settled(path, calls):
    out, unmatched = {}, []
    shared = any(m.startswith("stock-playbook/") for m, _, _ in calls)
    for i, e in _lines(path):
        if shared and not e.get("source"):
            raise InputError(f"{path} line {i}: settled line has no 'source'. The ledger mixes stock-playbook and "
                             "stock-signal lines; settle it with `ledger.py settle` (stock-signal's settle.py "
                             "does not record the method)")
        k = (method_of(e), str(e.get("ticker") or "").upper(), e.get("ref_date"))
        if k not in calls:
            unmatched.append(f"line {i}: {k[0]} {k[1]} {k[2]} is not in the ledger")
            continue
        try:
            ex = float(e["excess"])
        except (KeyError, TypeError, ValueError):
            raise InputError(f"{path} line {i}: needs a numeric 'excess'")
        out[k] = {"excess": ex, "outcome": e.get("outcome"), "end_date": e.get("end_date"),
                  "reading": reading_of({"summary": {"label": e.get("label")}})}
    return out, unmatched


def _mean(xs):
    return statistics.fmean(xs) if xs else None


def stats(items, settled):
    c = {r: 0 for r in READINGS}
    for x in items:
        c[x["reading"]] += 1
    given = c["bullish"] + c["neutral"] + c["bearish"]
    out = {"calls": len(items), "readings": c,
           "neutral_share": (c["neutral"] / given) if given else None,
           "no_reading_share": (c["no reading"] / len(items)) if items else None}
    if settled is None:
        return out
    bull, bear, neut, hits = [], [], 0, 0
    for x in items:
        s = settled.get((x["method"], x["ticker"], x["ref_date"]))
        if not s:
            continue
        o = s.get("outcome")
        if x["reading"] == "bullish":
            bull.append(s["excess"])
            hits += (o == "hit") if o in ("hit", "miss") else s["excess"] > 0
        elif x["reading"] == "bearish":
            bear.append(s["excess"])
            hits += (o == "hit") if o in ("hit", "miss") else s["excess"] < 0
        elif x["reading"] == "neutral":
            neut += 1
    scored = len(bull) + len(bear)
    mb, ms = _mean(bull), _mean(bear)
    out.update({"settled": scored + neut, "scored": scored, "hits": hits, "hit_count": f"{hits}/{scored}",
                "settled_neutral_not_scored": neut,
                "mean_excess_bullish": mb, "n_bullish_settled": len(bull),
                "mean_excess_bearish": ms, "n_bearish_settled": len(bear),
                "bullish_minus_bearish": (mb - ms) if mb is not None and ms is not None else None})
    return out


def agreement(calls):
    by = defaultdict(dict)
    for (m, t, d), x in calls.items():
        by[m][(t, d)] = x["reading"]
    out = []
    for a, b in itertools.combinations(sorted(by), 2):
        keys = sorted(set(by[a]) & set(by[b]))
        both = [k for k in keys if by[a][k] != "no reading" and by[b][k] != "no reading"]
        same = sum(by[a][k] == by[b][k] for k in both)
        opp = sum({by[a][k], by[b][k]} == {"bullish", "bearish"} for k in both)
        out.append({"method_a": a, "method_b": b, "common_calls": len(keys),
                    "excluded_no_reading": len(keys) - len(both), "n": len(both), "same": same,
                    "opposite": opp, "one_neutral": len(both) - same - opp,
                    "agreement": (same / len(both)) if both else None,
                    "only_a": len(set(by[a]) - set(by[b])), "only_b": len(set(by[b]) - set(by[a]))})
    return out


def compare(ledger_path, settled_path=None):
    calls, dups = load_calls(ledger_path)
    settled, unmatched = (None, [])
    if settled_path:
        settled, unmatched = load_settled(settled_path, calls)
    methods = sorted({x["method"] for x in calls.values()})
    rounds = sorted({x["ref_date"] for x in calls.values()})
    items = list(calls.values())
    by_method = {m: stats([x for x in items if x["method"] == m], settled) for m in methods}
    by_round = {d: {m: stats([x for x in items if x["method"] == m and x["ref_date"] == d], settled)
                    for m in methods if any(x["method"] == m and x["ref_date"] == d for x in items)}
                for d in rounds}
    grid = {d: {} for d in rounds}
    for x in items:
        grid[x["ref_date"]].setdefault(x["ticker"], {})[x["method"]] = x["reading"]
    reasons = [f'{x["method"]} {x["ticker"]} {x["ref_date"]}: {x["reason"]}' for x in items
               if x["reading"] == "no reading" and x.get("reason")]
    return {"ledger": os.path.abspath(ledger_path), "settled_file": os.path.abspath(settled_path) if settled_path else None,
            "status": "settled results included" if settled else "before settlement: readings and agreement only",
            "methods": methods, "rounds": rounds, "by_method": by_method, "by_round": by_round,
            "agreement": agreement(calls), "readings_grid": grid, "no_reading_reasons": reasons,
            "duplicates": dups, "settled_unmatched": unmatched, "caution": CAUTION}


def _p(x):
    return "n/a" if x is None else f"{x * 100:.1f}%"


def _sp(x):
    return "n/a" if x is None else f"{x * 100:+.2f}%"


def to_markdown(res):
    settled = res["settled_file"] is not None
    L = [f"# Method comparison ({res['status']})", "", f"Rounds (ref dates): {', '.join(res['rounds']) or 'none'}.", ""]
    hdr = "| Method | Calls | Bullish | Neutral | Bearish | No reading | Neutral share |"
    sep = "| --- | --- | --- | --- | --- | --- | --- |"
    if settled:
        hdr += " Hits / scored | Mean excess bullish | Mean excess bearish | Bullish − bearish |"
        sep += " --- | --- | --- | --- |"

    def table(block):
        out = [hdr, sep]
        for m, s in block.items():
            c = s["readings"]
            row = (f"| {m} | {s['calls']} | {c['bullish']} | {c['neutral']} | {c['bearish']} | {c['no reading']} | "
                   f"{_p(s['neutral_share'])} |")
            if settled:
                row += (f" {s['hit_count']} | {_sp(s['mean_excess_bullish'])} (n={s['n_bullish_settled']}) | "
                        f"{_sp(s['mean_excess_bearish'])} (n={s['n_bearish_settled']}) | {_sp(s['bullish_minus_bearish'])} |")
            out.append(row)
        return out

    L += ["## All rounds", ""] + table(res["by_method"]) + [""]
    for d, block in res["by_round"].items():
        L += [f"## Round {d}", ""] + table(block) + [""]
        ms = res["methods"]
        L += ["| Ticker | " + " | ".join(ms) + " |", "| --- |" + " --- |" * len(ms)]
        for t in sorted(res["readings_grid"][d]):
            g = res["readings_grid"][d][t]
            L.append(f"| {t} | " + " | ".join(g.get(m, "—") for m in ms) + " |")
        L.append("")
    L += ["## Pairwise agreement (both gave a reading)", "",
          "| Method A | Method B | n | Same | Opposite | One neutral | Agreement | No reading excluded |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for a in res["agreement"]:
        L.append(f"| {a['method_a']} | {a['method_b']} | {a['n']} | {a['same']} | {a['opposite']} | {a['one_neutral']} | "
                 f"{_p(a['agreement'])} | {a['excluded_no_reading']} |")
    L.append("")
    if res["no_reading_reasons"]:
        L += ["## No-reading reasons", ""] + [f"- {r}" for r in res["no_reading_reasons"]] + [""]
    if res["duplicates"]:
        L += ["## Duplicate lines (last one counts)", ""] + [f"- {r}" for r in res["duplicates"]] + [""]
    if res["settled_unmatched"]:
        L += ["## Settled lines not in the ledger", ""] + [f"- {r}" for r in res["settled_unmatched"]] + [""]
    L += [res["caution"], ""]
    return "\n".join(L)


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ledger", required=True)
    p.add_argument("--settled", help="settled.jsonl from ledger.py settle")
    p.add_argument("--out", "--out-json", dest="out")
    p.add_argument("--out-md")
    a = p.parse_args(argv)
    try:
        res = compare(a.ledger, a.settled)
        if a.out_md:
            with open(a.out_md, "w", encoding="utf-8") as f:
                f.write(to_markdown(res))
            res["markdown_written"] = a.out_md
    except (InputError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    text = json.dumps(res, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
