import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import nba_ensemble_research as r

class EnsembleTests(unittest.TestCase):
    def test_calibration(self):
        row=dict(primary=.8,efficiency=.6,rest=.4)
        self.assertAlmostEqual(r.prediction(row,(1,0,0),1),.8)
        self.assertLess(r.prediction(row,(1,0,0),.5),.8)
        self.assertAlmostEqual(r.prediction(row,(.5,0,.5),1),.6)

    def test_holdout_not_used_for_selection(self):
        early=[dict(won=i%2==0,primary=.8 if i%2==0 else .2,efficiency=.5,rest=.5) for i in range(100)]
        late=[dict(won=not x["won"],primary=x["primary"],efficiency=.5,rest=.5) for x in early]
        result=r.compare({2023:early,2024:early,2025:late,2026:late})
        self.assertEqual(result["selected_weights"]["primary"],1)
        self.assertEqual(result["holdouts"]["2025"]["selected"]["accuracy"],0)

    def test_insufficient_sample(self):
        self.assertEqual(r.compare({})["status"],"insufficient_sample")
