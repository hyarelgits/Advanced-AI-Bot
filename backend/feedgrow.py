Groww's official SDK supports live index streaming through GrowwFeed, including NIFTY and SENSEX.
groww

Step 1: Back up your existing file
Run in your Ubuntu terminal:



cd ~/Advanced-AI-Bot/backend


cp feed.py feed_dhan_backup.py
Step 2: Install Groww SDK
Your virtual environment is already active.



python3 -m pip install growwapi
Verify:



python3 -c "from growwapi import GrowwAPI, GrowwFeed; print('Groww SDK installed successfully')"
Step 3: Replace the complete feed.py

nano feed.py


# ==========================================================
# GROWW LIVE MARKET DATA FEED
# Purpose:
# 1. Connect to Groww
# 2. Receive live NIFTY / SENSEX index values
# 3. Check timestamps
# 4. Save ticks into PostgreSQL
# 5. Build 15-minute candles
# 6. Never place real orders
# ==========================================================

# Read credentials from Ubuntu environment variables
import os

# Work with UTC dates and times
from datetime import datetime, timezone

# Access the Groww Trading API
from growwapi import GrowwAPI, GrowwFeed

# Query PostgreSQL
from sqlalchemy import select

# Import our existing database functions and tables
from database import (
    initialize,
    SessionLocal,
    Tick,
    Candle
)

# Import shared project settings
from config import CANDLE_MINUTES, MAX_AGE_SECONDS


# STEP A: READ GROWW CONFIGURATION

# Read API access token securely
ACCESS_TOKEN = os.getenv("GROWW_ACCESS_TOKEN", "").strip()

# Choose which market to monitor
ASSET = os.getenv("MARKET_ASSET", "nifty").lower()

# Official Groww index identifiers
INDEX_CONFIG = {
    "nifty": {
        "exchange": "NSE",
        "segment": "CASH",
        "exchange_token": "NIFTY"
    },
    "sensex": {
        "exchange": "BSE",
        "segment": "CASH",
        "exchange_token": "1"
    }
}

# Check whether the access token exists
if not ACCESS_TOKEN:
    raise SystemExit("GROWW_ACCESS_TOKEN is missing")

# Check whether the selected market is supported
if ASSET not in INDEX_CONFIG:
    raise SystemExit(
        "This feed currently supports nifty and sensex"
    )


# STEP B: CONNECT TO POSTGRESQL

# Create database tables if they do not exist
initialize()


# STEP C: CONNECT TO GROWW

# Authenticate with Groww
groww = GrowwAPI(ACCESS_TOKEN)

# Create the live market feed
feed = GrowwFeed(groww)

# Get the selected instrument configuration
instrument = INDEX_CONFIG[ASSET]

# Create the subscription list
instruments_list = [instrument]

# Remember the latest processed market update
last_event_ms = None


# STEP D: PROCESS LIVE MARKET UPDATES

