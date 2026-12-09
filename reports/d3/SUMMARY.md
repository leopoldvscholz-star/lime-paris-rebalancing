# D3 analyses – summary (branch `d3-analyses`, runs 2026-12-07; sections 4-5 added 2026-12-09)

All runs: all of Paris (1,178 cells of 300 m), R = 1.5 km, p = 3.50 EUR, Gurobi 13.0.3, Academic licence
(sections 1-3). Sections 4-5: same model solved with HiGHS (`lp_model.py --solver highs`), see section 4.
Base case unless stated: weekdays 02.-16.10. (10 days, without 06.10.), h = 0.67, v = 1.30, Q = 15,
no cap M, alpha = 0.5 (weekend alpha = 0.75). "Cost/day" = LP objective = relocation cost + 3.50 x lost trips.
"No relocation" = same days with x = 0 (`--baseline`).

Tables (csv) and plots (png) are in this folder; they are rebuilt by `python d3_tables.py` from the
runs in `reports/lp/d3/<run>/` (run logs in `reports/d3/logs/`). Commands: see README, "D3 analyses".

## 0. Data collection stopped

`gh workflow disable collect-lime-paris` and `gh workflow disable keepalive` done; `collect-loop` was
already disabled. Nothing deleted. **`daily-release` is still active** (not part of the task); it only
merges snapshots, and with no new snapshots it has nothing to do. Disable it too if you want no more runs.

## 1. New-day test (`new_days.csv`, `new_days.png`)

The base plans (fitted on October) are fixed (`--plan`) and run on unseen days 27.10.-05.12.:
26 weekdays, 11 weekend days.

| Plan -> test days | days | lost/day, no reloc. | lost/day, plan | change | cost/day, no reloc. | cost/day, plan | bikes moved |
|---|---|---|---|---|---|---|---|
| weekday, in-sample (D2) | 10 | 12,082 | 10,024 | **-17.0%** | 42,289 | 36,685 (-13.3%) | 2,090 |
| weekday hold-out, mean of 4 (D2) | 5 each | | | **-5.0%** (-1.9 to -6.5) | | -1.4% (+2.0 to -3.1) | 1,760-2,224 |
| **weekday, new days** | 26 | 10,241 | 9,626 | **-6.0%** | 35,843 | 35,161 (-1.9%) | 1,912 |
| weekday, new days re-optimised (upper bound) | 26 | 10,241 | 7,680 | -25.0% | 35,843 | 29,443 (-17.9%) | 3,291 |
| weekend, in-sample | 4 | 11,427 | 8,854 | -22.5% | 39,996 | 32,840 (-17.9%) | 2,458 |
| **weekend, new days** | 11 | 6,387 | 6,310 | **-1.2%** | 22,353 | 23,760 (**+6.3%**) | 2,222 |
| weekend, new days re-optimised (upper bound) | 11 | 6,387 | 4,116 | -35.6% | 22,353 | 16,861 (-24.6%) | 3,179 |

Of the planned bikes, 178 (weekday) and 236 (weekend) are not moved on the new days because their
origin cell has fewer bikes at night.

Input data, October fit vs new days (from `model_input_lp/{base,new}/summary.md`):

| day type | data set | days | bikes at night, sum(s) | rentals/day | corrected demand/day | correction |
|---|---|---|---|---|---|---|
| weekday | October (02.-16.10.) | 10 | 6,707 | 56,464 | 68,346 | +21.0% |
| weekday | new days | 26 | 7,048 | 41,557 | 51,669 | +24.3% |
| weekend | October (03.-11.10.) | 4 | 6,384 | 57,248 | 68,747 | +20.1% |
| weekend | new days | 11 | 6,916 | 35,250 | 41,663 | +18.2% |

Corrected demand on the new days is **24.4% lower on weekdays and 39.4% lower on weekends** than in
October. We have no weather or event data, so we do not attribute the drop to a cause. Odd detail:
the fleet at night is about 5% larger (7,048 vs 6,707 bikes on weekdays), yet the share of demand
lost without relocation rises from 17.7% (12,082 / 68,346) to 19.8% (10,241 / 51,669). Part of the
measured drop may therefore come from how demand is estimated (censoring correction), not only from
real demand.

Choice of days: 17.-26.10. is skipped because it was already used in D2 as the "disruption" stress
test. 11.11. (Armistice, public holiday) is excluded; the weekdays 27.-30.10. fall in the school
holidays (Toussaint) and are **kept**. 01.12. has no data, 02.12. has no night snapshot and 06.12.
has an incomplete hour, so they drop out automatically.

