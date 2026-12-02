from datetime import datetime, timedelta, timezone

from monitor import OutcomeTracker

T0 = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)
row = lambda did, elapsed, p10=5, p50=20, p90=60: {"delay_id": did, "route": "36", "elapsed": elapsed, "p10": p10, "p50": p50, "p90": p90}


def test_delay_is_closed_after_two_missing_polls(tmp_path):
    t = OutcomeTracker(path=str(tmp_path / "out.csv"))
    t.update([row("a", 10)], ["a"], T0)                        # first seen 10 min into the delay
    t.update([row("a", 25)], ["a"], T0 + timedelta(minutes=15))  # still open 15 min later
    t.update([], [], T0 + timedelta(minutes=16))                 # gone once: could be a blip
    assert "a" in t.open and not t.closed
    t.update([], [], T0 + timedelta(minutes=17))                 # gone twice: finished
    rec = t.closed[-1]
    assert rec["actual_remaining"] == 15.0 and rec["inside_range"] is True and rec["error_p50"] == 5.0
    assert (tmp_path / "out.csv").read_text().count("\n") == 2   # header + 1 row


def test_old_alert_still_in_feed_is_not_counted_as_finished():
    t = OutcomeTracker(path="")
    t.update([row("b", 200)], ["b"], T0)
    for k in range(1, 4):  # no longer ranked (older than 4 h) but the alert is still in the feed
        t.update([], ["b"], T0 + timedelta(minutes=k))
    assert "b" in t.open and not t.closed


def test_stats():
    t = OutcomeTracker(path="")
    assert t.stats()["finished_delays"] == 0 and t.stats()["coverage_p10_p90"] is None
    t.update([row("c", 0, p10=1, p50=2, p90=3)], ["c"], T0)
    t.update([], [], T0 + timedelta(minutes=30)); t.update([], [], T0 + timedelta(minutes=31))
    s = t.stats()
    assert s["finished_delays"] == 1 and s["coverage_p10_p90"] == 0.0 and s["recent"][0]["delay_id"] == "c"
