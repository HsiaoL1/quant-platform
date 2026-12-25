import unittest

from quant_engine.backtest import BacktestConfig, BacktestEngine
from quant_engine.data import generate_synthetic_bars
from quant_engine.strategies import (
    BollingerReversionStrategy,
    DualMovingAverageStrategy,
    MacdStrategy,
    RsiReversionStrategy,
)


class TestStrategies(unittest.TestCase):
    def setUp(self):
        self.bars = generate_synthetic_bars(500, seed=42)
        self.config = BacktestConfig(initial_cash=10_000.0, fee_rate=0.001, slippage_bps=5.0)

    def _run(self, strategy):
        result = BacktestEngine(self.config).run(self.bars, strategy)
        self.assertEqual(len(result.equity_curve), len(self.bars))
        self.assertGreater(result.final_equity, 0.0)
        metrics = result.metrics()
        self.assertGreaterEqual(metrics["max_drawdown"], 0.0)
        self.assertGreaterEqual(metrics["win_rate"], 0.0)
        self.assertLessEqual(metrics["win_rate"], 1.0)
        return result

    def test_dual_moving_average(self):
        result = self._run(DualMovingAverageStrategy(5, 20))
        self.assertGreater(len(result.fills), 0)
        # Fills alternate buy/sell starting with a buy
        sides = [fill.side for fill in result.fills]
        self.assertEqual(sides[0], "buy")
        for prev, curr in zip(sides, sides[1:]):
            self.assertNotEqual(prev, curr)

    def test_macd(self):
        result = self._run(MacdStrategy())
        self.assertGreater(len(result.fills), 0)

    def test_rsi_reversion(self):
        result = self._run(RsiReversionStrategy())
        # RSI crosses may or may not trade on a given synthetic series, but must be well-formed
        self.assertEqual(len(result.equity_curve), len(self.bars))

    def test_bollinger_reversion(self):
        result = self._run(BollingerReversionStrategy())
        self.assertGreater(len(result.fills), 0)

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):
            DualMovingAverageStrategy(20, 10)
        with self.assertRaises(ValueError):
            MacdStrategy(26, 12)
        with self.assertRaises(ValueError):
            RsiReversionStrategy(oversold=70, overbought=30)
        with self.assertRaises(ValueError):
            BollingerReversionStrategy(period=0)


if __name__ == "__main__":
    unittest.main()
