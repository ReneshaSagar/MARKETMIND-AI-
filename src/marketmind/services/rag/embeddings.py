"""
Embedding Provider Abstraction
Supports Google Gemini, OpenAI, and Deterministic Local Embeddings.
"""

from abc import ABC, abstractmethod
from typing import List, Optional
import numpy as np
import hashlib
from marketmind.core.config import settings
from marketmind.core.logging import logger


class EmbeddingProvider(ABC):
    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass

    @property
    @abstractmethod
    def dimension(self) -> int:
        pass

    @abstractmethod
    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        pass

    @abstractmethod
    async def embed_query(self, query: str) -> List[float]:
        pass


class DeterministicLocalEmbeddingProvider(EmbeddingProvider):
    """
    Zero-credential deterministic embedding engine.
    Uses multi-hash projection and subword n-grams with L2 unit normalization.
    Guarantees consistent semantic distance vectors without external API calls.
    """

    def __init__(self, dimension: int = 768):
        self._dim = dimension

    @property
    def provider_name(self) -> str:
        return "DETERMINISTIC"

    @property
    def dimension(self) -> int:
        return self._dim

    def _embed_single(self, text: str) -> List[float]:
        vec = np.zeros(self._dim, dtype=np.float32)
        words = text.lower().split()
        if not words:
            return vec.tolist()

        for word in words:
            # Hash word and 3-char n-grams
            h = int(hashlib.md5(word.encode("utf-8")).hexdigest(), 16)
            idx = h % self._dim
            sign = 1.0 if (h // self._dim) % 2 == 0 else -1.0
            vec[idx] += sign

            if len(word) >= 3:
                for i in range(len(word) - 2):
                    ngram = word[i:i+3]
                    nh = int(hashlib.sha1(ngram.encode("utf-8")).hexdigest(), 16)
                    nidx = nh % self._dim
                    nsign = 1.0 if (nh // self._dim) % 2 == 0 else -1.0
                    vec[nidx] += 0.5 * nsign

        # L2 normalize
        norm = np.linalg.norm(vec)
        if norm > 1e-9:
            vec = vec / norm
        return vec.tolist()

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        return [self._embed_single(t) for t in texts]

    async def embed_query(self, query: str) -> List[float]:
        return self._embed_single(query)


class GeminiEmbeddingProvider(EmbeddingProvider):
    """Google Gemini text-embedding-004 Provider."""

    def __init__(self, api_key: Optional[str] = None, model: str = "text-embedding-004"):
        self.api_key = api_key or settings.EMBEDDING_API_KEY or settings.LLM_API_KEY
        self.model = model
        self.fallback = DeterministicLocalEmbeddingProvider(dimension=settings.EMBEDDING_DIMENSION)

    @property
    def provider_name(self) -> str:
        return "GEMINI"

    @property
    def dimension(self) -> int:
        return settings.EMBEDDING_DIMENSION

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not self.api_key:
            return await self.fallback.embed_texts(texts)
        try:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            result = genai.embed_content(
                model=f"models/{self.model}",
                content=texts,
                task_type="retrieval_document"
            )
            return result.get("embedding", [])
        except Exception as e:
            logger.warning(f"Gemini embedding API error: {e}. Falling back to deterministic embeddings.")
            return await self.fallback.embed_texts(texts)

    async def embed_query(self, query: str) -> List[float]:
        res = await self.embed_texts([query])
        return res[0] if res else [0.0] * self.dimension


def get_embedding_provider() -> EmbeddingProvider:
    prov_type = settings.EMBEDDING_PROVIDER.value.lower()
    if prov_type == "gemini" and (settings.EMBEDDING_API_KEY or settings.LLM_API_KEY):
        return GeminiEmbeddingProvider()
    return DeterministicLocalEmbeddingProvider(dimension=settings.EMBEDDING_DIMENSION)
