"""
MARKETMIND Database Models Package
Exports all declarative models.
"""

from marketmind.core.database import Base
from marketmind.models.base import TimestampMixin, generate_uuid, utc_now
from marketmind.models.user import User, UserPermissions, AuditLog
from marketmind.models.broker import ConnectedBroker, ApiProviderConfig
from marketmind.models.market import (
    MarketSymbol,
    MarketQuote,
    MarketCandle,
    MarketIndex,
    MarketEvent,
    TechnicalIndicator,
    MarketRegime,
)
from marketmind.models.news import NewsArticle, NewsEntity, NewsEventCluster
from marketmind.models.knowledge import (
    KnowledgeDocument,
    KnowledgeChunk,
    KnowledgeEmbedding,
    RagRetrievalLog,
)
from marketmind.models.agent import (
    AgentRun,
    AgentDecision,
    AgentEvidence,
    AgentMemory,
)
from marketmind.models.strategy import (
    TradingStrategy,
    StrategyVersion,
    StrategyBacktest,
)
from marketmind.models.portfolio import (
    Portfolio,
    PortfolioHolding,
    TradeProposal,
    TradeApproval,
    Order,
    OrderEvent,
    Execution,
)
from marketmind.models.risk import (
    RiskLimit,
    RiskEvent,
    Alert,
    Notification,
)
from marketmind.models.architecture import (
    SecFiling,
    SocialSignal,
    EvidenceRecord,
    HypothesisRecordModel,
    SimulationRun,
    RiskPanelReview,
    SynthesisRecordModel,
    StagedTrade,
    DecisionMemo,
)

__all__ = [
    "Base",
    "TimestampMixin",
    "generate_uuid",
    "utc_now",
    "User",
    "UserPermissions",
    "AuditLog",
    "ConnectedBroker",
    "ApiProviderConfig",
    "MarketSymbol",
    "MarketQuote",
    "MarketCandle",
    "MarketIndex",
    "MarketEvent",
    "TechnicalIndicator",
    "MarketRegime",
    "NewsArticle",
    "NewsEntity",
    "NewsEventCluster",
    "KnowledgeDocument",
    "KnowledgeChunk",
    "KnowledgeEmbedding",
    "RagRetrievalLog",
    "AgentRun",
    "AgentDecision",
    "AgentEvidence",
    "AgentMemory",
    "TradingStrategy",
    "StrategyVersion",
    "StrategyBacktest",
    "Portfolio",
    "PortfolioHolding",
    "TradeProposal",
    "TradeApproval",
    "Order",
    "OrderEvent",
    "Execution",
    "RiskLimit",
    "RiskEvent",
    "Alert",
    "Notification",
    "SecFiling",
    "SocialSignal",
    "EvidenceRecord",
    "HypothesisRecordModel",
    "SimulationRun",
    "RiskPanelReview",
    "SynthesisRecordModel",
    "StagedTrade",
    "DecisionMemo",
]
