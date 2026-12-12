# Runbook: TTC Delay Triage

**On call:** Divyansh Janu · **Backup:** Mirza Mustafa Ali Khan · **Service URL:** `http://localhost:8080` (local Docker, image `v1.5`; the AWS ECS Express Mode service in `us-east-2` ran Dec 9 to Dec 11 and was deleted after the presentation; to redeploy, see DEPLOY.md, section 3c) · **Last rollback test:** 2026-12-09, v1.4 → v1.3, 1.9 s (local Docker, real model)

Severity: **SEV-1** = no rankings at all or a security breach, act now · **SEV-2** = wrong or slow answers for customers, fix the same day · **SEV-3** = one part degraded, the core service still works, fix next working day.

First check, always: `curl https://YOUR-URL/health` (shows `version`, `model_trained_at`, `model_loaded`).
Logs are one JSON line per event; filter on `"event"`.

| What you see | Likely cause | What to do | Severity |
|---|---|---|---|
| `/live` returns 503 "Couldn't reach the TTC alerts feed" | alerts.ttc.ca down or changed | Wait 1 to 2 polls. For a demo use `/live?replay=1`. If it lasts, check `TTC_ALERTS_URL` still answers in a browser. `/triage` keeps working. | SEV-3: only live mode is down; `/triage` and replay work |
| `/health` has `model_loaded: false`, or the service restarts | `artifacts/model.joblib` missing or unreadable | Roll back to the previous image tag (below). Then rebuild the release with `make_release.py`. | SEV-1: no rankings at all |
| Startup log `"event": "version_mismatch"` | Image installs a different scikit-learn than training used | Run `lock_requirements.py` on the training machine, rebuild, redeploy. Until then roll back. | SEV-2: answers may be wrong without any error |
| Many `"event": "input_rejected"` lines | A client is sending bad data (future times, letters as routes) | Look at the `problems` in the log line and contact that customer (usage log shows who). Nothing to fix on our side. | SEV-3: the service is healthy; one client is not |
| p95 latency or error rate above the SLO | Load spike or a slow model | Check request count per customer in the usage log. Add an instance or set a minimum of 1. Re-run the load test. | SEV-2: slow or failed answers for every customer |
| Monthly retrain run fails with "DATA CHECK FAILED" | The TTC changed or broke a delay file | Read the reasons in the run log. Fix the column mapping in `get_data.py`. The running service is not affected. | SEV-3: the current model keeps serving; it only ages |
| Monthly retrain run fails with "QUALITY GATE FAILED" | New model is worse than the simple rule | Keep the current model. Inspect `artifacts_rejected/metrics.json`. | SEV-3: the gate did its job; the current model keeps serving |
| `/monitor` coverage far outside 75 to 85% | Model drift (live delays differ from training) | Alert and start an out-of-cycle retrain and investigation if the 7-day rolling P10 to P90 coverage on recovered delays falls outside 70 to 90% (the quality gate's range), or if P50 MAE is worse than the simple-rule baseline for 3 days in a row. Keep the current model until a retrained one passes the gate. | SEV-2: rankings may be off while the service looks healthy |
| An API key is leaked | Key committed or shared | Remove it from `API_KEYS`, redeploy, issue a new key. Check git history. | SEV-1: anyone can call the API and bill to that customer |

## Rollback

Local / demo:
```bash
python switch_version.py v1.3      # prints the seconds taken and the version /health now reports
```
AWS: update the ECS service to the previous image tag in ECR, then check `/health` shows the old `version`.

Measured rollback times on 2026-12-09, local Docker Desktop, MacBook Air M3, with switch_version.py:

| From → to | Model in the image | Seconds |
|---|---|---|
| v1.1 → v1.0 | demo model | 1.8 |
| v1.3 → v1.2 | real model | 1.3 |
| v1.4 → v1.3 | real model | 1.9 |

AWS rollback: not measured. The AWS service ran Dec 9 to Dec 11 and is now deleted; a rollback there would mean updating the ECS service to the previous image tag in ECR (DEPLOY.md, section 3c) and checking `/health`.
