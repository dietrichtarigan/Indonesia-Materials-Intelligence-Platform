"use strict";
const $ = (s) => document.querySelector(s);
const C = window.Charts, esc = C.esc, fmt = C.fmt, css = C.css;
const NOW_YEAR = new Date().getFullYear(), FULL_YEAR = NOW_YEAR - 1;

async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (_) {} throw new Error(m); }
  return r.json();
}
const num = (v, d = 2) => v == null ? `<span class="muted">–</span>` : (+v).toFixed(d);
const int = (v) => v == null ? `<span class="muted">–</span>` : (+v).toLocaleString();
const ev = (t, label) => `<span class="ev ${esc(t)}">${esc(label || String(t).replace(/_/g, " "))}</span>`;
const st = (t) => `<span class="st ${esc(t)}">${esc(String(t || "not_assessed").replace(/_/g, " "))}</span>`;
const SLICES = { "": "ALL", sn: "TIN (Sn)", nico: "NICKEL–COBALT", frontier: "FRONTIER" };
const EVC = () => ({ geological_record: css("--ev-geo"), curated: css("--ev-geo"), computational: css("--ev-comp"),
  experimental: css("--ev-exp"), device_demo: css("--ev-dev"), industrial: css("--ev-dev"), verified: css("--ev-dev"),
  literature_signal: css("--ev-lit"), hypothesis: css("--ev-hyp"), candidate: css("--ev-hyp") });
function seg(host, opts, cur, onPick) {
  host.innerHTML = Object.entries(opts).map(([k, v]) => `<button data-k="${k}" class="${k === cur ? "on" : ""}">${v}</button>`).join("");
  host.querySelectorAll("button").forEach((b) => b.onclick = () => {
    host.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b)); onPick(b.dataset.k); });
}
function table(cols, rows, { click } = {}) {
  if (!rows.length) return `<p class="pad muted">Nothing here yet.</p>`;
  return `<table class="t"><thead><tr>${cols.map((c) => `<th class="${c.num ? "num" : ""}">${c.h}</th>`).join("")}</tr></thead><tbody>` +
    rows.map((r, i) => `<tr class="${click ? "click" : ""}" data-i="${i}">${cols.map((c) => `<td class="${c.num ? "num" : ""}">${c.f(r)}</td>`).join("")}</tr>`).join("") +
    `</tbody></table>`;
}
function bindRows(host, rows, fn) { host.querySelectorAll("tr[data-i]").forEach((tr) => tr.onclick = () => fn(rows[+tr.dataset.i])); }
const doiLink = (p) => p.doi ? `https://doi.org/${encodeURI(p.doi)}` : p.openalex_id || p.source_id ? `https://openalex.org/${encodeURIComponent(p.openalex_id || p.source_id)}` : "";

// ------------------------------------------------------------------ shell
const VIEWS = [
  ["overview", "Overview", "Executive summary"], ["geology", "Geology", "Deposits & resources"],
  ["chain", "Value Chain", "Knowledge graph"], ["materials", "Materials", "Crystal & DFT records"],
  ["feasibility", "Feasibility", "Domestic chain & gaps"], ["research", "Research", "Trends & Indonesia"],
  ["evidence", "Evidence", "Review queue"], ["sources", "Sources", "Provenance"],
];
$("#nav").innerHTML = VIEWS.map(([id, t, s], i) =>
  `<button data-view="${id}"><span class="n">${String(i + 1).padStart(2, "0")}</span><span class="t">${t}</span><span class="s">${s}</span></button>`).join("");
const loaded = new Set();
function show(view) {
  if (!VIEWS.some(([id]) => id === view)) view = "overview";
  document.querySelectorAll("#nav button").forEach((b) => b.classList.toggle("on", b.dataset.view === view));
  document.querySelectorAll("main > section").forEach((s) => s.classList.toggle("hidden", s.dataset.view !== view));
  history.replaceState(null, "", "#" + view.split(":")[0]);
  scrollTo(0, 0);
  if (!loaded.has(view)) { loaded.add(view); (LOAD[view] || (() => {}))(); }
  if (view === "geology" && MAP) setTimeout(() => MAP.resize(), 30);
}
document.querySelectorAll("#nav button").forEach((b) => b.onclick = () => show(b.dataset.view));
addEventListener("hashchange", () => show(location.hash.slice(1)));

let O = null;
async function boot() {
  O = await api("/api/overview");
  const k = O.kpis;
  $("#kpis").innerHTML = [[k.deposits, "Deposits"], [k.materials, "Materials"], [k.dft_records.toLocaleString(), "DFT records"],
    [k.evidence_pending, "To review"]].map(([v, l]) => `<div class="kpi"><b>${esc(v)}</b><span>${l}</span></div>`).join("");
  $("#sbRec").textContent = k.dft_records.toLocaleString(); $("#sbPub").textContent = k.publications.toLocaleString();
  $("#sbPend").textContent = k.evidence_pending.toLocaleString(); $("#sbVer").textContent = "v" + O.version;
  show((location.hash || "#overview").slice(1));
}

