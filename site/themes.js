(() => {
  "use strict";

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };

  function fmtPct(v, digits = 1) {
    if (v === null || v === undefined) return "—";
    return `${v > 0 ? "+" : ""}${Number(v).toFixed(digits)}%`;
  }

  function fmtAmount(item) {
    if (item.amount_display === null || item.amount_display === undefined) return "—";
    return `${Number(item.amount_display).toLocaleString("ja-JP", { maximumFractionDigits: 1 })}${item.amount_unit || ""}`;
  }

  function pctClass(v) {
    if (v === null || v === undefined || v === 0) return "";
    return v > 0 ? "up" : "down";
  }

  function sortThemes(themes, metric, dir) {
    const arr = [...themes];
    const mul = dir === "asc" ? 1 : -1;
    arr.sort((a, b) => {
      const va = a[metric];
      const vb = b[metric];
      if (va === null || va === undefined) return 1;
      if (vb === null || vb === undefined) return -1;
      return (va - vb) * mul;
    });
    return arr;
  }

  const METRIC_LABELS = {
    chg_20d: "売買代金(20日比)",
    chg_5d: "売買代金(5日比)",
    chg_1d: "売買代金(前日比)",
    amount: "今日の売買代金",
  };

  function badgeClass(code) {
    if (code === "buy") return "pill open";
    if (code === "sell") return "pill sell";
    return "pill closed";
  }

  function renderThemesSection(m, state, onChange) {
    const sec = el("section", "card");
    const head = el("div", "sec-title", "売買代金が動いたテーマ");
    sec.appendChild(head);

    const list = m.themes || [];
    if (list.length === 0) {
      sec.appendChild(el("p", "note", "テーマ別の売買代金データは現在ありません。"));
      return sec;
    }

    const ctrl = el("div", "theme-ctrl");
    const mRow = el("div", "tab-row");
    [
      { key: "chg_20d", label: "20日比" },
      { key: "chg_5d", label: "5日比" },
      { key: "chg_1d", label: "前日比" },
      { key: "amount", label: "金額" },
    ].forEach((tab) => {
      const b = el("button", "tab-btn", tab.label);
      b.type = "button";
      b.setAttribute("aria-pressed", String(state.metric === tab.key));
      b.addEventListener("click", () => onChange({ ...state, metric: tab.key }));
      mRow.appendChild(b);
    });
    ctrl.appendChild(mRow);

    const dRow = el("div", "tab-row");
    [
      { key: "desc", label: "↑増加" },
      { key: "asc", label: "↓減少" },
    ].forEach((d) => {
      const b = el("button", "tab-btn", d.label);
      b.type = "button";
      b.setAttribute("aria-pressed", String(state.dir === d.key));
      b.addEventListener("click", () => onChange({ ...state, dir: d.key }));
      dRow.appendChild(b);
    });
    ctrl.appendChild(dRow);
    sec.appendChild(ctrl);

    const sorted = sortThemes(list, state.metric, state.dir);
    const wrap = el("div", "theme-list");

    sorted.forEach((item, idx) => {
      const card = el("div", "theme-item");
      const btn = el("button", "theme-btn");
      btn.type = "button";
      const isOpen = state.expandedKey === item.key;
      btn.setAttribute("aria-expanded", String(isOpen));

      const top = el("div", "theme-top");
      const left = el("div");
      const rankRow = el("div", "theme-rank");
      const delta = Number(item.rank_delta || 0);
      rankRow.appendChild(el("span", "", `${idx + 1}位（前日`));
      const dTxt = delta > 0 ? `↑${delta}` : delta < 0 ? `↓${Math.abs(delta)}` : "→";
      rankRow.appendChild(el("span", delta > 0 ? "up" : delta < 0 ? "down" : "", dTxt));
      rankRow.appendChild(document.createTextNode("）"));
      left.appendChild(rankRow);
      left.appendChild(el("div", "theme-title", item.name));
      left.appendChild(el("div", "theme-sub", `${item.category}・${item.member_count}銘柄`));
      top.appendChild(left);

      const right = el("div", "theme-val");
      right.appendChild(el("div", "theme-val-lbl", METRIC_LABELS[state.metric] || ""));
      const mainVal = state.metric === "amount" ? fmtAmount(item) : fmtPct(item[state.metric], 1);
      const mainCls = state.metric === "amount" ? "" : pctClass(item[state.metric]);
      right.appendChild(el("div", `theme-main-num ${mainCls}`, mainVal));
      right.appendChild(el("div", `theme-sub-num ${pctClass(item.stock_chg_1d)}`, `株価平均 ${fmtPct(item.stock_chg_1d, 1)}`));
      top.appendChild(right);
      btn.appendChild(top);

      const mid = el("div", "theme-mid");
      const badges = el("div", "theme-badges");
      if (item.status && item.status.label) {
        badges.appendChild(el("span", badgeClass(item.status.code), item.status.label));
      }
      if (item.top_member) {
        badges.appendChild(el("span", "", `中心：${item.top_member.name}（${item.top_member.share_pct ?? 0}%）`));
      }
      mid.appendChild(badges);
      if (window.MarketCycleCharts) {
        mid.appendChild(window.MarketCycleCharts.renderSparklineSvg(item.bars_10d, item.color));
      }
      btn.appendChild(mid);

      btn.addEventListener("click", () => {
        onChange({ ...state, expandedKey: isOpen ? null : item.key });
      });
      card.appendChild(btn);

      if (isOpen && Array.isArray(item.members)) {
        const det = el("div", "theme-members");
        item.members.forEach((mb) => {
          const r = el("div", "member-row");
          r.appendChild(el("span", "member-name", `${mb.name}（${mb.ticker}）`));
          const nums = el("span", "member-nums");
          const pSpan = el("span", pctClass(mb.price_chg_1d), `株価 ${fmtPct(mb.price_chg_1d, 1)}`);
          const tSpan = el("span", pctClass(mb.turnover_chg_20d), ` / 代金20日比 ${fmtPct(mb.turnover_chg_20d, 0)}`);
          const sSpan = el("span", "", ` / 割合 ${mb.share_pct ?? 0}%`);
          nums.appendChild(pSpan);
          nums.appendChild(tSpan);
          nums.appendChild(sSpan);
          r.appendChild(nums);
          det.appendChild(r);
        });
        card.appendChild(det);
      }

      wrap.appendChild(card);
    });

    sec.appendChild(wrap);
    const asOf = m.themes_as_of ? `${m.themes_as_of} 日足基準` : "日足基準";
    sec.appendChild(el("p", "note", `右の棒グラフは直近10営業日の売買代金推移（${asOf}）。タップで銘柄の内訳が見られます。`));

    const help = el("details", "theme-help");
    help.open = Boolean(state.helpOpen);
    help.addEventListener("toggle", () => { state.helpOpen = help.open; });
    help.appendChild(el("summary", "", "数字の見方"));
    const ul = el("ul", "theme-help-list");
    [
      "前日↑1：きのうの順位からの変化（急上昇は注目が集まり始めたサイン）",
      "売買代金(20日比)：普段（20営業日平均）と比べた増え方（+50%なら1.5倍）",
      "中心：〇〇（50%）：テーマ内で一番お金が動いた1社の割合（高すぎると1社単独の動き）",
      "右の棒グラフ：直近10営業日の売買代金の推移（右端が最新）",
    ].forEach((txt) => ul.appendChild(el("li", "", txt)));
    help.appendChild(ul);
    sec.appendChild(help);
    return sec;
  }

  window.MarketCycleThemes = { renderThemesSection };
})();
