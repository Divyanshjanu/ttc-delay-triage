<div align="center">

<img src="docs/header.png" alt="TTC Delay Triage: which bus delay should get the spare bus first? AI ranks open TTC bus delays by rider-minutes at stake." width="100%">

An AI service that predicts how much longer each open delay will last, multiplies it by the riders stuck,
and ranks the delays by **rider-minutes at stake**, live from TTC alerts.

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.8-F7931E?logo=scikitlearn&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-ECS%20Express%20Mode-FF9900)
![Tests](https://img.shields.io/badge/tests-39%20passing-2EA44F)

**708,270 real delays** · **19% less error than a simple rule** · **live on AWS**

</div>

---

<p align="center">
  <img src="docs/live_page.png" alt="The TTC Delay Triage page on AWS ranking a live Route 29 detour as number 1" width="900">
  <br><sub>Our real page running on AWS (Dec 1, 2026). One click reads live TTC alerts and says, in plain English, where to send the spare bus.</sub>
</p>

## 💡 The idea in one line

```
impact  =  minutes the delay will probably still last  ×  riders stuck per minute
```

The biggest impact goes first. A short delay on a packed route can hurt as many people as a long delay on an empty one,
so multiplying puts them on the same scale.

| Live example (Dec 1, 2026, 7:17 PM) | |
|---|---|
| 🚧 Route 29 Dufferin, detour for construction | already 171 min |
| ⏱️ Likely still to go | **~43 min** (could be 6 to 151) |
| 👥 Riders stuck per minute | **~19** |
| 🎯 Impact | **835 rider-minutes → rank #1** |

## 📊 Results

Tested on **August to October 2026**, three months the model never saw during training.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/results_dark.png">
    <img src="docs/results_light.png" alt="Bar chart: average error in minutes for the simple rule vs our model, by how long the delay had been going" width="820">
  </picture>
</p>

| Delay already going for | Simple rule | **Our model** | |
|---|---|---|---|
| 0 min (brand new) | 9.6 min | **7.8 min** | ✅ 19% better |
| 5 min | 9.5 | **7.5** | ✅ 20% better |
| 10 min | 10.9 | **9.5** | ✅ 12% better |
| 20 min | 15.8 | **15.4** | ✅ 3% better |
| 30 min | 35.7 | 35.9 | 🤝 a tie (nobody can call very long delays) |

| Check | Result | Target |
|---|---|---|
| Real outcome inside our P10–P90 range | **79.5%** | 75–85% ✅ |
| Top-3 ranking accuracy | **0.901** (rule: 0.880) | beat the rule ✅ |
| Share of top-3 spots for Neighbourhood Improvement Areas | 42.6% by riders, 47.7% equity-weighted | gap under 20 points ✅ |
| Quality gate | **passed** | must pass to ship ✅ |

## ⚙️ How it works

```mermaid
flowchart LR
    subgraph Data["📦 Public data"]
        D1[TTC bus delays<br/>2014 to 2026]
        D2[Hourly weather]
        D3[Riders per route<br/>+ schedule]
    end
    subgraph Train["🧠 Training (laptop)"]
        T1[Clean + group causes] --> T2[Landmark rows<br/>0·5·10·20·30 min]
        T2 --> T3[Quantile boosting<br/>P10 · P50 · P90]
        T3 --> T4{Quality gate}
    end
    subgraph AWS["☁️ AWS"]
        A1[ECR image] --> A2[ECS Express Mode<br/>Fargate + HTTPS]
    end
    Data --> T1
    T4 -- passed --> A1
    L[⚡ Live TTC alerts<br/>+ Toronto weather] --> A2
    A2 --> U[👤 Web page + API<br/>with customer keys]
```

**The AI trick.** The data only stores each delay's total length. We cut every delay into snapshots at 0, 5, 10, 20 and
30 minutes, where the answer is "minutes still left". 708,270 delays become 1,809,651 training rows, and the model learns
how the remaining time changes as a delay gets older. Three gradient-boosting models give a low (P10), middle (P50) and
high (P90) guess, so riders always see a range, never one exact promise. A fourth, cautious guess (P75) can be used for ranking
with `RANK_BY=p75`; training reports which setting ranks the top 3 better.

## 🚀 Quick start

```bash
pip install -r requirements.txt pytest httpx
python -m pytest -q             # 39 tests: data, model, API, live mode, monitor, keys, speed
python train.py --demo          # trains on built-in fake data, no downloads needed
python -m uvicorn app:app --reload
```

Open **http://127.0.0.1:8000**, click **Try an example**, then **Rank them**. API docs are at `/docs`.

**With the real data** (needs internet, takes a while):

```bash
pip install requests openpyxl geopandas
python get_data.py all          # delays 2014–now, weather, schedule, neighbourhood maps
python train.py                 # must print "QUALITY GATE PASSED"
```

**Deploy** (full steps in [DEPLOY.md](DEPLOY.md)): `lock_requirements.py` → `make_release.py` → build the image →
ECS Express Mode on AWS (or Cloud Run / Azure Container Apps).

## 🔌 API

| Endpoint | What it does |
|---|---|
| `GET /live` | Ranks every open TTC bus alert right now |
| `POST /triage` | Ranks a list of delays you send |
| `POST /predict` | Remaining-time range for one delay |
| `GET /model-info` | When the model was trained and how it scored |
| `GET /monitor` | Predicted vs real on live delays that have finished (needs `LIVE_MONITOR=1`) |
| `GET /health` | Is the service up and the model loaded? |

Paid endpoints need an `X-API-Key` header. Every call writes one usage log line (customer, path, speed), ready for billing.

## 🛡️ Built like a real product

- 🔑 **Customer keys:** no key, no access.
- 🧾 **Usage logs:** one line per call, per customer.
- 🚦 **Quality gate:** a model that doesn't beat the rule is saved as "rejected" and can't be released.
- 📌 **Version lock:** the cloud runs the exact library versions the model was trained with.
- 📡 **Live monitor:** with `LIVE_MONITOR=1` the app checks TTC alerts every minute and records how long each delay
  really lasted next to the model's range (`/monitor`, a CSV, and one log line per finished delay).
- 🔁 **Monthly retrain:** a GitHub Actions job downloads fresh data on the 2nd of every month, retrains, and keeps the model
  only if it passes the quality gate.
- 📈 **MLflow:** `python train.py --mlflow` logs every run (settings, scores per landmark and per cause), then `mlflow ui`.
- ✅ **39 automated tests**, run by GitHub Actions on every push.
- 🔒 **Privacy:** no vehicle numbers and no rider data are stored.

## 🐛 Bugs we hit (and fixed)

| Bug | Fix |
|---|---|
| Every live delay looked 5 hours old | The TTC feed writes Toronto time but labels it UTC. We read it as Toronto time. |
| 112,771 delays silently missing | 2025 files renamed `Route → Line`, `Location → Station`, `Incident → Code`. Mapped, plus 46 new cause codes. |
| Canada region blocked | Our AWS organization's policy denied CloudShell there, so we deployed in Ohio (`us-east-2`). |
| "Module not found" after installing | Two Pythons on one laptop. Always use `python -m pip`. |

## 📁 Project map

| File | Job |
|---|---|
| `get_data.py`, `inspect_delays.py` | Download and check the public data |
| `features.py` | Cleaning, cause groups, landmark rows, riders per minute |
| `model.py`, `metrics.py`, `train.py` | Baseline, quantile model, metrics, quality gate |
| `triage.py`, `app.py`, `live.py`, `monitor.py` | Ranking, FastAPI service, live TTC mode, predicted-vs-real monitor |
| `static/index.html` | The plain-English web page |
| `lock_requirements.py`, `make_release.py`, `Dockerfile`, `DEPLOY.md` | Packaging and deployment |
| `test_*.py`, `.github/workflows/` | Tests, CI on every push, monthly retrain |

## ⚠️ Honest limits

- At 30+ minutes the model is no better than the simple rule.
- Riders per minute is an estimate: 2025 weekday ridership, spread across the day using the schedule.
- The neighbourhood fairness flag is per route, not per exact location.
- Live mode reads the feed behind the TTC alerts page, which is not an officially documented API.

- The live monitor treats "alert removed from the feed" as "delay over", which can be a little later than buses recovering.

**Next:** switch to the official GTFS-realtime feed, use live bus positions to time recovery exactly, and map each delay's
exact neighbourhood.

## AI-use log

| Date | Team member | AI tool | Files and use | Verification |
|---|---|---|---|---|
| 2026-12-08 | Aseem Syed | Claude; ChatGPT | Claude-assisted source files: `checks.py`, `train.py`, `test_checks.py`, `test_data.py`, `get_data.py`. ChatGPT reviewed and integrated the supplied files and ran tests. | Automated local run on the integrated repository: 58 passed. Aseem's own code walkthrough and real-data threshold validation remain to be completed. |

## 👥 Team

| | Role |
|---|---|
| **Divyansh Janu** | Deploy and monitoring |
| **Mirza Mustafa Ali Khan** | API and Docker |
| **Aseem Syed** | Data |
| **Aradhya Marya** | Model and fairness |

<sub>INFT 41000 Deploying AI Systems, Durham College, 2026. Data: City of Toronto Open Data, TTC, Environment Canada.
Independent student project, not affiliated with or endorsed by the TTC.</sub>

<p align="center"><img src="docs/footer.png" alt="Thanks for riding along" width="100%"></p>
