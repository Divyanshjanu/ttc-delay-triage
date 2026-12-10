# Load test results

**Where it ran:** local Docker Desktop, MacBook Air M3, container on localhost:8080 (real model trained 2026-12-09) · **Date:** 2026-12-09 · **Image version:** v1.3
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
| 1 | 190 ms | 0.00% | 0.4 | yes |
| 10 | 170 ms | 0.00% | 4.0 | yes |
| 50 | 300 ms | 0.00% | 19.5 | yes (exactly at the limit) |

Earlier run, same day, demo model (image v1.0), for comparison:

| Concurrent users | p95 latency | Error rate | Throughput (req/s) | Meets SLO? (yes/no) |
|---|---|---|---|---|
| 1 | 91 ms | 0.00% | 0.5 | yes |
| 10 | 150 ms | 0.00% | 4.1 | yes |
| 50 | 210 ms | 0.00% | 19.8 | yes |

AWS (us-east-2): not tested yet.

**40 delays per request, one user (proposal target: under 300 ms for 40 delays).** 2026-12-09, local Docker on the same MacBook Air M3, image v1.5, real model. Thirty `/triage` requests sent one after another, each with 40 open delays (random routes and causes, started 0 to 90 minutes ago), after one warm-up request: p95 21 ms (median 19 ms, max 26 ms, 0 errors in 30 requests), against 23 ms p95 with 10 delays in the same run. This checks the per-request target only; many users sending 40 delays at once has not been load tested (debt register #14).

**What we learned and what we changed:** The real model (v1.3) reached p95 300 ms at 50 users (19.5 req/s), against
210 ms for the smaller demo model (v1.0) at the same load. 50 concurrent users therefore hits the 300 ms SLO ceiling on a
single local container, with no margin left. Capacity takeaway: for production and storm days, with bursts of up to 40
open delays per request and more traffic, the service needs horizontal autoscaling across several instances (ECS or
Cloud Run) and a minimum of 1 running instance to avoid cold starts. 40 delays per request was timed for one user (above), not under concurrent load.
