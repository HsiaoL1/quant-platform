import json
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from quant_engine import api
from quant_engine.binance import (
    BinanceClient,
    BinanceError,
    interval_to_ms,
    validate_symbol,
)
from quant_engine.data import generate_synthetic_bars


class FakeBinance:
    def __init__(self, server_time_ms: int, step_ms: int):
        self.server_time_ms = server_time_ms
        self.step_ms = step_ms
        self.requests: list[tuple[str, dict[str, str]]] = []
        self.error_status: int | None = None
        self.retry_after: str | None = None
        self.bad_close_time = False


def start_fake_binance(fake: FakeBinance):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def _json(self, status: int, payload, headers: dict[str, str] | None = None):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            query = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
            fake.requests.append((parsed.path, query))

            if fake.error_status is not None and parsed.path == "/api/v3/klines":
                headers = {}
                if fake.retry_after is not None:
                    headers["Retry-After"] = fake.retry_after
                self._json(fake.error_status, {"msg": "error"}, headers)
                return

            if parsed.path == "/api/v3/time":
                self._json(200, {"serverTime": fake.server_time_ms})
                return

            if parsed.path == "/api/v3/klines":
                limit = int(query.get("limit", "500"))
                end = int(query["endTime"]) if "endTime" in query else fake.server_time_ms - fake.step_ms
                last_open = end - end % fake.step_ms
                rows = []
                for i in range(limit):
                    open_ms = last_open - (limit - 1 - i) * fake.step_ms
                    close_ms = open_ms + fake.step_ms - 1
                    if fake.bad_close_time:
                        close_ms += 1
                    rows.append(
                        [
                            open_ms,
                            "100.0",
                            "110.0",
                            "90.0",
                            "101.0",
                            "5.0",
                            close_ms,
                            "505.0",
                            10,
                        ]
                    )
                self._json(200, rows)
                return

            self._json(404, {"msg": "not found"})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


class TestBinanceClient(unittest.TestCase):
    def _with_fake(self, fake: FakeBinance):
        server, thread = start_fake_binance(fake)

        def stop():
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.addCleanup(stop)
        return BinanceClient(base_url=f"http://127.0.0.1:{server.server_address[1]}", timeout=5)

    def test_closed_klines_only_and_cutoff(self):
        step = 60_000
        cutoff = 1_740_000_000_000 + 35_000  # mid-bar server time
        fake = FakeBinance(cutoff, step)
        client = self._with_fake(fake)

        bars = client.closed_klines("btcusdt", "1m", 3)
        self.assertEqual(len(bars), 3)

        latest_open = (cutoff - step) - (cutoff - step) % step
        self.assertEqual(int(bars[-1].timestamp.timestamp() * 1000), latest_open)
        self.assertEqual(int(bars[0].timestamp.timestamp() * 1000), latest_open - 2 * step)
        for prev, curr in zip(bars, bars[1:]):
            self.assertEqual(int((curr.timestamp - prev.timestamp).total_seconds() * 1000), step)

        # One /time request + one klines page ending at cutoff - step
        paths = [path for path, _ in fake.requests]
        self.assertEqual(paths, ["/api/v3/time", "/api/v3/klines"])
        query = fake.requests[1][1]
        self.assertEqual(query["symbol"], "BTCUSDT")
        self.assertEqual(query["interval"], "1m")
        self.assertEqual(query["limit"], "3")
        self.assertEqual(query["endTime"], str(cutoff - step))

    def test_pagination_is_contiguous(self):
        step = 60_000
        cutoff = 1_740_000_000_000 + 35_000
        fake = FakeBinance(cutoff, step)
        client = self._with_fake(fake)

        bars = client.closed_klines("BTCUSDT", "1m", 1001)
        self.assertEqual(len(bars), 1001)
        for prev, curr in zip(bars, bars[1:]):
            self.assertEqual(int((curr.timestamp - prev.timestamp).total_seconds() * 1000), step)

        kline_queries = [query for path, query in fake.requests if path == "/api/v3/klines"]
        self.assertEqual(len(kline_queries), 2)
        self.assertEqual(kline_queries[0]["limit"], "1000")
        self.assertEqual(kline_queries[1]["limit"], "1")

        latest_open = (cutoff - step) - (cutoff - step) % step
        first_page_oldest_open = latest_open - 999 * step
        self.assertEqual(int(kline_queries[1]["endTime"]), first_page_oldest_open - 1)
        self.assertEqual(int(bars[0].timestamp.timestamp() * 1000), first_page_oldest_open - step)

    def test_http_error_with_retry_after(self):
        fake = FakeBinance(1_740_000_000_000, 60_000)
        fake.error_status = 429
        fake.retry_after = "3"
        client = self._with_fake(fake)

        with self.assertRaises(BinanceError) as ctx:
            client.closed_klines("BTCUSDT", "1m", 10)
        self.assertEqual(ctx.exception.status, 429)
        self.assertEqual(ctx.exception.retry_after, 3)
        self.assertIn("HTTP 429", str(ctx.exception))

    def test_rejects_malformed_klines(self):
        fake = FakeBinance(1_740_000_000_000, 60_000)
        fake.bad_close_time = True
        client = self._with_fake(fake)

        with self.assertRaises(BinanceError):
            client.closed_klines("BTCUSDT", "1m", 10)

    def test_validation(self):
        self.assertEqual(validate_symbol(" btcusdt "), "BTCUSDT")
        for bad in ["", "BTC-USDT", "B", "btc/usdt", 123]:
            with self.assertRaises(ValueError):
                validate_symbol(bad)  # type: ignore[arg-type]

        self.assertEqual(interval_to_ms("1h"), 3_600_000)
        with self.assertRaises(ValueError):
            interval_to_ms("2x")

        client = BinanceClient(base_url="http://127.0.0.1:1")
        with self.assertRaises(ValueError):
            client.closed_klines("BTCUSDT", "2x", 10)
        with self.assertRaises(ValueError):
            client.closed_klines("BTCUSDT", "1h", 0)
        with self.assertRaises(ValueError):
            BinanceClient(base_url="http://127.0.0.1:1").klines_page("BTCUSDT", "1h", 1001)


