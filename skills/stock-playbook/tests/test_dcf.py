"""Unit tests for scripts/dcf.py. Synthetic data only; no network."""
import contextlib
import csv
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import dcf  # noqa: E402


def base_cfg(**kw):
    cfg = {"ticker": "TEST", "price": 10.0, "price_date": "2026-11-27",
           "base_revenue": 100.0, "growth": [0.10] * 5, "ebit_margin": 0.20, "tax_rate": 0.25,
           "da_pct": 0.05, "capex_pct": 0.05, "nwc_pct_incremental": 0.10, "wacc": 0.10,
           "terminal_growth": 0.02, "cash": 30.0, "debt": 10.0, "diluted_shares": 20.0, "mid_year": False}
    cfg.update(kw)
    return cfg


class TestCoreFormulas(unittest.TestCase):
    def test_fcf_table_hand_computed(self):
        res = dcf.run(base_cfg())["cases"][0]["base"]
        # FCF_t = 0.2 R (1 - 0.25) + 0.05R - 0.05R - 0.1 (R_t - R_t-1)
        expected_rev = [110.0, 121.0, 133.1, 146.41, 161.051]
        expected_fcf = [15.5, 17.05, 18.755, 20.6305, 22.69355]
        for row, r, f in zip(res["rows"], expected_rev, expected_fcf):
            self.assertAlmostEqual(row["revenue"], r, places=9)
            self.assertAlmostEqual(row["fcf"], f, places=9)
            self.assertAlmostEqual(row["discount_factor"], 1.1 ** -row["year"], places=12)
        # terminal year: R6 = 161.051 x 1.02; FCF6 = 0.15 R6 - 0.1 (R6 - R5)
        r6 = 161.051 * 1.02
        fcf6 = 0.15 * r6 - 0.1 * (r6 - 161.051)
        self.assertAlmostEqual(res["terminal"]["fcf_next_year"], fcf6, places=9)
        tv = fcf6 / 0.08
        self.assertAlmostEqual(res["terminal"]["tv"], tv, places=9)
        pv = sum(f / 1.1 ** (i + 1) for i, f in enumerate(expected_fcf))
        ev = pv + tv / 1.1 ** 5
        self.assertAlmostEqual(res["ev"], ev, places=9)
        self.assertAlmostEqual(res["equity_value"], ev + 30 - 10, places=9)
        self.assertAlmostEqual(res["value_per_share"], (ev + 20) / 20, places=9)
        self.assertAlmostEqual(res["value_to_price_minus_1"], (ev + 20) / 20 / 10 - 1, places=9)
        self.assertAlmostEqual(res["terminal"]["tv_share_of_ev"], tv / 1.1 ** 5 / ev, places=12)

    def test_constant_case_closed_form(self):
        cfg = base_cfg(growth=[0.0] * 5, nwc_pct_incremental=0.0)
        b = dcf.run(cfg)["cases"][0]["base"]
        annuity = sum(1.1 ** -t for t in range(1, 6))
        tv = 0.15 * 102 / 0.08
        self.assertAlmostEqual(b["ev"], 15 * annuity + tv * 1.1 ** -5, places=9)

    def test_mid_year_shifts_every_flow_half_a_year(self):
        cfg = base_cfg(growth=[0.0] * 5, nwc_pct_incremental=0.0)
        end = dcf.run(cfg)["cases"][0]["base"]["ev"]
        mid = dcf.run(dict(cfg, mid_year=True))["cases"][0]["base"]
        self.assertAlmostEqual(mid["ev"], end * 1.1 ** 0.5, places=9)
        self.assertEqual(mid["rows"][0]["discount_exponent"], 0.5)
        self.assertEqual(mid["terminal"]["discount_exponent"], 4.5)

    def test_ebitda_mode_matches_ebit_mode(self):
        a = dcf.run(base_cfg())["cases"][0]["base"]["value_per_share"]
        cfg = base_cfg(ebitda_margin=0.25)
        del cfg["ebit_margin"]
        b = dcf.run(cfg)["cases"][0]["base"]["value_per_share"]
        self.assertAlmostEqual(a, b, places=9)

    def test_no_tax_credit_on_losses(self):
        cfg = base_cfg(ebit_margin=[-0.1, 0.2, 0.2, 0.2, 0.2])
        row = dcf.run(cfg)["cases"][0]["base"]["rows"][0]
        self.assertEqual(row["tax"], 0.0)
        self.assertAlmostEqual(row["fcf"], -11.0 - 1.0, places=9)

    def test_other_claims_signed(self):
        cfg = base_cfg(other_claims=[{"name": "deposits", "value": -5}, {"name": "stake", "value": 2}])
        b = dcf.run(cfg)["cases"][0]["base"]
        self.assertAlmostEqual(b["equity_value"], b["ev"] + 30 - 10 - 5 + 2, places=9)


