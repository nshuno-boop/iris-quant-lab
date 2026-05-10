# Pine Script Sources

This directory keeps TradingView/Pine Script sources that are used as the reference for the Python research implementation.

## Saved Files

The following hardcoded strategy variants were copied from local TradingView scripts after basic safety checks:

- `hardcoded_patterns/IRIS_Trend_Pullback_v1_A_OFF.pine`
- `hardcoded_patterns/IRIS_Trend_Pullback_v1_B_DirectionOnly.pine`
- `hardcoded_patterns/IRIS_Trend_Pullback_v1_C_ATR_010.pine`
- `hardcoded_patterns/IRIS_Trend_Pullback_v1_D_ATR_020.pine`
- `hardcoded_patterns/IRIS_Trend_Pullback_v1_E_ATR_030.pine`

Each saved file was checked for:

- exactly one `//@version=6`
- a `strategy(...)` declaration
- no mixed `indicator(...)` declaration
- no TradingView starter-template tail such as `indicator("マイスクリプト")` or `plot(close)`

## Not Saved Yet

Generic canonical files are intentionally not committed yet:

- `trend_pullback_research_strategy.pine`
- `trend_pullback_research_indicator.pine`

Add them only after they are confirmed to compile and run in TradingView. Do not commit broken, partially copied, or template-mixed Pine code.
