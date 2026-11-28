"""
ConnectedBroker and ApiProviderConfig Models
"""

from typing import Optional
from sqlalchemy import String, Boolean, JSON, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from marketmind.core.database import Base
from marketmind.models.base import TimestampMixin, generate_uuid


class ConnectedBroker(Base, TimestampMixin):
    __tablename__ = "connected_brokers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    broker_name: Mapped[str] = mapped_column(String(50), nullable=False)  # ZERODHA, UPSTOX, DHAN, ANGEL_ONE
    account_id: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_live_enabled: Mapped[bool] = mapped_column(Boolean, default=False)  # Requires human activation
    connection_status: Mapped[str] = mapped_column(String(50), default="AWAITING_CREDENTIALS")
    token_expiry: Mapped[Optional[DateTime]] = mapped_column(DateTime(timezone=True), nullable=True)
    credentials_encrypted: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class ApiProviderConfig(Base, TimestampMixin):
    __tablename__ = "api_provider_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    provider_type: Mapped[str] = mapped_column(String(50), nullable=False)  # MARKET_DATA, NEWS, LLM, EMBEDDING
    provider_name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(50), default="CONFIGURED")
    rate_limit_per_minute: Mapped[int] = mapped_column(default=60)
    config_settings: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
