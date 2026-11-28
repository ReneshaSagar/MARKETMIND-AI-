"""
Upstox v2 Live Broker Adapter
Official Documentation: https://upstox.com/developer/api-documentation/#tag/Order
"""

from typing import Optional, Dict, Any
import httpx
from marketmind.core.config import settings
from marketmind.core.exceptions import ProviderMissingCredentialsException, ProviderException
from marketmind.services.trading.broker_base import (
    BrokerAdapter,
    OrderSubmissionDTO,
    OrderExecutionResultDTO,
)


class UpstoxBrokerAdapter(BrokerAdapter):
    """Upstox API v2 Order Execution Adapter."""

    BASE_URL = "https://api.upstox.com/v2"

    def __init__(self, api_key: Optional[str] = None, access_token: Optional[str] = None):
        self.api_key = api_key or settings.UPSTOX_API_KEY
        self.access_token = access_token or settings.UPSTOX_API_SECRET

    @property
    def broker_name(self) -> str:
        return "UPSTOX"

    async def is_authenticated(self) -> bool:
        return bool(self.api_key and self.access_token)

    def _get_headers(self) -> Dict[str, str]:
        if not self.access_token:
            raise ProviderMissingCredentialsException("Upstox", ["UPSTOX_API_KEY", "UPSTOX_API_SECRET"])
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.access_token}",
        }

    async def place_order(self, order: OrderSubmissionDTO) -> OrderExecutionResultDTO:
        if not await self.is_authenticated():
            raise ProviderMissingCredentialsException("Upstox", ["UPSTOX_API_KEY", "UPSTOX_API_SECRET"])

        url = f"{self.BASE_URL}/order/place"
        payload = {
            "quantity": order.quantity,
            "product": "D",  # Delivery
            "validity": "DAY",
            "price": order.price,
            "tag": order.tag or "MARKETMIND",
            "instrument_token": f"{order.exchange}_EQ|{order.symbol}",
            "order_type": order.order_type,
            "transaction_type": order.transaction_type,
            "disclosed_quantity": 0,
            "trigger_price": order.trigger_price or 0.0,
            "is_amo": False,
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.post(url, json=payload, headers=self._get_headers())
                if response.status_code != 200:
                    raise ProviderException("Upstox", f"HTTP {response.status_code}: {response.text}", response.status_code)

                order_id = response.json().get("data", {}).get("order_id", "")
                return OrderExecutionResultDTO(
                    broker_order_id=order_id,
                    status="SUBMITTED",
                    filled_quantity=0,
                    average_fill_price=order.price,
                )
            except httpx.RequestError as e:
                raise ProviderException("Upstox", f"Network error: {str(e)}")

    async def cancel_order(self, broker_order_id: str) -> bool:
        if not await self.is_authenticated():
            return False
        url = f"{self.BASE_URL}/order/cancel?order_id={broker_order_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.delete(url, headers=self._get_headers())
            return resp.status_code == 200

    async def get_order_status(self, broker_order_id: str) -> Dict[str, Any]:
        if not await self.is_authenticated():
            return {"status": "UNAUTHENTICATED"}
        url = f"{self.BASE_URL}/order/history?order_id={broker_order_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, headers=self._get_headers())
            return resp.json().get("data", {}) if resp.status_code == 200 else {}
