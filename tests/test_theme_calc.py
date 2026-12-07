import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theme_calc as tc  # noqa: E402


def _make_theme_frames(days: int = 25):
    idx = pd.bdate_range("2026-10-01", periods=days)
    # ベースは全銘柄 1000円 x 1000株 = 100万円/日
    closes = pd.DataFrame(
        {
            "A1": np.full(days, 1000.0),
            "A2": np.full(days, 1000.0),
            "B1": np.full(days, 1000.0),
            "C1": np.full(days, 1000.0),
        },
        index=idx,
    )
    vols = pd.DataFrame(
        {
            "A1": np.full(days, 1000.0),
            "A2": np.full(days, 1000.0),
            "B1": np.full(days, 1000.0),
            "C1": np.full(days, 1000.0),
        },
        index=idx,
    )
    return closes, vols


def test_theme_turnover_rates_top_member_and_status():
    closes, vols = _make_theme_frames(days=25)
    # テーマA: 前日まで200万/日。当日 A1 株価+10% 出来高4倍(440万), A2 株価+0% 出来高1倍(100万) → 計540万
    closes.iloc[-1, closes.columns.get_loc("A1")] = 1100.0
    vols.iloc[-1, vols.columns.get_loc("A1")] = 4000.0

    # テーマB: 前日まで 2倍の商いを続けていたが、今日はさらに増加しつつ株価は下落 (-5%, 出来高3倍 → 285万)
    closes.iloc[-2, closes.columns.get_loc("B1")] = 1000.0
    vols.iloc[-2, vols.columns.get_loc("B1")] = 2000.0
    closes.iloc[-1, closes.columns.get_loc("B1")] = 950.0
    vols.iloc[-1, vols.columns.get_loc("B1")] = 3000.0

    # テーマC: 薄商いの上昇 (株価+4%, 出来高0.5倍 → 52万)
    closes.iloc[-1, closes.columns.get_loc("C1")] = 1040.0
    vols.iloc[-1, vols.columns.get_loc("C1")] = 500.0

    defs = [
        {"key": "ta", "name": "テーマA", "category": "半導体", "color": "#3b82f6", "members": {"A1": "銘柄A1", "A2": "銘柄A2"}},
        {"key": "tb", "name": "テーマB", "category": "防衛", "color": "#f97316", "members": {"B1": "銘柄B1"}},
        {"key": "tc", "name": "テーマC", "category": "電力", "color": "#eab308", "members": {"C1": "銘柄C1"}},
    ]

    res = tc.compute_themes(closes, vols, defs, currency_unit="jpy")
    by_key = {x["key"]: x for x in res}

    # 順位: 当日20日比は A(+170%) > B(+171%前後のため詳細確認) > C(-48%)
    a = by_key["ta"]
    assert a["chg_1d"] == pytest.approx(170.0, abs=0.2)
    assert a["chg_5d"] == pytest.approx(170.0, abs=0.2)
    assert a["chg_20d"] == pytest.approx(170.0, abs=0.2)
    assert a["status"]["code"] == "buy"
    assert a["status"]["label"] == "買いが集まる"
    assert a["top_member"]["ticker"] == "A1"
    assert a["top_member"]["share_pct"] == pytest.approx(440.0 / 540.0 * 100.0, abs=1.0)
    assert len(a["bars_10d"]) == 10
    assert all(0 <= v <= 100 for v in a["bars_10d"])
    assert a["bars_10d"][-1] == 100

    b = by_key["tb"]
    assert b["status"]["code"] == "sell"
    assert b["status"]["label"] == "売りが集中"

    c = by_key["tc"]
    assert c["status"]["code"] == "thin_up"
    assert c["status"]["label"] == "薄商いの上昇"


def test_theme_rank_delta_and_nan_safety():
    closes, vols = _make_theme_frames(days=25)
    # 前日は B が急増して1位、当日は A が急増して1位（Bは平常へ戻る）
    vols.iloc[-2, vols.columns.get_loc("B1")] = 5000.0
    vols.iloc[-1, vols.columns.get_loc("A1")] = 8000.0
    # C1 の一部日に NaN を混ぜても落ちず NaN が出ないこと
    vols.iloc[-3, vols.columns.get_loc("C1")] = np.nan

    defs = [
        {"key": "ta", "name": "テーマA", "category": "IT", "color": "#3b82f6", "members": {"A1": "銘柄A1"}},
        {"key": "tb", "name": "テーマB", "category": "金融", "color": "#14b8a6", "members": {"B1": "銘柄B1"}},
        {"key": "tc", "name": "テーマC", "category": "資源", "color": "#10b981", "members": {"C1": "銘柄C1"}},
    ]

    res = tc.compute_themes(closes, vols, defs, currency_unit="usd")
    assert res[0]["key"] == "ta"
    assert res[0]["rank"] == 1
    assert res[0]["rank_delta"] >= 1
    assert res[0]["amount_unit"] == "億$"

    dumped = json.dumps(res, ensure_ascii=False, allow_nan=False)
    assert "NaN" not in dumped
    assert "Infinity" not in dumped
