# Load test results

**Where it ran:** local Docker Desktop, MacBook Air M3, container on localhost:8080 (demo model) · **Date:** 2026-12-09 · **Image version:** v1.0
**SLO targets:** p95 latency ≤ 300 ms, error rate ≤ 1% (for /triage with 10 delays) · Each level ran for 60 s

How to run (each level writes its own CSV):
```bash
python -m pip install locust tabulate
python -m locust -f locustfile.py --host http://localhost:8080 --headless -u 1  -r 1 -t 60s --csv results/u1
python -m locust -f locustfile.py --host http://localhost:8080 --headless -u 10 -r 5 -t 60s --csv results/u10
python -m locust -f locustfile.py --host http://localhost:8080 --headless -u 50 -r 10 -t 60s --csv results/u50
python loadtest_table.py --slo-p95-ms <target> --slo-error <target>
```
Each user sends `/triage` with 10 open delays every 1 to 3 seconds, plus an occasional `/health`.
If the service needs a key: `LOAD_API_KEY=...` in the same terminal.

| Concurrent users | p95 latency | Error rate | Throughput (req/s) | Meets SLO? (yes/no) |
|---|---|---|---|---|
| 1 | 91 ms | 0.00% | 0.5 | yes |
| 10 | 150 ms | 0.00% | 4.1 | yes |
| 50 | 210 ms | 0.00% | 19.8 | yes |

AWS (us-east-2): not tested yet.

**What we learned and what we changed:** [TEAM]
