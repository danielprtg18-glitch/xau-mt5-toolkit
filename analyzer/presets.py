#!/usr/bin/env python3
"""Evaluate the two shipped presets (PRECISION and EDGE) with train/test split,
session and weekday breakdowns, and export the trade lists to reports/.

Usage:
    python analyzer/presets.py
"""
import csv
import datetime
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backtest import (UTC, load_csv, compute_indicators, run_backtest, stats,
                      fmt_stats, cfg_desc)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
REPORTS = os.path.join(ROOT, 'reports')

PRESETS = {
    # pullback entries in the London session on M10: highest PF on this dataset
    'PRECISION': dict(mode='pullback', tp_mult=0.3, sl_mult=2.0, be_mult=0.0,
                      rsi_buy=45.0, session_start=8, session_end=13,
                      atr_min=1.0, atr_max=100.0, avoid_news=True),
    # same logic on M15, wider session: most stable win rate across train/test
    'EDGE': dict(mode='pullback', tp_mult=0.3, sl_mult=2.0, be_mult=0.0,
                 rsi_buy=45.0, session_start=7, session_end=21,
                 atr_min=1.0, atr_max=100.0, avoid_news=True),
}

SPLIT = datetime.datetime(2026, 11, 20, tzinfo=UTC)


def export(trades, path):
    with open(path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['datetime_utc', 'dir', 'entry', 'exit', 'reason', 'pnl_1lot', 'bars_held', 'atr'])
        for t in trades:
            w.writerow([t['dt'].strftime('%Y-%m-%d %H:%M:%S'), t['dir'],
                        f"{t['entry']:.2f}", f"{t['exit']:.2f}", t['reason'],
                        f"{t['pnl']:.2f}", t['bars_held'], f"{t['atr']:.2f}"])


def main():
    for name, cfg in PRESETS.items():
        tf = 'M15' if name == 'EDGE' else 'M10'
        bars = load_csv(os.path.join(DATA, f'gcf_{tf.lower()}.csv'))
        inds = compute_indicators(bars)
        # 5-min exit resolution is only valid for M10 (bucket close at +10min);
        # for M15 the coarse SL-first fallback avoids lookahead bias.
        bars5 = m5idx = None
        if tf == 'M10':
            bars5 = load_csv(os.path.join(DATA, 'gcf_m5.csv'))
            m5idx = {b['dt']: k for k, b in enumerate(bars5)}
        split = next(i for i, b in enumerate(bars) if b['dt'] >= SPLIT)
        tr = run_backtest(bars, cfg, inds, bars5, m5idx, end_idx=split)
        te = run_backtest(bars, cfg, inds, bars5, m5idx, start_idx=split)
        fu = run_backtest(bars, cfg, inds, bars5, m5idx)
        print(f'\n=== {name} [{cfg_desc(cfg)}] on {tf} ===')
        print('TRAIN (Nov 5-19)  :', fmt_stats(stats(tr)))
        print('TEST  (Nov 20-Dec 4):', fmt_stats(stats(te)))
        print('FULL  (all)        :', fmt_stats(stats(fu)))
        wd = defaultdict(list)
        for t in fu:
            wd[t['dt'].strftime('%a')].append(t)
        for w in ('Mon', 'Tue', 'Wed', 'Thu', 'Fri'):
            s = stats(wd.get(w, []))
            if s:
                print(f'    {w}: {fmt_stats(s)}')
        export(fu, os.path.join(REPORTS, f'trades_{name.lower()}.csv'))
        print(f'    trades -> reports/trades_{name.lower()}.csv')


if __name__ == '__main__':
    main()
