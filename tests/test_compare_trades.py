from pathlib import Path

import pandas as pd

from iris_lab.compare_trades import compare_trade_files


def test_identical_trade_files_have_no_differences(tmp_path: Path):
    tv_path = tmp_path / "tv.csv"
    py_path = tmp_path / "py.csv"
    _write_trades(tv_path)
    _write_trades(py_path)

    result = compare_trade_files(tv_path, py_path, tolerances=_tolerances())

    assert result["issues"].empty


def test_entry_date_one_day_difference_is_detected(tmp_path: Path):
    tv_path = tmp_path / "tv.csv"
    py_path = tmp_path / "py.csv"
    _write_trades(tv_path)
    _write_trades(py_path, entry_date="2026-01-02")

    result = compare_trade_files(tv_path, py_path, tolerances=_tolerances())

    assert _has_issue(result["issues"], "date_mismatch", "entry_date")


def test_pnl_difference_within_tolerance_is_ok(tmp_path: Path):
    tv_path = tmp_path / "tv.csv"
    py_path = tmp_path / "py.csv"
    _write_trades(tv_path, pnl=1000.00)
    _write_trades(py_path, pnl=1000.49)

    result = compare_trade_files(tv_path, py_path, tolerances={**_tolerances(), "pnl_tolerance": 0.5})

    assert not _has_issue(result["issues"], "numeric_mismatch", "pnl")


def test_tradingview_only_trade_is_detected(tmp_path: Path):
    tv_path = tmp_path / "tv.csv"
    py_path = tmp_path / "py.csv"
    _write_trades(tv_path, trade_numbers=[1, 2])
    _write_trades(py_path, trade_numbers=[1])

    result = compare_trade_files(tv_path, py_path, tolerances=_tolerances())

    assert _has_issue(result["issues"], "tradingview_only", "trade")


def test_python_only_trade_is_detected(tmp_path: Path):
    tv_path = tmp_path / "tv.csv"
    py_path = tmp_path / "py.csv"
    _write_trades(tv_path, trade_numbers=[1])
    _write_trades(py_path, trade_numbers=[1, 2])

    result = compare_trade_files(tv_path, py_path, tolerances=_tolerances())

    assert _has_issue(result["issues"], "python_only", "trade")


def _write_trades(
    path: Path,
    trade_numbers: list[int] | None = None,
    entry_date: str = "2026-01-01",
    pnl: float = 1000.0,
) -> None:
    trade_numbers = trade_numbers or [1]
    rows = []
    for trade_number in trade_numbers:
        rows.append(
            {
                "trade_number": trade_number,
                "direction": "long",
                "entry_date": entry_date,
                "exit_date": "2026-01-05",
                "entry_price": 1000.0,
                "exit_price": 1100.0,
                "quantity": 10.0,
                "pnl": pnl,
                "exit_reason": "take_profit",
            }
        )
    pd.DataFrame(rows).to_csv(path, index=False)


def _tolerances() -> dict:
    return {
        "price_tolerance": 0.0,
        "pnl_tolerance": 0.0,
        "date_tolerance_days": 0,
        "quantity_tolerance": 0.0,
    }


def _has_issue(issues: pd.DataFrame, issue_type: str, field: str) -> bool:
    if issues.empty:
        return False
    return bool(((issues["issue_type"] == issue_type) & (issues["field"] == field)).any())
