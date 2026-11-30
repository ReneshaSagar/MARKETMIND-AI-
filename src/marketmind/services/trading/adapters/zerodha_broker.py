"""
Zerodha Kite Connect Live Broker Adapter
Official Documentation: https://kite.trade/docs/connect/v3/orders/
"""

import hashlib
from typing import Optional, Dict, Any
import httpx
from marketmind.core.config import settings
from marketmind.core.exceptions import ProviderMissingCredentialsException, ProviderException
from marketmind.services.trading.broker_base import (
    BrokerAdapter,
    OrderSubmissionDTO,
    OrderExecutionResultDTO,
)


class ZerodhaBrokerAdapter(BrokerAdapter):
    """Zerodha Kite Connect Regular and Bracket Order Execution."""

    BASE_URL = "https://api.kite.trade"
    _shared_access_token: Optional[str] = None

    def __init__(self, api_key: Optional[str] = None, access_token: Optional[str] = None):
        self.api_key = api_key or settings.ZERODHA_API_KEY
        self.api_secret = settings.ZERODHA_API_SECRET
        self.access_token = access_token or ZerodhaBrokerAdapter._shared_access_token or settings.ZERODHA_ACCESS_TOKEN or settings.ZERODHA_API_SECRET

    @property
    def broker_name(self) -> str:
        return "ZERODHA"

    @classmethod
    def set_shared_access_token(cls, token: str):
        cls._shared_access_token = token

    def generate_login_url(self) -> str:
        return f"https://kite.zerodha.com/connect/login?v=3&api_key={self.api_key}"

    async def exchange_request_token(self, request_token: str) -> Dict[str, Any]:
        """Exchanges daily request_token with Kite API for a live access_token."""
        if not self.api_key or not self.api_secret:
            raise ProviderMissingCredentialsException("Zerodha", ["ZERODHA_API_KEY", "ZERODHA_API_SECRET"])

        checksum_str = f"{self.api_key}{request_token}{self.api_secret}"
        checksum = hashlib.sha256(checksum_str.encode("utf-8")).hexdigest()

        url = f"{self.BASE_URL}/session/token"
        payload = {
            "api_key": self.api_key,
            "request_token": request_token,
            "checksum": checksum,
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, data=payload)
            if resp.status_code != 200:
                raise ProviderException("Zerodha", f"Failed token exchange: {resp.text}", resp.status_code)

            data = resp.json().get("data", {})
            token = data.get("access_token")
            if token:
                self.access_token = token
                ZerodhaBrokerAdapter.set_shared_access_token(token)
            return data

    async def is_authenticated(self) -> bool:
        return bool(self.api_key and (self.access_token or ZerodhaBrokerAdapter._shared_access_token))

    def _get_headers(self) -> Dict[str, str]:
        if not self.api_key or not self.access_token:
            raise ProviderMissingCredentialsException("Zerodha", ["ZERODHA_API_KEY", "ZERODHA_API_SECRET"])
        return {
            "X-Kite-Version": "3",
            "Authorization": f"token {self.api_key}:{self.access_token}",
        }

    async def place_order(self, order: OrderSubmissionDTO) -> OrderExecutionResultDTO:
        if not await self.is_authenticated():
            raise ProviderMissingCredentialsException("Zerodha", ["ZERODHA_API_KEY", "ZERODHA_API_SECRET"])

        url = f"{self.BASE_URL}/orders/regular"
        payload = {
            "tradingsymbol": order.symbol,
            "exchange": order.exchange,
            "transaction_type": order.transaction_type,
            "order_type": order.order_type,
            "quantity": order.quantity,
            "price": order.price,
            "product": "CNC",  # Delivery for cash equity
            "validity": "DAY",
            "tag": order.tag or "MARKETMIND",
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.post(url, data=payload, headers=self._get_headers())
                if response.status_code != 200:
                    raise ProviderException("Zerodha", f"Order submission rejected: {response.text}", response.status_code)

                order_id = response.json().get("data", {}).get("order_id", "")
                return OrderExecutionResultDTO(
                    broker_order_id=order_id,
                    status="SUBMITTED",
                    filled_quantity=0,
                    average_fill_price=order.price,
                )
            except httpx.RequestError as e:
                raise ProviderException("Zerodha", f"Network failure on order submission: {str(e)}")

    async def cancel_order(self, broker_order_id: str) -> bool:
        if not await self.is_authenticated():
            return False
        url = f"{self.BASE_URL}/orders/regular/{broker_order_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.delete(url, headers=self._get_headers())
            return resp.status_code == 200

    async def get_order_status(self, broker_order_id: str) -> Dict[str, Any]:
        if not await self.is_authenticated():
            return {"status": "UNAUTHENTICATED"}
        url = f"{self.BASE_URL}/orders/{broker_order_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, headers=self._get_headers())
            return resp.json().get("data", {}) if resp.status_code == 200 else {}
