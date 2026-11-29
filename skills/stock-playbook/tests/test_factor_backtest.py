"""Unit tests for scripts/factor_backtest.py. Synthetic data only; no network."""
import contextlib
import datetime as dt
import io
import json
import math
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import factor_backtest as fb  # noqa: E402
import factor_rank as fr  # noqa: E402

D = dt.date.fromisoformat


def iso(d):
    return d.isoformat()


def quarter_ends(first_year, n):
    """Calendar quarter ends starting at first_year-03-31."""
    out = []
    y, m = first_year, 3
    for _ in range(n):
        last = {3: 31, 6: 30, 9: 30, 12: 31}[m]
        out.append(dt.date(y, m, last))
        m += 3
        if m > 12:
            m, y = 3, y + 1
    return out


def entry(start, end, val, filed, form="10-Q", accn="0001"):
    return {"start": iso(start) if start else None, "end": iso(end), "val": val, "form": form,
            "accn": accn, "filed": iso(filed)}


def company_facts(rev, ni, shares, first_year=2019, lag=30, extra=None, rev_concept="Revenues", eps=None):
    """Quarterly 10-Q style facts (each quarter filed `lag` days after its end). rev / ni / shares
    are lists, one value per quarter. Q4 values are filed as the fiscal year (10-K) minus nothing:
    to keep the fixture simple every quarter is a direct 3-month value."""
    ends = quarter_ends(first_year, len(rev))
    g = {rev_concept: [], "NetIncomeLoss": [], fb.SHARES: []}
    for i, e in enumerate(ends):
        s = (ends[i - 1] + dt.timedelta(days=1)) if i else e - dt.timedelta(days=90)
        f = e + dt.timedelta(days=lag)
        g[rev_concept].append(entry(s, e, rev[i], f, accn=f"q{i}"))
        g["NetIncomeLoss"].append(entry(s, e, ni[i], f, accn=f"q{i}"))
        if shares is not None:
            g[fb.SHARES].append(entry(s, e, shares[i], f, accn=f"q{i}"))
        if eps is not None:
            g.setdefault(fb.EPS_DILUTED, []).append(entry(s, e, eps[i], f, accn=f"q{i}"))
    for c, es in (extra or {}).items():
        g.setdefault(c, []).extend(es)
    units = {c: {"units": {("shares" if c == fb.SHARES else ("USD/shares" if c == fb.EPS_DILUTED else "USD")): es}}
             for c, es in g.items() if es}
    return {"facts": {"us-gaap": units}}, ends


def weekdays(start, n):
    out, d = [], D(start)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(iso(d))
        d += dt.timedelta(days=1)
    return out


def write_csv(path, dates, closes):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("date,open,high,low,close,adj_close,volume\n")
        for d, c in zip(dates, closes):
            f.write(f"{d},{c},{c},{c},{c},{c},100\n")


def args(**kw):
    a = dict(interval=20, horizon=20, weights=None, rsi_mode="reversion", winsor="mad", min_names=6,
             min_factors=1, max_stale_days=200, rsi_lookback=504, momentum_days=20, momentum_band=0.05,
             spy_csv=None, end=None)
    a.update(kw)
    return type("A", (), a)()


