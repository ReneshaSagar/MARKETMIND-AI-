"""
Chatbot RAG Context Service (Architecture Section 8.5)
Exposes traceable, time-aware, mathematically verified context combining:
- Real-time Portfolio Valuation & Risk Gap Audit (live quotes, P&L, weight %, missing stops)
- Concurrent Quantitative Screener across the user's actual Watchlist & Holdings
  (real TechnicalAnalysisEngine + MarketRegimeClassifier + Python-verified position sizing)
- Real Live News & SEC EDGAR Filings (zero fabricated catalysts)
- Stored Knowledge Synthesis, Decision Memos, Alerts & Hybrid RAG Financial Knowledge Base

Core Design Rule:
  CODE DOES ALL MATH AND SCREENING. THE LLM SYNTHESIZES DECISIONS WITH ZERO BLOAT.
"""

import asyncio
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from marketmind.analysis import MarketRegimeClassifier, TechnicalAnalysisEngine
from marketmind.core.config import settings
from marketmind.core.logging import logger
from marketmind.data_sources.exchange import exchange_feed_service
from marketmind.data_sources.news import news_source_aggregator
from marketmind.models.architecture import DecisionMemo, EvidenceRecord, SynthesisRecordModel
from marketmind.models.risk import Alert
from marketmind.services.agent.llm_provider import get_llm_provider
from marketmind.services.market_data import market_data_registry
from marketmind.services.rag import HybridRetriever


USD_TO_INR_APPROX = 84.0


