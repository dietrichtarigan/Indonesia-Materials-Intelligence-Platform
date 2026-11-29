"use strict";
// Small dependency-free SVG charts (same approach as SpinBase / FinBase). Colours come from CSS tokens.
(function () {
const NS = "http://www.w3.org/2000/svg";
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const fmt = (n) => n == null ? "–" : Math.abs(n) >= 1e4 ? (n / 1000).toFixed(0) + "k" : Math.abs(n) >= 1e3 ? (n / 1000).toFixed(1) + "k"
  : String(Math.round(n * 100) / 100);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function el(tag, attrs = {}, parent) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}
function svg(host, w, h) { host.innerHTML = ""; return el("svg", { viewBox: `0 0 ${w} ${h}`, role: "img" }, host); }
function tip(html, ev) {
  const t = document.getElementById("tip"); if (!html) { t.classList.add("hidden"); return; }
  t.innerHTML = html; t.classList.remove("hidden");
  t.style.left = Math.min(ev.clientX + 14, innerWidth - t.offsetWidth - 8) + "px";
  t.style.top = Math.min(ev.clientY + 14, innerHeight - t.offsetHeight - 8) + "px";
}
function niceMax(v) { if (v <= 0) return 1; const p = 10 ** Math.floor(Math.log10(v)); return Math.ceil(v / p) * p; }
function hover(node, html) { node.onmousemove = (e) => tip(html, e); node.onmouseleave = () => tip(null); }

// Bars per year (one series) with the year in progress drawn hollow.
function yearBars(host, perYear, { from = 2005, label = "works", partialYear } = {}) {
  const ys = Object.keys(perYear || {}).map(Number).filter((y) => y >= from).sort((a, b) => a - b);
  if (!ys.length) { host.innerHTML = `<p class="muted pad">No data yet.</p>`; return; }
  const W = 640, H = 240, L = 42, R = 10, T = 12, B = 26, n = ys.length;
  const max = niceMax(Math.max(...ys.map((y) => perYear[y])));
  const s = svg(host, W, H), bw = (W - L - R) / n, g = el("g", { class: "grid" }, s), ax = el("g", { class: "axis" }, s);
  for (let i = 0; i <= 4; i++) {
    const v = (max / 4) * i, y = T + (H - T - B) * (1 - v / max);
    el("line", { x1: L, x2: W - R, y1: y, y2: y }, g);
    el("text", { x: L - 6, y: y + 3, "text-anchor": "end" }, ax).textContent = fmt(v);
  }
  ys.forEach((yr, i) => {
    const v = perYear[yr], h = (H - T - B) * (v / max), x = L + i * bw + 1, part = yr === partialYear;
    el("rect", { x, y: H - B - h, width: Math.max(bw - 2, 1), height: Math.max(h, .5), rx: 2,
      fill: part ? "none" : css("--series-1"), stroke: css("--series-1"), "stroke-dasharray": part ? "3 2" : "" }, s);
    hover(el("rect", { x: L + i * bw, y: T, width: bw, height: H - T - B, fill: "transparent" }, s),
      `<b>${yr}</b><br>${fmt(v)} ${label}${part ? "<br><i>year in progress</i>" : ""}`);
    if (yr % 5 === 0 || i === n - 1) el("text", { x: L + i * bw + bw / 2, y: H - 8, "text-anchor": "middle" }, ax).textContent = yr;
  });
}

// Horizontal bars: rows = [{label, value, sub, color}]
function hbars(host, rows, { unit = "", max } = {}) {
  if (!rows.length) { host.innerHTML = `<p class="muted pad">No data yet.</p>`; return; }
  const W = 640, rowH = 24, L = 190, R = 70, T = 6, H = T + rows.length * rowH + 4;
  const mx = max || niceMax(Math.max(...rows.map((r) => r.value)));
  const s = svg(host, W, H);
  rows.forEach((r, i) => {
    const y = T + i * rowH, w = (W - L - R) * (r.value / mx);
    el("text", { x: L - 8, y: y + 15, "text-anchor": "end", class: "lbl-ink" }, s).textContent = r.label;
    el("rect", { x: L, y: y + 5, width: Math.max(w, 1), height: 13, rx: 2, fill: r.color || css("--series-1") }, s);
    el("text", { x: L + w + 8, y: y + 15, class: "lbl" }, s).textContent = r.text ?? (fmt(r.value) + unit);
    hover(el("rect", { x: 0, y, width: W, height: rowH, fill: "transparent" }, s), `<b>${esc(r.label)}</b><br>${r.sub || fmt(r.value) + unit}`);
  });
}

// Scatter: x = energy above hull, y = band gap; points coloured by source.
function scatter(host, pts, { xl = "", yl = "", colors = {} } = {}) {
  const ok = pts.filter((p) => p.x != null && p.y != null);
  if (!ok.length) { host.innerHTML = `<p class="muted pad">No records with both values.</p>`; return; }
  const W = 640, H = 260, L = 46, R = 14, T = 12, B = 34;
  const xmax = niceMax(Math.max(...ok.map((p) => p.x), .05)), ymax = niceMax(Math.max(...ok.map((p) => p.y), .5));
  const X = (v) => L + (W - L - R) * Math.min(v / xmax, 1), Y = (v) => T + (H - T - B) * (1 - v / ymax);
  const s = svg(host, W, H), g = el("g", { class: "grid" }, s), ax = el("g", { class: "axis" }, s);
  for (let i = 0; i <= 4; i++) {
    const vx = (xmax / 4) * i, vy = (ymax / 4) * i;
    el("line", { x1: X(vx), x2: X(vx), y1: T, y2: H - B }, g); el("line", { x1: L, x2: W - R, y1: Y(vy), y2: Y(vy) }, g);
    el("text", { x: X(vx), y: H - B + 14, "text-anchor": "middle" }, ax).textContent = fmt(vx);
    el("text", { x: L - 6, y: Y(vy) + 3, "text-anchor": "end" }, ax).textContent = fmt(vy);
  }
  el("text", { x: (L + W - R) / 2, y: H - 4, "text-anchor": "middle", class: "lbl" }, s).textContent = xl;
  el("text", { x: 12, y: (T + H - B) / 2, transform: `rotate(-90 12 ${(T + H - B) / 2})`, "text-anchor": "middle", class: "lbl" }, s).textContent = yl;
  ok.forEach((p) => {
    const c = el("circle", { cx: X(p.x), cy: Y(p.y), r: 5, fill: colors[p.group] || css("--series-1"), "fill-opacity": .85,
      stroke: css("--panel"), "stroke-width": 1.5 }, s);
    hover(c, p.html);
  });
}

// Two-series line (share over years).
function line(host, perYear, { from = 2005, label = "", pct = false } = {}) {
  const ys = Object.keys(perYear || {}).map(Number).filter((y) => y >= from).sort((a, b) => a - b);
  if (ys.length < 2) { host.innerHTML = `<p class="muted pad">No data yet.</p>`; return; }
  const W = 640, H = 240, L = 46, R = 12, T = 12, B = 26;
  const mx = niceMax(Math.max(...ys.map((y) => perYear[y])) * (pct ? 100 : 1)) / (pct ? 100 : 1) || 1;
  const X = (i) => L + (W - L - R) * (i / (ys.length - 1)), Y = (v) => T + (H - T - B) * (1 - v / mx);
  const s = svg(host, W, H), g = el("g", { class: "grid" }, s), ax = el("g", { class: "axis" }, s);
  for (let i = 0; i <= 4; i++) { const v = (mx / 4) * i; el("line", { x1: L, x2: W - R, y1: Y(v), y2: Y(v) }, g);
    el("text", { x: L - 6, y: Y(v) + 3, "text-anchor": "end" }, ax).textContent = pct ? (v * 100).toFixed(1) + "%" : fmt(v); }
  el("polyline", { points: ys.map((y, i) => `${X(i)},${Y(perYear[y])}`).join(" "), fill: "none", stroke: css("--series-2"),
    "stroke-width": 2, "stroke-linejoin": "round" }, s);
  ys.forEach((y, i) => {
    if (y % 5 === 0 || i === ys.length - 1) el("text", { x: X(i), y: H - 8, "text-anchor": "middle" }, ax).textContent = y;
    const c = el("circle", { cx: X(i), cy: Y(perYear[y]), r: 3, fill: css("--series-2") }, s);
    hover(el("rect", { x: X(i) - 8, y: T, width: 16, height: H - T - B, fill: "transparent" }, s),
      `<b>${y}</b><br>${pct ? (perYear[y] * 100).toFixed(2) + "%" : fmt(perYear[y])} ${label}`);
  });
}

function spark(perYear, from = 2010) {
  const ys = Object.keys(perYear || {}).map(Number).filter((y) => y >= from).sort((a, b) => a - b);
  if (ys.length < 2) return "";
  const W = 110, H = 26, max = Math.max(...ys.map((y) => perYear[y]), 1);
  const pts = ys.map((y, i) => `${(i / (ys.length - 1)) * (W - 4) + 2},${H - 3 - (perYear[y] / max) * (H - 6)}`).join(" ");
  return `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="${css("--series-1")}" stroke-width="2" stroke-linejoin="round"/></svg>`;
}

window.Charts = { yearBars, hbars, scatter, line, spark, tip, css, fmt, esc, el, svg };
})();
