"""
Portfolio Management Service
Tracks cash balances, holdings, realized/unrealized P&L, exposure, and drawdown metrics.
"""

from typing import Dict, List, Any, Optional
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.logging import logger
from marketmind.models.portfolio import Portfolio, PortfolioHolding, Order, Execution


class PortfolioManager:
    """Manages portfolios, positions, and real-time P&L calculations."""

    @classmethod
    async def get_or_create_default_portfolio(cls, session: AsyncSession, user_id: str) -> Portfolio:
        stmt = select(Portfolio).where(Portfolio.user_id == user_id)
        result = await session.execute(stmt)
        portfolio = result.scalars().first()
        if not portfolio:
            portfolio = Portfolio(
                user_id=user_id,
                name="Primary Trading Portfolio",
                cash_balance=1000000.0,
                invested_capital=0.0,
                realized_pnl=0.0,
                unrealized_pnl=0.0,
                peak_equity=1000000.0,
                max_drawdown_pct=0.0,
                is_paper_trading=True,
            )
            session.add(portfolio)
            await session.commit()
            await session.refresh(portfolio)
        return portfolio

    @classmethod
    async def update_position_valuation(
        cls, session: AsyncSession, portfolio_id: str, current_quotes: Dict[str, float]
    ) -> Dict[str, Any]:
        """Update unrealized P&L and total equity across all holdings from latest quotes."""
        stmt = select(PortfolioHolding).where(PortfolioHolding.portfolio_id == portfolio_id)
        res = await session.execute(stmt)
        holdings = res.scalars().all()

        total_invested = 0.0
        total_unrealized_pnl = 0.0

        for h in holdings:
            symbol = h.symbol
            if symbol in current_quotes:
                curr_price = current_quotes[symbol]
                h.current_market_price = curr_price
                cost_basis = float(h.average_entry_price) * h.quantity
                market_val = curr_price * h.quantity
                pnl = market_val - cost_basis
                h.unrealized_pnl = round(pnl, 2)
                h.unrealized_pnl_pct = round((pnl / cost_basis) * 100.0, 2) if cost_basis > 0 else 0.0

            total_invested += float(h.average_entry_price) * h.quantity
            total_unrealized_pnl += float(h.unrealized_pnl)

        # Update Portfolio record
        p_stmt = select(Portfolio).where(Portfolio.id == portfolio_id)
        p_res = await session.execute(p_stmt)
        portfolio = p_res.scalars().first()

        if portfolio:
            portfolio.invested_capital = round(total_invested, 2)
            portfolio.unrealized_pnl = round(total_unrealized_pnl, 2)
            total_equity = float(portfolio.cash_balance) + total_invested + total_unrealized_pnl
            
            # Drawdown update
            if total_equity > float(portfolio.peak_equity):
                portfolio.peak_equity = total_equity
            
            drawdown = ((float(portfolio.peak_equity) - total_equity) / float(portfolio.peak_equity)) * 100.0
            portfolio.max_drawdown_pct = max(float(portfolio.max_drawdown_pct), round(drawdown, 2))
            
            await session.commit()

        return {
            "total_invested": total_invested,
            "total_unrealized_pnl": total_unrealized_pnl,
            "holdings_count": len(holdings),
        }

    @classmethod
    async def get_portfolio_summary(cls, session: AsyncSession, portfolio_id: str) -> Dict[str, Any]:
        """Get comprehensive portfolio risk and allocation summary."""
        p_stmt = select(Portfolio).where(Portfolio.id == portfolio_id)
        p_res = await session.execute(p_stmt)
        portfolio = p_res.scalars().first()
        if not portfolio:
            return {}

        h_stmt = select(PortfolioHolding).where(PortfolioHolding.portfolio_id == portfolio_id)
        h_res = await session.execute(h_stmt)
        holdings = h_res.scalars().all()

        total_capital = float(portfolio.cash_balance) + float(portfolio.invested_capital) + float(portfolio.unrealized_pnl)
        
        sector_allocations: Dict[str, float] = {}
        for h in holdings:
            sector = h.sector or "OTHER"
            val = float(h.current_market_price) * h.quantity
            pct = (val / total_capital) * 100.0 if total_capital > 0 else 0.0
            sector_allocations[sector] = sector_allocations.get(sector, 0.0) + pct

        return {
            "portfolio_id": portfolio.id,
            "name": portfolio.name,
            "cash_balance": float(portfolio.cash_balance),
            "invested_capital": float(portfolio.invested_capital),
            "realized_pnl": float(portfolio.realized_pnl),
            "unrealized_pnl": float(portfolio.unrealized_pnl),
            "total_equity": round(total_capital, 2),
            "peak_equity": float(portfolio.peak_equity),
            "max_drawdown_pct": float(portfolio.max_drawdown_pct),
            "is_paper_trading": portfolio.is_paper_trading,
            "open_positions": [
                {
                    "holding_id": h.id,
                    "symbol": h.symbol,
                    "exchange": h.exchange,
                    "quantity": h.quantity,
                    "average_entry_price": float(h.average_entry_price),
                    "current_price": float(h.current_market_price),
                    "unrealized_pnl": float(h.unrealized_pnl),
                    "unrealized_pnl_pct": float(h.unrealized_pnl_pct),
                    "stop_loss": float(h.stop_loss_price) if h.stop_loss_price else None,
                    "target": float(h.target_price) if h.target_price else None,
                    "sector": h.sector,
                }
                for h in holdings
            ],
            "sector_allocations": sector_allocations,
        }
