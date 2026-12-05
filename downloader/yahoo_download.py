#!/usr/bin/env python3
"""Download COMEX gold futures (GC=F) 5-minute bars from Yahoo Finance and
aggregate them into M5/M10/M15 UTC-aligned CSVs for the XauPulse toolkit.

If an output CSV already exists, new bars are merged in (sorted by time, keyed
by datetime), so repeated runs extend history instead of overwriting it — this
is what the daily GitHub Actions workflow relies on.

Usage:
    python downloader/yahoo_download.py --start 2026-11-05 --end 2026-12-05 --outdir data
"""
import argparse
import csv
import datetime
import json
import os
import sys
import urllib.request

UTC = datetime.timezone.utc
API = 'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={p1}&period2={p2}&interval=5m'


def fetch_5m(symbol, start, end):
    p1 = int(datetime.datetime.fromisoformat(start).replace(tzinfo=UTC).timestamp())
    p2 = int(datetime.datetime.fromisoformat(end).replace(tzinfo=UTC).timestamp())
    url = API.format(sym=symbol, p1=p1, p2=p2)
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
    result = data['chart']['result'][0]
    ts = result.get('timestamp', [])
    quote = result['indicators']['quote'][0]
    bars = []
    for k, t in enumerate(ts):
        o, h, l, c = (quote['open'][k], quote['high'][k], quote['low'][k], quote['close'][k])
        if o is None or h is None or l is None or c is None:
            continue
        bars.append({'dt': datetime.datetime.fromtimestamp(t, UTC),
                     'o': o, 'h': h, 'l': l, 'c': c})
    return bars


def aggregate(bars5, minutes):
    """Aggregate 5m bars into minute-sized buckets aligned to the UTC epoch
    grid (M10: two bars, M15: three). Partial buckets keep the bars they have;
    empty buckets are skipped."""
    step = minutes * 60
    out, cur = [], None
    for b in bars5:
        key = int(b['dt'].timestamp()) // step * step
        if cur is None or cur['key'] != key:
            if cur is not None and cur['bars']:
                out.append(close_bucket(cur['key'], cur['bars']))
            cur = {'key': key, 'bars': []}
        cur['bars'].append(b)
    if cur is not None and cur['bars']:
        out.append(close_bucket(cur['key'], cur['bars']))
    return out


def close_bucket(key, bars):
    return {'dt': datetime.datetime.fromtimestamp(key, UTC),
            'o': bars[0]['o'],
            'h': max(b['h'] for b in bars),
            'l': min(b['l'] for b in bars),
            'c': bars[-1]['c']}


def merge_csv(path, bars):
    by_dt = {}
    if os.path.exists(path):
        with open(path, newline='') as f:
            for row in csv.DictReader(f):
                dt = datetime.datetime.strptime(row['datetime_utc'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=UTC)
                by_dt[dt] = {'o': float(row['open']), 'h': float(row['high']),
                             'l': float(row['low']), 'c': float(row['close'])}
    added = 0
    for b in bars:
        if b['dt'] not in by_dt:
            by_dt[b['dt']] = {'o': b['o'], 'h': b['h'], 'l': b['l'], 'c': b['c']}
            added += 1
    with open(path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['datetime_utc', 'open', 'high', 'low', 'close'])
        for dt in sorted(by_dt):
            b = by_dt[dt]
            w.writerow([dt.strftime('%Y-%m-%d %H:%M:%S'),
                        f"{b['o']:.2f}", f"{b['h']:.2f}", f"{b['l']:.2f}", f"{b['c']:.2f}"])
    return added


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--symbol', default='GC=F')
    ap.add_argument('--start', required=True, help='YYYY-MM-DD')
    ap.add_argument('--end', required=True, help='YYYY-MM-DD (inclusive)')
    ap.add_argument('--outdir', default='data')
    args = ap.parse_args()

    end_plus = (datetime.date.fromisoformat(args.end) + datetime.timedelta(days=1)).isoformat()
    bars5 = fetch_5m(args.symbol, args.start, end_plus)
    if not bars5:
        print('no bars returned', file=sys.stderr)
        sys.exit(1)
    os.makedirs(args.outdir, exist_ok=True)
    tf = args.symbol.replace('=', '').lower()
    n5 = merge_csv(os.path.join(args.outdir, f'{tf}_m5.csv'), bars5)
    n10 = merge_csv(os.path.join(args.outdir, f'{tf}_m10.csv'), aggregate(bars5, 10))
    n15 = merge_csv(os.path.join(args.outdir, f'{tf}_m15.csv'), aggregate(bars5, 15))
    print(f'{args.symbol} {args.start}..{args.end}: fetched {len(bars5)} 5m bars; '
          f'added m5={n5} m10={n10} m15={n15}')


if __name__ == '__main__':
    main()
