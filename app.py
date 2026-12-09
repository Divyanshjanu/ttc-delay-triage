"""TTC Delay Triage API.
Run locally:   python -m uvicorn app:app --reload        then open http://127.0.0.1:8000
Settings (environment variables):
  MODEL_DIR            folder with model.joblib, rpm.csv, metrics.json (default: artifacts)
  API_KEYS             customer keys, "name:key,name2:key2". Empty = open (fine for a demo, not for selling)
  CORS_ORIGINS         websites allowed to call the API from a browser, comma separated (default: none)
  TTC_ALERTS_URL, LIVE_CACHE_SECONDS, LIVE_MAX_ELAPSED_MIN   live mode settings (see live.py)
  RANK_BY              p50 (default) or p75 (cautious: risky delays rank higher)
  LIVE_MONITOR         1 = check TTC alerts in the background and record predicted vs real (see monitor.py)
  LIVE_POLL_SECONDS    how often the background check runs (default 60)
  OUTCOMES_FILE        CSV where finished delays are saved (default /tmp/outcomes.csv)
  APP_VERSION          image/model version shown by /health (set by the Docker build, e.g. v1.1)
  API_MAX_ELAPSED_MIN  reject delays that started longer ago than this (default 1440 = one day)"""
import asyncio
import hmac
import json
import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
import sklearn
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

import live
from monitor import OutcomeTracker
from model import RemainingTimeModel  # noqa: F401  (needed to load the saved model)
from triage import _naive_local, load_nia_routes, rank_delays

state = {}
HERE = Path(__file__).parent
PROTECTED = ("/triage", "/predict", "/live", "/monitor")
APP_VERSION = os.getenv("APP_VERSION", "dev")
FUTURE_GRACE_MIN = 5  # clocks differ a little; more than this in the future is a bad input
log = logging.getLogger("ttc")
logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)


def parse_keys(raw: str) -> dict:
    """'acme:abc123,city:xyz789' -> {'abc123': 'acme', 'xyz789': 'city'}; a bare key is named by its last 4 chars."""
    keys = {}
    for part in filter(None, (p.strip() for p in raw.split(","))):
        name, _, key = part.rpartition(":")
        keys[key] = name or f"key-…{key[-4:]}"
    return keys


def _read_json(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


@asynccontextmanager
async def lifespan(app):
    art = Path(os.getenv("MODEL_DIR", "artifacts"))
    state["model"] = RemainingTimeModel.load(art / "model.joblib")
    state["rpm"] = pd.read_csv(art / "rpm.csv", dtype={"route": str})
    state["metrics"] = _read_json(art / "metrics.json")
    state["versions"] = _read_json(art / "versions.json") or {}
    names = HERE / "data" / "route_names.csv"
    state["names"] = dict(pd.read_csv(names, dtype=str).values) if names.exists() else {}
    state["keys"] = parse_keys(os.getenv("API_KEYS", ""))
    state["nia"] = load_nia_routes(os.getenv("NIA_FILE", HERE / "data" / "route_nia.csv"))
    trained_with = state["versions"].get("sklearn")
    if trained_with and trained_with != sklearn.__version__:
        log.warning(json.dumps({"event": "version_mismatch", "trained_with_sklearn": trained_with, "running_sklearn": sklearn.__version__,
                                "fix": "run lock_requirements.py on the training machine and rebuild"}))
    if not state["keys"]:
        log.warning(json.dumps({"event": "open_mode", "msg": "API_KEYS is empty, so anyone can call the API"}))
    state["tracker"] = OutcomeTracker()
    task = asyncio.create_task(_monitor_loop()) if os.getenv("LIVE_MONITOR", "0") == "1" else None
    log.info(json.dumps({"event": "startup", "version": APP_VERSION, "routes": int(state["rpm"].route.nunique()), "customers": len(state["keys"]),
                         "rank_by": os.getenv("RANK_BY", "p50"), "live_monitor": task is not None}))
    yield
    if task:
        task.cancel()
    state.clear()


def _live_once():
    """Read the TTC feed once, rank the open bus delays, and update the predicted-vs-real tracker."""
    feed = live.fetch_alerts()
    temp, precip = live.current_temp_c(), live.current_precip_mm()
    delays, info, skipped = live.alerts_to_delays(feed, temp_c=temp, precip_mm=precip)
    ranked = rank_delays(delays, state["model"], state["rpm"], nia_routes=state.get("nia"))
    present = [a.get("id") for a in feed.get("routes", []) or [] if str(a.get("routeType", "")).lower() == "bus"]
    state["tracker"].update(ranked, present)
    return ranked, info, skipped, temp


def _replay_once():
    """Rank a saved feed snapshot as if it were 'now' (demo backup). Never touches the live monitor."""
    feed, captured = live.load_replay()
    delays, info, skipped = live.alerts_to_delays(feed, now_utc=captured)
    return rank_delays(delays, state["model"], state["rpm"], now=captured, nia_routes=state.get("nia")), info, skipped, captured


async def _monitor_loop():
    every = int(os.getenv("LIVE_POLL_SECONDS", "60"))
    while True:
        try:
            await asyncio.to_thread(_live_once)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # feed down for a minute: try again next time
            log.warning(json.dumps({"event": "monitor_poll_failed", "error": type(e).__name__}))
        await asyncio.sleep(every)


app = FastAPI(title="TTC Delay Triage", version="1.0", lifespan=lifespan,
              description="Ranks open TTC bus delays by rider-minutes at stake. Send your key in the X-API-Key header.")
origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["X-API-Key", "Content-Type"])


