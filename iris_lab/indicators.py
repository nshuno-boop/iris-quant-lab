from __future__ import annotations

import pandas as pd


def ema(series: pd.Series, length: int) -> pd.Series:
    """TradingView-style EMA using pandas ewm."""
    _validate_length(length, "EMA")
    return series.astype(float).ewm(span=length, adjust=False, min_periods=length).mean()


def pine_rma(series: pd.Series, length: int) -> pd.Series:
    """Pine-like `ta.rma` with an SMA seed followed by Wilder smoothing.

    TradingView seeds `ta.rma` with an SMA once enough non-na source values are
    available, then applies `prev + alpha * (source - prev)`. This narrows the
    gap versus a raw pandas `ewm`, although exported TradingView indicator
    values should still be used as the final parity check.
    """
    _validate_length(length, "RMA")
    values = series.astype(float)
    sma_seed = values.rolling(length, min_periods=length).mean()
    output = pd.Series(float("nan"), index=values.index, dtype="float64")
    previous: float | None = None

    for index, value in values.items():
        if previous is None:
            seed = sma_seed.loc[index]
            if pd.notna(seed):
                previous = float(seed)
                output.loc[index] = previous
            continue
        if pd.isna(value):
            output.loc[index] = previous
            continue
        previous = (previous * (length - 1) + float(value)) / length
        output.loc[index] = previous
    return output


def rma(series: pd.Series, length: int) -> pd.Series:
    """Backward-compatible alias for Pine-style RMA."""
    return pine_rma(series, length)


def pine_rsi(close: pd.Series, length: int = 14) -> pd.Series:
    """Pine-like `ta.rsi` built from `pine_rma` gain/loss averages."""
    _validate_length(length, "RSI")
    delta = close.astype(float).diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = pine_rma(gain, length)
    avg_loss = pine_rma(loss, length)
    rs = avg_gain / avg_loss.replace(0, pd.NA)
    out = 100 - (100 / (1 + rs))
    out = out.where(avg_gain != 0, 0)
    out = out.where(avg_loss != 0, 100)
    return out


def rsi(close: pd.Series, length: int = 14) -> pd.Series:
    """Backward-compatible alias for Pine-style RSI."""
    return pine_rsi(close, length)


def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    high = high.astype(float)
    low = low.astype(float)
    close = close.astype(float)
    previous_close = close.shift(1)
    ranges = pd.concat(
        [
            high - low,
            (high - previous_close).abs(),
            (low - previous_close).abs(),
        ],
        axis=1,
    )
    return ranges.max(axis=1)


def pine_atr(high: pd.Series, low: pd.Series, close: pd.Series, length: int = 14) -> pd.Series:
    """Pine-like `ta.atr`, i.e. true range smoothed with `pine_rma`."""
    _validate_length(length, "ATR")
    return pine_rma(true_range(high, low, close), length)


def atr(high: pd.Series, low: pd.Series, close: pd.Series, length: int = 14) -> pd.Series:
    """Backward-compatible alias for Pine-style ATR."""
    return pine_atr(high, low, close, length)


def pine_dmi(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    length: int = 14,
    smoothing: int | None = None,
) -> pd.DataFrame:
    """Pine-like `ta.dmi(diLen, adxSmoothing)`.

    Pine's `ta.dmi(diLen, adxSmoothing)` separates the DI length from the ADX
    smoothing length. Values should be compared with TradingView exports before
    assuming perfect parity because platform warm-up behavior can still differ.
    """
    _validate_length(length, "ADX")
    smoothing = length if smoothing is None else smoothing
    _validate_length(smoothing, "ADX smoothing")
    high = high.astype(float)
    low = low.astype(float)

    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)

    atr_values = pine_atr(high, low, close, length)
    plus_di = 100 * pine_rma(plus_dm, length) / atr_values.replace(0, pd.NA)
    minus_di = 100 * pine_rma(minus_dm, length) / atr_values.replace(0, pd.NA)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, pd.NA)
    adx_values = pine_rma(dx, smoothing)

    return pd.DataFrame(
        {
            "adx": adx_values,
            "plus_di": plus_di,
            "minus_di": minus_di,
        },
        index=close.index,
    )


def adx(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    length: int = 14,
    smoothing: int | None = None,
) -> pd.DataFrame:
    """Backward-compatible alias for Pine-style DMI/ADX."""
    return pine_dmi(high, low, close, length, smoothing)


def volume_ma(volume: pd.Series, length: int = 20) -> pd.Series:
    _validate_length(length, "Volume MA")
    return volume.astype(float).rolling(length, min_periods=length).mean()


def add_indicators(df: pd.DataFrame, settings: dict) -> pd.DataFrame:
    """Add all indicators required by the trend pullback strategy."""
    required = {"open", "high", "low", "close", "volume"}
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(f"OHLCV columns are missing: {sorted(missing)}")

    out = df.copy()
    ema_fast_len = int(_setting(settings, "ema_fast_len", "ema_fast", default=20))
    ema_mid_len = int(_setting(settings, "ema_mid_len", "ema_mid", default=50))
    ema_slow_len = int(_setting(settings, "ema_slow_len", "ema_slow", default=200))
    rsi_len = int(_setting(settings, "rsi_len", "rsi_period", default=14))
    atr_len = int(_setting(settings, "atr_len", "atr_period", default=14))
    di_len = int(_setting(settings, "di_len", "adx_period", default=14))
    adx_smoothing = int(_setting(settings, "adx_smoothing", "adx_period", default=14))
    vol_ma_len = int(_setting(settings, "vol_ma_len", "volume_ma_period", default=20))
    atr_ma_len = int(_setting(settings, "atr_ma_len", default=50))
    slope_atr_len = int(_setting(settings, "slope_atr_len", default=14))

    out["ema20"] = ema(out["close"], ema_fast_len)
    out["ema50"] = ema(out["close"], ema_mid_len)
    out["ema200"] = ema(out["close"], ema_slow_len)
    out["rsi"] = rsi(out["close"], rsi_len)
    out["atr"] = atr(
        out["high"],
        out["low"],
        out["close"],
        atr_len,
    )
    out["atr_ma"] = out["atr"].rolling(atr_ma_len, min_periods=atr_ma_len).mean()
    out["slope_atr"] = atr(out["high"], out["low"], out["close"], slope_atr_len)
    adx_frame = adx(
        out["high"],
        out["low"],
        out["close"],
        di_len,
        adx_smoothing,
    )
    out = out.join(adx_frame)
    out["volume_ma"] = volume_ma(out["volume"], vol_ma_len)
    return out


def _validate_length(length: int, name: str) -> None:
    if length <= 0:
        raise ValueError(f"{name} length must be positive, got {length}")


def _setting(settings: dict, *keys: str, default: object) -> object:
    for key in keys:
        if key in settings:
            return settings[key]
    return default
