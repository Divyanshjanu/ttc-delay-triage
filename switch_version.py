"""Run a given image version, or roll back to an older one, and time it (demo item 5).
Works on Windows, Mac and Linux (needs Docker Desktop).

    docker build --build-arg APP_VERSION=v1.0 -t ttc-triage:v1.0 .     # build each version once, with its own tag
    docker build --build-arg APP_VERSION=v1.1 -t ttc-triage:v1.1 .
    python switch_version.py v1.1      # deploy v1.1
    python switch_version.py v1.0      # roll back to v1.0: prints the seconds it took and what /health says

Optional: API_KEYS in your environment is passed into the container. Port: --port 8080 (default)."""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("tag", help="image tag to run, e.g. v1.0")
ap.add_argument("--image", default="ttc-triage")
ap.add_argument("--name", default="ttc-triage", help="container name")
ap.add_argument("--port", default="8080")
a = ap.parse_args()
image = f"{a.image}:{a.tag}"


def docker(*args, check=True):
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


if docker("image", "inspect", image, check=False).returncode != 0:
    tags = docker("images", a.image, "--format", "{{.Tag}}", check=False).stdout.split()
    sys.exit(f"No image {image}. Built tags: {', '.join(tags) or 'none'}")

t0 = time.perf_counter()
docker("rm", "-f", a.name, check=False)  # stop whatever version is running now
env = ["-e", f"API_KEYS={os.environ['API_KEYS']}"] if os.getenv("API_KEYS") else []
docker("run", "-d", "--name", a.name, "-p", f"{a.port}:8080", *env, image)

health, url = None, f"http://localhost:{a.port}/health"
for _ in range(120):  # wait up to ~60 s for the model to load
    try:
        health = json.loads(urllib.request.urlopen(url, timeout=2).read())
        break
    except Exception:
        time.sleep(0.5)
secs = time.perf_counter() - t0
if not health:
    print(docker("logs", "--tail", "30", a.name, check=False).stdout)
    sys.exit(f"{image} did not answer {url} within 60 s (logs above)")
print(json.dumps(health, indent=2))
ok = health.get("version") == a.tag
print(f"{'OK' if ok else 'WARNING'}: now running {image} (health says version={health.get('version')}) after {secs:.1f} s")
