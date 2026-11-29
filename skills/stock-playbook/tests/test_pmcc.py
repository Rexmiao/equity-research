"""Unit tests for scripts/pmcc.py. Synthetic data only; no network."""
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
import pmcc  # noqa: E402

VD = "2026-01-02"


def synth_chain(**over):
    """Synthetic chain priced with flat 30% vol BS so the numbers are checkable by hand."""
    S, r, sig = 100.0, 0.04, 0.30
    vd = dt.date.fromisoformat(VD)
    rows = []
    for exp, strikes in (("2026-02-06", [100, 105, 110, 115, 120]), ("2027-01-15", [70, 75, 80, 85, 90])):
        T = (dt.date.fromisoformat(exp) - vd).days / 365.0
        for k in strikes:
            p = pmcc.bs(S, k, T, r, 0.0, sig, "call")["price"]
            rows.append({"expiry": exp, "strike": k, "type": "call", "bid": round(p - 0.05, 4),
                         "ask": round(p + 0.05, 4), "open_interest": 500, "volume": 10})
    ch = {"underlying": "SYN", "spot": S, "valuation_date": VD, "quote_time": VD + "T16:00:00-05:00",
          "source": "synthetic test chain", "rate": r, "div_yield": 0.0, "options": rows}
    ch.update(over)
    return ch


def write_tmp(obj, suffix=".json"):
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f)
    return path


def run_chain(ch, **kw):
    path = write_tmp(ch)
    try:
        loaded = pmcc.load_chain(path, {})
    finally:
        os.remove(path)
    rules = {"long_delta": [0.75, 0.95], "long_min_days": 180, "short_delta": [0.15, 0.40],
             "short_days": [20, 60], "max_spread_pct": 10.0, "min_oi": 100, "iv_source": "mid",
             "sort": "flat_return", "keep_unsafe": False}
    rules.update(kw.pop("rules", {}))
    return loaded, pmcc.run(loaded, rules, pmcc.DEFAULT_MOVES, **kw)


class TestBlackScholes(unittest.TestCase):
    # Textbook case S=K=100, T=1, r=5%, q=0, sigma=20%: d1=0.35, d2=0.15.
    def test_call_price_and_greeks(self):
        g = pmcc.bs(100, 100, 1.0, 0.05, 0.0, 0.20, "call")
        self.assertAlmostEqual(g["d1"], 0.35, places=12)
        self.assertAlmostEqual(g["d2"], 0.15, places=12)
        self.assertAlmostEqual(g["price"], 10.4506, places=4)
        self.assertAlmostEqual(g["delta"], 0.636831, places=6)
        self.assertAlmostEqual(g["gamma"], 0.018762, places=6)
        self.assertAlmostEqual(g["vega"], 0.375240, places=6)        # per 1 vol point
        self.assertAlmostEqual(g["theta"] * 365, -6.414028, places=5)  # per year
        self.assertAlmostEqual(g["n_d2"], 0.559618, places=6)

    def test_put_call_parity_with_yield(self):
        S, K, T, r, q, s = 120, 110, 0.7, 0.03, 0.02, 0.35
        c = pmcc.bs(S, K, T, r, q, s, "call")["price"]
        p = pmcc.bs(S, K, T, r, q, s, "put")["price"]
        self.assertAlmostEqual(c - p, S * math.exp(-q * T) - K * math.exp(-r * T), places=10)

    def test_expired_is_intrinsic(self):
        self.assertEqual(pmcc.bs(105, 100, 0, 0.05, 0, 0.3)["price"], 5.0)
        self.assertEqual(pmcc.bs(95, 100, 0, 0.05, 0, 0.3)["price"], 0.0)

    def test_implied_vol_round_trip(self):
        for s in (0.08, 0.3, 0.9, 2.0):
            p = pmcc.bs(100, 120, 0.5, 0.04, 0.01, s)["price"]
            self.assertAlmostEqual(pmcc.implied_vol(p, 100, 120, 0.5, 0.04, 0.01), s, places=6)

    def test_implied_vol_out_of_bounds(self):
        # below discounted intrinsic: no vol can produce it
        self.assertIsNone(pmcc.implied_vol(10.0, 130, 100, 0.5, 0.04, 0.0))
        self.assertIsNone(pmcc.implied_vol(0.0, 100, 100, 0.5, 0.04, 0.0))

    def test_pv_dividends(self):
        vd = dt.date(2026, 1, 1)
        divs = [{"ex_date": dt.date(2026, 7, 2), "amount": 1.0}]
        t = (dt.date(2026, 7, 2) - vd).days / 365.0
        self.assertAlmostEqual(pmcc.pv_dividends(divs, 0, 1, 0.05, vd), math.exp(-0.05 * t), places=12)
        self.assertEqual(pmcc.pv_dividends(divs, 0, 0.4, 0.05, vd), 0.0)


