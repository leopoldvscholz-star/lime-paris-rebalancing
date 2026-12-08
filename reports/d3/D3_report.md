# Night-time Rebalancing of Lime E-Bikes in Paris – Deliverable 3

IEOR E4004 Optimization Models and Methods, Team 12 – TODO: team member names and UNIs

Code and data pipeline: <https://github.com/leopoldvscholz-star/lime-paris-rebalancing>
(TODO: confirm the repository is accessible to the teaching staff, or add them as collaborators.)

---

## AI-usage statement

We used Claude (Anthropic; models Claude Fable 5.1 and Claude Opus 5.5) as a coding and writing
assistant in this project. Concretely:

- **Code.** All code in the repository was written with Claude as coding assistant. Every commit
  that touches code carries a `Co-Authored-By: Claude` trailer. This covers data collection
  (`collect_lime.py`, `merge_day.py`, the GitHub Actions workflows, `deploy/*`), data processing
  (`linking.py`, `reconstruct_trips.py`, `censored_demand.py`, `build_demand.py` and related
  scripts), the model (`build_model_inputs.py`, `lp_model.py` including the D3 dual-value export,
  `round_plan.py`, `plot_plan_map.py`) and the D3 tables and figures (`d3_tables.py`).
- **Analyses.** Claude ran the D3 model runs (new-day test, sensitivity sweeps, dual values) and
  built the tables and figures in `reports/d3/`. A second, independent Claude review re-computed the
  key numbers from the raw run outputs and flagged several over-interpretations, which we removed
  (see `reports/d3/SUMMARY.md`, "Corrected after review").
- **Text.** This report draft was written by Claude from the verified summary
  `reports/d3/SUMMARY.md` and then edited by the team.
- **Our own work.** TODO (team): state which parts were the team's own – e.g. problem choice, model
  formulation, parameter choices, choice of analyses, interpretation, final editing – and how each
  member checked the AI-generated code and numbers.

All numbers in this report come from the run outputs in the repository; each was re-checked by the
team before submission. TODO (team): confirm.

---

## 1. Problem and summary of results

Lime operates a free-floating fleet of about 6,400–7,000 e-bikes in Paris (the bikes counted at
night in our data sets). Because trips are not symmetric, bikes accumulate in some areas and run out in
others; a rider who opens the app in an empty area and finds no bike is a lost trip. Operators
counter this by moving bikes with vans at night. Our question is: **which bikes should be moved
where each night to minimise the cost of relocation plus lost trips, and how much is this worth?**

Lime publishes no history, so we recorded the public GBFS feed ourselves (regular snapshots of every
available bike; TODO: polling interval and collection period from D1), reconstructed trips from it, estimated the demand that was not
observed because no bike was available, and built a linear program on a grid of 1,178 cells of
300 m covering Paris. D1 and D2 described the data and the model; this deliverable (D3) tests how
far the results can be trusted.

Key results (weekdays, base case):

| Result | Value |
|---|---|
| Lost trips per day, no relocation → optimal night plan (in-sample, 10 October weekdays) | 12,082 → 10,024 (**−17.0%**) |
| Cost per day (relocation + EUR 3.50 per lost trip) | EUR 42,289 → **EUR 36,685** (−13.3%) |
| Bikes moved per night / mean distance | 2,090 / 1.12 km |
| Same October plan on 26 unseen weekdays (27.10.–05.12.) | **−6.0%** lost trips, saves ~EUR 680/day |
| Plan re-optimised on those 26 weekdays (upper bound) | −25.0% lost trips |
| Sensitivity to cost parameters h, v, Q (tested ranges) | lost trips change < 2% |
| Share of the benefit kept with a cap of 500 / 1,000 / 1,500 bikes per night | 45% / 73% / 90% |
| Value of one more bike in the morning (dual), typical cell | EUR 5–7 per day |

In short: the night plan is robust to the cost parameters and shows strongly diminishing returns
in the number of bikes moved, but a plan fitted once on October data loses most of its value on
later, quieter weeks. Relocation is worth doing, but the plan has to be re-fitted regularly.

## 2. Model recap

