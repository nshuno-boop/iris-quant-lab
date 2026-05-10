import pandas as pd

from iris_lab.indicators import add_indicators, atr, ema, rsi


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
