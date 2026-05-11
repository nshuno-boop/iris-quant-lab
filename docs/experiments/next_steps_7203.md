# 7203 Daily Pine Parity Next Steps

Reference target:

- Symbol: TSE:7203
- Timeframe: daily
- Pine variant: `pine/hardcoded_patterns/IRIS_Trend_Pullback_v1_A_OFF.pine`
- Mode: long only
- Expected TradingView closed trades: 12

## Required Local Files

Place these files locally. They are intentionally ignored by Git.

```text
data/raw/7203_daily.csv
data/raw/tradingview_7203_A_OFF_trades.csv
data/raw/tradingview_7203_A_OFF_signals.csv
```

## Run Order

```powershell
python -m iris_lab.experiment --config configs/trend_pullback_7203_daily.yaml
python -m iris_lab.compare_signals --config configs/compare_7203_signals.yaml
python -m iris_lab.compare_trades --config configs/compare_7203_trades.yaml
```

`compare_signals` is useful before `compare_trades` when entry dates differ. It tells you which indicator or condition column first diverged.

## First Things To Compare

1. `longSignal` dates in `reports/trend_pullback_7203_daily_A_OFF_signals.csv`
2. `entry_date` in `reports/trend_pullback_7203_daily_A_OFF_trades.csv`
3. TradingView A_OFF exported trade list

If entry dates differ, compare these debug columns around the first mismatch:

- `majorTrendLong`
- `emaStackLong`
- `adxOk`
- `rsiPulledBackLong`
- `rsiBounceLong`
- `nearFast`
- `nearMid`
- `pullbackLong`
- `volumeOk`
- `atrOk`
- `rrOkLong`
- `totalScoreLong`

Or run:

```powershell
python -m iris_lab.compare_signals --config configs/compare_7203_signals.yaml
```

Recommended order when reading `reports/signal_diff_7203.md`:

1. `close` / OHLCV
2. `ema20` / `ema50` / `ema200`
3. `rsi` / `atr` / `adx`
4. `majorTrendLong` / `emaStackLong` / `adxOk`
5. `rsiPulledBackLong` / `rsiBounceLong`
6. `nearFast` / `nearMid` / `pullbackLong`
7. `volumeOk` / `atrOk` / `rrOkLong`
8. `totalScoreLong`
9. `longSignal`

If entry dates match but exits differ, check:

- same-bar SL/TP priority
- process-orders-on-close behavior
- slippage application
- commission application
- fractional versus rounded share quantity
- adjusted versus unadjusted CSV prices

## Current Boundary

This project is still research/backtesting only. Do not add broker API connections, order placement, or live automation while resolving Pine parity.
