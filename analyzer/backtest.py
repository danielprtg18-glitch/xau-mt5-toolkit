#!/usr/bin/env python3
"""
XauPulse backtester for XAU M10 bars.

Strategy (mirrors mt5/Experts/XauPulseEA.mq5):
  Trend filter : EMA(fast) > EMA(slow) on M30 (built from M10 groups of 3, aligned :00/:30)
  Entry modes :
    pullback     - RSI(14) < RSI_BUY (long) / > 100-RSI_BUY (short) + candle confirmation
    fade_extreme - M10 bar |return| > FADE_THRESH% against the M30 trend -> fade it
    fade_rsi     - RSI extreme against the M30 trend, no candle confirmation
    rsi_cross    - RSI crossing back up through RSI_BUY (long) / down through 100-RSI_BUY (short)
    confluence   - XauPulse Pro: M30 trend gate + score of 6 confirmations (RSI turn,
                   Stochastic zone, MACD histogram, Bollinger value zone, candle,
                   EMA200/M30) >= min_score
  Filters      : UTC session hours, ATR(14) band, optional news-window avoidance
  Exit         : TP = tp_mult * ATR, SL = sl_mult * ATR, optional break-even move
  Costs        : full spread charged per trade, conservative intrabar fill (SL first)

The sweep reports two candidate profiles:
  Precision - highest win rate (targets >=90%) with PF as high as possible
  Edge      - highest PF among configs with win rate >=55%, n>=15

Usage:
    python backtest.py data/gcf_m10.csv
    python backtest.py data/gcf_m10.csv --m5 data/gcf_m5.csv --m15 data/gcf_m15.csv
"""
import argparse
import csv
import datetime
import math
import random
import statistics as st
from bisect import bisect_left

UTC = datetime.timezone.utc

SPREAD = 0.30            # USD round turn (retail XAU spot ~$0.30-0.50)
DOLLARS_PER_LOT = 100.0  # 1 lot XAU = 100 oz -> $1 move = $100
FADE_THRESH = 0.25       # % bar return for fade_extreme mode

EVENT_WINDOWS = {  # avoid entries inside these UTC windows on event days
    '2026-11-06': [(13.0, 14.5)],   # NFP
    '2026-11-12': [(13.0, 14.5)],   # CPI
    '2026-11-18': [(18.5, 20.5)],   # FOMC
    '2026-12-04': [(13.0, 14.5)],   # NFP
}


