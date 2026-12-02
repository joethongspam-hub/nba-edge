"""Research only: season-separated, prior-day NBA forecasts; no Odds API."""
import argparse
import json
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from collections import defaultdict
import nba_team_model as primary
import nba_context_shadow as shadow
import nba_efficiency as efficiency
from team_history import week, parse_events

CACHE = Path(".research-cache/nba-seasons-v1")

def load_season(year, now, cache=CACHE):
    start = date(year, 10, 1)
    end = min(date(year+1, 6, 30), now.date())
    cache.mkdir(parents=True, exist_ok=True)
    events = []
    day = start
    while day <= end:
        last = day + timedelta(days=6)
        path = cache / (day.isoformat()+".json")
        # Never cache a week that is not fully completed.
        if path.exists():
            batch = json.loads(path.read_text())
        else:
            batch = week(primary.BASE, last)
            if last < now.date()-timedelta(days=2):
                temp = path.with_suffix(".tmp")
                temp.write_text(json.dumps(batch))
                temp.replace(path)
        events.extend(batch)
        day += timedelta(days=7)
    return [g for g in parse_events(events, now, "NBA")
            if start <= g[0].date() <= end]

def metrics(rows, field):
    n = len(rows)
    if not n:
        return {"games": 0}
    return dict(games=n, accuracy=sum((r[field][0]>=.5)==r["won"] for r in rows)/n,
                binary_brier=sum((r[field][0]-r["won"])**2 for r in rows)/n,
                margin_mae=sum(abs(r[field][1]-r["actual"]) for r in rows)/n)

def evaluate(games, boxes=()):
    rows = []
    cache = {}
    for t,h,a,m,neutral in sorted(games):
        cutoff = t.replace(hour=0,minute=0,second=0,microsecond=0)
        if cutoff not in cache:
            train = [g for g in games if cutoff-timedelta(days=84)<=g[0]<cutoff]
            cache[cutoff] = (shadow.context(train,cutoff,t), efficiency.ratings(boxes,cutoff))
        (ratings,counts,last,venue), stats = cache[cutoff]
        if min(counts.get(h,0),counts.get(a,0))<8:
            continue
        margin = ratings[h]-ratings[a]+2.5
        rest = int((t-last[a]).total_seconds()<30*3600)-int((t-last[h]).total_seconds()<30*3600)
        hv,av=venue[h],venue[a]
        context = margin+rest+.25*(sum(hv)/(len(hv)+8)-sum(av)/(len(av)+8))
        corrected=margin-(2.5 if neutral else 0)
        row=dict(won=m>0,actual=m,primary=(primary.cdf(margin/12),margin),
                 rest=(primary.cdf(context/12),context),
                 neutral_corrected=(primary.cdf(corrected/12),corrected),
                 neutral=neutral)
        f=efficiency.forecast(h,a,stats,neutral)
        if f is not None:
            row["efficiency"]=(primary.cdf(f[0]/12),f[0])
        rows.append(row)
    paired=[r for r in rows if "efficiency" in r]
    return dict(available_games=len(games),neutral_games=sum(r["neutral"] for r in rows),
                scoreboard={k:metrics(rows,k) for k in ("primary","rest","neutral_corrected")},
                efficiency_paired={k:metrics(paired,k) for k in ("primary","rest","efficiency")})

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--first-season",type=int,default=2023)
    p.add_argument("--output",type=Path,default=Path("docs/nba_multiseason_research.json"))
    args=p.parse_args()
    now=datetime.now(timezone.utc)
    current=now.year if now.month>=10 else now.year-1
    boxes=list(json.loads(efficiency.CACHE.read_text()).values()) if efficiency.CACHE.exists() else []
    seasons=[]
    for year in range(args.first_season,current+1):
        games=load_season(year,now)
        result=evaluate(games,boxes)
        seasons.append(dict(season=year,**result))
        print(year,result,flush=True)
    report=dict(status="research_only",updated=now.isoformat(),seasons=seasons,
                notes=["Fixed predeclared model parameters; each season starts from empty ratings.",
                       "Previous UTC days only. No historical sportsbook odds or ROI.",
                       "Efficiency comparison limited to existing boxscore cache; no inferred possessions.",
                       "Scoreboard coverage is observed, not guaranteed exhaustive."])
    args.output.write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__":
    main()