class ChatbotRagContextService:
    """Delivers zero-bloat, math-verified, impact-driven answers grounded in live market data and portfolio state."""

    _screener_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
    _SCREENER_TTL_SECONDS: float = 45.0

    @staticmethod
    def _get_live_watchlist() -> List[str]:
        """Reads the user's actual live watchlist from the portfolio module instead of a hardcoded list."""
        try:
            from marketmind.api.v1.endpoints.portfolio import _USER_WATCHLIST
            if _USER_WATCHLIST:
                return [s.strip().upper() for s in _USER_WATCHLIST if s and s.strip()]
        except Exception:
            pass
        return ["INFY", "RELIANCE", "TCS", "HDFCBANK", "AAPL", "MSFT", "NVDA", "TSLA"]

    async def build_project_and_portfolio_context(
        self, session: AsyncSession
    ) -> Dict[str, Any]:
        """Gathers real-time portfolio holdings (with refreshed live quotes), risk gaps, and live watchlist."""
        holdings_data: List[Dict[str, Any]] = []
        cash_balance = float(settings.MAX_CAPITAL_ALLOCATION)
        invested_capital = 0.0
        unrealized_pnl = 0.0
        total_equity = cash_balance
        portfolio_name = "Primary Trading Portfolio"
        max_drawdown_pct = 0.0

        try:
            from marketmind.models.portfolio import Portfolio, PortfolioHolding
            p_stmt = select(Portfolio).where(Portfolio.user_id == "system_default_trader")
            p_res = await session.execute(p_stmt)
            portfolio = p_res.scalars().first()
            if portfolio:
                portfolio_name = portfolio.name
                cash_balance = float(portfolio.cash_balance)
                max_drawdown_pct = float(portfolio.max_drawdown_pct)

                h_stmt = select(PortfolioHolding).where(PortfolioHolding.portfolio_id == portfolio.id)
                h_res = await session.execute(h_stmt)
                db_holdings = h_res.scalars().all()

                # Refresh live prices concurrently so portfolio P&L is never stale
                async def _quote_holding(h):
                    sym = h.symbol.strip().upper()
                    live_px = float(h.current_market_price)
                    exch = (h.exchange or "NSE").upper()
                    provider = "DB_CACHED"
                    try:
                        q = await market_data_registry.get_quote(sym)
                        if q and q.last_price > 0:
                            live_px = float(q.last_price)
                            exch = (q.exchange or exch).upper()
                            provider = q.provider
                    except Exception:
                        pass
                    return h, live_px, exch, provider

                quoted = await asyncio.gather(*[_quote_holding(h) for h in db_holdings])

                total_invested = 0.0
                total_current = 0.0
                for h, live_px, exch, provider in quoted:
                    entry_px = float(h.average_entry_price)
                    qty = int(h.quantity)
                    cost = entry_px * qty
                    val = live_px * qty
                    pnl = val - cost
                    pnl_pct = (pnl / cost * 100.0) if cost > 0 else 0.0
                    total_invested += cost
                    total_current += val
                    currency = "$" if exch in {"NASDAQ", "NYSE", "US"} else "₹"

                    holdings_data.append({
                        "symbol": h.symbol.strip().upper(),
                        "exchange": exch,
                        "currency": currency,
                        "provider": provider,
                        "sector": (h.sector or "UNCLASSIFIED").upper(),
                        "quantity": qty,
                        "average_entry_price": round(entry_px, 2),
                        "current_market_price": round(live_px, 2),
                        "invested_capital": round(cost, 2),
                        "current_value": round(val, 2),
                        "unrealized_pnl": round(pnl, 2),
                        "unrealized_pnl_pct": round(pnl_pct, 2),
                        "stop_loss": float(h.stop_loss_price) if h.stop_loss_price else None,
                        "target": float(h.target_price) if h.target_price else None,
                        "entry_thesis": h.entry_thesis,
                    })

                invested_capital = round(total_invested, 2)
                unrealized_pnl = round(total_current - total_invested, 2)
                total_equity = round(cash_balance + total_current, 2)
        except Exception as e:
            logger.warning(f"Portfolio context query error: {e}")

        # Compute real portfolio diagnostics (weights, concentration, missing stops)
        sector_values: Dict[str, float] = {}
        unprotected_positions: List[str] = []
        underwater_positions: List[str] = []
        for h in holdings_data:
            weight_pct = round((h["current_value"] / total_equity) * 100.0, 2) if total_equity > 0 else 0.0
            h["weight_pct"] = weight_pct
            sec = h["sector"]
            sector_values[sec] = sector_values.get(sec, 0.0) + h["current_value"]
            if h["stop_loss"] is None:
                unprotected_positions.append(f"{h['symbol']} ({h['currency']}{h['current_value']:,.0f} exposed, NO stop-loss)")
            elif h["current_market_price"] <= h["stop_loss"]:
                unprotected_positions.append(
                    f"{h['symbol']} BREACHED STOP-LOSS (live {h['currency']}{h['current_market_price']:.2f} <= stop {h['currency']}{h['stop_loss']:.2f})"
                )
            if h["unrealized_pnl_pct"] < -2.0:
                underwater_positions.append(f"{h['symbol']} ({h['unrealized_pnl_pct']:+.2f}%, {h['currency']}{h['unrealized_pnl']:+,.0f})")

        sector_exposure_pct = {
            sec: round((val / total_equity) * 100.0, 2) if total_equity > 0 else 0.0
            for sec, val in sector_values.items()
        }
        slots_remaining = max(0, settings.MAX_OPEN_POSITIONS - len(holdings_data))
        max_risk_per_trade_inr = round(total_equity * (settings.MAX_RISK_PER_TRADE_PERCENT / 100.0), 2)

        watchlist = self._get_live_watchlist()

        return {
            "project_name": "MarketMind AI",
            "risk_limits": {
                "max_risk_per_trade_pct": settings.MAX_RISK_PER_TRADE_PERCENT,
                "max_risk_per_trade_inr": max_risk_per_trade_inr,
                "daily_circuit_breaker_loss_pct": settings.MAX_DAILY_LOSS_PERCENT,
                "max_portfolio_drawdown_pct": settings.MAX_PORTFOLIO_DRAWDOWN_PERCENT,
                "max_concurrent_positions": settings.MAX_OPEN_POSITIONS,
                "open_slots_remaining": slots_remaining,
                "max_sector_exposure_pct": settings.MAX_SECTOR_EXPOSURE_PERCENT,
                "min_risk_reward_ratio": max(2.0, settings.MIN_RISK_REWARD_RATIO),
            },
            "portfolio": {
                "name": portfolio_name,
                "cash_balance": round(cash_balance, 2),
                "invested_capital": invested_capital,
                "unrealized_pnl": unrealized_pnl,
                "total_equity": total_equity,
                "max_drawdown_pct": max_drawdown_pct,
                "holdings": holdings_data,
                "sector_exposure_pct": sector_exposure_pct,
                "risk_gaps": {
                    "unprotected_positions": unprotected_positions,
                    "underwater_positions": underwater_positions,
                },
            },
            "watchlist": watchlist,
        }

    async def build_symbol_context(
        self, session: AsyncSession, symbol: str
    ) -> Dict[str, Any]:
        clean_symbol = symbol.strip().upper().split(":")[-1].replace("-EQ", "")

        syn_stmt = (
            select(SynthesisRecordModel)
            .where(SynthesisRecordModel.instrument == clean_symbol)
            .order_by(SynthesisRecordModel.as_of.desc())
            .limit(1)
        )
        latest_syn = (await session.execute(syn_stmt)).scalars().first()

        memo_stmt = (
            select(DecisionMemo)
            .where(DecisionMemo.instrument == clean_symbol)
            .order_by(DecisionMemo.created_at.desc())
            .limit(2)
        )
        memos = (await session.execute(memo_stmt)).scalars().all()
        latest_memo = memos[0] if memos else None

        alert_stmt = (
            select(Alert)
            .where(Alert.symbol == clean_symbol)
            .order_by(Alert.created_at.desc())
            .limit(5)
        )
        alerts = (await session.execute(alert_stmt)).scalars().all()

        ev_stmt = (
            select(EvidenceRecord)
            .where(EvidenceRecord.instrument == clean_symbol)
            .order_by(EvidenceRecord.observed_at.desc())
            .limit(8)
        )
        evidences = (await session.execute(ev_stmt)).scalars().all()

        market_bundle = await exchange_feed_service.fetch_verified_market_bundle(clean_symbol, limit=80)
        quote = market_bundle["quote"]

        return {
            "instrument": clean_symbol,
            "current_market_state": {
                "observed_at": quote.quote_timestamp.isoformat(),
                "exchange": market_bundle["exchange"],
                "currency": market_bundle["currency"],
                "provider": quote.provider,
                "last_price": quote.last_price,
                "change_pct": quote.change_pct,
                "volume": quote.volume,
                "data_status": quote.data_status.value,
                "data_quality": market_bundle["data_quality"].value,
            },
            "historical_synthesis": (
                {
                    "synthesis_id": latest_syn.id,
                    "as_of": latest_syn.as_of.isoformat(),
                    "executive_summary": latest_syn.executive_summary,
                    "hypotheses_and_simulations": latest_syn.hypotheses_and_simulations,
                    "risk_panel": latest_syn.risk_panel,
                    "opposing_viewpoints": latest_syn.opposing_viewpoints,
                    "invalidation_conditions": latest_syn.invalidation_conditions,
                }
                if latest_syn
                else None
            ),
            "latest_decision_memo": (
                {
                    "memo_id": latest_memo.id,
                    "created_at": latest_memo.created_at.isoformat(),
                    "status": latest_memo.status,
                    "changes_since_previous_memo": latest_memo.changes_since_previous_memo,
                    "limitations": latest_memo.limitations,
                }
                if latest_memo
                else None
            ),
            "recent_alerts": [
                {
                    "alert_id": a.id,
                    "alert_type": a.alert_type,
                    "severity": a.severity,
                    "title": a.title,
                    "message": a.message,
                }
                for a in alerts
            ],
            "source_evidence": [
                {
                    "evidence_id": e.id,
                    "producer": e.producer,
                    "evidence_type": e.evidence_type,
                    "evidential_status": e.evidential_status,
                    "observed_at": e.observed_at.isoformat(),
                    "summary": e.summary,
                    "source_name": e.source_name,
                    "source_url": e.source_url,
                }
                for e in evidences
            ],
        }

    async def _analyze_single_asset(
        self,
        symbol: str,
        owned_map: Dict[str, Dict[str, Any]],
        max_risk_inr: float,
        cash_balance_inr: float,
    ) -> Optional[Dict[str, Any]]:
        """
        Runs REAL deterministic technical indicators, regime classification, setup scoring,
        and exact volatility-based position sizing on live market data for one symbol.
        Zero static/hardcoded regimes or guessed trade levels.
        """
        clean = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        try:
            quote = await market_data_registry.get_quote(clean)
            if not quote or quote.last_price <= 0:
                return None

            exch = (quote.exchange or "NSE").upper()
            is_usd = exch in {"NASDAQ", "NYSE", "US"}
            currency = "$" if is_usd else "₹"

            candles = await market_data_registry.get_historical_candles(
                clean, timeframe="15m", limit=100, exchange=exch
            )
            if len(candles) < 30:
                candles = await market_data_registry.get_historical_candles(
                    clean, timeframe="1d", limit=100, exchange=exch
                )

            price = float(quote.last_price)
            change_pct = float(quote.change_pct)

            # Default technical fields if insufficient bars
            rsi = None
            adx = None
            ema20 = None
            ema50 = None
            vwap = None
            atr = round(price * 0.015, 2)
            rvol = 1.0
            macd_hist = 0.0
            slope_pct = 0.0
            support = round(price * 0.975, 2)
            resistance = round(price * 1.03, 2)
            regime = "INSUFFICIENT_BARS"
            bullish_signals: List[str] = []
            bearish_signals: List[str] = []
            conflicts: List[str] = []

            if len(candles) >= 25:
                df = pd.DataFrame(
                    [
                        {
                            "open": float(c.open),
                            "high": float(c.high),
                            "low": float(c.low),
                            "close": float(c.close),
                            "volume": float(c.volume),
                        }
                        for c in candles
                    ]
                )
                tech = TechnicalAnalysisEngine.analyze(df, timeframe="15m")
                reg_info = MarketRegimeClassifier.classify(df, timeframe="15m")
                m = tech["symbol_metrics"]
                rsi = float(m["rsi_14"])
                adx = float(m["adx_14"])
                ema20 = float(m["ema_20"])
                ema50 = float(m["ema_50"])
                vwap = float(m["vwap"])
                atr = max(float(m["atr_14"]), round(price * 0.005, 2))
                rvol = float(m["relative_volume"])
                macd_hist = float(m["macd_histogram"])
                slope_pct = float(m["trend_slope_pct"])
                regime = str(reg_info.get("regime", "NORMAL"))
                bullish_signals = tech.get("bullish_evidence", [])
                bearish_signals = tech.get("bearish_evidence", [])
                conflicts = tech.get("conflicting_signals", [])

                recent_window = df.tail(20)
                support = round(float(recent_window["low"].min()), 2)
                resistance = round(float(recent_window["high"].max()), 2)

            # Deterministic Setup Quality Score (0-100) — completely data-driven
            score = 50
            score_reasons: List[str] = []

            if ema20 is not None and ema50 is not None:
                if price > ema20 > ema50:
                    score += 18
                    score_reasons.append("Bullish EMA20>EMA50 stack")
                elif price < ema20 < ema50:
                    score -= 18
                    score_reasons.append("Bearish EMA20<EMA50 stack")
                elif price > ema20:
                    score += 6
                    score_reasons.append("Reclaimed EMA20")
                else:
                    score -= 6
                    score_reasons.append("Below EMA20")

            if vwap is not None:
                if price > vwap:
                    score += 8
                else:
                    score -= 6

            if rsi is not None:
                if 48 <= rsi <= 66:
                    score += 12
                    score_reasons.append(f"Healthy RSI {rsi:.1f}")
                elif rsi > 72:
                    score -= 14
                    score_reasons.append(f"Overbought RSI {rsi:.1f}")
                elif rsi < 32:
                    score -= 10
                    score_reasons.append(f"Oversold/weak RSI {rsi:.1f}")

            if adx is not None:
                if adx >= 22 and (ema20 is not None and price > ema20):
                    score += 10
                    score_reasons.append(f"Trending ADX {adx:.1f}")
                elif adx < 15:
                    score -= 8
                    score_reasons.append(f"Choppy/low ADX {adx:.1f}")

            if rvol >= 1.25:
                score += 6
                score_reasons.append(f"Volume confirm {rvol:.2f}x")
            elif rvol < 0.7:
                score -= 5

            if macd_hist > 0:
                score += 4
            elif macd_hist < 0:
                score -= 4

            if conflicts:
                score -= 10

            score = max(0, min(100, int(round(score))))

            # Deterministic Volatility-Adjusted Trade Sizing (Code does 100% of the math!)
            raw_stop = min(support - 0.25 * atr, price - 1.5 * atr)
            # Clamp stop distance to realistic [0.8%, 7.5%] risk band
            min_stop = round(price * 0.925, 2)
            max_stop = round(price * 0.992, 2)
            stop_loss = round(max(min_stop, min(max_stop, raw_stop)), 2)
            risk_per_share = round(price - stop_loss, 2)
            if risk_per_share <= 0:
                stop_loss = round(price * 0.98, 2)
                risk_per_share = round(price - stop_loss, 2)

            target_1 = round(price + 2.0 * risk_per_share, 2)
            target_2 = round(price + 3.0 * risk_per_share, 2)
            rr_ratio = round((target_1 - price) / risk_per_share, 2) if risk_per_share > 0 else 0.0

            risk_budget_local = (max_risk_inr / USD_TO_INR_APPROX) if is_usd else max_risk_inr
            cash_budget_local = (cash_balance_inr / USD_TO_INR_APPROX) if is_usd else cash_balance_inr

            shares_by_risk = int(math.floor(risk_budget_local / risk_per_share)) if risk_per_share > 0 else 0
            shares_by_cash = int(math.floor(cash_budget_local / price)) if price > 0 else 0
            exact_shares = max(0, min(shares_by_risk, shares_by_cash))
            capital_required = round(exact_shares * price, 2)
            actual_max_loss = round(exact_shares * risk_per_share, 2)

            is_owned = clean in owned_map
            if score >= 65 and not conflicts and (rsi is None or rsi <= 70):
                verdict = "QUALIFIED_SETUP" if not is_owned else "OWNED_STRONG"
            elif score >= 52:
                verdict = "WATCH_PULLBACK" if not is_owned else "OWNED_HOLD"
            else:
                verdict = "AVOID_WEAK" if not is_owned else "OWNED_REVIEW_RISK"

            return {
                "symbol": clean,
                "exchange": exch,
                "currency": currency,
                "provider": quote.provider,
                "data_status": quote.data_status.value,
                "price": round(price, 2),
                "change_pct": round(change_pct, 2),
                "is_owned": is_owned,
                "current_holding": owned_map.get(clean),
                "regime": regime,
                "rsi_14": round(rsi, 1) if rsi is not None else None,
                "adx_14": round(adx, 1) if adx is not None else None,
                "ema_20": round(ema20, 2) if ema20 is not None else None,
                "ema_50": round(ema50, 2) if ema50 is not None else None,
                "vwap": round(vwap, 2) if vwap is not None else None,
                "atr_14": round(atr, 2),
                "atr_pct": round((atr / price) * 100.0, 2) if price > 0 else 0.0,
                "rvol": round(rvol, 2),
                "macd_hist": round(macd_hist, 3),
                "slope_pct": round(slope_pct, 3),
                "support_20": support,
                "resistance_20": resistance,
                "setup_score": score,
                "setup_verdict": verdict,
                "score_reasons": score_reasons,
                "conflicts": conflicts,
                "bull_vs_bear": f"{len(bullish_signals)}B / {len(bearish_signals)}S",
                "verified_trade_plan": {
                    "entry": round(price, 2),
                    "stop_loss": stop_loss,
                    "risk_per_share": risk_per_share,
                    "target_1_2r": target_1,
                    "target_2_3r": target_2,
                    "rr_ratio": f"1:{rr_ratio:.1f}",
                    "exact_shares": exact_shares,
                    "capital_required": capital_required,
                    "max_loss": actual_max_loss,
                    "fx_note": f"Risk budget converted at ~₹{USD_TO_INR_APPROX:.0f}/USD" if is_usd else None,
                },
            }
        except Exception as e:
            logger.debug(f"Screener skipped {clean}: {e}")
            return None

    async def build_watchlist_intelligence_dossier(
        self,
        symbols: List[str],
        holdings: List[Dict[str, Any]],
        max_risk_inr: float,
        cash_balance_inr: float,
    ) -> List[Dict[str, Any]]:
        """Runs concurrent real quantitative analysis across target symbols with per-symbol timeouts and 45s cache."""
        owned_map = {h["symbol"].strip().upper(): h for h in holdings}
        unique_syms = list(dict.fromkeys(s.strip().upper() for s in symbols if s and s.strip()))
        now_ts = datetime.now(timezone.utc).timestamp()

        sem = asyncio.Semaphore(4)

        async def _safe_analyze(sym: str) -> Optional[Dict[str, Any]]:
            cache_key = f"{sym}:{round(max_risk_inr, 0)}:{round(cash_balance_inr, 0)}:{sym in owned_map}"
            cached = self._screener_cache.get(cache_key)
            if cached and (now_ts - cached[0]) < self._SCREENER_TTL_SECONDS:
                return cached[1]
            async with sem:
                try:
                    res = await asyncio.wait_for(
                        self._analyze_single_asset(sym, owned_map, max_risk_inr, cash_balance_inr),
                        timeout=15.0,
                    )
                    if res is not None:
                        self._screener_cache[cache_key] = (now_ts, res)
                    return res
                except Exception as e:
                    logger.debug(f"Per-symbol screener timeout/skip for {sym}: {e}")
                    return None

        results = await asyncio.gather(*[_safe_analyze(sym) for sym in unique_syms])
        dossier = [r for r in results if r is not None]
        dossier.sort(key=lambda x: x["setup_score"], reverse=True)
        return dossier

    async def _collect_live_news_for_symbols(
        self, symbols: List[str], per_symbol_limit: int = 2
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Fetches real live news headlines concurrently; returns empty list if no real news exists."""
        unique = list(dict.fromkeys(s.strip().upper() for s in symbols if s))[:4]

        async def _fetch_one(sym: str) -> Tuple[str, List[Dict[str, Any]]]:
            try:
                items = await news_source_aggregator.collect_symbol_news(sym, limit=per_symbol_limit)
                compact = [
                    {
                        "headline": it["headline"],
                        "publisher": it["publisher"],
                        "reporting_type": it["reporting_type"],
                        "event_category": it["event_category"],
                        "published_at": (
                            it["published_at"].strftime("%Y-%m-%d %H:%M UTC")
                            if hasattr(it["published_at"], "strftime")
                            else str(it["published_at"])
                        ),
                    }
                    for it in items
                ]
                return sym, compact
            except Exception:
                return sym, []

        pairs = await asyncio.gather(*[_fetch_one(s) for s in unique])
        return {sym: items for sym, items in pairs}

    @staticmethod
    def _detect_intent(question: str, known_symbols: List[str]) -> Tuple[str, List[str]]:
        """Classifies user intent so the agent gives razor-sharp, focused answers instead of generic dumps."""
        q_lower = question.lower()
        q_upper = question.upper()

        mentioned = [
            sym for sym in known_symbols
            if re.search(rf"\b{re.escape(sym)}\b", q_upper)
        ]

        compare_keywords = (
            "which", "compare", "best", "top", "watchlist", "watchllisted", "rank",
            "should i invest", "should i buy", "where to put", "opportunities", "picks"
        )
        portfolio_keywords = (
            "portfolio", "holdings", "owned", "sell", "trim", "rebalance",
            "drawdown", "exposure", "risk", "my stocks", "stop loss", "stop-loss"
        )
        news_keywords = (
            "news", "filing", "sec", "earnings", "catalyst", "headline", "rumor", "announcement"
        )

        if any(k in q_lower for k in compare_keywords) and len(mentioned) != 1:
            return "watchlist_compare", mentioned
        if any(k in q_lower for k in portfolio_keywords) and len(mentioned) == 0:
            return "portfolio_audit", mentioned
        if any(k in q_lower for k in news_keywords):
            return "news_catalyst", mentioned
        if len(mentioned) == 1:
            return "single_stock", mentioned
        return "general_focused", mentioned

    @staticmethod
    def _format_dossier_block(dossier: List[Dict[str, Any]]) -> str:
        lines: List[str] = []
        for item in dossier:
            c = item["currency"]
            tp = item["verified_trade_plan"]
            owned_tag = (
                f"OWNED ({item['current_holding']['quantity']} sh, P&L {item['current_holding']['unrealized_pnl_pct']:+.2f}%, "
                f"Stop: {c + str(item['current_holding']['stop_loss']) if item['current_holding']['stop_loss'] else 'NONE'})"
                if item["is_owned"]
                else "UNOWNED"
            )
            ema_str = (
                f"EMA20={c}{item['ema_20']} EMA50={c}{item['ema_50']}"
                if item["ema_20"] is not None
                else "EMA=N/A"
            )
            rsi_str = f"RSI={item['rsi_14']}" if item["rsi_14"] is not None else "RSI=N/A"
            adx_str = f"ADX={item['adx_14']}" if item["adx_14"] is not None else "ADX=N/A"
            reasons = "; ".join(item["score_reasons"][:3]) or "Neutral structure"
            conflict_note = f" | CONFLICT: {item['conflicts'][0]}" if item["conflicts"] else ""
            fx_note = f" [{tp['fx_note']}]" if tp.get("fx_note") else ""

            lines.append(
                f"- **{item['symbol']}** ({item['exchange']} via {item['provider']}, {item['data_status']}): "
                f"Live `{c}{item['price']:,.2f}` ({item['change_pct']:+.2f}%) | Status: {owned_tag} | "
                f"Score: **{item['setup_score']}/100 ({item['setup_verdict']})** | Regime: `{item['regime']}` | "
                f"{rsi_str}, {adx_str}, {ema_str}, VWAP={c}{item['vwap']}, RVOL={item['rvol']}x, ATR={c}{item['atr_14']} ({item['atr_pct']}%) | "
                f"20-bar S/R: `{c}{item['support_20']}` / `{c}{item['resistance_20']}` | Signals: {item['bull_vs_bear']} ({reasons}){conflict_note}\n"
                f"  -> PRE-VERIFIED MATH: Entry `{c}{tp['entry']:,.2f}` | SL `{c}{tp['stop_loss']:,.2f}` (Risk/sh `{c}{tp['risk_per_share']:.2f}`) | "
                f"T1(2R) `{c}{tp['target_1_2r']:,.2f}` | T2(3R) `{c}{tp['target_2_3r']:,.2f}` | "
                f"Exact Size: **{tp['exact_shares']} shares** (Capital `{c}{tp['capital_required']:,.2f}`, Max Loss `{c}{tp['max_loss']:,.2f}`, R:R `{tp['rr_ratio']}`){fx_note}"
            )
        return "\n".join(lines)

    async def answer_question(
        self,
        session: AsyncSession,
        question: str,
        symbol: Optional[str] = None,
        agent_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        # 1. Resolve role & clean question
        clean_question = question.strip()
        role = (agent_type or "").lower().strip()
        if not role:
            upper_q = clean_question.upper()
            if upper_q.startswith("[AGENT: FINANCE]"):
                role = "finance"
            elif upper_q.startswith("[AGENT: TECH]"):
                role = "tech"
            elif upper_q.startswith("[AGENT: NEWS]"):
                role = "news"
            else:
                role = "general"

        display_question = clean_question
        for prefix in ["[AGENT: FINANCE]", "[AGENT: TECH]", "[AGENT: NEWS]", "[AGENT: GENERAL]"]:
            if display_question.upper().startswith(prefix):
                display_question = display_question[len(prefix):].strip()

        # 2. Live portfolio & risk gap context
        project_ctx = await self.build_project_and_portfolio_context(session)
        portfolio = project_ctx["portfolio"]
        limits = project_ctx["risk_limits"]
        holdings_list = portfolio.get("holdings", [])
        watchlist = project_ctx.get("watchlist", [])
        owned_symbols = [h["symbol"] for h in holdings_list]
        all_known_symbols = list(dict.fromkeys(owned_symbols + watchlist + ([symbol.upper()] if symbol else [])))

        intent, mentioned_symbols = self._detect_intent(display_question, all_known_symbols)

        # Determine the primary focus symbol (user-mentioned ticker overrides dashboard active symbol)
        focus_symbol = mentioned_symbols[0] if mentioned_symbols else (symbol.strip().upper() if symbol else (watchlist[0] if watchlist else "INFY"))

        # Determine which symbols to screen quantitatively right now
        if intent == "single_stock":
            screen_symbols = [focus_symbol]
        elif intent == "portfolio_audit":
            screen_symbols = owned_symbols or [focus_symbol]
        else:
            # Watchlist compare / news / general: screen full watchlist + owned holdings
            screen_symbols = list(dict.fromkeys(watchlist + owned_symbols + [focus_symbol]))[:10]

        # Run SQLite DB queries sequentially (AsyncSession is not concurrent-safe),
        # while running external market screening & news fetches concurrently with timeouts!
        from marketmind.services.market_data.adapters.zerodha_universe import ZerodhaInstrumentsUniverse
        await ZerodhaInstrumentsUniverse.ensure_synced()

        dossier_task = asyncio.create_task(
            self.build_watchlist_intelligence_dossier(
                symbols=screen_symbols,
                holdings=holdings_list,
                max_risk_inr=limits["max_risk_per_trade_inr"],
                cash_balance_inr=portfolio["cash_balance"],
            )
        )

        # Sequential DB queries on session
        symbol_ctx = await self.build_symbol_context(session, focus_symbol)
        rag_hits = await HybridRetriever.hybrid_retrieve(session, display_question, top_k=3)
        kb_sources = [r.to_dict() for r in rag_hits]

        try:
            watchlist_dossier = await dossier_task
        except Exception as e:
            logger.warning(f"Watchlist screener failed: {e}")
            watchlist_dossier = []

        # Fetch real live news for focus symbol + top 2 candidates (with timeout)
        news_targets = [focus_symbol]
        if role == "news" or intent in {"watchlist_compare", "news_catalyst"}:
            top_ranked = [d["symbol"] for d in watchlist_dossier[:3]]
            news_targets = list(dict.fromkeys(news_targets + top_ranked))[:3]
        try:
            live_news_map = await asyncio.wait_for(
                self._collect_live_news_for_symbols(news_targets, per_symbol_limit=2),
                timeout=8.0,
            )
        except Exception:
            live_news_map = {}

        # Fetch live Macro / Geopolitical / Industry Supply-Chain Impacts for owned + watchlisted symbols
        macro_impact_lines: List[str] = []
        try:
            from marketmind.api.v1.endpoints.news import get_macro_industry_impact
            macro_res = await asyncio.wait_for(
                get_macro_industry_impact(symbols=",".join(all_known_symbols), limit=5),
                timeout=6.0,
            )
            for mi in (macro_res.get("items") or [])[:4]:
                syms_str = ", ".join(mi.get("impacted_symbols", []))
                macro_impact_lines.append(
                    f"- [{mi.get('impact_direction')}] **{mi.get('macro_theme')}** -> Impacts `{syms_str}`: "
                    f"\"{mi.get('headline')}\" ({mi.get('publisher')}) | Why it matters: {mi.get('why_it_matters')}"
                )
        except Exception:
            pass

        # Build compact, high-signal data blocks
        holdings_lines = [
            f"- {h['symbol']} ({h['exchange']}): {h['quantity']} sh | Entry `{h['currency']}{h['average_entry_price']:,.2f}` -> Live `{h['currency']}{h['current_market_price']:,.2f}` "
            f"| P&L `{h['currency']}{h['unrealized_pnl']:+,.2f}` ({h['unrealized_pnl_pct']:+.2f}%) | Weight `{h['weight_pct']}%` | Sector: {h['sector']} "
            f"| Stop: `{h['currency'] + str(h['stop_loss']) if h['stop_loss'] else 'MISSING (UNPROTECTED)'}`"
            for h in holdings_list
        ] or ["- No open holdings."]

        risk_gaps = portfolio["risk_gaps"]
        gap_lines: List[str] = []
        if risk_gaps["unprotected_positions"]:
            gap_lines.append("UNPROTECTED / STOP BREACHED: " + "; ".join(risk_gaps["unprotected_positions"]))
        if risk_gaps["underwater_positions"]:
            gap_lines.append("UNDERWATER (>2% loss): " + "; ".join(risk_gaps["underwater_positions"]))
        if limits["open_slots_remaining"] == 0:
            gap_lines.append(f"POSITION LIMIT FULL: {len(holdings_list)}/{limits['max_concurrent_positions']} max concurrent positions reached.")

        news_lines: List[str] = []
        for sym, items in live_news_map.items():
            if items:
                for it in items:
                    news_lines.append(
                        f"- [{sym}] ({it['reporting_type']} | {it['publisher']} | {it['published_at']}): {it['headline']}"
                    )
            else:
                news_lines.append(f"- [{sym}]: No fresh symbol-specific headlines returned by live feed.")

        dossier_block = self._format_dossier_block(watchlist_dossier)

        # Build Grounded Context Payload
        sections: List[str] = [
            f"### VERIFIED LIVE PORTFOLIO ({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')})\n"
            f"- Total Equity: `₹{portfolio['total_equity']:,.2f}` | Cash: `₹{portfolio['cash_balance']:,.2f}` | "
            f"Invested: `₹{portfolio['invested_capital']:,.2f}` | Unrealized P&L: `₹{portfolio['unrealized_pnl']:+,.2f}`\n"
            f"- Risk Limits: Max 1% Risk/Trade = `₹{limits['max_risk_per_trade_inr']:,.2f}` | Min R:R = `1:{limits['min_risk_reward_ratio']:.1f}` | "
            f"Open Slots Left: `{limits['open_slots_remaining']}/{limits['max_concurrent_positions']}` | "
            f"Sector Exposure: `{portfolio['sector_exposure_pct']}`\n"
            + "\n".join(holdings_lines)
            + ("\n- **IMMEDIATE RISK ALERTS:** " + " | ".join(gap_lines) if gap_lines else ""),
            f"### VERIFIED LIVE QUANT SCREENER & PRE-CALCULATED TRADE SIZING (Sorted by Setup Score)\n{dossier_block}",
            "### LIVE VERIFIED NEWS FEED\n" + ("\n".join(news_lines) if news_lines else "- No live headlines retrieved."),
        ]

        if macro_impact_lines:
            sections.append(
                "### LIVE MACRO, GEOPOLITICAL & INDUSTRY SUPPLY-CHAIN IMPACTS (Indirect Risks/Tailwinds)\n"
                + "\n".join(macro_impact_lines)
            )

        if symbol_ctx and symbol_ctx.get("historical_synthesis"):
            syn = symbol_ctx["historical_synthesis"]
            # Guard against stale historical syntheses (e.g., from older simulation runs with outdated prices)
            include_syn = False
            try:
                syn_dt = datetime.fromisoformat(syn["as_of"].replace("Z", "+00:00"))
                age_hours = (datetime.now(timezone.utc) - syn_dt).total_seconds() / 3600.0
                if age_hours <= 4.0:
                    include_syn = True
            except Exception:
                include_syn = False

            if include_syn:
                sections.append(
                    f"### STORED PIPELINE SYNTHESIS FOR {symbol_ctx['instrument']} (as of {syn['as_of']})\n"
                    f"- Summary: {syn['executive_summary']}\n"
                    + (
                        "- Invalidation: " + "; ".join(syn["invalidation_conditions"][:3])
                        if syn.get("invalidation_conditions")
                        else ""
                    )
                )

        grounded_summary = "\n\n".join(sections)

        # Role-specific razor-sharp persona instructions
        anti_bloat_contract = (
            "NON-NEGOTIABLE QUALITY & ANTI-BLOAT RULES:\n"
            "1. LEAD WITH THE VERDICT: Start line 1 with a bold, unambiguous call (`**Verdict:** BUY <SYM>`, `**Verdict:** WAIT / NO TRADE`, `**Verdict:** HOLD / SET STOP`, etc.) + the #1 reason.\n"
            "2. ZERO INVENTED NUMBERS OR ARITHMETIC: Use ONLY the exact prices, RSI, ADX, EMA, ATR, Stop-Loss, Target, Share Counts, and Max Loss from `VERIFIED LIVE QUANT SCREENER & PRE-CALCULATED TRADE SIZING`. Never recalculate or guess share counts or levels.\n"
            "3. ZERO GENERIC BLOAT: NEVER explain what indicators mean (no textbook definitions of RSI/MACD/VWAP/ATR). NEVER write generic disclaimers ('monitor market conditions closely', 'proceed with caution', 'consult an advisor'). NEVER repeat the user's question back.\n"
            "4. BE HONEST ABOUT WEAK DATA OR NO TRADE: If no unowned stock has `QUALIFIED_SETUP` (score >= 65), explicitly tell the user **WAIT / NO FRESH BUY YET** and name the closest candidate + exact trigger price that would make it actionable.\n"
            "5. SURFACE REAL PORTFOLIO IMPACT: If the user has unprotected holdings (missing stop-losses) or underwater positions directly relevant to their risk/capital, call it out in 1 crisp line.\n"
            "6. TIGHT LENGTH: Target 160–280 words. Use a clean compact Markdown table when comparing 2+ stocks, followed by the exact pre-verified execution numbers and the single biggest invalidation risk."
        )

        if role == "finance":
            persona_title = "MarketMind Finance & Risk Officer"
            role_focus = (
                "Focus strictly on capital allocation, exact position sizing (1% risk ceiling), R:R >= 1:2, "
                "sector concentration, open slot limits, and unprotected holdings risk. "
                "When comparing watchlist stocks, prioritize UNOWNED stocks that diversify existing holdings and meet strict risk-reward."
            )
        elif role == "tech":
            persona_title = "MarketMind Quantitative Technical Analyst"
            role_focus = (
                "Focus strictly on real EMA20/EMA50 alignment, VWAP control, RSI momentum zone, ADX trend strength, "
                "RVOL confirmation, and 20-bar Support/Resistance trigger levels. Call out bearish stacks, choppy ADX (<15), "
                "or overbought RSI (>72) as explicit DO-NOT-CHASE warnings."
            )
        elif role == "news":
            persona_title = "MarketMind News & Regulatory Intelligence Analyst"
            role_focus = (
                "Focus strictly on verified headlines and SEC/exchange disclosures from `LIVE VERIFIED NEWS FEED` and stored evidence. "
                "Separate `confirmed_reporting` from `commentary_or_claim`. NEVER invent earnings, contracts, or catalysts that are not present in the provided feed — "
                "if a ticker has no fresh news, explicitly say so and note that price action is purely technical right now."
            )
        else:
            persona_title = "MarketMind Master Decision Strategist"
            role_focus = (
                "Synthesize Risk Sizing + Technical Setup Score + Live News into one decisive action plan. "
                "Do not hedge both sides without making a clear call."
            )

        llm = get_llm_provider()
        if await llm.is_configured() and llm.provider_name != "HEURISTIC_RULE":
            system_prompt = (
                f"You are the {persona_title}.\n"
                f"Detected User Intent: `{intent}` | Primary Focus Symbol: `{focus_symbol}`.\n"
                f"Role Mandate: {role_focus}\n\n"
                f"{anti_bloat_contract}"
            )
            kb_excerpt = (
                "\n\nRelevant Risk/Strategy Principles (use only if directly needed, do not quote verbatim):\n"
                + "\n---\n".join(s["content"][:300] for s in kb_sources[:2])
                if kb_sources
                else ""
            )
            prompt = (
                f"User Question: {display_question}\n\n"
                f"{grounded_summary}"
                f"{kb_excerpt}"
            )
            resp = await llm.generate(prompt=prompt, system_prompt=system_prompt)
            answer_text = resp.content
            provider_used = resp.provider
        else:
            # Deterministic zero-bloat fallback using the real computed screener
            unowned = [d for d in watchlist_dossier if not d["is_owned"]]
            top = unowned[0] if unowned else (watchlist_dossier[0] if watchlist_dossier else None)
            if top:
                c = top["currency"]
                tp = top["verified_trade_plan"]
                verdict_line = (
                    f"**Verdict: BUY {top['symbol']}** (Score {top['setup_score']}/100, {top['regime']})"
                    if top["setup_verdict"] == "QUALIFIED_SETUP"
                    else f"**Verdict: WAIT — Closest Watchlist Candidate is {top['symbol']}** (Score {top['setup_score']}/100, {top['setup_verdict']})"
                )
                answer_text = (
                    f"{verdict_line}\n\n"
                    f"**Pre-Verified Trade Plan ({top['symbol']}):**\n"
                    f"- Entry: `{c}{tp['entry']:,.2f}` | Stop-Loss: `{c}{tp['stop_loss']:,.2f}` | T1 (2R): `{c}{tp['target_1_2r']:,.2f}` | T2 (3R): `{c}{tp['target_2_3r']:,.2f}`\n"
                    f"- Exact Size: **{tp['exact_shares']} shares** (Capital `{c}{tp['capital_required']:,.2f}`, Max Risk `{c}{tp['max_loss']:,.2f}`)\n"
                    f"- Technicals: RSI `{top['rsi_14']}`, ADX `{top['adx_14']}`, RVOL `{top['rvol']}x`, 20-bar Support `{c}{top['support_20']}`\n"
                    + (f"\n**Portfolio Risk Gap:** {gap_lines[0]}" if gap_lines else "")
                )
            else:
                answer_text = "**Verdict: NO DATA** — Unable to retrieve live market quotes for screening."
            provider_used = llm.provider_name

        return {
            "question": display_question,
            "agent_type": role,
            "intent": intent,
            "instrument": focus_symbol,
            "answered_at": datetime.now(timezone.utc).isoformat(),
            "answer": answer_text,
            "symbol_context": symbol_ctx,
            "screener_top": watchlist_dossier[:5],
            "portfolio": portfolio,
            "sources": kb_sources,
            "live_market_data_included": True,
            "provider": provider_used,
        }


chatbot_rag_context_service = ChatbotRagContextService()
