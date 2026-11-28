"""
Independent Deterministic Risk Management Engine
Enforces non-negotiable hard risk limits, volatility position sizing, and the emergency kill switch.
The LLM cannot override this engine under any circumstance.
"""

from typing import Dict, Any, List, Optional, Tuple
import math
from marketmind.core.config import settings
from marketmind.core.exceptions import RiskViolationException, KillSwitchActiveException
from marketmind.core.logging import logger


class RiskCheckResult:
    def __init__(
        self,
        is_approved: bool,
        violations: List[str],
        warnings: List[str],
        recommended_quantity: int,
        estimated_risk_amount: float,
        risk_reward_ratio: float,
        transaction_costs: Dict[str, float],
    ):
        self.is_approved = is_approved
        self.violations = violations
        self.warnings = warnings
        self.recommended_quantity = recommended_quantity
        self.estimated_risk_amount = estimated_risk_amount
        self.risk_reward_ratio = risk_reward_ratio
        self.transaction_costs = transaction_costs

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_approved": self.is_approved,
            "violations": self.violations,
            "warnings": self.warnings,
            "recommended_quantity": self.recommended_quantity,
            "estimated_risk_amount": round(self.estimated_risk_amount, 2),
            "risk_reward_ratio": round(self.risk_reward_ratio, 2),
            "transaction_costs": self.transaction_costs,
        }


