"""テーマ別の売買代金増加・需給ステータス・寄与銘柄を計算するモジュール（通信なし）。"""
from __future__ import annotations

import math

import pandas as pd


def _clean(val, digits: int = 2) -> float | None:
    """NaN・無限大を None に変換して丸める。"""
    if val is None or pd.isna(val):
        return None
    f = float(val)
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, digits)


def _pct_change(cur: float | None, base: float | None) -> float | None:
    if cur is None or base is None or pd.isna(cur) or pd.isna(base) or base <= 0:
        return None
    return (float(cur) / float(base) - 1.0) * 100.0


def status_label(chg_20d: float | None, stock_ret_1d: float | None) -> dict | None:
    """売買代金変化と株価騰落の向きから需給ラベルを判定する。"""
    if chg_20d is None or stock_ret_1d is None:
        return None
    if chg_20d >= 15.0 and stock_ret_1d > 0:
        return {"code": "buy", "label": "買いが集まる"}
    if chg_20d >= 15.0 and stock_ret_1d < 0:
        return {"code": "sell", "label": "売りが集中"}
    if chg_20d <= -15.0 and stock_ret_1d > 0:
        return {"code": "thin_up", "label": "薄商いの上昇"}
    return None


def _bars_10d(series: pd.Series) -> list[int]:
    """直近10営業日の売買代金を 0〜100 の整数バー配列（長さ10）に変換する。"""
    vals = [0.0 if pd.isna(v) or v < 0 else float(v) for v in series.tail(10)]
    if len(vals) < 10:
        vals = [0.0] * (10 - len(vals)) + vals
    mx = max(vals) if vals else 0.0
    if mx <= 0:
        return [0] * 10
    return [int(round(v / mx * 100)) for v in vals]


def compute_themes(
    closes: pd.DataFrame,
    volumes: pd.DataFrame,
    theme_defs: list[dict],
    currency_unit: str = "jpy",
) -> list[dict]:
    """全テーマの売買代金増減・需給・最大寄与銘柄・順位変動を計算して返す。"""
    if closes is None or volumes is None or closes.empty or volumes.empty:
        return []
    turnover = (closes * volumes).dropna(how="all")
    if len(turnover) < 2:
        return []

    unit_label = "億円" if currency_unit == "jpy" else "億$"
    items: list[dict] = []

    for td in theme_defs:
        members_map: dict[str, str] = {str(k): str(v) for k, v in td.get("members", {}).items()}
        cols = [t for t in members_map if t in turnover.columns and t in closes.columns]
        if not cols:
            continue

        t_sum = turnover[cols].sum(axis=1, min_count=1).dropna()
        if len(t_sum) < 2:
            continue

        cur_val = float(t_sum.iloc[-1])
        prev_val = float(t_sum.iloc[-2])
        avg5_s = t_sum.iloc[-6:-1]
        avg20_s = t_sum.iloc[-21:-1]
        avg5 = float(avg5_s.mean()) if not avg5_s.empty else None
        avg20 = float(avg20_s.mean()) if not avg20_s.empty else None

        chg_1d = _pct_change(cur_val, prev_val)
        chg_5d = _pct_change(cur_val, avg5)
        chg_20d = _pct_change(cur_val, avg20)

        prev_chg_20d = None
        if len(t_sum) >= 3:
            p_avg20_s = t_sum.iloc[-22:-2]
            if not p_avg20_s.empty:
                prev_chg_20d = _pct_change(prev_val, float(p_avg20_s.mean()))

        last_day = t_sum.index[-1]
        prev_day = t_sum.index[-2]
        c_sub = closes.loc[[prev_day, last_day], cols]
        day_rets = c_sub.iloc[-1] / c_sub.iloc[0] - 1.0
        stock_ret_raw = day_rets.mean(skipna=True) * 100.0 if not day_rets.isna().all() else None
        stock_ret_1d = _clean(stock_ret_raw, 2)

        last_tv = turnover.loc[last_day, cols].fillna(0.0)
        top_ticker = str(last_tv.idxmax()) if cur_val > 0 else cols[0]
        top_val = float(last_tv.get(top_ticker, 0.0))
        top_share = _clean(top_val / cur_val * 100.0, 0) if cur_val > 0 else 0.0

        member_rows = []
        for t in cols:
            m_cur = float(last_tv.get(t, 0.0))
            m_series = turnover[t].dropna()
            m_chg20 = None
            if len(m_series) >= 2 and not pd.isna(turnover.loc[last_day, t]):
                m_base = m_series.iloc[-21:-1]
                if not m_base.empty:
                    m_chg20 = _pct_change(float(turnover.loc[last_day, t]), float(m_base.mean()))
            m_ret = day_rets.get(t)
            member_rows.append({
                "ticker": t,
                "name": members_map[t],
                "price_chg_1d": _clean(m_ret * 100.0 if m_ret is not None and not pd.isna(m_ret) else None, 2),
                "turnover_chg_20d": _clean(m_chg20, 1),
                "share_pct": _clean(m_cur / cur_val * 100.0, 0) if cur_val > 0 else 0.0,
                "_sort_tv": m_cur,
            })
        member_rows.sort(key=lambda r: r["_sort_tv"], reverse=True)
        for r in member_rows:
            r.pop("_sort_tv", None)

        chg_20d_clean = _clean(chg_20d, 1)
        items.append({
            "key": str(td["key"]),
            "name": str(td["name"]),
            "category": str(td.get("category", "")),
            "color": str(td.get("color", "#64748b")),
            "member_count": len(cols),
            "amount": _clean(cur_val, 0),
            "amount_display": _clean(cur_val / 1e8, 1),
            "amount_unit": unit_label,
            "chg_1d": _clean(chg_1d, 1),
            "chg_5d": _clean(chg_5d, 1),
            "chg_20d": chg_20d_clean,
            "stock_chg_1d": stock_ret_1d,
            "status": status_label(chg_20d_clean, stock_ret_1d),
            "top_member": {
                "ticker": top_ticker,
                "name": members_map[top_ticker],
                "share_pct": top_share,
            },
            "bars_10d": _bars_10d(t_sum),
            "members": member_rows,
            "_prev_chg_20d": prev_chg_20d,
        })

    if not items:
        return []

    cur_sorted = sorted(
        items, key=lambda x: x["chg_20d"] if x["chg_20d"] is not None else -1e18, reverse=True
    )
    cur_ranks = {x["key"]: idx + 1 for idx, x in enumerate(cur_sorted)}

    prev_valid = [x for x in items if x["_prev_chg_20d"] is not None]
    prev_sorted = sorted(prev_valid, key=lambda x: x["_prev_chg_20d"], reverse=True)
    prev_ranks = {x["key"]: idx + 1 for idx, x in enumerate(prev_sorted)}

    for x in cur_sorted:
        k = x["key"]
        x["rank"] = cur_ranks[k]
        x["rank_delta"] = (prev_ranks[k] - cur_ranks[k]) if k in prev_ranks else 0
        x.pop("_prev_chg_20d", None)

    return cur_sorted