class TestApiBinanceSource(unittest.TestCase):
    def test_source_binance_uses_fetcher(self):
        bars = generate_synthetic_bars(60, seed=1)
        from unittest import mock

        with mock.patch.object(api.binance, "fetch_closed_klines", return_value=bars) as fetcher:
            result = api.run_backtest(
                {
                    "strategy": "dual_ma",
                    "source": "binance",
                    "symbol": "btcusdt",
                    "interval": "1h",
                    "limit": 60,
                }
            )
        fetcher.assert_called_once_with("btcusdt", "1h", 60)
        self.assertEqual(result["source"], "binance:BTCUSDT@1h")
        self.assertEqual(result["bars"], 60)
        self.assertEqual(len(result["equity_curve"]), len(result["timestamps"]))

    def test_upstream_error_maps_to_upstream_error(self):
        from unittest import mock

        with mock.patch.object(
            api.binance, "fetch_closed_klines", side_effect=BinanceError("down")
        ):
            with self.assertRaises(api.UpstreamError):
                api.run_backtest({"strategy": "dual_ma", "source": "binance"})

    def test_invalid_source_and_errors(self):
        with self.assertRaises(ValueError):
            api.run_backtest({"strategy": "dual_ma", "source": "yahoo"})
        with self.assertRaises(ValueError):
            api.run_backtest({"strategy": "dual_ma", "source": "binance", "limit": 5})


class TestApiHttpBinanceError(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = api.create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def test_upstream_error_returns_502(self):
        import urllib.error
        import urllib.request
        from unittest import mock

        body = json.dumps({"strategy": "dual_ma", "source": "binance"}).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/backtest",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with mock.patch.object(
            api.binance, "fetch_closed_klines", side_effect=BinanceError("upstream down")
        ):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=10)
        self.assertEqual(ctx.exception.code, 502)
        payload = json.loads(ctx.exception.read().decode("utf-8"))
        self.assertIn("binance data unavailable", payload["error"])


if __name__ == "__main__":
    unittest.main()
