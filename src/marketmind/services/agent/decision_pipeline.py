"""
The 15-Step Autonomous Decision Pipeline
Implements the core decision-making lifecycle for MARKETMIND AI.
"""

from typing import Dict, Any, List, Optional
import time
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.logging import logger
from marketmind.models.agent import AgentRun, AgentDecision, AgentEvidence
from marketmind.services.market_data import market_data_registry
from marketmind.services.quantitative import (
    TechnicalAnalysisEngine,
    MarketRegimeClassifier,
    ScenarioEngine,
)
from marketmind.services.news import RSSFeedNewsProvider, NewsImpactEngine
from marketmind.services.rag import HybridRetriever
from marketmind.services.risk import risk_engine
from marketmind.services.agent.llm_provider import get_llm_provider


class DecisionPipeline:
    """Executes the 15-step trading intelligence lifecycle."""

    @classmethod
    async def run(
        cls,
        session: AsyncSession,
        symbol: str,
        timeframe: str = "15m",
        portfolio_summary: Optional[Dict[str, Any]] = None,
        user_query: Optional[str] = None,
    ) -> Dict[str, Any]:
        start_time = time.time()
        tools_invoked = []
        errors = []

        # ==========================================
        # STEP 1: IDENTIFY
        # ==========================================
        clean_symbol = symbol.strip().upper()
        tools_invoked.append("IDENTIFY_INSTRUMENT")

        # ==========================================
        # STEP 2: COLLECT
        # ==========================================
        tools_invoked.append("FETCH_MARKET_DATA")
        quote = await market_data_registry.get_quote(clean_symbol)
        candles = await market_data_registry.get_historical_candles(clean_symbol, timeframe=timeframe, limit=100)

        # Build DataFrame
        df_data = [{
            "open": c.open, "high": c.high, "low": c.low, "close": c.close, "volume": c.volume
        } for c in candles]
        df = pd.DataFrame(df_data)

        # Collect News
        tools_invoked.append("FETCH_NEWS")
        news_prov = RSSFeedNewsProvider()
        articles = await news_prov.fetch_symbol_news(clean_symbol, limit=5)
        news_impacts = [NewsImpactEngine.analyze_event_impact(a) for a in articles]

        # ==========================================
        # STEP 3: VERIFY
        # ==========================================
        tools_invoked.append("VERIFY_DATA_QUALITY")
        data_quality = "VERIFIED"
        if len(df) < 50:
            data_quality = "INSUFFICIENT_BARS"
            errors.append("Fewer than 50 historical candles available.")

        # ==========================================
        # STEP 4: UNDERSTAND
        # ==========================================
        tools_invoked.append("CLASSIFY_REGIME")
        regime_info = MarketRegimeClassifier.classify(df, timeframe=timeframe)
        tech_metrics = TechnicalAnalysisEngine.analyze(df, timeframe=timeframe)

        # ==========================================
        # STEP 5: RETRIEVE
        # ==========================================
        tools_invoked.append("RETRIEVE_RAG_KNOWLEDGE")
        conflict_str = tech_metrics.get("conflicting_signals", [])[0] if tech_metrics.get("conflicting_signals") else ""
        rag_query = f"{clean_symbol} {regime_info['regime']} {conflict_str}".strip()
        rag_evidences = await HybridRetriever.hybrid_retrieve(session, rag_query, top_k=3)

        # ==========================================
        # STEP 6: REASON
        # ==========================================
        tools_invoked.append("REASON_EVIDENCE")
        bullish = list(tech_metrics.get("bullish_evidence", []))
        bearish = list(tech_metrics.get("bearish_evidence", []))
        neutral = list(tech_metrics.get("neutral_evidence", []))
        conflicts = list(tech_metrics.get("conflicting_signals", []))

        # Add news sentiment into evidence
        for imp in news_impacts:
            for p in imp.get("positive_implications", []):
                bullish.append(f"News ({imp['headline']}): {p}")
            for n in imp.get("negative_implications", []):
                bearish.append(f"News ({imp['headline']}): {n}")

        # ==========================================
        # STEP 7: GENERATE
        # ==========================================
        tools_invoked.append("GENERATE_SCENARIOS")
        scenarios = ScenarioEngine.evaluate_scenarios(df)

        # ==========================================
        # STEP 8: EVALUATE & STEP 9: DECIDE
        # ==========================================
        tools_invoked.append("DECIDE_ACTION")
        last_price = quote.last_price
        pivots = tech_metrics.get("pivots", {})

        # Decision Logic: Prioritize Capital Preservation & Conflicts
        if conflicts:
            decision = "WAIT"
            decision_confidence = 0.50
            entry_low = None
            entry_high = None
            stop_loss = None
            targets = []
            risk_reward = None
            invalidation = ["Conflicting signals detected. Stand aside until clarity emerges."]
        elif len(bullish) >= len(bearish) + 2 and "BULLISH" in regime_info["regime"]:
            decision = "BUY_CANDIDATE"
            decision_confidence = min(0.85, 0.55 + (regime_info["confidence"] * 0.3))
            entry_low = round(last_price * 0.998, 2)
            entry_high = round(last_price * 1.002, 2)
            atr_val = tech_metrics["symbol_metrics"]["atr_14"]
            stop_loss = round(last_price - (1.5 * atr_val), 2)
            targets = [round(last_price + (2.5 * atr_val), 2), round(last_price + (4.0 * atr_val), 2)]
            risk_dist = abs(last_price - stop_loss)
            reward_dist = abs(targets[0] - last_price)
            risk_reward = round(reward_dist / (risk_dist + 1e-9), 2)
            invalidation = [f"Breakdown below support / stop-loss level {stop_loss}."]
        elif len(bearish) >= len(bullish) + 2 and "BEARISH" in regime_info["regime"]:
            decision = "SELL_CANDIDATE"
            decision_confidence = min(0.85, 0.55 + (regime_info["confidence"] * 0.3))
            entry_low = round(last_price * 0.998, 2)
            entry_high = round(last_price * 1.002, 2)
            atr_val = tech_metrics["symbol_metrics"]["atr_14"]
            stop_loss = round(last_price + (1.5 * atr_val), 2)
            targets = [round(last_price - (2.5 * atr_val), 2)]
            risk_dist = abs(stop_loss - last_price)
            reward_dist = abs(last_price - targets[0])
            risk_reward = round(reward_dist / (risk_dist + 1e-9), 2)
            invalidation = [f"Bullish reversal above {stop_loss}."]
        else:
            decision = "NO_TRADE"
            decision_confidence = 0.60
            entry_low = None
            entry_high = None
            stop_loss = None
            targets = []
            risk_reward = None
            invalidation = ["Insufficient asymmetric edge; capital preservation dictates holding cash."]

        # ==========================================
        # STEP 10: EXPLAIN
        # ==========================================
        tools_invoked.append("SYNTHESIZE_EXPLANATION")
        llm = get_llm_provider()
        prompt = (
            f"Symbol: {clean_symbol}, Price: {last_price}\n"
            f"Regime: {regime_info['regime']} (Confidence: {regime_info['confidence']})\n"
            f"Decision: {decision}\n"
            f"Bullish Evidence: {bullish}\n"
            f"Bearish Evidence: {bearish}\n"
            f"Conflicting Signals: {conflicts}\n"
            f"RAG Knowledge Sources: {[e.section for e in rag_evidences]}\n"
            f"Synthesize rigorous financial explanation with risks and invalidations."
        )
        llm_resp = await llm.generate(prompt)
        reasoning_text = llm_resp.content

        # ==========================================
        # STEP 11: VALIDATE (Risk Checks)
        # ==========================================
        tools_invoked.append("VALIDATE_RISK_LIMITS")
        risk_approved = True
        risk_details = {}
        if decision == "BUY_CANDIDATE" and stop_loss and targets:
            p_summary = portfolio_summary or {"total_capital": 1000000.0, "cash_balance": 1000000.0}
            risk_check = risk_engine.validate_trade_proposal(
                symbol=clean_symbol,
                transaction_type="BUY",
                proposed_price=last_price,
                stop_loss=stop_loss,
                target_price=targets[0],
                requested_quantity=20,
                portfolio_summary=p_summary,
            )
            risk_approved = risk_check.is_approved
            risk_details = risk_check.to_dict()
            if not risk_approved:
                decision = "NO_TRADE"
                reasoning_text += f"\n\n**Risk Rejection:** {'; '.join(risk_check.violations)}"

        # ==========================================
        # STEP 12 - 15: RECORD AUDIT RECORD
        # ==========================================
        elapsed_ms = (time.time() - start_time) * 1000.0
        agent_run = AgentRun(
            run_type="ANALYSIS",
            symbol=clean_symbol,
            status="COMPLETED",
            tools_invoked=tools_invoked,
            errors=errors,
            execution_time_ms=elapsed_ms,
        )
        session.add(agent_run)
        await session.flush()

        agent_decision = AgentDecision(
            run_id=agent_run.id,
            symbol=clean_symbol,
            exchange="NSE",
            decision=decision,
            market_regime=regime_info["regime"],
            timeframe=timeframe,
            entry_low=entry_low,
            entry_high=entry_high,
            stop_loss=stop_loss,
            targets=targets,
            risk_reward=risk_reward,
            confidence=decision_confidence,
            bullish_evidence=bullish,
            bearish_evidence=bearish,
            neutral_evidence=neutral,
            news_context=[n.get("headline") for n in news_impacts],
            rag_sources=[e.to_dict() for e in rag_evidences],
            invalidation_conditions=invalidation,
            data_quality=data_quality,
            human_approval_required=True,
            reasoning=reasoning_text,
            limitations=conflicts,
        )
        session.add(agent_decision)
        await session.commit()
        await session.refresh(agent_decision)

        return {
            "decision_id": agent_decision.id,
            "run_id": agent_run.id,
            "symbol": clean_symbol,
            "exchange": "NSE",
            "decision": decision,
            "market_regime": regime_info["regime"],
            "regime_confidence": regime_info["confidence"],
            "timeframe": timeframe,
            "entry_zone": {"low": entry_low, "high": entry_high} if entry_low else None,
            "stop_loss": stop_loss,
            "targets": targets,
            "risk_reward": risk_reward,
            "confidence": round(decision_confidence, 2),
            "bullish_evidence": bullish,
            "bearish_evidence": bearish,
            "neutral_evidence": neutral,
            "news_context": [n.get("headline") for n in news_impacts],
            "rag_sources": [e.to_dict() for e in rag_evidences],
            "invalidation_conditions": invalidation,
            "data_quality": data_quality,
            "human_approval_required": True,
            "reasoning": reasoning_text,
            "limitations": conflicts,
            "risk_validation": risk_details,
            "execution_time_ms": round(elapsed_ms, 2),
        }
