"""Download the public data sources from the project proposal.  Run this on YOUR computer (needs internet).
    pip install requests pandas openpyxl
    python get_data.py all          # or one step at a time, IN THIS ORDER: delays, weather, join, gtfs, areas, nia
Everything lands in ./data. Then:  python train.py   (uses data/delays.csv, data/boardings_2025.csv, data/trips.csv)

Uses the Toronto Open Data (CKAN) API and the Environment Canada bulk-download URLs (weather falls back to the
Open-Meteo historical archive when Environment Canada returns a web page instead of CSV). Those sites change dataset IDs and
file names from time to time: if a step fails, the error says which URL or ID to check (see the 'CHECK' comments)."""
import json, sys, zipfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

DATA = Path("data")
CKAN = "https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action"
WEATHER_STATION = 51459  # CHECK: Environment Canada station id for TORONTO INTL A (hourly). Confirm on climate.weather.gc.ca.
FIRST_YEAR = 2014
# Toronto Pearson (same place as the Environment Canada station). Free, no key: https://open-meteo.com/en/docs/historical-weather-api
OPEN_METEO_ARCHIVE = ("https://archive-api.open-meteo.com/v1/archive?latitude=43.6777&longitude=-79.6248"
                      "&hourly=temperature_2m,precipitation&timezone=America%2FToronto")


def download(url, dest):
    dest = Path(dest); dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        r = requests.get(url, timeout=180); r.raise_for_status(); dest.write_bytes(r.content)
    return dest


def read_any(path):
    """Read a downloaded table whatever it really is (labels on open data files are sometimes wrong).
    Returns a list of DataFrames (one per Excel sheet, or one for a CSV)."""
    raw = Path(path).read_bytes()
    if raw[:2] == b"PK":  # modern Excel (.xlsx)
        return list(pd.read_excel(path, sheet_name=None, engine="openpyxl").values())
    if raw[:4] == b"\xd0\xcf\x11\xe0":  # old Excel (.xls)
        try:
            return list(pd.read_excel(path, sheet_name=None, engine="xlrd").values())
        except ImportError:
            raise SystemExit("This is an old .xls file. Fix: python -m pip install xlrd")
    if raw.lstrip()[:1] == b"<":
        raise ValueError(f"{path} is a web page, not data (first bytes: {raw[:100]!r}). Delete it and run again.")
    for enc in ("utf-8-sig", "cp1252"):  # plain text / CSV
        try:
            return [pd.read_csv(path, encoding=enc)]
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Could not read {path} (first bytes: {raw[:60]!r})")


def get_package(pkg_id):
    r = requests.get(f"{CKAN}/package_show", params={"id": pkg_id}, timeout=60); r.raise_for_status()
    return r.json()["result"]


# ---------- 1. TTC bus delays (2014 -> now, one file per year) ----------
COLS = {"report date": "Date", "date": "Date", "time": "Time", "route": "Route", "incident": "Incident", "code": "Incident",
        "min delay": "Min Delay", "delay": "Min Delay", "min gap": "Min Gap", "gap": "Min Gap",
        "direction": "Direction", "location": "Location", "vehicle": "Vehicle", "day": "Day",
        # 2025+ files (and one 2021 file) renamed these: Line = route ("102 MARKHAM ROAD"), Station = location, Bound = direction
        "line": "Route", "station": "Location", "bound": "Direction"}


def standardize(df):
    """Old and new files name columns differently (' Min Delay', 'Delay', 'Report Date'...). Make them one table."""
    df = df.rename(columns=lambda c: COLS.get(str(c).strip().lower(), str(c).strip()))
    df = df.loc[:, [c for c in df.columns if c in set(COLS.values())]]
    return df.T.groupby(level=0).first().T  # same-named columns -> take the first non-empty value


