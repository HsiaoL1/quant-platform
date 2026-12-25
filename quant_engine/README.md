# Quant Engine (minimal)

Pure-standard-library Python backtesting engine: data model, indicators,
event-driven backtester with fees/slippage, metrics and example strategies.

```bash
cd quant_engine

# Run a demo on deterministic synthetic data
python3 -m quant_engine.cli --strategy dual_ma --bars 300
python3 -m quant_engine.cli --strategy rsi --bars 400

# Run on a CSV with columns: timestamp,open,high,low,close,volume
python3 -m quant_engine.cli --strategy macd --csv path/to/bars.csv

# Fetch real closed K-lines from Binance public REST (no API key needed)
python3 -m quant_engine.cli --strategy dual_ma --binance BTCUSDT --interval 1h --limit 300
python3 -m quant_engine.cli --strategy rsi --binance ETHUSDT --interval 4h --limit 500 --save-csv eth_4h.csv

# HTTP API (health + backtest) for the Go backend
python3 -m quant_engine.api --host 127.0.0.1 --port 8090
curl -s -X POST http://127.0.0.1:8090/backtest \
  -H 'Content-Type: application/json' \
  -d '{"strategy":"dual_ma","bars":300,"seed":42}'

# Tests
python3 -m unittest discover -s tests -v
```

Execution model: signals emitted after bar `i` close are filled at bar `i+1`
open with configured slippage and fee, long-only spot, single position.

Modules:
- `quant_engine.data`: `Bar`, `load_csv`, `generate_synthetic_bars`
- `quant_engine.indicators`: `sma`, `ema`, `rsi`, `macd`, `bollinger`
- `quant_engine.backtest`: `Signal`, `Strategy`, `BacktestConfig`, `BacktestEngine`, `BacktestResult`
- `quant_engine.strategies`: `DualMovingAverageStrategy`, `MacdStrategy`, `RsiReversionStrategy`, `BollingerReversionStrategy`
- `quant_engine.metrics`: returns, Sharpe, max drawdown, win rate, profit factor
- `quant_engine.api`: HTTP `/healthz` and `/backtest` (proxied by backend `POST /api/v1/backtests`); `/backtest` accepts `"source": "binance"` plus `symbol` / `interval` / `limit`
- `quant_engine.binance`: Binance public spot REST client (`data-api.binance.vision`, `/api/v3/time` + `/api/v3/klines`), closed-bar cutoff, pagination, response validation
