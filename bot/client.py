"""Wrapper around the official Polymarket CLOB client."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from bot.book import BookSnapshot, clamp_price, parse_book
from bot.config import BotConfig

try:
    from py_clob_client.client import ClobClient  # type: ignore
    from py_clob_client.clob_types import ApiCreds, OrderArgs, OrderType  # type: ignore
    from py_clob_client.order_builder.constants import BUY, SELL  # type: ignore

    _HAS_CLOB = True
except Exception:
    _HAS_CLOB = False
    ClobClient = None  # type: ignore
    ApiCreds = None  # type: ignore
    OrderArgs = None  # type: ignore
    OrderType = None  # type: ignore
    BUY, SELL = "BUY", "SELL"  # type: ignore


LOG = logging.getLogger(__name__)


class PolyClient:
    """Lightweight wrapper that hides the details of the CLOB client."""

    def __init__(self, config: BotConfig) -> None:
        self.config = config
        self._client: Optional[Any] = None

    def connect(self) -> bool:
        if not _HAS_CLOB:
            LOG.warning("py-clob-client is not installed — running offline.")
            return False
        if not self.config.has_credentials:
            LOG.warning("POLYMARKET_PRIVATE_KEY missing — staying offline.")
            return False
        try:
            client = ClobClient(
                self.config.host,
                key=self.config.private_key,
                chain_id=self.config.chain_id,
            )
            creds = self._resolve_creds(client)
            if creds is not None:
                client.set_api_creds(creds)
            self._client = client
            LOG.info("CLOB client ready.")
            return True
        except Exception as exc:
            LOG.error("Failed to initialise CLOB client: %s", exc)
            self._client = None
            return False

    @property
    def is_connected(self) -> bool:
        return self._client is not None

    def _resolve_creds(self, client: Any) -> Optional[Any]:
        cfg = self.config
        if cfg.api_key and cfg.api_secret and cfg.api_passphrase:
            return ApiCreds(
                api_key=cfg.api_key,
                api_secret=cfg.api_secret,
                api_passphrase=cfg.api_passphrase,
            )
        try:
            return client.create_or_derive_api_creds()
        except Exception as exc:
            LOG.warning("Could not derive API creds: %s", exc)
            return None

    def list_markets(self, limit: int = 5) -> List[Dict[str, Any]]:
        if self._client is None:
            return []
        try:
            resp = self._client.get_markets()
            markets = resp.get("data", resp) if isinstance(resp, dict) else resp
            return list(markets)[:limit]
        except Exception as exc:
            LOG.error("get_markets failed: %s", exc)
            return []

    def fetch_book(self, token_id: str) -> Optional[BookSnapshot]:
        if not token_id or self._client is None:
            return None
        try:
            raw = self._client.get_order_book(token_id)
            return parse_book(token_id, raw)
        except Exception as exc:
            LOG.error("get_order_book failed for %s: %s", token_id, exc)
            return None

    def place_limit_order(
        self,
        token_id: str,
        side: str,
        price: Decimal,
        size: Decimal,
    ) -> Optional[Dict[str, Any]]:
        if self._client is None:
            return None
        try:
            args = OrderArgs(
                price=float(clamp_price(price)),
                size=float(size),
                side=BUY if side == BUY else SELL,
                token_id=token_id,
            )
            signed = self._client.create_order(args)
            resp = self._client.post_order(signed, OrderType.GTC)
            LOG.info("Placed order: %s", resp)
            return resp
        except Exception as exc:
            LOG.error("Failed to place order: %s", exc)
            return None

    def cancel_all(self) -> None:
        if self._client is None:
            return
        try:
            self._client.cancel_all()
            LOG.info("Cancelled all open orders.")
        except Exception as exc:
            LOG.error("cancel_all failed: %s", exc)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
