"""Technical indicators. All functions return lists aligned with the input,
using None for warm-up periods where the indicator is not yet defined."""

from __future__ import annotations

import math
from collections.abc import Sequence

Number = float | int


def _validate_period(period: int) -> None:
    if period < 1:
        raise ValueError("period must be >= 1")


def sma(values: Sequence[Number], period: int) -> list[float | None]:
    """Simple moving average."""
    _validate_period(period)
    out: list[float | None] = [None] * len(values)
    window_sum = 0.0
    for i, value in enumerate(values):
        window_sum += float(value)
        if i >= period:
            window_sum -= float(values[i - period])
        if i >= period - 1:
            out[i] = window_sum / period
    return out


def ema(values: Sequence[Number], period: int) -> list[float | None]:
    """Exponential moving average seeded with the SMA of the first window."""
    _validate_period(period)
    out: list[float | None] = [None] * len(values)
    if len(values) < period:
        return out

    prev = sum(float(v) for v in values[:period]) / period
    out[period - 1] = prev
    k = 2.0 / (period + 1)
    for i in range(period, len(values)):
        prev = float(values[i]) * k + prev * (1.0 - k)
        out[i] = prev
    return out


def rsi(values: Sequence[Number], period: int = 14) -> list[float | None]:
    """Wilder's Relative Strength Index."""
    _validate_period(period)
    n = len(values)
    out: list[float | None] = [None] * n
    if n <= period:
        return out

    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        delta = float(values[i]) - float(values[i - 1])
        if delta >= 0:
            gains += delta
        else:
            losses -= delta
    avg_gain = gains / period
    avg_loss = losses / period
    out[period] = _rsi_value(avg_gain, avg_loss)

    for i in range(period + 1, n):
        delta = float(values[i]) - float(values[i - 1])
        gain = delta if delta > 0 else 0.0
        loss = -delta if delta < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        out[i] = _rsi_value(avg_gain, avg_loss)
    return out


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def macd(
    values: Sequence[Number],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """MACD line, signal line and histogram."""
    _validate_period(fast)
    _validate_period(slow)
    _validate_period(signal)
    if fast >= slow:
        raise ValueError("fast period must be smaller than slow period")

    n = len(values)
    fast_ema = ema(values, fast)
    slow_ema = ema(values, slow)
    macd_line: list[float | None] = [
        None if f is None or s is None else f - s for f, s in zip(fast_ema, slow_ema)
    ]

    signal_line: list[float | None] = [None] * n
    histogram: list[float | None] = [None] * n
    first = next((i for i, v in enumerate(macd_line) if v is not None), None)
    if first is None:
        return macd_line, signal_line, histogram

    valid = [v for v in macd_line[first:] if v is not None]
    sig = ema(valid, signal)
    for offset, value in enumerate(sig):
        if value is not None:
            idx = first + offset
            signal_line[idx] = value
            histogram[idx] = valid[offset] - value
    return macd_line, signal_line, histogram


def bollinger(
    values: Sequence[Number],
    period: int = 20,
    num_std: float = 2.0,
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """Bollinger Bands: (upper, middle, lower), population std dev."""
    _validate_period(period)
    if num_std <= 0:
        raise ValueError("num_std must be positive")

    n = len(values)
    upper: list[float | None] = [None] * n
    middle: list[float | None] = [None] * n
    lower: list[float | None] = [None] * n
    for i in range(period - 1, n):
        window = [float(v) for v in values[i - period + 1 : i + 1]]
        mean = sum(window) / period
        variance = sum((x - mean) ** 2 for x in window) / period
        std = math.sqrt(variance)
        middle[i] = mean
        upper[i] = mean + num_std * std
        lower[i] = mean - num_std * std
    return upper, middle, lower
