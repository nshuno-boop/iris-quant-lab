from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd


Direction = Literal["long", "short"]


@dataclass
class Position:
    direction: Direction
    entry_date: pd.Timestamp
    entry_price: float
    quantity: float
    stop: float
    target: float
    entry_commission: float
    entry_index: int


def run_backtest(signals: pd.DataFrame, settings: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run a single-symbol daily backtest with one position and no pyramiding."""
    if int(settings.get("pyramiding", 0)) != 0:
        raise ValueError("This research backtester supports pyramiding=0 only.")

    trade_direction = str(settings.get("trade_direction", settings.get("direction", "both"))).lower()
    if trade_direction not in {"long", "short", "both"}:
        raise ValueError("trade_direction must be one of: long, short, both")

    initial_capital = float(settings.get("initial_capital", 1_000_000.0))
    equity = initial_capital
    commission_rate = float(settings.get("commission_rate", 0.001))
    slippage = float(settings.get("slippage", 1.0)) * float(settings.get("tick_size", 1.0))
    order_size_pct = float(settings.get("order_size_pct", 1.0))
    allow_fractional = bool(settings.get("allow_fractional_shares", True))
    lot_size = int(settings.get("lot_size", 1))
    trailing_enabled = bool(settings.get("trailing_stop", False))
    trailing_atr_mult = float(settings.get("trailing_atr_mult", 2.0))
    same_bar_priority = str(settings.get("same_bar_exit_priority", "stop_first")).lower()
    if same_bar_priority not in {"stop_first", "target_first"}:
        raise ValueError("same_bar_exit_priority must be stop_first or target_first")

    position: Position | None = None
    trades: list[dict] = []
    equity_rows: list[dict] = []

    for bar_index, (date, row) in enumerate(signals.iterrows()):
        date = pd.Timestamp(date)
        close = float(row["close"])
        high = float(row["high"])
        low = float(row["low"])

        if position is not None and bar_index > position.entry_index:
            exit_reason, exit_price = _resolve_exit(position, high, low, slippage, same_bar_priority)
            if exit_reason is not None and exit_price is not None:
                equity, trade = _close_position(
                    position=position,
                    exit_date=date,
                    exit_index=bar_index,
                    exit_price=exit_price,
                    exit_reason=exit_reason,
                    equity=equity,
                    commission_rate=commission_rate,
                )
                trades.append(trade)
                position = None

        if position is not None and trailing_enabled:
            atr_value = float(row.get("atr", 0.0))
            if pd.notna(atr_value) and atr_value > 0:
                if position.direction == "long":
                    position.stop = max(position.stop, close - atr_value * trailing_atr_mult)
                else:
                    position.stop = min(position.stop, close + atr_value * trailing_atr_mult)

        if position is None:
            if trade_direction in {"long", "both"} and bool(row.get("longSignal", False)):
                entry_price = close + slippage
                position = _open_position(
                    direction="long",
                    row=row,
                    date=date,
                    bar_index=bar_index,
                    entry_price=entry_price,
                    stop=float(row["longStop"]),
                    target=float(row["longTarget"]),
                    equity=equity,
                    order_size_pct=order_size_pct,
                    commission_rate=commission_rate,
                    allow_fractional=allow_fractional,
                    lot_size=lot_size,
                )
                if position is not None:
                    equity -= position.entry_commission
            elif trade_direction in {"short", "both"} and bool(row.get("shortSignal", False)):
                entry_price = close - slippage
                position = _open_position(
                    direction="short",
                    row=row,
                    date=date,
                    bar_index=bar_index,
                    entry_price=entry_price,
                    stop=float(row["shortStop"]),
                    target=float(row["shortTarget"]),
                    equity=equity,
                    order_size_pct=order_size_pct,
                    commission_rate=commission_rate,
                    allow_fractional=allow_fractional,
                    lot_size=lot_size,
                )
                if position is not None:
                    equity -= position.entry_commission

        mark_to_market = equity
        if position is not None:
            mark_to_market += _gross_pnl(position, close)
        equity_rows.append(
            {
                "date": date,
                "equity": mark_to_market,
                "cash_equity": equity,
                "position": position.direction if position else "flat",
                "close": close,
            }
        )

    if position is not None:
        last_date = pd.Timestamp(signals.index[-1])
        last_close = float(signals.iloc[-1]["close"])
        exit_price = last_close - slippage if position.direction == "long" else last_close + slippage
        equity, trade = _close_position(
            position=position,
            exit_date=last_date,
            exit_index=len(signals) - 1,
            exit_price=exit_price,
            exit_reason="end_of_data",
            equity=equity,
            commission_rate=commission_rate,
        )
        trades.append(trade)
        if equity_rows:
            equity_rows[-1]["equity"] = equity
            equity_rows[-1]["cash_equity"] = equity
            equity_rows[-1]["position"] = "flat"

    return pd.DataFrame(trades), pd.DataFrame(equity_rows).set_index("date")


def _open_position(
    direction: Direction,
    row: pd.Series,
    date: pd.Timestamp,
    bar_index: int,
    entry_price: float,
    stop: float,
    target: float,
    equity: float,
    order_size_pct: float,
    commission_rate: float,
    allow_fractional: bool,
    lot_size: int,
) -> Position | None:
    if not all(pd.notna(value) for value in [entry_price, stop, target]) or entry_price <= 0:
        return None
    if direction == "long" and not (stop < entry_price < target):
        return None
    if direction == "short" and not (target < entry_price < stop):
        return None

    notional = equity * order_size_pct
    quantity = notional / entry_price
    if not allow_fractional:
        quantity = (quantity // lot_size) * lot_size
    if quantity <= 0:
        return None

    entry_commission = abs(entry_price * quantity) * commission_rate
    return Position(
        direction=direction,
        entry_date=date,
        entry_price=entry_price,
        quantity=quantity,
        stop=stop,
        target=target,
        entry_commission=entry_commission,
        entry_index=bar_index,
    )


def _resolve_exit(
    position: Position,
    high: float,
    low: float,
    slippage: float,
    same_bar_priority: str,
) -> tuple[str | None, float | None]:
    if position.direction == "long":
        stop_hit = low <= position.stop
        target_hit = high >= position.target
        if stop_hit and target_hit:
            reason = "stop_loss" if same_bar_priority == "stop_first" else "take_profit"
        elif stop_hit:
            reason = "stop_loss"
        elif target_hit:
            reason = "take_profit"
        else:
            return None, None
        raw_price = position.stop if reason == "stop_loss" else position.target
        return reason, raw_price - slippage

    stop_hit = high >= position.stop
    target_hit = low <= position.target
    if stop_hit and target_hit:
        reason = "stop_loss" if same_bar_priority == "stop_first" else "take_profit"
    elif stop_hit:
        reason = "stop_loss"
    elif target_hit:
        reason = "take_profit"
    else:
        return None, None
    raw_price = position.stop if reason == "stop_loss" else position.target
    return reason, raw_price + slippage


def _close_position(
    position: Position,
    exit_date: pd.Timestamp,
    exit_index: int,
    exit_price: float,
    exit_reason: str,
    equity: float,
    commission_rate: float,
) -> tuple[float, dict]:
    gross_pnl = _gross_pnl(position, exit_price)
    exit_commission = abs(exit_price * position.quantity) * commission_rate
    net_pnl = gross_pnl - exit_commission
    final_equity = equity + net_pnl
    total_commission = position.entry_commission + exit_commission
    return final_equity, {
        "direction": position.direction,
        "entry_date": position.entry_date,
        "exit_date": exit_date,
        "entry_price": position.entry_price,
        "exit_price": exit_price,
        "quantity": position.quantity,
        "stop": position.stop,
        "target": position.target,
        "gross_pnl": gross_pnl,
        "net_pnl": gross_pnl - total_commission,
        "entry_commission": position.entry_commission,
        "exit_commission": exit_commission,
        "commission": total_commission,
        "exit_reason": exit_reason,
        "bars_in_trade": exit_index - position.entry_index,
    }


def _gross_pnl(position: Position, price: float) -> float:
    if position.direction == "long":
        return (price - position.entry_price) * position.quantity
    return (position.entry_price - price) * position.quantity