def on_data_received(meta):

    # Allow the function to update the previous timestamp
    global last_event_ms

    # Record when Python receives this callback
    received_time = datetime.now(timezone.utc)

    # Retrieve the latest index data
    data = feed.get_index_value()

    # Extract the selected index
    index_data = (
        data
        .get(instrument["exchange"], {})
        .get(instrument["segment"], {})
        .get(instrument["exchange_token"])
    )

    # Ignore packets without the selected index
    if not index_data:
        return

    # Extract the index value and timestamp
    try:
        price = float(index_data["value"])

        event_ms = int(index_data["tsInMillis"])

    except (KeyError, TypeError, ValueError):
        print("WAIT: Invalid market data")
        return

    # Reject invalid prices
    if price <= 0:
        print("WAIT: Invalid index value")
        return

    # Prevent processing the same market update twice
    if last_event_ms is not None:

        if event_ms <= last_event_ms:
            return

    # Convert Groww's millisecond timestamp into UTC
    event_time = datetime.fromtimestamp(
        event_ms / 1000,
        tz=timezone.utc
    )

    # Calculate the reported age of market data
    age_seconds = (
        received_time - event_time
    ).total_seconds()

    # Reject data that appears too old or incorrectly timed
    if age_seconds < -1 or age_seconds > MAX_AGE_SECONDS:

        print(
            f"WAIT: Data freshness check failed: "
            f"{age_seconds:.3f} seconds"
        )

        return

    # Record the accepted event timestamp
    last_event_ms = event_ms

    # Calculate the start of the current 15-minute candle
    candle_start = event_time.replace(
        minute=(
            event_time.minute // CANDLE_MINUTES
        ) * CANDLE_MINUTES,
        second=0,
        microsecond=0
    )

    # STEP E: SAVE MARKET DATA

    # Open PostgreSQL connection
    with SessionLocal() as db:

        # Store the actual received market update
        db.add(
            Tick(
                asset=ASSET,
                price=price,
                event_time=event_time,
                received_time=received_time,
                age_ms=age_seconds * 1000
            )
        )

        # Check whether this candle already exists
        candle = db.scalar(
            select(Candle).where(
                Candle.asset == ASSET,
                Candle.start_time == candle_start
            )
        )

        # If this is the first update, create a candle
        if candle is None:

            db.add(
                Candle(
                    asset=ASSET,
                    start_time=candle_start,
                    open=price,
                    high=price,
                    low=price,
                    close=price,
                    ticks=1
                )
            )

        # Otherwise update the existing candle
        else:

            # Update the highest value
            candle.high = max(candle.high, price)

            # Update the lowest value
            candle.low = min(candle.low, price)

            # Update the latest value
            candle.close = price

            # Increase the received-update count
            candle.ticks += 1

        # Save changes permanently
        db.commit()

    # STEP F: DISPLAY RECEIVED DATA

    print(
        f"Market: {ASSET.upper()} | "
        f"Price: {price} | "
        f"Event: {event_time.isoformat()} | "
        f"Received: {received_time.isoformat()} | "
        f"Reported age: {age_seconds * 1000:.1f} ms",
        flush=True
    )


# STEP G: SUBSCRIBE TO LIVE DATA

print(f"Connecting to Groww live feed for {ASSET.upper()}")

# Subscribe to the selected index
feed.subscribe_index_value(
    instruments_list,
    on_data_received=on_data_received
)

# Keep receiving updates until stopped
try:
    feed.consume()

except KeyboardInterrupt:
    print("Groww feed stopped by user")



    =========

    print("Groww feed stopped by user")
Note: This is a first integration version based on Groww's documented index-feed interface. It has not yet been tested with your account. The callback and timestamp handling must be verified against actual received packets.

Step 4: Save the file
Inside Nano:

Press Ctrl + O.
Press Enter.
Press Ctrl + X.
Step 5: Configure Groww credentials
You need an active Groww Trading API subscription and access token.

In your Ubuntu terminal:



read -r -s -p "Groww Access Token: " GROWW_ACCESS_TOKEN


printf '\n'


export GROWW_ACCESS_TOKEN
Select NIFTY:



export MARKET_ASSET=nifty
Do not share your access token.

Step 6: Run the new feed


python3 feed.py
The program will attempt to connect to Groww and receive live NIFTY values.

Step 7: Verify PostgreSQL
Open another terminal:



cd ~/Advanced-AI-Bot
Run:



docker compose exec postgres psql -U marketbot -d marketbot -c "SELECT asset, price, event_time, received_time, age_ms FROM ticks ORDER BY id DESC LIMIT 5;"
 
This should display records once valid market updates have been received.

Important technical points
The tsInMillis field is a timestamp supplied by Groww.
groww
Comparing it with your VM's receipt time measures reported data age, not pure network latency.
The feed can still experience disconnections, delays or missing updates.
This starter stores each update synchronously, which is not optimized for very high-frequency trading.
The resulting candles are built from received updates, so missing updates can affect OHLC accuracy.
My recommendation
First make NIFTY live data work through Groww.

Once NIFTY prices and timestamps are verified, we can extend the feed to SENSEX and supported commodity contracts.

Your existing PostgreSQL, FastAPI, machine-learning and React components can continue using the same database tables.







    

