"""
Macro, Geopolitical, Supply-Chain & Industry-Impact Intelligence Engine
Connects global/macro/commodity/regulatory headlines (that may NEVER mention a stock ticker)
directly to affected industries and specific holdings/watchlist stocks with causal impact reasoning.

Example:
  Headline: "Middle East conflict escalates near Strait of Hormuz; Brent crude surges 5%"
  -> Maps to Oil Refining & OMCs (BPCL, IOC, HPCL, RELIANCE):
     BEARISH_HEADWIND — Higher crude import costs compress Indian refining & fuel marketing margins.
"""

import re
from typing import Any, Dict, List, Optional, Tuple


# Industry -> Known stocks belonging to that industry (Indian NSE + US/Global)
INDUSTRY_STOCK_MAP: Dict[str, Dict[str, Any]] = {
    "OIL_REFINING_OMC": {
        "label": "Oil Refining & Fuel Marketing (OMCs)",
        "symbols": ["BPCL", "IOC", "HPCL", "MRPL", "CHENNPETRO", "RELIANCE"],
    },
    "UPSTREAM_ENERGY": {
        "label": "Upstream Oil & Gas Exploration",
        "symbols": ["ONGC", "OIL", "RELIANCE", "GAIL", "XOM", "CVX"],
    },
    "INDIAN_IT": {
        "label": "Indian IT Services & Outsourcing",
        "symbols": ["INFY", "TCS", "WIPRO", "HCLTECH", "TECHM", "LTIM"],
    },
    "INDIAN_BANKING": {
        "label": "Indian Banking & NBFCs",
        "symbols": ["SBIN", "HDFCBANK", "ICICIBANK", "AXISBANK", "KOTAKBANK", "BAJFINANCE", "INDUSINDBK"],
    },
    "SEMICONDUCTORS_AI": {
        "label": "Semiconductors, Cloud & AI Compute",
        "symbols": ["NVDA", "AMD", "INTC", "TSM", "AVGO", "MSFT", "AAPL", "GOOGL", "META"],
    },
    "AUTO_EV": {
        "label": "Automotive & Electric Vehicles",
        "symbols": ["TATAMOTORS", "TSLA", "MARUTI", "M&M", "BAJAJ-AUTO", "EICHERMOT", "HEROMOTOCO"],
    },
    "METALS_INFRA": {
        "label": "Metals, Steel & Infrastructure",
        "symbols": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "LT", "ADANIENT", "ADANIPORTS", "COALINDIA"],
    },
    "PHARMA_HEALTHCARE": {
        "label": "Pharmaceuticals & Healthcare",
        "symbols": ["SUNPHARMA", "DRREDDY", "CIPLA", "DIVISLAB", "LUPIN"],
    },
    "TELECOM": {
        "label": "Telecom & Digital Infrastructure",
        "symbols": ["BHARTIARTL", "RELIANCE", "IDEA"],
    },
}

# Reverse index: Symbol -> List of industry keys
SYMBOL_TO_INDUSTRIES: Dict[str, List[str]] = {}
for _ind_key, _ind_data in INDUSTRY_STOCK_MAP.items():
    for _sym in _ind_data["symbols"]:
        SYMBOL_TO_INDUSTRIES.setdefault(_sym, []).append(_ind_key)


