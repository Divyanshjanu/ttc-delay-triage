"""Turn Locust CSV results into the report's load-test table (Appendix C), for the /triage endpoint.
    python loadtest_table.py                         # reads results/*_stats.csv
    python loadtest_table.py --slo-p95-ms 300 --slo-error 0.01
The SLO limits are YOUR team's targets (Phase 7). Without them the "Meets SLO?" column says "set target"."""
import argparse
import glob
import re

import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--glob", default="results/*_stats.csv")
ap.add_argument("--endpoint", default="/triage (10 delays)")
ap.add_argument("--slo-p95-ms", type=float, default=None)
ap.add_argument("--slo-error", type=float, default=None, help="max error rate, e.g. 0.01 = 1%%")
a = ap.parse_args()

rows = []
for f in sorted(glob.glob(a.glob)):
    s = pd.read_csv(f)
    r = s[s["Name"] == a.endpoint]
    if r.empty:
        continue
    r = r.iloc[0]
    users = re.search(r"u(\d+)", f)
    err = r["Failure Count"] / max(r["Request Count"], 1)
    p95 = float(r["95%"])
    meets = "set target"
    if a.slo_p95_ms is not None and a.slo_error is not None:
        meets = "yes" if (p95 <= a.slo_p95_ms and err <= a.slo_error) else "no"
    rows.append({"Concurrent users": int(users.group(1)) if users else f, "p95 latency (ms)": round(p95),
                 "Error rate": f"{err:.2%}", "Throughput (req/s)": round(float(r["Requests/s"]), 1),
                 "Requests": int(r["Request Count"]), "Meets SLO?": meets})

if not rows:
    raise SystemExit(f"No rows for '{a.endpoint}' in {a.glob}. Run locust with --csv results/u10 first.")
table = pd.DataFrame(rows).sort_values("Concurrent users")
try:
    print(table.to_markdown(index=False))  # needs: python -m pip install tabulate
except ImportError:
    print(table.to_string(index=False))
table.to_csv("results/load_test_table.csv", index=False)
print("\nsaved results/load_test_table.csv")