class TestDiscountRate(unittest.TestCase):
    def test_capm_with_given_weights(self):
        cfg = base_cfg(capm={"rf": 0.04, "beta": 1.5, "erp": 0.05, "cost_of_debt": 0.06, "weight_debt": 0.2})
        del cfg["wacc"]
        w = dcf.run(cfg)["cases"][0]["wacc_detail"]
        self.assertAlmostEqual(w["cost_of_equity"], 0.115, places=12)
        self.assertAlmostEqual(w["cost_of_debt_after_tax"], 0.045, places=12)
        self.assertAlmostEqual(w["wacc"], 0.8 * 0.115 + 0.2 * 0.045, places=12)

    def test_capm_weights_from_values(self):
        cfg = base_cfg(capm={"rf": 0.04, "beta": 1.0, "erp": 0.05, "cost_of_debt": 0.05,
                             "equity_value": 900, "debt_value": 100, "tax_rate": 0.0})
        del cfg["wacc"]
        w = dcf.run(cfg)["cases"][0]["wacc_detail"]
        self.assertAlmostEqual(w["weight_debt"], 0.1, places=12)
        self.assertAlmostEqual(w["wacc"], 0.9 * 0.09 + 0.1 * 0.05, places=12)

    def test_wacc_and_capm_both_rejected(self):
        cfg = base_cfg(capm={"rf": 0.04, "beta": 1, "erp": 0.05, "cost_of_debt": 0.05, "weight_debt": 0})
        with self.assertRaises(dcf.InputError):
            dcf.run(cfg)


