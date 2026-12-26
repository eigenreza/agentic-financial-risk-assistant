"""
Generate and load synthetic financial time-series sample data.

Returns follow a GARCH(1,1) process with Student-t shocks, so every series has
volatility clustering and fat tails. No series represents a real company,
index, or market history. Fixed random seeds make the output reproducible.
"""

import numpy as np
import pandas as pd
from pandas.tseries.holiday import (
    AbstractHolidayCalendar,
    EasterMonday,
    GoodFriday,
    Holiday,
)
from pandas.tseries.offsets import CustomBusinessDay
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent.parent / "data" / "raw"

START_DATE = "2018-01-02"
END_DATE = "2024-12-31"
TRADING_DAYS = 252
BASE_SEED = 42

# mu:             annual drift
# sigma:          long-run annual volatility
# alpha, beta:    GARCH(1,1) reaction and persistence (alpha + beta < 1)
# nu:             Student-t degrees of freedom (lower means fatter tails)
# mean_reversion: daily pull of the log level towards log(s0); 0 for prices
_ASSET_PARAMS = {
    "synthetic_energy_stock": {
        "label": "Synthetic energy stock",
        "s0": 100.0,
        "mu": 0.07,
        "sigma": 0.28,
        "alpha": 0.09,
        "beta": 0.89,
        "nu": 5,
        "mean_reversion": 0.0,
        "seed_offset": 311,
    },
    "synthetic_crude_oil": {
        "label": "Synthetic crude oil price",
        "s0": 70.0,
        "mu": 0.04,
        "sigma": 0.32,
        "alpha": 0.09,
        "beta": 0.89,
        "nu": 5,
        "mean_reversion": 0.0,
        "seed_offset": 15,
    },
    "synthetic_usd_nok": {
        "label": "Synthetic FX rate (USD/NOK style)",
        "s0": 8.0,
        "mu": 0.01,
        "sigma": 0.10,
        "alpha": 0.06,
        "beta": 0.92,
        "nu": 6,
        "mean_reversion": 0.0,
        "seed_offset": 9,
    },
    "synthetic_equity_index": {
        "label": "Synthetic equity index",
        "s0": 1000.0,
        "mu": 0.08,
        "sigma": 0.16,
        "alpha": 0.10,
        "beta": 0.88,
        "nu": 5,
        "mean_reversion": 0.0,
        "seed_offset": 2,
    },
    "synthetic_volatility_index": {
        "label": "Synthetic volatility index",
        "s0": 18.0,
        "mu": 0.0,
        "sigma": 0.80,
        "alpha": 0.10,
        "beta": 0.82,
        "nu": 5,
        "mean_reversion": 0.03,
        "seed_offset": 20,
    },
}


class SampleHolidayCalendar(AbstractHolidayCalendar):
    """Public holidays on which most European exchanges are closed."""

    rules = [
        Holiday("New Year's Day", month=1, day=1),
        GoodFriday,
        EasterMonday,
        Holiday("Labour Day", month=5, day=1),
        Holiday("Christmas Day", month=12, day=25),
        Holiday("Boxing Day", month=12, day=26),
    ]


def trading_dates(start: str = START_DATE, end: str = END_DATE) -> pd.DatetimeIndex:
    """Weekdays between start and end, excluding public holidays."""
    return pd.date_range(
        start, end, freq=CustomBusinessDay(calendar=SampleHolidayCalendar())
    )


def _generate_garch_series(
    s0: float,
    mu: float,
    sigma: float,
    alpha: float,
    beta: float,
    nu: float,
    mean_reversion: float,
    n: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """
    Simulate n prices whose log returns follow GARCH(1,1) with Student-t shocks:

        r_t = drift + sqrt(h_t) * z_t
        h_t = omega + alpha * (sqrt(h_{t-1}) * z_{t-1})^2 + beta * h_{t-1}

    omega is set so that the long-run variance equals sigma^2 / 252, and the
    shocks are scaled to unit variance.
    """
    long_run_variance = sigma**2 / TRADING_DAYS
    omega = long_run_variance * (1 - alpha - beta)
    drift = 0.0 if mean_reversion else (mu - 0.5 * sigma**2) / TRADING_DAYS
    shocks = rng.standard_t(nu, n - 1) * np.sqrt((nu - 2) / nu)

    log_s0 = np.log(s0)
    log_prices = np.empty(n)
    log_prices[0] = log_s0
    variance = long_run_variance
    for t in range(1, n):
        innovation = np.sqrt(variance) * shocks[t - 1]
        pull = mean_reversion * (log_s0 - log_prices[t - 1])
        log_prices[t] = log_prices[t - 1] + drift + pull + innovation
        variance = omega + alpha * innovation**2 + beta * variance
    return np.exp(log_prices)


def generate_sample(name: str) -> pd.DataFrame:
    """Return a DataFrame with Date and Close columns for the named sample."""
    if name not in _ASSET_PARAMS:
        raise ValueError(
            f"Unknown sample dataset: {name!r}. Available: {list_available()}"
        )

    params = dict(_ASSET_PARAMS[name])
    params.pop("label")
    rng = np.random.default_rng(BASE_SEED + params.pop("seed_offset"))
    dates = trading_dates()
    prices = _generate_garch_series(n=len(dates), rng=rng, **params)
    return pd.DataFrame({"Date": dates, "Close": prices.round(4)})


def save_all_samples() -> None:
    """Write all synthetic CSVs to data/raw/ (idempotent)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for name in _ASSET_PARAMS:
        generate_sample(name).to_csv(DATA_DIR / f"{name}.csv", index=False)


def load_sample(name: str) -> pd.DataFrame:
    """Load a sample CSV, generating it on disk if it does not exist."""
    path = DATA_DIR / f"{name}.csv"
    if not path.exists():
        save_all_samples()
    df = pd.read_csv(path, parse_dates=["Date"])
    return df.sort_values("Date").reset_index(drop=True)


def list_available() -> list[str]:
    return list(_ASSET_PARAMS.keys())


def get_label(name: str) -> str:
    return _ASSET_PARAMS[name]["label"]


if __name__ == "__main__":
    save_all_samples()
