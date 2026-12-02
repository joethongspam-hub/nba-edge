"""Forward-only FanDuel ranking and ensemble research; no live pick changes."""
import json
import math
from collections import defaultdict
from pathlib import Path
from nba_team_model import parse_time
from nba_validation_v2 import valid_probability
from team_tracker import settle, implied

PATH=Path("docs/nba_ranking_tracker.json")
VERSION="nba-ranking-v1"
FIELDS=("model_probability","shadow_probability","efficiency_probability")

def capture(records,snapshot):
    now=parse_time(snapshot["updated"])
    # A cached refresh may contain stale prices; only archive live snapshots.
    if snapshot.get("odds_mode")=="cached":return records
    seen={(r["version"],r["method"],r["event_id"],r["market"]) for r in records}
    groups=defaultdict(list)
    for r in snapshot["sports"].get("NBA",[]):
        if r["book"]=="fanduel" and parse_time(r["start"])>now and not r.get("archived_pregame"):
            groups[(r["event_id"],r["market"])].append(r)

    def add(r,method,rank,p,spread=None):
        key=(VERSION,method,r["event_id"],r["market"])
        if key in seen:return
        odds=r.get("odds")
        if not isinstance(odds,(int,float)) or not math.isfinite(odds) or odds==0:return
        if r["market"]=="spreads" and r.get("line") is None:return
        if not valid_probability(p):return
        entry={k:r.get(k) for k in ("event_id","market","book","home","away","team","start","line","odds","market_probability")}
        entry.update(version=VERSION,method=method,rank=rank,sport="NBA",captured=snapshot["updated"],
                     model_probability=p,disagreement=spread,break_even=implied(odds),
                     edge=p-implied(odds),result="pending")
        records.append(entry);seen.add(key)

    for market,rows in snapshot.get("rankings",{}).get("NBA",{}).items():
        for rank,r in enumerate(rows,1):
            if r.get("book")!="fanduel" or r.get("archived_pregame") or parse_time(r["start"])<=now:continue
            bounds=r.get("probability_range") or []
            spread=bounds[-1]-bounds[0] if len(bounds)==2 and r.get("models")==3 else None
            add(r,"published",rank,r.get("lower_probability"),spread)

    # Paired directional ML comparison on the same first complete snapshot.
    # Spread ensembles are not included until push probabilities are validated.
    for (_,market),pair in groups.items():
        if market!="h2h" or len(pair)!=2 or pair[0]["team"]==pair[1]["team"]:continue
        if not all(valid_probability(r.get(k)) for r in pair for k in FIELDS):continue
        for method,score in (("primary",lambda r:r["model_probability"]),
                             ("ensemble",lambda r:sum(r[k] for k in FIELDS)/3)):
            r=max(pair,key=lambda r:(score(r),r["team"]))
            add(r,method,None,score(r),max(r[k] for k in FIELDS)-min(r[k] for k in FIELDS))
    return records

def aggregate(rows):
    graded=[r for r in rows if r["result"] in ("win","loss","push")]
    wins=sum(r["result"]=="win" for r in graded)
    losses=sum(r["result"]=="loss" for r in graded)
    pushes=len(graded)-wins-losses
    units=sum((r["odds"]/100 if r["odds"]>0 else -100/r["odds"]) if r["result"]=="win" else -1 if r["result"]=="loss" else 0 for r in graded)
    return dict(selections=len(rows),wins=wins,losses=losses,pushes=pushes,pending=len(rows)-len(graded),
                accuracy=wins/(wins+losses) if wins+losses else None,
                roi=units/len(graded) if graded else None,units=units)

def summarize(records):
    groups=defaultdict(list)
    for r in records:
        prefix=(r["version"],r["method"],r["market"])
        groups[prefix+("all",)].append(r)
        if r["rank"] is not None:
            groups[prefix+("rank_"+str(r["rank"]),)].append(r)
        if r["disagreement"] is not None:
            groups[prefix+("spread_under_5pp" if r["disagreement"]<.05 else "spread_5pp_or_more",)].append(r)
        groups[prefix+("positive_raw_edge" if r["edge"]>0 else "nonpositive_raw_edge",)].append(r)
        groups[prefix+("probability_under_60" if r["model_probability"]<.6 else "probability_60_to_70" if r["model_probability"]<.7 else "probability_70_plus",)].append(r)
    return [dict(version=k[0],method=k[1],market=k[2],bucket=k[3],**aggregate(v)) for k,v in sorted(groups.items())]

def update(snapshot,histories,path=PATH):
    records=json.loads(path.read_text())["forecasts"] if path.exists() else []
    capture(records,snapshot)
    settle(records,histories)
    data=dict(updated=snapshot["updated"],forecasts=records,summary=summarize(records),
              note="First observed live FanDuel published ranking per event/market; rank is position in original cross-book list. Primary and ensemble are paired ML directional forecasts, not recommendations. Raw probability edge is not validated EV; spread pushes affect break-even. Paper ROI includes pushes in stake denominator. No historical reconstruction.")
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")
    temp.replace(path)
    return data
