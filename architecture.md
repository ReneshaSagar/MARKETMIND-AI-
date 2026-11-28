# MARKETMIND AI --- System Architecture

**Document type:** Backend architecture\
**Architecture status:** Updated architecture based on the revised team
diagram\
**Primary flow:** External Data Sources → AI Agent Workers → Devil's
Advocate & Risk Panel → Integrated Dashboard View

------------------------------------------------------------------------

## 1. Architecture Overview

MARKETMIND AI is an agentic market-intelligence and decision-support
system. It collects information from external financial sources,
delegates analysis to specialized AI agent workers, tests generated
hypotheses through deterministic simulations, challenges proposed
conclusions through a Devil's Advocate and Risk Panel, and consolidates
the validated findings through a Knowledge Synthesis Engine.

The system produces an integrated dashboard view, live-trade staging
information, a final decision memo, alerts and notifications, and
context for a conversational RAG interface.

The revised architecture is organized around these major subsystems:

1.  **External Data Sources**
2.  **AI Agent Workers**
3.  **Hypothesis Testing**
4.  **Devil's Advocate & Risk Panel**
5.  **Knowledge Synthesis Engine**
6.  **Integrated Dashboard View and downstream outputs**

The system should distinguish observed facts, model-generated
hypotheses, deterministic simulation results, risk assessments, and
final recommendations. These must not be presented as if they have the
same evidential status.

------------------------------------------------------------------------

## 2. High-Level Architecture

``` mermaid
flowchart LR
    subgraph EXT["External Data Sources"]
        NEWS["News & Social Media APIs"]
        SEC["SEC EDGAR Filings"]
        FEEDS["Broker & Exchange Feeds"]
    end

    subgraph WORKERS["AI Agent Workers"]
        NA["News Agent"]
        QA["Quants / Tech Agent"]
    end

    subgraph HYP["Hypothesis Testing"]
        HG["Hypothesis Generation (LLM)"]
        SIM["Simulation Engine (Deterministic)"]
        ER["Evaluation & Refinement"]
        HG --> SIM --> ER
        ER --> HG
    end

    subgraph RISK["Devil's Advocate & Risk Panel"]
        RA["Risk Analysis"]
        TC["Critical Thesis Challenge"]
        OV["Opposing Viewpoints"]
        RA --> TC --> OV
    end

    subgraph SYN["Knowledge Synthesis Engine"]
        DC["Data Compilation"]
        IG["Insight Generation"]
        OUT["Consolidated Output"]
        DC --> IG --> OUT
    end

    subgraph DASH["Integrated Dashboard View"]
        DASHBOARD["Integrated Dashboard"]
        STAGE["Live Trades Staging"]
        MEMO["Final Decision Memo"]
        ALERTS["Alerts & Notifications"]
        CHAT["Chatbot RAG Context"]
    end

    NEWS --> NA
    SEC --> NA
    NA --> QA
    FEEDS --> QA
    QA --> HYP
    QA --> SYN
    HYP --> SYN
    QA --> RISK
    RISK --> SYN
    SYN --> DASHBOARD
    SYN --> STAGE
    STAGE --> MEMO
    MEMO --> ALERTS
    ALERTS --> CHAT
    SYN --> CHAT
    RISK --> DASHBOARD
```

The diagram is a logical view. Implementations may use asynchronous
queues and persisted events between components rather than direct
synchronous calls.

------------------------------------------------------------------------

## 3. External Data Sources

External sources supply the evidence on which the agent workers operate.

### 3.1 News & Social Media APIs

Purpose: - Collect financial and business news. - Track company-specific
and sector-specific developments. - Identify market-wide events and
macroeconomic updates. - Monitor relevant public social-media signals
where access is authorized. - Capture source, publication time,
retrieval time, URL and relevant entities.

Processing requirements: - Normalize incoming article and post
formats. - Deduplicate repeated or syndicated stories. - Identify
symbols, companies, sectors and event categories. - Separate confirmed
reporting from commentary, opinion and unverified claims. - Preserve
original source references and timestamps.

