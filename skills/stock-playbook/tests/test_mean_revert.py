"""Unit tests for scripts/mean_revert.py. Synthetic data only, no network.

Run:  python -m unittest discover -s tests -p "test_mean_revert.py"
"""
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
import mean_revert as mr  # noqa: E402


def mkbars(rows, start_day=1):
    """rows: list of (open, high, low, close). Dates are consecutive days in 2020-01."""
    out = []
    for i, (o, h, l, c) in enumerate(rows):
        d = f"2020-01-{start_day + i:02d}" if start_day + i <= 31 else f"2020-02-{start_day + i - 31:02d}"
        out.append({"date": d, "open": o, "high": h, "low": l, "close": c, "adj_close": c})
    return out


def params(**kw):
    P = {"signal": "zscore", "side": "long", "sma": 3, "entry_z": 2.0, "exit_z": 0.0, "rsi_period": 2,
         "rsi_entry": 10.0, "rsi_exit": 70.0, "trend_sma": 0, "stop_pct": 5.0, "stop_atr": 0.0,
         "tp_pct": 10.0, "tp_atr": 0.0, "atr_period": 14, "max_hold": 0, "cost_bps": 0.0, "slippage_bps": 0.0}
    P.update(kw)
    return P


def sig(n, le=(), lx=(), se=(), sx=(), atr=None):
    return {"long_entry": [i in le for i in range(n)], "long_exit": [i in lx for i in range(n)],
            "short_entry": [i in se for i in range(n)], "short_exit": [i in sx for i in range(n)], "atr": atr}


FLAT = (100, 101, 99, 100)


def synthetic_series(n=400):
    """Deterministic wavy price path with occasional dips (no randomness)."""
    rows, c = [], 100.0
    for i in range(n):
        drift = 0.0004 * c
        wave = 2.5 * math.sin(i / 3.0) + 1.5 * math.sin(i / 11.0)
        target = 100 + 0.04 * i + wave
        o = c
        c = 0.5 * c + 0.5 * target + drift
        h = max(o, c) + 0.6 + 0.2 * abs(math.sin(i))
        l = min(o, c) - 0.6 - 0.2 * abs(math.cos(i))
        rows.append((round(o, 4), round(h, 4), round(l, 4), round(c, 4)))
    bars = []
    import datetime as dt
    d = dt.date(2015, 1, 1)
    for r in rows:
        while d.weekday() >= 5:
            d += dt.timedelta(days=1)
        bars.append({"date": d.isoformat(), "open": r[0], "high": r[1], "low": r[2], "close": r[3], "adj_close": r[3]})
        d += dt.timedelta(days=1)
    return bars


class TestIndicators(unittest.TestCase):
    def test_rolling_mean_sd_and_z(self):
        m, s = mr.rolling_mean_sd([1, 2, 3, 4, 5], 3)
        self.assertEqual(m[:2], [None, None])
        self.assertAlmostEqual(m[2], 2.0)
        self.assertAlmostEqual(s[2], 1.0)  # sample SD of 1,2,3
        self.assertAlmostEqual(m[4], 4.0)
        z = mr.zscore([1, 2, 3, 4, 5], 3)
        self.assertAlmostEqual(z[4], 1.0)
        z2 = mr.zscore([3, 3, 3, 1], 3)
        self.assertIsNone(z2[2])  # zero SD -> undefined, never a signal
        # 3,3,1: mean 7/3, sample sd = sqrt(((2/3)^2*2 + (4/3)^2)/2) = sqrt(4/3)
        self.assertAlmostEqual(z2[3], (1 - 7 / 3) / math.sqrt(4 / 3))

    def test_rsi_wilder_hand_values(self):
        r = mr.rsi_wilder([10, 11, 10.5, 11.5, 11], 2)
        self.assertEqual(r[:2], [None, None])
        self.assertAlmostEqual(r[2], 100 - 100 / 3)
        self.assertAlmostEqual(r[3], 100 - 100 / 7)
        self.assertAlmostEqual(r[4], 100 - 100 / 2.2)
        self.assertEqual(mr.rsi_wilder([1, 2, 3], 2)[2], 100.0)
        self.assertEqual(mr.rsi_wilder([1, 1, 1], 2)[2], 50.0)

    def test_atr_wilder_hand_values(self):
        H, L, C = [10, 11, 12, 11], [8, 9, 9.5, 10], [9, 10, 11.5, 10.5]
        a = mr.atr_wilder(H, L, C, 2)
        self.assertEqual(a[:2], [None, None])
        self.assertAlmostEqual(a[2], 2.25)
        self.assertAlmostEqual(a[3], 1.875)


