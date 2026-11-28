"""
Normalized Multi-Provider News Data Source (Architecture Section 3.1)
Separates confirmed reporting from commentary, opinion, and unverified claims,
deduplicates syndicated stories, and preserves source provenance and timestamps.
"""

from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional
from marketmind.services.news import (
    FMPNewsProvider,
    GDELTNewsProvider,
    MarketauxNewsProvider,
    NewsAPINewsProvider,
    NewsArticleDTO,
    NewsDeduplicator,
    NewsImpactEngine,
    RSSFeedNewsProvider,
)


class NewsSourceAggregator:
    """Aggregates and normalizes financial news across configured adapters."""

    COMMENTARY_REGEX = re.compile(
        r"\b(opinion|column|editorial|why\s+i|could|might|may|speculates|rumor|analyst\s+says|target\s+price)\b",
        re.I,
    )

    def __init__(self):
        self.providers = [
            MarketauxNewsProvider(),
            NewsAPINewsProvider(),
            FMPNewsProvider(),
            RSSFeedNewsProvider(),
            GDELTNewsProvider(),
        ]
        self._cache: Dict[str, Any] = {}

    @classmethod
    def classify_reporting_type(cls, article: NewsArticleDTO) -> str:
        text = f"{article.headline} {article.summary or ''}"
        if cls.COMMENTARY_REGEX.search(text):
            return "commentary_or_claim"
        return "confirmed_reporting"

    async def collect_symbol_news(self, symbol: str, limit: int = 8) -> List[Dict[str, Any]]:
        retrieved_at = datetime.now(timezone.utc)
        cache_key = f"{symbol.upper()}:{limit}"
        cached = self._cache.get(cache_key)
        if cached and (retrieved_at - cached["ts"]).total_seconds() < 60:
            return cached["items"]

        raw_articles: List[NewsArticleDTO] = []

        for provider in self.providers:
            if not await provider.is_configured():
                continue
            try:
                fetched = await provider.fetch_symbol_news(symbol, limit=limit)
                raw_articles.extend(fetched)
                if raw_articles:
                    break
            except Exception:
                continue

        deduped = NewsDeduplicator.deduplicate(raw_articles)[:limit]
        normalized: List[Dict[str, Any]] = []
        for art in deduped:
            entities = NewsImpactEngine.extract_entities_and_symbols(art.headline, art.summary)
            impact = NewsImpactEngine.analyze_event_impact(art)
            reporting_type = self.classify_reporting_type(art)
            normalized.append(
                {
                    "headline": art.headline,
                    "summary": art.summary or "",
                    "publisher": art.publisher,
                    "url": art.url,
                    "published_at": art.published_at,
                    "retrieved_at": retrieved_at,
                    "source_provider": art.source_provider,
                    "reporting_type": reporting_type,
                    "symbols": sorted(set((art.symbols or []) + entities["symbols"] + [symbol.upper()])),
                    "sectors": entities["sectors"],
                    "event_category": impact["event_category"],
                    "severity": impact["severity"],
                    "time_horizon": impact["time_horizon"],
                    "positive_implications": impact["positive_implications"],
                    "negative_implications": impact["negative_implications"],
                }
            )
        self._cache[cache_key] = {"ts": retrieved_at, "items": normalized}
        return normalized


news_source_aggregator = NewsSourceAggregator()
