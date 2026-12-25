"""Binance public spot market data client (stdlib only).

Reference implementation pattern from local-quant-terminal:
- REST endpoints on https://data-api.binance.vision (no API key required)
- /api/v3/time gives an exchange-time cutoff
- /api/v3/klines is queried with endTime and only CLOSED bars are kept
- older pages are fetched with endTime = previous page first openTime - 1

This module intentionally covers closed historical K-lines only; live
WebSocket streaming and archive ZIP downloads are not implemented here.
"""

from __future__ import annotations

import json
import math
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from .data import Bar

DEFAULT_REST_BASE = "https://data-api.binance.vision"
MAX_PAGE_LIMIT = 1000
MAX_TOTAL_LIMIT = 5000

SYMBOL_RE = re.compile(r"^[A-Z0-9]{2,30}$")

INTERVAL_MS: dict[str, int] = {
    "1m": 60_000,
    "3m": 3 * 60_000,
    "5m": 5 * 60_000,
    "15m": 15 * 60_000,
    "30m": 30 * 60_000,
    "1h": 3_600_000,
    "2h": 2 * 3_600_000,
    "4h": 4 * 3_600_000,
    "6h": 6 * 3_600_000,
    "8h": 8 * 3_600_000,
    "12h": 12 * 3_600_000,
    "1d": 86_400_000,
    "3d": 3 * 86_400_000,
    "1w": 7 * 86_400_000,
}


class BinanceError(RuntimeError):
    """Raised when Binance returns an HTTP error or malformed payload."""

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def validate_symbol(symbol: str) -> str:
    if not isinstance(symbol, str):
        raise ValueError("symbol must be a string")
    normalized = symbol.strip().upper()
    if not SYMBOL_RE.match(normalized):
        raise ValueError(f"invalid Binance spot symbol: {symbol!r}")
    return normalized


def interval_to_ms(interval: str) -> int:
    if not isinstance(interval, str):
        raise ValueError("interval must be a string")
    ms = INTERVAL_MS.get(interval.strip())
    if ms is None:
        raise ValueError(
            f"invalid interval {interval!r}; choose from {', '.join(INTERVAL_MS)}"
        )
    return ms


