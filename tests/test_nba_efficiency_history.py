import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import nba_efficiency_history as research

class HistoryTests(unittest.TestCase):
    def test_matching(self):
        t=datetime(2025,1,1,tzinfo=timezone.utc)
        box=dict(time=t.isoformat(),home="A",away="B",hs=110,as_=100,neutral=False,poss=100,pace=100)
        with patch.object(research,"parse_events",return_value=[(t,"A","B",10,False)]):
            self.assertTrue(research.matching(box,{},t))
            self.assertFalse(research.matching(dict(box,home="C"),{},t))
            self.assertFalse(research.matching(dict(box,poss=200),{},t))
            self.assertFalse(research.matching(dict(box,hs=111),{},t))
            self.assertFalse(research.matching({}, {},t))
