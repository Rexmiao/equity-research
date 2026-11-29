"""Unit tests for scripts/valuation_compare.py (synthetic data only, no network)."""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)
import valuation_compare as vc  # noqa: E402


def ttm_item(v, end="2026-09-30", start="2025-10-01", basis="GAAP"):
    return {"value": v, "period_start": start, "period_end": end, "basis": basis}


def make(ticker="AAA", price=100.0, shares=1_000.0, eps=5.0, ni=5_000.0, rev=20_000.0, oi=6_000.0, da=1_000.0,
         ocf=7_000.0, capex=2_000.0, cash=1_500.0, sti=500.0, debt=3_000.0, equity=10_000.0, date="2026-11-27", end="2026-09-30"):
    return {
        "ticker": ticker,
        "price": {"value": price, "date": date, "source": "S1"},
        "shares": {"value": shares, "as_of": "2026-10-20", "source": "S2"},
        "cash": {"value": cash, "as_of": end}, "short_term_investments": {"value": sti, "as_of": end},
        "debt": {"value": debt, "as_of": end}, "equity": {"value": equity, "as_of": end},
        "ttm": {"eps_diluted": ttm_item(eps, end), "net_income": ttm_item(ni, end), "revenue": ttm_item(rev, end),
                "operating_income": ttm_item(oi, end), "d_and_a": ttm_item(da, end),
                "operating_cash_flow": ttm_item(ocf, end), "capex": ttm_item(capex, end)},
    }


def row(res, key):
    return next(r for r in res["metrics"] if r["key"] == key)


def codes(res, ticker=None):
    return {f["code"] for f in res["flags"] if ticker is None or f["ticker"] == ticker}


class Formulas(unittest.TestCase):
    def setUp(self):
        # A: mcap 100,000; EV = 100,000 + 3,000 - 2,000 = 101,000
        self.a = make("AAA")
        # B: price 50, shares 4,000 -> mcap 200,000; EV = 200,000 + 10,000 - 5,000 = 205,000
        self.b = make("BBB", price=50.0, shares=4_000.0, eps=2.0, ni=8_000.0, rev=40_000.0, oi=9_000.0, da=1_250.0,
                      ocf=12_000.0, capex=4_000.0, cash=4_000.0, sti=1_000.0, debt=10_000.0, equity=25_000.0)
        self.res = vc.compare(self.a, self.b)

    def test_hand_computed_values(self):
        A, B = "AAA", "BBB"
        self.assertAlmostEqual(row(self.res, "pe")[A]["value"], 20.0)            # 100 / 5
        self.assertAlmostEqual(row(self.res, "pe")[B]["value"], 25.0)            # 50 / 2
        self.assertAlmostEqual(row(self.res, "ev_ebitda")[A]["value"], 14.43)    # 101,000 / 7,000 = 14.428...
        self.assertAlmostEqual(row(self.res, "ev_ebitda")[B]["value"], 20.0)     # 205,000 / 10,250
        self.assertAlmostEqual(row(self.res, "ev_sales")[A]["value"], 5.05)      # 101,000 / 20,000
        self.assertAlmostEqual(row(self.res, "ev_sales")[B]["value"], 5.12)      # 205,000 / 40,000 = 5.125 -> 5.12 (Python round, half to even)
        self.assertAlmostEqual(row(self.res, "p_fcf")[A]["value"], 20.0)         # 100,000 / 5,000
        self.assertAlmostEqual(row(self.res, "p_fcf")[B]["value"], 25.0)         # 200,000 / 8,000
        self.assertAlmostEqual(row(self.res, "pb")[A]["value"], 10.0)            # 100,000 / 10,000
        self.assertAlmostEqual(row(self.res, "pb")[B]["value"], 8.0)             # 200,000 / 25,000
        inp = self.res["inputs"][A]
        self.assertAlmostEqual(inp["market_cap"], 100_000.0)
        self.assertAlmostEqual(inp["enterprise_value"], 101_000.0)
        self.assertAlmostEqual(inp["ebitda_ttm"], 7_000.0)
        self.assertAlmostEqual(inp["fcf_ttm"], 5_000.0)

    def test_cheaper_and_gap(self):
        self.assertEqual(row(self.res, "pe")["looks_cheaper"], "AAA")
        self.assertAlmostEqual(row(self.res, "pe")["gap_pct"], 25.0)             # 25/20 - 1
        self.assertEqual(row(self.res, "pb")["looks_cheaper"], "BBB")
        self.assertEqual(self.res["cheaper_count"], {"AAA": 4, "BBB": 1})

    def test_default_fifth_is_pb(self):
        self.assertEqual(self.res["fifth_metric"]["key"], "pb")
        self.assertEqual([r["key"] for r in self.res["metrics"]], ["pe", "ev_ebitda", "ev_sales", "p_fcf", "pb"])

    def test_context(self):
        c = self.res["context"]["AAA"]
        self.assertAlmostEqual(c["operating_margin_pct"], 30.0)
        self.assertAlmostEqual(c["fcf_margin_pct"], 25.0)
        self.assertAlmostEqual(c["capex_to_revenue_pct"], 10.0)
        self.assertAlmostEqual(c["net_cash_to_market_cap_pct"], -1.0)            # (2,000 - 3,000) / 100,000

    def test_deterministic(self):
        self.assertEqual(json.dumps(vc.compare(self.a, self.b), sort_keys=True), json.dumps(self.res, sort_keys=True))


