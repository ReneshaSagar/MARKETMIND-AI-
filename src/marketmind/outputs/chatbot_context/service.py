"""
Chatbot RAG Context Service (Architecture Section 8.5)
Exposes traceable, time-aware context combining:
- Stored Knowledge Synthesis records
- Final Decision Memos (including changes since previous memo)
- Opposing viewpoints & Devil's Advocate challenges
- Deterministic simulation results
- Active Alerts & Evidence records
- Financial Knowledge Base (Hybrid RAG)
Strictly distinguishes historical analysis timestamps from current live market state.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.data_sources.exchange import exchange_feed_service
from marketmind.models.architecture import DecisionMemo, EvidenceRecord, SynthesisRecordModel
from marketmind.models.risk import Alert
from marketmind.services.agent.llm_provider import get_llm_provider
from marketmind.services.rag import HybridRetriever


class ChatbotRagContextService:
    """Answers analytical questions grounded in stored synthesis, memos, evidence, and RAG corpus."""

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
            .limit(10)
        )
        evidences = (await session.execute(ev_stmt)).scalars().all()

        # Fetch current market state to distinguish historical memo timestamp from current market state
        market_bundle = await exchange_feed_service.fetch_verified_market_bundle(clean_symbol, limit=55)
        quote = market_bundle["quote"]

        return {
            "instrument": clean_symbol,
            "current_market_state": {
                "observed_at": quote.quote_timestamp.isoformat(),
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
                    "evidential_breakdown": latest_syn.evidential_breakdown,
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
                    "memo_id": a.memo_id,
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

    async def answer_question(
        self,
        session: AsyncSession,
        question: str,
        symbol: Optional[str] = None,
    ) -> Dict[str, Any]:
        rag_hits = await HybridRetriever.hybrid_retrieve(session, question, top_k=4)
        kb_sources = [r.to_dict() for r in rag_hits]

        symbol_ctx = await self.build_symbol_context(session, symbol) if symbol else None

        # Construct deterministic, traceable baseline answer that directly addresses Section 8.5 questions
        sections: List[str] = []
        if symbol_ctx:
            cm = symbol_ctx["current_market_state"]
            sections.append(
                f"**Current Market State ({symbol_ctx['instrument']} as of {cm['observed_at']}):** "
                f"Price `{cm['last_price']}` ({cm['change_pct']}%), Volume `{cm['volume']:,}`, "
                f"Feed Status `{cm['data_status']}` (`{cm['data_quality']}`)."
            )
            syn = symbol_ctx["historical_synthesis"]
            memo = symbol_ctx["latest_decision_memo"]
            if syn:
                sections.append(
                    f"**Stored Synthesis (Historical Snapshot as of {syn['as_of']}):** {syn['executive_summary']}"
                )
                if syn["opposing_viewpoints"]:
                    ov_txt = "; ".join(
                        f"{ov.get('perspective')}: {ov.get('interpretation')}" for ov in syn["opposing_viewpoints"]
                    )
                    sections.append(f"**Opposing Viewpoints:** {ov_txt}")
                if syn["hypotheses_and_simulations"]:
                    hs = syn["hypotheses_and_simulations"][-1]
                    h_obj = hs.get("hypothesis", {})
                    s_m = (hs.get("simulation") or {}).get("metrics", {})
                    sections.append(
                        f"**Simulation Outcome:** Hypothesis status `{h_obj.get('status')}` — "
                        f"Return `{s_m.get('total_return_pct', 0.0)}%`, Trades `{s_m.get('total_trades', 0)}`, "
                        f"MaxDD `{s_m.get('max_drawdown_pct', 0.0)}%`."
                    )
                if syn["invalidation_conditions"]:
                    sections.append(
                        f"**Invalidation Conditions:** {'; '.join(syn['invalidation_conditions'][:4])}"
                    )
            if memo:
                sections.append(
                    f"**Latest Decision Memo (`{memo['memo_id']}` at {memo['created_at']}, Status `{memo['status']}`):** "
                    f"Changes since previous memo: {'; '.join(memo['changes_since_previous_memo'])}"
                )
            if symbol_ctx["recent_alerts"]:
                al_txt = "; ".join(f"[{a['severity']}] {a['title']}" for a in symbol_ctx["recent_alerts"][:3])
                sections.append(f"**Recent Alerts:** {al_txt}")

        if kb_sources:
            kb_txt = "; ".join(f"{s['topic']} ({s['section']})" for s in kb_sources[:3])
            sections.append(f"**Financial Knowledge Base References:** {kb_txt}")

        grounded_summary = "\n\n".join(sections)

        llm = get_llm_provider()
        if await llm.is_configured() and llm.provider_name != "HEURISTIC_RULE":
            system_prompt = (
                "You are MARKETMIND AI's Traceable RAG Assistant. Answer strictly from the provided "
                "stored synthesis, decision memos, simulation outcomes, opposing viewpoints, and knowledge base. "
                "Explicitly distinguish historical synthesis timestamps from the current market quote. Never give ungrounded advice."
            )
            prompt = (
                f"Question: {question}\n\n"
                f"Traceable Context:\n{grounded_summary}\n\n"
                f"Knowledge Chunks:\n" + "\n---\n".join(s["content"][:500] for s in kb_sources)
            )
            resp = await llm.generate(prompt=prompt, system_prompt=system_prompt)
            answer_text = resp.content
            provider_used = resp.provider
        else:
            answer_text = (
                f"### Traceable MarketMind Context Response\n"
                f"**Query:** {question}\n\n"
                f"{grounded_summary or 'No symbol synthesis stored yet; showing knowledge base evidence.'}\n\n"
                + (
                    "**Relevant Knowledge Principle:**\n" + kb_sources[0]["content"][:450]
                    if kb_sources
                    else ""
                )
            ).strip()
            provider_used = llm.provider_name

        return {
            "question": question,
            "instrument": symbol_ctx["instrument"] if symbol_ctx else None,
            "answered_at": datetime.now(timezone.utc).isoformat(),
            "answer": answer_text,
            "symbol_context": symbol_ctx,
            "sources": kb_sources,
            "live_market_data_included": symbol_ctx is not None,
            "provider": provider_used,
        }


chatbot_rag_context_service = ChatbotRagContextService()
