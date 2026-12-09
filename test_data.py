import io, zipfile
import pandas as pd
from features import build_rpm_table, default_trips
from get_data import join_weather, standardize, trips_per_hour


def test_shipped_boardings_look_right():
    b = pd.read_csv("data/boardings_2025.csv")
    assert b.route.is_unique and b.loc[b.route == 36, "weekday_boardings"].item() == 38302
    assert 0.9e6 < b.weekday_boardings.sum() < 1.3e6  # TTC reports ~1.16M average weekday bus boardings


def test_default_trips_gives_rpm_for_every_route():
    b = pd.read_csv("data/boardings_2025.csv")
    rpm = build_rpm_table(b, default_trips(b))
    assert set(rpm.route) == set(b.route.astype(str)) and (rpm.riders_per_min > 0).all()


def test_standardize_merges_old_and_new_column_names():
    old = pd.DataFrame({"Report Date": ["2019-01-01"], "Route": [36], " Min Delay": [None], "Delay": [12], "Gap": [20]})
    out = standardize(old)
    assert out.loc[0, "Min Delay"] == 12 and out.loc[0, "Date"] == "2019-01-01"


def test_join_weather_matches_the_hour():
    d = pd.DataFrame({"Date": ["2026-01-05"], "Time": ["08:40"]})
    w = pd.DataFrame({"datetime": ["2026-01-05 08:00", "2026-01-05 09:00"], "temp_c": [-4.0, -3.0], "precip_mm": [0.2, 0.0]})
    assert join_weather(d, w).loc[0, "temp_c"] == -4.0


def test_trips_per_hour_from_a_tiny_gtfs():
    files = {"routes.txt": "route_id,route_short_name\nR1,36\n",
             "trips.txt": "route_id,service_id,trip_id\nR1,WK,t1\nR1,WK,t2\nR1,SAT,t3\n",
             "calendar.txt": "service_id,monday,start_date,end_date\nWK,1,20200101,20991231\nSAT,0,20200101,20991231\n",
             "stop_times.txt": "trip_id,departure_time,stop_sequence\nt1,08:05:00,1\nt1,08:20:00,2\nt2,25:10:00,1\nt3,09:00:00,1\n"}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    out = trips_per_hour(buf).set_index("hour")["trips"]
    assert out.to_dict() == {8: 1, 1: 1}  # t1 starts at 8h, t2 at 25h -> hour 1, Saturday trip ignored


def test_attach_nia_and_route_filter():
    from features import attach_nia
    d = pd.DataFrame({"route": ["36", "7", "99"]})
    out = attach_nia(d, pd.DataFrame({"route": [36, 7], "nia_share": [0.5, 0.1]}))
    assert list(out.nia) == [True, False, False]


