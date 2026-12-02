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
    """Fetch news matching a specific stock symbol (gracefully falls back to RSS if Marketaux quota is hit)."""
    articles = []
    news_prov = _get_active_news_provider()
    try:
        articles = await news_prov.fetch_symbol_news(symbol, limit=limit)
    except Exception:
        articles = []

    if not articles:
        try:
            articles = await RSSFeedNewsProvider().fetch_symbol_news(symbol, limit=limit)
        except Exception:
            articles = []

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


_MACRO_IMPACT_CACHE: dict = {}
_MACRO_CACHE_TTL_SECONDS: float = 600.0  # 10 minutes


@router.get("/macro-impact")
async def get_macro_industry_impact(
    symbols: Optional[str] = Query(None, description="Comma-separated symbols (owned + watchlist)"),
    limit: int = Query(15, ge=1, le=30),
):
    """
    Fetch live macro, geopolitical, commodity, and policy headlines and map their
    causal industry/supply-chain impact directly onto the user's tracked stocks
    (e.g., Middle East conflict / crude oil spike -> BPCL / RELIANCE refining margin headwind).
    """
    import asyncio
    import time
    import xml.etree.ElementTree as ET
    import httpx
    from marketmind.services.news.macro_impact import macro_impact_engine
    from marketmind.api.v1.endpoints.portfolio import _USER_WATCHLIST

    if symbols:
        tracked = sorted(set(s.strip().upper() for s in symbols.split(",") if s.strip()))
    else:
        tracked = sorted(set(_USER_WATCHLIST + ["SBIN", "INFY", "RELIANCE", "TCS"]))

    cache_key = ",".join(tracked)
    cached = _MACRO_IMPACT_CACHE.get(cache_key)
    if cached and (time.time() - cached["ts"]) < _MACRO_CACHE_TTL_SECONDS:
        payload = cached["payload"]
        return {
            **payload,
            "count": len(payload["items"][:limit]),
            "items": payload["items"][:limit],
        }

    user_industries = macro_impact_engine.get_industries_for_symbols(tracked)

    # Build targeted live macro RSS queries based on the user's actual industries
    macro_queries: List[str] = []
    if "OIL_REFINING_OMC" in user_industries or "UPSTREAM_ENERGY" in user_industries:
        macro_queries.append("crude+oil+OR+Middle+East+OR+OPEC+India+refining")
    if "INDIAN_IT" in user_industries or "SEMICONDUCTORS_AI" in user_industries:
        macro_queries.append("US+Federal+Reserve+OR+semiconductor+tariffs+AI+chips")
    if "INDIAN_BANKING" in user_industries:
        macro_queries.append("RBI+repo+rate+OR+India+inflation+banking+liquidity")
    if "AUTO_EV" in user_industries:
        macro_queries.append("EV+tariffs+OR+auto+supply+chain+lithium")
    if not macro_queries:
        macro_queries.append("global+markets+crude+oil+Federal+Reserve+RBI")

    raw_items: List[dict] = []

    async def _fetch_google_rss(query: str):
        url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
        try:
            async with httpx.AsyncClient(timeout=6.0, follow_redirects=True) as client:
                r = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
                if r.status_code != 200:
                    return []
                root = ET.fromstring(r.text)
                out = []
                for it in root.findall(".//item")[:8]:
                    title = (it.findtext("title") or "").strip()
                    link = (it.findtext("link") or "#").strip()
                    pub_date = (it.findtext("pubDate") or "").strip()
                    source_el = it.find("source")
                    publisher = (source_el.text or "Global Wire").strip() if source_el is not None else "Global Wire"
                    if title:
                        out.append({
                            "headline": title,
                            "summary": "",
                            "publisher": publisher,
                            "url": link,
                            "published_at": pub_date,
                        })
                return out
        except Exception:
            return []

    # Fetch live RSS macro feeds + latest financial news in parallel
    rss_tasks = [_fetch_google_rss(q) for q in macro_queries[:4]]
    rss_results = await asyncio.gather(*rss_tasks)
    for batch in rss_results:
        raw_items.extend(batch)

    # Also evaluate latest Marketaux / RSS feed articles
    try:
        latest = await RSSFeedNewsProvider().fetch_latest_news(limit=20)
        for a in latest:
            raw_items.append({
                "headline": a.headline,
                "summary": a.summary or "",
                "publisher": a.publisher,
                "url": a.url,
                "published_at": a.published_at.isoformat() if a.published_at else "",
            })
    except Exception:
        pass

    seen = set()
    impacted_feed = []
    for item in raw_items:
        key = item["headline"].strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)

        impact = macro_impact_engine.analyze_headline(
            headline=item["headline"],
            summary=item.get("summary", ""),
            tracked_symbols=tracked,
        )
        if impact:
            impacted_feed.append({
                "headline": item["headline"],
                "summary": item.get("summary", ""),
                "publisher": item["publisher"],
                "url": item["url"],
                "published_at": item["published_at"],
                "macro_theme": impact["macro_theme"],
                "industries": impact["industries"],
                "impacted_symbols": impact["impacted_symbols"],
                "impact_direction": impact["impact_direction"],
                "why_it_matters": impact["why_it_matters"],
            })

    result_payload = {
        "tracked_symbols": tracked,
        "tracked_industries": list(user_industries.keys()),
        "count": len(impacted_feed[:limit]),
        "items": impacted_feed[:30],
    }
    _MACRO_IMPACT_CACHE[cache_key] = {"ts": time.time(), "payload": result_payload}
    return {
        **result_payload,
        "count": len(impacted_feed[:limit]),
        "items": impacted_feed[:limit],
    }


@router.get("/events")
async def get_macro_events():
    """Get active macroeconomic calendar events."""
    return [
        {"event": "RBI MPC Rate Decision", "date": "2026-12-05", "impact": "CRITICAL", "expectation": "Pause at 6.50%"},
        {"event": "India Q2 GDP Growth Data", "date": "2026-11-30", "impact": "HIGH", "expectation": "6.8% YoY"},
        {"event": "US FOMC Interest Rate Meeting", "date": "2026-12-12", "impact": "HIGH", "expectation": "25 bps cut"},
    ]
