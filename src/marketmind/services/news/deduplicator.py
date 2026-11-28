"""
News Deduplication, Near-Duplicate Clustering, and Recirculation Detection
"""

import hashlib
import re
from typing import List, Dict, Set, Tuple
from marketmind.services.news.base import NewsArticleDTO


class NewsDeduplicator:
    """
    Deduplicates news stories and clusters multi-source reporting of the same market event.
    """

    @staticmethod
    def compute_hash(text: str) -> str:
        clean = re.sub(r"[^\w\s]", "", text.lower()).strip()
        return hashlib.sha256(clean.encode("utf-8")).hexdigest()

    @staticmethod
    def tokenize(text: str) -> Set[str]:
        words = re.findall(r"\b[a-zA-Z]{3,}\b", text.lower())
        stopwords = {
            "the", "and", "for", "with", "that", "this", "from", "after", "says", "said",
            "will", "have", "has", "over", "into", "been", "market", "stock", "shares"
        }
        return set(w for w in words if w not in stopwords)

    @classmethod
    def similarity(cls, text_a: str, text_b: str) -> float:
        """Jaccard similarity between two token sets."""
        set_a = cls.tokenize(text_a)
        set_b = cls.tokenize(text_b)
        if not set_a or not set_b:
            return 0.0
        intersection = len(set_a.intersection(set_b))
        union = len(set_a.union(set_b))
        return intersection / union if union > 0 else 0.0

    @classmethod
    def deduplicate(cls, articles: List[NewsArticleDTO], threshold: float = 0.55) -> List[NewsArticleDTO]:
        """Filter out duplicates and near-duplicates, preserving the earliest published article."""
        unique_articles: List[NewsArticleDTO] = []
        seen_hashes: Set[str] = set()

        # Sort by published timestamp ascending
        sorted_articles = sorted(articles, key=lambda a: a.published_at)

        for art in sorted_articles:
            h = cls.compute_hash(art.headline)
            if h in seen_hashes:
                continue

            # Check near-duplicates against existing unique articles
            is_duplicate = False
            for existing in unique_articles:
                if cls.similarity(art.headline, existing.headline) >= threshold:
                    is_duplicate = True
                    break

            if not is_duplicate:
                seen_hashes.add(h)
                unique_articles.append(art)

        return unique_articles
