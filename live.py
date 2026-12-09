"""Live mode: read the TTC's current service alerts and turn bus alerts into delays the model can rank.

Source: the JSON feed behind the TTC's live alerts page (alerts.ttc.ca). It already uses normal TTC route numbers
("29", "96"), so no GTFS ID translation is needed. It is not an officially documented API, so the URL is a setting
(TTC_ALERTS_URL) and every failure is caught: if the feed is down, /live says so instead of crashing.
Current temperature and precipitation come from Open-Meteo (free, no key). Both are cached so customers can't hammer
the sources.

Replay mode: save_feed.py stores one real feed snapshot (with the time it was taken) in data/replay_feed.json.
GET /live?replay=1 ranks that snapshot as if it were "now", so a demo still shows several delays when the live feed
is quiet or down."""
import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ALERTS_URL = os.getenv("TTC_ALERTS_URL", "https://alerts.ttc.ca/api/alerts/live-alerts")
WEATHER_URL = os.getenv("WEATHER_URL", "https://api.open-meteo.com/v1/forecast?latitude=43.65&longitude=-79.38"
                                       "&current=temperature_2m,precipitation")
REPLAY_FILE = Path(os.getenv("REPLAY_FILE", Path(__file__).parent / "data" / "replay_feed.json"))
ALERTS_TTL = int(os.getenv("LIVE_CACHE_SECONDS", "60"))
WEATHER_TTL = 15 * 60
MAX_ELAPSED_MIN = int(os.getenv("LIVE_MAX_ELAPSED_MIN", "240"))  # the model only learned delays up to 4 hours

# TTC alert cause -> a text our cause groups understand (see features.cause_of)
CAUSE_TEXT = {
    "TECHNICAL_PROBLEM": "Mechanical", "ACCIDENT": "Collision - TTC", "WEATHER": "Weather",
    "CONSTRUCTION": "Diversion", "MAINTENANCE": "Diversion", "DEMONSTRATION": "Diversion", "HOLIDAY": "Diversion",
    "POLICE_ACTIVITY": "Emergency Services", "MEDICAL_EMERGENCY": "Emergency Services", "STRIKE": "Operations - Operator",
}
SKIP_EFFECTS = {"ACCESSIBILITY_ISSUE", "STOP_MOVED", "NO_EFFECT"}  # not a service delay

_cache: dict = {}


def _get_json(url: str, timeout: float = 10.0):
    req = urllib.request.Request(url, headers={"User-Agent": "ttc-delay-triage/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _cached(key: str, ttl: int, fetch):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    value = fetch()
    _cache[key] = (time.time(), value)
    return value


def _current_weather() -> dict:
    return _cached("weather", WEATHER_TTL, lambda: _get_json(WEATHER_URL, 5)["current"])


def current_temp_c():
    """Toronto temperature right now, or None if the weather service can't be reached."""
    try:
        return float(_current_weather()["temperature_2m"])
    except Exception:
        return None


def current_precip_mm():
    """Toronto precipitation (mm) right now, or None. Training used hourly precipitation too, so live should send it."""
    try:
        return float(_current_weather()["precipitation"])
    except Exception:
        return None


def load_replay():
    """-> (feed, captured_at as UTC datetime). Raises FileNotFoundError if no snapshot was saved (run save_feed.py)."""
    snap = json.loads(REPLAY_FILE.read_text())
    captured = datetime.fromisoformat(snap["captured_at"])
    if captured.tzinfo is None:
        captured = captured.replace(tzinfo=timezone.utc)
    return snap["feed"], captured


def fetch_alerts():
    return _cached("alerts", ALERTS_TTL, lambda: _get_json(ALERTS_URL))


def cause_text(alert: dict) -> str:
    """Prefer the TTC's cause code; fall back to the alert's own words ('Detour ... due to a collision')."""
    return CAUSE_TEXT.get(str(alert.get("cause") or "").upper()) or alert.get("title") or alert.get("headerText") or "General Delay"


FEED_TZ = os.getenv("LIVE_FEED_TZ", "America/Toronto")


def _parse_time(s):
    """The TTC feed writes Toronto LOCAL time but puts a 'Z' (UTC) on the end, e.g. at 18:30 in Toronto it says
    lastUpdated "...T18:29:58Z". So we drop the Z and read it as Toronto time (DST handled by pandas/tzdata)."""
    try:
        t = pd.Timestamp(str(s).strip().rstrip("Zz"))
    except (ValueError, TypeError):
        return None
    if pd.isna(t) or t.year < 2000:
        return None
    if t.tzinfo is None:
        t = t.tz_localize(FEED_TZ, ambiguous=True, nonexistent="shift_forward")
    return t.to_pydatetime()


def alerts_to_delays(feed: dict, now_utc: datetime | None = None, temp_c=None, precip_mm=None):
    """TTC feed -> (delays ready for rank_delays, info for the page, counts of what we skipped and why)."""
    now_utc = now_utc or datetime.now(timezone.utc)
    delays, info = [], {}
    skipped = {"not_bus": 0, "not_current": 0, "no_route": 0, "not_a_delay": 0, "too_old": 0}
    for a in feed.get("routes", []) or []:
        if str(a.get("routeType", "")).lower() != "bus":
            skipped["not_bus"] += 1; continue
        if "Current" not in (a.get("activePeriodGroup") or ["Current"]):
            skipped["not_current"] += 1; continue
        route = str(a.get("route") or "").strip()
        if not route.isdigit():
            skipped["no_route"] += 1; continue
        if str(a.get("effect", "")).upper() in SKIP_EFFECTS:
            skipped["not_a_delay"] += 1; continue
        start = _parse_time((a.get("activePeriod") or {}).get("start")) or _parse_time(a.get("lastUpdated"))
        if start is None:
            skipped["no_route"] += 1; continue
        if (now_utc - start).total_seconds() / 60 > MAX_ELAPSED_MIN:
            skipped["too_old"] += 1; continue
        did = str(a.get("id") or f"{route}-{len(delays)}")
        delays.append({"delay_id": did, "route": route, "started_at": start, "cause": cause_text(a),
                       "temp_c": temp_c, "precip_mm": precip_mm})
        info[did] = {"title": a.get("title") or a.get("headerText") or "",
                     "ttc_cause": a.get("causeDescription") or a.get("cause") or "",
                     "effect": a.get("effectDesc") or a.get("effect") or "", "direction": a.get("direction") or ""}
    return delays, info, skipped