**Takeaway.** On 26 unseen weekdays the October plan still cuts lost trips by 6.0% and saves about
680 EUR/day, in line with the hold-out estimate (-5%) and far below the in-sample -17%; the
weekend plan, fitted on only 4 October days, barely helps (-1.2%) and costs more than it
saves (+6.3%) - weak evidence either way, given the 4-day fit. A plan re-optimised on the new days would cut lost trips by 25% (weekday), so the
gap is about fitting the plan to current demand, not about relocation as such: the plan should be
re-fitted regularly (e.g. weekly, on recent days).

## 2. Sensitivity, weekdays, plan re-optimised (`sensitivity.csv`, `sensitivity.png`, `M_cap_duals.csv`)

| Parameter | Value | Lost/day | vs no reloc. | Bikes moved | Mean dist. (km) | Cost/day |
|---|---|---|---|---|---|---|
| base | h 0.67, v 1.30, Q 15, no M, alpha 0.5 | 10,024 | -17.0% | 2,090 | 1.12 | 36,685 |
| h (EUR/bike) | 0.3 / 1.0 / 1.5 | 9,954 / 10,093 / 10,193 | -17.6 / -16.5 / -15.6% | 2,513 / 1,827 / 1,565 | 1.16 / 1.11 / 1.10 | 35,844 / 37,329 / 38,174 |
| v (EUR/km) | 0.65 / 2.6 / 5.2 | 10,014 / 10,048 / 10,093 | -17.1 / -16.8 / -16.5% | 2,132 / 1,999 / 1,869 | 1.14 / 1.07 / 1.00 | 36,582 / 36,879 / 37,224 |
| Q (bikes/van) | 5 / 10 / 30 | 10,073 / 10,035 / 10,014 | -16.6 / -16.9 / -17.1% | 1,919 / 2,043 / 2,132 | 1.03 / 1.10 / 1.14 | 37,057 / 36,784 / 36,582 |
| M (max bikes/night) | 250 / 500 / 1000 / 1500 | 11,556 / 11,150 / 10,571 / 10,224 | -4.4 / -7.7 / -12.5 / -15.4% | 250 / 500 / 1,000 / 1,500 | 0.85 / 0.96 / 1.08 / 1.10 | 40,633 / 39,403 / 37,762 / 36,933 |
| alpha | 0.25 / 0.75 | 11,668 / 8,989 | -14.8 / -18.9%* | 1,899 / 2,250 | 1.12 / 1.10 | 42,294 / 33,185 |

\* vs no relocation at the same alpha (13,689 / 11,090 lost/day).
Q = 30 gives exactly the same plan as v = 0.65, as it must: the van cost per bike is v·dist/Q.

Dual of the cap sum x <= M (EUR/day saved by allowing one more bike): M = 250: 5.59, 500: 4.29,
1000: 2.40, 1500: 0.97 (0 without cap, where 2,090 are moved). The first 500 bikes give 45% of the
uncapped reduction in lost trips, 1,000 give 73%, 1,500 give 90%.

**Takeaway.** The result is robust to the cost parameters: over the tested ranges (h 0.3-1.5,
v 0.65-5.2, Q 5-30) lost trips change by less than 2% versus the base case, and the reduction
versus no relocation stays between -15.6% (h = 1.5) and -17.6% (h = 0.3); h (handling per bike)
matters most, because at ~1.1 km per move the van cost per bike (v·d/Q ~ 0.10 EUR) is small next
to h. The cap M shows strongly decreasing returns (the 250th bike is worth 5.6 EUR/day, the 1,500th
only 1.0 EUR/day), so a smaller crew moving ~1,000-1,500 bikes keeps most of the benefit. alpha
shifts the level of lost trips a lot (it is a calibration of how fast returned bikes are rented
again) but hardly the relative benefit of relocation.

## 3. Dual values of the base weekday LP (`duals_*.csv`, `duals_*.png`; full per-cell data in `duals_cells.csv`)

`lp_model.py --duals` writes the duals (Gurobi `Pi`) of constraints (1) supply, (2) morning inventory,
(6) demand and (7) the cap, and the reduced costs (`RC`) of x. Objective = EUR per day, so a dual is
the EUR/day change if the right-hand side rises by one (for (2) and (6) summed over the 10 days, i.e.
"one more bike every morning" / "one more trip every day in that hour"). The start, cap and demand
duals were checked against small right-hand-side changes in a re-solve (review, area 18) and match.

