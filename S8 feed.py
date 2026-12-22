Step 1: Open .env
In your Ubuntu terminal:



cd ~/Advanced-AI-Bot/backend
nano .env
Step 2: Add both markets
Keep your existing PostgreSQL and Dhan credentials unchanged.

Replace the single-market Yahoo settings with:

# Yahoo Finance configuration
MARKET_DATA_PROVIDER=yahoo

# NIFTY 50
NIFTY_SYMBOL=^NSEI
NIFTY_ASSET=nifty

# WTI Crude Oil
WTI_SYMBOL=CL=F
WTI_ASSET=wti

# Shared settings
YAHOO_INTERVAL=1m
YAHOO_PERIOD=1d
YAHOO_POLL_SECONDS=60



======

Step 3: Important change in feed.py

Your current feed.py reads:

ASSET = os.getenv("MARKET_ASSET", "nifty")
SYMBOL = os.getenv("YAHOO_SYMBOL", "^NSEI")


=========


# Configure multiple market instruments.
MARKETS = {
    os.getenv("NIFTY_ASSET", "nifty"): os.getenv(
        "NIFTY_SYMBOL", "^NSEI"
    ),
    os.getenv("WTI_ASSET", "wti"): os.getenv(
        "WTI_SYMBOL", "CL=F"
    )
}


=============


Step 4: Expected operation

After updating the complete feed logic, one command:

python3 feed.py

should collect both:

NIFTY 50 → Yahoo Finance → PostgreSQL
WTI Crude Oil → Yahoo Finance → PostgreSQL

Your database would distinguish them using:

asset = nifty
asset = wti
Step 5: Train models separately

Once enough candles have been collected:

python3 ml.py --asset nifty
python3 ml.py --asset wti
 

Important: The .env configuration above is ready, but your current feed.py still needs its download and storage functions updated before both markets will run together.
