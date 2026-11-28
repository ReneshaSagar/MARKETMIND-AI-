"""
Health and System Status Schemas
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    timestamp: datetime


class ProviderStatusItem(BaseModel):
    provider_name: str
    is_configured: bool
    data_status: str
    failure_count: int


class SystemStatusResponse(BaseModel):
    status: str
    version: str
    trading_mode: str
    kill_switch_active: bool
    database_connected: bool
    providers: List[ProviderStatusItem]
    timestamp: datetime
