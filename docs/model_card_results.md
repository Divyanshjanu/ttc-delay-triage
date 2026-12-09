# Model card: numbers from the deployed model

Trained at: 2026-12-09T17:01:47+00:00 · Test period: 2026-07-31 to 2026-10-31 · Train rows: 1809651 · Test rows: 34678 · Quality gate passed: True

Remaining-time error per landmark (minutes, lower is better)

| Minutes already elapsed | Simple rule MAE | Model P50 MAE | P10-P90 coverage |
|---|---|---|---|
| 0 | 9.59 | 7.83 | 79.5% |
| 5 | 9.45 | 7.53 | 78.0% |
| 10 | 10.87 | 9.54 | 81.1% |
| 20 | 15.80 | 15.42 | 79.0% |
| 30 | 35.74 | 35.96 | 83.3% |

Overall P10-P90 coverage: 79.4% · Overall P50 MAE: 9.44 min

Coverage per cause group

| Cause group | Test rows | P10-P90 coverage | Simple rule MAE | Model P50 MAE |
|---|---|---|---|---|
| vehicle | 10777 | 79.4% | 5.36 | 3.64 |
| operations | 10108 | 78.1% | 6.11 | 4.11 |
| road | 4611 | 84.4% | 42.19 | 42.30 |
| passenger | 3074 | 77.1% | 6.04 | 3.99 |
| emergency | 2411 | 78.6% | 6.83 | 5.17 |
| crash | 2267 | 78.2% | 8.83 | 6.89 |
| other | 1355 | 81.7% | 6.47 | 5.46 |

Ranking and fairness (new delays, minute 0)

| Check | Value |
|---|---|
| Precision@3, model (P50) | 0.902 |
| Precision@3, model (P75) | 0.905 |
| Precision@3, simple rule | 0.880 |
| NIA share of top 3, rider-weighted | 42.7% |
| NIA share of top 3, equity-weighted | 47.7% |
| Better ranking setting on the test data (the app uses RANK_BY, default p50) | p75 |
