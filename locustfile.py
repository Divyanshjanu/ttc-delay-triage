"""Load test (demo item 4, Phase 7). Simulates Transit Control screens asking for a ranking.

    python -m pip install locust
    python -m locust -f locustfile.py --host http://localhost:8080 --headless -u 10 -r 5 -t 60s --csv results/u10
    (repeat with other -u values, e.g. -u 1, -u 25, -u 50, each with its own --csv name)
    python loadtest_table.py            # turns results/*_stats.csv into the results table for the report

-u = concurrent users, -r = users started per second, -t = how long. If the service needs a key, set LOAD_API_KEY.
Each user sends a /triage request with 10 open delays every 1 to 3 seconds, and now and then checks /health."""
import os
import random
from datetime import datetime, timedelta

from locust import HttpUser, between, task

ROUTES = ["7", "25", "29", "32", "36", "41", "52", "54", "60", "63", "84", "85", "95", "96", "102", "116", "165", "196"]
CAUSES = ["Mechanical", "Diversion", "Collision - TTC", "Emergency Services", "Operations - Operator", "General Delay"]
KEY = {"X-API-Key": os.environ["LOAD_API_KEY"]} if os.getenv("LOAD_API_KEY") else {}


def open_delays(n=10):
    now = datetime.now()
    return {"now": now.isoformat(timespec="seconds"),
            "delays": [{"delay_id": str(i), "route": random.choice(ROUTES), "cause": random.choice(CAUSES),
                        "started_at": (now - timedelta(minutes=random.randint(0, 90))).isoformat(timespec="seconds"),
                        "temp_c": round(random.uniform(-15, 25), 1)} for i in range(n)]}


class ControlRoom(HttpUser):
    wait_time = between(1, 3)

    @task(5)
    def triage(self):
        self.client.post("/triage", json=open_delays(), headers=KEY, name="/triage (10 delays)")

    @task(1)
    def health(self):
        self.client.get("/health", name="/health")