# Causal Macro / Geopolitical / Commodity Rules
# Each rule detects a macro theme + directional shock and maps it to impacted industries with causal explanation.
MACRO_IMPACT_RULES: List[Dict[str, Any]] = [
    {
        "id": "MIDDLE_EAST_CRUDE_SPIKE",
        "theme": "Middle East Geopolitics & Crude Oil",
        "pattern": re.compile(
            r"\b(middle east|iran|israel|gaza|hezbollah|houthi|red sea|strait of hormuz|persian gulf|opec\+?|brent crude|crude oil|oil prices?)\b",
            re.I,
        ),
        "shock_up_pattern": re.compile(
            r"\b(war|conflict|strike|attack|escalat|tension|surge|spike|jump|cut|embargo|sanction|blockade|disrupt|rally|soar|crisis)\b",
            re.I,
        ),
        "shock_down_pattern": re.compile(
            r"\b(ceasefire|truce|peace|plunge|drop|slump|oversupply|glut|output hike|increase production|ease|fall)\b",
            re.I,
        ),
        "impacts": {
            "OIL_REFINING_OMC": {
                "up": (
                    "BEARISH_HEADWIND",
                    "Geopolitical/crude oil spike raises India's crude import bill and squeezes marketing & refining margins for OMCs.",
                ),
                "down": (
                    "BULLISH_TAILWIND",
                    "Easing crude oil prices lower feedstock import costs and expand fuel marketing margins for Indian refiners.",
                ),
                "neutral": (
                    "VOLATILITY_WATCH",
                    "Crude oil & Middle East developments directly govern refining GRMs and import costs for Indian oil refiners.",
                ),
            },
            "UPSTREAM_ENERGY": {
                "up": (
                    "BULLISH_TAILWIND",
                    "Higher Brent crude realizations boost upstream oil & gas producer revenues (watch for windfall tax).",
                ),
                "down": (
                    "BEARISH_HEADWIND",
                    "Falling crude prices reduce per-barrel realizations for upstream exploration companies.",
                ),
                "neutral": (
                    "VOLATILITY_WATCH",
                    "Global oil supply shifts directly affect upstream crude realizations.",
                ),
            },
        },
    },
    {
        "id": "US_FED_RATES_RECESSION",
        "theme": "US Federal Reserve & Macro Demand",
        "pattern": re.compile(
            r"\b(federal reserve|fed rate|fomc|powell|us inflation|us cpi|us recession|treasury yield|dollar index|dxy|h-?1b|us tech spend|us gdp)\b",
            re.I,
        ),
        "shock_up_pattern": re.compile(
            r"\b(hawkish|hike|higher for longer|recession|slowdown|layoff|cut spend|hot inflation|yield spike|tariff|restrict)\b",
            re.I,
        ),
        "shock_down_pattern": re.compile(
            r"\b(rate cut|dovish|cooling inflation|soft landing|stimulus|strong gdp|easing)\b",
            re.I,
        ),
        "impacts": {
            "INDIAN_IT": {
                "up": (
                    "BEARISH_HEADWIND",
                    "Hawkish US Fed / US slowdown delays BFSI & enterprise IT discretionary spending (major revenue source for Indian IT).",
                ),
                "down": (
                    "BULLISH_TAILWIND",
                    "US Fed rate cuts / soft landing revive North American enterprise tech budgets and deal conversions.",
                ),
                "neutral": (
                    "VOLATILITY_WATCH",
                    "US macro & Fed rate trajectory directly impacts client IT budgets and USD/INR billing realizations.",
                ),
            },
            "SEMICONDUCTORS_AI": {
                "up": (
                    "BEARISH_HEADWIND",
                    "Higher US Treasury yields compress high-multiple AI/tech valuations and tighten hyperscaler capital costs.",
                ),
                "down": (
                    "BULLISH_TAILWIND",
                    "Lower US yields support high-growth AI/semiconductor valuation multiples and capex expansion.",
                ),
                "neutral": (
                    "VOLATILITY_WATCH",
                    "US yield and macro shifts directly drive valuation multiples across NASDAQ tech/AI leaders.",
                ),
            },
        },
    },
    {
        "id": "RBI_INDIA_RATES_LIQUIDITY",
        "theme": "RBI Monetary Policy & Indian Liquidity",
        "pattern": re.compile(
            r"\b(rbi|reserve bank of india|repo rate|mpc|crr|india cpi|india inflation|rupee|inr|sovereign bond|credit growth|npa)\b",
            re.I,
        ),
        "shock_up_pattern": re.compile(
            r"\b(hike|tighten|hawkish|inflation surge|liquidity deficit|npa rise|rupee fall|slump)\b",
            re.I,
        ),
        "shock_down_pattern": re.compile(
            r"\b(rate cut|crr cut|dovish|liquidity boost|inflation eases|credit boom|strong gdp)\b",
            re.I,
        ),
        "impacts": {
            "INDIAN_BANKING": {
                "up": (
                    "BEARISH_HEADWIND",
                    "Tighter RBI liquidity or elevated rates raise deposit funding costs and pressure bank NIMs.",
                ),
                "down": (
                    "BULLISH_TAILWIND",
                    "RBI liquidity easing / rate cuts lower funding costs, lift bond treasury gains, and accelerate loan growth.",
                ),
                "neutral": (
                    "VOLATILITY_WATCH",
                    "RBI policy stance directly governs CASA deposit costs, credit growth, and bank net interest margins.",
                ),
            },
        },
    },
    {
        "id": "CHIP_GEOPOLITICS_AI_SUPPLY",
        "theme": "Semiconductor Supply Chain & Export Controls",
        "pattern": re.compile(
            r"\b(taiwan|tsmc|chip ban|export control|semiconductor|gpu|blackwell|ai capex|data center|china tariff|asml|foundry)\b",
            re.I,
        ),
        "shock_up_pattern": re.compile(
            r"\b(ban|restrict|sanction|tariff|tension|shortage|delay|curb|antitrust|probe)\b",
            re.I,
        ),
        "shock_down_pattern": re.compile(
            r"\b(surge|boom|record capex|ramp|breakthrough|partnership|approval|expand)\b",
            re.I,
        ),
        "impacts": {
            "SEMICONDUCTORS_AI": {
                "up": (
                    "BEARISH_HEADWIND",
                    "Export controls, tariffs, or Taiwan foundry bottlenecks threaten chip revenue and AI hardware delivery timelines.",
                ),
                "down": (
                    "BULLISH_TAILWIND",
                    "Expanding hyperscaler AI capex and foundry ramps directly accelerate semiconductor & cloud revenue growth.",
                ),
                "neutral": (
                    "VOLATILITY_WATCH",
                    "Global chip supply chain and AI capex updates are primary earnings drivers for US tech/semiconductor holdings.",
                ),
            },
        },
    },
    {
        "id": "AUTO_EV_SUPPLY_TARIFFS",
        "theme": "EV Supply Chain, Tariffs & Auto Demand",
        "pattern": re.compile(
            r"\b(ev subsidy|electric vehicle|lithium|battery|auto tariff|china ev|steel price|autonomous|robotaxi|fsd|jlr)\b",
            re.I,
        ),
        "shock_up_pattern": re.compile(
            r"\b(tariff|recall|probe|shortage|slump|cut subsidy|price war|strike)\b",
            re.I,
        ),
        "shock_down_pattern": re.compile(
            r"\b(record deliver|subsidy|approval|breakthrough|launch|tax cut|surge)\b",
            re.I,
        ),
        "impacts": {
            "AUTO_EV": {
                "up": (
                    "BEARISH_HEADWIND",
                    "Trade tariffs, EV price wars, or battery/input cost shocks compress automotive operating margins.",
                ),
                "down": (
                    "BULLISH_TAILWIND",
                    "Strong EV delivery momentum, regulatory approvals, or subsidy tailwinds support auto earnings.",
                ),
                "neutral": (
                    "VOLATILITY_WATCH",
                    "EV policy, battery costs, and tariff shifts directly drive margins across Indian & US automakers.",
                ),
            },
        },
    },
    {
        "id": "PHARMA_USFDA",
        "theme": "USFDA & Pharma Regulatory Actions",
        "pattern": re.compile(
            r"\b(usfda|fda|form 483|warning letter|drug approval|anda|generic pricing|pharma tariff)\b",
            re.I,
        ),
        "shock_up_pattern": re.compile(r"\b(483|warning|import alert|ban|tariff|reject|observation)\b", re.I),
        "shock_down_pattern": re.compile(r"\b(approval|clearance|eir|launch|patent)\b", re.I),
        "impacts": {
            "PHARMA_HEALTHCARE": {
                "up": ("BEARISH_HEADWIND", "USFDA inspection observations or tariffs threaten US export revenue for Indian pharma."),
                "down": ("BULLISH_TAILWIND", "USFDA approvals and clearances unlock high-margin US generic/specialty drug launches."),
                "neutral": ("VOLATILITY_WATCH", "USFDA regulatory developments directly move Indian pharmaceutical equities."),
            },
        },
    },
]


