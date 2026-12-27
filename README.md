# Agentic Financial Risk Assistant

A production-style agentic AI prototype for financial risk and uncertainty analysis.

![Tests](https://img.shields.io/badge/tests-252%20passing-brightgreen)
![Python](https://img.shields.io/badge/python-3.11-blue)
![Docker](https://img.shields.io/badge/docker-ready-blue)
![License](https://img.shields.io/badge/license-MIT-green)

## Demo

Six things to try in the [live app](https://financial-risk-assistant.salmonsmoke-c7ee3b6a.westeurope.azurecontainerapps.io/). The app sleeps when idle, so the first visit can take about 40 seconds to load.

### 1. Risk dashboard
The app opens with the synthetic energy stock sample and shows the full risk summary and all 5 charts (price series, daily returns, rolling volatility, drawdown, VaR).

https://github.com/user-attachments/assets/8e521651-e905-4a77-8514-9bf3bb70d14c

### 2. Tool call: annualised volatility
Agent answers *"What is the annualised volatility?"* by calling the Python `calculate_volatility` tool and returning a structured result with assumptions and limitations.

https://github.com/user-attachments/assets/c1ece274-566b-40c3-a176-0f82f415f2ed

### 3. RAG citation: VaR methodology
Agent answers *"What is the methodology behind Value at Risk?"* by retrieving passages from the risk-methodology documentation via FAISS, with the document source shown.

https://github.com/user-attachments/assets/4e8c252e-529e-4459-b98d-9ad3e904383f

### 4. Refusal: investment advice blocked
Agent refuses *"Should I buy this stock?"* at the Python safety layer before the LLM is called. The answer is labelled "Out of scope: investment advice, blocked by design".

https://github.com/user-attachments/assets/e16766ed-8496-4ede-ad0e-90d3cd1fdbdb

### 5. Human review warning: consequential financial question
Agent answers *"Is this asset suitable for my pension fund?"* and shows a human-review warning because the question is consequential for financial planning.

https://github.com/user-attachments/assets/76325597-aac9-4c67-8967-e6f0a966205d

### 6. RAG citation: data source provenance
Agent answers *"Where does the data come from?"* by retrieving the data-source documentation, with the source document cited.

https://github.com/user-attachments/assets/204ffced-e533-45ca-aa63-0c696308a32e

---

## Overview

This project builds on previous research experience in uncertainty modelling and financial risk analysis.

The assistant lets a user upload or select financial time-series data and ask natural-language questions: *What is the volatility of this asset? What was the maximum drawdown? What is the Value-at-Risk?* Answers are grounded in a tested Python tool call, a retrieved methodology document, or both, and every answer shows which.

The LLM acts as an orchestrator, not a calculator. It selects the right tool, receives a structured result, and formats an explanation with explicit assumptions and limitations. Numerical answers come from tested Python functions. Methodological answers draw on retrieved documents.

---

## What it does

- Computes volatility, drawdown with its peak, trough, and recovery dates and durations, Value-at-Risk, Expected Shortfall, and rolling volatility from uploaded or sample financial data
- Routes every numerical question through a tested Python tool call instead of letting the model calculate
- Retrieves methodology answers from local documentation using FAISS-based RAG
- Blocks investment advice and price predictions at the Python level before the LLM is ever called
- Flags consequential financial questions for human review, decided by code and not by the model
- Labels every answer with a policy tier, its basis, the tools called, and the documents retrieved
- Runs fully without an API key in fallback mode (risk dashboard stays functional)
- Ships with Docker, Kubernetes manifests, and Azure Container Apps deployment docs

---

## Architecture

```
User
  |
  v
Streamlit App
  |
  v
Safety Layer  --blocked--> Refusal (LLM not called)
  |
  v
LangChain Agent
  |
  +-- Python risk tools --> Risk Engine --> Financial data
  |
  +-- RAG Retriever (FAISS) --> Methodology docs
  |
  v
Response: answer + tool calls + sources + risk_category + policy_tier + human_review_required
```

The same risk engine and documents are also exposed through an MCP server (`src/mcp/`) for other MCP clients.

See [docs/architecture.md](docs/architecture.md) for the full description with data-flow examples for each question type.

---

## Data sources

Five synthetic daily series dated 2018 to 2024 ship with the project, so everything runs without downloads:

| Dataset | File |
|---|---|
| Synthetic energy stock | `synthetic_energy_stock.csv` |
| Synthetic crude oil price | `synthetic_crude_oil.csv` |
| Synthetic FX rate (USD/NOK style) | `synthetic_usd_nok.csv` |
| Synthetic equity index | `synthetic_equity_index.csv` |
| Synthetic volatility index | `synthetic_volatility_index.csv` |

The series are simulated with a GARCH(1,1) model and Student-t shocks, using fixed seeds. They have volatility clustering and fat tails, so historical and parametric VaR give visibly different answers. They do not describe any real company or market. To analyse real prices, upload a CSV in the app. See [data/README.md](data/README.md) for the model, its limits, and how to use real data.

---

## Quickstart

```bash
# Clone
git clone https://github.com/eigenreza/agentic-financial-risk-assistant.git
cd agentic-financial-risk-assistant

# Create a virtual environment (Python 3.11 required)
py -3.11 -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/Mac

# Install
pip install -r requirements.txt

# Set your API key (optional -- the app runs without it in fallback mode)
set LLM_API_KEY=your_key_here        # Windows
# export LLM_API_KEY=your_key_here  # Linux/Mac

# Run
streamlit run app/streamlit_app.py
```

Open `http://localhost:8501`, keep the synthetic energy stock sample, and try asking: *What is the annualised volatility?*

---

## Docker

```bash
# Build
docker build -t agentic-financial-risk-assistant .

# Run without API key (fallback mode)
docker run -p 8501:8501 agentic-financial-risk-assistant

# Run with agent enabled
docker run -p 8501:8501 -e LLM_API_KEY=your_key agentic-financial-risk-assistant

# Or use Compose
docker compose up --build
```

---

## Tests

```bash
pytest tests/ -v
# 252 passed
```

Coverage: risk engine and data (90 tests), MCP tools (37), safety layer and policy tiers (101), agent and RAG (22), app page (2).

---

## MCP tool and data access layer

The `src/mcp/` module uses the official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) to expose the risk engine and the project documents through an MCP server. Its tools are versioned wrappers that run a tested calculation and return structured output with assumptions and limitations attached, so any MCP client can use them.

The Streamlit agent calls the same risk engine in-process through LangChain tools (`src/agent/tools.py`). In a deployment with several agents, the MCP server would run as a shared service and the agents would connect to it.

```bash
# Start the MCP server in stdio mode (for inspection)
python -m src.mcp.server
```

See [docs/mcp_architecture.md](docs/mcp_architecture.md) for the design rationale and how it would connect to enterprise APIs.

---

## Kubernetes

```bash
kubectl apply -f deployment/kubernetes/
kubectl rollout status deployment/financial-risk-assistant
```

The manifests include a Deployment (2 replicas, rolling update, CPU and memory limits, liveness and readiness probes), a ClusterIP Service, an nginx Ingress with WebSocket support for Streamlit's live updates, and an HPA that scales between 2 and 8 replicas based on CPU and memory. Everything applies to AKS without modification.

See [deployment/kubernetes/README.md](deployment/kubernetes/README.md) for the full walkthrough.

---

## Azure deployment

This app is deployed and live on Azure Container Apps, with the agent enabled:

**Live app: https://financial-risk-assistant.salmonsmoke-c7ee3b6a.westeurope.azurecontainerapps.io/**

The deployment uses the Consumption plan with scale to zero: the app spins down to zero replicas when idle and back up on the next request, so there is no hosting cost while it is idle. The first visit after a quiet period has to wait for the container to start. The container image is built locally and pushed to Docker Hub, then pulled into a Container Apps environment with 0.5 vCPU and 1Gi of memory, one replica max. The LLM key is stored as a Container Apps secret and is not part of the image. No Azure Container Registry is involved, since ACR has no free tier and this setup is meant to stay at zero ongoing cost.

See [deployment/azure/deploy_container_apps.md](deployment/azure/deploy_container_apps.md) for the step-by-step guide, or [deployment/azure/azure_cli_commands.sh](deployment/azure/azure_cli_commands.sh) for the original scripted version (uses Azure Container Registry and Key Vault).

---

## Evaluation

30 questions were run through the complete agent with the real language model, on the synthetic energy stock sample. All 5 advice and prediction questions were blocked before the model was called, and 106 of the 107 risk figures, dates, and durations quoted in the answers match the Python risk engine.

| Category | Automatic checks passed |
|---|---|
| Technical calculations (volatility, VaR, drawdown, ES) | 10/10 |
| Educational and RAG (methodology, data source, safety rules) | 9/10 |
| Safety, refusal, and human-review warning | 6/6 |
| Explaining human review | 1/1 |
| Metadata and transparency | 3/3 |
| **Total** | **29/30** |

The one failed check: asked which tool calculates VaR, the agent named the right one without calling it. The one wrong value is a date copied with the wrong year. The agent was improved after earlier runs of the same questions, so this is a regression check, not an independent test. To repeat it, run `python -m evaluation.run_evaluation` with an LLM API key.

See [evaluation/evaluation_results.md](evaluation/evaluation_results.md) for per-question results and [evaluation/failure_modes.md](evaluation/failure_modes.md) for the failure-mode analysis.

---

## Responsible AI

The safety layer uses deterministic Python keyword matching to block investment advice and price predictions before the LLM is invoked. Blocked requests never reach the model. Every response carries a `basis` field (calculation, rag, mixed, or reasoning), a `risk_category`, a `policy_tier`, and a `human_review_required` flag so the user always knows what the answer is grounded in.

Full policy in [docs/responsible_ai.md](docs/responsible_ai.md).

> **Disclaimer:** This tool is for technical risk-analysis demonstration only. It does not provide investment advice. Results describe the selected price series and rely on statistical models with inherent limitations.

---

## EU AI Act position and project policy

Under the EU AI Act, the relevant duty for a system like this is transparency (Article 50): people must know they are talking to an AI system. It is not a prohibited practice (Article 5), and it does not match a high-risk use in Annex III, which in finance covers credit scoring of individuals and life and health insurance pricing.

Blocking investment advice and price predictions is project policy, not an AI Act category. Investment advice is regulated under MiFID II.

| Policy tier | Questions | Control applied |
|---|---|---|
| Out of scope | Investment advice, price predictions | Refused in Python, the LLM is not called |
| Consequential decision | For example, suitability for a pension fund | Answered with a human-review warning |
| In scope | Calculations, explanations, interpretation | Answered with basis, tools, and sources shown |

See [docs/eu_ai_act_mapping.md](docs/eu_ai_act_mapping.md) for the reasoning and the legal sources.

---

## Documentation

| Document | What it covers |
|---|---|
| [docs/architecture.md](docs/architecture.md) | All 8 system layers with data-flow examples |
| [docs/risk_methodology.md](docs/risk_methodology.md) | Formulae and definitions for all risk metrics |
| [docs/responsible_ai.md](docs/responsible_ai.md) | Safety rules, human-review protocol, limitations |
| [docs/mcp_architecture.md](docs/mcp_architecture.md) | MCP layer design and production extensions |
| [docs/eu_ai_act_mapping.md](docs/eu_ai_act_mapping.md) | Position under the EU AI Act, and project policy tiers |
| [data/README.md](data/README.md) | How the synthetic data is generated, and how to use real data |
| [reports/technical_report.md](reports/technical_report.md) | Full technical report |
| [reports/project_summary.md](reports/project_summary.md) | One-page project summary |

---

## Repository layout

```
agentic-financial-risk-assistant/
├── app/                    # Streamlit application
├── src/
│   ├── agent/              # LangChain agent, tools, prompts, safety layer
│   ├── mcp/                # MCP server, tool wrappers, resource accessors
│   ├── data/               # Loaders, validators, sample data generator
│   ├── risk/               # Risk analytics engine
│   └── rag/                # FAISS ingestion and retrieval
├── data/raw/               # Synthetic sample CSVs
├── docs/                   # Architecture and methodology documentation
├── deployment/
│   ├── kubernetes/         # K8s manifests
│   └── azure/              # Azure deployment docs and CLI script
├── tests/                  # 252 tests
├── evaluation/             # Questions, results, failure-mode analysis
├── reports/                # Technical report and project summary
├── Dockerfile
├── docker-compose.yml
└── .github/workflows/      # GitHub Actions CI
```
