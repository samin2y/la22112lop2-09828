"""Trading strategies."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from bot.book import BookSnapshot, clamp_price
from bot.config import BotConfig

LOG = logging.getLogger(__name__)

BUY = "BUY"
SELL = "SELL"


@dataclass
class Signal:
    token_id: str
    side: str
    price: Decimal
    size: Decimal


class PassiveMidpointStrategy:
    """Place a passive bid a little below the midpoint of the book."""

    def __init__(self, config: BotConfig) -> None:
        self.config = config

    def evaluate(self, book: BookSnapshot, position: Decimal) -> Optional[Signal]:
        cfg = self.config
        mid = book.midpoint
        spread = book.spread

        if mid is None or spread is None:
            LOG.info("Order book is one-sided; skipping.")
            return None

        if spread < cfg.min_spread:
            LOG.info(
                "Spread %.4f below minimum %.4f; skipping.",
                float(spread),
                float(cfg.min_spread),
            )
            return None

        if position >= cfg.max_position:
            LOG.info("Position %s at/over cap %s; not buying.", position, cfg.max_position)
            return None

        target_price = clamp_price(mid - cfg.buy_discount)
        return Signal(
            token_id=book.token_id,
            side=BUY,
            price=target_price,
            size=cfg.order_size,
        )
