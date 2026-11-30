"""
Trading Execution, Human Approval, and Kill Switch Endpoints
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import TradingMode
from marketmind.core.database import get_db
from marketmind.models.portfolio import TradeProposal, TradeApproval, Order
from marketmind.services.trading import execution_engine
from marketmind.services.risk import risk_engine
from marketmind.services.portfolio import PortfolioManager
from marketmind.services.market_data import market_data_registry
from marketmind.schemas.trading import (
    TradeProposalCreate,
    TradeProposalResponse,
    TradeApproveRequest,
    TradeApproveResponse,
    OrderResponse,
    KillSwitchRequest,
)

router = APIRouter(prefix="/trading", tags=["Trading & Human Approval"])


@router.post("/preview", response_model=TradeProposalResponse)
async def preview_trade_proposal(request: TradeProposalCreate, db: AsyncSession = Depends(get_db)):
    """Generate trade proposal and validate deterministic risk controls."""
    try:
        proposal = await execution_engine.create_trade_proposal(
            session=db,
            portfolio_id=request.portfolio_id,
            symbol=request.symbol,
            transaction_type=request.transaction_type,
            proposed_price=request.proposed_price,
            stop_loss=request.stop_loss,
            targets=request.targets,
            proposed_quantity=request.quantity,
            trade_thesis=request.trade_thesis,
            decision_id=request.decision_id,
        )
        return TradeProposalResponse(
            id=proposal.id,
            portfolio_id=proposal.portfolio_id,
            symbol=proposal.symbol,
            transaction_type=proposal.transaction_type,
            order_type=proposal.order_type,
            proposed_quantity=proposal.proposed_quantity,
            proposed_price=float(proposal.proposed_price),
            stop_loss=float(proposal.stop_loss),
            targets=proposal.targets,
            risk_amount=float(proposal.risk_amount),
            risk_reward_ratio=float(proposal.risk_reward_ratio),
            status=proposal.status,
            trade_thesis=proposal.trade_thesis,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/approve", response_model=TradeApproveResponse)
async def approve_trade(request: TradeApproveRequest, db: AsyncSession = Depends(get_db)):
    """Human gives explicit, signed approval with 120s expiration."""
    try:
        approval = await execution_engine.grant_human_approval(
            session=db,
            proposal_id=request.proposal_id,
            user_id="authorized_human_operator",
            current_market_price=request.current_market_price,
            user_comment=request.user_comment,
        )
        return TradeApproveResponse(
            approval_id=approval.id,
            proposal_id=approval.proposal_id,
            approved_at=approval.approved_at,
            expires_at=approval.expires_at,
            status="APPROVED",
            message="Trade approved successfully. Submit order before expiration window closes.",
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/reject")
async def reject_trade(proposal_id: str, reason: Optional[str] = None, db: AsyncSession = Depends(get_db)):
    """Human explicitly rejects proposed trade."""
    stmt = select(TradeProposal).where(TradeProposal.id == proposal_id)
    res = await db.execute(stmt)
    proposal = res.scalars().first()
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")

    proposal.status = "REJECTED"
    await db.commit()
    return {"status": "REJECTED", "proposal_id": proposal_id, "reason": reason or "Human rejected proposed trade"}


@router.post("/paper/order", response_model=OrderResponse)
async def submit_paper_order(proposal_id: str, db: AsyncSession = Depends(get_db)):
    """Execute simulated paper trade with realistic slippage and statutory charges."""
    try:
        quote = await market_data_registry.get_quote("RELIANCE")
        order = await execution_engine.execute_order(
            session=db,
            proposal_id=proposal_id,
            current_market_price=quote.last_price,
            mode=TradingMode.PAPER_TRADING,
            broker_name="PAPER",
        )
        return OrderResponse(
            id=order.id,
            portfolio_id=order.portfolio_id,
            broker_order_id=order.broker_order_id,
            symbol=order.symbol,
            transaction_type=order.transaction_type,
            order_type=order.order_type,
            quantity=order.quantity,
            filled_quantity=order.filled_quantity,
            price=float(order.price),
            average_fill_price=float(order.average_fill_price) if order.average_fill_price else None,
            status=order.status,
            trading_mode=order.trading_mode,
            broker_name=order.broker_name,
            created_at=order.created_at,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/live/order", response_model=OrderResponse)
async def submit_live_order(
    proposal_id: str, broker_name: str = "ZERODHA", db: AsyncSession = Depends(get_db)
):
    """
    Submit live order to authenticated broker.
    Requires valid human approval, checks price drift, and enforces risk limits.
    """
    try:
        p_stmt = select(TradeProposal).where(TradeProposal.id == proposal_id)
        p_res = await db.execute(p_stmt)
        proposal = p_res.scalars().first()
        if not proposal:
            raise HTTPException(status_code=404, detail="Proposal not found")

        quote = await market_data_registry.get_quote(proposal.symbol)
        order = await execution_engine.execute_order(
            session=db,
            proposal_id=proposal_id,
            current_market_price=quote.last_price,
            mode=TradingMode.HUMAN_APPROVED_LIVE,
            broker_name=broker_name,
        )
        return OrderResponse(
            id=order.id,
            portfolio_id=order.portfolio_id,
            broker_order_id=order.broker_order_id,
            symbol=order.symbol,
            transaction_type=order.transaction_type,
            order_type=order.order_type,
            quantity=order.quantity,
            filled_quantity=order.filled_quantity,
            price=float(order.price),
            average_fill_price=float(order.average_fill_price) if order.average_fill_price else None,
            status=order.status,
            trading_mode=order.trading_mode,
            broker_name=order.broker_name,
            created_at=order.created_at,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/orders", response_model=List[OrderResponse])
async def list_orders(limit: int = 50, db: AsyncSession = Depends(get_db)):
    """List historical order executions with audit statuses."""
    stmt = select(Order).order_by(Order.created_at.desc()).limit(limit)
    res = await db.execute(stmt)
    orders = res.scalars().all()
    return [
        OrderResponse(
            id=o.id,
            portfolio_id=o.portfolio_id,
            broker_order_id=o.broker_order_id,
            symbol=o.symbol,
            transaction_type=o.transaction_type,
            order_type=o.order_type,
            quantity=o.quantity,
            filled_quantity=o.filled_quantity,
            price=float(o.price),
            average_fill_price=float(o.average_fill_price) if o.average_fill_price else None,
            status=o.status,
            trading_mode=o.trading_mode,
            broker_name=o.broker_name,
            created_at=o.created_at,
        )
        for o in orders
    ]


@router.post("/kill-switch")
async def toggle_kill_switch(request: KillSwitchRequest):
    """Emergency halt switch: instantly blocks all new trading orders."""
    if request.active:
        risk_engine.activate_kill_switch(reason=request.reason or "Emergency kill switch triggered via API")
    else:
        risk_engine.deactivate_kill_switch(authenticated_user="admin")

    return {
        "kill_switch_active": risk_engine.is_kill_switch_active,
        "message": "EMERGENCY HALT ACTIVE. All orders blocked." if request.active else "Kill switch deactivated.",
    }


# ==============================================================================
# ZERODHA KITE CONNECT SESSION & AUTHENTICATION ENDPOINTS
# ==============================================================================
@router.get("/zerodha/login-url")
async def get_zerodha_login_url():
    """Returns the Zerodha Kite Connect login authorization URL."""
    from marketmind.services.trading.adapters.zerodha_broker import ZerodhaBrokerAdapter
    adapter = ZerodhaBrokerAdapter()
    return {
        "api_key": adapter.api_key,
        "login_url": adapter.generate_login_url(),
        "is_configured": bool(adapter.api_key and adapter.api_secret),
        "has_active_token": bool(adapter.access_token),
    }


@router.post("/zerodha/callback")
async def zerodha_auth_callback(request_token: str):
    """Exchanges daily request_token with Zerodha Kite for a live session access_token."""
    from marketmind.services.trading.adapters.zerodha_broker import ZerodhaBrokerAdapter
    adapter = ZerodhaBrokerAdapter()
    try:
        data = await adapter.exchange_request_token(request_token)
        return {
            "status": "AUTHENTICATED",
            "message": "Zerodha Kite session token successfully established.",
            "user_id": data.get("user_id"),
            "user_name": data.get("user_name"),
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/zerodha/token")
async def set_zerodha_manual_token(access_token: str):
    """Manually set active Zerodha session access_token for the day."""
    from marketmind.services.trading.adapters.zerodha_broker import ZerodhaBrokerAdapter
    ZerodhaBrokerAdapter.set_shared_access_token(access_token.strip())
    return {
        "status": "TOKEN_SAVED",
        "message": "Zerodha session access token active.",
    }


@router.get("/zerodha/status")
async def get_zerodha_status():
    """Check connectivity and authentication status for Zerodha Kite Connect."""
    from marketmind.services.trading.adapters.zerodha_broker import ZerodhaBrokerAdapter
    adapter = ZerodhaBrokerAdapter()
    return {
        "broker": "ZERODHA",
        "api_key_configured": bool(adapter.api_key),
        "api_secret_configured": bool(adapter.api_secret),
        "is_authenticated": await adapter.is_authenticated(),
    }
