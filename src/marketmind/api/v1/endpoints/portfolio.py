"""
Portfolio and Holdings Management Endpoints
"""

from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.database import get_db
from marketmind.models.portfolio import Portfolio, PortfolioHolding
from marketmind.data_sources.exchange import exchange_feed_service
from marketmind.services.portfolio import PortfolioManager
from marketmind.services.risk import risk_engine

router = APIRouter(prefix="/portfolio", tags=["Portfolio Management"])


class AddHoldingRequest(BaseModel):
    symbol: str = Field(..., description="Stock symbol, e.g. INFY, RELIANCE, AAPL")
    quantity: int = Field(..., gt=0, description="Number of shares bought")
    buy_price: float = Field(..., gt=0.0, description="Purchase price per share")
    buy_date: Optional[str] = Field(None, description="Purchase date (ISO or YYYY-MM-DD)")
    exchange: str = Field("NSE", description="Exchange, e.g. NSE, BSE, NASDAQ")
    sector: Optional[str] = Field(None, description="Optional sector classification")
    entry_thesis: Optional[str] = Field(None, description="Reason or thesis for buying")


class WatchlistRequest(BaseModel):
    symbols: Optional[List[str]] = Field(None, description="List of stock symbols to follow")
    symbol: Optional[str] = Field(None, description="Single stock symbol to append to watchlist")


# In-memory user watchlist store (persisted across sessions for default trader)
_USER_WATCHLIST = ["INFY", "RELIANCE", "TCS", "HDFCBANK", "AAPL", "MSFT", "NVDA", "TSLA"]


@router.get("")
async def get_portfolio(db: AsyncSession = Depends(get_db)):
    """Get active primary portfolio summary and equity balance."""
    portfolio = await PortfolioManager.get_or_create_default_portfolio(db, user_id="system_default_trader")
    summary = await PortfolioManager.get_portfolio_summary(db, portfolio.id)
    return summary


@router.get("/holdings")
async def get_holdings(db: AsyncSession = Depends(get_db)):
    """Get open portfolio holdings, entry price, live market price, and calculated P&L."""
    portfolio = await PortfolioManager.get_or_create_default_portfolio(db, user_id="system_default_trader")
    stmt = select(PortfolioHolding).where(PortfolioHolding.portfolio_id == portfolio.id)
    res = await db.execute(stmt)
    holdings = res.scalars().all()

    # Refresh live market price for each holding
    refreshed_quotes: Dict[str, float] = {}
    result = []
    for h in holdings:
        clean_sym = h.symbol.strip().upper()
        curr_price = float(h.current_market_price)
        try:
            bundle = await exchange_feed_service.fetch_verified_market_bundle(clean_sym, limit=5)
            if bundle and "quote" in bundle and bundle["quote"]:
                curr_price = float(bundle["quote"].last_price)
        except Exception:
            pass
        refreshed_quotes[clean_sym] = curr_price

        entry_px = float(h.average_entry_price)
        qty = h.quantity
        invested = entry_px * qty
        current_val = curr_price * qty
        pnl = current_val - invested
        pnl_pct = (pnl / invested * 100.0) if invested > 0 else 0.0

        h.current_market_price = curr_price
        h.unrealized_pnl = round(pnl, 2)
        h.unrealized_pnl_pct = round(pnl_pct, 2)

        result.append({
            "id": h.id,
            "symbol": clean_sym,
            "exchange": h.exchange,
            "quantity": qty,
            "average_entry_price": round(entry_px, 2),
            "current_market_price": round(curr_price, 2),
            "invested_capital": round(invested, 2),
            "current_value": round(current_val, 2),
            "unrealized_pnl": round(pnl, 2),
            "unrealized_pnl_pct": round(pnl_pct, 2),
            "stop_loss_price": float(h.stop_loss_price) if h.stop_loss_price else None,
            "target_price": float(h.target_price) if h.target_price else None,
            "sector": h.sector,
            "entry_thesis": h.entry_thesis,
            "created_at": h.created_at.isoformat() if hasattr(h, "created_at") and h.created_at else None,
        })

    if refreshed_quotes:
        await PortfolioManager.update_position_valuation(db, portfolio.id, refreshed_quotes)
        await db.commit()

    return result


