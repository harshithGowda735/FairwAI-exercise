"""Create bids.csv from the historical and currently open marketplace data.

The model is intentionally small and inspectable: OLS estimates our cost and
the market price, then the empirical residuals estimate the probability that a
candidate bid beats the lowest competing price.  We select at most ten jobs
and at most one bid per repeated-trip group.
"""
import csv
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def read_csv(name):
    with (ROOT / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def matrix_solve(a, b):
    n = len(b)
    aug = [list(map(float, a[i])) + [float(b[i])] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        aug[col], aug[pivot] = aug[pivot], aug[col]
        if abs(aug[col][col]) < 1e-12:
            raise ValueError("singular design matrix")
        scale = aug[col][col]
        aug[col] = [x / scale for x in aug[col]]
        for row in range(n):
            if row == col:
                continue
            scale = aug[row][col]
            aug[row] = [x - scale * y for x, y in zip(aug[row], aug[col])]
    return [aug[i][-1] for i in range(n)]


def fit_ols(rows, target):
    xrows = [[1.0, float(r["miles"]), float(r["pets"]), float(r["urgent"])] for r in rows]
    y = [float(r[target]) for r in rows]
    p = len(xrows[0])
    xtx = [[sum(x[i] * x[j] for x in xrows) for j in range(p)] for i in range(p)]
    xty = [sum(x[i] * value for x, value in zip(xrows, y)) for i in range(p)]
    beta = matrix_solve(xtx, xty)
    residuals = [value - sum(c * z for c, z in zip(beta, x)) for x, value in zip(xrows, y)]
    return beta, residuals


def predict(beta, row):
    x = [1.0, float(row["miles"]), float(row["pets"]), float(row["urgent"])]
    return sum(c * z for c, z in zip(beta, x))


def quantile(values, q):
    values = sorted(values)
    pos = (len(values) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return values[lo]
    return values[lo] + (values[hi] - values[lo]) * (pos - lo)


def main():
    history = read_csv("history.csv")
    open_rows = read_csv("open_listings.csv")
    won = [r for r in history if r["outcome"] == "won"]
    market_obs = [r for r in history if r["winning_price"] != ""]

    cost_beta, _ = fit_ols(won, "our_cost")
    market_beta, market_residuals = fit_ols(market_obs, "winning_price")

    def win_probability(row, bid):
        threshold = bid - predict(market_beta, row)
        return sum(residual > threshold for residual in market_residuals) / len(market_residuals)

    candidates = []
    for row in open_rows:
        cost = predict(cost_beta, row)
        market = predict(market_beta, row)
        low = max(1.0, cost + 1.0)
        high = max(low, market + quantile(market_residuals, 0.95))
        grid = [round(low + (high - low) * i / 80.0, 2) for i in range(81)]
        best = None
        for bid in grid:
            pwin = win_probability(row, bid)
            expected_profit = pwin * (bid - cost)
            if best is None or expected_profit > best["expected_profit"]:
                best = {"bid": bid, "cost": cost, "market": market,
                        "pwin": pwin, "expected_profit": expected_profit}
        best["id"] = row["id"]
        best["row"] = row
        candidates.append(best)

    groups = {}
    for c in candidates:
        r = c["row"]
        key = (r["customer"], r["origin"], r["dest"], r["miles"],
               r["pets"], r["urgent"], r["pickup_day"])
        groups.setdefault(key, []).append(c)
    group_best = [max(group, key=lambda c: c["expected_profit"]) for group in groups.values()]
    selected = sorted((c for c in group_best if c["expected_profit"] > 0),
                      key=lambda c: c["expected_profit"], reverse=True)[:10]
    selected_ids = {c["id"] for c in selected}

    with (ROOT / "bids.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "bid"])
        writer.writeheader()
        for row in open_rows:
            writer.writerow({"id": row["id"], "bid":
                             next((f"{c['bid']:.2f}" for c in selected if c["id"] == row["id"]), "")})

    estimated_profit = sum(c["expected_profit"] for c in selected)
    with (ROOT / "model_output.txt").open("w", encoding="utf-8") as f:
        f.write(f"cost_beta={cost_beta}\nmarket_beta={market_beta}\n")
        f.write(f"selected={len(selected)} expected_profit={estimated_profit:.2f}\n")
        for c in selected:
            f.write(f"id={c['id']} bid={c['bid']:.2f} cost={c['cost']:.2f} "
                    f"pwin={c['pwin']:.3f} expected_profit={c['expected_profit']:.2f}\n")
    print(f"Wrote bids.csv with {len(selected)} bids and {len(open_rows) - len(selected)} skips.")
    print(f"Estimated expected profit: ${estimated_profit:.2f}")


if __name__ == "__main__":
    main()
