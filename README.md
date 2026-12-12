<p align="center">
  <img src="docs/banner.svg" alt="TTC Delay Triage, v1.5. Ranks open bus delays by rider-minutes at stake. Learned from 708,270 TTC bus delays, 2014 to 2026. 18% less error than a simple rule on brand-new delays. Picks the true top 3 in 90.2% of cases (simple rule: 88.0%). 79.4% of real outcomes land inside the P10 to P90 range." width="100%">
</p>

<p align="center">
  A dispatch aid for TTC buses. It predicts how much longer each open delay will last, multiplies that by the riders
  waiting, and ranks the delays by <b>rider-minutes at stake</b>, live from TTC alerts.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white" alt="Python 3.14">
  <img src="https://img.shields.io/badge/scikit--learn-1.8-F7931E?logo=scikitlearn&logoColor=white" alt="scikit-learn 1.8">
  <img src="https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Docker-one%20image%20per%20version-2496ED?logo=docker&logoColor=white" alt="Docker">
  <img src="https://img.shields.io/badge/tests-62%20passing-2EA44F" alt="62 tests passing">
</p>

<p align="center">
  <a href="#how-the-ranking-works">How it works</a> |
  <a href="#new-in-v15">New in v1.5</a> |
  <a href="#results">Results</a> |
  <a href="#try-it">Try it</a> |
  <a href="#running-it-as-a-service">Running it as a service</a> |
  <a href="docs/decision_log.md">Decision log</a>
</p>

<br>

<p align="center">
  <img src="docs/page_v15.png" alt="The v1.5 page replaying three real bus delays saved from TTC alerts on Dec 9, 2026 at 9:04 PM: routes 63 and 25 get the two spare buses and are marked Dispatch, route 100 is third and tagged as an NIA route" width="760">
  <br><sub>v1.5 replaying three real TTC bus delays saved on Dec 9, 2026 at 9:04 PM, with two spare buses.</sub>
</p>

## How the ranking works

```
impact = minutes the delay will probably still last × riders waiting per minute
```

A short delay on a busy route can strand as many riders as a long one on a quiet route. Multiplying puts both on one
scale, and the biggest impact gets the spare bus first. Every delay also shows a P10 to P90 range, so no estimate is
presented as certain.

A real case from the live feed on Dec 1, 2026 at 7:17 PM:

| Route 29 Dufferin, detour for construction | |
|---|---|
| Already going | 171 min |
| Likely still to go | about 43 min (could be 6 to 151) |
| Riders waiting per minute | about 19 |
| Impact | **835 rider-minutes, ranked first** |

The delay history records only each delay's total length. We cut every delay into snapshots at 0, 5, 10, 20 and 30
minutes, each labelled with the minutes still left: 708,270 delays become 1,809,651 training rows. Four gradient-boosting
models learn the P10, P50, P75 and P90 of the time remaining.

```mermaid
flowchart LR
    subgraph Data["Public data"]
        D1[TTC bus delays<br/>2014 to 2026]
        D2[Hourly weather<br/>Open-Meteo]
        D3[Riders per route<br/>and schedule]
    end
    subgraph Train["Training"]
        T0{Data check} --> T1[Landmark rows<br/>0, 5, 10, 20, 30 min]
        T1 --> T2[Quantile boosting<br/>P10, P50, P75, P90]
        T2 --> T3{Quality gate}
    end
    subgraph Serve["Container, one image per version"]
        S1[FastAPI + web page]
    end
    Data --> T0
    T3 -- passed --> S1
    L[Live TTC alerts<br/>and current weather] --> S1
    S1 --> U[Dispatcher's page<br/>and API with customer keys]
```

## New in v1.5

- **Dispatch simulator.** Pick how many spare buses are free (1, 2, 3 or 5), plan for the typical, cautious or worst
  case (P50, P75, P90), and try a 0 to 25% equity boost for Neighbourhood Improvement Area routes. The top delays get a
  Dispatch tag. The boost is a labelled what-if: fairness was checked for P50 ranking, and the service never changes the
  weighting on its own.
- **Against the old way.** A banner compares the plan with sending buses to the oldest delays first, using the model's
  own estimates and saying so, next to the tested top-3 result (90.2% vs 88.0%).
- **Ops strip.** Running version, quality gate and live monitor at the top of the page, read from `/health`,
  `/model-info` and `/monitor`.
- **Copy dispatch ticket.** One click copies a plain-text dispatch message for the delay.

All of it runs in the browser on numbers the API already returned: no extra model calls, no new dependencies, and the
API response only gained an `nia` flag. Live mode ranks the open TTC bus delays right now; when the feed is quiet,
**Replay a saved TTC snapshot** ranks a saved one instead.

## Results

Tested on August to October 2026, three months the model never saw (34,678 test rows).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/results_dark.png">
    <img src="docs/results_light.png" alt="Bar chart: average error in minutes for the simple rule and our model, by how long the delay had already been going" width="820">
  </picture>
</p>

