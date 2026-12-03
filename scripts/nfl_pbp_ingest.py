"""Research-only nflverse play-by-play ingestion. No odds API or live picks."""
import argparse
import csv
import gzip
import json
import shutil
import tempfile
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

BASE = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_"
REQUIRED = {"game_id", "play_id", "game_date", "season", "posteam", "defteam",
            "play_type", "down", "ydstogo", "yardline_100", "game_seconds_remaining",
            "yards_gained", "passer_player_id", "receiver_player_id", "rusher_player_id"}
FIELDS = sorted(REQUIRED | {"season_type", "week", "qtr", "score_differential",
    "complete_pass", "interception", "sack", "fumble_lost", "touchdown",
    "pass_touchdown", "rush_touchdown", "field_goal_result", "extra_point_result",
    "two_point_conv_result", "epa", "no_play", "penalty", "shotgun", "no_huddle"})

def historical_rows(rows, cutoff, season):
    """Strict prior-calendar-day cutoff; preserve all play types for research."""
    if not REQUIRED.issubset(rows.fieldnames or []):
        raise ValueError("Missing required nflverse columns: " +
                         ", ".join(sorted(REQUIRED - set(rows.fieldnames or []))))
    seen = set()
    for row in rows:
        if int(row["season"]) != season:
            raise ValueError("Unexpected season")
        if date.fromisoformat(row["game_date"]) >= cutoff:
            continue
        key = (row["game_id"], row["play_id"])
        if not all(key) or key in seen:
            raise ValueError("Missing or duplicate play key: " + repr(key))
        seen.add(key)
        yield {k: row.get(k, "") for k in FIELDS}

def download(season, destination):
    url = BASE + str(season) + ".csv.gz"
    with urlopen(Request(url, headers={"User-Agent": "Sports Edge PBP research"}), timeout=90) as response:
        with destination.open("wb") as out:
            shutil.copyfileobj(response, out)

def ingest(source, destination, cutoff, season):
    destination.parent.mkdir(parents=True, exist_ok=True)
    games, counts = set(), {}
    count = 0
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp) / "plays.csv.gz"
        with gzip.open(source, "rt", encoding="utf-8-sig", newline="") as inp, gzip.open(staged, "wt", encoding="utf-8", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=FIELDS)
            writer.writeheader()
            for row in historical_rows(csv.DictReader(inp), cutoff, season):
                writer.writerow(row)
                count += 1
                games.add(row["game_id"])
                kind = row["play_type"] or "missing"
                counts[kind] = counts.get(kind, 0) + 1
        if not count:
            raise ValueError("No eligible historical plays")
        staged.replace(destination)
    return {"season": season, "cutoff_exclusive": cutoff.isoformat(),
            "plays": count, "games": len(games), "play_types": counts,
            "source": BASE + str(season) + ".csv.gz"}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons", nargs="+", type=int, required=True)
    parser.add_argument("--cutoff", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    for season in sorted(set(args.seasons)):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "raw.csv.gz"
            download(season, source)
            results.append(ingest(source, args.output / f"pbp_{season}.csv.gz", args.cutoff, season))
    manifest = {"status": "research_only", "seasons": results,
                "limitations": ["Current release may contain retrospective corrections",
                                "No roster availability or publication-time snapshots",
                                "Outcomes are labels, not pre-play features"]}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))

if __name__ == "__main__":
    main()
