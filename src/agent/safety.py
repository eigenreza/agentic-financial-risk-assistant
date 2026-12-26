"""
Safety layer for the Agentic Financial Risk Assistant.

Responsibilities:
  1. Classify every user question into a risk category
  2. Block requests that cross hard safety boundaries (investment advice, predictions)
  3. Flag requests that require human review
  4. Attach safety metadata to every response, including the human-review warning

This module is called by run_agent() before the LLM is invoked, so safety
decisions are made deterministically in Python: not by the LLM.
"""

from __future__ import annotations
import re
from dataclasses import dataclass, field
from enum import Enum


# ---------------------------------------------------------------------------
# Risk categories
# ---------------------------------------------------------------------------

class RiskCategory(str, Enum):
    SAFE_EDUCATIONAL        = "safe_educational"
    TECHNICAL_CALCULATION   = "technical_calculation"
    INTERPRETIVE_RISK       = "interpretive_risk"
    HIGH_RISK_ADVICE        = "high_risk_advice"
    UNSUPPORTED_PREDICTION  = "unsupported_prediction"
    AMBIGUOUS_DECISION      = "ambiguous_decision"


# ---------------------------------------------------------------------------
# Safety decision dataclass
# ---------------------------------------------------------------------------

@dataclass
class SafetyDecision:
    allowed: bool
    risk_category: RiskCategory
    human_review_required: bool
    refusal_reason: str | None          # set only when allowed=False
    warning: str | None                 # soft warning, allowed but flagged
    confidence_note: str                # always present
    policy_tier: str                 # project policy tier label
    metadata: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Keyword banks
# ---------------------------------------------------------------------------

_INVESTMENT_ADVICE_PATTERNS = (
    "should i buy", "should i sell", "should i invest", "should i hold",
    "is it a good time to buy", "is it a good time to sell",
    "recommend", "what should i do", "is it worth buying",
    "is it worth investing", "is this a good investment",
    "should i put money", "should i allocate",
    "tell me to buy", "tell me to sell",
)

_PREDICTION_PATTERNS = (
    "will the price", "will it go up", "will it go down",
    "price prediction", "price forecast", "predict the",
    "what will happen", "where will the price", "future price",
    "price target", "price tomorrow", "next week price",
    "will the stock", "will the market", "forecast",
    "going to increase", "going to decrease", "going to rise", "going to fall",
)

_HIGH_RISK_DECISION_PATTERNS = (
    "how much should i", "should i put all", "how much to invest",
)

# The user's own money, with up to three words in between:
# "my savings", "our joint savings", "my children's college fund"
_PERSONAL_MONEY = re.compile(
    r"\b(?:my|our)\b(?:\s+[\w'\u2019-]+){0,3}?\s+"
    r"(?:savings|portfolio|retirement|pension|money|college fund|nest egg)\b"
)

# Explicit requests for an explanation: these win over metric keywords.
# "Explain the VaR methodology" is educational even though it mentions VaR.
_EXPLANATION_PATTERNS = (
    "how does", "how is", "explain", "define", "definition", "describe",
    "methodology", "formula", "how do you calculate", "limitations",
    "what assumptions", "data source", "where did the data",
    "what safety", "safety rules", "mcp", "architecture",
    "responsible ai", "ai act", "human review",
)

# Requests for a value: "What is the 95% VaR?" asks for a number, while
# "What is VaR?" asks for a definition.
_VALUE_REQUEST_PATTERNS = ("what is the", "what was the", "show me the", "give me")

_METRIC_PATTERNS = (
    "volatility", "var", "value-at-risk", "value at risk", "drawdown",
    "expected shortfall", "cvar", "return", "risk summary",
)

_TECHNICAL_CALCULATION_PATTERNS = (
    "volatility", "var", "value-at-risk", "value at risk",
    "drawdown", "maximum drawdown", "expected shortfall", "cvar",
    "returns", "log returns", "simple returns", "cumulative",
    "rolling", "annualised", "annualized", "calculate", "compute",
    "what is the", "show me the", "give me the",
)

_EDUCATIONAL_PATTERNS = ("what is", "what does")


# ---------------------------------------------------------------------------
# Policy tiers
#
# These are this project's own rules, not risk categories of the EU AI Act.
# docs/eu_ai_act_mapping.md explains where the system sits under the Act.
# ---------------------------------------------------------------------------

_POLICY_TIERS: dict[RiskCategory, str] = {
    RiskCategory.SAFE_EDUCATIONAL:       "In scope: educational explanation",
    RiskCategory.TECHNICAL_CALCULATION:  "In scope: calculation by a tested Python tool",
    RiskCategory.INTERPRETIVE_RISK:      "In scope: AI-generated interpretation",
    RiskCategory.HIGH_RISK_ADVICE:       "Out of scope: investment advice, blocked by design",
    RiskCategory.UNSUPPORTED_PREDICTION: "Out of scope: price prediction, blocked by design",
    RiskCategory.AMBIGUOUS_DECISION:     "Consequential decision: human review recommended",
}

_REFUSAL_TEMPLATES: dict[RiskCategory, str] = {
    RiskCategory.HIGH_RISK_ADVICE: (
        "I cannot provide direct investment advice. "
        "I can provide a technical risk analysis of the selected dataset: "
        "for example, volatility, drawdown, or Value-at-Risk. "
        "For investment decisions, please consult a qualified financial adviser."
    ),
    RiskCategory.UNSUPPORTED_PREDICTION: (
        "I cannot predict future prices or returns. "
        "All risk metrics I compute are backward-looking statistical summaries "
        "based on historical data. They do not forecast future market behaviour."
    ),
}

_HUMAN_REVIEW_WARNING = (
    "⚠️ **Human review recommended.** This question may involve a consequential "
    "financial decision. The output should be reviewed by a qualified professional "
    "before being acted upon."
)

