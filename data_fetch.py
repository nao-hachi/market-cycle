"""Yahoo ファイナンス（yfinance）から値段を取る。約20分遅れ・無料。"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf


def _field_table(df: pd.DataFrame, field: str, tickers: list[str]) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=tickers)
    sub = df[field] if isinstance(df.columns, pd.MultiIndex) else df[[field]]
    if not isinstance(sub, pd.DataFrame):
        sub = sub.to_frame()
    if list(sub.columns) == [field]:
        sub.columns = tickers[:1]
    return sub.reindex(columns=tickers)


def _close_table(df: pd.DataFrame, tickers: list[str]) -> pd.DataFrame:
    return _field_table(df, "Close", tickers)


def fetch_daily(tickers: list[str], period: str = "6mo") -> pd.DataFrame:
    df = yf.download(tickers, period=period, interval="1d", auto_adjust=True,
                     progress=False, threads=True)
    close = _close_table(df, tickers)
    close.index = pd.to_datetime(close.index).tz_localize(None).normalize()
    return close.dropna(how="all")


def fetch_daily_close_volume(
    tickers: list[str], period: str = "3mo"
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """テーマ分析用に日足の終値と出来高をまとめて取得する。"""
    df = yf.download(tickers, period=period, interval="1d", auto_adjust=True,
                     progress=False, threads=True)
    close = _field_table(df, "Close", tickers)
    volume = _field_table(df, "Volume", tickers)
    for tbl in (close, volume):
        if not tbl.empty:
            tbl.index = pd.to_datetime(tbl.index).tz_localize(None).normalize()
    valid_idx = close.dropna(how="all").index
    return close.loc[valid_idx], volume.reindex(valid_idx)


def fetch_intraday_today(tickers: list[str], tz: str) -> pd.DataFrame:
    """今日（その市場の日付）の5分足の終値。取引日でなければ空。"""
    df = yf.download(tickers, period="2d", interval="5m", auto_adjust=True,
                     progress=False, threads=True)
    close = _close_table(df, tickers)
    if close.empty:
        return close
    idx = pd.to_datetime(close.index)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx
    close.index = idx.tz_convert(tz)
    today = datetime.now(ZoneInfo(tz)).date()
    close = close[close.index.date == today].dropna(how="all")
    close.index = close.index.tz_localize(None)
    return close
