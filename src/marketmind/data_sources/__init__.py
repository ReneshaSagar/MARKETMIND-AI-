"""
External Data Sources Package (Architecture Section 3)
Unifies News, Public Social Signals, SEC EDGAR Filings, Broker, and Exchange Feeds.
"""

from marketmind.data_sources.broker import BrokerFeedService, broker_feed_service
from marketmind.data_sources.exchange import ExchangeFeedService, exchange_feed_service
from marketmind.data_sources.news import NewsSourceAggregator, news_source_aggregator
from marketmind.data_sources.sec_edgar import SecEdgarClient, sec_edgar_client
from marketmind.data_sources.social import PublicSocialSignalProvider, social_signal_provider

__all__ = [
    "BrokerFeedService",
    "broker_feed_service",
    "ExchangeFeedService",
    "exchange_feed_service",
    "NewsSourceAggregator",
    "news_source_aggregator",
    "SecEdgarClient",
    "sec_edgar_client",
    "PublicSocialSignalProvider",
    "social_signal_provider",
]
