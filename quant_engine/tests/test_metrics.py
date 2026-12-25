import unittest

from quant_engine.metrics import (
    annualized_return,
    max_drawdown,
    profit_factor,
    sharpe_ratio,
    total_return,
    win_rate,
)


class TestMetrics(unittest.TestCase):
    def test_total_and_annualized_return(self):
        self.assertAlmostEqual(total_return(100.0, 110.0), 0.10)
        self.assertAlmostEqual(annualized_return(100.0, 110.0, 252, 252), 0.10)

    def test_max_drawdown(self):
        self.assertAlmostEqual(max_drawdown([100, 120, 90, 110]), 0.25)
        self.assertEqual(max_drawdown([100, 110, 120]), 0.0)

    def test_sharpe_zero_volatility(self):
        self.assertEqual(sharpe_ratio([100.0] * 10), 0.0)

    def test_sharpe_positive_for_reliable_gains(self):
        curve = [100.0 * (1.01 ** i) for i in range(30)]
        self.assertGreater(sharpe_ratio(curve), 0.0)

    def test_win_rate_and_profit_factor(self):
        pnls = [10.0, -5.0, 20.0, -5.0]
        self.assertAlmostEqual(win_rate(pnls), 0.5)
        self.assertAlmostEqual(profit_factor(pnls), 3.0)
        self.assertEqual(profit_factor([10.0]), float("inf"))
        self.assertEqual(win_rate([]), 0.0)


if __name__ == "__main__":
    unittest.main()
