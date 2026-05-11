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


def test_same_bar_stop_first_and_target_first_priority():
    signals = _same_bar_exit_signals()

    stop_trades, _ = run_backtest(signals, _settings(same_bar_exit_priority="stop_first"))
    target_trades, _ = run_backtest(signals, _settings(same_bar_exit_priority="target_first"))

    assert stop_trades.iloc[0]["exit_reason"] == "stop_loss"
    assert target_trades.iloc[0]["exit_reason"] == "take_profit"


def test_commission_is_applied_on_entry_and_exit():
    trades, _ = run_backtest(_same_bar_exit_signals(), _settings(commission_rate=0.01))

    trade = trades.iloc[0]
    assert trade["entry_commission"] == 1000
    assert trade["exit_commission"] == 1100
    assert trade["commission"] == 2100


def test_slippage_is_applied_on_entry_and_exit():
    trades, _ = run_backtest(_same_bar_exit_signals(), _settings(slippage=1, tick_size=1))

    trade = trades.iloc[0]
    assert trade["entry_price"] == 101
    assert trade["exit_price"] == 109


def _same_bar_exit_signals():
    index = pd.to_datetime(["2026-01-01", "2026-01-02"])
    return pd.DataFrame(
        {
            "open": [100, 100],
            "high": [101, 115],
            "low": [99, 90],
            "close": [100, 105],
            "atr": [2, 2],
            "longSignal": [True, False],
            "shortSignal": [False, False],
            "longStop": [95, 0],
            "longTarget": [110, 0],
            "shortStop": [0, 0],
            "shortTarget": [0, 0],
        },
        index=index,
    )


def _settings(**overrides):
    settings = {
        "trade_direction": "long",
        "initial_capital": 100_000,
        "commission_rate": 0,
        "slippage": 0,
        "tick_size": 1,
        "order_size_pct": 1,
        "allow_fractional_shares": True,
        "same_bar_exit_priority": "target_first",
    }
    settings.update(overrides)
    return settings
