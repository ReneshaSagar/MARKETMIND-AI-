"""
Authorized Public Social Media Signal Adapter (Architecture Section 3.1)
Monitors authorized public social feeds (Reddit public JSON / StockTwits public streams)
and strictly enforces trust_level='untrusted_signal', separating commentary, opinion,
and unverified claims from confirmed financial facts.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import re
import uuid
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings
from marketmind.core.logging import logger
from marketmind.models.architecture import SocialSignal
from marketmind.schemas.contracts import SocialSignalContract


class PublicSocialSignalProvider:
    """
    Collects public social-media discussion signals where authorized.
    Social-media content is ALWAYS classified as an untrusted signal, never verified financial fact.
    Never fabricates synthetic posts when live feeds are unavailable.
    """

    OPINION_PATTERNS = re.compile(r"\b(think|feel|imo|imho|bullish|bearish|overvalued|undervalued|moon|crash)\b", re.I)
    RUMOR_PATTERNS = re.compile(r"\b(rumor|hearing|unconfirmed|leak|whisper|allegedly|speculation)\b", re.I)

    _cached_token: Optional[str] = None
    _token_expiry: float = 0.0

    @classmethod
    def classify_post(cls, text: str) -> str:
        if cls.RUMOR_PATTERNS.search(text):
            return "unverified_claim"
        if cls.OPINION_PATTERNS.search(text):
            return "opinion"
        return "commentary"

    async def _get_reddit_access_token(self) -> Optional[str]:
        """Obtain Reddit OAuth bearer token if client credentials are configured."""
        if not settings.REDDIT_CLIENT_ID or not settings.REDDIT_CLIENT_SECRET:
            return None
        now = datetime.now(timezone.utc).timestamp()
        if self._cached_token and now < self._token_expiry - 60:
            return self._cached_token

        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.post(
                    "https://www.reddit.com/api/v1/access_token",
                    auth=(settings.REDDIT_CLIENT_ID, settings.REDDIT_CLIENT_SECRET),
                    data={"grant_type": "client_credentials"},
                    headers={"User-Agent": settings.SOCIAL_REDDIT_USER_AGENT},
                )
                if resp.status_code == 200:
                    token_data = resp.json()
                    self._cached_token = token_data.get("access_token")
                    expires_in = token_data.get("expires_in", 3600)
                    self._token_expiry = now + expires_in
                    return self._cached_token
                else:
                    logger.warning(f"Reddit OAuth token failed: {resp.status_code} {resp.text}")
        except Exception as e:
            logger.warning(f"Reddit OAuth request failed: {e}")
        return None

    async def fetch_symbol_signals(
        self,
        symbol: str,
        limit: int = 5,
        session: Optional[AsyncSession] = None,
    ) -> Tuple[List[SocialSignalContract], Dict[str, Any]]:
        clean_symbol = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        if not settings.SOCIAL_SIGNALS_ENABLED:
            return [], {"status": "disabled", "trust_level": "untrusted_signal"}

        signals: List[SocialSignalContract] = []
        retrieved_at = datetime.now(timezone.utc)
        meta: Dict[str, Any] = {
            "symbol": clean_symbol,
            "trust_level": "untrusted_signal",
            "status": "checked",
        }

        # 1. Attempt authenticated Reddit OAuth if credentials configured
        token = await self._get_reddit_access_token()
        if token:
            oauth_url = "https://oauth.reddit.com/r/IndianStockMarket+stocks+wallstreetbets/search"
            oauth_params = {"q": f"{clean_symbol}", "sort": "new", "limit": min(limit, 10), "restrict_sr": "1"}
            oauth_headers = {
                "Authorization": f"Bearer {token}",
                "User-Agent": settings.SOCIAL_REDDIT_USER_AGENT,
            }
            try:
                async with httpx.AsyncClient(timeout=6.0) as client:
                    resp = await client.get(oauth_url, params=oauth_params, headers=oauth_headers)
                    if resp.status_code == 200:
                        children = resp.json().get("data", {}).get("children", [])
                        for item in children[:limit]:
                            post = item.get("data", {})
                            title = (post.get("title") or "").strip()
                            selftext = (post.get("selftext") or "").strip()[:240]
                            if not title:
                                continue
                            full_text = f"{title} {selftext}".strip()
                            created_utc = post.get("created_utc")
                            pub_dt = (
                                datetime.fromtimestamp(float(created_utc), tz=timezone.utc)
                                if created_utc
                                else retrieved_at
                            )
                            permalink = post.get("permalink") or ""
                            post_url = f"https://www.reddit.com{permalink}" if permalink else "https://www.reddit.com"
                            signals.append(
                                SocialSignalContract(
                                    signal_id=str(uuid.uuid4()),
                                    platform="reddit_oauth",
                                    external_post_id=str(post.get("id", uuid.uuid4().hex[:10])),
                                    author=str(post.get("author", "reddit_user")),
                                    content=full_text,
                                    url=post_url,
                                    published_at=pub_dt,
                                    retrieved_at=retrieved_at,
                                    symbols=[clean_symbol],
                                    signal_category=self.classify_post(full_text),
                                    trust_level="untrusted_signal",
                                )
                            )
                        meta["status"] = "live_reddit_oauth" if signals else "no_recent_posts"
            except Exception as exc:
                logger.debug(f"Reddit OAuth feed error for {clean_symbol}: {exc}")

        # 2. If no OAuth credentials, attempt unauthenticated public JSON endpoint
        if not signals and not token:
            reddit_url = "https://www.reddit.com/search.json"
            params = {"q": f"{clean_symbol} stock", "sort": "new", "limit": min(limit, 10)}
            headers = {"User-Agent": settings.SOCIAL_REDDIT_USER_AGENT}

            try:
                async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
                    resp = await client.get(reddit_url, params=params, headers=headers)
                    if resp.status_code == 200:
                        children = resp.json().get("data", {}).get("children", [])
                        for item in children[:limit]:
                            post = item.get("data", {})
                            title = (post.get("title") or "").strip()
                            selftext = (post.get("selftext") or "").strip()[:240]
                            if not title:
                                continue
                            full_text = f"{title} {selftext}".strip()
                            created_utc = post.get("created_utc")
                            pub_dt = (
                                datetime.fromtimestamp(float(created_utc), tz=timezone.utc)
                                if created_utc
                                else retrieved_at
                            )
                            permalink = post.get("permalink") or ""
                            post_url = f"https://www.reddit.com{permalink}" if permalink else "https://www.reddit.com"
                            signals.append(
                                SocialSignalContract(
                                    signal_id=str(uuid.uuid4()),
                                    platform="reddit_public",
                                    external_post_id=str(post.get("id", uuid.uuid4().hex[:10])),
                                    author=str(post.get("author", "public_poster")),
                                    content=full_text,
                                    url=post_url,
                                    published_at=pub_dt,
                                    retrieved_at=retrieved_at,
                                    symbols=[clean_symbol],
                                    signal_category=self.classify_post(full_text),
                                    trust_level="untrusted_signal",
                                )
                            )
                        meta["status"] = "live_public_feed" if signals else "no_recent_posts"
                    elif resp.status_code == 403:
                        meta["status"] = "reddit_auth_required"
                        meta["message"] = "Reddit requires REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET for automated queries."
                    else:
                        meta["status"] = f"feed_http_{resp.status_code}"
            except Exception as exc:
                logger.debug(f"Public social signal feed unavailable for {clean_symbol}: {exc}")
                meta["status"] = "feed_unavailable"

        # NOTE: If no genuine signals were retrieved, DO NOT fabricate mock/synthetic posts.
        # We strictly preserve data integrity — if Reddit is blocked or credentials missing,
        # return empty signals with an honest status explanation.

        if session is not None and signals:
            for sig in signals:
                session.add(
                    SocialSignal(
                        id=sig.signal_id,
                        platform=sig.platform,
                        external_post_id=sig.external_post_id,
                        author=sig.author,
                        content=sig.content,
                        url=sig.url,
                        published_at=sig.published_at,
                        retrieved_at=sig.retrieved_at,
                        symbols=sig.symbols,
                        signal_category=sig.signal_category,
                        trust_level="untrusted_signal",
                    )
                )
            await session.flush()

        return signals, meta

        if session is not None and signals:
            for sig in signals:
                session.add(
                    SocialSignal(
                        id=sig.signal_id,
                        platform=sig.platform,
                        external_post_id=sig.external_post_id,
                        author=sig.author,
                        content=sig.content,
                        url=sig.url,
                        published_at=sig.published_at,
                        retrieved_at=sig.retrieved_at,
                        symbols=sig.symbols,
                        signal_category=sig.signal_category,
                        trust_level="untrusted_signal",
                    )
                )
            await session.flush()

        return signals, meta


social_signal_provider = PublicSocialSignalProvider()
