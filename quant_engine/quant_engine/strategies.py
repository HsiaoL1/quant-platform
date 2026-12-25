"""Built-in example strategies (from strategies.md)."""

from __future__ import annotations

from collections.abc import Sequence

from .backtest import Signal, Strategy
from .data import Bar
from .indicators import bollinger, macd, rsi, sma


class DualMovingAverageStrategy(Strategy):
    """Buy on golden cross (fast crosses above slow), sell on death cross."""

    def __init__(self, short_period: int = 10, long_period: int = 30) -> None:
        if short_period < 1 or long_period <= short_period:
            raise ValueError("require 1 <= short_period < long_period")
        self.short_period = short_period
        self.long_period = long_period
        self.name = f"dual_ma({short_period},{long_period})"
        self._short: list[float | None] | None = None
        self._long: list[float | None] | None = None

    def prepare(self, bars: Sequence[Bar]) -> None:
        closes = [bar.close for bar in bars]
        self._short = sma(closes, self.short_period)
        self._long = sma(closes, self.long_period)

    def on_bar(self, index: int, bars: Sequence[Bar]) -> Signal | None:
        if index == 0 or self._short is None or self._long is None:
            return None
        s_prev, s_curr = self._short[index - 1], self._short[index]
        l_prev, l_curr = self._long[index - 1], self._long[index]
        if s_prev is None or s_curr is None or l_prev is None or l_curr is None:
            return None
        if s_prev <= l_prev and s_curr > l_curr:
            return Signal.buy("golden cross")
        if s_prev >= l_prev and s_curr < l_curr:
            return Signal.sell("death cross")
        return None


class MacdStrategy(Strategy):
    """Buy when MACD line crosses above signal line; sell on the opposite cross."""

    def __init__(self, fast_period: int = 12, slow_period: int = 26, signal_period: int = 9) -> None:
        if fast_period < 1 or signal_period < 1 or slow_period <= fast_period:
            raise ValueError("require fast_period < slow_period and positive periods")
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.signal_period = signal_period
        self.name = f"macd({fast_period},{slow_period},{signal_period})"
        self._macd: list[float | None] | None = None
        self._signal: list[float | None] | None = None

    def prepare(self, bars: Sequence[Bar]) -> None:
        closes = [bar.close for bar in bars]
        macd_line, signal_line, _ = macd(
            closes, self.fast_period, self.slow_period, self.signal_period
        )
        self._macd = macd_line
        self._signal = signal_line

    def on_bar(self, index: int, bars: Sequence[Bar]) -> Signal | None:
        if index == 0 or self._macd is None or self._signal is None:
            return None
        m_prev, m_curr = self._macd[index - 1], self._macd[index]
        s_prev, s_curr = self._signal[index - 1], self._signal[index]
        if m_prev is None or m_curr is None or s_prev is None or s_curr is None:
            return None
        if m_prev <= s_prev and m_curr > s_curr:
            return Signal.buy("macd cross up")
        if m_prev >= s_prev and m_curr < s_curr:
            return Signal.sell("macd cross down")
        return None


class RsiReversionStrategy(Strategy):
    """Buy when RSI recovers from oversold; sell when it rolls over from overbought."""

    def __init__(self, period: int = 14, oversold: float = 30.0, overbought: float = 70.0) -> None:
        if period < 1:
            raise ValueError("period must be >= 1")
        if not 0.0 < oversold < overbought < 100.0:
            raise ValueError("require 0 < oversold < overbought < 100")
        self.period = period
        self.oversold = oversold
        self.overbought = overbought
        self.name = f"rsi({period},{oversold:g},{overbought:g})"
        self._rsi: list[float | None] | None = None

    def prepare(self, bars: Sequence[Bar]) -> None:
        self._rsi = rsi([bar.close for bar in bars], self.period)

    def on_bar(self, index: int, bars: Sequence[Bar]) -> Signal | None:
        if index == 0 or self._rsi is None:
            return None
        prev, curr = self._rsi[index - 1], self._rsi[index]
        if prev is None or curr is None:
            return None
        if prev < self.oversold and curr >= self.oversold:
            return Signal.buy("rsi recovering from oversold")
        if prev > self.overbought and curr <= self.overbought:
            return Signal.sell("rsi rolling over from overbought")
        return None


class BollingerReversionStrategy(Strategy):
    """Buy when close touches the lower band; sell when it reaches the upper band."""

    def __init__(self, period: int = 20, num_std: float = 2.0) -> None:
        if period < 1:
            raise ValueError("period must be >= 1")
        if num_std <= 0:
            raise ValueError("num_std must be positive")
        self.period = period
        self.num_std = num_std
        self.name = f"bollinger({period},{num_std:g})"
        self._upper: list[float | None] | None = None
        self._lower: list[float | None] | None = None

    def prepare(self, bars: Sequence[Bar]) -> None:
        upper, _, lower = bollinger([bar.close for bar in bars], self.period, self.num_std)
        self._upper = upper
        self._lower = lower

    def on_bar(self, index: int, bars: Sequence[Bar]) -> Signal | None:
        if index == 0 or self._upper is None or self._lower is None:
            return None
        upper, lower = self._upper[index], self._lower[index]
        if upper is None or lower is None:
            return None
        close = bars[index].close
        if close <= lower:
            return Signal.buy("close at lower band")
        if close >= upper:
            return Signal.sell("close at upper band")
        return None
