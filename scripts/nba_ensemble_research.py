"""Research only; no changes to production forecasts or Odds API calls."""
import json
import math
from pathlib import Path
from datetime import datetime, timezone, timedelta
import nba_adjusted_research as adjusted
import nba_efficiency as eff
import nba_efficiency_history as hist
import nba_team_model as primary
import nba_context_shadow as shadow

FIELDS=("primary","efficiency","rest")
WEIGHTS=tuple((i/4,j/4,(4-i-j)/4) for i in range(5) for j in range(5-i))
SCALES=(0.5,0.75,1.0,1.25,1.5)

def rows_for_season(games,boxes):
    # Match baseline and efficiency against rest forecasts on the same games.
    rows=[]
    cache={}
    for t,h,a,m,neutral in sorted(games):
        cutoff=t.replace(hour=0,minute=0,second=0,microsecond=0)
        if cutoff not in cache:
            train=[g for g in games if cutoff-timedelta(days=84)<=g[0]<cutoff]
            cache[cutoff]=(shadow.context(train,cutoff,t),eff.ratings(boxes,cutoff))
        (ratings,counts,last,venue),stats=cache[cutoff]
        if min(counts.get(h,0),counts.get(a,0))<8:
            continue
        f=eff.forecast(h,a,stats,neutral)
        if f is None:
            continue
        base=ratings[h]-ratings[a]+2.5
        hv,av=venue[h],venue[a]
        rest=base+int((t-last[a]).total_seconds()<108000)-int((t-last[h]).total_seconds()<108000)+.25*(sum(hv)/(len(hv)+8)-sum(av)/(len(av)+8))
        rows.append(dict(won=m>0,actual=m,primary=primary.cdf(base/12),efficiency=primary.cdf(f[0]/12),rest=primary.cdf(rest/12)))
    return rows

def prediction(row,weights,scale):
    p=sum(row[k]*w for k,w in zip(FIELDS,weights))
    p=min(1-1e-9,max(1e-9,p))
    return 1/(1+math.exp(-scale*math.log(p/(1-p))))

def metrics(rows,weights,scale=1):
    if not rows:return {"games":0}
    probs=[(prediction(r,weights,scale),int(r["won"])) for r in rows]
    n=len(probs)
    return dict(games=n,accuracy=sum((p>=.5)==bool(y) for p,y in probs)/n,
                binary_brier=sum((p-y)**2 for p,y in probs)/n,
                log_loss=-sum(math.log(max(1e-12,p if y else 1-p)) for p,y in probs)/n)

def compare(seasons):
    if not all(len(seasons.get(y,[]))>=100 for y in (2023,2024,2025,2026)):
        return {"status":"insufficient_sample"}
    train=seasons[2023]+seasons[2024]
    w,s=min(((w,s) for w in WEIGHTS for s in SCALES),
            key=lambda x:(metrics(train,*x)["binary_brier"],abs(x[1]-1),-x[0][0]))
    models={"primary":((1,0,0),1),"efficiency":((0,1,0),1),"rest":((0,0,1),1),
            "equal":((1/3,1/3,1/3),1),"selected":(w,s),
            "selected_uncalibrated":(w,1)}
    def evaluate(rows):
        return {k:metrics(rows,*v) for k,v in models.items()}
    def disagreement(rows):
        groups={"under_5pp":[],"5pp_or_more":[]}
        for r in rows:
            spread=max(r[k] for k in FIELDS)-min(r[k] for k in FIELDS)
            groups["under_5pp" if spread<.05 else "5pp_or_more"].append(r)
        return {k:metrics(v,w,s) for k,v in groups.items()}
    return dict(status="research_only",selected_weights=dict(zip(FIELDS,w)),scale=s,
                training=evaluate(train),holdouts={str(y):evaluate(seasons[y]) for y in (2025,2026)},
                disagreement={str(y):disagreement(seasons[y]) for y in (2025,2026)})

def main():
    now=datetime.now(timezone.utc)
    seed=json.loads(eff.CACHE.read_text()) if eff.CACHE.exists() else {}
    seasons={};coverage={}
    for year in (2023,2024,2025,2026):
        games,events=hist.events_for_season(year,now)
        boxes=[]
        for key,event in events.items():
            box=hist.read_cached(hist.CACHE/(key+".json"),event,now)
            if box is None and hist.matching(seed.get(key,{}),event,now):box=seed[key]
            if box is not None:boxes.append(box)
        rows=rows_for_season(games,boxes)
        expected=hist.multi.evaluate(games)["scoreboard"]["primary"]["games"]
        gate=bool(games and expected and len(boxes)/len(games)>=.95 and len(rows)/expected>=.95)
        coverage[year]=dict(games=len(games),boxscores=len(boxes),paired=len(rows),expected=expected,gate=gate)
        if gate:seasons[year]=rows
    report=compare(seasons)
    report["coverage"]=coverage
    report["notes"]=["Retrospective holdouts; earlier experiments already examined these seasons.",
                     "Grid chosen on 2023–24 and 2024–25 only; no historical sportsbook prices.",
                     "Calibration scales log odds; disagreement buckets are descriptive, not causal."]
    print(json.dumps(report),flush=True)
    Path("docs/nba_ensemble_research.json").write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__":
    main()
