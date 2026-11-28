"""
Comprehensive End-to-End Test Suite for the Revised MARKETMIND AI Architecture
Validates all 6 Major Subsystems and 11-Step Data Flow defined in architecture.md:
1. External Data Sources (News, Untrusted Social Signals, SEC EDGAR Filings, Exchange/Broker Feeds)
2. AI Agent Workers (News Agent, Quants / Tech Agent)
3. Hypothesis Testing Loop (Hypothesis Generation -> Deterministic Simulation -> Evaluation & Refinement)
4. Devil's Advocate & Risk Panel (Risk Analysis -> Critical Thesis Challenge -> Opposing Viewpoints)
5. Knowledge Synthesis Engine (Data Compilation -> 3-Horizon Insights -> 7-Class Evidential Output)
6. Integrated Dashboard View, Live Trades Staging, Final Decision Memo, Alerts, and Chatbot RAG Context
"""

from datetime import datetime, timezone
from pathlib import Path
import sys
import uuid
from fastapi.testclient import TestClient
import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "src"))

from marketmind.agents import (
    devil_advocate_risk_panel,
    news_agent_worker,
    quants_tech_agent_worker,
)
from marketmind.core.config import TradingMode
from marketmind.core.database import AsyncSessionLocal, init_db
from marketmind.core.exceptions import MarketMindException, PriceDriftException
from marketmind.data_sources import (
    exchange_feed_service,
    sec_edgar_client,
    social_signal_provider,
)
from marketmind.hypothesis_testing import hypothesis_testing_loop
from marketmind.knowledge_synthesis import knowledge_synthesis_engine
from marketmind.main import app
from marketmind.outputs import (
    chatbot_rag_context_service,
    decision_memo_service,
    integrated_dashboard_service,
)
from marketmind.schemas.contracts import (
    DataQualityStatus,
    DecisionMemoStatus,
    EvidentialStatus,
    HypothesisStatus,
    InsightHorizon,
    RiskPanelStatus,
    SocialSignalContract,
)
from marketmind.services.risk import risk_engine
from marketmind.trading.staging import live_trades_staging_service
from marketmind.workers import architecture_pipeline_orchestrator


@pytest.fixture(scope="module", autouse=True)
def initialize_schema():
    import asyncio
    asyncio.run(init_db())
    yield


# ==============================================================================
# 1. EXTERNAL DATA SOURCES: SEC EDGAR & SOCIAL SIGNALS
# ==============================================================================

def test_sec_edgar_submissions_parser_and_amendment_tracking():
    sample_sec_payload = {
        "cik": "1067491",
        "entityType": "operating",
        "sic": "7371",
        "sicDescription": "Services-Computer Programming Services",
        "name": "Infosys Ltd",
        "fiscalYearEnd": "0331",
        "filings": {
            "recent": {
                "accessionNumber": [
                    "0001067491-26-000018",
                    "0001067491-26-000012",
                    "0001067491-26-000005",
                ],
                "filingDate": ["2026-10-18", "2026-07-15", "2026-06-01"],
                "form": ["6-K/A", "6-K", "20-F"],
                "primaryDocument": ["infy_6ka.htm", "infy_6k.htm", "infy_20f.htm"],
                "primaryDocDescription": ["Amended Q2 report", "Q1 current report", "Annual Report"],
                "items": ["", "", ""],
            }
        },
    }

    filings = sec_edgar_client.parse_submissions_payload(sample_sec_payload, symbol="INFY", limit=5)
    assert len(filings) == 3

    amended = filings[0]
    assert amended.filing_type == "6-K/A"
    assert amended.is_amendment is True
    assert amended.filing_version == "amendment"
    assert amended.amendment_of_accession == "0001067491-26-000012"
    assert amended.cik == "0001067491"
    assert "sec.gov/Archives/edgar/data/1067491/" in amended.source_url
    assert amended.data_quality == DataQualityStatus.VERIFIED


