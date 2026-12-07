import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cycle_calc as cc  # noqa: E402

CFG = yaml.safe_load((Path(__file__).resolve().parents[1] / "phases.yaml").read_text(encoding="utf-8"))


def make_closes(phases, bench, strong_key, days=40):
    """strong_key の局面だけ毎日 +0.5%、ほかと基準は横ばい。"""
    idx = pd.bdate_range("2026-10-01", periods=days)
    data = {bench: np.full(days, 100.0)}
    for p in phases:
        for t in p.members:
            g = 1.005 if p.key == strong_key else 1.0
            data[t] = 100.0 * g ** np.arange(days)
    return pd.DataFrame(data, index=idx)


@pytest.mark.parametrize("market", ["jp", "us"])
@pytest.mark.parametrize("strong", ["kinyu", "gyoseki", "gyaku_kinyu", "gyaku_gyoseki"])
def test_strong_phase_wins(market, strong):
    m = CFG["markets"][market]
    phases = cc.load_phases(m)
    bench = m["benchmark"]["ticker"]
    closes = make_closes(phases, bench, strong)
    pos = cc.positions(cc.relative_returns(closes, phases, bench, 20), phases, 0.05)
    last = pos.iloc[-1]
    assert cc.phase_of(last["x"], last["y"], phases).key == strong
    assert 0 < (last["x"] ** 2 + last["y"] ** 2) ** 0.5 < 1
    table = cc.summary_table(closes, None, phases, bench)
    assert table["1ヶ月"].idxmax() == strong
    assert table.loc[strong, "1週"] == pytest.approx((1.005 ** 5 - 1) * 100)
    text = cc.headline(cc.phase_of(last["x"], last["y"], phases), table, phases)
    assert "いま資金が向かっているのは" in text


def test_flat_market_is_center():
    m = CFG["markets"]["jp"]
    phases = cc.load_phases(m)
    bench = m["benchmark"]["ticker"]
    closes = make_closes(phases, bench, "none")
    pos = cc.positions(cc.relative_returns(closes, phases, bench, 20), phases, 0.05)
    assert pos.iloc[-1]["x"] == pytest.approx(0) and pos.iloc[-1]["y"] == pytest.approx(0)


def test_intraday_moves_from_previous_day():
    m = CFG["markets"]["jp"]
    phases = cc.load_phases(m)
    bench = m["benchmark"]["ticker"]
    daily = make_closes(phases, bench, "kinyu")
    times = pd.date_range("2026-12-07 09:00", periods=3, freq="5min")
    intra = pd.DataFrame(index=times, columns=daily.columns, dtype=float)
    defensive = [t for p in phases if p.key == "gyaku_gyoseki" for t in p.members]
    intra.loc[times[-1], defensive] = daily.iloc[-1][defensive] * 1.03  # 逆業績だけ +3%
    rel1 = cc.intraday_relative(daily, intra, phases, bench, 1)
    assert rel1.iloc[-1]["gyaku_gyoseki"] == pytest.approx(0.03)
    assert rel1.iloc[0].abs().max() == pytest.approx(0)  # まだ動いていない銘柄は前日終値のまま
    rel20 = cc.intraday_relative(daily, intra, phases, bench, 20)
    p0 = cc.positions(rel20.iloc[[0]], phases, 0.05).iloc[0]
    p1 = cc.positions(rel20.iloc[[-1]], phases, 0.05).iloc[0]
    assert p1["x"] < p0["x"] and p1["y"] < p0["y"]  # 左下（逆業績）へ動く


def test_phase_of_angles():
    phases = cc.load_phases(CFG["markets"]["jp"])
    assert cc.phase_of(-1, 1, phases).key == "kinyu"
    assert cc.phase_of(1, 1, phases).key == "gyoseki"
    assert cc.phase_of(1, -1, phases).key == "gyaku_kinyu"
    assert cc.phase_of(-1, -1, phases).key == "gyaku_gyoseki"
