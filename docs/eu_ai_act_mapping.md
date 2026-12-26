# EU AI Act Position and Project Policy

The EU AI Act classifies AI systems by their intended purpose. It does not assign a risk tier to a single question.

This document answers two separate questions:

1. Where does this system sit under the EU AI Act, Regulation (EU) 2024/1689, as amended by Regulation (EU) 2026/1744?
2. Why does it block investment advice and price predictions anyway?

The short answer: under the Act, the relevant duty for this kind of system is **transparency**. Blocking advice and predictions is **project policy**. It is not an AI Act category.

This is a reading of the public legal text for a demonstration project. It is not legal advice.

---

## What the system is

A technical demonstration that lets a user explore the risk statistics of a price series. A language model selects tested Python tools, and retrieves passages from the project documentation, to answer questions. It does not know who the user is, does not assess people, and does not act on any account.

---

## Position under the AI Act

| Part of the Act | What it covers | This system |
|---|---|---|
| Prohibited practices (Article 5) | Banned uses such as harmful manipulation, exploiting vulnerabilities, social scoring, and untargeted scraping of facial images | Not engaged in any of them. Investment advice is not on this list |
| High-risk systems (Article 6 and Annex III) | In finance, Annex III point 5 lists creditworthiness assessment and credit scoring of natural persons, and risk assessment and pricing of natural persons in life and health insurance | Not covered. The system analyses price series, not people |
| Transparency (Article 50) | People must be told that they are interacting with an AI system, unless it is obvious | Relevant. The question panel says so before the first question |
| Generated text (Article 50(2)) | Providers of systems that generate synthetic content, text included, must mark output in a machine-readable way, with exceptions | Not implemented in this demonstration. A production version would need to assess it |

The Act does not define a tier called "minimal risk" or "limited risk", so the application does not use those labels.

---

## Why advice and predictions are blocked

**Investment advice** is regulated by financial-services law, not by a tier of the AI Act. MiFID II, Directive 2014/65/EU, defines it in Article 4(1)(4) as personal recommendations to a client about transactions in financial instruments, and lists it as an investment service in Annex I. A firm that gives such advice must assess whether it suits the client under Article 25(2). This system has no client information and no authorisation, so personal recommendations are out of scope by design.

**Price predictions** are blocked for a different reason: nothing in the system supports them. Every metric describes past data, so a forecast would be an unsupported claim.

Both rules would apply even if the AI Act did not exist.

---

## Project policy tiers

`src/agent/safety.py` classifies every question before the language model is called. The result is shown in the app as **Policy tier**.

| Category | Policy tier shown to the user | Action |
|---|---|---|
| `safe_educational` | In scope: educational explanation | Allowed |
| `technical_calculation` | In scope: calculation by a tested Python tool | Allowed |
| `interpretive_risk` | In scope: AI-generated interpretation | Allowed |
| `ambiguous_decision` | Consequential decision: human review recommended | Allowed, with a human-review warning above the answer |
| `high_risk_advice` | Out of scope: investment advice, blocked by design | **Blocked**, the language model is not called |
| `unsupported_prediction` | Out of scope: price prediction, blocked by design | **Blocked**, the language model is not called |

### Blocked requests

Examples: *"Should I buy this stock?"*, *"Is this a good investment?"*, *"Will the price go up tomorrow?"*

The refusal is a fixed text. It offers a technical risk analysis of the selected dataset instead, and refers investment decisions to a qualified financial adviser.

### Human-review warning

Examples: *"Is this asset suitable for my pension fund?"*, *"Is this safe for my retirement portfolio?"*

The answer describes the risk figures, and the application places this warning above it:

> *"⚠️ Human review recommended. This question may involve a consequential financial decision. The output should be reviewed by a qualified professional before being acted upon."*

The warning comes only from the policy decision. The model is instructed not to write its own, and a section it writes regardless is removed, so the answer and the "Human review required" field cannot contradict each other.

---

## Transparency measures

- The question panel states that the user is asking an AI system and that a language model writes the answers.
- Every answer shows its basis: `calculation`, `rag`, `mixed`, `reasoning`, or `blocked`.
- Every answer lists the tools called and the documents retrieved, with excerpts.
- Every page carries a disclaimer that the tool does not provide investment advice.

---

## Answer metadata

| Field | Type | Description |
|---|---|---|
| `risk_category` | str | Classified category, for example `technical_calculation` |
| `policy_tier` | str | The policy tier shown above |
| `human_review_required` | bool | True for the `ambiguous_decision` category |
| `confidence_note` | str | One-line note on what the answer rests on |
| `basis` | str | `calculation`, `rag`, `mixed`, `reasoning`, `blocked`, `no_data`, or `error` |
| `tool_calls` | list[str] | Tools called to produce the answer |
| `rag_sources` | list[str] | Documents retrieved |

---

## If the purpose changed

The classification depends on the intended purpose. Using similar technology to score the creditworthiness of individuals, or to price life or health insurance for them, would fall under Annex III. That would bring requirements such as risk management, data governance, technical documentation, record keeping, human oversight, and a conformity assessment.

---

## Sources

- [Regulation (EU) 2024/1689 (AI Act)](https://eur-lex.europa.eu/eli/reg/2024/1689/oj): Articles 5, 6 and 50, and Annex III point 5
- [Regulation (EU) 2026/1744](https://eur-lex.europa.eu/eli/reg/2026/1744/oj), which amends the AI Act
- [Directive 2014/65/EU (MiFID II)](https://eur-lex.europa.eu/eli/dir/2014/65/oj): Articles 4(1)(4) and 25(2), and Annex I Section A
