#!/usr/bin/env python3
"""
LP rebalancing model for Lime e-bikes in Paris, solved with Gurobi (gurobipy).

What it does
------------
At night, a van moves x[i,j] bikes from cell i to a nearby cell j. The same
night plan is used for every day k of the chosen day type. During the day,
riders take bikes where they are (served trips y) or, if the cell is empty,
the trip is lost (l). Every served trip brings its bike back within the same
hour, spread over the cells like the observed returns of that hour, so the
fleet stays constant (--fixed-returns uses the observed returns r instead).
The model chooses the night plan that minimises

    relocation cost  +  average cost of lost trips per day

    min  sum_{(i,j) in A} c[i,j] x[i,j]  +  (1/|K|) sum_{i,t,k} p l[i,t,k]
    c[i,j] = h + v * dist[i,j] / Q

    h  handling cost per bike (pick up + drop off)
    v  van cost per km, shared by the Q bikes it carries
    p  lost profit of one lost trip

Reads (written by build_model_inputs.py, default folder model_input_lp/base)
-----
    cells.csv       cells with arrondissement
    s.csv           s[i]: bikes in the cell at night, per day type
    hourly.csv.gz   r[i,t,k] returns and d[i,t,k] demand, per day type
    arcs.csv.gz     dist[i,j] between cell centres

Writes (into --out, default reports/lp/<run name>/, ignored by git)
------
    summary.json    the key results of this run
    x.csv           the night plan: all pairs (i, j) with x[i,j] > 0
    cells.csv       per cell: s, bikes given away, bikes received, net inflow, lost trips per day

  only with --duals (dual values and reduced costs of the LP, see write_duals):
    duals_supply.csv        per cell: dual of (1) supply, value of one extra bike at night
    duals_demand_cell.csv   per cell: dual of (6) demand (mean and max over hours), stockout share
    duals_hour.csv          per hour: mean demand dual over cells, lost trips per day
    duals_start.csv         per cell: dual of (2) morning inventory, value of one extra morning bike
    reduced_costs.csv       per pair (i, j): distance, x and reduced cost of x

Usage
-----
    python lp_model.py --area 18                  # small test, 18th arrondissement
    python lp_model.py                            # all Paris, weekdays
    python lp_model.py --baseline                 # no relocation (x = 0)
    python lp_model.py --day-type weekend --p 20 --R 1.0 --M 2000
    python lp_model.py --alpha 0.25               # less same-hour reuse of returned bikes
    python lp_model.py --fixed-returns            # first model version: returns r are fixed data
    python lp_model.py --input model_input_lp/disruption \
        --plan reports/lp/weekday_p3.5_R1.5_alpha0.5/x.csv   # test a fixed night plan on other days
    python lp_model.py --area 18 --duals          # also write dual values and reduced costs

  D3 what-ifs
    python lp_model.py --demand-scale 1.2         # demand 20 % higher in every cell and hour
    python lp_model.py --demand-scale 0.9         # 10 % of the observed trips were Lime operations
    python lp_model.py --demand-correction 0      # no correction for empty minutes (d = rentals)
    python lp_model.py --area 18 --stop-cost 5    # MIP: fixed cost of EUR 5 per used pair (van stop)
"""

import argparse
import json
import time
from pathlib import Path

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

BASE_DIR = Path(__file__).resolve().parent


# ---- Helper functions -------------------------------------------------------


def fix_plan(x, A, I, s, plan_path):
    """Set x to the night plan of an earlier run instead of optimising it.

    If a cell has fewer bikes at night than the plan wants to take away, all of
    its moves are scaled down by the same factor, so that constraint (1) still
    holds. Returns the number of planned bikes that could not be moved.
    """
    old_plan = pd.read_csv(plan_path)
    old_plan = old_plan[old_plan["i"].isin(I) & old_plan["j"].isin(I)]
    planned_sent = old_plan.groupby("i")["x"].sum()
    factor = {i: min(1.0, s[i] / planned_sent[i]) for i in planned_sent.index}

    # First no move at all, then exactly the (scaled) planned moves.
    for arc in A:
        x[arc].UB = 0
    dropped = 0.0
    for i, j, planned in zip(old_plan["i"], old_plan["j"], old_plan["x"]):
        x[i, j].LB = planned * factor[i]
        x[i, j].UB = planned * factor[i]
        dropped += planned * (1 - factor[i])
    print(f"fixed plan from {plan_path}: {old_plan['x'].sum():,.0f} bikes planned, "
          f"{dropped:,.1f} dropped because the origin cell had fewer bikes")
    return dropped


