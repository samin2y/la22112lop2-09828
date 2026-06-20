"""Polymarket CLOB trading bot."""

from bot.bot import PolymarketBot
from bot.config import BotConfig, load_config

__all__ = ["PolymarketBot", "BotConfig", "load_config"]
__version__ = "0.1.0"
