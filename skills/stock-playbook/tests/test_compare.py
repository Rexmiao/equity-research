"""Unit tests for scripts/compare.py. Synthetic ledgers only; no network."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)
import compare  # noqa: E402

R1, R2 = "2026-11-27", "2026-12-28"


def sig(t, label, d=R1):  # stock-signal line: no source_skill / module
    return {"ticker": t, "ref_date": d, "ref_price": 1, "spy_ref_price": 1, "settleable": True,
            "summary": {"label": label, "net_score": 0}}


def pb(module, t, reading, d=R1, reason=None):
    s = {"label": {"bullish": "Leaning bullish", "neutral": "Neutral", "bearish": "Leaning bearish"}.get(reading, "No reading"),
         "reading": reading}
    if reason:
        s["reason"] = reason
    return {"source_skill": "stock-playbook", "module": module, "ticker": t, "ref_date": d, "summary": s,
            "settleable": reading != "none"}


def settled(source, t, label, excess, d=R1):
    return {"source": source, "ticker": t, "ref_date": d, "end_date": "2026-12-28", "label": label,
            "return": 0, "spy_return": 0, "excess": excess,
            "outcome": "not scored" if label == "Neutral" else ("hit" if (excess > 0) == (label == "Leaning bullish") else "miss")}


LEDGER = [
    sig("NVDA", "Neutral"), sig("MU", "Leaning bullish"), sig("AMD", "Leaning bearish"),
    pb("dcf", "NVDA", "bearish"), pb("dcf", "MU", "bearish"), pb("dcf", "AMD", "none", reason="D&A missing"),
    pb("baseline-bullish", "NVDA", "bullish"), pb("baseline-bullish", "MU", "bullish"), pb("baseline-bullish", "AMD", "bullish"),
    pb("baseline-bullish", "MU", "bullish"),  # duplicate: last one counts
    pb("baseline-momentum", "NVDA", "bullish", d=R2),
]
SETTLED = [
    settled("stock-signal/four-factor", "NVDA", "Neutral", 0.01),
    settled("stock-signal/four-factor", "MU", "Leaning bullish", 0.05),
    settled("stock-signal/four-factor", "AMD", "Leaning bearish", 0.02),
    settled("stock-playbook/dcf", "NVDA", "Leaning bearish", 0.01),
    settled("stock-playbook/dcf", "MU", "Leaning bearish", 0.05),
    settled("stock-playbook/baseline-bullish", "NVDA", "Leaning bullish", 0.01),
    settled("stock-playbook/baseline-bullish", "MU", "Leaning bullish", 0.05),
    settled("stock-playbook/baseline-bullish", "AMD", "Leaning bullish", 0.02),
    settled("stock-playbook/dcf", "GOOGL", "Leaning bullish", 0.02),  # not in the ledger
]


class Compare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.led = os.path.join(self.tmp.name, "ledger.jsonl")
        self.st = os.path.join(self.tmp.name, "settled.jsonl")
        for path, rows in ((self.led, LEDGER), (self.st, SETTLED)):
            with open(path, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r) + "\n\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_before_settlement(self):
        res = compare.compare(self.led)
        self.assertIn("before settlement", res["status"])
        self.assertEqual(res["rounds"], [R1, R2])
        m = res["by_method"]
        self.assertEqual(m["stock-signal/four-factor"]["readings"], {"bullish": 1, "neutral": 1, "bearish": 1, "no reading": 0})
        self.assertAlmostEqual(m["stock-signal/four-factor"]["neutral_share"], 1 / 3)
        self.assertEqual(m["stock-playbook/dcf"]["readings"]["no reading"], 1)
        self.assertAlmostEqual(m["stock-playbook/dcf"]["no_reading_share"], 1 / 3)
        self.assertEqual(m["stock-playbook/baseline-bullish"]["calls"], 3)
        self.assertNotIn("hits", m["stock-playbook/dcf"])
        self.assertEqual(len(res["duplicates"]), 1)
        self.assertEqual(res["no_reading_reasons"], ["stock-playbook/dcf AMD 2026-11-27: D&A missing"])
        self.assertEqual(set(res["by_round"][R2]), {"stock-playbook/baseline-momentum"})
        self.assertEqual(res["readings_grid"][R1]["AMD"]["stock-playbook/dcf"], "no reading")
        ag = {(a["method_a"], a["method_b"]): a for a in res["agreement"]}
        a = ag[("stock-playbook/dcf", "stock-signal/four-factor")]
        # NVDA: bearish vs neutral (one neutral), MU: bearish vs bullish (opposite), AMD excluded (no reading)
        self.assertEqual((a["common_calls"], a["n"], a["same"], a["opposite"], a["one_neutral"], a["excluded_no_reading"]),
                         (3, 2, 0, 1, 1, 1))
        self.assertEqual(a["agreement"], 0.0)
        b = ag[("stock-playbook/baseline-bullish", "stock-signal/four-factor")]
        self.assertEqual((b["n"], b["same"], b["opposite"]), (3, 1, 1))
        c = ag[("stock-playbook/baseline-bullish", "stock-playbook/baseline-momentum")]
        self.assertEqual((c["n"], c["agreement"], c["only_a"], c["only_b"]), (0, None, 3, 1))

    def test_after_settlement(self):
        res = compare.compare(self.led, self.st)
        self.assertIn("settled", res["status"])
        s = res["by_method"]["stock-signal/four-factor"]
        self.assertEqual((s["scored"], s["hits"], s["hit_count"], s["settled_neutral_not_scored"]), (2, 1, "1/2", 1))
        self.assertAlmostEqual(s["mean_excess_bullish"], 0.05)
        self.assertAlmostEqual(s["mean_excess_bearish"], 0.02)
        self.assertAlmostEqual(s["bullish_minus_bearish"], 0.03)
        d = res["by_method"]["stock-playbook/dcf"]
        self.assertEqual((d["scored"], d["hits"]), (2, 0))
        self.assertIsNone(d["bullish_minus_bearish"])
        bb = res["by_method"]["stock-playbook/baseline-bullish"]
        self.assertEqual(bb["hit_count"], "3/3")
        self.assertEqual(res["by_method"]["stock-playbook/baseline-momentum"]["scored"], 0)
        self.assertEqual(len(res["settled_unmatched"]), 1)

    def test_label_mapping(self):
        self.assertEqual(compare.reading_of({"summary": {"label": "Leaning bearish"}}), "bearish")
        self.assertEqual(compare.reading_of({"summary": {"label": "Bullish"}}), "bullish")
        self.assertEqual(compare.reading_of({"summary": {"label": "No reading", "reading": "none"}}), "no reading")
        self.assertEqual(compare.reading_of({"summary": {}}), "no reading")
        self.assertEqual(compare.reading_of({"summary": {"label": "Split"}}), "neutral")  # aggregate.py: bull == bear
        self.assertEqual(compare.reading_of({"summary": {"label": "Insufficient"}}), "no reading")
        self.assertEqual(compare.method_of({}), "stock-signal/four-factor")

    def _write(self, name, rows):
        p = os.path.join(self.tmp.name, name)
        with open(p, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        return p

    def test_split_counts_as_neutral_reading(self):
        led = self._write("s.jsonl", [sig("NVDA", "Split"), sig("MU", "Insufficient"), pb("dcf", "NVDA", "bearish")])
        res = compare.compare(led)
        s = res["by_method"]["stock-signal/four-factor"]
        self.assertEqual(s["readings"], {"bullish": 0, "neutral": 1, "bearish": 0, "no reading": 1})
        self.assertEqual(s["neutral_share"], 1.0)
        a = res["agreement"][0]
        self.assertEqual((a["n"], a["one_neutral"], a["excluded_no_reading"]), (1, 1, 0))

    def test_hits_follow_the_settled_outcome(self):
        led = self._write("h.jsonl", [pb("dcf", "MU", "bullish"), pb("dcf", "AMD", "bearish")])
        rows = [dict(settled("stock-playbook/dcf", "MU", "Leaning bullish", 0.0), outcome="hit"),  # rounded tiny +excess
                dict(settled("stock-playbook/dcf", "AMD", "Leaning bearish", 0.0), outcome="hit")]
        d = compare.compare(led, self._write("h_s.jsonl", rows))["by_method"]["stock-playbook/dcf"]
        self.assertEqual(d["hit_count"], "2/2")

    def test_settled_lines_without_source_refused_on_shared_ledger(self):
        row = settled("x", "NVDA", "Neutral", 0.01)
        del row["source"]
        st = self._write("nosrc.jsonl", [row])
        with self.assertRaises(compare.InputError) as cm:
            compare.compare(self.led, st)
        self.assertIn("ledger.py settle", str(cm.exception))
        only_sig = self._write("sig.jsonl", [sig("NVDA", "Neutral")])
        self.assertEqual(compare.compare(only_sig, st)["by_method"]["stock-signal/four-factor"]["settled"], 1)

    def test_cli(self):
        out, md = os.path.join(self.tmp.name, "c.json"), os.path.join(self.tmp.name, "c.md")
        p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "compare.py"), "--ledger", self.led, "--settled", self.st,
                            "--out-json", out, "--out-md", md], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(out, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["by_method"]["stock-playbook/baseline-bullish"]["hit_count"], "3/3")
        with open(md, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("Pairwise agreement", text)
        self.assertIn("1/2", text)
        bad = os.path.join(self.tmp.name, "bad.jsonl")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{not json\n")
        p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "compare.py"), "--ledger", bad],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
