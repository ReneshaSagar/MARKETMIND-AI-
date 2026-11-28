"""
High-Fidelity Simulated Paper Trading Broker
Models real exchange execution, realistic slippage, and statutory charges without capital risk.
"""

import uuid
from typing import Optional, Dict, Any
from marketmind.services.trading.broker_base import (
    BrokerAdapter,
    OrderSubmissionDTO,
    OrderExecutionResultDTO,
)
from marketmind.services.risk.engine import RiskEngine


class PaperBrokerAdapter(BrokerAdapter):
    """Paper trading simulated broker."""

    def __init__(self, default_slippage_pct: float = 0.05):
        self.slippage_pct = default_slippage_pct
        self._orders: Dict[str, Dict[str, Any]] = {}

    @property
    def broker_name(self) -> str:
        return "PAPER_BROKER"

    async def is_authenticated(self) -> bool:
        return True

    async def place_order(self, order: OrderSubmissionDTO) -> OrderExecutionResultDTO:
        order_id = f"PAPER_{uuid.uuid4().hex[:10].upper()}"
        
        # Model slippage: BUY fills slightly higher, SELL fills slightly lower
        slip_multiplier = 1.0 + (self.slippage_pct / 100.0) if order.transaction_type == "BUY" else 1.0 - (self.slippage_pct / 100.0)
        fill_price = round(order.price * slip_multiplier, 2) if order.order_type == "MARKET" else order.price

        costs = RiskEngine.calculate_indian_transaction_costs(fill_price, order.quantity, order.transaction_type)

        result = OrderExecutionResultDTO(
            broker_order_id=order_id,
            status="FILLED",
            filled_quantity=order.quantity,
            average_fill_price=fill_price,
            brokerage_fee=costs["brokerage"],
            stt_fee=costs["stt"],
            exchange_charges=costs["exchange_charges"],
        )

        self._orders[order_id] = {
            "order": order.model_dump(mode="json"),
            "result": result.model_dump(mode="json"),
        }

        return result

    async def cancel_order(self, broker_order_id: str) -> bool:
        if broker_order_id in self._orders:
            self._orders[broker_order_id]["result"]["status"] = "CANCELLED"
            return True
        return False

    async def get_order_status(self, broker_order_id: str) -> Dict[str, Any]:
        return self._orders.get(broker_order_id, {"status": "UNKNOWN"})