def write_results(out, run_name, args, model, cells, s, d, keys, A, dist, x, b, y, l, seconds, plan_dropped):
    """Save the night plan, per-cell results and key numbers, and print them.

    out, run_name, args   where to write and which run this is
    model                 the solved Gurobi model
    cells, s, d, keys     input data (cells table, night bikes, demand, all (i, t, k))
    A, dist               allowed pairs and their distance
    x, b, y, l            the model variables
    seconds               (build time, solve time)
    plan_dropped          bikes of a fixed plan that could not be moved (0 if no --plan)
    """
    I = list(cells["cell"])
    K = sorted({k for (i, t, k) in keys})
    T = sorted({t for (i, t, k) in keys})

    # Night plan: all pairs with x > 0.
    plan = pd.DataFrame([(i, j, dist[i, j], x[i, j].X) for (i, j) in A if x[i, j].X > 1e-6],
                        columns=["i", "j", "dist", "x"])
    plan.to_csv(out / "x.csv", index=False)
    moved = plan["x"].sum()
    mean_dist = (plan["x"] * plan["dist"]).sum() / moved if moved > 0 else 0.0

    # Trips per day, and the two parts of the cost.
    demand_per_day = sum(d.values()) / len(K)
    lost_per_day = sum(l[key].X for key in keys) / len(K)
    served_per_day = sum(y[key].X for key in keys) / len(K)
    lost_cost = args.p * lost_per_day
    relocation_cost = model.ObjVal - lost_cost

    # Fleet check: bikes in the city at the start of every hour (should equal sum(s)
    # for every t with endogenous returns; with --fixed-returns it drifts).
    fleet = pd.Series({(t, k): sum(b[i, t, k].X for i in I) for t in T for k in K})
    fleet_deviation = float((fleet - sum(s.values())).abs().max())

    # Per cell: bikes sent away, received, net inflow and lost trips per day.
    sent = {i: 0.0 for i in I}
    received = {i: 0.0 for i in I}
    for (i, j) in A:
        sent[i] += x[i, j].X
        received[j] += x[i, j].X
    lost_by_cell = {i: 0.0 for i in I}
    for (i, t, k) in keys:
        lost_by_cell[i] += l[i, t, k].X / len(K)
    per_cell = pd.DataFrame({"cell": I, "arrondissement": list(cells["arrondissement"]),
                             "s": [s[i] for i in I],
                             "sent": [sent[i] for i in I],
                             "received": [received[i] for i in I]})
    per_cell["net_inflow"] = per_cell["received"] - per_cell["sent"]
    per_cell["lost_per_day"] = [lost_by_cell[i] for i in I]
    per_cell.to_csv(out / "cells.csv", index=False)

    summary = {
        "run": run_name, "day_type": args.day_type, "days": K, "area": args.area, "baseline": args.baseline,
        "plan": args.plan, "plan_bikes_dropped": plan_dropped,
        "p": args.p, "h": args.h, "v": args.v, "Q": args.Q, "R": args.R, "M": args.M,
        "alpha": None if args.fixed_returns else args.alpha, "fixed_returns": args.fixed_returns,
        "demand_scale": args.demand_scale, "demand_correction": args.demand_correction,
        "stop_cost": args.stop_cost, "pairs_used": int(len(plan)),
        "mip_gap": model.MIPGap if model.IsMIP else None,
        "cells": len(I), "arcs": len(A), "variables": model.NumVars, "constraints": model.NumConstrs,
        "build_seconds": round(seconds[0], 1), "solve_seconds": round(seconds[1], 1),
        "objective": model.ObjVal,
        "relocation_cost": relocation_cost, "lost_cost_per_day": lost_cost,
        "demand_per_day": demand_per_day, "served_per_day": served_per_day, "lost_per_day": lost_per_day,
        "lost_share": lost_per_day / demand_per_day,
        "bikes_moved": moved, "mean_distance_km": mean_dist,
        # Sanity check: no cell gives away more than it has (constraint (1)).
        "max_sent_minus_s": float((per_cell["sent"] - per_cell["s"]).max()),
        # Fleet check: largest gap between bikes in the city and sum(s), over all hours and days.
        "fleet_deviation": fleet_deviation,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))

    print(f"\n=== {run_name} ===")
    print(f"solve time {summary['solve_seconds']} s, objective {model.ObjVal:,.2f} EUR per day")
    print(f"lost trips per day   {lost_per_day:,.0f} of {demand_per_day:,.0f} ({summary['lost_share']:.1%})")
    print(f"bikes relocated      {moved:,.0f}, mean distance {mean_dist:.2f} km")
    print(f"relocation cost      {relocation_cost:,.2f} EUR")
    print(f"lost trips cost/day  {lost_cost:,.2f} EUR")
    print(f"served trips per day {served_per_day:,.0f}")
    print(f"max (sent - s)       {summary['max_sent_minus_s']:.6f}  (must be <= 0)")
    print(f"fleet deviation      {fleet_deviation:.6f} bikes  (max |sum_i b[i,t,k] - sum(s)|, 0 with endogenous returns)")
    if moved > 0:
        print("\nTop 10 net inflow (receive bikes):")
        print(per_cell.nlargest(10, "net_inflow").round(1).to_string(index=False))
        print("\nTop 10 net outflow (give bikes):")
        print(per_cell.nsmallest(10, "net_inflow").round(1).to_string(index=False))
    print(f"\nresults in {out}")


