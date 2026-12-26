"""Tests for the LangChain agent's tool-call attribution and RAG basis logic."""

import json
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from unittest.mock import patch

import pandas as pd
import pytest

from app.components.charts import rolling_volatility_chart
from src.agent import langchain_agent
from src.agent.prompts import SYSTEM_PROMPT
from src.agent.tools import (
    calculate_drawdown,
    calculate_expected_shortfall,
    calculate_rolling_volatility,
    calculate_var,
    generate_risk_summary,
    set_context,
)
from src.data.sample_data import load_sample


@pytest.fixture
def sample_prices():
    return pd.Series([100.0, 101.0, 99.5, 102.0, 103.5], name="Close")


def test_build_agent_requests_intermediate_steps(monkeypatch):
    """
    AgentExecutor only populates intermediate_steps (and therefore tool_calls)
    when return_intermediate_steps=True is passed at construction. Regression
    test for a bug where this flag was missing, causing every response to
    report "Tools called: None" even when a tool genuinely ran.
    """
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    executor = langchain_agent._build_agent()
    assert executor.return_intermediate_steps is True


def _fake_tool_action(tool_name: str):
    class _Action:
        tool = tool_name
    return _Action()


def test_run_agent_reports_calculation_when_tool_called(sample_prices):
    fake_result = {
        "output": "The annualised volatility is 32.13%.",
        "intermediate_steps": [
            (_fake_tool_action("calculate_volatility"), "0.3213"),
        ],
    }

    class _FakeExecutor:
        def invoke(self, input_dict):
            return fake_result

    with patch.object(langchain_agent, "_build_agent", return_value=_FakeExecutor()):
        response = langchain_agent.run_agent(
            question="What is the annualised volatility?",
            prices=sample_prices,
            dataset_label="test-dataset",
        )

    assert response["tool_calls"] == ["calculate_volatility"]
    assert response["basis"] in ("calculation", "mixed")


def test_run_agent_reports_none_when_no_tool_called(sample_prices):
    fake_result = {
        "output": "Volatility measures the dispersion of returns.",
        "intermediate_steps": [],
    }

    class _FakeExecutor:
        def invoke(self, input_dict):
            return fake_result

    with patch.object(langchain_agent, "_build_agent", return_value=_FakeExecutor()):
        response = langchain_agent.run_agent(
            question="What is volatility?",
            prices=sample_prices,
            dataset_label="test-dataset",
        )

    assert response["tool_calls"] == []
    assert response["basis"] in ("rag", "reasoning")


# ---------------------------------------------------------------------------
# Human-review warning: comes from the safety decision, never from the model
# ---------------------------------------------------------------------------

_MODEL_REVIEW_SECTION = (
    "\n\n## Human Review Flag\n\nPlease consult a qualified financial advisor."
)


def _run(question, output, tool, prices):
    class _FakeExecutor:
        def invoke(self, input_dict):
            return {
                "output": output,
                "intermediate_steps": [(_fake_tool_action(tool), "{}")],
            }

    with (
        patch.object(langchain_agent, "_build_agent", return_value=_FakeExecutor()),
        patch.object(langchain_agent, "_is_rag_question", return_value=False),
    ):
        return langchain_agent.run_agent(question, prices, "Synthetic test series")


@pytest.mark.parametrize("model_section", ["", _MODEL_REVIEW_SECTION])
def test_calculation_answer_has_no_review_warning(sample_prices, model_section):
    response = _run(
        "What was the maximum drawdown and when did it happen?",
        "The maximum drawdown was -1.49%." + model_section,
        "calculate_drawdown",
        sample_prices,
    )
    assert response["human_review_required"] is False
    assert response["answer"] == "The maximum drawdown was -1.49%."


@pytest.mark.parametrize("model_section", ["", _MODEL_REVIEW_SECTION])
def test_consequential_answer_has_exactly_one_warning(sample_prices, model_section):
    response = _run(
        "Is this asset suitable for my pension fund?",
        "The annualised volatility is 23%." + model_section,
        "generate_risk_summary",
        sample_prices,
    )
    assert response["human_review_required"] is True
    assert response["answer"].lower().count("human review") == 1
    assert "The annualised volatility is 23%." in response["answer"]