// ------------------------------------------------------------------ 01 overview
function chainBlock(stages) {
  const by = {};
  stages.forEach((s) => (by[s.element] = by[s.element] || []).push(s));
  const order = ["ore", "concentrate", "refined_precursor", "crystal", "functional_properties", "device"];
  const lab = { ore: "Ore", concentrate: "Concentrate", refined_precursor: "Precursor", crystal: "Crystal", functional_properties: "Properties", device: "Device" };
  return Object.entries(by).map(([el, ss]) => {
    const m = Object.fromEntries(ss.map((s) => [s.stage, s]));
    return `<div class="chain-el"><h4>${esc(el)}</h4><div class="chain">${order.map((o) => {
      const s = m[o] || { status: "not_assessed", note: "" };
      return `<div class="${s.status}" title="${esc(s.note)}"><div class="lab">${lab[o]}</div>${st(s.status)}</div>`; }).join("")}</div></div>`;
  }).join("");
}
function loadOverview() {
  const k = O.kpis;
  $("#ovKpis").innerHTML = [[k.deposits, "deposit districts"], [`${k.resources_imported}<span class="muted"> / ${k.resources_imported + k.resources_pending}</span>`, "resource rows imported"],
    [k.elements_domestic, "elements with a domestic record"], [k.materials, "target materials"], [k.dft_records.toLocaleString(), "DFT records (3 databases)"],
    [k.links, "value-chain links"], [k.publications, "papers stored"], [`${k.evidence_verified}<span class="muted"> / ${k.evidence_verified + k.evidence_pending}</span>`, "assertions verified"]]
    .map(([v, l]) => `<div><b>${v}</b><span>${l}</span></div>`).join("");
  $("#ovChainSn").innerHTML = chainBlock(O.stages.filter((s) => s.slice === "sn"));
  $("#ovChainNi").innerHTML = chainBlock(O.stages.filter((s) => s.slice === "nico"));
  const evc = EVC(), names = { geological_record: "Geological record", hypothesis: "Hypothesis (no evidence yet)", literature_signal: "Papers exist (global)",
    experimental: "Verified · experimental", device_demo: "Verified · device", computational: "Verified · computational", industrial: "Verified · industrial" };
  C.hbars($("#ovEvidence"), Object.entries(O.edge_evidence).sort((a, b) => b[1] - a[1])
    .map(([t, n]) => ({ label: names[t] || t, value: n, color: evc[t], sub: `${n} links` })));
  $("#ovRuns").innerHTML = table([{ h: "PIPELINE", f: (r) => esc(r.pipeline) }, { h: "STARTED", f: (r) => esc((r.started_at || "").replace("T", " ").slice(0, 16)) },
    { h: "STATUS", f: (r) => st(r.status === "ok" ? "evidence_found" : r.status === "running" ? "partial" : "no_evidence").replace(/>[^<]+</, `>${esc(r.status)}<`) },
    { h: "N", num: 1, f: (r) => int(r.n_records) }], O.ingest);
}

// ------------------------------------------------------------------ 02 geology
let MAP = null, GEO = null;
const SLICE_COLOR = () => ({ sn: css("--series-1"), nico: css("--series-2"), frontier: css("--ev-comp") });
async function loadGeology() {
  GEO = await api("/api/deposits");
  const draw = (sl) => {
    const deps = GEO.deposits.filter((d) => !sl || d.slice === sl);
    $("#geoMeta").textContent = `${deps.length} districts · ${deps.reduce((a, d) => a + d.resources.length, 0)} resource rows`;
    $("#resTable").innerHTML = table([
      { h: "DEPOSIT", f: (r) => esc(r.dep) }, { h: "COMMODITY", f: (r) => esc(r.commodity) }, { h: "CATEGORY", f: (r) => esc(r.category) },
      { h: "BASIS", f: (r) => esc(r.basis.replace("_", " ")) }, { h: "QUANTITY", num: 1, f: (r) => r.quantity == null ? `<span class="muted">–</span>` : `${fmt(r.quantity)} ${esc(r.quantity_unit)}` },
      { h: "GRADE", num: 1, f: (r) => r.grade == null ? `<span class="muted">–</span>` : `${r.grade} ${esc(r.grade_unit)}` },
      { h: "STATUS", f: (r) => st(r.status === "pending_import" ? "not_assessed" : "evidence_found").replace(/>[^<]+</, `>${esc(r.status.replace("_", " "))}<`) },
      { h: "FILL FROM", f: (r) => `<span class="small muted">${esc(r.source_ref)}</span>` }],
      deps.flatMap((d) => d.resources.map((r) => ({ ...r, dep: d.name.split(" (")[0], d }))), { click: 1 });
    bindRows($("#resTable"), deps.flatMap((d) => d.resources.map(() => d)), pickDeposit);
    if (MAP && MAP.getSource("dep")) MAP.getSource("dep").setData(geojson(deps));
  };
  $("#elTable").innerHTML = table([{ h: "EL", f: (e) => `<b>${esc(e.symbol)}</b>` }, { h: "NAME", f: (e) => esc(e.name) },
    { h: "SUPPLY EVIDENCE", f: (e) => st(e.supply_status) }, { h: "NOTE", f: (e) => `<span class="small">${esc(e.supply_note)}</span>` },
    { h: "SOURCE", f: (e) => `<span class="small muted">${esc(e.supply_source || "")}</span>` }], GEO.elements);
  seg($("#geoSeg"), { "": "ALL", sn: "TIN", nico: "NICKEL–COBALT" }, "", draw);
  initMap(); draw("");
}
const geojson = (deps) => ({ type: "FeatureCollection", features: deps.map((d) => ({ type: "Feature", id: d.id,
  geometry: { type: "Point", coordinates: [d.lon, d.lat] }, properties: { id: d.id, name: d.name, slice: d.slice } })) });