@pytest.mark.asyncio
async def test_sec_edgar_unmapped_domestic_issuer_fails_safely():
    # Domestic-only ticker without SEC CIK mapping must NEVER fabricate fake SEC filings
    filings, meta = await sec_edgar_client.fetch_company_filings("RELIANCE")
    assert filings == []
    assert meta["status"] == "unmapped_issuer"
    assert meta["data_quality"] == DataQualityStatus.UNAVAILABLE.value


def test_social_signal_untrusted_classification():
    assert social_signal_provider.classify_post("Unconfirmed rumor of a secret buyout leak") == "unverified_claim"
    assert social_signal_provider.classify_post("IMO this stock looks super bullish right now") == "opinion"
    assert social_signal_provider.classify_post("Quarterly AGM conference call scheduled today") == "commentary"


@pytest.mark.asyncio
async def test_exchange_feed_never_labels_simulated_as_live():
    bundle = await exchange_feed_service.fetch_verified_market_bundle("RELIANCE", "NSE", "15m", limit=80)
    assert bundle["data_status"] == "SIMULATED"
    assert bundle["data_quality"] == DataQualityStatus.PARTIAL
    assert any("SIMULATED" in w for w in bundle["warnings"])


# ==============================================================================
# 2. AI AGENT WORKERS: NEWS AGENT & QUANTS / TECH AGENT
# ==============================================================================

@pytest.mark.asyncio
async def test_news_agent_separates_facts_from_untrusted_claims():
    sample_sec = sec_edgar_client.parse_submissions_payload(
        {
            "cik": "1067491",
            "name": "Infosys Ltd",
            "filings": {
                "recent": {
                    "accessionNumber": ["0001067491-26-000099"],
                    "filingDate": ["2026-11-01"],
                    "form": ["20-F"],
                    "primaryDocument": ["f20f.htm"],
                    "primaryDocDescription": ["Audited Annual Report"],
                    "items": [""],
                }
            },
        },
        symbol="INFY",
    )
    sample_social = [
        SocialSignalContract(
            signal_id=str(uuid.uuid4()),
            platform="reddit_public",
            external_post_id="abc123",
            author="retail_poster",
            content="Rumor has it INFY will double next week!!",
            url="https://reddit.com/r/stocks/abc123",
            published_at=datetime.now(timezone.utc),
            retrieved_at=datetime.now(timezone.utc),
            symbols=["INFY"],
            signal_category="unverified_claim",
            trust_level="untrusted_signal",
        )
    ]

    async with AsyncSessionLocal() as session:
        out = await news_agent_worker.run(
            symbol="INFY",
            session=session,
            preloaded_filings=sample_sec,
            preloaded_social=sample_social,
        )
        await session.commit()

    assert out.instrument == "INFY"
    assert out.verification_metadata["sentiment_is_trade_instruction"] is False
    assert any(f["type"] == "sec_filing" for f in out.extracted_facts)
    assert any(c.get("trust_level") == "untrusted_signal" for c in out.extracted_claims)
    # Social signals must NEVER appear in extracted_facts
    assert all("reddit" not in str(f).lower() for f in out.extracted_facts)


@pytest.mark.asyncio
async def test_quants_tech_agent_deterministic_evidence_and_hypotheses():
    async with AsyncSessionLocal() as session:
        news_out = await news_agent_worker.run("TCS", session=session, preloaded_filings=[], preloaded_social=[])
        quants_out = await quants_tech_agent_worker.run("TCS", news_output=news_out, session=session)
        await session.commit()

    assert quants_out.symbol == "TCS"
    assert quants_out.calculation_metadata["lookahead_bias_free"] is True
    assert "rsi_14" in quants_out.indicator_values
    assert "atr_14" in quants_out.indicator_values
    assert len(quants_out.candidate_hypotheses) >= 1
    assert len(quants_out.evidence_records) == 2


# ==============================================================================
# 3. HYPOTHESIS TESTING LOOP & DETERMINISTIC SIMULATION ENGINE
# ==============================================================================

