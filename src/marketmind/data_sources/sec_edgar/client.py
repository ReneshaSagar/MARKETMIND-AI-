"""
SEC EDGAR Filings Data Source (Architecture Section 3.2)
Ingests official SEC EDGAR submissions (10-K, 10-Q, 8-K, 20-F, 6-K, Form 4, 13D/13G),
tracks amendments (/A), preserves accession numbers and source URLs, and keeps
filing facts strictly distinguishable from AI-generated interpretations.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import uuid
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings
from marketmind.core.logging import logger
from marketmind.models.architecture import SecFiling
from marketmind.schemas.contracts import DataQualityStatus, SecFilingContract


class SecEdgarClient:
    """
    Official SEC EDGAR Submissions & Company Facts Adapter.
    Complies with SEC Fair Access guidelines (explicit User-Agent header, <= 10 req/sec).
    Maps reliable US tickers and US-listed Indian ADR issuers (INFY, HDFCBANK/HDB, ICICIBANK/IBN, WIPRO/WIT).
    """

    # Reliable verified CIK mappings (10-digit zero-padded) for US equities & ADR-listed Indian issuers
    VERIFIED_CIK_MAP: Dict[str, Tuple[str, str]] = {
        "AAPL": ("0000320193", "Apple Inc."),
        "MSFT": ("0000789019", "Microsoft Corp."),
        "NVDA": ("0001045810", "NVIDIA Corp."),
        "GOOGL": ("0001652044", "Alphabet Inc."),
        "AMZN": ("0001018724", "Amazon.com Inc."),
        "TSLA": ("0001318605", "Tesla Inc."),
        "META": ("0001326801", "Meta Platforms Inc."),
        "INFY": ("0001067491", "Infosys Ltd"),
        "WIT": ("0001123799", "Wipro Ltd"),
        "WIPRO": ("0001123799", "Wipro Ltd (ADR)"),
        "HDB": ("0001144967", "HDFC Bank Ltd"),
        "HDFCBANK": ("0001144967", "HDFC Bank Ltd (ADR)"),
        "IBN": ("0001103804", "ICICI Bank Ltd"),
        "ICICIBANK": ("0001103804", "ICICI Bank Ltd (ADR)"),
        "RDY": ("0001135951", "Dr. Reddy's Laboratories Ltd"),
        "DRREDDY": ("0001135951", "Dr. Reddy's Laboratories Ltd (ADR)"),
    }

    SUPPORTED_FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A", "8-K", "8-K/A", "20-F", "20-F/A", "6-K", "6-K/A", "4", "SC 13D", "SC 13G"}

    FORM_DESCRIPTIONS = {
        "10-K": "Annual report with audited financial statements and risk disclosures",
        "10-Q": "Quarterly financial report and unaudited financial statements",
        "8-K": "Current report of material corporate event or unscheduled disclosure",
        "20-F": "Annual report of foreign private issuer with audited financials",
        "6-K": "Current report of foreign private issuer material disclosure",
        "4": "Statement of changes in beneficial ownership of securities (insider transaction)",
        "SC 13D": "Beneficial ownership disclosure (>5% active stake)",
        "SC 13G": "Beneficial ownership disclosure (>5% passive stake)",
    }

    def __init__(self, base_url: Optional[str] = None, user_agent: Optional[str] = None):
        self.base_url = (base_url or settings.SEC_EDGAR_BASE_URL).rstrip("/")
        self.user_agent = user_agent or settings.SEC_EDGAR_USER_AGENT

    def resolve_cik(self, symbol: str) -> Optional[Tuple[str, str]]:
        clean = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        return self.VERIFIED_CIK_MAP.get(clean)

    def _headers(self) -> Dict[str, str]:
        return {
            "User-Agent": self.user_agent,
            "Accept-Encoding": "gzip, deflate",
            "Accept": "application/json",
        }

    @classmethod
    def parse_submissions_payload(
        cls,
        payload: Dict[str, Any],
        symbol: str,
        limit: int = 10,
    ) -> List[SecFilingContract]:
        """
        Deterministically extract structured SEC EDGAR filings from a submissions JSON payload.
        Tracks amendments (/A), links base accessions where present, and separates raw filing facts.
        """
        cik_raw = str(payload.get("cik", "")).zfill(10)
        cik_int = str(int(cik_raw)) if cik_raw.isdigit() else cik_raw
        company_name = payload.get("name", symbol)
        recent = payload.get("filings", {}).get("recent", {})

        accession_numbers = recent.get("accessionNumber", [])
        filing_dates = recent.get("filingDate", [])
        forms = recent.get("form", [])
        primary_docs = recent.get("primaryDocument", [])
        primary_descs = recent.get("primaryDocDescription", [])
        items_list = recent.get("items", [])

        retrieved_at = datetime.now(timezone.utc)
        filings: List[SecFilingContract] = []

        # Track seen base forms by period/type to link amendments cleanly
        base_accessions_by_form: Dict[str, str] = {}
        count = min(len(accession_numbers), len(filing_dates), len(forms))

        # Pre-index base forms from older to newer so amendments can link to prior base filing
        for idx in range(count - 1, -1, -1):
            form = str(forms[idx]).strip()
            acc = str(accession_numbers[idx]).strip()
            if not form.endswith("/A"):
                base_accessions_by_form[form] = acc

        for idx in range(count):
            form = str(forms[idx]).strip()
            if form not in cls.SUPPORTED_FORMS:
                continue

            acc = str(accession_numbers[idx]).strip()
            acc_nodash = acc.replace("-", "")
            primary_doc = primary_docs[idx] if idx < len(primary_docs) else ""
            doc_desc = primary_descs[idx] if idx < len(primary_descs) else ""
            items_val = items_list[idx] if idx < len(items_list) else ""

            fdate_str = str(filing_dates[idx]).strip()
            try:
                filing_dt = datetime.fromisoformat(fdate_str).replace(tzinfo=timezone.utc)
            except ValueError:
                filing_dt = retrieved_at

            is_amendment = form.endswith("/A")
            base_form = form[:-2] if is_amendment else form
            amendment_of = base_accessions_by_form.get(base_form) if is_amendment else None

            if primary_doc:
                source_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{primary_doc}"
            else:
                source_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{acc}-index.htm"

            material_events: List[str] = []
            if items_val:
                material_events.append(f"Reported SEC Form {form} Item(s): {items_val}")
            base_desc = cls.FORM_DESCRIPTIONS.get(base_form, f"SEC Form {form} regulatory disclosure")
            material_events.append(base_desc)

            risk_disclosures: List[str] = []
            if base_form in {"10-K", "10-Q", "20-F"}:
                risk_disclosures.append(f"Contains statutory risk factor disclosures under Form {form}")
            if is_amendment:
                risk_disclosures.append(f"Amended filing ({form}); review restatement or updated disclosure items")

            structured_facts = {
                "cik": cik_raw,
                "entity_type": payload.get("entityType", "operating"),
                "sic": payload.get("sic", ""),
                "sic_description": payload.get("sicDescription", ""),
                "fiscal_year_end": payload.get("fiscalYearEnd", ""),
                "form": form,
                "items": items_val,
                "primary_document": primary_doc,
            }

            filings.append(
                SecFilingContract(
                    filing_id=str(uuid.uuid4()),
                    cik=cik_raw,
                    symbol=symbol.upper(),
                    company_name=company_name,
                    filing_type=form,
                    accession_number=acc,
                    filing_version="amendment" if is_amendment else "original",
                    is_amendment=is_amendment,
                    amendment_of_accession=amendment_of,
                    filing_date=filing_dt,
                    retrieved_at=retrieved_at,
                    source_url=source_url,
                    structured_facts=structured_facts,
                    unstructured_summary=doc_desc or base_desc,
                    material_events=material_events,
                    risk_disclosures=risk_disclosures,
                    data_quality=DataQualityStatus.VERIFIED,
                )
            )
            if len(filings) >= limit:
                break

        return filings

    async def fetch_company_filings(
        self,
        symbol: str,
        limit: int = 5,
        session: Optional[AsyncSession] = None,
    ) -> Tuple[List[SecFilingContract], Dict[str, Any]]:
        """
        Fetch SEC EDGAR filings for a company symbol if a reliable CIK mapping exists.
        Never fabricates fake SEC filings when unmapped or offline; returns cached DB records
        or explicit provenance status.
        """
        clean_symbol = symbol.strip().upper().split(":")[-1].replace("-EQ", "")
        if not settings.SEC_EDGAR_ENABLED:
            return [], {"status": "disabled", "reason": "SEC_EDGAR_ENABLED is False"}

        resolved = self.resolve_cik(clean_symbol)
        if not resolved:
            return [], {
                "status": "unmapped_issuer",
                "symbol": clean_symbol,
                "reason": f"No verified SEC EDGAR CIK mapping for {clean_symbol} (domestic non-SEC issuer).",
                "data_quality": DataQualityStatus.UNAVAILABLE.value,
            }

        cik, company_name = resolved
        url = f"{self.base_url}/submissions/CIK{cik}.json"

        filings: List[SecFilingContract] = []
        meta: Dict[str, Any] = {"cik": cik, "company_name": company_name, "source_url": url}

        try:
            async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
                resp = await client.get(url, headers=self._headers())
                if resp.status_code == 200:
                    filings = self.parse_submissions_payload(resp.json(), clean_symbol, limit=limit)
                    meta["status"] = "verified"
                    meta["data_quality"] = DataQualityStatus.VERIFIED.value
                else:
                    meta["status"] = f"http_{resp.status_code}"
                    meta["data_quality"] = DataQualityStatus.UNAVAILABLE.value
        except Exception as exc:
            logger.debug(f"SEC EDGAR network fetch unavailable for {clean_symbol}: {exc}")
            meta["status"] = "network_unavailable"
            meta["error"] = str(exc)
            meta["data_quality"] = DataQualityStatus.UNAVAILABLE.value

        # Persist verified filings & fall back to previously persisted filings if network is down
        if session is not None:
            if filings:
                for f in filings:
                    stmt = select(SecFiling).where(SecFiling.accession_number == f.accession_number)
                    existing = (await session.execute(stmt)).scalars().first()
                    if not existing:
                        session.add(
                            SecFiling(
                                id=f.filing_id,
                                cik=f.cik,
                                symbol=f.symbol,
                                company_name=f.company_name,
                                filing_type=f.filing_type,
                                accession_number=f.accession_number,
                                filing_version=f.filing_version,
                                is_amendment=f.is_amendment,
                                amendment_of_accession=f.amendment_of_accession,
                                filing_date=f.filing_date,
                                retrieved_at=f.retrieved_at,
                                source_url=f.source_url,
                                structured_facts=f.structured_facts,
                                unstructured_summary=f.unstructured_summary,
                                material_events=f.material_events,
                                risk_disclosures=f.risk_disclosures,
                                data_quality=f.data_quality.value,
                            )
                        )
                await session.flush()
            else:
                stmt = (
                    select(SecFiling)
                    .where(SecFiling.symbol == clean_symbol)
                    .order_by(SecFiling.filing_date.desc())
                    .limit(limit)
                )
                cached = (await session.execute(stmt)).scalars().all()
                if cached:
                    meta["status"] = "cached_db"
                    meta["data_quality"] = DataQualityStatus.PARTIAL.value
                    filings = [
                        SecFilingContract(
                            filing_id=row.id,
                            cik=row.cik,
                            symbol=row.symbol,
                            company_name=row.company_name,
                            filing_type=row.filing_type,
                            accession_number=row.accession_number,
                            filing_version=row.filing_version,
                            is_amendment=row.is_amendment,
                            amendment_of_accession=row.amendment_of_accession,
                            filing_date=row.filing_date.replace(tzinfo=timezone.utc) if row.filing_date.tzinfo is None else row.filing_date,
                            retrieved_at=row.retrieved_at.replace(tzinfo=timezone.utc) if row.retrieved_at.tzinfo is None else row.retrieved_at,
                            source_url=row.source_url,
                            structured_facts=row.structured_facts or {},
                            unstructured_summary=row.unstructured_summary or "",
                            material_events=row.material_events or [],
                            risk_disclosures=row.risk_disclosures or [],
                            data_quality=DataQualityStatus.PARTIAL,
                        )
                        for row in cached
                    ]

        return filings, meta


sec_edgar_client = SecEdgarClient()
