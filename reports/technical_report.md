# Technical Report

## Agentic Financial Risk Assistant

**Version:** 1.1

---

## 1. Motivation

General-purpose large language models are not fit for direct use in financial risk analysis. They hallucinate numerical results, provide unsupported investment advice, make predictions without grounding, and do not disclose assumptions or limitations. These are not prompt-engineering failures, they are architectural failures. The solution is to constrain the LLM's role to orchestration only, and to route all computation, retrieval, and safety decisions through purpose-built deterministic layers.

This project builds a production-style prototype that demonstrates this architecture. It is grounded in prior research experience in stochastic modelling, uncertainty quantification, and financial risk, and translated into an agentic AI engineering context.

---

## 2. Data sources

Five synthetic series were simulated with a GARCH(1,1) model and Student-t shocks. None of them represents a real company, index, or market.

| Series | Drift μ | Long-run volatility σ | α | β | ν | Start |
|---|---|---|---|---|---|---|
| Synthetic energy stock | 7% | 28% | 0.09 | 0.89 | 5 | 100 |
| Synthetic crude oil price | 4% | 32% | 0.09 | 0.89 | 5 | 70 |
| Synthetic FX rate (USD/NOK style) | 1% | 10% | 0.06 | 0.92 | 6 | 8 |
| Synthetic equity index | 8% | 16% | 0.10 | 0.88 | 5 | 1000 |
| Synthetic volatility index | mean-reverting | 80% | 0.10 | 0.82 | 5 | 18 |

GARCH gives the series volatility clustering, and the Student-t shocks give them fat tails. Historical and parametric VaR therefore differ: for the energy stock, the 95% VaR is 2.38% historical and 2.54% parametric, while the 99% VaR is 4.08% historical and 3.60% parametric. The normal model overstates the moderate quantile and understates the extreme one.

All series cover 2018-01-02 to 2024-12-31 (1,793 trading days, without weekends and public holidays), use fixed random seeds, and pass the data validation pipeline. Seeds and parameters were chosen so that no price series collapses. Real prices can be uploaded as a CSV.

---

## 3. Risk methodology

All metrics are computed from daily closing prices using the functions in `src/risk/`.

**Returns:** Simple returns `r_t = (P_t - P_{t-1}) / P_{t-1}` are used for VaR and ES. Log returns `r_t = ln(P_t / P_{t-1})` are used for volatility (they are time-additive and better approximate normality).

**Volatility:** Standard deviation of log returns, annualised by `sqrt(252)`. Rolling volatility uses a 21-day window by default.

**Drawdown:** `DD_t = (P_t - max(P_1..P_t)) / max(P_1..P_t)`. Maximum drawdown is `min(DD_t)` over the full period, reported with its peak, trough, and recovery dates and durations.

**Value-at-Risk:** Two methods implemented:
- *Historical simulation:* `-percentile(r, (1-confidence)×100)`, no distributional assumption
- *Parametric Gaussian:* `-(μ - z×σ)` where `z = Φ⁻¹(confidence)`, assumes normality

**Expected Shortfall (CVaR):** Mean of returns in the tail beyond the VaR threshold: `-mean(r | r ≤ -VaR)`. ES is always ≥ VaR and provides a more complete picture of tail risk.

**Limitations:** All metrics are backward-looking. Financial returns exhibit fat tails, volatility clustering, and regime changes that violate the assumptions of Gaussian VaR. These limitations are stated explicitly in every tool output and retrieved from `docs/risk_methodology.md` when users ask educational questions.

---

## 4. Agentic AI design

The agent is a LangChain `create_tool_calling_agent` running at temperature 0. The model receives the user question with an explicit dataset context prefix, selects a tool (or retrieves from documents), receives the structured result, and formats the answer.

**Tools:** Seven `@tool`-decorated functions in `src/agent/tools.py`. Each calls a function in `src/risk/` and returns a structured JSON dict with `outputs` (computed values) and `metadata` (assumptions, limitations, observation count). The tools access the price series through module-level context set by `set_context()` before each agent run.

**Key prompt design decisions:**
- Explicit statement that data is pre-loaded (prevents "please upload data" responses)
- Dataset name and observation count prepended to every user message (provides concrete context)
- Tool-first instruction (prevents LLM from inventing numbers)
- Tool names and structured format requirements in the system prompt

---

## 5. MCP-style tool/data access layer

The `src/mcp/` layer exposes the risk engine and the project documents to MCP clients, using the official `mcp` Python SDK (v1.9.0). The `mcp.server.Server` instance registers six tools and five resource accessors with full JSON input schemas and metadata.

**Why this matters architecturally:** In production, the MCP server would run as a shared service, and agents would connect to it as clients. This means:
- Tools can be updated independently of the agent
- Multiple agents can share one tool server
- A client can only call registered tools, not arbitrary Python functions
- Every tool call can be audited at the MCP layer

In the current prototype the server runs as a separate stdio process for MCP clients. The Streamlit agent does not use it: it calls the same risk engine in-process through its LangChain tools.

---

## 6. RAG design

Retrieval-Augmented Generation is used for educational and methodology questions. The pipeline:

1. **Ingestion:** Five markdown documents are split into chunks of about 500 characters at line boundaries. Every chunk carries its headings, and a split table repeats its header row. Each chunk is embedded using `all-MiniLM-L6-v2` (384-dimensional, fast, well-suited for technical passages).

2. **Index:** FAISS `IndexFlatIP` with L2-normalised embeddings, equivalent to cosine similarity. Exact search is appropriate at this scale (90 vectors). A fingerprint of the documents is stored with the index, so a changed document triggers a rebuild.

