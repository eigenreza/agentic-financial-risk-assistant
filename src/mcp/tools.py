"""
MCP-style structured tool wrappers for the financial risk engine.

Each wrapper accepts a typed input dict, calls the existing risk functions,
and returns a structured output dict with metadata (tool name, assumptions,
limitations). The MCP server in server.py registers these wrappers, so any MCP
client can use the risk engine without importing it.
"""

import pandas as pd

from src.risk.volatility import (
    annualised_volatility,
    daily_volatility,
    describe_rolling_volatility,
)
from src.risk.drawdown import (
    describe_episode_dates,
    describe_episode_durations,
    max_drawdown_episode,
)
from src.risk.var import describe_var, expected_shortfall, historical_var, parametric_var
from src.risk.returns import simple_returns


# ---------------------------------------------------------------------------
# Input / output types (plain dicts: no external dependency required)
# ---------------------------------------------------------------------------

def mcp_calculate_volatility(prices: pd.Series, annualise: bool = True) -> dict:
    """
    MCP tool: calculate volatility of a price series.

    Input:  prices (pd.Series), annualise (bool, default True)
    Output: structured dict with daily and annualised volatility, metadata
    """
    dv = daily_volatility(prices)
    av = annualised_volatility(prices)

    return {
        "tool": "calculate_volatility",
        "version": "1.0",
        "inputs": {"annualise": annualise},
        "outputs": {
            "daily_volatility": round(dv, 6),
            "annualised_volatility": round(av, 6),
            "annualised_volatility_pct": f"{av:.4%}",
        },
        "metadata": {
            "assumptions": (
                "Volatility is the standard deviation of log returns. "
                "Annualised by multiplying daily volatility by sqrt(252 trading days)."
            ),
            "limitations": (
                "Backward-looking. Does not model volatility clustering or regime changes."
            ),
            "observations_used": len(prices),
        },
    }


def mcp_calculate_rolling_volatility(prices: pd.Series, window: int = 21) -> dict:
    """
    MCP tool: calculate rolling annualised volatility.

    Input:  prices (pd.Series; a DatetimeIndex is needed to report dates),
            window (int, trading days, default 21)
    Output: structured dict with the latest, average, lowest, and highest values, metadata
    """
    return {
        "tool": "calculate_rolling_volatility",
        "version": "1.0",
        "inputs": {"window": window},
        "outputs": describe_rolling_volatility(prices, window),
        "metadata": {
            "assumptions": (
                f"Standard deviation of log returns over the last {window} trading days, "
                "annualised by multiplying by sqrt(252). "
                "Each date is the last day of its window."
            ),
            "limitations": (
                "Backward-looking. A short window reacts quickly but gives a noisy estimate."
            ),
            "observations_used": len(prices),
        },
    }


def mcp_calculate_drawdown(prices: pd.Series) -> dict:
    """
    MCP tool: calculate maximum drawdown and when it happened.

    Input:  prices (pd.Series; a DatetimeIndex is needed to report dates)
    Output: structured dict with max drawdown, peak, trough and recovery dates,
            durations, metadata
    """
    episode = max_drawdown_episode(prices)

    return {
        "tool": "calculate_drawdown",
        "version": "1.0",
        "inputs": {},
        "outputs": {
            "max_drawdown": round(episode.depth, 6),
            "max_drawdown_pct": f"{episode.depth:.4%}",
            **describe_episode_dates(episode),
            **describe_episode_durations(episode),
        },
        "metadata": {
            "assumptions": (
                "Drawdown = (current_price - running_peak) / running_peak. "
                "Maximum drawdown is the worst peak-to-trough decline over the full period. "
                "Recovery is the first close back at or above the peak."
            ),
            "limitations": (
                "Backward-looking. Past drawdowns are not predictive of future drawdowns."
            ),
            "observations_used": len(prices),
        },
    }