@pytest.mark.asyncio
async def test_hypothesis_loop_walk_forward_sensitivity_and_bounds():
    async with AsyncSessionLocal() as session:
        news_out = await news_agent_worker.run("RELIANCE", session=session, preloaded_filings=[], preloaded_social=[])
        bundle = await exchange_feed_service.fetch_verified_market_bundle("RELIANCE", "NSE", "15m", limit=120)
        quants_out = await quants_tech_agent_worker.run(
            "RELIANCE", news_output=news_out, session=session, market_bundle_override=bundle
        )
        loop_out = await hypothesis_testing_loop.run_loop(
            quants_output=quants_out,
            candles=bundle["candles"],
            max_iterations=2,
            session=session,
        )
        await session.commit()

    assert 1 <= loop_out.iterations_executed <= 2
    assert len(loop_out.all_tested_hypotheses) == loop_out.iterations_executed
    assert len(loop_out.simulation_results) == loop_out.iterations_executed

    sim0 = loop_out.simulation_results[0]
    assert "benchmark_return_pct" in sim0.benchmark_comparison
    assert "out_of_sample_return_pct" in sim0.walk_forward_evaluation
    assert sim0.parameter_sensitivity["grid_runs"] == 9
    assert sim0.final_hypothesis_id if hasattr(sim0, "final_hypothesis_id") else sim0.hypothesis_id
    assert loop_out.final_hypothesis.status in list(HypothesisStatus)


# ==============================================================================
# 4. DEVIL'S ADVOCATE & RISK PANEL (NON-RUBBER-STAMP VERIFICATION)
# ==============================================================================

@pytest.mark.asyncio
async def test_devil_advocate_risk_panel_challenges_and_kill_switch_rejection():
    async with AsyncSessionLocal() as session:
        news_out = await news_agent_worker.run("HDFCBANK", session=session, preloaded_filings=[], preloaded_social=[])
        bundle = await exchange_feed_service.fetch_verified_market_bundle("HDFCBANK", "NSE", "15m", limit=120)
        quants_out = await quants_tech_agent_worker.run(
            "HDFCBANK", news_output=news_out, session=session, market_bundle_override=bundle
        )
        loop_out = await hypothesis_testing_loop.run_loop(
            quants_output=quants_out, candles=bundle["candles"], max_iterations=1, session=session
        )

        # Activate kill switch and verify Devil's Advocate & Risk Panel REJECTS proposal
        risk_engine.activate_kill_switch("Adversarial panel test")
        try:
            panel_rejected = await devil_advocate_risk_panel.evaluate(
                news_output=news_out,
                quants_output=quants_out,
                hypothesis_output=loop_out,
                session=session,
            )
            assert panel_rejected.risk_status == RiskPanelStatus.REJECTED_BY_RISK
            assert len(panel_rejected.critical_challenges) == 7
            assert {ov.perspective for ov in panel_rejected.opposing_viewpoints} == {"BULLISH", "BEARISH", "NEUTRAL"}
        finally:
            risk_engine.deactivate_kill_switch("test_admin")

        await session.commit()


# ==============================================================================
# 5. KNOWLEDGE SYNTHESIS, MEMO DELTAS, STAGING REVALIDATION, & CHATBOT CONTEXT
# ==============================================================================

