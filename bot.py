"""Moving average crossover bot.

Meant to run at the market open (9:30 AM ET). It looks at the last completed
trading days from yfinance, compares the short and long simple moving averages
on the two most recent days, and places a market order on Alpaca when they
actually cross. Everything it does is logged to logs/bot.log.

Usage:
    python bot.py            # check for a crossover and trade if there is one
    python bot.py --dry-run  # same, but only log what it would do
"""
import argparse
import json
import logging
import sys
import warnings
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yfinance as yf
from alpaca.common.exceptions import APIError
from alpaca.trading.requests import GetCalendarRequest

from place_order import get_client, place_order

# yfinance still uses pandas features that pandas 3.x warns about; the noise isn't ours.
warnings.filterwarnings("ignore", module=r"yfinance\.")

BASE_DIR = Path(__file__).parent
CONFIG_PATH = BASE_DIR / "config.json"
LOG_PATH = BASE_DIR / "logs" / "bot.log"
MARKET_TZ = ZoneInfo("America/New_York")

log = logging.getLogger("bot")


def setup_logging():
    LOG_PATH.parent.mkdir(exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    for handler in (logging.FileHandler(LOG_PATH), logging.StreamHandler(sys.stdout)):
        handler.setFormatter(fmt)
        log.addHandler(handler)
    log.setLevel(logging.INFO)


def load_config():
    config = json.loads(CONFIG_PATH.read_text())
    if config["short_window"] >= config["long_window"]:
        raise ValueError("short_window must be smaller than long_window")
    if config["lookback_days"] <= config["long_window"]:
        raise ValueError("lookback_days must be larger than long_window")
    return config


def fetch_prices(symbol, days):
    """Closing prices for the last `days` completed trading days."""
    # Ask for a year so we always get at least `days` trading days back.
    data = yf.download(symbol, period="1y", interval="1d", auto_adjust=True, progress=False)
    if data.empty:
        raise RuntimeError(f"No price data returned for {symbol}")
    close = data["Close"]
    if hasattr(close, "columns"):  # yfinance returns one column per ticker
        close = close[symbol]
    close = close.dropna()

    # At the open, today's bar is only a few seconds old; leave it out so the
    # averages are built from finished days.
    today = datetime.now(MARKET_TZ).date()
    close = close[close.index.date < today]
    return close.tail(days)


def detect_crossover(close, short_window, long_window):
    """Return "buy", "sell" or None based on the last two closes."""
    short_ma = close.rolling(short_window).mean()
    long_ma = close.rolling(long_window).mean()
    prev_diff = short_ma.iloc[-2] - long_ma.iloc[-2]
    curr_diff = short_ma.iloc[-1] - long_ma.iloc[-1]

    if prev_diff <= 0 < curr_diff:
        return "buy"
    if prev_diff >= 0 > curr_diff:
        return "sell"
    return None


def market_open_today(client):
    today = datetime.now(MARKET_TZ).date()
    return bool(client.get_calendar(GetCalendarRequest(start=today, end=today)))


def held_qty(client, symbol):
    try:
        return float(client.get_open_position(symbol).qty)
    except APIError:
        return 0.0


def run(dry_run):
    config = load_config()
    symbol = config["symbol"].upper()
    short_w, long_w, size = config["short_window"], config["long_window"], config["trade_size"]
    log.info("Starting run%s — %s, SMA%d/SMA%d, trade size %s",
             " (dry run)" if dry_run else "", symbol, short_w, long_w, size)

    client = get_client()
    account = client.get_account()
    log.info("Connected to Alpaca account %s — cash $%s, portfolio $%s",
             account.account_number, f"{float(account.cash):,.2f}", f"{float(account.portfolio_value):,.2f}")

    if not market_open_today(client):
        log.info("Market is closed today (weekend or holiday) — nothing to do.")
        return

    close = fetch_prices(symbol, config["lookback_days"])
    log.info("Fetched %d days of %s data (%s to %s)",
             len(close), symbol, close.index[0].date(), close.index[-1].date())

    short_ma = close.rolling(short_w).mean()
    long_ma = close.rolling(long_w).mean()
    for i in (-2, -1):
        log.info("%s: close $%.2f, SMA%d $%.2f, SMA%d $%.2f",
                 close.index[i].date(), close.iloc[i], short_w, short_ma.iloc[i], long_w, long_ma.iloc[i])

    holding = held_qty(client, symbol)
    log.info("Currently holding %g %s", holding, symbol)

    signal = detect_crossover(close, short_w, long_w)
    if signal is None:
        trend = "above" if short_ma.iloc[-1] > long_ma.iloc[-1] else "below"
        log.info("No crossover (SMA%d still %s SMA%d) — no trade.", short_w, trend, long_w)
        return
    log.info("Crossover detected: %s signal", signal.upper())

    if signal == "sell" and holding < size:
        log.info("Not holding %s %s, skipping sell (no shorting).", size, symbol)
        return
    if dry_run:
        log.info("[dry run] would %s %s %s", signal, size, symbol)
        return

    order = place_order(client, symbol, signal, size)
    log.info("Order submitted: %s %s %s — status %s, id %s",
             order.side.value, order.qty, order.symbol, order.status.value, order.id)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="don't place any orders")
    args = parser.parse_args()

    setup_logging()
    try:
        run(args.dry_run)
    except Exception:
        log.exception("Run failed")
        raise SystemExit(1)
    finally:
        log.info("Run finished\n")


if __name__ == "__main__":
    main()
