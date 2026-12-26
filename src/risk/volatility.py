"""Daily and annualised volatility calculations."""

import numpy as np
import pandas as pd

from src.risk.returns import log_returns

TRADING_DAYS = 252


def daily_volatility(prices: pd.Series) -> float:
    """Standard deviation of log returns."""
    return float(log_returns(prices).std())


def annualised_volatility(prices: pd.Series) -> float:
    """Daily volatility scaled to annual: sigma_daily * sqrt(252)."""
    return daily_volatility(prices) * np.sqrt(TRADING_DAYS)


def rolling_volatility(prices: pd.Series, window: int = 21) -> pd.Series:
    """Rolling annualised volatility of log returns over the given window."""
    lr = log_returns(prices)
    return lr.rolling(window).std() * np.sqrt(TRADING_DAYS)


def describe_rolling_volatility(prices: pd.Series, window: int = 21) -> dict:
    """
    Latest, average, lowest, and highest rolling annualised volatility.

    Dates are given when prices carries a DatetimeIndex. Each date is the last
    day of its window.
    """
    longest = len(prices) - 1
    if not 2 <= window <= longest:
        raise ValueError(f"The window must be between 2 and {longest} trading days.")

    series = rolling_volatility(prices, window).dropna()
    points = {
        "latest": (series.index[-1], series.iloc[-1]),
        "lowest": (series.idxmin(), series.min()),
        "highest": (series.idxmax(), series.max()),
    }
    result = {"window_trading_days": window, "average_pct": f"{series.mean():.2%}"}
    for name, (day, value) in points.items():
        result[f"{name}_pct"] = f"{value:.2%}"
        if isinstance(day, pd.Timestamp):
            result[f"{name}_date"] = day.strftime("%Y-%m-%d")
    return result
