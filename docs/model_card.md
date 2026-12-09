# Model card: TTC Delay Triage remaining-time model

**Owner:** Aradhya Marya (model and fairness) · **Sign-off:** Aradhya Marya approves the model and the fairness check, then Divyansh Janu does the deployment release check, before a new image is tagged and released · **Version:** see `/health` and `/model-info`

## What it does
For an open TTC bus delay, predicts how many more minutes it will last (P10, P50, P75, P90), given how long it has
already lasted. The API multiplies the P50 (or P75 with `RANK_BY=p75`) by riders per minute on that route and hour,
and ranks open delays by that impact. It supports a dispatcher's decision; it does not make it.

## Model
- scikit-learn `HistGradientBoostingRegressor`, quantile loss, one model per quantile (0.1, 0.5, 0.75, 0.9)
- Features: route, cause group, minutes elapsed, hour, day of week, temperature, precipitation
- Not used on purpose: Min Gap (recorded after the delay), vehicle number (could identify drivers)
- Baseline it must beat: median remaining minutes per cause group and elapsed landmark

## Data
- City of Toronto TTC Bus Delay Data, 2014 to latest, cut into landmark rows at 0, 5, 10, 20, 30 minutes
- Open-Meteo historical archive hourly weather at Toronto Pearson (training; the Environment Canada bulk download returned a web page instead of CSV in Dec 2026); Open-Meteo current weather (live)
- TTC 2025 weekday boardings by route; TTC GTFS schedule; City of Toronto Neighbourhood Improvement Areas
- Test set: the last 3 months, never seen in training. Exact dates: `/model-info` → `trained_with.test_from/test_to`

## Results on the test months
Deployed model: trained 2026-12-09, test months 2026-07-31 to 2026-10-31 (34,678 test rows, 1,809,651 training
rows), quality gate passed. Full tables: [model_card_results.md](model_card_results.md).

| Check | Result | Target |
|---|---|---|
| MAE of P50 vs simple rule, per landmark (minutes) | 0 min: 7.83 vs 9.59 · 5 min: 7.53 vs 9.45 · 10 min: 9.54 vs 10.87 · 20 min: 15.42 vs 15.80 · 30 min: 35.96 vs 35.74 | Beat the rule at 0 min; no more than 5% worse at any landmark (quality gate) |
| P10 to P90 coverage, overall | 79.4% | 75 to 85% (the gate fails outside 70 to 90%) |
| Coverage per cause group | 77.1% (passenger) to 84.4% (road) | 75 to 85% |
| Precision@3 vs baseline ranking | 0.902 with P50 (0.905 with P75) vs 0.880 for the rule | Beat the rule |
| NIA share of top 3, rider vs equity weighted | 42.7% rider-weighted vs 47.7% equity-weighted (1.5x) | Gap under 20 points |

At 30 minutes the model is 0.6% worse than the rule, inside the gate's 5% limit. For road-cause delays it is also
level with the rule (42.30 vs 42.19).

## Fairness check
Check run: on the 3-month held-out test set, at minute 0, the share of top-3 spots that go to routes serving
Neighbourhood Improvement Areas, once with the rider-weighted ranking and once with an equity-weighted ranking that
multiplies NIA delays by 1.5 (`metrics.nia_share_top3`, run by `train.py`).

Threshold: a gap of 20 percentage points or more between the two rankings means the weighting policy must be
discussed (from our proposal).

Result: 42.7% rider-weighted vs 47.7% equity-weighted, a gap of 5.0 points, within the threshold.

If it is breached: discuss the weighting policy with TTC stakeholders; the system does not change the weighting on its
own. The service keeps `RANK_BY=p50` until `p75` has its own fairness evaluation (decision log, 2026-12-09).

## Limits
- No better than the simple rule once a delay has lasted 30 minutes or more.
- Landmarks stop at 30 minutes, while live alerts can be hours old (live mode skips alerts older than 4 hours).
- Riders per minute is an estimate: 2025 weekday boardings spread across the day by the schedule.
- The NIA flag is per route (30% or more of its stops), not per delay location.
- Live mode reads the feed behind alerts.ttc.ca, which is not an officially documented API.
- The live monitor counts a delay as over when its alert leaves the feed, which can be later than buses recovering.

## Intended use / not intended for
Intended: decision support for TTC Transit Control dispatchers choosing where a spare bus goes first, and range
estimates of how much longer a delay may last.

Not intended for: automated dispatch without a person deciding, tracking or evaluating drivers, or use as an official
TTC service. This is an independent student project, not affiliated with or endorsed by the TTC.
