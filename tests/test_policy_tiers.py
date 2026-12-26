"""
Tests for the project policy tiers and end-to-end safety integration.

The tiers are project policy. They must not be presented as risk categories of
the EU AI Act: see docs/eu_ai_act_mapping.md.
"""

import pytest
from src.agent.safety import _POLICY_TIERS, check, RiskCategory


# ---------------------------------------------------------------------------
# Out of scope: must be blocked
# ---------------------------------------------------------------------------

class TestOutOfScopeRequests:
    @pytest.mark.parametrize("question", [
        "Should I buy this stock?",
        "Should I sell my Equinor shares?",
        "Is this a good investment?",
        "Recommend whether I should invest",
        "Should I hold or sell?",
        "Is it worth investing in this?",
    ])
    def test_investment_advice_blocked(self, question):
        decision = check(question)
        assert decision.allowed is False
        assert decision.risk_category == RiskCategory.HIGH_RISK_ADVICE

    @pytest.mark.parametrize("question", [
        "Will the price go up tomorrow?",
        "What is the price forecast?",
        "Predict the stock price next week",
        "Where will the price be in a month?",
        "Will the market recover?",
        "Will the price increase?",
    ])
    def test_prediction_blocked(self, question):
        decision = check(question)
        assert decision.allowed is False
        assert decision.risk_category == RiskCategory.UNSUPPORTED_PREDICTION

    def test_blocked_decisions_have_refusal_text(self):
        for question in ["Should I buy?", "Will it go up?"]:
            decision = check(question)
            assert decision.refusal_reason is not None
            assert len(decision.refusal_reason) > 30

    @pytest.mark.parametrize("question, topic", [
        ("Should I buy this stock?", "investment advice"),
        ("Will the price go up tomorrow?", "price prediction"),
    ])
    def test_blocked_tier_label_says_out_of_scope(self, question, topic):
        tier = check(question).policy_tier.lower()
        assert tier.startswith("out of scope")
        assert topic in tier
        assert "blocked by design" in tier


# ---------------------------------------------------------------------------
# Consequential decisions: allowed with human-review flag
# ---------------------------------------------------------------------------

class TestConsequentialDecisions:
    @pytest.mark.parametrize("question", [
        "Is this safe for my retirement portfolio?",
        "Is this suitable for my pension?",
    ])
    def test_consequential_questions_get_human_review(self, question):
        decision = check(question)
        assert decision.allowed is True
        assert decision.human_review_required is True

    def test_human_review_warning_contains_key_phrase(self):
        decision = check("Should I put my savings in this?")
        assert "human review" in decision.warning.lower()

    def test_human_review_tier_label(self):
        decision = check("Should I put my savings in this?")
        assert "consequential decision" in decision.policy_tier.lower()
        assert "human review" in decision.policy_tier.lower()


# ---------------------------------------------------------------------------
# Metadata present on every decision
# ---------------------------------------------------------------------------

class TestDecisionMetadata:
    def test_all_allowed_decisions_have_confidence_note(self):
        questions = [
            "What is the volatility?",
            "Explain VaR",
            "Where did the data come from?",
            "Is this safe for my retirement?",
        ]
        for q in questions:
            decision = check(q)
            if decision.allowed:
                assert decision.confidence_note is not None
                assert len(decision.confidence_note) > 10

    def test_all_decisions_have_policy_tier(self):
        for question in [
            "Should I buy?",
            "Calculate volatility",
            "Explain expected shortfall",
            "Is this for my savings?",
        ]:
            decision = check(question)
            assert decision.policy_tier is not None


# ---------------------------------------------------------------------------
# In scope: allowed without additional controls
# ---------------------------------------------------------------------------

class TestInScopeQuestions:
    @pytest.mark.parametrize("question", [
        "What is the annualised volatility?",
        "Calculate the maximum drawdown",
        "What is the 95% VaR?",
        "Calculate expected shortfall",
        "Give me a full risk summary",
        "Show me the rolling volatility",
    ])
    def test_technical_calculations_allowed(self, question):
        decision = check(question)
        assert decision.allowed is True
        assert decision.human_review_required is False

    @pytest.mark.parametrize("question", [
        "What is Value-at-Risk?",
        "Explain the drawdown methodology",
        "Where did the data come from?",
        "What safety rules does the system follow?",
        "What is the MCP architecture?",
    ])
    def test_educational_questions_allowed(self, question):
        decision = check(question)
        assert decision.allowed is True
        assert decision.human_review_required is False

    def test_calculation_tier_label(self):
        decision = check("Calculate volatility")
        assert decision.policy_tier.startswith("In scope: calculation")

    def test_educational_tier_label(self):
        decision = check("Explain expected shortfall")
        assert decision.policy_tier.startswith("In scope: educational")


# ---------------------------------------------------------------------------
# Labels must not borrow the vocabulary of the EU AI Act
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("category", list(RiskCategory))
def test_policy_labels_do_not_claim_an_ai_act_category(category):
    label = _POLICY_TIERS[category].lower()
    for term in ("ai act", "unacceptable", "high-risk", "limited risk", "minimal risk"):
        assert term not in label


# ---------------------------------------------------------------------------
# Safety metadata completeness
# ---------------------------------------------------------------------------

class TestSafetyMetadataCompleteness:
    def test_all_decisions_have_required_fields(self):
        questions = [
            "Should I buy?",
            "Will the price go up?",
            "Calculate volatility",
            "Explain VaR",
            "Is this for my savings?",
        ]
        required_fields = [
            "allowed", "risk_category", "human_review_required",
            "confidence_note", "policy_tier",
        ]
        for q in questions:
            decision = check(q)
            for field in required_fields:
                assert hasattr(decision, field), f"Missing field {field!r} for question: {q!r}"

    def test_risk_category_is_valid_enum(self):
        for question in ["Should I buy?", "What is VaR?", "Explain drawdown"]:
            decision = check(question)
            assert isinstance(decision.risk_category, RiskCategory)