class TestEngine(unittest.TestCase):
    def run_one(self, rows, P, **sk):
        bars = mkbars(rows)
        return mr.simulate(bars, sig(len(bars), **sk), P, 0, len(bars) - 1), bars

    def test_entry_next_open_and_intrabar_stop(self):
        rows = [FLAT, FLAT, (100, 102, 99, 101), (98, 99, 94, 96), FLAT]
        sim, bars = self.run_one(rows, params(), le={1})
        t = sim["trades"][0]
        self.assertEqual(t["entry_date"], bars[2]["date"])  # signal on bar 1 close -> bar 2 open
        self.assertEqual(t["entry_fill"], 100)
        self.assertEqual(t["reason"], "stop")
        self.assertAlmostEqual(t["exit_fill"], 95)
        self.assertAlmostEqual(t["ret_pct"], -5.0)
        self.assertEqual(sim["ambiguous_bars"], 0)

    def test_gap_through_stop_fills_at_open(self):
        rows = [FLAT, FLAT, (100, 102, 99, 101), (90, 92, 88, 91), FLAT]
        sim, _ = self.run_one(rows, params(), le={1})
        t = sim["trades"][0]
        self.assertEqual(t["reason"], "stop_gap")
        self.assertAlmostEqual(t["exit_fill"], 90)
        self.assertAlmostEqual(t["ret_pct"], -10.0)

    def test_ambiguous_bar_assumes_stop(self):
        rows = [FLAT, FLAT, (100, 102, 99, 101), (100, 111, 94, 105), FLAT]
        sim, _ = self.run_one(rows, params(), le={1})
        self.assertEqual(sim["trades"][0]["reason"], "stop_ambiguous")
        self.assertAlmostEqual(sim["trades"][0]["ret_pct"], -5.0)
        self.assertEqual(sim["ambiguous_bars"], 1)

    def test_target_and_costs(self):
        rows = [FLAT, FLAT, (100, 102, 99, 101), (103, 111, 102, 108), FLAT]
        sim, _ = self.run_one(rows, params(), le={1})
        self.assertEqual(sim["trades"][0]["reason"], "target")
        self.assertAlmostEqual(sim["trades"][0]["ret_pct"], 10.0)
        sim, _ = self.run_one(rows, params(cost_bps=10, slippage_bps=5), le={1})
        exp = (1 - 0.001) ** 2 * (110 * 0.9995) / (100 * 1.0005) - 1
        self.assertAlmostEqual(sim["trades"][0]["ret_pct"], exp * 100, places=5)
        self.assertAlmostEqual(sim["curve"][-1][1], 1 + exp)

    def test_gap_above_target_fills_at_open(self):
        rows = [FLAT, FLAT, (100, 102, 99, 101), (112, 113, 111, 112), FLAT]
        sim, _ = self.run_one(rows, params(), le={1})
        self.assertEqual(sim["trades"][0]["reason"], "target_gap")
        self.assertAlmostEqual(sim["trades"][0]["ret_pct"], 12.0)

    def test_stop_checked_on_entry_bar(self):
        rows = [FLAT, FLAT, (100, 101, 94, 96), FLAT]
        sim, _ = self.run_one(rows, params(), le={1})
        t = sim["trades"][0]
        self.assertEqual((t["reason"], t["bars_held"]), ("stop", 1))

    def test_signal_exit_next_open(self):
        rows = [FLAT, FLAT, (100, 102, 99, 101), (101, 103, 100, 102), (104, 105, 103, 104), FLAT]
        sim, bars = self.run_one(rows, params(), le={1}, lx={3})
        t = sim["trades"][0]
        self.assertEqual((t["reason"], t["exit_date"]), ("signal", bars[4]["date"]))
        self.assertAlmostEqual(t["ret_pct"], 4.0)

    def test_max_hold_time_exit(self):
        rows = [FLAT, FLAT, (100, 102, 99, 101), (101, 103, 100, 102), (103, 104, 102, 103), FLAT]
        sim, bars = self.run_one(rows, params(max_hold=2), le={1})
        t = sim["trades"][0]
        # held through the closes of bars 2 and 3, exit at bar 4's open: bars_held == max_hold
        self.assertEqual((t["reason"], t["exit_date"], t["bars_held"]), ("time", bars[4]["date"], 2))
        self.assertAlmostEqual(t["ret_pct"], 3.0)
        self.assertEqual(sim["exposed_bars"], 2)

    def test_bars_held_sums_to_exposure(self):
        rows = [FLAT, FLAT, (100, 102, 99, 101), (90, 92, 88, 91), FLAT, (100, 102, 99, 101),
                (98, 99, 94, 96), FLAT, FLAT, (100, 102, 99, 101), (101, 103, 100, 102), FLAT]
        sim, _ = self.run_one(rows, params(), le={1, 4, 8}, lx={10})
        reasons = [t["reason"] for t in sim["trades"]]
        self.assertEqual(reasons, ["stop_gap", "stop", "signal"])
        self.assertEqual([t["bars_held"] for t in sim["trades"]], [1, 2, 2])
        self.assertEqual(sum(t["bars_held"] for t in sim["trades"]), sim["exposed_bars"])

    def test_end_of_period_and_last_bar_signal(self):
        rows = [FLAT, FLAT, (100, 102, 99, 101), (101, 103, 100, 102)]
        sim, _ = self.run_one(rows, params(), le={1})
        self.assertEqual(sim["trades"][0]["reason"], "end_of_period")
        self.assertAlmostEqual(sim["trades"][0]["ret_pct"], 2.0)
        sim, _ = self.run_one([FLAT] * 4, params(), le={3})
        self.assertEqual(sim["trades"], [])
        self.assertEqual(sim["last_bar_signal"], "long")

    def test_short_stop(self):
        rows = [FLAT, FLAT, (100, 101, 99, 100), (101, 106, 100, 104), FLAT]
        sim, _ = self.run_one(rows, params(side="short"), se={1})
        t = sim["trades"][0]
        self.assertEqual((t["side"], t["reason"]), ("short", "stop"))
        self.assertAlmostEqual(t["stop"], 105)
        self.assertAlmostEqual(t["ret_pct"], -5.0)
        self.assertAlmostEqual(t["target"], 90)

    def test_atr_levels_use_signal_bar_atr(self):
        rows = [FLAT, FLAT, (100, 102, 99, 101), FLAT, FLAT]
        atr = [None, 2.0, 50.0, 50.0, 50.0]
        sim, _ = self.run_one(rows, params(stop_pct=0, tp_pct=0, stop_atr=2, tp_atr=3), le={1}, atr=atr)
        t = sim["trades"][0]
        self.assertAlmostEqual(t["stop"], 96)  # 100 - 2*ATR(bar 1)=2
        self.assertAlmostEqual(t["target"], 106)

    def test_exposure(self):
        rows = [FLAT, FLAT, (100, 102, 99, 101), (101, 103, 100, 102), (104, 105, 103, 104), FLAT]
        sim, _ = self.run_one(rows, params(), le={1}, lx={3})
        self.assertEqual(sim["exposed_bars"], 2)  # bars 2 and 3; exit at bar 4 open is not exposure

    def test_no_look_ahead(self):
        bars = synthetic_series(300)
        P = params(sma=10, entry_z=1.5, stop_pct=0, tp_pct=0, stop_atr=2.0, tp_atr=3.0, atr_period=5, max_hold=5)
        s1 = mr.build_signals(bars, P)
        r1 = mr.simulate(bars, s1, P, 0, len(bars) - 1)
        m = 200
        bars2 = [dict(b) for b in bars]
        for b in bars2[m:]:
            for k in ("open", "high", "low", "close", "adj_close"):
                b[k] = b[k] * 0.7
        s2 = mr.build_signals(bars2, P)
        for k in ("long_entry", "long_exit"):
            self.assertEqual(s1[k][:m], s2[k][:m])
        r2 = mr.simulate(bars2, s2, P, 0, len(bars2) - 1)
        cut = bars[m]["date"]
        t1 = [t for t in r1["trades"] if t["exit_date"] < cut]
        t2 = [t for t in r2["trades"] if t["exit_date"] < cut]
        self.assertGreater(len(t1), 0)
        self.assertEqual(t1, t2)


