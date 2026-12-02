import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import nba_injury_validation as r

class InjuryAuditTests(unittest.TestCase):
    def test_zero_adjustment(self):
        row=dict(projected_margin=5,injury_shadow_margin=5,model_probability=.68)
        for scale in r.SCALES:
            self.assertAlmostEqual(r.predict(row,scale),.68)

    def test_pregame_and_sample_gate(self):
        row=dict(event_id="a",captured="2026-11-30T10:00:00Z",start="2026-12-01T00:00:00Z",
                 projected_margin=5,injury_shadow_margin=5,actual_margin=4,
                 model_probability=.68,injury_shadow_probability=.681)
        late=dict(row,event_id="b",captured=row["start"])
        result=r.audit([row,late,row])
        self.assertEqual(result["settled"],1)
        self.assertEqual(result["changed"],0)
        self.assertEqual(result["status"],"insufficient_changed_sample")

    def test_direction(self):
        row=dict(projected_margin=5,injury_shadow_margin=3,model_probability=.68)
        self.assertLess(r.predict(row,1),r.predict(row,0))
