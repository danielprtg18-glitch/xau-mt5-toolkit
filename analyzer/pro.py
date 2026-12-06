#!/usr/bin/env python3
"""XauPulse Pro — multi-indicator confluence system.

Entry (mode='confluence' in backtest.py): the M30 trend (EMA21 vs EMA55) is a
hard gate; six confirmations are scored (+1 each) and the entry fires when the
score reaches min_score:

  1. RSI(14) below rsi_buy and turning up (long; mirror for short)
  2. Stochastic %K(14,3) in the deep zone (< stoch_buy for longs)
  3. MACD(12,26,9) histogram positive (longs)
  4. Close inside the Bollinger(20,2) value zone (below mid for longs)
  5. Candle confirmation (close > open for longs)
  6. Long-term alignment: close vs EMA(200) of M30 closes

This script sweeps the parameter grid on the Nov-Dec 2026 study window
(train 5-19 Nov, test 20 Nov-4 Dec) and prints the finalists ranked by
out-of-sample profit factor and by win rate.

Usage:
    python analyzer/pro.py                 # sweep the 1-month window
    python analyzer/pro.py --longterm      # + validate finalists on 20y Kaggle data
"""
import argparse
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backtest import (UTC, compute_indicators, compute_indicators_pro, run_backtest,
                      stats, fmt_stats, cfg_desc)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
REPORTS = os.path.join(ROOT, 'reports')

SPLIT = datetime.datetime(2026, 11, 20, tzinfo=UTC)


def base_cfg(**kw):
    cfg = dict(mode='confluence', tp_mult=0.3, sl_mult=2.0, be_mult=0.0, rsi_buy=45.0,
               session_start=8, session_end=13, atr_min=1.0, atr_max=100.0,
               avoid_news=True, min_score=4, stoch_buy=25.0)
    cfg.update(kw)
    return cfg


def sweep_1month():
    bars = None
    inds = inds_pro = bars5 = m5idx = None

    from backtest import load_csv
    bars = load_csv(os.path.join(DATA, 'gcf_m10.csv'))
    inds = compute_indicators(bars)
    inds_pro = compute_indicators_pro(bars)
    bars5 = load_csv(os.path.join(DATA, 'gcf_m5.csv'))
    m5idx = {b['dt']: k for k, b in enumerate(bars5)}
    split = next(i for i, b in enumerate(bars) if b['dt'] >= SPLIT)

    results = []
    for min_score in (3, 4, 5):
        for rb in (40.0, 45.0, 50.0):
            for sb in (20.0, 30.0):
                for tp in (0.3, 0.4, 0.5):
                    for sl in (2.0, 2.5, 3.0):
                        for s0, s1 in ((8, 13), (13, 17), (8, 17)):
                            cfg = base_cfg(min_score=min_score, rsi_buy=rb, stoch_buy=sb,
                                           tp_mult=tp, sl_mult=sl, session_start=s0, session_end=s1)
                            tr = run_backtest(bars, cfg, inds, bars5, m5idx, end_idx=split, inds_pro=inds_pro)
                            s_tr = stats(tr)
                            if not s_tr or s_tr['n'] < 12 or s_tr['pf'] < 1.0:
                                continue
                            te = run_backtest(bars, cfg, inds, bars5, m5idx, start_idx=split, inds_pro=inds_pro)
                            s_te = stats(te)
                            if s_te is None or s_te['n'] < 8:
                                continue
                            results.append((s_tr, s_te, cfg))
    return results


def show(name, s, cfg):
    print(f'{name:<14} {fmt_stats(s)}   [{cfg_desc(cfg)}]')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--longterm', action='store_true')
    args = ap.parse_args()

    results = sweep_1month()
    print(f'configs passing train n>=12 PF>=1.0 and test n>=8: {len(results)}')

    by_pf = sorted(results, key=lambda x: -x[1]['pf'])
    by_win = sorted(results, key=lambda x: (-x[1]['win%'], -x[1]['pf']))

    print('\n-- Top 8 by TEST profit factor --')
    for s_tr, s_te, cfg in by_pf[:8]:
        show('TEST', s_te, cfg)
        print(f'{"":>14} TRAIN: {fmt_stats(s_tr)}')

    print('\n-- Top 8 by TEST win rate (PF>=1.0) --')
    for s_tr, s_te, cfg in [x for x in by_win if x[1]['pf'] >= 1.0][:8]:
        show('TEST', s_te, cfg)
        print(f'{"":>14} TRAIN: {fmt_stats(s_tr)}')

    finalists = {}
    for s_tr, s_te, cfg in by_pf[:4]:
        finalists[cfg_desc(cfg)] = cfg
    for s_tr, s_te, cfg in [x for x in by_win if x[1]['pf'] >= 1.0][:3]:
        finalists[cfg_desc(cfg)] = cfg
    print(f'\nfinalists: {len(finalists)}')

    if not args.longterm:
        print('(rerun with --longterm to validate finalists on the 20-year Kaggle feed)')
        return

    from longterm import resolve_data, load_csv_fast
    bars = load_csv_fast(resolve_data('xauusd_m10_20y.csv'))
    inds = compute_indicators(bars)
    inds_pro = compute_indicators_pro(bars)
    bars5 = load_csv_fast(resolve_data('xauusd_m5_20y.csv'))
    m5idx = {b['dt']: k for k, b in enumerate(bars5)}
    print(f'\n20y bars: {len(bars)} (5-min exit resolution)')

    lines = ['# XauPulse Pro — confluence mode, 20-year validation',
             '',
             'Entries: M30 trend gate + 6-signal confluence score. Costs: $0.3 spread,',
             '$100 per $1 per lot, 5-min exit resolution, SL-first. No news filter.',
             '']
    from longterm import baseline, yearly_table
    for name, cfg in finalists.items():
        cfg20 = dict(cfg)
        cfg20['avoid_news'] = False
        cfg20['atr_min'] = 0.1
        cfg20['atr_max'] = 1000.0
        trades = run_backtest(bars, cfg20, inds, bars5, m5idx, inds_pro=inds_pro)
        s = stats(trades)
        print(f'\n=== {name} ===')
        show('FULL 20y', s, cfg20)
        lines.append(f'## {name}')
        lines.append('')
        lines.append('| Window | n | Win% | PF | Net | MaxDD |')
        lines.append('|---|---|---|---|---|---|')
        lines.append(f'| 2004-06 .. 2026-01 | {s["n"]} | {s["win%"]:.1f} | {s["pf"]:.2f} | '
                     f'{s["net"]:+.0f} | {s["maxdd"]:.0f} |')
        for y, ys in yearly_table(trades):
            lines.append(f'| {y} | {ys["n"]} | {ys["win%"]:.1f} | {ys["pf"]:.2f} | '
                         f'{ys["net"]:+.0f} | {ys["maxdd"]:.0f} |')
        bwin, bpf = baseline(bars, inds, cfg20)
        lines.append('')
        lines.append(f'Random baseline (same TP/SL/session): win% {bwin:.1f}, PF {bpf:.2f}')
        lines.append('')
        print(f'  baseline: win% {bwin:.1f} PF {bpf:.2f}')

    os.makedirs(REPORTS, exist_ok=True)
    with open(os.path.join(REPORTS, 'pro_longterm.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('\nwrote reports/pro_longterm.md')


if __name__ == '__main__':
    main()
