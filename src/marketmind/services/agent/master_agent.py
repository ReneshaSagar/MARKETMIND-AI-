"""
MARKETMIND MASTER AGENT / PIPELINE FACADE
Delegates directly to the revised Architecture Pipeline Orchestrator
(External Sources -> AI Agent Workers -> Hypothesis Loop -> Devil's Advocate & Risk Panel
-> Knowledge Synthesis Engine -> Dashboard / Staging / Decision Memo / Alerts / Chatbot RAG).
"""

from typing import Any, Dict, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.logging import logger


class MarketMindMasterAgent:
    """
    Unified facade coordinating the revised 6-subsystem MARKETMIND AI architecture.
    """

    @classmethod
    async def analyze_symbol(
        cls,
        session: AsyncSession,
        symbol: str,
        timeframe: str = "15m",
        portfolio_summary: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from marketmind.workers import architecture_pipeline_orchestrator

        logger.info(f"Executing end-to-end architecture pipeline for {symbol} ({timeframe})")
        return await architecture_pipeline_orchestrator.execute_pipeline(
            session=session,
            symbol=symbol,
            timeframe=timeframe,
            portfolio_summary_override=portfolio_summary,
        )

    @classmethod
    async def answer_market_question(
        cls,
        session: AsyncSession,
        question: str,
        symbol: Optional[str] = None,
    ) -> Dict[str, Any]:
        from marketmind.outputs import chatbot_rag_context_service

        return await chatbot_rag_context_service.answer_question(
            session=session,
            question=question,
            symbol=symbol,
        )


master_agent = MarketMindMasterAgent()
