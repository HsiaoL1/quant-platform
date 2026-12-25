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
