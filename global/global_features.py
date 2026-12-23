"""Point-in-time NIFTY/global features from PostgreSQL candles.
Missing/stale markets remain missing, never replaced with fake zero returns.
Historical backtesting must also account for provider publication delays.
"""
import pandas as pd
import numpy as np
from sqlalchemy import select
from dotenv import load_dotenv
load_dotenv(override=True)
from database import SessionLocal, Candle

ASSETS = ('nifty','wti','sp500','nasdaq100','dow','dax','ftse','cac40','usdinr','india_vix')


def load(asset, limit=50000):
    with SessionLocal() as db:
        rows = db.scalars(select(Candle).where(Candle.asset == asset)
                          .order_by(Candle.start_time.desc()).limit(limit)).all()
    if not rows:
        return pd.Series(dtype=float)
    s = pd.Series({pd.Timestamp(r.start_time, tz='UTC') if r.start_time.tzinfo is None
                   else pd.Timestamp(r.start_time).tz_convert('UTC'): float(r.close)
                   for r in rows}, dtype=float).sort_index()
    return s[s > 0]


def make_global_features(max_age_minutes=5):
    """Build NIFTY-indexed features using backward as-of joins only.

    The maximum age prevents carrying previous-session prices as current.
    Returns calculated at original source timestamps are carried to NIFTY
    timestamps only when recent. This is a research approximation: Yahoo's
    actual publication latency is not measured.
    """
    base = load('nifty')
    if base.empty:
        raise ValueError('No NIFTY candles in PostgreSQL')
    out = pd.DataFrame(index=base.index)
    out['nifty_close'] = base
    out['nifty_return_1'] = base.pct_change()
    out['nifty_return_5'] = base.pct_change(5)
    out['nifty_return_10'] = base.pct_change(10)
    for asset in ASSETS:
        if asset == 'nifty':
            continue
        series = load(asset)
        if len(series) < 12:
            continue
        source = pd.DataFrame({'time': series.index, f'{asset}_return_1': series.pct_change(),
                               f'{asset}_return_5': series.pct_change(5),
                               f'{asset}_return_10': series.pct_change(10)})
        source = source.dropna().sort_values('time')
        target = pd.DataFrame({'time': out.index})
        merged = pd.merge_asof(target, source, on='time', direction='backward',
                               tolerance=pd.Timedelta(minutes=max_age_minutes))
        merged.index = out.index
        for col in source.columns:
            if col != 'time':
                out[col] = merged[col]
    return out.replace([np.inf,-np.inf],np.nan)

if __name__ == '__main__':
    data = make_global_features()
    print('Rows:',len(data),'Columns:',list(data.columns))
    print('Complete rows:',len(data.dropna()))
    print(data.tail(3).to_string())
