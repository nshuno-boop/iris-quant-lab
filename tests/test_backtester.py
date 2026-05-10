import pandas as pd

from iris_lab.backtester import run_backtest


def test_backtester_takes_profit_after_close_entry():
    index = pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03"])
    signals = pd.DataFrame(
        {
            "open": [100, 101, 110],
            "high": [101, 112, 113],
            "low": [99, 100, 108],
            "close": [100, 111, 112],
            "atr": [2, 2, 2],
            "longSignal": [True, False, False],
            "shortSignal": [False, False, False],
            "longStop": [95, 0, 0],
            "longTarget": [110, 0, 0],
            "shortStop": [0, 0, 0],
            "shortTarget": [0, 0, 0],
        },
        index=index,
    )

    trades, equity = run_backtest(
        signals,
        {
            "trade_direction": "long",
            "initial_capital": 100_000,
            "commission_rate": 0,
            "slippage": 0,
            "tick_size": 1,
            "order_size_pct": 1,
            "allow_fractional_shares": True,
        },
    )

    assert len(trades) == 1
    assert trades.iloc[0]["exit_reason"] == "take_profit"
    assert equity.iloc[-1]["equity"] > 100_000