def test_question_waits_for_a_warm_up_in_progress(sample_prices):
    """
    Regression test: a question asked while the warm-up thread was still
    importing the libraries failed to import them and lost its documents.
    """
    with ThreadPoolExecutor(max_workers=1) as pool:
        with langchain_agent._import_lock:
            future = pool.submit(
                _run,
                "What was the maximum drawdown?",
                "The maximum drawdown was -1.49%.",
                "calculate_drawdown",
                sample_prices,
            )
            with pytest.raises(FutureTimeout):
                future.result(timeout=0.5)
        assert future.result(timeout=60)["error"] is None


def test_prompt_leaves_human_review_to_the_application():
    answer_format = SYSTEM_PROMPT.split("ANSWER FORMAT")[1]
    assert "review" not in answer_format.lower()
    assert "Do not write a human-review section" in SYSTEM_PROMPT


def test_drawdown_tool_reports_dates():
    prices = pd.Series(
        [100.0, 120.0, 60.0, 110.0],
        index=pd.date_range("2020-01-01", periods=4, freq="D"),
    )
    set_context(prices, "Synthetic test series")
    result = json.loads(calculate_drawdown.invoke({}))
    assert result["peak_date"] == "2020-01-02"
    assert result["trough_date"] == "2020-01-03"
    assert result["recovery_date"] == "not recovered"
    summary = json.loads(generate_risk_summary.invoke({}))
    assert summary["max_drawdown_trough_date"] == "2020-01-03"
    assert result["decline_duration"] == summary["max_drawdown_decline_duration"] == "1 day"


def test_tool_texts_round_the_confidence_level():
    """1 - 0.9 is slightly below 0.1, so truncating it would read as 9%."""
    set_context(pd.Series([100.0, 98.0, 101.0, 97.0, 99.0]), "Synthetic test series", 0.90)
    text = json.loads(calculate_expected_shortfall.invoke({}))["interpretation"]
    assert "On the 10% of worst trading days" in text
    assert "90% VaR" in text


@pytest.mark.parametrize("window", [21, 63])
def test_rolling_volatility_tool_agrees_with_the_dashboard_chart(window):
    df = load_sample("synthetic_energy_stock")
    set_context(df.set_index("Date")["Close"], "Synthetic energy stock", window=window)
    result = json.loads(calculate_rolling_volatility.invoke({}))
    line = rolling_volatility_chart(df, window=window).data[0]

    assert result["window_trading_days"] == window
    assert result["latest_pct"] == f"{line.y[-1]:.2%}"
    assert result["latest_date"] == str(pd.Timestamp(line.x[-1]).date())
    assert result["highest_pct"] == f"{max(line.y):.2%}"
    assert result["lowest_pct"] == f"{min(line.y):.2%}"


def test_rolling_volatility_tool_uses_the_window_in_the_question(sample_prices):
    set_context(sample_prices, "Synthetic test series", window=4)
    result = json.loads(calculate_rolling_volatility.invoke({"window": 2}))
    assert result["window_trading_days"] == 2


def test_rolling_volatility_tool_reports_an_impossible_window(sample_prices):
    set_context(sample_prices, "Synthetic test series")
    result = json.loads(calculate_rolling_volatility.invoke({"window": 21}))
    assert result["error"] == "The window must be between 2 and 4 trading days."


def test_parametric_var_is_not_described_as_a_share_of_past_days(sample_prices):
    set_context(sample_prices, "Synthetic test series", 0.95)
    parametric = json.loads(calculate_var.invoke({"method": "parametric"}))
    historical = json.loads(calculate_var.invoke({"method": "historical"}))
    assert "model estimate, not a count of past days" in parametric["interpretation"]
    assert "Historical VaR" not in parametric["limitations"]
    assert "of the trading days in the sample" in historical["interpretation"]