The model is a linear program (solved with Gurobi 13.0.3, Academic licence). A van crew moves bikes
between nearby cells at night; one plan x is used on every day of a type (weekday or weekend). During
the day riders take the bikes that are where they are; a trip is lost when the cell is empty. Every
served trip brings its bike back in the same hour, spread over the city like the observed returns of
that hour, so the fleet stays constant.

**Sets and indices.** Cells i, j (1,178 cells of 300 m whose centre lies inside Paris); hours
t = 1..18 of the operating day (weekdays 07:00–01:00, weekends 09:00–03:00); days k of one type;
arcs A = pairs i ≠ j with distance at most R = 1.5 km.

**Data.** s_i = bikes in cell i at night (mean over days); d_itk = demand, i.e. observed rentals
corrected for minutes in which no bike was available; π_jtk = share of the returns of hour t on day
k that end in cell j.

**Decision variables.** x_ij = bikes moved from i to j at night; b_itk = bikes in cell i at the
start of hour t; y_itk = trips served; l_itk = trips lost; Y_tk = all trips served in hour t.

**Formulation.**

    min  Σ_(i,j)∈A c_ij x_ij + (1/|K|) Σ_i,t,k p l_itk,         c_ij = h + v · dist_ij / Q
    (1) Σ_j x_ij ≤ s_i                                     supply at night
    (2) b_i1k = s_i − Σ_j x_ij + Σ_j x_ji                  inventory at the start of the day
    (3) Y_tk = Σ_i y_itk                                   all trips served in hour t
    (4) b_j,t+1,k = b_jtk − y_jtk + π_jtk Y_tk             hourly balance; returns follow served trips
    (5) y_itk ≤ b_itk + α π_itk Y_tk                       bikes present + same-hour reuse of returns
    (6) y_itk + l_itk = d_itk                              every trip asked for is served or lost
    (7) Σ x_ij ≤ M                                         optional cap on bikes moved per night
    (8) x, b, y, l, Y ≥ 0

**Parameters (base case).** Lost profit per trip p = EUR 3.50; handling cost h = EUR 0.67 per
bike; van cost v = EUR 1.30 per km; Q = 15 bikes per van; no cap M; α = 0.5 on weekdays and 0.75 on
weekends. α is the share of bikes returned in an hour that can be rented again in the same hour and
was calibrated in D2 so that the model without relocation serves about as many trips as observed.
TODO: cite the D2 calibration numbers and the sources for p, h, v, Q.

**Data sets.** Base case: weekdays 02.–16.10.2026 (10 days, without 06.10., a demonstration day) and
weekends 03./04./10./11.10. (4 days). New-day test: 27.10.–05.12.2026, 26 weekdays and 11 weekend
days (Section 4).

The objective is in EUR per day, so all costs and dual values below are per day. "Cost per day" is
always the LP objective, i.e. relocation cost plus EUR 3.50 × lost trips; "no relocation" is the
same model with x = 0.

## 3. Base results

| Day type (in-sample) | days | lost/day, no reloc. | lost/day, plan | change | cost/day, no reloc. | cost/day, plan | bikes moved |
|---|---|---|---|---|---|---|---|
| weekday | 10 | 12,082 | 10,024 | **−17.0%** | 42,289 | 36,685 (−13.3%) | 2,090 |
| weekend | 4 | 11,427 | 8,854 | −22.5% | 39,996 | 32,840 (−17.9%) | 2,458 |

On weekdays the optimal plan moves 2,090 bikes per night over a mean of 1.12 km, costs EUR 1,602
per day in relocation, and avoids about 2,060 lost trips per day, i.e. roughly one lost trip avoided
per bike moved (0.99). Total cost falls from EUR 42,289 to EUR 36,685 per day. Even with relocation,
about 10,000 trips per day remain lost: relocation shifts bikes between areas, it does not add bikes.
The dual values in Section 6 show why.

TODO: add the D2 map of the net flow of the weekday plan (`reports/lp/weekday_p3.5_R1.5_alpha0.5/net_flow_map.png`,
not in git; re-generate with `plot_plan_map.py`) if space allows.

## 4. Out-of-sample test on new days

The in-sample −17% is optimistic: the plan is evaluated on the same days it was fitted on. In D2 we
ran a hold-out test (fit on 5 October weekdays, test on the other 5, four splits). For D3 we
collected six more weeks of data and tested the fixed October plans on days the model has never
seen.

