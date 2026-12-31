"""Deep randomness tests: an add-on to analysis/stats.py (run.py runs them all).

Six sections, each a module here:
  bits.py           NIST SP 800-22 style bit tests on an exactly-uniform bitstream built from the draws
  exact.py          lottery-exact tests (pairs, triples, order statistics, repeats) with Monte Carlo nulls
  distinguisher.py  ML two-sample test: can a neural network tell the real history from simulated fair ones?
  betting.py        online-learning agents bet on the next draw at fair odds (anytime-valid e-values)
  prng.py           software-generator forensics (autocorrelation, hidden period, LCG fit, seed replay, compression)
  calendar_cn.py    Chinese calendar and star features vs the drawn numbers (permutation tests, out-of-sample check)

The bit tests, the distinguisher, the betting agents and the forensics also run on a deliberately
flawed history (a positive control), so a clean result means "the test could have caught a flaw and
did not", not "the test cannot see anything". The calendar section uses the weekday as a plain control
and an out-of-sample check instead.
"""