class TestValidation(unittest.TestCase):
    def test_growth_at_or_above_wacc_rejected(self):
        with self.assertRaises(dcf.InputError):
            dcf.run(base_cfg(terminal_growth=0.10))

    def test_percent_instead_of_decimal_rejected(self):
        with self.assertRaises(dcf.InputError):
            dcf.run(base_cfg(wacc=9))

    def test_missing_and_mismatched_inputs(self):
        cfg = base_cfg()
        del cfg["tax_rate"]
        with self.assertRaises(dcf.InputError):
            dcf.run(cfg)
        with self.assertRaises(dcf.InputError):
            dcf.run(base_cfg(capex_pct=[0.05, 0.05]))
        cfg = base_cfg(ebitda_margin=0.3)
        with self.assertRaises(dcf.InputError):
            dcf.run(cfg)  # both margins given

    def test_cli_returns_2_on_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bad.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(base_cfg(terminal_growth=0.2), f)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(dcf.main(["value", "--input", p]), 2)

    def test_bad_optional_specs_exit_2(self):
        bad = [base_cfg(sensitivity={"wacc_step": "0.5%"}), base_cfg(margin_growth_grid={"margin_shifts": ["5"]}),
               base_cfg(sensitivity={"growth_values": [0.02, None]}), base_cfg(reverse={"low": "x"}),
               base_cfg(year_labels=5), base_cfg(year_labels="ABCDE"), base_cfg(sensitivity=[1]),
               base_cfg(cases=[{"name": "a", "overrides": [1]}]), []]
        with tempfile.TemporaryDirectory() as d:
            for i, cfg in enumerate(bad):
                p = os.path.join(d, f"bad{i}.json")
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(cfg, f)
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(dcf.main(["value", "--input", p]), 2, msg=str(cfg)[:80])
                self.assertNotIn("malformed", err.getvalue(), msg=err.getvalue())

    def test_utf8_bom_input_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bom.json")
            with open(p, "w", encoding="utf-8-sig") as f:
                json.dump(base_cfg(), f)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(dcf.main(["value", "--input", p]), 0)

    def test_mid_year_default_on(self):
        cfg = base_cfg()
        del cfg["mid_year"]
        self.assertTrue(dcf.run(cfg)["cases"][0]["mid_year"])

    def test_case_override_switches_margin_kind(self):
        res = dcf.run(base_cfg(cases=[{"name": "e", "overrides": {"ebitda_margin": 0.25}}]))
        self.assertEqual(res["cases"][1]["margin_kind"], "ebitda")
        self.assertAlmostEqual(res["cases"][1]["base"]["value_per_share"], res["cases"][0]["base"]["value_per_share"], places=9)

    def test_duplicate_case_names_rejected(self):
        with self.assertRaises(dcf.InputError):
            dcf.run(base_cfg(cases=[{"name": "x"}, {"name": "x", "overrides": {"ebit_margin": 0.1}}]))
        res = dcf.run(base_cfg(cases=[{"name": "x", "overrides": {"ebit_margin": 0.1}}, {"name": "base"}]))
        self.assertEqual([c["case"] for c in res["cases"]], ["x", "base"])

    def test_caveat_uses_horizon(self):
        self.assertIn("60-trading-day", dcf.caveat(60))
        self.assertIn("60 days", dcf.caveat(60))

    def test_markdown_na_multiple_has_no_x(self):
        md = dcf.to_markdown(dcf.run(base_cfg(ebit_margin=-0.2, da_pct=0.0)))
        self.assertIn("| n/a |", md)
        self.assertNotIn("n/ax", md)

    def test_log_checks_reference_closes(self):
        import argparse
        res = dcf.run(base_cfg())
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "spy.csv")
            with open(p, "w", newline="", encoding="utf-8") as f:
                f.write("date,close,adj_close\n2026-11-27,728.32,728.32\n")
            a = argparse.Namespace(spy_ref_price=600.0, spy_csv=p, stock_csv=None, horizon=20,
                                   log=os.path.join(d, "l.jsonl"), ref_source=None, model=None)
            with self.assertRaises(dcf.InputError):
                dcf.log_reading(res, a)
            self.assertFalse(os.path.exists(a.log))


