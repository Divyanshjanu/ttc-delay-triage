"""Pipeline data check: stop LOUDLY on a broken delay file instead of quietly training on what is left.

Before this check, clean_delays() silently dropped every row it could not read. A file where 80% of the
"Min Delay" values were garbage still trained a model on the remaining 20%, with no error.

Two kinds of rows are treated differently:
  * BROKEN rows (unreadable date/time, blank route, non-numeric, missing or negative minutes, a date in the
    future) count against the limit. Too many of them means the file itself is wrong, so training stops.
  * FILTERED rows (routes that are not a bus number, 0-minute events, delays over 240 min) are valid records we
    leave out on purpose. They are reported but never fail the check.

The limit (MAX_BAD_SHARE) is a team decision: run it once on the real data, look at the report, and record the
chosen value and why in docs/decision_log.md."""
import pandas as pd

REQUIRED = ["Date", "Time", "Route", "Incident", "Min Delay"]
MAX_BAD_SHARE = 0.05  # default only. Override with train.py --max-bad-share


class DataCheckError(ValueError):
    """Raised when a delay file fails the pipeline check. The message says exactly why."""


def check_delays(raw: pd.DataFrame, max_bad_share: float = MAX_BAD_SHARE, now=None) -> dict:
    """Raw TTC delay table -> a report dict. Raises DataCheckError if the file is not fit to train on."""
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        raise DataCheckError(f"Delay file is missing required column(s): {', '.join(missing)}. "
                             f"Found: {', '.join(map(str, raw.columns))}")
    n = len(raw)
    if n == 0:
        raise DataCheckError("Delay file has no rows.")

    now = pd.Timestamp.now() if now is None else pd.Timestamp(now)
    start = pd.to_datetime(raw["Date"].astype(str).str[:10] + " " + raw["Time"].astype(str).str[:5], errors="coerce")
    route = raw["Route"].astype(str).str.extract(r"(\d{1,3})")[0]
    minutes = pd.to_numeric(raw["Min Delay"], errors="coerce")

    route_blank = raw["Route"].isna() | (raw["Route"].astype(str).str.strip().isin(["", "nan", "None"]))
    broken = {
        "bad date or time": start.isna(),
        "Route missing": route_blank,
        "Min Delay not a number": minutes.isna() & raw["Min Delay"].notna(),
        "Min Delay missing": raw["Min Delay"].isna(),
        "negative Min Delay": minutes < 0,
        "date in the future": start > now,
    }
    filtered = {"route is not a bus number, e.g. a shuttle (kept out on purpose)": route.isna() & ~route_blank,
                "0-minute event (kept out on purpose)": minutes == 0,
                "over 240 min (kept out on purpose)": minutes > 240}

    any_broken = pd.concat(broken, axis=1).any(axis=1)
    report = {"rows": n,
              "broken_rows": int(any_broken.sum()),
              "broken_share": round(float(any_broken.mean()), 4),
              "max_bad_share": max_bad_share,
              "broken_by_reason": {k: int(v.sum()) for k, v in broken.items() if v.any()},
              "filtered_by_reason": {k: int(v.sum()) for k, v in filtered.items() if v.any()}}

    if report["broken_share"] > max_bad_share:
        reasons = "; ".join(f"{k}: {v:,}" for k, v in sorted(report["broken_by_reason"].items(), key=lambda kv: -kv[1]))
        raise DataCheckError(f"DATA CHECK FAILED: {report['broken_rows']:,} of {n:,} rows ({report['broken_share']:.0%}) "
                             f"are broken, above the {max_bad_share:.0%} limit. Reasons: {reasons}. "
                             "Fix the file (or re-download it) before training.")
    return report
