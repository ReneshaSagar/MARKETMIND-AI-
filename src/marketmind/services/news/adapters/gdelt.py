"""
GDELT Project Open Global Event News Adapter
Official Documentation: https://www.gdeltproject.org/
"""

from datetime import datetime, timezone
from typing import Optional, List
import httpx
from marketmind.services.news.base import NewsProvider, NewsArticleDTO


class GDELTNewsProvider(NewsProvider):
    """Open GDELT Global Event Data Project News Provider."""

    BASE_URL = "https://api.gdeltproject.org/api/v2/doc/doc"

    @property
    def provider_name(self) -> str:
        return "GDELT"

    async def is_configured(self) -> bool:
        return True  # Open, public API

    async def fetch_latest_news(self, category: Optional[str] = None, limit: int = 20) -> List[NewsArticleDTO]:
        query = "India economy OR stock market OR RBI"
        params = {
            "query": query,
            "mode": "artlist",
            "maxrecords": min(limit, 30),
            "format": "json",
            "sort": "date",
        }

        articles: List[NewsArticleDTO] = []
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(self.BASE_URL, params=params)
                if resp.status_code == 200:
                    data = resp.json().get("articles", [])
                    for item in data:
                        articles.append(NewsArticleDTO(
                            headline=item.get("title", ""),
                            summary="",
                            publisher=item.get("domain", "GDELT"),
                            url=item.get("url", ""),
                            published_at=datetime.now(timezone.utc),
                            category="GLOBAL_EVENTS",
                            source_provider=self.provider_name,
                        ))
        except Exception:
            pass
        return articles

    async def fetch_symbol_news(self, symbol: str, limit: int = 10) -> List[NewsArticleDTO]:
        return await self.fetch_latest_news(limit=limit)
