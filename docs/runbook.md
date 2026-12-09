# Runbook: TTC Delay Triage

**On call:** [TEAM: name] · **Backup:** [TEAM: name] · **Service URL:** [TEAM] · **Last rollback test:** 2026-12-09, v1.1 → v1.0, 1.8 s (local Docker)

First check, always: `curl https://YOUR-URL/health` (shows `version`, `model_trained_at`, `model_loaded`).
Logs are one JSON line per event; filter on `"event"`.

| What you see | Likely cause | What to do | Severity [TEAM] |
|---|---|---|---|
| `/live` returns 503 "Couldn't reach the TTC alerts feed" | alerts.ttc.ca down or changed | Wait 1 to 2 polls. For a demo use `/live?replay=1`. If it lasts, check `TTC_ALERTS_URL` still answers in a browser. `/triage` keeps working. | |
| `/health` has `model_loaded: false`, or the service restarts | `artifacts/model.joblib` missing or unreadable | Roll back to the previous image tag (below). Then rebuild the release with `make_release.py`. | |
| Startup log `"event": "version_mismatch"` | Image installs a different scikit-learn than training used | Run `lock_requirements.py` on the training machine, rebuild, redeploy. Until then roll back. | |
| Many `"event": "input_rejected"` lines | A client is sending bad data (future times, letters as routes) | Look at the `problems` in the log line and contact that customer (usage log shows who). Nothing to fix on our side. | |
| p95 latency or error rate above the SLO | Load spike or a slow model | Check request count per customer in the usage log. Add an instance or set a minimum of 1. Re-run the load test. | |
| Monthly retrain run fails with "DATA CHECK FAILED" | The TTC changed or broke a delay file | Read the reasons in the run log. Fix the column mapping in `get_data.py`. The running service is not affected. | |
| Monthly retrain run fails with "QUALITY GATE FAILED" | New model is worse than the simple rule | Keep the current model. Inspect `artifacts_rejected/metrics.json`. | |
| `/monitor` coverage far outside 75 to 85% | Model drift (live delays differ from training) | [TEAM: retraining trigger and threshold] | |
| An API key is leaked | Key committed or shared | Remove it from `API_KEYS`, redeploy, issue a new key. Check git history. | |

## Rollback

Local / demo:
```bash
python switch_version.py v1.0      # prints the seconds taken and the version /health now reports
```
AWS: update the ECS service to the previous image tag in ECR, then check `/health` shows the old `version`.

Measured rollback time: 1.8 s on 2026-12-09 (local Docker Desktop, MacBook Air M3, v1.1 → v1.0 with switch_version.py). AWS rollback: not measured yet.
