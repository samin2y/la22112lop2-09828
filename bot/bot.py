"""The main bot loop."""

from __future__ import annotations

import logging
import signal
import time
from decimal import Decimal
from typing import Any, Dict, List, Optional

from bot.book import BookSnapshot
from bot.client import PolyClient, now_iso
from bot.config import BotConfig
from bot.strategy import BUY, PassiveMidpointStrategy, Signal

LOG = logging.getLogger(__name__)


class _StopFlag:
    def __init__(self) -> None:
        self._set = False

    def set(self) -> None:
        self._set = True

    def is_set(self) -> bool:
        return self._set


def _install_signal_handlers() -> _StopFlag:
    flag = _StopFlag()

    def _handler(signum: int, _frame: Any) -> None:
        LOG.info("Received signal %s — finishing current iteration…", signum)
        flag.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handler)
        except (ValueError, OSError):
            pass
    return flag


class PolymarketBot:
    """The runtime that owns the client, strategy, and main loop."""

    def __init__(self, config: BotConfig) -> None:
        self.config = config
        self.client = PolyClient(config)
        self.strategy = PassiveMidpointStrategy(config)
        self.position = Decimal("0")
        self.realised_pnl = Decimal("0")
        self.open_orders: List[Dict[str, Any]] = []
        self._iteration = 0

    def connect(self) -> bool:
        return self.client.connect()

    @property
    def is_live(self) -> bool:
        return self.client.is_connected and not self.config.dry_run

    def _apply_fill(self, side: str, price: Decimal, size: Decimal) -> None:
        if side == BUY:
            self.position += size
            self.realised_pnl -= price * size
        else:
            self.position -= size
            self.realised_pnl += price * size

    def _submit(self, signal: Signal) -> None:
        order = {
            "token_id": signal.token_id,
            "side": signal.side,
            "price": str(signal.price),
            "size": str(signal.size),
            "ts": now_iso(),
        }
        if not self.is_live:
            LOG.info(
                "[DRY-RUN] %s %s @ %s on token %s…%s",
                signal.side,
                signal.size,
                signal.price,
                signal.token_id[:10],
                signal.token_id[-4:],
            )
            self.open_orders.append({**order, "id": f"dry-{len(self.open_orders)+1}"})
            self._apply_fill(signal.side, signal.price, signal.size)
            return

        resp = self.client.place_limit_order(
            signal.token_id, signal.side, signal.price, signal.size
        )
        if isinstance(resp, dict):
            self.open_orders.append({**order, "id": resp.get("orderID", "?")})

    def run_once(self) -> None:
        self._iteration += 1
        token = self.config.target_market
        if not token:
            LOG.warning("No MARKET_TOKEN_ID configured; nothing to do.")
            return

        LOG.info("--- iteration %d (token=%s…) ---", self._iteration, token[:10])
        book: Optional[BookSnapshot] = self.client.fetch_book(token)
        if book is None:
            LOG.warning("No order book available.")
            return

        LOG.info(book.describe())
        signal = self.strategy.evaluate(book, self.position)
        if signal:
            self._submit(signal)

        LOG.info(
            "State: position=%s pnl=%s open_orders=%d",
            self.position,
            self.realised_pnl,
            len(self.open_orders),
        )

    def run(self) -> None:
        cfg = self.config
        LOG.info(
            "Starting bot loop (dry_run=%s, live=%s, interval=%ss, max_iter=%s)",
            cfg.dry_run,
            self.is_live,
            cfg.poll_interval,
            cfg.max_iterations or "∞",
        )
        stop = _install_signal_handlers()
        try:
            while not stop.is_set():
                start = time.monotonic()
                try:
                    self.run_once()
                except Exception as exc:
                    LOG.exception("Iteration failed: %s", exc)

                if cfg.max_iterations and self._iteration >= cfg.max_iterations:
                    LOG.info("Reached max iterations (%d); stopping.", cfg.max_iterations)
                    break

                elapsed = time.monotonic() - start
                sleep_for = max(0.0, cfg.poll_interval - elapsed)
                slept = 0.0
                while slept < sleep_for and not stop.is_set():
                    time.sleep(min(0.5, sleep_for - slept))
                    slept += 0.5
        finally:
            LOG.info("Shutting down — cancelling outstanding orders.")
            self.client.cancel_all()
            self.open_orders.clear()
            self.print_summary()

    def print_summary(self) -> None:
        LOG.info("=" * 52)
        LOG.info("Session summary")
        LOG.info("  iterations  : %d", self._iteration)
        LOG.info("  position    : %s shares", self.position)
        LOG.info("  pnl         : %s", self.realised_pnl)
        LOG.info("  open orders : %d", len(self.open_orders))
        LOG.info("  mode        : %s", "LIVE" if self.is_live else "DRY-RUN")
        LOG.info("=" * 52)
