"""Run this on the SAME computer (and Python) you trained on, right before you deploy:
    python lock_requirements.py
It pins the exact package versions you have installed into requirements-lock.txt and sets the Python version in the
Dockerfile, so the cloud loads model.joblib with the same scikit-learn that made it. (A model saved with one
scikit-learn version can fail or act differently on another.)"""
import platform
import re
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

names = [l.split("#")[0].strip() for l in Path("requirements.txt").read_text().splitlines()]
names = [n for n in names if n]
pins = []
for n in names:
    try:
        pins.append(f"{n}=={version(n)}")
    except PackageNotFoundError:
        raise SystemExit(f"{n} is not installed in this Python. Fix: python -m pip install -r requirements.txt")
Path("requirements-lock.txt").write_text("# made by lock_requirements.py - do not edit by hand\n" + "\n".join(pins) + "\n")
py = ".".join(platform.python_version_tuple()[:2])
docker = Path("Dockerfile")
docker.write_text(re.sub(r"ARG PY_VERSION=\S+", f"ARG PY_VERSION={py}", docker.read_text()))
print("\n".join(pins))
print(f"-> requirements-lock.txt written, Dockerfile now uses Python {py}")
