"""Unit tests for scripts/rate_shock.py. Synthetic data only; no network.

Run:
    python -m unittest discover -s tests -p "test_rate_shock.py"
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import rate_shock as rs  # noqa: E402


def company(**kw):
    c = {"name": "T", "units": "USD m", "as_of": "2026-01-01",
         "reference_rate": {"name": "SOFR", "value": 0.04},
         "tranches": [], "cash": 0.0, "cash_rate": 0.0,
         "ttm_ebitda": 50.0, "ttm_interest_expense": 7.0, "ttm_fcf": 20.0}
    c.update(kw)
    return c


def floating(**kw):
    t = {"name": "TL", "type": "floating", "principal": 100.0, "spread": 0.03, "maturity": "2030-01-01"}
    t.update(kw)
    return t


def scen(res, label, i=0):
    return next(s for s in res["companies"][i]["scenarios"] if s["scenario"] == label)


class CoreFormulas(unittest.TestCase):
    def test_floating_parallel_shock(self):
        res = rs.run(company(tranches=[floating()]), shocks=[100], horizon=1)
        r = res["companies"][0]
        self.assertAlmostEqual(r["run_rate"]["interest_expense"], 7.0)
        y = scen(res, "+100bp")["years"][0]
        self.assertAlmostEqual(y["interest_expense"], 8.0)
        self.assertAlmostEqual(y["delta_net_interest_vs_run_rate"], 1.0)
        self.assertAlmostEqual(y["fcf_after"], 19.0)
        self.assertAlmostEqual(y["fcf_change_pct"], -0.05)
        self.assertAlmostEqual(y["coverage_ebitda_to_interest"], 6.25)   # 50 / 8
        self.assertAlmostEqual(y["net_debt_end"], 101.0)                  # 100 debt + 1 extra interest paid from cash
        self.assertAlmostEqual(y["net_debt_to_ebitda"], 2.02)
        self.assertTrue(r["reconciliation"]["within_tolerance"])

    def test_floor_binds_then_releases(self):
        c = company(reference_rate={"name": "SOFR", "value": 0.002},
                    tranches=[floating(floor=0.0075)], ttm_interest_expense=3.75)
        res = rs.run(c, shocks=[100], horizon=1)
        self.assertAlmostEqual(res["companies"][0]["run_rate"]["interest_expense"], 3.75)   # (0.0075 + 0.03) * 100
        y = scen(res, "+100bp")["years"][0]
        self.assertAlmostEqual(y["interest_expense"], 4.2)                                  # (0.012 + 0.03) * 100
        self.assertAlmostEqual(y["delta_net_interest_vs_run_rate"], 0.45)

    def test_fixed_debt_unchanged_by_parallel_shock(self):
        c = company(tranches=[{"name": "Notes", "type": "fixed", "principal": 100.0, "coupon": 0.06,
                               "maturity": "2031-01-01"}], ttm_interest_expense=6.0)
        res = rs.run(c, shocks=[300], horizon=3)
        for y in scen(res, "+300bp")["years"]:
            self.assertAlmostEqual(y["interest_expense"], 6.0)
            self.assertAlmostEqual(y["delta_net_interest_vs_run_rate"], 0.0)

    def test_cap_with_index_strike(self):
        cap = {"kind": "cap", "notional": 60.0, "strike": 0.0275, "end": "2030-01-01"}
        c = company(tranches=[floating(spread=0.0375, csa=0.0026, hedges=[cap])])
        res = rs.run(c, shocks=[100], horizon=1)
        # hedged 60 * (0.0275 + 0.0375) = 3.9 ; unhedged 40 * (0.0426 + 0.0375) = 3.204
        self.assertAlmostEqual(res["companies"][0]["run_rate"]["interest_expense"], 7.104)
        # +100bp: hedged unchanged, unhedged 40 * 0.0901 = 3.604
        self.assertAlmostEqual(scen(res, "+100bp")["years"][0]["interest_expense"], 7.504)

    def test_cap_reference_basis(self):
        cap = {"kind": "cap", "notional": 100.0, "strike": 0.0275, "end": "2030-01-01", "strike_basis": "reference"}
        c = company(tranches=[floating(spread=0.0375, csa=0.0026, hedges=[cap])])
        res = rs.run(c, shocks=[100], horizon=1)
        self.assertAlmostEqual(res["companies"][0]["run_rate"]["interest_expense"], 6.76)   # (0.0275+0.0026+0.0375)*100

    def test_cap_expiry_mid_year(self):
        # cap on all 100 at strike 0.04 (= reference) ends 2026-07-02: 182 days hedged in a 365-day year
        cap = {"kind": "cap", "notional": 100.0, "strike": 0.04, "end": "2026-07-02"}
        c = company(tranches=[floating(hedges=[cap])])
        y = scen(rs.run(c, shocks=[100], horizon=1), "+100bp")["years"][0]
        expected = 100 * (0.07 * 182 + 0.08 * 183) / 365
        self.assertAlmostEqual(y["interest_expense"], round(expected, 4))

    def test_shock_effect_separated_from_hedge_roll_off(self):
        cap = {"kind": "cap", "notional": 100.0, "strike": 0.04, "end": "2026-07-02"}
        res = rs.run(company(tranches=[floating(hedges=[cap])]), shocks=[100], horizon=1)
        base_y = scen(res, "base")["years"][0]
        self.assertAlmostEqual(base_y["delta_net_interest_vs_run_rate"], 0.0)   # strike = reference: no roll-off cost
        y = scen(res, "+100bp")["years"][0]
        self.assertAlmostEqual(y["delta_net_interest_vs_base_same_year"], round(100 * 0.01 * 183 / 365, 4))

    def test_pay_fixed_swap_neutralises_shock(self):
        sw = {"kind": "pay_fixed_swap", "notional": 100.0, "fixed_rate": 0.03, "end": "2030-01-01"}
        c = company(tranches=[floating(spread=0.02, hedges=[sw])], ttm_interest_expense=5.0)
        res = rs.run(c, shocks=[300], horizon=2)
        self.assertAlmostEqual(res["companies"][0]["run_rate"]["interest_expense"], 5.0)
        for y in scen(res, "+300bp")["years"]:
            self.assertAlmostEqual(y["interest_expense"], 5.0)

    def test_receive_fixed_swap_on_fixed_note(self):
        sw = {"kind": "receive_fixed_swap", "notional": 50.0, "float_spread": 0.01, "end": "2030-01-01"}
        c = company(tranches=[{"name": "N", "type": "fixed", "principal": 100.0, "coupon": 0.06,
                               "maturity": "2031-01-01", "hedges": [sw]}], ttm_interest_expense=5.5)
        res = rs.run(c, shocks=[100], horizon=1)
        self.assertAlmostEqual(res["companies"][0]["run_rate"]["interest_expense"], 5.5)   # 50*0.05 + 50*0.06
        self.assertAlmostEqual(scen(res, "+100bp")["years"][0]["interest_expense"], 6.0)

    def test_cash_interest_offset(self):
        c = company(tranches=[floating()], cash=50.0, cash_rate=0.04)
        res = rs.run(c, shocks=[100], horizon=1)
        y = scen(res, "+100bp")["years"][0]
        self.assertAlmostEqual(y["interest_income"], 2.5)
        self.assertAlmostEqual(y["delta_net_interest_vs_run_rate"], 0.5)
        self.assertAlmostEqual(y["coverage_ebitda_to_net_interest"], round(50 / 5.5, 2))
        drivers = {d["item"]: d for d in scen(res, "+100bp")["drivers_final_year"]}
        self.assertAlmostEqual(drivers["TL"]["change"], 1.0)
        self.assertAlmostEqual(drivers["Cash interest income (offset)"]["change"], -0.5)
        self.assertAlmostEqual(sum(d["share_of_change"] for d in drivers.values()), 1.0, places=3)

    def test_cash_beta_half(self):
        c = company(tranches=[], cash=100.0, cash_rate=0.04, ttm_interest_expense=0.0)
        y = scen(rs.run(c, shocks=[200], horizon=1, cash_beta=0.5), "+200bp")["years"][0]
        self.assertAlmostEqual(y["interest_income"], 5.0)   # 100 * (0.04 + 0.5*0.02)

    def test_tax_shield(self):
        c = company(tranches=[floating()], tax_rate=0.25)
        y = scen(rs.run(c, shocks=[100], horizon=1), "+100bp")["years"][0]
        self.assertAlmostEqual(y["fcf_after"], 19.25)

    def test_commitment_fee_and_drawn_revolver(self):
        c = company(revolver={"capacity": 100.0, "drawn": 40.0, "spread": 0.02, "commitment_fee": 0.005,
                              "maturity": "2029-01-01"}, ttm_interest_expense=2.7)
        res = rs.run(c, shocks=[100], horizon=1)
        self.assertAlmostEqual(res["companies"][0]["run_rate"]["interest_expense"], 2.7)   # 40*0.06 + 60*0.005
        self.assertAlmostEqual(scen(res, "+100bp")["years"][0]["interest_expense"], 3.1)

    def test_other_interest_constant(self):
        c = company(tranches=[floating()], other_interest_expense=1.5, ttm_interest_expense=8.5)
        res = rs.run(c, shocks=[100], horizon=1)
        self.assertAlmostEqual(res["companies"][0]["run_rate"]["interest_expense"], 8.5)
        self.assertAlmostEqual(scen(res, "+100bp")["years"][0]["delta_net_interest_vs_run_rate"], 1.0)


class HigherForLonger(unittest.TestCase):
    def fixed_maturing(self, **kw):
        t = {"name": "Notes", "type": "fixed", "principal": 100.0, "coupon": 0.05, "maturity": "2026-07-02"}
        t.update(kw)
        return t

    def test_fixed_refinances_at_market_yield_plus_shock(self):
        c = company(tranches=[self.fixed_maturing(market_yield=0.07)], ttm_interest_expense=5.0)
        res = rs.run(c, shocks=[100], horizon=1)
        self.assertAlmostEqual(scen(res, "+100bp")["years"][0]["interest_expense"], 5.0)   # parallel: rolls at coupon
        expected = 100 * (0.05 * 182 + 0.08 * 183) / 365
        self.assertAlmostEqual(scen(res, "HFL +100bp")["years"][0]["interest_expense"], round(expected, 4))
        expected0 = 100 * (0.05 * 182 + 0.07 * 183) / 365
        self.assertAlmostEqual(scen(res, "HFL +0bp")["years"][0]["interest_expense"], round(expected0, 4))

    def test_refi_rate_overrides_and_is_absolute(self):
        c = company(tranches=[self.fixed_maturing(market_yield=0.07, refi_rate=0.09)], ttm_interest_expense=5.0)
        y = scen(rs.run(c, shocks=[300], horizon=1), "HFL +300bp")["years"][0]
        self.assertAlmostEqual(y["interest_expense"], round(100 * (0.05 * 182 + 0.09 * 183) / 365, 4))

    def test_cli_refi_rate(self):
        c = company(tranches=[self.fixed_maturing()], ttm_interest_expense=5.0)
        y = scen(rs.run(c, shocks=[100], horizon=1, refi_rate=0.10), "HFL +100bp")["years"][0]
        self.assertAlmostEqual(y["interest_expense"], round(100 * (0.05 * 182 + 0.10 * 183) / 365, 4))

    def test_missing_refi_rate_warns_and_keeps_coupon(self):
        c = company(tranches=[self.fixed_maturing()], ttm_interest_expense=5.0)
        res = rs.run(c, shocks=[100], horizon=1)
        s = scen(res, "HFL +100bp")
        self.assertAlmostEqual(s["years"][0]["interest_expense"], 5.0)
        self.assertTrue(any("no refi_rate or market_yield" in w for w in s["warnings"]))

    def test_floating_refi_spread_and_hedge_dropped(self):
        cap = {"kind": "cap", "notional": 100.0, "strike": 0.0, "end": "2030-01-01"}
        c = company(tranches=[floating(maturity="2026-07-02", refi_spread=0.05, hedges=[cap])],
                    ttm_interest_expense=3.0)
        res = rs.run(c, shocks=[100], horizon=1)
        # before maturity capped at strike 0 -> 0.03 ; after maturity (HFL) unhedged 0.05 + 0.05
        exp = 100 * (0.03 * 182 + 0.10 * 183) / 365
        self.assertAlmostEqual(scen(res, "HFL +100bp")["years"][0]["interest_expense"], round(exp, 4))
        # parallel: rolls on current terms and the hedge keeps working
        self.assertAlmostEqual(scen(res, "+100bp")["years"][0]["interest_expense"], 3.0)

    def test_repay_at_maturity_from_cash(self):
        c = company(tranches=[self.fixed_maturing(at_maturity="repay")], cash=150.0, cash_rate=0.04,
                    ttm_interest_expense=5.0)
        y = scen(rs.run(c, shocks=[100], horizon=1), "base")["years"][0]
        self.assertAlmostEqual(y["interest_expense"], round(5.0 * 182 / 365, 4))
        self.assertAlmostEqual(y["interest_income"], round((150 * 0.04 * 182 + 50 * 0.04 * 183) / 365, 4))
        self.assertAlmostEqual(y["debt_end"], 0.0)
        self.assertAlmostEqual(y["cash_end"], 50.0)


class BalancesAndWall(unittest.TestCase):
    def test_scheduled_repayment_reduces_debt(self):
        t = floating(repayments=[{"date": "2026-07-02", "amount": 50.0}])
        c = company(tranches=[t], cash=100.0, cash_rate=0.0)
        y = scen(rs.run(c, shocks=[100], horizon=1), "base")["years"][0]
        self.assertAlmostEqual(y["interest_expense"], round((100 * 0.07 * 182 + 50 * 0.07 * 183) / 365, 4))
        self.assertAlmostEqual(y["debt_end"], 50.0)
        self.assertAlmostEqual(y["cash_end"], 50.0)
        c["repayment_funding"] = "external"
        y = scen(rs.run(c, shocks=[100], horizon=1), "base")["years"][0]
        self.assertAlmostEqual(y["cash_end"], 100.0)

    def test_maturity_wall_buckets(self):
        c = company(as_of="2026-09-30", tranches=[
            floating(name="A", maturity="2028-04-30", repayments=[{"date": "2026-12-31", "amount": 10.0}]),
            {"name": "B", "type": "fixed", "principal": 200.0, "coupon": 0.05, "maturity": "2034-01-15"}])
        r = rs.run(c, shocks=[100], horizon=2)["companies"][0]
        wall = {b["year"]: b["amount_due"] for b in r["maturity_by_year"]}
        self.assertEqual(wall["2026"], 10.0)
        self.assertEqual(wall["2028"], 90.0)
        self.assertEqual(wall["2032+"], 200.0)
        rows = {m["tranche"]: m for m in r["maturity_wall"]}
        self.assertTrue(rows["A"]["inside_horizon"])
        self.assertFalse(rows["B"]["inside_horizon"])

    def test_leap_year_normalisation(self):
        c = company(as_of="2027-03-01", tranches=[floating()])
        y = scen(rs.run(c, shocks=[100], horizon=1), "+100bp")["years"][0]
        self.assertAlmostEqual(y["interest_expense"], 8.0)      # 366-day year still gives principal * rate


class EdgeCases(unittest.TestCase):
    def test_net_cash_company_benefits(self):
        c = company(tranches=[], cash=100.0, cash_rate=0.04, ttm_interest_expense=0.0, reference_rate=None)
        res = rs.run(c, shocks=[100], horizon=1)
        r = res["companies"][0]
        self.assertTrue(r["debt_today"]["net_cash"])
        self.assertTrue(r["reconciliation"]["within_tolerance"])
        y = scen(res, "+100bp")["years"][0]
        self.assertAlmostEqual(y["delta_net_interest_vs_run_rate"], -1.0)
        self.assertAlmostEqual(y["fcf_after"], 21.0)
        self.assertIsNone(y["coverage_ebitda_to_interest"])

    def test_zero_and_negative_fcf(self):
        y = scen(rs.run(company(tranches=[floating()], ttm_fcf=0.0), shocks=[100], horizon=1), "+100bp")["years"][0]
        self.assertIsNone(y["fcf_change_pct"])
        y = scen(rs.run(company(tranches=[floating()], ttm_fcf=-10.0), shocks=[100], horizon=1), "+100bp")["years"][0]
        self.assertAlmostEqual(y["fcf_change_pct"], -0.1)
        self.assertIsNotNone(y["years_of_liquidity_if_fcf_negative"])

    def test_reconciliation_warning(self):
        res = rs.run(company(tranches=[floating()], ttm_interest_expense=5.0), shocks=[100], horizon=1)
        r = res["companies"][0]
        self.assertFalse(r["reconciliation"]["within_tolerance"])
        self.assertAlmostEqual(r["reconciliation"]["gap_pct"], 0.4)
        self.assertTrue(any("differs from reported TTM" in w for w in r["warnings"]))
        res = rs.run(company(tranches=[floating()], ttm_interest_expense=6.5), shocks=[100], horizon=1)
        self.assertTrue(res["companies"][0]["reconciliation"]["within_tolerance"])   # +7.7%

    def test_batch_summary(self):
        data = {"companies": [company(name="A", tranches=[floating()]),
                              company(name="B", tranches=[], cash=10.0, cash_rate=0.03, reference_rate=None,
                                      ttm_interest_expense=0.0)],
                "scenarios": {"shocks_bp": [100, 200], "horizon_years": 2}}
        res = rs.run(data)
        self.assertEqual(res["horizon_years"], 2)
        # per company: base, +100, +200, HFL +0, HFL +100, HFL +200
        self.assertEqual(len(res["summary"]), 12)
        self.assertEqual({s["company"] for s in res["summary"]}, {"A", "B"})
        res = rs.run(data, hfl=False)
        self.assertEqual(len(res["summary"]), 6)

    def test_deterministic(self):
        c = company(tranches=[floating()], cash=20.0, cash_rate=0.03)
        a = json.dumps(rs.run(c, shocks=[100, 200], horizon=3), sort_keys=True)
        b = json.dumps(rs.run(c, shocks=[100, 200], horizon=3), sort_keys=True)
        self.assertEqual(a, b)


class ReviewFixes(unittest.TestCase):
    def test_external_repayment_leaves_net_debt_unchanged(self):
        t = floating(repayments=[{"date": "2026-07-02", "amount": 50.0}])
        c = company(tranches=[t], repayment_funding="external")
        y = scen(rs.run(c, shocks=[100], horizon=1), "base")["years"][0]
        self.assertAlmostEqual(y["debt_end"], 50.0)
        # extra interest vs run-rate is negative (smaller balance) and is all that moves net debt
        self.assertAlmostEqual(y["net_debt_end"], round(100 + y["delta_net_interest_vs_run_rate"], 4), places=3)
        c["repayment_funding"] = "cash"
        c["cash"] = 60.0
        y2 = scen(rs.run(c, shocks=[100], horizon=1), "base")["years"][0]
        self.assertAlmostEqual(y2["net_debt_end"], round(40 + y2["delta_net_interest_vs_run_rate"], 4), places=3)

    def test_hfl_floating_absolute_refi_rate_still_floats(self):
        t = floating(spread=0.04, maturity="2026-07-02", refi_rate=0.09)
        res = rs.run(company(tranches=[t]), shocks=[300], horizon=1)
        exp = 100 * (0.11 * 182 + 0.12 * 183) / 365
        self.assertAlmostEqual(scen(res, "HFL +300bp")["years"][0]["interest_expense"], round(exp, 4))
        self.assertGreaterEqual(scen(res, "HFL +300bp")["years"][0]["interest_expense"],
                                scen(res, "+300bp")["years"][0]["interest_expense"])

    def test_hfl_fixed_absolute_rate_warns(self):
        t = {"name": "N", "type": "fixed", "principal": 100.0, "coupon": 0.05, "maturity": "2026-07-02",
             "refi_rate": 0.06}
        s = scen(rs.run(company(tranches=[t], ttm_interest_expense=5.0), shocks=[100], horizon=1), "HFL +100bp")
        self.assertTrue(any("shock is not added" in w for w in s["warnings"]))

    def test_refinanced_floating_drops_csa(self):
        t = floating(csa=0.0026, maturity="2026-07-02", refi_spread=0.03)
        y = scen(rs.run(company(tranches=[t]), shocks=[100], horizon=1), "HFL +0bp")["years"][0]
        self.assertAlmostEqual(y["interest_expense"], round(100 * (0.0726 * 182 + 0.07 * 183) / 365, 4))
        t["refi_csa"] = 0.0026
        y = scen(rs.run(company(tranches=[t]), shocks=[100], horizon=1), "HFL +0bp")["years"][0]
        self.assertAlmostEqual(y["interest_expense"], 7.26)

    def test_hfl_shock_measured_against_hfl_zero(self):
        t = floating(maturity="2026-07-02", refi_spread=0.05)
        res = rs.run(company(tranches=[t]), shocks=[100], horizon=1)
        h0 = scen(res, "HFL +0bp")["years"][0]
        h1 = scen(res, "HFL +100bp")["years"][0]
        self.assertAlmostEqual(h0["delta_net_interest_vs_base_same_year"], 0.0)
        self.assertGreater(h0["delta_net_interest_vs_parallel_base_same_year"], 0.0)
        self.assertAlmostEqual(h1["delta_net_interest_vs_base_same_year"], 1.0)

    def test_pay_fixed_swap_with_binding_floor(self):
        sw = {"kind": "pay_fixed_swap", "notional": 100.0, "fixed_rate": 0.035, "end": "2030-01-01"}
        t = floating(spread=0.04, floor=0.0075, hedges=[sw])
        y = scen(rs.run(company(tranches=[t]), shocks=[-500], horizon=1), "-500bp")["years"][0]
        self.assertAlmostEqual(y["interest_expense"], 9.25)

    def test_cash_reduced_by_earlier_extra_interest(self):
        c = company(tranches=[floating()], cash=50.0, cash_rate=0.04, cash_beta=0.0)
        ys = scen(rs.run(c, shocks=[100], horizon=2), "+100bp")["years"]
        self.assertAlmostEqual(ys[0]["interest_income"], 2.0)
        self.assertAlmostEqual(ys[1]["interest_income"], 1.96)

    def test_fcf_vs_ttm_interest_and_cash_coverage(self):
        c = company(tranches=[floating()], other_interest_expense=1.0, ttm_interest_expense=6.0,
                    ttm_interest_income=0.0, ttm_noncash_interest=1.0)
        y = scen(rs.run(c, shocks=[100], horizon=1), "+100bp")["years"][0]
        # cash net interest 8.0 vs TTM cash net 5.0 -> FCF 20 - 3
        self.assertAlmostEqual(y["fcf_after_vs_ttm_interest"], 17.0)
        self.assertAlmostEqual(y["fcf_after"], 19.0)
        self.assertAlmostEqual(y["coverage_ebitda_to_cash_interest"], 6.25)
        self.assertAlmostEqual(y["coverage_ebitda_to_interest"], round(50 / 9, 2))
        y = scen(rs.run(company(tranches=[floating()]), shocks=[100], horizon=1), "+100bp")["years"][0]
        self.assertIsNone(y["fcf_after_vs_ttm_interest"])

    def test_negative_ebitda_markdown(self):
        res = rs.run(company(tranches=[floating()], ttm_ebitda=-5.0), shocks=[100], horizon=1)
        y = scen(res, "+100bp")["years"][0]
        self.assertIsNone(y["coverage_ebitda_to_interest"])
        self.assertIsNone(y["net_debt_to_ebitda"])
        self.assertNotIn("n/ax", rs.to_markdown(res))

    def test_reconcile_false(self):
        r = rs.run(company(tranches=[floating()], ttm_interest_expense=1.0, reconcile=False),
                   shocks=[100], horizon=1)["companies"][0]
        self.assertIsNone(r["reconciliation"]["within_tolerance"])
        self.assertFalse(any("differs from reported TTM" in w for w in r["warnings"]))

    def test_bad_shapes_and_options_raise_input_error(self):
        for c, kw in [(company(revolver=100), {}),
                      (company(tranches=[{"name": "N", "type": "fixed", "principal": 1.0, "coupon": 0.05,
                                          "maturity": "2030-01-01", "hedges": [5]}]), {}),
                      (company(tranches=[floating()], cash_beta=0.5), {"cash_beta": -5}),
                      (company(tranches=[floating()]), {"tol": -1})]:
            with self.assertRaises(rs.InputError):
                rs.run(c, shocks=[100], horizon=1, **kw)


class Validation(unittest.TestCase):
    def bad(self, c, text, **kw):
        with self.assertRaises(rs.InputError) as cm:
            rs.run(c, **kw)
        self.assertIn(text, str(cm.exception))

    def test_percent_instead_of_decimal(self):
        self.bad(company(tranches=[floating(spread=3.75)]), "decimal rate")

    def test_matured_debt(self):
        self.bad(company(tranches=[floating(maturity="2025-12-31")]), "not after as_of")

    def test_floating_without_reference(self):
        self.bad(company(tranches=[floating()], reference_rate=None), "reference_rate")

    def test_horizon_range(self):
        self.bad(company(tranches=[floating()]), "horizon_years", horizon=4)

    def test_cap_on_fixed(self):
        t = {"name": "N", "type": "fixed", "principal": 1.0, "coupon": 0.05, "maturity": "2030-01-01",
             "hedges": [{"kind": "cap", "notional": 1.0, "strike": 0.03, "end": "2029-01-01"}]}
        self.bad(company(tranches=[t]), "only applies to a floating")

    def test_missing_field(self):
        c = company(tranches=[floating()])
        del c["ttm_ebitda"]
        self.bad(c, "ttm_ebitda")

    def test_repayments_exceed_principal(self):
        t = floating(repayments=[{"date": "2027-01-01", "amount": 150.0}])
        self.bad(company(tranches=[t]), "exceeds principal")

    def test_bad_shock_string(self):
        with self.assertRaises(rs.InputError):
            rs.parse_shocks("100,abc")


class Cli(unittest.TestCase):
    def test_cli_writes_json_and_markdown(self):
        with tempfile.TemporaryDirectory() as d:
            inp = os.path.join(d, "in.json")
            md = os.path.join(d, "out.md")
            with open(inp, "w", encoding="utf-8") as f:
                json.dump(company(tranches=[floating()], cash=10.0, cash_rate=0.04), f)
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = rs.main([inp, "--shocks-bp", "100,200", "--horizon-years", "2", "--out-md", md])
            self.assertEqual(code, 0)
            out = json.loads(buf.getvalue())
            self.assertEqual(out["shocks_bp"], [100, 200])
            with open(md, encoding="utf-8") as f:
                text = f.read()
            self.assertIn("## Summary (final horizon year)", text)
            self.assertIn("### Maturity wall", text)

    def test_cli_reports_input_error(self):
        with tempfile.TemporaryDirectory() as d:
            inp = os.path.join(d, "in.json")
            with open(inp, "w", encoding="utf-8") as f:
                json.dump(company(tranches=[floating(spread=5)]), f)
            err = io.StringIO()
            with redirect_stderr(err), redirect_stdout(io.StringIO()):
                code = rs.main([inp])
            self.assertEqual(code, 2)
            self.assertIn("decimal rate", err.getvalue())


if __name__ == "__main__":
    unittest.main()