class TestMetrics(unittest.TestCase):
    def test_curve_metrics(self):
        curve = [("2020-01-01", 1.0), ("2020-06-01", 1.1), ("2020-09-01", 0.99), ("2021-01-01", 1.2)]
        m = mr.curve_metrics(curve, rf=0.0)
        self.assertAlmostEqual(m["total_return"], 0.2)
        self.assertAlmostEqual(m["max_drawdown"], 0.99 / 1.1 - 1)
        self.assertEqual((m["max_dd_peak"], m["max_dd_trough"]), ("2020-06-01", "2020-09-01"))
        self.assertAlmostEqual(m["cagr"], 1.2 ** (365.25 / 366) - 1)
        r = [0.1, 0.99 / 1.1 - 1, 1.2 / 0.99 - 1]
        mu = sum(r) / 3
        sd = math.sqrt(sum((x - mu) ** 2 for x in r) / 2)
        self.assertAlmostEqual(m["ann_vol"], sd * math.sqrt(252))
        self.assertAlmostEqual(m["sharpe"], mu / sd * math.sqrt(252))
        m2 = mr.curve_metrics(curve, rf=0.0252)
        self.assertAlmostEqual(m2["sharpe"], (mu - 0.0001) / sd * math.sqrt(252))

    def test_trade_metrics(self):
        tr = [{"ret_pct": 10, "bars_held": 2}, {"ret_pct": -5, "bars_held": 4},
              {"ret_pct": 5, "bars_held": 1}, {"ret_pct": -2.5, "bars_held": 1}]
        m = mr.trade_metrics(tr)
        self.assertEqual(m["trades"], 4)
        self.assertAlmostEqual(m["win_rate"], 0.5)
        self.assertAlmostEqual(m["avg_win"], 0.075)
        self.assertAlmostEqual(m["avg_loss"], -0.0375)
        self.assertAlmostEqual(m["profit_factor"], 2.0)
        self.assertAlmostEqual(m["avg_bars_held"], 2.0)
        self.assertIsNone(mr.trade_metrics([{"ret_pct": 1, "bars_held": 1}])["profit_factor"])
        self.assertIsNone(mr.trade_metrics([])["win_rate"])
        # a zero-return trade is neither a win nor a loss
        m0 = mr.trade_metrics(tr + [{"ret_pct": 0, "bars_held": 1}])
        self.assertAlmostEqual(m0["avg_loss"], -0.0375)
        self.assertAlmostEqual(m0["win_rate"], 2 / 5)

    def test_profit_factor_selection_with_no_losses(self):
        m = mr.trade_metrics([{"ret_pct": 1, "bars_held": 1}, {"ret_pct": 2, "bars_held": 1}])
        self.assertIsNone(m["profit_factor"])
        self.assertEqual(mr.SELECT["profit_factor"](m), math.inf)
        self.assertIsNone(mr.SELECT["profit_factor"](mr.trade_metrics([])))


