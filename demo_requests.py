"""Live demo of the input checks (demo item 2): one good request, then bad ones the API must refuse with a reason.

    python demo_requests.py                                  # against http://localhost:8080
    python demo_requests.py --url https://YOUR-AWS-URL --key YOUR-KEY

Prints the HTTP status and the reason for each request, so the panel can see the check stop bad input.
With --key it first sends one request WITHOUT the X-API-Key header, which a service with keys must refuse (401)."""
import argparse
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:8080")
ap.add_argument("--key", default=None, help="API key, if the service needs one")
a = ap.parse_args()

now = datetime.now().replace(microsecond=0)
ago = lambda minutes: (now - timedelta(minutes=minutes)).isoformat()
good = {"delay_id": "A", "route": "36", "started_at": ago(20), "cause": "Mechanical", "temp_c": -5}

cases = [
    ("Good request", [good]),
    ("Route is letters, not a number", [{**good, "route": "abc"}]),
    ("Start time 3 days in the future", [{**good, "started_at": ago(-3 * 24 * 60)}]),
    ("Delay started 3 years ago", [{**good, "started_at": ago(3 * 365 * 24 * 60)}]),
    ("Temperature of 999 C", [{**good, "temp_c": 999}]),
    ("Same delay_id twice", [good, {**good, "route": "7"}]),
]


def reason(body):
    try:
        d = json.loads(body).get("detail")
    except ValueError:
        return body[:200]
    if isinstance(d, dict):
        return "; ".join(d.get("problems", [])) or d.get("error", "")
    if isinstance(d, list):
        return "; ".join(f"{' '.join(map(str, e.get('loc', [])[1:]))}: {e.get('msg')}" for e in d)
    return str(d)


headers = {"Content-Type": "application/json", **({"X-API-Key": a.key} if a.key else {})}
runs = [(name, delays, headers) for name, delays in cases]
if a.key:  # security check first: the same good request, but with no key at all
    runs.insert(0, ("No API key (expect 401)", [good], {"Content-Type": "application/json"}))
for name, delays, hdrs in runs:
    req = urllib.request.Request(f"{a.url}/triage", method="POST", headers=hdrs,
                                 data=json.dumps({"now": now.isoformat(), "delays": delays}).encode())
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            top = json.loads(r.read())["ranked"][0]
            print(f"{r.status}  {name:34s} -> ranked: route {top['route']}, about {top['p50']:.0f} more minutes")
    except urllib.error.HTTPError as e:
        print(f"{e.code}  {name:34s} -> refused: {reason(e.read().decode())}")
    except urllib.error.URLError as e:
        raise SystemExit(f"Can't reach {a.url} ({e.reason}). Is the container running? Start it with: python switch_version.py v1.4")
