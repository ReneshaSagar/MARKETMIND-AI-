"""
DhanHQ v2 Live Broker Adapter
Official Documentation: https://dhanhq.co/docs/v2/orders/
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


class DhanBrokerAdapter(BrokerAdapter):
    """DhanHQ API v2 Order Execution Adapter."""

    BASE_URL = "https://api.dhan.co/v2"

    def __init__(self, client_id: Optional[str] = None, access_token: Optional[str] = None):
        self.client_id = client_id or settings.DHAN_CLIENT_ID
        self.access_token = access_token or settings.DHAN_ACCESS_TOKEN

    @property
    def broker_name(self) -> str:
        return "DHAN"

    async def is_authenticated(self) -> bool:
        return bool(self.client_id and self.access_token)

    def _get_headers(self) -> Dict[str, str]:
        if not self.client_id or not self.access_token:
            raise ProviderMissingCredentialsException("Dhan", ["DHAN_CLIENT_ID", "DHAN_ACCESS_TOKEN"])
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "client-id": self.client_id,
            "access-token": self.access_token,
        }

    async def place_order(self, order: OrderSubmissionDTO) -> OrderExecutionResultDTO:
        if not await self.is_authenticated():
            raise ProviderMissingCredentialsException("Dhan", ["DHAN_CLIENT_ID", "DHAN_ACCESS_TOKEN"])

        url = f"{self.BASE_URL}/orders"
        payload = {
            "dhanClientId": self.client_id,
            "transactionType": order.transaction_type,
            "exchangeSegment": f"{order.exchange}_EQ",
            "productType": "CNC",
            "orderType": order.order_type,
            "validity": "DAY",
            "securityId": order.symbol,
            "quantity": order.quantity,
            "price": order.price,
            "triggerPrice": order.trigger_price or 0.0,
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.post(url, json=payload, headers=self._get_headers())
                if response.status_code != 200:
                    raise ProviderException("Dhan", f"HTTP {response.status_code}: {response.text}", response.status_code)

                order_id = response.json().get("orderId", "")
                return OrderExecutionResultDTO(
                    broker_order_id=order_id,
                    status="SUBMITTED",
                    filled_quantity=0,
                    average_fill_price=order.price,
                )
            except httpx.RequestError as e:
                raise ProviderException("Dhan", f"Network error: {str(e)}")

    async def cancel_order(self, broker_order_id: str) -> bool:
        if not await self.is_authenticated():
            return False
        url = f"{self.BASE_URL}/orders/{broker_order_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.delete(url, headers=self._get_headers())
            return resp.status_code == 200

    async def get_order_status(self, broker_order_id: str) -> Dict[str, Any]:
        if not await self.is_authenticated():
            return {"status": "UNAUTHENTICATED"}
        url = f"{self.BASE_URL}/orders/{broker_order_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, headers=self._get_headers())
            return resp.json() if resp.status_code == 200 else {}
