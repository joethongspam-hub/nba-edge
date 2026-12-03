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
