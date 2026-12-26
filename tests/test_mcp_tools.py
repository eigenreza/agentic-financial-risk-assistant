"""Tests for the MCP-style tool and resource access layer."""

import asyncio
import json

import pytest
import pandas as pd
import numpy as np
from src.mcp.tools import (
    mcp_calculate_rolling_volatility,
    mcp_calculate_volatility,
    mcp_calculate_drawdown,
    mcp_calculate_var,
    mcp_calculate_expected_shortfall,
    mcp_generate_risk_summary,
)
from src.mcp.resources import read_resource, list_resources
from src.data.sample_data import load_sample


@pytest.fixture
def prices():
    rng = np.random.default_rng(42)
    raw = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 500)))
    return pd.Series(raw, name="Close")


@pytest.fixture
def energy_prices():
    return load_sample("synthetic_energy_stock").set_index("Date")["Close"]


# ── Tool: calculate_volatility ────────────────────────────────────────────────

class TestMcpVolatility:
    def test_returns_structured_output(self, prices):
        result = mcp_calculate_volatility(prices)
        assert result["tool"] == "calculate_volatility"
        assert "outputs" in result
        assert "metadata" in result

    def test_outputs_contain_required_fields(self, prices):
        out = mcp_calculate_volatility(prices)["outputs"]
        assert "daily_volatility" in out
        assert "annualised_volatility" in out
        assert "annualised_volatility_pct" in out

    def test_annualised_vol_positive(self, prices):
        out = mcp_calculate_volatility(prices)["outputs"]
        assert out["annualised_volatility"] > 0

    def test_metadata_present(self, prices):
        meta = mcp_calculate_volatility(prices)["metadata"]
        assert "assumptions" in meta
        assert "limitations" in meta
        assert meta["observations_used"] == len(prices)

    def test_sample_vol_reasonable(self, energy_prices):
        out = mcp_calculate_volatility(energy_prices)["outputs"]
        assert 0.15 < out["annualised_volatility"] < 0.40


# ── Tool: calculate_rolling_volatility ────────────────────────────────────────

class TestMcpRollingVolatility:
    def test_reports_values_and_dates(self, energy_prices):
        result = mcp_calculate_rolling_volatility(energy_prices, window=21)
        out = result["outputs"]
        assert result["inputs"] == {"window": 21}
        assert out["window_trading_days"] == 21
        assert out["latest_date"] == energy_prices.index[-1].strftime("%Y-%m-%d")
        assert result["metadata"]["observations_used"] == len(energy_prices)


# ── Tool: calculate_drawdown ──────────────────────────────────────────────────

class TestMcpDrawdown:
    def test_returns_structured_output(self, prices):
        result = mcp_calculate_drawdown(prices)
        assert result["tool"] == "calculate_drawdown"
        assert "outputs" in result

    def test_max_drawdown_negative(self, prices):
        out = mcp_calculate_drawdown(prices)["outputs"]
        assert out["max_drawdown"] <= 0

    def test_max_drawdown_in_range(self, prices):
        out = mcp_calculate_drawdown(prices)["outputs"]
        assert -1.0 <= out["max_drawdown"] <= 0.0

    def test_metadata_observations(self, prices):
        meta = mcp_calculate_drawdown(prices)["metadata"]
        assert meta["observations_used"] == len(prices)

    def test_dates_reported_for_dated_series(self, energy_prices):
        out = mcp_calculate_drawdown(energy_prices)["outputs"]
        peak = pd.Timestamp(out["peak_date"])
        trough = pd.Timestamp(out["trough_date"])
        assert energy_prices.index[0] <= peak < trough <= energy_prices.index[-1]
        assert "recovery_date" in out

    def test_undated_series_does_not_invent_dates(self, prices):
        out = mcp_calculate_drawdown(prices)["outputs"]
        assert "not available" in out["peak_date"]
        assert "not available" in out["trough_date"]


# ── Tool: calculate_var ───────────────────────────────────────────────────────

class TestMcpVar:
    def test_returns_structured_output(self, prices):
        result = mcp_calculate_var(prices)
        assert result["tool"] == "calculate_var"
        assert "outputs" in result

    def test_var_positive(self, prices):
        out = mcp_calculate_var(prices)["outputs"]
        assert out["var"] > 0

    def test_confidence_in_output(self, prices):
        out = mcp_calculate_var(prices, confidence=0.99)["outputs"]
        assert out["confidence_level"] == 0.99

    def test_historical_method_recorded(self, prices):
        out = mcp_calculate_var(prices, method="historical")["outputs"]
        assert out["method"] == "historical"

    def test_parametric_method_recorded(self, prices):
        out = mcp_calculate_var(prices, method="parametric")["outputs"]
        assert out["method"] == "parametric"

    def test_interpretation_matches_the_method(self, prices):
        historical = mcp_calculate_var(prices)["outputs"]
        parametric = mcp_calculate_var(prices, method="parametric")["outputs"]
        assert "of the trading days in the sample" in historical["interpretation"]
        assert "model estimate, not a count of past days" in parametric["interpretation"]

    def test_interpretation_string_present(self, prices):
        out = mcp_calculate_var(prices)["outputs"]
        assert isinstance(out["interpretation"], str)
        assert len(out["interpretation"]) > 10

    def test_invalid_input_handled(self):
        tiny = pd.Series([100.0, 101.0])  # too few for meaningful VaR
        result = mcp_calculate_var(tiny)
        # Should return a result dict, not raise
        assert "tool" in result


