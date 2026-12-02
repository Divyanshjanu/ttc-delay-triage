"""Predicted vs real, live. Every poll we remember the open TTC bus alerts and what the model said the first time we saw
each one. When an alert disappears from the feed (for 2 polls in a row, so a blip doesn't count), we treat the delay as
over and record how long it really lasted next to the model's range.

It's a proxy for "service recovered": the TTC removes an alert when the problem is cleared, which can be a little after
buses are back to normal. Good enough to watch the model's error and range coverage on real, fresh delays.
Each finished delay is written as one JSON log line (event "outcome") and appended to OUTCOMES_FILE (CSV)."""
import csv
import json
import logging
import os
from collections import deque
from datetime import datetime, timedelta, timezone

log = logging.getLogger("ttc")
FIELDS = ["delay_id", "route", "started_at", "ended_at", "first_seen_elapsed", "p10", "p50", "p90", "actual_remaining", "inside_range", "error_p50"]


class OutcomeTracker:
    def __init__(self, path=None, grace_polls=2, keep=5000):
        self.path = path if path is not None else os.getenv("OUTCOMES_FILE", "/tmp/outcomes.csv")
        self.grace = grace_polls
        self.open = {}
        self.closed = deque(maxlen=keep)
        self.polls = 0

    def update(self, ranked, present_ids, now_utc=None):
        """ranked: rows from rank_delays (only delays we predicted). present_ids: ids of every bus alert still in the feed
        (including ones we no longer rank because they're older than 4 h, so they are NOT counted as finished)."""
        now = now_utc or datetime.now(timezone.utc)
        self.polls += 1
        present = {str(i) for i in present_ids} | {str(r["delay_id"]) for r in ranked}
        for r in ranked:
            did = str(r["delay_id"])
            if did not in self.open:
                self.open[did] = {"route": str(r["route"]), "started_at": now - timedelta(minutes=float(r["elapsed"])),
                                  "first_seen_elapsed": float(r["elapsed"]), "p10": float(r["p10"]), "p50": float(r["p50"]),
                                  "p90": float(r["p90"]), "last_seen": now, "missing": 0}
        for did, o in list(self.open.items()):
            if did in present:
                o["last_seen"], o["missing"] = now, 0
            else:
                o["missing"] += 1
                if o["missing"] >= self.grace:
                    self._close(did, self.open.pop(did))

    def _close(self, did, o):
        actual_total = (o["last_seen"] - o["started_at"]).total_seconds() / 60
        actual_remaining = max(actual_total - o["first_seen_elapsed"], 0.0)
        rec = {"delay_id": did, "route": o["route"], "started_at": o["started_at"].isoformat(timespec="seconds"),
               "ended_at": o["last_seen"].isoformat(timespec="seconds"), "first_seen_elapsed": round(o["first_seen_elapsed"], 1),
               "p10": round(o["p10"], 1), "p50": round(o["p50"], 1), "p90": round(o["p90"], 1),
               "actual_remaining": round(actual_remaining, 1), "inside_range": o["p10"] <= actual_remaining <= o["p90"],
               "error_p50": round(abs(actual_remaining - o["p50"]), 1)}
        self.closed.append(rec)
        log.info(json.dumps({"event": "outcome", **rec}))
        if self.path:
            try:
                new = not os.path.exists(self.path)
                with open(self.path, "a", newline="") as f:
                    w = csv.DictWriter(f, fieldnames=FIELDS)
                    if new:
                        w.writeheader()
                    w.writerow(rec)
            except OSError as e:  # read-only disk etc.: the log line above still has it
                log.warning(json.dumps({"event": "outcome_file_error", "error": str(e)}))

    def stats(self):
        done = list(self.closed)
        n = len(done)
        return {"polls": self.polls, "open_delays_tracked": len(self.open), "finished_delays": n,
                "mae_p50_minutes": round(sum(r["error_p50"] for r in done) / n, 2) if n else None,
                "coverage_p10_p90": round(sum(r["inside_range"] for r in done) / n, 3) if n else None,
                "note": "Live check on real delays: a delay counts as finished when its TTC alert disappears from the feed.",
                "recent": done[-10:][::-1]}
