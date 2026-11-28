"""
Comprehensive Automated Test Suite for MARKETMIND AI
Tests Quantitative Engine, Regimes, Scenarios, Risk Limits, Paper Trading,
Backtesting, RAG Retrieval, News Impact, and API Endpoints.
"""

import sys
import pytest
import numpy as np
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "src"))

from marketmind.core.config import settings, TradingMode
from marketmind.core.database import AsyncSessionLocal, init_db, engine
from marketmind.core.security import get_password_hash, verify_password, create_access_token, decode_access_token
from marketmind.services.quantitative import (
    TechnicalAnalysisEngine,
    MarketRegimeClassifier,
    ScenarioEngine,
)
from marketmind.services.market_data import market_data_registry
from marketmind.services.news import RSSFeedNewsProvider, NewsDeduplicator, NewsImpactEngine
from marketmind.services.rag import (
    DocumentParser,
    SemanticChunker,
    get_embedding_provider,
    HybridRetriever,
)
from marketmind.services.risk import risk_engine, RiskEngine
from marketmind.services.trading import (
    PaperBrokerAdapter,
    OrderSubmissionDTO,
    execution_engine,
)
from marketmind.services.backtesting import BacktestEngine
from marketmind.services.agent import master_agent, ProactiveMarketMonitor


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    import asyncio
    asyncio.run(init_db())
    yield


@pytest.fixture
def synthetic_ohlcv():
    np.random.seed(42)
    n = 120
    prices = 1000 + np.cumsum(np.random.randn(n) * 4)
    df = pd.DataFrame({
        "open": prices + np.random.randn(n),
        "high": prices + np.abs(np.random.randn(n) * 3),
        "low": prices - np.abs(np.random.randn(n) * 3),
        "close": prices,
        "volume": np.random.randint(15000, 60000, size=n),
    })
    return df


# ==============================================================================
# 1. SECURITY & AUTHENTICATION TESTS
# ==============================================================================

