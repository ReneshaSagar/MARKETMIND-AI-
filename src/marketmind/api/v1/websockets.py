"""
WebSocket Endpoints for Real-Time Market Feeds, Agent Updates, Alerts, and Orders
"""

import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from marketmind.core.events import event_bus
from marketmind.core.logging import logger

router = APIRouter(prefix="/ws", tags=["WebSockets"])


@router.websocket("/market")
async def websocket_market_feed(websocket: WebSocket):
    """Real-time streaming market quote ticks and depth."""
    await websocket.accept()
    queue = event_bus.create_channel_queue("market")
    logger.info("Client connected to /ws/market")
    try:
        while True:
            # Send queued message or heartbeat
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                await websocket.send_json(msg)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "HEARTBEAT", "status": "ALIVE"})
    except WebSocketDisconnect:
        logger.info("Client disconnected from /ws/market")
    finally:
        event_bus.remove_channel_queue("market", queue)


@router.websocket("/agent")
async def websocket_agent_updates(websocket: WebSocket):
    """Streaming updates of agent reasoning, decision lifecycle, and tool invocations."""
    await websocket.accept()
    queue = event_bus.create_channel_queue("agent")
    logger.info("Client connected to /ws/agent")
    try:
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                await websocket.send_json(msg)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "HEARTBEAT", "agent": "READY"})
    except WebSocketDisconnect:
        logger.info("Client disconnected from /ws/agent")
    finally:
        event_bus.remove_channel_queue("agent", queue)


@router.websocket("/alerts")
async def websocket_alerts_feed(websocket: WebSocket):
    """Real-time notifications for price breakouts, stop-loss proximity, and regime changes."""
    await websocket.accept()
    queue = event_bus.create_channel_queue("alerts")
    logger.info("Client connected to /ws/alerts")
    try:
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                await websocket.send_json(msg)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "HEARTBEAT", "surveillance": "ACTIVE"})
    except WebSocketDisconnect:
        logger.info("Client disconnected from /ws/alerts")
    finally:
        event_bus.remove_channel_queue("alerts", queue)


@router.websocket("/portfolio")
async def websocket_portfolio_updates(websocket: WebSocket):
    """Streaming portfolio equity updates, unrealized P&L, and trade execution fills."""
    await websocket.accept()
    queue = event_bus.create_channel_queue("portfolio")
    logger.info("Client connected to /ws/portfolio")
    try:
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                await websocket.send_json(msg)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "HEARTBEAT", "portfolio": "SYNCED"})
    except WebSocketDisconnect:
        logger.info("Client disconnected from /ws/portfolio")
    finally:
        event_bus.remove_channel_queue("portfolio", queue)


@router.websocket("/dashboard")
async def websocket_dashboard_stream(websocket: WebSocket):
    """Consolidated real-time stream for Integrated Dashboard View."""
    await websocket.accept()
    queue = event_bus.create_channel_queue("dashboard")
    logger.info("Client connected to /ws/dashboard")
    try:
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                await websocket.send_json(msg)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "HEARTBEAT", "dashboard": "READY"})
    except WebSocketDisconnect:
        logger.info("Client disconnected from /ws/dashboard")
    finally:
        event_bus.remove_channel_queue("dashboard", queue)


@router.websocket("/pipeline")
async def websocket_pipeline_stream(websocket: WebSocket):
    """Real-time stage progression events across Workers, Hypothesis Loop, Risk Panel, and Synthesis."""
    await websocket.accept()
    queue = event_bus.create_channel_queue("pipeline")
    logger.info("Client connected to /ws/pipeline")
    try:
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                await websocket.send_json(msg)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "HEARTBEAT", "pipeline": "IDLE"})
    except WebSocketDisconnect:
        logger.info("Client disconnected from /ws/pipeline")
    finally:
        event_bus.remove_channel_queue("pipeline", queue)


@router.websocket("/staging")
async def websocket_staging_stream(websocket: WebSocket):
    """Real-time updates for Live Trades Staging and approval expirations."""
    await websocket.accept()
    queue = event_bus.create_channel_queue("staging")
    logger.info("Client connected to /ws/staging")
    try:
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                await websocket.send_json(msg)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "HEARTBEAT", "staging": "WATCHING"})
    except WebSocketDisconnect:
        logger.info("Client disconnected from /ws/staging")
    finally:
        event_bus.remove_channel_queue("staging", queue)
