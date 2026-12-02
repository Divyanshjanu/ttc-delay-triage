"""Cleaning + the 'landmark rows' trick (slide 4) + riders-per-minute (slide 3)."""
import re

import numpy as np
import pandas as pd

LANDMARKS = (0, 5, 10, 20, 30)  # minutes since the delay was reported

# Keywords -> ~8 simple cause groups (old AND new TTC cause codes end up in the same bucket).
_KEYWORDS = [
    ("road", ["road", "diversion", "detour", "block", "construction"]),
    ("crash", ["collision", "accident"]),
    ("vehicle", ["mechanical", "equipment", "wheel", "overhead", "vision", "brake"]),
    ("emergency", ["emergency", "fire", "medical", "police", "security", "investigation"]),
    ("operations", ["operator", "operations", "late leaving", "late entering", "utilization", "utilized", "management"]),
    ("passenger", ["held", "passenger", "cleaning", "unsanitary", "patron", "fare"]),
    ("weather", ["weather", "snow", "ice and"]),
]


def cause_group(text) -> str:
    if not isinstance(text, str) or not text.strip():
        return "unknown"
    t = text.lower()
    for group, words in _KEYWORDS:
        if any(w in t for w in words):
            return group
    return "other"


# 2025+ TTC bus codes -> our groups. Built from the TTC code key (descriptions) + the 4 biggest code families.
# Codes start with a family letter: E = vehicle equipment, M = misc/management, P = property, S = security/safety, T = operations.
_CODES = {
    "vehicle": "EFB EFD EFDB EFHV EFHVA EFLV EFO EFP EFRA EFT EFTB EFCAN MFVIS",
    "operations": "MFESA MFTO MFUS MFSH MFLD TFCNO TFLF TFLL TFO",
    "road": "MFDV MFPR",
    "crash": "MFPI PFPD TFPD TFPI",
    "passenger": "MFFD MFSAN MFCN MFUI MFUIR TFOI",
    "emergency": "MFS SFAE SFAP SFBT SFDP SFPOL SFSA SFSP SFO",
    "weather": "MFWEA",
    "other": "MFO PFO MFGD",  # MFGD is not in the key; assumed to be the new 'general delay'
}
CODE_GROUPS = {c: g for g, codes in _CODES.items() for c in codes.split()}
_FAMILY = {"E": "vehicle", "M": "other", "P": "other", "S": "emergency", "T": "operations"}  # for codes missing from the key
_CODE_RE = re.compile(r"^[EMPST]F[A-Z]{0,4}$")


def cause_of(raw) -> str:
    """Raw 'Incident' value (old text OR new code) -> one of ~8 cause groups."""
    if not isinstance(raw, str) or not raw.strip():
        return "unknown"
    t = raw.strip().upper()
    if t in CODE_GROUPS:
        return CODE_GROUPS[t]
    if _CODE_RE.match(t):
        return _FAMILY[t[0]]
    return cause_group(raw)


def clean_delays(raw: pd.DataFrame, code_key: pd.DataFrame | None = None) -> pd.DataFrame:
    """Raw TTC bus-delay table -> one clean table. Drops Min Gap and Vehicle on purpose
    (Min Gap is only known AFTER the delay; Vehicle would let people track drivers)."""
    df = raw.copy()
    df["start"] = pd.to_datetime(df["Date"].astype(str).str[:10] + " " + df["Time"].astype(str).str[:5], errors="coerce")
    df["route"] = df["Route"].astype(str).str.extract(r"(\d{1,3})")[0]
    df["minutes"] = pd.to_numeric(df["Min Delay"], errors="coerce")
    # 2025+ files log short codes (e.g. "MFUS"); the TTC code key turns them into text we can group
    inc = df["Incident"].astype(str).str.strip()
    if code_key is not None:
        names = dict(zip(code_key["code"].astype(str).str.strip().str.upper(), code_key["description"].astype(str)))
        inc = inc.str.upper().map(names).fillna(inc)
    df["incident_text"] = inc.where(df["Incident"].notna(), None)
    df["cause"] = df["Incident"].map(cause_of)
    for col in ("temp_c", "precip_mm"):  # weather joined earlier; missing is OK for the model
        if col not in df:
            df[col] = np.nan
    if "nia" not in df:
        df["nia"] = False
    df = df.dropna(subset=["start", "route", "minutes"])
    df = df[df.start <= pd.Timestamp.now()]  # typos in the year would otherwise become the "latest" date
    df = df[(df.minutes > 0) & (df.minutes <= 240)].copy()
    df["hour"], df["dow"] = df.start.dt.hour, df.start.dt.dayofweek
    return df[["start", "route", "cause", "incident_text", "minutes", "hour", "dow", "temp_c", "precip_mm", "nia"]].reset_index(drop=True)


