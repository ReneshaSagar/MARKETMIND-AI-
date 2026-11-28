"""
Multi-Level Persistent Memory Management
Handles Knowledge, Market, Decision, Portfolio, Strategy, and Session memory.
"""

from typing import Dict, Any, Optional, List
from datetime import datetime, timezone, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.models.agent import AgentMemory


class AgentMemoryManager:
    """Manages multi-tier agent memory across runs and user sessions."""

    @classmethod
    async def set_memory(
        cls,
        session: AsyncSession,
        memory_type: str,
        key: str,
        value: Dict[str, Any],
        ttl_seconds: Optional[int] = None,
    ) -> AgentMemory:
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=ttl_seconds) if ttl_seconds else None

        stmt = select(AgentMemory).where(
            AgentMemory.memory_type == memory_type,
            AgentMemory.key == key,
        )
        res = await session.execute(stmt)
        record = res.scalars().first()

        if record:
            record.value = value
            record.expires_at = expires_at
        else:
            record = AgentMemory(
                memory_type=memory_type,
                key=key,
                value=value,
                expires_at=expires_at,
            )
            session.add(record)

        await session.commit()
        await session.refresh(record)
        return record

    @classmethod
    async def get_memory(
        cls,
        session: AsyncSession,
        memory_type: str,
        key: str,
    ) -> Optional[Dict[str, Any]]:
        stmt = select(AgentMemory).where(
            AgentMemory.memory_type == memory_type,
            AgentMemory.key == key,
        )
        res = await session.execute(stmt)
        record = res.scalars().first()

        if not record:
            return None

        # Check TTL
        if record.expires_at:
            now = datetime.now(timezone.utc)
            if now > record.expires_at.replace(tzinfo=timezone.utc if record.expires_at.tzinfo is None else None):
                await session.delete(record)
                await session.commit()
                return None

        return record.value
