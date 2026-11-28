"""
Trading, Approvals, Orders, and Portfolio Schemas
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel


class TradeProposalCreate(BaseModel):
    portfolio_id: str
    symbol: str
    transaction_type: str  # BUY, SELL
    proposed_price: float
    stop_loss: float
    targets: List[float]
    quantity: int
    trade_thesis: str
    decision_id: Optional[str] = None


class TradeProposalResponse(BaseModel):
    id: str
    portfolio_id: str
    symbol: str
    transaction_type: str
    order_type: str
    proposed_quantity: int
    proposed_price: float
    stop_loss: float
    targets: List[float]
    risk_amount: float
    risk_reward_ratio: float
    status: str
    trade_thesis: str


class TradeApproveRequest(BaseModel):
    proposal_id: str
    current_market_price: float
    user_comment: Optional[str] = None


class TradeApproveResponse(BaseModel):
    approval_id: str
    proposal_id: str
    approved_at: datetime
    expires_at: datetime
    status: str
    message: str


class OrderResponse(BaseModel):
    id: str
    portfolio_id: str
    broker_order_id: Optional[str] = None
    symbol: str
    transaction_type: str
    order_type: str
    quantity: int
    filled_quantity: int
    price: float
    average_fill_price: Optional[float] = None
    status: str
    trading_mode: str
    broker_name: str
    created_at: datetime


class KillSwitchRequest(BaseModel):
    active: bool
    reason: Optional[str] = None
