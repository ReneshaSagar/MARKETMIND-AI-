"""
NewsAPI Provider Adapter
Official Documentation: https://newsapi.org/docs
"""

from datetime import datetime, timezone
from typing import Optional, List
import httpx
from marketmind.core.config import settings
from marketmind.core.exceptions import ProviderMissingCredentialsException, ProviderException
from marketmind.services.news.base import NewsProvider, NewsArticleDTO


class NewsAPINewsProvider(NewsProvider):
    """NewsAPI Provider for broader global financial and macroeconomic headlines."""

    BASE_URL = "https://newsapi.org/v2"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.NEWSAPI_API_KEY

    @property
    def provider_name(self) -> str:
        return "NEWSAPI"

    async def is_configured(self) -> bool:
        return bool(self.api_key)

    async def fetch_latest_news(self, category: Optional[str] = None, limit: int = 20) -> List[NewsArticleDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("NewsAPI", ["NEWSAPI_API_KEY"])

        url = f"{self.BASE_URL}/top-headlines"
        params = {"apiKey": self.api_key, "category": "business", "country": "in", "pageSize": limit}

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, params=params)
                if response.status_code != 200:
                    raise ProviderException("NewsAPI", f"HTTP {response.status_code}", response.status_code)

                data = response.json().get("articles", [])
                articles: List[NewsArticleDTO] = []
                for item in data:
                    articles.append(NewsArticleDTO(
                        headline=item.get("title", ""),
                        summary=item.get("description", ""),
                        publisher=item.get("source", {}).get("name", "NewsAPI"),
                        url=item.get("url", ""),
                        published_at=datetime.fromisoformat(item.get("publishedAt", datetime.now(timezone.utc).isoformat()).replace("Z", "+00:00")),
                        category=category or "MACRO",
                        source_provider=self.provider_name,
                    ))
                return articles
            except httpx.RequestError as e:
                raise ProviderException("NewsAPI", f"Network error: {str(e)}")

    async def fetch_symbol_news(self, symbol: str, limit: int = 10) -> List[NewsArticleDTO]:
        if not await self.is_configured():
            raise ProviderMissingCredentialsException("NewsAPI", ["NEWSAPI_API_KEY"])

        url = f"{self.BASE_URL}/everything"
        params = {"apiKey": self.api_key, "q": f"{symbol} stock India", "pageSize": limit}

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, params=params)
                if response.status_code != 200:
                    raise ProviderException("NewsAPI", f"HTTP {response.status_code}", response.status_code)

                data = response.json().get("articles", [])
                articles: List[NewsArticleDTO] = []
                for item in data:
                    articles.append(NewsArticleDTO(
                        headline=item.get("title", ""),
                        summary=item.get("description", ""),
                        publisher=item.get("source", {}).get("name", "NewsAPI"),
                        url=item.get("url", ""),
                        published_at=datetime.fromisoformat(item.get("publishedAt", datetime.now(timezone.utc).isoformat()).replace("Z", "+00:00")),
                        category="COMPANY",
                        symbols=[symbol],
                        source_provider=self.provider_name,
                    ))
                return articles
            except httpx.RequestError as e:
                raise ProviderException("NewsAPI", f"Network error: {str(e)}")
