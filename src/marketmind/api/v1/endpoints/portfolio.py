"""
Portfolio and Holdings Management Endpoints
"""

from typing import Dict, Any, List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.database import get_db
from marketmind.models.portfolio import Portfolio, PortfolioHolding
from marketmind.services.portfolio import PortfolioManager
from marketmind.services.risk import risk_engine

router = APIRouter(prefix="/portfolio", tags=["Portfolio Management"])


@router.get("")
async def get_portfolio(db: AsyncSession = Depends(get_db)):
    """Get active primary portfolio summary and equity balance."""
    # Lookup or create default portfolio for system user
    portfolio = await PortfolioManager.get_or_create_default_portfolio(db, user_id="system_default_trader")
    summary = await PortfolioManager.get_portfolio_summary(db, portfolio.id)
    return summary


@router.get("/holdings")
async def get_holdings(db: AsyncSession = Depends(get_db)):
    """Get open portfolio holdings, entry price, current price, and unrealized P&L."""
    portfolio = await PortfolioManager.get_or_create_default_portfolio(db, user_id="system_default_trader")
    stmt = select(PortfolioHolding).where(PortfolioHolding.portfolio_id == portfolio.id)
    res = await db.execute(stmt)
    holdings = res.scalars().all()
    return [
        {
            "id": h.id,
            "symbol": h.symbol,
            "exchange": h.exchange,
            "quantity": h.quantity,
            "average_entry_price": float(h.average_entry_price),
            "current_market_price": float(h.current_market_price),
            "unrealized_pnl": float(h.unrealized_pnl),
            "unrealized_pnl_pct": float(h.unrealized_pnl_pct),
            "stop_loss_price": float(h.stop_loss_price) if h.stop_loss_price else None,
            "target_price": float(h.target_price) if h.target_price else None,
            "sector": h.sector,
            "entry_thesis": h.entry_thesis,
        }
        for h in holdings
    ]


@router.get("/risk")
async def get_portfolio_risk(db: AsyncSession = Depends(get_db)):
    """Get portfolio risk exposure, drawdown, and sector concentrations."""
    portfolio = await PortfolioManager.get_or_create_default_portfolio(db, user_id="system_default_trader")
    summary = await PortfolioManager.get_portfolio_summary(db, portfolio.id)
    return {
        "portfolio_id": portfolio.id,
        "total_equity": summary.get("total_equity", 1000000.0),
        "cash_balance": summary.get("cash_balance", 1000000.0),
        "invested_capital": summary.get("invested_capital", 0.0),
        "max_drawdown_pct": summary.get("max_drawdown_pct", 0.0),
        "sector_allocations": summary.get("sector_allocations", {}),
        "kill_switch_active": risk_engine.is_kill_switch_active,
        "open_positions_count": len(summary.get("open_positions", [])),
    }


@router.get("/performance")
async def get_portfolio_performance(db: AsyncSession = Depends(get_db)):
    """Get portfolio realized gains and historical drawdown statistics."""
    portfolio = await PortfolioManager.get_or_create_default_portfolio(db, user_id="system_default_trader")
    return {
        "realized_pnl": float(portfolio.realized_pnl),
        "unrealized_pnl": float(portfolio.unrealized_pnl),
        "peak_equity": float(portfolio.peak_equity),
        "max_drawdown_pct": float(portfolio.max_drawdown_pct),
        "is_paper_trading": portfolio.is_paper_trading,
    }
