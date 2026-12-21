# Advanced-AI-Bot
Complete Ubuntu Practical: Live Broker Data + PostgreSQL + Machine Learning + FastAPI + React
Purpose: Start with an empty Ubuntu VM, check prerequisites, install dependencies, receive real DhanHQ market data, store it, build 15-minute candles, train a simple ML model, measure its actual historical and forward directional accuracy, collect headline tone, and view results in React with TradingView Lightweight Charts.
What this project does NOT claim: 90% accuracy, nanosecond latency, profitable scalping, complete four-market feed access, or broker execution. This is a read-only paper research platform. The ML model predicts the next candle direction, not target-before-stop profit. News is descriptive context and is not yet used in training. The code is commented, but you should verify the broker SDK behavior and timestamp format in your own environment before relying on data.
BEFORE STEP 1: What you need
Ubuntu VM with internet access, ideally 4 GB+ RAM, 2 CPUs, and 10 GB free space.
A DhanHQ account, active API token and market-data entitlement. Never share tokens.
Verified instrument Security ID and SDK segment from https://dhanhq.co/docs/v2/instruments/ . Never guess index/contract IDs.
If WTI and natural gas mean US NYMEX contracts, DhanHQ is not a substitute for licensed CME market data. This project connects one authorized Dhan instrument at a time. Additional authorized feeds require separate adapters.
You can use Ubuntu Firefox for the dashboard. Browser on Windows may require port forwarding.
STEP 1: Download and extract the project
Download `live_scalping_platform.zip` to your Ubuntu home directory. Then in Ubuntu terminal, not the Python interpreter:
```bash
cd ~
unzip -o live_scalping_platform.zip
cd live_scalping_platform
ls
```
Expected folders: `backend`, `frontend`; files: `docker-compose.yml`, `check_prerequisites.sh`, `README.md`.
STEP 2: Check what is ALREADY installed (no changes)
```bash
sh check_prerequisites.sh
```
Check Python 3.10+, pip, venv, Node.js 20+, npm, Docker Compose, synchronized clock and network DNS. If all are present, do not reinstall them.
STEP 3: Install missing Ubuntu basics
```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip unzip curl ca-certificates git chrony
sudo systemctl enable --now chrony
chronyc tracking
timedatectl status
```
Important: Clock synchronization must work before interpreting timestamps. Broker last-trade timestamps may have only one-second precision. Event-time minus receipt-time is not pure network latency.
STEP 4: Install Docker only if missing
Follow the official Ubuntu Docker Engine + Compose plugin instructions:
https://docs.docker.com/engine/install/ubuntu/
Verify:
```bash
docker --version
docker compose version
sudo docker ps
```
Do not install Docker again if it already works.
STEP 5: Install Node.js only if missing/outdated
Install Node.js 20+ from https://nodejs.org/en/download . Then verify:
```bash
node --version
npm --version
```
STEP 6: Start PostgreSQL (Terminal 1)
```bash
cd ~/live_scalping_platform
sudo docker compose up -d postgres
sudo docker compose ps
sudo docker compose exec postgres pg_isready -U marketbot -d marketbot
```
Expected `accepting connections`. Database username/password in `docker-compose.yml` are for LOCAL DEVELOPMENT ONLY. Before any remote use, change them and update `DATABASE_URL` in `backend/config.py` or your environment. Database port binds to `127.0.0.1`.
STEP 7: Create Python environment (Terminal 2)
```bash
cd ~/live_scalping_platform/backend
python3 -m venv venv
source venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
python3 -c "from dhanhq import DhanContext, MarketFeed; print('DhanHQ SDK imported')"
python3 -c "from database import initialize; initialize(); print('Database tables created')"
```
This creates `ticks`, `candles`, `predictions`, and `news_snapshots` tables. Every Python file is provided in the ZIP with line comments.
STEP 8: Obtain Dhan credentials and the exact instrument ID
Use your own DhanHQ developer account. Check live-data access and token validity.
Feed documentation: https://dhanhq.co/docs/v2/live-market-feed/
Instrument master: https://dhanhq.co/docs/v2/instruments/
For the first test, choose only one verified instrument, ideally NIFTY 50 index if your account and SDK support that index feed. Confirm the correct segment. Do not reuse example stock IDs for NIFTY.
In Terminal 2, enter values interactively. The access token is hidden while typing:
```bash
read -r -p "Dhan Client ID: " DHAN_CLIENT_ID
read -r -s -p "Dhan Access Token: " DHAN_ACCESS_TOKEN
printf '\n'
read -r -p "Verified Dhan Security ID: " DHAN_SECURITY_ID
read -r -p "SDK Segment (IDX/NSE/BSE/MCX/NSE_FNO/BSE_FNO): " DHAN_SEGMENT
export DHAN_CLIENT_ID DHAN_ACCESS_TOKEN DHAN_SECURITY_ID DHAN_SEGMENT
export MARKET_ASSET=nifty
```
Never paste a real access token into chat, screenshots, shell history, source files or GitHub. Keep the terminal private. This sample uses environment variables only.
STEP 9: Start real Dhan WebSocket (Terminal 2)
```bash
cd ~/live_scalping_platform/backend
source venv/bin/activate
python3 feed.py
```
Expected: real LTP events with UTC receipt timestamps and reported event age, or a specific error. No synthetic ticks are created. No market open = no guarantee of new ticks. Press Ctrl+C to stop. For later steps, keep this terminal running.
If the SDK supplies a naive timestamp or missing `LTT`, the code intentionally rejects it. You must verify the timestamp's documented timezone and adapt the parser safely before using it. It is better to show WAIT than silently misinterpret a timestamp.
Scalability note: This beginner implementation commits every tick to PostgreSQL synchronously. That can become a bottleneck at high tick rates. A production version needs a queue, batching, reconnect/gap recovery and explicit clock/latency testing.
STEP 10: Verify PostgreSQL has REAL ticks (Terminal 3)
```bash
cd ~/live_scalping_platform
sudo docker compose exec postgres psql -U marketbot -d marketbot -c "SELECT asset, price, event_time, received_time, age_ms FROM ticks ORDER BY id DESC LIMIT 5;"
```
Check that rows reflect the same instrument and current market activity as your broker terminal. If empty, return to Step 9 and inspect errors.
STEP 11: Start FastAPI (Terminal 3)
```bash
cd ~/live_scalping_platform/backend
source venv/bin/activate
python3 -m uvicorn main:app --host 127.0.0.1 --port 8000
```
Keep running. Open inside Ubuntu Firefox:
http://localhost:8000/docs
http://localhost:8000/api/health
http://localhost:8000/api/status/nifty
http://localhost:8000/api/candles/nifty
The API reads only stored broker data; it never invents candles.
STEP 12: Install React and start the UI (Terminal 4)
```bash
cd ~/live_scalping_platform/frontend
npm install
npm run dev
```
Open http://localhost:5173 in Ubuntu Firefox. Select NIFTY. The chart appears only after real broker candles are collected. Other markets remain empty until you connect valid feeds for them.
STEP 13: Collect enough candles BEFORE training
The platform starts with no historical broker data. It builds 15-minute OHLC candles from received ticks. A minimum of 300 labeled completed candles is required by `ml.py`; for NIFTY this normally takes many trading sessions. Do not use made-up data or claim a trained model before this exists.
The data collector must run during trading sessions, with consistent coverage. Any missing sessions or partial candles must be investigated before model training. Historical Dhan candles can be added in a later validated import step, but they are not automatically loaded in this version.
Count candles:
```bash
cd ~/live_scalping_platform
sudo docker compose exec postgres psql -U marketbot -d marketbot -c "SELECT asset, COUNT(*) FROM candles GROUP BY asset;"
```
STEP 14: Train the ML model (Terminal 5, only after sufficient real data)
```bash
cd ~/live_scalping_platform/backend
source venv/bin/activate
python3 ml.py --asset nifty
```
`ml.py` trains a Random Forest classifier on 70% earlier data, validates on 15%, tests on 15% newest data, and prints accuracy plus majority-class baseline. The model is saved in `backend/models/nifty.joblib`. This is a directional baseline, not a scalping win-rate model.
STEP 15: Run paper prediction and news monitoring (Terminal 5)
```bash
cd ~/live_scalping_platform/backend
source venv/bin/activate
python3 monitor.py --asset nifty
```
Every 60 seconds the monitor collects timestamped news headline tone, checks completed outcomes and predicts only when the broker tick is fresh and the latest 15-minute candle is completed. It stores UP/DOWN/WAIT in PostgreSQL. News is context, not an input to the ML score.
STEP 16: Check measured accuracy
Open http://localhost:8000/api/accuracy/nifty . The dashboard shows completed, non-WAIT directional predictions and correct calls. Until enough forward predictions are resolved, accuracy is not measured. It does not show a fabricated 90% value.
STEP 17: Add other markets
Repeat Step 8/9 with a verified instrument and matching `MARKET_ASSET` (`sensex`, `wti`, `natural_gas`) in a separate terminal/connection as permitted by your broker. For US WTI/NYMEX and Henry Hub natural gas, a separate licensed CME-compatible data provider is required; do not label MCX data as US WTI/NYMEX.
STEP 18: Shutdown safely
Press Ctrl+C in feed, FastAPI, React and monitor terminals. To stop PostgreSQL without deleting stored data:
```bash
cd ~/live_scalping_platform
sudo docker compose down
```
Do not add `-v` unless you intend to delete the PostgreSQL data volume.
Important next engineering improvements
Confirm SDK callback packet format, timestamp precision, instrument mapping, and entitlement.
Add automatic reconnect, sequence/gap detection, durable buffering and batch inserts.
Add historical Dhan OHLC import with proper exchange sessions and verified timestamps.
Train a target-before-stop model for actual scalping, not merely next-candle direction.
Add walk-forward validation, execution costs, options premium accounting and risk limits.
Calibrate model scores before interpreting them as probabilities.
For production, protect the API, credentials and database; add structured logging and health alerts.
How files connect
`feed.py` -> `database.py` (ticks/candles) -> `ml.py` (train model) -> `predict.py` / `monitor.py` (paper decisions) -> `database.py` -> `main.py` (FastAPI) -> `frontend/src/main.jsx` (React + chart).
`news.py` -> `database.py` -> `main.py` -> React (headline-tone context only).
Official references:
https://dhanhq.co/docs/v2/live-market-feed/
https://dhanhq.co/docs/v2/instruments/
https://github.com/dhan-oss/dhanhq-skills/blob/main/skills/dhanhq/references/live-feed.md
https://docs.docker.com/engine/install/ubuntu/
https://nodejs.org/en/download
