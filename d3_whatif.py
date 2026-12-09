#!/usr/bin/env python3
"""
D3 what-if runs: cost of a lost trip p, demand level, demand correction, fixed cost per van stop.

These are the analyses announced in D2 ("Next steps") that the first D3 draft did not have yet.
All runs use the base weekday inputs (model_input_lp/base, 10 October weekdays) unless noted.

    (a) p sweep          p = 1, 2, 5, 7 EUR per lost trip (base 3.50), plan re-optimised.
                         Also covers "riders walk to a neighbouring cell": if a share rho of
                         them finds a bike there, a lost trip only costs (1 - rho) * p, e.g.
                         rho = 20 / 40 % -> p = 2.80 / 2.10 (optimistic: neighbours always have a bike).
    (b) demand level     demand x 0.8 / 0.9 (20 / 10 % of the observed trips were Lime operations)
                         and x 1.2 (demand spike), each re-optimised and with the base plan kept
                         fixed; no relocation at the same level as reference.
    (c) demand correction  keep 0 % / 50 % of the empty-minute correction (base 100 %).
    (d) stop cost        MIP with a fixed cost f = 1, 2, 5, 10 EUR per used pair (van stop),
                         for two arrondissements (18th, 15th) because the full-city MIP is too large.

Usage
-----
    python d3_whatif.py --run                 # all runs with Gurobi (~1 h), skips runs already done
    python d3_whatif.py --run --solver highs  # same with HiGHS (much slower)
    python d3_whatif.py --tables              # -> reports/d3/whatif_*.csv, whatif.png

Runs are written to reports/lp/d3/whatif/<name>/ (not in git); the base runs
reports/lp/d3/base_weekday_duals and reports/lp/d3/baseline_weekday come from the D3 README.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
RUNS = BASE_DIR / "reports" / "lp" / "d3" / "whatif"
D3 = BASE_DIR / "reports" / "d3"
BASE_PLAN = BASE_DIR / "reports" / "lp" / "d3" / "base_weekday_duals" / "x.csv"
BASE_OPT = BASE_DIR / "reports" / "lp" / "d3" / "base_weekday_duals" / "summary.json"
BASE_NONE = BASE_DIR / "reports" / "lp" / "d3" / "baseline_weekday" / "summary.json"

P_VALUES = [1, 2, 5, 7]
SCALES = [0.8, 0.9, 1.2]
CORRECTIONS = [0, 0.5]
AREAS = [18, 15]
STOP_COSTS = [1, 2, 5, 10]


def run_list():
    """All runs as (name, extra arguments for lp_model.py)."""
    runs = []
    for p in P_VALUES:
        runs.append((f"p_{p:g}", ["--p", str(p)]))
    for sc in SCALES:
        runs.append((f"dscale_{sc:g}", ["--demand-scale", str(sc)]))
        runs.append((f"dscale_{sc:g}_baseline", ["--demand-scale", str(sc), "--baseline"]))
        runs.append((f"dscale_{sc:g}_baseplan", ["--demand-scale", str(sc), "--plan", str(BASE_PLAN)]))
    for lam in CORRECTIONS:
        runs.append((f"dcorr_{lam:g}", ["--demand-correction", str(lam)]))
        runs.append((f"dcorr_{lam:g}_baseline", ["--demand-correction", str(lam), "--baseline"]))
    for a in AREAS:
        runs.append((f"area{a}_baseline", ["--area", str(a), "--baseline"]))
        runs.append((f"area{a}_lp", ["--area", str(a)]))
        for f in STOP_COSTS:
            runs.append((f"area{a}_stop_{f:g}", ["--area", str(a), "--stop-cost", str(f), "--mip-gap", "0.01"]))
    return runs


def run_all(solver):
    if not BASE_PLAN.exists():
        sys.exit(f"missing {BASE_PLAN}: run the D3 base runs from the README first")
    for name, extra in run_list():
        out = RUNS / name
        if (out / "summary.json").exists():
            print(f"skip {name} (done)")
            continue
        cmd = [sys.executable, str(BASE_DIR / "lp_model.py"), *extra, "--solver", solver, "--out", str(out)]
        print("\n>>> " + " ".join(cmd), flush=True)
        subprocess.run(cmd, check=True)


def load(name):
    path = RUNS / name / "summary.json"
    return json.loads(path.read_text()) if path.exists() else None


def row(label, opt, none, p=None):
    """One table row: optimised run vs no relocation at the same setting."""
    p = opt["p"] if p is None else p
    lost0, lost = none["lost_per_day"], opt["lost_per_day"]
    cost0 = p * lost0
    return {"setting": label, "demand_per_day": round(opt["demand_per_day"]),
            "lost_no_reloc": round(lost0), "lost_plan": round(lost), "lost_change_pct": round(100 * (lost / lost0 - 1), 1),
            "bikes_moved": round(opt["bikes_moved"]), "mean_dist_km": round(opt["mean_distance_km"], 2),
            "relocation_cost": round(opt["relocation_cost"]), "cost_no_reloc": round(cost0),
            "cost_plan": round(opt["objective"]), "saving_per_day": round(cost0 - opt["objective"]),
            "avoided_per_bike": round((lost0 - lost) / opt["bikes_moved"], 2) if opt["bikes_moved"] > 0 else None}


def tables():
    base_opt = json.loads(BASE_OPT.read_text())
    base_none = json.loads(BASE_NONE.read_text())

    # (a) p sweep. No relocation does not depend on p (lost trips are the same).
    rows = [row(f"p = {p:g}", load(f"p_{p:g}"), base_none) for p in P_VALUES if load(f"p_{p:g}")]
    rows.append(row("p = 3.5 (base)", base_opt, base_none))
    tp = pd.DataFrame(rows)
    tp["p"] = tp["setting"].str.extract(r"p = ([\d.]+)").astype(float)
    tp = tp.sort_values("p")
    tp.to_csv(D3 / "whatif_p.csv", index=False)

    # (b) demand level and (c) demand correction.
    rows = [dict(row("base (x 1.0, full correction)", base_opt, base_none), fixed_base_plan_lost=None)]
    for sc in SCALES:
        opt, none, fixed = load(f"dscale_{sc:g}"), load(f"dscale_{sc:g}_baseline"), load(f"dscale_{sc:g}_baseplan")
        if opt and none:
            r = row(f"demand x {sc:g}", opt, none)
            if fixed:
                r["fixed_base_plan_lost"] = round(fixed["lost_per_day"])
                r["fixed_base_plan_change_pct"] = round(100 * (fixed["lost_per_day"] / none["lost_per_day"] - 1), 1)
                r["fixed_base_plan_saving"] = round(opt["p"] * none["lost_per_day"] - fixed["objective"])
            rows.append(r)
    for lam in CORRECTIONS:
        opt, none = load(f"dcorr_{lam:g}"), load(f"dcorr_{lam:g}_baseline")
        if opt and none:
            rows.append(row(f"{100 * lam:g} % of the demand correction", opt, none))
    td = pd.DataFrame(rows)
    td.to_csv(D3 / "whatif_demand.csv", index=False)

    # (d) fixed cost per van stop (MIP), per arrondissement.
    rows = []
    for a in AREAS:
        none = load(f"area{a}_baseline")
        if not none:
            continue
        for f, name in [(0, f"area{a}_lp")] + [(f, f"area{a}_stop_{f:g}") for f in STOP_COSTS]:
            opt = load(name)
            if not opt:
                continue
            r = row(f"{a}th, stop cost EUR {f:g}", opt, none)
            r.update({"arrondissement": a, "stop_cost": f, "stops": opt.get("pairs_used"),
                      "bikes_per_stop": round(opt["bikes_moved"] / opt["pairs_used"], 2) if opt.get("pairs_used") else None,
                      "mip_gap": opt.get("mip_gap")})
            rows.append(r)
    ts = pd.DataFrame(rows)
    ts.to_csv(D3 / "whatif_stop.csv", index=False)

    for name, t in [("p", tp), ("demand", td), ("stop", ts)]:
        print(f"\n=== whatif_{name}.csv ===")
        print(t.to_string(index=False))
    plot(tp, ts)


def plot(tp, ts):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    ax = axes[0]
    ax.plot(tp["p"], tp["bikes_moved"], "o-", color="#1f77b4", label="bikes moved per night")
    ax.set_xlabel("cost of a lost trip p (EUR)")
    ax.set_ylabel("bikes moved per night", color="#1f77b4")
    ax2 = ax.twinx()
    ax2.plot(tp["p"], -tp["lost_change_pct"], "s--", color="#d62728", label="lost trips avoided (%)")
    ax2.set_ylabel("lost trips avoided vs no relocation (%)", color="#d62728")
    ax2.set_ylim(0, max(25, (-tp["lost_change_pct"]).max() + 3))
    ax.axvline(3.5, color="grey", lw=0.8, ls=":")
    ax.set_title("Cost of a lost trip p (weekdays)")

    ax = axes[1]
    if len(ts):
        for a, g in ts.groupby("arrondissement"):
            ax.plot(g["stop_cost"], g["bikes_per_stop"], "o-", label=f"{a}th: bikes per stop")
        ax.set_xlabel("fixed cost per van stop (EUR)")
        ax.set_ylabel("bikes per stop")
        ax.legend(fontsize=8)
    ax.set_title("Fixed cost per stop (MIP, one arrondissement)")
    fig.tight_layout()
    fig.savefig(D3 / "whatif.png", dpi=160)
    print(f"\nfigure {D3 / 'whatif.png'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--tables", action="store_true")
    ap.add_argument("--solver", default="gurobi", choices=["gurobi", "highs"])
    a = ap.parse_args()
    if a.run:
        run_all(a.solver)
    if a.tables:
        tables()
    if not (a.run or a.tables):
        ap.print_help()
