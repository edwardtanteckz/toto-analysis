---
summary: "Six harder looks at the draws, most with a planted flaw to show the test can see one. Exploratory."
---

# Deep tests

**Up:** [methods](README.md) · Code: `services/core/analysis/deep/` · Page: [deep tests page](../modules/web/deep-tests.md)

| Module | Question | Method |
| --- | --- | --- |
| `bits.py` | Do the results pass the standard battery for random number generators? | Draws become exactly uniform bits (TOTO: rank of the set among C(49,6), ranks below 2^23; 4D: top three prizes below 8192), then NIST SP 800-22 tests and compression |
| `exact.py` | Do combinations and carry-over match the exact model? | All 1,176 pairs and 18,424 triples, order statistics, repeats from the previous draw, consecutive numbers; 4D: independence between positions, all 10,000 numbers, repeats |
| `distinguisher.py` | Can a neural network tell real draws from fair ones? | Train on the first 70% of the real history against simulations, score on the last 30%, compare with the same procedure on fair histories |
| `betting.py` | Can a learning agent grow money at fair odds? | Six agents bet before every draw with no house cut. Reaching 20 times the stake rejects fairness at 5%, at any stopping time |
| `prng.py` | Do the results look like software? | Autocorrelation, hidden period, linear congruential fit, replay of Python and numpy generators from likely seeds |
| `calendar_cn.py` | Do the numbers depend on the Chinese calendar or the stars? | 11 features per date, a permutation test, and an out-of-sample test of each group's "lucky numbers" |

- **Positive control**: the bit tests, the network, the agents and the forensics also run on a deliberately flawed
  history. A clean result then means the test could have seen a flaw and did not.
- One Benjamini–Hochberg correction covers every test on the page.
- Each test seeds its own generator, so the results repeat exactly and can run side by side.
