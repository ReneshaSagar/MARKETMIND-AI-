"""
Marketaux Financial News Adapter
Official Documentation: https://www.marketaux.com/documentation
"""

from datetime import datetime, timezone
from typing import Optional, List
import httpx
from marketmind.core.config import settings
from marketmind.core.exceptions import ProviderMissingCredentialsException, ProviderException
from marketmind.services.news.base import NewsProvider, NewsArticleDTO


class MarketauxNewsProvider(NewsProvider):
    """Marketaux Global & Indian Stock Market News API."""

    BASE_URL = "https://api.marketaux.com/v1"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.MARKETAUX_API_KEY

    @property
    def provider_name(self) -> str:
        return "MARKETAUX"

    async def is_configured(self) -> bool:
        return bool(self.api_key)

    @staticmethod
    def _parse_ts(raw_ts: Optional[str]) -> datetime:
        if not raw_ts:
            return datetime.now(timezone.utc)
        try:
            return datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
        except Exception:
            return datetime.now(timezone.utc)

    async def fetch_latest_news(self, category: Optional[str] = None, limit: int = 20) -> List[NewsArticleDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("Marketaux", ["MARKETAUX_API_KEY"])

        url = f"{self.BASE_URL}/news/all"
        params = {"api_token": self.api_key, "countries": "in,us", "limit": min(limit, 50)}

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, params=params)
                if response.status_code != 200:
                    raise ProviderException("Marketaux", f"HTTP {response.status_code}: {response.text}", response.status_code)

                data = response.json().get("data", [])
                articles: List[NewsArticleDTO] = []
                for item in data:
                    entities_raw = item.get("entities", [])
                    syms = [str(e.get("symbol")).upper() for e in entities_raw if e.get("symbol")]
                    ents = [str(e.get("name")) for e in entities_raw if e.get("name")]
                    sent_score = float(entities_raw[0].get("sentiment_score", 0.0) if entities_raw and entities_raw[0].get("sentiment_score") is not None else 0.0)
                    articles.append(NewsArticleDTO(
                        headline=item.get("title", ""),
                        summary=item.get("description", ""),
                        publisher=item.get("source", "Marketaux"),
                        url=item.get("url", ""),
                        published_at=self._parse_ts(item.get("published_at")),
                        category=category or "GENERAL",
                        entities=ents,
                        symbols=syms if syms else ["MARKET"],
                        sentiment_score=sent_score,
                        source_provider=self.provider_name,
                    ))
                return articles
            except httpx.RequestError as e:
                raise ProviderException("Marketaux", f"Network error: {str(e)}")

    async def fetch_symbol_news(self, symbol: str, limit: int = 10) -> List[NewsArticleDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("Marketaux", ["MARKETAUX_API_KEY"])

        url = f"{self.BASE_URL}/news/all"
        params = {"api_token": self.api_key, "symbols": symbol, "limit": limit}

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, params=params)
                if response.status_code != 200:
                    raise ProviderException("Marketaux", f"HTTP {response.status_code}", response.status_code)

                data = response.json().get("data", [])
                articles = []
                for item in data:
                    articles.append(NewsArticleDTO(
                        headline=item.get("title", ""),
                        summary=item.get("description", ""),
                        publisher=item.get("source", "Marketaux"),
                        url=item.get("url", ""),
                        published_at=self._parse_ts(item.get("published_at")),
                        category="COMPANY",
                        symbols=[symbol],
                        source_provider=self.provider_name,
                    ))
                return articles
            except httpx.RequestError as e:
                raise ProviderException("Marketaux", f"Network error: {str(e)}")
