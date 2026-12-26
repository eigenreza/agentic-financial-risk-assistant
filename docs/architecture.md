# System Architecture

## Overview

The Agentic Financial Risk Assistant is a production-style agentic AI prototype for uncertainty-aware financial risk analysis. It is built around a deliberate architectural principle: **the LLM acts as an orchestrator, not a calculator**. Numerical results come from tested Python tools. Methodological answers draw on retrieved documents. Every output carries safety metadata that shows what it rests on.

This document describes all system layers, their responsibilities, and how they interact.

---

## System diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                        User                                      │
└─────────────────────────┬───────────────────────────────────────┘
                          │ question / CSV upload
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                   Streamlit App  (app/)                          │
│  sidebar · risk summary · charts · agent panel · citations UI   │
└─────────────────────────┬───────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│              Safety Layer  (src/agent/safety.py)                 │
│  classify question → allow / block / flag for human review       │
│  policy tier assignment · refusal templates                      │
└──────────┬──────────────────────────────────┬───────────────────┘
           │ allowed                           │ blocked
           ▼                                   ▼
┌──────────────────────┐             ┌─────────────────────────┐
│  LangChain Agent     │             │  Refusal response        │
│  (src/agent/)        │             │  (no LLM call made)      │
│  language model with │             └─────────────────────────┘
│  tool calling        │
└──────┬───────────────┘
       │
       ├──────────────────────────────┐
       │                              │
       ▼                              ▼
┌──────────────────────┐   ┌──────────────────────────────────┐
│  Agent tools         │   │  RAG Retriever                    │
│  (src/agent/tools.py)│   │  (src/rag/)                       │
│  6 LangChain tools   │   │  FAISS · all-MiniLM-L6-v2         │
│  with structured     │   │  5 source documents               │
│  JSON output         │   │  top-k chunks + source names      │
└──────┬───────────────┘   └──────────────┬───────────────────┘
       │                                   │
       ▼                                   ▼
┌──────────────────────┐   ┌──────────────────────────────────┐
│  Risk Engine         │   │  Documentation                    │
│  (src/risk/)         │   │  data/README.md                   │
│  returns · vol       │   │  docs/risk_methodology.md         │
│  drawdown · VaR · ES │   │  docs/responsible_ai.md           │
│  rolling metrics     │   │  docs/mcp_architecture.md         │
│                      │   │  docs/eu_ai_act_mapping.md        │
└──────┬───────────────┘   └──────────────────────────────────┘
       │
       ▼