def _http_json(url: str, timeout: float) -> object:
    req = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": "dqp-quant-engine/0.1"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        retry_after_raw = exc.headers.get("Retry-After") if exc.headers else None
        retry_after: int | None = None
        if retry_after_raw:
            try:
                retry_after = int(retry_after_raw)
            except ValueError:
                retry_after = None
        raise BinanceError(
            f"Binance request failed: HTTP {exc.code}",
            status=exc.code,
            retry_after=retry_after,
        ) from exc
    except urllib.error.URLError as exc:
        raise BinanceError(f"Binance request failed: {exc.reason}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BinanceError("Binance returned invalid JSON") from exc
    return json.loads(body)


def _parse_rows(rows: object, interval: str) -> list[tuple[int, int, Bar]]:
    step = interval_to_ms(interval)
    if not isinstance(rows, list):
        raise BinanceError("invalid Binance klines response")

    parsed: list[tuple[int, int, Bar]] = []
    prev_open_ms = -1
    for idx, row in enumerate(rows):
        if not isinstance(row, list) or len(row) < 9:
            raise BinanceError(f"invalid Binance K-line row at index {idx}")
        try:
            open_ms = int(row[0])
            open_p = float(row[1])
            high = float(row[2])
            low = float(row[3])
            close_p = float(row[4])
            volume = float(row[5])
            close_ms = int(row[6])
        except (TypeError, ValueError) as exc:
            raise BinanceError(f"invalid Binance K-line value at index {idx}") from exc

        values = (open_p, high, low, close_p, volume)
        if not all(math.isfinite(v) and v >= 0 for v in values):
            raise BinanceError(f"invalid Binance K-line price/volume at index {idx}")
        if open_ms <= 0 or close_ms != open_ms + step - 1:
            raise BinanceError(f"invalid Binance K-line timestamps at index {idx}")
        if high < max(open_p, close_p) or low > min(open_p, close_p) or high < low:
            raise BinanceError(f"inconsistent Binance K-line OHLC at index {idx}")
        if open_ms <= prev_open_ms:
            raise BinanceError("Binance K-lines are not ordered by open time")
        prev_open_ms = open_ms

        bar = Bar(
            timestamp=datetime.fromtimestamp(open_ms / 1000.0, tz=timezone.utc),
            open=open_p,
            high=high,
            low=low,
            close=close_p,
            volume=volume,
        )
        parsed.append((open_ms, close_ms, bar))
    return parsed


class BinanceClient:
    """Minimal public REST client for Binance spot K-lines."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        resolved = base_url or os.environ.get("BINANCE_BASE_URL") or DEFAULT_REST_BASE
        self.base_url = resolved.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str, params: dict[str, str] | None = None) -> object:
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        return _http_json(url, self.timeout)

    def server_time(self) -> int:
        """Return Binance server time in milliseconds."""
        data = self._get("/api/v3/time")
        if not isinstance(data, dict):
            raise BinanceError("invalid Binance server time response")
        value = data.get("serverTime")
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            raise BinanceError("invalid Binance server time")
        return int(value)

    def klines_page(
        self,
        symbol: str,
        interval: str,
        limit: int,
        end_time: int | None = None,
    ) -> list[tuple[int, int, Bar]]:
        """Fetch a single page (max 1000) of K-lines ending at end_time."""
        symbol = validate_symbol(symbol)
        interval_to_ms(interval)
        if not 1 <= limit <= MAX_PAGE_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_PAGE_LIMIT}")

        params = {"symbol": symbol, "interval": interval, "limit": str(limit)}
        if end_time is not None:
            params["endTime"] = str(int(end_time))
        rows = self._get("/api/v3/klines", params)
        return _parse_rows(rows, interval)

    def closed_klines(self, symbol: str, interval: str, limit: int = 500) -> list[Bar]:
        """Fetch up to `limit` consecutive CLOSED K-lines, oldest first.

        A single server-time cutoff is used across all pages so a bar that
        closes mid-fetch cannot leak a partially formed candle into the result.
        """
        symbol = validate_symbol(symbol)
        step = interval_to_ms(interval)
        if not 1 <= limit <= MAX_TOTAL_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_TOTAL_LIMIT}")

        cutoff = self.server_time()
        end = cutoff - step
        latest_closed_open = end - end % step

        collected: list[tuple[int, int, Bar]] = []  # newest -> oldest
        while len(collected) < limit:
            size = min(MAX_PAGE_LIMIT, limit - len(collected))
            page = self.klines_page(symbol, interval, size, end_time=end)
            if not page:
                break
            for open_ms, close_ms, bar in reversed(page):
                if close_ms >= cutoff:
                    continue  # candle still open at cutoff
                if collected and close_ms + 1 != collected[-1][0]:
                    raise BinanceError(
                        "Binance did not return consecutive closed K-lines"
                    )
                collected.append((open_ms, close_ms, bar))
            if len(page) < size:
                break
            end = page[0][0] - 1

        if not collected:
            raise BinanceError("no closed K-lines returned")
        if collected[0][0] != latest_closed_open:
            raise BinanceError("Binance latest closed K-line is temporarily unavailable")

        collected.reverse()
        return [bar for _, _, bar in collected]


def fetch_closed_klines(
    symbol: str,
    interval: str,
    limit: int = 500,
    *,
    base_url: str | None = None,
    timeout: float = 10.0,
) -> list[Bar]:
    """Convenience wrapper around BinanceClient.closed_klines."""
    return BinanceClient(base_url=base_url, timeout=timeout).closed_klines(
        symbol, interval, limit
    )
