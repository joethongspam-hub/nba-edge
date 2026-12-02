"""Historical efficiency research; never writes production caches or rankings."""
import argparse
import json
import time
from datetime import datetime, timezone, date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
import nba_efficiency as eff
import nba_multiseason as multi
from team_history import parse_events, week

CACHE = Path(".research-cache/nba-efficiency-v1")

def events_for_season(year, now):
    # Populate/reuse the scoreboard cache established by multi-season research.
    games = multi.load_season(year, now)
    start = date(year, 10, 1)
    end = min(date(year+1, 6, 30), now.date())
    events = {}
    day = start
    while day <= end:
        path = multi.CACHE / (day.isoformat()+".json")
        batch = json.loads(path.read_text()) if path.exists() else week(multi.primary.BASE, day+timedelta(days=6))
        for e in batch:
            if not parse_events([e],now,"NBA"):
                continue
            if start <= eff.parse_time(e["date"]).date() <= end:
                events[str(e["id"])] = e
        day += timedelta(days=7)
    return games, events

def fetch_box(event):
    url = eff.BASE+"/summary?"+urlencode({"event":event["id"]})
    for attempt in range(3):
        try:
            with urlopen(Request(url,headers={"User-Agent":"NBA-EDGE/2.0 research dashboard"}),timeout=15) as response:
                return eff.extract(json.load(response),event)
        except HTTPError as exc:
            if exc.code not in (429,500,502,503,504) or attempt==2:
                raise
            try:
                delay = float(exc.headers.get("Retry-After", 2**attempt))
            except (ValueError,TypeError):
                delay = 2**attempt
            if delay > 60:
                raise
            time.sleep(max(1,delay))
        except (URLError,TimeoutError):
            if attempt==2:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("Unreachable retry state")

def matching(box, event, now):
    games = parse_events([event],now,"NBA")
    if len(games)!=1:
        return False
    t,h,a,m,neutral = games[0]
    try:
        return (eff.parse_time(box["time"])==t and box["home"]==h and box["away"]==a
                and box["hs"]-box["as_"]==m and box["neutral"]==neutral
                and 60<box["poss"]<170 and 0<box["pace"]<170)
    except (KeyError,ValueError,TypeError):
        return False

def read_cached(path,event,now):
    try:
        box=json.loads(path.read_text())
        return box if matching(box,event,now) else None
    except (OSError,ValueError):
        return None

def run(first,now,max_requests,output):
    CACHE.mkdir(parents=True,exist_ok=True)
    current=now.year if now.month>=10 else now.year-1
    seed=json.loads(eff.CACHE.read_text()) if eff.CACHE.exists() else {}
    attempted=0
    throttled=False
    seasons=[]
    for year in range(first,current+1):
        games,events=events_for_season(year,now)
        boxes=[]
        failed=0
        for key,event in sorted(events.items(),key=lambda item:item[1]["date"]):
            path=CACHE/(key+".json")
            box=read_cached(path,event,now)
            if box is None and matching(seed.get(key,{}),event,now):
                box=seed[key]
            if box is None and attempted<max_requests and not throttled:
                attempted+=1
                try:
                    box=fetch_box(event)
                    if not matching(box,event,now):
                        raise ValueError("Mismatched boxscore")
                    temp=path.with_suffix(".tmp")
                    temp.write_text(json.dumps(box))
                    temp.replace(path)
                except Exception as exc:
                    failed+=1
                    box=None
                    if isinstance(exc,HTTPError) and exc.code==429:
                        throttled=True
                    print("Boxscore unavailable",key,type(exc).__name__,flush=True)
                time.sleep(.20)
            if box is not None:
                boxes.append(box)
        result=multi.evaluate(games,boxes)
        expected=result["scoreboard"]["primary"]["games"]
        paired=result["efficiency_paired"]["primary"]["games"]
        coverage=len(boxes)/len(games) if games else 0
        pair_coverage=paired/expected if expected else 0
        eligible=coverage>=.95 and pair_coverage>=.95 and paired>=100
        season=dict(season=year,available_games=len(games),event_ids=len(events),
                    boxscores=len(boxes),failed=failed,box_coverage=coverage,
                    paired_coverage=pair_coverage,coverage_gate=eligible,
                    metrics=result if eligible else None)
        seasons.append(season)
        print(json.dumps(season),flush=True)
    report=dict(status="research_only" if all(s["coverage_gate"] for s in seasons) else "incomplete_coverage",
                updated=now.isoformat(),attempted=attempted,throttled=throttled,seasons=seasons,
                notes=["Fixed prior-day model; season-specific coverage gates. No historical odds or ROI.",
                       "Incomplete seasons withhold comparative metrics; resume to fill missing cache.",
                       "Existing efficiency model only; opponent-adjustment and recent-form variants are separate future research."])
    output.write_text(json.dumps(report,indent=2)+"\n")
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--first-season",type=int,default=2023)
    p.add_argument("--max-requests",type=int,default=5000)
    p.add_argument("--output",type=Path,default=Path("docs/nba_efficiency_history_research.json"))
    args=p.parse_args()
    run(args.first_season,datetime.now(timezone.utc),args.max_requests,args.output)

if __name__=="__main__":
    main()
