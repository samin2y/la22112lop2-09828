"""Command-line interface."""

from __future__ import annotations

import argparse
import logging
from typing import List, Optional

from bot.bot import PolymarketBot
from bot.config import load_config


LOG = logging.getLogger(__name__)


def setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="polybot",
        description="Polymarket CLOB trading bot.",
    )
    parser.add_argument("--env-file", default=".env", help="Path to .env file.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Debug logging.")

    sub = parser.add_subparsers(dest="command")

    sub.add_parser("status", help="Show config + connection status.")

    p_markets = sub.add_parser("markets", help="List a few markets.")
    p_markets.add_argument("--limit", type=int, default=5)

    p_book = sub.add_parser("book", help="Print the order book for a token.")
    p_book.add_argument("token_id", nargs="?", default="", help="CLOB token id.")

    p_run = sub.add_parser("run", help="Run the trading loop.")
    p_run.add_argument("--max-iterations", type=int, default=None)
    p_run.add_argument("--interval", type=float, default=None)
    p_run.add_argument(
        "--live",
        action="store_true",
        help="Disable dry-run (DANGER: will place real orders).",
    )
    return parser


def cmd_status(bot: PolymarketBot) -> int:
    cfg = bot.config
    connected = bot.connect()
    print("Polymarket bot — status")
    print("-" * 36)
    print(f"  host             : {cfg.host}")
    print(f"  chain id         : {cfg.chain_id}")
    print(f"  private key      : {cfg.masked_key()}")
    print(f"  api key set      : {bool(cfg.api_key)}")
    print(f"  dry run          : {cfg.dry_run}")
    print(f"  target market    : {cfg.target_market or '<none>'}")
    print(f"  order size       : {cfg.order_size}")
    print(f"  max position     : {cfg.max_position}")
    print(f"  connected        : {connected}")
    return 0


def cmd_markets(bot: PolymarketBot, limit: int) -> int:
    bot.connect()
    markets = bot.client.list_markets(limit=limit)
    if not markets:
        print("No markets returned.")
        return 1
    for i, m in enumerate(markets, 1):
        q = m.get("question", "<no question>") if isinstance(m, dict) else str(m)
        tid = m.get("token_id", "?") if isinstance(m, dict) else "?"
        print(f"  {i:>2}. {q}  [{tid}]")
    return 0


def cmd_book(bot: PolymarketBot, token_id: str) -> int:
    bot.connect()
    token = token_id or bot.config.target_market
    if not token:
        print("Provide a token id or set MARKET_TOKEN_ID.")
        return 1
    book = bot.client.fetch_book(token)
    if book is None:
        print("Could not fetch order book.")
        return 1
    print(book.describe())
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    setup_logging(getattr(args, "verbose", False))
    config = load_config(getattr(args, "env_file", ".env"))

    if getattr(args, "command", None) == "run":
        if args.max_iterations is not None:
            config.max_iterations = args.max_iterations
        if args.interval is not None:
            config.poll_interval = args.interval
        if args.live:
            config.dry_run = False
            LOG.warning("LIVE mode requested via --live: dry-run disabled!")

    bot = PolymarketBot(config)

    command = getattr(args, "command", None)
    if command == "status":
        return cmd_status(bot)
    if command == "markets":
        return cmd_markets(bot, args.limit)
    if command == "book":
        return cmd_book(bot, args.token_id)
    if command == "run":
        bot.connect()
        bot.run()
        return 0

    parser.print_help()
    return 0
