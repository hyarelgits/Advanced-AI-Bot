"""90-minute NIFTY/WTI paper-trading analysis engine.

Reads existing PostgreSQL Candle rows. Computes technical trend and an
illustrative CALL/PUT paper scenario with TP1, TP2 and strict SL.
It never sends orders, claims a live price, or invents missing candles.

Run: python3 analysis_engine.py --asset nifty
     python3 analysis_engine.py --asset wti
FastAPI can import analyze_market(asset) to obtain a JSON-serializable dict.
"""

import argparse
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import select

load_dotenv(override=True)
from database import SessionLocal, Candle  # noqa: E402: database may use .env

# --------------------------- PAPER SETTINGS ---------------------------
ANALYSIS_MINUTES = 90       # Most recent 90 completed one-minute candles.
HORIZON_MINUTES = 10        # Paper scenario expires after ten minutes.
TP1_POINTS = 25.0          # NIFTY underlying points; experimental.
TP2_POINTS = 50.0
STOP_POINTS = 20.0         # Strict stop-loss measured from reference entry.
MAX_CANDLE_AGE_SECONDS = 120
MIN_VALID_BARS = 60        # Enough history for technical calculations.
SUPPORTED_ASSETS = ("nifty", "wti")


def _result(asset, status, reason, **extra):
    """Consistent output for success and missing/stale-data cases."""
    return {"asset": asset, "mode": "PAPER_ONLY", "status": status,
            "reason": reason, **extra}


def _rsi(close, period=14):
    """Wilder-smoothed RSI using only historical closing prices."""
    change = close.diff()
    gain = change.clip(lower=0).ewm(alpha=1 / period, adjust=False,
                                    min_periods=period).mean()
    loss = (-change.clip(upper=0)).ewm(alpha=1 / period, adjust=False,
                                       min_periods=period).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - 100 / (1 + rs)
    rsi = rsi.mask((loss == 0) & (gain > 0), 100)
    rsi = rsi.mask((loss == 0) & (gain == 0), 50)
    return rsi


def _atr(frame, period=14):
    """Average true range, in underlying price points."""
    previous_close = frame.close.shift(1)
    true_range = pd.concat([
        frame.high - frame.low,
        (frame.high - previous_close).abs(),
        (frame.low - previous_close).abs(),
    ], axis=1).max(axis=1)
    return true_range.rolling(period, min_periods=period).mean()


def _load_candles(asset):
    """Read OHLC without modifying existing PostgreSQL records."""
    with SessionLocal() as db:
        rows = db.scalars(
            select(Candle).where(Candle.asset == asset)
            .order_by(Candle.start_time.desc()).limit(200)
        ).all()
    if not rows:
        return pd.DataFrame()
    records = [{"time": r.start_time, "open": float(r.open),
                "high": float(r.high), "low": float(r.low),
                "close": float(r.close)} for r in reversed(rows)]
    df = pd.DataFrame(records)
    df["time"] = pd.to_datetime(df["time"], utc=True)
    df = df.drop_duplicates("time", keep="last").set_index("time").sort_index()
    # Discard malformed OHLC rows, rather than quietly using them.
    ohlc = df[["open", "high", "low", "close"]]
    valid = (np.isfinite(ohlc).all(axis=1) & (ohlc > 0).all(axis=1)
             & (df.high >= ohlc.max(axis=1))
             & (df.low <= ohlc.min(axis=1)))
    return df.loc[valid].copy()


