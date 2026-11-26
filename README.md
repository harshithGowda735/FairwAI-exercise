# FairwAI Exercises

Solutions for the FairwAI Fellowship take-home exercises.

## Exercises

- `MC5203` — Marketplace pricing and bidding

Each exercise is kept in its own folder with its input data, solution code, generated output, and notes.

## Marketplace

The `MC5203` solution estimates operating cost and competing prices from historical listings, evaluates candidate bids by expected profit, enforces the ten-job capacity limit, avoids duplicate-trip bids, and writes the final `bids.csv` file.

### Solution approach

1. Read the historical listings and the currently open listings.
2. Use completed historical jobs to estimate our cost from distance, pet count, and urgency.
3. Use visible historical competitor prices to estimate the likely market price.
4. Test possible bid amounts and calculate the expected profit for each one.
5. Keep only profitable opportunities and choose at most one bid for repeated trips.
6. Select the ten highest-value jobs to respect the capacity limit.
7. Write a bid for selected jobs and leave the remaining listings blank.

The result is a reproducible bidding plan for all 65 open listings: 10 bids, 55 skips, and an estimated expected profit of approximately $594.

Run it from the repository root with:

```bash
python MC5203/solve_marketplace.py
```