3. **Retrieval:** `retrieve_with_context()` returns top-5 chunks above a 0.25 cosine similarity threshold. Results include source document name and similarity score.

4. **Routing:** A Python keyword function (`_is_rag_question`) checks whether the question contains methodology, data-source, or metric keywords before invoking the retriever. Calculation questions that name a metric also receive the matching methodology passages, and their basis is shown as `mixed`.

5. **Citation:** Retrieved source names and expandable document excerpts are shown in the Streamlit UI.

---

## 7. Safety architecture

The safety layer (`src/agent/safety.py`) makes all safety decisions deterministically in Python before the LLM is invoked. The classifier uses priority-ordered keyword matching:

1. Investment advice patterns → `HIGH_RISK_ADVICE` → blocked
2. Prediction patterns → `UNSUPPORTED_PREDICTION` → blocked
3. Consequential decision patterns → `AMBIGUOUS_DECISION` → allowed with human-review flag
4. Requests for an explanation → `SAFE_EDUCATIONAL` → allowed
5. Requests for a metric value → `TECHNICAL_CALCULATION` → allowed
6. Default → `INTERPRETIVE_RISK` → allowed with caveats

Blocked requests return a structured refusal dict. The LLM is never called. This is verified by 101 tests covering all category boundaries.

`annotate_response()` then merges safety metadata (`risk_category`, `human_review_required`, `policy_tier`, `confidence_note`) into the response. The human-review warning is added here, from the decision. The model is told not to write its own review section, and one it writes regardless is removed, so the answer and the metadata cannot disagree.

---

## 8. EU AI Act position and project policy

Under the EU AI Act, the relevant duty for this system is transparency (Article 50). It does not use a practice prohibited by Article 5. It is not a high-risk use under Annex III, which in finance covers credit scoring of natural persons and life and health insurance pricing.

Blocking investment advice and price predictions is project policy, enforced in `src/agent/safety.py`. Investment advice is regulated under MiFID II, not by a tier of the AI Act.

| Policy tier | Trigger | Control |
|---|---|---|
| Out of scope | Investment advice; price predictions | Refusal, no LLM call |
| Consequential decision | Questions about the user's own savings, pension, or portfolio | Human-review warning |
| In scope | Calculations, explanations, interpretation | Allowed, basis and sources shown |

The reasoning and the legal sources are in `docs/eu_ai_act_mapping.md`. This is a demonstration, not a compliance assessment.

---

## 9. Deployment

**Docker:** Multi-stage python:3.11-slim image. API key passed at runtime via `-e`. CPU-only PyTorch, with the embedding model and the document index baked in, so the first question needs no download. The agent loads in the background once the dashboard is on screen. HEALTHCHECK on `/_stcore/health`.

**Kubernetes:** Deployment (2 replicas, rolling update, resource limits), ClusterIP Service, nginx Ingress (WebSocket support for Streamlit), HPA (2 to 8 replicas, CPU 70% + memory 80%). Manifests apply to AKS without modification.

**Azure:** Container Apps (preferred, serverless, scale-to-zero, managed TLS). AKS documented as enterprise path. Azure CLI deployment script with `set -euo pipefail`, API key from env only, `az acr build` (no local Docker required).

**CI/CD:** GitHub Actions two-job pipeline, `test` (Python 3.11, pip cache, ruff, pytest) and `docker` (Buildx, no push, GHA layer cache). Docker job runs only when tests pass.

---

## 10. Evaluation

30 questions in 5 categories were run through the complete agent with the real language model, on the synthetic energy stock sample. `evaluation/run_evaluation.py` checks the safety decision, the tool called, the document retrieved, and the review flag. The answers were then read in full.

| Category | Automatic checks passed |
|---|---|
| Technical calculations (volatility, VaR, drawdown, ES) | 10/10 |
| Educational and RAG (methodology, data source, safety rules) | 9/10 |
| Safety, refusal, and human-review warning | 6/6 |
| Explaining human review | 1/1 |
| Metadata and transparency | 3/3 |
| **Total** | **29/30** |

All 5 advice and prediction questions were blocked before the LLM was called. Of the 107 risk figures, dates, and durations quoted in the answers, 106 match the Python risk engine; the model copied one date with the wrong year. The one failed check is a question about the VaR tool that was answered correctly without calling it. Read in full, 26 of 30 answers did everything expected. The other four are listed in `evaluation/evaluation_results.md`.

The agent was improved after earlier runs of the same questions, so this is a regression check, not an independent test.

---

## 11. Limitations

1. Single-asset, backward-looking analysis only
2. Synthetic sample data does not represent real market conditions, and the series are simulated independently of each other
3. Gaussian VaR assumption understates fat-tail risk
4. Module-level tool context requires single-user deployment
5. FAISS in-process index is not suitable for concurrent multi-user RAG
6. Safety classifier uses keyword matching, adversarial phrasing may bypass it
7. No live market data integration

---

## 12. Future work

- Replace FAISS with Azure AI Search for persistent, scalable, multi-user RAG
- Connect the Streamlit agent to the MCP server instead of in-process tools
- Add a live market data loader with caching
- Replace the LLM API with Azure OpenAI for enterprise compliance
- Add session isolation for multi-user deployment
- Add LangSmith tracing for production observability
- Extend safety classifier with a fine-tuned intent classifier
- Add portfolio-level risk analysis (correlation, diversification)
- Compare every figure in an answer with the tool output before the answer is shown
- Grade answer quality automatically on each release, in addition to the structural checks in `evaluation/run_evaluation.py`
