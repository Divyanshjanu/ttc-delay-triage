"""Ranking logic used by the API: remaining minutes x riders per minute, biggest first.
RANK_BY=p50 (default, the middle guess) or RANK_BY=p75 (a more cautious guess, so risky delays rank higher).
Each row also says whether its route serves a Neighbourhood Improvement Area (nia), so the page can show it.
The flag never changes the ranking here."""
import os
from pathlib import Path

import pandas as pd
from features import cause_of


def _naive_local(ts) -> pd.Timestamp:
    ts = pd.Timestamp(ts)
    return ts.tz_convert("America/Toronto").tz_localize(None) if ts.tzinfo else ts


def load_nia_routes(path, min_share: float = 0.3) -> frozenset:
    """Routes with min_share or more of their stops inside an NIA (data/route_nia.csv from get_data.py nia).
    A missing or unreadable file gives an empty set, so the service still starts and every nia flag is False."""
    try:
        t = pd.read_csv(Path(path), dtype={"route": str})
        return frozenset(t.loc[t["nia_share"] >= min_share, "route"].astype(str))
    except (OSError, KeyError, ValueError):
        return frozenset()


def rank_delays(delays: list[dict], model, rpm_table: pd.DataFrame, now=None, nia_routes=None) -> list[dict]:
    if not delays:
        return []
    now = _naive_local(now) if now is not None else pd.Timestamp.now(tz="America/Toronto").tz_localize(None)
    df = pd.DataFrame(delays)
    started = df["started_at"].map(_naive_local)
    df["elapsed"] = ((now - started).dt.total_seconds() / 60).clip(lower=0)
    df["hour"], df["dow"] = started.dt.hour, started.dt.dayofweek
    df["route"] = df["route"].astype(str)
    df["cause"] = df["cause"].map(cause_of)
    for c in ("temp_c", "precip_mm"):
        df[c] = pd.to_numeric(df.get(c), errors="coerce")
    pred = model.predict(df)
    lookup = rpm_table.set_index(["route", "hour"])["riders_per_min"]
    fallback = float(rpm_table["riders_per_min"].median())  # route we have never seen
    df["riders_per_min"] = [float(lookup.get((r, h), fallback)) for r, h in zip(df.route, df.hour)]
    known_routes = set(rpm_table["route"].astype(str))
    df["riders_known"] = df["route"].isin(known_routes)  # False = we had to guess a typical rider count
    df = pd.concat([df, pred], axis=1)
    rank_by = os.getenv("RANK_BY", "p50").lower()
    rank_by = rank_by if rank_by in pred.columns else "p50"
    df["impact"] = df[rank_by] * df["riders_per_min"]
    df = df.sort_values("impact", ascending=False).reset_index(drop=True)
    df["rank"] = df.index + 1
    df["nia"] = df["route"].isin(nia_routes or ())  # display only: added after sorting, so the order is unchanged
    cols = ["rank", "delay_id", "route", "riders_known", "elapsed"] + list(pred.columns) + ["riders_per_min", "impact", "nia"]
    return df[cols].round(2).to_dict("records")
