"""Research-only availability adjustment using verified historical player boxscores.

No historical injury report is inferred from a DNP. No model promotion or paid odds calls.
"""
import json
import math
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
from nba_team_model import cdf, parse_time
from roster_validation import norm
from team_history import canonical

LOGS = Path("docs/game_logs.json")
ARCHIVE = Path("docs/nba_injury_shadow_tracker.json")

def index_logs(logs, now):
    games = defaultdict(dict)
    for r in logs:
        try:
            t = parse_time(r["startsAt"])
            team = canonical(r["team"])
            pid = str(r["playerId"])
            m = float(r["minutes"])
            pts = float(r["player_points"])
            ast = float(r["player_assists"])
            reb = float(r["player_rebounds"])
            if not pid or not team or not now-timedelta(days=84) <= t < now:
                continue
            if not all(math.isfinite(x) for x in (m,pts,ast,reb)) or not 0 < m <= 65 or min(pts,ast,reb)<0:
                continue
            # Explicit team and event identity required; no inference from name.
            games[(team,str(r["gameId"]),t)][pid] = (norm(r["player"]),m,pts+.5*ast+.25*reb)
        except (KeyError,TypeError,ValueError):
            continue
    by_team=defaultdict(list)
    for (team,event,t), players in games.items():
        if 225 <= sum(v[1] for v in players.values()) <= 320 and len(players)>=8:
            by_team[team].append((t,players))
    return by_team

def team_adjustment(games, injuries, now):
    games=sorted(games,key=lambda g:g[0],reverse=True)
    if len(games)<8:
        return None
    # Use the same recency decay as the team baseline. Include zero minutes
    # in completed games where a player was absent.
    weights=[math.exp(-(now-t).total_seconds()/86400/35) for t,_ in games]
    total=sum(weights)
    ids=defaultdict(set)
    for _,players in games:
        for pid,(name,_,_) in players.items():
            ids[name].add(pid)
    minutes=defaultdict(float); production=defaultdict(float); appearances=defaultdict(int)
    for w,(_,players) in zip(weights,games):
        for pid,(_,m,p) in players.items():
            minutes[pid]+=w*m
            production[pid]+=w*p
            appearances[pid]+=1
    bench=[pid for pid,m in minutes.items() if 3<=m/total<=18 and appearances[pid]>=3]
    if not bench:
        return None
    replacement=sum(production[p] for p in bench)/sum(minutes[p] for p in bench)
    loss=0.; details=[]; unknown=[]
    seen=set()
    for item in injuries:
        status=norm(item.get("status"))
        # Out only: ambiguous day-to-day labels are not numeric probabilities.
        if status not in ("out","questionable","doubtful","daytoday","probable","available"):
            unknown.append(item.get("player")); continue
        if status in ("available","probable"):
            continue
        matches=ids.get(norm(item.get("player")),set())
        if len(matches)!=1:
            unknown.append(item.get("player"));continue
        pid=next(iter(matches))
        if pid in seen:continue
        seen.add(pid)
        if appearances[pid]<3:
            unknown.append(item.get("player"));continue
        baseline_minutes=minutes[pid]/total
        rate=production[pid]/minutes[pid]
        if status!="out":
            unknown.append(item.get("player"));continue
        # A conservative, uncalibrated scoring-production proxy, not RAPM.
        # Shrink and cap to avoid treating raw boxscore production as causal.
        impact=min(4.,max(0.,baseline_minutes*(rate-replacement)*.35))
        loss+=impact
        details.append(dict(player=item.get("player"),baseline_minutes=round(baseline_minutes,2),
                            production_per_minute=round(rate,3),replacement_rate=round(replacement,3),
                            estimated_points_lost=round(impact,2)))
    return dict(loss=round(min(12.,loss),3),players=details,unresolved=unknown,games=len(games))