class TestSensitivityAndReverse(unittest.TestCase):
    def test_wacc_growth_grid(self):
        c = dcf.run(base_cfg())["cases"][0]
        s = c["sensitivity_wacc_x_terminal_growth"]
        self.assertEqual(len(s["rows_wacc"]), 9)
        self.assertAlmostEqual(s["rows_wacc"][0], 0.08, places=9)
        self.assertAlmostEqual(s["rows_wacc"][-1], 0.12, places=9)
        i, j = s["rows_wacc"].index(0.1), s["cols_terminal_growth"].index(0.02)
        self.assertAlmostEqual(s["value_per_share"][i][j], c["base"]["value_per_share"], places=9)
        # value falls as WACC rises, rises with g
        col = [row[j] for row in s["value_per_share"]]
        self.assertTrue(all(b < a for a, b in zip(col, col[1:])))

    def test_grid_marks_g_not_below_wacc(self):
        s = dcf.run(base_cfg(wacc=0.05, sensitivity={"wacc_span": 0.02, "wacc_step": 0.01,
                                                     "growth_values": [0.03, 0.04]}))["cases"][0]["sensitivity_wacc_x_terminal_growth"]
        self.assertEqual(s["rows_wacc"], [0.03, 0.04, 0.05, 0.06, 0.07])
        self.assertIsNone(s["value_per_share"][0][1])   # wacc 3%, g 3%
        self.assertIsNotNone(s["value_per_share"][2][2])  # wacc 5%, g 4%

    def test_margin_growth_grid_center_equals_base(self):
        c = dcf.run(base_cfg(margin_growth_grid={}))["cases"][0]
        g = c["sensitivity_margin_x_growth"]
        self.assertAlmostEqual(g["value_per_share"][2][2], c["base"]["value_per_share"], places=9)
        self.assertGreater(g["value_per_share"][4][2], g["value_per_share"][0][2])

    def test_reverse_dcf_recovers_growth(self):
        cfg = base_cfg(growth=[0.07] * 5)
        target = dcf.run(cfg)["cases"][0]["base"]["value_per_share"]
        r = dcf.run(base_cfg(price=target))["cases"][0]["reverse_dcf"]
        self.assertEqual(r["status"], "solved")
        self.assertAlmostEqual(r["implied_constant_growth"], 0.07, places=6)
        self.assertTrue(r["monotone_in_bracket"])

    def test_reverse_dcf_no_solution(self):
        r = dcf.run(base_cfg(price=1e9))["cases"][0]["reverse_dcf"]
        self.assertTrue(r["status"].startswith("no solution"))

    def test_reverse_skipped_without_price(self):
        cfg = base_cfg()
        del cfg["price"]
        res = dcf.run(cfg)
        self.assertTrue(res["cases"][0]["reverse_dcf"]["status"].startswith("skipped"))
        self.assertIsNone(res["ledger_reading"]["reading"])

    def test_exit_multiple_cross_check(self):
        c = dcf.run(base_cfg(exit_ev_ebitda=8))["cases"][0]
        x, b = c["exit_multiple_cross_check"], c["base"]
        ebitda5 = 161.051 * 0.25
        self.assertAlmostEqual(x["tv"], 8 * ebitda5, places=9)
        self.assertAlmostEqual(x["ev"], b["sum_pv_fcf"] + 8 * ebitda5 / 1.1 ** 5, places=9)
        # implied g reproduces the exit PV(TV) through the script's own Gordon terminal value
        g = x["implied_perpetual_growth"]
        m = dcf.normalize(base_cfg(exit_ev_ebitda=8))
        self.assertAlmostEqual(dcf.project(m, g=g)["terminal"]["pv_tv"], x["pv_tv"], places=6)

    def test_exit_round_trip_end_and_mid_year(self):
        for mid in (False, True):
            c = dcf.run(base_cfg(mid_year=mid))["cases"][0]
            k = c["base"]["terminal"]["implied_exit_ev_ebitda"]
            c2 = dcf.run(base_cfg(mid_year=mid, exit_ev_ebitda=k))["cases"][0]
            x = c2["exit_multiple_cross_check"]
            self.assertAlmostEqual(x["value_per_share"], c["base"]["value_per_share"], places=9)
            self.assertAlmostEqual(x["implied_perpetual_growth"], 0.02, places=9)

    def test_exit_implied_growth_ebitda_mode(self):
        cfg = base_cfg(ebitda_margin=0.25, exit_ev_ebitda=9, mid_year=True)
        del cfg["ebit_margin"]
        x = dcf.run(cfg)["cases"][0]["exit_multiple_cross_check"]
        m = dcf.normalize(cfg)
        self.assertAlmostEqual(dcf.project(m, g=x["implied_perpetual_growth"])["terminal"]["pv_tv"], x["pv_tv"], places=6)

    def test_exit_tv_share_warning(self):
        c = dcf.run(base_cfg(exit_ev_ebitda=60))["cases"][0]
        self.assertGreater(c["exit_multiple_cross_check"]["tv_share_of_ev"], 0.75)
        self.assertTrue(any("exit-multiple" in w for w in c["warnings"]))

    def test_reverse_solved_at_endpoint_renders(self):
        target = dcf.run(base_cfg(growth=[-0.5] * 5))["cases"][0]["base"]["value_per_share"]
        res = dcf.run(base_cfg(price=target))
        r = res["cases"][0]["reverse_dcf"]
        self.assertEqual(r["status"], "solved")
        self.assertIn("assumed_path_cagr", r)
        self.assertIn("Reverse DCF", dcf.to_markdown(res))