def make_landmark_rows(df: pd.DataFrame, landmarks=LANDMARKS) -> pd.DataFrame:
    """One delay -> several rows. A 35-min delay becomes elapsed 0,5,10,20,30 with
    remaining 35,30,25,15,5 (only landmarks the delay actually reached)."""
    parts = []
    for L in landmarks:
        sub = df[df.minutes > L].copy()
        sub["elapsed"] = L
        sub["remaining"] = sub.minutes - L
        parts.append(sub)
    return pd.concat(parts, ignore_index=True)


def build_rpm_table(boardings: pd.DataFrame, trips: pd.DataFrame) -> pd.DataFrame:
    """riders_per_min(route, hour) = weekday_boardings * trips(route, hour) / trips(route, day) / 60
    boardings: route, weekday_boardings   |   trips: route, hour, trips"""
    t = trips.copy()
    t["route"] = t["route"].astype(str)
    b = boardings.assign(route=boardings["route"].astype(str))
    t["share"] = t["trips"] / t.groupby("route")["trips"].transform("sum")
    t = t.merge(b, on="route")
    t["riders_per_min"] = t["weekday_boardings"] * t["share"] / 60
    return t[["route", "hour", "riders_per_min", "weekday_boardings"]]


def attach_rpm(df: pd.DataFrame, rpm: pd.DataFrame) -> pd.DataFrame:
    out = df.merge(rpm, on=["route", "hour"], how="left")
    out["riders_per_min"] = out["riders_per_min"].fillna(rpm["riders_per_min"].median())
    out["weekday_boardings"] = out["weekday_boardings"].fillna(rpm["weekday_boardings"].median())
    return out


# Used when we have no GTFS trips file yet: a rough weekday shape (peaks 7-9 and 15-18). Replace with data/trips.csv.
HOURLY_SHAPE = {0: .5, 1: .5, 2: .5, 3: .5, 4: .5, 5: 1, 6: 3, 7: 5, 8: 5, 9: 4, 10: 3, 11: 3, 12: 3, 13: 3, 14: 3,
                15: 4, 16: 5, 17: 5, 18: 4, 19: 3, 20: 2, 21: 2, 22: 2, 23: 1}


def default_trips(boardings: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([(r, h, w) for r in boardings["route"] for h, w in HOURLY_SHAPE.items()], columns=["route", "hour", "trips"])


def attach_nia(df: pd.DataFrame, route_nia: pd.DataFrame, min_share: float = 0.3) -> pd.DataFrame:
    """Mark a delay as NIA if its route has >= min_share of stops in a Neighbourhood Improvement Area."""
    share = route_nia.assign(route=route_nia["route"].astype(str)).set_index("route")["nia_share"]
    out = df.copy()
    out["nia"] = out["route"].map(share).fillna(0) >= min_share
    return out


def normalize_code_key(df: pd.DataFrame) -> pd.DataFrame:
    """TTC code-key table (column names vary by file) -> two columns: code, description."""
    cols = {c: str(c).strip().lower() for c in df.columns}
    code = next((c for c, l in cols.items() if "code" in l), df.columns[0])
    desc = next((c for c, l in cols.items() if "desc" in l and c != code), next(c for c in df.columns if c != code))
    out = df[[code, desc]].dropna().set_axis(["code", "description"], axis=1)
    out["code"] = out["code"].astype(str).str.strip().str.upper()
    return out.drop_duplicates("code")
