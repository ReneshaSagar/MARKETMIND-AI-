"""
News Intelligence Models: NewsArticle, NewsEntity, NewsEventCluster
"""

from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Numeric, DateTime, JSON, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from marketmind.core.database import Base
from marketmind.models.base import TimestampMixin, generate_uuid, utc_now


class NewsArticle(Base, TimestampMixin):
    __tablename__ = "news_articles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    headline: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    publisher: Mapped[str] = mapped_column(String(100), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), unique=True, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="GENERAL")  # MACRO, EARNINGS, REGULATORY, SECTOR
    sentiment_score: Mapped[float] = mapped_column(Numeric(5, 4), default=0.0)  # -1.0 to +1.0
    sentiment_label: Mapped[str] = mapped_column(String(20), default="NEUTRAL")  # BULLISH, BEARISH, NEUTRAL
    severity: Mapped[str] = mapped_column(String(20), default="MEDIUM")  # LOW, MEDIUM, HIGH, CRITICAL
    cluster_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("news_event_clusters.id", ondelete="SET NULL"), nullable=True)

    entities: Mapped[List["NewsEntity"]] = relationship("NewsEntity", back_populates="article", cascade="all, delete-orphan")
    cluster: Mapped[Optional["NewsEventCluster"]] = relationship("NewsEventCluster", back_populates="articles")


class NewsEntity(Base, TimestampMixin):
    __tablename__ = "news_entities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    article_id: Mapped[str] = mapped_column(String(36), ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False)
    entity_name: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)  # COMPANY, SECTOR, INSTITUTION, COMMODITY
    symbol: Mapped[Optional[str]] = mapped_column(String(50), index=True, nullable=True)  # Matched NSE symbol
    relevance_score: Mapped[float] = mapped_column(Numeric(5, 4), default=1.0)

    article: Mapped["NewsArticle"] = relationship("NewsArticle", back_populates="entities")


class NewsEventCluster(Base, TimestampMixin):
    __tablename__ = "news_event_clusters"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    cluster_title: Mapped[str] = mapped_column(String(255), nullable=False)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    affected_symbols: Mapped[list] = mapped_column(JSON, default=list)
    impact_assessment: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    article_count: Mapped[int] = mapped_column(default=1)

    articles: Mapped[List["NewsArticle"]] = relationship("NewsArticle", back_populates="cluster")
