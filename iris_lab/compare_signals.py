from __future__ import annotations

import argparse
import math
import re
from pathlib import Path
from typing import Any

import pandas as pd

from iris_lab.experiment import load_config


DEFAULT_COMPARE_COLUMNS = [
    "close",
    "ema20",
    "ema50",
    "ema200",
    "rsi",
    "atr",
    "atr_ma",
    "adx",
    "plus_di",
    "minus_di",
    "majorTrendLong",
    "majorTrendShort",
    "emaStackLong",
    "emaStackShort",
    "adxOk",
    "rsiPulledBackLong",
    "rsiPulledBackShort",
    "rsiBounceLong",
    "rsiBounceShort",
    "nearFast",
    "nearMid",
    "pullbackLong",
    "pullbackShort",
    "volumeOk",
    "atrOk",
    "rrOkLong",
    "rrOkShort",
    "ema200SlopeRaw",
    "ema200SlopePct",
    "ema200SlopeAtr",
    "ema200SlopeLongOk",
    "ema200SlopeShortOk",
    "trendScoreLong",
    "trendScoreShort",
    "momentumScoreLong",
    "momentumScoreShort",
    "volumeScore",
    "volatilityScore",
    "riskRewardScoreLong",
    "riskRewardScoreShort",
    "totalScoreLong",
    "totalScoreShort",
    "longSignal",
    "shortSignal",
]

NUMERIC_COLUMNS = {
    "close",
    "ema20",
    "ema50",
    "ema200",
    "rsi",
    "atr",
    "atr_ma",
    "adx",
    "plus_di",
    "minus_di",
    "ema200SlopeRaw",
    "ema200SlopePct",
    "ema200SlopeAtr",
    "trendScoreLong",
    "trendScoreShort",
    "momentumScoreLong",
    "momentumScoreShort",
    "volumeScore",
    "volatilityScore",
    "riskRewardScoreLong",
    "riskRewardScoreShort",
    "totalScoreLong",
    "totalScoreShort",
}

BOOL_COLUMNS = set(DEFAULT_COMPARE_COLUMNS).difference(NUMERIC_COLUMNS).difference({"close"})


def run_comparison(config_path: str | Path) -> dict[str, Path]:
    config_path = Path(config_path)
    config = load_config(config_path)
    root = config_path.parent.parent

    comparison = dict(config.get("comparison", {}))
    tradingview_config = dict(config.get("tradingview", {}))
    python_config = dict(config.get("python", {}))
    tolerances = dict(config.get("tolerances", {}))
    columns = list(config.get("columns") or DEFAULT_COMPARE_COLUMNS)

    name = str(comparison.get("name", "signal_diff"))
    output_dir = _resolve_path(root, comparison.get("output_dir", "reports"))
    output_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = output_dir / f"{name}.md"
    csv_path = output_dir / f"{name}.csv"

    result = compare_signal_files(
        tradingview_path=_resolve_path(root, tradingview_config["signals_path"]),
        python_path=_resolve_path(root, python_config["signals_path"]),
        columns=columns,
        tradingview_column_map=dict(tradingview_config.get("column_map", {})),
        python_column_map=dict(python_config.get("column_map", {})),
        tolerances=tolerances,
    )

    result["issues"].to_csv(csv_path, index=False)
    markdown_path.write_text(
        build_markdown_report(
            result=result,
            name=name,
            tradingview_path=tradingview_config["signals_path"],
            python_path=python_config["signals_path"],
            columns=columns,
            tolerances=tolerances,
            max_rows=int(comparison.get("max_markdown_rows", 50)),
        ),
        encoding="utf-8",
    )
    return {"csv": csv_path, "markdown": markdown_path}


