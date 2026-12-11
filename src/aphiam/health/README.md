# How APHIAM calculates health impacts

The health step turns each scenario's InMAP PM2.5 into deaths attributable to it, by admin
unit, and compares every scenario with the reference. It follows Huang et al. (2025),
which uses BenMAP-CE's log-linear method (see [References](#references)). The code is in this
folder: `exposure.py`, `population.py`, `crf.py`, `impact.py`, and `assess.py`, which runs
them.

## Inputs

| Input | From | What APHIAM uses |
|---|---|---|
| PM2.5 per InMAP grid cell, and the people InMAP places in each cell (`TotalPop`) | the InMAP step | modeled PM2.5 (InMAP's TotalPM25: primary PM2.5 plus particulate sulfate, nitrate, ammonium and secondary organic aerosol) and its five components |
| Admin units with boundaries, population by unit × age band × year, baseline mortality rates by unit × age band × year | the region's health data package (`aphiam/health-baseline/1`) | which units, their boundaries, the population split, the baseline mortality rates |
| National population by year | the GCAM scenario | the population total |
| Concentration-response functions | `reference/crf_parameters.csv`, plus the region's own in its `crfs.csv` | the coefficient, its range, its age range (start and end age) |
| Correction terms per InMAP cell | the correct step (`correction/`), when the region config has a `correction:` block | each cell's term, applied to TotalPM25 before anything else |

The health step uses bias-corrected PM2.5 (decision aphiam-M4). When the region config has a
`correction:` block, every InMAP cell's TotalPM25 is corrected with the correct step's terms
before it is averaged, and InMAP's own value is kept beside it as `TotalPM25_raw`. The
components stay raw. The step also gives the central deaths from `TotalPM25_raw`
(`deaths_raw`, `avoided_deaths_raw`), and the report shows them beside the corrected ones.
The correction term is the same in every model year to 2100, so the raw results show how
much of each result comes from it (decision aphiam-M8, open).
[`correction/README.md`](../correction/README.md) explains the terms. The step refuses terms
made with another `correction:` block, from a base run or target files that have changed, or
for another grid. It also refuses terms from a monitor target, whose corrected field is the
fused surface that aphiam-M3 keeps out of this step.

Without a `correction:` block the step runs on raw InMAP PM2.5 and warns. That concentration
is in-region PM2.5 in each scenario (from the region's own emissions), not total ambient
PM2.5, and the deaths are those attributable to in-region PM2.5.

## 1. Population-weighted exposure: from grid cells to admin units

InMAP reports one concentration per grid cell. Global InMAP cells vary in size, from a few
kilometers in cities to hundreds of kilometers over the ocean, so an admin unit can hold many
cells, and a cell can cross several admin units. Each admin unit's concentration is the
average over the people living in it:

```text
intersection          = cell ∩ admin unit
people(intersection)  = TotalPop(cell) × area(intersection) / area(cell)
C(admin unit)         = Σ people(intersection) × C(cell) / Σ people(intersection),
                        summed over the intersections in the admin unit
```

- **Many cells in one admin unit**: the admin unit gets their average, each weighted by the
  people in its part of the admin unit. A dense city cell counts more than an empty mountain
  cell.
- **A cell crossing a boundary**: its people are split between the admin units by area,
  which assumes they are spread evenly inside the cell.
- **A cell larger than an admin unit**: the admin unit gets that cell's value.
- **An admin unit with no people in any of its intersections** (an uninhabited island): the
  area-weighted average instead. `weighting` in the output says which was used.

Areas are measured in an equal-area projection (EPSG:6933). The cell populations are used
only as weights here. The population counts below come from the health baseline and GCAM.
The grid itself is kept for maps (`inmap/outputs/`). It is not used for health, because
population and baseline mortality rates exist only by admin unit.

## 2. Population: GCAM's total, split by the health baseline

The national population of each model year comes from the GCAM scenario, so population
moves with the activity that produced the emissions. The health baseline only says how that
total splits across units and age bands:

```text
Pop(unit, age, year) = GCAM total(year) × baseline(unit, age, y*) / Σ baseline(·, ·, y*)
```

`y*` is the model year if the baseline has it, else the latest year before it, else the
earliest year after it (decision aphiam-H6).

The option `--population baseline` uses the baseline's own counts instead. APHIAM warns when
it is chosen, because population then no longer matches the GCAM run's.

### Past the baseline's last year

The baseline's population ends at some year T (2042 for Korea), while GCAM's scenarios may
run to 2100. Past T, every unit and age band follows GCAM's population (decision
aphiam-H7, `population.py: join_to_gcam`). The join keeps each series continuous and
differentiable at T: the same value and the same growth rate on both sides.

```text
G(t)       GCAM's national population, a monotone cubic (PCHIP) on ln G through its model years
g          d ln G/dt at T
T'         the baseline's population year before T
s_i        [ln B_i(T) − ln B_i(T')] / (T − T'), series i's own log growth a year over the
           baseline's last step

ln P_i(t)  = ln B_i(T) + [ln G(t) − ln G(T)] + (s_i − g) τ (1 − exp(−(t − T)/τ))
```

A series starts at its own value with its own growth, and its growth moves to GCAM's with a
time constant τ of 10 years. About two thirds of the difference is gone after 10 years and
99% after 46. Summed over the series, these paths need not add up to a sensible total, so
every series in year t is rescaled to a national target N(t):

```text
a          = ln B_N(T) − ln G(T)          the gap between the baseline's total and GCAM's
s_N        = Σ B_i(T) s_i / B_N(T)        the baseline's national growth
b          = (s_N − g) + a / τ
ln N(t)    = ln G(t) + (a + b (t − T)) exp(−(t − T)/τ)

Pop_i(t)   = P_i(t) × N(t) / Σ P_i(t)
```

N starts at the baseline's total with its slope and converges to GCAM's total over the same
time constant. The rescaling factor is 1 at T with zero slope, so every series stays
continuous and differentiable. A series with no people at T keeps none. One with no people
in the year before T has no growth of its own and follows GCAM's from the start.

How this meets the population option:

- `gcam` (the default) uses only the joined series' split, times GCAM's total, as before T.
  The national total is exactly GCAM's, and N(t) changes nothing.
- `baseline` uses the joined series as they are, so its total moves from the baseline's to
  GCAM's. Past T it needs GCAM's population too.

Both sources assume the baseline's age bands cover every age, since GCAM's total counts
everyone. A baseline with only some ages (25 and over, say) would, with `baseline`, have its
total pulled toward the whole country's.

G(t) runs through the scenario's model years (the periods of `gcam.years` in the region
config up to the scenario's last one), because the activity step reads GCAM's population
only for those. So g at T, and G(t) between model years, depend on that list. A run that
drops a period around T, or lists only 2021 and 2050, gets different populations past T for
the same scenario. List every GCAM period from before T to the last year.

For Korea with GCAM-KAIST's population, Sejong grows about 0.9% a year at 2042 while GCAM
falls about 0.5%. Joined, Sejong keeps growing until 2048 and then falls with GCAM. The
national total starts about 4,600 people below GCAM's at 2042 and stays within 0.3% of it.

## 3. Baseline mortality

The baseline mortality rate of each admin unit and age band (deaths per person per year, for
the endpoint a CRF needs) comes from the health baseline. It is the rate of the model year
or, by the same rule as `y*`, of the nearest year before it. A baseline that stops at its
last observed year has those rates held constant into the future. Korea's (nzk-health
v0.3.0) gives rates for every year to 2100, its 2024 rates scaled by Korea's WPP 2024 death
rates by age band, so each model year uses its own.