Social-media content is an untrusted signal, not verified financial
fact.

### 3.2 SEC EDGAR Filings

Purpose: - Ingest company filings and disclosures available through SEC
EDGAR. - Extract relevant financial and corporate information. -
Identify material changes, risk disclosures, results, ownership
disclosures and other filing events. - Link filing information to the
relevant company and security where mapping is reliable.

Processing requirements: - Preserve filing type, accession number,
filing date, company identifier and source URL. - Extract structured and
unstructured filing content. - Track amendments and filing versions. -
Keep filing facts distinguishable from AI-generated interpretations.

The architecture may later add Indian regulatory and exchange
disclosures as separate source adapters; the revised diagram explicitly
names SEC EDGAR.

### 3.3 Broker & Exchange Feeds

Purpose: - Provide market prices and market activity data. - Supply
OHLCV candles and supported intraday intervals. - Provide index, sector
and security data. - Supply broker account, order and position
information when an authorized broker connection is configured.

Processing requirements: - Normalize symbols, exchanges, timestamps,
currencies and intervals. - Track whether each observation is live,
delayed, historical or simulated. - Validate data freshness and
completeness. - Handle rate limits, disconnections, missing candles and
provider outages. - Preserve source provenance and data timestamps.

The backend must use licensed and authorized data access. It must not
represent delayed or simulated data as live market data.

------------------------------------------------------------------------

## 4. AI Agent Workers

AI Agent Workers transform raw external information into structured,
source-linked analytical evidence.

### 4.1 News Agent

**Inputs:** - News and social-media APIs. - SEC EDGAR filings.

**Responsibilities:** - Retrieve and normalize new information. -
Identify companies, tickers, sectors and relevant entities. - Classify
events and their potential relevance. - Extract key facts, claims, dates
and source references. - Detect duplicates and conflicting reports. -
Produce a structured news intelligence record for downstream analysis.

**Expected output:** - News/event summary. - Source and URL. -
Publication and retrieval timestamps. - Relevant companies and
symbols. - Event classification. - Extracted facts and claims. -
Potential market relevance. - Verification and confidence metadata. -
Conflicting or corroborating sources.

The News Agent must not turn a headline's positive or negative sentiment
directly into a buy or sell instruction.

### 4.2 Quants / Tech Agent

**Inputs:** - Structured output from the News Agent. - Broker and
exchange feeds.

**Responsibilities:** - Analyze prices, volume and market structure. -
Calculate and interpret technical indicators. - Identify potential chart
and candlestick patterns. - Examine trends, support, resistance,
breakouts and breakdowns. - Relate relevant news events to observed
market behavior. - Identify conditions that may justify testing a
trading hypothesis. - Prepare structured analytical evidence for the
Hypothesis Testing and Knowledge Synthesis components.

The Quants / Tech Agent should call deterministic calculation tools for
numerical results. The LLM may interpret those results, but should not
invent or approximate indicator values.

**Expected output:** - Symbol and exchange. - Timeframe and observation
timestamp. - Price/volume observations. - Indicator values and
calculation metadata. - Trend and market-structure observations. -
Relevant news links. - Bullish, bearish and neutral evidence. -
Data-quality status. - Candidate hypotheses for testing.

------------------------------------------------------------------------

## 5. Hypothesis Testing

Hypothesis Testing is a distinct feedback loop. It allows the system to
propose a market hypothesis, test it using deterministic computation,
evaluate the result and refine the hypothesis.

### 5.1 Hypothesis Generation (LLM)

The LLM proposes testable hypotheses based on the evidence supplied by
the Quants / Tech Agent and relevant knowledge.

Examples: - A breakout may continue if price holds above a previously
identified resistance zone and volume confirms participation. - A
breakdown may continue if selling pressure persists and the broader
market regime remains weak. - A reversal may be developing if price
structure, momentum and volume provide converging evidence.

