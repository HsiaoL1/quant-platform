"""Event-driven backtesting engine.

Timing model (long-only spot):
- A strategy observes the close of bar i and may emit a Signal.
- Signals are executed at the OPEN of bar i+1 to avoid lookahead bias.
- Buys spend a fraction of available cash, pays fees and slippage.
- Sells close the entire position.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from .data import Bar
from .metrics import compute_metrics


@dataclass(frozen=True, slots=True)
class Signal:
    action: str  # "buy" or "sell"
    reason: str = ""

    def __post_init__(self) -> None:
        if self.action not in ("buy", "sell"):
            raise ValueError("action must be 'buy' or 'sell'")

    @classmethod
    def buy(cls, reason: str = "") -> "Signal":
        return cls("buy", reason)

    @classmethod
    def sell(cls, reason: str = "") -> "Signal":
        return cls("sell", reason)


class Strategy(ABC):
    """Base class for strategies.

    ``prepare`` is called once with the full history so indicators can be
    precomputed; ``on_bar`` is called for each bar with the history up to and
    including that bar (index == len(seen)-1).
    """

    name: str = "strategy"

    def prepare(self, bars: Sequence[Bar]) -> None:  # noqa: B027 - optional hook
        """Optional precomputation hook; defaults to doing nothing."""

    @abstractmethod
    def on_bar(self, index: int, bars: Sequence[Bar]) -> Signal | None:
        """Return a signal generated after bar `index` closes."""


@dataclass(frozen=True, slots=True)
class BacktestConfig:
    initial_cash: float = 10_000.0
    fee_rate: float = 0.001
    slippage_bps: float = 5.0
    position_fraction: float = 1.0

    def __post_init__(self) -> None:
        if self.initial_cash <= 0:
            raise ValueError("initial_cash must be positive")
        if not 0.0 <= self.fee_rate < 1.0:
            raise ValueError("fee_rate must be in [0, 1)")
        if self.slippage_bps < 0:
            raise ValueError("slippage_bps must be >= 0")
        if not 0.0 < self.position_fraction <= 1.0:
            raise ValueError("position_fraction must be in (0, 1]")


@dataclass(frozen=True, slots=True)
class Fill:
    timestamp: datetime
    side: str
    price: float
    quantity: float
    notional: float
    fee: float


@dataclass(frozen=True, slots=True)
class Trade:
    entry_time: datetime
    exit_time: datetime
    entry_price: float
    exit_price: float
    quantity: float
    pnl: float
    pnl_pct: float


@dataclass(slots=True)
class BacktestResult:
    strategy: str
    config: BacktestConfig
    bars: list[Bar]
    fills: list[Fill]
    trades: list[Trade]
    equity_curve: list[float]

    @property
    def final_equity(self) -> float:
        return self.equity_curve[-1]

    def metrics(self) -> dict[str, float]:
        return compute_metrics(
            self.config.initial_cash,
            self.equity_curve,
            [trade.pnl for trade in self.trades],
        )


class BacktestEngine:
    def __init__(self, config: BacktestConfig | None = None) -> None:
        self.config = config or BacktestConfig()

    def run(self, bars: Sequence[Bar], strategy: Strategy) -> BacktestResult:
        if not bars:
            raise ValueError("bars must not be empty")

        cfg = self.config
        strategy.prepare(bars)
        slip = cfg.slippage_bps / 10_000.0

        cash = cfg.initial_cash
        qty = 0.0
        entry_price = 0.0
        entry_time: datetime | None = None
        entry_fee = 0.0

        fills: list[Fill] = []
        trades: list[Trade] = []
        equity_curve: list[float] = []
        pending: Signal | None = None

        for i, bar in enumerate(bars):
            # 1) Execute a signal generated on the previous bar at today's open.
            if pending is not None:
                if pending.action == "buy" and qty == 0.0:
                    exec_price = bar.open * (1.0 + slip)
                    budget = cash * cfg.position_fraction
                    if exec_price > 0 and budget > 0:
                        notional = budget / (1.0 + cfg.fee_rate)
                        quantity = notional / exec_price
                        fee = notional * cfg.fee_rate
                        if quantity > 0:
                            cash -= notional + fee
                            if -1e-9 < cash < 0:
                                cash = 0.0
                            qty = quantity
                            entry_price = exec_price
                            entry_time = bar.timestamp
                            entry_fee = fee
                            fills.append(
                                Fill(bar.timestamp, "buy", exec_price, quantity, notional, fee)
                            )
                elif pending.action == "sell" and qty > 0.0:
                    exec_price = bar.open * (1.0 - slip)
                    notional = qty * exec_price
                    fee = notional * cfg.fee_rate
                    proceeds = notional - fee
                    cash += proceeds
                    cost_basis = qty * entry_price + entry_fee
                    pnl = proceeds - cost_basis
                    pnl_pct = pnl / cost_basis if cost_basis > 0 else 0.0
                    assert entry_time is not None
                    trades.append(
                        Trade(
                            entry_time=entry_time,
                            exit_time=bar.timestamp,
                            entry_price=entry_price,
                            exit_price=exec_price,
                            quantity=qty,
                            pnl=pnl,
                            pnl_pct=pnl_pct,
                        )
                    )
                    fills.append(
                        Fill(bar.timestamp, "sell", exec_price, qty, notional, fee)
                    )
                    qty = 0.0
                    entry_price = 0.0
                    entry_time = None
                    entry_fee = 0.0
                pending = None

            # 2) Mark to market at the close and ask the strategy for a signal.
            equity_curve.append(cash + qty * bar.close)

            signal = strategy.on_bar(i, bars)
            if signal is not None:
                if (signal.action == "buy" and qty == 0.0) or (
                    signal.action == "sell" and qty > 0.0
                ):
                    pending = signal

        return BacktestResult(
            strategy=getattr(strategy, "name", type(strategy).__name__),
            config=cfg,
            bars=list(bars),
            fills=fills,
            trades=trades,
            equity_curve=equity_curve,
        )
