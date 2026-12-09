# Model card: TTC Delay Triage remaining-time model

**Owner:** [TEAM: name] · **Sign-off:** [TEAM: who approves a new model before it is deployed, and how] · **Version:** see `/health` and `/model-info`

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
[TEAM: copy the numbers from `artifacts/metrics.json` of the DEPLOYED model and write what they mean]

| Check | Result | Target |
|---|---|---|
| MAE of P50 vs simple rule, per landmark | | |
| P10 to P90 coverage, overall | | |
| Coverage per cause group | | |
| Precision@3 vs baseline ranking | | |
| NIA share of top 3, rider vs equity weighted | | |

## Fairness check
[TEAM: the check you ran, the acceptable gap you chose and why, the result, and what you will do if it fails]

## Limits
[TEAM: your own list. Facts you can start from: no better than the rule at 30+ min; landmarks stop at 30 min while
live alerts can be hours old; riders per minute is an estimate; NIA flag is per route; live feed is not an official API;
"delay over" = alert removed from the feed.]

## Intended use / not intended for
[TEAM]
