"""
Semantic and Structural Chunking Pipeline
Preserves document hierarchy, parent-child context, and metadata.
"""

from typing import List, Dict, Any, Optional
from marketmind.services.rag.parsers.document_parser import ParsedSection


class ChunkResult:
    def __init__(
        self,
        content: str,
        chunk_index: int,
        topic: str,
        section: str,
        page_number: Optional[int] = None,
        knowledge_category: str = "GENERAL_TRADING",
        difficulty_level: str = "INTERMEDIATE",
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.content = content
        self.chunk_index = chunk_index
        self.topic = topic
        self.section = section
        self.page_number = page_number
        self.knowledge_category = knowledge_category
        self.difficulty_level = difficulty_level
        self.metadata = metadata or {}


class SemanticChunker:
    """
    Intelligently chunks parsed document sections while maintaining hierarchical structure.
    """

    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 150):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk_sections(
        self,
        sections: List[ParsedSection],
        document_name: str,
    ) -> List[ChunkResult]:
        chunks: List[ChunkResult] = []
        chunk_idx = 0

        for section in sections:
            content = section.content.strip()
            if not content:
                continue

            # Determine category & difficulty heuristics
            category = self._infer_category(section.section_title, content)
            difficulty = self._infer_difficulty(content)

            # If section fits within chunk_size, keep it intact
            if len(content) <= self.chunk_size:
                full_text = f"[{section.section_title}]\n{content}"
                chunks.append(ChunkResult(
                    content=full_text,
                    chunk_index=chunk_idx,
                    topic=document_name,
                    section=section.section_title,
                    page_number=section.page_number,
                    knowledge_category=category,
                    difficulty_level=difficulty,
                    metadata=section.metadata,
                ))
                chunk_idx += 1
            else:
                # Sliding window split on sentences/paragraphs
                paragraphs = content.split("\n\n")
                current_chunk = []
                current_len = 0

                for para in paragraphs:
                    para = para.strip()
                    if not para:
                        continue
                    if current_len + len(para) > self.chunk_size and current_chunk:
                        chunk_text = f"[{section.section_title}]\n" + "\n\n".join(current_chunk)
                        chunks.append(ChunkResult(
                            content=chunk_text,
                            chunk_index=chunk_idx,
                            topic=document_name,
                            section=section.section_title,
                            page_number=section.page_number,
                            knowledge_category=category,
                            difficulty_level=difficulty,
                            metadata=section.metadata,
                        ))
                        chunk_idx += 1
                        # Retain overlap
                        current_chunk = [current_chunk[-1]] if current_chunk else []
                        current_len = len(current_chunk[0]) if current_chunk else 0

                    current_chunk.append(para)
                    current_len += len(para)

                if current_chunk:
                    chunk_text = f"[{section.section_title}]\n" + "\n\n".join(current_chunk)
                    chunks.append(ChunkResult(
                        content=chunk_text,
                        chunk_index=chunk_idx,
                        topic=document_name,
                        section=section.section_title,
                        page_number=section.page_number,
                        knowledge_category=category,
                        difficulty_level=difficulty,
                        metadata=section.metadata,
                    ))
                    chunk_idx += 1

        return chunks

    @staticmethod
    def _infer_category(title: str, text: str) -> str:
        t = f"{title} {text}".lower()
        if any(w in t for w in ["risk", "capital preservation", "drawdown", "stop-loss", "position size"]):
            return "RISK_MANAGEMENT"
        elif any(w in t for w in ["rsi", "macd", "moving average", "indicator", "bollinger", "candlestick"]):
            return "TECHNICAL_ANALYSIS"
        elif any(w in t for w in ["pe ratio", "ebitda", "balance sheet", "cash flow", "valuation"]):
            return "FUNDAMENTAL_ANALYSIS"
        elif any(w in t for w in ["rbi", "macro", "interest rate", "inflation", "gdp", "repo"]):
            return "MACROECONOMICS"
        elif any(w in t for w in ["option", "future", "call", "put", "strike", "greeks"]):
            return "DERIVATIVES"
        return "GENERAL_TRADING"

    @staticmethod
    def _infer_difficulty(text: str) -> str:
        t = text.lower()
        if any(w in t for w in ["gamma", "vega", "dcf", "black-scholes", "statistical arbitrage", "monte carlo"]):
            return "ADVANCED"
        elif any(w in t for w in ["macd", "divergence", "fibonacci", "breakout", "consolidation"]):
            return "INTERMEDIATE"
        return "BEGINNER"