def get_delays():
    pkg = get_package("ttc-bus-delay-data")
    res = [r for r in pkg["resources"] if r["format"].upper() in ("CSV", "XLSX", "XLS")
           and "readme" not in r["name"].lower() and "code" not in r["name"].lower()]
    stems = {Path(r["name"]).stem for r in res if r["format"].upper() == "CSV"}
    frames = []
    for r in res:
        if r["format"].upper() != "CSV" and Path(r["name"]).stem in stems:
            continue  # same year published as CSV and Excel -> use the CSV
        path = download(r["url"], DATA / "raw" / "delays" / f"{r['id']}.{r['format'].lower()}")
        try:
            parts = read_any(path)
        except ImportError as e:  # missing openpyxl: STOP, otherwise we would silently train on only the newest year
            raise SystemExit(f"Cannot read the Excel files: {e}\nFix: python -m pip install openpyxl   (use 'python -m pip' so it installs for the SAME python that runs this script)\n"
                             "Check: python -c \"import sys, openpyxl; print(sys.executable)\"")
        except Exception as e:  # skip one broken file but tell the user
            print("  skipped", r["name"], "->", e); continue
        frames += [standardize(p) for p in parts]
        print("  loaded", r["name"])
    out = pd.concat(frames, ignore_index=True)
    out["Min Delay"] = pd.to_numeric(out["Min Delay"], errors="coerce")
    out.to_csv(DATA / "delays_raw.csv", index=False)
    years = pd.to_datetime(out["Date"], errors="coerce").dt.year.value_counts().sort_index()
    print(f"delays: {len(out):,} rows -> data/delays_raw.csv")
    print("rows per year:", ", ".join(f"{int(y)}: {n:,}" for y, n in years.items()))
    if years.index.nunique() < 5:
        print("WARNING: fewer than 5 years of delays loaded. Check the 'skipped' lines above before training.")
    return out


def get_code_key():
    """The TTC publishes a code -> text key next to the delay files. 2025+ delays only have codes, so we need it."""
    from features import normalize_code_key
    pkg = get_package("ttc-bus-delay-data")
    res = [r for r in pkg["resources"] if "code" in r["name"].lower() and r["format"].upper() in ("CSV", "XLSX", "XLS")]
    if not res:
        print("no code-key file found. Resources in this dataset:", [r["name"] for r in pkg["resources"]]); return
    frames = []
    for r in res:
        path = download(r["url"], DATA / "raw" / "codes" / f"{r['id']}.{r['format'].lower()}")
        try:
            frames += [normalize_code_key(p) for p in read_any(path) if len(p.columns) >= 2]
            print("  loaded key:", r["name"])
        except Exception as e:
            print("  skipped", r["name"], "->", e)
    if not frames:
        print("Could not read any code-key file. Check the 'skipped' lines above: usually the file format changed "
              "(see read_any) or the download is a web page instead of data."); return
    key = pd.concat(frames).drop_duplicates("code")
    key.to_csv(DATA / "code_key.csv", index=False)
    print(f"code key: {len(key)} codes -> data/code_key.csv\n", key.head(12).to_string(index=False))


# ---------- 2. Hourly weather (Environment Canada) ----------
def get_weather_environment_canada():
    """Hourly weather from the Environment Canada bulk CSV download. Stops early if the first months come back as a
    web page (in Dec 2026 the bulk URL returned the site's HTML page instead of CSV)."""
    frames, fails, today = [], 0, date.today()
    for y in range(FIRST_YEAR, today.year + 1):
        for m in range(1, 13):
            if date(y, m, 1) > today:
                break
            if fails >= 3 and not frames:
                print("  Environment Canada: first 3 months were not CSV, stopping this source")
                return frames
            url = (f"https://climate.weather.gc.ca/climate_data/bulk_data_e.html?format=csv&stationID={WEATHER_STATION}"
                   f"&Year={y}&Month={m}&Day=1&timeframe=1&submit=Download+Data")
            dest = DATA / "raw" / "weather" / f"{y}-{m:02d}.csv"
            try:
                path = download(url, dest)
                if path.read_bytes()[:200].lstrip().lower().startswith((b"<!doctype", b"<html")):
                    path.unlink()  # a web page, not data: don't keep it in the cache
                    raise ValueError("got a web page, not CSV")
                df = pd.read_csv(path, encoding="utf-8-sig")
                dt = next(c for c in df.columns if c.startswith("Date/Time"))
                t = next(c for c in df.columns if c.startswith("Temp ("))
                p = next(c for c in df.columns if c.startswith("Precip. Amount ("))
                frames.append(df[[dt, t, p]].set_axis(["datetime", "temp_c", "precip_mm"], axis=1))
            except Exception as e:
                fails += 1
                print(f"  weather {y}-{m:02d} skipped: {e}")
    return frames


