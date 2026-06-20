"""Configuration loading and environment parsing."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional

try:
    from dotenv import load_dotenv  # type: ignore

    _HAS_DOTENV = True
except Exception:
    _HAS_DOTENV = False

    def load_dotenv(*_args: Any, **_kwargs: Any) -> bool:
        return False


LOG = logging.getLogger(__name__)

POLYGON_CHAIN_ID = 137
DEFAULT_HOST = "https://clob.polymarket.com"


@dataclass
class BotConfig:
    """All tunable settings for the bot, sourced from the environment."""

    private_key: str = ""
    api_key: str = ""
    api_secret: str = ""
    api_passphrase: str = ""

    host: str = DEFAULT_HOST
    chain_id: int = POLYGON_CHAIN_ID

    dry_run: bool = True
    poll_interval: float = 15.0
    max_iterations: int = 0

    target_market: str = ""
    order_size: Decimal = Decimal("5")
    max_position: Decimal = Decimal("50")
    buy_discount: Decimal = Decimal("0.02")
    min_spread: Decimal = Decimal("0.01")

    extra: Dict[str, str] = field(default_factory=dict)

    @property
    def has_credentials(self) -> bool:
        return bool(self.private_key)

    def masked_key(self) -> str:
        if not self.private_key:
            return "<missing>"
        key = self.private_key
        if len(key) <= 10:
            return "*" * len(key)
        return f"{key[:6]}…{key[-4:]}"


def _as_decimal(raw: Optional[str], fallback: Decimal) -> Decimal:
    if raw is None or raw == "":
        return fallback
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError):
        LOG.warning("Could not parse decimal %r; using default %s", raw, fallback)
        return fallback


def _as_bool(raw: Optional[str], fallback: bool) -> bool:
    if raw is None:
        return fallback
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def _as_float(raw: Optional[str], fallback: float) -> float:
    try:
        return float(raw) if raw not in (None, "") else fallback
    except (TypeError, ValueError):
        return fallback


def _as_int(raw: Optional[str], fallback: int) -> int:
    try:
        return int(raw) if raw not in (None, "") else fallback
    except (TypeError, ValueError):
        return fallback


def load_config(env_file: Optional[str] = ".env") -> BotConfig:
    """Build a BotConfig from environment variables."""
    if env_file and os.path.exists(env_file):
        load_dotenv(env_file)
        LOG.debug("Loaded environment file: %s", env_file)
    elif _HAS_DOTENV:
        load_dotenv()

    return BotConfig(
        private_key=os.getenv("POLYMARKET_PRIVATE_KEY", "").strip(),
        api_key=os.getenv("CLOB_API_KEY", "").strip(),
        api_secret=os.getenv("CLOB_API_SECRET", "").strip(),
        api_passphrase=os.getenv("CLOB_API_PASSPHRASE", "").strip(),
        host=os.getenv("CLOB_HOST", DEFAULT_HOST).strip(),
        chain_id=_as_int(os.getenv("CHAIN_ID"), POLYGON_CHAIN_ID),
        dry_run=_as_bool(os.getenv("DRY_RUN"), True),
        poll_interval=_as_float(os.getenv("POLL_INTERVAL"), 15.0),
        max_iterations=_as_int(os.getenv("MAX_ITERATIONS"), 0),
        target_market=os.getenv("MARKET_TOKEN_ID", "").strip(),
        order_size=_as_decimal(os.getenv("ORDER_SIZE"), Decimal("5")),
        max_position=_as_decimal(os.getenv("MAX_POSITION"), Decimal("50")),
        buy_discount=_as_decimal(os.getenv("BUY_DISCOUNT"), Decimal("0.02")),
        min_spread=_as_decimal(os.getenv("MIN_SPREAD"), Decimal("0.01")),
    )
