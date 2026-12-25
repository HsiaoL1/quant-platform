import json
import threading
import unittest
import urllib.error
import urllib.request

from quant_engine.api import create_server, run_backtest


class TestRunBacktestFunction(unittest.TestCase):
    def test_defaults(self):
        result = run_backtest({"strategy": "dual_ma"})
        self.assertEqual(result["bars"], 300)
        self.assertIn("metrics", result)
        self.assertIn("equity_curve", result)
        self.assertLessEqual(len(result["equity_curve"]), 201)
        self.assertEqual(len(result["equity_curve"]), len(result["timestamps"]))
        self.assertAlmostEqual(result["equity_curve"][0], 10000.0, places=4)

    def test_strategy_params(self):
        result = run_backtest(
            {
                "strategy": "dual_ma",
                "params": {"short_period": 5, "long_period": 20},
                "bars": 120,
                "seed": 7,
            }
        )
        self.assertEqual(result["strategy"], "dual_ma(5,20)")
        self.assertEqual(result["bars"], 120)

    def test_invalid_inputs(self):
        for payload in [
            {"strategy": "unknown"},
            {"strategy": "dual_ma", "params": {"short_period": 50, "long_period": 10}},
            {"strategy": "dual_ma", "params": {"not_a_param": 1}},
            {"strategy": "dual_ma", "bars": 5},
            {"strategy": "dual_ma", "fee_rate": 2},
            {"strategy": "dual_ma", "initial_cash": -1},
            {"strategy": "dual_ma", "position_fraction": 0},
        ]:
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):
                    run_backtest(payload)


class TestHttpApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def _request(self, method: str, path: str, body: bytes | None = None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=body,
            method=method,
            headers={"Content-Type": "application/json"} if body is not None else {},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_healthz(self):
        status, payload = self._request("GET", "/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"status": "ok"})

    def test_backtest(self):
        body = json.dumps({"strategy": "macd", "bars": 150, "seed": 3}).encode()
        status, payload = self._request("POST", "/backtest", body)
        self.assertEqual(status, 200)
        self.assertEqual(payload["bars"], 150)
        self.assertGreaterEqual(payload["fills"], 0)
        self.assertIn("sharpe_ratio", payload["metrics"])
        self.assertEqual(len(payload["timestamps"]), len(payload["equity_curve"]))

    def test_validation_errors(self):
        status, payload = self._request("POST", "/backtest", b'{"strategy":"nope"}')
        self.assertEqual(status, 400)
        self.assertIn("error", payload)

        status, _ = self._request("POST", "/backtest", b"not-json")
        self.assertEqual(status, 400)

        status, _ = self._request("GET", "/unknown")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
