from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from iris_lab.indicators import add_indicators


SLOPE_MODE_THRESHOLDS: dict[str, float | None] = {
    "A_OFF": None,
    "B_DIRECTION_ONLY": 0.0,
    "C_ATR_010": 0.10,
    "D_ATR_020": 0.20,
    "E_ATR_030": 0.30,
}


@dataclass(frozen=True)
class SignalColumns:
    long_signal: str = "longSignal"
    short_signal: str = "shortSignal"
    long_stop: str = "longStop"
    short_stop: str = "shortStop"
    long_target: str = "longTarget"
    short_target: str = "shortTarget"
    total_score_long: str = "totalScoreLong"
    total_score_short: str = "totalScoreShort"


def generate_signals(
    ohlcv: pd.DataFrame,
    strategy_settings: dict,
    slope_mode: str = "A_OFF",
) -> pd.DataFrame:
    """Generate TradingView-comparable research columns for the strategy.

    The original Pine file is not present in this workspace, so every threshold
    is config-driven. The output preserves Pine-like column names to make row by
    row comparison easier after exporting TradingView strategy data.
    """
    if slope_mode not in SLOPE_MODE_THRESHOLDS:
        valid = ", ".join(SLOPE_MODE_THRESHOLDS)
        raise ValueError(f"Unknown slope mode: {slope_mode}. Valid modes: {valid}")

    df = add_indicators(_normalize_ohlcv_columns(ohlcv), strategy_settings)
    cols = SignalColumns()

    close = df["close"]
    high = df["high"]
    low = df["low"]
    open_ = df["open"]
    atr = df["atr"]
    ema20 = df["ema20"]
    ema50 = df["ema50"]
    ema200 = df["ema200"]
    rsi = df["rsi"]

    long_trend = (ema20 > ema50) & (ema50 > ema200)
    short_trend = (ema20 < ema50) & (ema50 < ema200)

    adx_min = float(strategy_settings.get("adx_min", 20.0))
    long_adx = (df["adx"] >= adx_min) & (df["plus_di"] > df["minus_di"])
    short_adx = (df["adx"] >= adx_min) & (df["minus_di"] > df["plus_di"])

    long_rsi = (
        (rsi.shift(1) <= float(strategy_settings.get("rsi_long_rebound", 45.0)))
        & (rsi > rsi.shift(1))
        & (rsi <= float(strategy_settings.get("rsi_long_ceiling", 65.0)))
    )
    short_rsi = (
        (rsi.shift(1) >= float(strategy_settings.get("rsi_short_rebound", 55.0)))
        & (rsi < rsi.shift(1))
        & (rsi >= float(strategy_settings.get("rsi_short_floor", 35.0)))
    )

    pullback_band = atr * float(strategy_settings.get("pullback_atr_band", 0.30))
    long_pullback = (low <= ema20 + pullback_band) & (close > ema20) & (close >= open_)
    short_pullback = (high >= ema20 - pullback_band) & (close < ema20) & (close <= open_)

    volume_ratio = float(strategy_settings.get("volume_min_ratio", 1.0))
    volume_ok = df["volume"] >= df["volume_ma"] * volume_ratio

    overheat_distance = float(strategy_settings.get("overheat_atr_distance", 2.5))
    not_overheated = (close - ema20).abs() <= atr * overheat_distance

    slope_lookback = int(strategy_settings.get("ema200_slope_lookback", 20))
    ema200_slope = ema200 - ema200.shift(slope_lookback)
    slope_threshold = SLOPE_MODE_THRESHOLDS[slope_mode]
    if slope_threshold is None:
        long_slope = pd.Series(True, index=df.index)
        short_slope = pd.Series(True, index=df.index)
    else:
        threshold_value = atr * slope_threshold
        long_slope = ema200_slope > threshold_value
        short_slope = ema200_slope < -threshold_value

    long_conditions = [
        long_trend,
        long_adx,
        long_rsi,
        long_pullback,
        volume_ok,
        not_overheated,
        long_slope,
    ]
    short_conditions = [
        short_trend,
        short_adx,
        short_rsi,
        short_pullback,
        volume_ok,
        not_overheated,
        short_slope,
    ]

    df[cols.total_score_long] = _score(long_conditions)
    df[cols.total_score_short] = _score(short_conditions)

    min_score = int(strategy_settings.get("min_score", len(long_conditions)))
    df[cols.long_signal] = df[cols.total_score_long] >= min_score
    df[cols.short_signal] = df[cols.total_score_short] >= min_score

    long_stop, short_stop = _build_stops(df, strategy_settings)
    df[cols.long_stop] = long_stop
    df[cols.short_stop] = short_stop

    rr = float(strategy_settings.get("rr", 2.0))
    long_risk = close - df[cols.long_stop]
    short_risk = df[cols.short_stop] - close
    df[cols.long_target] = close + long_risk * rr
    df[cols.short_target] = close - short_risk * rr

    df[cols.long_signal] = df[cols.long_signal] & (long_risk > 0)
    df[cols.short_signal] = df[cols.short_signal] & (short_risk > 0)

    df["ema200Slope"] = ema200_slope
    df["slopeMode"] = slope_mode
    df["longTrend"] = long_trend
    df["shortTrend"] = short_trend
    df["longAdx"] = long_adx
    df["shortAdx"] = short_adx
    df["longRsiRebound"] = long_rsi
    df["shortRsiRebound"] = short_rsi
    df["longPullback"] = long_pullback
    df["shortPullback"] = short_pullback
    df["volumeOk"] = volume_ok
    df["notOverheated"] = not_overheated
    df["longSlopeOk"] = long_slope
    df["shortSlopeOk"] = short_slope
    return df


