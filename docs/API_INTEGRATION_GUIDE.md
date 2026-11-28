# MARKETMIND AI — Frontend & API Integration Guide (Revised Architecture)

Aligned with [architecture.md](../architecture.md). Base prefix: `/api/v1`.

---

## 1. End-to-End Architecture Pipeline

### `POST /api/v1/pipeline/run`
Runs the complete 11-step Evidence-to-Decision flow (`External Sources → News Agent → Quants/Tech Agent → Hypothesis Loop → Devil's Advocate & Risk Panel → Knowledge Synthesis → Staging + Final Decision Memo + Alerts`).

```json
{
  "symbol": "INFY",
  "exchange": "NSE",
  "timeframe": "15m",
  "stage_candidate_trade": true,
  "max_hypothesis_iterations": 3
}
```
Returns `run_id`, `trace_id`, `news_agent`, `quants_tech_agent`, `hypothesis_testing`, `risk_panel`, `synthesis`, `staged_trade`, `decision_memo`, and `alerts_emitted`.

---

## 2. Subsystem REST Endpoints

### External Data Sources
- `GET /api/v1/filings/sec/{symbol}` — Fetch & parse SEC EDGAR filings (`10-K`, `10-Q`, `8-K`, `20-F`, `6-K`, `Form 4`, `/A` amendments). Unmapped non-SEC issuers fail safely without fabricated data.
- `GET /api/v1/filings/sec` — List persisted SEC filings.
- `GET /api/v1/social/signals/{symbol}` — Public social signals explicitly isolated with `trust_level: "untrusted_signal"`.
- `GET /api/v1/market/quote/{symbol}`, `GET /api/v1/market/history/{symbol}`, `GET /api/v1/news/latest`.

### AI Agent Workers & Persisted Evidence
- `POST /api/v1/workers/news-agent/run?symbol=INFY`
- `POST /api/v1/workers/quants-agent/run?symbol=INFY&exchange=NSE&timeframe=15m`
- `GET /api/v1/evidence?instrument=INFY&producer=news_agent`
- `GET /api/v1/evidence/{evidence_id}`

### Hypothesis Testing Loop & Deterministic Simulations
- `POST /api/v1/hypotheses/test?symbol=RELIANCE&timeframe=15m&max_iterations=3`
- `GET /api/v1/hypotheses?instrument=RELIANCE`
- `GET /api/v1/simulations/{simulation_run_id}` (includes benchmark comparison, 70/30 walk-forward evaluation, and 3x3 parameter sensitivity grid)

### Devil's Advocate & Risk Panel
- `POST /api/v1/risk-panel/challenge?symbol=RELIANCE&timeframe=15m`
- `GET /api/v1/risk-panel/reviews?instrument=RELIANCE`

### Knowledge Synthesis Engine
- `GET /api/v1/synthesis?instrument=INFY`
- `GET /api/v1/synthesis/latest/{symbol}`
- `GET /api/v1/synthesis/{synthesis_id}`

### Integrated Dashboard View & Downstream Outputs
- `GET /api/v1/dashboard?symbol=INFY` — Consolidated payload for the Integrated Dashboard View.
- `GET /api/v1/staging/trades` — List staged order proposals.
- `POST /api/v1/staging/trades/{staged_trade_id}/approve` — Explicit human approval tied to exact price & quantity snapshot.
- `POST /api/v1/staging/trades/{staged_trade_id}/reject` — Human rejection.
- `POST /api/v1/staging/trades/{staged_trade_id}/paper-execute` — Paper execution.
- `POST /api/v1/staging/trades/{staged_trade_id}/live-execute?broker_name=ZERODHA` — Live broker execution (revalidates expiry, price drift, quantity, and risk drift).
- `GET /api/v1/memos` & `GET /api/v1/memos/{memo_id}` — Final Decision Memos (Markdown + JSON + `changes_since_previous_memo`).
- `GET /api/v1/chat/context/{symbol}` & `POST /api/v1/chat/ask` — Time-aware Chatbot RAG Context.

---

## 3. WebSocket Real-Time Channels

- `ws://localhost:8000/api/v1/ws/dashboard` — Consolidated synthesis & dashboard updates
- `ws://localhost:8000/api/v1/ws/pipeline` — Stage-by-stage worker, hypothesis loop, and risk panel events
- `ws://localhost:8000/api/v1/ws/staging` — Live Trades Staging & approval status events
- `ws://localhost:8000/api/v1/ws/alerts` — Deduplicated, evidence-linked alerts
- `ws://localhost:8000/api/v1/ws/market` — Streaming market ticks
- `ws://localhost:8000/api/v1/ws/portfolio` — Portfolio & execution events
