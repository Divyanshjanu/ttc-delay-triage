# Technical debt register

Items found in the code. Risk, priority and the repayment plan are the team's assessment.

| # | Dimension | Debt | Status | Risk | Repayment plan |
|---|---|---|---|---|---|
| 1 | Monitoring gaps | Training used hourly precipitation; live sent none (always missing) | Repaid: live now sends Open-Meteo precipitation | Low: mitigated; live and training now send the same weather features | Complete (commit b4cc059) |
| 2 | Dependencies | CI tested the newest library versions while the image ran the locked ones | Repaid: CI installs `requirements-lock.txt` | Low: mitigated; CI tests the versions the image runs | Complete (commit c3b3c19) |
| 3 | Undocumented processes | A test depended on today's date (fake feed pinned to Dec 1, 2026), so CI failed from Dec 2 | Repaid: fake feed built from the current time | Low: mitigated; CI no longer fails because of the calendar | Complete (commit c3b3c19) |
| 4 | Monitoring gaps | Training silently dropped unreadable rows; API accepted impossible inputs | Repaid: `checks.py` data check and API input checks | Low: mitigated; a broken file stops training and bad input gets a 422 with the reason | Complete (commits fb37c9d, dd46867) |
| 5 | Infrastructure | Untagged images, no tested rollback | Repaid: version tags, `switch_version.py`, `/health` version | Low: mitigated; any release can be undone in about 2 s | Complete (commits 0ea0e36, 465492c) |
| 6 | Dependencies | Live mode reads alerts.ttc.ca JSON, not an official API | Open | Medium: the feed can change or disappear without notice and live mode stops; `/triage` keeps working | Move live mode to the official TTC GTFS-realtime alerts feed. Owner: Divyansh Janu |
| 7 | Monitoring gaps | Live alerts can be hours old; landmarks stop at 30 min | Open | Medium: delays older than 30 minutes get predictions past what the model learned | Add landmarks beyond 30 minutes, or flag those predictions on the page. Owner: Aradhya Marya |
| 8 | Monitoring gaps | "Delay over" = alert removed from feed, not service recovered | Open | Low: the monitor counts some delays a little longer than they really were | Time recovery from live bus positions instead of alert removal. Owner: Divyansh Janu |
| 9 | Infrastructure | Live monitor results kept in `/tmp`; lost on restart (log lines remain) | Open | Medium: predicted-vs-real history is lost when the container restarts | Write outcomes to durable cloud storage in the next cloud deploy. Owner: Mirza Mustafa Ali Khan |
| 10 | Dependencies | pandas deprecation warnings (`dayofweek`, `dayofyear`) | Open | Low: a future pandas upgrade can break feature building | Replace the deprecated calls and re-lock the versions. Owner: Aseem Syed |
| 11 | Undocumented processes | Deploying a new model is a manual laptop step | Open (intentional for MVP): a person runs train.py, checks the gate and builds the image; kept until automated canary and rollback checks exist in CI/CD | Medium: a manual step can be skipped or done differently each time | Keep the human-in-the-loop deploy until CI/CD has automated canary and rollback checks; then automate. Owner: Divyansh Janu |
| 12 | Monitoring gaps | Retraining runs on a schedule only; no drift-based trigger | Open | Medium: drift between scheduled retrains can go unnoticed | Add the runbook's drift trigger (7-day coverage outside 70 to 90%, or worse than the rule for 3 days) to start a retrain. Owner: Aradhya Marya |
