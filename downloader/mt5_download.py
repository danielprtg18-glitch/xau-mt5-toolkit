#!/usr/bin/env python3
"""Export XAUUSD M1/M5/M10/M15 bars from a running MetaTrader 5 terminal.

Requires the `MetaTrader5` Python package (pip install MetaTrader5) and a
logged-in MT5 terminal. Bars are written as UTC CSVs in the same format the
analyzer expects, so you can validate the XauPulse presets against your own
broker's feed (spot) instead of the GC=F futures proxy.

Usage:
    python downloader/mt5_download.py --symbol XAUUSD --days 60 --outdir data
"""
import argparse
import csv
import datetime

UTC = datetime.timezone.utc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--symbol', default='XAUUSD')
    ap.add_argument('--days', type=int, default=60)
    ap.add_argument('--outdir', default='data')
    ap.add_argument('--timeframes', default='M5,M10,M15',
                    help='comma-separated MT5 timeframe codes')
    args = ap.parse_args()

    import MetaTrader5 as mt5
    if not mt5.initialize():
        print('MT5 initialize failed:', mt5.last_error(), flush=True)
        raise SystemExit(1)

    tf_map = {'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5,
              'M10': mt5.TIMEFRAME_M10, 'M15': mt5.TIMEFRAME_M15}
    now = datetime.datetime.now(UTC)
    start = now - datetime.timedelta(days=args.days)
    sym = args.symbol.lower()
    for tf_name in [t.strip().upper() for t in args.timeframes.split(',')]:
        tf = tf_map.get(tf_name)
        if tf is None:
            print(f'unsupported timeframe {tf_name}, skipped')
            continue
        rates = mt5.copy_rates_range(args.symbol, tf, start, now)
        if rates is None or len(rates) == 0:
            print(f'{args.symbol} {tf_name}: no data ({mt5.last_error()})')
            continue
        import os
        os.makedirs(args.outdir, exist_ok=True)
        path = f"{args.outdir}/{sym}_{tf_name.lower()}.csv"
        with open(path, 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['datetime_utc', 'open', 'high', 'low', 'close'])
            for r in rates:
                dt = datetime.datetime.fromtimestamp(r['time'], UTC)
                w.writerow([dt.strftime('%Y-%m-%d %H:%M:%S'),
                            f"{r['open']:.2f}", f"{r['high']:.2f}",
                            f"{r['low']:.2f}", f"{r['close']:.2f}"])
        print(f'{args.symbol} {tf_name}: {len(rates)} bars -> {path}')
    mt5.shutdown()


if __name__ == '__main__':
    main()