def write_duals(out, model, cells, s, keys, A, dist, x, l, supply_c, start_c, demand_c, max_relocation_c):
    """Save the dual values (Pi) and reduced costs (RC) of the solved LP.

    Signs follow Gurobi for a minimisation: Pi = change of the objective (EUR per day)
    if the right-hand side of the constraint rises by 1.

    supply[i]       sent_i <= s_i. Pi <= 0 if binding. -Pi = EUR saved per day by one
                    more bike at night in cell i that may be relocated.
    start[i,k]      b[i,1,k] + sent_i - received_i == s_i. sum_k Pi = change of the
                    objective if cell i had one more bike every morning (Pi <= 0 usually).
    demand[i,t,k]   y + l == d. Pi <= p/|K|, because the extra trip can always be lost.
                    With --fixed-returns Pi is also >= 0. With endogenous returns Pi can be
                    < 0: a served trip brings its bike back to other cells (pi * Y), which
                    can save lost trips there.
                    dual_it = sum_k Pi = EUR per day if demand in cell i, hour t rises by
                    one trip on every day (at most p).

    The values are read as lists in the order of the keys (no extra dicts), so this
    also works for the full model with ~717k variables.
    Returns a dict with headline numbers for summary.json.
    """
    I = list(cells["cell"])
    K = sorted({k for (i, t, k) in keys})

    # (1) supply: one dual per cell.
    supply_pi = model.getAttr("Pi", [supply_c[i] for i in I])
    x_val = model.getAttr("X", [x[arc] for arc in A])
    sent = {i: 0.0 for i in I}
    for (i, j), value in zip(A, x_val):
        sent[i] += value
    supply = pd.DataFrame({"cell": I, "arrondissement": list(cells["arrondissement"]),
                           "s": [s[i] for i in I], "sent": [sent[i] for i in I],
                           "pi_supply": supply_pi})
    supply["value_per_extra_night_bike"] = -supply["pi_supply"] + 0.0   # + 0.0 turns -0.0 into 0.0
    supply.to_csv(out / "duals_supply.csv", index=False)

    # (6) demand: one dual per (i, t, k). Sum over the days k gives dual_it.
    hourly = pd.DataFrame(keys, columns=["cell", "t", "day"])
    hourly["pi"] = model.getAttr("Pi", [demand_c[key] for key in keys])
    hourly["lost"] = model.getAttr("X", [l[key] for key in keys])
    hourly["stockout"] = hourly["lost"] > 1e-6
    per_it = hourly.groupby(["cell", "t"]).agg(dual_it=("pi", "sum"), lost=("lost", "sum"),
                                               stockout=("stockout", "sum")).reset_index()

    # Per cell: mean and max over the hours of dual_it, share of (t, k) with lost trips.
    demand_cell = per_it.groupby("cell").agg(dual_mean_over_hours=("dual_it", "mean"),
                                             dual_max_over_hours=("dual_it", "max"),
                                             stockouts=("stockout", "sum"),
                                             hours=("t", "count")).reset_index()
    demand_cell["stockout_share"] = demand_cell["stockouts"] / (demand_cell["hours"] * len(K))
    demand_cell = demand_cell.drop(columns=["stockouts", "hours"])
    demand_cell = cells[["cell", "arrondissement"]].merge(demand_cell, on="cell", how="left")
    demand_cell.to_csv(out / "duals_demand_cell.csv", index=False)

    # Per hour: mean over the cells of dual_it, lost trips per day (sum_i mean_k l).
    demand_hour = per_it.groupby("t").agg(dual_mean_over_cells=("dual_it", "mean"),
                                          lost_per_day=("lost", "sum")).reset_index()
    demand_hour["lost_per_day"] /= len(K)
    demand_hour.to_csv(out / "duals_hour.csv", index=False)
    del hourly, per_it

    # (2) morning inventory: one dual per (i, k), summed over the days k.
    start_keys = [(i, k) for i in I for k in K]
    start_pi = model.getAttr("Pi", [start_c[key] for key in start_keys])
    start_sum = {i: 0.0 for i in I}
    for (i, k), value in zip(start_keys, start_pi):
        start_sum[i] += value
    start = pd.DataFrame({"cell": I, "arrondissement": list(cells["arrondissement"]),
                          "pi_start_sum": [start_sum[i] for i in I]})
    start["value_per_extra_morning_bike"] = -start["pi_start_sum"] + 0.0
    start.to_csv(out / "duals_start.csv", index=False)

    # Reduced costs of x: RC >= 0 for x at its lower bound 0 in a minimisation.
    # An unused pair with RC ~ 0 could enter the plan at no extra cost (alternative optimum).
    rc = pd.DataFrame({"i": [i for (i, j) in A], "j": [j for (i, j) in A],
                       "dist": [dist[arc] for arc in A], "x": x_val,
                       "rc": model.getAttr("RC", [x[arc] for arc in A])})
    rc.to_csv(out / "reduced_costs.csv", index=False)
    unused = rc[rc["x"] <= 1e-6]
    zero_rc = int((unused["rc"] < 1e-6).sum())

    headline = {
        "duals": True,
        "share_cells_supply_binding": float((supply["pi_supply"].abs() > 1e-6).mean()),
        "mean_value_per_extra_night_bike": float(supply["value_per_extra_night_bike"].mean()),
        "max_value_per_extra_night_bike": float(supply["value_per_extra_night_bike"].max()),
        "unused_arcs_zero_rc": zero_rc,
    }
    if max_relocation_c is not None:
        headline["dual_max_relocation"] = max_relocation_c.Pi

    print("\n=== duals ===")
    print(f"cells with binding supply       {headline['share_cells_supply_binding']:.1%}")
    print(f"value of extra night bike       mean {headline['mean_value_per_extra_night_bike']:.3f}, "
          f"max {headline['max_value_per_extra_night_bike']:.3f} EUR per day")
    if max_relocation_c is not None:
        print(f"dual of max_relocation          {headline['dual_max_relocation']:.4f} EUR per day per bike")
    print(f"unused pairs with RC < 1e-6     {zero_rc:,} of {len(unused):,} (alternative optima)")
    print("\n20 cheapest unused pairs (reduced cost):")
    print(unused.nsmallest(20, "rc").round(4).to_string(index=False))
    return headline