function initMap() {
  if (!window.maplibregl) { mapFallback(); return; }
  try {
    MAP = new maplibregl.Map({ container: "map", style: "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
      center: [117.5, -2.3], zoom: 3.75, attributionControl: { compact: true } });
  } catch (_) { mapFallback(); return; }
  MAP.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
  MAP.on("load", () => {
    const sc = SLICE_COLOR();
    MAP.addSource("dep", { type: "geojson", data: geojson(GEO.deposits) });
    MAP.addLayer({ id: "dep-halo", type: "circle", source: "dep", paint: { "circle-radius": 13, "circle-color": ["match", ["get", "slice"], "sn", sc.sn, sc.nico], "circle-opacity": .18 } });
    MAP.addLayer({ id: "dep", type: "circle", source: "dep", paint: { "circle-radius": 6, "circle-color": ["match", ["get", "slice"], "sn", sc.sn, sc.nico],
      "circle-stroke-color": "#121310", "circle-stroke-width": 1.5 } });
    MAP.addLayer({ id: "dep-l", type: "symbol", source: "dep", layout: { "text-field": ["get", "name"], "text-size": 10.5, "text-offset": [0, 1.3], "text-anchor": "top",
      "text-font": ["Open Sans Regular"] }, paint: { "text-color": "#e8e3d8b0", "text-halo-color": "#121310", "text-halo-width": 1.2 } });
    MAP.on("click", "dep", (e) => pickDeposit(GEO.deposits.find((d) => d.id === e.features[0].properties.id)));
    MAP.on("mouseenter", "dep", () => MAP.getCanvas().style.cursor = "pointer");
    MAP.on("mouseleave", "dep", () => MAP.getCanvas().style.cursor = "");
  });
  MAP.on("error", () => {});
}
function mapFallback() {  // offline: plain lon/lat plot
  const host = $("#map"), W = 640, H = 360, X = (lon) => (lon - 94) / (142 - 94) * W, Y = (lat) => (7 - lat) / (7 + 11.5) * H;
  const s = C.svg(host, W, H), sc = SLICE_COLOR();
  GEO.deposits.forEach((d) => { const c = C.el("circle", { cx: X(d.lon), cy: Y(d.lat), r: 6, fill: sc[d.slice], style: "cursor:pointer" }, s);
    c.onclick = () => pickDeposit(d); C.el("text", { x: X(d.lon) + 9, y: Y(d.lat) + 4, class: "lbl" }, s).textContent = d.name.split(" ")[0]; });
}
function pickDeposit(d) {
  if (!d) return;
  $("#depName").textContent = d.name; $("#depTag").textContent = SLICES[d.slice];
  $("#depDetail").classList.remove("muted");
  $("#depDetail").innerHTML = `<p style="margin-top:0">${esc(d.deposit_type)}</p>
    <p class="small muted">${esc(d.province)} · ${d.lat.toFixed(2)}, ${d.lon.toFixed(2)} · ${esc(d.location_precision)}</p>
    <p>${d.commodities.map((c) => `<span class="pill">${esc(c)}</span>`).join("")}</p>
    <p class="small">${d.minerals.map((m) => `<span class="pill copper">${esc(m.replace("MIN-", "").toLowerCase())}</span>`).join("")}</p>
    ${d.notes ? `<p class="small">${esc(d.notes)}</p>` : ""}
    <p class="small">${ev("geological_record")} source: ${esc(d.source)} · ${d.resources.length} resource rows, ${d.resources.filter((r) => r.status === "pending_import").length} pending import</p>
    <p><button class="btn ghost" onclick="location.hash='chain'">Follow in value chain →</button></p>`;
  if (MAP) MAP.flyTo({ center: [d.lon, d.lat], zoom: 6, speed: 1.4 });
}

