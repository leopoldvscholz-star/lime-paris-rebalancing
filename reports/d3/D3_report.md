# Night-time Rebalancing of Lime E-Bikes in Paris – Deliverable 3

IEOR E4004 Optimization Models and Methods, Team 12: Carl-Vincent Emanuel von Glenck (cev2135),
Jadyn Park (jsp2226), Leopold Vitus Scholz (lvs2139), Peilun Ma (pm3413), Yuning Cao (yc4922)

**Code:** <https://github.com/leopoldvscholz-star/lime-paris-rebalancing/tree/d3-analyses> (public; README section
"D3 analyses" lists every command and the expected numbers). **Data:** daily snapshot files
<https://github.com/leopoldvscholz-star/lime-paris-rebalancing/releases/tag/daily-data> (public release, one
file per day, 30.09.–08.12.2026).

**AI-usage statement.** We used Claude (Anthropic) as a coding and writing assistant. Claude wrote
and debugged the code (data collection, trip reconstruction, demand correction, model, D3 runs,
tables and figures; every such commit carries a `Co-Authored-By: Claude` trailer), ran the D3 model
runs, and drafted this report from our run outputs. A second, independent Claude review re-computed
the key numbers from the raw outputs. The team chose the problem and the data source, made the
modelling decisions (grid size, two-stage formulation, endogenous returns, cost parameters, which
days to use, which analyses to run), discussed every result with our CA, and edited the final text.
All numbers come from the run outputs in the repository.

---

## 1. The decision and what we found

Lime runs a free-floating fleet of about 7,100 e-bikes in Paris. During the day riders move bikes
from residential areas toward business and leisure districts, so some neighbourhoods run empty while
others fill up. A rider who opens the app and finds no bike within a short walk is a lost trip:
in Paris about 95% of riders give up rather than walk further [3]. Every night Lime's operations
team moves bikes with vans. **Our question: which bikes should be moved where each night so that
relocation cost plus the value of lost trips is as small as possible – and how much is that worth?**

Our answer for Lime's operations manager, on weekdays:

- An optimal night plan moves about **2,100 bikes** over 1.1 km on average and cuts lost trips by
  **17%** (12,100 → 10,000 per day) on the October days it was fitted on – an upper bound.
- On **26 later weekdays** the same October plan cuts lost trips by only **6%** (about EUR 680 per
  day). Demand changed (−24% from October to November), and a fixed plan does not follow it.
- **Re-fitting the plan every week** on the previous week more than doubles the benefit on new days
  (−10.5% instead of −4.5%, about EUR 920 per day). This is our main recommendation.
- The plan is robust to the cost assumptions (handling, van cost, van size: < 2% change in lost
  trips), and relocation pays even if a lost trip is worth only EUR 1 (−13.5% lost trips, EUR 760 per day).
- Returns diminish quickly: **1,000 bikes per night give 73%** of the benefit, 1,500 give 90%.
  A fixed cost per van stop bundles the plan into half as many stops with twice as many bikes each, for about one point less reduction in lost trips.
- The euro value depends most on our **demand estimate**: without the correction for empty minutes the saving falls from EUR 5,600 to EUR 1,700 per day.
- The binding resource is the **fleet itself**: one more bike in the morning would serve about 1.5
  more trips per day in most cells, more than any further relocation achieves.

## 2. Data and model

### 2.1 Data collection

Lime publishes no trip history, so we built our own data set. A GitHub Actions job stored a snapshot
of Lime's public GBFS feed [1] every 2 minutes (twice the feed's 60 s time-to-live) from 30 September
(first full day 1 October) to 8 December 2026: position, battery range and availability of every
bike. Snapshots are merged into one public file per day (see link above). From consecutive snapshots
we reconstruct rentals (a bike disappears) and returns (a bike appears). Lime regularly replaces
the bike ids in the feed (a GBFS privacy recommendation), so we link a bike across an id change by
position and battery range and filter feed flicker and Lime's own operations (≥ 4 bikes appearing
together); after filtering, rentals and returns match within 1.5%. Trips that start and end across
an id change can still be missed, so our demand is, if anything, too low.

