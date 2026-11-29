"""Unit tests for scripts/factor_rank.py. Synthetic data only; no network."""
import contextlib
import io
import json
import math
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import factor_rank as fr  # noqa: E402

S = math.sqrt(5.25)  # sample std of E/P [0.10, 0.05, -0.05] in units of 1/30


def row(t, eps=None, growth=None, rsi=None, price=100.0, date="2026-11-27", **kw):
    r = {"ticker": t, "price": price, "price_date": date, "eps_ttm": eps, "growth": growth, "rsi": rsi}
    r.update(kw)
    return r


def three():
    return [row("A", 10, 0.30, 30), row("B", 5, 0.20, 50), row("C", -5, 0.10, 70)]


def rank(rows, weights=None, **kw):
    names = fr.load_rows({"rows": rows}, HERE, kw.pop("growth_metric", "revenue"))
    w = weights or {"value": 1.0, "growth": 1.0, "rsi": 1.0}
    res = fr.run(names, w, kw.pop("winsor", "none"), kw.pop("sector_neutral", False), kw.pop("rsi_mode", "reversion"))
    return names, res


def write_csv(path, closes, start_day=1):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("date,open,high,low,close,adj_close,volume\n")
        for i, c in enumerate(closes):
            d = f"2026-01-{start_day + i:02d}" if start_day + i <= 31 else f"2026-02-{start_day + i - 31:02d}"
            f.write(f"{d},{c},{c},{c},{c},{c},100\n")


class TestHelpers(unittest.TestCase):
    def test_wilder_rsi_hand_value(self):
        closes = [10.0]
        for i in range(14):
            closes.append(closes[-1] + (1 if i % 2 == 0 else -1))
        self.assertAlmostEqual(fr.wilder_rsi(closes), 50.0, places=9)
        closes.append(closes[-1] + 2)  # ag = 8.5/14, al = 6.5/14 -> RSI = 100*8.5/15
        self.assertAlmostEqual(fr.wilder_rsi(closes), 100 * 8.5 / 15, places=9)

    def test_rsi_all_gains_and_too_short(self):
        self.assertEqual(fr.wilder_rsi([float(i) for i in range(20)]), 100.0)
        with self.assertRaises(fr.InputError):
            fr.wilder_rsi([1.0] * 14)

    def test_rsi_flat_series_is_undefined(self):
        self.assertIsNone(fr.wilder_rsi([10.0] * 30))

    def test_num_rejects_non_finite_and_strings(self):
        for bad in (float("nan"), float("inf"), "12", "n/a", True, None):
            with self.assertRaises(fr.InputError, msg=repr(bad)):
                fr.num(bad, "x", "T")
        with self.assertRaises(fr.InputError):
            fr.total([1.0, float("nan")], "x", "T")
        with self.assertRaises(fr.InputError):
            fr.num(0, "x", "T", positive=True)

    def test_zscores(self):
        self.assertEqual(fr.zscores([1.0, 2.0, 3.0]), [-1.0, 0.0, 1.0])
        self.assertEqual(fr.zscores([4.0, 4.0, 4.0]), [0.0, 0.0, 0.0])

    def test_mad_bounds(self):
        lo, hi = fr.winsor_bounds([1, 2, 3, 4, 100], "mad")
        self.assertAlmostEqual(lo, 3 - 3 * 1.4826, places=9)
        self.assertAlmostEqual(hi, 3 + 3 * 1.4826, places=9)
        self.assertIsNone(fr.winsor_bounds([5, 5, 5, 9], "mad"))  # MAD = 0 -> no clipping

    def test_pct_bounds(self):
        lo, hi = fr.winsor_bounds([1, 2, 3, 4, 5], "pct")
        self.assertAlmostEqual(lo, 1.2, places=9)
        self.assertAlmostEqual(hi, 4.8, places=9)

    def test_total_sums_signed_parts(self):
        self.assertAlmostEqual(fr.total([529.8, -302.1, 1962.1], "x", "T"), 2189.8, places=9)
        with self.assertRaises(fr.InputError):
            fr.total("12", "x", "T")

    def test_buckets(self):
        b = fr.buckets({t: i + 1 for i, t in enumerate("ABCDEFG")})
        self.assertEqual([b[t] for t in "ABCDEFG"], ["bullish"] * 2 + ["neutral"] * 3 + ["bearish"] * 2)
        b = fr.buckets({t: i + 1 for i, t in enumerate("ABCDE")})
        self.assertEqual([b[t] for t in "ABCDE"], ["bullish", "neutral", "neutral", "neutral", "bearish"])

    def test_parse_weights(self):
        self.assertEqual(fr.parse_weights("value=2,rsi=0"), {"value": 2.0, "growth": 1.0, "rsi": 0.0})
        for bad in ("pe=1", "value=-1", "value=0,growth=0,rsi=0", "value", "value=inf", "value=nan", "value=x"):
            with self.assertRaises(fr.InputError):
                fr.parse_weights(bad)


