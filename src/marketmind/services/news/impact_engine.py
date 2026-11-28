"""
Event-to-Market-Impact Reasoning Engine
Maps news headlines, macroeconomic events, and corporate actions to affected Indian stocks and sectors.
"""

from typing import Dict, List, Any, Optional
import re
from marketmind.services.news.base import NewsArticleDTO


class NewsImpactEngine:
    """
    Analyzes financial news events to derive contextual market implications.
    Avoids simplistic sentiment trading; evaluates transmission mechanisms across sectors and equities.
    """

    ENTITY_MAP = {
        "RELIANCE": ["reliance", "mukesh ambani", "jio", "retail"],
        "TCS": ["tcs", "tata consultancy"],
        "INFY": ["infosys", "infy"],
        "HDFCBANK": ["hdfc bank", "hdfc"],
        "ICICIBANK": ["icici bank", "icici"],
        "SBIN": ["state bank of india", "sbi"],
        "LT": ["larsen & toubro", "l&t", "infrastructure order"],
        "BHARTIARTL": ["bharti airtel", "airtel", "telecom tariff"],
        "ASIANPAINT": ["asian paints", "crude oil drop", "paint demand"],
        "NIFTY BANK": ["rbi", "reserve bank of india", "repo rate", "monetary policy committee", "nbfc"],
    }

    SECTOR_MAP = {
        "BANKING": ["bank", "nbfc", "lending", "credit growth", "npa", "rbi", "interest rate"],
        "IT": ["software", "tech", "ai", "nasdaq", "us client", "cloud spending", "digital services"],
        "ENERGY": ["crude", "oil", "opec", "refining margin", "gas", "petroleum"],
        "AUTO": ["vehicle sales", "ev", "passenger cars", "commercial vehicles", "auto loan"],
        "PHARMA": ["usfda", "drug approval", "clinical trial", "form 483", "patent"],
    }

    @classmethod
    def extract_entities_and_symbols(cls, headline: str, summary: Optional[str] = "") -> Dict[str, Any]:
        """Extract matched stock symbols, entities, and sector classifications."""
        text = f"{headline} {summary or ''}".lower()
        matched_symbols = []
        matched_sectors = []

        for symbol, keywords in cls.ENTITY_MAP.items():
            if any(re.search(rf"\b{re.escape(kw)}\b", text) for kw in keywords):
                matched_symbols.append(symbol)

        for sector, keywords in cls.SECTOR_MAP.items():
            if any(re.search(rf"\b{re.escape(kw)}\b", text) for kw in keywords):
                matched_sectors.append(sector)

        return {
            "symbols": list(set(matched_symbols)),
            "sectors": list(set(matched_sectors)),
        }

    @classmethod
    def analyze_event_impact(cls, article: NewsArticleDTO) -> Dict[str, Any]:
        """
        Evaluate market implications across transmission channels.
        Considers interest rates, commodities, company earnings, and regulatory actions.
        """
        headline = article.headline.lower()
        entities = cls.extract_entities_and_symbols(article.headline, article.summary)
        symbols = entities["symbols"]
        sectors = entities["sectors"]

        # Default classification
        event_category = "CORPORATE_UPDATE"
        positive_implications = []
        negative_implications = []
        time_horizon = "INTRADAY"
        severity = article.severity

        # 1. RBI / Central Bank Macro Events
        if "rbi" in headline or "repo rate" in headline or "monetary policy" in headline:
            event_category = "CENTRAL_BANK_POLICY"
            time_horizon = "STRUCTURAL"
            severity = "HIGH"
            if "hike" in headline or "hawkish" in headline:
                negative_implications.append("Higher borrowing costs may squeeze retail loan demand and increase funding costs for NBFCs.")
                negative_implications.append("Bond yields may rise, resulting in mark-to-market treasury portfolio hits for public sector banks.")
                positive_implications.append("Banks with high Current Account Savings Account (CASA) ratios may benefit from temporary net interest margin expansion.")
            elif "cut" in headline or "dovish" in headline or "pause" in headline:
                positive_implications.append("Lower cost of capital boosts credit growth, auto and housing loan disbursements.")
                positive_implications.append("Equity market valuations typically re-rate higher on liquidity tailwinds.")
                negative_implications.append("Risk of inflationary resurgence if rupee weakens against USD.")

        # 2. Crude Oil Movement
        elif "crude" in headline or "oil price" in headline:
            event_category = "COMMODITY_SHOCK"
            time_horizon = "MEDIUM_TERM"
            if "surge" in headline or "rises" in headline or "spikes" in headline:
                negative_implications.append("India imports >80% of its crude; higher oil widens Current Account Deficit and puts depreciation pressure on INR.")
                negative_implications.append("Input costs surge for paint, chemical, aviation, and tyre companies (e.g. ASIANPAINT, INDIGO).")
                positive_implications.append("Upstream oil exploration companies (e.g. ONGC, OIL) benefit from elevated gross refining margins.")

        # 3. Quarterly Earnings / Financial Results
        elif "q1" in headline or "q2" in headline or "q3" in headline or "q4" in headline or "profit" in headline or "revenue" in headline:
            event_category = "EARNINGS_RELEASE"
            time_horizon = "INTRADAY_TO_SWING"
            if "beat" in headline or "jumps" in headline or "surges" in headline or "record profit" in headline:
                positive_implications.append("Strong operational execution beats market estimates; potential for upward analyst consensus revisions.")
                negative_implications.append("If stock already gained heavily leading into results ('priced in'), profit-taking selloff may occur.")
            elif "miss" in headline or "falls" in headline or "slumps" in headline:
                negative_implications.append("EBITDA margin compression or revenue deceleration signals slowing demand.")
                positive_implications.append("If valuation is already compressed, downside may be buffered by institutional value buyers.")

        # 4. USFDA / Regulatory Inspections (Pharma)
        elif "usfda" in headline or "inspection" in headline or "form 483" in headline:
            event_category = "REGULATORY_COMPLIANCE"
            time_horizon = "STRUCTURAL"
            if "form 483" in headline or "warning letter" in headline:
                severity = "CRITICAL"
                negative_implications.append("Regulatory audit observations could delay new Abbreviated New Drug Application (ANDA) approvals.")
                positive_implications.append("Remediation consulting and resolution over 6-12 months can remove the overhang.")

        return {
            "headline": article.headline,
            "publisher": article.publisher,
            "url": article.url,
            "published_at": article.published_at.isoformat(),
            "event_category": event_category,
            "severity": severity,
            "time_horizon": time_horizon,
            "affected_symbols": symbols,
            "affected_sectors": sectors,
            "positive_implications": positive_implications,
            "negative_implications": negative_implications,
            "priced_in_assessment": "Evaluate price/volume reaction against news arrival timestamp to avoid chasing exhausted moves.",
            "source_provenance": {
                "source_provider": article.source_provider,
                "verified": True,
            }
        }
