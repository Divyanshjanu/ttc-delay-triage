<div align="center">

<img src="docs/header.png" alt="TTC Delay Triage: which bus delay should get the spare bus first? AI ranks open TTC bus delays by rider-minutes at stake." width="100%">

An AI service that predicts how much longer each open delay will last, multiplies it by the riders stuck,
and ranks the delays by **rider-minutes at stake**, live from TTC alerts.

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.8-F7931E?logo=scikitlearn&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-ECS%20Express%20Mode-FF9900)
![Tests](https://img.shields.io/badge/tests-59%20passing-2EA44F)

**708,270 real delays** · **18% less error than a simple rule** · **deployed on AWS (Dec 1, 2026)**

</div>

---

<p align="center">
  <img src="docs/live_page.png" alt="The TTC Delay Triage page on AWS ranking a live Route 29 detour as number 1" width="900">
  <br><sub>Our real page running on AWS (Dec 1, 2026). One click reads live TTC alerts and says, in plain English, where to send the spare bus.</sub>
</p>

## The idea in one line

```
impact  =  minutes the delay will probably still last  ×  riders stuck per minute
```

The biggest impact goes first. A short delay on a packed route can hurt as many people as a long delay on an empty one,
so multiplying puts them on the same scale.

| Live example (Dec 1, 2026, 7:17 PM) | |
|---|---|
| Route 29 Dufferin, detour for construction | already 171 min |
| Likely still to go | **~43 min** (could be 6 to 151) |
| Riders stuck per minute | **~19** |
| Impact | **835 rider-minutes → rank #1** |

## Results

Tested on **August to October 2026**, three months the model never saw during training.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/results_dark.png">
    <img src="docs/results_light.png" alt="Bar chart: average error in minutes for the simple rule vs our model, by how long the delay had been going" width="820">
  </picture>
</p>

| Delay already going for | Simple rule | **Our model** | |
|---|---|---|---|
| 0 min (brand new) | 9.6 min | **7.8 min** | 18% better |
| 5 min | 9.5 | **7.5** | 20% better |
| 10 min | 10.9 | **9.5** | 12% better |
| 20 min | 15.8 | **15.4** | 2% better |
| 30 min | 35.7 | 36.0 | a tie (nobody can call very long delays) |

| Check | Result | Target |
|---|---|---|
| Real outcome inside our P10–P90 range | **79.4%** | 75–85% |
| Top-3 ranking accuracy | **0.902** (rule: 0.880) | beat the rule |
| Share of top-3 spots for Neighbourhood Improvement Areas | 42.7% by riders, 47.7% equity-weighted | gap under 20 points |
| Quality gate | **passed** | must pass to ship |

## How it works

```mermaid
flowchart LR
    subgraph Data["Public data"]
        D1[TTC bus delays<br/>2014 to 2026]
        D2[Hourly weather]
        D3[Riders per route<br/>+ schedule]
    end
    subgraph Train["Training (laptop)"]
        T1[Clean + group causes] --> T2[Landmark rows<br/>0·5·10·20·30 min]
        T2 --> T3[Quantile boosting<br/>P10 · P50 · P90]
        T3 --> T4{Quality gate}
    end
    subgraph AWS["AWS"]
        A1[ECR image] --> A2[ECS Express Mode<br/>Fargate + HTTPS]
    end
    Data --> T1
    T4 -- passed --> A1
    L[Live TTC alerts<br/>+ Toronto weather] --> A2
    A2 --> U[Web page + API<br/>with customer keys]
```

**The AI trick.** The data only stores each delay's total length. We cut every delay into snapshots at 0, 5, 10, 20 and
30 minutes, where the answer is "minutes still left". 708,270 delays become 1,809,651 training rows, and the model learns
how the remaining time changes as a delay gets older. Three gradient-boosting models give a low (P10), middle (P50) and
high (P90) guess, so riders always see a range, never one exact promise. A fourth, cautious guess (P75) can be used for ranking
with `RANK_BY=p75`; training reports which setting ranks the top 3 better.

## Run it in a container (3 commands)

```bash
git clone https://github.com/AradhyaMarya047/ttc-delay-triage.git && cd ttc-delay-triage
docker build --build-arg APP_VERSION=v1.0 -t ttc-triage:v1.0 .
docker run -p 8080:8080 ttc-triage:v1.0
```

Open **http://localhost:8080**, click **Try an example**, then **Rank them**. API docs are at `/docs`.
A fresh clone has no trained model (it's too big for GitHub), so the build trains the small **demo** model on fake data.
With `artifacts/` from `python train.py` in the folder, the same build uses the real model.

## Run the tests

```bash
python -m pip install -r requirements-lock.txt pytest httpx geopandas
python -m pytest -q             # 59 tests: data check, model, API input checks, live + replay, monitor, keys, speed
```

Without Docker: `python train.py --demo` then `python -m uvicorn app:app --reload` (http://127.0.0.1:8000).

**With the real data** (needs internet, takes a while):

```bash
pip install requests openpyxl geopandas
python get_data.py all          # delays 2014–now, weather, schedule, neighbourhood maps
python train.py                 # must print "QUALITY GATE PASSED"
```

**Deploy** (full steps in [DEPLOY.md](DEPLOY.md)): `lock_requirements.py` → `make_release.py` → build the image →
ECS Express Mode on AWS (or Cloud Run / Azure Container Apps).

## API

| Endpoint | What it does |
|---|---|
| `GET /live` | Ranks every open TTC bus alert right now (`?replay=1` = the saved snapshot, for demos) |
| `POST /triage` | Ranks a list of delays you send |
| `POST /predict` | Remaining-time range for one delay |
| `GET /model-info` | When the model was trained and how it scored |
| `GET /monitor` | Predicted vs real on live delays that have finished (needs `LIVE_MONITOR=1`) |
| `GET /health` | Is the service up, which version is running, when was the model trained? |

Paid endpoints need an `X-API-Key` header. Every call writes one usage log line (customer, path, speed), ready for billing.

## Built like a real product

- **Customer keys:** no key, no access.
- **Usage logs:** one line per call, per customer.
- **Data check:** a delay file with too many broken rows (or a missing column) stops training with the reasons;
  the API answers impossible input (letters as a route, a start time in the future, 999 °C) with a 422 that says why.
- **Quality gate:** a model that doesn't beat the rule is saved as "rejected" and can't be released.
- **Versions and rollback:** every image has a tag, `/health` shows it, `switch_version.py v1.0` rolls back in seconds.
- **Replay snapshot:** `save_feed.py` keeps one real feed for demos when the live feed is quiet.
- **Version lock:** the cloud runs the exact library versions the model was trained with.
- **Live monitor:** with `LIVE_MONITOR=1` the app checks TTC alerts every minute and records how long each delay
  really lasted next to the model's range (`/monitor`, a CSV, and one log line per finished delay).
- **Monthly retrain:** a GitHub Actions job downloads fresh data on the 2nd of every month, retrains, and keeps the model
  only if it passes the quality gate.
- **MLflow:** `python train.py --mlflow` logs every run (settings, scores per landmark and per cause), then `mlflow ui`.
- **59 automated tests**, run by GitHub Actions on every push with the same locked versions as the image.
- **Load test:** `locustfile.py` + `loadtest_table.py` (results in [docs/load_test_results.md](docs/load_test_results.md)).
- **Privacy:** no vehicle numbers and no rider data are stored.

## Bugs we hit (and fixed)

| Bug | Fix |
|---|---|
| Every live delay looked 5 hours old | The TTC feed writes Toronto time but labels it UTC. We read it as Toronto time. |
| 112,771 delays silently missing | 2025 files renamed `Route → Line`, `Location → Station`, `Incident → Code`. Mapped, plus 46 new cause codes. |
| Canada region blocked | Our AWS organization's policy denied CloudShell there, so we deployed in Ohio (`us-east-2`). |
| "Module not found" after installing | Two Pythons on one laptop. Always use `python -m pip`. |
| CI went red from Dec 2 | A test's fake TTC feed was pinned to Dec 1, so 4 hours later every fake alert was "too old". Now built from the current time. |
| An 80%-broken file still trained a model | Cleaning silently dropped unreadable rows. Added `checks.py`, which stops training and lists the reasons. |

## Project map

| File | Job |
|---|---|
| `get_data.py`, `inspect_delays.py` | Download and check the public data |
| `checks.py` | Pipeline data check: stops training on a broken delay file |
| `features.py` | Cleaning, cause groups, landmark rows, riders per minute |
| `model.py`, `metrics.py`, `train.py` | Baseline, quantile model, metrics, quality gate |
| `triage.py`, `app.py`, `live.py`, `monitor.py` | Ranking, FastAPI service, live TTC mode, predicted-vs-real monitor |
| `static/index.html` | The plain-English web page |
| `lock_requirements.py`, `make_release.py`, `Dockerfile`, `DEPLOY.md` | Packaging and deployment |
| `switch_version.py`, `save_feed.py` | Deploy or roll back an image version; save a replay snapshot |
| `locustfile.py`, `loadtest_table.py` | Load test and its results table |
| `test_*.py`, `conftest.py`, `.github/workflows/` | Tests, CI on every push, monthly retrain |
| `docs/` | Report, [decision log](docs/decision_log.md), [runbook](docs/runbook.md), [model card](docs/model_card.md), [debt register](docs/debt_register.md), [as designed vs as built](docs/as_designed_vs_as_built.md), [load test](docs/load_test_results.md) |

## Honest limits

- At 30+ minutes the model is no better than the simple rule.
- Riders per minute is an estimate: 2025 weekday ridership, spread across the day using the schedule.
- The neighbourhood fairness flag is per route, not per exact location.
- Live mode reads the feed behind the TTC alerts page, which is not an officially documented API.

- The live monitor treats "alert removed from the feed" as "delay over", which can be a little later than buses recovering.

**Next:** switch to the official GTFS-realtime feed, use live bus positions to time recovery exactly, and map each delay's
exact neighbourhood.

## Decision log

Every design decision, dated and linked to its commit: [docs/decision_log.md](docs/decision_log.md).

## AI-use log

One log for the whole team. Generative AI was used for coding help, debugging, grammar, and brainstorming.
Final technical choices, maturity ratings, and cost figures are owned by the team. Disclosed exceptions: Claude drafted the wording of the 2026-12-09 decision reasons and the initial text for the team-assessment tables in `docs/` (`model_card.md`, `runbook.md`, `debt_register.md`, `as_designed_vs_as_built.md`, `load_test_results.md`, and the 5 historical rows in `decision_log.md`) from the team's inputs and verified repository files; the team reviewed, edited where needed, and approved every entry before committing.

| Period | AI tool | What we used it for | Files or parts | How we checked the result |
|---|---|---|---|---|
| Nov–Dec 2026 | Claude (Anthropic) | Writing and fixing code; cloud deployment troubleshooting; final debugging; formatting and grammar checks; drafting `docs/` entries and wording from team inputs and repo artifacts. | Code: `get_data.py`, `checks.py`, `features.py`, `model.py`, `metrics.py`, `train.py`, `triage.py`, `app.py`, `live.py`, `monitor.py`, `save_feed.py`, `switch_version.py`, `demo_requests.py`, `locustfile.py`, `loadtest_table.py`, `static/index.html`, all tests, `Dockerfile`, GitHub workflows. Writing: `README.md`, `DEPLOY.md`, `docs/*.md` drafts and consistency fixes, slides. | We ran every step ourselves: the full data download and training on the real data (quality gate passed, scores compared with the baseline), the automated tests (59 passing, also on GitHub Actions after every push), local Docker load and rollback tests, `demo_requests.py` with API-key enforcement, and a live deploy on AWS (checked `/health` and the live page, then deleted the service). Each member reviewed and approved the final files they committed. |

## Team

| | Role |
|---|---|
| **Divyansh Janu** | Deploy and monitoring |
| **Mirza Mustafa Ali Khan** | API and Docker |
| **Aseem Syed** | Data |
| **Aradhya Marya** | Model and fairness |

<sub>INFT 41000 Deploying AI Systems, Durham College, 2026. Data: City of Toronto Open Data, TTC, Open-Meteo.
Independent student project, not affiliated with or endorsed by the TTC.</sub>

<p align="center"><img src="docs/footer.png" alt="Thanks for riding along" width="100%"></p>
