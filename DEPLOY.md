# Deploying TTC Delay Triage (and running it as a product)

What goes online: one small web service (the page, the API and the trained model) in a container.
It needs no database and no GPU, and it scales down to zero when nobody is using it.

## 1. Get the model ready (on the computer you trained on)

```bash
python train.py              # only if you want to retrain; it must say "QUALITY GATE PASSED"
python -m pytest -q          # every test must pass
python lock_requirements.py  # pins your exact package versions + Python version into the build
python make_release.py       # makes ./release with only what the server needs (a few MB)
```

`lock_requirements.py` matters. The model file only loads reliably with the same scikit-learn version that made it, so
run it with the same Python you trained with (`python`, not `py -3.13`, if you trained with `python`).

## 2. Try it locally first (optional, needs Docker Desktop)

Every image gets a **version tag**. Never deploy an untagged image: the tag is what you roll back to.

```bash
docker build --build-arg APP_VERSION=v1.1 -t ttc-triage:v1.1 release
python switch_version.py v1.1          # runs it on http://localhost:8080 and prints /health
```
Open http://localhost:8080, then click **Rank live TTC delays now** (or **replay a saved TTC snapshot**).
To require a key locally: set `API_KEYS=test:my-test-key` in your terminal before `switch_version.py`.

### Rollback (seconds)

```bash
python switch_version.py v1.0          # back to the previous image; prints the time it took and the version now running
```
`/health` shows `version` and `model_trained_at`, so you can prove which version is live before and after.
Record the measured rollback time in the runbook (docs/runbook.md).

### Demo backup: replay snapshot

The live feed can be quiet (one open bus alert) or down during a demo. At a busy time, run
`python save_feed.py` once. It saves the real feed to `data/replay_feed.json` (this file IS committed and shipped in
the image). `GET /live?replay=1`, or the "replay a saved TTC snapshot" link on the page, ranks it as of the moment it
was saved, and the page says clearly that it is a replay, not live.

## 3a. Deploy on Google Cloud Run (Toronto region)

One-time setup: install the Google Cloud CLI, then
```bash
gcloud auth login
gcloud projects create ttc-triage-<yourname>          # or pick an existing project
gcloud config set project ttc-triage-<yourname>
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
```
Deploy (and re-deploy after every new model, same command):
```bash
gcloud run deploy ttc-triage --source release --region northamerica-northeast2 \
  --allow-unauthenticated --memory 1Gi --max-instances 3 \
  --set-env-vars "^@^API_KEYS=acme:PUT-A-LONG-KEY-HERE,city:ANOTHER-KEY"
```
The `^@^` part is needed because the key list contains commas. At the end it prints your public URL.
Cloud Run needs a billing account, but a small service like this normally stays inside the free tier.

## 3b. Or deploy on Azure Container Apps (Azure for Students, no credit card)

```bash
az login
az extension add --name containerapp --upgrade
az group create --name ttc-rg --location canadacentral
az containerapp up --name ttc-triage --resource-group ttc-rg --location canadacentral \
  --source release --ingress external --target-port 8080 \
  --env-vars "API_KEYS=acme:PUT-A-LONG-KEY-HERE,city:ANOTHER-KEY"
```
It prints the URL at the end. Re-run the same command to ship a new model.

## 3c. AWS (ECS Express Mode, us-east-2: v1.5 ran Dec 9 to Dec 11, 2026)

This is our production deployment. It first ran and was checked on Dec 1, 2026 (`docs/ecs_running.png`), then was
deleted to avoid idle charges. Image v1.5 was deployed again on Dec 9, 2026 (`docs/cloud_v15.png`), used for the Dec 10
presentation, and deleted on Dec 11 (actual cost in `docs/cost_estimate.md`). The images stay in ECR. To deploy again:

Push the image to ECR **with its version tag** (for example `ttc-triage:v1.1`), not only `latest`, then update the
ECS service to that image. Rolling back on AWS = update the service to the previous tag (for example `v1.0`), which is
still in ECR. Check with `curl https://YOUR-URL/health` that `version` changed. Keep at least the last two tags in ECR.

## Optional settings (environment variables)

| Setting | What it does |
|---|---|
| `RANK_BY=p75` | Rank by the cautious guess instead of the middle one. `train.py` prints which ranks the top 3 better. |
| `LIVE_MONITOR=1` | Check TTC alerts every minute and record predicted vs real for every finished delay (`GET /monitor`). |
| `LIVE_POLL_SECONDS=60` | How often the live monitor checks. |
| `OUTCOMES_FILE=/tmp/outcomes.csv` | Where finished delays are saved. The cloud disk resets on restart; the log lines (`"event": "outcome"`) stay in the cloud logs. |
| `APP_VERSION` | Set by `docker build --build-arg APP_VERSION=...`; shown by `/health`. |
| `API_MAX_ELAPSED_MIN=1440` | `/triage` and `/predict` reject a delay that started longer ago than this (422 with the reason). |

With `LIVE_MONITOR=1` the service keeps working even when nobody visits it, which is the point, but it also means it
must stay switched on to collect results.

## 4. Check it's working

```bash
curl https://YOUR-URL/health                     # {"status":"ok","version":"v1.1","model_trained_at":"...","model_loaded":true,"needs_key":true}
curl https://YOUR-URL/model-info                 # versions_match must be true
curl -H "X-API-Key: PUT-A-LONG-KEY-HERE" https://YOUR-URL/live
```

## Running it for customers

- **Make a key per customer:** `python -c "import secrets; print(secrets.token_urlsafe(24))"`.
  The `API_KEYS` setting is a list of `customer-name:key`. To add or remove a customer, change it and redeploy (or
  edit the environment variable in the cloud console). Never put keys in GitHub.
- **Usage per customer (for billing):** every paid call writes one log line like
  `{"event": "request", "path": "/live", "status": 200, "ms": 77.6, "customer": "acme"}`. Filter the cloud logs on
  `"event": "request"` and count by `customer`.
- **What customers call:** `GET /live` (ranks every open TTC bus alert right now), `POST /triage` (rank their own list),
  `POST /predict` (one delay). Docs for developers are at `/docs`. People without code just use the page at `/`.
- **Cold starts:** with scale-to-zero, the first request after a quiet period takes a few seconds while the model loads.
  For a paying customer set one instance always on (`--min-instances 1` on Cloud Run, `--min-replicas 1` on Azure);
  that costs money every hour, so only do it once someone pays.
- **New model:** the monthly GitHub job (`.github/workflows/retrain.yml`) retrains on fresh data and uploads a release
  if the gate passes. Or retrain by hand: it must pass the quality gate, then `lock_requirements.py`, `make_release.py`, deploy again.
  `/model-info` shows customers when it was trained and how it scored on 3 months it never saw.

## Before you charge anyone money

- **Data licence:** the delay history, schedules and neighbourhood maps come from Toronto Open Data under the Open
  Government Licence – Toronto, which allows commercial use when you credit the City. Read the licence to be sure.
- **Live alerts feed:** `live.py` reads the JSON feed behind the TTC's live alerts page. It works, but it isn't an
  officially documented API and could change. Ask the TTC for permission, or switch `TTC_ALERTS_URL` to their official
  GTFS-realtime feed, before selling a live service.
- **Say you're not the TTC:** the page and any sales material should say the product is independent and not
  endorsed by the TTC, and that rankings are estimates to support a person's decision, not replace it.
- **Privacy:** the service stores nothing about riders or drivers. Keep it that way.
