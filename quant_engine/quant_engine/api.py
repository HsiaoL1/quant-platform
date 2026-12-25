"""Stdlib HTTP API for the quant engine.

Endpoints:
    GET  /healthz   -> {"status": "ok"}
    POST /backtest  -> run a built-in strategy on synthetic bars

Run:
    python -m quant_engine.api --host 127.0.0.1 --port 8090

POST /backtest body (all fields optional except strategy):
{
  "strategy": "dual_ma",
  "params": {"short_period": 5, "long_period": 20},
  "bars": 300,
  "seed": 42,
  "initial_cash": 10000,
  "fee_rate": 0.001,
  "slippage_bps": 5,
  "position_fraction": 1.0
}
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import binance
from .backtest import BacktestConfig, BacktestEngine
from .binance import BinanceError
from .data import generate_synthetic_bars
from .strategies import (
    BollingerReversionStrategy,
    DualMovingAverageStrategy,
    MacdStrategy,
    RsiReversionStrategy,
)

STRATEGY_CLASSES = {
    "dual_ma": DualMovingAverageStrategy,
    "macd": MacdStrategy,
    "rsi": RsiReversionStrategy,
    "bollinger": BollingerReversionStrategy,
}

MAX_BODY_BYTES = 1 << 20  # 1 MiB
MAX_BARS = 5000
MAX_EQUITY_POINTS = 200


class ValidationError(ValueError):
    """Raised for invalid request payloads (mapped to HTTP 400)."""


class UpstreamError(RuntimeError):
    """Raised when an external market data source fails (mapped to HTTP 502)."""


def _get_number(payload: dict[str, Any], key: str, default: float) -> float:
    value = payload.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{key} must be a number")
    return float(value)


def _get_int(payload: dict[str, Any], key: str, default: int) -> int:
    value = payload.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{key} must be an integer")
    return value


def _sanitize_metrics(metrics: dict[str, float]) -> dict[str, float | None]:
    return {key: (value if math.isfinite(value) else None) for key, value in metrics.items()}


def _downsample_indices(length: int, max_points: int = MAX_EQUITY_POINTS) -> list[int]:
    if length <= max_points:
        return list(range(length))
    step = math.ceil(length / max_points)
    indices = list(range(0, length, step))
    if indices[-1] != length - 1:
        indices.append(length - 1)
    return indices


def run_backtest(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate payload, run the requested strategy and build the response."""
    if not isinstance(payload, dict):
        raise ValidationError("request body must be a JSON object")

    strategy_name = payload.get("strategy", "dual_ma")
    if not isinstance(strategy_name, str) or strategy_name not in STRATEGY_CLASSES:
        raise ValidationError(
            f"unknown strategy {strategy_name!r}; choose from {', '.join(sorted(STRATEGY_CLASSES))}"
        )

    params = payload.get("params", {})
    if not isinstance(params, dict):
        raise ValidationError("params must be an object")
    try:
        strategy = STRATEGY_CLASSES[strategy_name](**params)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"invalid strategy params: {exc}") from exc

    source = payload.get("source", "synthetic")
    if not isinstance(source, str):
        raise ValidationError("source must be a string")

    if source == "binance":
        symbol = payload.get("symbol", "BTCUSDT")
        interval = payload.get("interval", "1h")
        limit = _get_int(payload, "limit", 500)
        if not 10 <= limit <= 5000:
            raise ValidationError("limit must be between 10 and 5000")
        try:
            bars = binance.fetch_closed_klines(symbol, interval, limit)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        except BinanceError as exc:
            raise UpstreamError(f"binance data unavailable: {exc}") from exc
        source_label = f"binance:{symbol.upper()}@{interval}"
    elif source == "synthetic":
        bar_count = _get_int(payload, "bars", 300)
        if not 10 <= bar_count <= MAX_BARS:
            raise ValidationError(f"bars must be between 10 and {MAX_BARS}")
        seed = _get_int(payload, "seed", 42)
        bars = generate_synthetic_bars(bar_count, seed=seed)
        source_label = "synthetic"
    else:
        raise ValidationError("source must be 'synthetic' or 'binance'")

    try:
        config = BacktestConfig(
            initial_cash=_get_number(payload, "initial_cash", 10_000.0),
            fee_rate=_get_number(payload, "fee_rate", 0.001),
            slippage_bps=_get_number(payload, "slippage_bps", 5.0),
            position_fraction=_get_number(payload, "position_fraction", 1.0),
        )
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc

    result = BacktestEngine(config).run(bars, strategy)
    indices = _downsample_indices(len(result.equity_curve))

    return {
        "strategy": result.strategy,
        "source": source_label,
        "bars": len(bars),
        "fills": len(result.fills),
        "trades": len(result.trades),
        "final_equity": round(result.final_equity, 4),
        "metrics": _sanitize_metrics(result.metrics()),
        "equity_curve": [round(result.equity_curve[i], 4) for i in indices],
        "timestamps": [bars[i].timestamp.isoformat() for i in indices],
    }


class QuantHandler(BaseHTTPRequestHandler):
    server_version = "DQPQuantServer/0.1"

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib signature
        # Keep logs concise and on stderr.
        sys.stderr.write("[quant-api] " + (format % args) + "\n")

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        if self.path == "/healthz":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802 - stdlib naming
        if self.path != "/backtest":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return

        try:
            length_header = self.headers.get("Content-Length", "0")
            try:
                length = int(length_header)
            except ValueError as exc:
                raise ValidationError("invalid Content-Length") from exc
            if length <= 0:
                raise ValidationError("request body is required")
            if length > MAX_BODY_BYTES:
                raise ValidationError("request body too large")

            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValidationError("request body must be valid JSON") from exc

            result = run_backtest(payload)
        except ValidationError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        except UpstreamError as exc:
            self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            return
        except Exception as exc:  # pragma: no cover - defensive fallback
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal server error"})
            sys.stderr.write(f"[quant-api] unexpected error: {exc!r}\n")
            return

        self._send_json(HTTPStatus.OK, result)


def create_server(host: str = "127.0.0.1", port: int = 8090) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), QuantHandler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DQP quant engine HTTP API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args(argv)

    server = create_server(args.host, args.port)
    print(f"quant api listening on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
