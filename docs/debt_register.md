# Technical debt register

Items found in the code. Risk, priority and the repayment plan are the team's assessment.

| # | Dimension | Debt | Status | Risk [TEAM] | Repayment plan [TEAM] |
|---|---|---|---|---|---|
| 1 | Monitoring gaps | Training used hourly precipitation; live sent none (always missing) | Repaid: live now sends Open-Meteo precipitation | | |
| 2 | Dependencies | CI tested the newest library versions while the image ran the locked ones | Repaid: CI installs `requirements-lock.txt` | | |
| 3 | Undocumented processes | A test depended on today's date (fake feed pinned to Dec 1, 2026), so CI failed from Dec 2 | Repaid: fake feed built from the current time | | |
| 4 | Monitoring gaps | Training silently dropped unreadable rows; API accepted impossible inputs | Repaid: `checks.py` data check and API input checks | | |
| 5 | Infrastructure | Untagged images, no tested rollback | Repaid: version tags, `switch_version.py`, `/health` version | | |
| 6 | Dependencies | Live mode reads alerts.ttc.ca JSON, not an official API | Open | | |
| 7 | Monitoring gaps | Live alerts can be hours old; landmarks stop at 30 min | Open | | |
| 8 | Monitoring gaps | "Delay over" = alert removed from feed, not service recovered | Open | | |
| 9 | Infrastructure | Live monitor results kept in `/tmp`; lost on restart (log lines remain) | Open | | |
| 10 | Dependencies | pandas deprecation warnings (`dayofweek`, `dayofyear`) | Open | | |
| 11 | Undocumented processes | Deploying a new model is a manual laptop step | Open (on purpose?) [TEAM] | | |
| 12 | Monitoring gaps | Retraining runs on a schedule only; no drift-based trigger | Open | | |
