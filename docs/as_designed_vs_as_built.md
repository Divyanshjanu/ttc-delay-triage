# As designed (Assignment 3 proposal) vs as built

Every difference needs the team's reason.

| Part | As designed | As built | Reason [TEAM] |
|---|---|---|---|
| Live alerts source | TTC GTFS-realtime alerts | alerts.ttc.ca JSON (TTC alerts page) | |
| Ground truth for live error | Vehicle positions every 20 s, gap back within 1.5x headway | Alert disappears from the feed for 2 polls | |
| NIA flag | Geocode each delay's location | Route has 30%+ of stops in an NIA | |
| Cloud | AWS or Google Cloud, chosen in week 3 | AWS ECS Express Mode, us-east-2 | |
| Datastore | Managed Postgres for open delays | No database; in-memory tracker + CSV in /tmp + log lines | |
| Retraining | Weekly | Monthly GitHub Actions job + quality gate | |
| Quantiles | P10, P50, P90 | P10, P50, P75, P90 (P75 option for ranking) | |
| /triage latency target | 300 ms for 40 delays | Test asserts under 1,500 ms; load test measures p95 | |
| Training weather | Environment Canada hourly (station 51459) | Open-Meteo historical archive, Toronto Pearson (Environment Canada bulk download returned a web page, Dec 2026) | |
| Live weather | Not specified (Environment Canada named for training) | Open-Meteo (temperature and precipitation) | |
| Extra, not in proposal | | API keys per customer, usage log, quality gate, version lock, replay snapshot, data check | |
