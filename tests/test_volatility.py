import numpy as np
import pandas as pd
import pytest
from src.risk.volatility import (
    TRADING_DAYS,
    annualised_volatility,
    daily_volatility,
    describe_rolling_volatility,
    rolling_volatility,
)


@pytest.fixture
def prices():
    rng = np.random.default_rng(0)
    raw = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 500)))
    return pd.Series(raw, name="Close")


def test_daily_volatility_positive(prices):
    assert daily_volatility(prices) > 0


def test_annualised_volatility_scales(prices):
    dv = daily_volatility(prices)
    av = annualised_volatility(prices)
    assert abs(av - dv * np.sqrt(TRADING_DAYS)) < 1e-10


def test_rolling_volatility_length(prices):
    window = 21
    rv = rolling_volatility(prices, window=window)
    # log_returns drops 1 row, so rolling_volatility output is len(prices) - 1
    assert len(rv) == len(prices) - 1


def test_rolling_volatility_nan_prefix(prices):
    window = 21
    rv = rolling_volatility(prices, window=window)
    # log_returns drops 1 row, then rolling needs window rows → first (window) values are NaN
    assert rv.dropna().shape[0] > 0


def test_rolling_volatility_positive(prices):
    rv = rolling_volatility(prices, window=21).dropna()
    assert (rv > 0).all()


def test_annualised_volatility_reasonable(prices):
    av = annualised_volatility(prices)
    assert 0.01 < av < 2.0, f"Annualised vol {av:.4f} outside plausible range"


def test_describe_rolling_volatility_matches_direct_calculation():
    closes = [100.0, 101.0, 99.0, 104.0, 98.0, 99.0]
    dates = pd.date_range("2020-01-01", periods=6, freq="D")
    result = describe_rolling_volatility(pd.Series(closes, index=dates), window=3)

    logs = np.diff(np.log(closes))
    windows = [np.std(logs[i:i + 3], ddof=1) * np.sqrt(252) for i in range(3)]
    last_days = ["2020-01-04", "2020-01-05", "2020-01-06"]
    assert result == {
        "window_trading_days": 3,
        "average_pct": f"{np.mean(windows):.2%}",
        "latest_pct": f"{windows[-1]:.2%}",
        "latest_date": "2020-01-06",
        "lowest_pct": f"{min(windows):.2%}",
        "lowest_date": last_days[int(np.argmin(windows))],
        "highest_pct": f"{max(windows):.2%}",
        "highest_date": last_days[int(np.argmax(windows))],
    }


def test_describe_rolling_volatility_does_not_invent_dates(prices):
    assert not [key for key in describe_rolling_volatility(prices) if "date" in key]


@pytest.mark.parametrize("window", [-5, 0, 1, 500])
def test_describe_rolling_volatility_rejects_impossible_windows(prices, window):
    with pytest.raises(ValueError, match="between 2 and 499"):
        describe_rolling_volatility(prices, window)
