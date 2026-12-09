#!/usr/bin/env python3
"""
D3 fleet-cost comparison: is one more bike worth more than it costs?

The dual of the morning-inventory constraint (2) of the base weekday LP is the
EUR/day saved if a cell had one more bike every morning (mean 5.22, median 5.95).
Here it is compared with the daily cost of owning one more e-bike,

    daily cost = purchase price / (365 x lifetime in years) + operating cost per day,

over an explicit grid of ASSUMED values. We found no documented Lime unit cost or
lifetime in our sources (repo, D1/D2 notes), so the grid is illustrative, not data.

Two value levels are compared:
    p = 3.50  base case. p is revenue per trip, so the dual is lost revenue, an
              upper bound on what an extra bike can earn.
    p = 1.00  lower end of the D2 range for p, close to the margin level (Lime's
              EBITDA per trip noted in D2 is about USD 0.70). Needs the run
              reports/lp/d3/p_1_duals (python lp_model.py --p 1 --duals --out reports/lp/d3/p_1_duals).

Caveats: duals are marginal (one bike); the weekend dual is not computed and the
weekday value is applied to every day; the value is a model value (Section 6).

Writes reports/d3/fleet_cost.csv, reports/d3/fleet_cost_breakeven.csv, reports/d3/fleet_cost.png

Usage: python d3_fleet_cost.py
"""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
OUT = BASE / "reports" / "d3"
RUNS = BASE / "reports" / "lp" / "d3"

# ASSUMED grid (not sourced): purchase price EUR, lifetime years, operating cost EUR/bike/day.
PRICES = [1000, 1500, 2000, 3000]
LIFETIMES = [1, 2, 3, 5]
OPEX = [0.0, 1.0, 2.0]


def morning_values(run):
    f = RUNS / run / "duals_start.csv"
    if not f.exists():
        print(f"missing {f}")
        return None
    return pd.read_csv(f)["value_per_extra_morning_bike"]


def main():
    levels = {"p=3.50 (revenue)": morning_values("base_weekday_duals"),
              "p=1.00 (near margin)": morning_values("p_1_duals")}
    levels = {k: v for k, v in levels.items() if v is not None}

    rows = []
    for P in PRICES:
        for L in LIFETIMES:
            for O in OPEX:
                cost = P / (365 * L) + O
                r = {"price_eur": P, "lifetime_years": L, "opex_eur_day": O, "cost_eur_day": cost}
                for name, v in levels.items():
                    tag = name.split()[0]
                    r[f"{tag}_mean_value"] = v.mean()
                    r[f"{tag}_share_cells_value_above_cost"] = float((v > cost).mean())
                rows.append(r)
    grid = pd.DataFrame(rows)
    grid.round(3).to_csv(OUT / "fleet_cost.csv", index=False)

    # Break-even purchase price: the highest price at which the mean value pays for the bike.
    be = []
    for name, v in levels.items():
        for stat, val in [("mean", v.mean()), ("median", v.median())]:
            for L in LIFETIMES:
                for O in OPEX:
                    be.append({"value_level": name, "statistic": stat, "value_eur_day": val,
                               "lifetime_years": L, "opex_eur_day": O,
                               "breakeven_price_eur": max(0.0, (val - O) * 365 * L)})
    be = pd.DataFrame(be)
    be.round(2).to_csv(OUT / "fleet_cost_breakeven.csv", index=False)
    print(be[be["statistic"] == "mean"].round(2).to_string(index=False))

    # Plot: daily cost vs lifetime for each price (opex 0 and 1), value levels as lines.
    fig, ax = plt.subplots(figsize=(6.2, 3.3))
    L = np.linspace(0.75, 5, 100)
    blues = ["#9dc8f7", "#6aabf1", "#2370cd", "#0e3d7e"]
    for P, c in zip(PRICES, blues):
        ax.plot(L, P / (365 * L), color=c, lw=1.4, label=f"EUR {P:,} bike, no opex")
        ax.plot(L, P / (365 * L) + 1.0, color=c, lw=1.0, ls="--")
    styles = {"p=3.50": "#f47230", "p=1.00": "#191919"}
    for name, v in levels.items():
        tag = name.split()[0]
        ax.axhline(v.mean(), color=styles[tag], lw=1.2, ls=":")
        ax.text(5, v.mean() - 0.1, f"value of one more morning bike, {name}: {v.mean():.2f}",
                ha="right", va="top", fontsize=7, color=styles[tag],
                bbox=dict(fc="white", ec="none", alpha=0.8, pad=1))
    ax.set_ylim(0, 8)
    ax.set_xlabel("assumed lifetime of an e-bike (years)")
    ax.set_ylabel("EUR per bike per day")
    ax.legend(fontsize=6.5, loc="upper right", title="dashed: + EUR 1/day opex", title_fontsize=6.5)
    fig.tight_layout()
    fig.savefig(OUT / "fleet_cost.png", dpi=200)
    print("written fleet_cost.csv, fleet_cost_breakeven.csv, fleet_cost.png")


if __name__ == "__main__":
    main()
