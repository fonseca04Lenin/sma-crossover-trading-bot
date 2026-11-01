"""Place a single market order on Alpaca.

Usage:
    python place_order.py NVDA buy 1
    python place_order.py NVDA buy 1 --dry-run
"""
import argparse
import os
import sys

from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.trading.requests import MarketOrderRequest
from dotenv import load_dotenv


def get_client():
    load_dotenv()
    key = os.getenv("ALPACA_API_KEY")
    secret = os.getenv("ALPACA_SECRET_KEY")
    paper = os.getenv("ALPACA_PAPER", "true").lower() != "false"
    if not key or not secret:
        sys.exit("Missing ALPACA_API_KEY / ALPACA_SECRET_KEY in .env")
    return TradingClient(key, secret, paper=paper)


def place_order(client, symbol, side, qty):
    request = MarketOrderRequest(
        symbol=symbol,
        qty=qty,
        side=OrderSide.BUY if side == "buy" else OrderSide.SELL,
        time_in_force=TimeInForce.DAY,
    )
    return client.submit_order(request)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("symbol")
    parser.add_argument("side", choices=["buy", "sell"])
    parser.add_argument("qty", type=float)
    parser.add_argument("--dry-run", action="store_true", help="check the connection without ordering")
    args = parser.parse_args()

    client = get_client()
    account = client.get_account()
    print(f"Connected to account {account.account_number} — cash ${float(account.cash):,.2f}")

    if args.dry_run:
        print(f"[dry run] would {args.side} {args.qty:g} {args.symbol.upper()}")
        return

    order = place_order(client, args.symbol.upper(), args.side, args.qty)
    print(f"Order submitted: {order.side.value} {order.qty} {order.symbol} — status {order.status.value}, id {order.id}")


if __name__ == "__main__":
    main()
