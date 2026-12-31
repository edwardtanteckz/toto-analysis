---
summary: "The reinforcement-learning agent: setup, honest test, training and export."
---

# RL agent

**Up:** [methods](README.md) · Code: `services/core/rl/` · Pages: [RL agent pages](../modules/web/rl-agent.md)

Each draw is one decision: the agent sees history features, buys a ticket and is paid that ticket's real payout. It learns
with PPO. Eight agents train together under Population Based Training, which tunes every hyperparameter along the way.

- **Splits by date**: train to 2022, validation 2023–2024, test from 2025, used once at the end.
- An entropy floor (90% of the maximum) stops an agent settling on a few tickets that happened to win.
- **Expect it to match a random ticket, not beat it.** On the unseen draws it did not beat one.

| File | What |
| --- | --- |
| `envs.py` | draw-by-draw environment with real payouts |
| `agent.py` | the policy network (torch) |
| `train.py` | Population Based Training |
| `infer.py` | runs the exported weights with numpy, for the daily pick |
| `results.py` | reads the training logs for the site |

## Train

```bash
.venv/bin/python -m pip install -r services/core/requirements-rl.txt     # adds torch
.venv/bin/python -m rl.train --game toto --hours 6      # writes data/rl/toto.json and models/rl_toto_best.pt
.venv/bin/python -m rl.train --game fourd --hours 6
.venv/bin/python -m rl.infer --export                   # models/*.pt → models/rl_<game>.npz, which is committed
./build_site.sh                                         # also works while training runs
```

The daily job uses only the exported `.npz` files and needs no torch. A new export changes the RL pick of the coming draw only if that
draw is not sealed yet.
