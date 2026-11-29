"""Unit tests for `dcf.py auto` (dcf-auto v1). Synthetic companyfacts and CSVs; no network."""
import copy
import csv
import datetime as dt
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)
import dcf  # noqa: E402

M = 1e6
Q_ENDS = ["2023-12-31", "2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31", "2025-03-31", "2025-06-30",
          "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]
REV = [100] * 4 + [110] * 4 + [121] * 4  # TTM 484, prior 440 -> g1 = 10%
PRICE_DATE = "2026-11-27"


def _start(end):
    return (dt.date.fromisoformat(end) - dt.timedelta(days=90)).isoformat()


def _filed(end, days=30):
    return (dt.date.fromisoformat(end) + dt.timedelta(days=days)).isoformat()


def flow(ends, vals):
    return {"units": {"USD": [{"start": _start(e), "end": e, "val": v * M, "form": "10-Q", "accn": f"acc-{e}",
                               "filed": _filed(e), "fy": int(e[:4]), "fp": "Q"} for e, v in zip(ends, vals)]}}


def inst(end, val, unit="USD", filed=None):
    return {"units": {unit: [{"end": end, "val": val, "form": "10-Q", "accn": f"acc-{end}", "filed": filed or _filed(end)}]}}


def make_facts(ends=Q_ENDS, rev=REV, margin=0.20, da=0.05, capex=0.06, interest_q=1.0, cash=50, sti=20, debt=100,
               shares=10e6, drop=()):
    g = {"Revenues": flow(ends, rev),
         "OperatingIncomeLoss": flow(ends, [r * margin for r in rev]),
         "DepreciationDepletionAndAmortization": flow(ends, [r * da for r in rev]),
         "PaymentsToAcquirePropertyPlantAndEquipment": flow(ends, [r * capex for r in rev]),
         "InterestExpense": flow(ends, [interest_q] * len(ends)),
         "CashAndCashEquivalentsAtCarryingValue": inst(ends[-1], cash * M),
         "ShortTermInvestments": inst(ends[-1], sti * M),
         "DebtAndCapitalLeaseObligations": inst(ends[-1], debt * M)}
    for k in drop:
        g.pop(k, None)
    facts = {"entityName": "Synthetic Co", "cik": 1, "facts": {"us-gaap": g}}
    if shares is not None:
        facts["facts"]["dei"] = {"EntityCommonStockSharesOutstanding": inst("2026-10-20", shares, "shares", "2026-11-01")}
    return facts


def write_csvs(tmp, k=1.5, months=66, price=50.0):
    """Month-end rows; stock monthly return = k x SPY's, so beta = k exactly. Last row on PRICE_DATE."""
    keys = []
    y, m = 2026, 11
    for _ in range(months):
        keys.append((y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    keys.reverse()
    spy, stk, rows_s, rows_t = 100.0, 100.0, [], []
    for i, (y, m) in enumerate(keys):
        if i:
            rb = 0.03 * math.sin(i * 1.3) + 0.004
            spy *= 1 + rb
            stk *= 1 + k * rb
        d = PRICE_DATE if (y, m) == (2026, 11) else f"{y}-{m:02d}-28"
        rows_s.append((d, spy))
        rows_t.append((d, stk))
    rows_t[-1] = (PRICE_DATE, price)  # the close used for the value; beta uses adj_close
    paths = []
    for name, rows, adj in (("TEST", rows_t, [r[1] for r in rows_t[:-1]] + [stk]), ("SPY", rows_s, [r[1] for r in rows_s])):
        p = os.path.join(tmp, f"{name}_daily.csv")
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["date", "open", "high", "low", "close", "adj_close", "volume"])
            for (d, c), a in zip(rows, adj):
                w.writerow([d, c, c, c, c, a, 1000])
        paths.append(p)
    return paths


class AutoRules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.stock, self.spy = write_csvs(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def auto(self, facts=None, **kw):
        return dcf.run_auto(facts or make_facts(), kw.get("stock", self.stock), kw.get("spy", self.spy),
                            kw.get("date", PRICE_DATE), "TEST")

    def test_derived_inputs_follow_the_rules(self):
        res = self.auto()
        cfg, d = res["auto_input"], res["auto"]["derived"]
        self.assertEqual(res["auto"]["rule_version"], "dcf-auto v1")
        self.assertAlmostEqual(cfg["base_revenue"], 484.0)
        self.assertAlmostEqual(d["year1_growth_raw"], 0.10)
        for got, want in zip(cfg["growth"], [0.10, 0.08125, 0.0625, 0.04375, 0.025]):
            self.assertAlmostEqual(got, want, places=12)
        self.assertAlmostEqual(cfg["ebit_margin"], 0.20)
        self.assertAlmostEqual(cfg["da_pct"], 0.05)
        self.assertAlmostEqual(cfg["capex_pct"], 0.06)
        self.assertEqual((cfg["tax_rate"], cfg["nwc_pct_incremental"], cfg["terminal_growth"]), (0.21, 0.10, 0.025))
        c = cfg["capm"]
        self.assertEqual((c["rf"], c["erp"]), (0.045, 0.05))
        self.assertAlmostEqual(c["beta"], 1.5, places=9)
        self.assertEqual(d["beta"]["months"], 60)
        self.assertAlmostEqual(d["cost_of_debt"]["raw"], 0.04)  # 4 / 100, below rf -> clipped up
        self.assertAlmostEqual(c["cost_of_debt"], 0.045)
        self.assertAlmostEqual(cfg["cash"], 70.0)
        self.assertAlmostEqual(cfg["debt"], 100.0)
        self.assertAlmostEqual(cfg["diluted_shares"], 10.0)
        self.assertAlmostEqual(c["equity_value"], 500.0)
        self.assertEqual(cfg["price"], 50.0)
        for k in ("ebit_margin", "da_pct", "capex_pct"):
            self.assertEqual(d[k]["quarters_used"], 12)
        self.assertTrue(any("cost of debt" in f for f in res["auto"]["flags"]))
        # the value path is the ordinary one, and the reading follows the +/-15% rule
        plain = dcf.run(copy.deepcopy(cfg))
        self.assertAlmostEqual(plain["cases"][0]["base"]["value_per_share"], res["cases"][0]["base"]["value_per_share"])
        up = res["ledger_reading"]["value_to_price_minus_1"]
        self.assertEqual(res["ledger_reading"]["reading"], dcf.reading_rule(up))
        self.assertEqual(res["ledger_reading"]["rule_version"], "dcf-auto v1")

    def test_growth_clip_and_fade(self):
        res = self.auto(make_facts(rev=[100] * 8 + [300] * 4))
        g = res["auto_input"]["growth"]
        self.assertAlmostEqual(res["auto"]["derived"]["year1_growth_raw"], 2.0)
        self.assertEqual(g[0], 0.5)
        self.assertAlmostEqual(g[-1], 0.025)
        self.assertTrue(any("clipped to 50.00%" in f for f in res["auto"]["flags"]))
        res = self.auto(make_facts(rev=[100] * 8 + [50] * 4))
        self.assertEqual(res["auto_input"]["growth"][0], -0.2)

    def test_equal_weighted_quarterly_ratios(self):
        margins = [0.1] * 6 + [0.3] * 6
        f = make_facts()
        f["facts"]["us-gaap"]["OperatingIncomeLoss"] = flow(Q_ENDS, [r * m for r, m in zip(REV, margins)])
        res = self.auto(f)
        self.assertAlmostEqual(res["auto_input"]["ebit_margin"], 0.2)
        self.assertGreater(res["auto"]["derived"]["ebit_margin"]["revenue_weighted"], 0.2)

    def test_beta_clipped_both_ways(self):
        s, b = write_csvs(self.tmp.name, k=3.0)
        res = self.auto(stock=s, spy=b)
        self.assertEqual(res["auto_input"]["capm"]["beta"], 2.5)
        self.assertAlmostEqual(res["auto"]["derived"]["beta"]["raw"], 3.0, places=9)
        s, b = write_csvs(self.tmp.name, k=0.4)
        self.assertEqual(self.auto(stock=s, spy=b)["auto_input"]["capm"]["beta"], 0.8)

    def short_stock(self, months):
        d = os.path.join(self.tmp.name, f"short{months}")
        os.makedirs(d, exist_ok=True)
        return write_csvs(d, months=months)

    def test_beta_with_fewer_months_and_refusal(self):
        s, short_spy = self.short_stock(41)
        # a short stock CSV is an operator error unless it starts at the listing (--full-history)
        with self.assertRaises(dcf.InputError) as cm:
            self.auto(stock=s)
        self.assertNotIsInstance(cm.exception, dcf.NoReading)
        self.assertIn("--full-history", str(cm.exception))
        with self.assertRaises(dcf.InputError) as cm:
            dcf.run_auto(make_facts(), s, short_spy, PRICE_DATE, "TEST", True)  # SPY must always be long enough
        self.assertIn("--spy-csv starts", str(cm.exception))
        res = dcf.run_auto(make_facts(), s, self.spy, PRICE_DATE, "TEST", True)
        self.assertEqual(res["auto"]["derived"]["beta"]["months"], 40)
        self.assertTrue(any("fewer than 60" in f for f in res["auto"]["flags"]))
        s, _ = self.short_stock(36)
        with self.assertRaises(dcf.NoReading) as cm:
            dcf.run_auto(make_facts(), s, self.spy, PRICE_DATE, "TEST", True)
        self.assertIn("36 monthly returns", cm.exception.reason)

    def test_operator_errors_are_input_errors(self):
        for kw, needle in (({"date": "2026-11-26"}, "no close"),
                           ({"stock": os.path.join(self.tmp.name, "nope.csv")}, "not found")):
            with self.subTest(needle=needle):
                with self.assertRaises(dcf.InputError) as cm:
                    self.auto(**kw)
                self.assertNotIsInstance(cm.exception, dcf.NoReading)
                self.assertIn(needle, str(cm.exception))

    def test_point_in_time_uses_the_quarter_public_then(self):
        f = make_facts()
        g = f["facts"]["us-gaap"]
        for k, v in (("CashAndCashEquivalentsAtCarryingValue", 40), ("ShortTermInvestments", 10),
                     ("DebtAndCapitalLeaseObligations", 90)):
            g[k]["units"]["USD"].append(inst(Q_ENDS[-2], v * M)["units"]["USD"][0])
        f["facts"]["dei"]["EntityCommonStockSharesOutstanding"]["units"]["shares"].append(
            {"end": "2026-07-20", "val": 9e6, "form": "10-Q", "accn": "acc-old", "filed": "2026-08-01"})
        res = self.auto(f, date="2026-10-28")  # the 2026-09-30 10-Q is filed 2026-10-30
        d, cfg = res["auto"]["derived"], res["auto_input"]
        self.assertEqual(d["latest_quarter_end"], "2026-06-30")
        self.assertEqual(d["ttm_revenue_quarters"][-1], "2026-06-30")
        self.assertAlmostEqual(cfg["base_revenue"], 473.0)
        self.assertAlmostEqual(cfg["cash"], 50.0)
        self.assertAlmostEqual(cfg["diluted_shares"], 9.0)
        self.assertGreater(d["facts_entries_filed_on_or_after_price_date_dropped"], 0)
        # an entry filed on the price date itself is not yet public at the reference close
        kept, dropped = dcf.facts_as_of({"facts": {"us-gaap": {"X": {"units": {"USD": [
            {"end": "2026-09-30", "val": 1, "filed": "2026-10-28"}, {"end": "2026-06-30", "val": 1, "filed": "2026-10-27"},
            {"end": "2026-03-31", "val": 1}]}}}}}, "2026-10-28")
        self.assertEqual((len(kept["facts"]["us-gaap"]["X"]["units"]["USD"]), dropped), (1, 2))

    def test_depreciation_only_adds_intangible_amortization(self):
        base = make_facts(drop=("DepreciationDepletionAndAmortization",))
        f = copy.deepcopy(base)
        f["facts"]["us-gaap"]["Depreciation"] = flow(Q_ENDS, [r * 0.01 for r in REV])
        f["facts"]["us-gaap"]["AmortizationOfIntangibleAssets"] = flow(Q_ENDS, [r * 0.04 for r in REV])
        res = self.auto(f)
        self.assertAlmostEqual(res["auto_input"]["da_pct"], 0.05)
        self.assertEqual(res["auto"]["derived"]["da_pct"]["concept"], "Depreciation + AmortizationOfIntangibleAssets")
        self.assertTrue(any("Depreciation alone" in x for x in res["auto"]["flags"]))
        # amortization reported, but not for the latest quarter: no reading
        f["facts"]["us-gaap"]["AmortizationOfIntangibleAssets"] = flow(Q_ENDS[:-1], [r * 0.04 for r in REV[:-1]])
        with self.assertRaises(dcf.NoReading) as cm:
            self.auto(f)
        self.assertIn("Depreciation only", cm.exception.reason)
        # no amortization and no intangibles: depreciation is the whole D&A (flagged)
        f = copy.deepcopy(base)
        f["facts"]["us-gaap"]["Depreciation"] = flow(Q_ENDS, [r * 0.03 for r in REV])
        res = self.auto(f)
        self.assertAlmostEqual(res["auto_input"]["da_pct"], 0.03)
        self.assertTrue(any("Depreciation only" in x for x in res["auto"]["flags"]))

    def test_investment_lines(self):
        f = make_facts(drop=("ShortTermInvestments",))
        f["facts"]["us-gaap"]["DebtSecuritiesCurrent"] = inst(Q_ENDS[-1], 30 * M)
        f["facts"]["us-gaap"]["AvailableForSaleSecuritiesDebtSecuritiesNoncurrent"] = inst(Q_ENDS[-1], 5 * M)
        res = self.auto(f)
        self.assertAlmostEqual(res["auto_input"]["cash"], 85.0)
        self.assertEqual(res["auto"]["derived"]["cash_concepts"]["short_term_investments"], "DebtSecuritiesCurrent")
        # reported last quarter but not this one: no reading (not a silent 0)
        f = make_facts(drop=("ShortTermInvestments",))
        f["facts"]["us-gaap"]["ShortTermInvestments"] = inst(Q_ENDS[-2], 20 * M)
        with self.assertRaises(dcf.NoReading) as cm:
            self.auto(f)
        self.assertIn("ShortTermInvestments was reported for 2026-06-30", cm.exception.reason)
        # last reported years ago: 0, flagged
        f["facts"]["us-gaap"]["ShortTermInvestments"] = inst("2014-12-31", 20 * M)
        res = self.auto(f)
        self.assertAlmostEqual(res["auto_input"]["cash"], 50.0)
        self.assertTrue(any("last reported for 2014-12-31" in x for x in res["auto"]["flags"]))

    def test_53_week_ttm_flagged(self):
        ends = Q_ENDS[:-1] + ["2026-10-07"]
        res = self.auto(make_facts(ends=ends))
        self.assertTrue(any("53-week" in x for x in res["auto"]["flags"]))
        self.assertFalse(any("53-week" in x for x in self.auto()["auto"]["flags"]))

    def test_fewer_quarters_flagged_or_refused(self):
        res = self.auto(make_facts(ends=Q_ENDS[3:], rev=REV[3:]))
        self.assertEqual(res["auto"]["derived"]["ebit_margin"]["quarters_used"], 9)
        self.assertTrue(any("9 quarters" in f for f in res["auto"]["flags"]))
        with self.assertRaises(dcf.NoReading) as cm:
            self.auto(make_facts(ends=Q_ENDS[5:], rev=REV[5:]))
        self.assertIn("needs 8", cm.exception.reason)

    def test_cost_of_debt_default_when_not_computable(self):
        res = self.auto(make_facts(drop=("InterestExpense",)))
        self.assertAlmostEqual(res["auto_input"]["capm"]["cost_of_debt"], 0.065)
        res = self.auto(make_facts(interest_q=5.0))  # 20 / 100 = 20% -> rf + 6%
        self.assertAlmostEqual(res["auto_input"]["capm"]["cost_of_debt"], 0.105)

    def test_missing_optional_investments_count_as_zero(self):
        res = self.auto(make_facts(drop=("ShortTermInvestments",)))
        self.assertAlmostEqual(res["auto_input"]["cash"], 50.0)
        self.assertTrue(any("short_term_investments" in f for f in res["auto"]["flags"]))

    def test_refusals(self):
        early = make_facts()  # the latest quarter filed (oddly) before its period end
        for k, node in early["facts"]["us-gaap"].items():
            for e in node["units"]["USD"]:
                if e["end"] == Q_ENDS[-1]:
                    e["filed"] = "2026-08-01"
        cases = [
            (make_facts(drop=("DepreciationDepletionAndAmortization",)), {}, "d_and_a"),
            (make_facts(drop=("CashAndCashEquivalentsAtCarryingValue",)), {}, "cash"),
            (make_facts(drop=("DebtAndCapitalLeaseObligations",)), {}, "total debt"),
            (make_facts(shares=None), {}, "cover-page shares"),
            (make_facts(ends=["2023-06-30", "2023-09-30"] + Q_ENDS[:-2]), {}, "stale"),
            (early, {"date": "2026-08-28"}, "after the price date"),
            ({"entityName": "FPI", "facts": {"us-gaap": {}}}, {}, "no quarterly revenue"),
        ]
        for facts, kw, needle in cases:
            with self.subTest(needle=needle):
                with self.assertRaises(dcf.NoReading) as cm:
                    self.auto(facts, **kw)
                self.assertIn(needle, cm.exception.reason)

    def test_two_share_counts_on_one_date_refused(self):
        f = make_facts()
        ents = f["facts"]["dei"]["EntityCommonStockSharesOutstanding"]["units"]["shares"]
        ents.append(dict(ents[0], val=3e6))
        with self.assertRaises(dcf.NoReading) as cm:
            self.auto(f)
        self.assertIn("share counts", cm.exception.reason)

    def test_dcf_rejection_becomes_no_reading(self):
        with self.assertRaises(dcf.NoReading) as cm:
            self.auto(make_facts(capex=2.5))  # capex 250% of revenue: value path rejects it
        self.assertIn("rejected", cm.exception.reason)


class AutoCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "dcf.py"), "auto", *args],
                              capture_output=True, text=True, encoding="utf-8")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.stock, self.spy = write_csvs(t)
        self.facts = os.path.join(t, "facts.json")
        with open(self.facts, "w", encoding="utf-8") as f:
            json.dump(make_facts(), f)
        self.base = ["--facts", self.facts, "--ticker", "test", "--price-date", PRICE_DATE,
                     "--stock-csv", self.stock, "--spy-csv", self.spy]

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_run_writes_outputs(self):
        t = self.tmp.name
        out, md, inp = (os.path.join(t, x) for x in ("r.json", "r.md", "in.json"))
        p = self.run_cli(*self.base, "--out-json", out, "--out-md", md, "--write-input", inp)
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(out, encoding="utf-8") as f:
            r = json.load(f)
        self.assertEqual(r["status"], "reading")
        self.assertIn(r["ledger_reading"]["reading"], ("bullish", "neutral", "bearish"))
        with open(md, encoding="utf-8") as f:
            self.assertIn("dcf-auto v1", f.read())
        with open(inp, encoding="utf-8") as f:
            self.assertEqual(dcf.run(json.load(f))["ledger_reading"]["reading"], r["ledger_reading"]["reading"])

    def spy_close(self):
        return dcf._close_on(self.spy, PRICE_DATE)

    def test_log_reading_and_no_reading(self):
        led = os.path.join(self.tmp.name, "ledger.jsonl")
        p = self.run_cli(*self.base, "--log", led)  # --spy-ref-price is required with --log
        self.assertEqual(p.returncode, 2)
        self.assertIn("--spy-ref-price", p.stderr)
        self.assertFalse(os.path.exists(led))
        spy = self.spy_close()
        p = self.run_cli(*self.base, "--log", led, "--model", "m", "--spy-ref-price", repr(spy))
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(led, encoding="utf-8") as f:
            e = json.loads(f.readline())
        self.assertEqual((e["module"], e["ticker"], e["ref_date"], e["settleable"]), ("dcf", "TEST", PRICE_DATE, True))
        self.assertEqual(e["spy_ref_price"], round(spy, 4))
        self.assertEqual(e["detail"]["rule_version"], "dcf-auto v1")
        self.assertIn("derived_inputs", e["detail"])
        self.assertEqual(len(e["detail"]["reference_closes_checked"]), 2)
        # refusal: exit 3 and a "No reading" line
        with open(self.facts, "w", encoding="utf-8") as f:
            json.dump(make_facts(shares=None), f)
        p = self.run_cli(*self.base, "--log", led, "--spy-ref-price", repr(spy))
        self.assertEqual(p.returncode, 3, p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"], "no reading")
        with open(led, encoding="utf-8") as f:
            lines = [json.loads(x) for x in f if x.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[1]["summary"]["label"], "No reading")
        self.assertFalse(lines[1]["settleable"])
        self.assertIn("cover-page shares", lines[1]["summary"]["reason"])
        self.assertEqual(lines[1]["spy_ref_price"], round(spy, 4))

    def test_log_refuses_mismatched_spy_price(self):
        led = os.path.join(self.tmp.name, "ledger.jsonl")
        p = self.run_cli(*self.base, "--log", led, "--spy-ref-price", "1.0")
        self.assertEqual(p.returncode, 2)
        self.assertFalse(os.path.exists(led))

    def test_operator_errors_are_not_logged(self):
        led = os.path.join(self.tmp.name, "ledger.jsonl")
        base = [x if x != PRICE_DATE else "2026-11-26" for x in self.base]  # Thanksgiving
        p = self.run_cli(*base, "--log", led, "--spy-ref-price", "100")
        self.assertEqual(p.returncode, 2)
        self.assertIn("not an NYSE trading day", p.stderr)
        d = os.path.join(self.tmp.name, "short")
        os.makedirs(d)
        short, _ = write_csvs(d, months=30)
        base = [short if x == self.stock else x for x in self.base]
        p = self.run_cli(*base, "--log", led, "--spy-ref-price", repr(self.spy_close()))
        self.assertEqual(p.returncode, 2)
        self.assertIn("--full-history", p.stderr)
        self.assertFalse(os.path.exists(led))
        p = self.run_cli(*base, "--full-history", "--log", led, "--spy-ref-price", repr(self.spy_close()))
        self.assertEqual(p.returncode, 3, p.stderr)  # with --full-history the short listing is a real "no reading"
        with open(led, encoding="utf-8") as f:
            self.assertIn("36 monthly returns", json.loads(f.readline())["summary"]["reason"])

    def test_value_log_uses_its_own_module(self):
        t = self.tmp.name
        inp, led = os.path.join(t, "in.json"), os.path.join(t, "ledger.jsonl")
        p = self.run_cli(*self.base, "--write-input", inp)
        self.assertEqual(p.returncode, 0, p.stderr)
        p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "dcf.py"), "value", "--input", inp, "--log", led,
                            "--spy-ref-price", repr(self.spy_close()), "--spy-csv", self.spy, "--stock-csv", self.stock],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(led, encoding="utf-8") as f:
            self.assertEqual(json.loads(f.readline())["module"], "dcf-manual")


if __name__ == "__main__":
    unittest.main()
