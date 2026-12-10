# As designed (Assignment 3 proposal) vs as built

Every difference needs the team's reason.

| Part | As designed | As built | Reason |
|---|---|---|---|
| Live alerts source | TTC GTFS-realtime alerts | alerts.ttc.ca JSON (TTC alerts page) | It already uses normal TTC route numbers, so no GTFS ID translation was needed. It is not an official API, so the URL is a setting and every failure is caught (live.py). Official GTFS-realtime is the next step (debt #6). |
| Ground truth for live error | Vehicle positions every 20 s, gap back within 1.5x headway | Alert disappears from the feed for 2 polls | Uses the feed live mode already reads, so there is no second real-time source to run. Trade-off: "delay over" can be a little late (debt #8). |
| NIA flag | Geocode each delay's location | Route has 30%+ of stops in an NIA | Delay locations are free text and would need geocoding; the GTFS stops of each route give a flag we can compute and test (get_data.py nia_routes). Listed as a limit in the model card. |
| Cloud | AWS or Google Cloud, chosen in week 3 | AWS ECS Express Mode, us-east-2: deployed and checked on Dec 1 (docs/ecs_running.png), then deleted to avoid ongoing cost. Redeployed with image v1.5 on Dec 9 (docs/cloud_v15.png) for the Dec 10 demo, with the same image on local Docker as the backup | Our AWS organization's policy denied CloudShell in the Canada region, so we deployed in Ohio. Deleting it after validation stopped idle charges. We redeployed so the judges can check the live cloud service directly, and will delete it right after the presentation (decision log, 2026-12-09). |
| Datastore | Managed Postgres for open delays | No database; in-memory tracker + CSV in /tmp + log lines | Keeps the service one container that runs in three commands. Trade-off: monitor history is lost on restart (debt #9). |
| Retraining | Weekly | Monthly GitHub Actions job + quality gate | A scheduled job that keeps a model only if it passes the gate; a drift-based trigger is the next step (debt #12, runbook). |
| Quantiles | P10, P50, P90 | P10, P50, P75, P90 (P75 option for ranking) | P75 is a cautious ranking option. The service ranks by P50 until P75 has its own fairness check (decision log, 2026-12-09). |
| /triage latency target | 300 ms for 40 delays | Test asserts under 1,500 ms; load test measures p95 | The unit test only catches a large slowdown on any CI machine; the 300 ms target is measured by the load test with 10 delays per request. 40 delays per request is not load tested yet. |
| Training weather | Environment Canada hourly (station 51459) | Open-Meteo historical archive, Toronto Pearson (Environment Canada bulk download returned a web page, Dec 2026) | The bulk CSV link returned the site's web page for every month; Open-Meteo is free, needs no key, and live mode already uses it (decision log, 2026-12-09, commit 649c16d). |
| Live weather | Not specified (Environment Canada named for training) | Open-Meteo (temperature and precipitation) | Free current temperature and precipitation with no key (live.py); training now uses the same source. |
| Extra, not in proposal | | API keys per customer, usage log, quality gate, version lock, replay snapshot, data check | Added while building to cover the course's production items: security, pipeline check, versioning, and a demo backup. |
