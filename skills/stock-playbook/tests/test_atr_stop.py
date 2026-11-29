"""Unit tests for scripts/atr_stop.py. Synthetic data only, no network.

Run:
    python -m unittest discover -s tests -p "test_atr_stop.py"
"""
import contextlib
import datetime
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import atr_stop as m  # noqa: E402


def bar(d, o, h, l, c):
    return {"date": d, "open": o, "high": h, "low": l, "close": c}


def dates(n):
    d0 = datetime.date(2024, 1, 1)
    return [(d0 + datetime.timedelta(days=i)).isoformat() for i in range(n)]


def write_csv(path, rows, header="date,open,high,low,close,adj_close,volume"):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(header + "\n")
        for r in rows:
            f.write(",".join(str(x) for x in r) + "\n")


def steady_rows(n=10):
    # open = close = c, high = c + 1, low = c - 1, c rises 0.5 per bar -> every TR = 2
    out = []
    for i, d in enumerate(dates(n)):
        c = 100 + 0.5 * i
        out.append((d, c, c + 1, c - 1, c, c, 1000))
    return out


def run_main(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        m.main(args)
    return json.loads(buf.getvalue())


class TestATR(unittest.TestCase):
    def setUp(self):
        d = dates(5)
        self.bars = [bar(d[0], 9, 10, 8, 9), bar(d[1], 9.5, 11, 9, 10), bar(d[2], 10, 12, 9.5, 11),
                     bar(d[3], 10, 11, 7, 8), bar(d[4], 11, 13, 10, 12)]

    def test_true_range(self):
        self.assertEqual(m.true_ranges(self.bars), [2, 2, 2.5, 4, 5])

    def test_wilder(self):
        a = m.atr_series(self.bars, 3, "wilder")
        self.assertIsNone(a[0])
        self.assertIsNone(a[1])
        self.assertAlmostEqual(a[2], 6.5 / 3)
        self.assertAlmostEqual(a[3], (6.5 / 3 * 2 + 4) / 3)
        self.assertAlmostEqual(a[4], ((6.5 / 3 * 2 + 4) / 3 * 2 + 5) / 3)
        self.assertAlmostEqual(a[4], 3.5185185, places=6)

    def test_simple(self):
        a = m.atr_series(self.bars, 3, "simple")
        self.assertAlmostEqual(a[2], 6.5 / 3)
        self.assertAlmostEqual(a[3], 8.5 / 3)
        self.assertAlmostEqual(a[4], 11.5 / 3)

    def test_short_data_and_bad_method(self):
        self.assertEqual(m.atr_series(self.bars[:2], 3), [None, None])
        with self.assertRaises(ValueError):
            m.atr_series(self.bars, 3, "ema")

    def test_sma(self):
        self.assertEqual(m.sma_series([1, 2, 3, 4], 2), [None, 1.5, 2.5, 3.5])


class TestTrade(unittest.TestCase):
    def setUp(self):
        d = dates(8)
        self.bars = [bar(d[0], 100, 101, 99, 100), bar(d[1], 101, 104, 100, 103),
                     bar(d[2], 103, 106, 102, 105), bar(d[3], 105, 105, 101, 102),
                     bar(d[4], 102, 103, 100, 103), bar(d[5], 103, 104, 102, 104),
                     bar(d[6], 104, 105, 103, 104), bar(d[7], 104, 105, 103, 104)]
        self.atr = [2.0] * 8

    def test_touch_exit_at_stop(self):
        t = m.run_trade(self.bars, 0, 100, "close", ("atr", self.atr, 2, "high"), None, path=True)
        # stops: bar1 100-4=96, bar2 104-4=100, bar3 106-4=102 -> low 101 touches
        self.assertEqual([r["stop"] for r in t["path"][1:]], [96, 100, 102])
        self.assertEqual(t["status"], "stop")
        self.assertEqual(t["exit_type"], "stop_touch")
        self.assertEqual(t["exit_price"], 102)
        self.assertEqual(t["exit_date"], self.bars[3]["date"])
        self.assertEqual(t["bars_held"], 3)
        self.assertAlmostEqual(t["gross_return"], 0.02)
        self.assertAlmostEqual(t["mae"], 0.0)

    def test_gap_fills_at_open(self):
        bars = [dict(b) for b in self.bars]
        bars[3] = bar(bars[3]["date"], 99, 100, 98, 99.5)
        t = m.run_trade(bars, 0, 100, "close", ("atr", self.atr, 2, "high"), None)
        self.assertEqual(t["exit_type"], "gap_open")
        self.assertEqual(t["exit_price"], 99)
        self.assertAlmostEqual(t["gross_return"], -0.01)
        self.assertAlmostEqual(t["mae"], -0.01)  # exit bar counts at the exit price, not its low

    def test_ratchet_never_lowers(self):
        atr = [2.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0]  # bar t uses ATR of bar t-1
        t = m.run_trade(self.bars, 0, 100, "close", ("atr", atr, 2, "high"), 4, path=True)
        stops = [r["stop"] for r in t["path"][1:]]
        self.assertEqual(stops[0], 96)
        self.assertEqual(stops[1], 96)   # candidate 104 - 10 = 94 is ignored
        for a, b in zip(stops, stops[1:]):
            self.assertGreaterEqual(b, a)

    def test_no_exit_on_entry_bar(self):
        # entry bar low far below any stop: still no exit on bar 0
        bars = [dict(b) for b in self.bars]
        bars[0] = bar(bars[0]["date"], 100, 101, 50, 100)
        t = m.run_trade(bars, 0, 100, "close", ("atr", self.atr, 2, "high"), None)
        self.assertGreater(t["exit_index"], 0)

    def test_anchor_close(self):
        t = m.run_trade(self.bars, 0, 100, "close", ("atr", self.atr, 2, "close"), None, path=True)
        self.assertEqual(t["path"][2]["stop"], 99)  # highest close 103 - 4

    def test_open_timing_anchor_and_mae(self):
        # open fill at bar 1 (open 101): first stop = 101 - 2 * ATR_0 = 97, live on bar 1 itself
        t = m.run_trade(self.bars, 1, 101, "open", ("atr", self.atr, 2, "high"), 1, path=True)
        self.assertEqual(t["path"][0]["stop"], 97)
        self.assertEqual(t["path"][0]["anchor_prev"], 101)
        # bar 1's high 104 enters the anchor after its low was checked: bar 2 stop = 104 - 4
        self.assertEqual(t["path"][1]["stop"], 100)
        self.assertEqual(t["status"], "time")
        self.assertAlmostEqual(t["mae"], 100 / 101 - 1)  # entry bar low 100 counts

    def test_open_entry_bar_stop_fixed(self):
        bars = [dict(b) for b in self.bars]
        bars[0] = bar(bars[0]["date"], 100, 101, 80, 100)
        t = m.run_trade(bars, 0, 100, "open", ("fixed", 8), 5)
        self.assertEqual((t["status"], t["exit_type"], t["exit_index"], t["bars_held"]), ("stop", "stop_touch", 0, 0))
        self.assertAlmostEqual(t["exit_price"], 92)
        self.assertAlmostEqual(t["mae"], -0.08)  # exit price, not the bar's low of 80

    def test_open_entry_bar_stop_atr(self):
        bars = [dict(b) for b in self.bars]
        bars[1] = bar(bars[1]["date"], 101, 104, 95, 103)  # low 95 < 101 - 4 = 97
        t = m.run_trade(bars, 1, 101, "open", ("atr", self.atr, 2, "high"), None, path=True)
        self.assertEqual((t["exit_index"], t["exit_price"]), (1, 97))
        self.assertEqual(t["path"][0]["event"], "entry, stop_touch")
        # close-timed entry on the same bar: still no exit on the entry bar
        c = m.run_trade(bars, 1, 103, "close", ("atr", self.atr, 2, "high"), None)
        self.assertGreater(c["exit_index"], 1)
        # open-timed entry on the first bar has no prior-bar ATR
        with self.assertRaises(ValueError):
            m.run_trade(bars, 0, 100, "open", ("atr", self.atr, 2, "high"), None)

    def test_fixed_stop(self):
        bars = [dict(b) for b in self.bars]
        bars[2] = bar(bars[2]["date"], 103, 104, 95, 100)
        t = m.run_trade(bars, 0, 100, "close", ("fixed", 5), None)
        self.assertEqual(t["exit_price"], 95)
        self.assertEqual(t["exit_index"], 2)

    def test_time_exit_and_open(self):
        t = m.run_trade(self.bars, 0, 100, "close", None, 2)
        self.assertEqual((t["status"], t["exit_price"], t["bars_held"]), ("time", 105, 2))
        self.assertAlmostEqual(t["mae"], 0.0)
        o = m.run_trade(self.bars, 4, 103, "close", ("atr", self.atr, 2, "high"), None)
        self.assertEqual(o["status"], "open")
        # anchor = highest high after entry = 105, next stop = max(prior, 105 - 4)
        self.assertEqual(o["next_stop"], 101)

    def test_whipsaw(self):
        t = m.run_trade(self.bars, 0, 100, "close", ("atr", self.atr, 2, "high"), None)
        self.assertEqual(m.whipsaw(self.bars, t, 2), (True, True, True))   # closes 103,104 after exit > 102
        self.assertEqual(m.whipsaw(self.bars, t, 0), (False, False, False))
        self.assertEqual(m.whipsaw(self.bars, t, 10)[0], False)          # window runs past the data
        s = m.summarize(self.bars, [t], 0.001, 2)
        self.assertAlmostEqual(s["mean"], 0.019)
        self.assertEqual((s["whipsaw_n"], s["whipsaw_evaluable"], s["stopped_pct"]), (1, 1, 1.0))

    def test_no_whipsaw(self):
        d = dates(6)
        bars = [bar(d[0], 100, 101, 99, 100), bar(d[1], 100, 101, 97, 97),
                bar(d[2], 97, 97, 90, 91), bar(d[3], 91, 92, 90, 91),
                bar(d[4], 91, 92, 90, 91), bar(d[5], 91, 92, 90, 91)]
        t = m.run_trade(bars, 0, 100, "close", ("fixed", 2), None)
        self.assertEqual((t["exit_price"], t["exit_index"]), (98, 1))
        self.assertEqual(m.whipsaw(bars, t, 3), (True, False, False))


class TestEntries(unittest.TestCase):
    def test_trend_cross(self):
        closes = [10, 10, 10, 9, 9, 12, 13, 8, 9, 14, 14, 14, 14]
        bars = [bar(d, c, c + 1, c - 1, c) for d, c in zip(dates(len(closes)), closes)]
        ent, note = m.gen_entries(bars, "trend:3", 2, 2, "next_open")
        # SMA3: idx4=9.33 (9<=), idx5=10 (12>) -> cross at 5; idx8=10 (9<=), idx9=10.33 (14>) -> cross at 9
        self.assertEqual(note["signals"], 2)
        self.assertEqual([e for e, _, _ in ent], [6, 10])
        self.assertEqual(ent[0][1], bars[6]["open"])

    def test_every_and_window(self):
        bars = [bar(d, 10, 11, 9, 10) for d in dates(12)]
        ent, note = m.gen_entries(bars, "every:3", 2, 4, "close")
        self.assertEqual([e for e, _, _ in ent], [2, 5])  # 8 and 11 lack 4 bars after them
        self.assertEqual(note["skipped_no_full_window_or_warmup"], 2)
        with self.assertRaises(SystemExit):
            m.gen_entries(bars, "weekly", 2, 4, "close")


class TestDataAndCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def path(self, name):
        return os.path.join(self.dir, name)

    def test_validation(self):
        p = self.path("bad.csv")
        write_csv(p, [("2024-01-02", 1, 2, 1, 1, 1, 0), ("2024-01-01", 1, 2, 1, 1, 1, 0)])
        with self.assertRaisesRegex(m.DataError, "ascending"):
            m.load_bars(p)
        write_csv(p, [("2024-01-02", 1, 1, 2, 1, 1, 0)])
        with self.assertRaisesRegex(m.DataError, "high"):
            m.load_bars(p)
        write_csv(p, [("2024-01-02", 1, 2, 1, -1, 1, 0)])
        with self.assertRaisesRegex(m.DataError, "positive"):
            m.load_bars(p)
        write_csv(p, [("2024-01-02", 1, 2, 1)], header="date,open,high,low")
        with self.assertRaisesRegex(m.DataError, "missing"):
            m.load_bars(p)
        write_csv(p, [("2024-01-02", 1, 2, 1, 1)], header="date,open,high,low,close")
        with self.assertRaisesRegex(m.DataError, "adj_close"):
            m.load_bars(p, adjust=True)
        write_csv(p, [("2024-01-02", 1, 2, 1, 1, 1, 0, "EXTRA")])
        with self.assertRaisesRegex(m.DataError, "more fields"):
            m.load_bars(p)

    def test_gaps_in_check(self):
        p = self.path("g.csv")
        write_csv(p, [("2024-01-01", 10, 11, 9, 10, 10, 0), ("2024-01-02", 8, 9, 7, 8, 8, 0),
                      ("2024-01-03", 8.4, 9, 8, 8.5, 8.5, 0)])
        _, chk = m.load_bars(p)
        g = chk["largest_open_gaps_down"]
        self.assertEqual(len(g), 1)  # only gaps down are listed
        self.assertEqual(g[0]["date"], "2024-01-02")
        self.assertAlmostEqual(g[0]["gap"], -0.2)

    def test_bad_numbers_rejected(self):
        p = self.path("SYN_daily.csv")
        write_csv(p, steady_rows(30))
        for args in (["level", "--k", "nan"], ["level", "--k", "inf"], ["level", "--entry-price", "nan"],
                     ["test", "--cost-bps", "nan"], ["test", "--period", "0"]):
            with self.assertRaises(SystemExit, msg=str(args)):
                run_main([args[0], "--csv", p] + args[1:])

    def test_level_no_effective_stop_and_warning(self):
        p = self.path("SYN_daily.csv")
        write_csv(p, steady_rows(30))
        r = run_main(["level", "--csv", p, "--k", "100", "--period", "5"])
        row = r["results"][0]
        self.assertTrue(row["no_effective_stop"])
        self.assertIsNone(row["next_stop"])
        self.assertIsNone(row["stop_pct_below_last_close"])
        r = run_main(["level", "--csv", p, "--period", "5", "--entry-date", "2024-01-20", "--entry-price", "1"])
        self.assertEqual(len(r["entry"]["warnings"]), 1)
        self.assertEqual(r["data_check"]["adjusted_for_dividends"], False)  # level default: unadjusted

    def test_level_open_timing_warmup(self):
        p = self.path("SYN_daily.csv")
        write_csv(p, steady_rows(30))
        # ATR(5) first exists on bar 4: close entry allowed there, open entry needs bar 5
        r = run_main(["level", "--csv", p, "--period", "5", "--entry-date", "2024-01-05"])
        self.assertEqual(r["entry"]["timing"], "close")
        with self.assertRaises(SystemExit):
            run_main(["level", "--csv", p, "--period", "5", "--entry-date", "2024-01-05", "--entry-timing", "open"])
        r = run_main(["level", "--csv", p, "--k", "2", "--period", "5", "--entry-date", "2024-01-06",
                      "--entry-timing", "open"])
        self.assertEqual(r["path"][0]["stop"], r["entry"]["price"] - 2 * 2.0)

    def test_entries_csv_adjusted_price_and_order(self):
        p = self.path("SYN_daily.csv")
        rows = steady_rows(60)
        # adj_close = half of close on every bar: the bars are scaled by 0.5
        rows = [(d, o, h, l, c, c / 2, v) for d, o, h, l, c, _, v in rows]
        write_csv(p, rows)
        ent = self.path("trades.csv")
        with open(ent, "w", encoding="utf-8") as f:
            f.write("entry_date,entry_price\n2024-01-20,109.5\n2024-01-10,104.5\n")
        r = run_main(["test", "--csv", p, "--entries-csv", ent, "--k", "2", "--period", "3", "--hold", "5",
                      "--fixed-pct", "5", "--cost-bps", "0", "--dump-trades"])
        self.assertTrue(r["data_check"]["adjusted_for_dividends"])  # test default: adjusted
        self.assertEqual(r["entry_dates"], {"first": "2024-01-10", "last": "2024-01-20"})
        self.assertEqual(r["entry_note"]["warnings"], [])
        self.assertEqual(r["entry_note"]["entry_prices_scaled_by_adj_factor"], 2)
        tr = r["trades"]["no_stop"]
        self.assertAlmostEqual(tr[0]["entry_price"], 104.5 / 2)
        self.assertAlmostEqual(tr[0]["gross_return"], 107.0 / 104.5 - 1, places=5)  # same as quoted; JSON rounds to 6 dp
        self.assertEqual(r["overlap"], {"entries_within_hold_of_previous": 0, "of": 2, "max_open_at_once_hold": 1})

    def test_extra_field_in_entries_csv(self):
        p = self.path("SYN_daily.csv")
        write_csv(p, steady_rows(60))
        ent = self.path("trades.csv")
        with open(ent, "w", encoding="utf-8") as f:
            f.write("entry_date,entry_price\n2024-01-20,110,EXTRA\n")
        with self.assertRaises(SystemExit):
            run_main(["test", "--csv", p, "--entries-csv", ent, "--period", "3", "--hold", "5"])

    def test_overlap_every(self):
        p = self.path("SYN_daily.csv")
        write_csv(p, steady_rows(120))
        r = run_main(["test", "--csv", p, "--entries", "every:20", "--hold", "60", "--period", "3", "--k", "2"])
        ov = r["overlap"]
        self.assertEqual(ov["max_open_at_once_hold"], 3)
        self.assertEqual(ov["entries_within_hold_of_previous"], ov["of"] - 1)

    def test_adjust(self):
        p = self.path("a.csv")
        write_csv(p, [("2024-01-02", 10, 12, 8, 10, 5, 0)])
        bars, chk = m.load_bars(p, adjust=True)
        self.assertEqual((bars[0]["high"], bars[0]["close"]), (6, 5))
        self.assertTrue(chk["adjusted_for_dividends"])

    def test_level_cli(self):
        p = self.path("SYN_daily.csv")
        write_csv(p, steady_rows(10))
        md = self.path("lvl.md")
        js = self.path("lvl.json")
        r = run_main(["level", "--csv", p, "--entry-date", "2024-01-03", "--k", "2", "--period", "3",
                      "--out-md", md, "--out-json", js])
        with open(js, "rb") as f:
            raw = f.read()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))  # --out-json: UTF-8 without BOM
        self.assertEqual(json.loads(raw.decode("utf-8"))["results"][0]["next_stop"], r["results"][0]["next_stop"])
        row = r["results"][0]
        self.assertEqual(row["status"], "open")
        self.assertAlmostEqual(row["atr_last"], 2.0)
        # highest high since entry = 104.5 + 1 = 105.5; stop = 105.5 - 2 * 2
        self.assertAlmostEqual(row["next_stop"], 101.5)
        self.assertEqual(r["entry"]["price"], 101)
        self.assertTrue(os.path.isfile(md))
        stops = [x["stop"] for x in r["path"][1:]]
        self.assertEqual(stops, sorted(stops))
        with self.assertRaises(SystemExit):
            run_main(["level", "--csv", p, "--entry-date", "2024-01-01", "--period", "3"])  # warm-up
        with self.assertRaises(SystemExit):
            run_main(["level", "--csv", p, "--entry-date", "2030-01-01"])

    def test_level_latest_default(self):
        p = self.path("SYN_daily.csv")
        write_csv(p, steady_rows(30))
        r = run_main(["level", "--csv", p, "--k", "3", "--period", "5"])
        row = r["results"][0]
        # entry at last close 114.5; anchor = max(price, close) = 114.5; stop = 114.5 - 3 * 2
        self.assertAlmostEqual(row["next_stop"], 108.5)

    def test_test_cli(self):
        p = self.path("SYN_daily.csv")
        write_csv(p, steady_rows(60))
        ent = self.path("trades.csv")
        with open(ent, "w", encoding="utf-8") as f:
            f.write("entry_date,entry_price\n2024-01-10,\n2024-01-20,110\n")
        r = run_main(["test", "--csv", p, "--entries-csv", ent, "--k", "2", "--period", "3",
                      "--hold", "5", "--fixed-pct", "5", "--cost-bps", "0", "--out-md", self.path("t.md")])
        rows = {x["label"]: x for x in r["results"]}
        self.assertEqual(set(rows), {"no_stop", "fixed 5%", "ATR k=2 n=3"})
        hold = rows["no_stop"]
        self.assertEqual(hold["n"], 2)
        self.assertAlmostEqual(hold["avg_bars_held"], 5)
        self.assertEqual(rows["ATR k=2 n=3"]["stopped_pct"], 0.0)  # steady uptrend never touches
        with self.assertRaises(SystemExit):
            run_main(["test", "--csv", p, "--fixed-pct", "120"])
        with self.assertRaises(SystemExit):
            run_main(["test", "--csv", p, "--hold", "500"])


if __name__ == "__main__":
    unittest.main()
