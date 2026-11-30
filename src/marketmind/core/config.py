"""
Application Configuration for MARKETMIND AI
Using Pydantic Settings v2
"""

from enum import Enum
from pathlib import Path
from typing import Optional, List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"


class TradingMode(str, Enum):
    OBSERVATION = "OBSERVATION"
    PAPER_TRADING = "PAPER_TRADING"
    HUMAN_APPROVED_LIVE = "HUMAN_APPROVED_LIVE_TRADING"


class MarketDataProviderType(str, Enum):
    SIMULATION = "simulation"
    ZERODHA = "zerodha"
    UPSTOX = "upstox"
    DHAN = "dhan"
    ANGEL_ONE = "angel_one"


class NewsProviderType(str, Enum):
    RSS_FEED = "rss_feed"
    MARKETAUX = "marketaux"
    NEWSAPI = "newsapi"
    FMP = "fmp"
    GDELT = "gdelt"


class LLMProviderType(str, Enum):
    GEMINI = "gemini"
    OPENAI = "openai"
    REQUESTY = "requesty"
    ANTHROPIC = "anthropic"
    HEURISTIC_RULE = "heuristic_rule"


class EmbeddingProviderType(str, Enum):
    GEMINI = "gemini"
    OPENAI = "openai"
    LOCAL_FAST = "local_fast"
    DETERMINISTIC = "deterministic"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # General
    PROJECT_NAME: str = "MARKETMIND AI"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: Environment = Environment.DEVELOPMENT
    DEBUG: bool = True
    ALLOWED_ORIGINS: List[str] = ["*"]
    SECRET_KEY: str = "marketmind_super_secure_jwt_secret_change_in_production_key_2026"
    ENCRYPTION_KEY: str = "marketmind_32bytes_encryption_key_demo!!"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 1 day

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./marketmind.db"
    DATABASE_ECHO: bool = False
    POSTGRES_PGVECTOR_ENABLED: bool = False

    # Redis & Event Bus
    REDIS_URL: Optional[str] = None
    USE_IN_MEMORY_EVENT_BUS: bool = True

    # Trading Execution & Safety
    DEFAULT_TRADING_MODE: TradingMode = TradingMode.OBSERVATION
    KILL_SWITCH_ACTIVE: bool = False
    APPROVAL_TIMEOUT_SECONDS: int = 120  # Human approvals expire in 2 minutes
    MAX_PRICE_DRIFT_PERCENT: float = 0.5  # Invalidate approval if price moves > 0.5%
    MAX_RISK_DRIFT_PERCENT: float = 5.0   # Invalidate approval if risk drifts > 5.0%
    CONTRACT_SCHEMA_VERSION: str = "1.0"

    # Hypothesis Testing Loop Bounds
    HYPOTHESIS_MAX_ITERATIONS: int = 3
    HYPOTHESIS_MAX_DURATION_MS: int = 15000
    HYPOTHESIS_MIN_SAMPLE_TRADES: int = 2
    HYPOTHESIS_SENSITIVITY_TOLERANCE: float = 0.45

    # SEC EDGAR & Public Social Media Signal Sources
    SEC_EDGAR_ENABLED: bool = True
    SEC_EDGAR_BASE_URL: str = "https://data.sec.gov"
    SEC_EDGAR_USER_AGENT: str = "MarketMindAI ResearchEngine/1.0 (compliance@marketmind.local)"
    SOCIAL_SIGNALS_ENABLED: bool = True
    SOCIAL_REDDIT_USER_AGENT: str = "MarketMindAI/1.0"
    REDDIT_CLIENT_ID: Optional[str] = None
    REDDIT_CLIENT_SECRET: Optional[str] = None
    STOCKTWITS_ACCESS_TOKEN: Optional[str] = None
    
    # Risk Limits Defaults (SEBI / Indian Equity context)
    MAX_CAPITAL_ALLOCATION: float = 1000000.0  # INR 10 Lakhs default
    MAX_RISK_PER_TRADE_PERCENT: float = 1.0  # Max 1% portfolio risk per trade
    MAX_DAILY_LOSS_PERCENT: float = 3.0  # Circuit breaker if daily loss reaches 3%
    MAX_PORTFOLIO_DRAWDOWN_PERCENT: float = 10.0
    MAX_OPEN_POSITIONS: int = 5
    MAX_SECTOR_EXPOSURE_PERCENT: float = 25.0
    MIN_RISK_REWARD_RATIO: float = 1.5

    # LLM Settings
    LLM_PROVIDER: LLMProviderType = LLMProviderType.GEMINI
    LLM_API_KEY: Optional[str] = None
    LLM_MODEL: str = "openai/gpt-4o-mini"
    LLM_BASE_URL: Optional[str] = "https://router.requesty.ai/v1"
    LLM_TEMPERATURE: float = 0.1
    LLM_MAX_TOKENS: int = 4096

    # Embedding & RAG Settings
    EMBEDDING_PROVIDER: EmbeddingProviderType = EmbeddingProviderType.DETERMINISTIC
    EMBEDDING_API_KEY: Optional[str] = None
    EMBEDDING_MODEL: str = "text-embedding-004"
    EMBEDDING_DIMENSION: int = 768
    RAG_TOP_K: int = 5
    RAG_SIMILARITY_THRESHOLD: float = 0.65
    CHUNK_SIZE: int = 800
    CHUNK_OVERLAP: int = 150

    # Market Data Providers
    PRIMARY_MARKET_PROVIDER: MarketDataProviderType = MarketDataProviderType.SIMULATION
    ZERODHA_API_KEY: Optional[str] = None
    ZERODHA_API_SECRET: Optional[str] = None
    ZERODHA_ACCESS_TOKEN: Optional[str] = None
    UPSTOX_API_KEY: Optional[str] = None
    UPSTOX_API_SECRET: Optional[str] = None
    DHAN_CLIENT_ID: Optional[str] = None
    DHAN_ACCESS_TOKEN: Optional[str] = None
    ANGEL_ONE_API_KEY: Optional[str] = None
    FINNHUB_API_KEY: Optional[str] = None
    FINNHUB_SECRET: Optional[str] = None

    # News Providers
    PRIMARY_NEWS_PROVIDER: NewsProviderType = NewsProviderType.RSS_FEED
    MARKETAUX_API_KEY: Optional[str] = None
    NEWSAPI_API_KEY: Optional[str] = None
    FMP_API_KEY: Optional[str] = None

    # Proactive Monitoring & Notifications
    MONITORING_INTERVAL_SECONDS: int = 30
    TELEGRAM_BOT_TOKEN: Optional[str] = None
    TELEGRAM_CHAT_ID: Optional[str] = None

    # Storage paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent.parent
    DATA_DIR: Path = BASE_DIR / "data"
    KNOWLEDGE_DIR: Path = BASE_DIR / "data" / "knowledge_base"


settings = Settings()
