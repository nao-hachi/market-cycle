"""スマホ向け静的サイト用のデータ（site/data.json）を生成するスクリプト。"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yaml
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import cycle_calc as cc
import data_fetch as df_

ROOT = Path(__file__).resolve().parent
SITE_DIR = ROOT / "site"
OUTPUT_PATH = SITE_DIR / "data.json"
PBKDF2_ITERATIONS = 200_000


def _clean_float(val, digits: int = 4) -> float | None:
    """NaN・無限大を None に変換して丸める。"""
    if val is None or pd.isna(val):
        return None
    f = float(val)
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, digits)


def is_market_open(market_key: str, now_local: datetime, has_intra: bool) -> bool:
    """市場の現地時刻と日中データの有無から取引中かどうかを判定する。"""
    if not has_intra or now_local.weekday() >= 5:
        return False
    hm = now_local.hour * 60 + now_local.minute
    if market_key == "jp":
        return 9 * 60 <= hm <= 15 * 60 + 30
    if market_key == "us":
        return 9 * 60 + 30 <= hm <= 16 * 60
    return bool(has_intra)


def build_market_payload(
    market_key: str,
    market_cfg: dict,
    daily: pd.DataFrame,
    intra: pd.DataFrame | None,
    fetched_at: datetime,
    cfg: dict,
) -> dict:
    """1市場分の表示用データを組み立てる（計算式は cycle_calc をそのまま使用）。"""
    phases = cc.load_phases(market_cfg)
    bench = market_cfg["benchmark"]["ticker"]
    w = int(cfg["window_days"])
    scale = float(cfg["scale"])
    trail_days = int(cfg["trail_days"])

    if daily is None or daily.empty or len(daily) <= w + 1:
        raise ValueError(f"{market_key}: 日足データが不足しています")

    has_intra = (
        intra is not None
        and not intra.empty
        and bench in intra.columns
        and intra[bench].notna().any()
    )
    daily_use = daily
    if has_intra:
        filtered = daily[daily.index.date < intra.index[0].date()]
        if len(filtered) > w + 1:
            daily_use = filtered
        else:
            has_intra = False

    pos = cc.positions(cc.relative_returns(daily_use, phases, bench, w), phases, scale)

    today_pos = pd.DataFrame()
    today_rel = None
    if has_intra:
        today_pos = cc.positions(
            cc.intraday_relative(daily_use, intra, phases, bench, w), phases, scale
        )
        if today_pos.empty:
            has_intra = False
        else:
            today_rel = cc.intraday_relative(daily_use, intra, phases, bench, 1).iloc[-1]
            trail = pos.tail(trail_days)
            prev = pos.iloc[-1]

    if not has_intra:
        today_pos = pos.tail(1)
        today_rel = None
        trail = pos.tail(trail_days + 1).iloc[:-1]
        prev = pos.iloc[-2] if len(pos) >= 2 else pos.iloc[-1]

    now = today_pos.iloc[-1]
    cur = cc.phase_of(now["x"], now["y"], phases)
    table = cc.summary_table(daily_use, today_rel, phases, bench)
    headline = cc.headline(cur, table, phases)

    short_label = (
        "日本" if market_key == "jp" else ("米国" if market_key == "us" else market_cfg["label"])
    )

    return {
        "key": market_key,
        "label": market_cfg["label"],
        "short_label": short_label,
        "benchmark_name": market_cfg["benchmark"]["name"],
        "benchmark_ticker": bench,
        "timezone": market_cfg["timezone"],
        "fetched_at": fetched_at.strftime("%Y-%m-%d %H:%M"),
        "is_open": is_market_open(market_key, fetched_at, has_intra),
        "has_intraday": bool(has_intra),
        "current": {
            "key": cur.key,
            "name": cur.name,
            "color": cur.color,
            "desc": cur.desc,
            "x": _clean_float(now["x"]),
            "y": _clean_float(now["y"]),
        },
        "headline": headline,
        "phases": [
            {
                "key": p.key,
                "name": p.name,
                "angle": p.angle,
                "color": p.color,
                "desc": p.desc,
                "members": [{"ticker": t, "name": n} for t, n in p.members.items()],
            }
            for p in phases
        ],
        "trail": [
            {
                "t": idx.strftime("%m/%d"),
                "x": _clean_float(r["x"]),
                "y": _clean_float(r["y"]),
            }
            for idx, r in trail.iterrows()
        ],
        "prev": {
            "x": _clean_float(prev["x"]),
            "y": _clean_float(prev["y"]),
            "rx": _clean_float(prev["rx"], 6),
            "ry": _clean_float(prev["ry"], 6),
        },
        "today": [
            {
                "t": idx.strftime("%H:%M") if has_intra else idx.strftime("%m/%d"),
                "x": _clean_float(r["x"]),
                "y": _clean_float(r["y"]),
                "rx": _clean_float(r["rx"], 6),
                "ry": _clean_float(r["ry"], 6),
            }
            for idx, r in today_pos.iterrows()
        ],
        "table": [
            {
                "key": p.key,
                "name": p.name,
                "today": _clean_float(table.loc[p.key, "今日"], 2),
                "week": _clean_float(table.loc[p.key, "1週"], 2),
                "month": _clean_float(table.loc[p.key, "1ヶ月"], 2),
            }
            for p in phases
        ],
    }


def fetch_market(market_key: str, market_cfg: dict, cfg: dict) -> dict:
    """yfinance からデータを取得し、1市場分のペイロードを返す。"""
    phases = cc.load_phases(market_cfg)
    bench = market_cfg["benchmark"]["ticker"]
    tickers = sorted({bench, *[t for p in phases for t in p.members]})
    daily = df_.fetch_daily(tickers)
    try:
        intra = df_.fetch_intraday_today(tickers, market_cfg["timezone"])
    except Exception:
        intra = pd.DataFrame()
    fetched_at = datetime.now(ZoneInfo(market_cfg["timezone"]))
    return build_market_payload(market_key, market_cfg, daily, intra, fetched_at, cfg)


def encrypt_payload(
    data: dict, passcode: str, iterations: int = PBKDF2_ITERATIONS
) -> dict:
    """JSON データを PBKDF2-SHA256 + AES-256-GCM で暗号化する（Web Crypto API 互換）。"""
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(
        "utf-8"
    )
    salt = os.urandom(16)
    iv = os.urandom(12)
    key = hashlib.pbkdf2_hmac("sha256", passcode.encode("utf-8"), salt, iterations, dklen=32)
    ct = AESGCM(key).encrypt(iv, raw, None)
    return {
        "encrypted": True,
        "alg": "AES-GCM",
        "kdf": "PBKDF2-SHA256",
        "iter": iterations,
        "salt": base64.b64encode(salt).decode("ascii"),
        "iv": base64.b64encode(iv).decode("ascii"),
        "ct": base64.b64encode(ct).decode("ascii"),
    }


def decrypt_payload(envelope: dict, passcode: str) -> dict:
    """暗号化された JSON 封筒を復号する（テスト・検算用）。"""
    salt = base64.b64decode(envelope["salt"])
    iv = base64.b64decode(envelope["iv"])
    ct = base64.b64decode(envelope["ct"])
    iterations = int(envelope["iter"])
    key = hashlib.pbkdf2_hmac("sha256", passcode.encode("utf-8"), salt, iterations, dklen=32)
    raw = AESGCM(key).decrypt(iv, ct, None)
    return json.loads(raw.decode("utf-8"))


def write_site_data(
    data: dict, output_path: Path = OUTPUT_PATH, passcode: str | None = None
) -> Path:
    """NaN を許さない形で JSON ファイルを書き出す（passcode 指定時は暗号化）。"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pw = (passcode or "").strip()
    out_obj = encrypt_payload(data, pw) if pw else data
    text = json.dumps(out_obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    output_path.write_text(text + "\n", encoding="utf-8")
    return output_path


def build_site(
    output_path: Path = OUTPUT_PATH,
    passcode: str | None = None,
    require_passcode: bool = False,
) -> dict:
    """全市場のデータを取得して site/data.json を書き出す。"""
    pw = (passcode if passcode is not None else os.getenv("SITE_PASSCODE", "")).strip()
    if require_passcode and not pw:
        raise RuntimeError("環境変数 SITE_PASSCODE が未設定のため暗号化できません")
    cfg = yaml.safe_load((ROOT / "phases.yaml").read_text(encoding="utf-8"))
    markets_out = {}
    for mkey, mcfg in cfg["markets"].items():
        markets_out[mkey] = fetch_market(mkey, mcfg, cfg)
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "window_days": int(cfg["window_days"]),
        "trail_days": int(cfg["trail_days"]),
        "markets": markets_out,
    }
    write_site_data(payload, output_path, passcode=pw or None)
    return payload


def main() -> None:
    """コマンドライン実行時の入口。"""
    parser = argparse.ArgumentParser(description="マーケットサイクル静的サイト用データ生成")
    parser.add_argument(
        "--require-passcode",
        action="store_true",
        help="SITE_PASSCODE が未設定ならエラー終了する",
    )
    args = parser.parse_args()
    build_site(require_passcode=args.require_passcode)


if __name__ == "__main__":
    main()
