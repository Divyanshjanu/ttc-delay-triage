import pandas as pd
import pytest

from features import build_rpm_table, cause_group, make_landmark_rows
from metrics import precision_at_3


def test_landmark_rows_match_the_slide():
    df = pd.DataFrame({"minutes": [35]})
    rows = make_landmark_rows(df)
    assert list(rows.elapsed) == [0, 5, 10, 20, 30]
    assert list(rows.remaining) == [35, 30, 25, 15, 5]


def test_short_delay_only_gets_landmarks_it_reached():
    assert list(make_landmark_rows(pd.DataFrame({"minutes": [7]})).elapsed) == [0, 5]


def test_cause_groups():
    assert cause_group("Collision - TTC") == "crash"
    assert cause_group("Mechanical") == "vehicle"
    assert cause_group(None) == "unknown"
    assert cause_group("something new") == "other"


def test_riders_per_minute_formula():
    boardings = pd.DataFrame({"route": ["36"], "weekday_boardings": [6000]})
    trips = pd.DataFrame({"route": ["36", "36"], "hour": [8, 9], "trips": [3, 1]})
    rpm = build_rpm_table(boardings, trips).set_index("hour")["riders_per_min"]
    assert rpm[8] == pytest.approx(6000 * 3 / 4 / 60)


def test_precision_at_3_perfect_and_wrong():
    d = pd.DataFrame({"start": pd.to_datetime(["2026-01-01 08:00"] * 4), "pred": [4, 3, 2, 1], "act": [4, 3, 2, 1]})
    assert precision_at_3(d, "pred", "act") == 1.0
    d["pred"] = [1, 2, 3, 4]  # reversed: top-3 share two of three
    assert precision_at_3(d, "pred", "act") == pytest.approx(2 / 3)


def _delay(i, route, minutes_ago):
    started = (pd.Timestamp("2026-01-15 08:30") - pd.Timedelta(minutes=minutes_ago)).isoformat()
    return {"delay_id": str(i), "route": route, "started_at": started, "cause": "Mechanical"}


def test_health(client):
    assert client.get("/health").json()["model_loaded"] is True


def test_triage_is_sorted_and_ranges_make_sense(client):
    body = {"now": "2026-01-15T08:30:00", "delays": [_delay(1, "36", 5), _delay(2, "7", 20), _delay(3, "999", 1)]}
    ranked = client.post("/triage", json=body).json()["ranked"]
    assert [r["rank"] for r in ranked] == [1, 2, 3]
    impacts = [r["impact"] for r in ranked]
    assert impacts == sorted(impacts, reverse=True)
    assert all(r["p10"] <= r["p50"] <= r["p90"] for r in ranked)


def test_predict_one_delay(client):
    r = client.post("/predict?now=2026-01-15T08:30:00", json=_delay(1, "36", 10)).json()
    assert r["p50"] >= 0 and r["elapsed"] == 10


def test_home_page_and_routes(client):
    page = client.get("/")
    assert page.status_code == 200 and "TTC Delay Triage" in page.text
    routes = client.get("/routes").json()
    assert routes and {"route", "name"} <= set(routes[0])


def test_unknown_route_is_flagged(client):
    body = {"now": "2026-01-15T08:30:00", "delays": [_delay(1, "36", 5), _delay(2, "99999", 5)]}
    flags = {r["route"]: r["riders_known"] for r in client.post("/triage", json=body).json()["ranked"]}
    assert flags == {"36": True, "99999": False}


def test_parse_keys():
    from app import parse_keys
    assert parse_keys("acme:abc123, city:xyz789") == {"abc123": "acme", "xyz789": "city"}
    assert parse_keys("") == {}
    assert list(parse_keys("solo1234").values()) == ["key-…1234"]


def test_api_keys_are_enforced(client):
    import app as appmod
    old = appmod.state["keys"]
    appmod.state["keys"] = {"secret-key": "acme"}
    try:
        body = {"now": "2026-01-15T08:30:00", "delays": [_delay(1, "36", 5)]}
        assert client.post("/triage", json=body).status_code == 401
        assert client.post("/triage", json=body, headers={"X-API-Key": "wrong"}).status_code == 401
        assert client.post("/triage", json=body, headers={"X-API-Key": "secret-key"}).status_code == 200
        assert client.get("/health").json()["needs_key"] is True
        assert client.get("/").status_code == 200  # the page itself stays open
    finally:
        appmod.state["keys"] = old


def test_model_info_reports_test_results(client):
    info = client.get("/model-info").json()
    assert "elapsed_0" in info["test_results"]["per_landmark"]
    assert info["versions_match"] is True and info["trained_with"]["sklearn"]


def test_live_endpoint_with_a_fake_feed(client, monkeypatch):
    import live
    from test_live import FEED
    monkeypatch.setattr(live, "fetch_alerts", lambda: FEED)
    monkeypatch.setattr(live, "current_temp_c", lambda: -3.0)
    monkeypatch.setattr(live, "current_precip_mm", lambda: 0.4)
    data = client.get("/live").json()
    assert data["temp_c"] == -3.0 and data["open_bus_delays"] == len(data["ranked"])
    assert data["open_bus_delays"] == 3  # 29, 96 and 35 from the fake feed; must not silently drop to 0
    assert all("title" in r for r in data["ranked"])


def test_live_endpoint_when_ttc_is_down(client, monkeypatch):
    import live
    def down(): raise OSError("no network")
    monkeypatch.setattr(live, "fetch_alerts", down)
    r = client.get("/live")
    assert r.status_code == 503 and "TTC alerts feed" in r.json()["detail"]