class Fixture:
    """Six synthetic names with 12 quarters of facts (2019Q1-2021Q4) and prices from 2019-06-03."""

    def __init__(self, tmp, n_names=6):
        self.tmp = tmp
        self.facts_dir = os.path.join(tmp, "facts")
        self.prices_dir = os.path.join(tmp, "prices")
        os.makedirs(self.facts_dir)
        os.makedirs(self.prices_dir)
        self.dates = weekdays("2019-06-03", 600)
        spy = [100 * (1.0003 ** i) for i in range(len(self.dates))]
        write_csv(os.path.join(self.prices_dir, "SPY_daily.csv"), self.dates, spy)
        self.universe = []
        for k in range(n_names):
            t = f"T{k}"
            rev = [100 * (1 + 0.02 * (k + 1)) ** i for i in range(12)]
            ni = [10 + k - (3 if k == 5 else 0)] * 12
            facts, _ = company_facts(rev, ni, [100.0] * 12)
            with open(os.path.join(self.facts_dir, f"companyfacts_{1000 + k}.json"), "w", encoding="utf-8") as f:
                json.dump(facts, f)
            drift = 1 + 0.0005 * (k - 2)
            closes = [50 * drift ** i * (1 + 0.01 * math.sin(i / (3 + k))) for i in range(len(self.dates))]
            write_csv(os.path.join(self.prices_dir, f"{t}_daily.csv"), self.dates, closes)
            self.universe.append({"ticker": t, "cik": 1000 + k})
        self.universe_path = os.path.join(tmp, "universe.json")
        with open(self.universe_path, "w", encoding="utf-8") as f:
            json.dump(self.universe, f)

    def run(self, start="2020-03-02", **kw):
        a = args(universe=self.universe_path, facts_dir=self.facts_dir, prices_dir=self.prices_dir, start=start, **kw)
        return fb.backtest(a)


