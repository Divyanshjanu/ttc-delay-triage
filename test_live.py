from datetime import datetime, timedelta, timezone

import pandas as pd

import live

# The fake feed is built relative to the real clock, so it never "goes stale".
# (It used to be pinned to Dec 1, 2026; 4 hours later every fake alert counted as too old and the API tests saw 0 delays.)
NOW = datetime.now(timezone.utc).replace(second=0, microsecond=0)


def alert(i, route, rtype="Bus", cause="CONSTRUCTION", mins_ago=20, effect="DETOUR", group="Current"):
    local = pd.Timestamp(NOW - timedelta(minutes=mins_ago)).tz_convert("America/Toronto")
    start = local.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-4] + "Z"  # TTC style: Toronto time with a misleading Z
    return {"id": str(i), "route": route, "routeType": rtype, "cause": cause, "causeDescription": cause.title(),
            "effect": effect, "effectDesc": effect.title(), "activePeriodGroup": [group],
            "activePeriod": {"start": start, "end": "0001-01-01T00:00:00Z"}, "title": f"Alert {i}", "direction": "Both ways"}


FEED = {"routes": [
    alert(1, "29"), alert(2, "96", cause="POLICE_ACTIVITY", effect="NO_SERVICE"),
    alert(3, "504", rtype="Streetcar"), alert(4, "36", effect="ACCESSIBILITY_ISSUE"),
    alert(5, "7", mins_ago=2 * 24 * 60), alert(6, "SHUTTLE"), alert(7, "41", group="Upcoming"),
    alert(8, "35", cause="UNKNOWN_CAUSE"),
]}


def test_alerts_become_delays_and_junk_is_skipped():
    delays, info, skipped = live.alerts_to_delays(FEED, now_utc=NOW, temp_c=-3)
    assert [d["route"] for d in delays] == ["29", "96", "35"]
    assert skipped == {"not_bus": 1, "not_current": 1, "no_route": 1, "not_a_delay": 1, "too_old": 1}
    assert delays[0]["cause"] == "Diversion" and delays[1]["cause"] == "Emergency Services"
    assert delays[2]["cause"] == "Alert 8"  # unknown cause code -> the alert's own words
    assert delays[0]["temp_c"] == -3 and info["2"]["title"] == "Alert 2"


def test_cached_fetch_only_calls_once(monkeypatch):
    calls = []
    live._cache.clear()
    monkeypatch.setattr(live, "_get_json", lambda url, timeout=10: calls.append(url) or FEED)
    live.fetch_alerts(); live.fetch_alerts()
    assert len(calls) == 1
    live._cache.clear()


def test_weather_failure_returns_none(monkeypatch):
    live._cache.clear()
    def boom(*a, **k): raise OSError("offline")
    monkeypatch.setattr(live, "_get_json", boom)
    assert live.current_temp_c() is None


def test_ttc_z_times_are_toronto_local_time():
    # Real case: at 18:31 Toronto time (23:31 UTC) the feed listed an alert that started "18:17:58.37Z"
    now = datetime(2026, 12, 1, 23, 31, tzinfo=timezone.utc)
    start = live._parse_time("2026-12-01T18:17:58.37Z")
    minutes = (now - start).total_seconds() / 60
    assert 12 < minutes < 14  # ~13 minutes ago, NOT 5 hours ago
    assert live._parse_time("0001-01-01T00:00:00Z") is None and live._parse_time("garbage") is None

def test_precip_is_read_from_the_weather_answer(monkeypatch):
    live._cache.clear()
    monkeypatch.setattr(live, "_get_json", lambda url, timeout=10: {"current": {"temperature_2m": -2.0, "precipitation": 1.2}})
    assert live.current_temp_c() == -2.0 and live.current_precip_mm() == 1.2
    live._cache.clear()
