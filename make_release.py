"""Builds a clean ./release folder with ONLY what the server needs (no 700 MB of raw data), ready to deploy:
    python make_release.py
Then deploy the release folder (see DEPLOY.md). Stops with a clear message if something is missing."""
import json
import shutil
from pathlib import Path

REL = Path("release")
FILES = ["app.py", "live.py", "monitor.py", "triage.py", "features.py", "model.py", "Dockerfile", ".dockerignore",
         "requirements.txt", "requirements-lock.txt", "static/index.html", "data/route_names.csv",
         "artifacts/model.joblib", "artifacts/rpm.csv", "artifacts/metrics.json", "data/replay_feed.json", "data/route_nia.csv"]
OPTIONAL = {"requirements-lock.txt", "artifacts/metrics.json", ".dockerignore", "data/replay_feed.json", "data/route_nia.csv"}

missing = [f for f in FILES if not Path(f).exists() and f not in OPTIONAL]
if missing:
    raise SystemExit("Missing: " + ", ".join(missing) + "\nTrain first (python train.py) so ./artifacts exists.")
if not Path("requirements-lock.txt").exists():
    print("WARNING: no requirements-lock.txt. Run: python lock_requirements.py  (otherwise the cloud may install a different scikit-learn)")
v = Path("artifacts/versions.json")
if v.exists():
    info = json.loads(v.read_text())
    if not info.get("gate_passed", True):
        raise SystemExit("This model failed the quality gate (see artifacts/versions.json). Not making a release.")
    FILES.append("artifacts/versions.json")
else:
    print("NOTE: artifacts/versions.json not found (model trained before this update). It still works; retrain to record versions.")

shutil.rmtree(REL, ignore_errors=True)
for f in FILES:
    if Path(f).exists():
        (REL / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, REL / f)
size = sum(p.stat().st_size for p in REL.rglob("*") if p.is_file()) / 1e6
print(f"release/ ready: {sum(1 for p in REL.rglob('*') if p.is_file())} files, {size:.1f} MB")