class TestRanking(unittest.TestCase):
    def test_three_name_composite_reversion(self):
        names, res = rank(three())
        z = {n["ticker"]: n["z"] for n in names}
        self.assertAlmostEqual(z["A"]["value"], 2 / S, places=9)
        self.assertAlmostEqual(z["C"]["value"], -2.5 / S, places=9)
        self.assertAlmostEqual(z["A"]["growth"], 1.0, places=9)
        self.assertAlmostEqual(z["A"]["rsi"], 1.0, places=9)  # low RSI scores well in reversion mode
        c = {t: v[0] for t, v in res["composite"].items()}
        self.assertAlmostEqual(c["A"], (2 / S + 2) / 3, places=9)
        self.assertAlmostEqual(c["B"], (0.5 / S) / 3, places=9)
        self.assertAlmostEqual(c["C"], (-2.5 / S - 2) / 3, places=9)
        self.assertEqual(res["ranks"], {"A": 1, "B": 2, "C": 3})
        contrib = res["composite"]["A"][1]
        self.assertAlmostEqual(sum(contrib.values()), c["A"], places=12)

    def test_momentum_flips_rsi(self):
        names, res = rank(three(), rsi_mode="momentum")
        c = {t: v[0] for t, v in res["composite"].items()}
        self.assertAlmostEqual(c["A"], (2 / S + 1 - 1) / 3, places=9)
        self.assertAlmostEqual(c["C"], (-2.5 / S - 1 + 1) / 3, places=9)

    def test_negative_eps_flag_and_ep_sorting(self):
        names, _ = rank(three())
        c = next(n for n in names if n["ticker"] == "C")
        self.assertIsNone(c["pe"])
        self.assertAlmostEqual(c["raw"]["value"], -0.05)
        self.assertTrue(any("negative" in f for f in c["flags"]))
        a = next(n for n in names if n["ticker"] == "A")
        self.assertAlmostEqual(a["pe"], 10.0)

    def test_missing_factor_renormalises(self):
        rows = three() + [row("D", 8, None, 40)]
        names, res = rank(rows)
        d = next(n for n in names if n["ticker"] == "D")
        self.assertNotIn("growth", d["z"])
        comp, contrib = res["composite"]["D"]
        self.assertAlmostEqual(comp, (d["z"]["value"] + d["z"]["rsi"]) / 2, places=12)
        self.assertEqual(set(contrib), {"value", "rsi"})
        self.assertTrue(any("renormalised" in f for f in d["flags"]))

    def test_factor_dropped_when_fewer_than_three(self):
        rows = [row("A", 10, 0.3, None), row("B", 5, 0.2, None), row("C", 1, 0.1, 55)]
        names, res = rank(rows)
        self.assertIn("dropped", res["factor_notes"]["rsi"])
        self.assertTrue(all("rsi" not in n["z"] for n in names))

    def test_weights_and_sensitivity(self):
        names, res = rank(three(), weights={"value": 2.0, "growth": 1.0, "rsi": 1.0})
        self.assertAlmostEqual(res["composite"]["A"][0], (2 * 2 / S + 1 + 1) / 4, places=9)
        self.assertEqual(len(res["sensitivity"]), 3)
        self.assertTrue(all(s["max_abs_move"] == 0 for s in res["sensitivity"]))

    def test_sensitivity_detects_rank_change(self):
        # X: cheap but expensive-looking on RSI; Y: opposite. Doubling a weight should swap them.
        rows = [row("X", 10, 0.10, 80), row("Y", 4, 0.10, 20), row("Z", 6, 0.10, 50)]
        names, res = rank(rows, weights={"value": 1.0, "growth": 0.0, "rsi": 1.0})
        sc = {s["scenario"]: s for s in res["sensitivity"]}
        self.assertNotIn("growth weight x2", sc)  # zero weight: no scenario
        self.assertEqual(sc["value weight x2"]["ranks"]["X"], 1)
        self.assertEqual(sc["rsi weight x2"]["ranks"]["Y"], 1)
        m = sc["value weight x2"]["moves"]
        self.assertEqual(m["X"], res["ranks"]["X"] - 1)

    def test_tie_broken_alphabetically(self):
        rows = [row("B", 5, 0.2, 50), row("A", 5, 0.2, 50), row("C", 1, 0.1, 60)]
        _, res = rank(rows)
        self.assertEqual(res["ranks"]["A"], 1)
        self.assertEqual(res["ties"], [["A", "B"]])

    def test_mad_winsorising_in_pipeline(self):
        rows = [row(t, 5, g, 50 + i) for i, (t, g) in enumerate(zip("ABCDE", [0.1, 0.2, 0.3, 0.4, 10.0]))]
        names, res = rank(rows, winsor="mad")
        e = next(n for n in names if n["ticker"] == "E")
        self.assertAlmostEqual(e["wins"]["growth"], 0.3 + 3 * 1.4826 * 0.1, places=9)
        self.assertEqual(res["factor_notes"]["growth"]["clipped"], 1)
        self.assertTrue(any("winsorised" in f for f in e["flags"]))

    def test_sector_neutral(self):
        rows = [row("A", 10, 0.3, 30, sector="S1"), row("B", 5, 0.2, 50, sector="S1"),
                row("C", 1, 0.1, 70, sector="S1"), row("D", 20, 0.9, 10, sector="S2")]
        names, _ = rank(rows, sector_neutral=True)
        a = next(n for n in names if n["ticker"] == "A")
        self.assertAlmostEqual(a["z"]["growth"], 1.0, places=9)  # z within S1 only
        d = next(n for n in names if n["ticker"] == "D")
        self.assertTrue(any("cross-sectional z used" in f for f in d["flags"]))
        _, res = rank(rows, sector_neutral=True)
        self.assertEqual(res["factor_notes"]["growth"]["sector_neutral"], {"within_sector": 3, "cross_sectional": 1})

    def test_sector_neutral_mixed_scale_warning(self):
        rows = [row("A", 10, 0.3, 30, sector="S1"), row("B", 5, 0.2, 50, sector="S1"),
                row("C", 1, 0.1, 70, sector="S1"), row("D", 20, 0.9, 10, sector="S2")]
        code, out, err, _ = TestCli._run(self, {"rows": rows}, "--sector-neutral")
        self.assertEqual(code, 0, err)
        w = json.loads(out)["warnings"]
        self.assertTrue(any("applied to 3 of 4 names" in x for x in w), w)


