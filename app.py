"""マーケットサイクル：業種の強弱から、いまの相場の局面（相場の四季）を円の上に示す画面。"""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yaml

import cycle_calc as cc
import data_fetch as df_

ROOT = Path(__file__).parent
UP, DOWN = "#e5484d", "#30a46c"  # 日本式：上げ=赤、下げ=緑

st.set_page_config(page_title="マーケットサイクル", layout="wide")


@st.cache_data(show_spinner=False)
def load_cfg() -> dict:
    return yaml.safe_load((ROOT / "phases.yaml").read_text(encoding="utf-8"))


@st.cache_data(ttl=300, show_spinner="値段を取得しています…")
def load_prices(tickers: tuple[str, ...], tz: str):
    daily = df_.fetch_daily(list(tickers))
    try:
        intra = df_.fetch_intraday_today(list(tickers), tz)
    except Exception:  # 途中の値段が取れなくても、日足だけで表示する
        intra = pd.DataFrame()
    return daily, intra, datetime.now(ZoneInfo(tz))


def wedge(a0: float, color: str) -> go.Scatter:
    pts = [(0.0, 0.0)] + [(math.cos(math.radians(a)), math.sin(math.radians(a)))
                          for a in range(int(a0), int(a0) + 91, 3)] + [(0.0, 0.0)]
    return go.Scatter(x=[p[0] for p in pts], y=[p[1] for p in pts], fill="toself",
                      fillcolor=color, opacity=0.18, line=dict(width=0),
                      hoverinfo="skip", showlegend=False)


def cycle_figure(phases, trail: pd.DataFrame, today: pd.DataFrame, cur) -> go.Figure:
    fig = go.Figure()
    for p in phases:
        fig.add_trace(wedge(p.angle - 45, p.color))
        r = 1.18
        fig.add_annotation(x=r * math.cos(math.radians(p.angle)),
                           y=r * math.sin(math.radians(p.angle)),
                           text=f"<b>{p.name}</b>", showarrow=False, font=dict(size=15))
    for x, y, t in [(0, 1.08, "景気 強い"), (0, -1.08, "景気 弱い"),
                    (-1.13, 0, "金利<br>低い"), (1.13, 0, "金利<br>高い")]:
        fig.add_annotation(x=x, y=y, text=t, showarrow=False, font=dict(size=11, color="gray"))
    fig.add_shape(type="line", x0=-1, x1=1, y0=0, y1=0, line=dict(color="gray", width=0.5))
    fig.add_shape(type="line", x0=0, x1=0, y0=-1, y1=1, line=dict(color="gray", width=0.5))
    if not trail.empty:
        fig.add_trace(go.Scatter(
            x=trail["x"], y=trail["y"], mode="lines+markers",
            line=dict(color="#94a3b8", width=2), marker=dict(size=4),
            text=[t.strftime("%m/%d") for t in trail.index], hovertemplate="%{text}",
            showlegend=False))
        fig.add_trace(go.Scatter(x=[trail["x"].iloc[0]], y=[trail["y"].iloc[0]],
                                 mode="markers", marker=dict(size=9, color="white",
                                 line=dict(color="#94a3b8", width=2)),
                                 hoverinfo="skip", showlegend=False))
    if not today.empty:
        fig.add_trace(go.Scatter(x=today["x"], y=today["y"], mode="lines",
                                 line=dict(color="#f5b301", width=3),
                                 hoverinfo="skip", showlegend=False))
    last = today if not today.empty else trail
    if not last.empty:
        fig.add_trace(go.Scatter(x=[last["x"].iloc[-1]], y=[last["y"].iloc[-1]],
                                 mode="markers", marker=dict(size=16, color=cur.color,
                                 line=dict(color="black", width=3)),
                                 hovertemplate="いまの位置", showlegend=False))
    fig.update_layout(height=470, margin=dict(l=10, r=10, t=10, b=10),
                      xaxis=dict(visible=False, range=[-1.35, 1.35]),
                      yaxis=dict(visible=False, range=[-1.25, 1.25], scaleanchor="x"),
                      plot_bgcolor="rgba(0,0,0,0)")
    return fig


