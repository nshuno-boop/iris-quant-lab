from __future__ import annotations

import argparse
import math
import re
from pathlib import Path
from typing import Any

import pandas as pd

from iris_lab.experiment import load_config


COMPARE_FIELDS = [
    "direction",
    "entry_date",
    "exit_date",
    "entry_price",
    "exit_price",
    "quantity",
    "pnl",
    "exit_reason",
]

DEFAULT_COLUMN_CANDIDATES: dict[str, list[str]] = {
    "trade_number": ["trade_number", "trade number", "trade #", "#", "no", "number", "取引番号", "番号"],
    "direction": ["direction", "side", "type", "order type", "売買", "方向", "タイプ"],
    "entry_date": ["entry_date", "entry time", "entry date", "entry_time", "エントリー日時", "エントリー日", "建玉日時"],
    "exit_date": ["exit_date", "exit time", "exit date", "exit_time", "決済日時", "決済日"],
    "entry_price": ["entry_price", "entry price", "entry", "エントリー価格", "建値"],
    "exit_price": ["exit_price", "exit price", "exit", "決済価格"],
    "quantity": ["quantity", "qty", "contracts", "shares", "size", "数量", "株数", "契約"],
    "pnl": ["pnl", "net_pnl", "profit", "profit/loss", "p&l", "損益", "利益"],
    "exit_reason": ["exit_reason", "exit reason", "exit name", "comment", "決済理由", "終了理由"],
}


def run_comparison(config_path: str | Path) -> dict[str, Path]:
    config_path = Path(config_path)
    config = load_config(config_path)
    root = config_path.parent.parent

    comparison = dict(config.get("comparison", {}))
    tradingview_config = dict(config.get("tradingview", {}))
    python_config = dict(config.get("python", {}))
    tolerances = dict(config.get("tolerances", {}))

    name = str(comparison.get("name", "trade_diff"))
    output_dir = _resolve_path(root, comparison.get("output_dir", "reports"))
    output_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = output_dir / f"{name}.md"
    csv_path = output_dir / f"{name}.csv"

    result = compare_trade_files(
        tradingview_path=_resolve_path(root, tradingview_config["trades_path"]),
        python_path=_resolve_path(root, python_config["trades_path"]),
        tradingview_column_map=dict(tradingview_config.get("column_map", {})),
        python_column_map=dict(python_config.get("column_map", {})),
        tolerances=tolerances,
        tradingview_metrics=_load_metrics(root, tradingview_config),
        python_metrics=_load_metrics(root, python_config),
    )

    result["issues"].to_csv(csv_path, index=False)
    markdown_path.write_text(
        build_markdown_report(
            result=result,
            name=name,
            tradingview_path=tradingview_config["trades_path"],
            python_path=python_config["trades_path"],
            tolerances=tolerances,
        ),
        encoding="utf-8",
    )
    return {"csv": csv_path, "markdown": markdown_path}


def compare_trade_files(
    tradingview_path: str | Path,
    python_path: str | Path,
    tradingview_column_map: dict[str, str] | None = None,
    python_column_map: dict[str, str] | None = None,
    tolerances: dict[str, Any] | None = None,
    tradingview_metrics: dict[str, float] | None = None,
    python_metrics: dict[str, float] | None = None,
) -> dict[str, Any]:
    tolerances = tolerances or {}
    tv, tv_warnings = load_trades(tradingview_path, tradingview_column_map or {}, "TradingView")
    py, py_warnings = load_trades(python_path, python_column_map or {}, "Python")
    issues = compare_trades(tv, py, tolerances)

    tv_metrics = _metrics_from_trades(tv)
    py_metrics = _metrics_from_trades(py)
    tv_metrics.update({k: v for k, v in (tradingview_metrics or {}).items() if v is not None})
    py_metrics.update({k: v for k, v in (python_metrics or {}).items() if v is not None})
    summary = compare_summary_metrics(tv_metrics, py_metrics)

    warnings = tv_warnings + py_warnings
    if "max_drawdown" not in tv_metrics or "max_drawdown" not in py_metrics:
        warnings.append(
            "max_drawdown cannot be compared from trades.csv alone. Provide metrics.max_drawdown or summary_path."
        )

    return {
        "tradingview": tv,
        "python": py,
        "issues": issues,
        "summary": summary,
        "warnings": warnings,
    }


