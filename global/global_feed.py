"""Collect Yahoo Finance global-market OHLC candles into existing Candle table.
Run: python3 global_feed.py --period 5d --interval 1m
Does not place orders or replace the existing NIFTY/WTI collector.
"""
import argparse
import logging
import time
from datetime import datetime, timezone
import pandas as pd
import yfinance as yf
from dotenv import load_dotenv
from sqlalchemy import select
load_dotenv(override=True)
from database import SessionLocal, Candle, initialize

MARKETS = {
    'nifty': '^NSEI', 'wti': 'CL=F', 'sp500': '^GSPC',
    'nasdaq100': '^NDX', 'dow': '^DJI', 'dax': '^GDAXI',
    'ftse': '^FTSE', 'cac40': '^FCHI', 'usdinr': 'INR=X',
    'india_vix': '^INDIAVIX'
}
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger('global_feed')


def collect_one(asset, symbol, period, interval):
    data = yf.download(symbol, period=period, interval=interval,
                       progress=False, auto_adjust=False, threads=False)
    if data.empty:
        log.warning('%s: Yahoo returned no candles', asset)
        return 0
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = data.columns.get_level_values(0)
    if data.index.tz is None:
        log.warning('%s: timezone missing; skipping', asset)
        return 0
    data.index = data.index.tz_convert('UTC')
    data = data[~data.index.duplicated(keep='last')].sort_index()
    count = 0
    with SessionLocal() as db:
        for timestamp, row in data.iterrows():
            try:
                o, h, l, c = (float(row[k]) for k in ('Open','High','Low','Close'))
                if not all(pd.notna(v) and v > 0 for v in (o,h,l,c)) or h < max(o,l,c) or l > min(o,h,c):
                    continue
                stamp = timestamp.to_pydatetime()
                existing = db.scalar(select(Candle).where(Candle.asset == asset, Candle.start_time == stamp))
                if existing is None:
                    db.add(Candle(asset=asset, start_time=stamp, open=o, high=h, low=l, close=c, ticks=1))
                else:
                    existing.open, existing.high, existing.low, existing.close = o,h,l,c
                count += 1
            except (TypeError, ValueError, KeyError):
                continue
        db.commit()
    log.info('%s: processed %s bars, latest %s', asset, count, data.index[-1])
    return count


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--period', default='5d')
    p.add_argument('--interval', default='1m', choices=['1m','5m','15m','1h','1d'])
    p.add_argument('--repeat-seconds', type=int, default=0,
                   help='0=one collection cycle; positive=repeat')
    args = p.parse_args()
    if args.repeat_seconds < 0:
        p.error('--repeat-seconds cannot be negative')
    initialize()
    while True:
        for asset, symbol in MARKETS.items():
            try:
                collect_one(asset, symbol, args.period, args.interval)
            except Exception as exc:
                log.warning('%s collection failed: %s', asset, type(exc).__name__)
        if not args.repeat_seconds:
            break
        time.sleep(max(args.repeat_seconds, 60))

if __name__ == '__main__':
    main()
