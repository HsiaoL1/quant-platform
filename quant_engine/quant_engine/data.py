"""Market data primitives: Bar, CSV import and deterministic synthetic data."""

from __future__ import annotations

import csv
import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Bar:
    """One OHLCV candlestick."""

    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


def load_csv(path: str | Path, timestamp_col: str = "timestamp") -> list[Bar]:
    """Load OHLCV bars from a CSV file.

    Expected columns: timestamp (ISO-8601 or unix seconds), open, high, low,
    close, volume. Column names are matched case-insensitively.
    """
    p = Path(path)
    bars: list[Bar] = []
    with p.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"{p} is empty")
        fields = {name.strip().lower(): name for name in reader.fieldnames}
        required = (timestamp_col.lower(), "open", "high", "low", "close", "volume")
        missing = [name for name in required if name not in fields]
        if missing:
            raise ValueError(f"{p} missing columns: {', '.join(missing)}")

        ts_key = fields[timestamp_col.lower()]
        for row in reader:
            bars.append(
                Bar(
                    timestamp=parse_timestamp(row[ts_key]),
                    open=float(row[fields["open"]]),
                    high=float(row[fields["high"]]),
                    low=float(row[fields["low"]]),
                    close=float(row[fields["close"]]),
                    volume=float(row[fields["volume"]]),
                )
            )
    if not bars:
        raise ValueError(f"{p} contains no rows")
    return bars


def write_csv(bars: "list[Bar] | tuple[Bar, ...]", path: str | Path) -> None:
    """Write OHLCV bars to a CSV file consumable by load_csv."""
    p = Path(path)
    with p.open("w", newline="", encoding="utf-8") as fh:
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


def parse_timestamp(raw: str) -> datetime:
    text = raw.strip()
    try:
        return datetime.fromtimestamp(float(text), tz=timezone.utc)
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"invalid timestamp: {raw!r}") from exc


def generate_synthetic_bars(
    n: int = 300,
    start_price: float = 100.0,
    seed: int = 42,
    start_time: datetime | None = None,
) -> list[Bar]:
    """Deterministic synthetic OHLCV series with mixed trends and ranges.

    Useful for demos and tests without external market data access.
    """
    if n <= 0:
        raise ValueError("n must be positive")
    rng = random.Random(seed)
    ts = start_time or datetime(2024, 1, 1, tzinfo=timezone.utc)
    price = start_price
    bars: list[Bar] = []
    for i in range(n):
        # Alternating cyclical drift keeps both trend and mean-reversion phases.
        drift = 0.0008 * math.sin(i / 25.0) + 0.00015
        ret = drift + rng.gauss(0.0, 0.012)
        open_p = price
        close_p = max(1.0, open_p * (1.0 + ret))
        high = max(open_p, close_p) * (1.0 + abs(rng.gauss(0.0, 0.004)))
        low = min(open_p, close_p) * (1.0 - abs(rng.gauss(0.0, 0.004)))
        volume = round(rng.uniform(800.0, 1500.0), 2)
        bars.append(
            Bar(
                timestamp=ts + timedelta(days=i),
                open=round(open_p, 6),
                high=round(high, 6),
                low=round(low, 6),
                close=round(close_p, 6),
                volume=volume,
            )
        )
        price = close_p
    return bars