class FifthMetric(unittest.TestCase):
    def test_forward_pe_when_both_sourced(self):
        a, b = make("AAA"), make("BBB")
        a["forward"] = {"eps": {"value": 8.0, "source": "S9", "label": "Third-party"}}
        b["forward"] = {"eps": {"value": 4.0, "source": "S9", "label": "Third-party"}}
        res = vc.compare(a, b)
        self.assertEqual(res["fifth_metric"]["key"], "forward_pe")
        self.assertAlmostEqual(row(res, "forward_pe")["AAA"]["value"], 12.5)
        self.assertIn("FIFTH_IS_ESTIMATE", codes(res))

    def test_one_sided_estimate_falls_back_to_pb(self):
        a, b = make("AAA"), make("BBB")
        a["forward"] = {"eps": {"value": 8.0, "source": "S9"}}
        self.assertEqual(vc.compare(a, b)["fifth_metric"]["key"], "pb")
        with self.assertRaises(vc.InputError):
            vc.compare(a, b, fifth_req="forward_pe")

    def test_peg(self):
        a, b = make("AAA"), make("BBB")
        a["forward"] = {"eps_growth_pct": {"value": 25.0, "source": "S9"}}
        b["forward"] = {"eps_growth_pct": {"value": 10.0, "source": "S9"}}
        res = vc.compare(a, b, fifth_req="peg")
        self.assertAlmostEqual(row(res, "peg")["AAA"]["value"], 0.8)            # 20 / 25
        self.assertAlmostEqual(row(res, "peg")["BBB"]["value"], 2.0)

    def test_unsourced_estimate_rejected(self):
        a = make("AAA")
        a["forward"] = {"eps": {"value": 8.0}}
        with self.assertRaises(vc.InputError):
            vc.compare(a, make("BBB"))


