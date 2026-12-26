"""Drawdown series, maximum drawdown, and the dates of the worst episode."""

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class DrawdownEpisode:
    """
    The worst peak-to-trough decline in a price series.

    Peak, trough, and recovery are index labels: timestamps when the series has
    a DatetimeIndex. All three are None when the price never falls below a
    previous peak. Recovery is None when the price has not returned to the peak
    level by the end of the series.
    """

    depth: float
    peak: object | None
    trough: object | None
    recovery: object | None


def wealth_index(prices: pd.Series) -> pd.Series:
    """Normalised cumulative wealth starting at 1.0."""
    return prices / prices.iloc[0]


def running_maximum(prices: pd.Series) -> pd.Series:
    """Cumulative maximum of the wealth index up to each point."""
    return wealth_index(prices).cummax()


def drawdown_series(prices: pd.Series) -> pd.Series:
    """
    Drawdown at each point: (current_wealth - peak_wealth) / peak_wealth.
    Values are <= 0.
    """
    wi = wealth_index(prices)
    peak = wi.cummax()
    return (wi - peak) / peak


def max_drawdown(prices: pd.Series) -> float:
    """Maximum (most negative) drawdown value over the full series."""
    return float(drawdown_series(prices).min())


def max_drawdown_date(prices: pd.Series) -> pd.Timestamp:
    """Date at which the maximum drawdown trough occurred."""
    dd = drawdown_series(prices)
    return dd.idxmin()


def max_drawdown_episode(prices: pd.Series) -> DrawdownEpisode:
    """
    Depth, peak, trough, and recovery of the maximum drawdown.

    The peak is the last time the price stood at its running maximum before the
    trough. The recovery is the first time after the trough that the price is
    back at or above that peak.
    """
    dd = drawdown_series(prices)
    depth = float(dd.min())
    if depth == 0:
        return DrawdownEpisode(depth=0.0, peak=None, trough=None, recovery=None)

    trough_pos = int(dd.to_numpy().argmin())
    up_to_trough = prices.iloc[: trough_pos + 1]
    peak_price = up_to_trough.max()
    peak = up_to_trough[up_to_trough == peak_price].index[-1]

    after_trough = prices.iloc[trough_pos:]
    recovered = after_trough[after_trough >= peak_price]
    return DrawdownEpisode(
        depth=depth,
        peak=peak,
        trough=prices.index[trough_pos],
        recovery=recovered.index[0] if len(recovered) else None,
    )


def describe_episode_dates(episode: DrawdownEpisode) -> dict[str, str]:
    """Format the episode dates as text for tool output and the dashboard."""

    def _text(label: object | None, missing: str) -> str:
        if label is None:
            return missing
        if isinstance(label, pd.Timestamp):
            return label.strftime("%Y-%m-%d")
        return "not available (series has no dates)"

    no_drawdown = episode.trough is None
    missing = "no drawdown in this period" if no_drawdown else "not recovered"
    return {
        "peak_date": _text(episode.peak, missing),
        "trough_date": _text(episode.trough, missing),
        "recovery_date": _text(episode.recovery, missing),
    }


def describe_episode_durations(episode: DrawdownEpisode) -> dict[str, str]:
    """
    Format how long the decline, the recovery, and both together took.

    Calendar time: peak to trough, trough to recovery, and peak to recovery.
    """

    def _text(start: object | None, end: object | None) -> str:
        if episode.trough is None:
            return "no drawdown in this period"
        if end is None:
            return "not recovered"
        if not (isinstance(start, pd.Timestamp) and isinstance(end, pd.Timestamp)):
            return "not available (series has no dates)"
        days = (end - start).days
        text = f"{days} day" if days == 1 else f"{days} days"
        return text if days < 60 else f"{text} (about {days / 30.44:.0f} months)"

    return {
        "decline_duration": _text(episode.peak, episode.trough),
        "recovery_duration": _text(episode.trough, episode.recovery),
        "total_duration": _text(episode.peak, episode.recovery),
    }