def solve_with_highs(out, run_name, args, model, cells, s, d, keys, A, dist, start_c, plan_dropped, build_seconds):
    """Solve the built gurobipy model with HiGHS instead of Gurobi (--solver highs).

    The model is written to an MPS file (allowed with the size-limited Gurobi licence,
    which refuses to optimise models above 2,000 variables), read and solved by HiGHS,
    and the variable values are matched back by name. Writes summary.json and x.csv
    with the same keys as write_results (minus the per-cell table and fleet check), and
    with --duals duals_start.csv (dual of (2), summed over the days, same sign as Gurobi Pi).
    """
    import highspy

    mps = out / "model.mps"
    model.write(str(mps))
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.readModel(str(mps))
    if args.stop_cost is not None:
        h.setOptionValue("mip_rel_gap", args.mip_gap)
    t0 = time.perf_counter()
    h.run()
    solve_seconds = time.perf_counter() - t0
    mps.unlink()
    status = h.getModelStatus()
    if status != highspy.HighsModelStatus.kOptimal:
        raise SystemExit(f"HiGHS: no optimal solution, status {h.modelStatusToString(status)}")
    lp_data, sol = h.getLp(), h.getSolution()
    col = dict(zip(lp_data.col_names_, sol.col_value))
    objective = h.getInfo().objective_function_value
    if args.stop_cost is not None:
        print(f"MIP (HiGHS): gap {h.getInfo().mip_gap:.2%}")

    I = list(cells["cell"])
    K = sorted({k for (i, t, k) in keys})
    xs = [(i, j, dist[i, j], col.get(f"x[{i},{j}]", 0.0)) for (i, j) in A]
    plan = pd.DataFrame([r for r in xs if r[3] > 1e-6], columns=["i", "j", "dist", "x"])
    plan.to_csv(out / "x.csv", index=False)
    moved = plan["x"].sum()
    mean_dist = (plan["x"] * plan["dist"]).sum() / moved if moved > 0 else 0.0
    demand_per_day = sum(d.values()) / len(K)
    lost_per_day = sum(col[f"l[{i},{t},{k}]"] for (i, t, k) in keys) / len(K)
    served_per_day = sum(col[f"y[{i},{t},{k}]"] for (i, t, k) in keys) / len(K)
    sent = {i: 0.0 for i in I}
    for (i, j, _, value) in xs:
        sent[i] += value
    summary = {
        "run": run_name, "solver": "highs", "day_type": args.day_type, "days": K, "area": args.area,
        "baseline": args.baseline, "plan": args.plan, "plan_bikes_dropped": plan_dropped,
        "p": args.p, "h": args.h, "v": args.v, "Q": args.Q, "R": args.R, "M": args.M,
        "alpha": None if args.fixed_returns else args.alpha, "fixed_returns": args.fixed_returns,
        "demand_scale": args.demand_scale, "demand_correction": args.demand_correction,
        "stop_cost": args.stop_cost, "pairs_used": int(len(plan)),
        "mip_gap": h.getInfo().mip_gap if args.stop_cost is not None else None,
        "cells": len(I), "arcs": len(A), "variables": model.NumVars, "constraints": model.NumConstrs,
        "build_seconds": round(build_seconds, 1), "solve_seconds": round(solve_seconds, 1),
        "objective": objective, "relocation_cost": objective - args.p * lost_per_day,
        "lost_cost_per_day": args.p * lost_per_day,
        "demand_per_day": demand_per_day, "served_per_day": served_per_day, "lost_per_day": lost_per_day,
        "lost_share": lost_per_day / demand_per_day, "bikes_moved": moved, "mean_distance_km": mean_dist,
        "max_sent_minus_s": max(sent[i] - s[i] for i in I),
    }
    if args.duals:
        row = dict(zip(lp_data.row_names_, sol.row_dual))
        start_sum = {i: sum(row[start_c[i, k].ConstrName] for k in K) for i in I}
        start = pd.DataFrame({"cell": I, "arrondissement": list(cells["arrondissement"]),
                              "pi_start_sum": [start_sum[i] for i in I]})
        start["value_per_extra_morning_bike"] = -start["pi_start_sum"] + 0.0
        start.to_csv(out / "duals_start.csv", index=False)
        summary["mean_value_morning_bike"] = float(start["value_per_extra_morning_bike"].mean())
        summary["median_value_morning_bike"] = float(start["value_per_extra_morning_bike"].median())
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\n=== {run_name} (HiGHS) ===")
    print(f"solve time {solve_seconds:.1f} s, objective {objective:,.2f} EUR per day")
    print(f"lost trips per day   {lost_per_day:,.0f} of {demand_per_day:,.0f}")
    print(f"bikes relocated      {moved:,.0f}, mean distance {mean_dist:.2f} km")
    if args.duals:
        print(f"value of one more morning bike: mean {summary['mean_value_morning_bike']:.3f}, "
              f"median {summary['median_value_morning_bike']:.3f} EUR per day")
    print(f"results in {out}")


