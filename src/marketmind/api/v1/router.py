"""
API v1 Central Router
Combines all versioned endpoints.
"""

from fastapi import APIRouter
from marketmind.api.v1.endpoints import (
    health,
    auth,
    agent,
    architecture_routes,
    knowledge,
    market,
    news,
    strategies,
    portfolio,
    trading,
    monitoring,
    backtest,
)
from marketmind.api.v1 import websockets

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(agent.router)
api_router.include_router(architecture_routes.router)
api_router.include_router(knowledge.router)
api_router.include_router(market.router)
api_router.include_router(news.router)
api_router.include_router(strategies.router)
api_router.include_router(portfolio.router)
api_router.include_router(trading.router)
api_router.include_router(monitoring.router)
api_router.include_router(backtest.router)
api_router.include_router(websockets.router)
