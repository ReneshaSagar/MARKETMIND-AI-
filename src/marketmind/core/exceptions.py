"""
Domain Exceptions for MARKETMIND AI
"""

from typing import Optional, Any, Dict


class MarketMindException(Exception):
    """Base class for all domain exceptions."""
    def __init__(self, message: str, code: str = "INTERNAL_ERROR", details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}


class RiskViolationException(MarketMindException):
    """Raised when a trading action violates hard risk limits."""
    def __init__(self, message: str, limit_name: str, current_value: Any, limit_value: Any):
        super().__init__(
            message=message,
            code="RISK_LIMIT_VIOLATION",
            details={
                "limit_name": limit_name,
                "current_value": current_value,
                "limit_value": limit_value,
            }
        )


class KillSwitchActiveException(MarketMindException):
    """Raised when an operation is attempted while the emergency kill switch is active."""
    def __init__(self, message: str = "Emergency kill switch is ACTIVE. All trading operations blocked."):
        super().__init__(message=message, code="KILL_SWITCH_ACTIVE")


class ApprovalExpiredException(MarketMindException):
    """Raised when human approval token has expired."""
    def __init__(self, approval_id: str, elapsed_seconds: float):
        super().__init__(
            message=f"Trade approval {approval_id} has expired ({elapsed_seconds:.1f}s elapsed).",
            code="APPROVAL_EXPIRED",
            details={"approval_id": approval_id, "elapsed_seconds": elapsed_seconds}
        )


class PriceDriftException(MarketMindException):
    """Raised when market price has moved beyond tolerance since approval."""
    def __init__(self, approved_price: float, current_price: float, drift_pct: float, max_pct: float):
        super().__init__(
            message=f"Price drifted {drift_pct:.2f}% (max allowed: {max_pct:.2f}%). Fresh approval required.",
            code="PRICE_DRIFT_EXCEEDED",
            details={
                "approved_price": approved_price,
                "current_price": current_price,
                "drift_pct": drift_pct,
                "max_drift_pct": max_pct,
            }
        )


class ProviderException(MarketMindException):
    """Raised when an external market data, news, or broker provider encounters an error."""
    def __init__(self, provider: str, message: str, status_code: Optional[int] = None):
        super().__init__(
            message=f"Provider '{provider}' error: {message}",
            code="PROVIDER_ERROR",
            details={"provider": provider, "status_code": status_code}
        )


class ProviderMissingCredentialsException(ProviderException):
    """Raised when an action is attempted on an unconfigured provider."""
    def __init__(self, provider: str, required_keys: list[str]):
        super().__init__(
            provider=provider,
            message=f"Provider requires missing credentials: {', '.join(required_keys)}. Running in fallback/simulated mode.",
            status_code=401
        )
        self.code = "PROVIDER_CREDENTIALS_MISSING"


class DataQualityException(MarketMindException):
    """Raised when market data fails integrity checks (stale, missing candles, irregular spreads)."""
    def __init__(self, symbol: str, issue: str):
        super().__init__(
            message=f"Data quality check failed for {symbol}: {issue}",
            code="DATA_QUALITY_ISSUE",
            details={"symbol": symbol, "issue": issue}
        )
