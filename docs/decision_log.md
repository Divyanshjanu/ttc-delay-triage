# Decision log

One row per decision, added **on the day it is made**, in the same commit as the change (or linked to the commit,
issue or PR). The panel compares these dates with the commit history, so never back-date a row: for decisions made
before this file existed, use the date of the commit that shows the decision and link that commit.

| Date | Decision | Alternatives and why chosen | Phase and framework | Commit or link |
|---|---|---|---|---|
| 2026-12-08 | Pipeline data check: provisional 20% maximum broken-row share, with a CLI override | Replaces silent dropping of broken rows; intentionally filtered rows are counted separately. The default is provisional: team justification and validation against the real data are pending. | Data preparation / pipeline validation | [Data check](https://github.com/AradhyaMarya047/ttc-delay-triage/commit/fb37c9d99b0a154f26d984e33ede749445fee063) |
| 2026-12-08 | Clearer data download and file-format error messages | Report unreadable inputs and skipped files rather than failing with an unclear message. Team confirmation of rationale pending. | Data ingestion / pipeline diagnostics | [Download changes](https://github.com/AradhyaMarya047/ttc-delay-triage/commit/df29f9f3af5a70269bd430344d1332fd36609df6) |
| 2026-12-09 | Load-test SLO for /triage (10 delays): p95 ≤ 300 ms, error rate ≤ 1% | Kept the 300 ms target from our Assignment 3 proposal so a dispatcher sees the ranking without a noticeable wait; 1% errors because a failed request is simply retried on the next screen refresh. Alternative: report numbers with no target, rejected because Phase 7 needs measured vs. target. | Phase 7, SLIs and SLOs | commit 0dd8f4e |
| 2026-12-09 | Rollback = start the previous Docker image tag (v1.1 → v1.0) with switch_version.py; measured 1.8 s locally | Every release gets its own image tag, so a bad release is undone by starting the previous tag, and /health shows which version is live. Alternatives: a single 'latest' tag (nothing to roll back to) or rebuilding old code from git (slower, and the rebuilt image may differ). | Phase 4 and 8, versioning and rollback | commit 8dc8889 |
| 2026-12-09 | Training weather from the Open-Meteo historical archive (Toronto Pearson) instead of Environment Canada hourly data | Environment Canada's bulk CSV download returned its website page instead of data for every month. Alternatives: download the files by hand, or train without weather. Dropping weather would make the model less useful, and a manual download cannot be repeated by the monthly retrain. Open-Meteo is free, needs no API key, and live mode already uses it, so training and live weather now come from the same source. Trade-off: Open-Meteo values are model estimates for the location, not readings measured at the station. | Data sources and ingestion | commit 649c16d |
| 2026-12-09 | Data check limit lowered from the provisional 20% to 5% broken rows | On the real data only 0.5% of rows were broken (3,782 of 820,169). Broken rows are always removed; the limit decides when to stop the whole training run, because that many broken rows usually means a source changed its file format. 5% catches such a change sooner. Alternative: keep 20% (fewer false stops, but a broken source could still produce a model). Trade-off: a new TTC file format could stop the monthly retrain; a person then reviews the report and can rerun once with --max-bad-share. | Data preparation, pipeline validation | this commit (checks.py) |
| 2026-12-09 | Keep ranking by P50 (RANK_BY=p50); P75 stays an option | P75 is the more cautious guess, so delays that could run long would rank higher. On the test data P75 scored 0.905 top-3 accuracy and P50 0.902, a gap too small to decide on. The fairness check (NIA share of the top 3) and the load test were run with P50 ranking, and the page shows P50 minutes, so switching now would ship a setting without its own fairness check. Next step: measure the NIA share for P75, then decide again. Trade-off: delays that could run long rank a little lower than with P75. | Phase 6, ranking and fairness | this commit |
| 2026-12-09 | Dec 10 demo runs from local Docker (image v1.3, real model), not a new AWS deploy | The AWS service was deleted after the Dec 1 deploy (evidence: docs/ecs_running.png; /health and the live page were checked then). Redeploying the day before the demo adds time and new failure points. Rollback (1.3 s) and the load test were measured on the local container, so the demo shows the same setup the numbers came from. Alternative: redeploy to ECS Express Mode (a real cloud URL, but untested today and it costs money while it runs). | Phase 8, deployment and operations | this commit |
| | | | | |
| | | | | |

## Decisions visible in the code that may need a row

These are topics only. The date, the alternatives and the reason must come from the team and the commit history.

- Cloud provider and service (AWS ECS Express Mode) and region (us-east-2)
- Mapping the 2025 file columns (Line, Station, Code) and the new cause codes into the same cause groups
- Cause groups (about 8) and how unknown codes fall back to their family letter
- Landmarks at 0, 5, 10, 20, 30 minutes
- Quantile gradient boosting (P10, P50, P90) and adding P75 for `RANK_BY`
- Quality gate rules (beat the rule at minute 0, not more than 5% worse elsewhere, coverage 70 to 90%)
- Test set = last 3 months
- Riders per minute from 2025 weekday boardings spread by schedule trips per hour
- NIA flag at route level (30% of stops) instead of geocoding each delay
- Live source: alerts.ttc.ca JSON instead of the official GTFS-realtime feed
- "Delay over" = alert gone from the feed for 2 polls, instead of live bus positions
- Monthly retrain on a schedule; deploying stays a human step
- API keys per customer, usage log per request
- Version lock of Python and scikit-learn between training and the image
- Data check limit (`--max-bad-share`, default 20%) and the API input limits (temperature, precipitation, 24 h age)
- Replay snapshot as the demo backup
- Image version tags and the rollback method