def zoom_figure(prev: pd.Series, today: pd.DataFrame) -> go.Figure:
    """前日の位置から今日の動きを拡大（生の向き、% 単位）。"""
    fig = go.Figure()
    px, py = prev["rx"] * 100, prev["ry"] * 100
    xs = [px] + list(today["rx"] * 100)
    ys = [py] + list(today["ry"] * 100)
    span = max(max(abs(v - px) for v in xs), max(abs(v - py) for v in ys), 0.2) * 1.3
    fig.add_shape(type="line", x0=px - span, x1=px + span, y0=py, y1=py,
                  line=dict(color="gray", dash="dot", width=1))
    fig.add_shape(type="line", x0=px, x1=px, y0=py - span, y1=py + span,
                  line=dict(color="gray", dash="dot", width=1))
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color="#f5b301", width=2),
                             hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=[px], y=[py], mode="markers+text", text=["前日"],
                             textposition="top left", marker=dict(size=9, color="white",
                             line=dict(color="gray", width=2)), showlegend=False))
    if isinstance(today.index[-1], pd.Timestamp) and today.index[-1].hour:
        labels = [today.index[0].strftime("%H:%M"), today.index[-1].strftime("%H:%M")]
        fig.add_trace(go.Scatter(x=[xs[1], xs[-1]], y=[ys[1], ys[-1]], mode="markers+text",
                                 text=labels, textposition="top right",
                                 marker=dict(size=[6, 11], color="#f5b301"), showlegend=False))
    fig.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10),
                      xaxis=dict(range=[px - span, px + span], showticklabels=False,
                                 title=dict(text="金利 →", font=dict(size=11))),
                      yaxis=dict(range=[py - span, py + span], showticklabels=False,
                                 title=dict(text="景気 ↑", font=dict(size=11))),
                      plot_bgcolor="rgba(0,0,0,0)")
    return fig


def color_pct(v):
    if v is None or pd.isna(v):
        return ""
    return f"color: {UP}" if v > 0 else (f"color: {DOWN}" if v < 0 else "")


def main() -> None:
    cfg = load_cfg()
    markets = cfg["markets"]
    with st.sidebar:
        mkey = st.radio("市場", list(markets), format_func=lambda k: markets[k]["label"])
        if st.button("最新にする"):
            load_prices.clear()
        st.caption("データ：Yahoo ファイナンス（約20分遅れ）。5分ごとに取り直します。")
    m = markets[mkey]
    phases = cc.load_phases(m)
    bench = m["benchmark"]["ticker"]
    tickers = tuple(sorted({bench, *[t for p in phases for t in p.members]}))
    daily, intra, fetched = load_prices(tickers, m["timezone"])
    if daily.empty or len(daily) <= cfg["window_days"] + 1:
        st.error("値段が取れませんでした。ネットにつながっているか確かめて、少し後で「最新にする」を押してください。")
        return
    has_intra = not intra.empty and intra[bench].notna().any()
    if has_intra:  # 今日の日足（途中）は外し、5分足で今日を描く
        daily = daily[daily.index.date < intra.index[0].date()]
    w, scale = cfg["window_days"], cfg["scale"]
    pos = cc.positions(cc.relative_returns(daily, phases, bench, w), phases, scale)
    if has_intra:
        today_pos = cc.positions(cc.intraday_relative(daily, intra, phases, bench, w),
                                 phases, scale)
        today_rel = cc.intraday_relative(daily, intra, phases, bench, 1).iloc[-1]
        trail, prev = pos.tail(cfg["trail_days"]), pos.iloc[-1]
    else:  # 取引時間外：最後の1日を「今日」として描く
        today_pos, today_rel = pos.tail(1), None
        trail, prev = pos.tail(cfg["trail_days"] + 1).iloc[:-1], pos.iloc[-2]
    now = today_pos.iloc[-1]
    cur = cc.phase_of(now["x"], now["y"], phases)
    table = cc.summary_table(daily, today_rel, phases, bench)

    st.subheader("いまの相場の局面")
    st.caption(f"{m['label']}　・　{fetched:%Y-%m-%d %H:%M} 取得")
    st.markdown(cc.headline(cur, table, phases))
    left, right = st.columns([3, 2])
    left.plotly_chart(cycle_figure(phases, trail, today_pos, cur), width="stretch")
    with right:
        st.markdown("**今日の動き（拡大）**")
        st.plotly_chart(zoom_figure(prev, today_pos), width="stretch")
        st.caption("白丸と点線＝前日の位置。灰色の線＝過去の動き。"
                   + ("" if has_intra else "　いまは取引時間外のため、最後の取引日の動きです。"))
    view = table.copy()
    view.index = [f"{p.name}" for p in phases]
    view.index.name = "局面"
    st.dataframe(view.style.format("{:+.2f}%", na_rep="—").map(color_pct),
                 width="stretch")
    st.caption(f"数字は {m['benchmark']['name']} と比べた差（%）。1週＝5営業日、1ヶ月＝20営業日。")
    with st.expander("局面の決め方と中身"):
        st.markdown(
            f"- 局面ごとに業種 ETF をまとめ、その平均の値動きから基準（{m['benchmark']['name']}）の値動きを引きます。\n"
            f"- 4つの局面を円の4方向に置き、直近 {w} 営業日の差の大きさで引っぱり合った向きを『いまの位置』にしています。\n"
            "- このアプリ独自の考え方で、売買をすすめるものではありません。")
        for p in phases:
            st.markdown(f"**{p.name}相場**（{p.desc}）：" + "、".join(
                f"{n}（{t}）" for t, n in p.members.items()))


if __name__ == "__main__":
    main()