**Setup.** The base weekday and weekend plans x are fixed (`lp_model.py --plan`) and evaluated on
27.10.–05.12.2026: 26 weekdays and 11 weekend days. 17.–26.10. is skipped because it was already used
as the D2 disruption stress test. 11.11. (Armistice, public holiday) is excluded; the school-holiday
weekdays 27.–30.10. are kept. 01.12. (no data), 02.12. (no night snapshot) and 06.12. (incomplete
hour) drop out automatically. If a planned move asks for more bikes than the origin cell has on a
new night, only the bikes present are moved; this drops 178 of the planned bikes on weekdays and 236
on weekends. As an upper bound we also re-optimise the plan on the new days themselves.

| Plan → test days | days | lost/day, no reloc. | lost/day, plan | change | cost/day, no reloc. | cost/day, plan | bikes moved |
|---|---|---|---|---|---|---|---|
| weekday, in-sample | 10 | 12,082 | 10,024 | −17.0% | 42,289 | 36,685 (−13.3%) | 2,090 |
| weekday hold-out, mean of 4 splits (D2) | 5 each | | | −5.0% (−1.9 to −6.5) | | −1.4% (+2.0 to −3.1) | 1,760–2,224 |
| **weekday, new days, October plan** | 26 | 10,241 | 9,626 | **−6.0%** | 35,843 | 35,161 (−1.9%) | 1,912 |
| weekday, new days, re-optimised | 26 | 10,241 | 7,680 | −25.0% | 35,843 | 29,443 (−17.9%) | 3,291 |
| weekend, in-sample | 4 | 11,427 | 8,854 | −22.5% | 39,996 | 32,840 (−17.9%) | 2,458 |
| **weekend, new days, October plan** | 11 | 6,387 | 6,310 | **−1.2%** | 22,353 | 23,760 (**+6.3%**) | 2,222 |
| weekend, new days, re-optimised | 11 | 6,387 | 4,116 | −35.6% | 22,353 | 16,861 (−24.6%) | 3,179 |

![Change in lost trips per day versus no relocation for a fixed night plan, on the days it was fitted on (in-sample), in the D2 hold-out splits, and on the new days](new_days.png)

*Figure 1. Fixed night plan: change in lost trips per day versus no relocation, in-sample, in the
four D2 hold-out splits and on the new days.*

**Weekdays.** On 26 unseen weekdays the October plan still cuts lost trips by 6.0% (10,241 → 9,626
per day) and saves about EUR 680 per day (EUR 35,843 → 35,161). This matches the D2 hold-out
estimate of −5% and is far below the in-sample −17%. Per bike moved, the plan now avoids only 0.32
lost trips instead of 0.99.

**Weekends.** The weekend plan barely helps (−1.2%) and costs more than it saves (+6.3% total cost):
the relocation cost is paid but the bikes end up in the wrong places. This plan was fitted on only 4
days, so the result is weak evidence either way.

**Re-optimised plans.** A plan fitted on the new days themselves would cut lost trips by 25% on
weekdays and 36% on weekends. This is an upper bound (in-sample on the new days), but it shows that
relocation itself remains valuable; what fails is the *fixed* October plan. The gap between −6% and
−25% is the cost of using a stale plan.

**Why the October plan transfers poorly.** Demand changed a lot:

| day type | data set | days | bikes at night | rentals/day | corrected demand/day |
|---|---|---|---|---|---|
| weekday | October | 10 | 6,707 | 56,464 | 68,346 |
| weekday | new days | 26 | 7,048 | 41,557 | 51,669 |
| weekend | October | 4 | 6,384 | 57,248 | 68,747 |
| weekend | new days | 11 | 6,916 | 35,250 | 41,663 |

Corrected demand on the new days is 24.4% lower on weekdays and 39.4% lower on weekends. We have no
weather or event data and do not attribute the drop to a cause. One detail is worth noting: the fleet
at night is about 5% larger on the new weekdays (7,048 vs 6,707 bikes), yet the share of demand lost
without relocation *rises* from 17.7% to 19.8%. Part of the measured drop may therefore come from how
demand is estimated (the correction for minutes without an available bike is +24.3% on new weekdays
vs +21.0% in October), not only from real demand.