class RiskEngine:
    """
    Capital preservation and pre-trade risk validation engine.
    """

    def __init__(self, kill_switch_active: bool = False):
        self._kill_switch = kill_switch_active or settings.KILL_SWITCH_ACTIVE

    @property
    def is_kill_switch_active(self) -> bool:
        return self._kill_switch

    def activate_kill_switch(self, reason: str = "Manual emergency halt triggered") -> None:
        self._kill_switch = True
        logger.critical(f"EMERGENCY KILL SWITCH ACTIVATED: {reason}")

    def deactivate_kill_switch(self, authenticated_user: str) -> None:
        self._kill_switch = False
        logger.warning(f"EMERGENCY KILL SWITCH DEACTIVATED by user: {authenticated_user}")

    # ==========================================
    # 1. TRANSACTION COST MODEL (Indian Equities)
    # ==========================================

    @staticmethod
    def calculate_indian_transaction_costs(price: float, quantity: int, transaction_type: str = "BUY") -> Dict[str, float]:
        """
        Estimate standard Indian equity delivery/intraday transaction costs:
        - Brokerage (Zerodha/Dhan flat Rs 20 or 0.03%)
        - STT (Securities Transaction Tax: 0.1% on delivery buy/sell)
        - Exchange turnover charges (NSE ~0.00325%)
        - SEBI turnover charges (~0.0001%)
        - Stamp duty (~0.015% on buy)
        - GST (18% on brokerage + exchange charges)
        """
        turnover = price * quantity
        brokerage = min(20.0, turnover * 0.0003)
        stt = turnover * 0.001 if transaction_type == "BUY" else turnover * 0.001
        exchange_charges = turnover * 0.0000325
        sebi_charges = turnover * 0.000001
        stamp_duty = turnover * 0.00015 if transaction_type == "BUY" else 0.0
        gst = (brokerage + exchange_charges) * 0.18
        total_costs = brokerage + stt + exchange_charges + sebi_charges + stamp_duty + gst

        return {
            "turnover": round(turnover, 2),
            "brokerage": round(brokerage, 2),
            "stt": round(stt, 2),
            "exchange_charges": round(exchange_charges, 2),
            "stamp_duty": round(stamp_duty, 2),
            "gst": round(gst, 2),
            "total_estimated_charges": round(total_costs, 2),
        }

    # ==========================================
    # 2. POSITION SIZING (Fixed Fractional / ATR)
    # ==========================================

    @classmethod
    def calculate_position_size(
        cls,
        total_capital: float,
        entry_price: float,
        stop_loss: float,
        max_risk_pct: float = 1.0,
        lot_size: int = 1,
    ) -> Tuple[int, float]:
        """
        Calculates position size using strict risk budgeting.
        Quantity = (Total Capital * Max Risk Pct) / |Entry Price - Stop Loss|
        """
        if entry_price <= 0 or stop_loss <= 0 or total_capital <= 0:
            return 0, 0.0

        risk_per_share = abs(entry_price - stop_loss)
        if risk_per_share <= 0:
            return 0, 0.0

        risk_budget = total_capital * (max_risk_pct / 100.0)
        raw_quantity = risk_budget / risk_per_share

        # Floor to integer lot size
        if lot_size > 1:
            quantity = int(raw_quantity // lot_size) * lot_size
        else:
            quantity = int(math.floor(raw_quantity))

        # Hard guard: do not exceed total capital
        max_shares_by_capital = int(total_capital // entry_price)
        quantity = min(quantity, max_shares_by_capital)

        actual_risk_amount = quantity * risk_per_share
        return quantity, actual_risk_amount

    # ==========================================
    # 3. PRE-TRADE COMPREHENSIVE VALIDATION
    # ==========================================

    def validate_trade_proposal(
        self,
        symbol: str,
        transaction_type: str,
        proposed_price: float,
        stop_loss: float,
        target_price: float,
        requested_quantity: int,
        portfolio_summary: Dict[str, Any],
        sector: Optional[str] = None,
    ) -> RiskCheckResult:
        """
        Executes pre-trade validation against hard portfolio limits.
        """
        violations: List[str] = []
        warnings: List[str] = []

        # 1. Kill Switch Check
        if self._kill_switch:
            raise KillSwitchActiveException()

        total_capital = float(portfolio_summary.get("total_capital", settings.MAX_CAPITAL_ALLOCATION))
        cash_balance = float(portfolio_summary.get("cash_balance", total_capital))
        open_positions = portfolio_summary.get("open_positions", [])
        daily_pnl_pct = float(portfolio_summary.get("daily_pnl_pct", 0.0))
        max_drawdown_pct = float(portfolio_summary.get("max_drawdown_pct", 0.0))
        sector_allocations = portfolio_summary.get("sector_allocations", {})

        # 2. Stop-Loss Validation
        if stop_loss <= 0:
            violations.append("Stop-loss must be strictly greater than zero.")
        if transaction_type.upper() == "BUY" and stop_loss >= proposed_price:
            violations.append(f"For BUY orders, stop-loss ({stop_loss:.2f}) must be strictly below entry price ({proposed_price:.2f}).")
        if transaction_type.upper() == "SELL" and stop_loss <= proposed_price:
            violations.append(f"For SHORT orders, stop-loss ({stop_loss:.2f}) must be strictly above entry price ({proposed_price:.2f}).")

        # 3. Risk/Reward Ratio Validation
        risk_distance = abs(proposed_price - stop_loss)
        reward_distance = abs(target_price - proposed_price) if target_price > 0 else 0.0
        rr_ratio = reward_distance / (risk_distance + 1e-9)

        if target_price > 0 and rr_ratio < settings.MIN_RISK_REWARD_RATIO:
            violations.append(
                f"Risk/Reward ratio ({rr_ratio:.2f}) is below the required minimum of {settings.MIN_RISK_REWARD_RATIO:.1f}."
            )

        # 4. Daily Loss Circuit Breaker
        if daily_pnl_pct <= -settings.MAX_DAILY_LOSS_PERCENT:
            violations.append(
                f"Daily portfolio loss limit reached ({daily_pnl_pct:.2f}% <= -{settings.MAX_DAILY_LOSS_PERCENT}%). New entries halted."
            )

        # 5. Maximum Drawdown Breaker
        if max_drawdown_pct >= settings.MAX_PORTFOLIO_DRAWDOWN_PERCENT:
            violations.append(
                f"Portfolio drawdown ({max_drawdown_pct:.2f}%) exceeds hard ceiling of {settings.MAX_PORTFOLIO_DRAWDOWN_PERCENT}%."
            )

        # 6. Max Concurrent Open Positions
        if len(open_positions) >= settings.MAX_OPEN_POSITIONS:
            violations.append(
                f"Maximum open position limit ({settings.MAX_OPEN_POSITIONS}) reached. Close an existing position before entering a new one."
            )

        # 7. Sector Exposure Ceiling
        if sector and sector in sector_allocations:
            curr_sector_pct = float(sector_allocations[sector])
            proposed_exposure_pct = ((proposed_price * requested_quantity) / total_capital) * 100.0
            if curr_sector_pct + proposed_exposure_pct > settings.MAX_SECTOR_EXPOSURE_PERCENT:
                violations.append(
                    f"Sector '{sector}' exposure would reach {curr_sector_pct + proposed_exposure_pct:.1f}%, exceeding max {settings.MAX_SECTOR_EXPOSURE_PERCENT}%."
                )

        # 8. Sizing & Capital Verification
        rec_qty, risk_amount = self.calculate_position_size(
            total_capital=total_capital,
            entry_price=proposed_price,
            stop_loss=stop_loss,
            max_risk_pct=settings.MAX_RISK_PER_TRADE_PERCENT,
        )

        final_qty = min(requested_quantity, rec_qty) if requested_quantity > 0 else rec_qty
        required_capital = final_qty * proposed_price
        if required_capital > cash_balance:
            violations.append(
                f"Insufficient cash balance (Required: INR {required_capital:,.2f}, Available: INR {cash_balance:,.2f})."
            )

        # 9. Transaction Costs Calculation
        costs = self.calculate_indian_transaction_costs(proposed_price, final_qty, transaction_type)

        is_approved = len(violations) == 0

        return RiskCheckResult(
            is_approved=is_approved,
            violations=violations,
            warnings=warnings,
            recommended_quantity=final_qty,
            estimated_risk_amount=risk_amount,
            risk_reward_ratio=rr_ratio,
            transaction_costs=costs,
        )


# Global singleton risk engine
risk_engine = RiskEngine()
