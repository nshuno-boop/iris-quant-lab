from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from iris_lab.backtester import run_backtest
from iris_lab.metrics import calculate_metrics
from iris_lab.report import write_reports
from iris_lab.strategy_trend_pullback import available_slope_modes, generate_signals


def run_experiment(config_path: str | Path) -> dict[str, Path]:
    config_path = Path(config_path)
    config = load_config(config_path)

    root = config_path.parent.parent
    experiment_config = config["experiment"]
    strategy_config = dict(config["strategy"])
    backtest_config = dict(config["backtest"])
    backtest_config["trade_direction"] = strategy_config.get("trade_direction", "both")

    data_path = _resolve_path(root, experiment_config["data_path"])
    ohlcv = load_ohlcv_csv(
        data_path,
        start_date=experiment_config.get("start_date"),
        end_date=experiment_config.get("end_date"),
    )

    output_dir = _resolve_path(root, experiment_config.get("output_dir", "reports"))
    output_dir.mkdir(parents=True, exist_ok=True)
    experiment_name = str(experiment_config.get("name", config_path.stem))
    slope_modes = strategy_config.get("slope_modes") or available_slope_modes()

    rows: list[dict] = []
    for slope_mode in slope_modes:
        signals = generate_signals(ohlcv, strategy_config, slope_mode=slope_mode)
        trades, equity = run_backtest(signals, backtest_config)
        metrics = calculate_metrics(
            trades,
            equity,
            float(backtest_config.get("initial_capital", 1_000_000.0)),
        )
        row = {"slope_mode": slope_mode, **metrics}
        rows.append(row)

        prefix = output_dir / f"{experiment_name}_{slope_mode}"
        signals.to_csv(prefix.with_name(prefix.name + "_signals.csv"))
        trades.to_csv(prefix.with_name(prefix.name + "_trades.csv"), index=False)
        equity.to_csv(prefix.with_name(prefix.name + "_equity.csv"))

    return write_reports(
        rows=rows,
        output_dir=output_dir,
        experiment_name=experiment_name,
        target_comparison=_reference_metrics_for_report(config.get("reference_metrics")),
    )


def load_ohlcv_csv(
    path: str | Path,
    start_date: str | None = None,
    end_date: str | None = None,
) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"OHLCV CSV not found: {path}. Put TSE:7203 daily data there or update the config."
        )
    df = pd.read_csv(path, encoding="utf-8-sig")
    df.columns = [str(column).strip().lower() for column in df.columns]
    date_column = next((column for column in ["date", "datetime", "time"] if column in df.columns), None)
    if date_column is None:
        raise ValueError("CSV must contain a Date/Datetime/Time column.")
    df[date_column] = pd.to_datetime(df[date_column])
    df = df.rename(columns={date_column: "date"}).sort_values("date")
    if start_date:
        df = df[df["date"] >= pd.Timestamp(start_date)]
    if end_date:
        df = df[df["date"] <= pd.Timestamp(end_date)]
    return df


def load_config(config_path: str | Path) -> dict:
    path = Path(config_path)
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        return yaml.safe_load(text)
    except ModuleNotFoundError:
        return _load_simple_yaml(text)


def _load_simple_yaml(text: str) -> dict:
    """Small YAML subset reader for the bundled config when PyYAML is absent."""
    root: dict = {}
    stack: list[tuple[int, dict | list]] = [(-1, root)]
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        raw_line = lines[index]
        line_without_comment = _strip_yaml_comment(raw_line).rstrip()
        if not line_without_comment.strip():
            index += 1
            continue

        indent = len(line_without_comment) - len(line_without_comment.lstrip(" "))
        content = line_without_comment.strip()
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]

        if content.startswith("- "):
            if not isinstance(parent, list):
                raise ValueError("Invalid YAML list placement. Install PyYAML for richer config support.")
            parent.append(_parse_scalar(content[2:].strip()))
            index += 1
            continue

        if ":" not in content:
            raise ValueError("Invalid YAML line. Install PyYAML for richer config support.")
        key, raw_value = content.split(":", 1)
        key = key.strip()
        value = raw_value.strip()
        if not isinstance(parent, dict):
            raise ValueError("Invalid YAML mapping placement. Install PyYAML for richer config support.")

        if value:
            parent[key] = _parse_scalar(value)
            index += 1
            continue

        next_container: dict | list = {}
        lookahead = index + 1
        while lookahead < len(lines):
            next_line = _strip_yaml_comment(lines[lookahead]).rstrip()
            if next_line.strip():
                next_content = next_line.strip()
                next_container = [] if next_content.startswith("- ") else {}
                break
            lookahead += 1
        parent[key] = next_container
        stack.append((indent, next_container))
        index += 1
    return root


def _strip_yaml_comment(line: str) -> str:
    in_single = False
    in_double = False
    for index, char in enumerate(line):
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        elif char == "#" and not in_single and not in_double:
            return line[:index]
    return line


def _parse_scalar(value: str) -> object:
    value = value.strip()
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered in {"null", "none"}:
        return None
    try:
        if any(marker in value for marker in [".", "e", "E"]):
            return float(value)
        return int(value)
    except ValueError:
        return value


def main() -> None:
    parser = argparse.ArgumentParser(description="Run IRIS Quant Lab experiments.")
    parser.add_argument(
        "--config",
        default="configs/trend_pullback_7203_daily.yaml",
        help="Path to the YAML experiment config.",
    )
    args = parser.parse_args()
    paths = run_experiment(args.config)
    print("Reports written:")
    for label, path in paths.items():
        print(f"- {label}: {path}")


def _resolve_path(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _reference_metrics_for_report(reference: dict | None) -> dict | None:
    if not reference:
        return None
    labels = {
        "source": "Source",
        "period": "Period",
        "total_pnl": "Total P&L",
        "max_drawdown": "Max DD",
        "total_trades": "Total trades",
        "win_rate": "Win rate",
        "profit_factor": "Profit factor",
    }
    return {labels.get(key, key): value for key, value in reference.items()}


if __name__ == "__main__":
    main()