Each hypothesis must be explicit and testable. It should state: -
Instrument and timeframe. - Hypothesis statement. - Evidence motivating
the hypothesis. - Conditions that would support it. - Conditions that
would invalidate it. - Proposed test method. - Assumptions and
limitations.

A hypothesis is not a trade instruction.

### 5.2 Simulation Engine (Deterministic)

The Simulation Engine tests hypotheses using reproducible code rather
than LLM judgement.

Depending on the hypothesis, it may perform: - Historical scenario
analysis. - Backtesting. - Walk-forward evaluation. - Parameter
sensitivity analysis. - Paper-trade simulation. - Risk/reward and
position-sizing calculations. - Transaction-cost and slippage
modelling. - Comparison against a benchmark or baseline.

The engine must account for data availability and avoid look-ahead bias,
leakage and survivorship bias where applicable.

Every simulation result must identify: - Dataset and date range. -
Instrument and timeframe. - Strategy or test version. - Parameters. -
Assumptions. - Costs and slippage assumptions. - Metrics and
benchmark. - Reproducible run identifier.

### 5.3 Evaluation & Refinement

This component compares the hypothesis with deterministic simulation
results.

It should: - Determine whether the test supports, weakens or fails to
evaluate the hypothesis. - Identify overfitting and sensitivity
concerns. - Compare expected and observed behavior. - Record failed as
well as successful hypotheses. - Send the findings back to Hypothesis
Generation for refinement where appropriate. - Stop repeated refinement
when configured iteration, time or compute limits are reached.

The loop must not optimize solely for historical returns or convert a
backtest result into a guarantee of future performance.

**Outputs:** evaluated hypotheses, simulation evidence, limitations,
refined hypotheses and test history.

------------------------------------------------------------------------

## 6. Devil's Advocate & Risk Panel

The Devil's Advocate & Risk Panel challenges the proposed thesis before
its conclusions are consolidated.

Its purpose is to reduce one-sided reasoning, expose weaknesses and make
risk visible.

### 6.1 Risk Analysis

Evaluate the proposal for: - Downside and gap risk. - Volatility and
liquidity. - Position size and capital exposure. - Stop-loss and
invalidation logic. - Risk/reward. - Correlated and sector exposure
where portfolio context is available. - Event and news risk. - Data
quality and freshness. - Strategy and simulation limitations.

### 6.2 Critical Thesis Challenge

Actively challenge the proposed market thesis.

Questions include: - What evidence would prove this thesis wrong? - Is
the apparent signal explained by stale, incomplete or misleading data? -
Is the move already extended? - Is the strategy suitable for the current
market regime? - Does the hypothesis rely on an unsupported causal
assumption? - Is there a simpler explanation for the observed
movement? - Does the simulation contain bias or unrealistic execution
assumptions?

### 6.3 Opposing Viewpoints

Generate and assess plausible opposing interpretations.

For example: - Bullish interpretation: price may be forming a supported
reversal. - Bearish interpretation: the apparent recovery may be a
temporary pullback within a downtrend. - Neutral interpretation:
evidence is insufficient and waiting for confirmation may be preferable.

The panel should return: - Main thesis. - Strongest counter-thesis. -
Supporting and contradicting evidence. - Key risks. - Invalidation
conditions. - Unresolved questions. - Risk status. - Whether human
review is required.

The panel must be able to reject, qualify or defer a proposed
conclusion. It must not be a rubber stamp for the originating agent.

------------------------------------------------------------------------

## 7. Knowledge Synthesis Engine

The Knowledge Synthesis Engine is the central consolidation layer. It
combines the outputs of the Quants / Tech Agent, Hypothesis Testing and
Devil's Advocate & Risk Panel into a coherent, traceable
market-intelligence result.

### 7.1 Data Compilation

Compile and reconcile: - Market observations. - News and filing
evidence. - Technical analysis. - Hypotheses. - Simulation results. -
Risk analysis. - Critical thesis challenges. - Opposing viewpoints. -
Relevant stored financial knowledge.