class TestWarningsReadingCases(unittest.TestCase):
    def test_tv_share_warning(self):
        c = dcf.run(base_cfg(wacc=0.06, terminal_growth=0.04))["cases"][0]
        self.assertGreater(c["base"]["terminal"]["tv_share_of_ev"], 0.75)
        self.assertTrue(any("75%" in w for w in c["warnings"]))

    def test_reading_thresholds(self):
        self.assertEqual(dcf.reading_rule(0.15), "bullish")
        self.assertEqual(dcf.reading_rule(0.1499), "neutral")
        self.assertEqual(dcf.reading_rule(-0.1499), "neutral")
        self.assertEqual(dcf.reading_rule(-0.15), "bearish")

    def test_cases_override(self):
        res = dcf.run(base_cfg(cases=[{"name": "low margin", "overrides": {"ebit_margin": 0.10}}]))
        self.assertEqual([c["case"] for c in res["cases"]], ["base", "low margin"])
        self.assertLess(res["cases"][1]["base"]["value_per_share"], res["cases"][0]["base"]["value_per_share"])
        self.assertEqual(res["ledger_reading"]["base_case"], "base")

    def test_markdown_renders(self):
        md = dcf.to_markdown(dcf.run(base_cfg(exit_ev_ebitda=8, margin_growth_grid={})))
        self.assertIn("Value per share under these assumptions", md)
        self.assertIn("Reverse DCF", md)
        self.assertNotIn("fair value", md.lower())


