# Load test results

**Where it ran:** [TEAM: laptop in Docker, or the AWS URL] · **Date:** [TEAM] · **Image version:** [TEAM: from /health]
**SLO targets:** p95 latency ≤ [TEAM] ms, error rate ≤ [TEAM]%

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
| | | | | |
| | | | | |
| | | | | |

**What we learned and what we changed:** [TEAM]