| Quantity | Value |
|---|---|
| value of one more bike in the morning, constraint (2): mean / median / max over cells | 5.22 / 5.95 / 7.22 EUR/day |
| cells where this value is between 5 and 7.22 EUR/day | 81% of 1,178 |
| cells where one more morning bike is worth 0 | 138 (130 of them in the 12th/16th, i.e. Bois de Vincennes / Boulogne; 8 elsewhere) |
| mean demand dual (6) per (cell, hour), max possible = p = 3.50 | 0.37 EUR/day; highest at 18:00 (0.54) |
| cell-hours with lost trips | 20.4% (47 cells have lost trips in > 50% of their hours) |
| pairs (i, j) used by the plan / unused | 946 / 79,380 |
| unused pairs with reduced cost 0 (alternative optimal plans) | 191; median RC of unused pairs 0.78 EUR |

Note on `duals_headline.csv`: `hour_highest_dual = 12` is the hour index t (t = 1 is 07:00), i.e.
18:00, not 12:00.

Most valuable cells for one more morning bike (all ~7.0-7.2 EUR/day, i.e. two more trips served
per day): the edge of the Bois de Boulogne in the 16th (cell 545_18129: receives 19.7 bikes and still
loses 82 trips/day, stockouts in 78% of its hours) and Belleville / Ménilmontant in the 19th/20th
(cells 583-587 / 18135-18139). Per arrondissement the mean value is highest in the 19th, 10th, 9th
and 18th (6.66 / 6.65 / 6.57 / 6.47 EUR/day), lowest in the 12th and 16th (2.9 and 4.3) because of
the Bois.

**Supply duals (1): not reported.** 150 of the 180 cells where (1) binds have no bikes at night
(s = 0). There the dual is not unique (one more bike changes the cost by 0.00 in a re-solve, while
Gurobi reports about -2.1), and these cells make up 96% of the total supply-dual value. The supply
duals, and the fields `cells_supply_binding`, `value_per_extra_night_bike`, `mean/max_value_movable_night_bike`
in `duals_headline.csv` / `duals_cells.csv` / `summary.json`, should not be cited. (Also, the supply
dual is the value of being allowed to send one more bike away, not of one more physical bike.)

**07:00 demand dual is a model effect.** The mean demand dual is negative at 07:00 (-0.18). In the
model a served trip returns its bike spread over the city by the return shares pi, which acts like a
free relocation. This is a property of the model formulation, not a real-world finding, and should
only be mentioned as such.

**Takeaway (plain English).** Within the model, the binding resource is the fleet itself: in 81% of
cells one more bike in the morning would be worth 5-7.2 EUR/day (1.5-2 extra trips), the same order
almost everywhere, so relocation can only shift bikes between cells whose values differ by more than
the cost of a move (~0.77 EUR). Demand is tightest in the evening peak (18:00) and in the north-east
(19th, 10th, 9th, 18th).

Caveats: the LP is degenerate (191 unused pairs with RC = 0; non-unique duals in s = 0 cells), so
individual cell duals are not unique; use the patterns, not single values. Duals are marginal (one
bike/trip); for large changes use the M sweep.

## 4. Rolling re-fit (run 2026-12-09; `d3_rolling.py`, `rolling_refit.csv`, `rolling_summary.csv`, `rolling_refit.png`)

New days split into calendar weeks w1-w6 (w1 27.10.-01.11., w2 02.-08.11., w3 09.-15.11. without
11.11., w4 16.-22.11., w5 23.-29.11., w6 30.11.-06.12.; 01./02./06.12. drop out as before). Each week
has its own inputs (`model_input_lp/roll_w*`), so a test week is never seen by the plan fitted for it.
Weekdays per week: 4/5/4/5/5/3; weekend days 2/2/2/2/2/1. Per test week w2-w6, same days: no relocation,
October plan fixed, plan of week w-1 fixed, plan of week w-2 fixed (w3-w6), plan re-optimised on week
w (in-sample bound). 50 runs, all optimal.

