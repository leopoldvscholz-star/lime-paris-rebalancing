#!/usr/bin/env python3
"""
D3 analyses: collect the lp_model.py runs into small tables and plots.

What it does
------------
Reads summary.json (and the duals_*.csv of the base weekday run) of the D3 runs in
reports/lp/d3/<name>/ and of the D2 hold-out runs in reports/lp/ho_*/, and writes:

    reports/d3/new_days.csv            (1) base plans on unseen days 27.10.-05.12. vs in-sample and hold-out
    reports/d3/sensitivity.csv         (2) h, v, Q, M, alpha (plan re-optimised), weekdays
    reports/d3/M_cap_duals.csv         (2) dual of the cap sum x <= M
    reports/d3/duals_top_cells.csv     (3) cells with the highest value of one extra morning bike
    reports/d3/duals_arrondissement.csv(3) duals and stockouts per arrondissement
    reports/d3/duals_hour.csv          (3) mean demand dual and lost trips per hour
    reports/d3/duals_headline.csv      (3) headline numbers of the duals
    reports/d3/*.png                   plots

Missing runs are skipped (printed), so the script can be re-run while runs finish.

Usage
-----
    python d3_tables.py
"""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

BASE = Path(__file__).resolve().parent
RUNS = BASE / "reports" / "lp" / "d3"
OUT = BASE / "reports" / "d3"
OUT.mkdir(parents=True, exist_ok=True)

BLUE, ORANGE, INK, INK2 = "#257de0", "#f47230", "#191919", "#666666"
BLUES = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": "#e6e6e6",
                     "grid.linewidth": 0.6, "axes.axisbelow": True})


def load(path):
    f = Path(path) / "summary.json"
    if not f.exists():
        print(f"missing: {path}")
        return None
    return json.loads(f.read_text())


def d3(name):
    return load(RUNS / name)


def row(label, run, ref=None):
    """One table row; ref = no-relocation run on the same days, for the % change."""
    if run is None:
        return None
    r = {"run": label, "days": len(run["days"]), "lost_per_day": run["lost_per_day"],
         "bikes_moved": run["bikes_moved"], "mean_dist_km": run["mean_distance_km"],
         "relocation_cost": run["relocation_cost"], "cost_per_day": run["objective"],
         "plan_bikes_dropped": run.get("plan_bikes_dropped", 0.0)}
    if ref is not None:
        r["lost_no_reloc"] = ref["lost_per_day"]
        r["lost_change_pct"] = 100 * (run["lost_per_day"] / ref["lost_per_day"] - 1)
        r["cost_no_reloc"] = ref["objective"]
        r["cost_change_pct"] = 100 * (run["objective"] / ref["objective"] - 1)
        r["avoided_per_bike"] = ((ref["lost_per_day"] - run["lost_per_day"]) / run["bikes_moved"]
                                 if run["bikes_moved"] > 0 else None)
    return r


def save(rows, fname):
    df = pd.DataFrame([r for r in rows if r is not None])
    df.round(3).to_csv(OUT / fname, index=False)
    return df


# ---- (1) new-day test ---------------------------------------------------------

run = "weekday_p3.5_R1.5_alpha0.5"
ho = BASE / "reports" / "lp"
rows = [
    row("weekday in-sample (02.-16.10.)", d3("base_weekday_duals"), d3("baseline_weekday")),
    row("weekend in-sample (03.-11.10.)", d3("base_weekend"), d3("baseline_weekend")),
]
for train, test in [("early", "late"), ("late", "early"), ("odd", "even"), ("even", "odd")]:
    rows.append(row(f"weekday hold-out {train}->{test}",
                    load(ho / f"ho_{test}_{run}_plan-ho_{train}_{run}"),
                    load(ho / f"ho_{test}_{run}_baseline")))
rows += [
    row("weekday new days, base plan", d3("new_weekday_plan"), d3("new_weekday_baseline")),
    row("weekday new days, re-optimised", d3("new_weekday_opt"), d3("new_weekday_baseline")),
    row("weekend new days, base plan", d3("new_weekend_plan"), d3("new_weekend_baseline")),
    row("weekend new days, re-optimised", d3("new_weekend_opt"), d3("new_weekend_baseline")),
]
new = save(rows, "new_days.csv")
print("\n(1) new-day test\n", new.round(1).to_string(index=False))

if len(new):
    show = new[new["run"].str.contains("in-sample|hold-out|base plan")]
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    ax.barh(show["run"], show["lost_change_pct"], color=BLUE, height=0.6)
    for y, v in enumerate(show["lost_change_pct"]):
        ax.text(v - 0.3, y, f"{v:.1f}%", va="center", ha="right", color=INK, fontsize=8)
    ax.axvline(0, color=INK2, lw=0.8)
    ax.set_xlim(show["lost_change_pct"].min() - 4, 0)
    ax.invert_yaxis()
    ax.set_xlabel("change in lost trips per day vs no relocation (%)")
    fig.suptitle("Fixed night plan: days it was fitted on vs unseen days", x=0.01, ha="left", color=INK)
    fig.tight_layout()
    fig.savefig(OUT / "new_days.png", dpi=200)
    plt.close(fig)