def load_trades(
    path: str | Path,
    column_map: dict[str, str],
    source_name: str,
) -> tuple[pd.DataFrame, list[str]]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{source_name} trades CSV not found: {path}")

    raw = pd.read_csv(path, encoding="utf-8-sig")
    warnings: list[str] = []
    normalized = pd.DataFrame(index=raw.index)
    source_columns_by_key = {_normalize_column_name(column): column for column in raw.columns}

    for field in ["trade_number", *COMPARE_FIELDS]:
        source_column = _find_source_column(field, column_map, source_columns_by_key)
        if source_column is None:
            warnings.append(f"{source_name}: column for '{field}' was not found; comparison will skip it.")
            normalized[field] = pd.NA
            continue
        normalized[field] = raw[source_column]

    normalized["row_number"] = range(1, len(normalized) + 1)
    normalized["match_key"] = _build_match_key(normalized, source_name, warnings)
    normalized["direction"] = normalized["direction"].map(_normalize_direction)
    normalized["entry_date"] = normalized["entry_date"].map(_normalize_date)
    normalized["exit_date"] = normalized["exit_date"].map(_normalize_date)
    for field in ["entry_price", "exit_price", "quantity", "pnl"]:
        normalized[field] = normalized[field].map(_parse_number)
    normalized["exit_reason"] = normalized["exit_reason"].map(_normalize_exit_reason)
    return normalized, warnings


def compare_trades(
    tradingview: pd.DataFrame,
    python: pd.DataFrame,
    tolerances: dict[str, Any] | None = None,
) -> pd.DataFrame:
    tolerances = tolerances or {}
    price_tolerance = float(tolerances.get("price_tolerance", 0.0))
    pnl_tolerance = float(tolerances.get("pnl_tolerance", 0.0))
    date_tolerance_days = int(tolerances.get("date_tolerance_days", 0))
    quantity_tolerance = float(tolerances.get("quantity_tolerance", 0.0))

    rows: list[dict[str, Any]] = []
    tv_by_key = _dedupe_by_key(tradingview)
    py_by_key = _dedupe_by_key(python)
    for key in sorted(set(tv_by_key).union(py_by_key), key=_sort_key):
        tv_row = tv_by_key.get(key)
        py_row = py_by_key.get(key)
        if tv_row is None:
            rows.append(_issue("python_only", key, "trade", None, _describe_trade(py_row), None, None))
            continue
        if py_row is None:
            rows.append(_issue("tradingview_only", key, "trade", _describe_trade(tv_row), None, None, None))
            continue

        _compare_text(rows, key, "direction", tv_row, py_row)
        _compare_date(rows, key, "entry_date", tv_row, py_row, date_tolerance_days)
        _compare_date(rows, key, "exit_date", tv_row, py_row, date_tolerance_days)
        _compare_number(rows, key, "entry_price", tv_row, py_row, price_tolerance)
        _compare_number(rows, key, "exit_price", tv_row, py_row, price_tolerance)
        _compare_number(rows, key, "quantity", tv_row, py_row, quantity_tolerance)
        _compare_number(rows, key, "pnl", tv_row, py_row, pnl_tolerance)
        _compare_text(rows, key, "exit_reason", tv_row, py_row)

    return pd.DataFrame(
        rows,
        columns=["issue_type", "trade_key", "field", "tradingview", "python", "diff", "tolerance"],
    )


def compare_summary_metrics(
    tradingview_metrics: dict[str, float],
    python_metrics: dict[str, float],
) -> pd.DataFrame:
    rows = []
    for metric in ["total_pnl", "profit_factor", "max_drawdown", "total_trades"]:
        tv_value = tradingview_metrics.get(metric)
        py_value = python_metrics.get(metric)
        diff = None
        if tv_value is not None and py_value is not None:
            diff = py_value - tv_value
        rows.append(
            {
                "metric": metric,
                "tradingview": tv_value,
                "python": py_value,
                "diff": diff,
            }
        )
    return pd.DataFrame(rows)


