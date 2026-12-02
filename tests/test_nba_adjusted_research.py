import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import nba_adjusted_research as r

class AdjustedTests(unittest.TestCase):
    def test_future_excluded(self):
        t=datetime(2025,1,2,tzinfo=timezone.utc)
        g=dict(time=(t-timedelta(days=1)).isoformat(),home="A",away="B",hs=110,as_=90,poss=100,neutral=False)
        future=dict(g,time=t.isoformat(),hs=10)
        self.assertEqual(r.adjusted_ratings([g],t),r.adjusted_ratings([g,future],t))
        self.assertGreater(r.adjusted_ratings([g],t)["A"],0)

    def test_selection_uses_earlier_seasons(self):
        row=dict(won=True,actual=10,**{k:(.6,3) for k in r.FIELDS})
        row["adjusted"]=(.8,8)
        later=dict(row,adjusted=(.1,-10),primary=(.99,10))
        result=r.compare({2023:[row]*100,2024:[row]*100,2025:[later]*100,2026:[later]*100})
        self.assertEqual(result["selected"],"adjusted")
        self.assertEqual(result["holdouts"]["2025"]["adjusted"]["accuracy"],0)