def compare_signal_files(
    tradingview_path: str | Path,
    python_path: str | Path,
    columns: list[str] | None = None,
    tradingview_column_map: dict[str, str] | None = None,
    python_column_map: dict[str, str] | None = None,
    tolerances: dict[str, Any] | None = None,
) -> dict[str, Any]:
    columns = columns or DEFAULT_COMPARE_COLUMNS
    tolerances = tolerances or {}
    tv, tv_warnings = load_signal_csv(
        tradingview_path,
        columns,
        tradingview_column_map or {},
        "TradingView",
    )
    py, py_warnings = load_signal_csv(
        python_path,
        columns,
        python_column_map or {},
        "Python",
    )
    issues = compare_signals(tv, py, columns, tolerances)
    return {
        "tradingview": tv,
        "python": py,
        "issues": issues,
        "warnings": tv_warnings + py_warnings,
    }


def load_signal_csv(
    path: str | Path,
    columns: list[str],
    column_map: dict[str, str],
    source_name: str,
) -> tuple[pd.DataFrame, list[str]]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{source_name} signals CSV not found: {path}")

    raw = pd.read_csv(path, encoding="utf-8-sig")
    source_columns_by_key = {_normalize_column_name(column): column for column in raw.columns}
    warnings: list[str] = []
    normalized = pd.DataFrame()

    date_source = _find_source_column("date", column_map, source_columns_by_key, ["date", "time", "datetime"])
    if date_source is None:
        raise ValueError(f"{source_name}: date/time column was not found.")
    normalized["date"] = raw[date_source].map(_normalize_date)

    for column in columns:
        source = _find_source_column(column, column_map, source_columns_by_key, [column])
        if source is None:
            warnings.append(f"{source_name}: column '{column}' was not found; comparison will skip it.")
            continue
        if column in NUMERIC_COLUMNS:
            normalized[column] = raw[source].map(_parse_number)
        elif column in BOOL_COLUMNS:
            normalized[column] = raw[source].map(_parse_bool)
        else:
            normalized[column] = raw[source]

    normalized = normalized.dropna(subset=["date"]).sort_values("date")
    return normalized.set_index("date"), warnings


def compare_signals(
    tradingview: pd.DataFrame,
    python: pd.DataFrame,
    columns: list[str],
    tolerances: dict[str, Any] | None = None,
) -> pd.DataFrame:
    tolerances = tolerances or {}
    rows: list[dict[str, Any]] = []
    tv_dates = set(tradingview.index)
    py_dates = set(python.index)

    for date in sorted(tv_dates - py_dates):
        rows.append(_issue("tradingview_only_date", date, "date", "present", "", None, None))
    for date in sorted(py_dates - tv_dates):
        rows.append(_issue("python_only_date", date, "date", "", "present", None, None))

    for date in sorted(tv_dates & py_dates):
        tv_row = tradingview.loc[date]
        py_row = python.loc[date]
        if isinstance(tv_row, pd.DataFrame):
            tv_row = tv_row.iloc[-1]
        if isinstance(py_row, pd.DataFrame):
            py_row = py_row.iloc[-1]
        for column in columns:
            if column not in tradingview.columns or column not in python.columns:
                continue
            if column in NUMERIC_COLUMNS:
                _compare_numeric(rows, date, column, tv_row[column], py_row[column], _tolerance(column, tolerances))
            elif column in BOOL_COLUMNS:
                _compare_bool(rows, date, column, tv_row[column], py_row[column])
            else:
                _compare_text(rows, date, column, tv_row[column], py_row[column])

    return pd.DataFrame(
        rows,
        columns=["issue_type", "date", "column", "tradingview", "python", "diff", "tolerance"],
    )


