"""Minimal event-driven quantitative backtesting engine (stdlib only)."""

from .backtest import (
    BacktestConfig,
    BacktestEngine,
    BacktestResult,
    Fill,
    Signal,
    Strategy,
    Trade,
)
from .data import Bar, generate_synthetic_bars, load_csv, write_csv
from .indicators import bollinger, ema, macd, rsi, sma
from .metrics import compute_metrics

__all__ = [
    "Bar",
    "BacktestConfig",
    "BacktestEngine",
    "BacktestResult",
    "Fill",
    "Signal",
    "Strategy",
    "Trade",
    "bollinger",
    "compute_metrics",
    "ema",
    "generate_synthetic_bars",
    "load_csv",
    "macd",
    "rsi",
    "sma",
    "write_csv",
]
