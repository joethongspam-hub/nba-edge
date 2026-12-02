import sys
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import nba_multiseason as research

class MultiSeasonTests(unittest.TestCase):
    def test_no_same_day_training(self):
        t=datetime(2025,11,1,tzinfo=timezone.utc)
        games=[(t+timedelta(hours=i),"A","B",10,False) for i in range(9)]
        self.assertEqual(research.evaluate(games)["scoreboard"]["primary"]["games"],0)

    def test_neutral_and_coverage(self):
        t=datetime(2025,11,1,tzinfo=timezone.utc)
        games=[(t+timedelta(days=i),"A","B",10,False) for i in range(8)]
        games.append((t+timedelta(days=8),"A","B",0.5,True))
        report=research.evaluate(games)
        self.assertEqual(report["scoreboard"]["primary"]["games"],1)
        self.assertEqual(report["neutral_games"],1)
        self.assertLess(report["scoreboard"]["neutral_corrected"]["margin_mae"],
                        report["scoreboard"]["primary"]["margin_mae"])
        self.assertEqual(report["efficiency_paired"]["primary"]["games"],0)