Each item should retain its source, timestamp, instrument, timeframe and
evidence type.

Conflicting observations must be preserved and surfaced rather than
silently discarded.

### 7.2 Insight Generation

Generate structured insights across three horizons:

-   **Operating / current:** What is happening now, what changed, and
    what requires attention?
-   **Future:** What plausible scenarios may develop, what could trigger
    them, and what would invalidate them?
-   **Operating / action-oriented:** What actions or monitoring steps
    are justified by the current evidence?

The diagram labels these as data compilation and insight-generation
stages. The exact horizon definitions above are the implementation
interpretation of those labels.

### 7.3 Consolidated Output

Produce a structured synthesis containing: - Executive summary. -
Current market situation. - Relevant news and filing developments. -
Technical and quantitative observations. - Hypotheses and simulation
outcomes. - Bullish, bearish and neutral cases. - Devil's Advocate
findings. - Risk assessment. - Possible next actions. - Conditions for
reassessment. - Evidence links and timestamps. - Data-quality
warnings. - Human-review requirements.

The Knowledge Synthesis Engine must distinguish: 1. Verified
observations. 2. Source-reported claims. 3. Deterministic calculations.
4. Simulation results. 5. Model interpretations. 6. Forward-looking
scenarios. 7. Recommendations or proposed actions.

------------------------------------------------------------------------

## 8. Integrated Dashboard View and Downstream Outputs

The Integrated Dashboard View is the presentation and
decision-consumption layer. The backend should expose the data needed by
the future frontend through REST APIs and real-time events.

### 8.1 Integrated Dashboard

Provide a consolidated view of: - Market status and monitored
instruments. - News and filing developments. - Quants / Tech Agent
findings. - Hypothesis-testing status and results. - Risk Panel
conclusions. - Synthesized insights. - Current alerts. - Trade staging
status. - Data freshness and provider health.

### 8.2 Live Trades Staging

Live Trades Staging is a controlled staging area for proposed orders. It
is not an unrestricted automatic execution mechanism.

It should contain: - Proposed instrument and exchange. - Buy/sell
side. - Order type and quantity. - Proposed entry or price
constraints. - Stop-loss and targets where applicable. - Rationale and
supporting evidence. - Risk checks. - Data freshness. - Expiry time. -
Approval status.

A proposal must pass deterministic risk and permission checks. Live
orders must require explicit human approval tied to the exact order
details. Any material change in price, quantity or risk should
invalidate the previous approval and require revalidation.

Observation and paper-trading modes should be available independently of
live trading. Live trading should be disabled by default.

### 8.3 Final Decision Memo

Generate a persistent, readable decision memo for each material decision
or review.

The memo should include: - Decision or recommendation status. -
Instrument and timeframe. - Summary of the market situation. - Evidence
considered. - Hypothesis and simulation outcome. - Risk Panel
challenge. - Opposing viewpoints. - Proposed action, if any. - Entry,
stop-loss and target information when justified. - Invalidation
conditions. - Data and confidence limitations. - Human approval
status. - Timestamp and trace identifier.

Possible statuses include `BUY_CANDIDATE`, `SELL_CANDIDATE`, `HOLD`,
`WAIT`, `NO_TRADE`, `REJECTED_BY_RISK` and `HUMAN_REVIEW_REQUIRED`.

### 8.4 Alerts & Notifications

Send event-driven alerts for material developments, such as: -
Significant market or stock movement. - Relevant news or filing. -
Hypothesis test completion. - Thesis invalidation. - Risk threshold
breach. - Proposed trade awaiting approval. - Order status change. -
Data-provider outage or stale data.

Alerts should be deduplicated, severity-ranked and linked to the
underlying evidence and decision memo.

### 8.5 Chatbot RAG Context

Expose synthesized and traceable context to the conversational chatbot.

The chatbot should be able to answer questions such as: - What is
happening with this stock? - Why did the agent flag it? - What evidence
supports the current thesis? - What did the opposing viewpoint
identify? - What happened in the simulation? - What could invalidate the
analysis? - What changed since the previous memo?