class TestPairs(unittest.TestCase):
    def test_screen_and_pair_economics(self):
        ch, res = run_chain(synth_chain(), top=50)
        self.assertGreater(len(res["candidates"]), 0)
        for c in res["candidates"]:
            lg, sh = c["long"], c["short"]
            self.assertAlmostEqual(c["net_debit_mid"], lg["mid"] - sh["mid"], places=4)
            self.assertAlmostEqual(c["net_debit_natural"], lg["ask"] - sh["bid"], places=4)
            self.assertAlmostEqual(c["net_debit_natural"] - c["net_debit_mid"], 0.10, places=4)  # half-spread each leg
            self.assertTrue(c["assignment_safe_mid"])
            self.assertGreater(sh["strike"] - lg["strike"], c["net_debit_mid"])
            self.assertAlmostEqual(c["max_loss_mid"], c["net_debit_mid"] * 100, places=1)
            # IV solved from mid of a flat-30% chain should be ~0.30
            self.assertAlmostEqual(lg["iv_used"], 0.30, delta=0.01)
            self.assertGreaterEqual(lg["delta_bs"], 0.75)
            self.assertTrue(0.15 <= sh["delta_bs"] <= 0.40)

    def test_breakeven_root_and_pl_table(self):
        ch, res = run_chain(synth_chain(), top=1)
        c = res["candidates"][0]
        legs = {e["key"]: e for e in (pmcc.enrich(o, ch, "mid") for o in ch["options"])}
        lg = legs[f"{c['long']['expiry']}:{c['long']['strike']:g}"]
        sh = legs[f"{c['short']['expiry']}:{c['short']['strike']:g}"]
        for be in c["breakevens_at_short_expiry_mid"]:
            tau = lg["T"] - sh["T"]
            v = pmcc.bs(be, lg["strike"], tau, ch["rate"], 0.0, lg["iv"])["price"] - max(be - sh["strike"], 0) - c["net_debit_mid"]
            self.assertAlmostEqual(v, 0.0, places=1)
        self.assertEqual(len(c["breakevens_at_short_expiry_mid"]), 1)
        # natural debit is higher, so its breakeven is higher
        self.assertGreater(c["breakevens_at_short_expiry_natural"][0], c["breakevens_at_short_expiry_mid"][0])
        row0 = [t for t in c["pl_table_at_short_expiry"] if t["move_pct"] == 0][0]
        self.assertEqual(row0["shares_pl"], 0.0)
        self.assertAlmostEqual(row0["pl_mid_entry"], c["pl_if_unchanged_at_short_expiry"], places=1)
        self.assertAlmostEqual(row0["pl_mid_entry"] - row0["pl_natural_entry"], 10.0, places=2)
        # loss never exceeds the debit anywhere in the table
        for t in c["pl_table_at_short_expiry"]:
            self.assertGreaterEqual(t["pl_mid_entry"], -c["max_loss_mid"] - 1e-6)
            self.assertAlmostEqual(t["shares_pl"], (t["price"] - 100) * 100, places=1)

    def test_position_greeks_are_long_minus_short(self):
        ch, res = run_chain(synth_chain(), top=1)
        c = res["candidates"][0]
        self.assertAlmostEqual(c["position_greeks_per_spread"]["delta"],
                               (c["long"]["delta_bs"] - c["short"]["delta_bs"]) * 100, delta=0.02)
        self.assertGreater(c["position_greeks_per_spread"]["theta"], 0)  # short leg decays faster
        self.assertAlmostEqual(c["model_probabilities"]["short_call_bs_delta"], c["short"]["delta_bs"], places=4)

    def test_unsafe_pair_dropped_or_flagged(self):
        # Narrow pair: long 90 / short 100 has width 10 < debit
        ch, res = run_chain(synth_chain(), pairs=[("2027-01-15:90", "2026-02-06:100")])
        c = res["candidates"][0]
        self.assertFalse(c["assignment_safe_mid"])
        self.assertTrue(any("ASSIGNMENT LOSS" in f for f in c["flags"]))
        # In screen mode with a delta band that admits the 90 strike, unsafe pairs are counted and dropped
        ch, res = run_chain(synth_chain(), top=100, rules={"long_delta": [0.5, 0.99], "short_delta": [0.01, 0.99]})
        self.assertGreater(res["counts"]["pairs_failing_assignment_check"], 0)
        self.assertTrue(all(c["assignment_safe_mid"] for c in res["candidates"]))
        ch, res2 = run_chain(synth_chain(), top=1000, keep_unsafe=True,
                             rules={"long_delta": [0.5, 0.99], "short_delta": [0.01, 0.99]})
        self.assertEqual(len(res2["candidates"]), res["candidates_total"] + res["counts"]["pairs_failing_assignment_check"])

    def test_dividend_early_assignment_flag(self):
        ch = synth_chain(dividends=[{"ex_date": "2026-01-20", "amount": 5.0}])
        _, res = run_chain(ch, pairs=[("2027-01-15:70", "2026-02-06:105")])
        c = res["candidates"][0]
        self.assertEqual(c["dividends"][0]["days_to_ex"], 18)
        self.assertTrue(c["dividends"][0]["early_assignment_risk"])
        self.assertTrue(any("EARLY ASSIGNMENT RISK" in f for f in c["flags"]))
        ch = synth_chain(dividends=[{"ex_date": "2026-01-20", "amount": 0.01}])
        _, res = run_chain(ch, pairs=[("2027-01-15:70", "2026-02-06:105")])
        self.assertFalse(res["candidates"][0]["dividends"][0]["early_assignment_risk"])

    def test_liquidity_filters(self):
        ch = synth_chain()
        for o in ch["options"]:
            if o["expiry"] == "2026-02-06":
                o["open_interest"] = 5
        _, res = run_chain(ch)
        self.assertEqual(res["counts"]["short_liquid"], 0)
        self.assertEqual(res["candidates"], [])
        self.assertTrue(any("OI 5" in r for x in res["rejected_for_liquidity"] for r in x["reasons"]))

    def test_crossed_quote_is_rejected_not_fatal(self):
        ch = synth_chain()
        # crossed quote on a row whose chain delta puts it inside the short band
        ch["options"][2]["bid"], ch["options"][2]["ask"], ch["options"][2]["delta"] = 3.0, 2.0, 0.30
        loaded, res = run_chain(ch, top=50)
        self.assertTrue(any("crossed" in r for x in res["rejected_for_liquidity"] for r in x["reasons"]))

    def test_earnings_flag(self):
        _, res = run_chain(synth_chain(earnings_dates=["2026-01-28"]), pairs=[("2027-01-15:80", "2026-02-06:110")])
        self.assertEqual(res["candidates"][0]["earnings_inside_short"], ["2026-01-28"])

    def test_shares_pl_includes_dividends(self):
        ch = synth_chain(dividends=[{"ex_date": "2026-01-20", "amount": 2.0}])
        _, res = run_chain(ch, pairs=[("2027-01-15:80", "2026-02-06:110")])
        c = res["candidates"][0]
        self.assertEqual(c["shares_comparison"]["dividends_received_by_shares_per_share"], 2.0)
        for t in c["pl_table_at_short_expiry"]:
            self.assertAlmostEqual(t["shares_pl"], (t["price"] - 100 + 2.0) * 100, places=1)

    def test_model_vs_mid_gap_rejected_in_screen_flagged_in_pair(self):
        ch = synth_chain()
        for o in ch["options"]:
            if o["expiry"] == "2027-01-15" and o["strike"] == 70:
                o["bid"], o["ask"], o["iv"], o["delta"] = 30.6, 31.0, 0.30, 0.80  # mid below discounted intrinsic
        _, res = run_chain(ch, top=50)
        self.assertTrue(any("not solvable from the mid" in r for x in res["rejected_for_liquidity"]
                            if "70" in x["contract"] for r in x["reasons"]))
        self.assertFalse(any(c["long"]["strike"] == 70 for c in res["candidates"]))
        _, res = run_chain(ch, pairs=[("2027-01-15:70", "2026-02-06:110")])
        c = res["candidates"][0]
        self.assertEqual(c["long"]["iv_used_source"], "chain")
        self.assertGreater(abs(c["model_minus_market_at_entry_per_spread"]), 100)
        self.assertTrue(any("model-vs-market gap" in f for f in c["flags"]))
        # a normal pair has no gap
        _, res = run_chain(synth_chain(), pairs=[("2027-01-15:80", "2026-02-06:110")])
        self.assertLess(abs(res["candidates"][0]["model_minus_market_at_entry_per_spread"]), 0.01)

    def test_iv_shift_scenarios(self):
        ch, res = run_chain(synth_chain(), pairs=[("2027-01-15:80", "2026-02-06:110")])
        c = res["candidates"][0]
        sc = {s["long_iv_shift_pts"]: s for s in c["iv_shift_scenarios_at_short_expiry"]}
        self.assertLess(sc[-10]["change_vs_base"], sc[-5]["change_vs_base"])
        self.assertLess(sc[-5]["change_vs_base"], 0)
        self.assertGreater(sc[10]["change_vs_base"], 0)
        self.assertGreater(sc[-10]["breakevens_mid"][0], c["breakevens_at_short_expiry_mid"][0])
        lt = c["long_leg_at_short_expiry_if_unchanged"]
        # rough linear check: -5 pt change ~= -5 x vega at the short expiry
        self.assertAlmostEqual(sc[-5]["change_vs_base"], -5 * lt["vega_per_pt_per_spread"], delta=0.15 * 5 * lt["vega_per_pt_per_spread"])

    def test_quote_quality_flags(self):
        ch = synth_chain(quote_time="2026-01-02T20:00:00+00:00")  # 15:00 ET
        for o in ch["options"]:
            o["quote_time_utc"] = "2026-01-02T19:55:00+00:00"
            if o["expiry"] == "2027-01-15" and o["strike"] == 80:
                o["quote_time_utc"], o["volume"] = "2026-01-02T12:30:00+00:00", 0  # 07:30 ET, no trades
        _, res = run_chain(ch, pairs=[("2027-01-15:80", "2026-02-06:110")])
        c = res["candidates"][0]
        fl = "; ".join(c["flags"])
        self.assertIn("older than the underlying quote", fl)
        self.assertIn("outside the 09:30-16:00", fl)
        self.assertIn("no volume", fl)
        self.assertIn("min apart", fl)
        self.assertEqual(c["long"]["quote_time_ny"], "2026-01-02 07:30 ET")
        _, res = run_chain(ch, pairs=[("2027-01-15:85", "2026-02-06:110")])
        self.assertFalse(any("quote" in f for f in res["candidates"][0]["flags"]))
        # screen mode: flagged by default, dropped with reject_stale
        _, r1 = run_chain(ch, top=100)
        _, r2 = run_chain(ch, top=100, rules={"reject_stale": True})
        self.assertGreater(r1["counts"]["liquid_legs_with_quote_issues"], 0)
        self.assertTrue(any(c["long"]["strike"] == 80 for c in r1["candidates"]))
        self.assertFalse(any(c["long"]["strike"] == 80 for c in r2["candidates"]))

    def test_ny_time_dst(self):
        u = dt.timezone.utc
        self.assertEqual(pmcc.ny_label(dt.datetime(2026, 7, 1, 17, 0, tzinfo=u)), "2026-07-01 13:00 ET")
        self.assertEqual(pmcc.ny_label(dt.datetime(2026, 11, 27, 18, 0, tzinfo=u)), "2026-11-27 13:00 ET")

    def test_flat_return_sort_keeps_zero_ahead_of_missing(self):
        mk = lambda x: {"return_if_unchanged_pct_of_debit": x}
        key = pmcc.SORT_KEYS["flat_return"]
        self.assertEqual([c["return_if_unchanged_pct_of_debit"] for c in sorted([mk(None), mk(0.0), mk(-5.0)], key=key)],
                         [0.0, -5.0, None])

    def test_rate_from_discount_yield(self):
        self.assertAlmostEqual(pmcc.rate_from_discount_yield(4.153, 91), 0.042331, places=5)


