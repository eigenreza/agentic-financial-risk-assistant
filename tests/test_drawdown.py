import pandas as pd
import pytest
from src.risk.drawdown import (
    describe_episode_dates,
    describe_episode_durations,
    drawdown_series,
    max_drawdown,
    max_drawdown_date,
    max_drawdown_episode,
    wealth_index,
)


@pytest.fixture
def rising_prices():
    return pd.Series([100.0, 110.0, 120.0, 130.0], name="Close")


@pytest.fixture
def crash_prices():
    # rises to 200, crashes back to 100
    return pd.Series([100.0, 150.0, 200.0, 100.0], name="Close")


def test_wealth_index_starts_at_one(rising_prices):
    wi = wealth_index(rising_prices)
    assert abs(wi.iloc[0] - 1.0) < 1e-10


def test_drawdown_series_non_positive(rising_prices):
    dd = drawdown_series(rising_prices)
    assert (dd <= 0).all()


def test_drawdown_zero_for_rising_prices(rising_prices):
    dd = drawdown_series(rising_prices)
    assert (dd == 0).all()


def test_max_drawdown_negative(crash_prices):
    mdd = max_drawdown(crash_prices)
    assert mdd < 0


def test_max_drawdown_known_value(crash_prices):
    # peak is 200, trough is 100 → drawdown = (100 - 200) / 200 = -0.5
    mdd = max_drawdown(crash_prices)
    assert abs(mdd - (-0.5)) < 1e-10


def test_max_drawdown_date_type(crash_prices):
    prices_with_index = crash_prices.copy()
    prices_with_index.index = pd.date_range("2020-01-01", periods=4, freq="D")
    date = max_drawdown_date(prices_with_index)
    assert isinstance(date, pd.Timestamp)


def test_max_drawdown_range(crash_prices):
    mdd = max_drawdown(crash_prices)
    assert -1.0 <= mdd <= 0.0


# ---------------------------------------------------------------------------
# Peak, trough, and recovery dates
# ---------------------------------------------------------------------------

def _dated(values):
    return pd.Series(values, index=pd.date_range("2020-01-01", periods=len(values), freq="D"))


def test_episode_dates_with_recovery():
    episode = max_drawdown_episode(_dated([100.0, 120.0, 90.0, 60.0, 100.0, 125.0]))
    assert episode.depth == pytest.approx(-0.5)
    assert episode.peak == pd.Timestamp("2020-01-02")
    assert episode.trough == pd.Timestamp("2020-01-04")
    assert episode.recovery == pd.Timestamp("2020-01-06")


def test_episode_not_recovered():
    episode = max_drawdown_episode(_dated([100.0, 120.0, 60.0, 110.0]))
    assert episode.recovery is None
    assert describe_episode_dates(episode) == {
        "peak_date": "2020-01-02",
        "trough_date": "2020-01-03",
        "recovery_date": "not recovered",
    }


def test_episode_peak_is_last_visit_to_the_high():
    episode = max_drawdown_episode(_dated([100.0, 120.0, 110.0, 120.0, 60.0]))
    assert episode.peak == pd.Timestamp("2020-01-04")


def test_episode_ignores_smaller_later_drawdown():
    episode = max_drawdown_episode(_dated([100.0, 50.0, 200.0, 180.0]))
    assert episode.trough == pd.Timestamp("2020-01-02")
    assert episode.recovery == pd.Timestamp("2020-01-03")


def test_episode_without_any_drawdown(rising_prices):
    episode = max_drawdown_episode(rising_prices)
    assert episode.depth == 0
    assert (episode.peak, episode.trough, episode.recovery) == (None, None, None)
    assert describe_episode_dates(episode)["trough_date"] == "no drawdown in this period"


def test_episode_matches_max_drawdown(crash_prices):
    episode = max_drawdown_episode(crash_prices)
    assert episode.depth == max_drawdown(crash_prices)
    assert episode.trough == max_drawdown_date(crash_prices)


def test_episode_durations_count_calendar_days():
    dates = pd.to_datetime(["2020-01-01", "2020-01-31", "2020-03-01", "2020-12-31"])
    episode = max_drawdown_episode(pd.Series([100.0, 120.0, 60.0, 130.0], index=dates))
    assert describe_episode_durations(episode) == {
        "decline_duration": "30 days",
        "recovery_duration": "305 days (about 10 months)",
        "total_duration": "335 days (about 11 months)",
    }


def test_episode_durations_without_recovery():
    durations = describe_episode_durations(
        max_drawdown_episode(_dated([100.0, 120.0, 60.0, 110.0]))
    )
    assert durations["decline_duration"] == "1 day"
    assert durations["recovery_duration"] == "not recovered"
    assert durations["total_duration"] == "not recovered"


def test_episode_durations_without_dates_or_drawdown(rising_prices, crash_prices):
    flat = describe_episode_durations(max_drawdown_episode(rising_prices))
    undated = describe_episode_durations(
        max_drawdown_episode(crash_prices)
    )
    assert set(flat.values()) == {"no drawdown in this period"}
    assert "not available" in undated["decline_duration"]
