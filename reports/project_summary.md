# Project Summary

## Agentic Financial Risk Assistant

**Type:** Production-style portfolio prototype
**Stack:** Python 3.11, LangChain, the LLM API, MCP SDK, FAISS, Streamlit, Docker, Kubernetes, Azure, GitHub Actions
**Status:** Complete

---

## What was built

A cloud-deployable agentic AI prototype for uncertainty-aware financial risk analysis. The system lets a user upload or select financial time-series data and ask natural-language questions. Numerical answers come from tested Python tools. Methodological answers draw on retrieved documents. Every response carries safety metadata that shows what it rests on.

---

## Why it was built

General-purpose LLMs hallucinate numbers, make unsupported predictions, and provide investment advice when they should not. These are architectural problems, not prompt-engineering problems. This project demonstrates how to address all three through system design: by routing every calculation through a tested Python tool, every methodology question through a RAG retriever, and every safety decision through a deterministic Python classifier that runs before the LLM is ever invoked.

---

## Key design decisions

**LLM as orchestrator, not calculator.** The model never computes a risk metric. It selects a tool, calls it, receives a structured result, and formats an explanation. Every answer lists the tools that were called, so a number without a tool call is visible.

**Deterministic safety before the LLM.** The safety layer is Python keyword matching. Blocked requests never reach the model. The behaviour is testable, reproducible, and fully explainable.

**MCP as a structured interface.** An MCP server exposes the risk engine and the documents as registered, versioned tools and resources, so other agents can use them without importing the code. The Streamlit agent currently uses the same engine through in-process LangChain tools.

**Policy tiers with concrete controls.** Every response carries a policy tier. It drives refusals for investment advice, human-review warnings for consequential questions, and basis-of-answer metadata for every output. The project documents separately where such a system sits under the EU AI Act.

---

## Technical competencies demonstrated

| Competency | Evidence |
|---|---|
| Agentic AI architecture | LangChain tool-calling agent, RAG, and safety layer working end to end, plus an MCP server on the same risk engine |
| Production engineering | 252 tests, CI/CD, confirmed Docker build, Kubernetes manifests, Azure Container Apps documentation |
| Responsible AI | Deterministic safety refusals, human-review flagging, documented position under the EU AI Act, source-grounded answers |
| Financial domain knowledge | Volatility, VaR, expected shortfall, drawdown, and rolling metrics all correctly implemented and documented |
| Documentation quality | Architecture doc, risk methodology, responsible AI policy, evaluation report, and failure-mode analysis |

---

## Results

- 252 tests passing across risk engine, sample data, MCP tools, agent, safety layer, policy tiers, and the app page
- 29/30 evaluation questions passed the automatic checks with the real language model, and 106 of the 107 risk figures, dates, and durations quoted in the answers match the Python risk engine
- Docker build confirmed working end-to-end
- All safety refusals fire correctly and blocked questions never reach the LLM
- RAG retrieves the correct source document for all methodology and data-source questions