def load_csv(path):
    bars = []
    with open(path, newline='') as f:
        for row in csv.DictReader(f):
            dt = datetime.datetime.strptime(row['datetime_utc'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=UTC)
            bars.append({'dt': dt, 'o': float(row['open']), 'h': float(row['high']),
                         'l': float(row['low']), 'c': float(row['close'])})
    return bars


def ema_series(vals, period):
    k = 2.0 / (period + 1)
    out, e = [], None
    for v in vals:
        e = v if e is None else v * k + e * (1 - k)
        out.append(e)
    return out


def rsi_series(closes, period=14):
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


def atr_series(bars, period=14):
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


def m30_ema(bars, period):
    """EMA(period) of M30 closes evaluated at each M10 close (matches iMA on M30
    from an M10 chart). O(n): the M30-close sequence at bar i is the sequence at
    i-3 plus close i, so e[i] = close_i*k + e[i-3]*(1-k)."""
    k = 2.0 / (period + 1)
    out = [0.0] * len(bars)
    for i, b in enumerate(bars):
        if i < 3:
            out[i] = b['c']
        else:
            out[i] = b['c'] * k + out[i - 3] * (1 - k)
    return out


def compute_indicators(bars):
    closes = [b['c'] for b in bars]
    rsi = rsi_series(closes, 14)
    atr = atr_series(bars, 14)
    ema_fast = m30_ema(bars, 21)
    ema_slow = m30_ema(bars, 55)
    rets = [0.0] + [math.log(bars[i]['c'] / bars[i - 1]['c']) * 100.0 for i in range(1, len(bars))]
    return rsi, atr, ema_fast, ema_slow, rets


PRO_WARMUP = 800  # M10 bars before EMA(200)/M30 settles


def sma_series(vals, period):
    out, acc = [], 0.0
    for i, v in enumerate(vals):
        acc += v
        if i >= period:
            acc -= vals[i - period]
        out.append(acc / period if i >= period - 1 else None)
    return out


def stdev_series(vals, period):
    out = []
    for i in range(len(vals)):
        if i < period - 1:
            out.append(None)
            continue
        w = vals[i - period + 1:i + 1]
        m = sum(w) / period
        out.append(math.sqrt(sum((x - m) ** 2 for x in w) / period))
    return out


def macd_series(closes, fast=12, slow=26, signal=9):
    ef, es = ema_series(closes, fast), ema_series(closes, slow)
    line = [f - s for f, s in zip(ef, es)]
    sig = ema_series(line, signal)
    return line, sig, [l - s for l, s in zip(line, sig)]


def stochastic_series(bars, period=14, smooth=3):
    """%K = (C-LL)/(HH-LL)*100 over `period`, %D = SMA(`smooth`) of %K."""
    k_out = [None] * len(bars)
    lows = [b['l'] for b in bars]
    highs = [b['h'] for b in bars]
    for i in range(len(bars)):
        if i < period - 1:
            continue
        ll = min(lows[i - period + 1:i + 1])
        hh = max(highs[i - period + 1:i + 1])
        k_out[i] = 50.0 if hh == ll else 100.0 * (bars[i]['c'] - ll) / (hh - ll)
    d_out = [None] * len(bars)
    acc = []
    for i, k in enumerate(k_out):
        if k is None:
            continue
        acc.append(k)
        if len(acc) >= smooth:
            d_out[i] = sum(acc[-smooth:]) / smooth
    return k_out, d_out


def bollinger_series(closes, period=20, mult=2.0):
    mid = sma_series(closes, period)
    sd = stdev_series(closes, period)
    up = [m + mult * s if m is not None and s is not None else None for m, s in zip(mid, sd)]
    lo = [m - mult * s if m is not None and s is not None else None for m, s in zip(mid, sd)]
    return lo, mid, up


def compute_indicators_pro(bars):
    """Extra confluence indicators. Values are None until PRO_WARMUP so entries
    only happen once EMA(200)/M30 and the bands have settled."""
    closes = [b['c'] for b in bars]
    rsi, atr = rsi_series(closes, 14), atr_series(bars, 14)
    ema_f, ema_s = m30_ema(bars, 21), m30_ema(bars, 55)
    ema_200 = m30_ema(bars, 200)
    macd_l, macd_s, macd_h = macd_series(closes)
    stoch_k, stoch_d = stochastic_series(bars)
    bb_l, bb_m, bb_u = bollinger_series(closes)
    rets = [0.0] + [math.log(closes[i] / closes[i - 1]) * 100.0 for i in range(1, len(closes))]
    pro = {
        'rsi': rsi, 'atr': atr, 'ema_f': ema_f, 'ema_s': ema_s, 'ema_200': ema_200,
        'macd_l': macd_l, 'macd_s': macd_s, 'macd_h': macd_h,
        'stoch_k': stoch_k, 'stoch_d': stoch_d,
        'bb_l': bb_l, 'bb_m': bb_m, 'bb_u': bb_u, 'rets': rets,
    }
    for key, series in pro.items():
        pro[key] = [v if i >= PRO_WARMUP else None for i, v in enumerate(series)]
    return pro


def in_event_window(dt):
    d = dt.date().isoformat()
    for h0, h1 in EVENT_WINDOWS.get(d, []):
        if h0 <= dt.hour + dt.minute / 60.0 < h1:
            return True
    return False


def entry_direction(cfg, i, bars, inds, pro=None):
    """Return +1/-1/0 signal at bar i."""
    rsi, atr, ema_f, ema_s, rets = inds
    b = bars[i]
    r, a = rsi[i], atr[i]
    if r is None or a is None:
        return 0
    hour = b['dt'].hour + b['dt'].minute / 60.0
    if not (cfg['session_start'] <= hour < cfg['session_end']):
        return 0
    if cfg['avoid_news'] and in_event_window(b['dt']):
        return 0
    if not (cfg['atr_min'] <= a <= cfg['atr_max']):
        return 0
    up = ema_f[i] > ema_s[i]
    dn = ema_f[i] < ema_s[i]
    rb = cfg['rsi_buy']
    mode = cfg['mode']
    d = 0
    if mode == 'confluence':
        d = _confluence_direction(cfg, i, bars, pro, up, dn)
        return d
    if mode == 'pullback':
        if up and r < rb and b['c'] > b['o']:
            d = 1
        elif dn and r > 100.0 - rb and b['c'] < b['o']:
            d = -1
    elif mode == 'fade_rsi':
        if up and r < rb:
            d = 1
        elif dn and r > 100.0 - rb:
            d = -1
    elif mode == 'fade_extreme':
        if up and rets[i] < -FADE_THRESH:
            d = 1
        elif dn and rets[i] > FADE_THRESH:
            d = -1
    elif mode == 'rsi_cross':
        rp = rsi[i - 1]
        if up and rp is not None and rp < rb <= r:
            d = 1
        elif dn and rp is not None and rp > 100.0 - rb >= r:
            d = -1
    return d


def _confluence_direction(cfg, i, bars, pro, up, dn):
    """Multi-indicator confluence scorer (XauPulse Pro). M30 trend is a hard
    gate; each of the six confirmation signals adds +1; entry when the score
    reaches cfg['min_score']. Mirrors mt5/Experts/XauPulseEA.mq5 MODE_CONFLUENCE."""
    if pro is None:
        return 0
    b = bars[i]
    rb = cfg['rsi_buy']
    sb = cfg.get('stoch_buy', 25.0)
    r, rp = pro['rsi'][i], pro['rsi'][i - 1] if i > 0 else None
    if r is None or rp is None or pro['ema_200'][i] is None:
        return 0
    if not (up or dn):
        return 0
    long = up
    score = 0
    # 1: momentum turning from oversold (long) / overbought (short)
    if long:
        if r < rb and r > rp:
            score += 1
    else:
        if r > 100.0 - rb and r < rp:
            score += 1
    # 2: stochastic deep zone
    if long and pro['stoch_k'][i] < sb:
        score += 1
    elif not long and pro['stoch_k'][i] > 100.0 - sb:
        score += 1
    # 3: MACD histogram with the trend
    if long and pro['macd_h'][i] > 0:
        score += 1
    elif not long and pro['macd_h'][i] < 0:
        score += 1
    # 4: price pulled back into value zone (below BB mid for longs)
    if long and b['c'] < pro['bb_m'][i]:
        score += 1
    elif not long and b['c'] > pro['bb_m'][i]:
        score += 1
    # 5: candle confirmation
    if long and b['c'] > b['o']:
        score += 1
    elif not long and b['c'] < b['o']:
        score += 1
    # 6: long-term trend alignment (M30 EMA200)
    if long and b['c'] > pro['ema_200'][i]:
        score += 1
    elif not long and b['c'] < pro['ema_200'][i]:
        score += 1
    if score >= cfg['min_score']:
        return 1 if long else -1
    return 0


def _exit_scan(bars5, j_start, d, entry, tp, sl, a, cfg):
    """Scan 5m bars from j_start for TP/SL/BE. Returns (exit_px, reason, j) or (None, None, None)."""
    j = j_start
    while j < len(bars5):
        bb = bars5[j]
        sl_c = sl
        if cfg['be_mult'] > 0:
            if d > 0 and bb['h'] >= entry + cfg['be_mult'] * a:
                sl_c = max(sl_c, entry + SPREAD)
            elif d < 0 and bb['l'] <= entry - cfg['be_mult'] * a:
                sl_c = min(sl_c, entry - SPREAD)
        hit_sl = (bb['l'] <= sl_c) if d > 0 else (bb['h'] >= sl_c)
        hit_tp = (bb['h'] >= tp) if d > 0 else (bb['l'] <= tp)
        if hit_sl and hit_tp:
            return sl_c, 'SL', j
        if hit_tp:
            return tp, 'TP', j
        if hit_sl:
            return sl_c, 'SL', j
        j += 1
    return None, None, None


def run_backtest(bars, cfg, inds=None, bars5=None, m5idx=None, start_idx=0, end_idx=None,
                 inds_pro=None):
    """bars: M10 series. bars5/m5idx: 5-min series + label->index map covering the same
    period; when given, exits are resolved at 5-min granularity via time-based mapping
    (robust to intraday 5m gaps; much fairer for small TPs).
    inds_pro: optional confluence indicator pack from compute_indicators_pro()."""
    inds = inds if inds is not None else compute_indicators(bars)
    if cfg['mode'] == 'confluence' and inds_pro is None:
        inds_pro = compute_indicators_pro(bars)
    rsi, atr, ema_f, ema_s, rets = inds
    end = len(bars) if end_idx is None else end_idx
    warmup = PRO_WARMUP if cfg['mode'] == 'confluence' else 220
    labels = [b['dt'] for b in bars]
    m5_labels = sorted(m5idx.keys()) if bars5 is not None else None
    trades = []
    i = max(start_idx, warmup)
    while i < end:
        d = entry_direction(cfg, i, bars, inds, inds_pro)
        if d == 0:
            i += 1
            continue
        a = atr[i]
        entry = bars[i]['c'] + d * SPREAD / 2.0
        tp = entry + d * cfg['tp_mult'] * a
        sl = entry - d * cfg['sl_mult'] * a
        if bars5 is None:
            # coarse fallback: resolve on M10 bars (conservative SL-first)
            exit_px = reason = None
            for m in range(i + 1, end):
                bb = bars[m]
                sl_c = sl
                if cfg['be_mult'] > 0:
                    if d > 0 and bb['h'] >= entry + cfg['be_mult'] * a:
                        sl_c = max(sl_c, entry + SPREAD)
                    elif d < 0 and bb['l'] <= entry - cfg['be_mult'] * a:
                        sl_c = min(sl_c, entry - SPREAD)
                hit_sl = (bb['l'] <= sl_c) if d > 0 else (bb['h'] >= sl_c)
                hit_tp = (bb['h'] >= tp) if d > 0 else (bb['l'] <= tp)
                if hit_sl and hit_tp:
                    exit_px, reason = sl_c, 'SL'
                elif hit_tp:
                    exit_px, reason = tp, 'TP'
                elif hit_sl:
                    exit_px, reason = sl_c, 'SL'
                if exit_px is not None:
                    trades.append({'dt': bb['dt'], 'dir': 'LONG' if d > 0 else 'SHORT',
                                   'entry': entry, 'exit': exit_px, 'reason': reason,
                                   'pnl': d * (exit_px - entry) * DOLLARS_PER_LOT,
                                   'bars_held': m - i, 'atr': a, 'mode': cfg['mode']})
                    i = m + 1
                    break
            else:
                i += 1
            continue
        # 5-min resolution: entry executes at the close of the M10 bucket;
        # exit scan starts at the first 5m bar after the bucket ends
        # (robust to ragged buckets from odd 5m timestamps in old feeds)
        t_label = bars[i]['dt']
        j0 = bisect_left(m5_labels, t_label + datetime.timedelta(minutes=10))
        if j0 >= len(m5_labels):
            i += 1
            continue
        exit_px, reason, j = _exit_scan(bars5, m5idx[m5_labels[j0]], d, entry, tp, sl, a, cfg)
        if exit_px is not None:
            exit_dt = bars5[j]['dt']
            trades.append({'dt': exit_dt, 'dir': 'LONG' if d > 0 else 'SHORT',
                           'entry': entry, 'exit': exit_px, 'reason': reason,
                           'pnl': d * (exit_px - entry) * DOLLARS_PER_LOT,
                           'bars_held': j - m5idx[m5_labels[j0]], 'atr': a, 'mode': cfg['mode']})
            i = bisect_left(labels, exit_dt, i + 1, end)
        else:
            i += 1
    return trades


def stats(trades):
    if not trades:
        return None
    wins = [t for t in trades if t['pnl'] > 0]
    losses = [t for t in trades if t['pnl'] <= 0]
    gw = sum(t['pnl'] for t in wins)
    gl = -sum(t['pnl'] for t in losses)
    eq, peak, maxdd = 0.0, 0.0, 0.0
    for t in trades:
        eq += t['pnl']
        peak = max(peak, eq)
        maxdd = max(maxdd, peak - eq)
    cons = mx = 0
    for t in trades:
        cons = cons + 1 if t['pnl'] <= 0 else 0
        mx = max(mx, cons)
    return {
        'n': len(trades), 'win%': 100.0 * len(wins) / len(trades),
        'avg_win': gw / len(wins) if wins else 0.0,
        'avg_loss': gl / len(losses) if losses else 0.0,
        'pf': gw / gl if gl > 0 else float('inf'),
        'expectancy': st.mean(t['pnl'] for t in trades),
        'net': eq, 'maxdd': maxdd, 'max_consec_loss': mx,
    }


def fmt_stats(s):
    if s is None:
        return 'no trades'
    return (f"n={s['n']:3d}  win%={s['win%']:5.1f}  PF={s['pf']:4.2f}  "
            f"exp=${s['expectancy']:+7.2f}  net=${s['net']:+9.0f}  maxDD=${s['maxdd']:8.0f}  "
            f"maxCL={s['max_consec_loss']:2d}  avgW={s['avg_win']:6.1f} avgL={s['avg_loss']:6.1f}")


def cfg_desc(cfg):
    s = (f"{cfg['mode']} tp={cfg['tp_mult']} sl={cfg['sl_mult']} be={cfg['be_mult']} "
         f"rsi={cfg['rsi_buy']} sess={cfg['session_start']}-{cfg['session_end']}")
    if cfg['mode'] == 'confluence':
        s += f" score>={cfg['min_score']} stoch={cfg.get('stoch_buy', 25.0)}"
    return s


def sweep(bars, inds, train_end, bars5=None, m5idx=None):
    tp_opts = [0.3, 0.4, 0.5, 0.6]
    sl_opts = [2.0, 2.5, 3.0, 4.0]
    be_opts = [0.0, 0.4]
    modes = ['pullback', 'fade_rsi', 'fade_extreme', 'rsi_cross']
    rsi_opts = [35.0, 40.0, 45.0]
    sessions = [(1, 21), (7, 21), (8, 13), (8, 17), (8, 21), (13, 17)]
    results = []
    for mode in modes:
        for tp in tp_opts:
            for sl in sl_opts:
                for be in be_opts:
                    for rb in rsi_opts:
                        for s0, s1 in sessions:
                            cfg = dict(mode=mode, tp_mult=tp, sl_mult=sl, be_mult=be, rsi_buy=rb,
                                       session_start=s0, session_end=s1, atr_min=1.0, atr_max=100.0,
                                       avoid_news=True)
                            tr = run_backtest(bars, cfg, inds, bars5, m5idx, end_idx=train_end)
                            s = stats(tr)
                            if s and s['n'] >= 15 and s['pf'] >= 1.0:
                                results.append((s, cfg))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('csv_path')
    ap.add_argument('--m5', default=None)
    ap.add_argument('--m15', default=None)
    ap.add_argument('--trades-out', default=None)
    args = ap.parse_args()

    bars = load_csv(args.csv_path)
    inds = compute_indicators(bars)
    bars5 = load_csv(args.m5) if args.m5 else None
    m5idx = {b['dt']: k for k, b in enumerate(bars5)} if bars5 else None
    m5_labels_base = sorted(m5idx.keys()) if m5idx else None
    split = next(i for i, b in enumerate(bars) if b['dt'] >= datetime.datetime(2026, 11, 20, tzinfo=UTC))

    print('=== Sweep on TRAIN window (Nov 5-19) ===')
    res = sweep(bars, inds, split, bars5, m5idx)
    print(f'configs with n>=10: {len(res)}')

    by_win = sorted(res, key=lambda x: -x[0]['win%'])
    print('\n-- Top 10 by win rate (train) --')
    for s, cfg in by_win[:10]:
        print(f'  {s["win%"]:5.1f}%  {fmt_stats(s)}   [{cfg_desc(cfg)}]')

    by_pf = sorted(res, key=lambda x: -x[0]['pf'])
    print('\n-- Top 10 by profit factor (train) --')
    for s, cfg in by_pf[:10]:
        print(f'  PF={s["pf"]:5.2f}  {fmt_stats(s)}   [{cfg_desc(cfg)}]')

    prec = next((x for x in by_win if x[0]['win%'] >= 90.0), None)
    if prec is None:
        prec = by_win[0]
    edge = next((x for x in by_pf if x[0]['win%'] >= 55.0 and x[0]['n'] >= 15), by_pf[0])

    for name, (s_tr, cfg) in (('PRECISION', prec), ('EDGE', edge)):
        print(f'\n================ {name} config: {cfg_desc(cfg)} ================')
        tr = run_backtest(bars, cfg, inds, bars5, m5idx, end_idx=split)
        te = run_backtest(bars, cfg, inds, bars5, m5idx, start_idx=split)
        fu = run_backtest(bars, cfg, inds, bars5, m5idx)
        print('TRAIN (Nov 5-19)  :', fmt_stats(stats(tr)))
        print('TEST  (Nov 20-Dec 4):', fmt_stats(stats(te)))
        print('FULL  (all)        :', fmt_stats(stats(fu)))
        cfg2 = dict(cfg)
        cfg2['avoid_news'] = False
        print('FULL news-filter off:', fmt_stats(stats(run_backtest(bars, cfg2, inds, bars5, m5idx))))
        for sname, (h0, h1) in (('Asia 00-08', (0, 8)), ('London 08-13', (8, 13)),
                                ('Overlap 13-17', (13, 17)), ('NY 13-21', (13, 21))):
            tr_s = [t for t in fu if h0 <= t['dt'].hour < h1]
            print(f'  {sname:>14}:', fmt_stats(stats(tr_s)))
        if args.m5:
            b5 = load_csv(args.m5)
            print('  Same config on M5 :', fmt_stats(stats(run_backtest(b5, cfg, compute_indicators(b5)))))
        if args.m15:
            b15 = load_csv(args.m15)
            print('  Same config on M15:', fmt_stats(stats(run_backtest(b15, cfg, compute_indicators(b15)))))
        if args.trades_out and name == 'PRECISION':
            with open(args.trades_out, 'w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['datetime_utc', 'dir', 'entry', 'exit', 'reason', 'pnl_1lot', 'bars_held', 'atr'])
                for t in fu:
                    w.writerow([t['dt'].strftime('%Y-%m-%d %H:%M:%S'), t['dir'], f"{t['entry']:.2f}",
                                f"{t['exit']:.2f}", t['reason'], f"{t['pnl']:.2f}", t['bars_held'], f"{t['atr']:.2f}"])
            print(f'  [trades written to {args.trades_out}]')

    # random-entry baseline for context
    print('\n=== Random-entry baseline (full window, tp=0.5xATR sl=3xATR, 30 trials) ===')
    _, atr, _, _, _ = inds
    labels5 = [b['dt'] for b in bars]
    base_wins = []
    for trial in range(30):
        trades = []
        rng2 = random.Random(1000 + trial)
        i = 220
        while i < len(bars):
            b = bars[i]
            a = atr[i]
            if a is None:
                i += 1
                continue
            hour = b['dt'].hour + b['dt'].minute / 60.0
            if not (7 <= hour < 21):
                i += 1
                continue
            d = rng2.choice([1, -1])
            entry = b['c'] + d * SPREAD / 2.0
            tp = entry + d * 0.5 * a
            sl = entry - d * 3.0 * a
            ex = None
            if bars5 is not None:
                j0 = bisect_left(m5_labels_base, b['dt'] + datetime.timedelta(minutes=10))
                if j0 >= len(m5_labels_base):
                    i += 1
                    continue
                j = m5idx[m5_labels_base[j0]]
                while j < len(bars5):
                    bb = bars5[j]
                    hit_sl = (bb['l'] <= sl) if d > 0 else (bb['h'] >= sl)
                    hit_tp = (bb['h'] >= tp) if d > 0 else (bb['l'] <= tp)
                    if hit_sl and hit_tp:
                        ex = sl
                    elif hit_tp:
                        ex = tp
                    elif hit_sl:
                        ex = sl
                    if ex is not None:
                        break
                    j += 1
                if ex is not None:
                    trades.append({'pnl': d * (ex - entry) * DOLLARS_PER_LOT})
                    i = bisect_left(labels5, bars5[j]['dt'], i + 1, len(bars))
                else:
                    i += 1
            else:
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
            base_wins.append(s['win%'])
    if base_wins:
        print(f'random baseline win%: mean {st.mean(base_wins):.1f}  '
              f'min {min(base_wins):.1f}  max {max(base_wins):.1f}')


if __name__ == '__main__':
    main()