# ---- Parameters -------------------------------------------------------------

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--input", default="model_input_lp/base", help="folder written by build_model_inputs.py")
parser.add_argument("--day-type", default="weekday", choices=["weekday", "weekend"])
parser.add_argument("--p", type=float, default=3.50, help="lost profit per lost trip (EUR)")
parser.add_argument("--h", type=float, default=0.67, help="handling cost per relocated bike (EUR)")
parser.add_argument("--v", type=float, default=1.30, help="van cost per km (EUR)")
parser.add_argument("--Q", type=float, default=15, help="bikes per van load")
parser.add_argument("--R", type=float, default=1.5, help="max relocation distance (km)")
parser.add_argument("--M", type=float, default=None, help="max bikes relocated per night (default: no limit)")
parser.add_argument("--area", type=int, default=None, help="only this arrondissement (1-20)")
parser.add_argument("--baseline", action="store_true", help="no relocation: fix all x = 0")
parser.add_argument("--alpha", type=float, default=None,
                    help="share of the bikes returned in an hour that can be rented again in the same hour "
                         "(default: calibrated value, 0.5 weekday, 0.75 weekend)")
parser.add_argument("--fixed-returns", action="store_true",
                    help="first model version: returns r are fixed data, constraints (4) and (5) without Y")
parser.add_argument("--plan", default=None,
                    help="x.csv of an earlier run: use this night plan instead of optimising x (a test, not an optimisation)")
