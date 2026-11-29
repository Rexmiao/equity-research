"""Unit tests for scripts/baselines.py. Synthetic CSVs only; no network."""
import csv
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)
import baselines  # noqa: E402
import ledger  # noqa: E402

REF = "2026-11-27"


def sessions(n=30, end=REF):
    out, d = [], dt.date.fromisoformat(end)
    while len(out) < n:
        if ledger.is_trading_day(d):
            out.append(d.isoformat())
        d -= dt.timedelta(days=1)
    return out[::-1]


def write(path, dates, closes):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "open", "high", "low", "close", "adj_close", "volume"])
        for d, c in zip(dates, closes):
            w.writerow([d, c, c, c, c, c, 1])


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.dates = sessions()
        # d0 = 21st-from-last session. SPY +2% over the window; tickers set the ref close.
        self.d0 = self.dates[-21]
        spy = [100.0] * len(self.dates)
        spy[-1] = 102.0
        write(os.path.join(self.dir, "SPY_daily.csv"), self.dates, spy)
        for t, last in (("UPP", 110.0), ("FLAT", 105.0), ("DOWN", 90.0), ("EDGE", 107.0)):
            c = [100.0] * len(self.dates)
            c[-1] = last
            write(os.path.join(self.dir, f"{t}_daily.csv"), self.dates, c)

    def tearDown(self):
        self.tmp.cleanup()

    def csvs(self, *tickers):
        return {t: os.path.join(self.dir, f"{t}_daily.csv") for t in tickers}


class Momentum(Fixture):
    def test_readings_and_window(self):
        res = baselines.run(["UPP", "FLAT", "DOWN", "EDGE"], REF, self.csvs("UPP", "FLAT", "DOWN", "EDGE"),
                            os.path.join(self.dir, "SPY_daily.csv"))
        got = {r["ticker"]: r["results"][0] for r in res["tickers"]}
        self.assertEqual(got["UPP"]["reading"], "bullish")       # +10% - 2% = +8%
        self.assertEqual(got["FLAT"]["reading"], "neutral")      # +5% - 2% = +3%
        self.assertEqual(got["DOWN"]["reading"], "bearish")      # -10% - 2% = -12%
        self.assertEqual(got["EDGE"]["reading"], "neutral")      # +7% - 2% = exactly +5%: not > 5%
        self.assertAlmostEqual(got["UPP"]["excess"], 0.08)
        self.assertEqual(got["UPP"]["start_date"], self.d0)
        self.assertEqual(got["UPP"]["ref_date"], REF)
        self.assertEqual(got["UPP"]["flags"], [])
        for r in res["tickers"]:
            self.assertEqual(r["results"][1]["reading"], "bullish")
            self.assertEqual(r["results"][1]["module"], "baseline-bullish")

    def test_no_reading_cases(self):
        write(os.path.join(self.dir, "GAP_daily.csv"), self.dates[:-5] + self.dates[-4:], [100.0] * 29)
        write(os.path.join(self.dir, "OLD_daily.csv"), self.dates[:-1], [100.0] * 29)
        write(os.path.join(self.dir, "NEW_daily.csv"), self.dates[-10:], [100.0] * 10)
        res = baselines.run(["GAP", "NEW"], REF, self.csvs("GAP", "NEW"), os.path.join(self.dir, "SPY_daily.csv"))
        got = {r["ticker"]: r["results"] for r in res["tickers"]}
        self.assertIsNone(got["GAP"][0]["reading"])
        self.assertIn("session is missing", got["GAP"][0]["reason"])
        self.assertIsNone(got["NEW"][0]["reading"])
        self.assertIn("common dates", got["NEW"][0]["reason"])
        self.assertEqual(got["NEW"][1]["reading"], "bullish")
        # operator errors are refused, not turned into "no reading" calls
        spy = os.path.join(self.dir, "SPY_daily.csv")
        for tickers, needle in ((["OLD"], "no close"), (["NONE"], "not found"), (["UPP", "NONE", "OLD"], "NONE")):
            with self.subTest(tickers=tickers):
                with self.assertRaises(baselines.InputError) as cm:
                    baselines.run(tickers, REF, self.csvs(*tickers), spy)
                self.assertIn(needle, str(cm.exception))
        with self.assertRaises(baselines.InputError) as cm:
            baselines.run(["UPP"], "2026-11-26", self.csvs("UPP"), spy)  # Thanksgiving: no close in the CSVs
        self.assertIn("no close", str(cm.exception))

    def test_calendar_mismatch_is_flagged(self):
        dates = self.dates[:-1] + ["2026-11-26"] + self.dates[-1:]  # Thanksgiving session that NYSE did not hold
        dates = sorted(set(dates))[-30:]
        write(os.path.join(self.dir, "SPY_daily.csv"), dates, [100.0] * 30)
        write(os.path.join(self.dir, "HOL_daily.csv"), dates, [100.0] * 30)
        res = baselines.run(["HOL"], REF, self.csvs("HOL"), os.path.join(self.dir, "SPY_daily.csv"), ("momentum",))
        r = res["tickers"][0]["results"][0]
        self.assertEqual(r["reading"], "neutral")
        self.assertTrue(r["flags"])