Chatbot responses should retrieve from the stored synthesis, decisions,
source evidence and the financial knowledge base. They must respect
timestamps and clearly distinguish historical analysis from current
market state.

------------------------------------------------------------------------

## 9. End-to-End Data Flow

1.  External providers deliver news, social-media information, SEC
    filings, broker data and exchange feeds.
2.  The News Agent processes news, social content and filings into
    structured, source-linked events.
3.  The Quants / Tech Agent combines relevant news output with broker
    and exchange data to produce market analysis and candidate
    hypotheses.
4.  Hypothesis Generation proposes explicit, testable hypotheses.
5.  The deterministic Simulation Engine tests those hypotheses.
6.  Evaluation & Refinement assesses the results and may send a
    hypothesis back for refinement.
7.  The Quants / Tech Agent, hypothesis-testing loop and Devil's
    Advocate & Risk Panel provide their evidence to the Knowledge
    Synthesis Engine.
8.  The Devil's Advocate & Risk Panel performs risk analysis, challenges
    the critical thesis and presents opposing viewpoints.
9.  The Knowledge Synthesis Engine compiles the evidence and generates
    current, future-oriented and action-oriented insights.
10. The integrated outputs are made available to the dashboard, Live
    Trades Staging, Final Decision Memo, Alerts & Notifications and
    Chatbot RAG Context.
11. Any live order remains subject to deterministic risk validation and
    explicit human approval.

------------------------------------------------------------------------

## 10. Core Backend Design Principles

### Evidence before conclusions

Every important insight should link to the data, filing, news item,
calculation, simulation or knowledge source that supports it.

### Separate probabilistic reasoning from deterministic computation

LLMs are used for extraction, interpretation, hypothesis generation and
synthesis. Price calculations, indicators, simulation, position sizing,
risk limits and order validation must be implemented in deterministic,
tested code.

### Preserve disagreement

The system must retain conflicting reports and opposing market
interpretations. It should not force a single conclusion when evidence
is inconclusive.

### Time-aware intelligence

Every market observation, article, filing, simulation and decision must
carry timestamps. Stale information must be clearly identified.

### Human control over consequential actions

The system can monitor, analyze, simulate, prepare and recommend. Live
execution must be permissioned, risk-checked and explicitly approved by
a human.

### Auditable decisions

Store the input snapshot, source references, agent outputs, simulation
run, risk assessment, synthesis and approval record for each material
decision.

### Fail safely

If market data is unavailable, stale, inconsistent or incomplete, the
system should reduce confidence, withhold unsupported recommendations
and avoid submitting orders.

------------------------------------------------------------------------

## 11. Suggested Core Backend Modules

The following is a suggested code-level decomposition of the
architecture:

``` text
backend/
├── app/
│   ├── api/
│   │   ├── routes/
│   │   └── websocket/
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   └── logging.py
│   ├── data_sources/
│   │   ├── news/
│   │   ├── social/
│   │   ├── sec_edgar/
│   │   ├── broker/
│   │   └── exchange/
│   ├── agents/
│   │   ├── news_agent/
│   │   ├── quants_tech_agent/
│   │   ├── hypothesis_agent/
│   │   └── devil_advocate_risk/
│   ├── hypothesis_testing/
│   │   ├── generation/
│   │   ├── simulation/
│   │   └── evaluation/
│   ├── analysis/
│   │   ├── indicators/
│   │   ├── market_structure/
│   │   └── regime/
│   ├── knowledge_synthesis/
│   │   ├── compilation/
│   │   ├── insights/
│   │   └── output/
│   ├── rag/
│   │   ├── ingestion/
│   │   ├── retrieval/
│   │   └── indexing/
│   ├── trading/
│   │   ├── staging/
│   │   ├── risk/
│   │   ├── approvals/
│   │   └── execution/
│   ├── outputs/
│   │   ├── dashboard/
│   │   ├── decision_memos/
│   │   ├── notifications/
│   │   └── chatbot_context/
│   ├── database/
│   ├── workers/
│   └── main.py
├── tests/
├── migrations/
├── docs/
├── scripts/
├── .env.example
├── Dockerfile
├── docker-compose.yml
└── README.md
```

