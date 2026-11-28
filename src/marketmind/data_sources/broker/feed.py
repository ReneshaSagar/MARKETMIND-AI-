"""
Broker Account & Position Feed Adapter (Architecture Section 3.3)
Supplies authorized broker account, order, and position context.
"""

from typing import Any, Dict
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.services.portfolio import PortfolioManager
from marketmind.services.trading import (
    DhanBrokerAdapter,
    PaperBrokerAdapter,
    UpstoxBrokerAdapter,
    ZerodhaBrokerAdapter,
)


class BrokerFeedService:
    def __init__(self):
        self.adapters = {
            "PAPER": PaperBrokerAdapter(),
            "ZERODHA": ZerodhaBrokerAdapter(),
            "UPSTOX": UpstoxBrokerAdapter(),
            "DHAN": DhanBrokerAdapter(),
        }

    async def get_account_and_broker_status(
        self, session: AsyncSession, user_id: str = "system_default_trader"
    ) -> Dict[str, Any]:
        portfolio = await PortfolioManager.get_or_create_default_portfolio(session, user_id=user_id)
        summary = await PortfolioManager.get_portfolio_summary(session, portfolio.id)
        broker_connections = {}
        for name, adapter in self.adapters.items():
            broker_connections[name] = await adapter.is_authenticated()

        return {
            "portfolio": summary,
            "broker_connections": broker_connections,
        }


broker_feed_service = BrokerFeedService()
