import pandas as pd

from iris_lab.indicators import add_indicators, atr, ema, pine_rma, rsi


def test_core_indicators_return_aligned_series():
    data = pd.Series(range(1, 31), dtype=float)

    assert len(ema(data, 5)) == len(data)
    assert len(rsi(data, 14)) == len(data)
    assert len(atr(data + 1, data - 1, data, 14)) == len(data)


def test_add_indicators_adds_expected_columns():
    df = pd.DataFrame(
        {
            "open": range(1, 260),
            "high": range(2, 261),
            "low": range(0, 259),
            "close": range(1, 260),
            "volume": [1000] * 259,
        }
    )
    out = add_indicators(df, {})

    for column in ["ema20", "ema50", "ema200", "rsi", "atr", "adx", "plus_di", "minus_di", "volume_ma"]:
        assert column in out.columns


def test_pine_rma_uses_sma_seed_then_wilder_smoothing():
    series = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])

    out = pine_rma(series, 3)

    assert pd.isna(out.iloc[0])
    assert pd.isna(out.iloc[1])
    assert out.iloc[2] == 2.0
    assert out.iloc[3] == (2.0 * 2 + 4.0) / 3
    assert out.iloc[4] == (((2.0 * 2 + 4.0) / 3) * 2 + 5.0) / 3