def build_markdown_report(
    result: dict[str, Any],
    name: str,
    tradingview_path: str,
    python_path: str,
    tolerances: dict[str, Any],
) -> str:
    issues: pd.DataFrame = result["issues"]
    summary: pd.DataFrame = result["summary"]
    warnings: list[str] = result["warnings"]

    lines = [
        f"# {name}",
        "",
        "## Inputs",
        "",
        f"- TradingView trades: `{tradingview_path}`",
        f"- Python trades: `{python_path}`",
        "",
        "## Tolerances",
        "",
        _dict_table(tolerances or {}),
        "",
        "## Summary Differences",
        "",
        _frame_to_markdown(summary),
        "",
        "## Issue Counts",
        "",
    ]

    if issues.empty:
        lines.extend(["No trade-level differences were found.", ""])
    else:
        counts = issues["issue_type"].value_counts().rename_axis("issue_type").reset_index(name="count")
        lines.extend([_frame_to_markdown(counts), ""])

    if warnings:
        lines.extend(["## Warnings", ""])
        for warning in warnings:
            lines.append(f"- {warning}")
        lines.append("")

    lines.extend(["## Trade-Level Differences", ""])
    if issues.empty:
        lines.append("差分なし。")
    else:
        lines.append(_frame_to_markdown(issues))

    lines.extend(
        [
            "",
            "## How To Read",
            "",
            "- `tradingview_only`: TradingViewにあるがPythonにないトレードです。",
            "- `python_only`: PythonにあるがTradingViewにないトレードです。",
            "- `date_mismatch`: 日付差が `date_tolerance_days` を超えています。",
            "- `numeric_mismatch`: 価格、数量、PnLの差が許容誤差を超えています。",
            "- `text_mismatch`: directionまたはexit_reasonが一致していません。",
            "",
            "## Common Drift Causes",
            "",
            "- 約定価格: 終値約定、指値/逆指値、スリッページ反映順の違い",
            "- 同一バー内SL/TP優先順位: 日足内で両方に到達したときの判定順",
            "- 手数料: 片道/往復、丸め、建玉サイズへの反映差",
            "- スリッページ: tick単位か価格単位か、決済にも適用するか",
            "- 株数丸め: 小数株、整数株、単元株の違い",
            "- 調整後株価: 分割・配当調整の有無",
            "- 指標初期化: EMA/RSI/ATR/ADXのウォームアップ差",
            "- ADX/ATRの平滑化方式: Wilder RMAと単純移動平均などの違い",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare TradingView and Python trade CSV files.")
    parser.add_argument(
        "--config",
        default="configs/compare_7203_trades.yaml",
        help="Path to the comparison YAML config.",
    )
    args = parser.parse_args()
    paths = run_comparison(args.config)
    print("Trade diff reports written:")
    for label, path in paths.items():
        print(f"- {label}: {path}")


def _find_source_column(
    field: str,
    column_map: dict[str, str],
    source_columns_by_key: dict[str, str],
) -> str | None:
    candidates = []
    mapped = column_map.get(field)
    if mapped:
        candidates.append(mapped)
    candidates.extend(DEFAULT_COLUMN_CANDIDATES[field])
    for candidate in candidates:
        found = source_columns_by_key.get(_normalize_column_name(candidate))
        if found is not None:
            return found
    return None


def _build_match_key(df: pd.DataFrame, source_name: str, warnings: list[str]) -> pd.Series:
    trade_number = df["trade_number"].map(_parse_number)
    if trade_number.notna().all():
        return trade_number.map(lambda value: int(value) if float(value).is_integer() else value)
    warnings.append(f"{source_name}: trade_number is incomplete; row order will be used for matching.")
    return df["row_number"]


def _dedupe_by_key(df: pd.DataFrame) -> dict[Any, pd.Series]:
    by_key: dict[Any, pd.Series] = {}
    for _, row in df.iterrows():
        by_key[row["match_key"]] = row
    return by_key


def _compare_text(rows: list[dict[str, Any]], key: Any, field: str, tv_row: pd.Series, py_row: pd.Series) -> None:
    tv_value = tv_row[field]
    py_value = py_row[field]
    if _is_missing(tv_value) or _is_missing(py_value):
        return
    if str(tv_value) != str(py_value):
        rows.append(_issue("text_mismatch", key, field, tv_value, py_value, None, None))


def _compare_date(
    rows: list[dict[str, Any]],
    key: Any,
    field: str,
    tv_row: pd.Series,
    py_row: pd.Series,
    tolerance_days: int,
) -> None:
    tv_value = tv_row[field]
    py_value = py_row[field]
    if pd.isna(tv_value) or pd.isna(py_value):
        return
    diff_days = abs((pd.Timestamp(py_value) - pd.Timestamp(tv_value)).days)
    if diff_days > tolerance_days:
        rows.append(_issue("date_mismatch", key, field, tv_value, py_value, diff_days, tolerance_days))


def _compare_number(
    rows: list[dict[str, Any]],
    key: Any,
    field: str,
    tv_row: pd.Series,
    py_row: pd.Series,
    tolerance: float,
) -> None:
    tv_value = tv_row[field]
    py_value = py_row[field]
    if pd.isna(tv_value) or pd.isna(py_value):
        return
    diff = float(py_value) - float(tv_value)
    if abs(diff) > tolerance:
        rows.append(_issue("numeric_mismatch", key, field, tv_value, py_value, diff, tolerance))


def _issue(
    issue_type: str,
    trade_key: Any,
    field: str,
    tradingview: Any,
    python: Any,
    diff: Any,
    tolerance: Any,
) -> dict[str, Any]:
    return {
        "issue_type": issue_type,
        "trade_key": trade_key,
        "field": field,
        "tradingview": _format_value(tradingview),
        "python": _format_value(python),
        "diff": _format_value(diff),
        "tolerance": _format_value(tolerance),
    }


def _metrics_from_trades(trades: pd.DataFrame) -> dict[str, float]:
    metrics: dict[str, float] = {"total_trades": float(len(trades))}
    if "pnl" not in trades.columns or trades["pnl"].isna().all():
        return metrics
    pnl = trades["pnl"].dropna().astype(float)
    metrics["total_pnl"] = float(pnl.sum())
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    gross_profit = float(wins.sum())
    gross_loss = float(losses.sum())
    if gross_loss == 0:
        metrics["profit_factor"] = math.inf if gross_profit > 0 else 0.0
    else:
        metrics["profit_factor"] = gross_profit / abs(gross_loss)
    return metrics


def _load_metrics(root: Path, source_config: dict[str, Any]) -> dict[str, float]:
    metrics = {
        key: float(value)
        for key, value in dict(source_config.get("metrics", {})).items()
        if value is not None
    }
    summary_path = source_config.get("summary_path")
    if not summary_path:
        return metrics

    path = _resolve_path(root, summary_path)
    if not path.exists():
        return metrics
    summary = pd.read_csv(path, encoding="utf-8-sig")
    filters = dict(source_config.get("summary_filter", {}))
    for key, value in filters.items():
        if key in summary.columns:
            summary = summary[summary[key].astype(str) == str(value)]
    if summary.empty:
        return metrics
    row = summary.iloc[0]
    for key in ["total_pnl", "profit_factor", "max_drawdown", "total_trades"]:
        if key in row and pd.notna(row[key]):
            metrics[key] = float(row[key])
    return metrics


def _normalize_column_name(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower().replace("_", " "))


def _normalize_direction(value: Any) -> str | None:
    if _is_missing(value):
        return None
    text = str(value).strip().lower()
    if any(token in text for token in ["long", "buy", "entry long", "ロング", "買"]):
        return "long"
    if any(token in text for token in ["short", "sell", "entry short", "ショート", "売"]):
        return "short"
    return text


def _normalize_exit_reason(value: Any) -> str | None:
    if _is_missing(value):
        return None
    text = re.sub(r"\s+", " ", str(value).strip().lower())
    if any(token in text for token in ["take", "target", "profit", "tp", "利確"]):
        return "take_profit"
    if any(token in text for token in ["stop", "loss", "sl", "損切"]):
        return "stop_loss"
    if any(token in text for token in ["end_of_data", "end of data", "close", "終了"]):
        return "end_of_data"
    return text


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
    text = str(value).strip()
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    cleaned = text.replace(",", "").replace("−", "-")
    cleaned = re.sub(r"[^0-9.\-]", "", cleaned)
    if cleaned in {"", "-", ".", "-."}:
        return None
    try:
        number = float(cleaned)
    except ValueError:
        return None
    return -abs(number) if negative else number


def _is_missing(value: Any) -> bool:
    return value is None or pd.isna(value)


def _describe_trade(row: pd.Series | None) -> str:
    if row is None:
        return ""
    parts = []
    for field in ["direction", "entry_date", "exit_date", "entry_price", "exit_price", "pnl"]:
        parts.append(f"{field}={_format_value(row.get(field))}")
    return ", ".join(parts)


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
        return f"{value:.6g}"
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
    return _frame_to_markdown(pd.DataFrame([{"key": key, "value": value} for key, value in values.items()]))


def _resolve_path(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _sort_key(value: Any) -> tuple[int, Any]:
    try:
        return 0, float(value)
    except (TypeError, ValueError):
        return 1, str(value)


if __name__ == "__main__":
    main()
