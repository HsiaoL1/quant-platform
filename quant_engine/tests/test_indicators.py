import unittest

from quant_engine.indicators import bollinger, ema, macd, rsi, sma


class TestSma(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(sma([1, 2, 3, 4, 5], 3), [None, None, 2.0, 3.0, 4.0])

    def test_period_longer_than_values(self):
        self.assertEqual(sma([1, 2], 3), [None, None])

    def test_invalid_period(self):
        with self.assertRaises(ValueError):
            sma([1, 2, 3], 0)


class TestEma(unittest.TestCase):
    def test_basic(self):
        # seed at index 2 = mean(1,2,3) = 2.0; k = 0.5
        self.assertEqual(ema([1, 2, 3, 4, 5], 3), [None, None, 2.0, 3.0, 4.0])

    def test_too_short(self):
        self.assertEqual(ema([1, 2], 3), [None, None])


class TestRsi(unittest.TestCase):
    def test_all_gains_is_100(self):
        values = [float(i) for i in range(1, 20)]
        out = rsi(values, 14)
        self.assertIsNone(out[13])
        self.assertEqual(out[14], 100.0)
        self.assertEqual(out[-1], 100.0)

    def test_flat_series_is_50(self):
        values = [10.0] * 20
        out = rsi(values, 14)
        self.assertEqual(out[14], 50.0)

    def test_warmup_length(self):
        out = rsi([1.0, 2.0, 3.0], 14)
        self.assertEqual(out, [None, None, None])


class TestMacd(unittest.TestCase):
    def test_alignment(self):
        closes = [100.0 + i * 0.5 for i in range(60)]
        macd_line, signal_line, histogram = macd(closes, 12, 26, 9)
        self.assertEqual(len(macd_line), len(closes))
        self.assertIsNone(macd_line[24])
        self.assertIsNotNone(macd_line[25])
        # signal EMA of MACD needs 9 valid MACD points: 25 + 8 = 33
        self.assertIsNone(signal_line[32])
        self.assertIsNotNone(signal_line[33])
        self.assertAlmostEqual(
            histogram[33], macd_line[33] - signal_line[33], places=12
        )

    def test_invalid_params(self):
        with self.assertRaises(ValueError):
            macd([1.0] * 10, 26, 12)


class TestBollinger(unittest.TestCase):
    def test_constant_series(self):
        values = [5.0] * 20
        upper, middle, lower = bollinger(values, 20, 2.0)
        self.assertAlmostEqual(upper[-1], 5.0)
        self.assertAlmostEqual(middle[-1], 5.0)
        self.assertAlmostEqual(lower[-1], 5.0)

    def test_known_values(self):
        upper, middle, lower = bollinger([1.0, 2.0, 3.0], 3, 2.0)
        self.assertIsNone(upper[1])
        self.assertAlmostEqual(middle[2], 2.0)
        std = (2.0 / 3.0) ** 0.5
        self.assertAlmostEqual(upper[2], 2.0 + 2.0 * std)
        self.assertAlmostEqual(lower[2], 2.0 - 2.0 * std)


if __name__ == "__main__":
    unittest.main()
