"""
Quants / Tech Agent Worker (Architecture Section 4.2)
Combines structured News Agent evidence with Exchange/Broker feeds,
invokes deterministic indicator/structure/regime tools (never inventing numbers),
relates news/filings to market reaction, and proposes testable candidate hypotheses.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.analysis import MarketRegimeClassifier, ScenarioEngine, TechnicalAnalysisEngine
from marketmind.core.config import settings
from marketmind.data_sources.exchange import exchange_feed_service
from marketmind.models.architecture import EvidenceRecord
from marketmind.schemas.contracts import (
    AgentEvidenceContract,
    CandidateHypothesisSeed,
    DataQualityStatus,
    EvidenceSourceContract,
    EvidenceType,
    EvidentialStatus,
    NewsAgentOutputContract,
    QuantsTechAgentOutputContract,
)


class QuantsTechAgentWorker:
    """
    Deterministic tool-driven Quantitative & Technical Analysis Agent Worker.
    Produces structured analytical evidence and candidate hypotheses for testing.
    """

    async def run(
        self,
        symbol: str,
        news_output: NewsAgentOutputContract,
        exchange: str = "NSE",
        timeframe: str = "15m",
        session: Optional[AsyncSession] = None,
        run_id: Optional[str] = None,
        market_bundle_override: Optional[Dict[str, Any]] = None,
    ) -> QuantsTechAgentOutputContract:
        bundle = market_bundle_override or await exchange_feed_service.fetch_verified_market_bundle(
            symbol=symbol, exchange=exchange, timeframe=timeframe, limit=120
        )

        clean_symbol = bundle["symbol"]
        norm_exchange = bundle["exchange"]
        quote = bundle["quote"]
        candles = bundle["candles"]
        data_quality: DataQualityStatus = bundle["data_quality"]
        data_status: str = bundle["data_status"]
        observed_at = quote.quote_timestamp if quote.quote_timestamp.tzinfo else quote.quote_timestamp.replace(tzinfo=timezone.utc)

        df = pd.DataFrame(
            [{"open": c.open, "high": c.high, "low": c.low, "close": c.close, "volume": c.volume} for c in candles]
        )

        evidence_records: List[AgentEvidenceContract] = []

        # Record raw market observation evidence
        obs_ev = AgentEvidenceContract(
            schema_version=settings.CONTRACT_SCHEMA_VERSION,
            evidence_id=str(uuid.uuid4()),
            producer="quants_tech_agent",
            evidence_type=EvidenceType.MARKET_OBSERVATION,
            evidential_status=EvidentialStatus.VERIFIED_OBSERVATION,
            instrument=clean_symbol,
            timeframe=timeframe,
            observed_at=observed_at,
            source=EvidenceSourceContract(name=f"ExchangeFeed:{quote.provider}", url=""),
            summary=(
                f"{norm_exchange}:{clean_symbol} observed at {quote.last_price:.2f} "
                f"(chg {quote.change_pct:.2f}%, vol {quote.volume:,}, status={data_status})"
            ),
            facts=[
                f"Last price: {quote.last_price:.2f}",
                f"Session OHLC: O={quote.open_price:.2f}, H={quote.high_price:.2f}, L={quote.low_price:.2f}, C={quote.close_price:.2f}",
                f"Volume: {quote.volume:,}",
                f"Feed provenance status: {data_status}",
            ],
            claims=[],
            limitations=list(bundle["warnings"]),
            payload={"bars_count": len(candles), "currency": bundle["currency"]},
            data_quality=data_quality,
        )
        evidence_records.append(obs_ev)

        if len(df) < 50:
            if session is not None:
                await self._persist_evidence(session, evidence_records, run_id)
            return QuantsTechAgentOutputContract(
                symbol=clean_symbol,
                exchange=norm_exchange,
                timeframe=timeframe,
                observed_at=observed_at,
                data_status=data_status,
                data_quality=DataQualityStatus.PARTIAL if len(df) > 0 else DataQualityStatus.UNAVAILABLE,
                price_volume_observations={
                    "last_price": quote.last_price,
                    "volume": quote.volume,
                    "bars_available": len(df),
                },
                indicator_values={},
                calculation_metadata={"engine": "TechnicalAnalysisEngine", "status": "insufficient_bars"},
                trend_and_structure={"error": "Minimum 50 bars required for deterministic indicators"},
                market_regime={"regime": "UNCERTAIN_TRANSITION", "confidence": 0.0},
                relevant_news_links=[],
                news_to_price_alignment="Insufficient price bars to verify news-to-market reaction.",
                bullish_evidence=[],
                bearish_evidence=[],
                neutral_evidence=["Insufficient historical bars (<50) to establish indicator convergence."],
                conflicting_signals=[],
                candidate_hypotheses=[],
                evidence_records=evidence_records,
            )

        # Deterministic numerical calculations (NO LLM involvement in math)
        tech = TechnicalAnalysisEngine.analyze(df, timeframe=timeframe)
        regime = MarketRegimeClassifier.classify(df, timeframe=timeframe)
        scenarios = ScenarioEngine.evaluate_scenarios(df)

        m = tech["symbol_metrics"]
        pivots = tech["pivots"]
        fibs = tech["fibonacci"]
        patterns = tech["candlestick_patterns"]

        # Relate news/filings to observed price & volume behavior
        news_links: List[Dict[str, str]] = []
        for ev in news_output.evidence_records[:6]:
            news_links.append(
                {
                    "evidence_id": ev.evidence_id,
                    "source": ev.source.name,
                    "url": ev.source.url,
                    "summary": ev.summary,
                }
            )

        rvol = m["relative_volume"]
        price_vs_vwap = "above" if m["last_price"] >= m["vwap"] else "below"
        if news_output.extracted_facts or news_output.extracted_claims:
            if rvol >= 1.5:
                news_alignment = (
                    f"Active volume participation (RVOL={rvol:.2f}x) with price trading {price_vs_vwap} VWAP ({m['vwap']:.2f}) "
                    f"confirms market participants are reacting to reported events."
                )
            else:
                news_alignment = (
                    f"Muted relative volume (RVOL={rvol:.2f}x) while price trades {price_vs_vwap} VWAP ({m['vwap']:.2f}) "
                    f"indicates reported news/claims may already be priced in or lack institutional follow-through."
                )
        else:
            news_alignment = f"No major fresh catalyst; price action driven primarily by technical structure ({price_vs_vwap} VWAP)."

        # Deterministic calculation evidence record
        calc_ev = AgentEvidenceContract(
            schema_version=settings.CONTRACT_SCHEMA_VERSION,
            evidence_id=str(uuid.uuid4()),
            producer="quants_tech_agent",
            evidence_type=EvidenceType.CALCULATION,
            evidential_status=EvidentialStatus.DETERMINISTIC_CALCULATION,
            instrument=clean_symbol,
            timeframe=timeframe,
            observed_at=datetime.now(timezone.utc),
            source=EvidenceSourceContract(name="DeterministicQuantEngine/v1", url=""),
            summary=(
                f"Regime={regime['regime']} (conf={regime['confidence']:.2f}), "
                f"RSI14={m['rsi_14']:.2f}, ADX14={m['adx_14']:.2f}, ATR14={m['atr_14']:.2f}, RVOL={rvol:.2f}x"
            ),
            facts=[
                f"EMA alignment: Price={m['last_price']:.2f}, EMA20={m['ema_20']:.2f}, EMA50={m['ema_50']:.2f}, EMA200={m['ema_200']:.2f}",
                f"Momentum: RSI14={m['rsi_14']:.2f}, MACD={m['macd']:.4f} vs Signal={m['macd_signal']:.4f}",
                f"Volatility & Trend: ATR14={m['atr_14']:.2f}, ADX14={m['adx_14']:.2f}, HistVol={m['historical_volatility']:.4f}",
                f"Pivots: S1={pivots['s1']:.2f}, P={pivots['pivot']:.2f}, R1={pivots['r1']:.2f}",
            ],
            claims=[],
            limitations=list(bundle["warnings"]) + list(tech["conflicting_signals"]),
            payload={
                "symbol_metrics": m,
                "pivots": pivots,
                "fibonacci": fibs,
                "regime": regime["regime"],
                "candlestick_patterns": patterns,
            },
            data_quality=data_quality,
        )
        evidence_records.append(calc_ev)

        # Build explicit, testable candidate hypotheses based on observed evidence
        candidates = self._propose_candidate_hypotheses(
            symbol=clean_symbol,
            metrics=m,
            pivots=pivots,
            regime=regime,
            bullish=tech["bullish_evidence"],
            bearish=tech["bearish_evidence"],
            scenarios=scenarios,
        )

        if session is not None:
            await self._persist_evidence(session, evidence_records, run_id)

        return QuantsTechAgentOutputContract(
            symbol=clean_symbol,
            exchange=norm_exchange,
            timeframe=timeframe,
            observed_at=observed_at,
            data_status=data_status,
            data_quality=data_quality,
            price_volume_observations={
                "last_price": m["last_price"],
                "open": m["open"],
                "high": m["high"],
                "low": m["low"],
                "volume": m["volume"],
                "vwap": m["vwap"],
                "relative_volume": m["relative_volume"],
            },
            indicator_values=m,
            calculation_metadata={
                "engine": "TechnicalAnalysisEngine",
                "bars_evaluated": len(df),
                "lookahead_bias_free": True,
                "calculated_at": datetime.now(timezone.utc).isoformat(),
            },
            trend_and_structure={
                "pivots": pivots,
                "fibonacci": fibs,
                "candlestick_patterns": patterns,
                "triggered_scenarios": [s["scenario_id"] for s in scenarios],
                "trend_slope_pct": m["trend_slope_pct"],
            },
            market_regime={
                "regime": regime["regime"],
                "confidence": regime["confidence"],
                "trend_strength": regime["trend_strength"],
                "volatility_state": regime["volatility_state"],
                "suitable_strategies": regime["suitable_strategies"],
                "unsuitable_strategies": regime["unsuitable_strategies"],
            },
            relevant_news_links=news_links,
            news_to_price_alignment=news_alignment,
            bullish_evidence=tech["bullish_evidence"],
            bearish_evidence=tech["bearish_evidence"],
            neutral_evidence=tech["neutral_evidence"],
            conflicting_signals=tech["conflicting_signals"],
            candidate_hypotheses=candidates,
            evidence_records=evidence_records,
        )

    @staticmethod
    def _propose_candidate_hypotheses(
        symbol: str,
        metrics: Dict[str, Any],
        pivots: Dict[str, float],
        regime: Dict[str, Any],
        bullish: List[str],
        bearish: List[str],
        scenarios: List[Dict[str, Any]],
    ) -> List[CandidateHypothesisSeed]:
        seeds: List[CandidateHypothesisSeed] = []
        price = metrics["last_price"]
        atr = max(metrics["atr_14"], price * 0.005)
        reg_name = regime["regime"]

        if "BULLISH" in reg_name or len(bullish) > len(bearish):
            seeds.append(
                CandidateHypothesisSeed(
                    direction="TREND_PULLBACK_LONG",
                    statement=(
                        f"{symbol} bullish trend continuation may hold positive expectancy when price remains above "
                        f"medium-term EMA ({metrics['ema_50']:.2f}) and pullbacks stabilize with bounded ATR stop-loss."
                    ),
                    motivating_evidence=bullish[:3] or [f"Regime classified as {reg_name}"],
                    supporting_conditions=[
                        f"Price holds above EMA50 ({metrics['ema_50']:.2f}) and S1 ({pivots['s1']:.2f})",
                        "RSI remains out of breakdown territory (>38) on pullbacks",
                    ],
                    invalidation_conditions=[
                        f"Close below {round(price - 1.5 * atr, 2)} (1.5x ATR protective stop)",
                        "Transition into STRONG_BEARISH_TREND regime",
                    ],
                    suggested_test_method="walk_forward_backtest_with_sensitivity",
                )
            )

        if "BEARISH" in reg_name or len(bearish) > len(bullish):
            seeds.append(
                CandidateHypothesisSeed(
                    direction="BEARISH_BREAKDOWN_SHORT",
                    statement=(
                        f"{symbol} downside pressure may persist if rallies fail below EMA50 ({metrics['ema_50']:.2f}) "
                        f"and selling momentum continues within a weak market regime."
                    ),
                    motivating_evidence=bearish[:3] or [f"Regime classified as {reg_name}"],
                    supporting_conditions=[
                        f"Price stays capped below EMA50 ({metrics['ema_50']:.2f}) and R1 ({pivots['r1']:.2f})",
                        "-DI remains above +DI",
                    ],
                    invalidation_conditions=[
                        f"Close above {round(price + 1.5 * atr, 2)} (1.5x ATR invalidation level)",
                        "High-volume reclaim of 200 EMA",
                    ],
                    suggested_test_method="walk_forward_backtest_with_sensitivity",
                )
            )

        if not seeds or "SIDEWAYS" in reg_name or "COMPRESSION" in reg_name:
            seeds.append(
                CandidateHypothesisSeed(
                    direction="MEAN_REVERSION_RANGE",
                    statement=(
                        f"{symbol} mean-reversion oscillations between Bollinger extremes ({metrics['bb_lower']:.2f} - "
                        f"{metrics['bb_upper']:.2f}) may outperform directional trend-chasing in non-trending conditions."
                    ),
                    motivating_evidence=[
                        f"Regime classified as {reg_name} with ADX14={metrics['adx_14']:.2f}",
                        *[s["title"] for s in scenarios[:2]],
                    ],
                    supporting_conditions=[
                        "ADX remains below 22 indicating rangebound equilibrium",
                        f"Support near {metrics['bb_lower']:.2f} holds without volume breakdown",
                    ],
                    invalidation_conditions=[
                        f"High-volume range expansion beyond {round(price - 1.8 * atr, 2)} or {round(price + 1.8 * atr, 2)}",
                    ],
                    suggested_test_method="walk_forward_backtest_with_sensitivity",
                )
            )

        return seeds

    @staticmethod
    async def _persist_evidence(
        session: AsyncSession, records: List[AgentEvidenceContract], run_id: Optional[str]
    ) -> None:
        for ev in records:
            session.add(
                EvidenceRecord(
                    id=ev.evidence_id,
                    schema_version=ev.schema_version,
                    run_id=run_id,
                    producer=ev.producer,
                    evidence_type=ev.evidence_type.value,
                    evidential_status=ev.evidential_status.value,
                    instrument=ev.instrument,
                    timeframe=ev.timeframe,
                    observed_at=ev.observed_at,
                    source_name=ev.source.name,
                    source_url=ev.source.url,
                    summary=ev.summary,
                    facts=ev.facts,
                    claims=ev.claims,
                    limitations=ev.limitations,
                    payload=ev.payload,
                    data_quality=ev.data_quality.value,
                )
            )
        await session.flush()


quants_tech_agent_worker = QuantsTechAgentWorker()
