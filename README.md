# iris-quant-lab

`iris-quant-lab` is a Python research foundation for porting a TradingView/Pine Script Trend Pullback strategy into a reproducible local backtesting and comparison workflow.

It is for short-term to swing-trading research only. It does not place orders, connect to brokers, or run automated live trading.

## Current Scope

- Research and backtesting only
- No real order execution
- No broker API connection
- No automated live trading
- CSV-based OHLCV input
- TradingView trade-history comparison

## Implemented

- Indicator calculation
  - EMA
  - RSI
  - ATR
  - ADX / +DI / -DI
  - Volume moving average
- Research signal generation for the Trend Pullback strategy
- Single-symbol, single-position backtesting
- A to E EMA200 slope-filter comparison
- Metrics calculation
- CSV and Markdown report output
- TradingView trade-history CSV vs Python `trades.csv` diff reports

## Setup

Windows PowerShell example:

```powershell
cd C:\path\to\iris-quant-lab
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

If `pytest` is missing, install the development dependencies:

```powershell
python -m pip install -e ".[dev]"
```

## Tests

```powershell
python -m compileall iris_lab tests
python -m pytest
```

## Run The Backtest Experiment

Place daily OHLCV data at:

```text
data/raw/7203_daily.csv
```

Then run:

```powershell
python -m iris_lab.experiment --config configs/trend_pullback_7203_daily.yaml
```

Generated experiment outputs are written under `reports/` and are ignored by Git.

## Download 7203 Daily Data

For a local smoke test, install the optional data dependency and download Yahoo Finance data through `yfinance`:

```powershell
python -m pip install -e ".[data]"
python scripts/download_ohlcv.py --symbol 7203.T --start-date 1984-01-04 --end-date 2026-05-08 --output-path data/raw/7203_daily.csv --source yfinance
```

The downloader saves:

```text
data/raw/7203_daily.csv
```

Format:

```csv
date,open,high,low,close,volume
```

The current script uses `auto_adjust=False` for yfinance and saves OHLC `Close`, not `Adj Close`. Yahoo Finance data can still differ from TradingView due to exchange data source, corporate-action handling, available history, and adjustment conventions. Raw CSV files under `data/raw/` are local-only and ignored by Git.

## TradingView Trade Diff

This should be used before broad A to E comparison. First match the A_OFF 12 trades one by one.

TradingView trade-history CSV:

```text
data/raw/tradingview_7203_A_OFF_trades.csv
```

Python backtest trades CSV:

```text
reports/trend_pullback_7203_daily_A_OFF_trades.csv
```

Run the diff:

```powershell
python -m iris_lab.compare_trades --config configs/compare_7203_trades.yaml
```

Outputs:

```text
reports/trade_diff_7203.md
reports/trade_diff_7203.csv
```

The comparison checks:

- trade number
- direction
- entry_date
- exit_date
- entry_price
- exit_price
- quantity
- pnl
- exit_reason

TradingView column names can differ between Japanese and English UI. Adjust `tradingview.column_map` in `configs/compare_7203_trades.yaml` to match the exported CSV.

## TradingView Signals Diff

Use this when TradingView debug values can be exported from the Pine strategy or a companion indicator. It compares TradingView debug columns with Python `signals.csv` by normalized date.

TradingView debug CSV:

```text
data/raw/tradingview_7203_A_OFF_signals.csv
```

Python signals CSV:

```text
reports/trend_pullback_7203_daily_A_OFF_signals.csv
```

Run:

```powershell
python -m iris_lab.compare_signals --config configs/compare_7203_signals.yaml
```

Outputs:

```text
reports/signal_diff_7203.md
reports/signal_diff_7203.csv
```

The report includes input files, compared columns, tolerances, per-column mismatch counts, the first mismatching date/column, samples, warnings, and suggested next checks.

Recommended review order:

1. close / OHLCV
2. ema20 / ema50 / ema200
3. rsi / atr / adx
4. majorTrendLong / emaStackLong / adxOk
5. rsiPulledBackLong / rsiBounceLong
6. nearFast / nearMid / pullbackLong
7. volumeOk / atrOk / rrOkLong
8. totalScoreLong
9. longSignal

Boolean values are normalized across common representations such as `true`, `TRUE`, `1`, `false`, `0`, `真`, and `偽`. Missing columns produce warnings rather than hard failures.

## Data Format

The OHLCV CSV should contain at least:

```csv
date,open,high,low,close,volume
1984-01-04,100,105,99,103,1234567
```

Column names are treated case-insensitively. `Date`, `Datetime`, and `Time` are accepted for the date column.

Real market data under `data/raw/*.csv` is intentionally ignored by Git.

## Pine Script References

Pine files live under `pine/`.

Only TradingView-confirmed Pine code should be committed. Broken, partially copied, or template-mixed Pine scripts should not be committed.

Currently saved:

- hardcoded A_OFF
- hardcoded B_DIRECTION_ONLY
- hardcoded C_ATR_010
- hardcoded D_ATR_020
- hardcoded E_ATR_030

Generic canonical strategy/indicator files should be added later after TradingView compile checks.

## Indicator Parity Notes

Indicator functions expose Pine-oriented names:

- `pine_rma`
- `pine_rsi`
- `pine_atr`
- `pine_dmi`

`pine_rma` uses an SMA seed followed by Wilder smoothing to better match TradingView `ta.rma`. `pine_rsi`, `pine_atr`, and `pine_dmi` build on that behavior. This is closer than a raw pandas `ewm`, but exact TradingView parity still needs exported debug values from TradingView because warm-up behavior and platform data can differ.

## Pine / Python Logic Parity

The Python strategy implementation prioritizes parity with the verified hardcoded Pine strategy variants under `pine/hardcoded_patterns/`. The goal is not parameter optimization or performance improvement; it is to make entry/exit differences explainable at the condition level.

Key mapping:

| Pine concept | Python config / output |
| --- | --- |
| `emaFastLen`, `emaMidLen`, `emaSlowLen` | `ema_fast_len`, `ema_mid_len`, `ema_slow_len` |
| `diLen`, `adxSmoothing`, `adxMin` | `di_len`, `adx_smoothing`, `adx_min` |
| `rsiResetLong`, `rsiTriggerLong` | `rsi_reset_long`, `rsi_trigger_long` |
| `rsiResetShort`, `rsiTriggerShort` | `rsi_reset_short`, `rsi_trigger_short` |
| `pullbackAtrDist` | `pullback_atr_dist` |
| `volMaLen` | `vol_ma_len` |
| `atrLen`, `atrMaLen`, `atrMaxRatio` | `atr_len`, `atr_ma_len`, `atr_max_ratio` |
| `atrStopMult`, `swingLen` | `atr_stop_mult`, `swing_len` |
| `rrTarget`, `minRr`, `syminfo.mintick` | `rr_target`, `min_rr`, `mintick` |
| `minTotalScore` | `min_total_score` |
| `slopeLookback`, `slopeAtrLen` | `slope_lookback`, `slope_atr_len` |

Important Pine-parity details now mirrored in Python:

- Trend does not require `ema50 > ema200`; it uses `close > emaSlow`, `emaFast > emaMid`, and `adx >= adxMin`.
- DI direction is kept for debug output but is not an entry requirement.
- RSI bounce uses stateful pullback tracking instead of a one-bar threshold check.
- Pullback checks both EMA20 and EMA50 proximity.
- ATR overheating uses `atr / sma(atr, atrMaLen) <= atrMaxRatio`.
- Entry scores use the Pine weighted score formula.
- A_OFF disables the EMA200 slope filter; B to E only change slope-filter mode/threshold.

## Debug Columns In `signals.csv`

The experiment output `reports/*_signals.csv` includes condition-level columns for TradingView comparison:

- Trend: `majorTrendLong`, `majorTrendShort`, `emaStackLong`, `emaStackShort`, `adxOk`
- RSI: `rsiPulledBackLong`, `rsiPulledBackShort`, `rsiBounceLong`, `rsiBounceShort`
- Pullback: `nearFast`, `nearMid`, `pullbackLong`, `pullbackShort`
- Filters: `volumeOk`, `atrOk`
- Risk/reward: `rrOkLong`, `rrOkShort`, `longRisk`, `shortRisk`, `longRr`, `shortRr`
- Slope: `ema200SlopeRaw`, `ema200SlopePct`, `ema200SlopeAtr`, `ema200SlopeLongOk`, `ema200SlopeShortOk`
- Scores: `trendScoreLong`, `trendScoreShort`, `momentumScoreLong`, `momentumScoreShort`, `volumeScore`, `volatilityScore`, `riskRewardScoreLong`, `riskRewardScoreShort`, `totalScoreLong`, `totalScoreShort`
- Signals: `longSignal`, `shortSignal`

When Python and TradingView entry dates differ, compare these columns on the surrounding bars first. The first column that differs usually points to the remaining parity gap.

## A_OFF 12-Trade Check

Recommended sequence:

1. Place local OHLCV data at `data/raw/7203_daily.csv`.
2. Run `python -m iris_lab.experiment --config configs/trend_pullback_7203_daily.yaml`.
3. Export TradingView A_OFF trade history to `data/raw/tradingview_7203_A_OFF_trades.csv`.
4. Run `python -m iris_lab.compare_trades --config configs/compare_7203_trades.yaml`.
5. If entry dates differ, inspect `reports/trend_pullback_7203_daily_A_OFF_signals.csv`.
6. If entries match but exits differ, inspect same-bar SL/TP priority, slippage, commission, and share sizing.

## Common Causes Of TradingView Drift

Python and TradingView results can differ because of:

- Fill price
- `process_orders_on_close` behavior
- Same-bar SL/TP priority
- Commission calculation
- Slippage interpretation
- Share quantity rounding
- Adjusted vs unadjusted prices
- Indicator warm-up and initialization
- ADX/ATR smoothing method
- RSI state management
- Differences between TradingView data and local CSV data

## Overfitting Warning

The A to E slope-filter comparison is a research aid, not proof of robustness. Avoid choosing a variant only because it wins on one symbol and one period. Validate across symbols, regimes, and out-of-sample periods before considering paper trading.

## Roadmap

1. Match the 7203 daily A_OFF 12 trades against TradingView
2. Reproduce the Pine logic more exactly
3. Expand to multi-symbol validation
4. Add regime-based validation
5. Add paper-trading simulation after the research layer is stable
6. Consider Live Bot architecture only after sufficient validation

Live trading is explicitly out of scope for the current project.

## Safety

Do not commit:

- `.env`
- API keys
- broker credentials
- account information
- raw market data files
- generated report files

Use `.env.example` only as a future placeholder for paper/live integrations.