@pytest.mark.asyncio
async def test_end_to_end_pipeline_synthesis_memo_deltas_and_chatbot_context():
    async with AsyncSessionLocal() as session:
        run1 = await architecture_pipeline_orchestrator.execute_pipeline(
            session=session, symbol="ICICIBANK", timeframe="15m"
        )
        run2 = await architecture_pipeline_orchestrator.execute_pipeline(
            session=session, symbol="ICICIBANK", timeframe="15m"
        )

        syn = run2["synthesis"]
        memo2 = run2["decision_memo"]

        # Verify all 7 Evidential Status buckets exist distinctly
        for ev_cls in EvidentialStatus:
            assert ev_cls.value in syn["evidential_breakdown"]

        # Verify all 3 Insight Horizons exist
        horizons = {ins["horizon"] for ins in syn["insights"]}
        assert horizons == {
            InsightHorizon.OPERATING_CURRENT.value,
            InsightHorizon.FUTURE.value,
            InsightHorizon.OPERATING_ACTION_ORIENTED.value,
        }

        # Verify second memo links previous_memo_id and computes changes_since_previous_memo
        assert memo2["previous_memo_id"] == run1["decision_memo"]["memo_id"]
        assert len(memo2["changes_since_previous_memo"]) >= 1

        # Verify Chatbot RAG Context answers Section 8.5 questions with live vs historical timestamps
        chat_ans = await chatbot_rag_context_service.answer_question(
            session=session,
            question="What happened in the simulation, what did the opposing viewpoint identify, and what changed since the previous memo?",
            symbol="ICICIBANK",
        )
        assert chat_ans["instrument"] == "ICICIBANK"
        assert chat_ans["symbol_context"]["historical_synthesis"]["synthesis_id"] == syn["synthesis_id"]
        assert "Opposing Viewpoints" in chat_ans["answer"] or "Current Market State" in chat_ans["answer"]


@pytest.mark.asyncio
async def test_live_trades_staging_invalidates_on_quantity_and_price_drift():
    async with AsyncSessionLocal() as session:
        # Build a synthetic supported synthesis & approved risk panel to test staging controls deterministically
        news_out = await news_agent_worker.run("SBIN", session=session, preloaded_filings=[], preloaded_social=[])
        bundle = await exchange_feed_service.fetch_verified_market_bundle("SBIN", "NSE", "15m", limit=120)
        quants_out = await quants_tech_agent_worker.run(
            "SBIN", news_output=news_out, session=session, market_bundle_override=bundle
        )
        loop_out = await hypothesis_testing_loop.run_loop(
            quants_output=quants_out, candles=bundle["candles"], max_iterations=2, session=session
        )
        panel_out = await devil_advocate_risk_panel.evaluate(
            news_output=news_out, quants_output=quants_out, hypothesis_output=loop_out, session=session
        )
        # Ensure panel is QUALIFIED so staging can proceed when posture is BUY_CANDIDATE
        panel_out.risk_status = RiskPanelStatus.QUALIFIED
        syn, _ = await knowledge_synthesis_engine.synthesize(
            run_id=str(uuid.uuid4()),
            news_output=news_out,
            quants_output=quants_out,
            hypothesis_output=loop_out,
            risk_panel=panel_out,
            session=session,
        )
        # Populate sizing preview action for BUY_CANDIDATE staging test
        ref_price = float(quants_out.price_volume_observations["last_price"])
        syn.possible_actions = [
            {
                "posture": "BUY_CANDIDATE",
                "evidential_status": EvidentialStatus.RECOMMENDATION_OR_ACTION.value,
                "description": "Stage test candidate",
                "sizing_preview": {
                    "side": "BUY",
                    "reference_entry_price": ref_price,
                    "stop_loss": round(ref_price * 0.98, 2),
                    "primary_target": round(ref_price * 1.04, 2),
                    "secondary_target": round(ref_price * 1.06, 2),
                    "recommended_quantity": 10,
                },
                "requires_human_approval_for_live": True,
            }
        ]

        staged = await live_trades_staging_service.stage_from_synthesis(
            session=session,
            synthesis=syn,
            posture=DecisionMemoStatus.BUY_CANDIDATE,
            risk_panel=panel_out,
        )
        await session.commit()
        assert staged is not None
        assert staged.approval_status == "STAGED_AWAITING_APPROVAL"

        # 1. Unapproved live execution MUST fail
        with pytest.raises(MarketMindException):
            await live_trades_staging_service.execute_staged_trade(
                session=session,
                staged_trade_id=staged.staged_trade_id,
                current_market_price=ref_price,
                mode=TradingMode.HUMAN_APPROVED_LIVE,
            )

        # 2. Quantity mismatch during approval MUST invalidate
        with pytest.raises(MarketMindException):
            await live_trades_staging_service.approve_staged_trade(
                session=session,
                staged_trade_id=staged.staged_trade_id,
                user_id="trader_1",
                current_market_price=ref_price,
                approved_quantity=staged.quantity + 5,
            )

        # Stage a second fresh proposal to test price drift invalidation & paper execution
        staged2 = await live_trades_staging_service.stage_from_synthesis(
            session=session,
            synthesis=syn,
            posture=DecisionMemoStatus.BUY_CANDIDATE,
            risk_panel=panel_out,
        )
        await session.commit()
        assert staged2 is not None

        # 3. Material price drift (>0.5%) MUST raise PriceDriftException
        with pytest.raises(PriceDriftException):
            await live_trades_staging_service.approve_staged_trade(
                session=session,
                staged_trade_id=staged2.staged_trade_id,
                user_id="trader_1",
                current_market_price=round(ref_price * 1.03, 2),
            )

        # 4. Stage a third proposal, approve cleanly at current price, and execute in PAPER_TRADING mode
        staged3 = await live_trades_staging_service.stage_from_synthesis(
            session=session,
            synthesis=syn,
            posture=DecisionMemoStatus.BUY_CANDIDATE,
            risk_panel=panel_out,
        )
        await session.commit()
        approved = await live_trades_staging_service.approve_staged_trade(
            session=session,
            staged_trade_id=staged3.staged_trade_id,
            user_id="trader_1",
            current_market_price=ref_price,
            approved_quantity=staged3.quantity,
            user_comment="Verified risk & invalidations",
        )
        assert approved.approval_status == "HUMAN_APPROVED"

        paper_order = await live_trades_staging_service.execute_staged_trade(
            session=session,
            staged_trade_id=staged3.staged_trade_id,
            current_market_price=ref_price,
            mode=TradingMode.PAPER_TRADING,
        )
        assert paper_order.status == "FILLED"
        assert paper_order.trading_mode == TradingMode.PAPER_TRADING.value


