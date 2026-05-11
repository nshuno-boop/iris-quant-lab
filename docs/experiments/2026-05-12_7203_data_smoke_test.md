# 2026-05-12 7203 Data Smoke Test

Purpose: create a local `data/raw/7203_daily.csv`, run the A-E Python experiment once, and compare the output with the TradingView reference metrics without changing parameters.

## Data

- Source: yfinance / Yahoo Finance
- Ticker: `7203.T`
- Command source option: `--source yfinance`
- Requested period: 1984-01-04 to 2026-05-08
- Returned period: 1999-05-06 to 2026-05-08
- Rows: 6,746
- Saved path: `data/raw/7203_daily.csv`
- Adjustment note: `auto_adjust=False`; saved OHLC `Close`, not `Adj Close`

The available Yahoo Finance history starts after the TradingView reference start date. This alone can materially change trade count, warm-up, max drawdown, and total PnL.

## Commands

```powershell
python -m pip install -e ".[data]"
python scripts/download_ohlcv.py --symbol 7203.T --start-date 1984-01-04 --end-date 2026-05-08 --output-path data/raw/7203_daily.csv --source yfinance
python -m iris_lab.experiment --config configs/trend_pullback_7203_daily.yaml
```

Codex verification used the bundled Python executable:

```powershell
& 'C:\Users\nshun\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
```

## Python Results

| slope_mode | total_pnl | max_drawdown | total_trades | win_rate | profit_factor |
| --- | ---: | ---: | ---: | ---: | ---: |
| A_OFF | 66,840.56 | 92,056.49 | 6 | 50.00 | 1.764 |
| B_DIRECTION_ONLY | 66,840.56 | 92,056.49 | 6 | 50.00 | 1.764 |
| C_ATR_010 | 66,840.56 | 92,056.49 | 6 | 50.00 | 1.764 |
| D_ATR_020 | 66,840.56 | 92,056.49 | 6 | 50.00 | 1.764 |
| E_ATR_030 | 66,840.56 | 92,056.49 | 6 | 50.00 | 1.764 |

Additional A_OFF details:

- avg_win: 51,459.37
- avg_loss: -29,179.18
- expectancy_per_trade: 11,140.09
- commission_paid: 11,944.54

## TradingView Reference Difference

TradingView reference:

- Total P&L: +9,947.01 JPY
- Max DD: 219,280.39 JPY
- Total trades: 12
- Win rate: 41.67%
- Profit factor: 1.035

A_OFF difference:

- total_pnl: +56,893.55
- max_drawdown: -127,223.90
- total_trades: -6
- profit_factor: +0.729

## Likely Drift Sources

- Yahoo Finance returned history only from 1999-05-06, not 1984-01-04.
- Yahoo/yfinance and TradingView may use different price and corporate-action adjustment conventions.
- The saved series uses OHLC `Close`, not `Adj Close`.
- Indicator warm-up starts later because early history is unavailable.
- Remaining execution-model differences can still matter: `process_orders_on_close`, same-bar SL/TP priority, slippage, commission, and share rounding.

Do not optimize parameters based on this smoke test. The next useful step is to compare TradingView exported A_OFF trades and optional debug signals against the generated Python files.