def build_markdown_report(
    result: dict[str, Any],
    name: str,
    tradingview_path: str,
    python_path: str,
    columns: list[str],
    tolerances: dict[str, Any],
    max_rows: int = 50,
) -> str:
    issues: pd.DataFrame = result["issues"]
    warnings: list[str] = result["warnings"]
    first = issues.iloc[0] if not issues.empty else None
    counts = (
        issues.groupby("column").size().rename("diff_count").reset_index()
        if not issues.empty
        else pd.DataFrame(columns=["column", "diff_count"])
    )

    lines = [
        f"# {name}",
        "",
        "## Inputs",
        "",
        f"- TradingView signals: `{tradingview_path}`",
        f"- Python signals: `{python_path}`",
        "",
        "## Compared Columns",
        "",
        ", ".join(f"`{column}`" for column in columns),
        "",
        "## Tolerances",
        "",
        _dict_table(tolerances),
        "",
        "## Difference Counts By Column",
        "",
        _frame_to_markdown(counts),
        "",
        "## First Mismatch",
        "",
    ]
    if first is None:
        lines.append("No mismatches were found.")
    else:
        lines.extend(
            [
                f"- Date: `{first['date']}`",
                f"- Column: `{first['column']}`",
                f"- Issue: `{first['issue_type']}`",
                f"- Next candidate: {_next_candidate(str(first['column']))}",
            ]
        )

    if warnings:
        lines.extend(["", "## Warnings", ""])
        for warning in warnings:
            lines.append(f"- {warning}")

    lines.extend(["", "## Difference Samples", ""])
    lines.append(_frame_to_markdown(issues.head(max_rows)))
    if len(issues) > max_rows:
        lines.append(f"\nShowing first {max_rows} of {len(issues)} mismatches.")

    lines.extend(
        [
            "",
            "## Suggested Review Order",
            "",
            "1. close / OHLCV",
            "2. ema20 / ema50 / ema200",
            "3. rsi / atr / adx",
            "4. majorTrendLong / emaStackLong / adxOk",
            "5. rsiPulledBackLong / rsiBounceLong",
            "6. nearFast / nearMid / pullbackLong",
            "7. volumeOk / atrOk / rrOkLong",
            "8. totalScoreLong",
            "9. longSignal",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare TradingView debug signals and Python signals CSV files.")
    parser.add_argument(
        "--config",
        default="configs/compare_7203_signals.yaml",
        help="Path to the signal comparison YAML config.",
    )
    args = parser.parse_args()
    paths = run_comparison(args.config)
    print("Signal diff reports written:")
    for label, path in paths.items():
        print(f"- {label}: {path}")


def _find_source_column(
    field: str,
    column_map: dict[str, str],
    source_columns_by_key: dict[str, str],
    fallback_candidates: list[str],
) -> str | None:
    candidates = []
    mapped = column_map.get(field)
    if mapped:
        candidates.append(mapped)
    candidates.extend(fallback_candidates)
    for candidate in candidates:
        found = source_columns_by_key.get(_normalize_column_name(candidate))
        if found is not None:
            return found
    return None


def _compare_numeric(
    rows: list[dict[str, Any]],
    date: pd.Timestamp,
    column: str,
    tv_value: Any,
    py_value: Any,
    tolerance: float,
) -> None:
    if _is_missing(tv_value) or _is_missing(py_value):
        return
    diff = float(py_value) - float(tv_value)
    if abs(diff) > tolerance:
        rows.append(_issue("numeric_mismatch", date, column, tv_value, py_value, diff, tolerance))


def _compare_bool(rows: list[dict[str, Any]], date: pd.Timestamp, column: str, tv_value: Any, py_value: Any) -> None:
    if _is_missing(tv_value) or _is_missing(py_value):
        return
    if bool(tv_value) != bool(py_value):
        rows.append(_issue("bool_mismatch", date, column, tv_value, py_value, None, None))


def _compare_text(rows: list[dict[str, Any]], date: pd.Timestamp, column: str, tv_value: Any, py_value: Any) -> None:
    if _is_missing(tv_value) or _is_missing(py_value):
        return
    if str(tv_value) != str(py_value):
        rows.append(_issue("text_mismatch", date, column, tv_value, py_value, None, None))


def _issue(
    issue_type: str,
    date: Any,
    column: str,
    tradingview: Any,
    python: Any,
    diff: Any,
    tolerance: Any,
) -> dict[str, Any]:
    return {
        "issue_type": issue_type,
        "date": _format_value(date),
        "column": column,
        "tradingview": _format_value(tradingview),
        "python": _format_value(python),
        "diff": _format_value(diff),
        "tolerance": _format_value(tolerance),
    }


def _tolerance(column: str, tolerances: dict[str, Any]) -> float:
    per_column = dict(tolerances.get("per_column", {}))
    if column in per_column:
        return float(per_column[column])
    return float(tolerances.get("numeric_tolerance", 1e-6))


def _normalize_date(value: Any) -> pd.Timestamp | pd.NaT:
    if _is_missing(value):
        return pd.NaT
    try:
        timestamp = pd.Timestamp(value)
        return pd.Timestamp(timestamp.date())
    except (TypeError, ValueError):
        return pd.NaT


def _parse_number(value: Any) -> float | None:
    if _is_missing(value):
        return None
    if isinstance(value, (int, float)) and not pd.isna(value):
        return float(value)
    cleaned = str(value).strip().replace(",", "").replace("−", "-")
    negative = cleaned.startswith("(") and cleaned.endswith(")")
    cleaned = re.sub(r"[^0-9.\-]", "", cleaned)
    if cleaned in {"", "-", ".", "-."}:
        return None
    try:
        parsed = float(cleaned)
    except ValueError:
        return None
    return -abs(parsed) if negative else parsed


def _parse_bool(value: Any) -> bool | None:
    if _is_missing(value):
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not pd.isna(value):
        return bool(int(value))
    text = str(value).strip().lower()
    if text in {"true", "t", "1", "yes", "y", "真", "はい", "買", "売"}:
        return True
    if text in {"false", "f", "0", "no", "n", "偽", "いいえ", ""}:
        return False
    return None


def _normalize_column_name(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower().replace("_", " "))


def _is_missing(value: Any) -> bool:
    return value is None or pd.isna(value)


def _format_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, pd.Timestamp):
        if pd.isna(value):
            return ""
        return value.date().isoformat()
    try:
        if pd.isna(value):
            return ""
    except TypeError:
        pass
    if isinstance(value, float):
        if math.isinf(value):
            return "inf"
        return f"{value:.10g}"
    return str(value)


def _frame_to_markdown(df: pd.DataFrame) -> str:
    if df.empty:
        return "No rows."
    headers = [str(column) for column in df.columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(_format_value(row[column]) for column in df.columns) + " |")
    return "\n".join(lines)


def _dict_table(values: dict[str, Any]) -> str:
    if not values:
        return "No tolerances configured."
    rows = []
    for key, value in values.items():
        if isinstance(value, dict):
            for nested_key, nested_value in value.items():
                rows.append({"key": f"{key}.{nested_key}", "value": nested_value})
        else:
            rows.append({"key": key, "value": value})
    return _frame_to_markdown(pd.DataFrame(rows))


def _next_candidate(column: str) -> str:
    if column in {"close", "open", "high", "low", "volume"}:
        return "Check TradingView data versus local OHLCV CSV first."
    if column.startswith("ema") or column in {"rsi", "atr", "atr_ma", "adx", "plus_di", "minus_di"}:
        return "Check indicator initialization and smoothing parity."
    if column.startswith("rsiPulled") or column.startswith("rsiBounce"):
        return "Check RSI state transition timing."
    if column in {"nearFast", "nearMid", "pullbackLong", "pullbackShort"}:
        return "Check EMA proximity and candle direction conditions."
    if "Score" in column:
        return "Check the component columns feeding the weighted score."
    if column in {"longSignal", "shortSignal"}:
        return "Walk backward through setup, trend, score, and risk/reward columns."
    return "Inspect upstream columns on the same and previous bars."


def _resolve_path(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


if __name__ == "__main__":
    main()
