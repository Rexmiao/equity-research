"""Unit tests for scripts/supply_chain.py (synthetic data only, no network)."""
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import supply_chain as sc  # noqa: E402

RISK = {
    "label": "Assumption",
    "source": "test assumption",
    "dimensions": ["conflict", "export", "policy"],
    "rows": [
        {"country": "AA", "name": "Alpha", "scores": {"conflict": 5, "export": 4, "policy": 3}},   # 4.00
        {"country": "BB", "name": "Beta", "scores": {"conflict": 1, "export": 2, "policy": 3}},    # 2.00
        {"country": "CC", "name": "Gamma", "scores": {"conflict": 3, "export": 3, "policy": 2}},   # 2.6667
    ],
}


def base():
    return {
        "company": {"name": "Synthetic Co", "ticker": "SYN"},
        "sources": [{"id": "S1", "document": "synthetic 10-K", "label": "Reported", "url": "u1", "retrieved": "2026-01-01"},
                    {"id": "S2", "document": "synthetic news", "label": "Third-party", "url": "u2", "retrieved": "2026-01-01"},
                    {"id": "S3", "document": "analyst guess", "label": "Assumption", "url": "n/a", "retrieved": "2026-01-01"}],
        "totals": {"revenue_region": {"value": 200.0, "unit": "USD m", "source": "S1"}},
        "edges": [
            # foundry: weights 1.0 (AA), 0.5 split AA/BB equally, 0.5 (CC)
            {"counterparty": "F1", "role": "foundry", "countries": ["AA"], "level": "high", "sole_source": True, "source": "S1"},
            {"counterparty": "F2", "role": "foundry", "countries": ["AA", "BB"], "level": "medium", "source": "S1"},
            {"counterparty": "F3", "role": "foundry", "countries": ["CC"], "level": "medium", "source": "S2"},
            # revenue: 100/200 BB, 60/200 AA, 40/200 OTHER
            {"counterparty": "Billed BB", "role": "revenue_region", "countries": ["BB"], "amount": 100, "source": "S1"},
            {"counterparty": "Billed AA", "role": "revenue_region", "countries": ["AA"], "amount": 60, "source": "S1"},
            {"counterparty": "Other", "role": "revenue_region", "countries": ["OTHER"], "amount": 40, "source": "S1"},
        ],
        "country_risk": copy.deepcopy(RISK),
    }


