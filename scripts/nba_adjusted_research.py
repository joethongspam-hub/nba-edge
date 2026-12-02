"""Research-only NBA efficiency challengers. No live model changes."""
import json
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from math import exp
import nba_efficiency as eff
import nba_efficiency_history as hist
import nba_team_model as primary

WINDOWS = (5, 10, 20)
FIELDS = ("primary", "efficiency", "adjusted", "form5", "form10", "form20")

def adjusted_ratings(boxes, cutoff, window=None):
    obs=defaultdict(list)
    for g in sorted(boxes,key=lambda g:eff.parse_time(g["time"])):
        t=eff.parse_time(g["time"])
        if not cutoff-timedelta(days=84)<=t<cutoff:
            continue
        h,a=g["home"],g["away"]
        w=exp(-(cutoff-t).total_seconds()/86400/35)
        # Net points per 100 possessions, removing fixed home prior.
        m=100*(g["hs"]-g["as_"]-(0 if g["neutral"] else 2.5))/g["poss"]
        obs[h].append((a,m,w))
        obs[a].append((h,-m,w))
    if window is not None:
        obs={k:v[-window:] for k,v in obs.items()}
    ratings=dict.fromkeys(obs,0.0)
    for _ in range(40):
        ratings={k:sum(w*(m+ratings[o]) for o,m,w in v)/(4+sum(w for _,_,w in v))
                 for k,v in obs.items()}
    return ratings

def season_rows(games, boxes):
    out=[]
    cache={}
    for t,h,a,m,neutral in sorted(games):
        cutoff=t.replace(hour=0,minute=0,second=0,microsecond=0)
        if cutoff not in cache:
            train=[g for g in games if cutoff-timedelta(days=84)<=g[0]<cutoff]
            ratings,counts=primary.fit(train,cutoff)
            stats=eff.ratings(boxes,cutoff)
            adj=adjusted_ratings(boxes,cutoff)
            recent={n:adjusted_ratings(boxes,cutoff,n) for n in WINDOWS}
            cache[cutoff]=(ratings,counts,stats,adj,recent)
        ratings,counts,stats,adj,recent=cache[cutoff]
        if min(counts.get(h,0),counts.get(a,0))<8:
            continue
        f=eff.forecast(h,a,stats,neutral)
        if f is None or h not in adj or a not in adj:
            continue
        pace=f[1]
        home=0 if neutral else 2.5
        adjusted=(adj[h]-adj[a])*pace/100+home
        margins=dict(primary=ratings[h]-ratings[a]+2.5,efficiency=f[0],adjusted=adjusted)
        for n in WINDOWS:
            r=recent[n]
            short=(r[h]-r[a])*pace/100+home
            # Prespecified equal blend avoids replacing stable ratings with noisy recent form.
            margins["form"+str(n)]=(adjusted+short)/2
        out.append(dict(won=m>0,actual=m,**{k:(primary.cdf(v/12),v) for k,v in margins.items()}))
    return out

def metrics(rows,field):
    n=len(rows)
    if not n:return {"games":0}
    return dict(games=n,accuracy=sum((r[field][0]>=.5)==r["won"] for r in rows)/n,
                binary_brier=sum((r[field][0]-r["won"])**2 for r in rows)/n,
                margin_mae=sum(abs(r[field][1]-r["actual"]) for r in rows)/n)

def compare(seasons):
    # Train on 2023–25 seasons only, evaluate fixed selection on later seasons.
    train=[r for y,rows in seasons.items() if y in (2023,2024) for r in rows]
    if len(train)<200 or not all(len(seasons.get(y,[]))>=100 for y in (2023,2024,2025,2026)):
        return {"status":"insufficient_sample"}
    scores={k:metrics(train,k) for k in FIELDS}
    chosen=min(FIELDS,key=lambda k:scores[k]["binary_brier"])
    return dict(status="research_only",selected=chosen,training=scores,
                holdouts={str(y):{k:metrics(rows,k) for k in FIELDS}
                          for y,rows in seasons.items() if y>=2025})

def main():
    now=datetime.now(timezone.utc)
    seed=json.loads(eff.CACHE.read_text()) if eff.CACHE.exists() else {}
    seasons={}
    coverage={}
    for year in (2023,2024,2025,2026):
        games,events=hist.events_for_season(year,now)
        boxes=[]
        for key,event in events.items():
            box=hist.read_cached(hist.CACHE/(key+".json"),event,now)
            if box is None and hist.matching(seed.get(key,{}),event,now):
                box=seed[key]
            if box is not None:boxes.append(box)
        rows=season_rows(games,boxes)
        expected=hist.multi.evaluate(games)["scoreboard"]["primary"]["games"]
        gate=bool(games and expected and len(boxes)/len(games)>=.95 and len(rows)/expected>=.95)
        coverage[year]=dict(games=len(games),boxscores=len(boxes),paired=len(rows),expected=expected,gate=gate)
        if gate:seasons[year]=rows
    report=compare(seasons)
    report["coverage"]=coverage
    report["notes"]=["Previous UTC days only; no historical prices or ROI.",
                     "Opponent-adjusted net efficiency, not separate offense/defense coefficients.",
                     "Recent windows use last 5, 10 or 20 observations blended equally with long-term rating.",
                     "Earlier seasons choose candidate; later seasons are retrospective holdouts, not prospective validation."]
    print(json.dumps(report),flush=True)
    Path("docs/nba_adjusted_research.json").write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__":
    main()
