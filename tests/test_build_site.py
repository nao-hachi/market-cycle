import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest
import yaml
from cryptography.exceptions import InvalidTag

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_site as bs  # noqa: E402
import cycle_calc as cc  # noqa: E402

CFG = yaml.safe_load((Path(__file__).resolve().parents[1] / "phases.yaml").read_text(encoding="utf-8"))


def _make_closes(phases, bench: str, strong_key: str, days: int = 40) -> pd.DataFrame:
    """テスト用の作り物の終値データを作る。"""
    idx = pd.bdate_range("2026-10-01", periods=days)
    data = {bench: np.full(days, 100.0)}
    for p in phases:
        for t in p.members:
            g = 1.005 if p.key == strong_key else 1.0
            data[t] = 100.0 * g ** np.arange(days)
    return pd.DataFrame(data, index=idx)


def test_build_market_payload_offline_daily_only():
    m = CFG["markets"]["jp"]
    phases = cc.load_phases(m)
    bench = m["benchmark"]["ticker"]
    daily = _make_closes(phases, bench, "gyoseki", days=40)
    fetched = datetime(2026, 12, 7, 16, 0, tzinfo=ZoneInfo(m["timezone"]))

    payload = bs.build_market_payload("jp", m, daily, pd.DataFrame(), fetched, CFG)

    assert payload["key"] == "jp"
    assert payload["short_label"] == "日本"
    assert payload["current"]["key"] == "gyoseki"
    assert payload["is_open"] is False
    assert payload["has_intraday"] is False
    assert len(payload["table"]) == 4
    assert len(payload["trail"]) > 0
    assert len(payload["today"]) == 1
    assert "業績" in payload["headline"]
    assert payload["table"][1]["key"] == "gyoseki"
    assert payload["table"][1]["week"] == pytest.approx((1.005 ** 5 - 1) * 100, abs=0.01)


def test_build_market_payload_with_intraday():
    m = CFG["markets"]["jp"]
    phases = cc.load_phases(m)
    bench = m["benchmark"]["ticker"]
    daily = _make_closes(phases, bench, "kinyu", days=40)
    last_day = daily.index[-1]
    next_day = last_day + pd.Timedelta(days=1)
    times = pd.date_range(f"{next_day:%Y-%m-%d} 09:00", periods=4, freq="5min")
    intra = pd.DataFrame(index=times, columns=daily.columns, dtype=float)
    intra[bench] = 100.0
    for p in phases:
        for t in p.members:
            intra[t] = float(daily.iloc[-1][t])

    open_time = datetime(next_day.year, next_day.month, next_day.day, 10, 30, tzinfo=ZoneInfo(m["timezone"]))
    # 月〜金にするため平日で判定
    if open_time.weekday() >= 5:
        open_time = datetime(2026, 12, 7, 10, 30, tzinfo=ZoneInfo(m["timezone"]))

    payload_open = bs.build_market_payload("jp", m, daily, intra, open_time, CFG)
    assert payload_open["has_intraday"] is True
    assert payload_open["is_open"] is True
    assert payload_open["today"][0]["t"] == "09:00"
    assert payload_open["today"][-1]["t"] == "09:15"

    closed_time = open_time.replace(hour=16, minute=0)
    payload_closed = bs.build_market_payload("jp", m, daily, intra, closed_time, CFG)
    assert payload_closed["has_intraday"] is True
    assert payload_closed["is_open"] is False


def test_write_site_data_has_no_nan_even_with_missing_values(tmp_path: Path):
    m = CFG["markets"]["us"]
    phases = cc.load_phases(m)
    bench = m["benchmark"]["ticker"]
    daily = _make_closes(phases, bench, "gyaku_kinyu", days=40)
    # 逆金融（XLF のみ）の最終日を欠損にして、table["today"] 等に NaN が混ざる状況を作る
    for t in phases[2].members:
        daily.iloc[-1, daily.columns.get_loc(t)] = np.nan

    fetched = datetime(2026, 12, 7, 17, 0, tzinfo=ZoneInfo(m["timezone"]))
    payload = bs.build_market_payload("us", m, daily, None, fetched, CFG)
    out_file = tmp_path / "data.json"
    bs.write_site_data({"markets": {"us": payload}}, out_file)

    raw_text = out_file.read_text(encoding="utf-8")
    assert "NaN" not in raw_text
    assert "Infinity" not in raw_text

    def _reject_const(val):
        raise ValueError(f"不正な JSON 定数: {val}")

    parsed = json.loads(raw_text, parse_constant=_reject_const)
    us_table = {row["key"]: row for row in parsed["markets"]["us"]["table"]}
    assert us_table["gyaku_kinyu"]["today"] is None
    assert us_table["gyaku_kinyu"]["week"] is None
    assert us_table["gyaku_kinyu"]["month"] is None


