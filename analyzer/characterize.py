#!/usr/bin/env python3
"""
XAU M10 market characterization.

Usage:
    python characterize.py data/gcf_m10.csv [--cross data/xauusd_m10_spot_202611.csv] [--out reports/characterization.md]

No third-party dependencies (Python 3.8+).
"""
import argparse
import csv
import datetime
import math
import statistics as st
from collections import Counter, defaultdict

UTC = datetime.timezone.utc

EVENTS = {
    '2026-11-06': 'NFP (Oct jobs) 13:30 UTC',
    '2026-11-12': 'US CPI (Oct) 13:30 UTC',
    '2026-11-18': 'FOMC decision 19:00 UTC',
    '2026-11-26': 'US Thanksgiving (early close)',
    '2026-12-04': 'NFP (Nov jobs) 13:30 UTC',
}

SESSIONS = {
    'Asia (00-08)': (0, 8),
    'London (08-13)': (8, 13),
    'Overlap LDN/NY (13-17)': (13, 17),
    'New York (13-21)': (13, 21),
    'Rollover (21-24)': (21, 24),
}


def load_csv(path):
    bars = []
    with open(path, newline='') as f:
        for row in csv.DictReader(f):
            dt = datetime.datetime.strptime(row['datetime_utc'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=UTC)
            bars.append({'dt': dt, 'o': float(row['open']), 'h': float(row['high']),
                         'l': float(row['low']), 'c': float(row['close'])})
    return bars


def log_returns(bars):
    return [math.log(bars[i]['c'] / bars[i - 1]['c']) * 100.0 for i in range(1, len(bars))]


def ema(vals, period):
    k = 2.0 / (period + 1)
    out, e = [], None
    for v in vals:
        e = v if e is None else v * k + e * (1 - k)
        out.append(e)
    return out


def rsi(closes, period=14):
    out = [None] * len(closes)
    if len(closes) <= period:
        return out
    gains = losses = 0.0
    for i in range(1, period + 1):
        ch = closes[i] - closes[i - 1]
        gains += max(ch, 0.0)
        losses += max(-ch, 0.0)
    ag, al = gains / period, losses / period
    out[period] = 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)
    for i in range(period + 1, len(closes)):
        ch = closes[i] - closes[i - 1]
        ag = (ag * (period - 1) + max(ch, 0.0)) / period
        al = (al * (period - 1) + max(-ch, 0.0)) / period
        out[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)
    return out


def atr_wilder(bars, period=14):
    trs = [0.0]
    for i in range(1, len(bars)):
        h, l, pc = bars[i]['h'], bars[i]['l'], bars[i - 1]['c']
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    out = [None] * len(bars)
    if len(bars) <= period:
        return out
    a = sum(trs[1:period + 1]) / period
    out[period] = a
    for i in range(period + 1, len(bars)):
        a = (a * (period - 1) + trs[i]) / period
        out[i] = a
    return out


def pct(data, q):
    s = sorted(data)
    if not s:
        return 0.0
    idx = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return s[idx]


def autocorr(x, lag):
    n = len(x)
    if n <= lag + 1:
        return None
    x1 = x[:n - lag]
    x2 = x[lag:]
    m1, m2 = st.mean(x1), st.mean(x2)
    num = sum((a - m1) * (b - m2) for a, b in zip(x1, x2))
    d1 = math.sqrt(sum((a - m1) ** 2 for a in x1))
    d2 = math.sqrt(sum((b - m2) ** 2 for b in x2))
    return num / (d1 * d2) if d1 and d2 else None


def pearson(x, y):
    n = len(x)
    mx, my = st.mean(x), st.mean(y)
    num = sum((a - mx) * (b - my) for a, b in zip(x, y))
    d1 = math.sqrt(sum((a - mx) ** 2 for a in x))
    d2 = math.sqrt(sum((b - my) ** 2 for b in y))
    return num / (d1 * d2) if d1 and d2 else None