parser.add_argument("--out", default=None, help="output folder (default reports/lp/<run name>)")
parser.add_argument("--duals", action="store_true",
                    help="also write dual values and reduced costs (duals_*.csv, reduced_costs.csv)")
parser.add_argument("--solver", default="gurobi", choices=["gurobi", "highs"],
                    help="gurobi (default) or highs: the same gurobipy model is written to an MPS file and "
                         "solved with HiGHS (highspy), e.g. when only the size-limited Gurobi licence is available. "
                         "With highs only summary.json, x.csv and (with --duals) duals_start.csv are written.")
parser.add_argument("--demand-scale", type=float, default=1.0,
                    help="multiply the demand d of every cell, hour and day by this factor (D3 what-if: "
                         "1.2 = demand spike, 0.9 / 0.8 = 10 / 20 %% of the observed trips were Lime operations)")
parser.add_argument("--demand-correction", type=float, default=1.0,
                    help="share lambda of the empty-minute correction that is kept: "
                         "d = rentals + lambda * (d - rentals). 1 = base case, 0 = observed rentals only")
parser.add_argument("--stop-cost", type=float, default=None,
                    help="fixed cost (EUR) per used relocation pair (i, j), i.e. per van stop. Adds a binary "
                         "z[i,j] per pair and turns the LP into a MIP; meant for one arrondissement (--area)")
parser.add_argument("--mip-gap", type=float, default=0.005, help="relative MIP gap for --stop-cost (default 0.5 %%)")
args = parser.parse_args()

# Calibrated alpha: with x = 0 the model then serves as many trips as were observed
# (weekday 0.5: -0.4 %, weekend 0.75: +0.1 %). The value used is stored in args.
if args.alpha is None:
    args.alpha = {"weekday": 0.5, "weekend": 0.75}[args.day_type]

p, h, v, Q, R, M, alpha = args.p, args.h, args.v, args.Q, args.R, args.M, args.alpha

# Run name: one part per setting, so that every run gets its own folder.
dataset = Path(args.input).name
run_name = ""
if dataset != "base":
    run_name += dataset + "_"                             # data set, e.g. disruption_
run_name += f"{args.day_type}_p{p:g}_R{R:g}"             # day type, lost profit p, radius R
if M:
    run_name += f"_M{M:g}"                                # limit on relocated bikes
if args.fixed_returns:
    run_name += "_fixed-returns"                          # first model version
else:
    run_name += f"_alpha{alpha:g}"                        # same-hour reuse share
if args.area:
    run_name += f"_area{args.area}"                       # one arrondissement only
if args.baseline:
    run_name += "_baseline"                               # x = 0
if args.plan:
    run_name += "_plan-" + Path(args.plan).parent.name    # fixed plan of another run
if args.demand_scale != 1.0:
    run_name += f"_dscale{args.demand_scale:g}"          # demand what-if
if args.demand_correction != 1.0:
    run_name += f"_dcorr{args.demand_correction:g}"      # share of the empty-minute correction
if args.stop_cost is not None:
    run_name += f"_stop{args.stop_cost:g}"                # fixed cost per van stop (MIP)

out = Path(args.out) if args.out else BASE_DIR / "reports" / "lp" / run_name
out.mkdir(parents=True, exist_ok=True)
input_dir = BASE_DIR / args.input

# ---- Load data --------------------------------------------------------------

t_start = time.perf_counter()

# Cells I, optionally only one arrondissement.
cells = pd.read_csv(input_dir / "cells.csv")
if args.area:
    cells = cells[cells["arrondissement"] == args.area]
I = list(cells["cell"])

# s[i]: bikes in cell i at night (mean over the days of this type).
s_table = pd.read_csv(input_dir / "s.csv")
s_table = s_table[(s_table["day_type"] == args.day_type) & s_table["cell"].isin(I)]
s = dict(zip(s_table["cell"], s_table["s"]))