**Solver: HiGHS, not Gurobi.** In this session only the size-limited Gurobi licence was available
(academic WLS licence not reachable from the sandbox). New option `lp_model.py --solver highs`
writes the unchanged gurobipy model to MPS and solves it with HiGHS (highspy). Check on the base
weekday case (`reports/lp/d3/highs_check_base_weekday`): objective 36,684.89 (Gurobi 36,684.89),
10,024 lost/day, 2,090 bikes, 1.12 km - identical. Morning-bike duals: 97.4% of cells within 0.01 EUR
of Gurobi, mean 5.17 vs 5.22, median 5.94 vs 5.95, 138 zero cells in both (differences = alternative
optimal duals of the degenerate LP). HiGHS is much slower (33 min vs minutes for the 10-day model).

| Weekdays, w2-w6 (22 days), day-weighted | lost/day | vs no reloc. | saving EUR/day | bikes moved |
|---|---|---|---|---|
| no relocation | 8,815 | - | - | 0 |
| October plan | 8,420 | -4.5% | -31 | 1,838 |
| plan of week w-1 | 7,891 | **-10.5%** | **922** | 2,972 |
| re-optimised on week w (in-sample) | 5,783 | -34.4% | 7,817 | 3,587 |
| w3-w6 only (17 days): October / w-2 / w-1 / re-opt | | -4.2 / -10.4 / -12.2 / -36.1% | -136 / 863 / 1,217 / 7,879 | |

Per week (weekdays, lost trips vs no relocation): October -5.2/-3.7/-3.7/-4.5/-5.6%, w-1
-5.3/-7.2/-15.2/-12.9/-12.2% (w2..w6). The w-1 plan loses fewer trips than the October plan in every
week (w2 only marginally; in w2 it saves less money: -81 vs +327 EUR/day). 419-603 of the ~3,000
bikes of a weekly plan are not moved in the next week (origin cell has fewer bikes at night).

Weekends (w2-w6, 9 days): October +1.1% lost trips (+1,757 EUR/day cost vs no relocation), w-1 +0.6%
(+1,956 EUR/day), re-optimised -60.1%. Plans fitted on one weekend (2 days, 1 day in w6) over-fit and
do not transfer.

**Takeaway.** On weekdays a weekly re-fit more than doubles the out-of-sample reduction (-10.5% vs
-4.5%) and turns a break-even plan into one saving ~920 EUR/day. A two-week-old plan is almost as
good, so the gain comes from fitting on November demand, not from freshness. Against the in-sample
bound it closes only ~20% of the gap, but that bound over-fits 3-5 days (re-optimising on all 26
new weekdays gives -25%). Not tested: longer rolling windows (several weeks), multi-weekend fits.
The October plan's -4.5% here vs -6.0% in section 1: w1 is not a test week, and the empty-hour
demand correction is estimated per input set (weekly vs 26 days).

## 5. Fleet cost vs value of one more morning bike (`d3_fleet_cost.py`, `fleet_cost.csv`, `fleet_cost_breakeven.csv`, `fleet_cost.png`)

No documented Lime e-bike purchase price, lifetime or per-bike operating cost was found in the repo
or the Notion notes, and web search was not available in this session. The comparison therefore uses
an **assumed** grid, not data: price 1,000 / 1,500 / 2,000 / 3,000 EUR, lifetime 1 / 2 / 3 / 5 years,
extra opex 0 / 1 / 2 EUR/day; daily cost = price / (365 x lifetime) + opex. Do not cite these as
Lime figures.

Two value levels (dual of (2), weekdays, from `duals_start.csv`):
- p = 3.50 (revenue per trip, base run `base_weekday_duals`, Gurobi): mean 5.22, median 5.95 EUR/day (~1.5 trips).
- p = 1.00 (lower end of the D2 range, close to EBITDA/trip ~USD 0.70; new run `reports/lp/d3/p_1_duals`,
  HiGHS): mean 1.38, median 1.50, max 2.14 EUR/day (~1.4 trips), 138 zero cells. That run: 10,451
  lost/day, 1,149 bikes moved, 1.01 km, objective 11,321.83 EUR/day.

Break-even purchase price at the mean value (`fleet_cost_breakeven.csv`):

| lifetime | p 3.50, no opex | p 3.50, +1 EUR/day | p 1.00 (margin; opex already deducted) |
|---|---|---|---|
| 1 y | 1,905 | 1,540 | 503 |
| 2 y | 3,809 | 3,079 | 1,007 |
| 3 y | 5,714 | 4,619 | 1,510 |
| 5 y | 9,523 | 7,698 | 2,517 |