**Takeaway.** The plan should be re-fitted regularly, e.g. weekly on the most recent days. Our model
solves in seconds to minutes on a laptop, so this is operationally easy. TODO: if time allows, test
a rolling re-fit (fit on week w, apply in week w+1) – not run.

## 5. Sensitivity analysis

We varied each cost parameter around the base case, the cap M on bikes moved per night, and the
calibration parameter α. In every run the plan is re-optimised on the 10 base weekdays.

| Parameter | Value | Lost/day | vs no reloc. | Bikes moved | Mean dist. (km) | Cost/day |
|---|---|---|---|---|---|---|
| base | h 0.67, v 1.30, Q 15, no M, α 0.5 | 10,024 | −17.0% | 2,090 | 1.12 | 36,685 |
| h (EUR/bike) | 0.3 / 1.0 / 1.5 | 9,954 / 10,093 / 10,193 | −17.6 / −16.5 / −15.6% | 2,513 / 1,827 / 1,565 | 1.16 / 1.11 / 1.10 | 35,844 / 37,329 / 38,174 |
| v (EUR/km) | 0.65 / 2.6 / 5.2 | 10,014 / 10,048 / 10,093 | −17.1 / −16.8 / −16.5% | 2,132 / 1,999 / 1,869 | 1.14 / 1.07 / 1.00 | 36,582 / 36,879 / 37,224 |
| Q (bikes/van) | 5 / 10 / 30 | 10,073 / 10,035 / 10,014 | −16.6 / −16.9 / −17.1% | 1,919 / 2,043 / 2,132 | 1.03 / 1.10 / 1.14 | 37,057 / 36,784 / 36,582 |
| M (max bikes/night) | 250 / 500 / 1,000 / 1,500 | 11,556 / 11,150 / 10,571 / 10,224 | −4.4 / −7.7 / −12.5 / −15.4% | 250 / 500 / 1,000 / 1,500 | 0.85 / 0.96 / 1.08 / 1.10 | 40,633 / 39,403 / 37,762 / 36,933 |
| α | 0.25 / 0.75 | 11,668 / 8,989 | −14.8 / −18.9%* | 1,899 / 2,250 | 1.12 / 1.10 | 42,294 / 33,185 |

\* versus no relocation at the same α (13,689 / 11,090 lost trips per day).

![Sensitivity of lost trips per day and bikes moved per night to h, v, Q, M and alpha; base case marked](sensitivity.png)

*Figure 2. Sensitivity, weekdays, plan re-optimised. Top: lost trips per day; bottom: bikes moved
per night. Orange ring = base case.*

**Cost parameters h, v, Q.** Over the tested ranges (h 0.3–1.5, v 0.65–5.2, Q 5–30) lost trips
change by less than 2% versus the base case, and the reduction versus no relocation stays between
−15.6% (h = 1.5) and −17.6% (h = 0.3). The handling cost h matters most: at about 1.1 km per move,
the van cost per bike (v · dist / Q ≈ EUR 0.10) is small next to h = EUR 0.67. Higher h mainly reduces
the number of bikes moved (2,513 at h = 0.3 vs 1,565 at h = 1.5) while the remaining moves are the
most valuable ones, so lost trips change little. Q = 30 gives exactly the same plan as v = 0.65, as
it must, because both halve the van cost per bike v · dist / Q. Since the exact cost parameters of
Lime are unknown, this robustness is the most important sensitivity result.

**Cap M on bikes moved per night.** A cap represents a limited van crew. The returns diminish
strongly:

| M | lost/day | bikes moved | share of the uncapped reduction in lost trips | dual of (7), EUR/day per extra bike allowed |
|---|---|---|---|---|
| 250 | 11,556 | 250 | 26% | 5.59 |
| 500 | 11,150 | 500 | 45% | 4.29 |
| 1,000 | 10,571 | 1,000 | 73% | 2.40 |
| 1,500 | 10,224 | 1,500 | 90% | 0.97 |
| none | 10,024 | 2,090 | 100% | 0 |