class EdgeCases(unittest.TestCase):
    def test_price_date_mismatch_refused(self):
        with self.assertRaises(vc.InputError):
            vc.compare(make("AAA"), make("BBB", date="2026-11-26"))
        res = vc.compare(make("AAA"), make("BBB", date="2026-11-26"), allow_mismatch=True)
        self.assertIn("DATE_MISMATCH_ALLOWED", codes(res))

    def test_negative_earnings_not_meaningful(self):
        res = vc.compare(make("AAA", eps=-1.0, ni=-1_000.0), make("BBB"))
        pe = row(res, "pe")
        self.assertEqual(pe["AAA"]["status"], "n/m")
        self.assertIsNone(pe["AAA"]["value"])
        self.assertTrue(pe["looks_cheaper"].startswith("not comparable"))
        self.assertIn("NEGATIVE_EARNINGS", codes(res, "AAA"))

    def test_negative_fcf_and_ebitda(self):
        res = vc.compare(make("AAA", ocf=1_000.0, capex=2_000.0, oi=-2_000.0, da=500.0), make("BBB"))
        self.assertEqual(row(res, "p_fcf")["AAA"]["status"], "n/m")
        self.assertEqual(row(res, "ev_ebitda")["AAA"]["status"], "n/m")
        self.assertTrue({"NEGATIVE_FCF", "NEGATIVE_EBITDA"} <= codes(res, "AAA"))

    def test_missing_optional_input_is_na_not_invented(self):
        a = make("AAA")
        del a["ttm"]["d_and_a"]
        res = vc.compare(a, make("BBB"))
        self.assertEqual(row(res, "ev_ebitda")["AAA"]["status"], "n/a")

    def test_missing_required_fails(self):
        a = make("AAA")
        del a["debt"]
        with self.assertRaises(vc.InputError):
            vc.compare(a, make("BBB"))
        b = make("BBB")
        del b["ttm"]["revenue"]["period_end"]
        with self.assertRaises(vc.InputError):
            vc.compare(make("AAA"), b)

    def test_bad_types_and_values(self):
        a = make("AAA")
        a["price"]["value"] = "100"
        with self.assertRaises(vc.InputError):
            vc.compare(a, make("BBB"))
        a = make("AAA")
        a["price"]["value"] = 0
        with self.assertRaises(vc.InputError):
            vc.compare(a, make("BBB"))
        a = make("AAA")
        a["ttm"]["capex"]["value"] = -5.0
        with self.assertRaises(vc.InputError):
            vc.compare(a, make("BBB"))
        with self.assertRaises(vc.InputError):
            vc.compare(make("AAA"), make("AAA"))

    def test_fiscal_period_mismatch(self):
        res = vc.compare(make("AAA"), make("BBB", end="2026-06-30"))
        f = [x for x in res["flags"] if x["code"] == "FISCAL_PERIOD_MISMATCH"]
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0]["severity"], "high")                              # 92 days apart

    def test_internal_period_mismatch(self):
        a = make("AAA")
        a["ttm"]["capex"]["period_end"] = "2026-06-30"
        self.assertIn("INTERNAL_PERIOD_MISMATCH", codes(vc.compare(a, make("BBB")), "AAA"))

    def test_gaap_mix_and_non_gaap(self):
        b = make("BBB")
        b["ttm"]["eps_diluted"]["basis"] = "non-GAAP"
        res = vc.compare(make("AAA"), b)
        self.assertIn("GAAP_MIX", codes(res))
        self.assertIn("NON_GAAP", codes(res, "BBB"))
        a = make("AAA")
        del a["ttm"]["revenue"]["basis"]
        self.assertIn("BASIS_UNKNOWN", codes(vc.compare(a, make("BBB")), "AAA"))

    def test_split_flags(self):
        a = make("AAA")
        a["splits"] = [{"date": "2026-11-01", "ratio": 10}]
        c = codes(vc.compare(a, make("BBB")), "AAA")
        self.assertIn("SPLIT_IN_WINDOW", c)
        self.assertIn("SHARES_PRE_SPLIT", c)                                     # shares as of 2026-10-20

    def test_per_share_consistency_check(self):
        # EPS on a pre-split basis: 10x too high versus net income / shares
        res = vc.compare(make("AAA", eps=50.0), make("BBB"))
        self.assertIn("PER_SHARE_CHECK", codes(res, "AAA"))
        self.assertNotIn("PER_SHARE_CHECK", codes(res, "BBB"))

    def test_53_week_ttm(self):
        a = make("AAA")
        for o in a["ttm"].values():
            o["period_start"] = "2025-08-29"
            o["period_end"] = "2026-09-03"
        for k in ("cash", "short_term_investments", "debt", "equity"):
            a[k]["as_of"] = "2026-09-03"
        self.assertIn("TTM_LENGTH", codes(vc.compare(a, make("BBB")), "AAA"))

    def test_sti_missing_flagged(self):
        a = make("AAA")
        del a["short_term_investments"]
        res = vc.compare(a, make("BBB"))
        self.assertIn("STI_MISSING", codes(res, "AAA"))
        self.assertAlmostEqual(res["inputs"]["AAA"]["enterprise_value"], 101_500.0)

    def test_negative_ev(self):
        res = vc.compare(make("AAA", cash=200_000.0), make("BBB"))
        self.assertEqual(row(res, "ev_ebitda")["AAA"]["status"], "n/m")
        self.assertEqual(row(res, "ev_sales")["AAA"]["status"], "n/m")


