"""Unit tests for scripts/journal_review.py. Synthetic data only; no network."""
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
import journal_review as jr  # noqa: E402

T0 = dt.datetime(2026, 11, 2, 9, 30)


def tr(tid, side, entry, exit_, qty=10, fees=0.0, start_min=0, hold=10, stop=None, target=None,
       setup="s", symbol="AAA"):
    et = T0 + dt.timedelta(minutes=start_min)
    return {"trade_id": tid, "symbol": symbol, "side": side, "entry_time": et, "entry_price": entry,
            "exit_time": et + dt.timedelta(minutes=hold), "exit_price": exit_, "quantity": qty, "fees": fees,
            "setup": setup, "planned_stop": stop, "planned_target": target, "notes": "", "currency": "USD"}


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


class Formulas(unittest.TestCase):
    def test_wilson_known_values(self):
        lo, hi = jr.wilson(7, 10)
        self.assertAlmostEqual(lo, 0.39678, places=4)
        self.assertAlmostEqual(hi, 0.89221, places=4)
        self.assertEqual(jr.wilson(0, 0), (None, None))
        lo, hi = jr.wilson(0, 5)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.43448, places=4)

    def test_long_trade_pnl_and_r(self):
        t = jr.compute_trade(tr("a", "long", 100, 104, qty=10, fees=2, stop=98, target=106), 0.1)
        self.assertAlmostEqual(t["gross_pnl"], 40)
        self.assertAlmostEqual(t["net_pnl"], 38)
        self.assertAlmostEqual(t["r"], 1.9)          # 38 / (2 * 10)
        self.assertAlmostEqual(t["capture"], 4 / 6)
        self.assertFalse(t["stop_breach"])
        self.assertEqual(t["outcome"], "win")

    def test_short_trade_stop_breach(self):
        t = jr.compute_trade(tr("b", "short", 50, 52.5, qty=100, stop=51, target=48), 0.1)
        self.assertAlmostEqual(t["net_pnl"], -250)
        self.assertAlmostEqual(t["r"], -2.5)         # -250 / (1 * 100)
        self.assertAlmostEqual(t["stop_overshoot"], 1.5)
        self.assertTrue(t["stop_breach"])

    def test_stop_within_tolerance_and_wrong_side(self):
        t = jr.compute_trade(tr("c", "long", 100, 97.9, stop=98), 0.1)  # overshoot 0.05R
        self.assertFalse(t["stop_breach"])
        t = jr.compute_trade(tr("d", "long", 100, 99, stop=101), 0.1)   # stop above a long entry
        self.assertFalse(t["stop_valid"])
        self.assertIsNone(t["r"])

    def test_block_profit_factor_expectancy(self):
        trades = [jr.compute_trade(tr(str(i), "long", 100, 100 + x / 10, qty=10), 0.1)
                  for i, x in enumerate([100, -50, 30, -20])]
        b = jr.block(trades)
        self.assertAlmostEqual(b["profit_factor"], 130 / 70, places=3)
        self.assertAlmostEqual(b["mean_pnl"], 15.0)
        self.assertAlmostEqual(b["payoff_ratio"], 65 / 35, places=3)
        self.assertEqual((b["wins"], b["losses"]), (2, 2))
        self.assertAlmostEqual(b["win_rate"], 0.5)

    def test_no_losses_profit_factor_null(self):
        trades = [jr.compute_trade(tr("a", "long", 10, 11), 0.1)]
        self.assertIsNone(jr.block(trades)["profit_factor"])

    def test_scratch_is_not_a_win(self):
        t = jr.compute_trade(tr("a", "long", 10, 10), 0.1)
        self.assertEqual(t["outcome"], "scratch")
        t = jr.compute_trade(tr("a", "long", 10, 10, fees=1), 0.1)
        self.assertEqual(t["outcome"], "loss")

    def test_hold_buckets(self):
        self.assertEqual(jr.hold_bucket(4.9), "<5m")
        self.assertEqual(jr.hold_bucket(5), "5-30m")
        self.assertEqual(jr.hold_bucket(119), "30m-2h")
        self.assertEqual(jr.hold_bucket(1440), "1-5d")
        self.assertEqual(jr.hold_bucket(99999), ">5d")

    def test_spearman(self):
        self.assertAlmostEqual(jr.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(jr.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)

    def test_bootstrap_deterministic(self):
        import random
        v = [1.0, -2.0, 3.0, 0.5, -1.0, 2.0]
        a = jr.boot_mean_ci(v, 500, random.Random(1))
        b = jr.boot_mean_ci(v, 500, random.Random(1))
        self.assertEqual(a, b)
        self.assertLess(a[0], sum(v) / len(v))
        self.assertGreater(a[1], sum(v) / len(v))


class Sequence(unittest.TestCase):
    def test_streaks_drawdown_prior(self):
        pnl = [10, 20, -5, -5, -5, 30]
        trades = [tr(str(i), "long", 100, 100 + x / 10, start_min=i * 60, hold=10) for i, x in enumerate(pnl)]
        res = jr.analyze(trades, {"bootstrap": 0, "min_group": 1})
        st = res["streaks"]
        self.assertEqual(st["longest_win_streak"], 2)
        self.assertEqual(st["longest_loss_streak"], 3)
        self.assertEqual(st["current"], {"type": "win", "length": 1})
        self.assertAlmostEqual(res["summary"]["max_drawdown"], 15.0)
        self.assertEqual(st["after_loss"]["n"], 3)
        self.assertAlmostEqual(st["after_loss"]["win_rate"], 1 / 3, places=4)
        self.assertTrue(any("fragile" in w for w in res["warnings"]))

    def test_prior_uses_exit_before_entry(self):
        a = tr("a", "long", 100, 99, start_min=0, hold=60)     # exits 10:30
        b = tr("b", "long", 100, 101, start_min=10, hold=5)    # enters 9:40, exits 9:45
        c = tr("c", "long", 100, 101, start_min=65, hold=5)    # enters 10:35
        jr.annotate([a, b, c], 0.1)
        self.assertIsNone(a["prior"])
        self.assertIsNone(b["prior"])           # a has not closed when b enters
        self.assertIs(c["prior"], a)            # latest exit before 10:35 is a (10:30)
        self.assertAlmostEqual(c["gap_min"], 5)
        self.assertEqual(c["day_ordinal"], 3)

    def test_groups_small_not_interpreted(self):
        trades = [tr(str(i), "long", 100, 101 if i % 2 else 99, start_min=i * 30, setup="A" if i < 12 else "B")
                  for i in range(15)]
        res = jr.analyze(trades, {"bootstrap": 0})
        rows = {g["group"]: g for g in res["groups"]["setup"]}
        self.assertTrue(rows["A"]["interpreted"])
        self.assertFalse(rows["B"]["interpreted"])
        self.assertEqual(rows["B"]["n"], 3)
        for x in res["loser_profile"]:
            self.assertGreaterEqual(x["n"], 10)


class Patterns(unittest.TestCase):
    def build(self, loser_hold, winner_hold, n=12):
        out, m = [], 0
        for i in range(n):
            out.append(tr(f"w{i}", "long", 100, 101, start_min=m, hold=winner_hold, stop=99, target=102))
            m += winner_hold + 120
            out.append(tr(f"l{i}", "long", 100, 99, start_min=m, hold=loser_hold, stop=99, target=102))
            m += loser_hold + 120
        return out

    def test_disposition_flagged_and_not(self):
        res = jr.analyze(self.build(60, 10), {"bootstrap": 300})
        d = {p["check"]: p for p in res["patterns"]}["disposition_effect"]
        self.assertEqual(d["status"], "pattern_consistent")
        self.assertAlmostEqual(d["evidence"]["ratio_of_medians"], 6.0)
        self.assertIn("Pattern consistent with", d["statement"])
        res = jr.analyze(self.build(10, 10), {"bootstrap": 300})
        d = {p["check"]: p for p in res["patterns"]}["disposition_effect"]
        self.assertEqual(d["status"], "not_observed")

    def test_insufficient_sample(self):
        res = jr.analyze(self.build(60, 10, n=4), {"bootstrap": 100})
        for p in res["patterns"]:
            self.assertEqual(p["status"], "insufficient_data", p["check"])

    def test_targets_capture(self):
        res = jr.analyze(self.build(10, 10), {"bootstrap": 0})
        t = {p["check"]: p for p in res["patterns"]}["winners_cut_early"]
        self.assertAlmostEqual(t["evidence"]["median_capture"], 0.5)   # 1 of 2 points
        self.assertEqual(t["status"], "pattern_consistent")

    def test_revenge_window(self):
        trades, m = [], 0
        for i in range(12):
            trades.append(tr(f"l{i}", "long", 100, 99, start_min=m, hold=10))      # loss
            trades.append(tr(f"r{i}", "long", 100, 99.5, start_min=m + 15, hold=5))  # 5 min later, loss
            trades.append(tr(f"g{i}", "long", 100, 101, start_min=m + 120, hold=10))  # 100 min later, win
            m += 300
        res = jr.analyze(trades, {"bootstrap": 200, "revenge_minutes": 30})
        r = {p["check"]: p for p in res["patterns"]}["revenge_trading"]
        # r-trades follow a loss by 5 min; l-trades follow a win by ~170 min; g follow a loss by 105 min
        self.assertEqual(r["n"], 12)
        self.assertEqual(r["status"], "pattern_consistent")
        self.assertEqual(r["evidence"]["quick_after_loss"]["win_rate"], 0.0)


class ReviewFixes(unittest.TestCase):
    """Regression tests for the review findings (v1.1)."""

    def null_journal(self, seed, n=300):
        """Outcomes independent of everything: nothing planted."""
        import random
        rng = random.Random(seed)
        out, t = [], dt.datetime(2026, 5, 4, 9, 35)
        for i in range(n):
            if t.hour >= 15:
                t = dt.datetime.combine(t.date() + dt.timedelta(days=1), dt.time(9, 35))
            win = rng.random() < 0.45
            hold = rng.randint(5, 40)
            mv = rng.uniform(0.2, 1.5) * (1 if win else -1)
            out.append({"trade_id": f"N{i}", "symbol": "NUL", "side": "long", "entry_time": t,
                        "entry_price": 100.0, "exit_time": t + dt.timedelta(minutes=hold),
                        "exit_price": 100.0 + mv, "quantity": 100, "fees": 0.0, "setup": "s",
                        "planned_stop": 99.0, "planned_target": 102.0, "notes": "", "currency": "USD"})
            t = t + dt.timedelta(minutes=hold + rng.choice([2, 5, 10, 20, 45, 60]))
        return out

    def test_null_journals_rarely_flag_revenge_or_overtrading(self):
        flagged = {"revenge_trading": 0, "overtrading": 0}
        for seed in range(12):
            res = jr.analyze(self.null_journal(seed), {"bootstrap": 300})
            for c in flagged:
                if c in res["patterns_consistent"]:
                    flagged[c] += 1
            for x in res["patterns"]:
                self.assertIn(x["status"], jr.STATUSES)
        self.assertLessEqual(flagged["revenge_trading"], 2, flagged)
        self.assertLessEqual(flagged["overtrading"], 2, flagged)

    def test_within_noise_status(self):
        st, pre = jr.decide("x", True, False)
        self.assertEqual(st, "within_noise")
        self.assertEqual(jr.decide("x", True, True)[0], "pattern_consistent")
        self.assertEqual(jr.decide("x", False, True)[0], "not_observed")
        self.assertEqual(jr.decide("x", True, None)[0], "insufficient_data")

    def test_bootstrap_off_disposition_not_reported_absent(self):
        res = jr.analyze(Patterns().build(60, 10), {"bootstrap": 0})
        d = {p["check"]: p for p in res["patterns"]}["disposition_effect"]
        self.assertEqual(d["status"], "insufficient_data")
        self.assertNotIn("No pattern", d["statement"])
        with self.assertRaises(jr.InputError):
            jr.analyze(Patterns().build(60, 10), {"bootstrap": 5})

    def test_nan_inf_parameters_refused(self):
        for k, v in [("stop_tolerance", float("nan")), ("revenge_minutes", float("inf")),
                     ("size_up", float("nan")), ("target_tolerance", 1.0)]:
            with self.assertRaises(jr.InputError, msg=k):
                jr.analyze(Patterns().build(60, 10), {"bootstrap": 0, k: v})

    def test_empty_comparison_set_does_not_crash(self):
        trades = [tr(f"l{i}", "long", 100, 99, start_min=i * 2, hold=1) for i in range(12)]
        res = jr.analyze(trades, {"bootstrap": 0})
        r = {p["check"]: p for p in res["patterns"]}["revenge_trading"]
        self.assertEqual(r["status"], "insufficient_data")
        self.assertIn("too few comparison trades", r["evidence"]["reason"])

    def test_same_timestamp_no_mutual_prior(self):
        a = tr("a", "long", 100, 99, start_min=0, hold=0)
        b = tr("b", "long", 100, 101, start_min=0, hold=0)
        jr.annotate([a, b], 0.1)
        first, second = sorted([a, b], key=lambda t: t["seq"])
        self.assertIsNone(first["prior"])
        self.assertIs(second["prior"], first)

    def test_date_only_skips_time_checks(self):
        trades = []
        d0 = dt.datetime(2026, 1, 5)
        for i in range(60):
            e = d0 + dt.timedelta(days=i)
            trades.append({"trade_id": str(i), "symbol": "X", "side": "long", "entry_time": e,
                           "entry_price": 100, "exit_time": e + dt.timedelta(days=1 + i % 3),
                           "exit_price": 101 if i % 2 else 99, "quantity": 1, "fees": 0.0, "setup": "s",
                           "planned_stop": None, "planned_target": None, "notes": "", "currency": None})
        res = jr.analyze(trades, {"bootstrap": 0})
        st = {p["check"]: p["status"] for p in res["patterns"]}
        self.assertEqual(st["revenge_trading"], "insufficient_data")
        self.assertEqual(st["disposition_effect"], "insufficient_data")
        self.assertTrue(res["parameters"]["date_only"])

    def test_target_tolerance(self):
        trades = [tr(f"w{i}", "long", 100, 101.95, start_min=i * 60, stop=99, target=102) for i in range(12)]
        res = jr.analyze(trades, {"bootstrap": 0})
        t = {p["check"]: p for p in res["patterns"]}["winners_cut_early"]
        self.assertAlmostEqual(t["evidence"]["share_reaching_target"], 1.0)
        res = jr.analyze([dict(x) for x in trades], {"bootstrap": 0, "target_tolerance": 0.0})
        t = {p["check"]: p for p in res["patterns"]}["winners_cut_early"]
        self.assertAlmostEqual(t["evidence"]["share_reaching_target"], 0.0)

    def test_extra_loss_beyond_stop_positive(self):
        trades = [tr(f"l{i}", "long", 100, 97, start_min=i * 60, stop=99) for i in range(12)]
        res = jr.analyze(trades, {"bootstrap": 0})
        s = {p["check"]: p for p in res["patterns"]}["stop_discipline"]
        self.assertAlmostEqual(s["evidence"]["extra_loss_beyond_stop"], 12 * 2 * 10)

    def test_percentile_ci_symmetric(self):
        lo, hi = jr.percentile_ci(list(range(1, 2001)))
        self.assertEqual((lo, hi), (50, 1950))
        self.assertEqual(jr.percentile_ci(list(range(19))), (None, None))

    def test_loser_profile_info(self):
        res = jr.analyze(jr.make_synthetic(20261129, 300), {"bootstrap": 0})
        info = res["loser_profile_info"]
        self.assertEqual(res["loser_profile_truncated"], info["truncated"])
        self.assertLessEqual(len(res["loser_profile"]), 10)
        self.assertGreaterEqual(info["groups_tested"], info["groups_above_overall"])


class Fills(unittest.TestCase):
    def f(self, side, minute, price, qty, fees=0.0, sym="XYZ"):
        return {"fill_id": f"{side}{minute}", "symbol": sym, "side": side, "time": T0 + dt.timedelta(minutes=minute),
                "price": price, "quantity": qty, "fees": fees, "setup": "s", "planned_stop": None,
                "planned_target": None, "currency": None, "row": minute}

    def test_episode_and_lot_fifo(self):
        fills = [self.f("buy", 0, 10, 100, 1), self.f("buy", 1, 12, 100, 1),
                 self.f("sell", 2, 13, 150, 1.5), self.f("sell", 3, 11, 50, 0.5)]
        ep, open_ = jr.fills_to_trades(fills, "episode")
        self.assertEqual(len(ep), 1)
        self.assertEqual(open_, [])
        t = jr.compute_trade(ep[0], 0.1)
        self.assertAlmostEqual(t["entry_price"], 11.0)
        self.assertAlmostEqual(t["exit_price"], 12.5)
        self.assertAlmostEqual(t["quantity"], 200)
        self.assertAlmostEqual(t["gross_pnl"], 300)
        self.assertAlmostEqual(t["fees"], 4.0)
        lots, _ = jr.fills_to_trades(fills, "lot")
        pnl = [round(jr.compute_trade(x, 0.1)["gross_pnl"], 6) for x in lots]
        self.assertEqual(pnl, [300.0, 50.0, -50.0])
        self.assertAlmostEqual(sum(x["fees"] for x in lots), 4.0)

    def test_flip_and_open_position(self):
        fills = [self.f("buy", 0, 10, 100), self.f("sell", 1, 12, 150), self.f("buy", 2, 11, 50),
                 self.f("buy", 3, 20, 5, sym="OPN")]
        ep, open_ = jr.fills_to_trades(fills, "episode")
        ep = [jr.compute_trade(x, 0.1) for x in ep]
        self.assertEqual([x["side"] for x in ep], ["long", "short"])
        self.assertAlmostEqual(ep[0]["gross_pnl"], 200)
        self.assertAlmostEqual(ep[1]["gross_pnl"], 50)
        self.assertEqual(len(open_), 1)
        self.assertEqual(open_[0]["symbol"], "OPN")


class Loading(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def p(self, name):
        return os.path.join(self.d, name)

    def test_map_and_side_values(self):
        write(self.p("b.csv"), "ID,Ticker,Dir,Open,In,Close,Out,Qty,Comm\n"
                               "1,abc,BOT,11/02/2026 09:31,10,11/02/2026 09:50,11,5,1\n")
        write(self.p("m.json"), json.dumps({"columns": {"trade_id": "ID", "symbol": "Ticker", "side": "Dir",
                                                         "entry_time": "Open", "entry_price": "In",
                                                         "exit_time": "Close", "exit_price": "Out",
                                                         "quantity": "Qty", "fees": "Comm"},
                                             "side_values": {"BOT": "long"}, "time_format": "%m/%d/%Y %H:%M"}))
        cols, sides, fmt = jr.load_map(self.p("m.json"))
        trades, meta, _ = jr.load_trades(self.p("b.csv"), cols, sides, fmt)
        self.assertEqual(trades[0]["symbol"], "ABC")
        self.assertEqual(trades[0]["side"], "long")
        self.assertEqual(trades[0]["entry_time"], dt.datetime(2026, 11, 2, 9, 31))
        self.assertEqual(meta["file"], "b.csv")
        self.assertNotIn(self.d, json.dumps(meta))

    def test_alias_and_bom(self):
        write(self.p("a.csv"), "﻿Trade_ID,Symbol,Side,Entry Time,Entry Price,Exit Time,Exit Price,Quantity,Fees,Tag\n"
                               "1,X,short,2026-11-02T09:31:00Z,10,2026-11-02T09:40:00Z,9,5,,gap\n")
        trades, _, warns = jr.load_trades(self.p("a.csv"))
        self.assertEqual(trades[0]["setup"], "gap")
        self.assertEqual(trades[0]["fees"], 0.0)
        self.assertTrue(any("blank fees" in w for w in warns))

    def test_errors(self):
        hdr = "trade_id,symbol,side,entry_time,entry_price,exit_time,exit_price,quantity,fees,currency\n"
        cases = {
            "missing.csv": ("trade_id,symbol\n1,X\n", "missing required column"),
            "order.csv": (hdr + "1,X,long,2026-11-02 10:00,10,2026-11-02 09:00,11,1,0,USD\n", "before entry_time"),
            "side.csv": (hdr + "1,X,up,2026-11-02 09:00,10,2026-11-02 10:00,11,1,0,USD\n", "side 'up'"),
            "num.csv": (hdr + "1,X,long,2026-11-02 09:00,ten,2026-11-02 10:00,11,1,0,USD\n", "not a number"),
            "dup.csv": (hdr + "1,X,long,2026-11-02 09:00,10,2026-11-02 10:00,11,1,0,USD\n"
                              "1,X,long,2026-11-02 11:00,10,2026-11-02 12:00,11,1,0,USD\n", "duplicate"),
            "qty.csv": (hdr + "1,X,long,2026-11-02 09:00,10,2026-11-02 10:00,11,0,0,USD\n", "quantity must be positive"),
            "time.csv": (hdr + "1,X,long,02/11/2026 09:00,10,02/11/2026 10:00,11,1,0,USD\n", "ISO 8601"),
            "empty.csv": (hdr, "no data rows"),
        }
        for name, (text, msg) in cases.items():
            write(self.p(name), text)
            with self.assertRaises(jr.InputError, msg=name) as cm:
                jr.load_trades(self.p(name))
            self.assertIn(msg, str(cm.exception), name)

    HDR = "trade_id,symbol,side,entry_time,entry_price,exit_time,exit_price,quantity,fees,setup,notes\n"

    def test_non_utf8_refused_then_read_with_encoding(self):
        body = (self.HDR + "1,X,long,2026-11-02 09:00,10,2026-11-02 10:00,11,1,0,突破,\n").encode("gbk")
        with open(self.p("gbk.csv"), "wb") as f:
            f.write(body)
        with self.assertRaises(jr.InputError) as cm:
            jr.load_trades(self.p("gbk.csv"))
        self.assertIn("not UTF-8", str(cm.exception))
        trades, _, _ = jr.load_trades(self.p("gbk.csv"), encoding="gbk")
        self.assertEqual(trades[0]["setup"], "突破")
        with self.assertRaises(jr.InputError):
            jr.load_trades(self.p("gbk.csv"), encoding="no-such-codec")

    def test_sha256_is_of_raw_bytes(self):
        import hashlib
        raw = ("﻿" + self.HDR + "1,X,long,2026-11-02 09:00,10,2026-11-02 10:00,11,1,0,a,\n").replace(
            "\n", "\r\n").encode("utf-8")
        with open(self.p("bom.csv"), "wb") as f:
            f.write(raw)
        _, meta, _ = jr.load_trades(self.p("bom.csv"))
        self.assertEqual(meta["sha256"], hashlib.sha256(raw).hexdigest())

    def test_commas(self):
        self.assertEqual(jr.parse_num("1,234.50", "x", 2), 1234.5)
        self.assertEqual(jr.parse_num("($1,234)", "x", 2), -1234.0)
        for bad in ("10,5", "1,23", "1,2345.0"):
            with self.assertRaises(jr.InputError, msg=bad) as cm:
                jr.parse_num(bad, "entry_price", 2)
            self.assertIn("ambiguous comma", str(cm.exception))

    def test_synthetic_label_needs_exact_notes(self):
        write(self.p("r.csv"), self.HDR + "1,X,long,2026-11-02 09:00,10,2026-11-02 10:00,11,1,0,a,synthetic long via options\n")
        _, meta, _ = jr.load_trades(self.p("r.csv"))
        self.assertNotIn("synthetic", meta)
        write(self.p("synthetic_named.csv"), self.HDR + "1,X,long,2026-11-02 09:00,10,2026-11-02 10:00,11,1,0,a,\n")
        _, meta, _ = jr.load_trades(self.p("synthetic_named.csv"))
        self.assertNotIn("synthetic", meta)
        write(self.p("s.csv"), self.HDR + "1,X,long,2026-11-02 09:00,10,2026-11-02 10:00,11,1,0,a,SYNTHETIC\n")
        _, meta, _ = jr.load_trades(self.p("s.csv"))
        self.assertTrue(meta["synthetic"])

    def test_mixed_currency_refused(self):
        a = tr("a", "long", 10, 11)
        b = tr("b", "long", 10, 11, start_min=30)
        b["currency"] = "EUR"
        with self.assertRaises(jr.InputError):
            jr.analyze([a, b], {"bootstrap": 0})


class EndToEnd(unittest.TestCase):
    def test_synthetic_planted_patterns_found_and_deterministic(self):
        d = tempfile.mkdtemp()
        tp, fp = os.path.join(d, "syn.csv"), os.path.join(d, "syn_fills.csv")
        script = os.path.join(SCRIPTS, "journal_review.py")
        subprocess.run([sys.executable, script, "synth", "--out-trades", tp, "--out-fills", fp, "--n", "300"],
                       check=True, capture_output=True)
        run = lambda *extra: json.loads(subprocess.run([sys.executable, script, "review", *extra], check=True,
                                                       capture_output=True, encoding="utf-8").stdout)
        md = os.path.join(d, "t.md")
        js = os.path.join(d, "t.json")
        r1 = run(tp, "--out-md", md, "--out-json", js)
        with open(js, "rb") as f:
            raw = f.read()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))  # --out-json: UTF-8 without BOM
        self.assertEqual(json.loads(raw.decode("utf-8"))["summary"], r1["summary"])
        r2 = run(tp)
        self.assertEqual(r1["summary"], r2["summary"])
        self.assertEqual(r1["summary"]["n"], 300)
        self.assertTrue(r1["input"]["synthetic"])
        self.assertEqual(set(r1["patterns_consistent"]),
                         {"disposition_effect", "revenge_trading", "size_after_loss", "stop_discipline",
                          "overtrading", "winners_cut_early"})
        setups = {x["group"] for x in r1["loser_profile"] if x["dimension"] == "setup"}
        self.assertIn("breakout-chase", setups)
        rf = run(fp, "--fills")
        self.assertEqual(rf["summary"]["n"], 300)
        self.assertTrue(rf["input"]["synthetic"])
        self.assertAlmostEqual(rf["summary"]["net_pnl"], r1["summary"]["net_pnl"], places=2)
        with open(md, encoding="utf-8") as f:
            self.assertIn("## Behavioural pattern checks", f.read())


if __name__ == "__main__":
    unittest.main()
