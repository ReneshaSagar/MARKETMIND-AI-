"""
News Agent Worker (Architecture Section 4.1)
Transforms raw news, untrusted public social signals, and SEC EDGAR filings
into structured, source-linked analytical evidence without issuing trade instructions.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings
from marketmind.data_sources.news import news_source_aggregator
from marketmind.data_sources.sec_edgar import sec_edgar_client
from marketmind.data_sources.social import social_signal_provider
from marketmind.models.architecture import EvidenceRecord
from marketmind.schemas.contracts import (
    AgentEvidenceContract,
    DataQualityStatus,
    EvidenceSourceContract,
    EvidenceType,
    EvidentialStatus,
    NewsAgentOutputContract,
    SecFilingContract,
    SocialSignalContract,
)


class NewsAgentWorker:
    """
    Processes external news, social-media signals, and SEC EDGAR filings.
    Strictly distinguishes verified filing/reporting facts from claims and opinions,
    and NEVER translates sentiment directly into buy/sell instructions.
    """

    async def run(
        self,
        symbol: str,
        session: Optional[AsyncSession] = None,
        run_id: Optional[str] = None,
        preloaded_filings: Optional[List[SecFilingContract]] = None,
        preloaded_social: Optional[List[SocialSignalContract]] = None,
    ) -> NewsAgentOutputContract:
        clean_symbol = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        retrieved_at = datetime.now(timezone.utc)

        articles = await news_source_aggregator.collect_symbol_news(clean_symbol, limit=8)

        if preloaded_filings is not None:
            filings = preloaded_filings
            sec_meta: Dict[str, Any] = {"status": "preloaded", "data_quality": DataQualityStatus.VERIFIED.value}
        else:
            filings, sec_meta = await sec_edgar_client.fetch_company_filings(
                clean_symbol, limit=5, session=session
            )

        if preloaded_social is not None:
            social_signals = preloaded_social
            social_meta: Dict[str, Any] = {"status": "preloaded", "trust_level": "untrusted_signal"}
        else:
            social_signals, social_meta = await social_signal_provider.fetch_symbol_signals(
                clean_symbol, limit=5, session=session
            )

        relevant_symbols = {clean_symbol}
        relevant_sectors = set()
        relevant_companies = {clean_symbol}
        event_categories = set()

        extracted_facts: List[Dict[str, Any]] = []
        extracted_claims: List[Dict[str, Any]] = []
        evidence_records: List[AgentEvidenceContract] = []

        # Track directional stance per publisher to detect corroborating vs conflicting reporting
        bullish_publishers: List[Dict[str, str]] = []
        bearish_publishers: List[Dict[str, str]] = []
        category_publishers: Dict[str, List[Dict[str, str]]] = {}

        # 1. Process SEC EDGAR Filings (Verified Regulatory Facts)
        for filing in filings:
            relevant_companies.add(filing.company_name)
            if filing.symbol:
                relevant_symbols.add(filing.symbol)
            event_categories.add(f"SEC_FILING_{filing.filing_type}")

            filing_fact_list = [
                f"SEC Form {filing.filing_type} filed on {filing.filing_date.date().isoformat()} (Accession: {filing.accession_number})",
                *filing.material_events,
            ]
            extracted_facts.append(
                {
                    "type": "sec_filing",
                    "form": filing.filing_type,
                    "accession_number": filing.accession_number,
                    "filing_date": filing.filing_date.isoformat(),
                    "is_amendment": filing.is_amendment,
                    "fact": filing.unstructured_summary or filing_fact_list[0],
                    "source_url": filing.source_url,
                }
            )

            ev_id = str(uuid.uuid4())
            limitations = []
            if filing.is_amendment:
                limitations.append(
                    f"Filing is an amendment ({filing.filing_type}); verify changes against base filing {filing.amendment_of_accession or 'prior record'}."
                )

            ev_contract = AgentEvidenceContract(
                schema_version=settings.CONTRACT_SCHEMA_VERSION,
                evidence_id=ev_id,
                producer="news_agent",
                evidence_type=EvidenceType.FILING,
                evidential_status=EvidentialStatus.VERIFIED_OBSERVATION,
                instrument=clean_symbol,
                observed_at=filing.filing_date,
                source=EvidenceSourceContract(name=f"SEC EDGAR ({filing.company_name})", url=filing.source_url),
                summary=f"{filing.company_name} filed Form {filing.filing_type} ({filing.accession_number})",
                facts=filing_fact_list,
                claims=[],
                limitations=limitations,
                payload={
                    "cik": filing.cik,
                    "accession_number": filing.accession_number,
                    "filing_version": filing.filing_version,
                    "risk_disclosures": filing.risk_disclosures,
                    "structured_facts": filing.structured_facts,
                },
                data_quality=filing.data_quality,
            )
            evidence_records.append(ev_contract)

        # 2. Process Financial News Articles (Separate Confirmed Reporting vs Claims/Commentary)
        for art in articles:
            for sym in art["symbols"]:
                relevant_symbols.add(sym)
            for sec in art["sectors"]:
                relevant_sectors.add(sec)
            cat = art["event_category"]
            event_categories.add(cat)
            pub_ref = {"publisher": art["publisher"], "url": art["url"], "headline": art["headline"]}
            category_publishers.setdefault(cat, []).append(pub_ref)

            if art["positive_implications"] and not art["negative_implications"]:
                bullish_publishers.append(pub_ref)
            elif art["negative_implications"] and not art["positive_implications"]:
                bearish_publishers.append(pub_ref)
            elif art["positive_implications"] and art["negative_implications"]:
                bullish_publishers.append(pub_ref)
                bearish_publishers.append(pub_ref)

            is_confirmed = art["reporting_type"] == "confirmed_reporting"
            facts_list: List[str] = []
            claims_list: List[str] = []

            if is_confirmed:
                facts_list.append(f"Reported by {art['publisher']}: {art['headline']}")
                extracted_facts.append(
                    {
                        "type": "news_report",
                        "publisher": art["publisher"],
                        "published_at": art["published_at"].isoformat(),
                        "retrieved_at": art["retrieved_at"].isoformat(),
                        "fact": art["headline"],
                        "source_url": art["url"],
                    }
                )
            else:
                claims_list.append(f"Commentary/claim ({art['publisher']}): {art['headline']}")
                extracted_claims.append(
                    {
                        "type": "news_commentary_or_claim",
                        "publisher": art["publisher"],
                        "published_at": art["published_at"].isoformat(),
                        "claim": art["headline"],
                        "source_url": art["url"],
                    }
                )

            # Implications are analytical claims/hypotheses, never raw facts
            for pos in art["positive_implications"]:
                claims_list.append(f"Potential positive implication: {pos}")
            for neg in art["negative_implications"]:
                claims_list.append(f"Potential negative implication: {neg}")

            ev_contract = AgentEvidenceContract(
                schema_version=settings.CONTRACT_SCHEMA_VERSION,
                evidence_id=str(uuid.uuid4()),
                producer="news_agent",
                evidence_type=EvidenceType.NEWS,
                evidential_status=(
                    EvidentialStatus.VERIFIED_OBSERVATION
                    if is_confirmed
                    else EvidentialStatus.SOURCE_REPORTED_CLAIM
                ),
                instrument=clean_symbol,
                observed_at=art["published_at"],
                source=EvidenceSourceContract(name=art["publisher"], url=art["url"]),
                summary=art["headline"],
                facts=facts_list,
                claims=claims_list,
                limitations=[
                    "Headline sentiment is not a standalone trade signal; price/volume confirmation required."
                ],
                payload={
                    "event_category": cat,
                    "severity": art["severity"],
                    "time_horizon": art["time_horizon"],
                    "retrieved_at": art["retrieved_at"].isoformat(),
                },
                data_quality=DataQualityStatus.VERIFIED if is_confirmed else DataQualityStatus.PARTIAL,
            )
            evidence_records.append(ev_contract)

        # 3. Process Public Social Signals (Strictly Untrusted Claims)
        for sig in social_signals:
            extracted_claims.append(
                {
                    "type": f"social_{sig.signal_category}",
                    "platform": sig.platform,
                    "author": sig.author,
                    "published_at": sig.published_at.isoformat(),
                    "claim": sig.content[:240],
                    "trust_level": "untrusted_signal",
                    "source_url": sig.url,
                }
            )
            evidence_records.append(
                AgentEvidenceContract(
                    schema_version=settings.CONTRACT_SCHEMA_VERSION,
                    evidence_id=str(uuid.uuid4()),
                    producer="news_agent",
                    evidence_type=EvidenceType.NEWS,
                    evidential_status=EvidentialStatus.SOURCE_REPORTED_CLAIM,
                    instrument=clean_symbol,
                    observed_at=sig.published_at,
                    source=EvidenceSourceContract(name=f"Social:{sig.platform}/{sig.author}", url=sig.url),
                    summary=f"[UNTRUSTED SOCIAL SIGNAL] {sig.content[:140]}",
                    facts=[],
                    claims=[sig.content[:240]],
                    limitations=[
                        "Social-media content is an untrusted public signal, never verified financial fact."
                    ],
                    payload={"trust_level": "untrusted_signal", "signal_category": sig.signal_category},
                    data_quality=DataQualityStatus.PARTIAL,
                )
            )

        # Detect corroborating & conflicting sources
        corroborating_sources: List[Dict[str, str]] = []
        for cat, pubs in category_publishers.items():
            unique_pubs = {p["publisher"]: p for p in pubs}
            if len(unique_pubs) >= 2:
                for p in unique_pubs.values():
                    corroborating_sources.append(
                        {"category": cat, "publisher": p["publisher"], "url": p["url"], "headline": p["headline"]}
                    )

        conflicting_sources: List[Dict[str, str]] = []
        if bullish_publishers and bearish_publishers:
            b_pub = bullish_publishers[0]
            s_pub = bearish_publishers[0]
            if b_pub["url"] != s_pub["url"]:
                conflicting_sources.append(
                    {
                        "positive_source": f"{b_pub['publisher']}: {b_pub['headline']}",
                        "negative_source": f"{s_pub['publisher']}: {s_pub['headline']}",
                    }
                )

        # Persist EvidenceRecord rows if DB session provided
        if session is not None:
            for ev in evidence_records:
                session.add(
                    EvidenceRecord(
                        id=ev.evidence_id,
                        schema_version=ev.schema_version,
                        run_id=run_id,
                        producer=ev.producer,
                        evidence_type=ev.evidence_type.value,
                        evidential_status=ev.evidential_status.value,
                        instrument=ev.instrument,
                        timeframe=ev.timeframe,
                        observed_at=ev.observed_at,
                        source_name=ev.source.name,
                        source_url=ev.source.url,
                        summary=ev.summary,
                        facts=ev.facts,
                        claims=ev.claims,
                        limitations=ev.limitations,
                        payload=ev.payload,
                        data_quality=ev.data_quality.value,
                    )
                )
            await session.flush()

        summary_text = (
            f"Processed {len(articles)} deduplicated news report(s), {len(filings)} SEC EDGAR filing(s), "
            f"and {len(social_signals)} untrusted social signal(s) for {clean_symbol}."
        )
        relevance_text = (
            f"Identified event categories: {', '.join(sorted(event_categories)) or 'NONE'}. "
            f"Extracted {len(extracted_facts)} verified/reported fact(s) and {len(extracted_claims)} claim(s)/commentary item(s) "
            f"requiring price and volume verification by the Quants / Tech Agent."
        )

        return NewsAgentOutputContract(
            instrument=clean_symbol,
            retrieved_at=retrieved_at,
            summary=summary_text,
            relevant_companies=sorted(relevant_companies),
            relevant_symbols=sorted(relevant_symbols),
            relevant_sectors=sorted(relevant_sectors),
            event_classifications=sorted(event_categories),
            extracted_facts=extracted_facts,
            extracted_claims=extracted_claims,
            sec_filings=filings,
            social_signals=social_signals,
            corroborating_sources=corroborating_sources,
            conflicting_sources=conflicting_sources,
            potential_market_relevance=relevance_text,
            verification_metadata={
                "sec_edgar": sec_meta,
                "social_signals": social_meta,
                "news_articles_count": len(articles),
                "sentiment_is_trade_instruction": False,
            },
            evidence_records=evidence_records,
        )


news_agent_worker = NewsAgentWorker()
