"""Fake-but-realistic data so the whole project runs without downloading anything.
Same columns as the real TTC file. Swap in the real CSVs with train.py --delays ..."""
import numpy as np
import pandas as pd

CAUSE_MU = {"Mechanical": 2.9, "Collision - TTC": 3.3, "Diversion": 3.0, "Emergency Services": 3.4,
            "Operations - Operator": 2.3, "Held By": 2.0, "General Delay": 2.6, "Road Blocked - NON-TTC Collision": 3.5}
ROUTES = [7, 25, 29, 32, 36, 41, 52, 54, 60, 63, 84, 85, 95, 96, 102, 116, 134, 165, 190, 196]


def make_demo(days=365, per_day=110, seed=0):
    rng = np.random.default_rng(seed)
    route_fx = dict(zip(ROUTES, rng.normal(0, 0.2, len(ROUTES))))
    nia_route = dict(zip(ROUTES, rng.random(len(ROUTES)) < 0.3))
    hour_w = np.array([1, 1, 1, 1, 2, 4, 6, 8, 7, 5, 5, 5, 5, 5, 6, 7, 8, 8, 6, 4, 3, 2, 2, 1], float)
    rows = []
    for d, day in enumerate(pd.date_range("2025-06-01", periods=days)):
        snow = rng.random() < 0.12
        temp = -5 + rng.normal(0, 3) if snow else 10 + 14 * np.sin(2 * np.pi * (day.dayofyear - 110) / 365)
        precip = rng.uniform(2, 15) if snow else (rng.uniform(0, 3) if rng.random() < 0.2 else 0.0)
        n = rng.poisson(per_day * (1.5 if snow else 1.0))
        hours = rng.choice(24, n, p=hour_w / hour_w.sum())
        for h in hours:
            cause = rng.choice(list(CAUSE_MU)); r = int(rng.choice(ROUTES))
            mu = CAUSE_MU[cause] + route_fx[r] + (0.25 if h in (7, 8, 16, 17) else 0) + (0.4 if snow else 0)
            mins = int(np.clip(round(np.exp(rng.normal(mu, 0.55))), 1, 240))
            rows.append((day.strftime("%Y-%m-%d"), f"{h:02d}:{rng.integers(0, 60):02d}", r, cause, mins, mins + int(rng.integers(0, 10)),
                         int(rng.integers(1000, 9000)), "Main St & 1st Ave", round(temp, 1), round(precip, 1), nia_route[r]))
    raw = pd.DataFrame(rows, columns=["Date", "Time", "Route", "Incident", "Min Delay", "Min Gap", "Vehicle",
                                      "Location", "temp_c", "precip_mm", "nia"])
    boardings = pd.DataFrame({"route": ROUTES, "weekday_boardings": rng.integers(4000, 40000, len(ROUTES))})
    trips = pd.DataFrame([(r, h, int(rng.integers(2, 6)) + (3 if h in (7, 8, 16, 17) else 0))
                          for r in ROUTES for h in range(5, 24)], columns=["route", "hour", "trips"])
    return raw, boardings, trips