class History(unittest.TestCase):
    def test_percentile_and_range(self):
        a = make("AAA")
        # history P/E (market cap / net income): 10, 20, 30, n/m (loss)
        a["history"] = [
            {"date": "2025-12-31", "price": 50.0, "shares": 1_000.0, "net_income": 5_000.0, "revenue": 10_000.0,
             "operating_income": 1_000.0, "cash_sti": 0.0, "debt": 0.0},
            {"date": "2026-03-31", "price": 100.0, "shares": 1_000.0, "net_income": 5_000.0, "revenue": 10_000.0,
             "operating_income": 5_000.0, "cash_sti": 0.0, "debt": 0.0},
            {"date": "2026-06-30", "price": 150.0, "shares": 1_000.0, "net_income": 5_000.0, "revenue": 10_000.0,
             "operating_income": 2_000.0, "cash_sti": 0.0, "debt": 0.0},
            {"date": "2025-09-30", "price": 150.0, "shares": 1_000.0, "net_income": -5_000.0, "revenue": 10_000.0,
             "operating_income": -1_000.0, "cash_sti": 0.0, "debt": 0.0},
        ]
        res = vc.compare(a, make("BBB"))
        st = res["history"]["AAA"]["metrics"]["pe"]
        self.assertAlmostEqual(st["current_same_basis"], 20.0)                  # 100,000 / 5,000
        self.assertEqual((st["min"], st["median"], st["max"]), (10.0, 20.0, 30.0))
        self.assertEqual(st["n"], 3)
        self.assertEqual(st["excluded_n_m_or_missing"], 1)
        self.assertAlmostEqual(st["percentile"], 66.7)                          # 2 of 3 <= 20
        self.assertIn("fragile", st["note"])
        ev = res["history"]["AAA"]["metrics"]["ev_sales"]
        self.assertEqual((ev["min"], ev["max"]), (5.0, 15.0))
        c = res["context"]["AAA"]
        self.assertEqual((c["history_operating_margin_min_pct"], c["history_operating_margin_max_pct"]), (-10.0, 50.0))
        self.assertTrue(any(n.startswith("Cyclicality: AAA") for n in res["fairness_notes"]))
        self.assertIsNone(res["history"]["BBB"])


class Fairness(unittest.TestCase):
    def test_growth_margin_capex_rules(self):
        a = make("AAA")
        a["prior_ttm"] = {"revenue": {"value": 10_000.0}}                       # +100%
        b = make("BBB", oi=1_000.0, capex=500.0, ocf=4_000.0)
        b["prior_ttm"] = {"revenue": {"value": 19_000.0}}                       # +5.3%
        notes = vc.compare(a, b)["fairness_notes"]
        self.assertTrue(any(n.startswith("Growth:") for n in notes))
        self.assertTrue(any(n.startswith("Margins:") for n in notes))           # 30% vs 5%
        self.assertFalse(any(n.startswith("Capital intensity:") for n in notes))  # 10% vs 2.5% < 10 pp

    def test_lt_investment_sensitivity(self):
        a = make("AAA")
        a["long_term_investments"] = {"value": 7_000.0}
        s = vc.compare(a, make("BBB"))["ev_sensitivity"]["AAA"]
        self.assertAlmostEqual(s["ev_ebitda_incl_lt_investments"], 13.43)        # 94,000 / 7,000


