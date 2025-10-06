# RDN Daily Bot

RDN Daily Bot is a simple Telegram notifier that downloads the daily RDN (Rynek Dnia Następnego) electricity market report published by TGE and forwards retail price estimates for every hour of the delivery day. The bot is intended to run on a schedule and will send a fresh report once per day as soon as it becomes available.

## Features

- Downloads the most recent RDN Excel report from the public TGE endpoint.
- Parses hourly wholesale prices and converts them into estimated retail tariffs using the G13 price model.
- Sends the hourly price list to a configured Telegram chat.
- Automatically retries later if the daily report has not been published yet.

## Requirements

- Python 3.10+
- Telegram bot token and target chat ID

The project depends on the Python packages listed in [`requirements.txt`](requirements.txt). Install them with `pip` inside a virtual environment.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configuration

Environment variables are read from a local `.env` file thanks to `python-dotenv`. Create the file in the project root and provide the following values:

```dotenv
TELEGRAM_TOKEN="<your-telegram-bot-token>"
TELEGRAM_CHAT_ID="<recipient-chat-id>"
```

The chat ID can be a user, group, or channel identifier that the bot is allowed to message.

## Running the bot

Run the bot with:

```bash
python server.py
```

The script checks the clock every minute and waits until the configured fetch time (11:05 local server time by default). When the report becomes available the bot downloads the Excel file, computes hourly prices including distribution fees and taxes, and sends a formatted summary to the configured Telegram chat.

If the report is not available yet, the bot keeps retrying every five minutes until it succeeds.

## Deployment tips

- Run the process under a supervisor such as `systemd`, `pm2`, or Docker to ensure it restarts on failure.
- Make sure the host system timezone matches the intended delivery schedule.
- Rotate the Telegram bot token periodically and keep the `.env` file outside of version control.

## Development

The code is contained in [`server.py`](server.py). Feel free to adapt the pricing logic in `calcprice` or modify the fetch schedule by editing the `FETCH_TIME` constant.
