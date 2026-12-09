"""Save the TTC live alerts feed RIGHT NOW as a replay snapshot for demos:
    python save_feed.py
Run it at a busy time (weekday rush hour, a snowy day) when several bus alerts are open. It writes
data/replay_feed.json with the feed and the moment it was captured. GET /live?replay=1 then ranks that snapshot
as if it were "now", so the demo works even if the live feed is quiet or down during the presentation."""
import json
from datetime import datetime, timezone
from pathlib import Path

import live

feed = live._get_json(live.ALERTS_URL)
captured = datetime.now(timezone.utc)
delays, _, skipped = live.alerts_to_delays(feed, now_utc=captured)
out = live.REPLAY_FILE
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({"captured_at": captured.isoformat(timespec="seconds"), "source": live.ALERTS_URL, "feed": feed}))
print(f"saved {out} at {captured:%Y-%m-%d %H:%M} UTC: {len(delays)} open bus delays the API will rank, skipped {skipped}")
if len(delays) < 3:
    print("Fewer than 3 bus delays right now. For a good demo, run this again at a busier time.")