**Takeaway.** Physically, one more morning bike serves ~1.4-1.5 more trips/day in a typical cell, at
both p levels. In revenue terms that easily covers any plausible bike cost; in margin terms only a
cheap (~EUR 1,000), long-lived (>= 2 years) bike pays. The answer hinges on Lime's real unit cost,
which we do not have. Caveats: duals are marginal (first extra bike), weekend value not computed
(weekday value applied to all days), degenerate LP (cell duals not unique).

## What failed / deviations

- Nothing blocked: Gurobi Academic licence worked, all 27 runs solved to optimality (solve time 2 s to 6.3 min).
- New days are 26 weekdays + 11 weekend days, not ~27 + ~12: 01.12. has no data, 02.12. therefore
  has no night snapshot, 06.12. has an hour with < 30 usable minutes (all dropped automatically by
  `build_model_inputs.py`), and **11.11. (Armistice, public holiday) was excluded on purpose**
  (`--exclude 2026-11-11`). The school-holiday weekdays 27.-30.10. are kept. 17.-26.10. is not
  used because it was the D2 disruption set.
- The weekend in-sample plan rests on only 4 days (03./04./10./11.10.), so the weekend new-day result
  is weak evidence either way.
- The runs were started by an earlier, interrupted session on the same task (batch scripts in
  `/tmp`, logs here in `logs/`); this session let them finish, checked them (base runs reproduce the
  README D2 numbers: 12,082 / 10,024 lost/day, 36,685 EUR/day) and built the tables.
  `collect_d3_tables.py` in this folder is a leftover of that session, superseded by
  `d3_tables.py` and not used; its header says "Written by Grok Bot", origin unclear - treat it as
  AI-written and ignore it (it is not committed).
- Corrected after review (2026-12-08): supply-dual counts/values removed (artefact of s = 0 cells),
  "138 zero-value cells all in the 12th/16th" (130 are), "colder regime" (no weather data), the
  "125 cells emptied" count (not reproducible, no script computes it), the 07:00 dual reframed as a
  model effect, h range -15.6 to -17.6%, weekend demand drop (-39.4%) added, nits fixed.
- Not done (not asked / time): per-day breakdown of the new-day test, weekend sensitivity, duals of
  the hourly balance (4) and serve (5) constraints.
- 2026-12-09 session (rolling re-fit, fleet cost): Gurobi academic licence not reachable from the
  sandbox (`Model too large for size-limited license`), so all new LP runs use `--solver highs`
  (validated, section 4). One duplicate solve of `weekday_fit_w5` (started by the main loop while a
  parallel job was already solving it) crashed when the other process deleted the shared temporary
  `model.mps`; the parallel job had already read the file and finished cleanly (14:45), so no result
  is affected. The earlier `p_1_duals` attempt with Gurobi failed for the licence reason and was
  re-run with HiGHS. Notion search and web search were not permitted, so D1 references and v/Q
  sources remain open (see report TODOs).

## AI-usage statement (code)

All code in this repo was written with Claude (Anthropic) as coding assistant: every non-merge
commit that touches code carries a `Co-Authored-By: Claude` trailer (Claude Fable 5.1 / Opus 5.5).
Per file (all commits of each file are co-authored by Claude):

- Data collection: `collect_lime.py`, `merge_day.py`, `.github/workflows/*.yml`, `deploy/*`
- Data processing / analysis: `analyze_snapshots.py`, `check_id_stability.py`, `linking.py`,
  `reconstruct_trips.py`, `trip_stats.py`, `fetch_parking_zones.py`, `censored_demand.py`,
  `vanish_diagnosis.py`, `build_demand.py`, `demand_report.py`, `archive/*`
- Model: `build_model_inputs.py`, `lp_model.py` (incl. the D3 `--duals` export, `write_duals`),
  `round_plan.py`, `plot_plan_map.py`
- D3 rolling re-fit / fleet cost (2026-12-09, Claude Opus 5.5): `d3_rolling.py`, `d3_fleet_cost.py`,
  `lp_model.py --solver highs` (`solve_with_highs`), sections 4-5 of this summary and the matching
  report sections.
- D3 (this branch): `d3_tables.py` (all tables and plots in this folder), this summary text and the
  README section "D3 analyses" were written by Claude Opus 5.5 in this session. The `--duals` code
  in `lp_model.py` and the run batch scripts were written by an AI assistant in the earlier,
  interrupted session of the same task (same prompt); this session checked, ran and committed them.

Please add yourselves which parts were the team's own (model formulation, parameter choices, choice
of analyses) - that is not visible from the code. Every number here should be re-checked and
understood by the team before it goes into the report.
