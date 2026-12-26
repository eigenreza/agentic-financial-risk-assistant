"""Tests that the synthetic samples have the properties the documentation claims."""

import numpy as np
import pandas as pd
import pytest

from src.data.sample_data import (
    DATA_DIR,
    generate_sample,
    get_label,
    list_available,
    load_sample,
    trading_dates,
)
from src.data.validators import validate
from src.risk.drawdown import max_drawdown
from src.risk.returns import log_returns
from src.risk.var import historical_var, parametric_var

SAMPLES = list_available()


@pytest.mark.parametrize("name", SAMPLES)
class TestEverySample:
    def test_label_and_file_name_say_synthetic(self, name):
        assert get_label(name).startswith("Synthetic")
        assert name.startswith("synthetic_")
        assert (DATA_DIR / f"{name}.csv").exists()

    def test_committed_csv_matches_generator(self, name):
        saved, generated = load_sample(name), generate_sample(name)
        assert list(saved["Date"]) == list(generated["Date"])
        np.testing.assert_allclose(saved["Close"], generated["Close"], rtol=1e-6)

    def test_passes_validation(self, name):
        assert validate(load_sample(name)) == []

    def test_returns_have_fat_tails(self, name):
        # Excess kurtosis is 0 for a normal distribution.
        returns = log_returns(load_sample(name)["Close"])
        assert returns.kurt() > 1.5

    def test_volatility_clusters(self, name):
        # Under constant volatility this average would be close to 0.
        size = log_returns(load_sample(name)["Close"]).abs()
        average = np.mean([size.autocorr(lag) for lag in range(1, 11)])
        assert average > 0.04

    def test_no_implausible_collapse(self, name):
        prices = load_sample(name)["Close"]
        floor = -0.70 if name == "synthetic_volatility_index" else -0.45
        assert max_drawdown(prices) > floor


@pytest.mark.parametrize(
    "name", [n for n in list_available() if n != "synthetic_volatility_index"]
)
def test_prices_have_no_implausible_two_month_move(name):
    prices = load_sample(name)["Close"]
    moves = prices / prices.shift(42) - 1
    assert moves.max() < 0.40
    assert moves.min() > -0.35


def test_historical_and_parametric_var_disagree():
    """Fat tails: the normal model overstates VaR at 95% and understates it at 99%."""
    prices = load_sample("synthetic_energy_stock")["Close"]
    assert historical_var(prices, 0.95) < parametric_var(prices, 0.95) - 0.001
    assert historical_var(prices, 0.99) > parametric_var(prices, 0.99) + 0.001


def test_trading_dates_skip_weekends_and_public_holidays():
    dates = trading_dates()
    assert dates.dayofweek.max() <= 4
    for month, day in [(1, 1), (5, 1), (12, 25), (12, 26)]:
        assert not ((dates.month == month) & (dates.day == day)).any()
    assert pd.Timestamp("2024-03-29") not in dates  # Good Friday
    assert pd.Timestamp("2024-04-01") not in dates  # Easter Monday