class MacroIndustryImpactEngine:
    """Evaluates any news headline against macro/geopolitical/industry rules for a user's tracked stocks."""

    @classmethod
    def get_industries_for_symbols(cls, symbols: List[str]) -> Dict[str, List[str]]:
        """Returns {industry_key: [matching user symbols]} for the user's holdings/watchlist."""
        ind_to_user_syms: Dict[str, List[str]] = {}
        for raw in symbols:
            sym = raw.strip().upper().split(":")[-1].replace("-EQ", "")
            for ind in SYMBOL_TO_INDUSTRIES.get(sym, []):
                ind_to_user_syms.setdefault(ind, [])
                if sym not in ind_to_user_syms[ind]:
                    ind_to_user_syms[ind].append(sym)
        return ind_to_user_syms

    @classmethod
    def analyze_headline(
        cls,
        headline: str,
        summary: str = "",
        tracked_symbols: Optional[List[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Checks if a headline triggers any macro/geopolitical/industry rule.
        If tracked_symbols is provided, maps the impact directly to the user's exact stocks.
        """
        text = f"{headline or ''} {summary or ''}".strip()
        if not text:
            return None

        user_ind_map = cls.get_industries_for_symbols(tracked_symbols) if tracked_symbols else None

        for rule in MACRO_IMPACT_RULES:
            if not rule["pattern"].search(text):
                continue

            is_up = bool(rule["shock_up_pattern"].search(text))
            is_down = bool(rule["shock_down_pattern"].search(text))
            shock_state = "up" if (is_up and not is_down) else ("down" if (is_down and not is_up) else "neutral")

            matched_industries: List[str] = []
            impacted_symbols: List[str] = []
            primary_direction = "VOLATILITY_WATCH"
            primary_reason = ""

            for ind_key, outcomes in rule["impacts"].items():
                if user_ind_map is not None:
                    syms = user_ind_map.get(ind_key, [])
                    if not syms:
                        continue
                else:
                    syms = INDUSTRY_STOCK_MAP.get(ind_key, {}).get("symbols", [])[:4]

                direction, reason = outcomes[shock_state]
                matched_industries.append(INDUSTRY_STOCK_MAP[ind_key]["label"])
                for s in syms:
                    if s not in impacted_symbols:
                        impacted_symbols.append(s)
                if not primary_reason:
                    primary_direction = direction
                    primary_reason = reason

            if impacted_symbols:
                return {
                    "rule_id": rule["id"],
                    "macro_theme": rule["theme"],
                    "industries": matched_industries,
                    "impacted_symbols": impacted_symbols,
                    "impact_direction": primary_direction,
                    "why_it_matters": primary_reason,
                }

        return None

    @classmethod
    def annotate_articles(
        cls,
        articles: List[Dict[str, Any]],
        tracked_symbols: List[str],
    ) -> List[Dict[str, Any]]:
        """Annotates a list of news articles with macro/industry impact metadata for tracked_symbols."""
        annotated: List[Dict[str, Any]] = []
        for art in articles:
            impact = cls.analyze_headline(
                headline=art.get("headline", ""),
                summary=art.get("summary", ""),
                tracked_symbols=tracked_symbols,
            )
            if impact:
                enriched = dict(art)
                enriched["macro_impact"] = impact
                # Merge impacted symbols so Owned/Watchlisted tabs automatically catch this macro news!
                existing_syms = [str(s).upper() for s in (enriched.get("symbols") or []) if s and s != "MARKET"]
                merged = list(dict.fromkeys(existing_syms + impact["impacted_symbols"]))
                enriched["symbols"] = merged
                if impact["impact_direction"] == "BEARISH_HEADWIND":
                    enriched["sentiment_label"] = "BEARISH"
                    enriched["sentiment_score"] = min(float(enriched.get("sentiment_score") or 0.0), -0.45)
                elif impact["impact_direction"] == "BULLISH_TAILWIND":
                    enriched["sentiment_label"] = "BULLISH"
                    enriched["sentiment_score"] = max(float(enriched.get("sentiment_score") or 0.0), 0.45)
                annotated.append(enriched)
            else:
                annotated.append(art)
        return annotated


macro_impact_engine = MacroIndustryImpactEngine()
