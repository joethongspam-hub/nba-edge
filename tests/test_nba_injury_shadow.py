import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from nba_injury_shadow import team_adjustment, index_logs, update_archive

class InjuryShadowTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,11,29,tzinfo=timezone.utc)

    def games(self, appearances):
        games=[]
        for i in range(12):
            players={"bench":("bench",12,3)}
            if i in appearances:
                players["star"]=("star",36,36)
            games.append((self.now-timedelta(days=i+1),players))
        return games

    def test_already_absent_reduces_penalty(self):
        injury=[{"player":"Star","status":"Out"}]
        full=team_adjustment(self.games(range(12)),injury,self.now)
        partial=team_adjustment(self.games(range(9,12)),injury,self.now)
        self.assertGreater(full["loss"],partial["loss"])
        self.assertLess(partial["players"][0]["baseline_minutes"],12)

    def test_uncertain_not_assumed_out(self):
        result=team_adjustment(self.games(range(12)),[{"player":"Star","status":"Questionable"}],self.now)
        self.assertEqual(result["loss"],0)
        self.assertEqual(result["unresolved"],["Star"])

    def test_unknown_not_assumed_healthy(self):
        result=team_adjustment(self.games(range(12)),[{"player":"Other","status":"Out"}],self.now)
        self.assertEqual(result["unresolved"],["Other"])

    def test_incomplete_boxscore_rejected(self):
        log=dict(startsAt="2026-11-28T01:00:00Z",team="A",playerId="1",minutes=36,player_points=30,player_assists=4,player_rebounds=6,gameId="1",player="Star")
        self.assertFalse(index_logs([log],self.now))

    def test_archive_only_complete_pregame_and_matched(self):
        row=dict(event_id="1",home="A",away="B",team="A",book="fanduel",market="h2h",start="2026-11-29T20:00:00Z",projected_margin=5,model_probability=.65,injury_shadow_margin=-2,injury_shadow_probability=.43,injury_shadow_status="research_only")
        with TemporaryDirectory() as d:
            path=Path(d)/"tracker.json"
            self.assertEqual(update_archive([dict(row,injury_shadow_status="partial")],[],self.now,path)["pending"],0)
            self.assertEqual(update_archive([row],[],self.now,path)["pending"],1)
            t=self.now+timedelta(hours=20)
            result=update_archive([],[(t,"A","B",-3,False)],t+timedelta(hours=3),path)
            self.assertEqual(result["settled"],1)
            self.assertEqual(result["injury_shadow_mae"],1)
            self.assertEqual(result["baseline_mae"],8)

if __name__=="__main__":
    unittest.main()
