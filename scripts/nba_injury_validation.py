"""Research-only injury validation from genuine archived pregame forecasts."""
import json
import math
from datetime import datetime
from pathlib import Path
from nba_team_model import cdf
from nba_validation_v2 import valid_probability

SCALES=(0,.5,1,1.5,2)
MIN_CHANGED=60

def paired(records):
    seen={}
    for r in records:
        try:
            captured=datetime.fromisoformat(r["captured"].replace("Z","+00:00"))
            start=datetime.fromisoformat(r["start"].replace("Z","+00:00"))
            if captured>=start or not r["event_id"]:continue
            if not valid_probability(r["model_probability"]):continue
            if not valid_probability(r["injury_shadow_probability"]):continue
            if not all(isinstance(r[k],(int,float)) and not isinstance(r[k],bool) and math.isfinite(r[k]) for k in ("projected_margin","injury_shadow_margin","actual_margin")):continue
            if r["actual_margin"]==0:continue
            key=r["event_id"]
            if key not in seen or captured<seen[key][0]:seen[key]=(captured,start,r)
        except (KeyError,ValueError,TypeError):continue
    return sorted(seen.values(),key=lambda x:(x[1],x[2]["event_id"]))

def predict(r,scale):
    # Preserve the archived baseline probability exactly at zero adjustment.
    # Shift by the difference between margin-based probabilities, not rounding noise.
    base=r["projected_margin"]
    delta=r["injury_shadow_margin"]-base
    return min(1-1e-9,max(1e-9,r["model_probability"]+cdf((base+scale*delta)/12)-cdf(base/12)))

def metrics(rows,scale):
    if not rows:return {"games":0}
    values=[(predict(r,scale),r["actual_margin"]>0,abs(r["projected_margin"]+scale*(r["injury_shadow_margin"]-r["projected_margin"])-r["actual_margin"])) for _,_,r in rows]
    n=len(values)
    return dict(games=n,brier=sum((p-y)**2 for p,y,_ in values)/n,
                accuracy=sum((p>=.5)==y for p,y,_ in values)/n,
                margin_mae=sum(m for _,_,m in values)/n)

def audit(records):
    rows=paired(records)
    changed=[x for x in rows if abs(x[2]["injury_shadow_margin"]-x[2]["projected_margin"])>=.05]
    report=dict(status="insufficient_changed_sample",settled=len(rows),changed=len(changed),
                unchanged=len(rows)-len(changed),minimum_changed=MIN_CHANGED,
                all_baseline=metrics(rows,0),all_adjusted=metrics(rows,1),
                changed_baseline=metrics(changed,0),changed_adjusted=metrics(changed,1))
    if len(changed)<MIN_CHANGED:return report
    split=changed[int(.6*len(changed))][1].date()
    train=[x for x in changed if x[1].date()<split]
    test=[x for x in changed if x[1].date()>=split]
    if len(train)<30 or len(test)<20:return report
    scale=min(SCALES,key=lambda s:(metrics(train,s)["brier"],abs(s-1)))
    report.update(status="research_only",selected_scale=scale,split=split.isoformat(),
                  training_games=len(train),holdout_baseline=metrics(test,0),
                  holdout_original=metrics(test,1),holdout_selected=metrics(test,scale))
    return report

def main():
    records=json.loads(Path("docs/nba_injury_shadow_tracker.json").read_text())["forecasts"]
    result=audit(records)
    result["note"]="Complete archived forecasts only; nonzero adjustments required for tuning. No inferred historical injuries or live model changes."
    print(json.dumps(result),flush=True)
    Path("docs/nba_injury_validation_research.json").write_text(json.dumps(result,indent=2)+"\n")

if __name__=="__main__":
    main()