# ---- (2) sensitivity ------------------------------------------------------------

base, no_rel = d3("base_weekday_duals"), d3("baseline_weekday")
sweeps = {
    "h (EUR/bike, base 0.67)": [("h", v, f"h_{v}") for v in ["0.3", "1.0", "1.5"]],
    "v (EUR/km, base 1.30)": [("v", v, f"v_{v}") for v in ["0.65", "2.6", "5.2"]],
    "Q (bikes/van, base 15)": [("Q", v, f"Q_{v}") for v in ["5", "10", "30"]],
    "M (max bikes/night, base none)": [("M", v, f"M_{v}") for v in ["250", "500", "1000", "1500"]],
}
base_vals = {"h": "0.67", "v": "1.3", "Q": "15", "M": "none"}
rows = []
for title, items in sweeps.items():
    par = items[0][0]
    rows.append({"parameter": par, "value": base_vals[par], **row("base", base, no_rel)})
    for p, v, name in items:
        r = row(name, d3(name), no_rel)
        if r:
            rows.append({"parameter": p, "value": v, **r})
# alpha: plan re-optimised, compared with no relocation at the same alpha
rows.append({"parameter": "alpha", "value": "0.5", **row("base", base, no_rel)})
for a in ["0.25", "0.75"]:
    r = row(f"alpha_{a}", d3(f"alpha_{a}"), d3(f"alpha_{a}_baseline"))
    if r:
        rows.append({"parameter": "alpha", "value": a, **r})
sens = pd.DataFrame(rows)
sens.round(3).to_csv(OUT / "sensitivity.csv", index=False)
print("\n(2) sensitivity\n", sens[["parameter", "value", "lost_per_day", "lost_change_pct", "bikes_moved",
                                    "mean_dist_km", "cost_per_day"]].round(2).to_string(index=False))

caps = []
for m in ["250", "500", "1000", "1500"]:
    s = d3(f"M_{m}")
    if s and "dual_max_relocation" in s:
        caps.append({"M": int(m), "lost_per_day": s["lost_per_day"], "bikes_moved": s["bikes_moved"],
                     "dual_max_relocation": s["dual_max_relocation"],
                     "saving_per_extra_bike_allowed": -s["dual_max_relocation"]})
pd.DataFrame(caps).round(4).to_csv(OUT / "M_cap_duals.csv", index=False)

if len(sens):
    params = ["h", "v", "Q", "M", "alpha"]
    fig, axes = plt.subplots(2, len(params), figsize=(11, 4.4), sharey="row")
    for c, par in enumerate(params):
        d = sens[sens["parameter"] == par].copy()
        d["x"] = d["value"].replace("none", "2090").astype(float)   # M = none: plotted at bikes moved
        d = d.sort_values("x")
        for r, (col, lab) in enumerate([("lost_per_day", "lost trips / day"), ("bikes_moved", "bikes moved / night")]):
            ax = axes[r, c]
            ax.plot(d["x"], d[col], color=BLUE, lw=2, marker="o", ms=5)
            isbase = d["run"] == "base"
            ax.plot(d.loc[isbase, "x"], d.loc[isbase, col], ls="none", marker="o", ms=8,
                    mfc="white", mec=ORANGE, mew=2)
            if c == 0:
                ax.set_ylabel(lab)
            if r == 1:
                ax.set_xlabel(par + (" (base = no cap)" if par == "M" else ""))
        axes[0, c].set_title(par, color=INK, loc="left")
    fig.suptitle("Sensitivity, weekdays (orange ring = base case)", x=0.01, ha="left", color=INK)
    fig.tight_layout()
    fig.savefig(OUT / "sensitivity.png", dpi=200)
    plt.close(fig)

# ---- (3) duals of the base weekday LP --------------------------------------------

