"""Non-predictive NBA team reliability checks; no paid odds requests."""
import json
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from injury_review import URL, extract_injuries
from team_history import canonical

THRESHOLD = 6.0

def fetch():
    try:
        req = Request(URL, headers={"User-Agent": "SPORTS-EDGE research", "Accept": "application/json"})
        with urlopen(req, timeout=12) as response:
            records, available = extract_injuries(json.load(response))
        return records, available
    except Exception as exc:
        print("NBA team injury feed unavailable:", type(exc).__name__)
        return [], False

def apply(rows, records, available):
    by_team = {}
    for item in records:
        team = item.get("team")
        if team:
            by_team.setdefault(canonical(team), []).append(item)
    # Require a team-tagged response; a blank feed cannot establish availability.
    available = bool(available and by_team)
    gaps = {}
    for row in rows:
        if row.get("market") != "spreads" or row.get("book") != "fanduel":
            continue
        line, margin = row.get("line"), row.get("projected_margin")
        if isinstance(line, (int, float)) and isinstance(margin, (int, float)):
            key = row["event_id"]
            gaps[key] = max(gaps.get(key, 0), abs(line + margin))
    for row in rows:
        gap = gaps.get(row["event_id"])
        injuries = by_team.get(row["home"], []) + by_team.get(row["away"], [])
        # Absence from the public feed is not proof of health. Large gaps
        # always require manual review, even if no injuries are listed.
        status = ("feed unavailable or unmapped" if not available else
                  "reported injuries; verify lineup" if injuries else
                  "no listed injuries; lineup unconfirmed")
        review = gap is None or gap >= THRESHOLD or not available
        row["reliability"] = dict(market_gap=round(gap, 2) if gap is not None else None,
                                  review_required=review, parlay_eligible=not review,
                                  injury_status=status, injuries=injuries,
                                  source="ESPN public injury feed; not official participation",
                                  manual_availability_check_required=True)
    return dict(feed_available=available, records=len(records),
                threshold=THRESHOLD, flagged_games=len({r["event_id"] for r in rows if r["reliability"]["review_required"]}))

def annotate(rows):
    if not rows:
        return dict(status="no NBA quotes")
    records, available = fetch()
    health = apply(rows, records, available)
    health["fetched_at"] = datetime.now(timezone.utc).isoformat()
    return health