| Delay already going for | Simple rule | Our model | |
|---|---:|---:|---|
| 0 min (brand new) | 9.6 min | **7.8 min** | 18% better |
| 5 min | 9.5 | **7.5** | 20% better |
| 10 min | 10.9 | **9.5** | 12% better |
| 20 min | 15.8 | **15.4** | 2% better |
| 30 min | 35.7 | 36.0 | no better: very long delays are hard for anyone to call |

| Check | Result | Target |
|---|---|---|
| Real outcome inside the P10 to P90 range | 79.4% | 75 to 85% |
| Picks the true top 3 | 0.902 (simple rule: 0.880) | beat the rule |
| Top-3 share for Neighbourhood Improvement Area routes | 42.7% by riders, 47.7% equity-weighted | gap under 20 points |
| Quality gate | passed | must pass to ship |

Per-cause tables: [docs/model_card_results.md](docs/model_card_results.md).

## Try it

```bash
git clone https://github.com/AradhyaMarya047/ttc-delay-triage.git && cd ttc-delay-triage
docker build --build-arg APP_VERSION=v1.5 -t ttc-triage:v1.5 .
docker run -p 8080:8080 ttc-triage:v1.5
```

Open http://localhost:8080, click **Try an example**, then **Rank these delays**. API docs are at `/docs`.
The trained model is too big for GitHub, so a fresh clone builds with a small demo model trained on fake data; with the
`artifacts/` folder from `python train.py` in place, the same build uses the real model.

<details>
<summary><b>Tests, running without Docker, and training on the real data</b></summary>

```bash
python -m pip install -r requirements-lock.txt pytest httpx geopandas
python -m pytest -q        # 62 tests
```

