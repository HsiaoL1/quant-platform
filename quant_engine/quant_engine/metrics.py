"""Performance metrics computed from an equity curve and closed-trade PnLs."""

from __future__ import annotations

import math
from collections.abc import Sequence


def total_return(initial_equity: float, final_equity: float) -> float:
    if initial_equity <= 0:
        raise ValueError("initial_equity must be positive")
    return final_equity / initial_equity - 1.0


def annualized_return(
    initial_equity: float,
    final_equity: float,
    periods: int,
    periods_per_year: int = 252,
) -> float:
    if initial_equity <= 0 or periods <= 0:
        return 0.0
    if final_equity <= 0:
        return -1.0
    ratio = final_equity / initial_equity
    return ratio ** (periods_per_year / periods) - 1.0


def period_returns(equity_curve: Sequence[float]) -> list[float]:
    returns: list[float] = []
    for prev, curr in zip(equity_curve, equity_curve[1:]):
        if prev == 0:
            returns.append(0.0)
        else:
            returns.append(curr / prev - 1.0)
    return returns


def sharpe_ratio(
    equity_curve: Sequence[float],
    risk_free_rate: float = 0.0,
    periods_per_year: int = 252,
) -> float:
    """Annualized Sharpe ratio from per-period equity returns."""
    returns = period_returns(equity_curve)
    if len(returns) < 2:
        return 0.0
    rf_per_period = risk_free_rate / periods_per_year
    excess = [r - rf_per_period for r in returns]
    mean = sum(excess) / len(excess)
    variance = sum((r - mean) ** 2 for r in excess) / (len(excess) - 1)
    std = math.sqrt(variance)
    if std == 0:
        return 0.0
    return (mean / std) * math.sqrt(periods_per_year)


def max_drawdown(equity_curve: Sequence[float]) -> float:
    """Maximum peak-to-trough drawdown as a positive fraction (0.25 == 25%)."""
    peak = None
    worst = 0.0
    for value in equity_curve:
        if peak is None or value > peak:
            peak = value
        if peak and peak > 0:
            drawdown = (peak - value) / peak
            if drawdown > worst:
                worst = drawdown
    return worst


def win_rate(pnl_values: Sequence[float]) -> float:
    if not pnl_values:
        return 0.0
    wins = sum(1 for pnl in pnl_values if pnl > 0)
    return wins / len(pnl_values)


def profit_factor(pnl_values: Sequence[float]) -> float:
    gross_profit = sum(pnl for pnl in pnl_values if pnl > 0)
    gross_loss = -sum(pnl for pnl in pnl_values if pnl < 0)
    if gross_loss == 0:
        return float("inf") if gross_profit > 0 else 0.0
    return gross_profit / gross_loss


def compute_metrics(
    initial_equity: float,
    equity_curve: Sequence[float],
    pnl_values: Sequence[float],
    periods_per_year: int = 252,
) -> dict[str, float]:
    if not equity_curve:
        raise ValueError("equity_curve must not be empty")
    final_equity = equity_curve[-1]
    return {
        "initial_equity": initial_equity,
        "final_equity": final_equity,
        "total_return": total_return(initial_equity, final_equity),
        "annualized_return": annualized_return(
            initial_equity, final_equity, len(equity_curve), periods_per_year
        ),
        "sharpe_ratio": sharpe_ratio(equity_curve, 0.0, periods_per_year),
        "max_drawdown": max_drawdown(equity_curve),
        "num_trades": float(len(pnl_values)),
        "win_rate": win_rate(pnl_values),
        "profit_factor": profit_factor(pnl_values),
    }
