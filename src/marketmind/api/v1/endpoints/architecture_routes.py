"""
REST API Routes for the Revised MARKETMIND AI Architecture
Covers:
1. End-to-End Pipeline Orchestration (/pipeline)
2. External Data Sources: SEC EDGAR Filings & Untrusted Social Signals (/filings, /social)
3. AI Agent Workers & Persisted Evidence (/workers, /evidence)
4. Hypothesis Testing Loop & Deterministic Simulations (/hypotheses, /simulations)
5. Devil's Advocate & Risk Panel (/risk-panel)
6. Knowledge Synthesis Engine (/synthesis)
7. Integrated Dashboard View, Live Trades Staging, Final Decision Memos, Chatbot RAG Context
   (/dashboard, /staging, /memos, /chat)
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.agents import (
    devil_advocate_risk_panel,
    news_agent_worker,
    quants_tech_agent_worker,
)
from marketmind.core.config import TradingMode
from marketmind.core.database import get_db
from marketmind.data_sources import (
    exchange_feed_service,
    sec_edgar_client,
    social_signal_provider,
)
from marketmind.hypothesis_testing import hypothesis_testing_loop
from marketmind.models.agent import AgentRun
from marketmind.models.architecture import (
    DecisionMemo,
    EvidenceRecord,
    HypothesisRecordModel,
    RiskPanelReview,
    SecFiling,
    SimulationRun,
    StagedTrade,
    SynthesisRecordModel,
)
from marketmind.outputs import (
    chatbot_rag_context_service,
    integrated_dashboard_service,
)
from marketmind.schemas.contracts import (
    IntegratedDashboardContract,
    PipelineRunRequest,
)
from marketmind.schemas.decision import AskQuestionRequest
from marketmind.schemas.trading import OrderResponse
from marketmind.services.market_data import market_data_registry
from marketmind.trading.staging import live_trades_staging_service
from marketmind.workers import architecture_pipeline_orchestrator

router = APIRouter()


class StagedApprovePayload(BaseModel):
    current_market_price: float
    approved_quantity: Optional[int] = None
    user_comment: Optional[str] = None


# ==============================================================================
# 1. END-TO-END ARCHITECTURE PIPELINE
# ==============================================================================

@router.post("/pipeline/run", tags=["Architecture Pipeline"])
async def run_architecture_pipeline(
    request: PipelineRunRequest, db: AsyncSession = Depends(get_db)
):
    """Execute the full 11-step Evidence-to-Decision Architecture Pipeline."""
    return await architecture_pipeline_orchestrator.execute_pipeline(
        session=db,
        symbol=request.symbol,
        exchange=request.exchange,
        timeframe=request.timeframe,
        stage_candidate_trade=request.stage_candidate_trade,
        max_hypothesis_iterations=request.max_hypothesis_iterations,
    )


@router.get("/pipeline/runs/{run_id}", tags=["Architecture Pipeline"])
async def get_pipeline_run(run_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(AgentRun).where(AgentRun.id == run_id)
    run = (await db.execute(stmt)).scalars().first()
    if not run:
        raise HTTPException(status_code=404, detail="Pipeline run not found")
    return {
        "run_id": run.id,
        "run_type": run.run_type,
        "symbol": run.symbol,
        "status": run.status,
        "stages_executed": run.tools_invoked,
        "errors": run.errors,
        "execution_time_ms": run.execution_time_ms,
        "start_time": run.start_time,
        "end_time": run.end_time,
    }


# ==============================================================================
# 2. EXTERNAL DATA SOURCES: SEC EDGAR & SOCIAL SIGNALS
# ==============================================================================

@router.get("/filings/sec/{symbol}", tags=["External Data Sources"])
async def get_sec_edgar_filings(
    symbol: str,
    limit: int = Query(5, ge=1, le=25),
    db: AsyncSession = Depends(get_db),
):
    """Ingest and inspect SEC EDGAR filings (10-K, 10-Q, 8-K, 20-F, 6-K, Form 4, amendments)."""
    filings, meta = await sec_edgar_client.fetch_company_filings(symbol, limit=limit, session=db)
    return {
        "symbol": symbol.upper(),
        "metadata": meta,
        "filings": [f.model_dump(mode="json") for f in filings],
    }


@router.get("/filings/sec", tags=["External Data Sources"])
async def list_stored_sec_filings(
    limit: int = Query(20, ge=1, le=100), db: AsyncSession = Depends(get_db)
):
    stmt = select(SecFiling).order_by(SecFiling.filing_date.desc()).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "filing_id": r.id,
            "cik": r.cik,
            "symbol": r.symbol,
            "company_name": r.company_name,
            "filing_type": r.filing_type,
            "accession_number": r.accession_number,
            "is_amendment": r.is_amendment,
            "filing_date": r.filing_date,
            "source_url": r.source_url,
            "data_quality": r.data_quality,
        }
        for r in rows
    ]


@router.get("/social/signals/{symbol}", tags=["External Data Sources"])
async def get_public_social_signals(
    symbol: str,
    limit: int = Query(5, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
):
    """Fetch public social-media signals explicitly marked as untrusted_signal."""
    signals, meta = await social_signal_provider.fetch_symbol_signals(symbol, limit=limit, session=db)
    return {
        "symbol": symbol.upper(),
        "metadata": meta,
        "signals": [s.model_dump(mode="json") for s in signals],
    }


# ==============================================================================
# 3. AI AGENT WORKERS & PERSISTED EVIDENCE
# ==============================================================================

@router.post("/workers/news-agent/run", tags=["AI Agent Workers"])
async def run_news_agent_endpoint(symbol: str, db: AsyncSession = Depends(get_db)):
    out = await news_agent_worker.run(symbol=symbol, session=db)
    return out.model_dump(mode="json")


@router.post("/workers/quants-agent/run", tags=["AI Agent Workers"])
async def run_quants_agent_endpoint(
    symbol: str,
    exchange: str = "NSE",
    timeframe: str = "15m",
    db: AsyncSession = Depends(get_db),
):
    news_out = await news_agent_worker.run(symbol=symbol, session=db)
    quants_out = await quants_tech_agent_worker.run(
        symbol=symbol, news_output=news_out, exchange=exchange, timeframe=timeframe, session=db
    )
    return quants_out.model_dump(mode="json")


@router.get("/evidence", tags=["AI Agent Workers"])
async def list_evidence_records(
    instrument: Optional[str] = None,
    producer: Optional[str] = None,
    limit: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(EvidenceRecord).order_by(EvidenceRecord.observed_at.desc())
    if instrument:
        stmt = stmt.where(EvidenceRecord.instrument == instrument.upper())
    if producer:
        stmt = stmt.where(EvidenceRecord.producer == producer)
    rows = (await db.execute(stmt.limit(limit))).scalars().all()
    return [
        {
            "evidence_id": r.id,
            "schema_version": r.schema_version,
            "producer": r.producer,
            "evidence_type": r.evidence_type,
            "evidential_status": r.evidential_status,
            "instrument": r.instrument,
            "observed_at": r.observed_at,
            "source": {"name": r.source_name, "url": r.source_url},
            "summary": r.summary,
            "facts": r.facts,
            "claims": r.claims,
            "limitations": r.limitations,
            "data_quality": r.data_quality,
        }
        for r in rows
    ]


@router.get("/evidence/{evidence_id}", tags=["AI Agent Workers"])
async def get_evidence_record(evidence_id: str, db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(EvidenceRecord).where(EvidenceRecord.id == evidence_id))).scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail="Evidence record not found")
    return {
        "evidence_id": row.id,
        "schema_version": row.schema_version,
        "run_id": row.run_id,
        "producer": row.producer,
        "evidence_type": row.evidence_type,
        "evidential_status": row.evidential_status,
        "instrument": row.instrument,
        "timeframe": row.timeframe,
        "observed_at": row.observed_at,
        "source": {"name": row.source_name, "url": row.source_url},
        "summary": row.summary,
        "facts": row.facts,
        "claims": row.claims,
        "limitations": row.limitations,
        "payload": row.payload,
        "data_quality": row.data_quality,
    }


# ==============================================================================
# 4. HYPOTHESIS TESTING LOOP & DETERMINISTIC SIMULATIONS
# ==============================================================================

@router.post("/hypotheses/test", tags=["Hypothesis Testing"])
async def run_hypothesis_loop_endpoint(
    symbol: str,
    exchange: str = "NSE",
    timeframe: str = "15m",
    max_iterations: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    news_out = await news_agent_worker.run(symbol=symbol, session=db)
    bundle = await exchange_feed_service.fetch_verified_market_bundle(symbol, exchange, timeframe, limit=120)
    quants_out = await quants_tech_agent_worker.run(
        symbol=symbol, news_output=news_out, exchange=exchange, timeframe=timeframe, session=db, market_bundle_override=bundle
    )
    loop_out = await hypothesis_testing_loop.run_loop(
        quants_output=quants_out,
        candles=bundle["candles"],
        max_iterations=max_iterations,
        session=db,
    )
    return loop_out.model_dump(mode="json")


@router.get("/hypotheses", tags=["Hypothesis Testing"])
async def list_hypotheses(
    instrument: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(HypothesisRecordModel).order_by(HypothesisRecordModel.created_at.desc())
    if instrument:
        stmt = stmt.where(HypothesisRecordModel.instrument == instrument.upper())
    if status:
        stmt = stmt.where(HypothesisRecordModel.status == status)
    rows = (await db.execute(stmt.limit(limit))).scalars().all()
    return [
        {
            "hypothesis_id": r.id,
            "parent_hypothesis_id": r.parent_hypothesis_id,
            "iteration": r.iteration,
            "instrument": r.instrument,
            "timeframe": r.timeframe,
            "statement": r.statement,
            "status": r.status,
            "invalidation_conditions": r.invalidation_conditions,
            "evaluation_summary": r.evaluation_summary,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/simulations/{simulation_run_id}", tags=["Hypothesis Testing"])
async def get_simulation_run(simulation_run_id: str, db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(SimulationRun).where(SimulationRun.id == simulation_run_id))).scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail="Simulation run not found")
    return {
        "simulation_run_id": row.id,
        "hypothesis_id": row.hypothesis_id,
        "instrument": row.instrument,
        "timeframe": row.timeframe,
        "dataset_descriptor": row.dataset_descriptor,
        "start_date": row.start_date,
        "end_date": row.end_date,
        "strategy_version": row.strategy_version,
        "parameters": row.parameters,
        "assumptions": row.assumptions,
        "cost_slippage_assumptions": row.cost_slippage_assumptions,
        "metrics": row.metrics,
        "benchmark_metrics": row.benchmark_metrics,
        "walk_forward_results": row.walk_forward_results,
        "sensitivity_results": row.sensitivity_results,
    }


# ==============================================================================
# 5. DEVIL'S ADVOCATE & RISK PANEL
# ==============================================================================

@router.post("/risk-panel/challenge", tags=["Devil's Advocate & Risk Panel"])
async def run_risk_panel_challenge(
    symbol: str,
    exchange: str = "NSE",
    timeframe: str = "15m",
    db: AsyncSession = Depends(get_db),
):
    news_out = await news_agent_worker.run(symbol=symbol, session=db)
    bundle = await exchange_feed_service.fetch_verified_market_bundle(symbol, exchange, timeframe, limit=120)
    quants_out = await quants_tech_agent_worker.run(
        symbol=symbol, news_output=news_out, exchange=exchange, timeframe=timeframe, session=db, market_bundle_override=bundle
    )
    loop_out = await hypothesis_testing_loop.run_loop(quants_output=quants_out, candles=bundle["candles"], session=db)
    panel_out = await devil_advocate_risk_panel.evaluate(
        news_output=news_out,
        quants_output=quants_out,
        hypothesis_output=loop_out,
        session=db,
    )
    return panel_out.model_dump(mode="json")


@router.get("/risk-panel/reviews", tags=["Devil's Advocate & Risk Panel"])
async def list_risk_panel_reviews(
    instrument: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(RiskPanelReview).order_by(RiskPanelReview.created_at.desc())
    if instrument:
        stmt = stmt.where(RiskPanelReview.instrument == instrument.upper())
    rows = (await db.execute(stmt.limit(limit))).scalars().all()
    return [
        {
            "review_id": r.id,
            "instrument": r.instrument,
            "timeframe": r.timeframe,
            "risk_status": r.risk_status,
            "main_thesis": r.main_thesis,
            "strongest_counter_thesis": r.strongest_counter_thesis,
            "key_risks": r.key_risks,
            "human_review_required": r.human_review_required,
            "created_at": r.created_at,
        }
        for r in rows
    ]


# ==============================================================================
# 6. KNOWLEDGE SYNTHESIS ENGINE
# ==============================================================================

@router.get("/synthesis", tags=["Knowledge Synthesis Engine"])
async def list_synthesis_records(
    instrument: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(SynthesisRecordModel).order_by(SynthesisRecordModel.as_of.desc())
    if instrument:
        stmt = stmt.where(SynthesisRecordModel.instrument == instrument.upper())
    rows = (await db.execute(stmt.limit(limit))).scalars().all()
    return [
        {
            "synthesis_id": r.id,
            "run_id": r.run_id,
            "instrument": r.instrument,
            "timeframe": r.timeframe,
            "as_of": r.as_of,
            "executive_summary": r.executive_summary,
            "data_quality": r.data_quality,
            "human_review_required": r.human_review_required,
        }
        for r in rows
    ]


@router.get("/synthesis/latest/{symbol}", tags=["Knowledge Synthesis Engine"])
async def get_latest_synthesis_for_symbol(symbol: str, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(SynthesisRecordModel)
        .where(SynthesisRecordModel.instrument == symbol.upper())
        .order_by(SynthesisRecordModel.as_of.desc())
        .limit(1)
    )
    row = (await db.execute(stmt)).scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail=f"No synthesis record found for {symbol.upper()}")
    return {
        "synthesis_id": row.id,
        "schema_version": row.schema_version,
        "run_id": row.run_id,
        "instrument": row.instrument,
        "timeframe": row.timeframe,
        "as_of": row.as_of,
        "executive_summary": row.executive_summary,
        "current_situation": row.current_situation,
        "news_and_filings": row.news_and_filings,
        "quantitative_analysis": row.quantitative_analysis,
        "hypotheses_and_simulations": row.hypotheses_and_simulations,
        "risk_panel": row.risk_panel,
        "opposing_viewpoints": row.opposing_viewpoints,
        "insights": row.insights,
        "evidential_breakdown": row.evidential_breakdown,
        "possible_actions": row.possible_actions,
        "reassessment_conditions": row.reassessment_conditions,
        "invalidation_conditions": row.invalidation_conditions,
        "evidence_ids": row.evidence_ids,
        "data_quality_warnings": row.data_quality_warnings,
        "data_quality": row.data_quality,
        "human_review_required": row.human_review_required,
    }


@router.get("/synthesis/{synthesis_id}", tags=["Knowledge Synthesis Engine"])
async def get_synthesis_by_id(synthesis_id: str, db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(SynthesisRecordModel).where(SynthesisRecordModel.id == synthesis_id))).scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail="Synthesis record not found")
    return {
        "synthesis_id": row.id,
        "schema_version": row.schema_version,
        "run_id": row.run_id,
        "instrument": row.instrument,
        "timeframe": row.timeframe,
        "as_of": row.as_of,
        "executive_summary": row.executive_summary,
        "current_situation": row.current_situation,
        "news_and_filings": row.news_and_filings,
        "quantitative_analysis": row.quantitative_analysis,
        "hypotheses_and_simulations": row.hypotheses_and_simulations,
        "risk_panel": row.risk_panel,
        "opposing_viewpoints": row.opposing_viewpoints,
        "insights": row.insights,
        "evidential_breakdown": row.evidential_breakdown,
        "possible_actions": row.possible_actions,
        "invalidation_conditions": row.invalidation_conditions,
        "evidence_ids": row.evidence_ids,
        "data_quality": row.data_quality,
        "human_review_required": row.human_review_required,
    }


# ==============================================================================
# 7. INTEGRATED DASHBOARD VIEW, STAGING, MEMOS, & CHATBOT CONTEXT
# ==============================================================================

@router.get("/dashboard", response_model=IntegratedDashboardContract, tags=["Integrated Dashboard & Outputs"])
async def get_integrated_dashboard(
    symbol: Optional[str] = None, db: AsyncSession = Depends(get_db)
):
    """Consolidated Integrated Dashboard View (Section 8.1)."""
    return await integrated_dashboard_service.get_dashboard_view(session=db, symbol=symbol)


_HIGHLIGHT_CACHE: Dict[str, Any] = {}


@router.get("/dashboard/highlight", tags=["Integrated Dashboard & Outputs"])
async def get_dashboard_highlight(
    symbol: str = Query("INFY", description="Currently viewed stock symbol"),
):
    """
    Returns a natural, human-written 3-part Highlight of the Day:
    1. Broad Market Pulse (what is driving the market in general today)
    2. Stock Spotlight (2-3 rich lines specifically about the selected stock + its own industry)
    3. What to Watch & Practical Stance (clear, human-friendly levels and next steps)
    """
    import asyncio
    import json
    import time
    from datetime import datetime, timezone
    from marketmind.outputs.chatbot_context.service import chatbot_rag_context_service
    from marketmind.services.news.adapters.rss_feed import RSSFeedNewsProvider
    from marketmind.services.news.macro_impact import macro_impact_engine
    from marketmind.api.v1.endpoints.news import get_macro_industry_impact
    from marketmind.services.agent.llm_provider import get_llm_provider

    clean_sym = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
    now_ts = time.time()
    cached = _HIGHLIGHT_CACHE.get(clean_sym)
    if cached and (now_ts - cached["ts"]) < 180:
        return cached["payload"]

    # 1. Gather real live data concurrently: stock quant analysis, general market headlines,
    #    symbol-specific news, and industry-specific macro news ONLY for clean_sym.
    async def _get_general_headlines():
        try:
            arts = await RSSFeedNewsProvider().fetch_latest_news(limit=6)
            return [f"{a.headline} ({a.publisher})" for a in arts[:5]]
        except Exception:
            return []

    async def _get_symbol_macro():
        try:
            res = await get_macro_industry_impact(symbols=clean_sym, limit=3)
            # Keep ONLY items that genuinely affect clean_sym
            return [
                it for it in (res.get("items") or [])
                if clean_sym in (it.get("impacted_symbols") or [])
            ][:2]
        except Exception:
            return []

    stock_data, general_headlines, sym_news_map, sym_macro = await asyncio.gather(
        chatbot_rag_context_service._analyze_single_asset(clean_sym, {}, 12000.0, 1000000.0),
        _get_general_headlines(),
        chatbot_rag_context_service._collect_live_news_for_symbols([clean_sym], per_symbol_limit=2),
        _get_symbol_macro(),
    )

    sym_news = sym_news_map.get(clean_sym, [])
    user_inds = macro_impact_engine.get_industries_for_symbols([clean_sym])
    ind_label = ", ".join(user_inds.keys()).replace("_", " ").title() if user_inds else "Equities"

    # Build natural-English deterministic baseline (guaranteed zero robotic enum jargon)
    if general_headlines:
        top_h = general_headlines[0].split(" (")[0]
        second_h = general_headlines[1].split(" (")[0] if len(general_headlines) > 1 else ""
        market_overview = (
            f"Broader markets are trading with a selective tone today as investors digest major headlines including \"{top_h}\""
            + (f" alongside \"{second_h}\"." if second_h else ".")
            + " Capital is rotating selectively between defensive pockets and high-momentum names, making disciplined stock selection and clean support levels more important than chasing broad moves."
        )
    else:
        market_overview = (
            "Broader Indian and global equity markets are moving in a selective, range-bound session today as traders weigh macro policy cues and sector rotation. "
            "With sentiment mixed across large-caps, focusing on stocks with clear trend structure and volume confirmation offers the best edge."
        )

    if stock_data:
        c = stock_data["currency"]
        px = stock_data["price"]
        chg = stock_data["change_pct"]
        rsi = stock_data.get("rsi_14")
        ema20 = stock_data.get("ema_20")
        ema50 = stock_data.get("ema_50")
        sup = stock_data.get("support_20")
        res = stock_data.get("resistance_20")
        tp = stock_data["verified_trade_plan"]

        move_word = f"up {chg:.2f}%" if chg >= 0 else f"down {abs(chg):.2f}%"
        if ema20 and ema50 and px > ema20 > ema50:
            trend_desc = f"holding a constructive uptrend above both its 20-period average ({c}{ema20:,.2f}) and 50-period average ({c}{ema50:,.2f})"
        elif ema20 and ema50 and px < ema20 < ema50:
            trend_desc = f"under short-term pressure below its 20-period average ({c}{ema20:,.2f}) and 50-period average ({c}{ema50:,.2f})"
        else:
            trend_desc = f"consolidating in a mixed range near its short-term moving averages (EMA20 around {c}{ema20:,.2f})" if ema20 else "consolidating in a tight range"

        rsi_desc = (
            f"Momentum sits at an RSI of {rsi:.1f} ({'healthy buying strength' if 50 <= rsi <= 68 else ('stretched/overbought' if rsi > 68 else 'soft/cooling momentum')})"
            if rsi is not None else "Momentum is neutral"
        )

        catalyst_tail = ""
        if sym_news:
            catalyst_tail = f" On the news front, traders are reacting to \"{sym_news[0]['headline']}\" ({sym_news[0]['publisher']})."
        elif sym_macro:
            catalyst_tail = f" From an industry angle ({sym_macro[0]['macro_theme']}), {sym_macro[0]['why_it_matters']}"

        stock_spotlight = (
            f"{clean_sym} is currently trading at {c}{px:,.2f} ({move_word}), {trend_desc}. "
            f"{rsi_desc}, with nearby floor support sitting around {c}{sup:,.2f} and overhead resistance near {c}{res:,.2f}.{catalyst_tail}"
        )

        if stock_data["setup_score"] >= 65:
            actionable_outlook = (
                f"{clean_sym} is showing a clean, actionable setup right now (score {stock_data['setup_score']}/100). "
                f"If you look to participate near {c}{tp['entry']:,.2f}, keeping a protective stop-loss around {c}{tp['stop_loss']:,.2f} frames a clean 1:2 upside path toward {c}{tp['target_1_2r']:,.2f} while capping risk at 1% of portfolio equity."
            )
        else:
            actionable_outlook = (
                f"Patience makes the most sense on {clean_sym} right now rather than forcing an early entry. "
                f"Wait for buyers to decisively reclaim {c}{res:,.2f} with stronger volume before deploying fresh capital, and if you already hold shares, treat {c}{tp['stop_loss']:,.2f} as your key downside line in the sand."
            )
    else:
        stock_spotlight = f"Live market quotes for {clean_sym} are being refreshed. Check back in a moment for full price structure, moving-average alignment, and industry context."
        actionable_outlook = f"Hold off on fresh entries in {clean_sym} until full price and volume confirmation loads."

    # Optional LLM humanization pass (fast, grounded strictly in the real numbers above)
    try:
        llm = get_llm_provider()
        if await llm.is_configured() and llm.provider_name != "HEURISTIC_RULE":
            facts_blob = {
                "selected_stock": clean_sym,
                "industry": ind_label,
                "general_market_headlines": general_headlines[:4],
                "stock_metrics": {
                    "price": f"{stock_data['currency']}{stock_data['price']:,.2f}" if stock_data else "N/A",
                    "change_pct": stock_data["change_pct"] if stock_data else 0,
                    "rsi_14": stock_data.get("rsi_14") if stock_data else None,
                    "ema_20": stock_data.get("ema_20") if stock_data else None,
                    "ema_50": stock_data.get("ema_50") if stock_data else None,
                    "support": stock_data.get("support_20") if stock_data else None,
                    "resistance": stock_data.get("resistance_20") if stock_data else None,
                    "setup_score": stock_data.get("setup_score") if stock_data else None,
                    "stop_loss": stock_data["verified_trade_plan"]["stop_loss"] if stock_data else None,
                    "target_1": stock_data["verified_trade_plan"]["target_1_2r"] if stock_data else None,
                },
                "stock_news": [n["headline"] for n in sym_news[:2]],
                "stock_industry_macro": [
                    {"theme": m["macro_theme"], "headline": m["headline"], "impact": m["why_it_matters"]}
                    for m in sym_macro[:2]
                ],
            }
            sys_prompt = (
                "You are a sharp, human financial editor writing the daily dashboard brief for an active trader. "
                "Write in warm, natural, plain English — like a trusted analyst briefing a colleague over coffee. "
                "NEVER use robotic code/enum strings like UNCERTAIN_TRANSITION, DEFERRED, WEAK_BEARISH_TREND, or VOLATILITY_WATCH. "
                "NEVER invent prices or mention unrelated stocks. "
                "Return ONLY valid JSON with exactly 3 string keys: "
                "\"market_overview\" (2-3 sentences on the broader market in general today), "
                "\"stock_spotlight\" (2-3 rich sentences specifically about the selected stock, its price action, momentum, and any company/industry news), and "
                "\"actionable_outlook\" (2-3 practical sentences on what levels to watch next and how to play it safely)."
            )
            resp = await asyncio.wait_for(
                llm.generate(prompt=f"Write the 3-part JSON brief using ONLY these verified facts:\n{json.dumps(facts_blob)}", system_prompt=sys_prompt),
                timeout=9.0,
            )
            raw = resp.content.strip()
            if "```" in raw:
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            parsed = json.loads(raw.strip())
            if all(k in parsed and isinstance(parsed[k], str) and len(parsed[k]) > 30 for k in ("market_overview", "stock_spotlight", "actionable_outlook")):
                market_overview = parsed["market_overview"].strip()
                stock_spotlight = parsed["stock_spotlight"].strip()
                actionable_outlook = parsed["actionable_outlook"].strip()
    except Exception:
        pass

    payload = {
        "symbol": clean_sym,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "market_overview": market_overview,
        "stock_spotlight": stock_spotlight,
        "actionable_outlook": actionable_outlook,
    }
    _HIGHLIGHT_CACHE[clean_sym] = {"ts": now_ts, "payload": payload}
    return payload


@router.get("/staging/trades", tags=["Integrated Dashboard & Outputs"])
async def list_staged_trades(
    instrument: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(StagedTrade).order_by(StagedTrade.created_at.desc())
    if instrument:
        stmt = stmt.where(StagedTrade.instrument == instrument.upper())
    rows = (await db.execute(stmt.limit(limit))).scalars().all()
    return [live_trades_staging_service._to_contract(r).model_dump(mode="json") for r in rows]


@router.post("/staging/trades/{staged_trade_id}/approve", tags=["Integrated Dashboard & Outputs"])
async def approve_staged_trade_endpoint(
    staged_trade_id: str,
    payload: StagedApprovePayload,
    db: AsyncSession = Depends(get_db),
):
    res = await live_trades_staging_service.approve_staged_trade(
        session=db,
        staged_trade_id=staged_trade_id,
        user_id="authorized_human_operator",
        current_market_price=payload.current_market_price,
        approved_quantity=payload.approved_quantity,
        user_comment=payload.user_comment,
    )
    return res.model_dump(mode="json")


@router.post("/staging/trades/{staged_trade_id}/reject", tags=["Integrated Dashboard & Outputs"])
async def reject_staged_trade_endpoint(
    staged_trade_id: str, reason: Optional[str] = None, db: AsyncSession = Depends(get_db)
):
    row = (await db.execute(select(StagedTrade).where(StagedTrade.id == staged_trade_id))).scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail="Staged trade not found")
    row.approval_status = "REJECTED_BY_HUMAN"
    await db.commit()
    return {"staged_trade_id": staged_trade_id, "approval_status": row.approval_status, "reason": reason}


@router.post("/staging/trades/{staged_trade_id}/paper-execute", response_model=OrderResponse, tags=["Integrated Dashboard & Outputs"])
async def execute_staged_paper_trade(staged_trade_id: str, db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(StagedTrade).where(StagedTrade.id == staged_trade_id))).scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail="Staged trade not found")
    quote = await market_data_registry.get_quote(row.instrument, row.exchange)
    order = await live_trades_staging_service.execute_staged_trade(
        session=db,
        staged_trade_id=staged_trade_id,
        current_market_price=quote.last_price,
        mode=TradingMode.PAPER_TRADING,
        broker_name="PAPER",
    )
    return OrderResponse(
        id=order.id,
        portfolio_id=order.portfolio_id,
        broker_order_id=order.broker_order_id,
        symbol=order.symbol,
        transaction_type=order.transaction_type,
        order_type=order.order_type,
        quantity=order.quantity,
        filled_quantity=order.filled_quantity,
        price=float(order.price),
        average_fill_price=float(order.average_fill_price) if order.average_fill_price else None,
        status=order.status,
        trading_mode=order.trading_mode,
        broker_name=order.broker_name,
        created_at=order.created_at,
    )


@router.post("/staging/trades/{staged_trade_id}/live-execute", response_model=OrderResponse, tags=["Integrated Dashboard & Outputs"])
async def execute_staged_live_trade(
    staged_trade_id: str, broker_name: str = "ZERODHA", db: AsyncSession = Depends(get_db)
):
    row = (await db.execute(select(StagedTrade).where(StagedTrade.id == staged_trade_id))).scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail="Staged trade not found")
    quote = await market_data_registry.get_quote(row.instrument, row.exchange)
    order = await live_trades_staging_service.execute_staged_trade(
        session=db,
        staged_trade_id=staged_trade_id,
        current_market_price=quote.last_price,
        mode=TradingMode.HUMAN_APPROVED_LIVE,
        broker_name=broker_name,
    )
    return OrderResponse(
        id=order.id,
        portfolio_id=order.portfolio_id,
        broker_order_id=order.broker_order_id,
        symbol=order.symbol,
        transaction_type=order.transaction_type,
        order_type=order.order_type,
        quantity=order.quantity,
        filled_quantity=order.filled_quantity,
        price=float(order.price),
        average_fill_price=float(order.average_fill_price) if order.average_fill_price else None,
        status=order.status,
        trading_mode=order.trading_mode,
        broker_name=order.broker_name,
        created_at=order.created_at,
    )


@router.get("/memos", tags=["Integrated Dashboard & Outputs"])
async def list_decision_memos(
    instrument: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(DecisionMemo).order_by(DecisionMemo.created_at.desc())
    if instrument:
        stmt = stmt.where(DecisionMemo.instrument == instrument.upper())
    rows = (await db.execute(stmt.limit(limit))).scalars().all()
    return [
        {
            "memo_id": r.id,
            "trace_id": r.trace_id,
            "synthesis_id": r.synthesis_id,
            "staged_trade_id": r.staged_trade_id,
            "instrument": r.instrument,
            "timeframe": r.timeframe,
            "status": r.status,
            "human_approval_status": r.human_approval_status,
            "changes_since_previous_memo": r.changes_since_previous_memo,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/memos/{memo_id}", tags=["Integrated Dashboard & Outputs"])
async def get_decision_memo(memo_id: str, db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(DecisionMemo).where(DecisionMemo.id == memo_id))).scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail="Decision memo not found")
    return {
        "memo_id": row.id,
        "trace_id": row.trace_id,
        "run_id": row.run_id,
        "synthesis_id": row.synthesis_id,
        "staged_trade_id": row.staged_trade_id,
        "previous_memo_id": row.previous_memo_id,
        "instrument": row.instrument,
        "exchange": row.exchange,
        "timeframe": row.timeframe,
        "status": row.status,
        "market_situation_summary": row.market_situation_summary,
        "evidence_considered": row.evidence_considered,
        "hypothesis_and_simulation": row.hypothesis_and_simulation,
        "risk_panel_challenge": row.risk_panel_challenge,
        "opposing_viewpoints": row.opposing_viewpoints,
        "proposed_action": row.proposed_action,
        "entry_zone": row.entry_zone,
        "stop_loss": float(row.stop_loss) if row.stop_loss is not None else None,
        "targets": row.targets,
        "invalidation_conditions": row.invalidation_conditions,
        "limitations": row.limitations,
        "changes_since_previous_memo": row.changes_since_previous_memo,
        "human_approval_status": row.human_approval_status,
        "markdown_memo": row.markdown_memo,
        "created_at": row.created_at,
    }


@router.get("/chat/context/{symbol}", tags=["Integrated Dashboard & Outputs"])
async def get_chatbot_rag_context(symbol: str, db: AsyncSession = Depends(get_db)):
    """Retrieve structured, time-aware Chatbot RAG context for an instrument."""
    return await chatbot_rag_context_service.build_symbol_context(session=db, symbol=symbol)


@router.post("/chat/ask", tags=["Integrated Dashboard & Outputs"])
async def ask_chatbot_rag(request: AskQuestionRequest, db: AsyncSession = Depends(get_db)):
    """Conversational RAG interface grounded in synthesis, memos, simulations, opposing viewpoints, and KB."""
    return await chatbot_rag_context_service.answer_question(
        session=db,
        question=request.question,
        symbol=request.symbol,
        agent_type=request.agent_type,
        timeframe=request.timeframe,
        history=request.history,
    )