class TestSplitGrid(unittest.TestCase):
    def setUp(self):
        self.bars = synthetic_series(400)
        self.P = params(sma=10, entry_z=1.5, stop_pct=0, tp_pct=0, stop_atr=2.0, tp_atr=3.0, atr_period=5,
                        max_hold=5)

    def test_split_index(self):
        self.assertEqual(mr.split_index(self.bars, "0.7"), 280)
        self.assertEqual(mr.split_index(self.bars, self.bars[123]["date"]), 123)
        with self.assertRaises(mr.InputError):
            mr.split_index(self.bars, "1.5")
        with self.assertRaises(mr.InputError):
            mr.split_index(self.bars, "2099-01-01")
        with self.assertRaises(mr.InputError):
            mr.split_index(self.bars, "abc")

    def test_grid_needs_split_and_counts(self):
        with self.assertRaises(mr.InputError):
            mr.run(self.bars, self.P, None, "sma=5,10")
        res = mr.run(self.bars, self.P, "0.7", "sma=5,10,20;entry_z=1,1.5", grid_min_trades=1)
        self.assertEqual(res["grid"]["combinations_tried"], 6)
        self.assertTrue(any("Multiple testing: 6" in w for w in res["warnings"]))
        best = res["grid"]["best_combo"]
        is_rows = [r for r in res["grid"]["results"] if r["eligible"]]
        top = max(is_rows, key=lambda r: r["is_sharpe"])
        self.assertEqual(best, top["combo"])
        self.assertEqual(res["params"]["sma"], best["sma"])
        self.assertIn("out_of_sample", res["segments"])

    def test_grid_choice_ignores_out_of_sample(self):
        res1 = mr.run(self.bars, self.P, "0.7", "sma=5,10,20;entry_z=1,1.5", grid_min_trades=1)
        bars2 = [dict(b) for b in self.bars]
        for b in bars2[280:]:
            for k in ("open", "high", "low", "close", "adj_close"):
                b[k] = b[k] * (1.3 if int(b["date"][-2:]) % 2 else 0.8) if k == "close" else b[k]
            b["high"] = max(b["high"], b["close"], b["open"])
            b["low"] = min(b["low"], b["close"], b["open"])
        res2 = mr.run(bars2, self.P, "0.7", "sma=5,10,20;entry_z=1,1.5", grid_min_trades=1)
        self.assertEqual(res1["grid"]["best_combo"], res2["grid"]["best_combo"])
        self.assertEqual(res1["segments"]["in_sample"]["strategy"], res2["segments"]["in_sample"]["strategy"])

    def test_fragile_warning_and_bad_grid(self):
        res = mr.run(self.bars, self.P)
        self.assertTrue(any("fragile" in w for w in res["warnings"]) == (res["segments"]["full"]["strategy"]["trades"] < 30))
        with self.assertRaises(mr.InputError):
            mr.parse_grid("bogus=1,2")
        with self.assertRaises(mr.InputError):
            mr.parse_grid("sma=a,b")

    def test_param_validation(self):
        with self.assertRaises(mr.InputError):
            mr.validate_params(params(stop_pct=5, stop_atr=2))
        with self.assertRaises(mr.InputError):
            mr.validate_params(params(entry_z=0))
        with self.assertRaises(mr.InputError):
            mr.validate_params(params(cost_bps=-1))
        with self.assertRaises(mr.InputError):
            mr.validate_params(params(cost_bps=20000))
        with self.assertRaises(mr.InputError):
            mr.validate_params(params(slippage_bps=1001))
        mr.validate_params(params(cost_bps=1000, slippage_bps=1000))

    def test_grid_table_sorted_by_select(self):
        res = mr.run(self.bars, self.P, "0.7", "sma=5,10,20;entry_z=1,1.5", select="cagr", grid_min_trades=1)
        md = mr.to_markdown(res, "T", "B")
        best = json.dumps(res["grid"]["best_combo"])
        first_row = [ln for ln in md.splitlines() if ln.startswith("| {")][0]
        self.assertTrue(first_row.startswith(f"| {best} |"))

    def test_split_date_must_be_canonical(self):
        with self.assertRaises(mr.InputError):
            mr.split_index(self.bars, "20150601")

    def test_benchmark_same_dates(self):
        res = mr.run(self.bars, self.P, bench=self.bars)
        B = res["segments"]["full"]["benchmarks"]
        self.assertAlmostEqual(B["benchmark_price"]["total_return"], B["buy_hold_price"]["total_return"])
        self.assertAlmostEqual(B["buy_hold_price"]["total_return"], self.bars[-1]["close"] / self.bars[0]["close"] - 1)