def analyze_market(asset="nifty"):
    """Return a 90-minute directional assessment and a paper scenario.

    Trend and candidate bias can be shown on delayed data, but such a scenario
    is explicitly marked NON-ACTIONABLE. No order or simulated fill occurs.
    """
    asset = asset.strip().lower()
    if asset not in SUPPORTED_ASSETS:
        raise ValueError(f"Unsupported asset: {asset}")

    frame = _load_candles(asset)
    if frame.empty:
        return _result(asset, "NO_DATA", "No candles stored in PostgreSQL")

    now = pd.Timestamp.now(tz="UTC")
    # Yahoo 1m timestamps denote the bar's opening. Exclude forming bars.
    frame = frame.loc[frame.index + pd.Timedelta(minutes=1) <= now]
    if len(frame) < MIN_VALID_BARS:
        return _result(asset, "INSUFFICIENT_DATA",
                       f"Need at least {MIN_VALID_BARS} completed candles",
                       available_candles=len(frame))

    # Select only the latest 90-minute time window, not 90 arbitrarily spaced rows.
    window_start = frame.index[-1] - pd.Timedelta(minutes=ANALYSIS_MINUTES - 1)
    recent = frame.loc[frame.index >= window_start].tail(ANALYSIS_MINUTES)
    if len(recent) < MIN_VALID_BARS:
        return _result(asset, "INSUFFICIENT_DATA", "Too few bars in the last 90-minute window",
                       available_candles=len(recent))

    # Prevent mixed 1m/15m candles from masquerading as continuous history.
    gaps = recent.index.to_series().diff().dropna()
    continuous = bool(gaps.eq(pd.Timedelta(minutes=1)).all())

    close = recent.close
    ema9 = close.ewm(span=9, adjust=False, min_periods=9).mean()
    ema21 = close.ewm(span=21, adjust=False, min_periods=21).mean()
    rsi = _rsi(close, 14)
    macd = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    macd_signal = macd.ewm(span=9, adjust=False).mean()
    histogram = macd - macd_signal
    atr = _atr(recent, 14)

    # Use only available, historical indicators; avoid ML accuracy claims.
    metrics = [ema9.iloc[-1], ema21.iloc[-1], rsi.iloc[-1],
               histogram.iloc[-1], atr.iloc[-1]]
    if not all(np.isfinite(v) for v in metrics):
        return _result(asset, "INSUFFICIENT_DATA", "Technical indicators unavailable")

    price = float(close.iloc[-1])
    bullish_votes = int(ema9.iloc[-1] > ema21.iloc[-1])
    bullish_votes += int(rsi.iloc[-1] > 50)
    bullish_votes += int(histogram.iloc[-1] > 0)
    bullish_votes += int(price > float(close.iloc[-min(11, len(close))]))
    bearish_votes = 4 - bullish_votes
    # Show a directional bias even when confirmation is weak.
    if bullish_votes > bearish_votes:
        trend, bias, direction = "BULLISH", "CALL", 1
    elif bearish_votes > bullish_votes:
        trend, bias, direction = "BEARISH", "PUT", -1
    else:
        trend = "SIDEWAYS / MIXED"
        bias = "CALL" if float(ema9.iloc[-1]) >= float(ema21.iloc[-1]) else "PUT"
        direction = 1 if bias == "CALL" else -1

    candle_end = recent.index[-1] + pd.Timedelta(minutes=1)
    age_seconds = (now - candle_end).total_seconds()
    fresh = 0 <= age_seconds <= MAX_CANDLE_AGE_SECONDS
    confirmed = max(bullish_votes, bearish_votes) >= 3
    data_status = "FRESH" if fresh and continuous else ("GAPPED" if not continuous else "DELAYED")
    status = "PAPER_CANDIDATE" if fresh and continuous and confirmed else "RESEARCH_ONLY"

    # These are hypothetical UNDERLYING levels, not option premium quotes.
    levels = {"reference_entry": round(price, 2),
              "tp1": round(price + direction * TP1_POINTS, 2),
              "tp2": round(price + direction * TP2_POINTS, 2),
              "strict_sl": round(price - direction * STOP_POINTS, 2),
              "risk_points": STOP_POINTS,
              "reward_points_tp1": TP1_POINTS,
              "reward_points_tp2": TP2_POINTS,
              "gross_rr_tp1": round(TP1_POINTS / STOP_POINTS, 2),
              "gross_rr_tp2": round(TP2_POINTS / STOP_POINTS, 2)}

    return _result(
        asset, status,
        "Momentum confirmation and fresh candles" if status == "PAPER_CANDIDATE"
        else "Directional research scenario only; data or confirmation insufficient",
        analyzed_at_utc=datetime.now(timezone.utc).isoformat(),
        last_candle_utc=recent.index[-1].isoformat(),
        candle_age_seconds=round(max(age_seconds, 0), 1),
        data_status=data_status,
        analysis_window_minutes=ANALYSIS_MINUTES,
        available_window_bars=len(recent),
        trend=trend,
        directional_bias=bias,
        paper_signal=bias if status == "PAPER_CANDIDATE" else "WAIT",
        bullish_votes=bullish_votes,
        bearish_votes=bearish_votes,
        horizon_minutes=HORIZON_MINUTES,
        indicators={"ema9": round(float(ema9.iloc[-1]), 2),
                    "ema21": round(float(ema21.iloc[-1]), 2),
                    "rsi14": round(float(rsi.iloc[-1]), 2),
                    "macd_histogram": round(float(histogram.iloc[-1]), 4),
                    "atr14_points": round(float(atr.iloc[-1]), 2)},
        hypothetical_levels=levels,
        warning="Paper research only; 10-minute target hits and stop-loss outcomes have not been backtested."
    )


def main():
    parser = argparse.ArgumentParser(description="90-minute paper-trading analysis")
    parser.add_argument("--asset", choices=SUPPORTED_ASSETS, default="nifty")
    args = parser.parse_args()
    print(json.dumps(analyze_market(args.asset), indent=2))


if __name__ == "__main__":
    main()


====



Step 2: Check syntax
cd ~/Advanced-AI-Bot/backend
source venv/bin/activate
 
python3 -m py_compile analysis_engine.py
Step 3: Analyze NIFTY
python3 analysis_engine.py --asset nifty
Step 4: Analyze WTI
python3 analysis_engine.py --asset wti
Example output

The following is illustrative, not a current market prediction.

Market Trend     : BULLISH
Directional Bias : CALL
 
Reference Entry  : 25450
TP1              : 25475
TP2              : 25500
Strict SL        : 25430
 
Analysis Window  : 90 minutes
Prediction Window: 10 minutes
Mode             : PAPER_ONLY

The actual script returns structured JSON containing these values and its data-quality status.

What changed?

Instead of returning only WAIT, the engine can report:

Market trend: BULLISH, BEARISH or SIDEWAYS
Directional bias: CALL or PUT
Hypothetical TP1, TP2 and SL
Data status: FRESH, DELAYED or GAPPED
Paper signal: Confirmed candidate or WAIT

It does not force a confirmed trade when market data is stale.

Next step

Run:

python3 analysis_engine.py --asset nifty

The file passed Python syntax validation, but has not yet been tested against your actual PostgreSQL data.

Once the analysis output works, the next step is connecting analyze_market() to your existing FastAPI main.py.







