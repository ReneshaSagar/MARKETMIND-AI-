"""
Agent Intelligence Endpoints
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.database import get_db
from marketmind.models.agent import AgentDecision, AgentRun
from marketmind.services.agent import master_agent
from marketmind.schemas.decision import AnalyzeRequest, AskQuestionRequest, DecisionResponse

router = APIRouter(prefix="/agent", tags=["Agent Intelligence"])


@router.post("/analyze", response_model=DecisionResponse)
async def analyze_stock(request: AnalyzeRequest, db: AsyncSession = Depends(get_db)):
    """Run full 15-step autonomous analysis and decision workflow on a stock."""
    try:
        result = await master_agent.analyze_symbol(
            session=db,
            symbol=request.symbol,
            timeframe=request.timeframe,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ask")
async def ask_agent(request: AskQuestionRequest, db: AsyncSession = Depends(get_db)):
    """Ask MarketMind AI questions grounded in the uploaded financial knowledge base and live quotes."""
    try:
        answer = await master_agent.answer_market_question(
            session=db,
            question=request.question,
            symbol=request.symbol,
        )
        return answer
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status")
async def get_agent_status():
    """Get active architecture subsystems and pipeline status."""
    return {
        "architecture": "EVIDENCE_TO_DECISION_PIPELINE_V2",
        "status": "ACTIVE",
        "subsystems": [
            "1. External Data Sources (News, Public Social Signals, SEC EDGAR Filings, Broker & Exchange Feeds)",
            "2. AI Agent Workers (News Agent, Quants / Tech Agent)",
            "3. Hypothesis Testing Loop (Hypothesis Generation -> Deterministic Simulation -> Evaluation & Refinement)",
            "4. Devil's Advocate & Risk Panel (Risk Analysis -> Critical Thesis Challenge -> Opposing Viewpoints)",
            "5. Knowledge Synthesis Engine (Data Compilation -> Multi-Horizon Insight Generation -> Consolidated Output)",
            "6. Integrated Dashboard View (Dashboard, Live Trades Staging, Final Decision Memo, Alerts, Chatbot RAG Context)",
        ],
        "default_mode": "OBSERVATION",
    }


@router.get("/decisions")
async def list_decisions(
    symbol: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve historical decision logs with audit trails."""
    stmt = select(AgentDecision).order_by(AgentDecision.created_at.desc())
    if symbol:
        stmt = stmt.where(AgentDecision.symbol == symbol.upper())
    stmt = stmt.limit(limit)
    res = await db.execute(stmt)
    records = res.scalars().all()

    return [
        {
            "id": r.id,
            "run_id": r.run_id,
            "symbol": r.symbol,
            "exchange": r.exchange,
            "decision": r.decision,
            "market_regime": r.market_regime,
            "timeframe": r.timeframe,
            "confidence": float(r.confidence),
            "bullish_count": len(r.bullish_evidence or []),
            "bearish_count": len(r.bearish_evidence or []),
            "created_at": r.created_at,
        }
        for r in records
    ]


@router.get("/decisions/{decision_id}")
async def get_decision_detail(decision_id: str, db: AsyncSession = Depends(get_db)):
    """Retrieve full decision explanation, evidence snapshot, and RAG citations."""
    stmt = select(AgentDecision).where(AgentDecision.id == decision_id)
    res = await db.execute(stmt)
    record = res.scalars().first()
    if not record:
        raise HTTPException(status_code=404, detail="Decision not found")

    return {
        "id": record.id,
        "run_id": record.run_id,
        "symbol": record.symbol,
        "exchange": record.exchange,
        "decision": record.decision,
        "market_regime": record.market_regime,
        "timeframe": record.timeframe,
        "entry_zone": {"low": float(record.entry_low), "high": float(record.entry_high)} if record.entry_low else None,
        "stop_loss": float(record.stop_loss) if record.stop_loss else None,
        "targets": record.targets,
        "risk_reward": float(record.risk_reward) if record.risk_reward else None,
        "confidence": float(record.confidence),
        "bullish_evidence": record.bullish_evidence,
        "bearish_evidence": record.bearish_evidence,
        "neutral_evidence": record.neutral_evidence,
        "news_context": record.news_context,
        "rag_sources": record.rag_sources,
        "invalidation_conditions": record.invalidation_conditions,
        "data_quality": record.data_quality,
        "human_approval_required": record.human_approval_required,
        "reasoning": record.reasoning,
        "limitations": record.limitations,
        "created_at": record.created_at,
    }
