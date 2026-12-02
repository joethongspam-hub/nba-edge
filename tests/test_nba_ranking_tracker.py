import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import nba_ranking_tracker as r

class RankingTests(unittest.TestCase):
    def test_capture_and_settle(self):
        row=dict(event_id="a",market="h2h",book="fanduel",home="A",away="B",team="A",
                 start="2026-12-03T00:00:00Z",line=None,odds=-150,market_probability=.58,
                 model_probability=.65,shadow_probability=.63,efficiency_probability=.64)
        other=dict(row,team="B",odds=130,market_probability=.42,model_probability=.35,
                   shadow_probability=.37,efficiency_probability=.36)
        rank=dict(row,models=3,lower_probability=.63,probability_range=[.63,.65])
        snapshot=dict(updated="2026-12-02T18:00:00Z",odds_mode="live",
                      sports={"NBA":[row,other]},rankings={"NBA":{"h2h":[rank]}})
        records=r.capture([],snapshot)
        self.assertEqual(len(records),3)
        self.assertEqual(records[0]["rank"],1)
        rank["odds"]=-200
        r.capture(records,snapshot)
        self.assertEqual(len(records),3)
        self.assertEqual(records[0]["odds"],-150)
        r.settle(records,{"NBA":[(datetime(2026,12,3,tzinfo=timezone.utc),"A","B",10,False)]})
        self.assertAlmostEqual(r.aggregate(records)["roi"],2/3)
        self.assertEqual(r.capture([],dict(snapshot,odds_mode="cached")),[])

    def test_push_roi(self):
        self.assertEqual(r.aggregate([dict(result="push",odds=-110)])["roi"],0)
