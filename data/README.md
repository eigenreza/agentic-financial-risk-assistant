# Data Sources

## Overview

This directory contains the time-series data used by the Agentic Financial Risk Assistant.

There are five bundled datasets: an energy stock, a crude oil price, an FX rate, an equity index, and a volatility index. All are **synthetic**: simulated with a GARCH(1,1) model and Student-t shocks. They do not describe any real company, index, or market, and their names say so. Shipping simulated data keeps the project reproducible without downloads, API keys, or redistribution limits.

Real prices can be used at any time, either by uploading a CSV in the app or by adding a file to `data/raw/`. Loading and validation are the same for both.

---

## How the samples are generated

`src/data/sample_data.py` simulates daily log returns with a GARCH(1,1) model and Student-t shocks:

```
r_t = drift + sqrt(h_t) * z_t
h_t = omega + alpha * (r_{t-1} - drift)^2 + beta * h_{t-1}
```

where `z_t` is a Student-t shock scaled to unit variance and `h_t` is the variance on day `t`.

What this gives the data:

- **Volatility clustering.** A large move raises the variance of the following days, so calm and turbulent periods alternate.
- **Fat tails.** Extreme days are more frequent than under a normal distribution. As a result, historical and parametric Value-at-Risk differ: on the energy stock sample the normal model overstates the 95% VaR and understates the 99% VaR.

What the data does not have:

- No link to real market history. Dates are calendar labels only, so a fall in a given month does not correspond to a real event.
- No correlation between the series. Each one is simulated independently.
- No jumps, dividends, or intraday behaviour.

The volatility index sample also reverts towards its starting level, because such indices do not drift like prices.

All seeds are fixed. Seeds and parameters were chosen so that every path stays plausible and no price series collapses.

---

## Datasets

| Dataset | File | Unit | Drift per year | Long-run volatility per year |
|---|---|---|---|---|
| Synthetic energy stock | `data/raw/synthetic_energy_stock.csv` | Index points, start 100 | 7% | 28% |
| Synthetic crude oil price | `data/raw/synthetic_crude_oil.csv` | USD per barrel, start 70 | 4% | 32% |
| Synthetic FX rate (USD/NOK style) | `data/raw/synthetic_usd_nok.csv` | NOK per 1 USD, start 8 | 1% | 10% |
| Synthetic equity index | `data/raw/synthetic_equity_index.csv` | Index points, start 1000 | 8% | 16% |
| Synthetic volatility index | `data/raw/synthetic_volatility_index.csv` | Percentage points, start 18 | none, mean-reverting | 80% |

Every file has the columns `Date` and `Close` and 1,793 daily observations from 2018-01-02 to 2024-12-31. These are model parameters. The volatility measured on one simulated path differs from its long-run value.

The calendar contains weekdays only and leaves out the public holidays on which most European exchanges are closed: New Year's Day, Good Friday, Easter Monday, 1 May, 25 December, and 26 December.

To regenerate the files:

```bash
python -m src.data.sample_data
```

---

## Using real data

Upload any CSV with a date column and a price column in the app sidebar, and enter the column names if they differ from `Date` and `Close`.

To download daily closing prices, one option is `yfinance`:

```bash
pip install yfinance
```

```python
import yfinance as yf

df = yf.Ticker("YOUR_TICKER").history(start="2018-01-01", end="2024-12-31")
df.index = df.index.tz_localize(None)
df[["Close"]].rename_axis("Date").to_csv("my_prices.csv")
```

Check the provider's terms before redistributing downloaded data, and do not commit it to this repository.

---

## Properties checked by the tests

1. Trading days only, no weekends or public holidays
2. No missing values, and all prices strictly positive
3. The committed CSV files match the generator output
4. Fat tails and volatility clustering are present in every series

---

## Directory structure

```
data/
├── raw/                  # Synthetic sample files
│   ├── synthetic_energy_stock.csv
│   ├── synthetic_crude_oil.csv
│   ├── synthetic_usd_nok.csv
│   ├── synthetic_equity_index.csv
│   └── synthetic_volatility_index.csv
├── processed/            # Document index (generated)
└── README.md             # This file
```

This file is part of the document set the agent retrieves from, so it can answer questions about where the data comes from.
