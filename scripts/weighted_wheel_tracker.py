"""Forward-only weighted random moneyline experiment; no live pick changes."""
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from datetime import datetime, timezone
from nba_team_model import parse_time
from team_tracker import settle

PATH = Path("docs/weighted_wheel_tracker.json")
VERSION = "weighted-wheel-v1"

def draw(sport, event_id):
    # Fixed uniform pseudorandom draw per event, auditable and immune to reruns.
    digest = hashlib.sha256(f"{VERSION}:{sport}:{event_id}".encode()).digest()
    return (int.from_bytes(digest[:8], "big") >> 11) / 2**53

def capture(records, snapshot, now=None):
    if snapshot.get("odds_mode") != "live":
        return records
    now = max(parse_time(snapshot["updated"]), now or datetime.now(timezone.utc))
    seen = {(r["sport"], r["event_id"]) for r in records}
    for sport, rows in snapshot["sports"].items():
        if sport not in ("NBA", "NFL", "NHL"):
            continue
        groups = defaultdict(list)
        for row in rows:
            if row.get("book") == "fanduel" and row.get("market") == "h2h" and not row.get("archived_pregame"):
                groups[row["event_id"]].append(row)
        for event, pair in groups.items():
            if (sport, event) in seen or len(pair) != 2:
                continue
            a, b = pair
            if any(a[k] != b[k] for k in ("home", "away", "start")) or {a["team"], b["team"]} != {a["home"], a["away"]} or a["home"] == a["away"] or parse_time(a["start"]) <= now:
                continue
            if not all(isinstance(r.get("model_probability"), (float, int)) and not isinstance(r["model_probability"], bool) and math.isfinite(r["model_probability"]) and 0 <= r["model_probability"] <= 1 for r in pair):
                continue
            home, away = sorted(pair, key=lambda r: r["team"] != r["home"])
            total = home["model_probability"] + away["model_probability"]
            if total <= 0 or total > 1.00001:
                continue
            # Conditional on a winner; actual ties are graded as pushes.
            p = home["model_probability"] / total
            u = draw(sport, event)
            chosen = home if u < p else away
            favorite = max(pair, key=lambda r: (r["model_probability"], r["team"]))
            entry = {k: chosen[k] for k in ("event_id", "home", "away", "start", "book", "market", "team", "odds")}
            entry.update(sport=sport, version=VERSION, captured=now.isoformat(),
                         line=None, model_probability=chosen["model_probability"], push_probability=chosen.get("push_probability", 0),
                         home_probability=p, away_probability=1-p, draw=u,
                         favorite=favorite["team"], result="pending")
            records.append(entry)
            seen.add((sport, event))
    return records

def summarize(records):
    output = []
    for sport in ("All", "NBA", "NFL", "NHL"):
        rows = [r for r in records if sport == "All" or r["sport"] == sport]
        w = sum(r["result"] == "win" for r in rows)
        l = sum(r["result"] == "loss" for r in rows)
        p = sum(r["result"] == "push" for r in rows)
        fw = sum((r["result"] == "win") == (r["team"] == r["favorite"]) for r in rows if r["result"] in ("win", "loss"))
        output.append(dict(sport=sport, wins=w, losses=l, pushes=p, pending=len(rows)-w-l-p,
                           accuracy=w/(w+l) if w+l else None, favorite_wins=fw,
                           favorite_losses=w+l-fw, favorite_accuracy=fw/(w+l) if w+l else None))
    return output

def write(records, now, path=PATH):
    data = dict(updated=now.isoformat(), forecasts=records, summary=summarize(records),
                note="Research only. One fixed weighted draw per live FanDuel moneyline event; probabilities conditional on a winner. No historical reconstruction or real bets.")
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n")
    temp.replace(path)
    return data

def update(snapshot, histories, path=PATH):
    records = json.loads(path.read_text())["forecasts"] if path.exists() else []
    now = datetime.now(timezone.utc)
    capture(records, snapshot, now)
    settle(records, histories)
    return write(records, now, path)
