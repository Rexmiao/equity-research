"""Tests for scripts/risk_diff.py (synthetic data only, no network).

Run:
    python -m unittest discover -s tests -p "test_risk_diff.py"
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import risk_diff as rd  # noqa: E402

BODY_A = ("We sell into competitive markets. Our competitors have greater resources than we do. "
          "Pricing pressure could reduce our margins. If we fail to compete, our revenue could decline.")
BODY_B = ("We rely on a single foundry for wafers. A disruption at that foundry would delay shipments. "
          "We have no long-term capacity guarantees. Alternative suppliers would take years to qualify.")
BODY_C = ("Our stock price is volatile. It may fall for reasons unrelated to our results. "
          "Short sellers and index changes may add to this volatility.")

HTML = f"""<html><body>
<div style="display:none"><ix:header>hidden header ITEM 1A. RISK FACTORS</ix:header></div>
<table><tr><td>ITEM&nbsp;1A.</td><td>Risk Factors</td><td>12</td></tr>
<tr><td>ITEM&nbsp;1B.</td><td>Unresolved Staff Comments</td><td>30</td></tr></table>
<p>See Part I, Item 1A for a discussion of risks.</p>
<div><span style="font-weight:700">ITEM 1A.&nbsp;&nbsp;RISK FACTORS</span></div>
<div><span style="font-style:italic">The risks below are not the only ones we face.</span></div>
<div><span style="font-weight:700">Risk Factors Summary</span></div>
<div>&#8226; Competitive markets could hurt us.</div>
<div><span style="font-weight:700">Economic and Strategic Risks</span></div>
<div><span style="font-weight:700;font-style:italic">The markets in which we sell are highly competitive.</span></div>
<div><span style="font-weight:400">{BODY_A}</span></div>
<div>12</div>
<div>Table of Contents</div>
<div><span style="font-weight:700">Operational Risks</span></div>
<div><span style="font-weight:bold">We depend on third parties to manufacture our products.</span></div>
<div><span>{BODY_B.split(' A disruption')[0]} A disruption at that</span></div>
<div><span>foundry would delay shipments. We have no long-term capacity guarantees. Alternative suppliers would take years to qualify.</span></div>
<p><b>Our stock price is subject to volatility.</b> {BODY_C}</p>
<div><span style="font-weight:700">ITEM 1B.&nbsp;UNRESOLVED STAFF COMMENTS</span></div>
<div>None.</div>
<div><span style="font-weight:700">ITEM 2. PROPERTIES</span></div>
</body></html>"""

TEXT = """PART I
Item 1A. Risk Factors .......... 12
Item 1B. Unresolved Staff Comments .......... 30
Item 1A. Risk Factors
Intro text before the first heading.
## General Risks
## Our markets are highly competitive.
""" + BODY_A + """
## We depend on third parties to manufacture our products.
""" + BODY_B + """
Item 1C. Cybersecurity
Our program...
"""


def write(tmp, name, text):
    p = os.path.join(tmp, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


def rset(*risks):
    return {"source": {"file": "x", "sha256": "0"},
            "risks": [{"id": f"R{i + 1:02d}", "heading": h, "body": b, "category": None} for i, (h, b) in enumerate(risks)]}


class TestExtract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def test_html_skips_toc_and_hidden_header(self):
        r = rd.extract(write(self.tmp, "k.htm", HTML))
        self.assertEqual(r["heading_style_used"], "bold")
        self.assertTrue(r["item_1a"]["start_text"].startswith("ITEM 1A."))
        self.assertIn("ITEM 1B", r["item_1a"]["end_marker"])
        self.assertGreaterEqual(len(r["item_1a"]["candidates"]), 2)  # TOC line + real heading
        self.assertEqual(r["count"], 3)
        heads = [x["heading"] for x in r["risks"]]
        self.assertEqual(heads[0], "The markets in which we sell are highly competitive.")
        self.assertEqual(heads[2], "Our stock price is subject to volatility.")  # inline bold lead-in

    def test_html_categories_preamble_and_furniture(self):
        r = rd.extract(write(self.tmp, "k.htm", HTML))
        cats = [x["category"] for x in r["risks"]]
        self.assertEqual(cats, ["Economic and Strategic Risks", "Operational Risks", "Operational Risks"])
        self.assertIn("Risk Factors Summary", r["preamble"]["text"])
        self.assertNotIn("Table of Contents", r["risks"][0]["body"])
        self.assertNotIn("12", r["risks"][0]["body"].split())
        self.assertEqual(r["risks"][0]["body"], BODY_A)

    def test_page_break_paragraph_is_joined(self):
        r = rd.extract(write(self.tmp, "k.htm", HTML))
        self.assertEqual(r["risks"][1]["body"], BODY_B)
        self.assertEqual(r["risks"][1]["paragraphs"], 1)

    def test_text_with_marked_headings_and_item_1c_end(self):
        r = rd.extract(write(self.tmp, "k.txt", TEXT))
        self.assertEqual(r["heading_style_used"], "marked")
        self.assertEqual(r["count"], 2)
        self.assertEqual(r["risks"][0]["category"], "General Risks")
        self.assertEqual(r["risks"][1]["body"], BODY_B)
        self.assertTrue(r["item_1a"]["end_marker"].startswith("Item 1C"))

    def test_no_item_1a_is_an_error(self):
        with self.assertRaises(rd.InputError):
            rd.extract(write(self.tmp, "k.txt", "Nothing here.\nItem 7. MD&A\n"))

    def test_missing_file(self):
        with self.assertRaises(rd.InputError):
            rd.extract(os.path.join(self.tmp, "missing.htm"))


class TestTextUtils(unittest.TestCase):
    def test_sentence_split_protects_abbreviations(self):
        s = rd.split_sentences("We sell in the U.S. and the U.K. to OEMs. Sales rose. Apple Inc. is a customer.")
        self.assertEqual(s, ["We sell in the U.S. and the U.K. to OEMs.", "Sales rose.", "Apple Inc. is a customer."])

    def test_ratio_hand_values(self):
        self.assertEqual(rd.ratio([], []), 1.0)
        self.assertEqual(rd.ratio(["a"], []), 0.0)
        # a b c d vs a b x d: 3 matches, 2*3/8 = 0.75
        self.assertAlmostEqual(rd.ratio(list("abcd"), list("abxd")), 0.75)

    def test_norm_unifies_quotes_and_dashes(self):
        self.assertEqual(rd.norm("AMD’s – deferred‑payment\xa0 x"), "AMD's - deferred-payment x")


class TestDiff(unittest.TestCase):
    def test_classification(self):
        added = (" A new export rule now requires licenses for our products. Shipments to several customers"
                 " were paused while we applied. We recorded inventory charges as a result.")
        prior = rset(("Markets are competitive.", BODY_A),
                     ("We depend on a foundry.", BODY_B),
                     ("Our stock price is volatile.", BODY_C),
                     ("We may not complete the acquisition of Foo.", "Closing requires approvals. It may not close."))
        current = rset(("Markets are competitive.", BODY_A),                      # unchanged
                       ("We depend on a foundry.", BODY_B + added),               # modified
                       ("Our stock price is volatile.", BODY_C.replace("may add", "can add")),  # minor
                       ("We may have to pay under guarantees.",
                        "We guarantee partner leases. Partners may default. We would have to pay."))  # new
        d = rd.diff(prior, current)
        st = {i["current_id"] or i["prior_id"]: i["status"] for i in d["items"]}
        self.assertEqual(st["R01"], "unchanged")
        self.assertEqual(d["items"][1]["status"], "substantially modified")
        self.assertEqual(d["items"][2]["status"], "minor edit")
        self.assertEqual(d["items"][3]["status"], "new")
        self.assertEqual(d["items"][4]["status"], "removed")
        self.assertEqual(d["items"][4]["prior_id"], "R04")
        self.assertEqual([s["sentence"] for s in d["items"][1]["added_sentences"]], rd.split_sentences(added))
        self.assertEqual(len(d["items"][1]["added_sentences"]), 3)
        self.assertEqual(d["items"][1]["removed_sentences"], [])
        self.assertEqual(d["counts"], {"new": 1, "substantially modified": 1, "minor edit": 1, "unchanged": 1, "removed": 1})

    def test_score_formula(self):
        # identical heading (1.0); body a b c d vs a b x d = 0.75 -> 0.35 + 0.65 * 0.75 = 0.8375
        d = rd.diff(rset(("Same heading here.", "a b c d")), rset(("Same heading here.", "a b x d")))
        it = d["items"][0]
        self.assertAlmostEqual(it["score"], round(0.35 + 0.65 * 0.75, 3))
        self.assertEqual(it["status"], "substantially modified")

    def test_heading_only_match_when_body_rewritten(self):
        prior = rset(("The markets are highly competitive.", "alpha beta gamma delta epsilon zeta eta theta"))
        current = rset(("The markets are highly competitive.", "one two three four five six seven eight"))
        it = rd.diff(prior, current)["items"][0]
        self.assertEqual(it["status"], "substantially modified")
        self.assertTrue(it["matched_on_heading_only"])
        self.assertLess(it["score"], rd.MATCH_MIN)
        # a different heading with a rewritten body is new + removed
        d3 = rd.diff(rset(("The markets are highly competitive.", "alpha beta gamma delta epsilon zeta eta theta")),
                     rset(("Markets are very competitive for us now.", "one two three four five six seven eight")))
        self.assertEqual([i["status"] for i in d3["items"]], ["new", "removed"])

    def test_reorganised_hint(self):
        s1 = "Export rules limit our sales to some customers in China."
        s2 = "Licenses may be delayed or denied by the government."
        p1 = f"{s1} Tariffs could rise on imported parts. Retaliation could follow quickly."
        p2 = f"{s2} Compliance costs keep growing every year. Audits take management time."
        prior = rset(("Government actions may hurt us.", p1), ("Licensing is uncertain.", p2))
        current = rset(("Government actions may hurt us.", p1), ("Licensing is uncertain.", p2),
                       ("Export controls restrict our China business.", f"{s1} {s2}"))
        d = rd.diff(prior, current)
        new = [i for i in d["items"] if i["status"] == "new"]
        self.assertEqual([i["current_id"] for i in new], ["R03"])
        self.assertTrue(new[0]["possibly_reorganised"])
        fe = new[0]["sentences_found_in_prior"]
        self.assertEqual((fe["found"], fe["sentences"], fe["share"]), (2, 2, 1.0))
        self.assertEqual(sorted(w["id"] for w in fe["where"]), ["R01", "R02"])

    def test_one_to_one_matching(self):
        prior = rset(("Competition is intense.", BODY_A))
        current = rset(("Competition is intense.", BODY_A), ("Competition is intense.", BODY_A + " More."))
        d = rd.diff(prior, current)
        self.assertEqual([i["status"] for i in d["items"]], ["unchanged", "new"])

    def test_bad_inputs(self):
        with self.assertRaises(rd.InputError):
            rd.diff({"x": 1}, rset())
        with self.assertRaises(rd.InputError):
            rd.diff(rset(), rset(), match_min=0.95, minor_min=0.9)

    def test_deterministic(self):
        prior = rset(("A risk.", BODY_A), ("B risk.", BODY_B))
        current = rset(("B risk.", BODY_B), ("A risk.", BODY_A))
        self.assertEqual(json.dumps(rd.diff(prior, current)), json.dumps(rd.diff(prior, current)))


def spec(**kw):
    s = {"company": "TestCo", "baseline": {"ebitda": 1000.0, "period": "TTM"}, "risks": [
        {"id": "A", "method": "revenue_at_risk", "horizon": "annual_run_rate", "revenue_base": 2000.0,
         "revenue_at_risk_pct": {"low": 0.01, "base": 0.05, "high": 0.10}, "contribution_margin": 0.40},
        {"id": "B", "method": "direct_cost", "horizon": "one_off", "cost": {"low": 0, "base": 10, "high": 50}}]}
    s.update(kw)
    return s


class TestScenario(unittest.TestCase):
    def test_hand_computed(self):
        r = rd.scenario(spec())
        a, b = r["risks"]
        # A: 2000 x 1% x 40% = 8; 2000 x 5% x 40% = 40; 2000 x 10% x 40% = 80
        self.assertEqual(a["ebitda_impact"], {"low": -8.0, "base": -40.0, "high": -80.0})
        self.assertAlmostEqual(a["pct_of_baseline"]["base"], -0.04)
        self.assertEqual(b["ebitda_impact"], {"low": 0.0, "base": -10.0, "high": -50.0})
        self.assertEqual(r["stacked_total"]["ebitda_impact"], {"low": -8.0, "base": -50.0, "high": -130.0})
        self.assertEqual(r["stacked_total"]["pro_forma_ebitda"], {"low": 992.0, "base": 950.0, "high": 870.0})
        self.assertAlmostEqual(r["stacked_total"]["pct_of_baseline"]["high"], -0.13)
        self.assertNotIn("user_weighted_impact", r["stacked_total"])
        self.assertFalse(str(b["ebitda_impact"]["low"]).startswith("-"))  # no negative zero

    def test_baseline_from_components(self):
        b = {"operating_income": {"terms": [{"label": "FY", "val": 3694}, {"label": "-9M", "val": -1942},
                                            {"label": "9M", "val": 6298}]},
             "d_and_a": [{"name": "D&A", "terms": [{"val": 750}, {"val": -556}, {"val": 666}]},
                         {"name": "Amort", "val": 2186}]}
        r = rd.scenario(spec(baseline=b))
        self.assertEqual(r["baseline"]["ebitda"], 8050 + 860 + 2186)
        self.assertTrue(r["baseline"]["how"].startswith("Calculation"))

    def test_user_weights(self):
        r = rd.scenario(spec(weights={"low": 0.25, "base": 0.5, "high": 0.25}))
        # A: 0.25 x -8 + 0.5 x -40 + 0.25 x -80 = -42 ; total: 0.25 x -8 + 0.5 x -50 + 0.25 x -130 = -59.5
        self.assertAlmostEqual(r["risks"][0]["user_weighted_impact"], -42.0)
        self.assertAlmostEqual(r["stacked_total"]["user_weighted_impact"], -59.5)

    def test_revenue_base_default_from_baseline(self):
        s = spec()
        s["baseline"]["revenue"] = 4000.0
        del s["risks"][0]["revenue_base"]
        self.assertEqual(rd.scenario(s)["risks"][0]["ebitda_impact"]["base"], -80.0)

    def test_nonpositive_baseline(self):
        s = spec()
        s["baseline"]["ebitda"] = -5.0
        r = rd.scenario(s)
        self.assertIsNone(r["risks"][0]["pct_of_baseline"]["base"])
        self.assertTrue(r["warnings"])

    def test_validation(self):
        bad = []
        s = spec(); s["risks"][0]["revenue_at_risk_pct"] = {"low": 0.2, "base": 0.1, "high": 0.3}; bad.append(s)
        s = spec(); s["risks"][0]["contribution_margin"] = 1.5; bad.append(s)
        s = spec(); s["risks"][1]["cost"] = {"low": -1, "base": 0, "high": 1}; bad.append(s)
        s = spec(); s["risks"][1]["method"] = "probability"; bad.append(s)
        s = spec(); s["risks"][1]["id"] = "A"; bad.append(s)
        s = spec(weights={"low": 0.5, "base": 0.5, "high": 0.5}); bad.append(s)
        s = spec(); s["baseline"] = {"operating_income": 10}; bad.append(s)
        s = spec(); s["baseline"] = {"ebitda": 1, "operating_income": 1, "d_and_a": 1}; bad.append(s)
        s = spec(); s["risks"][1]["cost"] = {"low": 0, "base": 1}; bad.append(s)
        s = spec(); s["risks"] = []; bad.append(s)
        s = spec(); s["risks"][0]["revenue_at_risk_pct"] = {"low": "1%", "base": 0.1, "high": 0.3}; bad.append(s)
        s = spec(); s["risks"][1]["cost"] = float("inf"); bad.append(s)                      # scalar Infinity
        s = spec(); s["risks"][0]["contribution_margin"] = float("nan"); bad.append(s)       # scalar NaN
        s = spec(); s["baseline"] = {"ebitda": 100, "d_and_a": 50}; bad.append(s)             # d_and_a ignored
        s = spec(); del s["risks"][0]["horizon"]; bad.append(s)
        s = spec(); s["risks"][1]["horizon"] = "quarterly"; bad.append(s)
        for i, s in enumerate(bad):
            with self.subTest(i=i):
                with self.assertRaises(rd.InputError):
                    rd.scenario(s)


    def test_nan_scalar_message_says_finite(self):
        s = spec(); s["risks"][0]["contribution_margin"] = float("nan")
        with self.assertRaises(rd.InputError) as cm:
            rd.scenario(s)
        self.assertIn("finite", str(cm.exception))

    def test_totals_by_horizon(self):
        r = rd.scenario(spec())
        byh = r["stacked_total_by_horizon"]
        self.assertEqual(byh["annual_run_rate"]["ebitda_impact"], {"low": -8.0, "base": -40.0, "high": -80.0})
        self.assertEqual(byh["one_off"]["ebitda_impact"], {"low": 0.0, "base": -10.0, "high": -50.0})
        self.assertEqual(byh["one_off"]["ids"], ["B"])
        self.assertTrue(any("run-rate" in w for w in r["warnings"]))
        md = rd.md_scenario(r)
        self.assertIn("| Subtotal annual_run_rate | A |", md)
        self.assertIn("| Subtotal one_off | B |", md)
        self.assertIn("low-impact", md)
        self.assertIn("high-impact", md)

    def test_small_baseline_warns_and_small_amounts_print(self):
        r = rd.scenario(spec())  # baseline 1000: looks like millions
        self.assertTrue(any("not millions" in w for w in r["warnings"]))
        md = rd.md_scenario(r)
        self.assertNotIn("| -0 |", md)
        self.assertIn("-<1", md)
        self.assertEqual(rd._m(-0.3e6), "-<1")
        self.assertEqual(rd._m(0.0), "0")
        self.assertEqual(rd._m(-2.5e9), "-2,500")

    def test_currency_label(self):
        s = spec(currency="EUR")
        s["baseline"]["ebitda"] = 5e9
        md = rd.md_scenario(rd.scenario(s))
        self.assertIn("EUR millions", md)
        self.assertIn("Low EUR m", md)
        self.assertNotIn("$", md)


class TestReviewFixes(unittest.TestCase):
    def test_long_body_with_new_passage_is_not_unchanged(self):
        filler = " ".join(f"Sentence number {i} describes an ordinary operating risk in plain words." for i in range(100))
        added = (" A new license rule now applies to our accelerators. We recorded an $800 million charge."
                 " Further charges are possible.")
        d = rd.diff(rset(("A long risk heading.", filler)), rset(("A long risk heading.", filler + added)))
        it = d["items"][0]
        self.assertGreaterEqual(it["score"], rd.UNCHANGED_MIN)  # the score alone would say unchanged
        self.assertEqual(it["status"], "minor edit")
        self.assertEqual(it["status_reason"], "sentence-level change")
        self.assertEqual(len(it["added_sentences"]), 3)
        self.assertIn("sentence-level change", rd.md_diff(d))
        # identical text stays unchanged and still carries empty sentence lists
        d2 = rd.diff(rset(("A long risk heading.", filler)), rset(("A long risk heading.", filler)))
        self.assertEqual(d2["items"][0]["status"], "unchanged")
        self.assertEqual(d2["items"][0]["added_sentences"], [])

    def test_wrapped_bold_heading_is_joined(self):
        html_doc = ("<html><body><div><b>ITEM 1A. RISK FACTORS</b></div>"
                    "<div><b>Operational Risks</b></div>"
                    "<div><b>We may be unable to protect</b></div><div><b>our intellectual property rights.</b></div>"
                    f"<div>{BODY_A}</div>"
                    "<div><b>We depend on third parties to manufacture our products.</b></div>"
                    f"<div>{BODY_B}</div>"
                    "<div><b>Our stock price is subject to volatility.</b></div>"
                    f"<div>{BODY_C}</div>"
                    "<div><b>ITEM 1B. UNRESOLVED STAFF COMMENTS</b></div></body></html>")
        r = rd.extract(write(tempfile.mkdtemp(), "w.htm", html_doc))
        self.assertEqual(r["count"], 3)
        self.assertEqual(r["risks"][0]["heading"], "We may be unable to protect our intellectual property rights.")
        self.assertEqual([x["category"] for x in r["risks"]], ["Operational Risks"] * 3)

    def test_bom_inputs(self):
        tmp = tempfile.mkdtemp()
        p = os.path.join(tmp, "bom.json")
        with open(p, "w", encoding="utf-8-sig") as f:
            f.write(json.dumps(spec()))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(rd.main(["scenario", p]), 0)
        t = os.path.join(tmp, "bom.txt")
        with open(t, "w", encoding="utf-8-sig") as f:
            f.write(TEXT.replace("PART I\n", ""))
        r = rd.extract(t)
        self.assertEqual(r["count"], 2)
        self.assertEqual(r["item_1a"]["candidates"][0]["text"][:7], "Item 1A")

    def test_abbreviation_ending_a_sentence(self):
        self.assertEqual(rd.split_sentences("Most of our sales are outside the U.S. We expect tariffs to rise."),
                         ["Most of our sales are outside the U.S.", "We expect tariffs to rise."])
        # not a common opener: kept together (documented limit)
        self.assertEqual(len(rd.split_sentences("Sales are outside the U.S. Tariffs could rise.")), 1)

    def test_new_risk_below_floor_has_no_fake_zero(self):
        d = rd.diff(rset(("Markets are competitive.", BODY_A)),
                    rset(("Markets are competitive.", BODY_A),
                         ("Zebra quokka.", "Xylophones yodel zestfully quietly.")))
        new = [i for i in d["items"] if i["status"] == "new"][0]
        self.assertIsNone(new["best_prior_score"])
        self.assertIn("0.30", new["best_prior_note"])
        self.assertIn("none >= 0.30", rd.md_diff(d))


class TestCli(unittest.TestCase):
    def test_end_to_end_with_markdown(self):
        tmp = tempfile.mkdtemp()
        prior = write(tmp, "p.txt", TEXT)
        cur = write(tmp, "c.txt", TEXT.replace("Alternative suppliers would take years to qualify.",
                                               "Alternative suppliers would take years to qualify. New tariffs apply."))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(rd.main(["extract", prior, "--out", os.path.join(tmp, "p.json")]), 0)
            self.assertEqual(rd.main(["extract", cur, "--out", os.path.join(tmp, "c.json"), "--out-md", os.path.join(tmp, "c.md")]), 0)
            self.assertEqual(rd.main(["diff", os.path.join(tmp, "p.json"), os.path.join(tmp, "c.json"),
                                      "--out-md", os.path.join(tmp, "d.md")]), 0)
            sp = write(tmp, "s.json", json.dumps(spec()))
            self.assertEqual(rd.main(["scenario", sp, "--out-md", os.path.join(tmp, "s.md")]), 0)
        with open(os.path.join(tmp, "d.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("New tariffs apply.", md)
        with open(os.path.join(tmp, "s.md"), encoding="utf-8") as f:
            self.assertIn("| Total |", f.read())

    def test_error_exit_code(self):
        tmp = tempfile.mkdtemp()
        sp = write(tmp, "s.json", "{not json")
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(rd.main(["scenario", sp]), 2)
        self.assertIn("invalid JSON", err.getvalue())


if __name__ == "__main__":
    unittest.main()