class TestFormulas(unittest.TestCase):
    def setUp(self):
        self.res = sc.analyse(base())

    def test_foundry_country_shares(self):
        f = self.res["by_role"]["foundry"]
        self.assertEqual(f["total_weight"], 2.0)
        rows = {c["country"]: c for c in f["countries"]}
        # AA = 1.0 + 0.25 = 1.25 / 2 ; BB = 0.25 / 2 ; CC = 0.5 / 2
        self.assertAlmostEqual(rows["AA"]["share_of_mapped"], 0.625)
        self.assertAlmostEqual(rows["BB"]["share_of_mapped"], 0.125)
        self.assertAlmostEqual(rows["CC"]["share_of_mapped"], 0.25)
        self.assertEqual([c["country"] for c in f["countries"]], ["AA", "CC", "BB"])
        self.assertEqual(f["basis"], "qualitative")
        self.assertIsNone(f["disclosed_coverage"])

    def test_foundry_hhi_and_risk(self):
        f = self.res["by_role"]["foundry"]
        self.assertAlmostEqual(f["hhi_country_upper"], round(0.625**2 + 0.125**2 + 0.25**2, 4))  # 0.46875
        self.assertAlmostEqual(f["hhi_country_lower"], f["hhi_country_upper"])  # no buckets
        self.assertAlmostEqual(f["hhi_counterparty"], round(0.5**2 + 0.25**2 + 0.25**2, 4))   # 0.375
        self.assertAlmostEqual(f["effective_counterparties"], round(1 / 0.375, 2))
        # risk-weighted = .625*4 + .125*2 + .25*(8/3) = 3.41667
        self.assertAlmostEqual(f["risk_weighted_score"], 3.42)
        self.assertAlmostEqual(f["high_risk_share"], 0.625)
        self.assertEqual(f["sole_source"], ["F1"])
        self.assertEqual(self.res["sole_source"]["in_high_risk_countries"], ["F1"])

    def test_revenue_amounts_and_bucket_hhi(self):
        r = self.res["by_role"]["revenue_region"]
        self.assertEqual(r["basis"], "disclosed")
        self.assertAlmostEqual(r["disclosed_coverage"], 1.0)
        rows = {c["country"]: c for c in r["countries"]}
        self.assertAlmostEqual(rows["BB"]["disclosed_share"], 0.5)
        self.assertAlmostEqual(rows["OTHER"]["share_of_mapped"], 0.2)
        self.assertTrue(rows["OTHER"]["bucket"])
        self.assertEqual(rows["OTHER"]["band"], "unscored")
        self.assertAlmostEqual(r["hhi_country_upper"], 0.25 + 0.09 + 0.04)
        self.assertAlmostEqual(r["hhi_country_lower"], 0.25 + 0.09)
        self.assertAlmostEqual(r["unscored_share"], 0.2)
        # scored only: (.5*2 + .3*4) / .8 = 2.75
        self.assertAlmostEqual(r["risk_weighted_score"], 2.75)

    def test_scenario(self):
        s = {x["country"]: x for x in self.res["scenarios"]}
        self.assertEqual(sorted(s), ["AA", "BB", "CC"])  # OTHER bucket not a scenario by default
        aa = {r["role"]: r for r in s["AA"]["roles"]}
        self.assertAlmostEqual(aa["foundry"]["allocated_share_of_mapped"], 0.625)
        self.assertAlmostEqual(aa["foundry"]["upper_bound_located"], 0.75)  # F1 + all of F2
        self.assertAlmostEqual(aa["foundry"]["upper_bound_incl_buckets"], 0.75)  # no buckets in foundry
        self.assertEqual(aa["foundry"]["sole_source_affected"], ["F1"])
        self.assertIsNone(aa["foundry"]["disclosed_share_affected"])
        self.assertAlmostEqual(aa["revenue_region"]["disclosed_share_affected"], 0.3)
        # AA is listed in revenue, so the OTHER residual cannot hide AA
        self.assertAlmostEqual(aa["revenue_region"]["upper_bound_incl_buckets"], 0.3)
        self.assertEqual(aa["revenue_region"]["unlocated_could_be_here"], [])
        self.assertTrue(all(r["hhi_counterparty"] is None for r in [self.res["by_role"]["revenue_region"]]))

    def test_labels_inherited(self):
        e = {x["counterparty"]: x for x in self.res["edges"]}
        self.assertEqual(e["F3"]["label"], "Third-party")
        self.assertEqual(e["F1"]["label"], "Reported")
        self.assertEqual(e["F2"]["split_basis"], "equal split (Assumption)")
        self.assertIn("F2", self.res["assumptions"]["equal_split_edges"])

    def test_forced_label_downgraded(self):
        d = base()
        d["edges"][2]["label"] = "Reported"
        res = sc.analyse(d)
        e = {x["counterparty"]: x for x in res["edges"]}
        self.assertEqual(e["F3"]["label"], "Third-party")
        self.assertTrue(any("Third-party" in w for w in res["warnings"]))

    def test_country_split_and_share(self):
        d = base()
        d["edges"] = [
            {"counterparty": "S", "role": "supplier", "countries": ["AA", "BB"], "share": 0.4,
             "country_split": {"AA": 0.75, "BB": 0.25}, "source": "S1"},
            {"counterparty": "T", "role": "supplier", "countries": ["BB"], "share": 0.1, "source": "S1"},
        ]
        r = sc.analyse(d)["by_role"]["supplier"]
        rows = {c["country"]: c for c in r["countries"]}
        self.assertAlmostEqual(rows["AA"]["disclosed_share"], 0.3)
        self.assertAlmostEqual(rows["BB"]["disclosed_share"], 0.2)
        # coverage 0.5 < 1: the remainder is an UNMAPPED bucket, shares are of the whole role
        self.assertAlmostEqual(rows["AA"]["share_of_mapped"], 0.3)
        self.assertAlmostEqual(rows["UNMAPPED"]["share_of_mapped"], 0.5)
        self.assertAlmostEqual(r["disclosed_coverage"], 0.5)

    def test_mermaid(self):
        m = self.res["mermaid"]
        self.assertTrue(m.startswith("graph LR"))
        self.assertIn('subgraph C0["Alpha (AA), risk 4.00"]', m)   # AA, BB, CC, OTHER -> C0..C3
        self.assertIn("e0_c0 --> CO", m)
        self.assertIn("CO --> e3_c1", m)
        self.assertIn("SOLE", m)
        self.assertIn("class e0_c0", m)

    def test_mermaid_ids_do_not_collide(self):
        d = base()
        d["edges"] = [{"counterparty": "X", "role": "supplier", "countries": ["A-B"], "level": "low", "source": "S1"},
                      {"counterparty": "Y", "role": "supplier", "countries": ["A_B"], "level": "low", "source": "S1"}]
        m = sc.analyse(d)["mermaid"]
        self.assertIn('subgraph C0["A-B, unscored"]', m)
        self.assertIn('subgraph C1["A_B, unscored"]', m)
        self.assertIn("e0_c0", m)
        self.assertIn("e1_c1", m)

    def test_deterministic(self):
        self.assertEqual(json.dumps(sc.analyse(base())), json.dumps(sc.analyse(base())))

    def test_markdown(self):
        md = sc.to_markdown(self.res)
        self.assertIn("```mermaid", md)
        self.assertIn("| Alpha (AA) | 62.5% |", md)


