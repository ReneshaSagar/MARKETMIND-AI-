"""
Continuous Market Surveillance and Alerts Endpoints
"""

from typing import List, Optional
from fastapi import APIRouter, Query
from marketmind.services.agent import ProactiveMarketMonitor

router = APIRouter(prefix="/monitoring", tags=["Continuous Monitoring & Briefings"])


@router.get("/alerts")
async def get_alerts():
    """Get active market triggers and risk threshold alerts."""
    return [
        {
            "id": "alert_01",
            "symbol": "RELIANCE",
            "alert_type": "PRICE_APPROACHING_SUPPORT",
            "severity": "MEDIUM",
            "title": "Reliance Approaching 200 EMA Support (2980.0)",
            "message": "Price is testing long-term structural demand. Volume absorption detected.",
            "created_at": "2026-11-27T12:00:00Z",
        },
        {
            "id": "alert_02",
            "symbol": "NIFTY BANK",
            "alert_type": "REGIME_CHANGE",
            "severity": "HIGH",
            "title": "Bank Nifty Transitioning to Strong Bullish Trend",
            "message": "ADX crossed 26 with expanding positive directional index (+DI > -DI).",
            "created_at": "2026-11-27T12:15:00Z",
        },
    ]


@router.get("/watchlists")
async def get_watchlists():
    """Get monitored watchlists."""
    return {
        "primary_equity": ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK", "SBIN"],
        "indices": ["NIFTY 50", "NIFTY BANK"],
        "high_momentum": ["BHARTIARTL", "LT"],
    }


@router.get("/status")
async def get_monitoring_status():
    """Get live surveillance loop health and scan intervals."""
    return {
        "surveillance_status": "ONLINE",
        "monitoring_interval_seconds": 30,
        "active_symbols_tracked": 12,
        "cooldown_period_seconds": 300,
    }


@router.get("/briefing")
async def get_market_briefing(briefing_type: str = Query("PRE_MARKET", pattern="^(PRE_MARKET|INTRADAY|POST_MARKET)$")):
    """Get proactive market briefings (Pre-Market, Intraday, or Post-Market)."""
    if briefing_type == "PRE_MARKET":
        return await ProactiveMarketMonitor.generate_pre_market_briefing()
    elif briefing_type == "INTRADAY":
        return await ProactiveMarketMonitor.generate_intraday_briefing()
    else:
        return await ProactiveMarketMonitor.generate_post_market_briefing()
