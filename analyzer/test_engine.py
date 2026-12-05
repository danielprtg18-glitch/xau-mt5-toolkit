#!/usr/bin/env python3
"""Regression test for the exit engine: on a synthetic Gaussian random walk the
5-min TP-first hit rate must match theory (sl / (tp + sl) = 3 / 3.5 ~ 85.7%).

Run:  python analyzer/test_engine.py
"""
import datetime
import os
import random
import sys
from bisect import bisect_left

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backtest import UTC, SPREAD, compute_indicators, _exit_scan

rng = random.Random(1)
t0 = datetime.datetime(2026, 1, 1, tzinfo=UTC)
bars5, bars = [], []
px = 4000.0
sigma5 = 4.0
n5 = 20000
for k in range(n5):
    t = t0 + datetime.timedelta(minutes=5 * k)
    o = px
    c = o + rng.gauss(0, sigma5)
    h = max(o, c) + abs(rng.gauss(0, sigma5 / 2))
    l = min(o, c) - abs(rng.gauss(0, sigma5 / 2))
    bars5.append({'dt': t, 'o': o, 'h': h, 'l': l, 'c': c})
    px = c
for k in range(0, n5, 2):
    a, b = bars5[k], bars5[k + 1]
    bars.append({'dt': a['dt'], 'o': a['o'], 'h': max(a['h'], b['h']),
                 'l': min(a['l'], b['l']), 'c': b['c']})
m5idx = {b['dt']: k for k, b in enumerate(bars5)}
labels = [b['dt'] for b in bars]
inds = compute_indicators(bars)
wins = tot = 0
i = 220
while i < len(bars) - 5:
    b = bars[i]
    a = inds[1][i]
    d = rng.choice([1, -1])
    entry = b['c'] + d * SPREAD / 2.0
    tp = entry + d * 0.5 * a
    sl = entry - d * 3.0 * a
    t_last = b['dt'] + datetime.timedelta(minutes=5)
    if t_last not in m5idx:
        t_last = b['dt']
    ex, reason, j = _exit_scan(bars5, m5idx[t_last] + 1, d, entry, tp, sl, a,
                               dict(be_mult=0.0))
    if ex is not None:
        tot += 1
        if reason == 'TP':
            wins += 1
        i = bisect_left(labels, bars5[j]['dt'], i + 1, len(bars))
    else:
        i += 1
rate = 100.0 * wins / tot
print(f'synthetic random walk: {tot} trades, TP-first rate {rate:.1f}% (theory ~85.7%)')
assert 83.0 <= rate <= 88.0, 'exit engine drift outside tolerance'
print('OK')