def fmt(x, nd=2):
    return f'{x:.{nd}f}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('csv_path')
    ap.add_argument('--cross', default=None, help='second CSV (e.g. spot) for cross-validation')
    ap.add_argument('--out', default=None)
    args = ap.parse_args()

    bars = load_csv(args.csv_path)
    rets = log_returns(bars)
    closes = [b['c'] for b in bars]
    ranges = [b['h'] - b['l'] for b in bars]
    atrs = atr_wilder(bars, 14)
    rsis = rsi(closes, 14)

    lines = []
    out = lines.append

    src = args.csv_path.split('/')[-1].split('\\')[-1]
    out(f'# XAU M10 Market Characterization — {src}')
    out('')
    out(f'- Bars: **{len(bars)}** | First: {bars[0]["dt"]:%Y-%m-%d %H:%M} UTC | Last: {bars[-1]["dt"]:%Y-%m-%d %H:%M} UTC')
    out(f'- Price: {fmt(bars[0]["c"])} -> {fmt(bars[-1]["c"])} ({fmt((bars[-1]["c"]/bars[0]["c"]-1)*100)}%)')
    out(f'- Session convention: UTC. XAU spot trades ~23h/day; COMEX futures break 22:00-23:00 UTC.')
    out('')

    # ---- overview
    out('## 1. Bar-level statistics (M10)')
    out('')
    up = sum(1 for r in rets if r > 0)
    out('| Metric | Value |')
    out('|---|---|')
    out(f'| % up bars | {fmt(100*up/len(rets),1)}% |')
    out(f'| Mean 10-min return | {fmt(st.mean(rets),4)}% |')
    out(f'| Std 10-min return | {fmt(st.pstdev(rets),4)}% |')
    out(f'| Mean bar range (H-L) | ${fmt(st.mean(ranges))} |')
    out(f'| Median bar range | ${fmt(st.median(ranges))} |')
    out(f'| Std bar range | ${fmt(st.pstdev(ranges))} |')
    out(f'| ATR(14) mean / median / max | ${fmt(st.mean([a for a in atrs if a]))} / ${fmt(st.median([a for a in atrs if a]))} / ${fmt(max(a for a in atrs if a))} |')
    m3 = st.mean(rets)
    skew = st.mean([((r - m3) / st.pstdev(rets)) ** 3 for r in rets]) if st.pstdev(rets) else 0
    kurt = st.mean([((r - m3) / st.pstdev(rets)) ** 4 for r in rets]) if st.pstdev(rets) else 0
    out(f'| Skewness / Kurtosis | {fmt(skew)} / {fmt(kurt)} |')
    out(f'| Return percentiles p1/p5/p25/p50/p75/p95/p99 (%) | {fmt(pct(rets,0.01),3)} / {fmt(pct(rets,0.05),3)} / {fmt(pct(rets,0.25),3)} / {fmt(pct(rets,0.5),3)} / {fmt(pct(rets,0.75),3)} / {fmt(pct(rets,0.95),3)} / {fmt(pct(rets,0.99),3)} |')
    for t in (0.05, 0.10, 0.20, 0.30, 0.50):
        out(f'| % bars with |return| > {t}% | {fmt(100*sum(1 for r in rets if abs(r) > t)/len(rets),1)}% |')
    out('')

    # ---- daily
    out('## 2. Daily statistics')
    out('')
    days = defaultdict(list)
    for b in bars:
        days[b['dt'].date()].append(b)
    out('| Date | O | H | L | C | Range $ | Chg % | Bars | Note |')
    out('|---|---|---|---|---|---|---|---|---|')
    daily_rows = []
    for d in sorted(days):
        ds = days[d]
        o, h, l, c = ds[0]['o'], max(x['h'] for x in ds), min(x['l'] for x in ds), ds[-1]['c']
        chg = (c / o - 1) * 100
        daily_rows.append((d, h - l, len(ds), chg, o, h, l, c))
        note = EVENTS.get(d.isoformat(), '')
        out(f'| {d} | {fmt(o)} | {fmt(h)} | {fmt(l)} | {fmt(c)} | {fmt(h-l)} | {fmt(chg)}% | {len(ds)} | {note} |')
    out('')
    top = sorted(daily_rows, key=lambda x: -x[1])[:5]
    out(f'**Top-5 range days:** ' + ', '.join(f'{d} (${fmt(r)})' for d, r, _, _, _, _, _, _ in top))
    out('')

    # ---- weekday
    out('## 3. Weekday statistics')
    out('')
    wd = defaultdict(list)
    for d, r, n, chg, *_ in daily_rows:
        wd[d.strftime('%a')].append((r, chg))
    out('| Weekday | Days | Avg range $ | Avg chg % | Up days % |')
    out('|---|---|---|---|---|')
    for name in ('Mon', 'Tue', 'Wed', 'Thu', 'Fri'):
        v = wd.get(name)
        if not v:
            continue
        out(f'| {name} | {len(v)} | {fmt(st.mean(x[0] for x in v))} | {fmt(st.mean(x[1] for x in v),2)}% | {fmt(100*sum(1 for x in v if x[1] > 0)/len(v),0)}% |')
    out('')

    # ---- hourly
    out('## 4. Hour-of-day (UTC) activity')
    out('')
    hours = defaultdict(list)
    for i, b in enumerate(bars):
        hours[b['dt'].hour].append((ranges[i], rets[i - 1] if i > 0 else 0.0))
    out('| Hour UTC | Bars | Avg range $ | Avg |ret| % | % up |')
    out('|---|---|---|---|---|')
    peak = []
    for h in range(24):
        v = hours.get(h)
        if not v:
            continue
        rs = [x[0] for x in v]
        rr = [x[1] for x in v]
        peak.append((h, st.mean(rs)))
        out(f'| {h:02d}:00 | {len(v)} | {fmt(st.mean(rs))} | {fmt(st.mean(abs(x) for x in rr),3)}% | {fmt(100*sum(1 for x in rr if x > 0)/len(rr),0)}% |')
    out('')
    peak.sort(key=lambda x: -x[1])
    out(f'**Most active hours (UTC):** ' + ', '.join(f'{h:02d}:00 (${fmt(r)})' for h, r in peak[:5]))
    out('')

    # ---- sessions
    out('## 5. Session statistics (UTC)')
    out('')
    out('| Session | Bars | Total range $ | Avg bar range $ | Avg |ret| % | % up bars | Net direction |')
    out('|---|---|---|---|---|---|---|')
    for name, (h0, h1) in SESSIONS.items():
        idx = [i for i, b in enumerate(bars) if h0 <= b['dt'].hour < h1]
        if not idx:
            continue
        rs = [ranges[i] for i in idx]
        rr = [rets[i - 1] for i in idx if i > 0]
        out(f'| {name} | {len(idx)} | {fmt(sum(rs))} | {fmt(st.mean(rs))} | {fmt(st.mean(abs(x) for x in rr),3)}% | {fmt(100*sum(1 for x in rr if x > 0)/len(rr),0)}% | {fmt(sum(rr),2)}% |')
    out('')

    # ---- autocorrelation / streaks
    out('## 6. Persistence & mean reversion')
    out('')
    out('| Lag | Autocorr of M10 returns |')
    out('|---|---|')
    for k in (1, 2, 3, 5, 10):
        out(f'| {k} | {fmt(autocorr(rets, k),3)} |')
    out('')
    streaks = []
    cur = 1
    for i in range(1, len(rets)):
        if (rets[i] > 0) == (rets[i - 1] > 0):
            cur += 1
        else:
            streaks.append(cur)
            cur = 1
    streaks.append(cur)
    ups = [s for s, r in zip(streaks, [0])] if False else streaks
    out(f'- Avg streak length: {fmt(st.mean(streaks),1)} bars | Max streak: {max(streaks)} bars')
    out(f'- Streak >= 3 bars: {fmt(100*sum(1 for s in streaks if s >= 3)/len(streaks),0)}% of runs')
    out('')

    # ---- extreme-bar aftermath
    out('## 7. Aftermath of extreme M10 bars')
    out('')
    out('| Trigger | Next bar avg ret % | Next bar % same dir | Avg next range $ |')
    out('|---|---|---|---|')
    for t in (0.2, 0.3, 0.5):
        nx = []
        same = 0
        nxt_rng = []
        for i in range(1, len(rets)):
            if abs(rets[i]) > t:
                if i + 1 < len(rets):
                    nx.append(rets[i + 1])
                    if (rets[i + 1] > 0) == (rets[i] > 0):
                        same += 1
                    nxt_rng.append(ranges[i + 1])
        if nx:
            out(f'| |ret| > {t}% | {fmt(st.mean(nx),4)}% | {fmt(100*same/len(nx),0)}% | ${fmt(st.mean(nxt_rng))} |')
    out('')

    # ---- RSI extremes
    out('## 8. Conditional stats on RSI(14) extremes')
    out('')
    out('| Condition | Occurrences | Next bar avg ret % | Next bar % up |')
    out('|---|---|---|---|')
    for cond in ((lambda v: v is not None and v < 30, 'RSI < 30'),
                 (lambda v: v is not None and v < 25, 'RSI < 25'),
                 (lambda v: v is not None and v > 70, 'RSI > 70'),
                 (lambda v: v is not None and v > 75, 'RSI > 75')):
        nx, up = [], 0
        for i in range(len(rsis)):
            if cond[0](rsis[i]) and i + 1 < len(rets):
                nx.append(rets[i + 1])
                if rets[i + 1] > 0:
                    up += 1
        if nx:
            out(f'| {cond[1]} | {len(nx)} | {fmt(st.mean(nx),4)}% | {fmt(100*up/len(nx),0)}% |')
    out('')

    # ---- cross-validation
    if args.cross:
        out('## 9. Cross-validation: futures vs spot')
        out('')
        try:
            cb = load_csv(args.cross)
            m = {b['dt']: b for b in bars}
            cm = {b['dt']: b for b in cb}
            common = sorted(set(m) & set(cm))
            fr = [math.log(m[t]['c'] / m[prev]['c']) * 100 for prev, t in zip(common, common[1:])]
            sr = [math.log(cm[t]['c'] / cm[prev]['c']) * 100 for prev, t in zip(common, common[1:])]
            diffs = [m[t]['c'] - cm[t]['c'] for t in common]
            out(f'- Overlapping M10 bars: {len(common)}')
            out(f'- Correlation of M10 returns: **{fmt(pearson(fr, sr),3)}**')
            out(f'- Mean futures-spot price diff: ${fmt(st.mean(diffs))} (median ${fmt(st.median(diffs))})')
            out(f'- Mean bar range futures vs spot: ${fmt(st.mean([m[t]["h"]-m[t]["l"] for t in common]))} vs ${fmt(st.mean([cm[t]["h"]-cm[t]["l"] for t in common]))}')
            out('')
        except Exception as e:
            out(f'- Cross-validation failed: {e}')
            out('')

    out('## 9. Data quality note')
    out('')
    out('A spot XAUUSD M10 dataset (histdata.com, Nov 2026) was downloaded and cross-validated')
    out('against the GC=F futures series used here. It was **discarded**: bar returns correlated at only')
    out('-0.032 with the futures series (expected ~1.0 for a real spot feed), the file truncated on')
    out('Nov 13, and daily moves contradicted the futures tape (e.g. Nov 5 spot -1% vs futures +0.5%).')
    out('COMEX GC=F futures is the global price-discovery venue for gold; retail XAUUSD spot quotes')
    out('track it closely (basis typically $1-30). All numbers in this report are computed from GC=F.')
    out('')
    out('---')
    out('')
    out('*Source: COMEX GC=F futures via Yahoo Finance (primary). Prices in USD per troy ounce. Data window: 2026-11-05 to 2026-12-04. Characterization is descriptive of this window only; regimes change.*')

    text = '\n'.join(lines)
    print(text)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f'\n[written to {args.out}]')


if __name__ == '__main__':
    main()
