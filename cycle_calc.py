"""相場サイクルの計算（画面やデータ取得から切り離した、純粋な計算だけ）。

考え方（このアプリ独自の式）:
- 各局面のかご（ETF の集まり）の騰落率の平均から、基準（TOPIX など）の騰落率を引いた
  「基準比」を出す。
- 4つの局面を円の上の4方向に置き、基準比の大きさで引っぱり合った合計の向きを
  「いまの位置」とする。長さは tanh で円の中に収める。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd


@dataclass
class Phase:
    key: str
    name: str
    angle: float
    color: str
    desc: str
    members: dict[str, str]


def load_phases(market_cfg: dict) -> list[Phase]:
    return [Phase(p["key"], p["name"], float(p["angle"]), p["color"], p["desc"],
                  {str(k): str(v) for k, v in p["members"].items()})
            for p in market_cfg["phases"]]


def relative_returns(closes: pd.DataFrame, phases: list[Phase], bench: str,
                     days: int) -> pd.DataFrame:
    """各日について、days 営業日前と比べた「局面のかご − 基準」の騰落率（小数）。"""
    ret = closes / closes.shift(days) - 1.0
    out = {}
    for p in phases:
        cols = [t for t in p.members if t in ret.columns]
        basket = ret[cols].mean(axis=1, skipna=True) if cols else float("nan")
        out[p.key] = basket - ret[bench]
    return pd.DataFrame(out, index=closes.index)


def raw_vector(rel_row: pd.Series, phases: list[Phase]) -> tuple[float, float]:
    """基準比を4方向に足し合わせた生の向き（縮める前）。"""
    x = y = 0.0
    for p in phases:
        v = rel_row.get(p.key)
        if v is None or pd.isna(v):
            continue
        rad = math.radians(p.angle)
        x += float(v) * math.cos(rad)
        y += float(v) * math.sin(rad)
    return x, y


def squash(x: float, y: float, scale: float) -> tuple[float, float]:
    """長さを tanh で 0〜1 に収める（向きはそのまま）。"""
    r = math.hypot(x, y)
    if r == 0 or scale <= 0:
        return 0.0, 0.0
    k = math.tanh(r / scale) / r
    return x * k, y * k


def positions(rel: pd.DataFrame, phases: list[Phase], scale: float) -> pd.DataFrame:
    rows = []
    for idx, row in rel.iterrows():
        if row.isna().all():
            continue
        rx, ry = raw_vector(row, phases)
        x, y = squash(rx, ry, scale)
        rows.append({"time": idx, "x": x, "y": y, "rx": rx, "ry": ry})
    return pd.DataFrame(rows).set_index("time") if rows else pd.DataFrame(
        columns=["x", "y", "rx", "ry"])


def phase_of(x: float, y: float, phases: list[Phase]) -> Phase:
    """位置の向きにいちばん近い局面。"""
    ang = math.degrees(math.atan2(y, x))

    def gap(p: Phase) -> float:
        d = abs(ang - p.angle) % 360
        return min(d, 360 - d)
    return min(phases, key=gap)


def summary_table(closes: pd.DataFrame, today_rel: pd.Series | None,
                  phases: list[Phase], bench: str) -> pd.DataFrame:
    """局面ごとの 今日・1週・1ヶ月 の基準比（%）。"""
    week = relative_returns(closes, phases, bench, 5).iloc[-1]
    month = relative_returns(closes, phases, bench, 20).iloc[-1]
    if today_rel is None:
        today_rel = relative_returns(closes, phases, bench, 1).iloc[-1]
    return pd.DataFrame({
        "今日": [today_rel.get(p.key) * 100 for p in phases],
        "1週": [week.get(p.key) * 100 for p in phases],
        "1ヶ月": [month.get(p.key) * 100 for p in phases],
    }, index=[p.key for p in phases])


def headline(current: Phase, table: pd.DataFrame, phases: list[Phase]) -> str:
    """画面上の説明文を作る。"""
    by_key = {p.key: p for p in phases}
    text = f"いま資金が向かっているのは **{current.name}相場**（{current.desc}）です。"
    wk = table["1週"].dropna()
    if not wk.empty and wk.idxmax() != current.key:
        text += f" 直近1週は **{by_key[wk.idxmax()].name}相場** が最も強く、次の局面へ移りつつあるかもしれません。"
    td = table["今日"].dropna()
    if not td.empty:
        best = by_key[td.idxmax()]
        text += f" 今日いちばん強いのは **{best.name}相場**（{td.max():+.2f}%）。"
    return text


def intraday_relative(daily: pd.DataFrame, intraday: pd.DataFrame,
                      phases: list[Phase], bench: str, days: int) -> pd.DataFrame:
    """今日の途中の値段で、days 営業日前（daily の後ろから days 番目）と比べた基準比。

    daily は昨日までの終値、intraday は今日の5分足の値段（列は銘柄）。
    """
    base = daily.iloc[-days]
    prices = intraday.reindex(columns=daily.columns).ffill()
    prices = prices.fillna(daily.iloc[-1])  # まだ取引のない銘柄は昨日の終値のまま
    ret = prices / base - 1.0
    out = {}
    for p in phases:
        cols = [t for t in p.members if t in ret.columns]
        out[p.key] = ret[cols].mean(axis=1, skipna=True) - ret[bench]
    return pd.DataFrame(out, index=intraday.index)
