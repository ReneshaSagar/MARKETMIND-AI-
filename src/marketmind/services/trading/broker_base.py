"""
Broker Adapter Abstract Interface and Order Data Contracts
"""

from abc import ABC, abstractmethod
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class OrderSubmissionDTO(BaseModel):
    symbol: str
    exchange: str = "NSE"
    transaction_type: str  # BUY, SELL
    order_type: str = "LIMIT"  # LIMIT, MARKET, STOP_LOSS
    quantity: int
    price: float
    trigger_price: Optional[float] = None
    tag: Optional[str] = "MARKETMIND"


class OrderExecutionResultDTO(BaseModel):
    broker_order_id: str
    status: str  # SUBMITTED, FILLED, REJECTED, CANCELLED
    filled_quantity: int
    average_fill_price: float
    brokerage_fee: float = 0.0
    stt_fee: float = 0.0
    exchange_charges: float = 0.0
    error_message: Optional[str] = None


class BrokerAdapter(ABC):
    """Abstract interface for all broker order execution systems."""

    @property
    @abstractmethod
    def broker_name(self) -> str:
        pass

    @abstractmethod
    async def is_authenticated(self) -> bool:
        pass

    @abstractmethod
    async def place_order(self, order: OrderSubmissionDTO) -> OrderExecutionResultDTO:
        pass

    @abstractmethod
    async def cancel_order(self, broker_order_id: str) -> bool:
        pass

    @abstractmethod
    async def get_order_status(self, broker_order_id: str) -> Dict[str, Any]:
        pass
