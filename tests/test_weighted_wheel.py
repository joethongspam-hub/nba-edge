import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import weighted_wheel_tracker as wheel

class WeightedWheelTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 3, tzinfo=timezone.utc)
        base = dict(event_id="game", home="H", away="A", start="2026-12-04T00:00:00Z", book="fanduel", market="h2h", odds=-110)
        self.snapshot = dict(updated=self.now.isoformat(), odds_mode="live", sports={"NBA":[dict(base, team="H", model_probability=.8), dict(base, team="A", model_probability=.2)]})

    def test_weight_and_lock(self):
        records = []
        with patch.object(wheel, "draw", return_value=.85):
            wheel.capture(records, self.snapshot, self.now)
        self.assertEqual(records[0]["team"], "A")
        with patch.object(wheel, "draw", return_value=.1):
            wheel.capture(records, self.snapshot, self.now)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["team"], "A")
        records[0]["result"] = "loss"
        self.assertEqual(wheel.summarize(records)[0]["favorite_wins"], 1)

    def test_cached_and_started(self):
        self.snapshot["odds_mode"] = "cached"
        self.assertEqual(wheel.capture([], self.snapshot, self.now), [])
        self.snapshot["odds_mode"] = "live"
        self.assertEqual(wheel.capture([], self.snapshot, datetime(2026,12,5,tzinfo=timezone.utc)), [])

    def test_draw_stability(self):
        a = wheel.draw("NBA", "game")
        self.assertEqual(a, wheel.draw("NBA", "game"))
        self.assertTrue(0 <= a < 1)
        self.assertNotEqual(a, wheel.draw("NHL", "game"))

    def test_missing_probability(self):
        self.snapshot["sports"]["NBA"][0]["model_probability"] = None
        self.assertEqual(wheel.capture([], self.snapshot, self.now), [])
