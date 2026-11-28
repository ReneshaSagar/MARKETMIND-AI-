# MARKETMIND AI — System Backend
**Architecture:** Evidence-to-Decision Agentic Pipeline ([architecture.md](architecture.md))  
**Primary Flow:** `External Data Sources → AI Agent Workers → Hypothesis Testing + Devil's Advocate & Risk Panel → Knowledge Synthesis Engine → Integrated Dashboard View`

---

## 1. Architecture Overview

MARKETMIND AI is an auditable, evidence-first market-intelligence and decision-support backend. Rather than turning raw headlines or single indicators directly into buy/sell commands, it separates probabilistic reasoning from deterministic computation across **six major subsystems**:

1. **External Data Sources (`src/marketmind/data_sources/`)**
   - **News & Public Social Signals (`news/`, `social/`):** Normalizes multi-provider financial news, deduplicates syndicated stories, separates confirmed reporting from commentary/claims, and isolates public social-media posts under `trust_level="untrusted_signal"`.
   - **SEC EDGAR Filings (`sec_edgar/`):** Ingests official SEC EDGAR submissions (`10-K`, `10-Q`, `8-K`, `20-F`, `6-K`, `Form 4`, `SC 13D/13G`), tracks `/A` amendments against base accession numbers, and preserves raw filing facts separately from model interpretations.
   - **Broker & Exchange Feeds (`exchange/`, `broker/`):** Supplies normalized quotes, OHLCV candles, indices, and account context while strictly labeling `LIVE`, `DELAYED`, `HISTORICAL`, `SIMULATED`, or `UNAVAILABLE` provenance.
2. **AI Agent Workers (`src/marketmind/agents/`)**
   - **News Agent (`news_agent/`):** Consumes News, Social, and SEC EDGAR feeds to emit structured, source-linked `AgentEvidenceContract` records, corroborating/conflicting source maps, and separated facts vs claims. Never issues buy/sell instructions.
   - **Quants / Tech Agent (`quants_tech_agent/`):** Combines News Agent output with Exchange/Broker feeds, invokes deterministic indicator/structure/regime tools (`src/marketmind/analysis/`), evaluates news-to-price/volume alignment, and proposes testable candidate hypotheses.
3. **Hypothesis Testing Loop (`src/marketmind/hypothesis_testing/`)**
   - **Hypothesis Generation (`generation/`):** Formulates explicit, falsifiable hypotheses with supporting & invalidation conditions.
   - **Deterministic Simulation Engine (`simulation/`):** Executes lookahead-free event-driven backtests, Buy-and-Hold benchmark comparison, 70/30 chronological walk-forward evaluation, 3x3 parameter sensitivity grid analysis, and statutory cost/slippage sizing previews.
   - **Evaluation & Refinement (`evaluation/`):** Classifies hypotheses as `supported`, `weakened`, `inconclusive`, or `rejected`, records failed as well as supported hypotheses, flags overfitting/sensitivity, and runs a bounded refinement loop (`HG → SIM → ER → HG`).
4. **Devil's Advocate & Risk Panel (`src/marketmind/agents/devil_advocate_risk/`)**
   - Runs **Risk Analysis (`RA`) → Critical Thesis Challenge (`TC`, 7 adversarial checks) → Opposing Viewpoints (`OV`, Bullish / Bearish / Neutral)** with full authority to issue `APPROVED`, `QUALIFIED`, `DEFERRED`, or `REJECTED_BY_RISK`.
5. **Knowledge Synthesis Engine (`src/marketmind/knowledge_synthesis/`)**
   - **Data Compilation (`compilation/`):** Reconciles all upstream outputs + RAG financial knowledge, preserves conflicts, and partitions items into **7 distinct Evidential Status categories** (`verified_observation`, `source_reported_claim`, `deterministic_calculation`, `simulation_result`, `model_interpretation`, `forward_looking_scenario`, `recommendation_or_action`).
   - **Insight Generation (`insights/`):** Produces structured insights across `operating_current`, `future`, and `operating_action_oriented` horizons.
   - **Consolidated Output (`output/`):** Persists versioned `SynthesisContract` records.
6. **Integrated Dashboard View & Downstream Outputs (`src/marketmind/outputs/` & `src/marketmind/trading/staging/`)**
   - **Integrated Dashboard (`dashboard/`):** Consolidated market, worker, simulation, risk panel, synthesis, alert, staging, and provider-health view.
   - **Live Trades Staging (`trading/staging/`):** Risk-checked order staging area requiring explicit, time-limited human approval tied to exact order details; invalidates immediately on expiry or material price/quantity/risk drift. Defaults to `OBSERVATION` mode; live trading disabled by default.
   - **Final Decision Memo (`decision_memos/`):** Persistent Markdown + JSON memo tracking `BUY_CANDIDATE`, `SELL_CANDIDATE`, `HOLD`, `WAIT`, `NO_TRADE`, `REJECTED_BY_RISK`, or `HUMAN_REVIEW_REQUIRED` and computing `changes_since_previous_memo`.
   - **Alerts & Notifications (`notifications/`):** Deduplicated, severity-ranked alerts linked to `memo_id`, `synthesis_id`, and `evidence_ids`.
   - **Chatbot RAG Context (`chatbot_context/`):** Time-aware conversational RAG combining stored synthesis, decision memos, opposing viewpoints, simulation metrics, alerts, source evidence, and the indexed financial knowledge corpus.

---

## 2. Quickstart

```bash
# 1. Install dependencies
python -m pip install -r requirements.txt

# 2. Configure environment
copy .env.example .env

# 3. Apply Alembic database migrations (46 tables)
alembic upgrade head

# 4. Ingest the financial knowledge base + architecture corpus
python scripts/ingest_knowledge_base.py

# 5. Start FastAPI server
python -m uvicorn marketmind.main:app --host 0.0.0.0 --port 8000 --reload
```

- **Swagger UI:** `http://localhost:8000/docs`
- **OpenAPI Spec:** `http://localhost:8000/api/v1/openapi.json`

---

## 3. Running Automated Tests

```bash
python -m pytest tests/ -v
```
Runs both `tests/test_backend.py` and `tests/test_architecture_pipeline.py` covering deterministic indicators, SEC EDGAR parsing & amendment tracking, untrusted social isolation, News & Quants workers, walk-forward & sensitivity simulations, Devil's Advocate rejections, 7-class synthesis, staging drift invalidation, memo deltas, and Chatbot RAG context.
