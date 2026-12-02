import sys
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import nba_validation_v2 as audit

def row(i):
    start = datetime(2026, 1, 2, tzinfo=timezone.utc) + timedelta(days=i)
    return dict(sport="NBA",book="fanduel",market="h2h",event_id=str(i),
                start=start.isoformat(),captured=(start-timedelta(hours=2)).isoformat(),
                result="win" if i%2==0 else "loss",model_probability=.8,
                shadow_probability=.7,efficiency_probability=.6,market_probability=.5)

class ValidationTests(unittest.TestCase):
    def test_filters_and_deduplicates(self):
        r=row(0)
        self.assertEqual(len(audit.paired_rows([r,r,dict(row(1),book="draftkings"),
            dict(row(2),captured=row(2)["start"]),dict(row(3),efficiency_probability=None)])),1)

    def test_small_sample(self):
        self.assertEqual(audit.audit([row(i) for i in range(30)])["holdout"]["status"],"insufficient_sample")

    def test_chronological_holdout(self):
        report=audit.audit([row(i) for i in range(100)])
        h=report["holdout"]
        self.assertEqual(h["training_games"],60)
        self.assertEqual(h["challenger"]["games"],40)
        self.assertEqual(h["model_weight"],0)
        self.assertLess(h["challenger"]["binary_brier"],h["baseline"]["binary_brier"])

if __name__=="__main__":
    unittest.main()