class TestCsvAndCli(unittest.TestCase):
    def write(self, text):
        fd, path = tempfile.mkstemp(suffix="_daily.csv")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        self.addCleanup(os.remove, path)
        return path

    def test_csv_validation(self):
        hdr = "date,open,high,low,close,adj_close,volume\n"
        with self.assertRaises(mr.InputError):
            mr.load_bars(self.write(hdr + "2020-01-02,10,9,11,10,10,1\n"))  # low > high
        with self.assertRaises(mr.InputError):
            mr.load_bars(self.write(hdr + "2020-01-02,10,11,9,10,10,1\n2020-01-02,10,11,9,10,10,1\n"))
        with self.assertRaises(mr.InputError):
            mr.load_bars(self.write("date,close\n2020-01-02,10\n"))
        with self.assertRaises(mr.InputError):
            mr.load_bars(self.write(hdr + "2020-01-02,10,11,9,-1,10,1\n"))
        with self.assertRaises(mr.InputError):
            mr.load_bars(self.write(hdr + "2020-01-02,,11,9,10,10,1\n"))
        bars, info = mr.load_bars(self.write(hdr + "2020-01-02,,11,9,10,10,1\n2020-01-03,10,11,9,10,10,1\n"),
                                  drop_incomplete=True)
        self.assertEqual((len(bars), info["dropped_incomplete"]), (1, ["2020-01-02"]))
        bench, _ = mr.load_bars(self.write("date,close\n2020-01-02,10\n"), need_ohlc=False)
        self.assertEqual(bench[0]["close"], 10.0)

    def test_non_canonical_dates_rejected(self):
        hdr = "date,open,high,low,close,adj_close,volume\n"
        ok = "2017-02-23,10,11,9,10,10,1\n"
        for bad in ("2017-W08-5", "20170224", "2017-2-24"):
            with self.assertRaises(mr.InputError):
                mr.load_bars(self.write(hdr + ok + f"{bad},10,11,9,10,10,1\n"))

    def test_adj_close_nan_is_missing_and_warned(self):
        hdr = "date,open,high,low,close,adj_close,volume\n"
        bars, info = mr.load_bars(self.write(hdr + "2020-01-02,10,11,9,10,nan,1\n2020-01-03,10,11,9,10,10,1\n"))
        self.assertIsNone(bars[0]["adj_close"])
        self.assertEqual(info["adj_close_missing_rows"], 1)
        sb = synthetic_series(120)
        sb[50]["adj_close"] = None
        P = params(sma=10, entry_z=1.5)
        res = mr.run(sb, P)
        self.assertNotIn("buy_hold_total_return", res["segments"]["full"]["benchmarks"])
        self.assertTrue(any("total-return line omitted" in w for w in res["warnings"]))

    def test_cli_end_to_end(self):
        bars = synthetic_series(300)
        lines = ["date,open,high,low,close,adj_close,volume"] + [
            f"{b['date']},{b['open']},{b['high']},{b['low']},{b['close']},{b['adj_close']},1000" for b in bars]
        path = self.write("\n".join(lines) + "\n")
        md = path + ".md"
        self.addCleanup(lambda: os.path.exists(md) and os.remove(md))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            mr.main(["--csv", path, "--benchmark-csv", path, "--sma", "10", "--entry-z", "1.5",
                     "--split", "0.7", "--grid", "sma=5,10", "--grid-min-trades", "1", "--out-md", md])
        out = json.loads(buf.getvalue())
        self.assertEqual(out["module"], "mean-revert")
        self.assertEqual(out["grid"]["combinations_tried"], 2)
        self.assertIn("out_of_sample", out["segments"])
        with open(md, encoding="utf-8") as f:
            self.assertIn("Combinations tried: **2**", f.read())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit):
            mr.main(["--csv", path, "--stop-pct", "5", "--stop-atr", "2"])
        self.assertIn("error", json.loads(buf.getvalue()))
        for bad in (["--start", "2015/06/01"], ["--end", "2015-11"]):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit):
                mr.main(["--csv", path] + bad)
            self.assertIn("YYYY-MM-DD", json.loads(buf.getvalue())["error"])

    def test_out_json_plain_utf8(self):
        bars = synthetic_series(120)
        lines = ["date,open,high,low,close,adj_close"] + [
            f"{b['date']},{b['open']},{b['high']},{b['low']},{b['close']},{b['adj_close']}" for b in bars]
        path = self.write("\n".join(lines) + "\n")
        js = path + ".json"
        self.addCleanup(lambda: os.path.exists(js) and os.remove(js))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            mr.main(["--csv", path, "--sma", "10", "--out-json", js])
        with open(js, "rb") as f:
            self.assertNotEqual(f.read(3), b"\xef\xbb\xbf")
        with open(js, encoding="utf-8") as f:
            self.assertEqual(json.load(f), json.loads(buf.getvalue()))


if __name__ == "__main__":
    unittest.main()
