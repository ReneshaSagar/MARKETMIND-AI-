# MARKETMIND AI — Provider Setup Guide

All external integrations sit behind clean interfaces in `src/marketmind/data_sources/` and `src/marketmind/services/`. Missing credentials never crash the backend; unconfigured or unreachable feeds report honest provenance (`SIMULATED`, `PARTIAL`, or `UNAVAILABLE`).

---

## 1. SEC EDGAR Filings (`data_sources/sec_edgar/`)
- **Endpoint:** `https://data.sec.gov/submissions/CIK{cik}.json`
- **Authentication:** No API key required, but SEC Fair Access rules **require** a descriptive `User-Agent` header (`AppName/Version (contact@email)`), rate-limited to `<= 10 req/s`.
- **Configuration (`.env`):**
  ```ini
  SEC_EDGAR_ENABLED=True
  SEC_EDGAR_BASE_URL=https://data.sec.gov
  SEC_EDGAR_USER_AGENT="MarketMindAI ResearchEngine/1.0 (your_name@yourdomain.com)"
  ```
- **Behavior:** Supports US issuers (`AAPL`, `MSFT`, `NVDA`, `TSLA`, etc.) and SEC-registered Indian ADR issuers (`INFY`, `HDFCBANK`/`HDB`, `ICICIBANK`/`IBN`, `WIPRO`/`WIT`, `DRREDDY`/`RDY`). Domestic-only non-SEC tickers return `unmapped_issuer` without fabricating filings.

---

## 2. News & Public Social Media Signals (`data_sources/news/`, `data_sources/social/`)
- **News Adapters:** Open Financial RSS Feeds (zero-key default), Marketaux (`MARKETAUX_API_KEY`), NewsAPI (`NEWSAPI_API_KEY`), Financial Modeling Prep (`FMP_API_KEY`), and GDELT.
- **Public Social Signals:** Uses public Reddit JSON search (`SOCIAL_REDDIT_USER_AGENT`) and optional StockTwits (`STOCKTWITS_ACCESS_TOKEN`). Every social post is tagged `trust_level="untrusted_signal"` and isolated from verified facts.

---

## 3. Broker & Exchange Feeds (`data_sources/exchange/`, `data_sources/broker/`)
- **Zerodha Kite Connect v3:** `ZERODHA_API_KEY`, `ZERODHA_API_SECRET`
- **Upstox API v2:** `UPSTOX_API_KEY`, `UPSTOX_API_SECRET`
- **DhanHQ API v2:** `DHAN_CLIENT_ID`, `DHAN_ACCESS_TOKEN`
- **Angel One SmartAPI:** `ANGEL_ONE_API_KEY`
- **Simulation Fallback:** Explicitly labeled `SIMULATED` (`data_quality="partial"`), never disguised as `LIVE`.

---

## 4. LLM & Embeddings
- **Google Gemini:** `LLM_PROVIDER=gemini`, `LLM_API_KEY=...`, `EMBEDDING_PROVIDER=gemini`
- **OpenAI:** `LLM_PROVIDER=openai`, `LLM_API_KEY=...`
- **Offline / Zero-Key Mode:** `HeuristicFinancialLLMProvider` + `DeterministicLocalEmbeddingProvider` (768-dim L2-normalized vectors + BM25 hybrid RRF).
