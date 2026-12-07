(() => {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const rad = (deg) => (deg * Math.PI) / 180;

  function svgEl(tag, attrs = {}) {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
    return n;
  }

  function renderCircleSvg(m, activeTrailIdx = null) {
    const svg = svgEl("svg", { viewBox: "0 0 360 360", class: "chart", role: "img", "aria-label": "局面の円" });
    const cx = 180, cy = 180, R = 116;

    m.phases.forEach((p) => {
      const a0 = rad(p.angle - 45), a1 = rad(p.angle + 45);
      const x0 = cx + R * Math.cos(a0), y0 = cy - R * Math.sin(a0);
      const x1 = cx + R * Math.cos(a1), y1 = cy - R * Math.sin(a1);
      const isCur = p.key === m.current.key;
      const d = `M ${cx} ${cy} L ${x0.toFixed(1)} ${y0.toFixed(1)} A ${R} ${R} 0 0 0 ${x1.toFixed(1)} ${y1.toFixed(1)} Z`;
      svg.appendChild(svgEl("path", {
        d, fill: p.color, "fill-opacity": isCur ? "0.34" : "0.11",
        stroke: isCur ? p.color : "none", "stroke-width": isCur ? "2" : "0",
      }));
    });

    svg.appendChild(svgEl("circle", { cx, cy, r: R, fill: "none", stroke: "var(--axis)", "stroke-width": "1", "stroke-opacity": "0.5" }));
    svg.appendChild(svgEl("line", { x1: cx - R, y1: cy, x2: cx + R, y2: cy, stroke: "var(--axis)", "stroke-width": "1" }));
    svg.appendChild(svgEl("line", { x1: cx, y1: cy - R, x2: cx, y2: cy + R, stroke: "var(--axis)", "stroke-width": "1" }));

    [
      { x: cx, y: 26, text: "景気 強い" }, { x: cx, y: 344, text: "景気 弱い" },
      { x: 30, y: cy - 6, text: "金利" }, { x: 30, y: cy + 12, text: "低い" },
      { x: 330, y: cy - 6, text: "金利" }, { x: 330, y: cy + 12, text: "高い" },
    ].forEach((a) => {
      const t = svgEl("text", { x: a.x, y: a.y, "text-anchor": "middle", fill: "var(--muted)", "font-size": "14", "font-weight": "600" });
      t.textContent = a.text;
      svg.appendChild(t);
    });

    m.phases.forEach((p) => {
      const lx = cx + 138 * Math.cos(rad(p.angle)), ly = cy - 138 * Math.sin(rad(p.angle)) + 5;
      const isCur = p.key === m.current.key;
      const t = svgEl("text", {
        x: lx.toFixed(1), y: ly.toFixed(1), "text-anchor": "middle",
        fill: isCur ? p.color : "var(--text)", "font-size": isCur ? "18" : "16", "font-weight": isCur ? "800" : "700",
      });
      t.textContent = p.name;
      svg.appendChild(t);
    });

    const sx = (x) => cx + x * R, sy = (y) => cy - y * R;
    if (m.trail && m.trail.length > 0) {
      const pts = m.trail.map((pt) => `${sx(pt.x).toFixed(1)},${sy(pt.y).toFixed(1)}`).join(" ");
      svg.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#94a3b8", "stroke-width": "2.2", "stroke-linecap": "round", "stroke-linejoin": "round" }));
      m.trail.forEach((pt, idx) => {
        if (idx > 0 && (m.trail.length - 1 - idx) % 5 === 0) {
          svg.appendChild(svgEl("circle", { cx: sx(pt.x), cy: sy(pt.y), r: "2.6", fill: "#94a3b8" }));
        }
      });
      const first = m.trail[0];
      svg.appendChild(svgEl("circle", { cx: sx(first.x), cy: sy(first.y), r: "4.5", fill: "var(--dot-bg)", stroke: "#94a3b8", "stroke-width": "2" }));
    }

    if (m.today && m.today.length > 1) {
      const pts = m.today.map((pt) => `${sx(pt.x).toFixed(1)},${sy(pt.y).toFixed(1)}`).join(" ");
      svg.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#f5b301", "stroke-width": "3.2", "stroke-linecap": "round", "stroke-linejoin": "round" }));
    }

    svg.appendChild(svgEl("circle", {
      cx: sx(m.current.x), cy: sy(m.current.y), r: "8.5",
      fill: m.current.color, stroke: "var(--dot-ring)", "stroke-width": "2.5",
    }));

    if (activeTrailIdx !== null && m.trail && activeTrailIdx >= 0 && activeTrailIdx < m.trail.length) {
      const pt = m.trail[activeTrailIdx];
      const px = sx(pt.x), py = sy(pt.y);
      svg.appendChild(svgEl("circle", { cx: px, cy: py, r: "8", fill: "var(--dot-bg)", stroke: "#f5b301", "stroke-width": "3" }));
      const lbl = svgEl("text", {
        x: px + (px > 240 ? -12 : 12), y: py + (py < 60 ? 18 : -10),
        "text-anchor": px > 240 ? "end" : "start",
        fill: "var(--text)", "font-size": "14", "font-weight": "800",
      });
      lbl.textContent = pt.t;
      svg.appendChild(lbl);
    }
    return svg;
  }

  function renderZoomSvg(m) {
    const svg = svgEl("svg", { viewBox: "0 0 340 230", class: "chart", role: "img", "aria-label": "今日の動きの拡大図" });
    const cx = 180, cy = 104, half = 76;
    const px = (m.prev?.rx ?? 0) * 100, py = (m.prev?.ry ?? 0) * 100;
    const rawPts = [{ x: px, y: py, t: "前日" }, ...(m.today || []).map((pt) => ({ x: pt.rx * 100, y: pt.ry * 100, t: pt.t }))];

    let maxD = 0.2;
    rawPts.forEach((pt) => { maxD = Math.max(maxD, Math.abs(pt.x - px), Math.abs(pt.y - py)); });
    const span = maxD * 1.3;
    const mapX = (vx) => cx + ((vx - px) / span) * half;
    const mapY = (vy) => cy - ((vy - py) / span) * half;

    svg.appendChild(svgEl("line", { x1: cx - half, y1: cy, x2: cx + half, y2: cy, stroke: "var(--axis)", "stroke-width": "1", "stroke-dasharray": "4 4" }));
    svg.appendChild(svgEl("line", { x1: cx, y1: cy - half, x2: cx, y2: cy + half, stroke: "var(--axis)", "stroke-width": "1", "stroke-dasharray": "4 4" }));

    if (rawPts.length > 1) {
      const pts = rawPts.map((pt) => `${mapX(pt.x).toFixed(1)},${mapY(pt.y).toFixed(1)}`).join(" ");
      svg.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#f5b301", "stroke-width": "2.8", "stroke-linecap": "round", "stroke-linejoin": "round" }));
    }

    svg.appendChild(svgEl("circle", { cx, cy, r: "5", fill: "var(--dot-bg)", stroke: "var(--axis)", "stroke-width": "2" }));
    const prevLab = svgEl("text", { x: cx - 8, y: cy - 10, "text-anchor": "end", fill: "var(--muted)", "font-size": "14", "font-weight": "600" });
    prevLab.textContent = "前日";
    svg.appendChild(prevLab);

    if (rawPts.length > 1) {
      const start = rawPts[1], last = rawPts[rawPts.length - 1];
      const x1 = mapX(start.x), y1 = mapY(start.y), x2 = mapX(last.x), y2 = mapY(last.y);
      const near = Math.hypot(x2 - x1, y2 - y1) < 42;
      const lastUp = y2 <= y1;
      if (m.has_intraday && rawPts.length > 2) {
        svg.appendChild(svgEl("circle", { cx: x1, cy: y1, r: "4", fill: "#f5b301" }));
        const dy1 = near ? (lastUp ? 19 : -11) : 17;
        const t1 = svgEl("text", { x: x1 + (x1 > 245 ? -6 : 6), y: y1 + dy1, "text-anchor": x1 > 245 ? "end" : "start", fill: "var(--muted)", "font-size": "14" });
        t1.textContent = start.t;
        svg.appendChild(t1);
      }
      svg.appendChild(svgEl("circle", { cx: x2, cy: y2, r: "6.5", fill: "#f5b301", stroke: "var(--dot-ring)", "stroke-width": "1.8" }));
      const dy2 = near ? (lastUp ? -11 : 20) : -10;
      const t2 = svgEl("text", { x: x2 + (x2 > 245 ? -8 : 8), y: y2 + dy2, "text-anchor": x2 > 245 ? "end" : "start", fill: "var(--text)", "font-size": "14", "font-weight": "700" });
      t2.textContent = last.t;
      svg.appendChild(t2);
    }

    const axX = svgEl("text", { x: cx, y: 216, "text-anchor": "middle", fill: "var(--muted)", "font-size": "14", "font-weight": "600" });
    axX.textContent = "金利 →";
    svg.appendChild(axX);
    [{ y: cy - 6, text: "景気" }, { y: cy + 12, text: "↑" }].forEach((a) => {
      const t = svgEl("text", { x: 24, y: a.y, "text-anchor": "middle", fill: "var(--muted)", "font-size": "14", "font-weight": "600" });
      t.textContent = a.text;
      svg.appendChild(t);
    });
    return svg;
  }

  function renderSparklineSvg(bars, accentColor) {
    const svg = svgEl("svg", { viewBox: "0 0 84 26", class: "spark", role: "img", "aria-label": "直近10日の売買代金" });
    const list = Array.isArray(bars) && bars.length ? bars.slice(-10) : [];
    list.forEach((v, idx) => {
      const h = Math.max(2, Math.round((Number(v || 0) / 100) * 22));
      const isLast = idx === list.length - 1;
      svg.appendChild(svgEl("rect", {
        x: (idx * 8.4).toFixed(1),
        y: 24 - h,
        width: "6",
        height: h,
        rx: "1.5",
        fill: isLast ? (accentColor || "#f59e0b") : "var(--axis)",
        "fill-opacity": isLast ? "1" : "0.45",
      }));
    });
    return svg;
  }

  window.MarketCycleCharts = { renderCircleSvg, renderZoomSvg, renderSparklineSvg };
})();
