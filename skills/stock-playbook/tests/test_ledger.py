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
import ledger  # noqa: E402

D = dt.date


class Holidays(unittest.TestCase):
    def test_known_nyse_holidays(self):
        # Published NYSE full-day closures
        for y, dates in {
            2025: [D(2025, 1, 1), D(2025, 1, 20), D(2025, 2, 17), D(2025, 4, 18), D(2025, 5, 26), D(2025, 6, 19),
                   D(2025, 7, 4), D(2025, 9, 1), D(2025, 11, 27), D(2025, 12, 25)],
            2026: [D(2026, 1, 1), D(2026, 1, 19), D(2026, 2, 16), D(2026, 4, 3), D(2026, 5, 25), D(2026, 6, 19),
                   D(2026, 7, 3), D(2026, 9, 7), D(2026, 11, 26), D(2026, 12, 25)],
        }.items():
            self.assertEqual(ledger.nyse_holidays(y), set(dates), y)

    def test_saturday_new_year_not_observed_on_friday(self):
        # 2022-01-01 was a Saturday; NYSE was open on 2021-12-31
        self.assertNotIn(D(2021, 12, 31), ledger.nyse_holidays(2021))
        self.assertNotIn(D(2021, 12, 31), ledger.nyse_holidays(2022))

    def test_horizon_skips_christmas(self):
        # 2026-11-27 + 20 trading days = 2026-12-28 (Dec 25 closed)
        self.assertEqual(ledger.add_trading_days(D(2026, 11, 27), 20), D(2026, 12, 28))

    def test_horizon_skips_good_friday(self):
        self.assertEqual(ledger.add_trading_days(D(2026, 4, 2), 1), D(2026, 4, 6))


class Cli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "ledger.py"), *args],
                              capture_output=True, text=True, encoding="utf-8")

    def test_log_and_settle_with_stock_signal_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            lp = os.path.join(tmp, "ledger.jsonl")
            old = {"ticker": "NVDA", "ref_date": "2026-01-02", "ref_price": 100, "spy_ref_price": 500,
                   "settle_after": "2026-01-05", "settleable": True, "summary": {"label": "Leaning bearish"}}
            with open(lp, "w", encoding="utf-8") as f:
                f.write(json.dumps(old) + "\n")
            r = self.run_cli("log", "--ledger", lp, "--module", "dcf", "--ticker", "mu", "--reading", "bullish",
                             "--horizon", "1", "--ref-date", "2026-01-02", "--ref-price", "10", "--spy-ref-price", "500")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)["settle_after"], "2026-01-05")
            pp = os.path.join(tmp, "prices.json")
            with open(pp, "w", encoding="utf-8-sig") as f:
                json.dump({"MU": {"2026-01-05": 11}, "NVDA": {"2026-01-05": 90}, "SPY": {"2026-01-05": 505, "2026-01-02": "nan"}}, f)
            r = self.run_cli("settle", "--ledger", lp, "--prices", pp)
            self.assertEqual(r.returncode, 0, r.stderr)
            out = json.loads(r.stdout)
            self.assertEqual(out["by_source"]["stock-playbook/dcf"], {"scored": 1, "hits": 1, "not_scored": 0})
            self.assertEqual(out["by_source"]["stock-signal/four-factor"], {"scored": 1, "hits": 1, "not_scored": 0})
            self.assertTrue(any("non-finite" in w for w in out["warnings"]))

    def test_rejects_bad_reading_and_price(self):
        with tempfile.TemporaryDirectory() as tmp:
            lp = os.path.join(tmp, "l.jsonl")
            self.assertNotEqual(self.run_cli("log", "--ledger", lp, "--module", "x", "--ticker", "A",
                                             "--reading", "buy").returncode, 0)
            self.assertNotEqual(self.run_cli("log", "--ledger", lp, "--module", "x", "--ticker", "A", "--reading",
                                             "neutral", "--ref-price", "-1").returncode, 0)
            self.assertFalse(os.path.exists(lp))

    def test_no_reading_line_is_not_settleable(self):
        with tempfile.TemporaryDirectory() as tmp:
            lp = os.path.join(tmp, "l.jsonl")
            r = self.run_cli("log", "--ledger", lp, "--module", "dcf", "--ticker", "A", "--reading", "none")
            self.assertNotEqual(r.returncode, 0)  # --reason is required
            self.assertFalse(os.path.exists(lp))
            r = self.run_cli("log", "--ledger", lp, "--module", "dcf", "--ticker", "A", "--reading", "none",
                             "--reason", "no quarterly XBRL", "--ref-date", "2026-11-27", "--ref-price", "10",
                             "--spy-ref-price", "500")
            self.assertEqual(r.returncode, 0, r.stderr)
            e = json.loads(r.stdout)
            self.assertEqual(e["summary"], {"label": "No reading", "reading": "none", "reason": "no quarterly XBRL"})
            self.assertFalse(e["settleable"])


if __name__ == "__main__":
    unittest.main()