def get_weather_open_meteo():
    """Hourly temperature and precipitation at Toronto Pearson from the Open-Meteo historical archive, one request
    per year. The archive runs a few days behind, so it stops 7 days before today (those delays get no weather)."""
    frames, end = [], date.today() - timedelta(days=7)
    for y in range(FIRST_YEAR, end.year + 1):
        start_d, end_d = date(y, 1, 1), min(date(y, 12, 31), end)
        try:
            path = download(f"{OPEN_METEO_ARCHIVE}&start_date={start_d}&end_date={end_d}",
                            DATA / "raw" / "weather_openmeteo" / f"{y}.json")
            h = json.loads(path.read_text())["hourly"]
            frames.append(pd.DataFrame({"datetime": h["time"], "temp_c": h["temperature_2m"],
                                        "precip_mm": h["precipitation"]}))
            print(f"  open-meteo {y}: {len(h['time']):,} hours")
        except Exception as e:
            print(f"  open-meteo {y} skipped: {e}")
    return frames


def get_weather():
    frames, source = get_weather_environment_canada(), "Environment Canada"
    if not frames:
        print("Environment Canada gave no usable CSV; using the Open-Meteo historical archive instead.")
        frames, source = get_weather_open_meteo(), "Open-Meteo archive"
    if not frames:
        raise SystemExit("No weather from Environment Canada or Open-Meteo. Check your internet, then run: python get_data.py weather")
    w = pd.concat(frames, ignore_index=True)
    w.to_csv(DATA / "weather.csv", index=False)
    print(f"weather: {len(w):,} hourly rows from {source} -> data/weather.csv")
    return w


def join_weather(delays, weather):
    """Attach the temperature / precipitation of the hour each delay started in."""
    d = delays.copy()
    d["_h"] = pd.to_datetime(d["Date"].astype(str).str[:10] + " " + d["Time"].astype(str).str[:5], errors="coerce").dt.floor("h")
    w = weather.copy()
    w["_h"] = pd.to_datetime(w["datetime"]).dt.floor("h")
    w = w.drop_duplicates("_h")[["_h", "temp_c", "precip_mm"]]
    return d.merge(w, on="_h", how="left").drop(columns="_h")


# ---------- 3. TTC GTFS schedule -> trips per route per hour ----------
def trips_per_hour(zip_path):
    """Weekday trips that START in each hour, per route (route number = GTFS route_short_name)."""
    z = zipfile.ZipFile(zip_path)
    routes = pd.read_csv(z.open("routes.txt"), dtype=str)[["route_id", "route_short_name"]]
    trips = pd.read_csv(z.open("trips.txt"), dtype=str)[["route_id", "service_id", "trip_id"]]
    cal = pd.read_csv(z.open("calendar.txt"), dtype=str)
    wk = cal[cal.monday == "1"]
    today = date.today().strftime("%Y%m%d")
    active = wk[(wk.start_date <= today) & (wk.end_date >= today)]
    if active.empty:
        active = wk[wk.end_date == wk.end_date.max()]
    trips = trips[trips.service_id.isin(active.service_id)]
    keep, first = set(trips.trip_id), []
    for chunk in pd.read_csv(z.open("stop_times.txt"), usecols=["trip_id", "departure_time", "stop_sequence"],
                             dtype={"trip_id": str, "departure_time": str}, chunksize=500_000):
        chunk = chunk[chunk.trip_id.isin(keep)].sort_values("stop_sequence").drop_duplicates("trip_id")
        first.append(chunk)
    first = pd.concat(first).sort_values("stop_sequence").drop_duplicates("trip_id")
    first["hour"] = first.departure_time.str.strip().str.slice(0, 2).astype(int) % 24  # GTFS allows 25:10:00
    m = first.merge(trips, on="trip_id").merge(routes, on="route_id")
    out = m.groupby([m.route_short_name.str.strip(), "hour"]).size().rename("trips").reset_index()
    return out.rename(columns={"route_short_name": "route"})


