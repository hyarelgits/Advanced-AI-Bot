"""
DhanHQ WebSocket -> PostgreSQL market-data pipeline.

READ-ONLY:
This program receives market data.
It does not place trading orders.
"""

# ============================================================
# STEP 1: IMPORT LIBRARIES
# ============================================================

import os  # Reads environment variables.

import logging  # Displays application logs.

from datetime import datetime, timezone  # Handles UTC timestamps.

import pandas as pd  # Parses exchange timestamps.

from dotenv import load_dotenv  # Loads credentials from .env.

from sqlalchemy import select  # Queries PostgreSQL.

from dhanhq import DhanContext, MarketFeed  # Dhan market-feed SDK.

from database import initialize, SessionLocal, Tick, Candle  # Database models.

from config import CANDLE_MINUTES, MAX_AGE_SECONDS  # Feed configuration.


# ============================================================
# STEP 2: CONFIGURE LOGGING
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("dhan_feed")


# ============================================================
# STEP 3: LOAD ENVIRONMENT VARIABLES
# ============================================================

load_dotenv()  # Loads values from the .env file.

CLIENT_ID = os.getenv("DHAN_CLIENT_ID", "").strip()

TOKEN = os.getenv("DHAN_ACCESS_TOKEN", "").strip()

ASSET = os.getenv("MARKET_ASSET", "nifty").strip().lower()

SECURITY_ID = os.getenv("DHAN_SECURITY_ID", "").strip()

SEGMENT = os.getenv("DHAN_SEGMENT", "IDX").strip().upper()


# ============================================================
# STEP 4: VALIDATE CONFIGURATION
# ============================================================

# Stop if required credentials or instrument ID are missing.
if not CLIENT_ID or not TOKEN or not SECURITY_ID:
    raise SystemExit(
        "Missing DHAN_CLIENT_ID, DHAN_ACCESS_TOKEN "
        "or DHAN_SECURITY_ID in .env"
    )

# Reject example credentials.
if CLIENT_ID in ("YOUR_CLIENT_ID", "YOUR_ACTUAL_CLIENT_ID"):
    raise SystemExit("Replace the example Dhan Client ID.")

if TOKEN in ("YOUR_NEW_ACCESS_TOKEN", "YOUR_ACTUAL_TOKEN"):
    raise SystemExit("Replace the example Dhan access token.")

# Validate the configured market.
if ASSET not in ("nifty", "sensex", "wti", "natural_gas"):
    raise SystemExit("Invalid MARKET_ASSET.")

# Verify the SDK contains the selected exchange segment.
if not hasattr(MarketFeed, SEGMENT):
    raise SystemExit(f"Invalid DHAN_SEGMENT: {SEGMENT}")

# Verify candle duration.
if int(CANDLE_MINUTES) <= 0:
    raise SystemExit("CANDLE_MINUTES must be positive.")

# Verify the maximum acceptable data age.
if float(MAX_AGE_SECONDS) <= 0:
    raise SystemExit("MAX_AGE_SECONDS must be positive.")


# ============================================================
# STEP 5: INITIALIZE POSTGRESQL
# ============================================================

initialize()  # Creates missing database tables.

logger.info("PostgreSQL initialization completed.")


# ============================================================
# STEP 6: CREATE DHAN CONTEXT
# ============================================================

# Prepare Dhan API authentication.
context = DhanContext(
    CLIENT_ID,
    TOKEN
)

# Resolve the exchange segment.
exchange_segment = getattr(MarketFeed, SEGMENT)

# Subscribe to one market instrument in ticker mode.
instruments = [
    (
        exchange_segment,
        SECURITY_ID,
        MarketFeed.Ticker
    )
]

logger.info(
    "Configured asset=%s security_id=%s segment=%s",
    ASSET,
    SECURITY_ID,
    SEGMENT
)


# ============================================================
# STEP 7: TRACK THE MOST RECENT MARKET EVENT
# ============================================================

last_event = None


# ============================================================
# STEP 8: CREATE DATABASE MODEL HELPER
# ============================================================

def make_model(model, values):

    # Read the model's database column names.
    columns = {
        column.name
        for column in model.__table__.columns
    }

    # Identify fields missing from the model definition.
    unknown = set(values) - columns

    # Stop if the supplied fields do not match the model.
    if unknown:
        raise ValueError(
            f"{model.__name__} does not contain columns: "
            f"{sorted(unknown)}"
        )

    # Return a new SQLAlchemy model object.
    return model(**values)


# ============================================================
# STEP 9: WEBSOCKET CONNECTED CALLBACK
# ============================================================

def on_connect(*args):

    # Display connection confirmation.
    logger.info("Dhan WebSocket connected.")

    # Display the requested instrument subscription.
    logger.info(
        "Subscription requested: %s | %s | %s",
        ASSET,
        SECURITY_ID,
        SEGMENT
    )


# ============================================================
# STEP 10: WEBSOCKET ERROR CALLBACK
# ============================================================

def on_error(*args):

    # Report errors without exposing credentials.
    logger.error(
        "Dhan WebSocket reported an error. "
        "Inspect SDK diagnostics locally."
    )


# ============================================================
# STEP 11: WEBSOCKET CLOSED CALLBACK
# ============================================================

def on_close(*args):

    # Display disconnection information.
    logger.warning("Dhan WebSocket connection closed.")