class TestInputs(unittest.TestCase):
    def test_eps_from_net_income_and_split(self):
        r = row("A", None, 0.1, 50, net_income_ttm=[1, 2, 3, 4], diluted_shares=1, split_factor=2)
        names = fr.load_rows({"rows": [r]}, HERE, "revenue")
        self.assertAlmostEqual(names[0]["eps_ttm"], 5.0)
        self.assertTrue(any("split factor" in f for f in names[0]["flags"]))

    def test_revenue_growth_from_parts(self):
        r = row("A", 1, None, 50, revenue_ttm=[529.8, -302.1, 1962.1], revenue_ttm_prior=[91.5, -56.3, 302.1])
        names = fr.load_rows({"rows": [r]}, HERE, "revenue")
        self.assertAlmostEqual(names[0]["raw"]["growth"], 2189.8 / 337.3 - 1, places=12)

    def test_split_factor_applies_to_every_per_share_figure(self):
        # 8:1 split after the filings: current EPS and the as-filed prior EPS are both divided by 8.
        r = row("A", None, None, 50, net_income_ttm=800, diluted_shares=100, split_factor=8, eps_ttm_prior=4)
        n = fr.load_rows({"rows": [r]}, HERE, "eps")[0]
        self.assertAlmostEqual(n["eps_ttm"], 1.0)
        self.assertAlmostEqual(n["raw"]["growth"], 1.0)  # 1.0 vs 0.5 post-split = +100%
        r = row("A", 8, 0.1, 50, split_factor=8)  # eps_ttm as filed is converted too
        n = fr.load_rows({"rows": [r]}, HERE, "revenue")[0]
        self.assertAlmostEqual(n["eps_ttm"], 1.0)
        self.assertTrue(any("split factor 8" in f for f in n["flags"]))

    def test_split_factor_zero_rejected(self):
        r = row("A", None, 0.1, 50, net_income_ttm=800, diluted_shares=100, split_factor=0)
        with self.assertRaises(fr.InputError):
            fr.load_rows({"rows": [r]}, HERE, "revenue")

    def test_prior_eps_from_net_income_and_shares(self):
        r = row("A", None, None, 50, net_income_ttm=[100, 100], diluted_shares=100, split_factor=2,
                net_income_ttm_prior=[50, 50], diluted_shares_prior=100)
        n = fr.load_rows({"rows": [r]}, HERE, "eps")[0]
        self.assertAlmostEqual(n["eps_ttm"], 1.0)
        self.assertAlmostEqual(n["raw"]["growth"], 1.0)
        self.assertIn("net_income_ttm_prior", n["growth_how"])
        r = row("A", None, None, 50, net_income_ttm=100, diluted_shares=100, net_income_ttm_prior=50)
        with self.assertRaises(fr.InputError):  # half a pair
            fr.load_rows({"rows": [r]}, HERE, "eps")

    def test_non_finite_and_string_inputs_rejected(self):
        cases = [row("A", float("nan"), 0.1, 50), row("A", 1, float("inf"), 50), row("A", 1, 0.1, float("nan")),
                 row("A", 1, 0.1, 50, price="n/a"), row("A", "abc", 0.1, 50), row("A", 1, 0.1, 50, price=float("nan"))]
        for r in cases:
            with self.assertRaises(fr.InputError, msg=repr(r)):
                fr.load_rows({"rows": [r]}, HERE, "revenue")

    def test_bad_csv_close_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            for bad in ("nan", "null", "-1"):
                write_csv(os.path.join(d, "A.csv"), [10.0] * 15 + [bad])
                r = {"ticker": "A", "price_date": "2026-01-16", "csv": "A.csv", "eps_ttm": 1.0, "growth": 0.1}
                with self.assertRaises(fr.InputError, msg=bad):
                    fr.load_rows({"rows": [r]}, d, "revenue")

    def test_flat_csv_rsi_is_missing(self):
        with tempfile.TemporaryDirectory() as d:
            write_csv(os.path.join(d, "A.csv"), [10.0] * 20)
            r = {"ticker": "A", "price_date": "2026-01-20", "csv": "A.csv", "eps_ttm": 1.0, "growth": 0.1}
            n = fr.load_rows({"rows": [r]}, d, "revenue")[0]
            self.assertIsNone(n["raw"]["rsi"])
            self.assertTrue(any("RSI undefined" in f for f in n["flags"]))

    def test_mixed_price_dates(self):
        rows = [row("A", 1, 0.1, 50), row("B", 2, 0.2, 40, date="2026-11-26")]
        with self.assertRaises(fr.InputError):
            fr.load_rows({"rows": rows}, HERE, "revenue")
        self.assertEqual(len(fr.load_rows({"rows": rows}, HERE, "revenue", allow_mixed_dates=True)), 2)

    def test_eps_growth_needs_positive_base(self):
        rows = [row("A", 2, None, 50, eps_ttm_prior=1), row("B", 2, None, 50, eps_ttm_prior=-1)]
        names = fr.load_rows({"rows": rows}, HERE, "eps")
        self.assertAlmostEqual(names[0]["raw"]["growth"], 1.0)
        self.assertIsNone(names[1]["raw"]["growth"])
        self.assertTrue(any("not meaningful" in f for f in names[1]["flags"]))

    def test_errors(self):
        cases = [
            {"rows": []},
            {"rows": [row("A", 1, 0.1, 50), row("A", 1, 0.1, 50)]},
            {"as_of": "2026-11-27", "rows": [row("A", 1, 0.1, 50, date="2026-11-26")]},
            {"rows": [row("A", 1, 0.1, 50, date="27/11/2026")]},
            {"rows": [row("A", 1, 0.1, 150)]},
            {"rows": [{"ticker": "A", "price_date": "2026-11-27", "eps_ttm": 1}]},
        ]
        for spec in cases:
            with self.assertRaises(fr.InputError, msg=json.dumps(spec)):
                fr.load_rows(spec, HERE, "revenue")

    def test_csv_price_and_rsi(self):
        closes = [10.0]
        for i in range(14):
            closes.append(closes[-1] + (1 if i % 2 == 0 else -1))
        closes.append(closes[-1] + 2)
        with tempfile.TemporaryDirectory() as d:
            write_csv(os.path.join(d, "A.csv"), closes)
            r = {"ticker": "A", "price_date": "2026-01-16", "csv": "A.csv", "eps_ttm": 1.0, "growth": 0.1}
            names = fr.load_rows({"rows": [r]}, d, "revenue")
            self.assertAlmostEqual(names[0]["price"], closes[-1])
            self.assertAlmostEqual(names[0]["raw"]["rsi"], 100 * 8.5 / 15, places=9)
            self.assertTrue(any("not fully converged" in f for f in names[0]["flags"]))
            r["price_date"] = "2026-01-20"  # no row on that date
            with self.assertRaises(fr.InputError):
                fr.load_rows({"rows": [r]}, d, "revenue")


