"""Read-only, FanDuel-only quant diagnostics from the existing team paper archive."""
import argparse
import json
import math
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from team_benchmark import paired_probabilities, profit

SPORTS = ("NBA", "NFL", "NHL")
MARKETS = ("h2h", "spreads")
CENTRAL = ZoneInfo("America/Chicago")
SETTLED = {"win", "loss", "push"}
MIN_DAYS = 10
RESAMPLES = 2000
EPSILON = 1e-6


def aware_time(value):
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.utcoffset() is not None else None
    except (ValueError, TypeError, AttributeError):
        return None


def pregame_rows(rows):
    """Only earliest valid pregame capture per sport, event and market."""
    by_key = {}
    for row in rows:
        sport, market, event = (row.get(k) for k in ("sport", "market", "event_id"))
        if row.get("book") != "fanduel" or sport not in SPORTS or market not in MARKETS or not event:
            continue
        captured, start = (aware_time(row.get(k)) for k in ("captured", "start"))
        if captured is None or start is None or captured >= start:
            continue
        key = sport, market, event
        if key not in by_key or captured < by_key[key][0]:
            by_key[key] = captured, start, row
    return sorted(by_key.values(), key=lambda item: (item[1], item[2]["event_id"]))


def log_loss(p, y):
    p = min(1 - EPSILON, max(EPSILON, p))
    return -math.log(p if y else 1 - p)


def calibration(predictions):
    bins = defaultdict(list)
    for p, y in predictions:
        bins[min(9, int(p * 10))].append((p, y))
    return [dict(low=i / 10, high=(i + 1) / 10, n=len(pairs),
                 expected=sum(p for p, _ in pairs) / len(pairs),
                 observed=sum(y for _, y in pairs) / len(pairs))
            for i, pairs in sorted(bins.items())]


def uncertainty(by_day):
    """Paired bootstrap by Central game date, preserving within-day dependence."""
    n = len(by_day)
    if n < MIN_DAYS:
        return None
    days = [(len(values), sum(x for x, _ in values), sum(y for _, y in values))
            for _, values in sorted(by_day.items())]
    rng = random.Random(20261203)
    estimates = ([], [])
    for _ in range(RESAMPLES):
        picked = rng.choices(days, k=n)
        count = sum(k for k, _, _ in picked)
        for i, dest in enumerate(estimates, start=1):
            dest.append(sum(block[i] for block in picked) / count)
    for dest in estimates:
        dest.sort()
    lo, hi = int(.025 * (RESAMPLES - 1)), int(.975 * (RESAMPLES - 1))
    return {label: [dest[lo], dest[hi]] for label, dest in zip(("brier", "log_loss"), estimates)}


def paper_record(results, daily_units):
    n = len(results)
    w, l = results.count("win"), results.count("loss")
    total = peak = drawdown = 0.0
    for _, units in sorted(daily_units.items()):
        total += units
        peak = max(peak, total)
        drawdown = max(drawdown, peak - total)
    return dict(games=n, wins=w, losses=l, pushes=n-w-l,
                win_rate=w / (w+l) if w+l else None, units=total if n else None,
                roi=total / n if n else None, max_drawdown_units=drawdown if n else None)


def group_report(rows):
    pending = settled = excluded = pushes = 0
    probability = ([], [])
    squared, losses = ([], []), ([], [])
    outcomes, units = ([], []), (defaultdict(float), defaultdict(float))
    deltas = defaultdict(list)
    for _, start, row in rows:
        result = row.get("result")
        if result not in SETTLED:
            pending += 1
            continue
        settled += 1
        pair = paired_probabilities(row)
        if pair is None:
            excluded += 1
            continue
        day = start.astimezone(CENTRAL).date().isoformat()
        ref = row["market_reference"]
        market_result = result
        if ref["team"] != row["team"] and result != "push":
            market_result = "loss" if result == "win" else "win"
        for i, (outcome, price) in enumerate(((result, row["odds"]), (market_result, ref["odds"]))):
            outcomes[i].append(outcome)
            units[i][day] += profit(outcome, price)
        if result == "push":
            pushes += 1
            continue
        y = int(result == "win")
        for i, p in enumerate(pair):
            probability[i].append((p, y))
            squared[i].append((p - y) ** 2)
            losses[i].append(log_loss(p, y))
        deltas[day].append((squared[1][-1] - squared[0][-1], losses[1][-1] - losses[0][-1]))
    n = len(probability[0])
    model, market = (dict(brier=sum(squared[i]) / n if n else None,
                          log_loss=sum(losses[i]) / n if n else None,
                          calibration=calibration(probability[i]),
                          paper=paper_record(outcomes[i], units[i])) for i in (0, 1))
    curve = []
    m = b = 0.0
    for day in sorted(units[0]):
        m += units[0][day]
        b += units[1][day]
        curve.append(dict(date=day, model_units=m, market_units=b))
    return dict(archived=len(rows), unsettled=pending, settled=settled,
                unmatched=excluded, matched_pushes=pushes, scored=n,
                scored_dates=len(deltas), model=model, market=market,
                improvement={k: market[k] - model[k] if n else None for k in ("brier", "log_loss")},
                interval95=uncertainty(deltas), daily_curve=curve)


def build(tracker):
    groups = defaultdict(list)
    for item in pregame_rows(tracker["forecasts"]):
        row = item[2]
        groups[(row["sport"], row["market"])].append(item)
    reports = {sport: {market: group_report(groups[sport, market]) for market in MARKETS}
               for sport in SPORTS}
    return dict(schema_version=1, book="fanduel", timezone="America/Chicago",
                archive_updated=tracker.get("updated"), settled_updated=tracker.get("settlement_updated"),
                min_bootstrap_dates=MIN_DAYS, resamples=RESAMPLES, reports=reports)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, default=Path("docs/team_tracker.json"))
    cli.add_argument("--output", type=Path, default=Path("docs/quant_performance.json"))
    args = cli.parse_args()
    data = build(json.loads(args.input.read_text(encoding="utf-8")))
    temp = args.output.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(args.output)


if __name__ == "__main__":
    main()
