#!/usr/bin/env python3
"""Diagnostic payoff-ratio sweep on the 20-year Kaggle XAUUSD M10 series.

Asks: does ANY structural variant of the pullback/fade mean-reversion system
have positive expectancy over 2004-06 .. 2026-01? Sweeps the TP/SL ratio for
fixed entry logic and appends the table to reports/longterm.md.

Usage:
    python analyzer/payoff_curve.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backtest import run_backtest, stats, fmt_stats
from longterm import resolve_data, load_csv_fast, compute_indicators

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORTS = os.path.join(ROOT, 'reports')


def main():
    bars = load_csv_fast(resolve_data('xauusd_m10_20y.csv'))
    print(f'M10 bars: {len(bars)}', flush=True)
    inds = compute_indicators(bars)
    bars5 = load_csv_fast(resolve_data('xauusd_m5_20y.csv'))
    m5idx = {b['dt']: k for k, b in enumerate(bars5)}

    grid = []
    for tp, sl in ((0.3, 2.0), (0.3, 1.5), (0.3, 1.0), (0.5, 2.0),
                   (0.8, 2.0), (1.0, 2.0), (1.5, 2.0), (2.0, 2.0), (1.0, 1.0)):
        grid.append(('pullback_08_13', dict(mode='pullback', tp_mult=tp, sl_mult=sl,
                                            be_mult=0.0, rsi_buy=45.0,
                                            session_start=8, session_end=13,
                                            atr_min=0.1, atr_max=1000.0, avoid_news=False)))
    grid.append(('fade_rsi_13_17', dict(mode='fade_rsi', tp_mult=1.0, sl_mult=2.0,
                                        be_mult=0.0, rsi_buy=45.0,
                                        session_start=13, session_end=17,
                                        atr_min=0.1, atr_max=1000.0, avoid_news=False)))

    rows = []
    for name, cfg in grid:
        tr = run_backtest(bars, cfg, inds, bars5, m5idx)
        s = stats(tr)
        rows.append((name, cfg, s))
        print(f'{name:>18} tp={cfg["tp_mult"]} sl={cfg["sl_mult"]}: {fmt_stats(s)}', flush=True)

    lines = ['', '## Payoff-ratio sweep (diagnostic)', '',
             'Same entry logic (London pullback, RSI 45), different TP/SL ratios,',
             'full 20-year window, 5-min exit resolution:',
             '',
             '| Variant | TP×ATR | SL×ATR | n | Win% | PF | Net | MaxDD |',
             '|---|---|---|---|---|---|---|---|']
    for name, cfg, s in rows:
        lines.append(f'| {name} | {cfg["tp_mult"]} | {cfg["sl_mult"]} | {s["n"]} | '
                     f'{s["win%"]:.1f} | {s["pf"]:.2f} | {s["net"]:+.0f} | {s["maxdd"]:.0f} |')
    lines.append('')
    lines.append('Read: at fixed entry logic the payoff ratio is the only lever left.')
    lines.append('A PF above ~1.05 with n in the thousands would be a robust edge;')
    lines.append('anything below is indistinguishable from the random baseline.')

    path = os.path.join(REPORTS, 'longterm.md')
    with open(path, 'a', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'\n[appended to {path}]')


if __name__ == '__main__':
    main()