class TestValidation(unittest.TestCase):
    def load(self, ch):
        path = write_tmp(ch)
        try:
            return pmcc.load_chain(path, {})
        finally:
            os.remove(path)

    def test_missing_rate(self):
        ch = synth_chain()
        del ch["rate"]
        with self.assertRaisesRegex(pmcc.InputError, "rate"):
            self.load(ch)

    def test_percent_iv_rejected(self):
        ch = synth_chain()
        ch["options"][0]["iv"] = 45
        with self.assertRaisesRegex(pmcc.InputError, "percent"):
            self.load(ch)

    def test_expired_and_same_day_rows_skipped(self):
        ch = synth_chain()
        ch["options"][0]["expiry"] = "2025-12-31"
        ch["options"][1]["expiry"] = VD  # 0DTE
        loaded = self.load(ch)
        self.assertEqual(loaded["rows_skipped_expired"], 2)
        self.assertEqual(len(loaded["options"]), len(ch["options"]) - 2)
        _, res = run_chain(ch)
        self.assertEqual(res["counts"]["rows_skipped_expired"], 2)
        for o in ch["options"]:
            o["expiry"] = VD
        with self.assertRaisesRegex(pmcc.InputError, "no option rows"):
            self.load(ch)

    def test_duplicate_contract_rejected(self):
        ch = synth_chain()
        ch["options"] = ch["options"] + [dict(ch["options"][3])]
        with self.assertRaisesRegex(pmcc.InputError, "duplicate"):
            self.load(ch)

    def test_bad_numbers_are_input_errors(self):
        cases = [("rate", "abc"), ("div_yield", "x"), ("spot", "inf")]
        for k, v in cases:
            ch = synth_chain()
            ch[k] = v
            with self.assertRaises(pmcc.InputError, msg=k):
                self.load(ch)
        for k, v in (("delta", "abc"), ("delta", "nan"), ("delta", 5.0), ("bid", "inf")):
            ch = synth_chain()
            ch["options"][0][k] = v
            with self.assertRaises(pmcc.InputError, msg=f"{k}={v}"):
                self.load(ch)
        ch = synth_chain()
        ch["options"] = {"a": 1}
        with self.assertRaisesRegex(pmcc.InputError, "options"):
            self.load(ch)
        ch = synth_chain()
        ch["options"][0] = "row"
        with self.assertRaisesRegex(pmcc.InputError, "object"):
            self.load(ch)

    def test_missing_source_and_quote_time_warn(self):
        ch = synth_chain()
        del ch["source"], ch["quote_time"]
        w = self.load(ch)["warnings"]
        self.assertTrue(any("source" in x for x in w))
        self.assertTrue(any("quote_time" in x for x in w))
        self.assertEqual(self.load(synth_chain())["warnings"], [])

    def test_yield_and_dividends_conflict(self):
        with self.assertRaisesRegex(pmcc.InputError, "not both"):
            self.load(synth_chain(div_yield=0.01, dividends=[{"ex_date": "2026-03-01", "amount": 1}]))

    def test_bad_type_and_negative(self):
        ch = synth_chain()
        ch["options"][0]["type"] = "straddle"
        with self.assertRaisesRegex(pmcc.InputError, "type"):
            self.load(ch)
        ch = synth_chain()
        ch["options"][0]["bid"] = -1
        with self.assertRaisesRegex(pmcc.InputError, "bid"):
            self.load(ch)

    def test_bad_pair_key(self):
        with self.assertRaisesRegex(pmcc.InputError, "not in the chain"):
            run_chain(synth_chain(), pairs=[("2027-01-15:71", "2026-02-06:110")])