class TestHelpers(unittest.TestCase):
    def _q(self, d, name, rows):
        p = os.path.join(d, name)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"quarters": [{"end": e, "val": v} for e, v in rows]}, f)
        return p

    def test_cycle_blocks_and_means(self):
        ends = ["2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31",
                "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31"]
        with tempfile.TemporaryDirectory() as d:
            r1 = self._q(d, "r1.json", [(e, 100.0) for e in ends[:5]])
            r2 = self._q(d, "r2.json", [(e, 300.0 if e > "2024-12-31" else 100.0) for e in ends[4:]])
            oi = self._q(d, "oi.json", [(e, 10.0) for e in ends[:4]] + [(e, 90.0) for e in ends[4:]])
            res = dcf.cycle([r1, r2], {"ebit": [oi]})
        self.assertEqual(len(res["blocks"]), 2)
        self.assertEqual(len(res["conflicts"]), 1)  # 2025-03-31: 100 vs 300
        s = res["summary"]["ebit"]
        self.assertAlmostEqual(s["equal_weighted_mean"], (0.10 + 0.30) / 2, places=12)
        self.assertAlmostEqual(s["revenue_weighted"], (40 + 360) / (400 + 1200), places=12)

    def test_cycle_stops_at_gap_and_skips_incomplete_item(self):
        ends = ["2023-03-31", "2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31"]
        with tempfile.TemporaryDirectory() as d:
            r = self._q(d, "r.json", [(e, 100.0) for e in ends])
            da = self._q(d, "da.json", [(e, 5.0) for e in ends[1:4]])
            res = dcf.cycle([r], {"d_and_a": [da]})
        self.assertEqual(res["consecutive_quarters"], 4)
        self.assertIsNone(res["blocks"][0]["d_and_a_pct"])
        self.assertEqual(res["summary"]["d_and_a"]["blocks_used"], 0)

    def test_beta_of_levered_series_is_two(self):
        with tempfile.TemporaryDirectory() as d:
            bench_rets = [0.01, -0.02, 0.03, 0.005, -0.01, 0.02, 0.0, -0.03, 0.015, 0.01, 0.02, -0.005, 0.01]
            ps, pb = [100.0], [100.0]
            for r in bench_rets:
                pb.append(pb[-1] * (1 + r))
                ps.append(ps[-1] * (1 + 2 * r))
            files = {}
            for name, series in (("s", ps), ("b", pb)):
                p = os.path.join(d, name + ".csv")
                with open(p, "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(["date", "close", "adj_close"])
                    for i, v in enumerate(series):
                        y, m = 2025 + (i // 12), i % 12 + 1
                        w.writerow([f"{y}-{m:02d}-15", v, v])
                files[name] = p
            res = dcf.beta(files["s"], files["b"], months=12)
        self.assertAlmostEqual(res["beta"], 2.0, places=9)
        self.assertAlmostEqual(res["correlation"], 1.0, places=9)
        self.assertAlmostEqual(res["beta_standard_error"], 0.0, places=6)

    def _px(self, d, name, months, vals):
        p = os.path.join(d, name + ".csv")
        with open(p, "w", newline="", encoding="utf-8-sig") as f:  # BOM, as PowerShell writes
            w = csv.writer(f)
            w.writerow(["date", "close", "adj_close"])
            for (y, m), v in zip(months, vals):
                w.writerow([f"{y}-{m:02d}-15", v, v])
        return p

    def test_beta_rejects_month_gap_and_flat_bench(self):
        months = [(2025 + i // 12, i % 12 + 1) for i in range(14)]
        with tempfile.TemporaryDirectory() as d:
            b = self._px(d, "b", months, [100 + (i % 3) for i in range(14)])
            s = self._px(d, "s", months[:5] + months[6:], [100 + (i % 4) for i in range(13)])
            with self.assertRaises(dcf.InputError):
                dcf.beta(s, b, months=12)
            flat = self._px(d, "f", months, [100.0] * 14)
            s2 = self._px(d, "s2", months, [100 + (i % 4) for i in range(14)])
            with self.assertRaises(dcf.InputError):
                dcf.beta(s2, flat, months=12)
            self.assertIsNotNone(dcf.beta(s2, b, months=12)["beta_standard_error"])

    def test_cycle_reports_missing_blocks_and_value_cycle_case(self):
        ends = ["2023-03-31", "2023-06-30", "2023-09-30", "2023-12-31",
                "2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31"]
        with tempfile.TemporaryDirectory() as d:
            r = self._q(d, "r.json", [(e, 100.0) for e in ends])
            oi = self._q(d, "oi.json", [(e, 10.0) for e in ends])
            da = self._q(d, "da.json", [(e, 5.0) for e in ends[4:]])
            res = dcf.cycle([r], {"ebit": [oi], "d_and_a": [da]})
            self.assertEqual(res["summary"]["d_and_a"]["missing_blocks"], ["2023-12-31"])
            self.assertEqual(res["summary"]["d_and_a"]["blocks_used_ends"], ["2024-12-31"])
            self.assertTrue(any("different blocks" in w for w in res["warnings"]))
            cp = os.path.join(d, "cyc.json")
            with open(cp, "w", encoding="utf-8") as f:
                json.dump(res, f)
            cc = dcf.cycle_case(cp, ("ebit", "d_and_a"))
            self.assertAlmostEqual(cc["overrides"]["ebit_margin"], 0.10, places=12)
            self.assertAlmostEqual(cc["overrides"]["da_pct"], 0.05, places=12)
            out = dcf.run(base_cfg(cases=[cc]))
            self.assertEqual(len(out["cases"]), 2)
            self.assertIn("case_source", out["cases"][1])
            self.assertIn("Case built from cyc.json", dcf.to_markdown(out))


if __name__ == "__main__":
    unittest.main()
