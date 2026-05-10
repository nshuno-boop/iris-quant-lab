from __future__ import annotations

import pandas as pd


def ema(series: pd.Series, length: int) -> pd.Series:
    """TradingView-style EMA using pandas ewm."""
    _validate_length(length, "EMA")
    return series.astype(float).ewm(span=length, adjust=False, min_periods=length).mean()


def rma(series: pd.Series, length: int) -> pd.Series:
    """Wilder's moving average, used by RSI, ATR, and ADX."""
    _validate_length(length, "RMA")
    return series.astype(float).ewm(alpha=1 / length, adjust=False, min_periods=length).mean()


def rsi(close: pd.Series, length: int = 14) -> pd.Series:
    _validate_length(length, "RSI")
    delta = close.astype(float).diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = rma(gain, length)
    avg_loss = rma(loss, length)
    rs = avg_gain / avg_loss.replace(0, pd.NA)
    out = 100 - (100 / (1 + rs))
    return out.fillna(100).where(avg_loss != 0, 100)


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


def atr(high: pd.Series, low: pd.Series, close: pd.Series, length: int = 14) -> pd.Series:
    _validate_length(length, "ATR")
    return rma(true_range(high, low, close), length)


def adx(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    length: int = 14,
) -> pd.DataFrame:
    """Return ADX, +DI, and -DI using Wilder smoothing."""
    _validate_length(length, "ADX")
    high = high.astype(float)
    low = low.astype(float)

    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)

    atr_values = atr(high, low, close, length)
    plus_di = 100 * rma(plus_dm, length) / atr_values.replace(0, pd.NA)
    minus_di = 100 * rma(minus_dm, length) / atr_values.replace(0, pd.NA)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, pd.NA)
    adx_values = rma(dx, length)

    return pd.DataFrame(
        {
            "adx": adx_values,
            "plus_di": plus_di,
            "minus_di": minus_di,
        },
        index=close.index,
    )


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
    out["ema20"] = ema(out["close"], int(settings.get("ema_fast", 20)))
    out["ema50"] = ema(out["close"], int(settings.get("ema_mid", 50)))
    out["ema200"] = ema(out["close"], int(settings.get("ema_slow", 200)))
    out["rsi"] = rsi(out["close"], int(settings.get("rsi_period", 14)))
    out["atr"] = atr(
        out["high"],
        out["low"],
        out["close"],
        int(settings.get("atr_period", 14)),
    )
    adx_frame = adx(
        out["high"],
        out["low"],
        out["close"],
        int(settings.get("adx_period", 14)),
    )
    out = out.join(adx_frame)
    out["volume_ma"] = volume_ma(out["volume"], int(settings.get("volume_ma_period", 20)))
    return out


def _validate_length(length: int, name: str) -> None:
    if length <= 0:
        raise ValueError(f"{name} length must be positive, got {length}")
