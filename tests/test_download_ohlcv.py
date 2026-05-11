import pandas as pd

from scripts.download_ohlcv import format_ohlcv


def test_format_ohlcv_outputs_expected_columns():
    raw = pd.DataFrame(
        {
            "Date": ["2026-01-02"],
            "Open": [100],
            "High": [110],
            "Low": [90],
            "Close": [105],
            "Volume": [1234],
        }
    )

    out = format_ohlcv(raw)

    assert out.columns.tolist() == ["date", "open", "high", "low", "close", "volume"]


def test_format_ohlcv_drops_missing_rows():
    raw = pd.DataFrame(
        {
            "Date": ["2026-01-01", "2026-01-02"],
            "Open": [100, None],
            "High": [110, 111],
            "Low": [90, 91],
            "Close": [105, 106],
            "Volume": [1234, 2345],
        }
    )

    out = format_ohlcv(raw)

    assert len(out) == 1
    assert out.iloc[0]["date"] == "2026-01-01"


def test_format_ohlcv_sorts_dates_ascending():
    raw = pd.DataFrame(
        {
            "Date": ["2026-01-03", "2026-01-01", "2026-01-02"],
            "Open": [103, 101, 102],
            "High": [113, 111, 112],
            "Low": [93, 91, 92],
            "Close": [108, 106, 107],
            "Volume": [300, 100, 200],
        }
    )

    out = format_ohlcv(raw)

    assert out["date"].tolist() == ["2026-01-01", "2026-01-02", "2026-01-03"]
