"""
Health, Readiness, and System Status Endpoints
"""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings
from marketmind.core.database import get_db
from marketmind.services.market_data import market_data_registry
from marketmind.services.risk import risk_engine
from marketmind.schemas.system import HealthResponse, SystemStatusResponse, ProviderStatusItem

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def get_health():
    return HealthResponse(
        status="HEALTHY",
        version=settings.VERSION,
        environment=settings.ENVIRONMENT.value,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/health/live", response_model=HealthResponse)
async def get_liveness():
    return HealthResponse(
        status="ALIVE",
        version=settings.VERSION,
        environment=settings.ENVIRONMENT.value,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/health/ready", response_model=HealthResponse)
async def get_readiness(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        return HealthResponse(
            status="READY",
            version=settings.VERSION,
            environment=settings.ENVIRONMENT.value,
            timestamp=datetime.now(timezone.utc),
        )
    except Exception:
        return HealthResponse(
            status="DATABASE_UNAVAILABLE",
            version=settings.VERSION,
            environment=settings.ENVIRONMENT.value,
            timestamp=datetime.now(timezone.utc),
        )


@router.get("/system/status", response_model=SystemStatusResponse)
async def get_system_status(db: AsyncSession = Depends(get_db)):
    db_ok = True
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    raw_providers = await market_data_registry.get_provider_statuses()
    provider_items = [
        ProviderStatusItem(
            provider_name=p["provider_name"],
            is_configured=p["is_configured"],
            data_status=p["data_status"],
            failure_count=p["failure_count"],
        )
        for p in raw_providers
    ]

    return SystemStatusResponse(
        status="OPERATIONAL",
        version=settings.VERSION,
        trading_mode=settings.DEFAULT_TRADING_MODE.value,
        kill_switch_active=risk_engine.is_kill_switch_active,
        database_connected=db_ok,
        providers=provider_items,
        timestamp=datetime.now(timezone.utc),
    )
