# FairwAI Exercises

Solutions for the FairwAI Fellowship take-home exercises.

## Exercises

- `MC5203` — Marketplace pricing and bidding
- `EC5203` — Automation and data engineering

Each exercise is kept in its own folder with its solution code, generated output, and notes. Private input files are kept locally and excluded from the repository.

## Marketplace

The `MC5203` solution estimates operating cost and competing prices from historical listings, evaluates candidate bids by expected profit, enforces the ten-job capacity limit, avoids duplicate-trip bids, and writes the final `bids.csv` file.

### Analysis and solution

We treated the 700 historical rows as two related datasets. The 91 jobs marked
`won` have a known `our_cost`, so they were used to estimate our operating cost.
The 609 rows with a known `winning_price` were used to estimate the market price.
Distance, pet count, and urgency were used as the main explanatory variables.

For both cost and market price, the code fits a small ordinary least-squares
linear model. This keeps the relationship visible and avoids overfitting a
small dataset. The cost estimate is based only on completed jobs. The market
estimate is based only on rows where the lowest competing price is observable.

The market model's historical residuals are then used as an empirical price
distribution. For each open listing, the program tests 81 possible bids. For a
candidate bid, it estimates the probability of winning by checking how often
the historical market residual would place the competitor above that bid. It
then calculates:

```text
expected profit = probability of winning × (bid − estimated cost)
```

The bid with the highest expected profit is retained for each listing. Listings
with non-positive expected profit are skipped. Reposted trips are grouped by
customer, route, distance, pet count, urgency, and pickup day; only the best
opportunity in each group is kept to avoid the duplicate-trip penalty. Finally,
the opportunities are sorted by expected profit and the top ten are selected,
which satisfies the completion-capacity constraint.

The result is a reproducible bidding plan for all 65 open listings: 10 bids, 55
skips, and an estimated expected profit of approximately $594.

Run it from the repository root with:

```bash
python MC5203/solve_marketplace.py
```

## Automation and data engineering

The `EC5203` solution cleans and validates the raw lead export, normalizes names,
emails, phones, states, dates, sources, and distance units, removes invalid rows,
deduplicates people, and enriches each surviving lead through the local batch API.
It handles API version changes, transient failures, rate limits, and persistent
caching so a second run does not spend credits again. It writes `leads_clean.csv`,
`removed.csv`, `api_log.jsonl`, and `NOTES.md`.

Run it from the exercise folder while the provided local service is running:

```bash
python EC5203/pipeline.py
```
