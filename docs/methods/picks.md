---
summary: "The pick methods, and the one thing a pick can change: how many people share a win."
---

# Pick methods

**Up:** [methods](README.md) · Code: `services/core/analysis/picks.py` · **Related:** [picks and seals](../modules/core/picks-and-seals.md)

Draws are random, so every TOTO set has the same 1 in 13,983,816 chance of the jackpot, and every 4D number the same odds and fixed
prizes. The methods are kept to compare them in the open, not because one is better.

| Game | Method | How |
| --- | --- | --- |
| TOTO | Anti-popular | numbers other players tend to avoid |
| TOTO | Typical profile | a set with a common sum and spread |
| TOTO | Bayesian posterior | drawn from the posterior over number probabilities, close to random |
| TOTO | Most common | the six numbers drawn most often since 6/49 began |
| TOTO, 4D | RL agent | the [RL agent](rl-agent.md)'s most likely ticket |
| 4D | Most common pattern | the most common digit pattern |
| 4D | Bayesian digit posterior, Pure random, Most common, Posterior mean | by digit and position |

- **The only real lever** is TOTO's shared prizes: with numbers other players avoid, a win is shared with fewer people.
  The popularity of each number is estimated from the winning-share counts and blended with a birthday and lucky-number
  prior. It never improves the odds of winning.
- One set per method per draw, seeded by game and date.
- TOTO's *Posterior mean* was dropped: with a flat prior it always repeated *Most common*.
