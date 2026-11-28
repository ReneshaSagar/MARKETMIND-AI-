"""
News Intelligence Package
"""

from marketmind.services.news.base import NewsProvider, NewsArticleDTO
from marketmind.services.news.deduplicator import NewsDeduplicator
from marketmind.services.news.impact_engine import NewsImpactEngine
from marketmind.services.news.adapters.rss_feed import RSSFeedNewsProvider
from marketmind.services.news.adapters.marketaux import MarketauxNewsProvider
from marketmind.services.news.adapters.newsapi import NewsAPINewsProvider
from marketmind.services.news.adapters.fmp import FMPNewsProvider
from marketmind.services.news.adapters.gdelt import GDELTNewsProvider

__all__ = [
    "NewsProvider",
    "NewsArticleDTO",
    "NewsDeduplicator",
    "NewsImpactEngine",
    "RSSFeedNewsProvider",
    "MarketauxNewsProvider",
    "NewsAPINewsProvider",
    "FMPNewsProvider",
    "GDELTNewsProvider",
]
