"""
Live Trades Staging Service (Architecture Section 8.2)
Controlled staging area for proposed orders. Requires deterministic risk validation,
ties approvals to exact order details, and invalidates approval on expiry or
material change in price, quantity, or risk.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import TradingMode, settings
from marketmind.core.events import event_bus
from marketmind.core.exceptions import (
    ApprovalExpiredException,
    KillSwitchActiveException,
    MarketMindException,
    PriceDriftException,
)
from marketmind.models.architecture import StagedTrade
from marketmind.models.portfolio import Order
from marketmind.schemas.contracts import (
    DataQualityStatus,
    DecisionMemoStatus,
    RiskPanelContract,
    RiskPanelStatus,
    StagedTradeContract,
    SynthesisContract,
)
from marketmind.services.portfolio import PortfolioManager
from marketmind.services.risk import risk_engine
from marketmind.services.trading import execution_engine


class LiveTradesStagingService:
    """Manages staged order proposals, strict revalidation, and mode-gated execution."""

    async def stage_from_synthesis(
        self,
        session: AsyncSession,
        synthesis: SynthesisContract,
        posture: DecisionMemoStatus,
        risk_panel: RiskPanelContract,
        portfolio_id: Optional[str] = None,
    ) -> Optional[StagedTradeContract]:
        # Only stage candidate trades that passed Risk Panel & data integrity checks
        if posture not in {DecisionMemoStatus.BUY_CANDIDATE, DecisionMemoStatus.SELL_CANDIDATE}:
            return None
        if risk_panel.risk_status in {RiskPanelStatus.REJECTED_BY_RISK, RiskPanelStatus.DEFERRED}:
            return None
        if synthesis.data_quality in {DataQualityStatus.STALE, DataQualityStatus.UNAVAILABLE}:
            return None
        if risk_engine.is_kill_switch_active:
            return None

        action_item = synthesis.possible_actions[0] if synthesis.possible_actions else {}
        sizing = action_item.get("sizing_preview") or {}
        if not sizing or int(sizing.get("recommended_quantity", 0)) <= 0:
            return None

        if not portfolio_id:
            portfolio = await PortfolioManager.get_or_create_default_portfolio(session, user_id="system_default_trader")
            portfolio_id = portfolio.id

        p_summary = await PortfolioManager.get_portfolio_summary(session, portfolio_id)
        side = str(sizing.get("side", "BUY")).upper()
        proposed_price = float(sizing["reference_entry_price"])
        stop_loss = float(sizing["stop_loss"])
        primary_target = float(sizing["primary_target"])
        secondary_target = float(sizing.get("secondary_target", primary_target))
        targets = [primary_target, secondary_target] if secondary_target != primary_target else [primary_target]
        qty = int(sizing["recommended_quantity"])

        # Deterministic risk gate check
        rc = risk_engine.validate_trade_proposal(
            symbol=synthesis.instrument,
            transaction_type=side,
            proposed_price=proposed_price,
            stop_loss=stop_loss,
            target_price=primary_target,
            requested_quantity=qty,
            portfolio_summary=p_summary,
        )
        if not rc.is_approved or rc.recommended_quantity <= 0:
            return None

        final_qty = rc.recommended_quantity
        proposal = await execution_engine.create_trade_proposal(
            session=session,
            portfolio_id=portfolio_id,
            symbol=synthesis.instrument,
            transaction_type=side,
            proposed_price=proposed_price,
            stop_loss=stop_loss,
            targets=targets,
            proposed_quantity=final_qty,
            trade_thesis=synthesis.executive_summary,
            invalidation_conditions=synthesis.invalidation_conditions,
        )

        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=settings.APPROVAL_TIMEOUT_SECONDS)
        entry_low = round(proposed_price * 0.998, 2)
        entry_high = round(proposed_price * 1.002, 2)

        staged = StagedTrade(
            synthesis_id=synthesis.synthesis_id,
            portfolio_id=portfolio_id,
            proposal_id=proposal.id,
            instrument=synthesis.instrument,
            exchange=str(synthesis.current_situation.get("exchange", "NSE")),
            side=side,
            order_type="LIMIT",
            quantity=final_qty,
            proposed_price=proposed_price,
            entry_zone_low=entry_low,
            entry_zone_high=entry_high,
            stop_loss=stop_loss,
            targets=targets,
            rationale=synthesis.executive_summary,
            supporting_evidence_ids=synthesis.evidence_ids,
            risk_checks=rc.to_dict(),
            data_freshness=synthesis.data_quality.value,
            expires_at=expires_at,
            approval_status="STAGED_AWAITING_APPROVAL",
        )
        session.add(staged)
        await session.flush()

        contract = self._to_contract(staged)
        await event_bus.publish("staging", {"type": "TRADE_STAGED", "staged_trade": contract.model_dump(mode="json")})
        return contract

    async def approve_staged_trade(
        self,
        session: AsyncSession,
        staged_trade_id: str,
        user_id: str,
        current_market_price: float,
        approved_quantity: Optional[int] = None,
        user_comment: Optional[str] = None,
    ) -> StagedTradeContract:
        if risk_engine.is_kill_switch_active:
            raise KillSwitchActiveException()

        stmt = select(StagedTrade).where(StagedTrade.id == staged_trade_id)
        staged = (await session.execute(stmt)).scalars().first()
        if not staged:
            raise MarketMindException(f"Staged trade {staged_trade_id} not found", code="STAGED_TRADE_NOT_FOUND")

        now = datetime.now(timezone.utc)
        exp = staged.expires_at.replace(tzinfo=timezone.utc) if staged.expires_at.tzinfo is None else staged.expires_at
        if now > exp:
            staged.approval_status = "EXPIRED"
            await session.commit()
            raise ApprovalExpiredException(staged.id, (now - exp).total_seconds())

        if approved_quantity is not None and approved_quantity != staged.quantity:
            staged.approval_status = "INVALIDATED_QUANTITY_CHANGED"
            await session.commit()
            raise MarketMindException(
                f"Quantity changed ({approved_quantity} != staged {staged.quantity}); restaging and fresh validation required.",
                code="QUANTITY_MISMATCH",
            )

        drift_pct = abs(current_market_price - float(staged.proposed_price)) / (float(staged.proposed_price) + 1e-9) * 100.0
        if drift_pct > settings.MAX_PRICE_DRIFT_PERCENT:
            staged.approval_status = "INVALIDATED_PRICE_DRIFT"
            await session.commit()
            raise PriceDriftException(
                approved_price=float(staged.proposed_price),
                current_price=current_market_price,
                drift_pct=drift_pct,
                max_pct=settings.MAX_PRICE_DRIFT_PERCENT,
            )

        if staged.proposal_id:
            await execution_engine.grant_human_approval(
                session=session,
                proposal_id=staged.proposal_id,
                user_id=user_id,
                current_market_price=current_market_price,
                user_comment=user_comment,
            )

        new_exp = now + timedelta(seconds=settings.APPROVAL_TIMEOUT_SECONDS)
        staged.expires_at = new_exp
        staged.approval_status = "HUMAN_APPROVED"
        staged.approved_snapshot = {
            "approved_by": user_id,
            "approved_at": now.isoformat(),
            "instrument": staged.instrument,
            "side": staged.side,
            "quantity": staged.quantity,
            "snapshot_price": current_market_price,
            "stop_loss": float(staged.stop_loss),
            "estimated_risk_amount": staged.risk_checks.get("estimated_risk_amount", 0.0),
            "user_comment": user_comment,
        }
        await session.commit()
        await session.refresh(staged)
        return self._to_contract(staged)

    async def execute_staged_trade(
        self,
        session: AsyncSession,
        staged_trade_id: str,
        current_market_price: float,
        mode: TradingMode = TradingMode.PAPER_TRADING,
        broker_name: str = "PAPER",
    ) -> Order:
        if risk_engine.is_kill_switch_active:
            raise KillSwitchActiveException()

        if mode == TradingMode.OBSERVATION:
            raise MarketMindException("Observation mode prohibits order execution.", code="OBSERVATION_MODE")

        stmt = select(StagedTrade).where(StagedTrade.id == staged_trade_id)
        staged = (await session.execute(stmt)).scalars().first()
        if not staged or not staged.proposal_id:
            raise MarketMindException("Staged trade or underlying proposal not found.", code="STAGED_TRADE_NOT_FOUND")

        # Revalidate risk & drift against approved snapshot when executing live
        if mode == TradingMode.HUMAN_APPROVED_LIVE:
            if staged.approval_status != "HUMAN_APPROVED" or not staged.approved_snapshot:
                raise MarketMindException("Explicit human approval tied to exact staged order required.", code="APPROVAL_REQUIRED")

            snap = staged.approved_snapshot
            snap_risk = float(snap.get("estimated_risk_amount", 0.0))
            curr_risk = abs(current_market_price - float(staged.stop_loss)) * staged.quantity
            if snap_risk > 0:
                risk_drift_pct = abs(curr_risk - snap_risk) / snap_risk * 100.0
                if risk_drift_pct > settings.MAX_RISK_DRIFT_PERCENT:
                    staged.approval_status = "INVALIDATED_RISK_DRIFT"
                    await session.commit()
                    raise MarketMindException(
                        f"Order risk drifted {risk_drift_pct:.2f}% (> {settings.MAX_RISK_DRIFT_PERCENT}%); approval invalidated.",
                        code="RISK_DRIFT_EXCEEDED",
                    )

        order = await execution_engine.execute_order(
            session=session,
            proposal_id=staged.proposal_id,
            current_market_price=current_market_price,
            mode=mode,
            broker_name=broker_name,
        )
        staged.approval_status = f"EXECUTED_{mode.value}"
        await session.commit()
        return order

    @staticmethod
    def _to_contract(staged: StagedTrade) -> StagedTradeContract:
        exp = staged.expires_at.replace(tzinfo=timezone.utc) if staged.expires_at.tzinfo is None else staged.expires_at
        return StagedTradeContract(
            staged_trade_id=staged.id,
            synthesis_id=staged.synthesis_id,
            portfolio_id=staged.portfolio_id,
            proposal_id=staged.proposal_id,
            instrument=staged.instrument,
            exchange=staged.exchange,
            side=staged.side,
            order_type=staged.order_type,
            quantity=staged.quantity,
            proposed_price=float(staged.proposed_price),
            entry_zone=(
                {"low": float(staged.entry_zone_low), "high": float(staged.entry_zone_high)}
                if staged.entry_zone_low is not None and staged.entry_zone_high is not None
                else None
            ),
            stop_loss=float(staged.stop_loss),
            targets=staged.targets or [],
            rationale=staged.rationale,
            supporting_evidence_ids=staged.supporting_evidence_ids or [],
            risk_checks=staged.risk_checks or {},
            data_freshness=staged.data_freshness,
            expires_at=exp,
            approval_status=staged.approval_status,
        )


live_trades_staging_service = LiveTradesStagingService()
