"""The pipeline check (demo item 2): a bad file or a bad request is stopped, with the reason."""
import pandas as pd
import pytest

from checks import DataCheckError, check_delays
from demo_data import make_demo


@pytest.fixture(scope="module")
def raw():
    return make_demo(days=30, per_day=40)[0]


def test_good_file_passes(raw):
    report = check_delays(raw)
    assert report["broken_rows"] == 0 and report["rows"] == len(raw)


def test_mostly_garbage_file_stops_training(raw):
    bad = raw.astype({"Min Delay": object}).copy()
    bad.loc[: int(len(bad) * 0.8), "Min Delay"] = "oops"
    with pytest.raises(DataCheckError, match="Min Delay not a number"):
        check_delays(bad)


def test_missing_column_is_named(raw):
    with pytest.raises(DataCheckError, match="missing required column.*Route"):
        check_delays(raw.drop(columns=["Route"]))


def test_empty_file_stops(raw):
    with pytest.raises(DataCheckError, match="no rows"):
        check_delays(raw.iloc[0:0])


def test_rows_left_out_on_purpose_do_not_fail_the_check(raw):
    d = raw.astype({"Route": object}).copy()
    d["Min Delay"] = 0               # every row is a 0-minute event: filtered, not broken
    d.loc[d.index[:10], "Route"] = "SHUTTLE"
    r = check_delays(d)
    assert r["broken_rows"] == 0
    assert r["filtered_by_reason"]["0-minute event (kept out on purpose)"] == len(d)


def test_future_dates_count_as_broken(raw):
    d = raw.copy()
    d["Date"] = "2099-01-01"
    with pytest.raises(DataCheckError, match="date in the future"):
        check_delays(d)


def test_train_run_refuses_a_broken_file(raw, tmp_path):
    from train import run
    _, b, t = make_demo(days=30, per_day=40)
    bad = raw.astype({"Min Delay": object}).copy()
    bad["Min Delay"] = "oops"
    with pytest.raises(DataCheckError):
        run(bad, b, t, out=str(tmp_path / "art"))
    assert not (tmp_path / "art").exists()  # nothing was trained or saved


# ---- the same idea on the API: nonsense input gets a 422 that says why ----
from test_triage import _delay  # noqa: E402  (client fixture comes from conftest.py)

NOW = "2026-01-15T08:30:00"


def _post(client, delays):
    return client.post("/triage", json={"now": NOW, "delays": delays})


@pytest.mark.parametrize("change, why", [
    ({"route": "abc"}, "route"),
    ({"temp_c": 999}, "temp_c"),
    ({"precip_mm": -3}, "precip_mm"),
])
def test_api_rejects_impossible_values(client, change, why):
    r = _post(client, [{**_delay(1, "36", 5), **change}])
    assert r.status_code == 422 and why in r.text


def test_api_rejects_a_delay_that_starts_in_the_future(client):
    r = _post(client, [_delay(1, "36", -3 * 24 * 60)])  # starts 3 days after "now"
    assert r.status_code == 422 and "in the future" in r.text


def test_api_rejects_an_impossibly_old_delay(client):
    r = _post(client, [_delay(1, "36", 3 * 365 * 24 * 60)])  # started 3 years ago
    assert r.status_code == 422 and "h ago" in r.text


def test_api_rejects_duplicate_ids(client):
    r = _post(client, [_delay(1, "36", 5), _delay(1, "7", 5)])
    assert r.status_code == 422 and "unique" in r.text


def test_good_request_still_works(client):
    assert _post(client, [_delay(1, "36", 5)]).status_code == 200
