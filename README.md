# SMA Crossover Trading Bot

A small program that makes one simple trading decision each morning and writes down exactly why. It compares a stock's average price over the last 20 days with its average over the last 50 days. When the short average moves above the long one it buys a share, and when it moves below it sells. It runs on a practice account with pretend money, and it keeps a log so every decision can be checked later.


An automated stock trading bot that trades a **moving average crossover strategy** on an [Alpaca](https://alpaca.markets) paper trading account. Every weekday at the market open it pulls recent price history, checks whether the 20-day average has crossed the 50-day average, and places a buy or sell order when it has. Every step is logged so each morning's decision can be audited later.

> Runs against a **paper** (simulated) account by default. No real money is involved.

---

## How it works

```mermaid
flowchart LR
    A[launchd<br/>9:30 AM ET, Mon–Fri] --> B{Market open<br/>today?}
    B -- no --> X[Log & exit]
    B -- yes --> C[Fetch last 100 days<br/>from yfinance]
    C --> D[Compute SMA20 & SMA50]
    D --> E{Crossover between<br/>last two days?}
    E -- no --> X
    E -- golden cross --> F[Buy 1 share]
    E -- death cross --> G{Holding<br/>shares?}
    G -- yes --> H[Sell 1 share]
    G -- no --> X
    F & H --> I[Log order ID & status]
```

### The strategy

A **simple moving average (SMA)** is the mean closing price over the last *N* trading days. A short average (20 days) reacts quickly to price changes; a long average (50 days) shows the broader trend.

| Signal | Condition | Action |
|---|---|---|
| **Golden cross** | SMA20 was ≤ SMA50 yesterday and is > SMA50 today | Buy |
| **Death cross** | SMA20 was ≥ SMA50 yesterday and is < SMA50 today | Sell |
| No cross | SMA20 stays on the same side of SMA50 | Do nothing |

The bot only acts on an **actual crossing between two consecutive days**, not on SMA20 simply being above or below SMA50. That way it trades once per trend change instead of every day the trend continues.

---

## Tech stack

| Purpose | Tool |
|---|---|
| Language | Python 3 |
| Market data | [`yfinance`](https://github.com/ranaroussi/yfinance) (daily bars) |
| Data processing | `pandas` (rolling-window averages) |
| Brokerage / order execution | [`alpaca-py`](https://github.com/alpacahq/alpaca-py) (Trading API) |
| Secrets management | `python-dotenv` + `.env` file |
| Scheduling | macOS `launchd` |

---

## Project structure

```
.
├── bot.py                          # Strategy: fetch data, detect crossover, trade, log
├── place_order.py                  # Alpaca client + order placement (also a standalone CLI)
├── config.json                     # Symbol, SMA windows, trade size, lookback
├── run_bot.sh                      # Wrapper launchd calls each morning
├── com.tradingbot.crossover.plist  # launchd schedule (Mon–Fri, market open)
├── requirements.txt
├── .env.example                    # Template for API credentials
└── logs/bot.log                    # Created on first run (git-ignored)
```

---

## Getting started

### 1. Install

```bash
git clone https://github.com/fonseca04Lenin/sma-crossover-trading-bot.git
cd sma-crossover-trading-bot
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 2. Add your Alpaca API keys

Create a free account at [alpaca.markets](https://alpaca.markets), switch to **Paper Trading**, and generate API keys. Then:

```bash
cp .env.example .env
```

```ini
ALPACA_API_KEY=your-paper-api-key
ALPACA_SECRET_KEY=your-paper-secret-key
ALPACA_PAPER=true
```

`.env` is git-ignored, so credentials never leave your machine.

### 3. Configure the strategy

Edit `config.json`:

```json
{
  "symbol": "AAPL",
  "short_window": 20,
  "long_window": 50,
  "trade_size": 1,
  "lookback_days": 100
}
```

The bot validates the config on startup (`short_window < long_window < lookback_days`).

### 4. Run it

```bash
# Check the connection without trading
.venv/bin/python place_order.py AAPL buy 1 --dry-run

# Run the strategy once, logging what it would do
.venv/bin/python bot.py --dry-run

# Run the strategy for real (paper account)
.venv/bin/python bot.py
```

---

## Scheduling

The bot runs every weekday at the market open (9:30 AM Eastern) through macOS `launchd`.

1. In `com.tradingbot.crossover.plist`, set the two paths to your project folder, and set `Hour`/`Minute` to 9:30 AM Eastern in your Mac's local time zone (8:30 for Central).
2. Install it:

```bash
cp com.tradingbot.crossover.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.tradingbot.crossover.plist
```

To stop it:

```bash
launchctl bootout gui/$(id -u)/com.tradingbot.crossover
rm ~/Library/LaunchAgents/com.tradingbot.crossover.plist
```

If the Mac is asleep at the scheduled time, `launchd` runs the job as soon as it wakes.

---

## Logging

Every run appends to `logs/bot.log`:

```
2026-11-02 08:30:01 INFO    Starting run — AAPL, SMA20/SMA50, trade size 1
2026-11-02 08:30:01 INFO    Connected to Alpaca account PA•••••• — cash $50,000.00, portfolio $50,000.00
2026-11-02 08:30:02 INFO    Fetched 100 days of AAPL data (2026-06-10 to 2026-10-30)
2026-11-02 08:30:02 INFO    2026-10-29: close $348.91, SMA20 $341.54, SMA50 $332.37
2026-11-02 08:30:02 INFO    2026-10-30: close $344.63, SMA20 $342.08, SMA50 $333.04
2026-11-02 08:30:02 INFO    Currently holding 0 AAPL
2026-11-02 08:30:02 INFO    No crossover (SMA20 still above SMA50) — no trade.
2026-11-02 08:30:02 INFO    Run finished
```

Failures are logged with a full traceback, and the process exits non-zero.

---

## Design decisions

- **Only completed trading days.** At 9:30 AM, today's daily bar is only seconds old. The bot drops it and compares the last two *finished* days, so a market order placed at the open acts on settled data.
- **Market calendar check.** Before doing anything else, the bot asks Alpaca's calendar API whether the market is open today. On weekends and holidays it exits instead of queuing an order for the next session.
- **No accidental shorting.** A sell signal is ignored unless the account actually holds the shares, so the bot never opens a short position.
- **Paper trading by default.** `ALPACA_PAPER` must be explicitly set to `false` to reach a live account.
- **Config separate from code.** Symbol, windows and size live in `config.json`, so the strategy can be retuned without editing code.
- **Reusable order module.** `place_order.py` serves both as the bot's broker layer and as a standalone CLI for manual orders.

---

## Possible improvements

- Backtesting module to evaluate the strategy on historical data
- Multiple symbols and position sizing based on account equity
- Stop-loss / take-profit using Alpaca bracket orders
- Notifications (email/Slack) when a trade is placed
- Unit tests and CI with GitHub Actions
- Containerize and run on a cloud scheduler instead of a local Mac

---

## Disclaimer

This project is for educational purposes only and is not financial advice. Moving average crossovers are a well-known, simple strategy and can lose money, especially in sideways markets. Use paper trading.