Without Docker: `python train.py --demo`, then `python -m uvicorn app:app --reload` (http://127.0.0.1:8000).

With the real data (needs internet and takes a while):

```bash
pip install requests openpyxl geopandas
python get_data.py all     # delays 2014 to now, weather, schedule, neighbourhood maps
python train.py            # must print "QUALITY GATE PASSED"
```
</details>

<details>
<summary><b>API</b></summary>

| Endpoint | What it does |
|---|---|
| `GET /live` | Ranks every open TTC bus alert right now (`?replay=1` uses the saved snapshot) |
| `POST /triage` | Ranks a list of delays you send |
| `POST /predict` | Remaining-time range for one delay |
| `GET /model-info` | When the model was trained and how it scored |
| `GET /monitor` | Predicted vs real on live delays that have finished (needs `LIVE_MONITOR=1`) |
| `GET /health` | Whether the service is up, which version is running, when the model was trained |

With `API_KEYS` set, `/live`, `/triage`, `/predict` and `/monitor` need an `X-API-Key` header, and each call writes
one usage log line (customer, path, time taken).
</details>

## Running it as a service

| | What we do | Evidence |
|---|---|---|
| **Deploy** | One Docker image per version tag. v1.5 ran on AWS ECS Express Mode in `us-east-2` from Dec 9 to Dec 11, 2026, including the Dec 10 presentation, then was deleted to stop the charges (actual cost $2.25 before credits). Local Docker runs the same image. The first deploy (Dec 1) was also deleted afterwards. | [v1.5 on AWS](docs/cloud_v15.png), [Dec 1 ECS console](docs/ecs_running.png), [DEPLOY.md](DEPLOY.md) |
| **Roll back** | `python switch_version.py v1.4` starts the previous image and prints the time taken: 1.3 to 1.9 s. | [Runbook](docs/runbook.md) |
| **Before a model ships** | Training stops if more than 5% of delay rows are broken; the quality gate rejects a model that doesn't beat the simple rule or whose ranges are off. | `checks.py`, `train.py` |
| **On every request** | Impossible input (letters as a route, a start in the future, 999 °C) gets a 422 with the reason. | `demo_requests.py` |
| **Security** | Per-customer API keys compared with `hmac.compare_digest`, a non-root container user, no keys or `.env` files in git or the image. | `app.py`, `Dockerfile` |
| **Load** | One container keeps p95 under 300 ms up to 50 users, with no margin left at 50. | [Load test](docs/load_test_results.md) |
| **Monitor and retrain** | `LIVE_MONITOR=1` records how long live delays really lasted next to their range; a monthly GitHub Actions job retrains and keeps the model only if it passes the gate. | `monitor.py`, `.github/workflows/` |
| **Fairness** | Share of top-3 spots for Neighbourhood Improvement Area routes, checked against an equity-weighted ranking. | [Model card](docs/model_card.md) |
| **Privacy** | No vehicle numbers and no rider data are stored. | |

<details>
<summary><b>Problems we ran into</b></summary>

| Problem | Fix |
|---|---|
| Every live delay looked 5 hours old | The TTC feed writes Toronto time but labels it UTC. We read it as Toronto time. |
| 112,771 delays silently missing | The 2025 files renamed `Route` to `Line`, `Location` to `Station` and `Incident` to `Code`. We mapped them, plus 46 new cause codes. |
| Canada region blocked | Our AWS organization's policy denied CloudShell there, so we deployed in Ohio (`us-east-2`). |
| "Module not found" after installing | Two Pythons on one laptop. We always use `python -m pip`. |
| CI went red from Dec 2 | A test's fake TTC feed was pinned to Dec 1, so 4 hours later every fake alert was "too old". It is now built from the current time. |
| An 80%-broken file still trained a model | Cleaning silently dropped unreadable rows. `checks.py` now stops training and lists the reasons. |
| Weather download returned a web page | Environment Canada's bulk CSV link started returning its website in Dec 2026. Training weather now comes from the Open-Meteo archive. |
</details>

<details>
<summary><b>Repository</b></summary>

| File | Job |
|---|---|
| `get_data.py`, `inspect_delays.py` | Download and check the public data |
| `checks.py` | Data check that stops training on a broken delay file |
| `features.py` | Cleaning, cause groups, landmark rows, riders per minute |
| `model.py`, `metrics.py`, `train.py` | Simple rule, quantile model, metrics, quality gate |
| `triage.py`, `app.py`, `live.py`, `monitor.py` | Ranking, FastAPI service, live TTC mode, predicted-vs-real monitor |
| `static/index.html` | The web page, including the v1.5 dispatch simulator and ops strip |
| `data/route_nia.csv`, `data/replay_feed.json` | NIA share per route; the saved TTC snapshot for replay |
| `lock_requirements.py`, `make_release.py`, `Dockerfile`, `DEPLOY.md` | Packaging and deployment |
| `switch_version.py`, `save_feed.py` | Start or roll back an image version; save a replay snapshot |
| `demo_requests.py`, `model_card_numbers.py` | Show the input checks; print the model card numbers |
| `locustfile.py`, `loadtest_table.py` | Load test and its results table |
| `test_*.py`, `conftest.py`, `.github/workflows/` | Tests, CI on every push, monthly retrain |
</details>

## Limits

- After a delay has lasted 30 minutes, the model is no better than the simple rule.
- Riders per minute is an estimate: 2025 weekday boardings spread across the day by the schedule.
- The Neighbourhood Improvement Area flag is per route, not per delay location, and P75 ranking has no fairness check yet.
- Live mode reads the feed behind the TTC alerts page, which is not an officially documented API.
- The live monitor counts a delay as over when its alert leaves the feed, which can be later than buses recovering.
- One container reaches the 300 ms limit at 50 users; there is no autoscaling yet.

**Next:** the official GTFS-realtime feed, live bus positions to time recovery, each delay's exact neighbourhood, and an
autoscaled cloud deployment.

## Documents

- [Decision log](docs/decision_log.md): every decision, dated and linked to its commit
- [Runbook](docs/runbook.md), [model card](docs/model_card.md), [debt register](docs/debt_register.md)
- [As designed vs as built](docs/as_designed_vs_as_built.md), [load test](docs/load_test_results.md)

## AI-use log

One log for the whole team. Generative AI was used for coding help, debugging, grammar and brainstorming.
Analysis, maturity ratings and cost figures are the team's own. Disclosed exception: Claude drafted the wording of the reasons for the six decisions dated 2026-12-09 in docs/decision_log.md, written from the team's own answers; the team reviewed and accepted them.

| Period | AI tool | What we used it for | Files or parts | How we checked the result |
|---|---|---|---|---|
| Nov–Dec 2026 | Claude (Anthropic); ChatGPT (OpenAI) | Writing and fixing code; Help with Cloud Deployment; Final debugging; Grammar Check. | Code: `get_data.py`, `checks.py`, `features.py`, `model.py`, `metrics.py`, `train.py`, `triage.py`, `app.py`, `live.py`, `monitor.py`, `save_feed.py`, `switch_version.py`, `demo_requests.py`, `locustfile.py`, `loadtest_table.py`, `static/index.html`, all tests, `Dockerfile`, GitHub workflows. Writing: `README.md`, `DEPLOY.md`, `docs/` templates, slides | We ran every step ourselves: the full data download and training on the real data (quality gate passed, scores compared with the baseline), the automated tests (62 passing, also on GitHub Actions after every push), and the first AWS deploy on Dec 1 (checked `/health` and the live page, then deleted the service). Each member read the final files they committed. |
| Dec 9, 2026 | Claude (Anthropic) | Building the v1.5 features we specified; README rewrite and banner | `static/index.html` (dispatch simulator, ops strip, copy dispatch ticket, layout polish); NIA flag wiring in `triage.py` and `app.py` from `data/route_nia.csv`; 3 new tests in `test_triage.py`; `make_release.py`; `README.md` and `docs/banner.svg`; drafts of `docs/` files that the team then edited | We chose the features and their limits (no new dependencies, no extra model calls), ran the 62 tests locally and on GitHub Actions, checked the page by hand in the browser on local Docker and on the v1.5 AWS deploy (`/health`, `/model-info`, `/live`), and each member reviewed and approved the files they committed. |

## Team

| | Role |
|---|---|
| **Divyansh Janu** | Deploy and monitoring |
| **Mirza Mustafa Ali Khan** | API and Docker |
| **Aseem Syed** | Data |
| **Aradhya Marya** | Model and fairness |

<sub>INFT 41000 Deploying AI Systems, Durham College, 2026. Data: City of Toronto Open Data, TTC, Open-Meteo.
Independent student project, not affiliated with or endorsed by the TTC.</sub>
