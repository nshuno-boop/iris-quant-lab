from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from iris_lab.indicators import add_indicators


SLOPE_MODE_CONFIG: dict[str, dict[str, Any]] = {
    "A_OFF": {"use": False, "mode": "ATRNormalized", "min_slope_atr": 0.20, "min_slope_pct": 0.20},
    "B_DIRECTION_ONLY": {"use": True, "mode": "DirectionOnly", "min_slope_atr": 0.20, "min_slope_pct": 0.20},
    "C_ATR_010": {"use": True, "mode": "ATRNormalized", "min_slope_atr": 0.10, "min_slope_pct": 0.20},
    "D_ATR_020": {"use": True, "mode": "ATRNormalized", "min_slope_atr": 0.20, "min_slope_pct": 0.20},
    "E_ATR_030": {"use": True, "mode": "ATRNormalized", "min_slope_atr": 0.30, "min_slope_pct": 0.20},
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
    """Generate Pine-parity research columns for the Trend Pullback strategy."""
    if slope_mode not in SLOPE_MODE_CONFIG:
        valid = ", ".join(SLOPE_MODE_CONFIG)
        raise ValueError(f"Unknown slope mode: {slope_mode}. Valid modes: {valid}")

    df = add_indicators(_normalize_ohlcv_columns(ohlcv), strategy_settings)
    cols = SignalColumns()
    settings = _merged_settings(strategy_settings, slope_mode)

    close = df["close"]
    high = df["high"]
    low = df["low"]
    open_ = df["open"]
    atr = df["atr"]
    atr_ma = df["atr_ma"]
    ema_fast = df["ema20"]
    ema_mid = df["ema50"]
    ema_slow = df["ema200"]
    rsi = df["rsi"]
    vol_ma = df["volume_ma"]

    allow_long, allow_short = _trade_direction_flags(settings)

    df["majorTrendLong"] = close > ema_slow
    df["majorTrendShort"] = close < ema_slow
    df["emaStackLong"] = ema_fast > ema_mid
    df["emaStackShort"] = ema_fast < ema_mid
    df["adxOk"] = df["adx"] >= float(_setting(settings, "adx_min", default=20.0))

    rsi_state = rsi_state_and_bounce(
        rsi=rsi,
        reset_long=float(_setting(settings, "rsi_reset_long", "rsi_long_rebound", default=45.0)),
        trigger_long=float(_setting(settings, "rsi_trigger_long", default=50.0)),
        reset_short=float(_setting(settings, "rsi_reset_short", "rsi_short_rebound", default=55.0)),
        trigger_short=float(_setting(settings, "rsi_trigger_short", default=50.0)),
    )
    df = df.join(rsi_state)

    pullback_atr_dist = float(_setting(settings, "pullback_atr_dist", "pullback_atr_band", default=0.8))
    pullback = pullback_conditions(open_, high, low, close, ema_fast, ema_mid, atr, pullback_atr_dist)
    df = df.join(pullback)

    df["volumeOk"] = df["volume"] > vol_ma
    atr_ratio = atr / atr_ma
    atr_max_ratio = float(_setting(settings, "atr_max_ratio", default=1.8))
    df["atrOk"] = atr_overheat_filter(atr, atr_ma, atr_max_ratio)

    long_stop, short_stop = _build_stops(df, settings)
    df[cols.long_stop] = long_stop
    df[cols.short_stop] = short_stop

    rr_target = float(_setting(settings, "rr_target", "rr", default=2.0))
    min_rr = float(_setting(settings, "min_rr", default=1.5))
    min_tick = float(_setting(settings, "mintick", default=1.0))
    df["longRisk"] = close - df[cols.long_stop]
    df["shortRisk"] = df[cols.short_stop] - close
    df[cols.long_target] = close + df["longRisk"] * rr_target
    df[cols.short_target] = close - df["shortRisk"] * rr_target
    df["longRr"] = ((df[cols.long_target] - close) / df["longRisk"]).where(df["longRisk"] > 0, 0.0)
    df["shortRr"] = ((close - df[cols.short_target]) / df["shortRisk"]).where(df["shortRisk"] > 0, 0.0)
    df["rrOkLong"] = (df["longRisk"] > min_tick) & (df["longRr"] >= min_rr)
    df["rrOkShort"] = (df["shortRisk"] > min_tick) & (df["shortRr"] >= min_rr)

    slope = ema200_slope_filter(df, settings)
    df = df.join(slope)

    use_major_trend = bool(_setting(settings, "use_major_trend", default=True))
    use_ema_stack = bool(_setting(settings, "use_ema_stack", default=True))
    use_adx = bool(_setting(settings, "use_adx", default=True))
    use_rsi = bool(_setting(settings, "use_rsi", default=True))
    use_pullback = bool(_setting(settings, "use_pullback", default=True))
    use_volume = bool(_setting(settings, "use_volume", default=True))
    use_atr_filter = bool(_setting(settings, "use_atr_filter", default=True))

    always = pd.Series(True, index=df.index)
    df["longTrendBaseOk"] = (
        (df["majorTrendLong"] if use_major_trend else always)
        & (df["emaStackLong"] if use_ema_stack else always)
        & (df["adxOk"] if use_adx else always)
    )
    df["shortTrendBaseOk"] = (
        (df["majorTrendShort"] if use_major_trend else always)
        & (df["emaStackShort"] if use_ema_stack else always)
        & (df["adxOk"] if use_adx else always)
    )
    df["longTrendOk"] = df["longTrendBaseOk"] & df["ema200SlopeLongOk"]
    df["shortTrendOk"] = df["shortTrendBaseOk"] & df["ema200SlopeShortOk"]

    df["longSetupOk"] = (
        (df["rsiBounceLong"] if use_rsi else always)
        & (df["pullbackLong"] if use_pullback else always)
        & (df["volumeOk"] if use_volume else always)
        & (df["atrOk"] if use_atr_filter else always)
        & df["rrOkLong"]
    )
    df["shortSetupOk"] = (
        (df["rsiBounceShort"] if use_rsi else always)
        & (df["pullbackShort"] if use_pullback else always)
        & (df["volumeOk"] if use_volume else always)
        & (df["atrOk"] if use_atr_filter else always)
        & df["rrOkShort"]
    )

    score_frame = weighted_score_components(
        df,
        min_rr=min_rr,
        atr_max_ratio=atr_max_ratio,
        rsi_trigger_long=float(_setting(settings, "rsi_trigger_long", default=50.0)),
        rsi_trigger_short=float(_setting(settings, "rsi_trigger_short", default=50.0)),
    )
    df = df.join(score_frame)

    min_total_score = float(_setting(settings, "min_total_score", "minTotalScore", default=70.0))
    confirmed = pd.Series(True, index=df.index)
    df[cols.long_signal] = (
        confirmed
        & allow_long
        & df["longTrendOk"]
        & df["longSetupOk"]
        & (df[cols.total_score_long] >= min_total_score)
    )
    df[cols.short_signal] = (
        confirmed
        & allow_short
        & df["shortTrendOk"]
        & df["shortSetupOk"]
        & (df[cols.total_score_short] >= min_total_score)
    )

    df["slopeMode"] = slope_mode
    # Backward-compatible aliases retained for older analysis notebooks.
    df["ema200Slope"] = df["ema200SlopeRaw"]
    df["longTrend"] = df["longTrendOk"]
    df["shortTrend"] = df["shortTrendOk"]
    df["longAdx"] = df["adxOk"]
    df["shortAdx"] = df["adxOk"]
    df["longRsiRebound"] = df["rsiBounceLong"]
    df["shortRsiRebound"] = df["rsiBounceShort"]
    df["longPullback"] = df["pullbackLong"]
    df["shortPullback"] = df["pullbackShort"]
    df["notOverheated"] = df["atrOk"]
    df["longSlopeOk"] = df["ema200SlopeLongOk"]
    df["shortSlopeOk"] = df["ema200SlopeShortOk"]
    return df


def available_slope_modes() -> list[str]:
    return list(SLOPE_MODE_CONFIG)


def rsi_state_and_bounce(
    rsi: pd.Series,
    reset_long: float,
    trigger_long: float,
    reset_short: float,
    trigger_short: float,
) -> pd.DataFrame:
    pulled_long = False
    pulled_short = False
    rows: list[dict[str, bool]] = []
    previous_rsi: float | None = None

    for value in rsi.astype(float):
        previous_pulled_long = pulled_long
        previous_pulled_short = pulled_short
        rsi_bounce_long = (
            previous_pulled_long
            and previous_rsi is not None
            and previous_rsi <= trigger_long
            and value > trigger_long
        )
        rsi_bounce_short = (
            previous_pulled_short
            and previous_rsi is not None
            and previous_rsi >= trigger_short
            and value < trigger_short
        )

        if pd.notna(value):
            if value < reset_long:
                pulled_long = True
            if value > trigger_long:
                pulled_long = False
            if value > reset_short:
                pulled_short = True
            if value < trigger_short:
                pulled_short = False

        rows.append(
            {
                "rsiPulledBackLong": pulled_long,
                "rsiPulledBackShort": pulled_short,
                "rsiBounceLong": bool(rsi_bounce_long),
                "rsiBounceShort": bool(rsi_bounce_short),
            }
        )
        previous_rsi = value if pd.notna(value) else previous_rsi

    return pd.DataFrame(rows, index=rsi.index)


def pullback_conditions(
    open_: pd.Series,
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    ema_fast: pd.Series,
    ema_mid: pd.Series,
    atr: pd.Series,
    pullback_atr_dist: float,
) -> pd.DataFrame:
    near_fast = (
        (close - ema_fast).abs() <= atr * pullback_atr_dist
    ) | ((low <= ema_fast) & (close > ema_fast)) | ((high >= ema_fast) & (close < ema_fast))
    near_mid = (
        (close - ema_mid).abs() <= atr * pullback_atr_dist
    ) | ((low <= ema_mid) & (close > ema_mid)) | ((high >= ema_mid) & (close < ema_mid))
    return pd.DataFrame(
        {
            "nearFast": near_fast,
            "nearMid": near_mid,
            "pullbackLong": (near_fast | near_mid) & (close > open_),
            "pullbackShort": (near_fast | near_mid) & (close < open_),
        },
        index=close.index,
    )


def atr_overheat_filter(atr: pd.Series, atr_ma: pd.Series, atr_max_ratio: float) -> pd.Series:
    atr_ok = ~(atr_ma > 0) | ((atr / atr_ma) <= atr_max_ratio)
    return atr_ok.fillna(False)


def ema200_slope_filter(df: pd.DataFrame, settings: dict) -> pd.DataFrame:
    slope_lookback = int(_setting(settings, "slope_lookback", "ema200_slope_lookback", default=20))
    ema_slow = df["ema200"]
    slope_base = ema_slow.shift(slope_lookback)
    slope_raw = ema_slow - slope_base
    slope_pct = 100 * slope_raw / slope_base
    slope_atr_base = df.get("slope_atr", df["atr"])
    slope_atr = slope_raw / slope_atr_base
    slope_ready = (
        slope_raw.notna()
        & slope_pct.notna()
        & slope_atr.notna()
        & (slope_base != 0)
        & (slope_atr_base != 0)
    )

    use_slope = bool(_setting(settings, "use_ema200_slope", default=False))
    mode = str(_setting(settings, "slope_mode", default="ATRNormalized"))
    min_slope_atr = float(_setting(settings, "min_slope_atr", default=0.20))
    min_slope_pct = float(_setting(settings, "min_slope_pct", default=0.20))

    if not use_slope:
        long_ok = pd.Series(True, index=df.index)
        short_ok = pd.Series(True, index=df.index)
    elif mode == "DirectionOnly":
        long_ok = slope_ready & (slope_raw > 0)
        short_ok = slope_ready & (slope_raw < 0)
    elif mode == "Percent":
        long_ok = slope_ready & (slope_pct >= min_slope_pct)
        short_ok = slope_ready & (slope_pct <= -min_slope_pct)
    else:
        long_ok = slope_ready & (slope_atr >= min_slope_atr)
        short_ok = slope_ready & (slope_atr <= -min_slope_atr)

    return pd.DataFrame(
        {
            "ema200SlopeRaw": slope_raw,
            "ema200SlopePct": slope_pct,
            "ema200SlopeAtr": slope_atr,
            "slopeReady": slope_ready,
            "ema200SlopeLongOk": long_ok,
            "ema200SlopeShortOk": short_ok,
        },
        index=df.index,
    )


def weighted_score_components(
    df: pd.DataFrame,
    min_rr: float,
    atr_max_ratio: float,
    rsi_trigger_long: float = 50.0,
    rsi_trigger_short: float = 50.0,
) -> pd.DataFrame:
    trend_score_long = (
        df["majorTrendLong"].fillna(False).astype(int) * 35
        + df["emaStackLong"].fillna(False).astype(int) * 35
        + df["adxOk"].fillna(False).astype(int) * 30
    )
    trend_score_short = (
        df["majorTrendShort"].fillna(False).astype(int) * 35
        + df["emaStackShort"].fillna(False).astype(int) * 35
        + df["adxOk"].fillna(False).astype(int) * 30
    )
    momentum_score_long = (
        df["rsiBounceLong"].fillna(False).astype(int) * 55
        + (~df["rsiBounceLong"].fillna(False) & (df["rsi"] > rsi_trigger_long)).astype(int) * 30
        + df["pullbackLong"].fillna(False).astype(int) * 45
    )
    momentum_score_short = (
        df["rsiBounceShort"].fillna(False).astype(int) * 55
        + (~df["rsiBounceShort"].fillna(False) & (df["rsi"] < rsi_trigger_short)).astype(int) * 30
        + df["pullbackShort"].fillna(False).astype(int) * 45
    )
    volume_ratio = df["volume"] / df["volume_ma"]
    volume_fallback = (volume_ratio * 100).where(df["volume_ma"] > 0, 0).fillna(0)
    volume_score = pd.Series(100.0, index=df.index).where(
        df["volumeOk"], _clamp(volume_fallback, 0, 100)
    )
    atr_ratio = df["atr"] / df["atr_ma"]
    volatility_penalty = 100 - ((atr_ratio - atr_max_ratio) * 100)
    volatility_score = pd.Series(100.0, index=df.index).where(
        df["atrOk"], volatility_penalty.clip(lower=0)
    )
    risk_reward_score_long = _clamp(df["longRr"] / min_rr * 100 if min_rr > 0 else 100, 0, 100)
    risk_reward_score_short = _clamp(df["shortRr"] / min_rr * 100 if min_rr > 0 else 100, 0, 100)

    total_score_long = (
        trend_score_long * 0.30
        + momentum_score_long * 0.25
        + volume_score * 0.15
        + volatility_score * 0.15
        + risk_reward_score_long * 0.15
    )
    total_score_short = (
        trend_score_short * 0.30
        + momentum_score_short * 0.25
        + volume_score * 0.15
        + volatility_score * 0.15
        + risk_reward_score_short * 0.15
    )

    return pd.DataFrame(
        {
            "trendScoreLong": trend_score_long,
            "trendScoreShort": trend_score_short,
            "momentumScoreLong": momentum_score_long,
            "momentumScoreShort": momentum_score_short,
            "volumeScore": volume_score,
            "volatilityScore": volatility_score,
            "riskRewardScoreLong": risk_reward_score_long,
            "riskRewardScoreShort": risk_reward_score_short,
            "totalScoreLong": total_score_long,
            "totalScoreShort": total_score_short,
        },
        index=df.index,
    )


def _build_stops(df: pd.DataFrame, settings: dict) -> tuple[pd.Series, pd.Series]:
    stop_mode = str(_setting(settings, "stop_mode", default="atr")).lower()
    if stop_mode in {"atr", "atr倍率"}:
        multiple = float(_setting(settings, "atr_stop_mult", "stop_atr_mult", default=1.5))
        return df["close"] - df["atr"] * multiple, df["close"] + df["atr"] * multiple
    if stop_mode in {"swing", "直近安値/高値"}:
        lookback = int(_setting(settings, "swing_len", "swing_lookback", default=10))
        if lookback <= 0:
            raise ValueError("swing lookback must be positive")
        return (
            df["low"].rolling(lookback, min_periods=lookback).min(),
            df["high"].rolling(lookback, min_periods=lookback).max(),
        )
    raise ValueError(f"Unsupported stop_mode: {stop_mode}")


def _merged_settings(settings: dict, slope_mode: str) -> dict:
    merged = dict(settings)
    slope_config = SLOPE_MODE_CONFIG[slope_mode]
    merged["use_ema200_slope"] = slope_config["use"]
    merged["slope_mode"] = slope_config["mode"]
    merged["min_slope_atr"] = slope_config["min_slope_atr"]
    merged["min_slope_pct"] = slope_config["min_slope_pct"]
    return merged


def _trade_direction_flags(settings: dict) -> tuple[pd.Series | bool, pd.Series | bool]:
    direction = str(_setting(settings, "trade_direction", default="both")).lower()
    allow_long = direction in {"long", "both", "ロングのみ", "両方"}
    allow_short = direction in {"short", "both", "ショートのみ", "両方"}
    return allow_long, allow_short


def _clamp(value: pd.Series | float, lower: float, upper: float) -> pd.Series | float:
    if isinstance(value, pd.Series):
        return value.clip(lower=lower, upper=upper)
    return max(lower, min(upper, value))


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


def _setting(settings: dict, *keys: str, default: object) -> object:
    for key in keys:
        if key in settings:
            return settings[key]
    return default
