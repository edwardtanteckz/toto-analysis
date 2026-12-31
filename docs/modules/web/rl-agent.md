---
summary: "The two RL agent pages and what they are built from."
---

# RL agent pages

**Up:** [web modules](README.md) · Code: `rl_pages.py`, `static/rl.js` · The agent: [methods/rl-agent.md](../../methods/rl-agent.md)

- **Training** (`rl-results.html`): validation return per agent, hyperparameters over time, diagnostics, and the one
  test on unseen draws.
- **How it works** (`rl-model.html`): the decision, the features, the network, the training and the settings. It carries only
  the settings and results, not the training curves.

Training logs (`data/rl/<game>.json`) are not in the repository. Without them, both pages are rebuilt around the results stored in
`rl-results.html`, so don't delete that file. With them, the pages also work while training is running.