class ReviewFixes(unittest.TestCase):
    def test_history_split_restated_and_jump_flagged(self):
        # split-adjusted price 10 both quarters; as-filed shares 1e8 before a 10:1 split, 1e9 after
        a = make("AAA", price=10.0, shares=1e9, ni=5e9, eps=5.0)
        hist = [{"date": "2024-03-31", "price": 10.0, "shares": 1e8, "shares_as_of": "2024-04-20", "net_income": 1e9,
                 "revenue": 1e10, "cash_sti": 0.0, "debt": 0.0},
                {"date": "2024-06-30", "price": 10.0, "shares": 1e9, "shares_as_of": "2024-07-20", "net_income": 1e9,
                 "revenue": 1e10, "cash_sti": 0.0, "debt": 0.0}]
        a["history"] = copy.deepcopy(hist)
        a["splits"] = [{"date": "2024-06-10", "ratio": 10}]
        res = vc.compare(a, make("BBB"))
        st = res["history"]["AAA"]["metrics"]["ev_sales"]
        self.assertEqual((st["min"], st["max"]), (1.0, 1.0))                     # both 1e10 / 1e10 after restating
        self.assertNotIn("HISTORY_SHARE_JUMP", codes(res, "AAA"))
        a["splits"] = []
        res = vc.compare(a, make("BBB"))
        self.assertIn("HISTORY_SHARE_JUMP", codes(res, "AAA"))
        self.assertEqual(res["history"]["AAA"]["metrics"]["ev_sales"]["min"], 0.1)

    def test_non_finite_rejected(self):
        for field in ("price", "debt"):
            for bad in (float("nan"), float("inf")):
                a = make("AAA")
                a[field]["value"] = bad
                with self.assertRaises(vc.InputError):
                    vc.compare(a, make("BBB"))
        a = make("AAA")
        a["ttm"]["eps_diluted"]["value"] = float("nan")
        with self.assertRaises(vc.InputError):
            vc.compare(a, make("BBB"))
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "p.csv")
            with open(p, "w", encoding="utf-8") as f:
                f.write("date,close\n2026-11-26,10\n2026-11-27,nan\n")
            with self.assertRaises(vc.InputError):
                vc._read_prices(p)

    def test_split_checks_without_eps(self):
        a = make("AAA")
        del a["ttm"]["eps_diluted"]
        a["splits"] = [{"date": "2026-11-01", "ratio": 10}]
        c = codes(vc.compare(a, make("BBB")), "AAA")
        self.assertTrue({"SPLIT_IN_WINDOW", "SHARES_PRE_SPLIT"} <= c)

    def test_non_gaap_spellings(self):
        for basis in ("Non GAAP", "Adjusted (non-GAAP)", "non-gaap", "adjusted"):
            a, b = make("AAA"), make("BBB")
            a["ttm"]["eps_diluted"]["basis"] = basis
            b["ttm"]["eps_diluted"]["basis"] = basis
            res = vc.compare(a, b)
            self.assertIn("NON_GAAP", codes(res, "AAA"), basis)
            self.assertNotIn("GAAP_MIX", codes(res), basis)                       # same class on both sides
        b = make("BBB")
        b["ttm"]["eps_diluted"]["basis"] = "Adjusted (non-GAAP)"
        self.assertIn("GAAP_MIX", codes(vc.compare(make("AAA"), b)))

    def test_ebitda_definition_mix(self):
        b = make("BBB")
        b["ttm"]["ebitda"] = {"value": 20_000.0, "period_end": "2026-06-30", "basis": "non-GAAP", "how": "company adjusted"}
        c = codes(vc.compare(make("AAA"), b))
        self.assertIn("EBITDA_DEFINITION_MIX", c)
        self.assertIn("NON_GAAP", c)

    def test_forward_period_and_growth_units(self):
        a, b = make("AAA"), make("BBB")
        a["forward"] = {"eps": {"value": 8.0, "period": "FY2027", "source": "S9"}}
        b["forward"] = {"eps": {"value": 4.0, "period": "FY2028", "source": "S9"}}
        self.assertIn("FORWARD_PERIOD_MISMATCH", codes(vc.compare(a, b)))
        a["forward"]["eps"].update(period="FY2027", period_end="2027-08-31")
        b["forward"]["eps"].update(period="FY2027", period_end="2027-12-31")
        self.assertIn("FORWARD_PERIOD_MISMATCH", codes(vc.compare(a, b)))
        del a["forward"]["eps"]["period_end"]
        self.assertIn("FORWARD_PERIOD_UNVERIFIED", codes(vc.compare(a, b)))
        a, b = make("AAA"), make("BBB")
        a["forward"] = {"eps_growth_pct": {"value": 0.25, "source": "S9"}}
        b["forward"] = {"eps_growth_pct": {"value": 10.0, "source": "S9"}}
        self.assertIn("GROWTH_UNITS", codes(vc.compare(a, b, fifth_req="peg"), "AAA"))

    def test_duplicate_history_and_sorting(self):
        a = make("AAA")
        h = {"date": "2026-06-30", "price": 50.0, "shares": 1_000.0, "net_income": 5_000.0, "revenue": 10_000.0}
        a["history"] = [h, dict(h)]
        with self.assertRaises(vc.InputError):
            vc.compare(a, make("BBB"))
        a["history"] = [h, dict(h, date="2026-03-31")]
        self.assertEqual(vc.compare(a, make("BBB"))["history"]["AAA"]["dates"], ["2026-03-31", "2026-06-30"])

    def test_dates_normalised_and_notes(self):
        b = make("BBB")
        for o in b["ttm"].values():
            o["period_end"] = "20260930"
        for k in ("cash", "short_term_investments", "debt", "equity"):
            b[k]["as_of"] = "20260930"
        b["notes"] = "one note"
        res = vc.compare(make("AAA"), b)
        self.assertFalse({"FISCAL_PERIOD_MISMATCH", "BALANCE_DATE_MISMATCH"} & codes(res))
        self.assertIn("BBB: one note", res["fairness_notes"])
        b["notes"] = {"x": 1}
        with self.assertRaises(vc.InputError):
            vc.compare(make("AAA"), b)
        a = make("AAA")
        a["shares"]["as_of"] = "bad"
        with self.assertRaisesRegex(vc.InputError, r"AAA\.shares\.as_of"):
            vc.compare(a, make("BBB"))

    def test_source_missing(self):
        res = vc.compare(make("AAA"), make("BBB"))
        f = next(x for x in res["flags"] if x["code"] == "SOURCE_MISSING" and x["ticker"] == "AAA")
        self.assertIn("cash", f["message"])
        self.assertNotIn("price,", f["message"])                                 # price carries "S1"

    def test_fairness_text_follows_the_result(self):
        # AAA grows faster, has the higher margin, and is cheaper on every metric
        a = make("AAA", price=50.0)
        a["prior_ttm"] = {"revenue": {"value": 10_000.0}}
        b = make("BBB", oi=1_000.0, price=300.0)
        b["prior_ttm"] = {"revenue": {"value": 19_000.0}}
        notes = vc.compare(a, b)["fairness_notes"]
        g = next(n for n in notes if n.startswith("Growth:"))
        m = next(n for n in notes if n.startswith("Margins:"))
        self.assertIn("does not explain", g)
        self.assertIn("higher-margin company (AAA) has the lower EV/Sales", m)

    def test_goodwill_tangible_pb(self):
        a = make("AAA")
        a["goodwill_and_intangibles"] = {"value": 6_000.0, "source": "S2"}
        res = vc.compare(a, make("BBB"))
        self.assertAlmostEqual(res["ev_sensitivity"]["AAA"]["tangible_pb"], 25.0)   # 100,000 / 4,000
        self.assertAlmostEqual(res["context"]["AAA"]["goodwill_intangibles_to_equity_pct"], 60.0)

    def test_sensitivity_two_decimals(self):
        a = make("AAA")
        a["long_term_investments"] = {"value": 7_700.0}
        md = vc.to_markdown(vc.compare(a, make("BBB")))
        self.assertIn("EV/EBITDA 13.33x", md)                                    # 93,300 / 7,000 = 13.329