def get_gtfs():
    # CHECK: dataset slug on open.toronto.ca for the TTC schedule (search 'TTC routes and schedules'). Falls back to a search.
    try:
        pkg = get_package("merged-gtfs-ttc-routes-and-schedules")
    except Exception:
        hits = requests.get(f"{CKAN}/package_search", params={"q": "TTC routes and schedules GTFS"}, timeout=60).json()["result"]["results"]
        pkg = hits[0]; print("  using package:", pkg["name"])
    z = next(r for r in pkg["resources"] if r["format"].upper() == "ZIP")
    path = download(z["url"], DATA / "raw" / "gtfs.zip")
    t = trips_per_hour(path)
    t.to_csv(DATA / "trips.csv", index=False)
    print(f"gtfs: {len(t):,} route-hour rows -> data/trips.csv")


# ---------- 4. Neighbourhoods + Neighbourhood Improvement Areas (GeoJSON) ----------
def get_areas():
    for slug, out in (("neighbourhoods", "neighbourhoods.geojson"), ("neighbourhood-improvement-areas", "nia.geojson")):
        res = [r for r in get_package(slug)["resources"] if r["format"].upper() == "GEOJSON"]
        res.sort(key=lambda r: "4326" not in r["name"])  # prefer lat/lon version
        download(res[0]["url"], DATA / out)
        print(f"areas: {out} saved")


def join_step():
    """delays_raw.csv + weather.csv -> delays.csv (the file train.py reads)."""
    out = join_weather(pd.read_csv(DATA / "delays_raw.csv", low_memory=False), pd.read_csv(DATA / "weather.csv"))
    out.to_csv(DATA / "delays.csv", index=False)
    print(f"joined: {len(out):,} rows, {out.temp_c.notna().mean():.0%} with temperature -> data/delays.csv")


# ---------- 5. Which routes serve Neighbourhood Improvement Areas (route-level stand-in for geocoding) ----------
def nia_routes(gtfs_zip=DATA / "raw" / "gtfs.zip", nia_path=DATA / "nia.geojson"):
    """Share of each route's stops that sit inside a Neighbourhood Improvement Area -> data/route_nia.csv.
    This is a ROUTE-level approximation of the NIA flag (the proposal geocodes each delay's location instead)."""
    import geopandas as gpd  # pip install geopandas
    z = zipfile.ZipFile(gtfs_zip)
    stops = pd.read_csv(z.open("stops.txt"), dtype={"stop_id": str})[["stop_id", "stop_lat", "stop_lon"]].dropna()
    pts = gpd.GeoDataFrame(stops, geometry=gpd.points_from_xy(stops.stop_lon, stops.stop_lat), crs="EPSG:4326")
    nia = gpd.read_file(nia_path).to_crs("EPSG:4326")
    inside = set(gpd.sjoin(pts, nia[["geometry"]], predicate="within").stop_id)
    routes = pd.read_csv(z.open("routes.txt"), dtype=str)[["route_id", "route_short_name"]]
    trips = pd.read_csv(z.open("trips.txt"), dtype=str)[["route_id", "trip_id"]].merge(routes, on="route_id")[["trip_id", "route_short_name"]]
    pairs = [c.merge(trips, on="trip_id")[["route_short_name", "stop_id"]].drop_duplicates()
             for c in pd.read_csv(z.open("stop_times.txt"), usecols=["trip_id", "stop_id"], dtype=str, chunksize=1_000_000)]
    m = pd.concat(pairs).drop_duplicates()
    m["in_nia"] = m.stop_id.isin(inside)
    out = m.groupby(m.route_short_name.str.strip()).in_nia.mean().rename("nia_share").reset_index().rename(columns={"route_short_name": "route"})
    out.to_csv(DATA / "route_nia.csv", index=False)
    print(f"nia: {len(out)} routes, {(out.nia_share >= 0.3).sum()} with 30%+ of stops in an NIA -> data/route_nia.csv")


def build():
    get_delays(); get_code_key(); get_weather(); join_step(); get_gtfs(); get_areas()
    try:
        nia_routes()
    except ImportError as e:
        print(f"skipping NIA step: {e}\nFix: python -m pip install geopandas, then: python get_data.py nia")


if __name__ == "__main__":
    step = (sys.argv[1:] or ["all"])[0]
    {"all": build, "delays": get_delays, "weather": get_weather, "join": join_step, "codes": get_code_key, "gtfs": get_gtfs,
     "areas": get_areas, "nia": nia_routes}[step]()