class TestValidation(unittest.TestCase):
    def rejected(self, edge):
        d = base()
        d["edges"].append(edge)
        res = sc.analyse(d)
        self.assertEqual(len(res["rejected_edges"]), 1)
        self.assertEqual(len(res["edges"]), 6)
        return " ".join(res["rejected_edges"][0]["reasons"])

    def test_no_source_rejected(self):
        self.assertIn("citation", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA"], "level": "low"}))

    def test_unknown_source_rejected(self):
        self.assertIn("S9", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA"], "level": "low", "source": "S9"}))

    def test_bad_quantities(self):
        self.assertIn("exactly one", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA"], "source": "S1"}))
        self.assertIn("exactly one", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA"], "share": 0.1, "level": "low", "source": "S1"}))
        self.assertIn("fraction", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA"], "share": 1.5, "source": "S1"}))
        self.assertIn("totals", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA"], "amount": 5, "source": "S1"}))
        self.assertIn("exceeds", self.rejected({"counterparty": "X", "role": "revenue_region", "countries": ["AA"], "amount": 500, "source": "S1"}))
        self.assertIn("level", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA"], "level": "huge", "source": "S1"}))

    def test_bad_countries_and_role(self):
        self.assertIn("countries", self.rejected({"counterparty": "X", "role": "supplier", "countries": [], "level": "low", "source": "S1"}))
        self.assertIn("role", self.rejected({"counterparty": "X", "role": "partner", "countries": ["AA"], "level": "low", "source": "S1"}))
        self.assertIn("country_split", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA", "BB"],
                                                      "country_split": {"AA": 0.5, "BB": 0.4}, "level": "low", "source": "S1"}))

    def test_risk_label_required(self):
        for label in (None, "Reported", "Calculation"):
            d = base()
            d["country_risk"]["label"] = label
            with self.assertRaises(sc.InputError):
                sc.analyse(d)
        d = base()
        d["country_risk"]["source"] = ""
        with self.assertRaises(sc.InputError):
            sc.analyse(d)

    def test_risk_scores_range(self):
        d = base()
        d["country_risk"]["rows"][0]["scores"]["conflict"] = 6
        with self.assertRaises(sc.InputError):
            sc.analyse(d)
        d = base()
        del d["country_risk"]["rows"][0]["scores"]["policy"]
        with self.assertRaises(sc.InputError):
            sc.analyse(d)

    def test_dimension_weights(self):
        d = base()
        d["country_risk"]["dimension_weights"] = {"conflict": 2, "export": 1, "policy": 1}
        res = sc.analyse(d)
        rows = {r["country"]: r for r in res["assumptions"]["country_risk"]["rows"]}
        self.assertAlmostEqual(rows["AA"]["composite"], round((10 + 4 + 3) / 4, 2))

    def test_unscored_country_and_mixed_basis(self):
        d = base()
        d["edges"].append({"counterparty": "Z", "role": "foundry", "countries": ["ZZ"], "share": 0.5, "source": "S1"})
        res = sc.analyse(d)
        f = res["by_role"]["foundry"]
        self.assertEqual(f["basis"], "mixed")
        self.assertAlmostEqual(f["unscored_share"], 0.2)  # 0.5 / 2.5
        self.assertTrue(any("ZZ" in w for w in res["warnings"]))
        self.assertTrue(any("mixes" in w for w in res["warnings"]))

    def test_scenario_without_mapping(self):
        d = base()
        d["scenarios"] = ["QQ", "qq"]          # de-duplicated after case normalising
        res = sc.analyse(d)
        self.assertEqual(len(res["scenarios"]), 1)
        roles = res["scenarios"][0]["roles"]
        # QQ is not located anywhere, but the revenue OTHER residual could contain it
        self.assertEqual([r["role"] for r in roles], ["revenue_region"])
        self.assertEqual(roles[0]["affected"], [])
        self.assertAlmostEqual(roles[0]["allocated_share_of_mapped"], 0.0)
        self.assertAlmostEqual(roles[0]["upper_bound_located"], 0.0)
        self.assertAlmostEqual(roles[0]["upper_bound_incl_buckets"], 0.2)
        d["edges"] = d["edges"][:3]
        self.assertEqual(sc.analyse(d)["scenarios"][0]["roles"], [])

    def test_no_edges(self):
        d = base()
        d["edges"] = []
        res = sc.analyse(d)
        self.assertEqual(res["by_role"], {})
        self.assertEqual(res["sole_source"]["count"], 0)
        self.assertIn("no edge was accepted", res["strict_issues"])

    def test_sole_source_must_be_bool(self):
        for bad in ("false", 1, 0, "yes"):
            self.assertIn("sole_source", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA"],
                                                        "level": "low", "source": "S1", "sole_source": bad}))

    def test_edge_label_checks(self):
        self.assertIn("label", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA"],
                                              "level": "low", "source": "S1", "label": "banana"}))
        d = base()
        d["edges"].append({"counterparty": "Mem", "role": "supplier", "countries": ["AA"], "level": "low",
                           "source": "S3", "label": "Reported"})
        res = sc.analyse(d)
        e = {x["counterparty"]: x for x in res["edges"]}
        self.assertEqual(e["Mem"]["label"], "Assumption")          # cannot be upgraded
        self.assertTrue(any("stronger" in w for w in res["warnings"]))
        self.assertTrue(any("cites only Assumption" in w for w in res["warnings"]))
        self.assertTrue(any("Mem" in s for s in res["strict_issues"]))
        # a weaker explicit label is allowed
        d = base()
        d["edges"][0]["label"] = "Assumption"
        self.assertEqual(sc.analyse(d)["edges"][0]["label"], "Assumption")

    def test_source_needs_document(self):
        d = base()
        d["sources"].append({"id": "Z", "label": "Reported"})
        with self.assertRaises(sc.InputError):
            sc.analyse(d)
        d = base()
        d["sources"].append({"id": "Z", "label": "Reported", "document": "x"})
        self.assertTrue(any("source Z has no url" in w for w in sc.analyse(d)["warnings"]))

    def test_non_string_source_ids_rejected(self):
        self.assertIn("non-empty strings", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA"],
                                                          "level": "low", "source": ["S1", 5, None]}))

    def test_malformed_inputs_raise_input_error(self):
        mutations = [
            lambda d: d.__setitem__("level_weights", [1]),
            lambda d: d["country_risk"]["rows"].append("TW"),
            lambda d: d["country_risk"].__setitem__("dimension_weights", [1]),
            lambda d: d.__setitem__("totals", [1]),
            lambda d: d.__setitem__("elevated_threshold", 4.0),   # must be below high_risk_threshold
        ]
        for m in mutations:
            d = base()
            m(d)
            with self.assertRaises(sc.InputError):
                sc.analyse(d)
        self.assertIn("level", self.rejected({"counterparty": "X", "role": "supplier", "countries": ["AA"],
                                              "level": ["high"], "source": "S1"}))

    def test_third_party_risk_needs_outlet_and_date(self):
        d = base()
        d["country_risk"]["label"] = "Third-party"
        with self.assertRaises(sc.InputError):
            sc.analyse(d)
        d["country_risk"]["outlet"] = "Some Index"
        d["country_risk"]["date"] = "2026-10-01"
        self.assertEqual(sc.analyse(d)["assumptions"]["country_risk"]["outlet"], "Some Index")
        d = base()
        d["country_risk"]["label"] = "Third-party"
        d["country_risk"]["source_id"] = "S2"
        sc.analyse(d)

    def test_zero_split_dropped_and_renormalised(self):
        d = base()
        d["edges"][1]["country_split"] = {"AA": 1.0, "BB": 0.0}
        res = sc.analyse(d)
        self.assertNotIn("BB", {c["country"] for c in res["by_role"]["foundry"]["countries"]})
        bb = {s["country"]: s for s in res["scenarios"]}["BB"]
        self.assertEqual([r["role"] for r in bb["roles"]], ["revenue_region"])
        self.assertNotIn("split 0.00", res["mermaid"])
        d = base()
        d["edges"][1]["country_split"] = {"AA": 0.5009, "BB": 0.5}
        f = sc.analyse(d)["by_role"]["foundry"]
        self.assertAlmostEqual(sum(c["share_of_mapped"] for c in f["countries"]), 1.0, places=3)
        self.assertAlmostEqual(sc.analyse(d)["edges"][1]["split"]["AA"], round(0.5009 / 1.0009, 4))

    def test_duplicate_edge_rejected(self):
        d = base()
        d["edges"].append(dict(d["edges"][0], counterparty="f1 "))
        res = sc.analyse(d)
        self.assertEqual(len(res["rejected_edges"]), 1)
        self.assertIn("duplicate", res["rejected_edges"][0]["reasons"][0])
        self.assertAlmostEqual(res["by_role"]["foundry"]["counterparties"][0]["share_of_mapped"], 0.5)

    def test_partial_disclosed_coverage(self):
        d = base()
        d["edges"] = [{"counterparty": "Customer A", "role": "customer", "countries": ["AA"], "share": 0.3, "source": "S1"}]
        res = sc.analyse(d)
        c = res["by_role"]["customer"]
        rows = {x["country"]: x for x in c["countries"]}
        self.assertAlmostEqual(rows["AA"]["share_of_mapped"], 0.3)
        self.assertAlmostEqual(rows["UNMAPPED"]["share_of_mapped"], 0.7)
        self.assertTrue(rows["UNMAPPED"]["bucket"])
        self.assertAlmostEqual(c["unmapped_remainder"], 0.7)
        self.assertAlmostEqual(c["hhi_country_upper"], 0.58)
        self.assertAlmostEqual(c["hhi_country_lower"], 0.09)
        self.assertAlmostEqual(c["hhi_counterparty"], 0.58)
        self.assertAlmostEqual(c["hhi_counterparty_lower"], 0.09)
        self.assertTrue(any("UNMAPPED" in w for w in res["warnings"]))
        s = res["scenarios"][0]["roles"][0]
        self.assertAlmostEqual(s["allocated_share_of_mapped"], 0.3)
        self.assertAlmostEqual(s["upper_bound_located"], 0.3)
        self.assertAlmostEqual(s["upper_bound_incl_buckets"], 1.0)

    def test_undisclosed_raises_upper_bound(self):
        d = base()
        d["edges"].append({"counterparty": "F4", "role": "foundry", "countries": ["UNDISCLOSED"], "level": "medium", "source": "S1"})
        res = sc.analyse(d)
        aa = {r["role"]: r for r in {s["country"]: s for s in res["scenarios"]}["AA"]["roles"]}["foundry"]
        # W = 2.5; located = F1 + F2 = 1.5; plus F4 0.5 -> 2.0
        self.assertAlmostEqual(aa["upper_bound_located"], 0.6)
        self.assertAlmostEqual(aa["upper_bound_incl_buckets"], 0.8)
        self.assertEqual(aa["unlocated_could_be_here"], ["F4"])

    def test_elevated_threshold(self):
        d = base()
        d["elevated_threshold"] = 2.0
        res = sc.analyse(d)
        rows = {c["country"]: c for c in res["by_role"]["foundry"]["countries"]}
        self.assertEqual(rows["BB"]["band"], "elevated")
        self.assertEqual(res["assumptions"]["elevated_threshold"], 2.0)
        self.assertEqual({c["country"]: c for c in sc.analyse(base())["by_role"]["foundry"]["countries"]}["BB"]["band"], "low")