class FakeSec:
    """Minimal stand-in for sec.py for the build helpers."""
    def __init__(self, instants=None, quarters=None):
        self.i, self.q = instants or {}, quarters or {}

    def instant(self, facts, c, on=None):
        v = self.i.get((c, on))
        return None if v is None else {"val": v, "end": on, "accn": "x"}

    def quarters(self, facts, c):
        return self.q.get(c, []), "USD"

    @staticmethod
    def ttm(qs):
        import sec
        return sec.ttm(qs)


def qser(vals, ends):
    return [{"start": e, "end": e, "val": v} for v, e in zip(vals, ends)]


class BuildHelpers(unittest.TestCase):
    ENDS = ["2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]

    def test_debt_missing_component_recorded_and_required_in_history(self):
        s = FakeSec({("LongTermDebtNoncurrent", "2026-09-30"): 100, ("LongTermDebtCurrent", "2026-09-30"): 10,
                     ("LongTermDebtNoncurrent", "2026-06-30"): 90})
        d = vc._debt_at(s, None, "2026-09-30")
        self.assertEqual(d["value"], 110)
        self.assertIn("CommercialPaper", d["missing"])
        self.assertIn("treated as 0", d["how"])
        self.assertIsNone(vc._debt_at(s, None, "2026-06-30", d["combo"], required=d["present"]))

    def test_da_level_shift_rejected(self):
        # first two quarters include amortization (~4x the later level) and are never negative
        s = FakeSec(quarters={"DA": qser([400, 410, 100, 105, 110, 112, 115], self.ENDS)})
        self.assertIsNone(vc._flow_ttm_at(s, None, ["DA"], "2025-12-31", nonneg=True, level_ref_end="2026-09-30"))
        self.assertIsNotNone(vc._flow_ttm_at(s, None, ["DA"], "2026-06-30", nonneg=True, level_ref_end="2026-09-30"))


class CliBom(unittest.TestCase):
    def test_bom_input_accepted(self):
        script = os.path.join(SCRIPTS, "valuation_compare.py")
        with tempfile.TemporaryDirectory() as d:
            pa, pb = os.path.join(d, "a.json"), os.path.join(d, "b.json")
            for path, t in ((pa, "AAA"), (pb, "BBB")):
                with open(path, "w", encoding="utf-8-sig") as f:
                    json.dump(make(t), f)
            r = subprocess.run([sys.executable, script, "compare", pa, pb], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_cli_outputs_and_exit_codes(self):
        script = os.path.join(SCRIPTS, "valuation_compare.py")
        with tempfile.TemporaryDirectory() as d:
            pa, pb, md = (os.path.join(d, n) for n in ("a.json", "b.json", "out.md"))
            with open(pa, "w", encoding="utf-8") as f:
                json.dump(make("AAA"), f)
            b = make("BBB", date="2026-11-26")
            with open(pb, "w", encoding="utf-8") as f:
                json.dump(b, f)
            r = subprocess.run([sys.executable, script, "compare", pa, pb], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertIn("price dates differ", r.stderr)
            r = subprocess.run([sys.executable, script, "compare", pa, pb, "--allow-date-mismatch", "--out-md", md],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            out = json.loads(r.stdout)
            self.assertEqual(out["tickers"], ["AAA", "BBB"])
            with open(md, encoding="utf-8") as f:
                text = f.read()
            self.assertIn("| P/E (TTM, GAAP diluted) |", text)
            self.assertIn("DATE_MISMATCH_ALLOWED", text)


if __name__ == "__main__":
    unittest.main()
