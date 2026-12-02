"""Ranking logic used by the API: P50 remaining minutes x riders per minute, biggest first."""
import pandas as pd
from features import cause_of


def _naive_local(ts) -> pd.Timestamp:
    ts = pd.Timestamp(ts)
    return ts.tz_convert("America/Toronto").tz_localize(None) if ts.tzinfo else ts


def rank_delays(delays: list[dict], model, rpm_table: pd.DataFrame, now=None) -> list[dict]:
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
    df["impact"] = df["p50"] * df["riders_per_min"]
    df = df.sort_values("impact", ascending=False).reset_index(drop=True)
    df["rank"] = df.index + 1
    cols = ["rank", "delay_id", "route", "riders_known", "elapsed", "p10", "p50", "p90", "riders_per_min", "impact"]
    return df[cols].round(2).to_dict("records")
