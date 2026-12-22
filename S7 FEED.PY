We cannot conclude which one is responsible from this error alone.

Next step: Verify your Dhan credentials with a REST API request
Before changing feed.py again, let's confirm whether Dhan accepts your credentials.

Step 1: Stop the feed
Press:

Ctrl + C

Step 2: Run this command in Ubuntu


python3 -c "from dotenv import load_dotenv; import os, requests; load_dotenv('.env', override=True); r=requests.get('https://api.dhan.co/v2/fundlimit', headers={'access-token':os.getenv('DHAN_ACCESS_TOKEN',''),'client-id':os.getenv('DHAN_CLIENT_ID','')}, timeout=15); print('HTTP status:',r.status_code); print('Authentication:', 'ACCEPTED' if r.status_code==200 else 'FAILED OR REQUEST REJECTED')"
This sends a read-only request to Dhan's funds endpoint.

It does not place any orders.

Expected result
If authentication succeeds:



HTTP status: 200
Authentication: ACCEPTED
If Dhan rejects the request, you may receive a 401, 403, or another error status.



pgrep -af "python.*feed.py"


==============


python3 -c "import inspect; from dhanhq import MarketFeed; print(inspect.getsource(MarketFeed.subscribe_instruments))"



===============



cd ~/Advanced-AI-Bot/backend
find predict -maxdepth 3 -type f -name "*.py"


==================


python3 -c "from dhanhq import MarketFeed; print('IDX constant:', MarketFeed.IDX); print('Exchange segment:', MarketFeed.get_exchange_segment(MarketFeed.IDX))"
