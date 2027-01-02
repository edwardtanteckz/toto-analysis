---
summary: "The Telegram/Slack message after each draw: what it says, when it goes out, how to preview it."
---

# Results alert

**Up:** [core modules](README.md) · Code: `jobs/results_alert.py`, `sgpools/notify.py`

One message per draw date, from 10pm SGT:

1. the result: TOTO numbers, or 4D 1st, 2nd and 3rd, with a link to the official page;
2. how each stored pick did;
3. the next TOTO draw and its estimated Group 1 prize;
4. the picks for the next TOTO and 4D draws, with the start of each seal.

- The first run after 10pm sends it. GitHub starts runs late ([schedule](../../architecture/jobs-and-schedule.md)), so it can be
  close to midnight. If none runs that night, the next day's runs catch it up, not later.
- `result_alerts` records each date once sent, so a second run never repeats it. `--force` sends without recording.
- With two channels set up, an alert that reached one of them counts as sent. The run reports the channel that failed.
- If the coming draw was announced after the picks step, the alert makes and seals those picks itself.

```bash
python -m jobs.results_alert --latest --dry-run          # print it, send nothing
python -m jobs.results_alert --date 2026-12-28 --dry-run
python -m sgpools.notify --test                          # send a test message
```

Settings: `.env` locally (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `SLACK_WEBHOOK_URL`), repository secrets on GitHub.