@app.middleware("http")
async def usage_log(request: Request, call_next):
    """One JSON line per paid request: who, what, how fast. Cloud logs can count these per customer for billing."""
    t0 = time.perf_counter()
    response = await call_next(request)
    if request.url.path.startswith(PROTECTED):
        key = request.headers.get("x-api-key", "")
        customer = state.get("keys", {}).get(key, "open" if not state.get("keys") else "rejected")
        log.info(json.dumps({"event": "request", "path": request.url.path, "status": response.status_code,
                             "ms": round((time.perf_counter() - t0) * 1000, 1), "customer": customer}))
    return response


def customer(x_api_key: Optional[str] = Header(default=None)) -> str:
    keys = state["keys"]
    if not keys:
        return "open"
    for key, name in keys.items():
        if x_api_key and hmac.compare_digest(x_api_key, key):
            return name
    raise HTTPException(401, "Missing or wrong API key. Send it in the X-API-Key header.")


class DelayIn(BaseModel):
    delay_id: str = Field(max_length=64, min_length=1)
    route: str = Field(max_length=5, pattern=r"^\d{1,5}$", description="TTC route number, digits only, e.g. 36")
    started_at: datetime
    cause: Optional[str] = Field(default=None, max_length=300)
    temp_c: Optional[float] = Field(default=None, ge=-60, le=50, description="Toronto temperature, °C")
    precip_mm: Optional[float] = Field(default=None, ge=0, le=200, description="Precipitation in the hour, mm")


class TriageIn(BaseModel):
    delays: list[DelayIn] = Field(max_length=500)
    now: Optional[datetime] = None

    @field_validator("delays")
    @classmethod
    def ids_are_unique(cls, delays):
        seen, dupes = set(), set()
        for d in delays:
            (dupes if d.delay_id in seen else seen).add(d.delay_id)
        if dupes:
            raise ValueError(f"delay_id must be unique; repeated: {', '.join(sorted(dupes))}")
        return delays


def check_times(delays: list[DelayIn], now: Optional[datetime]) -> None:
    """Pipeline check on the request: a delay can't start in the future or be impossibly old. Stops with 422 + why."""
    now_l = _naive_local(now) if now is not None else pd.Timestamp.now(tz="America/Toronto").tz_localize(None)
    max_old = int(os.getenv("API_MAX_ELAPSED_MIN", "1440"))
    problems = []
    for d in delays:
        mins = (now_l - _naive_local(d.started_at)).total_seconds() / 60
        if mins < -FUTURE_GRACE_MIN:
            problems.append(f"delay {d.delay_id}: started_at is {-mins:.0f} min in the future")
        elif mins > max_old:
            problems.append(f"delay {d.delay_id}: started {mins / 60:.0f} h ago, more than the {max_old / 60:.0f} h limit")
    if problems:
        log.warning(json.dumps({"event": "input_rejected", "problems": problems[:10]}))
        raise HTTPException(422, {"error": "input check failed", "problems": problems})


@app.get("/", include_in_schema=False)
def home():
    """The easy-to-read page for normal users."""
    return FileResponse(HERE / "static" / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@app.get("/health")
def health():
    return {"status": "ok", "version": APP_VERSION, "model_trained_at": state.get("versions", {}).get("trained_at"),
            "model_loaded": "model" in state, "needs_key": bool(state.get("keys"))}


@app.get("/routes")
def routes():
    """Every route we have rider numbers for, with its name."""
    rs = sorted(set(state["rpm"]["route"]), key=lambda r: (not r.isdigit(), int(r) if r.isdigit() else 0, r))
    return [{"route": r, "name": state["names"].get(r, "")} for r in rs]


@app.get("/model-info")
def model_info():
    """What model is running and how well it did on 3 months it never saw. Good for customers and for us."""
    v = state["versions"]
    return {"trained_at": v.get("trained_at"), "trained_with": v,
            "running": {"python": sys.version.split()[0], "sklearn": sklearn.__version__},
            "versions_match": (not v.get("sklearn")) or v.get("sklearn") == sklearn.__version__,
            "test_results": state["metrics"]}


@app.post("/triage")
def triage(req: TriageIn, who: str = Depends(customer)):
    """All open delays in -> ranked list out (rank 1 = fix first)."""
    check_times(req.delays, req.now)
    return {"ranked": rank_delays([d.model_dump() for d in req.delays], state["model"], state["rpm"], req.now,
                                  nia_routes=state.get("nia"))}


@app.post("/predict")
def predict(delay: DelayIn, now: Optional[datetime] = None, who: str = Depends(customer)):
    """One delay in -> its remaining-time range out."""
    check_times([delay], now)
    return rank_delays([delay.model_dump()], state["model"], state["rpm"], now, nia_routes=state.get("nia"))[0]


@app.get("/live")
def live_ranking(replay: bool = False, who: str = Depends(customer)):
    """Right-now ranking of every open TTC bus alert. No typing needed.
    replay=1 ranks the saved snapshot from save_feed.py instead (demo backup when the live feed is quiet or down)."""
    if replay:
        try:
            ranked, info, skipped, captured = _replay_once()
        except FileNotFoundError:
            raise HTTPException(404, "No replay snapshot saved. Run: python save_feed.py")
        fetched_at, temp = captured.isoformat(timespec="seconds"), None
    else:
        try:
            ranked, info, skipped, temp = _live_once()
        except Exception as e:
            raise HTTPException(503, f"Couldn't reach the TTC alerts feed right now ({type(e).__name__}). Try again in a minute.")
        fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for r in ranked:
        r.update(info.get(str(r["delay_id"]), {}))
    return {"fetched_at": fetched_at, "replay": replay, "temp_c": temp,
            "open_bus_delays": len(ranked), "skipped": skipped, "ranked": ranked}


@app.get("/monitor")
def monitor(who: str = Depends(customer)):
    """Predicted vs real on live TTC delays that have finished since the service started."""
    return state["tracker"].stats()
