"""Order book parsing and snapshot helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional


@dataclass
class BookSnapshot:
    """A simplified view over a CLOB order book."""

    token_id: str
    best_bid: Optional[Decimal] = None
    best_ask: Optional[Decimal] = None
    bid_size: Decimal = Decimal("0")
    ask_size: Decimal = Decimal("0")
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def midpoint(self) -> Optional[Decimal]:
        if self.best_bid is None or self.best_ask is None:
            return None
        return (self.best_bid + self.best_ask) / Decimal("2")

    @property
    def spread(self) -> Optional[Decimal]:
        if self.best_bid is None or self.best_ask is None:
            return None
        return self.best_ask - self.best_bid

    def describe(self) -> str:
        mid = self.midpoint
        spr = self.spread
        return (
            f"book[{self.token_id[:10]}…] "
            f"bid={self.best_bid} (x{self.bid_size}) "
            f"ask={self.best_ask} (x{self.ask_size}) "
            f"mid={mid} spread={spr}"
        )


def _to_dec(value: Any) -> Optional[Decimal]:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _levels(obj: Any, name: str) -> List[Dict[str, Any]]:
    if obj is None:
        return []
    if isinstance(obj, dict):
        data = obj.get(name, [])
    else:
        data = getattr(obj, name, [])
    out: List[Dict[str, Any]] = []
    for lvl in data or []:
        if isinstance(lvl, dict):
            out.append(lvl)
        else:
            out.append(
                {
                    "price": getattr(lvl, "price", None),
                    "size": getattr(lvl, "size", None),
                }
            )
    return out


def parse_book(token_id: str, raw_book: Any) -> BookSnapshot:
    """Convert a client response into a :class:`BookSnapshot`."""
    snap = BookSnapshot(token_id=token_id)

    bids = _levels(raw_book, "bids")
    asks = _levels(raw_book, "asks")

    best_bid: Optional[Decimal] = None
    best_bid_size = Decimal("0")
    for lvl in bids:
        price = _to_dec(lvl.get("price"))
        if price is None:
            continue
        if best_bid is None or price > best_bid:
            best_bid = price
            best_bid_size = _to_dec(lvl.get("size")) or Decimal("0")

    best_ask: Optional[Decimal] = None
    best_ask_size = Decimal("0")
    for lvl in asks:
        price = _to_dec(lvl.get("price"))
        if price is None:
            continue
        if best_ask is None or price < best_ask:
            best_ask = price
            best_ask_size = _to_dec(lvl.get("size")) or Decimal("0")

    snap.best_bid = best_bid
    snap.best_ask = best_ask
    snap.bid_size = best_bid_size
    snap.ask_size = best_ask_size
    return snap


def clamp_price(price: Decimal) -> Decimal:
    """Polymarket prices live in the open interval (0, 1)."""
    low, high = Decimal("0.001"), Decimal("0.999")
    if price < low:
        return low
    if price > high:
        return high
    return price.quantize(Decimal("0.001"))