# ── Tool: calculate_expected_shortfall ────────────────────────────────────────

class TestMcpES:
    def test_returns_structured_output(self, prices):
        result = mcp_calculate_expected_shortfall(prices)
        assert result["tool"] == "calculate_expected_shortfall"

    def test_es_positive(self, prices):
        out = mcp_calculate_expected_shortfall(prices)["outputs"]
        assert out["expected_shortfall"] > 0

    def test_es_exceeds_var(self, prices):
        out = mcp_calculate_expected_shortfall(prices)["outputs"]
        es = out["expected_shortfall"]
        var_val = float(out["var_pct"].strip("%")) / 100
        assert es >= var_val - 1e-9


# ── Tool: generate_risk_summary ───────────────────────────────────────────────

class TestMcpRiskSummary:
    def test_returns_structured_output(self, prices):
        result = mcp_generate_risk_summary(prices)
        assert result["tool"] == "generate_risk_summary"

    def test_all_metrics_present(self, prices):
        out = mcp_generate_risk_summary(prices)["outputs"]
        for key in [
            "annualised_volatility_pct",
            "max_drawdown_pct",
            "historical_var_pct",
            "parametric_var_pct",
            "expected_shortfall_pct",
            "mean_daily_return_pct",
            "observations",
        ]:
            assert key in out, f"Missing key: {key}"

    def test_dataset_label_in_output(self, prices):
        out = mcp_generate_risk_summary(prices, dataset_label="Test Asset")["outputs"]
        assert out["dataset"] == "Test Asset"

    def test_summary_includes_drawdown_dates(self, energy_prices):
        summary = mcp_generate_risk_summary(energy_prices)["outputs"]
        drawdown = mcp_calculate_drawdown(energy_prices)["outputs"]
        for key in ("peak_date", "trough_date", "recovery_date", "total_duration"):
            assert summary[f"max_drawdown_{key}"] == drawdown[key]

    def test_limitations_present(self, prices):
        meta = mcp_generate_risk_summary(prices)["metadata"]
        assert "limitations" in meta
        assert "investment advice" in meta["limitations"]


# ── Resources ─────────────────────────────────────────────────────────────────

class TestMcpServer:
    def test_server_defaults_to_labelled_synthetic_sample(self):
        from src.mcp.server import handle_call_tool

        content = asyncio.run(handle_call_tool("generate_risk_summary", {}))
        out = json.loads(content[0].text)["outputs"]
        assert out["dataset"] == "Synthetic energy stock"
        assert pd.Timestamp(out["max_drawdown_trough_date"])

    def test_every_listed_tool_can_be_called(self):
        from src.mcp.server import handle_call_tool, handle_list_tools

        names = [tool.name for tool in asyncio.run(handle_list_tools())]
        assert "calculate_rolling_volatility" in names
        for name in names:
            content = asyncio.run(handle_call_tool(name, {}))
            assert json.loads(content[0].text)["tool"] == name
            assert "error" not in json.loads(content[0].text)

    def test_impossible_window_is_reported(self):
        from src.mcp.server import handle_call_tool

        content = asyncio.run(
            handle_call_tool("calculate_rolling_volatility", {"window": 1})
        )
        assert "between 2 and" in json.loads(content[0].text)["error"]


class TestMcpResources:
    def test_list_resources_returns_list(self):
        resources = list_resources()
        assert isinstance(resources, list)
        assert len(resources) > 0

    def test_list_resources_has_required_fields(self):
        for r in list_resources():
            assert "name" in r
            assert "uri" in r
            assert "description" in r
            assert "available" in r

    def test_data_readme_available(self):
        result = read_resource("data_readme")
        assert result["available"] is True
        assert result["content"] is not None
        assert len(result["content"]) > 100

    def test_data_readme_content_meaningful(self):
        result = read_resource("data_readme")
        assert "synthetic" in result["content"].lower()

    def test_unknown_resource_returns_error(self):
        result = read_resource("nonexistent_resource")
        assert result["available"] is False
        assert result["error"] is not None

    def test_resource_uri_present(self):
        result = read_resource("data_readme")
        assert result["uri"] is not None
        assert "README" in result["uri"]
