(() => {
  "use strict";

  const appEl = document.getElementById("app");
  const footEl = document.getElementById("foot");
  const compareBar = document.getElementById("compare-bar");
  const lockView = document.getElementById("lock-view");
  const lockForm = document.getElementById("lock-form");
  const passInput = document.getElementById("passcode-input");
  const remChk = document.getElementById("remember-chk");
  const lockErr = document.getElementById("lock-err");
  const btnJp = document.getElementById("btn-jp");
  const btnUs = document.getElementById("btn-us");
  const btnRefresh = document.getElementById("btn-refresh");
  const btnLock = document.getElementById("btn-lock");

  let rawEnvelope = null;
  let passcodeMem = "";
  let store = null;
  let marketKey = localStorage.getItem("mc_market") === "us" ? "us" : "jp";
  let lastFetchMs = 0;
  let expandedPhaseKey = null;
  let detailsOpen = false;
  const themeState = { metric: "chg_20d", dir: "desc", expandedKey: null };

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };

  function appendRichText(parent, text) {
    String(text || "").split("**").forEach((part, idx) => {
      if (part) parent.appendChild(idx % 2 === 1 ? el("strong", "", part) : document.createTextNode(part));
    });
  }

  function formatAge(isoUtc) {
    if (!isoUtc) return "";
    const t = Date.parse(isoUtc);
    if (Number.isNaN(t)) return "";
    const mins = Math.max(0, Math.floor((Date.now() - t) / 60000));
    if (mins < 1) return "たった今";
    if (mins < 60) return `${mins}分前`;
    const h = Math.floor(mins / 60);
    const m = mins % 60;
    return m ? `${h}時間${m}分前` : `${h}時間前`;
  }

  function showLock(errMsg) {
    compareBar.classList.add("hidden");
    appEl.classList.add("hidden");
    lockView.classList.remove("hidden");
    lockErr.textContent = errMsg || "";
    lockErr.classList.toggle("hidden", !errMsg);
  }

  function renderCompareBar() {
    compareBar.innerHTML = "";
    if (!store || !store.markets) {
      compareBar.classList.add("hidden");
      return;
    }
    compareBar.classList.remove("hidden");
    ["jp", "us"].forEach((k) => {
      const mk = store.markets[k];
      if (!mk) return;
      const btn = el("button", `cmp-btn${k === marketKey ? " active" : ""}`);
      btn.type = "button";
      btn.style.setProperty("--cmp-color", mk.current.color);
      const dot = el("span", "cmp-dot");
      dot.style.background = mk.current.color;
      btn.appendChild(dot);
      btn.appendChild(el("span", "", `${mk.short_label}：${mk.current.name}`));
      btn.addEventListener("click", () => {
        marketKey = k;
        localStorage.setItem("mc_market", k);
        expandedPhaseKey = null;
        themeState.expandedKey = null;
        render();
      });
      compareBar.appendChild(btn);
    });
  }

  function fmtCellPct(v) {
    if (v === null || v === undefined) return "—";
    return `${v > 0 ? "+" : ""}${Number(v).toFixed(2)}%`;
  }

  function pctClass(v) {
    if (v === null || v === undefined || v === 0) return "";
    return v > 0 ? "up" : "down";
  }

  function render() {
    if (!store || !store.markets || !store.markets[marketKey]) return;
    const m = store.markets[marketKey];
    btnJp.setAttribute("aria-pressed", String(marketKey === "jp"));
    btnUs.setAttribute("aria-pressed", String(marketKey === "us"));
    renderCompareBar();
    appEl.innerHTML = "";

    // ① いまの局面
    const c1 = el("section", "card");
    const meta = el("div", "meta");
    const age = formatAge(store.generated_at_utc);
    meta.appendChild(el("span", "", `${m.label} ／ ${m.fetched_at} 取得` + (age ? `（${age}）` : "")));
    meta.appendChild(el("span", `pill ${m.is_open ? "open" : "closed"}`, m.is_open ? "取引中" : "取引時間外"));
    c1.appendChild(meta);

    if (m.signal && m.signal.text) {
      c1.appendChild(el("div", "signal-banner", `🔄 ${m.signal.text}`));
    }

    const hero = el("div", "phase-hero");
    const bar = el("span", "phase-bar");
    bar.style.background = m.current.color;
    hero.appendChild(bar);
    hero.appendChild(el("h2", "phase-name", `${m.current.name}相場`));
    c1.appendChild(hero);
    const hl = el("p", "headline");
    appendRichText(hl, m.headline);
    c1.appendChild(hl);
    appEl.appendChild(c1);

    // ② 局面の円 ＋ 30日スライダー
    const c2 = el("section", "card");
    c2.appendChild(el("h2", "sec-title", "局面の円"));
    const circleWrap = el("div");
    circleWrap.appendChild(window.MarketCycleCharts.renderCircleSvg(m, null));
    c2.appendChild(circleWrap);

    const trail = m.trail || [];
    if (trail.length > 0) {
      const sBox = el("div", "slider-box");
      const sHead = el("div", "slider-head");
      const sLbl = el("span", "", `過去${trail.length}日の位置：いま（最新）`);
      const sReset = el("button", "slider-reset", "最新へ");
      sReset.type = "button";
      sHead.appendChild(sLbl);
      sHead.appendChild(sReset);
      sBox.appendChild(sHead);

      const range = el("input");
      range.type = "range";
      range.min = "0";
      range.max = String(trail.length);
      range.value = String(trail.length);
      range.setAttribute("aria-label", "過去30日の位置をなぞる");

      const updateSlider = (val) => {
        const idx = Number(val);
        const isLatest = idx >= trail.length;
        sLbl.textContent = isLatest ? `過去${trail.length}日の位置：いま（最新）` : `過去${trail.length}日の位置：${trail[idx].t}`;
        circleWrap.innerHTML = "";
        circleWrap.appendChild(window.MarketCycleCharts.renderCircleSvg(m, isLatest ? null : idx));
      };
      range.addEventListener("input", (e) => updateSlider(e.target.value));
      sReset.addEventListener("click", () => {
        range.value = String(trail.length);
        updateSlider(trail.length);
      });
      sBox.appendChild(range);
      c2.appendChild(sBox);
    }

    const leg = el("div", "legend");
    const addLeg = (sw, label) => { const i = el("span", "legend-item"); i.appendChild(sw); i.appendChild(document.createTextNode(label)); leg.appendChild(i); };
    const dotNow = el("span", "swatch-dot"); dotNow.style.background = m.current.color;
    const lineToday = el("span", "swatch-line"); lineToday.style.background = "#f5b301";
    const lineTrail = el("span", "swatch-line"); lineTrail.style.background = "#94a3b8";
    addLeg(dotNow, "いまの位置"); addLeg(lineToday, "今日の動き"); addLeg(lineTrail, `過去${store.trail_days}日`); addLeg(el("span", "swatch-old"), `${store.trail_days}日前`);
    c2.appendChild(leg);
    appEl.appendChild(c2);

    // ③ 基準比の表（タップで業種ETF明細を開く）
    const c3 = el("section", "card");
    c3.appendChild(el("h2", "sec-title", "基準と比べた強さ（基準比）"));
    const tbl = el("table"), thead = el("thead"), hr = el("tr"), tbody = el("tbody");
    ["局面", "今日", "1週", "1ヶ月"].forEach((h) => hr.appendChild(el("th", "", h)));
    thead.appendChild(hr); tbl.appendChild(thead);

    m.table.forEach((row) => {
      const isActive = row.key === m.current.key;
      const isOpen = expandedPhaseKey === row.key;
      const tr = el("tr", `clickable${isActive ? " active" : ""}`);
      if (isActive) tr.style.setProperty("--active-color", m.current.color);
      tr.tabIndex = 0;
      tr.setAttribute("aria-expanded", String(isOpen));

      const nameTd = el("td");
      nameTd.appendChild(el("span", "caret", isOpen ? "▼" : "▶"));
      nameTd.appendChild(document.createTextNode(row.name));
      tr.appendChild(nameTd);
      [row.today, row.week, row.month].forEach((val) => tr.appendChild(el("td", pctClass(val), fmtCellPct(val))));

      const toggleRow = () => {
        expandedPhaseKey = isOpen ? null : row.key;
        render();
      };
      tr.addEventListener("click", toggleRow);
      tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggleRow(); } });
      tbody.appendChild(tr);

      if (isOpen && Array.isArray(row.members) && row.members.length > 0) {
        const subTr = el("tr", "sub-row");
        const subTd = el("td");
        subTd.colSpan = 4;
        row.members.forEach((mb) => {
          const mr = el("div", "member-row");
          mr.appendChild(el("span", "member-name", `${mb.name}（${mb.ticker}）`));
          const nums = el("span", "member-nums");
          [["今日", mb.today], ["1週", mb.week], ["1M", mb.month]].forEach(([lbl, val], idx) => {
            if (idx > 0) nums.appendChild(document.createTextNode(" / "));
            nums.appendChild(el("span", pctClass(val), `${lbl} ${fmtCellPct(val)}`));
          });
          mr.appendChild(nums);
          subTd.appendChild(mr);
        });
        subTr.appendChild(subTd);
        tbody.appendChild(subTr);
      }
    });
    tbl.appendChild(tbody); c3.appendChild(tbl);
    c3.appendChild(el("p", "note", `行をタップすると業種 ETF ごとの基準（${m.benchmark_name}）との差が開きます。赤＝強い、緑＝弱い。`));
    appEl.appendChild(c3);

    // ④ 今日の動き（拡大）
    const c4 = el("section", "card");
    c4.appendChild(el("h2", "sec-title", "今日の動き（拡大）"));
    c4.appendChild(window.MarketCycleCharts.renderZoomSvg(m));
    c4.appendChild(el("p", "note", m.has_intraday ? "白丸と点線＝前日の位置。今日の5分ごとの動きを拡大しています。" : "白丸と点線＝前日の位置。いまは取引時間外のため、最後の取引日の動きです。"));
    appEl.appendChild(c4);

    // ⑤ 売買代金が動いたテーマ
    if (window.MarketCycleThemes) {
      appEl.appendChild(window.MarketCycleThemes.renderThemesSection(m, themeState, (next) => {
        Object.assign(themeState, next);
        render();
      }));
    }

    // ⑥ たたんだ「局面の決め方と中身」
    const det = el("details");
    det.open = detailsOpen;
    det.addEventListener("toggle", () => { detailsOpen = det.open; });
    det.appendChild(el("summary", "", "局面の決め方と中身"));
    const body = el("div", "details-body"), ul = el("ul");
    [
      `局面ごとに業種 ETF をまとめ、その平均の値動きから基準（${m.benchmark_name}）の値動きを引きます。`,
      `4つの局面を円の4方向に置き、直近 ${store.window_days} 営業日の差の大きさで引っぱり合った向きを「いまの位置」にしています。`,
      "このアプリ独自の考え方で、売買をすすめるものではありません。",
    ].forEach((s) => ul.appendChild(el("li", "", s)));
    body.appendChild(ul);
    m.phases.forEach((p) => {
      const box = el("div", "phase-item");
      box.appendChild(el("strong", "", `${p.name}相場（${p.desc}）`));
      box.appendChild(el("div", "", p.members.map((x) => `${x.name}（${x.ticker}）`).join("、")));
      body.appendChild(box);
    });
    det.appendChild(body);
    appEl.appendChild(det);
  }

  async function tryDecrypt(pw, remember) {
    try {
      const decoded = await window.MarketCycleCrypto.decryptEnvelope(rawEnvelope, pw);
      passcodeMem = pw;
      if (remember) localStorage.setItem("mc_passcode", pw);
      else localStorage.removeItem("mc_passcode");
      store = decoded;
      lockView.classList.add("hidden");
      appEl.classList.remove("hidden");
      lockErr.classList.add("hidden");
      render();
      return true;
    } catch {
      localStorage.removeItem("mc_passcode");
      passcodeMem = "";
      showLock("合言葉が正しくありません。");
      return false;
    }
  }

  async function loadData(manual = false) {
    if (manual) btnRefresh.disabled = true;
    try {
      const res = await fetch(`./data.json?t=${Date.now()}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      lastFetchMs = Date.now();
      if (json && json.encrypted === true) {
        rawEnvelope = json;
        btnLock.classList.remove("hidden");
        const saved = passcodeMem || localStorage.getItem("mc_passcode") || "";
        if (saved) await tryDecrypt(saved, Boolean(localStorage.getItem("mc_passcode")));
        else showLock("");
      } else {
        rawEnvelope = null;
        btnLock.classList.add("hidden");
        lockView.classList.add("hidden");
        appEl.classList.remove("hidden");
        store = json;
        render();
      }
      footEl.textContent = "Yahoo ファイナンス（約20分遅れ）／ 5分ごとに自動更新";
    } catch {
      if (!store && lockView.classList.contains("hidden")) {
        appEl.innerHTML = "";
        appEl.appendChild(el("div", "err", "データの読み込みに失敗しました。少し時間をおいて再読み込みしてください。"));
      } else if (store) {
        footEl.textContent = "自動更新に失敗しました（前回のデータを表示中）";
      }
    } finally {
      if (manual) btnRefresh.disabled = false;
    }
  }

  lockForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!rawEnvelope) return;
    await tryDecrypt(passInput.value.trim(), remChk.checked);
    passInput.value = "";
  });
  btnLock.addEventListener("click", () => {
    passcodeMem = "";
    store = null;
    localStorage.removeItem("mc_passcode");
    appEl.innerHTML = "";
    showLock("");
  });
  btnRefresh.addEventListener("click", () => loadData(true));
  btnJp.addEventListener("click", () => {
    marketKey = "jp"; localStorage.setItem("mc_market", "jp");
    expandedPhaseKey = null; themeState.expandedKey = null; render();
  });
  btnUs.addEventListener("click", () => {
    marketKey = "us"; localStorage.setItem("mc_market", "us");
    expandedPhaseKey = null; themeState.expandedKey = null; render();
  });
  setInterval(() => loadData(false), 5 * 60 * 1000);
  setInterval(() => { if (store && !appEl.classList.contains("hidden")) render(); }, 60 * 1000);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && Date.now() - lastFetchMs >= 5 * 60 * 1000) loadData(false);
  });
  loadData(false);
})();