def test_password_hashing():
    pwd = "SecretPassword123!"
    hashed = get_password_hash(pwd)
    assert verify_password(pwd, hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_jwt_token_flow():
    token = create_access_token({"sub": "trader_alice", "role": "portfolio_manager"})
    data = decode_access_token(token)
    assert data is not None
    assert data.username == "trader_alice"
    assert data.role == "portfolio_manager"


# ==============================================================================
# 2. QUANTITATIVE & TECHNICAL ANALYSIS TESTS
# ==============================================================================

def test_technical_indicator_calculations(synthetic_ohlcv):
    res = TechnicalAnalysisEngine.analyze(synthetic_ohlcv)
    assert "error" not in res
    m = res["symbol_metrics"]
    assert 0 <= m["rsi_14"] <= 100
    assert "macd" in m
    assert "macd_signal" in m
    assert "adx_14" in m
    assert "atr_14" in m
    assert "vwap" in m
    assert "pivots" in res
    assert "fibonacci" in res


def test_candlestick_pattern_detection():
    # Construct a clean hammer candle
    df = pd.DataFrame({
        "open": [100.0, 95.0, 92.0],
        "high": [101.0, 96.0, 92.5],
        "low": [98.0, 93.0, 84.0],  # Long lower shadow (8 points vs 2 point body)
        "close": [99.0, 94.0, 90.0],
        "volume": [1000, 1500, 3000],
    })
    patterns = TechnicalAnalysisEngine.detect_candlestick_patterns(df)
    pattern_names = [p["pattern"] for p in patterns]
    assert any("HAMMER" in name or "HANGING_MAN" in name or "DOJI" in name for name in pattern_names)


def test_market_regime_classification(synthetic_ohlcv):
    regime = MarketRegimeClassifier.classify(synthetic_ohlcv)
    assert regime["regime"] in MarketRegimeClassifier.REGIMES
    assert 0.0 <= regime["confidence"] <= 1.0
    assert len(regime["suitable_strategies"]) > 0


def test_scenario_engine_triggers(synthetic_ohlcv):
    scenarios = ScenarioEngine.evaluate_scenarios(synthetic_ohlcv)
    assert isinstance(scenarios, list)
    for s in scenarios:
        assert "scenario_id" in s
        assert "trigger_condition" in s
        assert "potential_actions" in s


# ==============================================================================
# 3. RISK MANAGEMENT & HARD CEILINGS
# ==============================================================================

def test_risk_position_sizing():
    total_cap = 1000000.0
    entry_p = 2500.0
    stop_p = 2450.0  # Risk per share = Rs 50
    # 1% risk budget = Rs 10,000 -> Max shares = 10,000 / 50 = 200 shares
    qty, risk_amt = RiskEngine.calculate_position_size(total_cap, entry_p, stop_p, max_risk_pct=1.0)
    assert qty == 200
    assert risk_amt == 10000.0


def test_risk_violations_enforcement():
    eng = RiskEngine()
    summary = {
        "total_capital": 1000000.0,
        "cash_balance": 1000000.0,
        "daily_pnl_pct": -3.5,  # Exceeds 3% daily loss
        "open_positions": ["P1", "P2", "P3", "P4", "P5"],  # Max 5 positions
    }
    # Should reject due to daily loss breach, max open positions, and invalid R:R
    res = eng.validate_trade_proposal(
        symbol="RELIANCE",
        transaction_type="BUY",
        proposed_price=3000.0,
        stop_loss=2900.0,
        target_price=3050.0,  # Only 0.5 R:R
        requested_quantity=20,
        portfolio_summary=summary,
    )
    assert res.is_approved is False
    assert len(res.violations) >= 2


def test_kill_switch_activation():
    eng = RiskEngine()
    eng.activate_kill_switch("UnitTest manual trigger")
    assert eng.is_kill_switch_active is True
    eng.deactivate_kill_switch("admin")
    assert eng.is_kill_switch_active is False


# ==============================================================================
# 4. PAPER TRADING & BROKER ADAPTER
# ==============================================================================

@pytest.mark.asyncio
async def test_paper_broker_execution():
    broker = PaperBrokerAdapter(default_slippage_pct=0.02)
    order = OrderSubmissionDTO(
        symbol="TCS",
        exchange="NSE",
        transaction_type="BUY",
        order_type="MARKET",
        quantity=10,
        price=4000.0,
    )
    res = await broker.place_order(order)
    assert res.status == "FILLED"
    assert res.filled_quantity == 10
    assert res.average_fill_price >= 4000.0  # Slippage modeled
    assert res.brokerage_fee > 0


# ==============================================================================
# 5. BACKTESTING ENGINE
# ==============================================================================

def test_backtesting_simulation():
    np.random.seed(99)
    n = 200
    prices = 1000 + np.cumsum(np.random.randn(n) * 3 + 0.3)
    df = pd.DataFrame({
        "open": prices, "high": prices + 3, "low": prices - 3, "close": prices, "volume": 20000
    })
    res = BacktestEngine.run_backtest(df, initial_capital=100000.0)
    assert "metrics" in res
    assert "total_return_pct" in res["metrics"]
    assert "win_rate_pct" in res["metrics"]
    assert "max_drawdown_pct" in res["metrics"]


# ==============================================================================
# 6. RAG RETRIEVAL & KNOWLEDGE INGESTION
# ==============================================================================

def test_document_parser_and_chunker():
    p = Path("stock_market_agent_project.txt")
    sections = DocumentParser.parse(p)
    assert len(sections) > 0
    chunker = SemanticChunker(chunk_size=400)
    chunks = chunker.chunk_sections(sections, document_name="Project")
    assert len(chunks) > 0


@pytest.mark.asyncio
async def test_hybrid_rag_retrieval():
    async with AsyncSessionLocal() as session:
        evidences = await HybridRetriever.hybrid_retrieve(
            session=session,
            query="What is the rule on capital preservation and RSI oversold?",
            top_k=3,
        )
        assert len(evidences) > 0
        assert hasattr(evidences[0], "content")
        assert evidences[0].score > 0


# ==============================================================================
# 7. NEWS DEDUPLICATION & IMPACT ENGINE
# ==============================================================================

def test_news_deduplication():
    from marketmind.services.news.base import NewsArticleDTO
    from datetime import datetime, timezone

    a1 = NewsArticleDTO(
        headline="RBI keeps repo rate unchanged at 6.5 percent in policy review",
        publisher="Reuters",
        url="https://test.com/1",
        published_at=datetime.now(timezone.utc),
        source_provider="TEST",
    )
    a2 = NewsArticleDTO(
        headline="RBI keeps repo rate unchanged at 6.50% during monetary review",
        publisher="Bloomberg",
        url="https://test.com/2",
        published_at=datetime.now(timezone.utc),
        source_provider="TEST",
    )
    deduped = NewsDeduplicator.deduplicate([a1, a2])
    assert len(deduped) == 1  # Near duplicate correctly merged


def test_news_event_impact_engine():
    from marketmind.services.news.base import NewsArticleDTO
    from datetime import datetime, timezone

    article = NewsArticleDTO(
        headline="RBI MPC hikes repo rate unexpectedly by 25 bps to curb inflation",
        publisher="Livemint",
        url="https://test.com/rbi",
        published_at=datetime.now(timezone.utc),
        source_provider="TEST",
    )
    impact = NewsImpactEngine.analyze_event_impact(article)
    assert impact["event_category"] == "CENTRAL_BANK_POLICY"
    assert "NIFTY BANK" in impact["affected_symbols"] or "BANKING" in impact["affected_sectors"]
    assert len(impact["negative_implications"]) > 0


# ==============================================================================
# 8. MASTER AGENT DECISION PIPELINE
# ==============================================================================

@pytest.mark.asyncio
async def test_master_agent_decision_pipeline():
    async with AsyncSessionLocal() as session:
        dec = await master_agent.analyze_symbol(session, "RELIANCE")
        assert dec["symbol"] == "RELIANCE"
        assert dec["decision"] in [
            "BUY_CANDIDATE",
            "SELL_CANDIDATE",
            "HOLD",
            "WAIT",
            "NO_TRADE",
            "REJECTED_BY_RISK",
            "HUMAN_REVIEW_REQUIRED",
        ]
        assert "reasoning" in dec
        assert "market_regime" in dec
        assert "data_quality" in dec