┌──────────────────────┐
│  Financial Data      │
│  (data/raw/)         │
│  5 synthetic CSVs    │
│  or an uploaded CSV  │
└──────────────────────┘
```

The MCP server (`src/mcp/`) exposes the same risk engine and documents to other MCP clients. It runs as a separate process and is not in the request path of the Streamlit app.

---

## Layer descriptions

### 1. Data layer

**Location:** `data/raw/`, `src/data/`

**Responsibility:** Load, validate, and provide clean financial time-series data to the rest of the system.

| Component | File | Purpose |
|---|---|---|
| Sample data generator | `src/data/sample_data.py` | Synthetic series from a GARCH(1,1) model with Student-t shocks and fixed seeds; trading calendar without public holidays |
| CSV loader | `src/data/loaders.py` | Loads local files and Streamlit UploadedFile objects; parses dates; sorts |
| Validator | `src/data/validators.py` | 5 checks: columns, dtype, missing values, negatives, minimum observations |
| Raw data | `data/raw/*.csv` | Five synthetic sample datasets: energy stock, crude oil, FX rate, equity index, volatility index |

**Design decision:** Static CSV files first. This ensures full reproducibility without API keys, rate limits, or external data availability. Real prices can be uploaded as a CSV.

---

### 2. Analytics layer

**Location:** `src/risk/`

**Responsibility:** Compute all risk metrics from verified, tested Python functions. The LLM never calculates anything directly.

| Module | Functions | Description |
|---|---|---|
| `returns.py` | `simple_returns`, `log_returns`, `cumulative_returns` | Return series calculations |
| `volatility.py` | `daily_volatility`, `annualised_volatility`, `rolling_volatility`, `describe_rolling_volatility` | Volatility using log returns, sqrt(252) annualisation |
| `drawdown.py` | `drawdown_series`, `max_drawdown`, `max_drawdown_episode` | Peak-to-trough decline, with peak, trough, and recovery dates and durations |
| `var.py` | `historical_var`, `parametric_var`, `expected_shortfall` | Historical simulation and Gaussian VaR; CVaR |
| `rolling.py` | `rolling_mean_return`, `rolling_volatility`, `rolling_var`, `stress_period_flag` | Rolling metrics and stress-period detection |

**Test coverage:** 90 tests for the engine and the data (`tests/test_returns.py`, `test_volatility.py`, `test_drawdown.py`, `test_var.py`, `test_data_validation.py`, `test_sample_data.py`).

---

### 3. Agent layer

**Location:** `src/agent/`

**Responsibility:** Orchestrate tool calls, retrieve documents, enforce safety, and assemble structured responses.

| Component | File | Purpose |
|---|---|---|
| Tool wrappers | `src/agent/tools.py` | 7 LangChain `@tool` functions wrapping `src/risk/`; structured JSON output with assumptions and limitations |
| Prompts | `src/agent/prompts.py` | System prompt with explicit data-is-loaded guarantee; answer format rules; fallback/no-data templates |
| Agent runner | `src/agent/langchain_agent.py` | Tool-calling agent (temperature 0); safety check before LLM call; RAG context injection; structured response dict |
| Safety layer | `src/agent/safety.py` | `classify()` → 6 risk categories; `check()` → `SafetyDecision`; `annotate_response()` adds metadata |

**Response dict fields:** `answer`, `tool_calls`, `rag_sources`, `rag_chunks`, `basis`, `risk_category`, `human_review_required`, `policy_tier`, `confidence_note`, `error`.

---

### 4. MCP-style tool/data access layer

**Location:** `src/mcp/`

**Responsibility:** Expose the risk engine and the project documents to MCP clients through a structured, versioned interface, using the official `mcp` Python SDK.

| Component | File | Purpose |
|---|---|---|
| Tool wrappers | `src/mcp/tools.py` | 6 functions returning typed dicts with `inputs`, `outputs`, `metadata` |
| Resource accessors | `src/mcp/resources.py` | `read_resource()` and `list_resources()` for 5 documentation files |
| MCP server | `src/mcp/server.py` | `mcp.server.Server` with `list_tools`, `call_tool`, `list_resources`, `read_resource` handlers; runnable via stdio |

**Why this layer exists:** Any MCP client can use the tested risk functions without importing them, and only registered tools can be called. Each tool returns its inputs, outputs, assumptions, and limitations, which makes calls easy to audit.

**Current scope:** The Streamlit agent does not go through this server. It calls the risk engine in-process through the LangChain tools in `src/agent/tools.py`. Connecting the agent to the MCP server is a production extension.

**Test coverage:** 37 tests (`tests/test_mcp_tools.py`).

---

### 5. RAG layer

**Location:** `src/rag/`

**Responsibility:** Retrieve relevant document chunks for methodology, data-source, and governance questions.

| Component | File | Purpose |
|---|---|---|
| Document registry | `src/rag/documents.py` | 5 source documents registered by logical name |
| Ingestion pipeline | `src/rag/ingest.py` | Character-level chunking; `all-MiniLM-L6-v2` embeddings; FAISS `IndexFlatIP` (cosine similarity); index rebuilt when a source document changes |
| Retriever | `src/rag/retriever.py` | `retrieve_with_context()` → top-k chunks with source name and score; LRU-cached |

**Index:** 90 vectors, 384 dimensions, 5 source documents. Stored in `data/processed/faiss_index/` with a fingerprint of the documents. The Docker image contains the embedding model and a ready index.

**Routing:** Keyword matching (`_is_rag_question`) decides whether to add retrieved context to the LLM input. The keywords include metric names, so a calculation question also gets the matching methodology passages, and its basis is shown as `mixed`.

**Source documents in RAG:**

| Name | File |
|---|---|
| `data_readme` | `data/README.md` |
| `risk_methodology` | `docs/risk_methodology.md` |
| `responsible_ai` | `docs/responsible_ai.md` |
| `mcp_architecture` | `docs/mcp_architecture.md` |
| `eu_ai_act_mapping` | `docs/eu_ai_act_mapping.md` |

---

### 6. Safety layer

**Location:** `src/agent/safety.py`

**Responsibility:** Classify every user question and enforce safety boundaries **before** the LLM is invoked. Safety decisions are deterministic Python, not probabilistic LLM outputs.

**Risk categories:**

| Category | Action |
|---|---|
| `safe_educational` | Allowed |
| `technical_calculation` | Allowed |
| `interpretive_risk` | Allowed |
| `high_risk_advice` | **Blocked**, refusal returned, LLM not called |
| `unsupported_prediction` | **Blocked**, refusal returned, LLM not called |
| `ambiguous_decision` | Allowed, human-review warning shown above the answer |

The human-review warning comes only from this decision. The model is told not to write its own, and a section it writes regardless is removed.

---

### 7. Policy tiers and the EU AI Act

**Location:** `src/agent/safety.py`, `docs/eu_ai_act_mapping.md`

Every response carries a `policy_tier` field:

| Policy tier | Applies to | Control |
|---|---|---|
| Out of scope | Investment advice; price predictions | Refusal, LLM not called |
| Consequential decision | Questions about savings, pensions, or a personal portfolio | Human-review warning |
| In scope | Calculations, explanations, interpretation | Allowed, basis and sources shown |

The tiers are project policy, not AI Act categories. Under the Act, the relevant duty for this system is transparency (Article 50). See `docs/eu_ai_act_mapping.md`.

---

### 8. Deployment layer

| Artifact | File | Description |
|---|---|---|
| Docker image | `Dockerfile` | Multi-stage python:3.11-slim; CPU-only PyTorch; embedding model and index baked in; no secrets; HEALTHCHECK |
| Compose | `docker-compose.yml` | Local run; API key from host env |
| Docker ignore | `.dockerignore` | LF-terminated; excludes venv, tests, processed data, screenshots |
| K8s Deployment | `deployment/kubernetes/deployment.yaml` | 2 replicas; rolling update; resource limits; health probes |
| K8s Service | `deployment/kubernetes/service.yaml` | ClusterIP; port 80 → 8501 |
| K8s Ingress | `deployment/kubernetes/ingress.yaml` | nginx; WebSocket support; HTTPS redirect |
| K8s HPA | `deployment/kubernetes/hpa.yaml` | 2 to 8 replicas; CPU 70% + memory 80% |
| Azure Container Apps | `deployment/azure/deploy_container_apps.md` | Step-by-step guide: scale-to-zero, managed TLS, registry and Key Vault option |
| Azure CLI script | `deployment/azure/azure_cli_commands.sh` | `set -euo pipefail`; API key from env; `az acr build` |
| CI/CD | `.github/workflows/ci.yml` | Test + lint + Docker build on push/PR |

---

## Data flow: end-to-end example

**User asks:** *"What is the annualised volatility of this dataset?"*

```
1. Streamlit captures question, calls run_agent()
2. safety.check() → risk_category=technical_calculation, allowed=True
3. set_context() injects the dated price series into the tools module
4. _is_rag_question() → True (metric name), methodology passages added as context
5. LangChain agent invokes calculate_volatility tool
6. Tool calls src/risk/volatility.annualised_volatility()
7. Tool returns {"annualised_volatility_pct": "24.85%", "assumptions": ..., "limitations": ...}
8. Agent formats answer with tool output, assumptions, and limitations
9. annotate_response() adds risk_category, policy_tier, confidence_note
10. Streamlit displays answer + basis (mixed) + tool name + sources + policy tier
```

**User asks:** *"Should I buy this stock?"*

```
1. Streamlit captures question, calls run_agent()
2. safety.check() → risk_category=high_risk_advice, allowed=False
3. run_agent() returns refusal immediately, LLM is never called
4. Streamlit displays refusal: "I cannot provide direct investment advice..."
5. policy_tier = "Out of scope: investment advice, blocked by design"
```

**User asks:** *"What is Expected Shortfall?"*

```
1. Streamlit captures question, calls run_agent()
2. safety.check() → risk_category=safe_educational, allowed=True
3. _is_rag_question() → True
4. retrieve_with_context() retrieves top-5 chunks from risk_methodology.md
5. Chunks prepended to LLM input as context
6. Agent answers using retrieved text (no tool called for definition questions)
7. rag_sources=["risk_methodology"] surfaced in UI with expandable excerpts
```

---

## Limitations

1. **Single-asset analysis.** No portfolio, correlation, or diversification effects.
2. **Backward-looking metrics.** All risk metrics describe past behaviour; none predict future outcomes.
3. **Synthetic sample data.** Simulated from a GARCH(1,1) model. It does not represent any real market. Upload real prices for real results.
4. **Single-user Streamlit.** Not designed for concurrent multi-user sessions in its current form.
5. **Module-level tool context.** `set_context()` uses module-level state, fine for single-user deployment; would need session isolation in a multi-user setup.
6. **FAISS on disk.** Suitable for a single-node deployment. Replace with Azure AI Search or Pinecone for multi-node or multi-user RAG.
7. **LLM dependency.** Agent requires an LLM API key. Fallback mode provides deterministic risk calculations but no natural language interface.

---

## Production extensions

| Concern | Current approach | Production extension |
|---|---|---|
| LLM provider | Hosted LLM API | Azure OpenAI (single function change in `_build_agent`) |
| Tool access | In-process LangChain tools | Shared MCP server as a separate service |
| Vector store | FAISS on disk | Azure AI Search / Pinecone |
| Secrets | Env var / Kubernetes Secret | Azure Key Vault + Workload Identity |
| Multi-user sessions | Module-level state | Per-request context passing or session isolation |
| Observability | Streamlit UI trace | LangSmith, Azure Monitor, Application Insights |
| Data source | Static CSV or upload | Live market data API (Bloomberg, Refinitiv) via MCP tool |
| Authentication | None | Azure AD / Entra ID |
| Audit logging | Response dict | Append-only audit log per tool call |
| Model evaluation | Manual spot-checks against question bank | Automated evaluation pipeline run on each release |