@router.post("/holdings", status_code=status.HTTP_201_CREATED)
async def add_holding(req: AddHoldingRequest, db: AsyncSession = Depends(get_db)):
    """Add a bought stock position or accumulate into an existing position."""
    portfolio = await PortfolioManager.get_or_create_default_portfolio(db, user_id="system_default_trader")
    clean_sym = req.symbol.strip().upper().replace(" ", "")

    # Fetch live price
    curr_price = float(req.buy_price)
    try:
        bundle = await exchange_feed_service.fetch_verified_market_bundle(clean_sym, limit=5)
        if bundle and "quote" in bundle and bundle["quote"]:
            curr_price = float(bundle["quote"].last_price)
    except Exception:
        pass

    # Check if holding already exists for this symbol
    stmt = (
        select(PortfolioHolding)
        .where(PortfolioHolding.portfolio_id == portfolio.id)
        .where(PortfolioHolding.symbol == clean_sym)
    )
    existing = (await db.execute(stmt)).scalars().first()

    buy_date_thesis = f"Bought on {req.buy_date or datetime.now(timezone.utc).strftime('%Y-%m-%d')} @ ₹{req.buy_price:.2f}"
    if req.entry_thesis:
        buy_date_thesis += f" | {req.entry_thesis}"

    if existing:
        # Weighted average entry price
        old_qty = existing.quantity
        old_cost = float(existing.average_entry_price) * old_qty
        new_cost = req.buy_price * req.quantity
        total_qty = old_qty + req.quantity
        new_avg_entry = (old_cost + new_cost) / total_qty

        existing.quantity = total_qty
        existing.average_entry_price = round(new_avg_entry, 4)
        existing.current_market_price = round(curr_price, 4)
        invested = new_avg_entry * total_qty
        current_val = curr_price * total_qty
        pnl = current_val - invested
        existing.unrealized_pnl = round(pnl, 2)
        existing.unrealized_pnl_pct = round((pnl / invested * 100.0) if invested > 0 else 0.0, 2)
        existing.entry_thesis = buy_date_thesis
        holding = existing
    else:
        invested = req.buy_price * req.quantity
        current_val = curr_price * req.quantity
        pnl = current_val - invested
        pnl_pct = (pnl / invested * 100.0) if invested > 0 else 0.0

        holding = PortfolioHolding(
            portfolio_id=portfolio.id,
            symbol=clean_sym,
            exchange=req.exchange.upper(),
            quantity=req.quantity,
            average_entry_price=round(req.buy_price, 4),
            current_market_price=round(curr_price, 4),
            unrealized_pnl=round(pnl, 2),
            unrealized_pnl_pct=round(pnl_pct, 2),
            sector=req.sector or "EQUITY",
            entry_thesis=buy_date_thesis,
        )
        db.add(holding)

    await db.commit()
    await db.refresh(holding)

    # Recalculate portfolio valuation
    await PortfolioManager.update_position_valuation(db, portfolio.id, {clean_sym: curr_price})
    await db.commit()

    return {
        "status": "SUCCESS",
        "message": f"Successfully recorded {req.quantity} shares of {clean_sym} @ ₹{req.buy_price:.2f}",
        "holding": {
            "id": holding.id,
            "symbol": holding.symbol,
            "quantity": holding.quantity,
            "average_entry_price": float(holding.average_entry_price),
            "current_market_price": float(holding.current_market_price),
            "unrealized_pnl": float(holding.unrealized_pnl),
            "unrealized_pnl_pct": float(holding.unrealized_pnl_pct),
            "entry_thesis": holding.entry_thesis,
        }
    }


@router.delete("/holdings/{holding_id}")
async def delete_holding(holding_id: str, db: AsyncSession = Depends(get_db)):
    """Remove or sell a bought stock holding."""
    portfolio = await PortfolioManager.get_or_create_default_portfolio(db, user_id="system_default_trader")
    stmt = (
        select(PortfolioHolding)
        .where(PortfolioHolding.portfolio_id == portfolio.id)
        .where((PortfolioHolding.id == holding_id) | (PortfolioHolding.symbol == holding_id.strip().upper()))
    )
    holding = (await db.execute(stmt)).scalars().first()
    if not holding:
        raise HTTPException(status_code=404, detail="Holding not found")

    sym = holding.symbol
    await db.delete(holding)
    await db.commit()

    # Update summary
    await PortfolioManager.get_portfolio_summary(db, portfolio.id)
    return {"status": "SUCCESS", "message": f"Holding {sym} removed successfully"}


@router.get("/watchlist")
async def get_watchlist():
    """Get the user's customized stock watchlist."""
    return {"watchlist": _USER_WATCHLIST}


@router.post("/watchlist")
async def update_watchlist(req: WatchlistRequest):
    """Update the user's customized stock watchlist."""
    global _USER_WATCHLIST
    if req.symbols is not None:
        cleaned = list(dict.fromkeys([s.strip().upper().replace(" ", "") for s in req.symbols if s.strip()]))
        if not cleaned:
            raise HTTPException(status_code=400, detail="Watchlist must contain at least one symbol")
        _USER_WATCHLIST = cleaned
    elif req.symbol:
        sym = req.symbol.strip().toUpperCase().replace(" ", "") if hasattr(req.symbol, "toUpperCase") else req.symbol.strip().upper().replace(" ", "")
        if sym and sym not in _USER_WATCHLIST:
            _USER_WATCHLIST.append(sym)
    return {"status": "SUCCESS", "watchlist": _USER_WATCHLIST}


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
