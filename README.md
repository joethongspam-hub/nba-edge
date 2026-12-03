# nba-edge
NBA player prop analytics and betting value platform.

## Sports Edge: FanDuel forecast benchmark

The Historical performance tab compares Sports Edge and FanDuel no-vig
probabilities using the same archived pregame side, line, and result. It scores
one forecast per game and market. The binary Brier score is the mean squared
probability error (lower is better). Since the two-way market probability
assumes no push, the model win probability is divided by its non-push
probability and actual pushes are excluded from both scores. Legacy or
inconsistent records without a verifiable matched quote are counted separately.
A positive improvement means Sports Edge had lower error, not profitable bets.

The benchmark is refreshed when the paper tracker updates or settles. Daily and
cached context exports report the odds timestamp separately from the model
timestamp. No additional odds requests are made to compute the benchmark.

## Quant performance dashboard

Open **Quant** from Team Markets or visit `docs/quant.html` on GitHub Pages.
The existing final-score settlement workflow rebuilds the report offline from
`docs/team_tracker.json`. To regenerate it locally without any API requests:

```sh
python scripts/quant_performance.py
```

Reports are separated by NBA, NFL and NHL and by moneyline or spread. They
deduplicate first pregame FanDuel snapshots and score Sports Edge and the market
on the same selected side and outcomes. Binary metrics exclude pushes and use
conditional win probabilities; log loss caps extremes at 0.000001 and 0.999999.
The 95% paired intervals use 2,000 resamples of whole Central game dates and
are withheld until at least 10 scored dates. They are exploratory, not proof
of superiority across repeated tests or a recommendation.

Paper P/L is one hypothetical unit per matched game. The market strategy takes
the archived no-vig favorite, while the model strategy takes its archived
direction. Pushes return zero units. Equity and drawdown use end-of-game-date
net totals, so they do not show intraday drawdowns. The report does not change
forecasts, the weighted wheel, or the tracker histories.
