Hyarel, now we have identified the next problem. ✅

Your Dhan WebSocket is connecting repeatedly, but reporting an error after each connection.

The output shows:



Dhan WebSocket connected.
Subscription requested: nifty | 13 | IDX
Dhan WebSocket reported an error.
This repeats every few seconds.

What this tells us
✅ PostgreSQL initialization works.
✅ Your Dhan WebSocket can establish a connection.
✅ feed.run() is keeping the connection process active.
❌ The WebSocket reports an error.
❌ We still don't know the actual error message.
The problem is that our current on_error() function hides the error details.

Step 1: Stop the running feed
In your Ubuntu terminal, press:

Ctrl + C

Step 2: Open feed.py


nano feed.py
Find this function:



def on_error(*args):
 
    logger.error(
        "Dhan WebSocket reported an error. "
        "Inspect SDK diagnostics locally."
    )
Replace it with:

def on_error(*args):

    # Extract the error without displaying credentials.
    error = args[-1] if args else "Unknown WebSocket error"

    # Convert the error into readable text.
    message = str(error)

    # Hide the access token if it appears in the error.
    if TOKEN:
        message = message.replace(TOKEN, "[REDACTED_TOKEN]")

    # Hide the Client ID if it appears in the error.
    if CLIENT_ID:
        message = message.replace(CLIENT_ID, "[REDACTED_CLIENT_ID]")

    # Display the actual WebSocket error.
    logger.error("Dhan WebSocket error: %s", message)


  ============================



  Save using Ctrl + O, Enter, then Ctrl + X.

Execute:

python3 -m py_compile feed.py
python3 feed.py
Step 4: Check the actual error

We may now see errors related to:

Invalid or expired Dhan access token.
Invalid instrument subscription.
Market-data permission or entitlement.
WebSocket protocol or network issues.