// ------------------------------------------------------------------ 03 value chain
let G = null, SEL = null;
async function loadChain() {
  seg($("#vcSeg"), SLICES, "sn", (k) => drawChain(k));
  drawChain("sn");
}
async function drawChain(sl) {
  G = await api("/api/graph" + (sl ? `?slice=${sl}` : "")); SEL = null;
  const evc = EVC(), W = 1240, colW = W / 6, nodeW = 168, nodeH = 34, gapY = 10, T = 34;
  const byLayer = G.layers.map((_, i) => G.nodes.filter((n) => n.layer === i));
  const pos = {};
  // order each column by the mean position of its parents (one barycentre pass keeps crossings down)
  byLayer.forEach((col, li) => {
    if (li > 0) col.forEach((n) => { const ps = G.edges.filter((e) => e.dst === n.id && pos[e.src]).map((e) => pos[e.src].y);
      n._b = ps.length ? ps.reduce((a, b) => a + b, 0) / ps.length : 1e9; });
    if (li > 0) col.sort((a, b) => a._b - b._b);
    col.forEach((n, i) => pos[n.id] = { x: li * colW + (colW - nodeW) / 2, y: T + i * (nodeH + gapY) });
  });
  const H = T + Math.max(...byLayer.map((c) => c.length)) * (nodeH + gapY) + 10;
  const s = C.svg($("#vc"), W, H);
  ["DEPOSIT", "MINERAL", "ELEMENT", "PRECURSOR", "MATERIAL", "APPLICATION"].forEach((h, i) =>
    C.el("text", { x: i * colW + colW / 2, y: 16, "text-anchor": "middle", class: "vc-head" }, s).textContent = h);
  const eg = C.el("g", {}, s), ng = C.el("g", {}, s);
  const maxW = Math.max(1, ...G.edges.map((e) => e.works || 0));
  G.edges.forEach((e) => {
    const a = pos[e.src], b = pos[e.dst]; if (!a || !b) return;
    const x1 = a.x + nodeW, y1 = a.y + nodeH / 2, x2 = b.x, y2 = b.y + nodeH / 2, mx = (x1 + x2) / 2;
    const key = e.status === "verified" ? "verified" : e.status === "curated" ? "curated" : e.status === "literature_signal" ? "literature_signal" : "candidate";
    const w = e.rel === "used_in" && e.works ? 1 + 5 * Math.sqrt(e.works / maxW) : 1.3;
    const p = C.el("path", { d: `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`, class: "vc-edge", stroke: evc[key], "stroke-width": w,
      "stroke-opacity": .75, "stroke-dasharray": key === "candidate" ? "4 3" : "" }, eg);
    p.dataset.s = e.src; p.dataset.d = e.dst;
    const lab = G.nodes.find((n) => n.id === e.src)?.label + " → " + G.nodes.find((n) => n.id === e.dst)?.label;
    p.onmousemove = (ev2) => C.tip(`<b>${esc(lab)}</b><br>${esc(e.rel.replace("_", " "))} · ${esc(e.status.replace("_", " "))}${e.works != null ? `<br>${e.works.toLocaleString()} papers worldwide` : ""}${e.note ? `<br><i>${esc(e.note)}</i>` : ""}`, ev2);
    p.onmouseleave = () => C.tip(null);
  });
  G.nodes.forEach((n) => {
    const p = pos[n.id], g = C.el("g", { class: "vc-node", transform: `translate(${p.x},${p.y})`, tabindex: 0 }, ng);
    g.dataset.id = n.id;
    C.el("rect", { width: nodeW, height: nodeH, rx: 3 }, g);
    if (n.status) C.el("rect", { width: 3, height: nodeH, fill: n.status.includes("domestic") || n.status === "partial" || n.status === "evidence_found" ? css("--ok")
      : n.status === "needs_verification" ? css("--bad") : css("--line-strong") }, g);
    C.el("text", { x: 10, y: 14 }, g).textContent = n.label.length > 24 ? n.label.slice(0, 23) + "…" : n.label;
    C.el("text", { x: 10, y: 27, class: "sub" }, g).textContent = (n.sub || "").length > 28 ? n.sub.slice(0, 27) + "…" : n.sub || "";
    g.onclick = () => pickNode(n.id); g.onkeydown = (k) => { if (k.key === "Enter") pickNode(n.id); };
  });
  const cnt = (s2) => G.edges.filter((e) => e.status === s2).length;
  $("#vcMeta").textContent = `${G.nodes.length} nodes · ${G.edges.length} links · ${cnt("literature_signal")} with papers · ${cnt("verified")} verified · ${cnt("candidate")} hypothesis only`;
}
function reach(id) {
  const keep = new Set([id]);
  const walk = (dir) => { let frontier = [id]; while (frontier.length) { const nx = [];
    G.edges.forEach((e) => { const [f, t] = dir ? [e.src, e.dst] : [e.dst, e.src]; if (frontier.includes(f) && !keep.has(t)) { keep.add(t); nx.push(t); } });
    frontier = nx; } };
  walk(true); walk(false); return keep;
}
function pickNode(id) {
  if (SEL === id) { SEL = null; document.querySelectorAll(".vc-node,.vc-edge").forEach((x) => x.classList.remove("dim", "on")); return; }
  SEL = id; const keep = reach(id);
  document.querySelectorAll(".vc-node").forEach((g) => { g.classList.toggle("dim", !keep.has(g.dataset.id)); g.classList.toggle("on", g.dataset.id === id); });
  document.querySelectorAll(".vc-edge").forEach((p) => p.classList.toggle("dim", !(keep.has(p.dataset.s) && keep.has(p.dataset.d))));
  const n = G.nodes.find((x) => x.id === id), lab = (i) => G.nodes.find((x) => x.id === i)?.label || i;
  $("#vcSel").textContent = n.label; $("#vcSelTag").textContent = n.type.toUpperCase();
  const ins = G.edges.filter((e) => e.dst === id), outs = G.edges.filter((e) => e.src === id);
  const li = (e, other) => `<div class="card">${esc(lab(other))} <span class="muted small">${esc(e.rel.replace("_", " "))}</span>
    ${ev(e.status === "candidate" ? "hypothesis" : e.status, e.status.replace("_", " "))}${e.works != null ? ` <span class="small muted">${e.works.toLocaleString()} papers</span>` : ""}
    ${e.note ? `<div class="small muted">${esc(e.note)}</div>` : ""}</div>`;
  $("#vcDetail").classList.remove("muted");
  $("#vcDetail").innerHTML = `<p class="small muted" style="margin-top:0">${esc(n.sub || "")}${n.status ? " · " + st(n.status) : ""}</p>
    <div class="grid2"><div><div class="ws-label">FROM (${ins.length})</div>${ins.map((e) => li(e, e.src)).join("") || `<p class="muted small">–</p>`}</div>
    <div><div class="ws-label">TO (${outs.length})</div>${outs.map((e) => li(e, e.dst)).join("") || `<p class="muted small">–</p>`}</div></div>
    ${n.type === "material" ? `<p><button class="btn ghost" onclick="openMaterial('${n.id}')">Materials record →</button>
      <button class="btn ghost" onclick="openFeas('${n.id}')">Feasibility →</button></p>` : ""}`;
}