This is a logical starting structure. The implementation may adjust file
boundaries while preserving the responsibilities and data flow described
in this document.

------------------------------------------------------------------------

## 12. Key Data Contracts

Use versioned, validated schemas for communication between components.

### Agent evidence record

``` json
{
  "evidence_id": "uuid",
  "producer": "news_agent",
  "evidence_type": "news | filing | market_observation | calculation | simulation | risk_assessment",
  "instrument": "optional-symbol",
  "observed_at": "ISO-8601 timestamp",
  "source": {
    "name": "provider-or-publisher",
    "url": "source-url"
  },
  "summary": "Concise description",
  "facts": [],
  "claims": [],
  "limitations": [],
  "data_quality": "verified | partial | stale | unavailable"
}
```

### Hypothesis record

``` json
{
  "hypothesis_id": "uuid",
  "instrument": "symbol",
  "timeframe": "15m",
  "statement": "Testable market hypothesis",
  "supporting_evidence_ids": [],
  "invalidation_conditions": [],
  "test_specification": {},
  "status": "proposed | testing | supported | weakened | inconclusive | rejected",
  "created_at": "ISO-8601 timestamp"
}
```

### Synthesis record

``` json
{
  "synthesis_id": "uuid",
  "instrument": "symbol",
  "as_of": "ISO-8601 timestamp",
  "current_situation": {},
  "news_and_filings": [],
  "quantitative_analysis": {},
  "hypotheses_and_simulations": [],
  "risk_panel": {},
  "opposing_viewpoints": [],
  "insights": [],
  "possible_actions": [],
  "invalidation_conditions": [],
  "evidence_ids": [],
  "data_quality": "verified | partial | stale | unavailable",
  "human_review_required": true
}
```

These are illustrative contracts. Implement strict Pydantic validation,
schema versioning and database persistence. Do not use the examples as
fabricated market data.

------------------------------------------------------------------------

## 13. Architecture Boundary and Implementation Notes

The revised diagram defines the system's major logical components and
their relationships. It does not prescribe a specific vendor, model,
broker, news API, database, deployment platform or exact scheduling
frequency.

Those choices should be implemented behind provider interfaces and
configuration so that integrations can be changed without redesigning
the core architecture.

The following details are implementation-level interpretations rather
than explicit labels in the diagram: - Persisted evidence and decision
records. - Source provenance and data-quality metadata. - Deterministic
risk validation. - Human approval before live execution. - API and
WebSocket contracts for the future dashboard. - RAG retrieval over the
synthesized decision context.

These additions make the depicted workflow testable, auditable and safe
to operate while preserving its central design.

------------------------------------------------------------------------

## 14. Architecture Summary

MARKETMIND AI follows an evidence-to-decision pipeline:

**External Data Sources** provide market, news, social and filing
information.

**AI Agent Workers** transform that information into structured news and
quantitative/technical analysis.

**Hypothesis Testing** lets the system generate, simulate, evaluate and
refine market hypotheses through a deterministic testing loop.

**Devil's Advocate & Risk Panel** challenges the thesis, analyzes risk
and supplies opposing viewpoints.

**Knowledge Synthesis Engine** compiles all evidence and generates
coherent current, future-oriented and action-oriented insights.

**Integrated Dashboard View** exposes the consolidated intelligence
through the dashboard, live-trade staging, final decision memos, alerts
and chatbot RAG context.

The intended result is not an agent that blindly predicts prices or
issues automatic buy/sell commands. It is a system that gathers
evidence, tests hypotheses, challenges its own conclusions, communicates
uncertainty and supports disciplined, human-controlled trading
decisions.
