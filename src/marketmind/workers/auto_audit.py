"""
Event-Driven Auto-Audit Background Watcher
Automatically keeps Decision Memos, Quantitative Audits, and Risk Panel reviews
fresh whenever material market, portfolio, or watchlist updates occur — without
requiring manual "Run Pipeline" clicks.

Triggers:
1. Event-driven: Adding/updating a holding, syncing Zerodha, adding a watchlist stock,
   or viewing a stock whose latest audit is missing or stale (> 4h).
2. Periodic market watcher (every 5 minutes): Re-audits owned + watchlisted symbols
   ONLY when price moves >= 1.5%, a stop-loss is breached, or the last audit is > 4h old.
"""

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy import select

from marketmind.core.database import AsyncSessionLocal
from marketmind.core.logging import logger
from marketmind.models.architecture import SynthesisRecordModel
from marketmind.services.market_data import market_data_registry


class AutoAuditWatcher:
    """Concurrency-safe, event-driven background audit scheduler."""

    CHECK_INTERVAL_SECONDS: int = 300        # 5-minute periodic market monitor
    STALE_AUDIT_HOURS: float = 4.0           # Re-audit if latest synthesis > 4h old
    PRICE_MOVE_THRESHOLD_PCT: float = 1.5    # Re-audit on >= 1.5% price move
    MIN_COOLDOWN_SECONDS: float = 180.0      # Prevent duplicate audits within 3 min

    def __init__(self) -> None:
        self._running: bool = False
        self._loop_task: Optional[asyncio.Task] = None
        self._in_flight: Set[str] = set()
        self._last_audited: Dict[str, Tuple[datetime, float]] = {}
        self._recent_events: List[Dict[str, Any]] = []
        self._sem: Optional[asyncio.Semaphore] = None

    def _get_sem(self) -> asyncio.Semaphore:
        if self._sem is None:
            self._sem = asyncio.Semaphore(2)
        return self._sem

    async def start(self) -> None:
        """Start the periodic background market watcher."""
        if self._running:
            return
        self._running = True
        self._loop_task = asyncio.create_task(self._monitor_loop())
        logger.info("AutoAuditWatcher started (event-driven + 5m material-change monitor).")

    async def stop(self) -> None:
        """Gracefully stop the background watcher."""
        self._running = False
        if self._loop_task and not self._loop_task.done():
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
        logger.info("AutoAuditWatcher stopped.")

    def schedule_symbol_audit(
        self,
        symbol: str,
        reason: str = "event_update",
        timeframe: str = "15m",
        force: bool = False,
        stage_candidate_trade: bool = False,
    ) -> bool:
        """
        Non-blocking trigger: schedules a background audit for `symbol` if not already
        in-flight or within cooldown. Returns True if scheduled, False if skipped.
        """
        clean = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        if not clean:
            return False

        if clean in self._in_flight:
            return False

        now = datetime.now(timezone.utc)
        if not force and clean in self._last_audited:
            last_dt, _ = self._last_audited[clean]
            if (now - last_dt).total_seconds() < self.MIN_COOLDOWN_SECONDS:
                return False

        self._in_flight.add(clean)
        asyncio.create_task(
            self._run_audit_task(
                symbol=clean,
                reason=reason,
                timeframe=timeframe,
                stage_candidate_trade=stage_candidate_trade,
            )
        )
        return True

    async def _run_audit_task(
        self,
        symbol: str,
        reason: str,
        timeframe: str = "15m",
        stage_candidate_trade: bool = False,
    ) -> None:
        from marketmind.workers.pipeline_orchestrator import architecture_pipeline_orchestrator

        sem = self._get_sem()
        started_at = datetime.now(timezone.utc)
        try:
            async with sem:
                # Resolve true exchange dynamically (NSE via Zerodha vs NASDAQ via Finnhub)
                quote = await market_data_registry.get_quote(symbol)
                resolved_exchange = (quote.exchange or "NSE").upper() if quote else "NSE"
                live_price = float(quote.last_price) if quote and quote.last_price > 0 else 0.0

                async with AsyncSessionLocal() as db:
                    await architecture_pipeline_orchestrator.execute_pipeline(
                        session=db,
                        symbol=symbol,
                        exchange=resolved_exchange,
                        timeframe=timeframe,
                        max_hypothesis_iterations=2,
                        stage_candidate_trade=stage_candidate_trade,
                    )

                finished_at = datetime.now(timezone.utc)
                self._last_audited[symbol] = (finished_at, live_price)
                self._record_event(
                    symbol=symbol,
                    exchange=resolved_exchange,
                    reason=reason,
                    price=live_price,
                    status="COMPLETED",
                    timestamp=finished_at,
                )
                logger.info(f"AutoAudit completed for {symbol} ({resolved_exchange}) [reason={reason}]")
        except Exception as exc:
            logger.warning(f"AutoAudit failed for {symbol} [reason={reason}]: {exc}")
            self._record_event(
                symbol=symbol,
                exchange="UNKNOWN",
                reason=reason,
                price=0.0,
                status=f"FAILED: {str(exc)[:80]}",
                timestamp=datetime.now(timezone.utc),
            )
        finally:
            self._in_flight.discard(symbol)

    def _record_event(
        self,
        symbol: str,
        exchange: str,
        reason: str,
        price: float,
        status: str,
        timestamp: datetime,
    ) -> None:
        self._recent_events.insert(
            0,
            {
                "symbol": symbol,
                "exchange": exchange,
                "reason": reason,
                "price": round(price, 2),
                "status": status,
                "timestamp": timestamp.isoformat(),
            },
        )
        self._recent_events = self._recent_events[:25]

    async def _collect_tracked_symbols(self) -> Tuple[List[str], Dict[str, Optional[float]]]:
        """Collects owned holdings (+ their stop-losses) and active watchlist symbols."""
        owned_stops: Dict[str, Optional[float]] = {}
        try:
            from marketmind.models.portfolio import Portfolio, PortfolioHolding
            async with AsyncSessionLocal() as db:
                p_res = await db.execute(select(Portfolio).where(Portfolio.user_id == "system_default_trader"))
                portfolio = p_res.scalars().first()
                if portfolio:
                    h_res = await db.execute(
                        select(PortfolioHolding).where(PortfolioHolding.portfolio_id == portfolio.id)
                    )
                    for h in h_res.scalars().all():
                        sym = h.symbol.strip().upper()
                        owned_stops[sym] = float(h.stop_loss_price) if h.stop_loss_price else None
        except Exception:
            pass

        watchlist: List[str] = []
        try:
            from marketmind.api.v1.endpoints.portfolio import _USER_WATCHLIST
            watchlist = [s.strip().upper() for s in _USER_WATCHLIST if s and s.strip()]
        except Exception:
            pass

        all_syms = list(dict.fromkeys(list(owned_stops.keys()) + watchlist))
        return all_syms, owned_stops

    async def _monitor_loop(self) -> None:
        """Periodic watcher: waits 15s on startup, then checks tracked stocks every 5 minutes."""
        await asyncio.sleep(15)
        while self._running:
            try:
                symbols, owned_stops = await self._collect_tracked_symbols()
                now = datetime.now(timezone.utc)

                for sym in symbols[:12]:
                    if not self._running:
                        break
                    if sym in self._in_flight:
                        continue

                    try:
                        quote = await market_data_registry.get_quote(sym)
                        live_px = float(quote.last_price) if quote and quote.last_price > 0 else 0.0
                    except Exception:
                        continue

                    reason: Optional[str] = None

                    # Trigger 1: Owned holding breached stop-loss
                    stop_px = owned_stops.get(sym)
                    if stop_px and live_px > 0 and live_px <= stop_px:
                        reason = f"stop_loss_breach ({live_px:.2f} <= {stop_px:.2f})"

                    # Trigger 2: Material price move since last audit
                    if not reason and sym in self._last_audited:
                        last_dt, last_px = self._last_audited[sym]
                        age_h = (now - last_dt).total_seconds() / 3600.0
                        if last_px > 0 and live_px > 0:
                            move_pct = abs(live_px - last_px) / last_px * 100.0
                            if move_pct >= self.PRICE_MOVE_THRESHOLD_PCT:
                                reason = f"price_move ({move_pct:.2f}%)"
                        if not reason and age_h >= self.STALE_AUDIT_HOURS:
                            reason = f"stale_audit ({age_h:.1f}h)"

                    # Trigger 3: Check DB if never audited in this process
                    if not reason and sym not in self._last_audited:
                        async with AsyncSessionLocal() as db:
                            stmt = (
                                select(SynthesisRecordModel)
                                .where(SynthesisRecordModel.instrument == sym)
                                .order_by(SynthesisRecordModel.as_of.desc())
                                .limit(1)
                            )
                            latest = (await db.execute(stmt)).scalars().first()
                            if not latest:
                                reason = "initial_audit"
                            else:
                                syn_dt = latest.as_of if latest.as_of.tzinfo else latest.as_of.replace(tzinfo=timezone.utc)
                                age_h = (now - syn_dt).total_seconds() / 3600.0
                                if age_h >= self.STALE_AUDIT_HOURS:
                                    reason = f"stale_db_audit ({age_h:.1f}h)"
                                else:
                                    # Seed memory cache so we don't re-query DB every loop
                                    self._last_audited[sym] = (syn_dt, live_px)

                    if reason:
                        self.schedule_symbol_audit(sym, reason=reason, stage_candidate_trade=False)
                        await asyncio.sleep(2)  # Gentle stagger between background audits

            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.debug(f"AutoAuditWatcher loop error: {exc}")

            await asyncio.sleep(self.CHECK_INTERVAL_SECONDS)

    def get_status(self) -> Dict[str, Any]:
        return {
            "enabled": True,
            "running": self._running,
            "check_interval_seconds": self.CHECK_INTERVAL_SECONDS,
            "stale_audit_hours": self.STALE_AUDIT_HOURS,
            "price_move_threshold_pct": self.PRICE_MOVE_THRESHOLD_PCT,
            "in_flight": sorted(self._in_flight),
            "audited_symbols_count": len(self._last_audited),
            "last_audited": {
                sym: {"at": dt.isoformat(), "price": round(px, 2)}
                for sym, (dt, px) in self._last_audited.items()
            },
            "recent_events": self._recent_events[:10],
        }


auto_audit_watcher = AutoAuditWatcher()
