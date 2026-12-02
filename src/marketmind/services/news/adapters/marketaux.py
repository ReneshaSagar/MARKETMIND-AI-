"""
Marketaux Financial News Adapter
Official Documentation: https://www.marketaux.com/documentation
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Optional, List, Dict, Tuple, Any
import httpx
from marketmind.core.config import settings
from marketmind.core.exceptions import ProviderMissingCredentialsException, ProviderException
from marketmind.services.news.base import NewsProvider, NewsArticleDTO


class MarketauxNewsProvider(NewsProvider):
    """Marketaux Global & Indian Stock Market News API (30-min cache + persistent disk snapshot + daily quota breaker)."""

    BASE_URL = "https://api.marketaux.com/v1"
    _CACHE_TTL_SECONDS: float = 1800.0  # 30 minutes — preserves 100 req/day free tier
    _DISK_CACHE_PATH: Path = settings.DATA_DIR / "news_cache.json"
    _cache: Dict[str, Tuple[float, List[NewsArticleDTO]]] = {}
    _disk_loaded: bool = False
    _quota_exhausted_until: float = 0.0

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.MARKETAUX_API_KEY
        self._load_disk_cache()

    @classmethod
    def _serialize_article(cls, a: NewsArticleDTO) -> Dict[str, Any]:
        return {
            "headline": a.headline,
            "summary": a.summary,
            "publisher": a.publisher,
            "url": a.url,
            "published_at": a.published_at.isoformat() if a.published_at else datetime.now(timezone.utc).isoformat(),
            "category": a.category,
            "entities": a.entities,
            "symbols": a.symbols,
            "sentiment_score": a.sentiment_score,
            "sentiment_label": a.sentiment_label,
            "severity": a.severity,
            "source_provider": a.source_provider,
        }

    @classmethod
    def _deserialize_article(cls, d: Dict[str, Any]) -> NewsArticleDTO:
        return NewsArticleDTO(
            headline=d.get("headline", ""),
            summary=d.get("summary", ""),
            publisher=d.get("publisher", "Marketaux"),
            url=d.get("url", ""),
            published_at=cls._parse_ts(d.get("published_at")),
            category=d.get("category", "GENERAL"),
            entities=d.get("entities") or [],
            symbols=d.get("symbols") or ["MARKET"],
            sentiment_score=float(d.get("sentiment_score") or 0.0),
            sentiment_label=d.get("sentiment_label", "NEUTRAL"),
            severity=d.get("severity", "MEDIUM"),
            source_provider=d.get("source_provider", "MARKETAUX"),
        )

    @classmethod
    def _load_disk_cache(cls) -> None:
        if cls._disk_loaded:
            return
        cls._disk_loaded = True
        try:
            if cls._DISK_CACHE_PATH.exists():
                raw = json.loads(cls._DISK_CACHE_PATH.read_text(encoding="utf-8"))
                for key, entry in raw.items():
                    ts = float(entry.get("ts", 0.0))
                    arts = [cls._deserialize_article(item) for item in (entry.get("articles") or [])]
                    if arts:
                        cls._cache[key] = (ts, arts)
        except Exception:
            pass

    @classmethod
    def _save_disk_cache(cls) -> None:
        try:
            cls._DISK_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                key: {
                    "ts": ts,
                    "articles": [cls._serialize_article(a) for a in arts],
                }
                for key, (ts, arts) in cls._cache.items()
            }
            cls._DISK_CACHE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception:
            pass

    @property
    def provider_name(self) -> str:
        return "MARKETAUX"

    async def is_configured(self) -> bool:
        return bool(self.api_key)

    @classmethod
    def _is_quota_paused(cls) -> bool:
        return time.time() < cls._quota_exhausted_until

    @classmethod
    def _trip_quota_breaker(cls) -> None:
        # Pause Marketaux live requests for 2 hours when 402/429 daily limit is hit
        cls._quota_exhausted_until = time.time() + 7200.0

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
            return []

        cache_key = f"latest:{category or 'ALL'}"
        cached = self._cache.get(cache_key)
        # Serve fresh cache OR serve last saved disk snapshot if quota is exhausted
        if cached and ((time.time() - cached[0]) < self._CACHE_TTL_SECONDS or self._is_quota_paused()):
            return cached[1][:limit]
        if self._is_quota_paused():
            return []

        url = f"{self.BASE_URL}/news/all"
        params = {"api_token": self.api_key, "countries": "in,us", "limit": min(limit, 50)}

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, params=params)
                if response.status_code in (402, 429):
                    self._trip_quota_breaker()
                    return cached[1][:limit] if cached else []
                if response.status_code != 200:
                    return cached[1][:limit] if cached else []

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
                if articles:
                    self._cache[cache_key] = (time.time(), articles)
                    self._save_disk_cache()
                return articles
            except httpx.RequestError:
                return cached[1][:limit] if cached else []

    async def fetch_symbol_news(self, symbol: str, limit: int = 10) -> List[NewsArticleDTO]:
        if not await self.is_configured():
            return []

        clean_sym = symbol.strip().upper()
        cache_key = f"sym:{clean_sym}"
        cached = self._cache.get(cache_key)
        if cached and ((time.time() - cached[0]) < self._CACHE_TTL_SECONDS or self._is_quota_paused()):
            return cached[1][:limit]
        if self._is_quota_paused():
            return []

        url = f"{self.BASE_URL}/news/all"
        params = {"api_token": self.api_key, "symbols": clean_sym, "limit": limit}

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url, params=params)
                if response.status_code in (402, 429):
                    self._trip_quota_breaker()
                    return cached[1][:limit] if cached else []
                if response.status_code != 200:
                    return cached[1][:limit] if cached else []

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
                        symbols=[clean_sym],
                        source_provider=self.provider_name,
                    ))
                if articles:
                    self._cache[cache_key] = (time.time(), articles)
                    self._save_disk_cache()
                return articles
            except httpx.RequestError:
                return cached[1][:limit] if cached else []
