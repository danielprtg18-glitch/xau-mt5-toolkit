#!/usr/bin/env python3
"""Download the Kaggle XAUUSD historical dataset (2004-2024, actually through
2026-01) and convert its 5-minute bars into UTC-aligned M5/M10/M15 CSVs for the
XauPulse toolkit.

Dataset: https://www.kaggle.com/datasets/novandraanugrah/xauusd-gold-price-historical-data-2004-2024

Timezone handling: the feed is broker server time, UTC+2 in winter / UTC+3 in
summer, switching on the *US* DST schedule (verified by matching FOMC/CPI/NFP
release spikes and by the COMEX daily break falling on 00:00-01:00 local in
both seasons). Timestamps are shifted to UTC before bucketing, so M10/M15 bars
are aligned to the UTC epoch grid like the GC=F data.

Usage:
    python downloader/kaggle_download.py --outdir data
"""
import argparse
import csv
import datetime
import io
import os
import sys
import urllib.request
import zipfile

KAGGLE_URL = ('https://www.kaggle.com/api/v1/datasets/download/'
              'novandraanugrah/xauusd-gold-price-historical-data-2004-2024')
UTC = datetime.timezone.utc


def us_dst_range(year):
    """(second Sunday of March, first Sunday of November) — US DST bounds."""
    d = datetime.date(year, 3, 1)
    start = d + datetime.timedelta(days=(6 - d.weekday()) % 7 + 7)
    d = datetime.date(year, 11, 1)
    end = d + datetime.timedelta(days=(6 - d.weekday()) % 7)
    return start, end


def to_utc(local_dt):
    start, end = us_dst_range(local_dt.year)
    off = 3 if start <= local_dt.date() < end else 2
    # aware-UTC: aggregate() calls .timestamp() which misreads naive datetimes
    # as machine-local time (UTC+8 here), shifting bucket keys by 8h
    return (local_dt - datetime.timedelta(hours=off)).replace(tzinfo=UTC)


def read_5m(zip_path):
    with zipfile.ZipFile(zip_path) as zf:
        with zf.open('XAU_5m_data.csv') as raw:
            reader = csv.DictReader(io.TextIOWrapper(raw, encoding='utf-8'), delimiter=';')
            for row in reader:
                dt = datetime.datetime.strptime(row['Date'], '%Y.%m.%d %H:%M')
                yield {'dt': to_utc(dt), 'o': float(row['Open']), 'h': float(row['High']),
                       'l': float(row['Low']), 'c': float(row['Close'])}


def aggregate(bars5, minutes):
    """Group UTC 5m bars into epoch-aligned buckets (M10: 2 bars, M15: 3)."""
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


def write_csv(path, bars):
    with open(path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['datetime_utc', 'open', 'high', 'low', 'close'])
        for b in bars:
            w.writerow([b['dt'].strftime('%Y-%m-%d %H:%M:%S'),
                        f"{b['o']:.2f}", f"{b['h']:.2f}", f"{b['l']:.2f}", f"{b['c']:.2f}"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--outdir', default='data')
    ap.add_argument('--zip', default=None, help='path to an already-downloaded zip')
    args = ap.parse_args()

    zip_path = args.zip
    if zip_path is None:
        zip_path = os.path.join(args.outdir, 'xau_kaggle.zip')
        if not os.path.exists(zip_path):
            print(f'downloading {KAGGLE_URL} ...', flush=True)
            req = urllib.request.Request(KAGGLE_URL, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=300) as r, open(zip_path, 'wb') as f:
                f.write(r.read())
            print(f'downloaded -> {zip_path}', flush=True)

    os.makedirs(args.outdir, exist_ok=True)
    bars5, bad = [], 0
    n = 0
    for b in read_5m(zip_path):
        n += 1
        if b['h'] < b['l'] or b['h'] < b['o'] or b['h'] < b['c'] or b['l'] > b['o'] or b['l'] > b['c'] or b['h'] <= 0:
            bad += 1
            continue
        bars5.append(b)
    bars5.sort(key=lambda b: b['dt'])
    print(f'5m bars: {n} (rejected {bad}), UTC range {bars5[0]["dt"]} .. {bars5[-1]["dt"]}')

    write_csv(os.path.join(args.outdir, 'xauusd_m5_20y.csv'), bars5)
    write_csv(os.path.join(args.outdir, 'xauusd_m10_20y.csv'), aggregate(bars5, 10))
    write_csv(os.path.join(args.outdir, 'xauusd_m15_20y.csv'), aggregate(bars5, 15))
    print('wrote xauusd_m5_20y.csv, xauusd_m10_20y.csv, xauusd_m15_20y.csv')


if __name__ == '__main__':
    main()
