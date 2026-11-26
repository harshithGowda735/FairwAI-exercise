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

### What the solution does

The `EC5203` pipeline turns the marketing export into a clean, enriched lead
list for Sales. It processes the data in this order:

1. Reads the raw CSV and checks every row.
2. Removes junk rows, unusable email addresses, and leads whose move date is
   before `2026-11-01`.
3. Normalizes names, lowercase emails, US phone numbers into E.164 format,
   state names into two-letter codes, dates into `YYYY-MM-DD`, and source names.
4. Converts distances from kilometers to miles for leads from the `web` source.
5. Extracts the number of pets from the customer-entered pet description.
6. Deduplicates people using normalized email, or normalized name plus phone
   when both identify the same person. The first row survives and every removed
   row is recorded with a reason.
7. Enriches each surviving email through the local batch service to obtain
   `company_type`, `risk_score`, and `last_seen`.
8. Handles the service's API-version change, transient failures, rate limits,
   and a persistent cache so a second run does not spend credits again.
9. Calculates Sales revenue only for `individual` leads:

```text
expected revenue = miles × $1.10 × pet_count
```

The verified run produced 255 unique valid leads, 55 removed or merged rows,
and expected revenue of `$126,976.69`. The generated lead outputs remain local
because they contain personal data; `.gitignore` prevents them from being
committed accidentally.

Run it from the exercise folder while the provided local service is running:

```bash
python EC5203/pipeline.py
```
