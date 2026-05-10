import pandas as pd

from iris_lab.strategy_trend_pullback import (
    atr_overheat_filter,
    ema200_slope_filter,
    pullback_conditions,
    rsi_state_and_bounce,
    weighted_score_components,
)


def test_rsi_state_bounces_only_on_trigger_cross_after_pullback():
    rsi = pd.Series([55, 44, 46, 49, 50, 51, 52], dtype=float)

    out = rsi_state_and_bounce(
        rsi,
        reset_long=45,
        trigger_long=50,
        reset_short=55,
        trigger_short=50,
    )

    assert bool(out["rsiPulledBackLong"].iloc[1]) is True
    assert out["rsiBounceLong"].tolist() == [False, False, False, False, False, True, False]


def test_pullback_conditions_use_ema20_and_ema50_with_candle_direction():
    index = pd.RangeIndex(3)
    out = pullback_conditions(
        open_=pd.Series([99, 101, 101], index=index, dtype=float),
        high=pd.Series([101, 111, 112], index=index, dtype=float),
        low=pd.Series([98, 100, 108], index=index, dtype=float),
        close=pd.Series([101, 102, 99], index=index, dtype=float),
        ema_fast=pd.Series([100, 95, 95], index=index, dtype=float),
        ema_mid=pd.Series([110, 110, 100], index=index, dtype=float),
        atr=pd.Series([2, 10, 1], index=index, dtype=float),
        pullback_atr_dist=0.8,
    )

    assert bool(out["nearFast"].iloc[0]) is True
    assert bool(out["nearMid"].iloc[1]) is True
    assert bool(out["pullbackLong"].iloc[0]) is True
    assert bool(out["pullbackShort"].iloc[2]) is True


def test_atr_overheat_filter_uses_atr_ratio():
    out = atr_overheat_filter(
        atr=pd.Series([10.0, 19.0, 18.0]),
        atr_ma=pd.Series([10.0, 10.0, 10.0]),
        atr_max_ratio=1.8,
    )

    assert out.tolist() == [True, False, True]


def test_ema200_slope_filter_modes():
    df = pd.DataFrame(
        {
            "ema200": [100.0, 101.0, 103.0, 106.0],
            "atr": [10.0, 10.0, 10.0, 10.0],
            "slope_atr": [10.0, 10.0, 10.0, 10.0],
        }
    )

    off = ema200_slope_filter(df, {"use_ema200_slope": False, "slope_lookback": 1})
    direction = ema200_slope_filter(
        df,
        {"use_ema200_slope": True, "slope_mode": "DirectionOnly", "slope_lookback": 1},
    )
    atr_normalized = ema200_slope_filter(
        df,
        {
            "use_ema200_slope": True,
            "slope_mode": "ATRNormalized",
            "slope_lookback": 1,
            "min_slope_atr": 0.25,
        },
    )

    assert off["ema200SlopeLongOk"].tolist() == [True, True, True, True]
    assert direction["ema200SlopeLongOk"].tolist() == [False, True, True, True]
    assert atr_normalized["ema200SlopeLongOk"].tolist() == [False, False, False, True]


def test_weighted_score_matches_pine_formula():
    df = pd.DataFrame(
        {
            "majorTrendLong": [True],
            "majorTrendShort": [False],
            "emaStackLong": [True],
            "emaStackShort": [False],
            "adxOk": [True],
            "rsiBounceLong": [True],
            "rsiBounceShort": [False],
            "rsi": [55.0],
            "pullbackLong": [True],
            "pullbackShort": [False],
            "volume": [80.0],
            "volume_ma": [100.0],
            "volumeOk": [False],
            "atr": [20.0],
            "atr_ma": [10.0],
            "atrOk": [False],
            "longRr": [1.5],
            "shortRr": [0.75],
        }
    )

    out = weighted_score_components(df, min_rr=1.5, atr_max_ratio=1.8)

    assert out["trendScoreLong"].iloc[0] == 100
    assert out["momentumScoreLong"].iloc[0] == 100
    assert out["volumeScore"].iloc[0] == 80
    assert out["volatilityScore"].iloc[0] == 80
    assert out["riskRewardScoreLong"].iloc[0] == 100
    assert out["totalScoreLong"].iloc[0] == 94.0
