"""
Execution Engine and Human-in-the-Loop Approval Controller
Enforces Observation, Paper Trading, and Human-Approved Live Trading modes.
Verifies approval token validity, price drift tolerance, and order reconciliation.
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings, TradingMode
from marketmind.core.exceptions import (
    ApprovalExpiredException,
    PriceDriftException,
    RiskViolationException,
    KillSwitchActiveException,
    MarketMindException,
)
from marketmind.core.logging import logger
from marketmind.models.portfolio import (
    Portfolio,
    PortfolioHolding,
    TradeProposal,
    TradeApproval,
    Order,
    OrderEvent,
    Execution,
)
from marketmind.services.trading.broker_base import OrderSubmissionDTO
from marketmind.services.trading.adapters.paper_broker import PaperBrokerAdapter
from marketmind.services.trading.adapters.zerodha_broker import ZerodhaBrokerAdapter
from marketmind.services.trading.adapters.upstox_broker import UpstoxBrokerAdapter
from marketmind.services.trading.adapters.dhan_broker import DhanBrokerAdapter
from marketmind.services.risk.engine import risk_engine


class ExecutionEngine:
    """Controls order execution safety, approvals, and order life cycles."""

    def __init__(self):
        self._paper_broker = PaperBrokerAdapter()
        self._live_brokers = {
            "ZERODHA": ZerodhaBrokerAdapter(),
            "UPSTOX": UpstoxBrokerAdapter(),
            "DHAN": DhanBrokerAdapter(),
        }

    async def create_trade_proposal(
        self,
        session: AsyncSession,
        portfolio_id: str,
        symbol: str,
        transaction_type: str,
        proposed_price: float,
        stop_loss: float,
        targets: list,
        proposed_quantity: int,
        trade_thesis: str,
        decision_id: Optional[str] = None,
        invalidation_conditions: Optional[list] = None,
    ) -> TradeProposal:
        """Create a trade proposal awaiting human review."""
        if risk_engine.is_kill_switch_active:
            raise KillSwitchActiveException()

        risk_dist = abs(proposed_price - stop_loss)
        risk_amount = proposed_quantity * risk_dist
        target_dist = abs(targets[0] - proposed_price) if targets else 0.0
        rr_ratio = target_dist / (risk_dist + 1e-9)

        proposal = TradeProposal(
            portfolio_id=portfolio_id,
            decision_id=decision_id,
            symbol=symbol.upper(),
            exchange="NSE",
            transaction_type=transaction_type.upper(),
            order_type="LIMIT",
            proposed_quantity=proposed_quantity,
            proposed_price=proposed_price,
            stop_loss=stop_loss,
            targets=targets,
            risk_amount=round(risk_amount, 2),
            risk_reward_ratio=round(rr_ratio, 2),
            status="PENDING_APPROVAL",
            trade_thesis=trade_thesis,
            invalidation_conditions=invalidation_conditions or [],
        )
        session.add(proposal)
        await session.commit()
        await session.refresh(proposal)
        return proposal

    async def grant_human_approval(
        self,
        session: AsyncSession,
        proposal_id: str,
        user_id: str,
        current_market_price: float,
        user_comment: Optional[str] = None,
    ) -> TradeApproval:
        """Create a signed, time-limited approval record."""
        p_stmt = select(TradeProposal).where(TradeProposal.id == proposal_id)
        p_res = await session.execute(p_stmt)
        proposal = p_res.scalars().first()
        if not proposal:
            raise MarketMindException(f"Proposal {proposal_id} not found", code="PROPOSAL_NOT_FOUND")

        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=settings.APPROVAL_TIMEOUT_SECONDS)

        approval = TradeApproval(
            proposal_id=proposal_id,
            approved_by_user_id=user_id,
            approved_at=now,
            expires_at=expires_at,
            snapshot_price=current_market_price,
            is_used=False,
            is_revoked=False,
            user_comment=user_comment,
        )
        proposal.status = "APPROVED"
        session.add(approval)
        await session.commit()
        await session.refresh(approval)
        return approval

    async def execute_order(
        self,
        session: AsyncSession,
        proposal_id: str,
        current_market_price: float,
        mode: TradingMode = TradingMode.PAPER_TRADING,
        broker_name: str = "PAPER",
    ) -> Order:
        """
        Execute an approved order.
        Validates kill switch, approval expiration, and price drift before broker dispatch.
        """
        if risk_engine.is_kill_switch_active:
            raise KillSwitchActiveException()

        # 1. Mode check
        if mode == TradingMode.OBSERVATION:
            raise MarketMindException("System is in OBSERVATION mode. Execution is prohibited.", code="OBSERVATION_MODE")

        # 2. Proposal & Approval Lookup
        p_stmt = select(TradeProposal).where(TradeProposal.id == proposal_id)
        p_res = await session.execute(p_stmt)
        proposal = p_res.scalars().first()
        if not proposal:
            raise MarketMindException("Proposal not found", code="PROPOSAL_NOT_FOUND")

        # In Live mode, human approval is mandatory
        if mode == TradingMode.HUMAN_APPROVED_LIVE:
            a_stmt = select(TradeApproval).where(TradeApproval.proposal_id == proposal_id, TradeApproval.is_used == False)
            a_res = await session.execute(a_stmt)
            approval = a_res.scalars().first()
            if not approval:
                raise MarketMindException("Human approval required before submitting live trade.", code="APPROVAL_REQUIRED")

            # Check expiration
            now = datetime.now(timezone.utc)
            if now > approval.expires_at:
                proposal.status = "EXPIRED"
                approval.is_revoked = True
                await session.commit()
                elapsed = (now - approval.approved_at).total_seconds()
                raise ApprovalExpiredException(approval.id, elapsed)

            # Check price drift
            drift_pct = abs(current_market_price - float(approval.snapshot_price)) / float(approval.snapshot_price) * 100.0
            if drift_pct > settings.MAX_PRICE_DRIFT_PERCENT:
                proposal.status = "INVALIDATED_DRIFT"
                approval.is_revoked = True
                await session.commit()
                raise PriceDriftException(
                    approved_price=float(approval.snapshot_price),
                    current_price=current_market_price,
                    drift_pct=drift_pct,
                    max_pct=settings.MAX_PRICE_DRIFT_PERCENT,
                )

            approval.is_used = True

        # 3. Create Order Record
        order = Order(
            portfolio_id=proposal.portfolio_id,
            proposal_id=proposal.id,
            symbol=proposal.symbol,
            exchange=proposal.exchange,
            transaction_type=proposal.transaction_type,
            order_type=proposal.order_type,
            quantity=proposal.proposed_quantity,
            price=proposal.proposed_price,
            status="SUBMITTED",
            trading_mode=mode.value,
            broker_name=broker_name if mode == TradingMode.HUMAN_APPROVED_LIVE else "PAPER",
        )
        session.add(order)
        await session.flush()

        # 4. Dispatch to Broker
        submission_dto = OrderSubmissionDTO(
            symbol=proposal.symbol,
            exchange=proposal.exchange,
            transaction_type=proposal.transaction_type,
            order_type=proposal.order_type,
            quantity=proposal.proposed_quantity,
            price=proposal.proposed_price,
        )

        if mode == TradingMode.PAPER_TRADING or broker_name.upper() == "PAPER":
            exec_result = await self._paper_broker.place_order(submission_dto)
        else:
            broker_adapter = self._live_brokers.get(broker_name.upper())
            if not broker_adapter or not await broker_adapter.is_authenticated():
                raise MarketMindException(f"Live broker {broker_name} is unauthenticated or not configured.", code="BROKER_UNAUTHENTICATED")
            exec_result = await broker_adapter.place_order(submission_dto)

        # 5. Order Reconciliation & Execution Record
        order.broker_order_id = exec_result.broker_order_id
        order.status = exec_result.status
        order.filled_quantity = exec_result.filled_quantity
        order.average_fill_price = exec_result.average_fill_price

        # Record Execution & update Holdings if FILLED
        if exec_result.status == "FILLED":
            execution = Execution(
                order_id=order.id,
                trade_id=exec_result.broker_order_id,
                executed_quantity=exec_result.filled_quantity,
                execution_price=exec_result.average_fill_price,
                brokerage_fee=exec_result.brokerage_fee,
                stt_fee=exec_result.stt_fee,
                exchange_charges=exec_result.exchange_charges,
            )
            session.add(execution)

            # Update / Create Holding
            h_stmt = select(PortfolioHolding).where(
                PortfolioHolding.portfolio_id == proposal.portfolio_id,
                PortfolioHolding.symbol == proposal.symbol,
            )
            h_res = await session.execute(h_stmt)
            holding = h_res.scalars().first()

            if proposal.transaction_type == "BUY":
                if holding:
                    total_qty = holding.quantity + exec_result.filled_quantity
                    total_cost = (float(holding.average_entry_price) * holding.quantity) + (exec_result.average_fill_price * exec_result.filled_quantity)
                    holding.average_entry_price = round(total_cost / total_qty, 4)
                    holding.quantity = total_qty
                    holding.stop_loss_price = proposal.stop_loss
                    holding.target_price = proposal.targets[0] if proposal.targets else None
                else:
                    holding = PortfolioHolding(
                        portfolio_id=proposal.portfolio_id,
                        symbol=proposal.symbol,
                        exchange=proposal.exchange,
                        quantity=exec_result.filled_quantity,
                        average_entry_price=exec_result.average_fill_price,
                        current_market_price=exec_result.average_fill_price,
                        stop_loss_price=proposal.stop_loss,
                        target_price=proposal.targets[0] if proposal.targets else None,
                        entry_thesis=proposal.trade_thesis,
                    )
                    session.add(holding)
            elif proposal.transaction_type == "SELL":
                if holding:
                    holding.quantity = max(0, holding.quantity - exec_result.filled_quantity)
                    if holding.quantity == 0:
                        await session.delete(holding)

        session.add(OrderEvent(
            order_id=order.id,
            event_type=exec_result.status,
            details=exec_result.model_dump(mode="json"),
        ))

        await session.commit()
        await session.refresh(order)
        return order


# Global execution engine singleton
execution_engine = ExecutionEngine()