class TestPointInTime(unittest.TestCase):
    def test_fact_filed_after_rebalance_is_not_used(self):
        facts, ends = company_facts([100.0] * 8, [10.0] * 8, [100.0] * 8)
        # A restatement of the latest quarter's net income, filed much later.
        late = ends[7] + dt.timedelta(days=200)
        facts["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"].append(
            entry(ends[7] - dt.timedelta(days=91) + dt.timedelta(days=1), ends[7], 99.0, late, accn="restated"))
        before = iso(late - dt.timedelta(days=1))
        snap = fb.fundamentals(fb.facts_asof(facts, before))
        self.assertEqual(snap["net_income_ttm"]["val"], 40.0)
        after = fb.fundamentals(fb.facts_asof(facts, iso(late)))
        self.assertEqual(after["net_income_ttm"]["val"], 129.0)

    def test_quarter_not_visible_until_filed(self):
        facts, ends = company_facts([100.0 + i for i in range(8)], [10.0] * 8, [100.0] * 8, lag=40)
        d = iso(ends[7] + dt.timedelta(days=39))  # quarter has ended but is not filed yet
        snap = fb.fundamentals(fb.facts_asof(facts, d))
        self.assertEqual(snap["revenue_ttm"]["end"], iso(ends[6]))
        d2 = iso(ends[7] + dt.timedelta(days=40))
        self.assertEqual(fb.fundamentals(fb.facts_asof(facts, d2))["revenue_ttm"]["end"], iso(ends[7]))

    def test_company_snapshot_caches_by_filing_and_respects_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            co = fb.Company("T0", [1000], None, fx.facts_dir, fx.prices_dir)
            snap, key = co.snapshot("2019-04-01")
            self.assertIsNone(snap)  # nothing filed before 2019-04-30
            snap, key = co.snapshot("2020-06-01")
            self.assertLessEqual(key, "2020-06-01")
            self.assertEqual(snap["revenue_ttm"]["end"], "2020-03-31")

    def test_filing_dated_on_rebalance_day_is_not_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            co = fb.Company("T0", [1000], None, fx.facts_dir, fx.prices_dir)
            # Quarter ending 2020-03-31 is filed 2020-04-30 (lag 30).
            snap, key = co.snapshot("2020-04-30")
            self.assertLess(key, "2020-04-30")
            self.assertEqual(snap["revenue_ttm"]["end"], "2019-12-31")
            snap, key = co.snapshot("2020-05-01")
            self.assertEqual(key, "2020-04-30")
            self.assertEqual(snap["revenue_ttm"]["end"], "2020-03-31")

    def test_end_to_end_value_uses_only_filed_facts(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            # T0 gets a huge net-income restatement for 2020-03-31 filed on 2021-01-15.
            p = os.path.join(fx.facts_dir, "companyfacts_1000.json")
            with open(p, encoding="utf-8") as f:
                facts = json.load(f)
            facts["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"].append(
                {"start": "2020-01-01", "end": "2020-03-31", "val": 10000.0, "form": "10-Q/A",
                 "accn": "late", "filed": "2021-01-15"})
            with open(p, "w", encoding="utf-8") as f:
                json.dump(facts, f)
            res = fx.run(start="2020-06-01")
            r0 = res["rebalances"][0]
            self.assertLess(r0["date"], "2021-01-15")
            call = next(c for c in r0["calls"]["factor-rank"] if c["ticker"] == "T0")
            co = fb.Company("T0", [1000], None, fx.facts_dir, fx.prices_dir)
            self.assertAlmostEqual(call["raw"]["value"], round(40.0 / 100.0 / co.close[r0["date"]], 6))


class TestDerivations(unittest.TestCase):
    def test_ttm_pair_prior_year(self):
        facts, ends = company_facts([float(i + 1) for i in range(8)], [1.0] * 8, [1.0] * 8)
        snap = fb.fundamentals(fb.facts_asof(facts, "2030-01-01"))
        self.assertEqual(snap["revenue_ttm"]["val"], 5 + 6 + 7 + 8)
        self.assertEqual(snap["revenue_ttm_prior"]["val"], 1 + 2 + 3 + 4)

    def test_q4_from_fy_minus_9m_across_tag_switch(self):
        # Q1-Q3 2020 under Revenues; FY 2020 under RevenueFromContract...; 9M YTD under Revenues.
        g = {"Revenues": [], "RevenueFromContractWithCustomerExcludingAssessedTax": [], "NetIncomeLoss": []}
        ends = quarter_ends(2019, 8)
        for i, e in enumerate(ends):
            s = (ends[i - 1] + dt.timedelta(days=1)) if i else e - dt.timedelta(days=90)
            if e.month != 12:
                g["Revenues"].append(entry(s, e, 10.0 + i, e + dt.timedelta(days=30)))
            g["NetIncomeLoss"].append(entry(s, e, 1.0, e + dt.timedelta(days=30)))
        for y in (2019, 2020):
            base = 0 if y == 2019 else 4
            g["Revenues"].append(entry(dt.date(y, 1, 1), dt.date(y, 9, 30), sum(10.0 + base + j for j in range(3)),
                                       dt.date(y, 10, 30)))
            fy = sum(10.0 + base + j for j in range(3)) + 50.0 + y - 2019
            g["RevenueFromContractWithCustomerExcludingAssessedTax"].append(
                entry(dt.date(y, 1, 1), dt.date(y, 12, 31), fy, dt.date(y + 1, 1, 30), form="10-K"))
        facts = {"facts": {"us-gaap": {c: {"units": {"USD": es}} for c, es in g.items()}}}
        qs, primary = fb.merged_quarters(facts, fb.REVENUE_TIERS)
        q4 = [q for q in qs if q["end"] == "2020-12-31"]
        self.assertEqual(len(q4), 1)
        self.assertAlmostEqual(q4[0]["val"], 51.0)
        self.assertIn("FY minus 9M", q4[0]["how"])

    def test_q4_derived_when_fy_start_is_one_day_off(self):
        # IBM-style slip: FY tagged 2009-12-31..2010-12-31, 9M YTD 2010-01-01..2010-09-30.
        g = [entry(dt.date(2010, 1, 1), dt.date(2010, 3, 31), 10.0, dt.date(2010, 4, 30)),
             entry(dt.date(2010, 4, 1), dt.date(2010, 6, 30), 11.0, dt.date(2010, 7, 30)),
             entry(dt.date(2010, 7, 1), dt.date(2010, 9, 30), 12.0, dt.date(2010, 10, 30)),
             entry(dt.date(2010, 1, 1), dt.date(2010, 9, 30), 33.0, dt.date(2010, 10, 30)),
             entry(dt.date(2009, 12, 31), dt.date(2010, 12, 31), 50.0, dt.date(2011, 2, 22), form="10-K")]
        facts = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": g}}}}}
        qs, _ = fb.merged_quarters(facts, fb.REVENUE_TIERS)
        q4 = [q for q in qs if q["end"] == "2010-12-31"]
        self.assertEqual(len(q4), 1)
        self.assertAlmostEqual(q4[0]["val"], 17.0)
        # An exact-start FY is left alone, and a start 5 days off is not snapped.
        same = fb.snap_ytd_starts(g[:4] + [entry(dt.date(2010, 1, 1), dt.date(2010, 12, 31), 50.0,
                                                  dt.date(2011, 2, 22), form="10-K")])
        self.assertTrue(all("start_snapped_from" not in e for e in same))
        far = fb.snap_ytd_starts(g[:4] + [entry(dt.date(2009, 12, 27), dt.date(2010, 12, 31), 50.0,
                                                 dt.date(2011, 2, 22), form="10-K")])
        self.assertTrue(all("start_snapped_from" not in e for e in far))

    def test_fallback_revenue_concept_used_only_when_no_total(self):
        facts, _ = company_facts([5.0] * 8, [1.0] * 8, [1.0] * 8, rev_concept="SalesRevenueGoodsNet")
        snap = fb.fundamentals(fb.facts_asof(facts, "2030-01-01"))
        self.assertEqual(snap["revenue_ttm"]["val"], 20.0)
        # Add a total concept for the same periods with different values: it takes priority.
        tot, _ = company_facts([7.0] * 8, [1.0] * 8, [1.0] * 8)
        facts["facts"]["us-gaap"]["Revenues"] = tot["facts"]["us-gaap"]["Revenues"]
        snap = fb.fundamentals(fb.facts_asof(facts, "2030-01-01"))
        self.assertEqual(snap["revenue_ttm"]["val"], 28.0)

    def test_fiscal_year_share_count_for_q4(self):
        facts, ends = company_facts([1.0] * 8, [2.0] * 8, [100.0] * 7 + [None])
        sh = facts["facts"]["us-gaap"][fb.SHARES]["units"]["shares"]
        sh.pop()  # no quarterly count for the last quarter (a Q4)
        sh.append(entry(dt.date(2020, 1, 1), ends[7], 110.0, ends[7] + dt.timedelta(days=30), form="10-K"))
        snap = fb.fundamentals(fb.facts_asof(facts, "2030-01-01"))
        self.assertEqual(snap["shares"]["val"], 110.0)
        self.assertIn("fiscal-year", snap["shares"]["how"])

    def test_implied_shares_from_eps_when_no_count(self):
        facts, _ = company_facts([1.0] * 8, [50.0] * 8, None, eps=[0.5] * 8)
        snap = fb.fundamentals(fb.facts_asof(facts, "2030-01-01"))
        self.assertAlmostEqual(snap["shares"]["val"], 100.0)
        self.assertTrue(snap["shares"]["how"].startswith("implied"))

    def test_basic_and_diluted_share_concept(self):
        facts, ends = company_facts([1.0] * 8, [-5.0] * 8, None)
        es = [entry(ends[i] - dt.timedelta(days=89), ends[i], 200.0, ends[i] + dt.timedelta(days=30))
              for i in range(8)]
        facts["facts"]["us-gaap"][fb.SHARES_BASIC_AND_DILUTED] = {"units": {"shares": es}}
        snap = fb.fundamentals(fb.facts_asof(facts, "2030-01-01"))
        self.assertEqual(snap["shares"]["val"], 200.0)

    def test_split_factor_after_filed_date(self):
        sp = [("2020-06-01", 4.0), ("2021-06-01", 10.0)]
        self.assertEqual(fb.split_factor_after(sp, "2020-05-01"), 40.0)
        self.assertEqual(fb.split_factor_after(sp, "2020-06-01"), 10.0)
        self.assertEqual(fb.split_factor_after(sp, "2022-01-01"), 1.0)

    def test_split_adjusts_eps_in_build_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            with open(os.path.join(fx.prices_dir, "T1_splits.json"), "w", encoding="utf-8") as f:
                json.dump([{"date": "2025-01-02", "numerator": 4, "denominator": 1}], f)
            co = fb.Company("T1", [1001], None, fx.facts_dir, fx.prices_dir)
            d = "2020-06-01"
            nm, _ = fb.build_name(co, d, 200, 504)
            self.assertAlmostEqual(nm["eps_ttm"], 44.0 / (100.0 * 4))
            self.assertTrue(any("x4" in f for f in nm["flags"]))

    def test_stale_ttm_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            co = fb.Company("T0", [1000], None, fx.facts_dir, fx.prices_dir)
            # On 2021-08-02 the latest filed quarter ends 2021-06-30 (filed 2021-07-30), 33 days earlier.
            nm, _ = fb.build_name(co, "2021-08-02", 200, 504)
            self.assertIsNotNone(nm["raw"]["value"])
            self.assertIsNotNone(nm["raw"]["growth"])
            nm, _ = fb.build_name(co, "2021-08-02", 30, 504)
            self.assertIsNone(nm["raw"]["value"])
            self.assertIsNone(nm["raw"]["growth"])


class TestBacktest(unittest.TestCase):
    def test_calendar_and_forward_excess(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            res = fx.run()
            rows = res["rebalances"]
            cal = fx.dates
            idx = [cal.index(r["date"]) for r in rows]
            self.assertEqual(rows[0]["date"], "2020-03-02")
            self.assertTrue(all(b - a == 20 for a, b in zip(idx, idx[1:])))
            self.assertLessEqual(idx[-1] + 20, len(cal) - 1)
            self.assertEqual(rows[0]["forward_date"], cal[idx[0] + 20])
            co = fb.Company("T3", [1003], None, fx.facts_dir, fx.prices_dir)
            spy = dict(fb.read_series(os.path.join(fx.prices_dir, "SPY_daily.csv")))
            d, f = rows[0]["date"], rows[0]["forward_date"]
            want = co.close[f] / co.close[d] - 1 - (spy[f] / spy[d] - 1)
            c = next(c for c in rows[0]["calls"]["factor-rank"] if c["ticker"] == "T3")
            self.assertAlmostEqual(c["excess"], round(want, 6))

    def test_buckets_match_factor_rank_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            res = fx.run()
            r = res["rebalances"][0]
            calls = r["calls"]["factor-rank"]
            self.assertEqual(len(calls), 6)
            self.assertEqual([c["reading"] for c in calls].count("bullish"), 2)
            self.assertEqual([c["reading"] for c in calls].count("bearish"), 2)
            # Recompute with factor_rank.run on the same raw values.
            names = [{"ticker": c["ticker"], "sector": None, "raw": dict(c["raw"]), "flags": []} for c in calls]
            out = fr.run(names, {"value": 1.0, "growth": 1.0, "rsi": 1.0}, "mad", False, "reversion")
            for c in calls:
                self.assertEqual(out["buckets"][c["ticker"]], c["reading"])

    def test_momentum_baseline_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            res = fx.run()
            for r in res["rebalances"]:
                for c in r["calls"]["baseline-momentum"]:
                    p = c["past_excess"]
                    want = "bullish" if p > 0.05 else ("bearish" if p < -0.05 else "neutral")
                    self.assertEqual(c["reading"], want)

    def test_momentum_needs_every_session_in_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            base = fx.run()
            r0 = base["rebalances"][0]
            self.assertIn("T0", [c["ticker"] for c in r0["calls"]["baseline-momentum"]])
            # Drop one session inside T0's 21-session momentum window for the first rebalance.
            i = fx.dates.index(r0["date"])
            gap = fx.dates[i - 5]
            keep = [k for k, d in enumerate(fx.dates) if d != gap]
            closes = [50 * 0.999 ** k * (1 + 0.01 * math.sin(k / 3)) for k in range(len(fx.dates))]
            write_csv(os.path.join(fx.prices_dir, "T0_daily.csv"), [fx.dates[k] for k in keep],
                      [closes[k] for k in keep])
            r0 = fx.run()["rebalances"][0]
            self.assertNotIn("T0", [c["ticker"] for c in r0["calls"]["baseline-momentum"]])
            self.assertIn("T0", [c["ticker"] for c in r0["calls"]["baseline-bullish"]])

    def test_summary_counts_and_t_stat(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            res = fx.run()
            s = next(m for m in res["summary"] if m["method"] == "factor-rank")
            hits = scored = 0
            spreads = []
            for r in res["rebalances"]:
                b = [c["excess"] for c in r["calls"]["factor-rank"] if c["reading"] == "bullish"]
                e = [c["excess"] for c in r["calls"]["factor-rank"] if c["reading"] == "bearish"]
                hits += sum(x > 0 for x in b) + sum(x < 0 for x in e)
                scored += len(b) + len(e)
                spreads.append(sum(b) / len(b) - sum(e) / len(e))
            self.assertEqual((s["hits"], s["scored"]), (hits, scored))
            m = sum(spreads) / len(spreads)
            sd = math.sqrt(sum((x - m) ** 2 for x in spreads) / (len(spreads) - 1))
            self.assertAlmostEqual(s["mean_spread"], round(m, 6))
            self.assertAlmostEqual(s["t_stat"], round(m / (sd / math.sqrt(len(spreads))), 3))
            years = res["by_year"]["factor-rank"]
            self.assertEqual(sum(y["scored"] for y in years), scored)
            bb = next(m for m in res["summary"] if m["method"] == "baseline-bullish")
            self.assertEqual(bb["neutral"], 0)

    def test_min_names_blocks_factor_rank(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, n_names=5)
            res = fx.run()
            self.assertTrue(all(not r["calls"]["factor-rank"] for r in res["rebalances"]))
            self.assertIn("< 6", res["rebalances"][0]["factor_rank_note"])
            res = fx.run(min_names=5)
            self.assertEqual(len(res["rebalances"][0]["calls"]["factor-rank"]), 5)

    def test_name_without_price_is_counted_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp, n_names=7)
            p = os.path.join(fx.prices_dir, "T6_daily.csv")
            write_csv(p, fx.dates[300:], [20.0 + 0.01 * i for i in range(len(fx.dates) - 300)])
            res = fx.run()
            r0 = res["rebalances"][0]
            self.assertIn("T6", r0["coverage"]["no_price"])
            self.assertGreaterEqual(r0["coverage"]["names_with_missing_data"], 1)
            self.assertFalse(any(c["ticker"] == "T6" for c in r0["calls"]["factor-rank"]))

    def test_cli_writes_json_and_md_without_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            oj, om = os.path.join(tmp, "r.json"), os.path.join(tmp, "r.md")
            with contextlib.redirect_stdout(io.StringIO()):
                rc = fb.main(["--universe", fx.universe_path, "--facts-dir", fx.facts_dir, "--prices-dir",
                              fx.prices_dir, "--start", "2020-03-02", "--out-json", oj, "--out-md", om, "--quiet"])
            self.assertEqual(rc, 0)
            with open(oj, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            self.assertEqual(json.loads(raw.decode("utf-8"))["label"], "Backtest")
            with open(om, "rb") as f:
                rawmd = f.read()
            self.assertNotIn(b"\r\n", rawmd)  # LF line endings, also on Windows
            md = rawmd.decode("utf-8")
            self.assertIn("| factor-rank |", md)
            self.assertIn("By year, factor-rank", md)

    def test_cli_error_on_bad_universe(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = Fixture(tmp)
            bad = os.path.join(tmp, "bad.json")
            with open(bad, "w", encoding="utf-8") as f:
                json.dump([{"ticker": "X", "cik": "abc"}], f)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = fb.main(["--universe", bad, "--facts-dir", fx.facts_dir, "--prices-dir", fx.prices_dir,
                              "--start", "2020-03-02"])
            self.assertEqual(rc, 2)
            self.assertIn("cik", err.getvalue())


if __name__ == "__main__":
    unittest.main()
