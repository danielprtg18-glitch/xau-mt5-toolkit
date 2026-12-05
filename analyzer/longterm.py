#!/usr/bin/env python3
"""20-year validation of the XauPulse presets on the Kaggle XAUUSD dataset
(spot, 2004-06 .. 2026-01, converted to UTC by downloader/kaggle_download.py).

Runs each candidate config on the full 21.6-year M10/M15 series, reports
overall stats, a yearly breakdown, and a random-entry baseline at the same
TP/SL ratio for context. Writes reports/longterm.md.

Usage:
    python analyzer/longterm.py [--coarse] [--configs NAME,...]
"""
import argparse
import gzip
import math
import os
import random
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backtest import (UTC, SPREAD, DOLLARS_PER_LOT, compute_indicators, run_backtest,
                      stats, fmt_stats, cfg_desc)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
REPORTS = os.path.join(ROOT, 'reports')

CONFIGS = {
    # the pullback family that survived Nov-Dec 2026 out-of-sample
    'pullback_lon08_13_tp03_sl20': dict(mode='pullback', tp_mult=0.3, sl_mult=2.0, be_mult=0.0,
                                        rsi_buy=45.0, session_start=8, session_end=13,
                                        atr_min=0.1, atr_max=1000.0, avoid_news=False),
    'pullback_lon08_13_tp03_sl25': dict(mode='pullback', tp_mult=0.3, sl_mult=2.5, be_mult=0.0,
                                        rsi_buy=45.0, session_start=8, session_end=13,
                                        atr_min=0.1, atr_max=1000.0, avoid_news=False),
    'pullback_lon08_13_tp04_sl20': dict(mode='pullback', tp_mult=0.4, sl_mult=2.0, be_mult=0.0,
                                        rsi_buy=45.0, session_start=8, session_end=13,
                                        atr_min=0.1, atr_max=1000.0, avoid_news=False),
    # wider sessions and other modes, for comparison
    'pullback_07_21_tp03_sl20': dict(mode='pullback', tp_mult=0.3, sl_mult=2.0, be_mult=0.0,
                                     rsi_buy=45.0, session_start=7, session_end=21,
                                     atr_min=0.1, atr_max=1000.0, avoid_news=False),
    'fadersi_13_17_tp03_sl20': dict(mode='fade_rsi', tp_mult=0.3, sl_mult=2.0, be_mult=0.0,
                                    rsi_buy=45.0, session_start=13, session_end=17,
                                    atr_min=0.1, atr_max=1000.0, avoid_news=False),
}


def resolve_data(name):
    """data/<name> or data/<name>.gz — the repo ships gzipped 20y CSVs."""
    p = os.path.join(DATA, name)
    if os.path.exists(p):
        return p
    gz = p + '.gz'
    if os.path.exists(gz):
        return gz
    raise FileNotFoundError(name)


def load_csv_fast(path):
    """Same format as backtest.load_csv but ~4x faster (no regex strptime)."""
    import csv
    import datetime
    bars = []
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, 'rt', newline='') as f:
        for row in csv.DictReader(f):
            s = row['datetime_utc']
            dt = datetime.datetime(int(s[0:4]), int(s[5:7]), int(s[8:10]),
                                   int(s[11:13]), int(s[14:16]), int(s[17:19]), tzinfo=UTC)
            bars.append({'dt': dt, 'o': float(row['open']), 'h': float(row['high']),
                         'l': float(row['low']), 'c': float(row['close'])})
    return bars


def yearly_table(trades):
    import datetime
    from collections import defaultdict
    by_year = defaultdict(list)
    for t in trades:
        by_year[t['dt'].year].append(t)
    rows = []
    for y in sorted(by_year):
        s = stats(by_year[y])
        if s:
            rows.append((y, s))
    return rows