# ==============================================================================
# 6. FASTAPI REST & WEBSOCKET ARCHITECTURE INTEGRATION TESTS
# ==============================================================================

def test_fastapi_architecture_rest_and_websocket_endpoints():
    with TestClient(app) as client:
        # 1. Agent/Architecture status
        st = client.get("/api/v1/agent/status")
        assert st.status_code == 200
        assert st.json()["architecture"] == "EVIDENCE_TO_DECISION_PIPELINE_V2"

        # 2. Run full architecture pipeline via REST
        pipe_resp = client.post(
            "/api/v1/pipeline/run",
            json={"symbol": "INFY", "exchange": "NSE", "timeframe": "15m", "max_hypothesis_iterations": 2},
        )
        assert pipe_resp.status_code == 200
        pipe_data = pipe_resp.json()
        assert "synthesis" in pipe_data
        assert "decision_memo" in pipe_data
        assert "risk_panel" in pipe_data
        assert "hypothesis_testing" in pipe_data

        # 3. Integrated Dashboard endpoint
        dash_resp = client.get("/api/v1/dashboard?symbol=INFY")
        assert dash_resp.status_code == 200
        dash = dash_resp.json()
        assert dash["operating_mode"] == "OBSERVATION"
        assert dash["latest_decision_memo"]["instrument"] == "INFY"

        # 4. Synthesis, Memos, Evidence, Hypotheses, & Chatbot RAG endpoints
        assert client.get("/api/v1/synthesis/latest/INFY").status_code == 200
        assert client.get("/api/v1/memos?instrument=INFY").status_code == 200
        assert client.get("/api/v1/evidence?instrument=INFY").status_code == 200
        assert client.get("/api/v1/hypotheses?instrument=INFY").status_code == 200
        assert client.get("/api/v1/risk-panel/reviews?instrument=INFY").status_code == 200
        assert client.get("/api/v1/chat/context/INFY").status_code == 200

        chat_resp = client.post(
            "/api/v1/chat/ask",
            json={"question": "Why did the agent flag INFY and what could invalidate the analysis?", "symbol": "INFY"},
        )
        assert chat_resp.status_code == 200
        assert "INFY" in chat_resp.json()["answer"]
