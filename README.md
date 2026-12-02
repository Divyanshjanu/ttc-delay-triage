# TTC Delay Triage

Ranks open TTC bus delays by **expected minutes left x riders per minute** so Transit Control knows which one to fix first.

## Run it (5 minutes, no downloads needed)
```bash
pip install -r requirements.txt pytest httpx
python train.py --demo          # trains baseline + quantile model on fake data, prints the results table
pytest -q                       # tests (landmark rows, riders/min formula, ranking, API)
uvicorn app:app --reload        # API on http://localhost:8000/docs
```

## The easy page (for normal users)
Start the server, then open **http://127.0.0.1:8000** (not /docs):
```bash
python -m uvicorn app:app --reload
```
Type each open delay (route, what happened, minutes since it started) or click **Try an example**, then **Rank them**.
The page says in plain words which route gets the spare bus first, how much longer each delay will probably last,
how many riders are stuck per minute, and flags delays that are hard to predict. `/docs` is still there for techies.

## Use the real data
`data/boardings_2025.csv` is already included: real weekday boardings for 194 TTC bus routes, copied from the TTC's
"2025 weekday customer boardings and service information by route" PDF (October 2025; streetcar routes removed).
The other sources download with one script, run **on your own computer** (needs internet):
```bash
pip install requests pandas openpyxl
python get_data.py all      # delays 2014-now + hourly weather + TTC GTFS (trips/hour) + neighbourhood & NIA GeoJSON -> ./data
python train.py             # trains on data/delays.csv, uses data/boardings_2025.csv and data/trips.csv
```
Or one step at a time: `python get_data.py delays | weather | gtfs | areas`. If you skip `gtfs`, `train.py` falls back to a
rough hourly shape (and says so). Live alerts are read by the server itself (`live.py`), not downloaded.

## Files (and which slide they match)
| File | What it does | Slide |
|---|---|---|
| `features.py` | cleaning, cause groups, **landmark rows**, riders per minute | 3, 4 |
| `model.py` | baseline rule + P10/P50/P90 gradient boosting | 4 |
| `metrics.py` | pinball loss, coverage, precision@3, NIA share | 6 |
| `train.py` | train, evaluate on last 3 months, save artifacts | 4, 6 |
| `static/index.html`, `data/route_names.csv` | the easy page + route names | 10 |
| `triage.py`, `app.py` | the ranking + FastAPI `/triage`, `/predict`, `/health` | 5 |
| `get_data.py`, `data/boardings_2025.csv` | download the public sources / real boardings | 5 |
| `live.py` | live TTC bus alerts + Toronto temperature, used by `GET /live` | 10 |
| `lock_requirements.py`, `make_release.py`, `DEPLOY.md` | pin versions, build a clean release, deploy steps | 10 |
| `Dockerfile`, `.github/workflows/ci.yml` | container + tests on every push | 5 |

## Deploy and run it as a product
See **DEPLOY.md**: `lock_requirements.py` → `make_release.py` → one command for Google Cloud Run or Azure Container Apps.
The service has customer API keys (`API_KEYS`), a live mode that ranks every open TTC bus alert (`GET /live`),
`/model-info` with the test results, one usage log line per paid request, and a quality gate in `train.py` so a
worse model can't be shipped by accident.

## Honest limits
- Riders per minute is a **proxy** (TTC does not publish boardings by hour).
- `get_data.py` was written from the documented Toronto Open Data and Environment Canada download patterns but could not be run where it was built. If a step fails, check the `CHECK:` comments (weather station ID, GTFS dataset name).
- NIA flag needs delay locations geocoded to neighbourhoods (not done yet); `nia` is False until you add it.
- Demo data is fake: its numbers show the pipeline works, not how good the real model is. Run on real data for your results slide.
- Live mode reads the JSON feed behind the TTC alerts page; it isn't an official API (see DEPLOY.md).