class Cli(Fixture):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "baselines.py"), *args],
                              capture_output=True, text=True, encoding="utf-8")

    def test_outputs_and_log(self):
        out, md, led = (os.path.join(self.dir, x) for x in ("b.json", "b.md", "ledger.jsonl"))
        write(os.path.join(self.dir, "NONE_daily.csv"), self.dates[-10:], [100.0] * 10)  # recent listing
        p = self.run_cli("upp", "DOWN", "NONE", "--ref-date", REF, "--csv-dir", self.dir, "--out-json", out,
                         "--out-md", md, "--log", led, "--spy-ref-price", "102", "--model", "m")
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(out, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["ledger"]["lines_written"], 6)
        with open(md, encoding="utf-8") as f:
            self.assertIn("baseline-momentum", f.read())
        with open(led, encoding="utf-8") as f:
            lines = [json.loads(x) for x in f if x.strip()]
        self.assertEqual(len(lines), 6)
        by = {(e["ticker"], e["module"]): e for e in lines}
        e = by[("UPP", "baseline-momentum")]
        self.assertEqual((e["summary"]["reading"], e["ref_price"], e["spy_ref_price"], e["settleable"]),
                         ("bullish", 110.0, 102.0, True))
        self.assertEqual(e["detail"]["rule_version"], "baseline-momentum v1")
        self.assertEqual(e["settle_after"], "2026-12-28")
        self.assertEqual(by[("DOWN", "baseline-bullish")]["summary"]["reading"], "bullish")
        n = by[("NONE", "baseline-momentum")]
        self.assertEqual((n["summary"]["label"], n["settleable"]), ("No reading", False))
        self.assertIn("common dates", n["summary"]["reason"])

    def test_operator_errors_log_nothing(self):
        led = os.path.join(self.dir, "ledger.jsonl")
        for extra in (["MISSING"], ["UPP", "--csv", "UPP=" + os.path.join(self.dir, "typo.csv")]):
            with self.subTest(extra=extra):
                p = self.run_cli(*extra, "--ref-date", REF, "--csv-dir", self.dir, "--log", led, "--spy-ref-price", "102")
                self.assertEqual(p.returncode, 2, p.stdout)
                self.assertFalse(os.path.exists(led))
        # a non-trading ref date is refused for --log even if the CSVs had a row on it
        dates = sorted(set(self.dates + ["2026-11-26"]))
        write(os.path.join(self.dir, "SPY_daily.csv"), dates, [100.0] * len(dates))
        write(os.path.join(self.dir, "UPP_daily.csv"), dates, [100.0] * len(dates))
        p = self.run_cli("UPP", "--ref-date", "2026-11-26", "--csv-dir", self.dir, "--log", led, "--spy-ref-price", "100")
        self.assertEqual(p.returncode, 2)
        self.assertIn("not an NYSE trading day", p.stderr)
        self.assertFalse(os.path.exists(led))

    def test_log_refuses_wrong_spy_price_and_writes_nothing(self):
        led = os.path.join(self.dir, "ledger.jsonl")
        p = self.run_cli("UPP", "--ref-date", REF, "--csv-dir", self.dir, "--log", led, "--spy-ref-price", "101")
        self.assertEqual(p.returncode, 2)
        self.assertFalse(os.path.exists(led))
        p = self.run_cli("UPP", "--ref-date", REF, "--csv-dir", self.dir, "--log", led)
        self.assertEqual(p.returncode, 2)
        self.assertIn("--spy-ref-price", p.stderr)


if __name__ == "__main__":
    unittest.main()
