"""Shared test setup: train a small model on fake data once, then start the API on it."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client(tmp_path_factory):
    import os
    from demo_data import make_demo
    from train import run
    art = tmp_path_factory.mktemp("art")
    raw, b, t = make_demo(days=120, per_day=40)
    run(raw, b, t, out=str(art), force=True)
    os.environ["MODEL_DIR"] = str(art)
    os.environ.pop("API_KEYS", None)  # tests run in open mode even if your terminal has API_KEYS set
    from app import app
    with TestClient(app) as c:
        yield c


