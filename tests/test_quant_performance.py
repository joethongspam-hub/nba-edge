import math
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from quant_performance import MIN_DAYS, build, log_loss, uncertainty


def row(event="one", day=1, captured=None, result="win", **changes):
    start = "2026-12-%02dT01:00:00Z" % day
    base = dict(sport="NFL", market="spreads", book="fanduel", event_id=event,
                start=start, captured=captured or "2026-11-29T01:00:00Z", home="A", away="B", team="A",
                result=result, odds=120, line=-3, model_probability=.63, push_probability=.10,
                market_probability=.45, market_reference=dict(team="B", odds=-130, line=3, market_probability=.55))
    return base | changes


def report(rows):
    return build(dict(forecasts=rows))["reports"]["NFL"]["spreads"]


class QuantPerformanceTest(unittest.TestCase):
    def test_first_pregame_fanduel_only_and_explicit_coverage(self):
        initial = row()
        duplicate = row(captured="2026-11-30T01:00:00Z", model_probability=.54)
        future = row("late", captured=initial["start"])
        wrong_book = row("other-book", book="draftkings")
        pending = row("pending", result="pending")
        missing_reference = row("legacy", market_reference=None)
        pushed = row("push", result="push")
        same_side = row("same", market_probability=.55,
                        market_reference=dict(team="A", odds=120, line=-3, market_probability=.55))
        q = report([duplicate, future, initial, wrong_book, pending, missing_reference, pushed, same_side])
        self.assertEqual([q[k] for k in ("archived","unsettled","settled","unmatched","matched_pushes","scored")],
                         [5, 1, 4, 1, 1, 2])
        self.assertAlmostEqual(q["model"]["brier"], .09)
        self.assertAlmostEqual(q["market"]["brier"], (.55**2+.45**2)/2)
        self.assertAlmostEqual(q["model"]["log_loss"], -math.log(.7))
        self.assertAlmostEqual(q["market"]["paper"]["units"], .2)
        self.assertAlmostEqual(q["model"]["paper"]["roi"], .8)
        self.assertAlmostEqual(q["model"]["calibration"][0]["expected"], .7)
        self.assertEqual(q["model"]["calibration"][0]["n"], 2)
        self.assertIsNone(q["interval95"])

    def test_drawdown_tracks_game_day_high_water_mark_and_includes_zero_baseline(self):
        q = report([row("c", day=3, result="loss"),row("a", day=1, result="loss"),
                    row("b", day=2),row("d", day=3, result="loss")])
        self.assertEqual([p["date"] for p in q["daily_curve"]],["2026-11-30","2026-12-01","2026-12-02"])
        self.assertAlmostEqual(q["model"]["paper"]["max_drawdown_units"],2)
        self.assertAlmostEqual(q["market"]["paper"]["max_drawdown_units"],1)
        self.assertAlmostEqual(q["daily_curve"][-1]["model_units"],-1.8)
        self.assertAlmostEqual(report([row(result="loss")])["model"]["paper"]["max_drawdown_units"],1)

    def test_intervals_are_paired_deterministic_and_date_gated(self):
        dates = {(date(2026,12,1)+timedelta(days=i)).isoformat():[(.02,.1)]
                 for i in range(MIN_DAYS)}
        intervals = uncertainty(dates)
        self.assertEqual(intervals, uncertainty(dict(reversed(list(dates.items())))))
        for bound in intervals["brier"]:
            self.assertAlmostEqual(bound,.02)
        self.assertIsNone(uncertainty({"2026-12-01":[(.02,.1)]*500}))

    def test_empty_report_and_log_loss_are_finite(self):
        q=report([])
        self.assertIsNone(q["model"]["paper"]["max_drawdown_units"])
        self.assertIsNone(q["improvement"]["brier"])
        self.assertEqual(q["daily_curve"],[])
        self.assertTrue(math.isfinite(log_loss(1,0)))
        self.assertTrue(math.isfinite(log_loss(0,1)))