// ------------------------------------------------------------------ 04 materials
let MATS = null;
async function loadMaterials(pick) {
  MATS = MATS || await api("/api/materials");
  $("#matList").innerHTML = MATS.map((m) => `<button class="mat-item" data-id="${m.id}"><b>${esc(m.formula)}</b> <span class="muted small" style="display:inline">${esc(SLICES[m.slice])}</span>
    <span class="small muted">${esc(m.family)} · ${m.records} records · ${m.polymorphs} space groups</span></button>`).join("");
  $("#matList").querySelectorAll(".mat-item").forEach((b) => b.onclick = () => pickMaterial(b.dataset.id));
  pickMaterial(pick || MATS[0].id);
}
async function pickMaterial(id) {
  $("#matList").querySelectorAll(".mat-item").forEach((b) => b.classList.toggle("on", b.dataset.id === id));
  const d = await api(`/api/materials/${id}`), m = d.material, R = d.records;
  $("#matName").textContent = `${m.formula} — ${m.name}`; $("#matTag").textContent = m.id;
  const srcs = [...new Set(R.map((r) => r.source))];
  const onHull = R.filter((r) => r.e_above_hull_ev_atom != null && r.e_above_hull_ev_atom <= 0.001);
  $("#matHead").innerHTML = [[R.length, "records"], [new Set(R.map((r) => r.space_group).filter(Boolean)).size, "distinct space groups"],
    [onHull.length, "on the computed hull"], [srcs.length, "databases"], [m.dimensionality, "dimensionality"]]
    .map(([v, l]) => `<div><b>${esc(v)}</b><span>${l}</span></div>`).join("") +
    (m.notes ? `<div style="grid-column:1/-1;border-top:1px solid var(--line)"><span>${esc(m.notes)}</span></div>` : "");
  const cols = { jarvis: css("--series-1"), materials_project: css("--series-2"), oqmd: css("--ev-comp") };
  C.scatter($("#chMat"), R.map((r) => ({ x: r.e_above_hull_ev_atom, y: r.band_gap_ev, group: r.source,
    html: `<b>${esc(r.source)} ${esc(r.external_id)}</b><br>${esc(r.space_group || "space group –")} · ${esc(r.dimensionality || "")}<br>gap ${num(r.band_gap_ev)} eV (${esc(r.band_gap_method || "–")})<br>E<sub>hull</sub> ${num(r.e_above_hull_ev_atom, 3)} eV/atom` })),
    { xl: "energy above hull (eV/atom)", yl: "band gap (eV)", colors: cols });
  $("#chMat").insertAdjacentHTML("beforeend", `<div class="legend">${Object.entries(cols).map(([k, c]) => `<span class="ev" style="--c:${c}">${k.replace("_", " ")}</span>`).join("")}
    <span class="muted small">MP via OPTIMADE has no band gap (add MP_API_KEY for the native API)</span></div>`);
  $("#matRecs").innerHTML = table([
    { h: "SOURCE", f: (r) => `<a href="${esc(r.source_url)}" target="_blank" rel="noopener">${esc(r.source.replace("_", " "))} · ${esc(r.external_id)}</a>` },
    { h: "SPACE GROUP", f: (r) => r.space_group ? `${esc(r.space_group)}${r.space_group_number ? ` <span class="muted">#${r.space_group_number}</span>` : ""}` : `<span class="muted">–</span>` },
    { h: "DIM", f: (r) => `<span class="small">${esc(r.dimensionality || "–")}</span>` }, { h: "SITES", num: 1, f: (r) => int(r.nsites) },
    { h: "E HULL eV/at", num: 1, f: (r) => num(r.e_above_hull_ev_atom, 3) }, { h: "E FORM eV/at", num: 1, f: (r) => num(r.formation_energy_ev_atom, 3) },
    { h: "GAP eV", num: 1, f: (r) => num(r.band_gap_ev) }, { h: "METHOD", f: (r) => `<span class="small muted">${esc(r.band_gap_method || r.functional || "–")}</span>` },
    { h: "μ_B", num: 1, f: (r) => num(r.magmom_muB) }, { h: "EVIDENCE", f: (r) => ev(r.evidence_type, "DFT") }], R);
}
window.openMaterial = (id) => { show("materials"); if (MATS) pickMaterial(id); else loadMaterials(id); };

// ------------------------------------------------------------------ 05 feasibility
async function loadFeas(pick) {
  MATS = MATS || await api("/api/materials");
  $("#feSel").innerHTML = MATS.map((m) => `<option value="${m.id}">${esc(m.formula)} — ${esc(m.name)} (${esc(SLICES[m.slice])})</option>`).join("");
  $("#feSel").onchange = () => drawFeas($("#feSel").value);
  if (pick) $("#feSel").value = pick;
  drawFeas($("#feSel").value);
}
window.openFeas = (id) => { if (loaded.has("feasibility")) { $("#feSel").value = id; drawFeas(id); show("feasibility"); } else { loaded.add("feasibility"); show("feasibility"); loadFeas(id); } };
async function drawFeas(id) {
  const f = await api(`/api/feasibility/${id}`), cv = f.coverage;
  const colorOf = (s) => s === "domestic_geological_record" ? css("--ok") : s === "needs_verification" ? css("--bad") : css("--line-strong");
  $("#feCov").innerHTML = `<div class="bigstat">${(cv.domestic_mass_fraction * 100).toFixed(0)}%<small>of ${esc(f.material.formula)} by mass is made of elements with a domestic geological record</small></div>
    <div class="mbar">${f.elements.map((e) => `<i style="width:${e.mass_fraction * 100}%;background:${colorOf(e.supply_status)}" title="${esc(e.symbol)} ${(e.mass_fraction * 100).toFixed(1)}%"></i>`).join("")}</div>
    <div class="small">${f.elements.map((e) => `<span class="pill">${esc(e.symbol)} ${(e.mass_fraction * 100).toFixed(1)}% · ${st(e.supply_status)}</span>`).join("")}</div>
    <p class="small muted">${cv.domestic_share_of_constrained != null ? `${(cv.domestic_share_of_constrained * 100).toFixed(0)}% of the non-reagent mass. ` : ""}${esc(cv.basis)}</p>`;
  const t = f.global.trl, lad = f.global.ladder;
  $("#feTrl").innerHTML = `<div class="bigstat">${esc(t.band)}<small>${esc(t.summary)}</small></div>
    <div class="trl">${[1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => `<span class="${t.lo && i >= t.lo && i <= t.hi ? "on" : ""} ${i > 4 ? "cap" : ""}">${i}</span>`).join("")}</div>
    <p class="small" style="margin:6px 0">${["computational", "experimental", "device"].map((k) => `${ev(k === "device" ? "device_demo" : k, k)} ${int(lad[k])}`).join(" &nbsp; ")}</p>
    <p class="small muted">${esc(t.cap_note)} ${f.global.dft_records} DFT records, ${f.global.polymorphs} space groups. <b>${esc(t.status)}</b>.</p>`;
  $("#feChain").innerHTML = f.elements.filter((e) => e.chain.length).map((e) => `<div class="chain-el"><h4>${esc(e.symbol)} <span class="muted small">${esc(e.name)} · ${st(e.supply_status)}</span></h4>
    <div class="chain">${e.chain.map((c) => `<div class="${c.status}"><div class="lab">${esc(c.label)}</div>${st(c.status)}<div class="n">${esc(c.note || "")}</div></div>`).join("")}</div></div>`).join("")
    + `<p class="foot" style="padding-top:10px">Oxygen and sulfur are reagents and have no chain. Global literature never fills a domestic stage.</p>`;
  $("#fePre").innerHTML = table([{ h: "PRECURSOR", f: (p) => `<b>${esc(p.formula)}</b><div class="small muted">${esc(p.name)}</div>` },
    { h: "ROUTE", f: (p) => `<span class="small">${esc(p.route || "–")}</span>` }, { h: "GRADE NEEDED", f: (p) => `<span class="small">${esc(p.grade_required || "–")}</span>` },
    { h: "DOMESTIC", f: (p) => st(p.domestic_status) }], f.precursors);
  $("#feApp").innerHTML = table([{ h: "APPLICATION", f: (a) => `${esc(a.name)}<div class="small muted">${esc(a.domain)}</div>` },
    { h: "WORLD", num: 1, f: (a) => int(a.works) }, { h: "INDONESIA", num: 1, f: (a) => int(a.works_id) },
    { h: "LINK", f: (a) => ev(a.status === "candidate" ? "hypothesis" : a.status, a.status.replace("_", " ")) + (a.verified ? ` <span class="small">${a.verified} verified</span>` : "") }], f.applications);
  $("#feGaps").innerHTML = f.gaps.map((g) => `<div class="gap"><span class="lv ${g.level}">${g.level}</span><span>${esc(g.text)}</span></div>`).join("");
}

// ------------------------------------------------------------------ 06 research
function growth(py) {
  const s = (a, b) => { let t = 0; for (let y = a; y <= b; y++) t += +(py[y] || 0); return t; };
  const now = s(FULL_YEAR - 2, FULL_YEAR), before = s(FULL_YEAR - 5, FULL_YEAR - 3);
  return before > 0 ? Math.pow(now / before, 1 / 3) - 1 : null;
}
const gtxt = (v) => v == null ? `<span class="muted">–</span>` : `<span class="${v > .02 ? "up" : v < -.02 ? "down" : "muted"}">${v > 0 ? "+" : ""}${(v * 100).toFixed(0)}%/yr</span>`;
async function loadResearch() {
  const d = await api("/api/trends"), T = d.topics;
  const pick = (t) => {
    $("#rsTag").textContent = t.label.toUpperCase();
    // OpenAlex carries a few works dated after this year (issue dates in the future); they are not a trend
    const py = Object.fromEntries(Object.entries(t.per_year).filter(([y]) => +y <= NOW_YEAR));
    C.yearBars($("#chTopic"), py, { from: 2005, partialYear: NOW_YEAR });
    const share = {}; Object.keys(t.per_year).forEach((y) => { if (+y >= 2005 && +y <= FULL_YEAR && t.per_year[y] > 0) share[y] = (t.per_year_id[y] || 0) / t.per_year[y]; });
    C.line($("#chShare"), share, { pct: true, label: "of works" });
  };
  const rows = T.map((t) => ({ ...t, g: growth(t.per_year), gid: growth(t.per_year_id) }));
  $("#topicTable").innerHTML = table([{ h: "TOPIC", f: (t) => `<b>${esc(t.label)}</b><div class="small muted">${esc((t.top_countries || {}).domain || "")}</div>` },
    { h: "TREND", f: (t) => C.spark(t.per_year) }, { h: "WORKS", num: 1, f: (t) => int(t.count) }, { h: "GROWTH", num: 1, f: (t) => gtxt(t.g) },
    { h: "INDONESIA", num: 1, f: (t) => int(t.count_id) }, { h: "ID SHARE", num: 1, f: (t) => t.count ? (100 * t.count_id / t.count).toFixed(2) + "%" : "–" },
    { h: "ID GROWTH", num: 1, f: (t) => gtxt(t.gid) }], rows, { click: 1 });
  bindRows($("#topicTable"), rows, pick);
  if (rows.length) pick(rows[0]); else { $("#chTopic").innerHTML = `<p class="pad muted">Run <code>imip harvest literature</code>.</p>`; }
  $("#linkTable").innerHTML = table([{ h: "MATERIAL", f: (l) => `<b>${esc(l.formula)}</b>` }, { h: "APPLICATION", f: (l) => esc(l.application) },
    { h: "DOMAIN", f: (l) => `<span class="small muted">${esc(l.domain)}</span>` }, { h: "WORKS", num: 1, f: (l) => int(l.works) },
    { h: "INDONESIA", num: 1, f: (l) => int(l.works_id) }, { h: "ID SHARE", num: 1, f: (l) => l.works ? (100 * (l.works_id || 0) / l.works).toFixed(1) + "%" : "–" },
    { h: "LINK", f: (l) => ev(l.status === "candidate" ? "hypothesis" : l.status, l.status.replace("_", " ")) }], d.links, { click: 1 });
  bindRows($("#linkTable"), d.links, (l) => openFeas(l.src));
}

// ------------------------------------------------------------------ 07 evidence
let EVS = "pending";
function loadEvidence() { seg($("#evSeg"), { pending: "PENDING", human_verified: "VERIFIED", rejected: "REJECTED" }, EVS, (k) => { EVS = k; drawEvidence(); }); drawEvidence(); }
async function drawEvidence() {
  const rows = await api(`/api/evidence?status=${EVS}`);
  $("#evMeta").textContent = `${rows.length} assertions · the top-cited papers per material→application link, matched on title and abstract`;
  $("#evList").innerHTML = rows.map((v) => `<div class="card" id="ev${v.id}">
    <div class="row" style="justify-content:space-between"><b style="flex:3">${esc(v.claim)}</b>${ev(v.evidence_type)}</div>
    <div style="margin:6px 0"><a href="${esc(doiLink(v))}" target="_blank" rel="noopener">${esc(v.title || v.source_text)}</a></div>
    <div class="small muted">${esc(v.venue || "")} ${v.year || ""} · ${int(v.cited_by)} citations ${v.is_oa ? "· open access" : ""} · ${(v.countries || []).map(esc).join(" ")}
      · ${esc(v.extraction_method)}${v.review_note ? ` · note: ${esc(v.review_note)}` : ""}</div>
    <div class="review">
      <select data-k="type"><option value="">evidence type…</option><option value="experimental">experimental</option><option value="device_demo">device demo</option>
        <option value="computational">computational</option><option value="literature_signal">review / other</option></select>
      <button class="btn" data-a="human_verified">Verify</button><button class="btn ghost" data-a="rejected">Reject</button>
      ${EVS !== "pending" ? `<button class="btn ghost" data-a="pending">Back to queue</button>` : ""}</div></div>`).join("");
  $("#evList").querySelectorAll(".card").forEach((card) => card.querySelectorAll("button[data-a]").forEach((b) => b.onclick = async () => {
    const id = card.id.slice(2), t = card.querySelector("select").value || null;
    if (b.dataset.a === "human_verified" && !t) { card.querySelector("select").focus(); card.querySelector("select").style.borderColor = "var(--copper)"; return; }
    await api(`/api/evidence/${id}`, { method: "POST", body: JSON.stringify({ verification: b.dataset.a, evidence_type: t }) });
    card.remove(); const k = await api("/api/overview"); $("#sbPend").textContent = k.kpis.evidence_pending;
    loaded.delete("chain"); loaded.delete("research"); loaded.delete("overview"); O = k;
  }));
}

// ------------------------------------------------------------------ 08 sources
function loadSources() {
  $("#srcTable").innerHTML = table([{ h: "SOURCE", f: (s) => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a>` },
    { h: "LAYER", f: (s) => `<span class="pill">${esc(s.kind)}</span>` }, { h: "ACCESS", f: (s) => `<span class="small">${esc(s.access)}</span>` },
    { h: "LICENCE", f: (s) => `<span class="small muted">${esc(s.license)}</span>` },
    { h: "RECORDS", num: 1, f: (s) => int(O.records_by_source[s.id]) }, { h: "NOTES", f: (s) => `<span class="small">${esc(s.notes)}</span>` }], O.sources);
}

const LOAD = { overview: loadOverview, geology: loadGeology, chain: loadChain, materials: () => loadMaterials(),
  feasibility: () => loadFeas(), research: loadResearch, evidence: loadEvidence, sources: loadSources };
boot().catch((e) => { document.getElementById("main").innerHTML = `<p class="pad">Could not reach the API: ${esc(e.message)}</p>`; });
