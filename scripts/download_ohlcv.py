from __future__ import annotations

import argparse
from io import StringIO
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pandas as pd


OUTPUT_COLUMNS = ["date", "open", "high", "low", "close", "volume"]


def format_ohlcv(raw: pd.DataFrame) -> pd.DataFrame:
    """Return clean date,open,high,low,close,volume rows for local experiments."""
    if isinstance(raw.columns, pd.MultiIndex):
        raw = raw.copy()
        raw.columns = [str(column[0]).lower() for column in raw.columns]
    else:
        raw = raw.copy()
        raw.columns = [str(column).strip().lower().replace(" ", "_") for column in raw.columns]

    if "date" not in raw.columns:
        index_name = raw.index.name or "date"
        raw = raw.reset_index().rename(columns={index_name: "date"})
        raw.columns = [str(column).strip().lower().replace(" ", "_") for column in raw.columns]

    rename_map = {
        "open": "open",
        "high": "high",
        "low": "low",
        "close": "close",
        "volume": "volume",
        "datetime": "date",
        "time": "date",
    }
    raw = raw.rename(columns={key: rename_map[key] for key in raw.columns if key in rename_map})
    missing = [column for column in OUTPUT_COLUMNS if column not in raw.columns]
    if missing:
        raise ValueError(f"Downloaded data is missing required columns: {missing}")

    out = raw[OUTPUT_COLUMNS].copy()
    out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    for column in ["open", "high", "low", "close", "volume"]:
        out[column] = pd.to_numeric(out[column], errors="coerce")
    out = out.dropna(subset=OUTPUT_COLUMNS)
    out = out.sort_values("date").drop_duplicates(subset=["date"], keep="last")
    out["volume"] = out["volume"].astype("int64")
    return out.reset_index(drop=True)


def download_yfinance(symbol: str, start_date: str, end_date: str) -> tuple[pd.DataFrame, str, str]:
    try:
        import yfinance as yf
    except ModuleNotFoundError as exc:
        raise RuntimeError('yfinance is not installed. Run: python -m pip install -e ".[data]"') from exc

    raw = yf.download(
        symbol,
        start=start_date,
        end=_exclusive_end_date(end_date),
        auto_adjust=False,
        progress=False,
        actions=False,
        threads=False,
    )
    if raw.empty:
        raise RuntimeError(f"yfinance returned no rows for {symbol}")
    return format_ohlcv(raw), "yfinance", "auto_adjust=False; saved OHLC Close, not Adj Close"


def download_stooq(symbol: str, start_date: str, end_date: str) -> tuple[pd.DataFrame, str, str]:
    stooq_symbol = _to_stooq_symbol(symbol)
    url = (
        "https://stooq.com/q/d/l/"
        f"?s={stooq_symbol}&d1={start_date.replace('-', '')}&d2={end_date.replace('-', '')}&i=d"
    )
    try:
        with urlopen(url, timeout=30) as response:
            text = response.read().decode("utf-8-sig")
    except URLError as exc:
        raise RuntimeError(f"Stooq download failed: {exc}") from exc
    if "Date,Open,High,Low,Close,Volume" not in text:
        raise RuntimeError("Stooq did not return a recognized CSV response.")
    return format_ohlcv(pd.read_csv(StringIO(text))), "stooq", "Stooq daily OHLCV public CSV"


def download_ohlcv(
    symbol: str,
    start_date: str,
    end_date: str,
    source: str,
) -> tuple[pd.DataFrame, str, str]:
    if source == "yfinance":
        return download_yfinance(symbol, start_date, end_date)
    if source == "stooq":
        return download_stooq(symbol, start_date, end_date)
    if source != "auto":
        raise ValueError("source must be one of: auto, yfinance, stooq")
    try:
        return download_yfinance(symbol, start_date, end_date)
    except Exception as yfinance_error:
        try:
            return download_stooq(symbol, start_date, end_date)
        except Exception as stooq_error:
            raise RuntimeError(
                f"All download sources failed. yfinance: {yfinance_error}; stooq: {stooq_error}"
            ) from stooq_error


def save_ohlcv(df: pd.DataFrame, output_path: str | Path) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Download daily OHLCV CSV for local backtesting.")
    parser.add_argument("--symbol", default="7203.T")
    parser.add_argument("--start-date", default="1984-01-04")
    parser.add_argument("--end-date", default="2026-05-08")
    parser.add_argument("--output-path", default="data/raw/7203_daily.csv")
    parser.add_argument("--source", choices=["auto", "yfinance", "stooq"], default="auto")
    args = parser.parse_args()

    df, source, adjustment_note = download_ohlcv(args.symbol, args.start_date, args.end_date, args.source)
    if df.empty:
        raise RuntimeError("No rows remained after OHLCV formatting.")
    save_ohlcv(df, args.output_path)

    print(f"source: {source}")
    print(f"symbol: {args.symbol}")
    print(f"adjustment: {adjustment_note}")
    print(f"rows: {len(df)}")
    print(f"first_date: {df['date'].iloc[0]}")
    print(f"last_date: {df['date'].iloc[-1]}")
    print(f"output_path: {args.output_path}")


def _exclusive_end_date(end_date: str) -> str:
    return (pd.Timestamp(end_date) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")


def _to_stooq_symbol(symbol: str) -> str:
    if symbol.endswith(".T"):
        return symbol[:-2] + ".jp"
    return symbol.lower()


if __name__ == "__main__":
    main()
