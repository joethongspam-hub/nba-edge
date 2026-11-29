import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from nba_team_reliability import apply

class ReliabilityTests(unittest.TestCase):
    def rows(self, margin=5.26, line=4.5):
        common = dict(event_id="game", home="Memphis Grizzlies", away="Los Angeles Lakers", book="fanduel")
        return [dict(common, market="spreads", line=line, projected_margin=margin),
                dict(common, market="h2h", line=None, projected_margin=margin)]

    def test_memphis_gap_blocks_both_markets(self):
        rows = self.rows()
        health = apply(rows, [{"team":"Memphis Grizzlies","player":"Example","status":"Out"}], True)
        self.assertEqual(health["flagged_games"], 1)
        for row in rows:
            self.assertEqual(row["reliability"]["market_gap"], 9.76)
            self.assertFalse(row["reliability"]["parlay_eligible"])

    def test_missing_feed_blocks(self):
        rows = self.rows(2, -2)
        apply(rows, [], False)
        self.assertTrue(rows[0]["reliability"]["review_required"])

    def test_small_gap_not_flagged(self):
        rows = self.rows(2, -2)
        apply(rows, [{"team":"Other","player":"Example","status":"Out"}], True)
        self.assertTrue(rows[0]["reliability"]["parlay_eligible"])

    def test_threshold_inclusive(self):
        rows = self.rows(2, 4)
        apply(rows, [{"team":"Other","player":"Example","status":"Out"}], True)
        self.assertTrue(rows[0]["reliability"]["review_required"])

if __name__ == "__main__":
    unittest.main()