# d[i,t,k] demand and r[i,t,k] returns, for every cell, hour t = 1..18 and day k.
hourly = pd.read_csv(input_dir / "hourly.csv.gz", usecols=["day_type", "day", "cell", "t", "r", "rentals", "d"])
hourly = hourly[(hourly["day_type"] == args.day_type) & hourly["cell"].isin(I)].copy()
# D3 what-ifs on demand (both 1 in the base case, so d is unchanged):
# keep only a share lambda of the empty-minute correction, then scale all demand.
hourly["d"] = hourly["rentals"] + args.demand_correction * (hourly["d"] - hourly["rentals"])
hourly["d"] = hourly["d"] * args.demand_scale
K = sorted(hourly["day"].unique())
T = sorted(hourly["t"].unique())
keys = list(zip(hourly["cell"], hourly["t"], hourly["day"]))
d = dict(zip(keys, hourly["d"]))
r = dict(zip(keys, hourly["r"]))

# pi[j,t,k]: share of all returns in hour t of day k that end in cell j (sums to 1 over j).
returns_per_hour = hourly.groupby(["t", "day"])["r"].sum()
pi = {(j, t, k): (r[j, t, k] / returns_per_hour[t, k] if returns_per_hour[t, k] > 0 else 0.0)
      for (j, t, k) in keys}

# A: pairs (i, j), i != j, at most R km apart, with distance dist[i,j] and cost c[i,j].
arcs = pd.read_csv(input_dir / "arcs.csv.gz")
arcs = arcs[(arcs["dist"] <= R) & arcs["i"].isin(I) & arcs["j"].isin(I)]
A = list(zip(arcs["i"], arcs["j"]))
dist = dict(zip(A, arcs["dist"]))
c = {(i, j): h + v * dist[i, j] / Q for (i, j) in A}

print(f"{len(I)} cells, {len(T)} hours, {len(K)} days ({args.day_type}: {', '.join(K)}), |A| = {len(A):,}")
print(f"sum(s) = {sum(s.values()):,.0f}, demand per day = {sum(d.values()) / len(K):,.0f}")

# ---- Build the model --------------------------------------------------------

model = gp.Model("lime_rebalancing")

# Variable x[i,j]: bikes moved at night from cell i to cell j (same plan every day).
# Constraint (8): non-negativity (lb=0), here and for all other variables.
x = model.addVars(A, lb=0, name="x")

# Variable b[i,t,k]: bikes in cell i at the start of hour t on day k. (8): b >= 0.
b = model.addVars(keys, lb=0, name="b")

# Variable y[i,t,k]: trips served in cell i in hour t on day k. (8): y >= 0.
y = model.addVars(keys, lb=0, name="y")

# Variable l[i,t,k]: trips lost in cell i in hour t on day k (rider found no bike). (8): l >= 0.
l = model.addVars(keys, lb=0, name="l")

# Baseline: no relocation at all.
if args.baseline:
    for arc in A:
        x[arc].UB = 0

# Fixed plan from an earlier run (a test, nothing is optimised in x).
plan_dropped = 0.0
if args.plan:
    plan_dropped = fix_plan(x, A, I, s, args.plan)

# Outgoing and incoming relocations of every cell, used in (1) and (2).
out_arcs = {i: [] for i in I}
in_arcs = {i: [] for i in I}
for (i, j) in A:
    out_arcs[i].append((i, j))
    in_arcs[j].append((i, j))
sent = {i: gp.quicksum(x[arc] for arc in out_arcs[i]) for i in I}
received = {i: gp.quicksum(x[arc] for arc in in_arcs[i]) for i in I}

# Objective: relocation cost + average cost of lost trips per day.
relocation_cost = gp.quicksum(c[arc] * x[arc] for arc in A)

# Optional (D3 what-if, --stop-cost f): a van stop costs f EUR, whatever it carries.
# Binary z[i,j] = 1 if pair (i, j) is used; x[i,j] <= s_i * z[i,j] (a cell can never send
# more than s_i, so s_i is a valid big-M). Objective + f * sum z. This makes the model a MIP.
z = None
if args.stop_cost is not None:
    z = model.addVars(A, vtype=GRB.BINARY, name="z")
    model.addConstrs((x[i, j] <= s[i] * z[i, j] for (i, j) in A), name="stop")
    relocation_cost = relocation_cost + args.stop_cost * z.sum()
    model.Params.MIPGap = args.mip_gap