D = RUNS / "base_weekday_duals"
if (D / "duals_supply.csv").exists():
    cells = pd.read_csv(BASE / "model_input_lp" / "base" / "cells.csv")
    sup = pd.read_csv(D / "duals_supply.csv")
    start = pd.read_csv(D / "duals_start.csv")
    dem = pd.read_csv(D / "duals_demand_cell.csv")
    hour = pd.read_csv(D / "duals_hour.csv")
    rc = pd.read_csv(D / "reduced_costs.csv")
    plan = pd.read_csv(D / "cells.csv")

    c = (sup[["cell", "arrondissement", "s", "sent", "value_per_extra_night_bike"]]
         .merge(start[["cell", "value_per_extra_morning_bike"]], on="cell")
         .merge(dem[["cell", "dual_mean_over_hours", "dual_max_over_hours", "stockout_share"]], on="cell")
         .merge(plan[["cell", "received", "net_inflow", "lost_per_day"]], on="cell")
         .merge(cells[["cell", "x_km", "y_km", "lat", "lon"]], on="cell"))
    # One more physical bike at night in cell i relaxes (1) and (2) at once.
    c["value_per_extra_physical_night_bike"] = c["value_per_extra_night_bike"] + c["value_per_extra_morning_bike"]
    c.round(4).to_csv(OUT / "duals_cells.csv", index=False)
    c.nlargest(15, "value_per_extra_morning_bike").round(3).to_csv(OUT / "duals_top_cells.csv", index=False)

    arr = c.groupby("arrondissement").agg(
        cells=("cell", "count"), s=("s", "sum"), net_inflow=("net_inflow", "sum"),
        lost_per_day=("lost_per_day", "sum"),
        mean_value_morning_bike=("value_per_extra_morning_bike", "mean"),
        share_supply_binding=("value_per_extra_night_bike", lambda v: (v > 1e-6).mean()),
        mean_stockout_share=("stockout_share", "mean")).reset_index()
    arr.round(3).to_csv(OUT / "duals_arrondissement.csv", index=False)
    hour.round(4).to_csv(OUT / "duals_hour.csv", index=False)

    s = json.loads((D / "summary.json").read_text())
    unused = rc[rc["x"] <= 1e-6]
    used = rc[rc["x"] > 1e-6]
    head = {
        "cells": len(c),
        "cells_supply_binding": int((c["value_per_extra_night_bike"] > 1e-6).sum()),
        "cells_sending": int((c["sent"] > 1e-6).sum()),
        "cells_receiving": int((c["received"] > 1e-6).sum()),
        "mean_value_morning_bike_eur_day": c["value_per_extra_morning_bike"].mean(),
        "median_value_morning_bike_eur_day": c["value_per_extra_morning_bike"].median(),
        "cells_morning_bike_worth_0": int((c["value_per_extra_morning_bike"] < 1e-6).sum()),
        "max_value_morning_bike_eur_day": c["value_per_extra_morning_bike"].max(),
        "mean_value_movable_night_bike_eur_day": c["value_per_extra_night_bike"].mean(),
        "max_value_movable_night_bike_eur_day": c["value_per_extra_night_bike"].max(),
        "share_cell_hours_with_stockout": (c["stockout_share"]).mean(),
        "used_pairs": len(used),
        "unused_pairs": len(unused),
        "unused_pairs_rc_0": int((unused["rc"] < 1e-6).sum()),
        "median_rc_unused": unused["rc"].median(),
        "hour_highest_dual": int(hour.loc[hour["dual_mean_over_cells"].idxmax(), "t"]),
        "hour_most_lost": int(hour.loc[hour["lost_per_day"].idxmax(), "t"]),
        "objective": s["objective"],
    }
    pd.Series(head).to_frame("value").to_csv(OUT / "duals_headline.csv")
    print("\n(3) duals\n", pd.Series(head).round(3).to_string())
    print(arr.round(2).to_string(index=False))

    # map: value of one more bike in the morning, per cell
    bins = [-1e-9, 1e-6, 4, 5, 5.5, 6, 6.5, 1e9]
    labels = ["0", "0-4", "4-5", "5-5.5", "5.5-6", "6-6.5", "> 6.5"]
    c["cls"] = pd.cut(c["value_per_extra_morning_bike"], bins, labels=labels)
    colors = ["#efefef"] + BLUES[1:]
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    for lab, col in zip(labels, colors):
        d = c[c["cls"] == lab]
        ax.scatter(d["x_km"], d["y_km"], marker="s", s=14, color=col, label=f"{lab} ({len(d)})", lw=0)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.legend(title="EUR/day per extra\nmorning bike (cells)", fontsize=7, title_fontsize=7,
              loc="center left", bbox_to_anchor=(1.0, 0.5), frameon=False)
    ax.set_title("Dual of the morning-inventory constraint (2), base weekday plan", color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "duals_morning_bike_map.png", dpi=200)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(9, 3))
    hrs = hour["t"] + 6   # hour 1 = 07:00 on weekdays
    axes[0].bar(hrs, hour["dual_mean_over_cells"], color=BLUE, width=0.7)
    axes[0].axhline(0, color=INK2, lw=0.8)
    axes[0].set_title("mean demand dual (EUR/day per extra trip/hour)", color=INK, loc="left", fontsize=9)
    axes[1].bar(hrs, hour["lost_per_day"], color=BLUE, width=0.7)
    axes[1].set_title("lost trips per day", color=INK, loc="left", fontsize=9)
    for ax in axes:
        ax.set_xticks(range(7, 25, 2))
        ax.set_xlabel("hour starting (weekday, 7 = 07:00, 24 = 00:00)")
    fig.tight_layout()
    fig.savefig(OUT / "duals_hour.png", dpi=200)
    plt.close(fig)
