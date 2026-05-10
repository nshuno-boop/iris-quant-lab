from __future__ import annotations

from pathlib import Path

import pandas as pd


SUMMARY_COLUMNS = [
    "slope_mode",
    "total_pnl",
    "max_drawdown",
    "total_trades",
    "win_rate",
    "profit_factor",
    "avg_win",
    "avg_loss",
    "avg_win_loss_ratio",
    "expectancy_per_trade",
    "largest_win",
    "largest_loss",
    "average_bars_in_trade",
    "commission_paid",
]


def write_reports(
    rows: list[dict],
    output_dir: str | Path,
    experiment_name: str,
    target_comparison: dict | None = None,
) -> dict[str, Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    summary = pd.DataFrame(rows)
    if not summary.empty:
        summary = summary[SUMMARY_COLUMNS]

    csv_path = output / f"{experiment_name}_summary.csv"
    md_path = output / f"{experiment_name}_summary.md"
    summary.to_csv(csv_path, index=False)
    md_path.write_text(
        build_markdown_summary(summary, experiment_name, target_comparison),
        encoding="utf-8",
    )
    return {"csv": csv_path, "markdown": md_path}


def build_markdown_summary(
    summary: pd.DataFrame,
    experiment_name: str,
    target_comparison: dict | None = None,
) -> str:
    lines = [
        f"# {experiment_name} Backtest Summary",
        "",
        "## Summary",
        "",
    ]
    if summary.empty:
        lines.append("No trades or results were produced.")
    else:
        display = summary.copy()
        for column in [
            "total_pnl",
            "max_drawdown",
            "win_rate",
            "profit_factor",
            "avg_win",
            "avg_loss",
            "avg_win_loss_ratio",
            "expectancy_per_trade",
            "largest_win",
            "largest_loss",
            "average_bars_in_trade",
            "commission_paid",
        ]:
            display[column] = display[column].map(_format_number)
        lines.append(_to_markdown_table(display))

    if target_comparison:
        lines.extend(
            [
                "",
                "## TradingView Reference",
                "",
                "| Metric | TradingView |",
                "|---|---:|",
            ]
        )
        for key, value in target_comparison.items():
            lines.append(f"| {key} | {value} |")

    lines.extend(
        [
            "",
            "## Notes",
            "",
            "- This report is for research automation only. It does not send orders or connect to any broker.",
            "- If results differ from TradingView, compare raw OHLCV rows, adjusted/unadjusted prices, close-fill behavior, same-bar SL/TP priority, commission, and slippage.",
        ]
    )
    return "\n".join(lines) + "\n"


def _format_number(value: object) -> str:
    if pd.isna(value):
        return ""
    if value == float("inf"):
        return "inf"
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return str(value)


def _to_markdown_table(df: pd.DataFrame) -> str:
    headers = [str(column) for column in df.columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(str(row[column]) for column in df.columns) + " |")
    return "\n".join(lines)