## 4. Concentration-response functions and the health impact function

For each unit `c`, age band `a`, scenario `s` and year `t`:

```text
PAF(c, s, t)       = 1 − exp(−β × max(0, C(c, s, t) − C₀))        population attributable fraction
Deaths(c, a, s, t) = PAF(c, s, t) × y₀(c, a, t) × Pop(c, a, t)
```

`β` is the concentration-response coefficient (per µg/m³) and `C₀` its counterfactual
concentration (0 for Krewski, following Huang et al. 2025). Only age bands the CRF covers are
counted (30 and over for Krewski). The lower and upper estimates replace `β` with the ends of
its 95% interval. They show the CRF's uncertainty only, not that of the concentrations,
population or rates.

| CRF | Endpoint | Ages | Role |
|---|---|---|---|
| Krewski et al. 2009 (ACS), as in Huang et al. 2025 | all-cause | 30+ | primary, used in the report |
| Burnett et al. 2018 GEMM, NCD+LRI | NCD + lower respiratory infection | 25+ | sensitivity |
| The region's own (`crfs.csv`) | as listed | as listed | sensitivity CRFs |

A CRF whose endpoint the baseline has no rates for is reported as blocked in
`crf_status.csv`, never run on a different endpoint.

## 5. Comparing scenarios