(Share = (12,082 − lost at M) / (12,082 − 10,024).) The first 500 bikes give 45% of the benefit,
1,000 bikes give 73% and 1,500 bikes 90%. The dual of the cap falls steadily from EUR 5.59 per day
for the 250th bike to EUR 0.97 for the 1,500th. A smaller crew moving about 1,000–1,500 bikes per
night therefore keeps most of the benefit.

**α (same-hour reuse of returned bikes).** α shifts the level of lost trips a lot (11,668 at
α = 0.25 vs 8,989 at α = 0.75) because it changes how many trips one bike can serve, but the relative
benefit of relocation stays between −14.8% and −18.9%. The conclusions do not depend on the exact
calibration.

## 6. Dual values and shadow prices

Gurobi returns the dual value (`Pi`) of each constraint and the reduced cost (`RC`) of each x_ij
for the base weekday LP (`lp_model.py --duals`). Because the objective is in EUR per day, a dual is
the change in daily cost if the right-hand side of the constraint rises by one. For the morning
inventory (2) and demand (6) we report the dual summed over the 10 days, i.e. "one more bike in the
cell every morning" and "one more trip asked for in that hour every day". We checked the start, cap
and demand duals against small right-hand-side changes in a re-solve on one arrondissement; they
match.

| Quantity | Value |
|---|---|
| value of one more bike in the morning, constraint (2): mean / median / max over cells | EUR 5.22 / 5.95 / 7.22 per day |
| cells where this value is between EUR 5 and 7.22 per day | 81% of 1,178 |
| cells where one more morning bike is worth 0 | 138 (130 in the 12th/16th arrondissements) |
| mean demand dual (6) per cell and hour (upper bound p = 3.50) | EUR 0.37 per day; highest at 18:00 (0.54) |
| cell-hours with lost trips | 20.4% |
| pairs (i, j) used by the plan / unused | 946 / 79,380 |
| unused pairs with reduced cost 0 / median reduced cost of unused pairs | 191 / EUR 0.78 |

![Map of the dual value of the morning-inventory constraint per cell](duals_morning_bike_map.png)

*Figure 3. Shadow price of one more bike in the morning (dual of constraint (2)) per 300 m cell,
base weekday plan, EUR per day.*

**The fleet is the binding resource.** In 81% of cells one more bike in the morning would be worth
EUR 5–7.2 per day, i.e. 1.5–2 extra trips served (at EUR 3.50 each). This value is of the same order
almost everywhere. Relocation can only shift bikes between cells whose values differ by more than the
cost of a move (h + v · dist / Q ≈ EUR 0.77 at the mean distance), which is why the optimal plan
stops after about 2,090 bikes and still leaves about 10,000 trips per day lost. In economic terms:
adding bikes to the fleet would be worth about EUR 5–6 per bike per day within the model, much more
than any further relocation. TODO (team): compare with a rough daily cost of owning one e-bike, if a
source is available.

**Where bikes are most valuable.** The highest values (about EUR 7.0–7.2 per day, two more trips)
are at the edge of the Bois de Boulogne in the 16th arrondissement (one cell receives 19.7 bikes in
the plan and still loses 82 trips per day, with stockouts in 78% of its hours) and in Belleville /
Ménilmontant (19th/20th). Per arrondissement, the mean value is highest in the 19th, 10th, 9th and
18th (EUR 6.66 / 6.65 / 6.57 / 6.47 per day) and lowest in the 12th and 16th (EUR 2.9 and 4.3),
because those include the Bois de Vincennes and Bois de Boulogne, where 130 of the 138 cells with
value 0 lie (low demand, extra bikes would never be used).

![Mean demand dual and lost trips per day by hour of the weekday](duals_hour.png)

*Figure 4. Left: mean dual of the demand constraint (6) per hour, EUR per day for one more trip
asked for in that hour. Right: lost trips per day by hour.*

**When demand is tightest.** The demand dual measures how much one more trip request in a cell and
hour would cost (at most p = 3.50, if that trip is simply lost). Its mean is highest in the evening
peak at 18:00 (EUR 0.54), which is also the hour with the most lost trips (951 per day). At 07:00 the
mean dual is negative (−0.18). This is a property of the model, not a real-world finding: a served
trip returns its bike spread over the city by the return shares π, which acts like a free relocation
early in the day. We report it only as a model effect (see Section 7).

