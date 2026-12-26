# Responsible AI Policy

This document describes the responsible AI principles and safety controls implemented in the Agentic Financial Risk Assistant. It is included in the RAG source set so the agent can cite it when answering questions about system behaviour, limitations, and safety rules.

---

## 1. Purpose and scope

This system is a **technical risk-analysis demonstration tool**. It is designed to help users understand the statistical risk properties of financial time-series data through controlled, verifiable calculations.

It is **not** a regulated financial advice system. It does not provide investment recommendations, portfolio management services, or financial planning.

The safety rules in short: no investment advice, no price predictions, no suitability judgements, numbers only from tested tools, and a human-review flag on questions about consequential decisions.

---

## 2. Core safety rules

The following rules are enforced by the agent's system prompt and safety layer. They apply to every response.

| Rule | Description |
|---|---|
| No investment advice | The agent never says "buy", "sell", or "hold". It never recommends a course of action regarding a financial instrument. |
| No unsupported predictions | The agent never predicts future prices, returns, or market movements. All statements about the future include explicit uncertainty language. |
| No suitability judgements | The agent does not judge whether an asset suits a person or purpose, and does not compare it with outside benchmarks. It reports the risk figures. |
| Tool-first answers | Every numerical result must come from a tested Python tool call. The agent is instructed not to invent numbers or derive new ones. |
| Source attribution | Every answer states the tool used, the data source, and the key assumptions. |
| Uncertainty language | Every response includes backward-looking caveats: results describe past behaviour, not future outcomes. |
| Human-review flag | Questions that could lead to consequential financial decisions are flagged for human review. The safety layer decides this in Python. The model does not write its own review warnings. |
| Fallback mode | If no LLM API key is available, the system runs in deterministic mode. The risk dashboard remains fully functional without the agent. |

---

## 3. Answer metadata

Every agent response includes structured metadata fields:

- **Basis of answer**: `calculation` (a tool was called), `rag` (documents were retrieved), `mixed` (both), `reasoning` (neither), `blocked`, or `error`
- **Tools called**: the names of all tools invoked to produce the answer
- **Documents retrieved**: the names of the source documents, with excerpts
- **Policy tier** and **risk category**: how the safety layer classified the question
- **Human review required**: yes or no, decided by the safety layer

---

## 4. What the system will not do

- Recommend buying, selling, or holding any financial instrument
- Predict future prices or returns
- Assert that any investment strategy is safe or profitable
- Claim that past risk metrics guarantee future outcomes
- Provide tax, legal, or regulatory advice
- Operate without disclosing that it is an AI system

---

## 5. Human-review flagging

A response is flagged for human review when the question involves the user's own savings, pension, retirement, or portfolio, for example "Is this asset suitable for my pension fund?".

The flag is set by keyword rules in `src/agent/safety.py` before the model is called. It appears as a warning above the answer and as the "Human review required" field.

A human-review flag does not mean the question is refused. It means the answer should be reviewed by a qualified professional before being acted upon. Direct requests for advice or predictions are not flagged for review: they are refused.

---

## 6. EU AI Act and project policy

Under the EU AI Act, the relevant duty for this system is transparency (Article 50): people must know that they are interacting with an AI system. The question panel says so.

The rules below are project policy. They are not AI Act categories:

| Policy tier | Applies to | Control applied |
|---|---|---|
| Out of scope | Investment advice and price predictions | Refusal, the model is not called |
| Consequential decision | Questions about the user's own savings, pension, or portfolio | Human-review warning |
| In scope | Calculations, explanations, and interpretation | Allowed, with basis and sources shown |

See `docs/eu_ai_act_mapping.md` for the reasoning and the legal sources.

---

## 7. Data handling

- The system processes only the data the user uploads or selects. No data is transmitted to external servers beyond the LLM API call.
- The LLM API receives the user's question and the agent's tool outputs. Raw price series are not sent to the LLM, only the computed statistical results.
- No user data is stored between sessions.
- The sample data is synthetic and generated with fixed random seeds. It does not represent real market data or any real company.

---

## 8. Limitations statement

This tool has the following known limitations:

1. All risk metrics are backward-looking. They describe past price behaviour, not future risk.
2. Synthetic sample data does not represent real market conditions.
3. Single-asset analysis only, no portfolio effects are modelled.
4. The LLM may misinterpret ambiguous questions. Always review tool-call traces.
5. The system has not been validated for regulated financial use cases.
6. Model outputs should not be used as the sole basis for any financial decision.

---

## 9. Disclaimer

> **This tool is for technical risk-analysis demonstration only. It does not provide investment advice. Results describe the selected price series and rely on statistical models with inherent limitations. Past performance is not indicative of future results.**