def test_encrypt_and_decrypt_roundtrip(tmp_path: Path):
    sample = {
        "generated_at_utc": "2026-12-07T12:00:00+00:00",
        "markets": {"jp": {"current": {"name": "逆業績"}, "score": 1.23}},
    }
    out_file = tmp_path / "data.json"
    bs.write_site_data(sample, out_file, passcode="test-passcode-12345")

    raw_text = out_file.read_text(encoding="utf-8")
    assert '"encrypted":true' in raw_text
    assert "逆業績" not in raw_text
    assert "1.23" not in raw_text

    envelope = json.loads(raw_text)
    restored = bs.decrypt_payload(envelope, "test-passcode-12345")
    assert restored == sample


def test_decrypt_fails_with_wrong_passcode():
    sample = {"markets": {"us": {"current": {"name": "金融"}}}}
    envelope = bs.encrypt_payload(sample, "test-passcode-12345")
    with pytest.raises(InvalidTag):
        bs.decrypt_payload(envelope, "wrong-passcode")


def test_require_passcode_raises_when_missing(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("SITE_PASSCODE", raising=False)
    with pytest.raises(RuntimeError, match="SITE_PASSCODE"):
        bs.build_site(output_path=tmp_path / "data.json", require_passcode=True)


def test_table_members_and_signal_shift_and_moved():
    m = CFG["markets"]["jp"]
    phases = cc.load_phases(m)
    bench = m["benchmark"]["ticker"]

    # まず35日間 kinyu を強くし、直近5日間だけ gyoseki を強くする → 1週首位が切り替わる
    daily = _make_closes(phases, bench, "kinyu", days=40)
    gyoseki_cols = [t for p in phases if p.key == "gyoseki" for t in p.members]
    for i in range(1, 6):
        daily.iloc[-i, [daily.columns.get_loc(t) for t in gyoseki_cols]] *= 1.04 ** (6 - i)

    fetched = datetime(2026, 12, 7, 16, 0, tzinfo=ZoneInfo(m["timezone"]))
    payload = bs.build_market_payload("jp", m, daily, None, fetched, CFG)

    # 各行に個別業種ETF明細が入っている
    assert all("members" in row and len(row["members"]) > 0 for row in payload["table"])
    gy_row = next(row for row in payload["table"] if row["key"] == "gyoseki")
    assert all(x["today"] is not None for x in gy_row["members"])

    # signal が moved または shift のどちらかで検出されている
    assert payload["signal"] is not None
    assert payload["signal"]["kind"] in ("moved", "shift")
    assert len(payload["signal"]["text"]) > 0

    # 1ヶ月ずっと kinyu が強く、最後の1日だけ大きく逆転しない場合でも 1週の首位が違えば shift になるケースを確認
    daily2 = _make_closes(phases, bench, "kinyu", days=40)
    # 最終5日間だけ gyaku_kinyu を少しだけ強める（20日合算では kinyu のままだが、1週では gyaku_kinyu が首位）
    gk_cols = [t for p in phases if p.key == "gyaku_kinyu" for t in p.members]
    for i in range(1, 6):
        daily2.iloc[-i, [daily2.columns.get_loc(t) for t in gk_cols]] *= 1.007 ** (6 - i)
    payload2 = bs.build_market_payload("jp", m, daily2, None, fetched, CFG)
    assert payload2["current"]["key"] == "kinyu"
    assert payload2["signal"] is not None
    assert payload2["signal"]["kind"] == "shift"