class TestCLI(unittest.TestCase):
    def run_cli(self, data, *extra):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "in.json")
            md = os.path.join(td, "out.md")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(data, f)
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = sc.main([p, "--out-md", md] + list(extra))
            mdtext = None
            if os.path.exists(md):
                with open(md, encoding="utf-8") as f:
                    mdtext = f.read()
            return code, out.getvalue(), err.getvalue(), mdtext

    def test_ok(self):
        code, out, _, md = self.run_cli(base())
        self.assertEqual(code, 0)
        self.assertIn("by_role", json.loads(out))
        self.assertIn("Scenarios", md)

    def test_strict(self):
        d = base()
        d["edges"].append({"counterparty": "X", "role": "supplier", "countries": ["AA"], "level": "low"})
        code, out, err, md = self.run_cli(d, "--strict")
        self.assertEqual(code, 3)
        self.assertIn("rejected", err)
        self.assertIsNone(md)                         # no files written under a strict failure
        self.assertTrue(json.loads(out)["strict_issues"])
        code, _, _, md = self.run_cli(d)              # without --strict: exit 0, files written
        self.assertEqual(code, 0)
        self.assertIn("Rejected edges", md)

    def test_strict_mixed_basis(self):
        d = base()
        d["edges"].append({"counterparty": "Z", "role": "foundry", "countries": ["ZZ"], "share": 0.5, "source": "S1"})
        code, _, err, _ = self.run_cli(d, "--strict")
        self.assertEqual(code, 3)
        self.assertIn("mixes", err)

    def test_bom_input(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "bom.json")
            with open(p, "w", encoding="utf-8-sig") as f:
                json.dump(base(), f)
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                self.assertEqual(sc.main([p]), 0)

    def test_chart_bad_path_does_not_crash(self):
        with tempfile.TemporaryDirectory() as td:
            bad = os.path.join(td, "missing_dir", "x.png")
            code, out, _, _ = self.run_cli(base(), "--chart", bad)
            self.assertEqual(code, 0)
            msg = json.loads(out)["chart"]
            self.assertTrue(msg.startswith("chart not written") or "matplotlib not available" in msg, msg)

    def test_malformed_cli_exit_2(self):
        d = base()
        d["country_risk"]["rows"].append("TW")
        code, _, err, _ = self.run_cli(d)
        self.assertEqual(code, 2)
        self.assertIn("rows[3]", err)

    def test_input_error(self):
        d = base()
        d["country_risk"]["label"] = "Reported"
        code, _, err, _ = self.run_cli(d)
        self.assertEqual(code, 2)
        self.assertIn("country_risk.label", err)

    def test_scenario_flag(self):
        code, out, _, _ = self.run_cli(base(), "--scenario", "cc")
        self.assertEqual([s["country"] for s in json.loads(out)["scenarios"]], ["CC"])


if __name__ == "__main__":
    unittest.main()