def test_nia_routes_with_a_tiny_map(tmp_path, monkeypatch):
    import json, pytest
    pytest.importorskip("geopandas")  # optional dependency: skipped (not failed) on a machine without it
    import get_data
    poly = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": {
        "type": "Polygon", "coordinates": [[[-79.5, 43.7], [-79.4, 43.7], [-79.4, 43.8], [-79.5, 43.8], [-79.5, 43.7]]]}}]}
    (tmp_path / "nia.geojson").write_text(json.dumps(poly))
    files = {"stops.txt": "stop_id,stop_lat,stop_lon\ns1,43.75,-79.45\ns2,43.9,-79.0\n",
             "routes.txt": "route_id,route_short_name\nR1,36\n",
             "trips.txt": "route_id,trip_id\nR1,t1\n",
             "stop_times.txt": "trip_id,stop_id\nt1,s1\nt1,s2\n"}
    with zipfile.ZipFile(tmp_path / "g.zip", "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    monkeypatch.setattr(get_data, "DATA", tmp_path)
    get_data.nia_routes(tmp_path / "g.zip", tmp_path / "nia.geojson")
    assert pd.read_csv(tmp_path / "route_nia.csv").nia_share.item() == 0.5


def test_new_2025_codes_are_translated_with_the_key():
    from features import clean_delays, normalize_code_key
    raw = pd.DataFrame({"Date": ["2025-01-01"] * 2, "Time": ["08:00"] * 2, "Route": [36, 7], "Incident": ["MFUS", "Mechanical"], "Min Delay": [10, 5]})
    key = normalize_code_key(pd.DataFrame({"CODE": ["mfus"], "DESCRIPTION": ["Unsanitary Vehicle"]}))
    out = clean_delays(raw, key)
    assert list(out.cause) == ["operations", "vehicle"]   # MFUS = unable to maintain schedule
    assert out.incident_text.iloc[0] == "Unsanitary Vehicle"  # the key only fills in the readable text


def test_read_any_handles_mislabeled_files(tmp_path):
    import pytest
    from get_data import read_any
    df = pd.DataFrame({"code": ["A"], "description": ["x"]})
    df.to_excel(tmp_path / "real.xlsx", index=False)
    df.to_csv(tmp_path / "fake.xlsx", index=False)          # a CSV wearing an .xlsx name (what broke for us)
    (tmp_path / "page.xlsx").write_text("<html>oops</html>")
    assert read_any(tmp_path / "real.xlsx")[0].shape == (1, 2)
    assert read_any(tmp_path / "fake.xlsx")[0].shape == (1, 2)
    with pytest.raises(ValueError):
        read_any(tmp_path / "page.xlsx")


def test_cause_of_old_text_new_codes_and_unknown_codes():
    from features import cause_of
    assert cause_of("UTILIZED OFF ROUTE") == "operations"
    assert cause_of("ROAD BLOCKED - NON-TTC COLLISION") == "road"
    assert cause_of("COLLISION - TTC") == "crash"
    assert cause_of("MFDV") == "road" and cause_of("TFOI") == "passenger" and cause_of("MFSH") == "operations"
    assert cause_of("EFCEL") == "vehicle" and cause_of("SFL") == "emergency"   # not in the key -> family letter
    assert cause_of("SECURITY") == "emergency" and cause_of("MECHANICAL") == "vehicle"
    assert cause_of(None) == "unknown"


def test_standardize_handles_the_2025_column_names():
    new = pd.DataFrame({"_id": [1], "Date": ["2025-01-01T00:00:00"], "Line": ["102 MARKHAM ROAD"], "Time": ["02:15"],
                        "Day": ["Wednesday"], "Station": ["WARDEN STATION"], "Code": ["MFESA"], "Min Delay": [20],
                        "Min Gap": [40], "Bound": ["N"], "Vehicle": [3442]})
    out = standardize(new)
    assert out.loc[0, "Route"] == "102 MARKHAM ROAD" and out.loc[0, "Location"] == "WARDEN STATION"
    assert out.loc[0, "Incident"] == "MFESA" and "_id" not in out.columns
    from features import clean_delays
    clean = clean_delays(out)
    assert clean.loc[0, "route"] == "102" and clean.loc[0, "cause"] == "operations" and str(clean.loc[0, "start"]) == "2025-01-01 02:15:00"

def test_weather_falls_back_to_open_meteo_when_environment_canada_sends_a_web_page(tmp_path, monkeypatch):
    import json
    import get_data

    class Resp:
        def __init__(self, body): self.content = body
        def raise_for_status(self): pass

    def fake_get(url, timeout=180):
        if "climate.weather.gc.ca" in url:
            return Resp(b"<!DOCTYPE html>\n<html><head><title>Historical Data</title></head></html>")
        year = url.split("start_date=")[1][:4]
        return Resp(json.dumps({"hourly": {"time": [f"{year}-01-01T00:00", f"{year}-01-01T01:00"],
                                           "temperature_2m": [-4.0, -4.5], "precipitation": [0.0, 0.2]}}).encode())

    monkeypatch.setattr(get_data, "DATA", tmp_path)
    monkeypatch.setattr(get_data.requests, "get", fake_get)
    w = get_data.get_weather()
    last_year = (get_data.date.today() - get_data.timedelta(days=7)).year
    assert len(w) == 2 * (last_year - get_data.FIRST_YEAR + 1)
    assert list(w.columns) == ["datetime", "temp_c", "precip_mm"]
    assert (tmp_path / "weather.csv").exists()
    assert not list((tmp_path / "raw" / "weather").glob("*.csv"))  # web pages are not kept in the cache
