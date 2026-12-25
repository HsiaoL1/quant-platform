import csv
import tempfile
import unittest
from pathlib import Path

from quant_engine.data import generate_synthetic_bars, load_csv, write_csv


class TestData(unittest.TestCase):
    def test_synthetic_is_deterministic_and_valid(self):
        bars1 = generate_synthetic_bars(50, seed=7)
        bars2 = generate_synthetic_bars(50, seed=7)
        self.assertEqual(bars1, bars2)
        self.assertEqual(len(bars1), 50)
        for bar in bars1:
            self.assertGreaterEqual(bar.high, max(bar.open, bar.close))
            self.assertLessEqual(bar.low, min(bar.open, bar.close))
            self.assertGreater(bar.volume, 0)

    def test_load_csv_roundtrip(self):
        bars = generate_synthetic_bars(5, seed=1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bars.csv"
            with path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["timestamp", "open", "high", "low", "close", "volume"])
                for bar in bars:
                    writer.writerow(
                        [
                            bar.timestamp.isoformat(),
                            bar.open,
                            bar.high,
                            bar.low,
                            bar.close,
                            bar.volume,
                        ]
                    )
            loaded = load_csv(path)
        self.assertEqual(len(loaded), 5)
        self.assertAlmostEqual(loaded[0].close, bars[0].close)
        self.assertEqual(loaded[0].timestamp, bars[0].timestamp)

    def test_write_csv_roundtrip(self):
        bars = generate_synthetic_bars(4, seed=3)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.csv"
            write_csv(bars, path)
            loaded = load_csv(path)
        self.assertEqual(len(loaded), 4)
        for orig, copy in zip(bars, loaded):
            self.assertEqual(orig.timestamp, copy.timestamp)
            self.assertAlmostEqual(orig.close, copy.close)

    def test_load_csv_missing_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text("timestamp,open,close\n2024-01-01,1,2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_csv(path)


if __name__ == "__main__":
    unittest.main()
