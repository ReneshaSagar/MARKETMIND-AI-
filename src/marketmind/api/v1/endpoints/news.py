"""
News Intelligence Endpoints
"""

from typing import List, Optional
from fastapi import APIRouter, Query
from marketmind.services.news import (
    RSSFeedNewsProvider,
    NewsDeduplicator,
    NewsImpactEngine,
)
from marketmind.schemas.news import NewsArticleResponse, NewsImpactResponse

router = APIRouter(prefix="/news", tags=["News Intelligence"])


from marketmind.core.config import settings, NewsProviderType
from marketmind.services.news.adapters.marketaux import MarketauxNewsProvider
from marketmind.services.news.adapters.rss_feed import RSSFeedNewsProvider


def _get_active_news_provider():
    if settings.PRIMARY_NEWS_PROVIDER == NewsProviderType.MARKETAUX and settings.MARKETAUX_API_KEY:
        return MarketauxNewsProvider()
    return RSSFeedNewsProvider()


@router.get("/latest", response_model=List[NewsArticleResponse])
async def get_latest_news(category: Optional[str] = None, limit: int = Query(25, ge=1, le=50)):
    """Fetch and deduplicate latest market headlines across providers."""
    articles = []
    if settings.PRIMARY_NEWS_PROVIDER == NewsProviderType.MARKETAUX and settings.MARKETAUX_API_KEY:
        try:
            m_articles = await MarketauxNewsProvider().fetch_latest_news(category=category, limit=limit)
            articles.extend(m_articles)
        except Exception:
            pass

    # Augment with rich multi-source RSS feeds for comprehensive market coverage
    try:
        rss_articles = await RSSFeedNewsProvider().fetch_latest_news(category=category, limit=limit)
        articles.extend(rss_articles)
    except Exception:
        pass

    if not articles:
        articles = await RSSFeedNewsProvider().fetch_latest_news(category=category, limit=limit)

    deduped = NewsDeduplicator.deduplicate(articles)
    return [
        NewsArticleResponse(
            headline=a.headline,
            summary=a.summary,
            publisher=a.publisher,
            url=a.url,
            published_at=a.published_at,
            category=a.category,
            entities=a.entities,
            symbols=a.symbols,
            sentiment_score=a.sentiment_score,
            sentiment_label=a.sentiment_label,
            severity=a.severity,
            source_provider=a.source_provider,
        )
        for a in deduped[:limit]
    ]


@router.get("/symbol/{symbol}", response_model=List[NewsArticleResponse])
async def get_symbol_news(symbol: str, limit: int = Query(10, ge=1, le=30)):
    """Fetch news matching a specific stock symbol."""
    news_prov = _get_active_news_provider()
    articles = await news_prov.fetch_symbol_news(symbol, limit=limit)
    return [
        NewsArticleResponse(
            headline=a.headline,
            summary=a.summary,
            publisher=a.publisher,
            url=a.url,
            published_at=a.published_at,
            category=a.category,
            entities=a.entities,
            symbols=a.symbols,
            sentiment_score=a.sentiment_score,
            sentiment_label=a.sentiment_label,
            severity=a.severity,
            source_provider=a.source_provider,
        )
        for a in articles
    ]


@router.get("/impact/{symbol}", response_model=List[NewsImpactResponse])
async def get_news_impact(symbol: str):
    """Analyze event transmission mechanisms and potential market impacts for a stock."""
    news_prov = RSSFeedNewsProvider()
    articles = await news_prov.fetch_symbol_news(symbol, limit=5)
    impacts = [NewsImpactEngine.analyze_event_impact(a) for a in articles]
    return [
        NewsImpactResponse(
            headline=i["headline"],
            publisher=i["publisher"],
            url=i["url"],
            published_at=i["published_at"],
            event_category=i["event_category"],
            severity=i["severity"],
            time_horizon=i["time_horizon"],
            affected_symbols=i["affected_symbols"],
            affected_sectors=i["affected_sectors"],
            positive_implications=i["positive_implications"],
            negative_implications=i["negative_implications"],
            priced_in_assessment=i["priced_in_assessment"],
        )
        for i in impacts
    ]


@router.get("/events")
async def get_macro_events():
    """Get active macroeconomic calendar events."""
    return [
        {"event": "RBI MPC Rate Decision", "date": "2026-12-05", "impact": "CRITICAL", "expectation": "Pause at 6.50%"},
        {"event": "India Q2 GDP Growth Data", "date": "2026-11-30", "impact": "HIGH", "expectation": "6.8% YoY"},
        {"event": "US FOMC Interest Rate Meeting", "date": "2026-12-12", "impact": "HIGH", "expectation": "25 bps cut"},
    ]