**Cap dual.** The dual of the cap (7) was discussed in Section 5: EUR 5.59 → 4.29 → 2.40 → 0.97 per
extra bike allowed as M rises from 250 to 1,500. It is the price at which it would pay to extend the
crew.

**Caveats.** The LP is degenerate: 191 unused pairs have reduced cost 0, so there are alternative
optimal plans, and individual cell duals are not unique. We therefore interpret patterns, not single
values. In particular, we do **not** report the duals of the supply constraint (1): most cells where
it binds have no bikes at night, and there the reported dual (about −2.1) is an artefact – adding a
bike changes the cost by 0.00 in a re-solve. Duals are marginal (one bike, one trip); for large
changes the M sweep is the right tool.

## 7. Limitations

- **Static plan.** One night plan is used for every day of a type, based on mean night inventories
  s_i. Section 4 shows this is the main weakness: the plan's value falls from −17% in-sample to −6%
  on new weekdays. A rolling re-fit, or a plan that uses the actual night inventory, would help.
- **Demand estimation.** Demand is reconstructed from snapshots: trips are inferred from bikes
  disappearing and reappearing, and demand in minutes without any available bike is estimated
  (correction +21% in October, +24% on the new weekdays). Because Lime rotates bike ids regularly
  (TODO: interval from D1), some trips cannot be linked and are missed. The new-day results show that the
  estimated demand level can shift in ways we cannot fully explain (higher fleet, lower demand,
  higher share lost).
- **Return model.** Served trips return their bikes according to observed return shares π. This
  keeps the fleet constant but acts like a free redistribution during the day, which produces the
  negative 07:00 dual and may overstate how well the system rebalances itself.
- **Calibration.** α is calibrated to match observed rentals without relocation; it changes the
  level of lost trips a lot but not the relative benefit of relocation (Section 5).
- **Costs.** p, h, v and Q are assumptions, not Lime data (TODO: sources). The sensitivity analysis
  shows the plan is robust to them over wide ranges.
- **Van operations.** Costs are linear in distance per bike; there is no vehicle routing, no time
  window for the night shift and no crew size other than the cap M. Battery swapping is not modelled.
- **Fractional plan.** The LP moves fractional bikes. D2 rounded the plan to whole bikes (TODO: cite
  the D2 rounding result).
- **Weekend evidence.** The weekend plan is fitted on only 4 days; the weekend new-day result
  (−1.2%, cost +6.3%) is weak evidence either way.
- **Seasonality and external factors.** We have no weather, event or holiday data in the model.
  The new days have much lower demand than October, and we cannot say why.

## 8. Conclusion

A night-time relocation plan from our LP reduces lost trips by 17% and daily cost by 13% in-sample
(EUR 36,685 vs 42,289 per day on October weekdays). The result is robust to the cost parameters:
changing handling cost, van cost per km or van capacity over wide ranges moves lost trips by less
than 2%. It also shows strongly diminishing returns: 1,000 bikes per night give 73% of the benefit,
1,500 give 90%. The dual values say that, within the model, the fleet itself is the binding resource:
one more bike in the morning is worth about EUR 5–7 per day almost everywhere, and the highest values
are in the north-east (19th, 10th, 9th, 18th) and at the evening peak.

The main caveat is time. A plan fitted once on October data still helps on 26 later weekdays (−6%,
about EUR 680 per day), consistent with our D2 hold-out estimate of −5%, but the weekend plan no
longer pays for itself, and a plan re-fitted on the new days would achieve −25% (weekdays) and −36%
(weekends). Our recommendation is therefore to re-fit the plan regularly on recent data – the model
solves in minutes – and, if the crew is limited, to concentrate on the first 1,000–1,500 most
valuable moves.

TODO (team): references (GBFS specification, Lime/Paris open data, Gurobi, any literature on bike
rebalancing cited in D1/D2).

---

**Reproducibility.** All runs, commands and expected numbers are listed in the repository README,
section "D3 analyses"; the tables and figures in this report are rebuilt by `python d3_tables.py`
into `reports/d3/`. Verified summary of all D3 numbers: `reports/d3/SUMMARY.md`.