A scenario's avoided deaths are the reference's attributable deaths minus the scenario's,
for the same year and area:

```text
Avoided(s, t) = Σ Deaths(c, a, ref, t) − Σ Deaths(c, a, s, t)
```

Positive means fewer deaths than the reference. When the scenario is a mitigation scenario,
a positive value is a health co-benefit and a negative value a co-harm (IPCC: adverse
side-effect). Because `PAF` is not linear in `C`, this is the difference of two totals, not
the CRF applied to the difference in concentration. The range is the same difference taken
at the lower and the upper `β`. In `avoided_deaths.csv`, `_ci_low` and `_ci_high` mean "at
the low β" and "at the high β", so where avoided deaths are negative (a co-harm) `_ci_low` is
above the central value. They are not ordered bounds.

Scenarios can end at different periods (aphiam-R5). A scenario-year the reference has no
simulation for still gets its deaths, but no avoided deaths. The step warns, names those
years in its manifest (`years_without_reference`) and the methods paragraph says so. A
reference that runs to every other scenario's last period avoids this.

## 6. Levels

Everything is reported at the baseline's own admin level (`district` for Korea), at each
parent level the baseline declares (`province`), and for the whole region. Deaths are summed.
Concentrations are averaged over the population of the model year.

## Outputs (`health/` in the run folder)

| File | Rows |
|---|---|
| `exposure.csv` | level, area, scenario, year: population-weighted PM2.5 (corrected, when a correction ran, with `TotalPM25_raw` beside it) and components, population |
| `deaths.csv` | level, area, CRF, scenario, year: attributable deaths, lower, upper, and `deaths_raw` (central, from raw InMAP) when a correction ran |
| `avoided_deaths.csv` | level, area, CRF, year, reference, scenario: avoided deaths, lower, upper, and `avoided_deaths_raw` when a correction ran |
| `crf_status.csv` | each CRF: complete, or blocked and why |
| `manifest.json` | the options, the baseline and GCAM years used for every scenario-year, the year after which population is joined to GCAM's (`population_joined_to_gcam`, null when no model year is past it), the scenario-years with no reference year to compare with (`years_without_reference`), whether InMAP converged, and `correction`: the correction applied (form, target, base run, counts, cells set to zero in each scenario-year), or null with a warning |

## Not yet included

Sensitivity analysis, Monte Carlo uncertainty, scenario comparison beyond the reference, and
the decomposition of changes into population growth, aging, baseline mortality and
exposure (`analysis/decomposition.py` holds that method) are in development.

## References

- Huang, X., Peng, W., Zhao, A., Ou, Y., Kennedy, S., Iyer, G., McJeon, H., Cui, R., and
  Hultman, N. (2025). Substantial air quality and health co-benefits from combined federal
  and subnational climate actions in the United States. *One Earth*.
  https://doi.org/10.1016/j.oneear.2025.101232
- Krewski et al. (2009). *Extended follow-up and spatial analysis of the American Cancer
  Society study linking particulate air pollution and mortality*. Health Effects Institute
  Research Report 140.
- Burnett et al. (2018). Global estimates of mortality associated with long-term exposure to
  outdoor fine particulate matter. *PNAS*. https://doi.org/10.1073/pnas.1803222115
- US EPA (2025). BenMAP-CE User's Manual, August 2025 (BenMAP-CE 1.5.8).
  https://www.epa.gov/system/files/documents/2025-08/benmap_usermanual_2025_08_11_1.pdf;
  Sacks et al. (2018), https://doi.org/10.1016/j.envsoft.2018.02.009
- Global InMAP model data v1.1.0. https://doi.org/10.5281/zenodo.6189451

The evidence behind every CRF parameter, with sources, is in `reference/crf_evidence.csv`.