class TestCLI(unittest.TestCase):
    def test_cli_csv_and_markdown(self):
        ch = synth_chain()
        tmp = tempfile.mkdtemp()
        csvp = os.path.join(tmp, "chain.csv")
        cols = ["expiry", "strike", "type", "bid", "ask", "open_interest", "volume"]
        with open(csvp, "w", encoding="utf-8", newline="") as f:
            f.write(",".join(cols) + "\n")
            for o in ch["options"]:
                f.write(",".join(str(o[c]) for c in cols) + "\n")
        md = os.path.join(tmp, "out.md")
        cmd = [sys.executable, os.path.join(SCRIPTS, "pmcc.py"), "analyze", csvp, "--spot", "100",
               "--valuation-date", VD, "--rate", "0.04", "--long-delta", "0.75", "0.95",
               "--short-delta", "0.15", "0.40", "--out-md", md, "--top", "2"]
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(out.returncode, 0, out.stderr)
        res = json.loads(out.stdout)
        self.assertTrue(res["research_only"])
        self.assertEqual(len(res["result"]["candidates"]), 2)
        with open(md, encoding="utf-8") as f:
            self.assertIn("| Price at short expiry |", f.read())
        # deterministic
        out2 = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(out.stdout, out2.stdout)

    def test_cli_missing_spot_errors(self):
        tmp = tempfile.mkdtemp()
        p = os.path.join(tmp, "c.csv")
        with open(p, "w", encoding="utf-8") as f:
            f.write("expiry,strike,type,bid,ask\n2026-03-20,100,call,1,1.2\n")
        out = subprocess.run([sys.executable, os.path.join(SCRIPTS, "pmcc.py"), "analyze", p, "--rate", "0.04",
                              "--valuation-date", VD], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(out.returncode, 2)
        self.assertIn("spot", out.stderr)

    def test_cli_rejects_bad_top_moves_and_utf8_stderr(self):
        path = write_tmp(synth_chain())
        try:
            base = [sys.executable, os.path.join(SCRIPTS, "pmcc.py"), "analyze", path]
            for extra, word in ((["--top", "0"], "--top"), (["--top", "-1"], "--top"), (["--moves", "-150", "0"], "--moves"),
                                (["--rate", "0.04", "--rate-from-discount-yield", "4"], "not both")):
                out = subprocess.run(base + extra, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(out.returncode, 2, extra)
                self.assertIn(word, out.stderr)
            out = subprocess.run(base + ["--rate-from-discount-yield", "4.153", "--top", "1"],
                                 capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(out.returncode, 0, out.stderr)
            inp = json.loads(out.stdout)["inputs"]
            self.assertAlmostEqual(inp["rate"], 0.042331, places=5)
            self.assertIn("discount yield", inp["rate_derivation"])
        finally:
            os.remove(path)
        out = subprocess.run([sys.executable, os.path.join(SCRIPTS, "pmcc.py"), "analyze", "D:\\不存在\\x.json", "--rate", "0.04"],
                             capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(out.returncode, 2)
        self.assertIn("不存在", out.stderr)

    def test_from_moomoo_converter(self):
        raw = {"underlying_quote": [{"code": "US.SYN", "last_price": 100.0, "data_date": VD, "data_time": 1767387600000}],
               "snapshots": [{"code": "US.SYN270115C80000", "option_strike_price": 80, "bid_price": 25.0, "ask_price": 25.4,
                              "last_price": 25.2, "option_implied_volatility": 31.5, "option_open_interest": 300,
                              "volume": 12, "delta": 0.82, "update_time": 1767387600000}]}
        ch = pmcc.from_moomoo(raw)
        o = ch["options"][0]
        self.assertEqual((o["expiry"], o["type"], o["strike"]), ("2027-01-15", "call", 80))
        self.assertAlmostEqual(o["iv"], 0.315)
        self.assertEqual(ch["spot"], 100.0)
        self.assertEqual(ch["underlying"], "SYN")


if __name__ == "__main__":
    unittest.main()
