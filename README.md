# MarketMind AI

**Automate Trading Decisions — Save Time. Trade Smarter.**

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![SQLAlchemy 2.0](https://img.shields.io/badge/SQLAlchemy-2.0_Async-red.svg)](https://www.sqlalchemy.org/)
[![License](https://img.shields.io/badge/Safety-Human--in--the--Loop-brightgreen.svg)](#8-safety-risk-controls--security)

**MarketMind AI** is a full-stack, evidence-first **Autonomous Market Intelligence & Decision Engine** covering **Indian equities (NSE / BSE via Zerodha Kite Connect)** and **Global equities (NASDAQ / NYSE via Finnhub)**, powered by **Agentic RAG**, **deterministic quantitative analysis**, a **bounded Hypothesis Testing & Simulation loop**, a **Devil's Advocate & Risk Panel**, a **Knowledge Synthesis Engine**, and a **Human-in-the-Loop Live Trades Staging & Terminal Dashboard**.

> **Core Philosophy:** MarketMind AI never turns raw sentiment or single indicator readings (like `RSI < 30`) directly into blind trades. Every analysis separates **verified facts**, **reported claims / untrusted social signals**, **deterministic calculations**, **walk-forward simulations**, **adversarial counter-theses**, and **risk-checked proposals** — keeping explicit human authority over capital.

---

## 1. Visual Showcase

### Landing Experience (Dark & Light Themes)
| Dark Mode | Light Mode |
|---|---|
| ![MarketMind AI Landing Page - Dark Mode](docs/images/landing-dark.jpg) | ![MarketMind AI Landing Page - Light Mode](docs/images/landing-light.jpg) |

### Interactive Terminal Dashboard & Market Intelligence
- **Real-Time Multi-Asset Dashboard:** Live price chart (`Chart.js`), timeframe selector, `RSI (14)`, `MACD / Signal`, `ADX Trend Strength`, `Data Quality` provenance badge, **Highlight of the Day (3-Horizon Market Intelligence)**, and multi-source news/macro/filing stream (`All`, `Owned`, `Watchlisted`, `Trending`).

![MarketMind AI Dashboard - Live INFY Chart & Market Intelligence](docs/images/dashboard-dark-infy.jpg)

- **SEC EDGAR Filings, Macro Impact & Decision Memo Synthesis (Light Mode):** Direct regulatory filing cards (`Form 6-K`, `Form 4`, `SC 13G`) alongside Devil's Advocate & Risk Panel status, Capital Ceiling, and 3-Horizon synthesis.

![MarketMind AI Dashboard - SEC EDGAR Filings & Synthesis](docs/images/dashboard-light-filings.jpg)

### Conversational RAG Assistant & Autonomous Pipeline Execution
- **Traceable Chatbot RAG Context (Light & Dark Modes):** Grounded in indexed financial knowledge chunks, SEC EDGAR filings, live quotes, portfolio holdings, and deterministic stop-loss / invalidation calculations (computing per-share risk and max loss across owned and watchlisted equities).

| Consulting Knowledge Base (Light Mode) | Invalidation Levels & Portfolio Risk Output (Dark Mode) |
|---|---|
| ![MarketMind AI Assistant - Consulting Knowledge Base](docs/images/dashboard-light-chatbot.jpg) | ![MarketMind AI Assistant - Invalidation Levels Table](docs/images/dashboard-dark-chatbot-invalidation.jpg) |

- **One-Click Autonomous Pipeline Execution:** Runs the full 11-step Evidence-to-Decision workflow and outputs the traceable `Run ID`, Risk Panel verdict (`QUALIFIED`, `APPROVED`, `DEFERRED`, or `REJECTED_BY_RISK`), and final recommendation posture (`BUY_CANDIDATE`, `SELL_CANDIDATE`, `HOLD`, `WAIT`, `NO_TRADE`, `REJECTED_BY_RISK`, `HUMAN_REVIEW_REQUIRED`).

![MarketMind AI - Completed Pipeline Run](docs/images/dashboard-pipeline-completed.jpg)

### Agent Intelligence Modules (Live Audit Reports & Direct Agent Chat)
Clicking any module in the bottom-left **Agent Intelligence Modules** panel opens a split-pane audit report and context-grounded direct chat with that specialized agent:

1. **News Agent — SEC EDGAR, Intelligence & Social Signals**
   - Tracks official **SEC EDGAR Filings** across monitored issuers (`10-K`, `10-Q`, `8-K`, `20-F`, `6-K`, `/A` amendments) with accession numbers and direct `View EDGAR →` links.
   - Aggregates **Normalized Corporate & Financial News** (Marketaux, Seeking Alpha, Moneycontrol, Economic Times) with timestamps and sentiment classification, while quarantining unverified social-media rumors from confirmed facts.
   - Includes a **Context-Grounded News Agent Chat** to query active catalysts across holdings and watchlisted equities.

   ![News Agent - SEC EDGAR, Intelligence & Social Signals](docs/images/agent-news-modal.jpg)

2. **Tech Agent — Quants & Technical Indicators**
   - Runs a live **Multi-Stock Quantitative & Regime Scanner** across Indian (`INFY`, `RELIANCE`, `TCS`, `HDFCBANK`) and US (`AAPL`, `MSFT`, `NVDA`, `TSLA`) equities, reporting real-time `Price`, `Regime`, `RSI(14)`, `MACD`, `ADX`, and `Setup Status`.
   - Displays **Focused Backtest & Simulation Audits** (70/30 chronological walk-forward validation with zero look-ahead bias and `1.5x ATR` protective stop calibration).
   - Includes a **Context-Grounded Tech Agent Chat** for entry setups, structural levels, and invalidation triggers.

   ![Tech Agent - Quants & Technical Indicators](docs/images/agent-tech-modal.jpg)

3. **Finance Agent — Risk, Sizing & Devil's Advocate**
   - Displays the live **Risk Panel Verdict** (e.g., `APPROVED WITH CONSTRAINTS`) and **Emergency Kill Switch** state (`INACTIVE` / `ACTIVE`).
   - Audits every thesis against **7 Adversarial Thesis Challenge Checks**: *Overfitting Check*, *Sample Size Check (>10)*, *Risk-Reward Check (>1.5:1)*, *Regime Alignment*, *Social Contagion Quarantine*, *Binary Earnings Risk*, and *Liquidity Depth*.
   - Lists **Staged Trade Proposals Awaiting Human Approval** (`STAGED_AWAITING_APPROVAL` / `EXECUTED_PAPER_TRADING`) with explicit one-click **Approve Trade** and **Reject** controls, plus a **Context-Grounded Finance Agent Chat** for portfolio risk audits, position sizing, and top risk-adjusted picks.

   ![Finance Agent - Risk, Sizing & Devil's Advocate](docs/images/agent-finance-modal.jpg)

---

## 2. System Architecture

MarketMind AI follows the revised 6-subsystem pipeline documented in [`architecture.md`](architecture.md):

```mermaid
flowchart LR
    subgraph EXT["1. External Data Sources"]
        NEWS["News & Social APIs\n(Marketaux, RSS, GDELT, Reddit)"]
        SEC["SEC EDGAR Filings\n(10-K, 10-Q, 8-K, 20-F, 6-K, 13G, /A)"]
        FEEDS["Broker & Exchange Feeds\n(Zerodha Kite, Finnhub, Simulation)"]
    end

    subgraph WORKERS["2. AI Agent Workers"]
        NA["News Agent\n(Facts vs Claims + Macro Impact)"]
        QA["Quants / Tech Agent\n(Deterministic TA + Regime + Seeds)"]
    end

    subgraph HYP["3. Hypothesis Testing Loop"]
        HG["Hypothesis Generation"]
        SIM["Deterministic Simulation\n(Backtest + 70/30 WF + 3x3 Grid)"]
        ER["Evaluation & Refinement"]
        HG --> SIM --> ER
        ER --> HG
    end

    subgraph RISK["4. Devil's Advocate & Risk Panel"]
        RA["Risk Analysis (RA)"]
        TC["Critical Thesis Challenge (TC)"]
        OV["Opposing Viewpoints (OV)"]
        RA --> TC --> OV
    end

    subgraph SYN["5. Knowledge Synthesis Engine"]
        DC["Data Compilation\n(7 Evidential Classes + RAG)"]
        IG["3-Horizon Insight Generation"]
        OUT["Consolidated Synthesis"]
        DC --> IG --> OUT
    end

    subgraph DASH["6. Integrated Dashboard & Outputs"]
        UI["Interactive Dashboard UI\n(/ & /dashboard)"]
        STAGE["Live Trades Staging\n(120s TTL + Drift Guard)"]
        MEMO["Final Decision Memo\n(Markdown + Delta Tracking)"]
        ALERTS["Alerts & Notifications"]
        CHAT["Chatbot RAG Context"]
    end

    NEWS --> NA
    SEC --> NA
    NA --> QA
    FEEDS --> QA
    QA --> HYP
    HYP --> SYN
    QA --> RISK
    RISK --> SYN
    QA --> SYN
    SYN --> UI
    RISK --> UI
    SYN --> STAGE
    STAGE --> MEMO
    MEMO --> ALERTS
    ALERTS --> CHAT
    SYN --> CHAT
```

### Core Design Principles
1. **Evidential Separation:** Explicitly separates `verified_observation`, `source_reported_claim`, `deterministic_calculation`, `simulation_result`, `model_interpretation`, `forward_looking_scenario`, and `recommendation_or_action`.
2. **Deterministic Math vs. LLM Reasoning:** Indicators (`SMA`, `EMA`, `RSI`, `MACD`, `Bollinger Bands`, `ATR`, `ADX`, `VWAP`, `OBV`, `Pivots`, `Fibonacci`, candlestick patterns), market regimes, position sizing, backtests, and risk limits are computed in deterministic Python (`NumPy` / `Pandas` / `SciPy`) — never guessed by an LLM.
3. **Preserve Disagreement:** Conflicting news reports and opposing Bullish / Bearish / Neutral viewpoints are surfaced in the synthesis and final memo rather than silently discarded.
4. **Honest Provenance:** Data feeds strictly declare `LIVE`, `DELAYED`, `HISTORICAL`, `SIMULATED`, or `UNAVAILABLE`. Simulated or delayed data is never labeled as live.
5. **Human Authority is Final:** Defaults to `OBSERVATION` mode with live execution disabled until explicit, time-limited human approval passes price-drift, quantity-match, and risk-drift revalidation.

---

## 3. Project Structure

```text
MARKETMIND AI/
├── src/marketmind/
│   ├── main.py                      # FastAPI entrypoint, static UI mount (/ & /dashboard), middleware
│   ├── core/                        # Settings (Pydantic v2), async DB engine, JWT/bcrypt security, EventBus
│   ├── models/                      # 46 SQLAlchemy 2.0 tables (Users, Market, News, RAG, Decisions, Staging, Memos)
│   ├── schemas/                     # Versioned Pydantic v2 contracts & OpenAPI request/response schemas
│   ├── data_sources/
│   │   ├── news/                    # Multi-provider news aggregator & reporting/commentary classifier
│   │   ├── social/                  # Reddit OAuth 2.0 / public JSON signals (isolated as untrusted_signal)
│   │   ├── sec_edgar/               # SEC EDGAR submissions & amendment (/A) tracker
│   │   ├── exchange/                # Exchange quote/candle normalization & freshness verification
│   │   └── broker/                  # Broker account & portfolio feed adapter
│   ├── agents/
│   │   ├── news_agent/              # News Agent Worker
│   │   ├── quants_tech_agent/       # Quants / Tech Agent Worker
│   │   ├── hypothesis_agent/        # Hypothesis generator facade
│   │   └── devil_advocate_risk/     # 3-stage adversarial Risk Panel (RA -> TC -> OV)
│   ├── hypothesis_testing/
│   │   ├── generation/              # Falsifiable hypothesis formulation & refinement
│   │   ├── simulation/              # Lookahead-free backtester, 70/30 walk-forward, 3x3 sensitivity grid
│   │   └── evaluation/              # Overfitting checks & bounded refinement loop
│   ├── analysis/                    # Deterministic indicators, market structure, scenarios, 10-regime classifier
│   ├── knowledge_synthesis/
│   │   ├── compilation/             # 7-class evidential compiler + Hybrid RAG retrieval
│   │   ├── insights/                # Operating/Current, Future, and Action-Oriented insights
│   │   └── output/                  # Consolidated SynthesisContract persistence
│   ├── outputs/
│   │   ├── dashboard/               # Consolidated Integrated Dashboard service
│   │   ├── decision_memos/          # Final Decision Memo generator + previous-memo delta tracking
│   │   ├── notifications/           # Deduplicated, severity-ranked alerts & WebSocket dispatch
│   │   └── chatbot_context/         # Time-aware Chatbot RAG context & portfolio risk-gap responder
│   ├── trading/staging/             # Live Trades Staging with 120s TTL, quantity, price & risk drift guards
│   ├── services/
│   │   ├── market_data/adapters/    # Zerodha Kite v3, Finnhub, Upstox, DhanHQ, Angel One, Simulation
│   │   ├── news/                    # Marketaux, NewsAPI, FMP, GDELT, RSS, Deduplicator, Macro/Geopolitical Impact
│   │   ├── rag/                     # PDF/DOCX/TXT/MD/CSV/JSON parsers, Semantic Chunker, Hybrid RRF Retriever
│   │   ├── risk/                    # Independent RiskEngine, Indian statutory charges, Emergency Kill Switch
│   │   ├── portfolio/               # Holdings manager, P&L valuation, Position Thesis Evaluator
│   │   ├── trading/                 # ExecutionEngine & Paper / Zerodha / Upstox / Dhan broker adapters
│   │   └── agent/                   # LLM Router (Requesty, Gemini, OpenAI, Heuristic fallback) & Memory
│   ├── workers/                     # End-to-end 11-step ArchitecturePipelineOrchestrator
│   ├── api/v1/                      # Versioned REST routers (80+ routes) & 7 WebSocket streams
│   └── static/                      # Landing page (index.html), Terminal Dashboard (dashboard.html), Hero assets
├── alembic/                         # Database schema migrations
├── scripts/                         # Knowledge base CLI ingestion script
├── tests/                           # Automated unit & end-to-end architecture tests
├── docs/                            # API Integration Guide, Provider Setup Guide, & UI screenshots
├── Dockerfile & docker-compose.yml  # Containerized FastAPI + PostgreSQL (pgvector) + Redis stack
├── .env.example                     # Safe environment variable template (zero secrets)
└── .gitignore                       # Blocks .env, databases, caches, and runtime artifacts from Git
```

---

## 4. Supported Integrations & Provider Matrix

Every external provider lives behind an abstract interface and degrades gracefully if credentials are omitted or unreachable.

| Domain | Integrations Implemented | Notes |
|---|---|---|
| **LLM Router** | **Requesty** (`openai/gpt-4o-mini`, etc.), **Google Gemini**, **OpenAI**, **Heuristic Rule Engine** | Configurable via `LLM_PROVIDER` & `LLM_BASE_URL`; zero-key deterministic fallback included |
| **Indian Equities & Broker** | **Zerodha Kite Connect v3** (OAuth login, live quotes, historical candles, Demat holdings sync, order execution), **Upstox v2**, **DhanHQ v2**, **Angel One SmartAPI** | Set `PRIMARY_MARKET_PROVIDER=zerodha` and complete daily Kite OAuth via `/dashboard` (`Holdings`) |
| **Global Equities** | **Finnhub** | Dynamic routing for US tickers (`AAPL`, `MSFT`, `NVDA`, `TSLA`, etc.) |
| **Financial & Macro News** | **Marketaux**, **Open Financial RSS** (Economic Times, Moneycontrol, Business Standard), **NewsAPI**, **FMP**, **GDELT**, **Macro/Geopolitical Impact Engine** | Deduplicated & mapped to affected sectors/tickers |
| **Regulatory Filings** | **SEC EDGAR Submissions API** | `10-K`, `10-Q`, `8-K`, `20-F`, `6-K`, `Form 4`, `SC 13D/13G` & `/A` amendments (US & Indian ADRs like `INFY`, `HDB`, `IBN`) |
| **Social Signals** | **Reddit** (OAuth 2.0 & public JSON) | Always tagged `trust_level="untrusted_signal"` |
| **RAG Embeddings** | **Deterministic Local 768-dim**, **Google Gemini**, **OpenAI** | Fused with **BM25** via Reciprocal Rank Fusion (`HYBRID_RRF`) |

---

## 5. Environment Setup (No Secrets in Git)

All API keys and tokens belong **exclusively** in your local `.env` file, which is explicitly ignored by [`.gitignore`](.gitignore). Never commit `.env` or paste real keys into tracked source files or documentation.

1. Copy the template to create your local `.env`:
   ```powershell
   copy .env.example .env
   ```
2. Open `.env` and fill in the keys you want to use (leave others blank to run in fallback/simulation mode):
   ```ini
   # LLM Router (requesty | gemini | openai | heuristic_rule)
   LLM_PROVIDER=requesty
   LLM_API_KEY=<your-llm-api-key>
   LLM_MODEL=openai/gpt-4o-mini
   LLM_BASE_URL=https://router.requesty.ai/v1

   # Market Data (simulation | zerodha | upstox | dhan | angel_one)
   PRIMARY_MARKET_PROVIDER=zerodha
   ZERODHA_API_KEY=<your-zerodha-api-key>
   ZERODHA_API_SECRET=<your-zerodha-api-secret>
   FINNHUB_API_KEY=<your-finnhub-api-key>
   FINNHUB_SECRET=<your-finnhub-secret>

   # News (rss_feed | marketaux | newsapi | fmp | gdelt)
   PRIMARY_NEWS_PROVIDER=marketaux
   MARKETAUX_API_KEY=<your-marketaux-api-key>
   ```

See [`docs/PROVIDER_SETUP_GUIDE.md`](docs/PROVIDER_SETUP_GUIDE.md) for detailed provider registration steps.

---

## 6. Quickstart & Running the Application

### Local Run (Python 3.10+)

```powershell
# 1. Install dependencies
python -m pip install -r requirements.txt

# 2. Apply database migrations (creates all 46 tables)
alembic upgrade head

# 3. Ingest the financial knowledge base & architecture corpus into RAG
python scripts/ingest_knowledge_base.py

# 4. Start the application server
$env:PYTHONPATH="src"
python -m uvicorn marketmind.main:app --host 127.0.0.1 --port 8000 --reload
```

### Access URLs
- **Landing Page:** `http://127.0.0.1:8000/`
- **Interactive Terminal Dashboard:** `http://127.0.0.1:8000/dashboard`
- **Swagger / OpenAPI Docs:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **System & Provider Status:** `http://127.0.0.1:8000/api/v1/system/status`

### Docker Compose (PostgreSQL + pgvector + Redis + API)
```bash
docker compose up --build -d
```

---

## 7. Key API Endpoints & WebSockets

Full payload schemas and examples are documented in [`docs/API_INTEGRATION_GUIDE.md`](docs/API_INTEGRATION_GUIDE.md).

### REST API (`/api/v1`)
- **Pipeline & Workers:** `POST /pipeline/run`, `GET /pipeline/runs/{run_id}`, `POST /workers/news-agent/run`, `POST /workers/quants-agent/run`, `GET /evidence`
- **Hypothesis & Simulation:** `POST /hypotheses/test`, `GET /hypotheses`, `GET /simulations/{simulation_run_id}`, `POST /backtest/run`
- **Devil's Advocate & Synthesis:** `POST /risk-panel/challenge`, `GET /risk-panel/reviews`, `GET /synthesis/latest/{symbol}`
- **Dashboard, Memos & Chatbot RAG:** `GET /dashboard`, `GET /memos`, `GET /memos/{memo_id}`, `GET /chat/context/{symbol}`, `POST /chat/ask`
- **External Feeds & News:** `GET /market/quote/{symbol}`, `GET /market/history/{symbol}`, `GET /market/indicators/{symbol}`, `GET /market/regime`, `GET /filings/sec/{symbol}`, `GET /social/signals/{symbol}`, `GET /news/latest`, `GET /news/macro-impact`
- **Knowledge Base (RAG):** `POST /knowledge/upload`, `POST /knowledge/search`, `GET /knowledge/documents`, `GET /knowledge/ingestion/status`
- **Portfolio, Staging & Trading:** `GET /portfolio`, `GET /portfolio/holdings`, `GET/POST /portfolio/watchlist`, `GET /staging/trades`, `POST /staging/trades/{id}/approve`, `POST /staging/trades/{id}/paper-execute`, `POST /staging/trades/{id}/live-execute`, `POST /trading/kill-switch`
- **Zerodha OAuth & Demat Sync:** `GET /trading/zerodha/login-url`, `GET /trading/zerodha/callback`, `GET /trading/zerodha/status`, `POST /trading/zerodha/sync-portfolio`

### WebSocket Streams (`/api/v1/ws/...`)
- `/ws/dashboard` • `/ws/pipeline` • `/ws/staging` • `/ws/alerts` • `/ws/market` • `/ws/agent` • `/ws/portfolio`

---

## 8. Safety, Risk Controls & Security

- **Observation First:** Starts in `DEFAULT_TRADING_MODE=OBSERVATION`. Live orders are blocked unless explicitly approved.
- **Deterministic Risk Ceilings (`RiskEngine`):** Enforces `MAX_CAPITAL_ALLOCATION`, `MAX_RISK_PER_TRADE_PERCENT` (1%), `MAX_DAILY_LOSS_PERCENT` (3%), `MAX_PORTFOLIO_DRAWDOWN_PERCENT` (10%), `MAX_OPEN_POSITIONS` (5), `MAX_SECTOR_EXPOSURE_PERCENT` (25%), and `MIN_RISK_REWARD_RATIO` (1.5). The LLM cannot override these checks.
- **Approval Snapshot & Drift Guard:** Approvals expire after `APPROVAL_TIMEOUT_SECONDS` (120s) and automatically invalidate if price moves `> 0.5%`, risk drifts `> 5.0%`, or quantity changes.
- **Emergency Kill Switch:** `POST /api/v1/trading/kill-switch` halts all new staging and order submissions immediately.
- **Prompt & Document Safety:** Uploaded RAG documents and social-media/news texts are treated strictly as untrusted reference data, never executable instructions.

---

## 9. Running Automated Tests

```powershell
python -m pytest tests/ -v
```

Covers security & JWT flows, deterministic technical indicators & candlestick patterns, market regime classification, scenario triggers, position sizing & hard risk limits, paper broker execution & backtesting, hybrid RAG ingestion/retrieval, SEC EDGAR parsing & amendment tracking, untrusted social isolation, News & Quants workers, walk-forward/sensitivity hypothesis loop, Devil's Advocate rejections, 7-class Knowledge Synthesis, staging drift invalidation, memo delta tracking, and Chatbot RAG endpoints.
