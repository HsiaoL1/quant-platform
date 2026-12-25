"""CLI demo for the quant engine.

Examples:
    python -m quant_engine.cli --strategy dual_ma --bars 300
    python -m quant_engine.cli --strategy rsi --csv data/ETHUSDT_1h.csv
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from .backtest import BacktestConfig, BacktestEngine, Strategy
from .data import generate_synthetic_bars, load_csv
from .strategies import (
    BollingerReversionStrategy,
    DualMovingAverageStrategy,
    MacdStrategy,
    RsiReversionStrategy,
)

STRATEGIES = {
    "dual_ma": DualMovingAverageStrategy,
    "macd": MacdStrategy,
    "rsi": RsiReversionStrategy,
    "bollinger": BollingerReversionStrategy,
}


def build_strategy(name: str) -> Strategy:
    try:
        return STRATEGIES[name]()
    except KeyError as exc:
        raise ValueError(f"unknown strategy {name!r}; choose from {', '.join(STRATEGIES)}") from exc


def format_metrics(metrics: dict[str, float]) -> str:
    lines = []
    for key, value in metrics.items():
        if key == "profit_factor" and value == float("inf"):
            rendered = "inf"
        elif key == "num_trades":
            rendered = str(int(value))
        elif key.endswith("_return") or key in ("max_drawdown", "win_rate"):
            rendered = f"{value * 100:.2f}%"
        elif key in ("initial_equity", "final_equity"):
            rendered = f"{value:,.2f}"
        else:
            rendered = f"{value:.4f}"
        lines.append(f"{key:>18}: {rendered}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DQP quant engine demo backtest")
    parser.add_argument("--strategy", choices=sorted(STRATEGIES), default="dual_ma")
    parser.add_argument("--csv", help="Path to OHLCV CSV; if omitted, synthetic data is used")
    parser.add_argument("--bars", type=int, default=300, help="Number of synthetic bars")
    parser.add_argument("--seed", type=int, default=42, help="Synthetic data seed")
    parser.add_argument("--initial-cash", type=float, default=10_000.0)
    parser.add_argument("--fee-rate", type=float, default=0.001)
    parser.add_argument("--slippage-bps", type=float, default=5.0)
    args = parser.parse_args(argv)

    bars = load_csv(args.csv) if args.csv else generate_synthetic_bars(args.bars, seed=args.seed)
    config = BacktestConfig(
        initial_cash=args.initial_cash,
        fee_rate=args.fee_rate,
        slippage_bps=args.slippage_bps,
    )
    result = BacktestEngine(config).run(bars, build_strategy(args.strategy))

    print(f"strategy       : {result.strategy}")
    print(f"bars           : {len(bars)}")
    print(f"fills          : {len(result.fills)}")
    print(format_metrics(result.metrics()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