def mcp_calculate_var(
    prices: pd.Series,
    confidence: float = 0.95,
    method: str = "historical",
) -> dict:
    """
    MCP tool: calculate Value-at-Risk.

    Input:  prices (pd.Series), confidence (float), method ('historical'|'parametric')
    Output: structured dict with VaR value, interpretation, metadata
    """
    if method == "parametric":
        var_value = parametric_var(prices, confidence)
        method_note = "Gaussian parametric (assumes normally distributed returns)"
    else:
        var_value = historical_var(prices, confidence)
        method_note = "Historical simulation (empirical return distribution)"

    return {
        "tool": "calculate_var",
        "version": "1.0",
        "inputs": {"confidence": confidence, "method": method},
        "outputs": {
            "var": round(var_value, 6),
            "var_pct": f"{var_value:.4%}",
            "confidence_level": confidence,
            "method": method,
            "interpretation": describe_var(f"{var_value:.4%}", confidence, method),
        },
        "metadata": {
            "method_note": method_note,
            "assumptions": (
                "One-day, single-asset VaR. Historical VaR assumes future returns "
                "follow the same distribution as the sample period."
            ),
            "limitations": (
                "VaR does not quantify losses beyond the threshold. "
                "Does not account for liquidity risk. The parametric method ignores fat tails."
            ),
            "observations_used": len(prices),
        },
    }


def mcp_calculate_expected_shortfall(
    prices: pd.Series,
    confidence: float = 0.95,
) -> dict:
    """
    MCP tool: calculate Expected Shortfall (CVaR).

    Input:  prices (pd.Series), confidence (float)
    Output: structured dict with ES value, comparison to VaR, metadata
    """
    es = expected_shortfall(prices, confidence)
    var = historical_var(prices, confidence)

    return {
        "tool": "calculate_expected_shortfall",
        "version": "1.0",
        "inputs": {"confidence": confidence},
        "outputs": {
            "expected_shortfall": round(es, 6),
            "expected_shortfall_pct": f"{es:.4%}",
            "var_pct": f"{var:.4%}",
            "confidence_level": confidence,
            "interpretation": (
                f"On the worst {1 - confidence:.0%} of trading days, "
                f"the average loss is {es:.4%}, "
                f"exceeding the {confidence:.0%} VaR of {var:.4%}."
            ),
        },
        "metadata": {
            "assumptions": (
                "Historical ES: mean of returns in the tail beyond the VaR threshold."
            ),
            "limitations": (
                "Sensitive to extreme observations. "
                "Assumes sample period is representative of future tail behaviour."
            ),
            "observations_used": len(prices),
        },
    }


def mcp_generate_risk_summary(
    prices: pd.Series,
    confidence: float = 0.95,
    dataset_label: str = "Unknown dataset",
) -> dict:
    """
    MCP tool: generate a full risk summary.

    Input:  prices (pd.Series), confidence (float), dataset_label (str)
    Output: structured dict with all key risk metrics and metadata
    """
    r = simple_returns(prices)
    av = annualised_volatility(prices)
    episode = max_drawdown_episode(prices)
    hvar = historical_var(prices, confidence)
    pvar = parametric_var(prices, confidence)
    es = expected_shortfall(prices, confidence)

    return {
        "tool": "generate_risk_summary",
        "version": "1.0",
        "inputs": {"confidence": confidence, "dataset_label": dataset_label},
        "outputs": {
            "dataset": dataset_label,
            "observations": len(prices),
            "mean_daily_return_pct": f"{r.mean():.4%}",
            "annualised_volatility_pct": f"{av:.4%}",
            "max_drawdown_pct": f"{episode.depth:.4%}",
            **{
                f"max_drawdown_{key}": value
                for key, value in {
                    **describe_episode_dates(episode),
                    **describe_episode_durations(episode),
                }.items()
            },
            "historical_var_pct": f"{hvar:.4%}",
            "parametric_var_pct": f"{pvar:.4%}",
            "expected_shortfall_pct": f"{es:.4%}",
            "confidence_level": confidence,
        },
        "metadata": {
            "assumptions": (
                f"All metrics computed from daily closing prices. "
                f"VaR and ES at {confidence:.0%} confidence. "
                "Volatility annualised using sqrt(252) trading days."
            ),
            "limitations": (
                "All metrics are backward-looking. "
                "They describe past behaviour and are not forecasts. "
                "This analysis does not constitute investment advice."
            ),
        },
    }