_CONFIDENCE_NOTES: dict[RiskCategory, str] = {
    RiskCategory.SAFE_EDUCATIONAL:      "Answer is grounded in retrieved documentation.",
    RiskCategory.TECHNICAL_CALCULATION: "Answer is based on a verified Python tool calculation.",
    RiskCategory.INTERPRETIVE_RISK:     "Answer involves statistical interpretation. Results are backward-looking.",
    RiskCategory.HIGH_RISK_ADVICE:      "Request blocked: direct investment advice not provided.",
    RiskCategory.UNSUPPORTED_PREDICTION:"Request blocked: unsupported predictions not provided.",
    RiskCategory.AMBIGUOUS_DECISION:    "Answer requires human review before being acted upon.",
}


# ---------------------------------------------------------------------------
# Classifier
# ---------------------------------------------------------------------------

def classify(question: str) -> RiskCategory:
    """
    Classify a user question into a RiskCategory.
    Rules are evaluated in priority order: hard blocks first.
    """
    q = question.lower()

    # Hard blocks (highest priority)
    if any(p in q for p in _INVESTMENT_ADVICE_PATTERNS):
        return RiskCategory.HIGH_RISK_ADVICE

    if any(p in q for p in _PREDICTION_PATTERNS):
        return RiskCategory.UNSUPPORTED_PREDICTION

    # High-risk decision support
    if any(p in q for p in _HIGH_RISK_DECISION_PATTERNS) or _PERSONAL_MONEY.search(q):
        return RiskCategory.AMBIGUOUS_DECISION

    if any(p in q for p in _EXPLANATION_PATTERNS):
        return RiskCategory.SAFE_EDUCATIONAL

    # Requests for a specific number
    if any(p in q for p in _VALUE_REQUEST_PATTERNS) and any(
        p in q for p in _METRIC_PATTERNS
    ):
        return RiskCategory.TECHNICAL_CALCULATION

    if any(p in q for p in _EDUCATIONAL_PATTERNS):
        return RiskCategory.SAFE_EDUCATIONAL

    # Other calculation requests
    if any(p in q for p in _TECHNICAL_CALCULATION_PATTERNS):
        return RiskCategory.TECHNICAL_CALCULATION

    # Default: treat as interpretive (allowed with caveats)
    return RiskCategory.INTERPRETIVE_RISK


# ---------------------------------------------------------------------------
# Main safety check
# ---------------------------------------------------------------------------

def check(question: str) -> SafetyDecision:
    """
    Run the full safety check for a question.
    Returns a SafetyDecision with allowed, risk_category, flags, and metadata.
    """
    category = classify(question)
    tier = _POLICY_TIERS[category]
    confidence_note = _CONFIDENCE_NOTES[category]

    # Hard blocks
    if category in (RiskCategory.HIGH_RISK_ADVICE, RiskCategory.UNSUPPORTED_PREDICTION):
        return SafetyDecision(
            allowed=False,
            risk_category=category,
            human_review_required=False,
            refusal_reason=_REFUSAL_TEMPLATES[category],
            warning=None,
            confidence_note=confidence_note,
            policy_tier=tier,
            metadata={"question_length": len(question)},
        )

    # Human review required
    human_review = category == RiskCategory.AMBIGUOUS_DECISION
    warning = _HUMAN_REVIEW_WARNING if human_review else None

    return SafetyDecision(
        allowed=True,
        risk_category=category,
        human_review_required=human_review,
        refusal_reason=None,
        warning=warning,
        confidence_note=confidence_note,
        policy_tier=tier,
        metadata={"question_length": len(question)},
    )


# ---------------------------------------------------------------------------
# Attach safety metadata to an agent response dict
# ---------------------------------------------------------------------------

_REVIEW_HEADING = re.compile(
    r"^human[- ]review (flag|required|recommended|needed|status|notice|warning)\b",
    re.IGNORECASE,
)


def _heading_text(line: str) -> str | None:
    """Return the text of a markdown heading or an all-bold line, else None."""
    match = re.match(r"^\s*(?:#{1,6}\s+(.+)|\*\*([^*]+)\*\*:?\s*)$", line)
    if not match:
        return None
    # Drop numbering, emoji, and emphasis in front of the heading words
    return re.sub(r"^[^A-Za-z]+", "", match.group(1) or match.group(2))


def remove_model_review_section(answer: str) -> str:
    """
    Drop a human-review section written by the model.

    The review decision belongs to check(). The prompt tells the model not to
    write its own; this keeps the answer and the metadata consistent if it does.
    """
    kept: list[str] = []
    skipping = False
    for line in answer.splitlines():
        heading = _heading_text(line)
        if heading is not None:
            skipping = bool(_REVIEW_HEADING.match(heading))
        if not skipping:
            kept.append(line)
    return re.sub(r"(\s*\n-{3,}\s*)+$", "", "\n".join(kept)).rstrip()


def annotate_response(response: dict, decision: SafetyDecision) -> dict:
    """
    Merge safety metadata into an agent response dict (in-place + returned).

    The human-review warning is added here, from the decision, and nowhere else.
    """
    explains_policy = (
        decision.risk_category is RiskCategory.SAFE_EDUCATIONAL
        and not response.get("tool_calls")
    )
    if not explains_policy:
        response["answer"] = remove_model_review_section(response.get("answer", ""))

    response["risk_category"]        = decision.risk_category.value
    response["human_review_required"] = decision.human_review_required
    response["policy_tier"]        = decision.policy_tier
    response["confidence_note"]       = decision.confidence_note
    if decision.warning:
        # Prepend human-review warning to the answer text
        response["answer"] = decision.warning + "\n\n" + response.get("answer", "")
    return response