def baseline(bars, inds, cfg, trials=10):
    """Random-direction entries with the same TP/SL/session as cfg."""
    from bisect import bisect_left
    _, atr, _, _, _ = inds
    labels = [b['dt'] for b in bars]
    wins, pfs = [], []
    s0, s1 = cfg['session_start'], cfg['session_end']
    tp_m, sl_m = cfg['tp_mult'], cfg['sl_mult']
    for trial in range(trials):
        rng = random.Random(9000 + trial)
        trades = []
        i = 220
        while i < len(bars):
            b = bars[i]
            a = atr[i]
            if a is None:
                i += 1
                continue
            hour = b['dt'].hour + b['dt'].minute / 60.0
            if not (s0 <= hour < s1):
                i += 1
                continue
            d = rng.choice([1, -1])
            entry = b['c'] + d * SPREAD / 2.0
            tp = entry + d * tp_m * a
            sl = entry - d * sl_m * a
            ex = None
            for j in range(i + 1, len(bars)):
                bb = bars[j]
                hit_sl = (bb['l'] <= sl) if d > 0 else (bb['h'] >= sl)
                hit_tp = (bb['h'] >= tp) if d > 0 else (bb['l'] <= tp)
                if hit_sl and hit_tp:
                    ex = sl
                elif hit_tp:
                    ex = tp
                elif hit_sl:
                    ex = sl
                if ex is not None:
                    trades.append({'pnl': d * (ex - entry) * DOLLARS_PER_LOT})
                    i = j + 1
                    break
            else:
                i += 1
        s = stats(trades)
        if s:
            wins.append(s['win%'])
            pfs.append(min(s['pf'], 99.0))
    return (st.mean(wins), st.mean(pfs)) if wins else (float('nan'), float('nan'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--coarse', action='store_true',
                    help='skip 5-min exit resolution (much faster, harsher)')
    ap.add_argument('--configs', default=None)
    args = ap.parse_args()

    import datetime
    bars = load_csv_fast(resolve_data('xauusd_m10_20y.csv'))
    print(f'M10 20y bars: {len(bars)}  {bars[0]["dt"]} .. {bars[-1]["dt"]}', flush=True)
    inds = compute_indicators(bars)
    bars5 = m5idx = None
    if not args.coarse:
        try:
            bars5 = load_csv_fast(resolve_data('xauusd_m5_20y.csv'))
            m5idx = {b['dt']: k for k, b in enumerate(bars5)}
            print(f'M5 20y bars: {len(bars5)} (5-min exit resolution ON)', flush=True)
        except (FileNotFoundError, MemoryError) as e:
            print(f'5m data unavailable ({e}); coarse fallback', flush=True)

    names = args.configs.split(',') if args.configs else list(CONFIGS)
    lines = ['# XauPulse — 20-year validation (Kaggle XAUUSD spot, 2004-06 .. 2026-01)',
             '',
             f'Bars: {len(bars)} M10 (UTC). Costs: ${SPREAD} round-turn spread, '
             f'${DOLLARS_PER_LOT} per $1 per lot. Exits: '
             f'{"5-min resolution, SL-first on same-bar touches" if bars5 else "coarse M10 bars, SL-first"}. '
             f'No news filter (20y of event dates not maintained).',
             '']

    for name in names:
        cfg = CONFIGS[name]
        trades = run_backtest(bars, cfg, inds, bars5, m5idx)
        s = stats(trades)
        print(f'\n=== {name} ===', flush=True)
        print('FULL:', fmt_stats(s), flush=True)
        lines.append(f'## {name} [{cfg_desc(cfg)}]')
        lines.append('')
        lines.append('| Window | n | Win% | PF | Net | MaxDD | avgW | avgL |')
        lines.append('|---|---|---|---|---|---|---|---|')
        lines.append(f'| 2004-06 .. 2026-01 | {s["n"]} | {s["win%"]:.1f} | {s["pf"]:.2f} | '
                     f'{s["net"]:+.0f} | {s["maxdd"]:.0f} | {s["avg_win"]:.1f} | {s["avg_loss"]:.1f} |')
        rows = yearly_table(trades)
        for y, ys in rows:
            lines.append(f'| {y} | {ys["n"]} | {ys["win%"]:.1f} | {ys["pf"]:.2f} | '
                         f'{ys["net"]:+.0f} | {ys["maxdd"]:.0f} | {ys["avg_win"]:.1f} | {ys["avg_loss"]:.1f} |')
            print(f'  {y}: {fmt_stats(ys)}', flush=True)
        bwin, bpf = baseline(bars, inds, cfg)
        lines.append('')
        lines.append(f'Random-entry baseline (same TP/SL/session, 10 trials): win% {bwin:.1f}, PF {bpf:.2f}')
        lines.append('')
        print(f'  baseline: win% {bwin:.1f} PF {bpf:.2f}', flush=True)

    lines.append('---')
    lines.append('')
    lines.append('*Kaggle dataset: novandraanugrah/xauusd-gold-price-historical-data-2004-2024 '
                 '(spot XAUUSD, broker feed UTC+2/+3 with US DST). Conversion and methodology: '
                 'downloader/kaggle_download.py, analyzer/longterm.py.*')

    # M15 variant (coarse exit resolution; 5m resolution would be lookahead-biased for M15)
    try:
        b15 = load_csv_fast(resolve_data('xauusd_m15_20y.csv'))
        i15 = compute_indicators(b15)
        for name in ('pullback_07_21_tp03_sl20', 'pullback_lon08_13_tp03_sl25'):
            cfg = CONFIGS[name]
            t15 = run_backtest(b15, cfg, i15)
            s15 = stats(t15)
            print(f'\n=== M15 {name} ===', flush=True)
            print('FULL:', fmt_stats(s15), flush=True)
            lines.append(f'## M15 {name} [{cfg_desc(cfg)}]  (coarse exit resolution)')
            lines.append('')
            lines.append(f'n={s15["n"]}  win%={s15["win%"]:.1f}  PF={s15["pf"]:.2f}  '
                         f'net=${s15["net"]:+.0f}  maxDD=${s15["maxdd"]:.0f}')
            for y, ys in yearly_table(t15):
                lines.append(f'- {y}: n={ys["n"]} win%={ys["win%"]:.1f} PF={ys["pf"]:.2f} net=${ys["net"]:+.0f}')
            lines.append('')
    except FileNotFoundError:
        pass

    os.makedirs(REPORTS, exist_ok=True)
    with open(os.path.join(REPORTS, 'longterm.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('\nwrote reports/longterm.md')


if __name__ == '__main__':
    main()
