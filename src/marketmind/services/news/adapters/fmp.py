"""
Financial Modeling Prep (FMP) News Adapter
Official Documentation: https://site.financialmodelingprep.com/developer/docs
"""

from datetime import datetime, timezone
from typing import Optional, List
import httpx
from marketmind.core.config import settings
from marketmind.core.exceptions import ProviderMissingCredentialsException, ProviderException
from marketmind.services.news.base import NewsProvider, NewsArticleDTO


class FMPNewsProvider(NewsProvider):
    """Financial Modeling Prep News Provider."""

    BASE_URL = "https://financialmodelingprep.com/api/v3"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.FMP_API_KEY

    @property
    def provider_name(self) -> str:
        return "FMP"

    async def is_configured(self) -> bool:
        return bool(self.api_key)

    async def fetch_latest_news(self, category: Optional[str] = None, limit: int = 20) -> List[NewsArticleDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("FMP", ["FMP_API_KEY"])

        url = f"{self.BASE_URL}/fmp/articles"
        params = {"apikey": self.api_key, "page": 0, "size": limit}

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, params=params)
                if response.status_code != 200:
                    raise ProviderException("FMP", f"HTTP {response.status_code}", response.status_code)

                data = response.json().get("content", [])
                articles: List[NewsArticleDTO] = []
                for item in data:
                    articles.append(NewsArticleDTO(
                        headline=item.get("title", ""),
                        summary=item.get("content", "")[:300],
                        publisher=item.get("author", "FMP"),
                        url=item.get("link", ""),
                        published_at=datetime.fromisoformat(item.get("date", datetime.now(timezone.utc).isoformat())),
                        category=category or "FINANCIAL",
                        source_provider=self.provider_name,
                    ))
                return articles
            except httpx.RequestError as e:
                raise ProviderException("FMP", f"Network error: {str(e)}")

    async def fetch_symbol_news(self, symbol: str, limit: int = 10) -> List[NewsArticleDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("FMP", ["FMP_API_KEY"])

        url = f"{self.BASE_URL}/stock_news"
        params = {"apikey": self.api_key, "tickers": symbol, "limit": limit}

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, params=params)
                if response.status_code != 200:
                    raise ProviderException("FMP", f"HTTP {response.status_code}", response.status_code)

                data = response.json()
                articles: List[NewsArticleDTO] = []
                for item in data:
                    articles.append(NewsArticleDTO(
                        headline=item.get("title", ""),
                        summary=item.get("text", "")[:300],
                        publisher=item.get("site", "FMP"),
                        url=item.get("url", ""),
                        published_at=datetime.fromisoformat(item.get("publishedDate", datetime.now(timezone.utc).isoformat())),
                        category="COMPANY",
                        symbols=[symbol],
                        source_provider=self.provider_name,
                    ))
                return articles
            except httpx.RequestError as e:
                raise ProviderException("FMP", f"Network error: {str(e)}")
