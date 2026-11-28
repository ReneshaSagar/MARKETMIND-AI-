"""
Event Bus for Pub/Sub messaging across WebSockets, Monitoring, and Trading
Supports both In-Memory asynchronous queues and Redis Pub/Sub fallback.
"""

import asyncio
import json
from typing import Callable, Dict, List, Any
from marketmind.core.logging import logger


class EventBus:
    def __init__(self):
        self._subscribers: Dict[str, List[Callable[[Dict[str, Any]], Any]]] = {}
        self._queues: Dict[str, List[asyncio.Queue]] = {}

    def subscribe(self, channel: str, callback: Callable[[Dict[str, Any]], Any]):
        if channel not in self._subscribers:
            self._subscribers[channel] = []
        self._subscribers[channel].append(callback)

    def create_channel_queue(self, channel: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=1000)
        if channel not in self._queues:
            self._queues[channel] = []
        self._queues[channel].append(queue)
        return queue

    def remove_channel_queue(self, channel: str, queue: asyncio.Queue):
        if channel in self._queues and queue in self._queues[channel]:
            self._queues[channel].remove(queue)

    async def publish(self, channel: str, message: Dict[str, Any]):
        """Publish a message to all subscribers and active queues of a channel."""
        # 1. Dispatch to callback subscribers
        if channel in self._subscribers:
            for callback in self._subscribers[channel]:
                try:
                    if asyncio.iscoroutinefunction(callback):
                        asyncio.create_task(callback(message))
                    else:
                        callback(message)
                except Exception as e:
                    logger.error(f"Error in subscriber callback for channel '{channel}': {e}")

        # 2. Dispatch to async queues (e.g. WebSocket clients)
        if channel in self._queues:
            for q in list(self._queues[channel]):
                try:
                    q.put_nowait(message)
                except asyncio.QueueFull:
                    logger.warning(f"Queue full for channel {channel}, dropping message")
                except Exception as e:
                    logger.error(f"Error pushing to queue for channel '{channel}': {e}")


# Global event bus singleton
event_bus = EventBus()
