from __future__ import annotations

import math

import pandas as pd


def calculate_metrics(
    trades: pd.DataFrame,
    equity_curve: pd.DataFrame,
    initial_capital: float,
) -> dict[str, float | int]:
    if equity_curve.empty:
        final_equity = initial_capital
        max_drawdown = 0.0
    else:
        final_equity = float(equity_curve["equity"].iloc[-1])
        running_peak = equity_curve["equity"].cummax()
        drawdown = equity_curve["equity"] - running_peak
        max_drawdown = abs(float(drawdown.min()))

    if trades.empty:
        return {
            "total_pnl": final_equity - initial_capital,
            "max_drawdown": max_drawdown,
            "total_trades": 0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
            "avg_win_loss_ratio": 0.0,
            "expectancy_per_trade": 0.0,
            "largest_win": 0.0,
            "largest_loss": 0.0,
            "average_bars_in_trade": 0.0,
            "commission_paid": 0.0,
        }

    pnl = trades["net_pnl"].astype(float)
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    total_trades = int(len(trades))
    win_rate = float(len(wins) / total_trades * 100)
    gross_profit = float(wins.sum())
    gross_loss = float(losses.sum())
    profit_factor = math.inf if gross_loss == 0 and gross_profit > 0 else (
        gross_profit / abs(gross_loss) if gross_loss != 0 else 0.0
    )
    avg_win = float(wins.mean()) if not wins.empty else 0.0
    avg_loss = float(losses.mean()) if not losses.empty else 0.0
    avg_win_loss_ratio = avg_win / abs(avg_loss) if avg_loss != 0 else math.inf if avg_win > 0 else 0.0

    return {
        "total_pnl": final_equity - initial_capital,
        "max_drawdown": max_drawdown,
        "total_trades": total_trades,
        "win_rate": win_rate,
        "profit_factor": profit_factor,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "avg_win_loss_ratio": avg_win_loss_ratio,
        "expectancy_per_trade": float(pnl.mean()),
        "largest_win": float(wins.max()) if not wins.empty else 0.0,
        "largest_loss": float(losses.min()) if not losses.empty else 0.0,
        "average_bars_in_trade": float(trades["bars_in_trade"].mean()),
        "commission_paid": float(trades["commission"].sum()),
    }