lost_cost = (1 / len(K)) * gp.quicksum(p * l[key] for key in keys)
model.setObjective(relocation_cost + lost_cost, GRB.MINIMIZE)

# Constraint (1): supply.
# A cell cannot give away more bikes than it has at night.
supply_c = model.addConstrs((sent[i] <= s[i] for i in I), name="supply")

# Constraint (2): morning inventory.
# Bikes at the start of hour 1 = night bikes - bikes sent away + bikes received.
start_c = model.addConstrs((b[i, 1, k] == s[i] - sent[i] + received[i] for i in I for k in K), name="start")

if args.fixed_returns:
    # Constraint (4), first version: hourly inventory balance with the observed returns.
    # Bikes next hour = bikes now - trips served + bikes returned (data r).
    model.addConstrs((b[i, t + 1, k] == b[i, t, k] - y[i, t, k] + r[i, t, k]
                      for (i, t, k) in keys if t < len(T)), name="balance")

    # Constraint (5), first version: a cell can only serve trips with the bikes it has.
    model.addConstrs((y[key] <= b[key] for key in keys), name="serve")
else:
    # Variable Y[t,k]: all trips served in the city in hour t on day k. (8): Y >= 0.
    Y = model.addVars(T, K, lb=0, name="Y")

    # Constraint (3): Y is the sum of the served trips over all cells.
    model.addConstrs((Y[t, k] == gp.quicksum(y[i, t, k] for i in I) for t in T for k in K),
                     name="total_served")

    # Constraint (4): hourly inventory balance with returns that follow the served trips.
    # Every served bike comes back in the same hour, spread over the cells like the
    # observed returns of that hour (share pi). So the fleet stays exactly constant.
    # Bikes next hour = bikes now - trips served + this cell's share of all served trips.
    model.addConstrs((b[j, t + 1, k] == b[j, t, k] - y[j, t, k] + pi[j, t, k] * Y[t, k]
                      for (j, t, k) in keys if t < len(T)), name="balance")

    # Constraint (5): same-hour reuse.
    # A cell can serve the bikes it has at the start of the hour plus a share alpha
    # of the bikes returned to it during the hour (they can be rented again at once).
    model.addConstrs((y[i, t, k] <= b[i, t, k] + alpha * pi[i, t, k] * Y[t, k]
                      for (i, t, k) in keys), name="serve")

# Constraint (6): every trip asked for is either served or lost.
demand_c = model.addConstrs((y[key] + l[key] == d[key] for key in keys), name="demand")

# Constraint (7), optional: at most M bikes relocated per night.
max_relocation_c = None
if M is not None:
    max_relocation_c = model.addConstr(x.sum() <= M, name="max_relocation")

model.update()
t_built = time.perf_counter()
print(f"model: {model.NumVars:,} variables, {model.NumConstrs:,} constraints, "
      f"built in {t_built - t_start:.0f} s")

# ---- Solve ------------------------------------------------------------------

if args.solver == "highs":
    solve_with_highs(out, run_name, args, model, cells, s, d, keys, A, dist, start_c, plan_dropped,
                     t_built - t_start)
    raise SystemExit(0)

model.optimize()
t_solved = time.perf_counter()
if model.Status != GRB.OPTIMAL:
    raise SystemExit(f"no optimal solution, Gurobi status {model.Status}")
if z is not None:
    print(f"MIP: {sum(z[arc].X > 0.5 for arc in A):,} van stops (used pairs), gap {model.MIPGap:.2%}")

# ---- Results ----------------------------------------------------------------

write_results(out, run_name, args, model, cells, s, d, keys, A, dist, x, b, y, l,
              (t_built - t_start, t_solved - t_built), plan_dropped)

# Optional: dual values and reduced costs. Only an LP has them (this model is always an LP).
if args.duals:
    if model.IsMIP:
        print("\n--duals skipped: the model is not an LP, Gurobi has no dual values")
    else:
        if args.baseline or args.plan:
            # x is fixed by its bounds: duals of (1) are then 0 and the reduced costs of x
            # only show what a move would be worth, not a choice of the model.
            print("\nnote: x is fixed (--baseline or --plan), so supply duals and reduced costs of x "
                  "are trivial; start and demand duals are still meaningful")
        headline = write_duals(out, model, cells, s, keys, A, dist, x, l,
                               supply_c, start_c, demand_c, max_relocation_c)
        summary = json.loads((out / "summary.json").read_text())
        summary.update(headline)
        (out / "summary.json").write_text(json.dumps(summary, indent=2))