def test_40_open_delays_are_ranked_fast(client):
    import time
    body = {"now": "2026-01-15T08:30:00", "delays": [_delay(i, "36" if i % 2 else "7", i) for i in range(40)]}
    client.post("/triage", json=body)  # warm-up
    t0 = time.perf_counter()
    assert client.post("/triage", json=body).status_code == 200
    ms = (time.perf_counter() - t0) * 1000
    print(f"40 delays ranked in {ms:.0f} ms")
    assert ms < 1500


def test_too_many_delays_rejected(client):
    body = {"delays": [_delay(i, "36", 1) for i in range(501)]}
    assert client.post("/triage", json=body).status_code == 422


def test_quality_gate():
    from train import quality_gate
    good = {"elapsed_0": {"mae_p50": 7.0, "baseline_mae": 8.7}, "elapsed_30": {"mae_p50": 36.4, "baseline_mae": 36.6}}
    assert quality_gate(good, {"coverage_p10_p90": 0.775}) == []
    bad = {"elapsed_0": {"mae_p50": 9.5, "baseline_mae": 8.7}}
    assert len(quality_gate(bad, {"coverage_p10_p90": 0.6})) == 3


def test_model_gives_a_p75_guess(client):
    r = client.post("/predict?now=2026-01-15T08:30:00", json=_delay(1, "36", 10)).json()
    assert r["p10"] <= r["p50"] <= r["p75"] <= r["p90"]


def test_rank_by_p75(client, monkeypatch):
    body = {"now": "2026-01-15T08:30:00", "delays": [_delay(1, "36", 5)]}
    monkeypatch.setenv("RANK_BY", "p75")
    r = client.post("/triage", json=body).json()["ranked"][0]
    assert abs(r["impact"] - r["p75"] * r["riders_per_min"]) <= 0.01 * r["impact"] + 0.05
    monkeypatch.setenv("RANK_BY", "p50")
    r = client.post("/triage", json=body).json()["ranked"][0]
    assert abs(r["impact"] - r["p50"] * r["riders_per_min"]) <= 0.01 * r["impact"] + 0.05


def test_monitor_endpoint(client, monkeypatch):
    import live
    from test_live import FEED
    monkeypatch.setattr(live, "fetch_alerts", lambda: FEED)
    monkeypatch.setattr(live, "current_temp_c", lambda: None)
    monkeypatch.setattr(live, "current_precip_mm", lambda: None)
    client.get("/live")
    s = client.get("/monitor").json()
    assert s["polls"] >= 1 and s["open_delays_tracked"] >= 1


def test_replay_snapshot_ranks_as_if_it_were_then(client, monkeypatch, tmp_path):
    import json
    import live
    from test_live import FEED, NOW as CAPTURED
    snap = tmp_path / "replay_feed.json"
    snap.write_text(json.dumps({"captured_at": CAPTURED.isoformat(), "feed": FEED}))
    monkeypatch.setattr(live, "REPLAY_FILE", snap)
    data = client.get("/live?replay=1").json()
    assert data["replay"] is True and data["open_bus_delays"] == 3
    s = client.get("/monitor").json()
    assert all(r["delay_id"] not in {"1", "2", "8"} for r in s["recent"])  # replay never feeds the live monitor


def test_replay_without_a_snapshot_says_what_to_do(client, monkeypatch, tmp_path):
    import live
    monkeypatch.setattr(live, "REPLAY_FILE", tmp_path / "nothing.json")
    r = client.get("/live?replay=1")
    assert r.status_code == 404 and "save_feed.py" in r.json()["detail"]


def test_health_shows_version_and_model_date(client):
    h = client.get("/health").json()
    assert h["version"] and h["model_trained_at"]


def test_live_sends_precipitation_to_the_model(client, monkeypatch):
    import live
    from test_live import FEED
    seen = {}
    real = live.alerts_to_delays
    def spy(feed, **kw):
        seen.update(kw); return real(feed, **kw)
    monkeypatch.setattr(live, "fetch_alerts", lambda: FEED)
    monkeypatch.setattr(live, "current_temp_c", lambda: 1.0)
    monkeypatch.setattr(live, "current_precip_mm", lambda: 2.5)
    monkeypatch.setattr(live, "alerts_to_delays", spy)
    client.get("/live")
    assert seen["precip_mm"] == 2.5


def test_load_nia_routes_reads_the_share_and_survives_a_missing_file(tmp_path):
    from triage import load_nia_routes
    f = tmp_path / "route_nia.csv"
    f.write_text("route,nia_share\n36,0.5\n7,0.1\n29,0.3\n")
    assert load_nia_routes(f) == {"36", "29"}  # 30% or more of the stops
    assert load_nia_routes(tmp_path / "missing.csv") == frozenset()


def test_nia_flag_is_shown_but_never_changes_the_ranking(client, monkeypatch):
    import app
    body = {"now": "2026-01-15T08:30:00", "delays": [_delay(1, "36", 10), _delay(2, "7", 40), _delay(3, "29", 5)]}
    monkeypatch.setitem(app.state, "nia", frozenset())
    before = client.post("/triage", json=body).json()["ranked"]
    monkeypatch.setitem(app.state, "nia", frozenset({"7"}))
    after = client.post("/triage", json=body).json()["ranked"]
    assert [r["delay_id"] for r in after] == [r["delay_id"] for r in before]
    assert {r["route"]: r["nia"] for r in after} == {"36": False, "7": True, "29": False}
    assert all({"p10", "p50", "p75", "p90", "riders_per_min", "impact", "elapsed"} <= set(r) for r in after)


def test_page_has_the_dispatch_simulator_and_ops_strip(client):
    page = client.get("/").text
    for part in ('id="kpick"', 'id="qpick"', 'id="boost"', 'id="ops"', "Copy dispatch ticket"):
        assert part in page
