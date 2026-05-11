from pathlib import Path

import pandas as pd

from iris_lab.compare_signals import compare_signal_files


def test_identical_signal_files_have_no_differences(tmp_path: Path):
    tv_path = tmp_path / "tv.csv"
    py_path = tmp_path / "py.csv"
    _write_signals(tv_path)
    _write_signals(py_path)

    result = compare_signal_files(tv_path, py_path, columns=_columns())

    assert result["issues"].empty


def test_numeric_difference_inside_tolerance_is_ok(tmp_path: Path):
    tv_path = tmp_path / "tv.csv"
    py_path = tmp_path / "py.csv"
    _write_signals(tv_path, ema20_values=[100.0, 101.0, 102.0])
    _write_signals(py_path, ema20_values=[100.0, 101.0001, 102.0])

    result = compare_signal_files(
        tv_path,
        py_path,
        columns=_columns(),
        tolerances={"numeric_tolerance": 0.001},
    )

    assert result["issues"].empty


def test_bool_normalization_treats_true_variants_as_equal(tmp_path: Path):
    tv_path = tmp_path / "tv.csv"
    py_path = tmp_path / "py.csv"
    _write_signals(tv_path, long_signal_values=["TRUE", "1", "true"])
    _write_signals(py_path, long_signal_values=[True, True, True])

    result = compare_signal_files(tv_path, py_path, columns=_columns())

    assert result["issues"].empty


def test_first_mismatch_detects_date_and_column(tmp_path: Path):
    tv_path = tmp_path / "tv.csv"
    py_path = tmp_path / "py.csv"
    _write_signals(tv_path, rsi_bounce_values=[False, False, True])
    _write_signals(py_path, rsi_bounce_values=[False, False, False])

    result = compare_signal_files(tv_path, py_path, columns=_columns())

    first = result["issues"].iloc[0]
    assert first["date"] == "2026-01-03"
    assert first["column"] == "rsiBounceLong"


def test_missing_column_is_warning_not_error(tmp_path: Path):
    tv_path = tmp_path / "tv.csv"
    py_path = tmp_path / "py.csv"
    _write_signals(tv_path, include_ema20=False)
    _write_signals(py_path)

    result = compare_signal_files(tv_path, py_path, columns=_columns())

    assert result["issues"].empty
    assert any("ema20" in warning for warning in result["warnings"])


def _write_signals(
    path: Path,
    ema20_values: list[float] | None = None,
    long_signal_values: list[object] | None = None,
    rsi_bounce_values: list[bool] | None = None,
    include_ema20: bool = True,
) -> None:
    ema20_values = ema20_values or [100.0, 101.0, 102.0]
    long_signal_values = long_signal_values or [False, False, True]
    rsi_bounce_values = rsi_bounce_values or [False, False, True]
    rows = []
    for index, date in enumerate(pd.date_range("2026-01-01", periods=3)):
        row = {
            "date": date.date().isoformat(),
            "close": 100.0 + index,
            "rsiBounceLong": rsi_bounce_values[index],
            "longSignal": long_signal_values[index],
        }
        if include_ema20:
            row["ema20"] = ema20_values[index]
        rows.append(row)
    pd.DataFrame(rows).to_csv(path, index=False)


def _columns() -> list[str]:
    return ["close", "ema20", "rsiBounceLong", "longSignal"]