Paris intra-muros is split into 1,178 cells of 300 m × 300 m. For every cell i, hour t and day k we
compute **demand** d_itk: observed rentals, corrected for the minutes in which the cell had no
available bike (rentals × 60 / minutes with a bike, factor capped at 5; for fully empty hours the
cell's typical demand spread by the city-wide hourly profile, following [3]). The correction adds
21% on October weekdays (56,464 rentals → 68,346 demand per day). We also compute the **return
shares** π_itk (share of the city's returns in hour t that end in cell i), the **night stock** s_i
(mean number of bikes per cell at 1 a.m. on weekdays, 3 a.m. on weekends; 6,707 bikes on October
weekdays, the rest of the fleet is in use or reserved) and straight-line distances.

**Days.** Base case: weekdays 2–16 October without 6 October (a demonstration day with 18% more
rentals; 10 weekdays) and the weekends of 3/4 and 10/11 October (4 days). 17–26 October (riots,
curfew, storms) was the D2 stress test. New for D3: **27 October – 5 December** as unseen test days
(26 weekdays, 11 weekend days; 11 November, a holiday, and three days with data gaps excluded).

### 2.2 Optimization model (unchanged from D2)

The model is a two-stage stochastic linear program solved by sample average approximation. Stage 1
(night): one relocation plan x for every day of a type. Stage 2 (day): each observed day k is one
possible version of tomorrow; riders take the bikes that are there, and the objective averages the
cost over these versions.

**Sets.** I = cells (1,178); T = hours 1..18 (weekdays 07:00–01:00, weekends 09:00–03:00); K =
observed days of one type; A = pairs (i, j), i ≠ j, at most R = 1.5 km apart (80,326 pairs).

**Variables** (all continuous, ≥ 0). x_ij bikes moved at night from i to j; b_itk bikes in cell i
at the start of hour t on day k; y_itk trips served; l_itk trips lost; Y_tk all trips served in hour t.

    min  Σ_(i,j)∈A c_ij x_ij  +  (1/|K|) Σ_i,t,k p · l_itk           c_ij = h + v · dist_ij / Q
    (1) Σ_j x_ij ≤ s_i                          ∀ i          a cell sends only bikes it has
    (2) b_i1k = s_i − Σ_j x_ij + Σ_j x_ji       ∀ i, k       morning stock after relocation
    (3) Y_tk = Σ_i y_itk                        ∀ t, k       all trips served in hour t
    (4) b_i,t+1,k = b_itk − y_itk + π_itk Y_tk  ∀ i, t<18, k every ridden bike returns, spread like observed returns
    (5) y_itk ≤ b_itk + α π_itk Y_tk            ∀ i, t, k    bikes present + same-hour reuse of returns
    (6) y_itk + l_itk = d_itk                   ∀ i, t, k    every request is served or lost
    (7) Σ x_ij ≤ M                              (optional)   cap on bikes moved per night

Summing (2) and (4) over all cells shows the fleet stays constant, so no fleet constraint is needed.
The weekday model has 716,626 variables and 637,478 constraints and solves in about 2 minutes with
Gurobi.

**Parameters.** p = EUR 3.50 per lost trip (Lime's revenue per ride in 2024, USD 686 M / 200 M
rides [6]; revenue, not margin, so we test EUR 1–7); h = EUR 0.67 per bike handled (2 minutes [7] at
an assumed EUR 20 per hour, French minimum wage EUR 12.31 [8] plus employer costs); v = EUR 1.30 per
van-km (our estimate: 3 minutes of driving at 20 km/h plus fuel); Q = 15 bikes per van (literature
uses 5–45 [7]; e-bikes cannot be stacked). A 1 km move costs about EUR 0.76, mostly handling. α =
0.5 (weekdays) / 0.75 (weekends) is calibrated so that the model without relocation serves as many
trips as were observed (−0.4% / +0.1%).

## 3. Base results

| Day type (in-sample) | days | lost/day, no reloc. | lost/day, plan | change | cost/day, no reloc. | cost/day, plan | bikes moved |
|---|---|---|---|---|---|---|---|
| weekday | 10 | 12,082 | 10,024 | **−17.0%** | 42,289 | 36,685 (−13.3%) | 2,090 |
| weekend | 4 | 11,427 | 8,854 | −22.5% | 39,996 | 32,840 (−17.9%) | 2,458 |

On weekdays the plan moves 2,090 bikes over 1.12 km on average for EUR 1,602 per night and avoids
about 2,060 lost trips per day – one avoided trip per bike moved. Most moves are short: bikes leave
cells that hold many bikes at night but rarely run empty and go to nearby cells that are empty at
night but busy in the morning (Figure 1). About 10,000 trips per day stay lost: relocation shifts
bikes, it does not add them (Section 6).

**Sanity checks.** With p = EUR 0.10 the model moves nothing; with higher p it moves more. No cell
sends more than it holds, and the fleet never deviates by more than 10⁻⁸ bikes. Rounding the plan to
whole bikes keeps 98% of the saving (+43 lost trips, +EUR 119 per day).

![Net inflow per 300 m cell in the base weekday night plan](net_flow_map_weekday.png)

*Figure 1. Base weekday night plan: net change in bikes per cell (red gives, blue receives).*

## 4. Does the plan hold on new days?

The in-sample 17% is optimistic because the plan is judged on the days it was fitted on. In D2, a
hold-out test (fit on 5 October weekdays, test on the other 5) gave only −5.1%. For D3 we collected
six more weeks and kept the October plans fixed (`lp_model.py --plan`). If a planned move needs more
bikes than the origin cell has on a new night, only the bikes present are moved.

| Plan → test days | days | lost/day, no reloc. | lost/day, plan | change | cost/day, no reloc. | cost/day, plan |
|---|---|---|---|---|---|---|
| weekday, October plan on new days | 26 | 10,241 | 9,626 | **−6.0%** | 35,843 | 35,161 (−1.9%) |
| weekday, re-optimised on new days (bound) | 26 | 10,241 | 7,680 | −25.0% | 35,843 | 29,443 (−17.9%) |
| weekend, October plan on new days | 11 | 6,387 | 6,310 | −1.2% | 22,353 | 23,760 (**+6.3%**) |
| weekend, re-optimised on new days (bound) | 11 | 6,387 | 4,116 | −35.6% | 22,353 | 16,861 (−24.6%) |

On unseen weekdays the October plan still saves about EUR 680 per day, in line with the D2 hold-out
and far below the in-sample result. The weekend plan, fitted on only 4 days, no longer pays for
itself. Re-optimising on the new days would cut lost trips by 25–36%: relocation is still valuable,
what fails is the *fixed* plan. The reason is that demand changed: corrected demand per day fell by
24% on weekdays (68,346 → 51,669) and 39% on weekends from October to November–December. We have no
weather or event data to explain the drop; since the night fleet *grew* by 5% while the share of
demand lost rose (17.7% → 19.8%), part of the change may come from our demand estimate itself.

### 4.1 Re-fitting the plan every week

We split the new days into six calendar weeks and, for each test week w2–w6, compared the fixed
October plan with a plan fitted on the previous week (w−1), never on the test days themselves.

| Weekdays, 5 test weeks (22 days) | lost/day | vs no relocation | saving vs no relocation, EUR/day |
|---|---|---|---|
| no relocation | 8,815 | – | – |
| October plan (fixed) | 8,420 | −4.5% | −31 |
| **plan of the previous week (w−1)** | 7,891 | **−10.5%** | **922** |
| plan of two weeks earlier (w−2, weeks 3–6) | 7,664 | −10.4% | 863 |
| re-optimised on the test week itself (bound) | 5,783 | −34.4% | 7,817 |

![Rolling re-fit: change in lost trips per test week](rolling_refit.png)

*Figure 2. Change in lost trips versus no relocation per test week: October plan, plans of week w−2
and w−1, and the in-sample bound. Left weekdays, right weekends.*

The previous week's plan beats the October plan in every test week, and a two-week-old plan does
almost as well: what matters is fitting on recent demand, not one-day freshness. On weekends a plan
fitted on one weekend (2 days) does not transfer (+0.6% lost trips, EUR 1,960 per day more than no
relocation); two days are too few to fit 80,000 pairs. Instead of a Monte Carlo simulation we tested the plans on 26 real unseen weekdays and five rolling test weeks; these observed days are our scenarios, with their real spatial and hourly correlations. These runs were solved with the open-source
solver HiGHS [5] (they ran on a machine with only the size-limited Gurobi licence); on the base case
HiGHS reproduces Gurobi exactly (EUR 36,684.89, 10,024 lost trips, 2,090 bikes).

## 5. Sensitivity analysis

In every run below the plan is re-optimised on the 10 base weekdays (plot: `reports/d3/sensitivity.png`).

| Parameter | Values | Lost/day | vs no reloc. | Bikes moved |
|---|---|---|---|---|
| base | p 3.50, h 0.67, v 1.30, Q 15, α 0.5 | 10,024 | −17.0% | 2,090 |
| p (EUR/lost trip) | 1 / 2 / 5 / 7 | 10,451 / 10,145 / 9,981 / 9,947 | −13.5 / −16.0 / −17.4 / −17.7% | 1,149 / 1,686 / 2,319 / 2,555 |
| h (EUR/bike) | 0.3 / 1.0 / 1.5 | 9,954 / 10,093 / 10,193 | −17.6 / −16.5 / −15.6% | 2,513 / 1,827 / 1,565 |
| v (EUR/km) | 0.65 / 2.6 / 5.2 | 10,014 / 10,048 / 10,093 | −17.1 / −16.8 / −16.5% | 2,132 / 1,999 / 1,869 |
| Q (bikes/van) | 5 / 10 / 30 | 10,073 / 10,035 / 10,014 | −16.6 / −16.9 / −17.1% | 1,919 / 2,043 / 2,132 |
| α (reuse) | 0.25 / 0.75 | 11,668 / 8,989 | −14.8 / −18.9%* | 1,899 / 2,250 |
| demand correction kept | 0% / 50% | 2,806 / 5,399 | −19.8 / −23.1%** | 943 / 1,699 |

\* versus no relocation at the same α (13,689 / 11,090 lost trips per day). ** versus no relocation with the same correction (3,499 / 7,025).

**Costs h, v, Q.** Over wide ranges lost trips change by less than 2% and the reduction stays
between −15.6% and −17.6%. Handling cost matters most, because at 1.1 km per move the van cost per
bike (≈ EUR 0.10) is small next to h; a higher h mainly removes the least valuable moves.

**Cost of a lost trip p.** p is the most uncertain parameter: Lime's revenue per ride is about EUR 3.15, its EBITDA only about USD 0.70. Relocation pays at every tested value: even at p = EUR 1 the plan moves 1,149 bikes, cuts lost trips by 13.5% and saves EUR 761 per day. Above the base value a higher p buys little: from p = 3.50 to 7 the plan moves 465 more bikes (+22%) but avoids only 77 more lost trips per day. The *plan* is therefore robust to p, but its *euro value* scales with it (EUR 761 to 12,970 per day) and depends on Lime's true margin.

**Calibration α and demand correction.** α changes the *level* of lost trips a lot (it sets how many
trips one bike can serve per hour) but not the relative benefit of relocation (−14.8% to −18.9%).
The **demand correction** matters most. Using observed rentals only, the model loses just 3,499 trips per day without relocation instead of 12,082: most "lost trips" are, by construction, the demand we add for minutes in which a cell was empty. The plan then moves only 943 bikes and saves EUR 1,697 per day instead of 5,604 (50% of the correction: 1,699 bikes, EUR 4,385). The relative reduction stays between 17% and 23%, but the euro value of relocation rests on the assumption that riders really wanted bikes in empty cells – supported by [3], but not directly observable in our data.

## 6. What-if scenarios for Lime's operations team

**What if the night crew is limited?** With a cap M on bikes moved per night:

| M (bikes/night) | 250 | 500 | 1,000 | 1,500 | no cap |
|---|---|---|---|---|---|
| lost trips/day | 11,556 | 11,150 | 10,571 | 10,224 | 10,024 |
| share of the full benefit | 26% | 45% | 73% | 90% | 100% |
| dual of (7): EUR/day per extra bike allowed | 5.59 | 4.29 | 2.40 | 0.97 | 0 |

The dual of the cap is what one more bike of crew capacity is worth; it falls from EUR 5.59 for the
250th bike to EUR 0.97 for the 1,500th. A crew moving 1,000–1,500 bikes per night keeps most of the
benefit.

**What if demand is higher or lower?** 

| Demand level (weekdays) | × 0.8 | × 0.9 | × 1.0 (base) | × 1.2 |
|---|---|---|---|---|
| lost trips/day, no relocation | 7,975 | 9,938 | 12,082 | 16,902 |
| re-optimised plan: change in lost trips / saving per day | −25.1% / EUR 5,331 | −20.4% / EUR 5,453 | −17.0% / EUR 5,604 | −12.6% / EUR 5,951 |
| base plan kept fixed: change / saving per day | −23.3% / EUR 4,898 | −19.8% / EUR 5,280 | – | −12.3% / EUR 5,674 |
| bikes moved (re-optimised) | 2,200 | 2,141 | 2,090 | 1,978 |

× 0.9 and × 0.8 stand for 10% and 20% of the observed trips being Lime operations rather than customers (D2 Assumption 7); × 1.2 is a demand spike. The plan hardly changes (1,978–2,200 bikes), and keeping the base plan loses at most 8% of the saving: the plan is robust to the *level* of demand. With 20% more demand the percentage gain shrinks while the euro saving grows – the fleet, not the plan, limits how many extra trips can be served. Since a uniform drop of 20% barely hurts the fixed plan, its weak result on the November days (Section 4) points to a change in *where and when* demand occurs, not only in how much.

**What if riders walk to a neighbouring cell?** Our base case treats every request in an empty cell
as lost, following the 95% found for Paris [3]. If instead a share ρ of these riders walked on and
found a bike, a lost trip would only cost (1 − ρ)·p. For ρ = 20% / 40% this is p = EUR 2.80 / 2.10,
which lies inside the p range of Section 5 , where relocation still cuts lost trips by about 16–17% (optimistic, because it assumes the
neighbouring cell always has a bike).

**What if every van stop has a fixed cost?** The LP plan moves only 2.2 bikes per pair on average
and 36% of its pairs carry less than one bike – a van would not stop for that. We added a binary
z_ij per pair with x_ij ≤ s_i z_ij and a cost f per stop (a MIP). The full-city MIP with 80,000
binaries is too large, so we solved it for two arrondissements (18th and 15th) with the same data.

| Fixed cost per stop (18th unless noted) | EUR 0 (LP) | EUR 1 | EUR 2 | EUR 5 | EUR 10 |
|---|---|---|---|---|---|
| van stops (pairs used) | 61 | 30 | 23 | 17 | 14 |
| bikes per stop | 3.2 | 6.1 | 7.4 | 9.3 | 10.1 |
| bikes moved | 196 | 184 | 170 | 158 | 142 |
| change in lost trips vs no relocation | −28.5% | −27.5% | −26.4% | −25.0% | −23.2% |
| saving per day incl. stop costs | EUR 363 | EUR 322 | EUR 295 | EUR 240 | EUR 165 |
| *15th:* van stops / bikes per stop | 86 / 2.2 | 41 / 4.3 | 29 / 5.5 | 24 / 6.1 | 13 / 7.8 |
| *15th:* change in lost trips / saving per day | −30.5% / EUR 378 | −29.2% / EUR 324 | −27.5% / EUR 287 | −25.8% / EUR 209 | −19.2% / EUR 119 |

![What-ifs: cost of a lost trip and fixed cost per stop](whatif.png)

*Figure 3. Left: bikes moved and share of lost trips avoided as p varies. Right: bikes per van stop
as the fixed cost per stop rises (MIP, one arrondissement).*

A stop cost of only EUR 1 halves the number of stops and doubles the bikes per stop, while the reduction in lost trips falls by one percentage point; even at EUR 10 per stop the plan keeps 80% of the LP's reduction with 14 stops of about 10 bikes. The 15th arrondissement shows the same pattern up to EUR 5 per stop; at EUR 10 it drops to 13 stops and keeps only 63% of the LP's reduction, so very high stop costs do start to bite. The LP's many tiny moves are therefore not essential: a bundled plan keeps most of the benefit. (Inside one arrondissement the reduction is larger than city-wide because bikes cannot leave the area during the day, so we compare these runs only with each other. MIP gaps are below 1%.)

## 7. Dual values: where would one more bike help?

The duals of the base weekday LP give the value of one more unit of each resource (`lp_model.py
--duals`). Because the LP is degenerate (191 unused pairs have reduced cost 0, i.e. alternative
optimal plans exist), we read patterns, not single cell values.

- **One more bike in the morning** (dual of (2), summed over the days) is worth **EUR 5.22 per day**
  on average (median 5.95, max 7.22) – about 1.5 trips. In 81% of cells it is worth EUR 5–7.2.
- It is worth **0 in 138 cells**, 130 of them in the Bois de Boulogne and Bois de Vincennes (12th
  and 16th), where extra bikes would never be used.
- It is highest in the north-east (19th, 10th, 9th, 18th: EUR 6.5–6.7) and at the edge of the Bois
  de Boulogne, where one cell receives 20 bikes and still runs empty in 78% of its hours.
- **One more request** (dual of (6)) costs most at the 18:00 evening peak (EUR 0.54 on average,
  951 lost trips per day in that hour).

![Shadow price of one more morning bike per cell](duals_morning_bike_map.png)

*Figure 4. Value of one more bike in the morning per cell (EUR per day), base weekday plan.*

**Why the plan stops at 2,090 bikes.** Almost everywhere a morning bike is worth about the same
(EUR 5–7). Moving a bike only pays if the receiving cell values it more than the sending cell by at
least the move cost (≈ EUR 0.77). Once those differences are used up, about 10,000 trips per day
remain lost because there are simply not enough bikes. **Would more bikes pay?** At p = EUR 3.50
(revenue) an extra bike is worth EUR 5.22 per day, i.e. EUR 3,800 over an assumed two-year life.
At p = EUR 1 (close to Lime's EBITDA of USD 0.70 per ride) it is worth EUR 1.38 per day, about
EUR 1,000 over two years. With typical e-bike prices of EUR 1,000–3,000 (assumed; Lime's own cost is
not public), extra bikes pay on revenue but only marginally on margin – a question for Lime's
internal unit costs.

## 8. Limitations

- **Static plan.** One plan per day type from mean night stocks. This is the main weakness: −17%
  in-sample becomes −6% on new weekdays; a weekly re-fit recovers part of it (−10.5%).
- **Demand estimate.** Demand is inferred from snapshots and corrected for empty minutes (+21–24%).
  It is the least certain input, and its unexplained shift between October and November limits how
  much a fixed plan can be trusted. Without the correction the saving drops from EUR 5,604 to 1,697 per day (Section 5): this is the assumption the euro results depend on most.
- **Return model.** Returns follow the observed city-wide return shares of each hour, whatever the
  trip's origin, because changing bike ids make origin–destination pairs unobservable. This acts like
  a small free relocation during the day (it also makes the 07:00 demand dual slightly negative) and
  may overstate how well the system rebalances itself.
- **Costs.** p, h, v, Q are estimates from public figures, not Lime data; p is revenue, not margin.
  The plan itself is robust to them , but the euro value scales with p (EUR 761 per day at p = 1, 5,604 at 3.50).
- **Operations.** No van routing, shift length or crew size beyond the cap M; battery swaps are not
  modelled. The fixed cost per stop is only solved per arrondissement.
- **Weekends.** Fitted on 4 days (rolling: 2 days); weekend results are weak evidence either way.
- **No riders walking to neighbouring cells** in the base case; the what-if in Section 6 is an
  optimistic approximation.

## 9. Future directions

With another semester, more data or more computing time we would:

1. **Re-plan every night from that night's actual bike positions** with demand from a rolling window
   of several recent weeks, and test how long the window should be (our weekly re-fit is the first
   step).
2. **Forecast demand** with weather, holidays and events instead of averaging past days, to handle
   shifts like the October–November drop.
3. **Solve the fixed-cost-per-stop MIP for all of Paris** with decomposition by area or a
   heuristic, and add **van routing** and shift limits, so the plan becomes a crew schedule.
4. **Model walking to neighbouring cells explicitly** (substitution variables between adjacent cells)
   instead of through p.
5. **Daytime relocation** for cells that run empty in the afternoon, which no night plan can fix.
6. **Fleet sizing**: combine the duals with Lime's real bike costs to decide how many bikes to add
   and where.
7. **Validate with Lime**: compare our plan with Lime's actual relocations and costs.

## 10. Conclusion

**Problem.** Every night Lime decides how many of its ~7,100 Paris e-bikes to move with vans and
where, trading relocation cost against trips lost the next day in empty neighbourhoods.
**Approach.** From two months of public feed snapshots we reconstructed trips and demand on a 300 m
grid and built a two-stage stochastic LP (716,000 variables) that chooses one night plan and tests it
on every observed day, with endogenous returns so that relocated bikes keep being ridden.
**Results.** In-sample the optimal plan moves about 2,100 bikes per night and cuts lost trips by 17%
and daily cost by 13% (EUR 36,685 vs 42,289). The plan is robust to the cost assumptions, and 1,000
bikes per night already give 73% of the benefit. It stays worthwhile if a lost trip is worth only EUR 1, if demand is 20% higher or lower, and with a fixed cost per van stop, which bundles the plan into fewer, fuller stops at little loss; its euro value, however, depends strongly on our correction for unobserved demand. On unseen later weekdays a fixed
October plan keeps only −6% (EUR 680 per day), because demand fell by a quarter; re-fitting weekly on
the previous week doubles that to −10.5% (EUR 920 per day). The duals show that the fleet, not
relocation, is the binding resource. **Meaning.** Night relocation is worth doing, but only as a
routine that is re-fitted every week on recent days – the model solves in minutes – with a crew sized
for the first 1,000–1,500 most valuable moves.

## References

[1] MobilityData. *General Bikeshare Feed Specification (GBFS)*, v2.2. <https://github.com/MobilityData/gbfs>.
Lime Paris feed: <https://data.lime.bike/api/partners/v2/gbfs/paris/gbfs.json> (Licence Ouverte 2.0).

[2] Ville de Paris Open Data. *Quartiers administratifs* (arrondissement boundaries). <https://opendata.paris.fr>

[3] Kabra, A., Belavina, E., Girotra, K. (2020). Bike-share systems: accessibility and availability.
*Management Science* 66(9), 3803–3824. <https://doi.org/10.1287/mnsc.2019.3407>

[4] Gurobi Optimization, LLC. *Gurobi Optimizer* 13.0.3 (Academic licence). <https://www.gurobi.com>

[5] Huangfu, Q., Hall, J. A. J. (2018). Parallelizing the dual revised simplex method. *Mathematical
Programming Computation* 10, 119–142 (HiGHS).

[6] Lime (2025). Lime delivers record revenue and profitability, positive free cash flow in 2024
[press release]. <https://www.silicon.co.uk/press-release/lime-delivers-record-revenue-and-profitability-positive-free-cash-flow-in-2024>

[7] Pal, A., Zhang, Y. (2015). Free-floating bike sharing: solving real-life large-scale static
rebalancing problems. Optimization Online. <https://optimization-online.org/wp-content/uploads/2015/11/5187.pdf>

[8] Legisocial (2026). Montant du SMIC 2026. <https://www.legisocial.fr/reperes-sociaux/montant-smic-2026-taux-horaire-net-brut.html>
