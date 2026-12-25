import unittest
from datetime import datetime, timedelta, timezone

from quant_engine.backtest import (
    BacktestConfig,
    BacktestEngine,
    Signal,
    Strategy,
)
from quant_engine.data import Bar


def make_bars(prices_open_close: list[tuple[float, float]]) -> list[Bar]:
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    bars = []
    for i, (open_p, close_p) in enumerate(prices_open_close):
        bars.append(
            Bar(
                timestamp=start + timedelta(days=i),
                open=open_p,
                high=max(open_p, close_p) * 1.01,
                low=min(open_p, close_p) * 0.99,
                close=close_p,
                volume=100.0,
            )
        )
    return bars


class ScriptedStrategy(Strategy):
    name = "scripted"

    def __init__(self, signals: dict[int, Signal]):
        self.signals = signals

    def on_bar(self, index, bars):
        return self.signals.get(index)


class TestBacktestEngine(unittest.TestCase):
    def test_executes_next_open_without_lookahead(self):
        bars = make_bars([(100, 100), (110, 115), (120, 118), (125, 125)])
        # buy signal after bar 0 close -> filled at bar 1 open (110)
        # sell signal after bar 1 close -> filled at bar 2 open (120)
        strategy = ScriptedStrategy({0: Signal.buy("entry"), 1: Signal.sell("exit")})
        config = BacktestConfig(initial_cash=1000.0, fee_rate=0.0, slippage_bps=0.0)
        result = BacktestEngine(config).run(bars, strategy)

        self.assertEqual(len(result.fills), 2)
        buy, sell = result.fills
        self.assertEqual(buy.side, "buy")
        self.assertEqual(buy.price, 110.0)
        self.assertEqual(buy.timestamp, bars[1].timestamp)
        self.assertEqual(sell.side, "sell")
        self.assertEqual(sell.price, 120.0)
        self.assertEqual(sell.timestamp, bars[2].timestamp)

        self.assertEqual(len(result.trades), 1)
        trade = result.trades[0]
        expected_final = 1000.0 / 110.0 * 120.0
        self.assertAlmostEqual(trade.pnl, expected_final - 1000.0, places=6)
        self.assertAlmostEqual(result.final_equity, expected_final, places=6)
        self.assertEqual(len(result.equity_curve), len(bars))
        # On bar 0 no position yet, equity equals initial cash
        self.assertAlmostEqual(result.equity_curve[0], 1000.0)

    def test_fees_and_slippage(self):
        bars = make_bars([(100, 100), (100, 100), (100, 100)])
        strategy = ScriptedStrategy({0: Signal.buy(), 1: Signal.sell()})
        config = BacktestConfig(
            initial_cash=1000.0,
            fee_rate=0.01,
            slippage_bps=100.0,  # 1%
            position_fraction=0.5,
        )
        result = BacktestEngine(config).run(bars, strategy)

        buy, sell = result.fills
        self.assertAlmostEqual(buy.price, 101.0)  # open * 1.01
        self.assertAlmostEqual(sell.price, 99.0)  # open * 0.99

        # Half the cash is budgeted including the buy fee
        notional = 500.0 / 1.01
        qty = notional / 101.0
        self.assertAlmostEqual(buy.notional, notional, places=9)
        self.assertAlmostEqual(buy.quantity, qty, places=9)
        self.assertAlmostEqual(buy.fee, notional * 0.01, places=9)

        proceeds = qty * 99.0 * (1.0 - 0.01)
        expected_final = 500.0 + proceeds
        self.assertAlmostEqual(result.final_equity, expected_final, places=6)
        self.assertLess(result.final_equity, 1000.0)

    def test_ignores_duplicate_buys_and_sells_when_flat(self):
        bars = make_bars([(100, 100), (100, 100), (100, 100), (100, 100)])
        strategy = ScriptedStrategy(
            {
                0: Signal.buy(),
                1: Signal.buy(),  # ignored while already long
                2: Signal.sell(),
                3: Signal.sell(),  # ignored while flat
            }
        )
        config = BacktestConfig(initial_cash=1000.0, fee_rate=0.0, slippage_bps=0.0)
        result = BacktestEngine(config).run(bars, strategy)
        self.assertEqual([f.side for f in result.fills], ["buy", "sell"])
        self.assertEqual(len(result.trades), 1)

    def test_config_and_input_validation(self):
        with self.assertRaises(ValueError):
            BacktestConfig(initial_cash=0)
        with self.assertRaises(ValueError):
            BacktestConfig(fee_rate=1.0)
        with self.assertRaises(ValueError):
            BacktestConfig(position_fraction=0.0)
        with self.assertRaises(ValueError):
            BacktestEngine().run([], ScriptedStrategy({}))
        with self.assertRaises(ValueError):
            Signal("hold")

    def test_metrics_attached_to_result(self):
        bars = make_bars([(100, 100), (110, 120), (130, 130)])
        strategy = ScriptedStrategy({0: Signal.buy(), 1: Signal.sell()})
        result = BacktestEngine(BacktestConfig(fee_rate=0.0, slippage_bps=0.0)).run(bars, strategy)
        metrics = result.metrics()
        self.assertGreater(metrics["final_equity"], 10_000.0)
        self.assertGreater(metrics["total_return"], 0.0)
        self.assertEqual(metrics["win_rate"], 1.0)
        self.assertGreaterEqual(metrics["max_drawdown"], 0.0)


if __name__ == "__main__":
    unittest.main()