# ============================================================
# STEP 12: RECEIVE AND PROCESS MARKET TICKS
# ============================================================

def on_message(instance, message):

    # Access the most recent exchange timestamp.
    global last_event

    # Ignore messages that are not dictionaries.
    if not isinstance(message, dict):
        return

    # Ignore messages without market prices.
    if message.get("LTP") is None:
        return

    # Record when Python received the message.
    received = datetime.now(timezone.utc)

    try:

        # Convert the last traded price into a float.
        price = float(message["LTP"])

        # Reject invalid prices.
        if not 0 < price < float("inf"):
            return

        # Read the exchange-reported timestamp.
        raw_timestamp = message.get("LTT")

        # Ignore messages without timestamps.
        if raw_timestamp is None:
            logger.warning("Tick has no exchange timestamp.")
            return

        # Parse the exchange timestamp.
        stamp = pd.Timestamp(raw_timestamp)

        # Ignore invalid timestamps.
        if pd.isna(stamp):
            return

        # Reject timestamps without timezone information.
        if stamp.tzinfo is None:
            logger.warning(
                "Tick timestamp has no timezone. Skipping."
            )
            return

        # Convert the exchange timestamp into UTC.
        event_time = stamp.tz_convert("UTC").to_pydatetime()

        # Calculate data age in seconds.
        age = (received - event_time).total_seconds()

        # Ignore excessively old market data.
        if age > float(MAX_AGE_SECONDS):
            logger.warning(
                "Stale market tick ignored. Age=%.2fs",
                age
            )
            return

        # Ignore significantly future-dated events.
        if age < -5:
            logger.warning("Future-dated market tick ignored.")
            return

        # Ignore older out-of-order events.
        if last_event is not None and event_time < last_event:
            logger.warning("Out-of-order tick ignored.")
            return

        # Calculate the candle start time.
        bucket = event_time.replace(
            minute=(
                event_time.minute // int(CANDLE_MINUTES)
            ) * int(CANDLE_MINUTES),
            second=0,
            microsecond=0
        )

        # Open a PostgreSQL database session.
        with SessionLocal() as db:

            # Begin a database transaction.
            with db.begin():

                # Create a tick record.
                tick = make_model(
                    Tick,
                    {
                        "asset": ASSET,
                        "event_time": event_time,
                        "received_at": received,
                        "price": price
                    }
                )

                # Add the tick to PostgreSQL.
                db.add(tick)

                # Find the candle for this interval.
                candle = db.scalar(
                    select(Candle).where(
                        Candle.asset == ASSET,
                        Candle.start_time == bucket
                    )
                )

                # Create a candle if this interval has none.
                if candle is None:

                    candle = make_model(
                        Candle,
                        {
                            "asset": ASSET,
                            "start_time": bucket,
                            "open": price,
                            "high": price,
                            "low": price,
                            "close": price,
                            "ticks": 1
                        }
                    )

                    # Insert the new candle.
                    db.add(candle)

                else:

                    # Update the highest price.
                    candle.high = max(candle.high, price)

                    # Update the lowest price.
                    candle.low = min(candle.low, price)

                    # Update the closing price.
                    candle.close = price

                    # Increase the tick count.
                    candle.ticks += 1

        # Remember the latest successfully stored event.
        last_event = event_time

        # Display the received tick.
        logger.info(
            "%s | %s | price=%.2f | age_ms=%.1f",
            ASSET,
            received.isoformat(),
            price,
            age * 1000
        )

    except Exception:

        # Display errors during market-data processing.
        logger.exception("Market tick processing failed.")


# ============================================================
# STEP 13: CREATE DHAN WEBSOCKET
# ============================================================

feed = MarketFeed(
    context,
    instruments,
    version="v2",
    on_connect=on_connect,
    on_message=on_message,
    on_close=on_close,
    on_error=on_error
)


# ============================================================
# STEP 14: START THE MARKET FEED
# ============================================================

logger.info("Connecting to DhanHQ live feed. READ-ONLY.")

logger.info("Press Ctrl+C to stop.")

try:

    # Start the WebSocket connection.
    feed.run_forever()

except KeyboardInterrupt:

    # Handle Ctrl+C.
    logger.info("Feed stopped by user.")

except Exception:

    # Report unexpected WebSocket failures.
    logger.exception("Dhan WebSocket execution failed.")

finally:

    # Close the WebSocket connection.
    try:
        feed.close_connection()

    except Exception:
        logger.exception("Error while closing WebSocket.")



==========================



1. Save feed.py.

2. Check Python syntax:

python3 -m py_compile feed.py

3. Start the feed:

python3 feed.py
Important notes
Your .env should contain DHAN_SEGMENT=IDX and the verified NIFTY Security ID.
The access token previously shown in your screenshots should be revoked and replaced.
Your database's Tick model must match the fields used above.
This implementation is designed for read-only market data. It does not place orders.
A successful WebSocket connection does not automatically mean that live ticks are arriving or being saved.



    ------------------------



    python3 -c "from dotenv import dotenv_values; v=dotenv_values('.env'); c=v.get('DHAN_CLIENT_ID',''); print('Client ID:', 'VALID FORMAT' if c and c not in ('YOUR_CLIENT_ID','YOUR_ACTUAL_CLIENT_ID') else 'PLACEHOLDER OR MISSING')"
