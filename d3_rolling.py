#!/usr/bin/env python3
"""
D3 rolling re-fit test: how much of the out-of-sample drop is recovered if the
night plan is re-fitted every week on the most recent days?

What it does
------------
The new days 27.10.-06.12. are split into six calendar weeks (Mon-Sun, 11.11.
excluded as a holiday; 01./02./06.12. drop out automatically as in the new-day
test). Each week gets its own model inputs (build_model_inputs.py), so s, r and
d of a test week are never seen when a plan for that week is fitted.

For every test week w = 2..6 and both day types the same days are evaluated with
four night plans (lp_model.py, all Paris, base parameters):

    none      no relocation (x = 0)                          --baseline
    october   the base plan fitted on 02.-16.10. (fixed)     --plan reports/lp/d3/base_*/x.csv
    lag1      plan fitted on week w-1 (fixed)                --plan .../fit_<w-1>/x.csv
    lag2      plan fitted on week w-2 (fixed, w >= 3)        --plan .../fit_<w-2>/x.csv
    oracle    plan re-optimised on week w itself (upper bound; also the fit used for w+1)

Steps (each can be run on its own; existing runs are skipped):

    python d3_rolling.py --build --data-dir ../lime-data/daily   # 6 input folders, ~1 min each
    python d3_rolling.py --run --solver highs                    # 50 LP runs (--solver: see lp_model.py)
    python d3_rolling.py --tables                                # reports/d3/rolling_*.csv/.png

Writes
------
    model_input_lp/roll_w1..w6/      inputs per week (not in git)
    reports/lp/d3/rolling/<run>/     lp_model.py outputs (not in git)
    reports/d3/rolling_refit.csv     one row per (day type, test week, plan)
    reports/d3/rolling_summary.csv   day-weighted means over the test weeks per (day type, plan)
    reports/d3/rolling_refit.png     lost trips vs no relocation per test week and plan
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUNS = BASE / "reports" / "lp" / "d3" / "rolling"
OUT = BASE / "reports" / "d3"

# Calendar weeks of the new-day period (Mon - Sun). 11.11. is a public holiday.
WEEKS = {
    "w1": ("2026-10-27", "2026-11-01", ""),            # Tue-Sun (Mon 26.10. is in the D2 disruption set)
    "w2": ("2026-11-02", "2026-11-08", ""),
    "w3": ("2026-11-09", "2026-11-15", "2026-11-11"),
    "w4": ("2026-11-16", "2026-11-22", ""),
    "w5": ("2026-11-23", "2026-11-29", ""),
    "w6": ("2026-11-30", "2026-12-06", ""),            # 01./02./06.12. drop out automatically
}
NAMES = list(WEEKS)
SOLVER = "gurobi"   # set by --solver
OCTOBER = {"weekday": "reports/lp/d3/base_weekday_duals/x.csv",
           "weekend": "reports/lp/d3/base_weekend/x.csv"}


def sh(cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=BASE)


def build(data_dir):
    for w, (first, last, excl) in WEEKS.items():
        out = BASE / "model_input_lp" / f"roll_{w}"
        if (out / "hourly.csv.gz").exists():
            print(f"skip build {w} (exists)")
            continue
        cmd = [sys.executable, "build_model_inputs.py", "--data-dir", data_dir,
               "--first-day", first, "--last-day", last, "--out", f"model_input_lp/roll_{w}"]
        if excl:
            cmd += ["--exclude", excl]
        sh(cmd)


def lp(name, inp, day_type, extra):
    out = RUNS / name
    if (out / "summary.json").exists():
        print(f"skip run {name} (exists)")
        return
    sh([sys.executable, "lp_model.py", "--input", f"model_input_lp/roll_{inp}", "--day-type", day_type,
        "--solver", SOLVER, "--out", str(out.relative_to(BASE))] + extra)


def run(day_types):
    for dt in day_types:
        # Fits (= oracle of that week, and the plan used one / two weeks later).
        for w in NAMES:
            lp(f"{dt}_fit_{w}", w, dt, [])
        for n, w in enumerate(NAMES[1:], start=1):
            lp(f"{dt}_none_{w}", w, dt, ["--baseline"])
            lp(f"{dt}_october_{w}", w, dt, ["--plan", OCTOBER[dt]])
            lp(f"{dt}_lag1_{w}", w, dt, ["--plan", f"reports/lp/d3/rolling/{dt}_fit_{NAMES[n - 1]}/x.csv"])
            if n >= 2:
                lp(f"{dt}_lag2_{w}", w, dt, ["--plan", f"reports/lp/d3/rolling/{dt}_fit_{NAMES[n - 2]}/x.csv"])


def load(name):
    f = RUNS / name / "summary.json"
    return json.loads(f.read_text()) if f.exists() else None


def tables():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd

    rows = []
    for dt in ["weekday", "weekend"]:
        for w in NAMES[1:]:
            ref = load(f"{dt}_none_{w}")
            if ref is None:
                print(f"missing {dt}_none_{w}")
                continue
            for plan, name in [("none", f"{dt}_none_{w}"), ("october", f"{dt}_october_{w}"),
                               ("lag2", f"{dt}_lag2_{w}"), ("lag1", f"{dt}_lag1_{w}"),
                               ("oracle", f"{dt}_fit_{w}")]:
                r = load(name)
                if r is None:
                    continue
                rows.append({"day_type": dt, "test_week": w, "first_day": r["days"][0], "last_day": r["days"][-1],
                             "days": len(r["days"]), "plan": plan,
                             "lost_per_day": r["lost_per_day"], "lost_no_reloc": ref["lost_per_day"],
                             "lost_change_pct": 100 * (r["lost_per_day"] / ref["lost_per_day"] - 1),
                             "cost_per_day": r["objective"], "cost_no_reloc": ref["objective"],
                             "saving_per_day": ref["objective"] - r["objective"],
                             "bikes_moved": r["bikes_moved"], "relocation_cost": r["relocation_cost"],
                             "plan_bikes_dropped": r.get("plan_bikes_dropped", 0.0)})
    df = pd.DataFrame(rows)
    df.round(3).to_csv(OUT / "rolling_refit.csv", index=False)

    # Day-weighted means over the test weeks. lag2 has no week w2, so it is also
    # compared on its own weeks (w3-w6) against october/oracle on the same weeks.
    def agg(sub):
        wgt = sub["days"]
        lost = (sub["lost_per_day"] * wgt).sum() / wgt.sum()
        ref = (sub["lost_no_reloc"] * wgt).sum() / wgt.sum()
        cost = (sub["cost_per_day"] * wgt).sum() / wgt.sum()
        cref = (sub["cost_no_reloc"] * wgt).sum() / wgt.sum()
        moved = (sub["bikes_moved"] * wgt).sum() / wgt.sum()
        return {"weeks": len(sub), "days": int(wgt.sum()), "lost_per_day": lost, "lost_no_reloc": ref,
                "lost_change_pct": 100 * (lost / ref - 1), "cost_per_day": cost, "cost_no_reloc": cref,
                "saving_per_day": cref - cost, "cost_change_pct": 100 * (cost / cref - 1), "bikes_moved": moved}

    summ = []
    for dt in ["weekday", "weekend"]:
        for weeks_label, weeks in [("w2-w6", NAMES[1:]), ("w3-w6", NAMES[2:])]:
            sub = df[(df["day_type"] == dt) & df["test_week"].isin(weeks)]
            if sub.empty:
                continue
            res = {p: agg(sub[sub["plan"] == p]) for p in sub["plan"].unique()}
            for p, a in res.items():
                if weeks_label == "w2-w6" and p == "lag2":
                    continue
                gap = res["october"]["lost_per_day"] - res["oracle"]["lost_per_day"]
                a["recovered_share_of_gap"] = ((res["october"]["lost_per_day"] - a["lost_per_day"]) / gap
                                               if p not in ("none",) and gap > 0 else None)
                summ.append({"day_type": dt, "test_weeks": weeks_label, "plan": p, **a})
    sm = pd.DataFrame(summ)
    sm.round(3).to_csv(OUT / "rolling_summary.csv", index=False)
    print(sm.round(2).to_string(index=False))

    # Plot: change in lost trips vs no relocation, per test week and plan.
    colors = {"october": "#9dc8f7", "lag2": "#6aabf1", "lag1": "#2370cd", "oracle": "#f47230"}
    labels = {"october": "October plan", "lag2": "plan of week w-2", "lag1": "plan of week w-1",
              "oracle": "re-optimised on week w (upper bound)"}
    fig, axes = plt.subplots(1, 2, figsize=(8.5, 3.2), sharey=True)
    for ax, dt in zip(axes, ["weekday", "weekend"]):
        sub = df[df["day_type"] == dt]
        weeks = [w for w in NAMES[1:] if w in set(sub["test_week"])]
        width = 0.2
        for n, p in enumerate(["october", "lag2", "lag1", "oracle"]):
            vals = [sub[(sub["test_week"] == w) & (sub["plan"] == p)]["lost_change_pct"] for w in weeks]
            vals = [v.iloc[0] if len(v) else float("nan") for v in vals]
            ax.bar([k + (n - 1.5) * width for k in range(len(weeks))], vals, width, color=colors[p], label=labels[p])
        first = [".".join(reversed(sub[sub["test_week"] == w]["first_day"].iloc[0][5:].split("-"))) + "."
                 for w in weeks]
        ax.set_xticks(range(len(weeks)))
        ax.set_xticklabels([f"{w}\n{f}" for w, f in zip(weeks, first)])
        ax.axhline(0, color="#666666", lw=0.8)
        ax.set_title(f"{dt}s", fontsize=9)
    axes[0].set_ylabel("lost trips vs no relocation (%)")
    handles, labs = axes[0].get_legend_handles_labels()
    fig.legend(handles, labs, fontsize=7, loc="lower center", ncol=4, frameon=False)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(OUT / "rolling_refit.png", dpi=200)
    print(f"written {OUT / 'rolling_refit.csv'}, rolling_summary.csv, rolling_refit.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--tables", action="store_true")
    ap.add_argument("--data-dir", default="../lime-data/daily")
    ap.add_argument("--solver", default="gurobi", choices=["gurobi", "highs"], help="passed to lp_model.py")
    ap.add_argument("--day-types", default="weekday,weekend", help="day types for --run, comma separated")
    a = ap.parse_args()
    SOLVER = a.solver
    if a.build:
        build(a.data_dir)
    if a.run:
        run(a.day_types.split(","))
    if a.tables:
        tables()
