"""Research-only paired NBA forecast audit using immutable pregame archive.
No live model changes, odds requests, or retrospective price assumptions.
"""
import argparse
import json
import math
from pathlib import Path
from datetime import datetime

FIELDS = ("model_probability", "shadow_probability", "efficiency_probability",
          "market_probability")
WEIGHTS = (0, .25, .5, .75, 1)

def valid_probability(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and 0 <= x <= 1

def date(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))

def paired_rows(archive):
    rows = {}
    for r in archive:
        if (r.get("sport"), r.get("book"), r.get("market")) != ("NBA", "fanduel", "h2h"):
            continue
        if r.get("result") not in ("win", "loss") or not all(valid_probability(r.get(k)) for k in FIELDS):
            continue
        try:
            captured, start = date(r["captured"]), date(r["start"])
            if captured >= start or not r.get("event_id"):
                continue
        except (KeyError, ValueError, TypeError):
            continue
        key = r["event_id"]
        if key not in rows or captured < date(rows[key]["captured"]):
            rows[key] = r
    return sorted(rows.values(), key=lambda r: (date(r["start"]), r["event_id"]))

def metrics(rows, predict):
    if not rows:
        return {"games": 0}
    pairs = [(predict(r), int(r["result"] == "win")) for r in rows]
    return dict(games=len(pairs), accuracy=sum((p >= .5) == bool(y) for p,y in pairs)/len(pairs),
                binary_brier=sum((p-y)**2 for p,y in pairs)/len(pairs),
                log_loss=-sum(math.log(max(1e-12,p if y else 1-p)) for p,y in pairs)/len(pairs))

def blend(r, weight):
    return weight*r["model_probability"] + (1-weight)*r["market_probability"]

def audit(archive):
    rows = paired_rows(archive)
    report = {"status": "research_only", "paired_games":len(rows),
              "note":"Scores refer to the archived model-selected side; binary Brier is half the two-outcome categorical Brier. No historical odds inferred.",
              "paired_metrics": {k:metrics(rows,lambda r,k=k:r[k]) for k in FIELDS},
              "holdout":{"status":"insufficient_sample"}}
    if len(rows) < 60:
        return report
    split = date(rows[int(.6*len(rows))]["start"]).date()
    train = [r for r in rows if date(r["start"]).date() < split]
    test = [r for r in rows if date(r["start"]).date() >= split]
    if len(train)<30 or len(test)<20:
        return report
    weight = min(WEIGHTS,key=lambda w:metrics(train,lambda r:blend(r,w))["binary_brier"])
    report["holdout"] = dict(status="experimental",split=split.isoformat(),training_games=len(train),
        model_weight=weight,baseline=metrics(test,lambda r:r["model_probability"]),
        market=metrics(test,lambda r:r["market_probability"]),
        challenger=metrics(test,lambda r:blend(r,weight)))
    return report

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--tracker",type=Path,default=Path("docs/team_tracker.json"))
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    report=json.dumps(audit(json.loads(args.tracker.read_text())["forecasts"]),indent=2)+"\n"
    if args.output:
        args.output.write_text(report)
    else:
        print(report,end="")

if __name__=="__main__":
    main()