def annotate(rows, logs, now, history=None):
    index=index_logs(logs,now)
    # Compare boxscore coverage to completed baseline games, not just count.
    expected=defaultdict(int)
    for t,h,a,_,_ in history or []:
        if now-timedelta(days=84)<=t<now:
            expected[h]+=1;expected[a]+=1
    cache={}
    for r in rows:
        r["injury_shadow_status"]="unavailable"
        rel=r.get("reliability") or {}
        if rel.get("injury_status") not in ("reported injuries; verify lineup","no listed injuries; lineup unconfirmed"):
            continue
        if r.get("projected_margin") is None:continue
        # Current injury listings cannot be projected to distant future games.
        if not now<parse_time(r["start"])<=now+timedelta(hours=24):continue
        for team in (r["home"],r["away"]):
            if team not in cache:
                games=index.get(team,[])
                coverage=len(games)/expected[team] if expected[team] else 0
                cache[team]=team_adjustment(games,[x for x in rel.get("injuries",[]) if canonical(x.get("team"))==team],now) if coverage>=.8 else None
        h,a=cache[r["home"]],cache[r["away"]]
        if h is None or a is None:continue
        adjustment=a["loss"]-h["loss"]
        if r["team"]==r["away"]:adjustment=-adjustment
        margin=r["projected_margin"]+adjustment
        threshold=-(r.get("line") or 0)
        probability=cdf(margin/12) if r["market"]=="h2h" else 1-cdf((math.floor(threshold)+.5-margin)/12)
        r.update(injury_shadow_status="partial" if h["unresolved"] or a["unresolved"] else "research_only",
                 injury_shadow_margin=round(margin,2),injury_shadow_probability=round(probability,6),
                 injury_shadow_adjustment=round(adjustment,2),injury_shadow_home=h,injury_shadow_away=a)
    return dict(status="research_only",modeled_games=len({r["event_id"] for r in rows if "injury_shadow_margin" in r}),
                partial_games=len({r["event_id"] for r in rows if r.get("injury_shadow_status")=="partial"}),
                note="Out-only boxscore proxy; uncertain or unmatched players unresolved. Not validated, not used for rankings.")

def update_archive(rows,history,now,path=ARCHIVE):
    old=json.loads(path.read_text()) if path.exists() else {"forecasts":[]}
    records=old["forecasts"]
    seen={r["event_id"] for r in records}
    for r in rows:
        if r.get("book")!="fanduel" or r.get("market")!="h2h" or r["team"]!=r["home"]:continue
        if r.get("injury_shadow_status")!="research_only" or r["event_id"] in seen:continue
        if parse_time(r["start"])<=now:continue
        records.append({k:r[k] for k in ("event_id","home","away","start","projected_margin","model_probability","injury_shadow_margin","injury_shadow_probability")}|{"captured":now.isoformat(),"actual_margin":None})
        seen.add(r["event_id"])
    for r in records:
        if r["actual_margin"] is not None:continue
        matches=[g for g in history if g[1]==r["home"] and g[2]==r["away"] and abs(g[0]-parse_time(r["start"]))<timedelta(hours=6)]
        if len(matches)==1:r["actual_margin"]=matches[0][3]
    graded=[r for r in records if r["actual_margin"] is not None]
    summary={"settled":len(graded),"pending":len(records)-len(graded)}
    for label,margin,prob in (("baseline","projected_margin","model_probability"),("injury_shadow","injury_shadow_margin","injury_shadow_probability")):
        summary[label+"_mae"]=sum(abs(r[margin]-r["actual_margin"]) for r in graded)/len(graded) if graded else None
        summary[label+"_brier"]=sum((r[prob]-(r["actual_margin"]>0))**2 for r in graded)/len(graded) if graded else None
        summary[label+"_accuracy"]=sum((r[prob]>=.5)==(r["actual_margin"]>0) for r in graded)/len(graded) if graded else None
    result=dict(updated=now.isoformat(),forecasts=records,summary=summary,note="First complete pregame forecast per game; matched baseline; partial forecasts excluded. Binary Brier. No retrospective injury labels.")
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    tmp.replace(path)
    return summary

def run(rows,history,now):
    logs=json.loads(LOGS.read_text()).get("logs",[])
    result=annotate(rows,logs,now,history)
    result["forward_audit"]=update_archive(rows,history,now)
    return result