class TestCli(unittest.TestCase):
    def _run(self, spec, *args):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "in.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(spec, f)
            out, err = io.StringIO(), io.StringIO()
            md = os.path.join(d, "out.md")
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = fr.main(["--input", p, "--out-md", md, "--winsor", "none", *args])
            text = ""
            if os.path.exists(md):
                with open(md, encoding="utf-8") as f:
                    text = f.read()
            return code, out.getvalue(), err.getvalue(), text

    def test_cli_json_and_markdown(self):
        code, out, _, md = self._run({"rows": three()})
        self.assertEqual(code, 0)
        res = json.loads(out)
        self.assertEqual([r["ticker"] for r in res["table"]], ["A", "B", "C"])
        self.assertEqual(res["settings"]["rsi_mode"], "reversion")
        self.assertTrue(any("Horizon mismatch" in w for w in res["warnings"]))
        self.assertIn("| 1 | A |", md)
        self.assertIn("Weight sensitivity", md)

    def test_log_requires_six_names(self):
        code, out, err, _ = self._run({"rows": three()}, "--log", "--closes-verified", "--ledger", "x.jsonl",
                                      "--spy-price", "700")
        self.assertEqual(code, 2)
        self.assertIn("at least 6", err)

    def test_log_requires_verification(self):
        rows = [row(t, 1 + i, 0.1 * i, 40 + i) for i, t in enumerate("ABCDEF")]
        code, _, err, _ = self._run({"rows": rows}, "--log", "--ledger", "x.jsonl", "--spy-price", "700")
        self.assertEqual(code, 2)
        self.assertIn("closes-verified", err)

    def test_log_writes_ledger(self):
        rows = [row(t, 1 + i, 0.1 * i, 40 + i) for i, t in enumerate("ABCDEF")]
        with tempfile.TemporaryDirectory() as d:
            led = os.path.join(d, "ledger.jsonl")
            code, out, err, _ = self._run({"rows": rows}, "--log", "--closes-verified", "--ledger", led,
                                          "--spy-price", "700")
            self.assertEqual(code, 0, err)
            with open(led, encoding="utf-8") as f:
                lines = [json.loads(x) for x in f]
            self.assertEqual(len(lines), 6)
            readings = sorted(x["summary"]["reading"] for x in lines)
            self.assertEqual(readings, ["bearish"] * 2 + ["bullish"] * 2 + ["neutral"] * 2)
            self.assertEqual({x["module"] for x in lines}, {"factor-rank"})
            self.assertEqual(lines[0]["horizon_days"], 20)

    def test_out_json_is_utf8_without_bom(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "in.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"rows": three()}, f)
            oj = os.path.join(d, "out.json")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = fr.main(["--input", p, "--out-json", oj])
            self.assertEqual(code, 0)
            with open(oj, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            self.assertEqual(json.loads(raw.decode("utf-8")), json.loads(out.getvalue()))

    def test_nan_input_fails_and_logs_nothing(self):
        rows = [row(t, 1 + i, 0.1 * i, 40 + i) for i, t in enumerate("ABCDEF")]
        rows[0]["eps_ttm"] = float("nan")  # json.dump writes the bare token NaN, which json.load accepts
        with tempfile.TemporaryDirectory() as d:
            led = os.path.join(d, "ledger.jsonl")
            code, out, err, _ = self._run({"rows": rows}, "--log", "--closes-verified", "--ledger", led,
                                          "--spy-price", "700")
            self.assertEqual(code, 2)
            self.assertIn("finite", err)
            self.assertEqual(out, "")
            self.assertFalse(os.path.exists(led))

    def test_log_failure_rolls_back(self):
        rows = [row(t, 1 + i, 0.1 * i, 40 + i) for i, t in enumerate("ABCDEF")]
        real_run = fr.subprocess.run
        calls = {"n": 0}

        def flaky(cmd, **kw):
            calls["n"] += 1
            if calls["n"] == 3:
                return fr.subprocess.CompletedProcess(cmd, 1, "", "simulated failure")
            return real_run(cmd, **kw)

        with tempfile.TemporaryDirectory() as d:
            led = os.path.join(d, "ledger.jsonl")
            with open(led, "w", encoding="utf-8") as f:
                f.write('{"existing": 1}\n')
            fr.subprocess.run = flaky
            try:
                code, _, err, _ = self._run({"rows": rows}, "--log", "--closes-verified", "--ledger", led,
                                            "--spy-price", "700")
            finally:
                fr.subprocess.run = real_run
            self.assertEqual(code, 2)
            self.assertIn("simulated failure", err)
            with open(led, encoding="utf-8") as f:
                self.assertEqual(f.read(), '{"existing": 1}\n')


if __name__ == "__main__":
    unittest.main()