def available_slope_modes() -> list[str]:
    return list(SLOPE_MODE_THRESHOLDS)


def _build_stops(df: pd.DataFrame, settings: dict) -> tuple[pd.Series, pd.Series]:
    stop_mode = str(settings.get("stop_mode", "atr")).lower()
    if stop_mode == "atr":
        multiple = float(settings.get("stop_atr_mult", 2.0))
        return df["close"] - df["atr"] * multiple, df["close"] + df["atr"] * multiple
    if stop_mode == "swing":
        lookback = int(settings.get("swing_lookback", 10))
        if lookback <= 0:
            raise ValueError("swing_lookback must be positive")
        low_source = df["low"]
        high_source = df["high"]
        if not bool(settings.get("include_current_bar_in_swing", True)):
            low_source = low_source.shift(1)
            high_source = high_source.shift(1)
        return (
            low_source.rolling(lookback, min_periods=lookback).min(),
            high_source.rolling(lookback, min_periods=lookback).max(),
        )
    raise ValueError(f"Unsupported stop_mode: {stop_mode}")


def _score(conditions: list[pd.Series]) -> pd.Series:
    score = pd.Series(0, index=conditions[0].index)
    for condition in conditions:
        score = score + condition.fillna(False).astype(int)
    return score


def _normalize_ohlcv_columns(df: pd.DataFrame) -> pd.DataFrame:
    normalized = df.copy()
    normalized.columns = [str(col).strip().lower() for col in normalized.columns]
    aliases = {
        "date": "date",
        "datetime": "date",
        "time": "date",
        "open": "open",
        "high": "high",
        "low": "low",
        "close": "close",
        "adj close": "close",
        "volume": "volume",
    }
    normalized = normalized.rename(columns={key: aliases[key] for key in normalized.columns if key in aliases})
    if "date" in normalized.columns:
        normalized["date"] = pd.to_datetime(normalized["date"])
        normalized = normalized.sort_values("date").set_index("date")
    required = ["open", "high", "low", "close", "volume"]
    missing = [column for column in required if column not in normalized.columns]
    if missing:
        raise ValueError(f"CSV must include columns: {required}. Missing: {missing}")
    return normalized[required].apply(pd.to_numeric, errors="coerce").dropna()
