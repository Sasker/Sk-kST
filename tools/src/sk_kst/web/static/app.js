"use strict";

// ---------- utilidades ----------------------------------------------------------------------
const $ = (id) => document.getElementById(id);
const R = 6371008.8, DEG = Math.PI / 180;

function haversine(a, b) {
  const p1 = a[0] * DEG, p2 = b[0] * DEG, dp = p2 - p1, dl = (b[1] - a[1]) * DEG;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}
function fmtTime(s) {
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}` : `${m}:${String(sec).padStart(2, "0")}`;
}
const fmtKm = (m) => (m / 1000).toFixed(2).replace(".", ",") + " km";
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// Bandas "Turbo" de pendiente (las mismas que usará el campo de perfil en el Karoo).
const GRADE_BANDS = [[15, "#8E1201"], [12, "#BC2900"], [9, "#DD4700"], [6, "#FE932C"], [3, "#F1D749"],
  [0, "#B0F94D"], [-3, "#30F0A9"], [-6, "#2BC7F0"], [-9, "#5783E9"], [-Infinity, "#401C4C"]];
const gradeColor = (g) => GRADE_BANDS.find(([min]) => g >= min)[1];

const ABORT = { off_course: "se salió del trazado", missed_checkpoint: "checkpoint saltado",
  ride_stopped: "actividad terminada a mitad", timeout: "tiempo máximo superado" };

let toastTimer;
function toast(msg, error = false) {
  const t = $("toast");
  t.textContent = msg; t.className = error ? "error" : ""; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.hidden = true), error ? 6000 : 3000);
}

async function api(method, url, body) {
  const opts = { method };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers = { "Content-Type": "application/json" }; }
  const r = await fetch(url, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Error ${r.status}`);
  return data;
}

// ---------- estado --------------------------------------------------------------------------
const S = {
  track: null,      // {track_id, name, points:[[lat,lon,ele,dist]], length_m, ...}
  start: null,      // metros a lo largo de la ruta
  end: null,
  editing: null,    // segmento existente en edición
  preview: null,    // último segmento calculado por el servidor
  segments: [],
  hover: null,      // metros (hover en perfil o mapa)
};

// ---------- mapa ----------------------------------------------------------------------------
const map = L.map("map", { zoomControl: true }).setView([40.4, -3.7], 6);
const base = {
  "OpenStreetMap": L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    { maxZoom: 19, attribution: "&copy; OpenStreetMap" }),
  "OpenTopoMap": L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
    { maxZoom: 17, attribution: "&copy; OpenStreetMap, SRTM | &copy; OpenTopoMap (CC-BY-SA)" }),
  "CyclOSM": L.tileLayer("https://{s}.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png",
    { maxZoom: 20, attribution: "&copy; OpenStreetMap | CyclOSM" }),
};
base["OpenStreetMap"].addTo(map);
const savedLayers = L.layerGroup().addTo(map);
L.control.layers(base, { "Mis segmentos": savedLayers }).addTo(map);
L.control.scale({ imperial: false }).addTo(map);

const trackLayer = L.layerGroup().addTo(map);
const selLayer = L.layerGroup().addTo(map);
const pinIcon = (cls) => L.divIcon({ className: "", html: `<div class="pin ${cls}"></div>`, iconSize: [16, 16], iconAnchor: [8, 8] });
let startMarker = null, endMarker = null;
const hoverMarker = L.circleMarker([0, 0], { radius: 6, color: "#fff", weight: 2, fillColor: "#e8542f", fillOpacity: 1, interactive: false });

// Punto (lat, lon, ele) a una distancia m de la ruta.
function pointAt(m) {
  const P = S.track.points;
  if (m <= 0) return P[0];
  if (m >= P[P.length - 1][3]) return P[P.length - 1];
  let lo = 0, hi = P.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (P[mid][3] <= m) lo = mid; else hi = mid; }
  const a = P[lo], b = P[hi], f = (m - a[3]) / ((b[3] - a[3]) || 1);
  const ele = a[2] == null || b[2] == null ? (a[2] ?? b[2]) : a[2] + f * (b[2] - a[2]);
  return [a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]), ele, m];
}

// Distancia a lo largo de la ruta del punto más cercano a latlng, restringida a [lo, hi].
function nearestAlong(latlng, lo = 0, hi = Infinity) {
  const P = S.track.points, kx = Math.cos(latlng.lat * DEG) * R * DEG, ky = R * DEG;
  const xy = (p) => [(p[1] - latlng.lng) * kx, (p[0] - latlng.lat) * ky];
  let best = { d: Infinity, m: null };
  for (let i = 0; i < P.length - 1; i++) {
    if (P[i + 1][3] < lo || P[i][3] > hi) continue;
    const [ax, ay] = xy(P[i]), [bx, by] = xy(P[i + 1]);
    const dx = bx - ax, dy = by - ay, len2 = dx * dx + dy * dy;
    let t = len2 ? -(ax * dx + ay * dy) / len2 : 0;
    t = Math.max(0, Math.min(1, t));
    const m = P[i][3] + t * (P[i + 1][3] - P[i][3]);
    if (m < lo || m > hi) continue;
    const d = Math.hypot(ax + t * dx, ay + t * dy);
    if (d < best.d) best = { d, m };
  }
  return best;
}

function drawTrack() {
  trackLayer.clearLayers();
  if (!S.track) return;
  const ll = S.track.points.map((p) => [p[0], p[1]]);
  L.polyline(ll, { color: "#fff", weight: 7, opacity: 0.8, interactive: false }).addTo(trackLayer);
  const line = L.polyline(ll, { color: getComputedStyle(document.documentElement).getPropertyValue("--track").trim() || "#2f6fdb", weight: 4 }).addTo(trackLayer);
  line.on("click", (e) => { L.DomEvent.stop(e); onPickPoint(e.latlng); });
  line.on("mousemove", (e) => setHover(nearestAlong(e.latlng).m));
  line.on("mouseout", () => setHover(null));
  map.fitBounds(line.getBounds(), { padding: [30, 30] });
}

map.on("click", (e) => {
  if (!S.track) return;
  const near = nearestAlong(e.latlng);
  const px = map.latLngToContainerPoint(e.latlng).distanceTo(map.latLngToContainerPoint(L.latLng(pointAt(near.m))));
  if (px > 25) { toast("Haz clic sobre la ruta"); return; }
  onPickPoint(e.latlng);
});

// Un clic fija inicio, luego final; con ambos puestos, mueve el más cercano.
function onPickPoint(latlng) {
  if (S.start == null) return setRange(nearestAlong(latlng).m, null);
  if (S.end == null) {
    const after = nearestAlong(latlng, S.start + 1);
    const any = nearestAlong(latlng);
    // En rutas de ida y vuelta, preferir el paso posterior al inicio si está igual de cerca.
    const m = after.m != null && after.d <= any.d + 15 ? after.m : any.m;
    return m > S.start ? setRange(S.start, m) : setRange(m, S.start);
  }
  pickAt(nearestAlong(latlng).m);
}
function pickAt(m) {
  if (S.start == null) return setRange(m, null);
  if (S.end == null) return m > S.start ? setRange(S.start, m) : setRange(m, S.start);
  if (Math.abs(m - S.start) < Math.abs(m - S.end)) setRange(Math.min(m, S.end - 1), S.end);
  else setRange(S.start, Math.max(m, S.start + 1));
}

function makeMarker(kind) {
  const mk = L.marker([0, 0], { icon: pinIcon(kind), draggable: true, zIndexOffset: 1000 }).addTo(selLayer);
  mk.on("drag", (e) => {
    const lo = kind === "start" ? 0 : S.start + 1;
    const hi = kind === "start" ? (S.end ?? Infinity) - 1 : Infinity;
    const n = nearestAlong(e.latlng, lo, hi);
    if (n.m == null) return;
    mk._m = n.m;
    const p = pointAt(n.m);
    mk.setLatLng([p[0], p[1]]);
    setHover(n.m);
  });
  mk.on("dragend", () => {
    if (mk._m == null) return;
    kind === "start" ? setRange(mk._m, S.end) : setRange(S.start, mk._m);
  });
  return mk;
}

function setRange(start, end) {
  S.start = start; S.end = end;
  $("startKm").value = start == null ? "" : (start / 1000).toFixed(2);
  $("endKm").value = end == null ? "" : (end / 1000).toFixed(2);
  if (start != null) {
    startMarker = startMarker || makeMarker("start");
    const p = pointAt(start); startMarker.setLatLng([p[0], p[1]]);
  }
  if (end != null) {
    endMarker = endMarker || makeMarker("end");
    const p = pointAt(end); endMarker.setLatLng([p[0], p[1]]);
  } else if (endMarker) { selLayer.removeLayer(endMarker); endMarker = null; }
  $("hint").hidden = end != null;
  drawProfile();
  schedulePreview();
}

// ---------- vista previa del segmento -------------------------------------------------------
let previewTimer, previewSeq = 0;
const previewLayer = L.layerGroup().addTo(map);

function schedulePreview() {
  clearTimeout(previewTimer);
  S.preview = null; previewLayer.clearLayers(); renderStats(); updateSaveBtn();
  if (S.start == null || S.end == null) return;
  previewTimer = setTimeout(runPreview, 200);
}

function segBody(extra = {}) {
  return {
    track_id: S.track.track_id, start_m: S.start, end_m: S.end,
    name: $("segName").value.trim(),
    checkpoint_every_m: $("cpEvery").value === "auto" ? null : Number($("cpEvery").value),
    segment_id: S.editing ? S.editing.id : null, force: $("force").checked, ...extra,
  };
}

async function runPreview() {
  const seq = ++previewSeq;
  try {
    const r = await api("POST", "/api/segments/preview", segBody());
    if (seq !== previewSeq) return;
    S.preview = r.segment;
    applyCheckpointPolicy(r.checkpoints);
    drawPreview(r.segment);
    renderStats(r.segment, r.warnings);
  } catch (e) { toast(e.message, true); }
  updateSaveBtn();
  drawProfile();
}

// Ajusta el selector a lo que permite la longitud actual del segmento.
function applyCheckpointPolicy(cp) {
  const sel = $("cpEvery");
  for (const opt of sel.options) {
    if (opt.value === "auto") opt.textContent = `Automático (${cp.default_m} m)`;
    else opt.disabled = Number(opt.value) < cp.min_m;
  }
  // Si el valor manual elegido ya no está permitido, el servidor ha usado el automático.
  if (cp.mode === "auto" && sel.value !== "auto") sel.value = "auto";
  $("cpHint").textContent = `Con ${fmtKm(S.preview.length_m)}: mínimo ${cp.min_m} m, automático ${cp.default_m} m`;
}

function drawPreview(seg) {
  previewLayer.clearLayers();
  const poly = seg.polyline, cum = [0];
  for (let i = 1; i < poly.length; i++) cum.push(cum[i - 1] + haversine(poly[i - 1], poly[i]));
  const at = (s) => {
    let i = 1; while (i < poly.length - 1 && cum[i] < s) i++;
    const f = (s - cum[i - 1]) / ((cum[i] - cum[i - 1]) || 1);
    return [poly[i - 1][0] + f * (poly[i][0] - poly[i - 1][0]), poly[i - 1][1] + f * (poly[i][1] - poly[i - 1][1])];
  };
  const { step_m, elev } = seg.profile, L0 = cum[cum.length - 1];
  L.polyline(poly, { color: "#000", weight: 9, opacity: 0.35, interactive: false }).addTo(previewLayer);
  for (let k = 0; k < elev.length - 1; k++) {
    const s0 = k * step_m, s1 = Math.min((k + 1) * step_m, L0);
    const a = Math.max(0, k - 1), b = Math.min(elev.length - 1, k + 2);   // suavizado ±1 paso
    const g = ((elev[b] - elev[a]) / ((b - a) * step_m)) * 100;
    const pts = [at(s0)];
    for (let i = 1; i < poly.length - 1; i++) if (cum[i] > s0 && cum[i] < s1) pts.push(poly[i]);
    pts.push(at(s1));
    L.polyline(pts, { color: gradeColor(g), weight: 6, opacity: 1, interactive: false }).addTo(previewLayer);
  }
  for (const c of seg.checkpoints) {
    L.circleMarker([c.lat, c.lon], { radius: 4, color: "#111", weight: 2, fillColor: "#fff", fillOpacity: 1 })
      .bindTooltip(`Checkpoint · ${fmtKm(c.dist_m)}`).addTo(previewLayer);
  }
}

function renderStats(seg, warnings = []) {
  const el = $("stats"), w = $("warnings");
  w.innerHTML = warnings.map((x) => `<div class="warn">${esc(x)}</div>`).join("");
  if (S.editing && seg && geometryChanged()) {
    w.innerHTML += `<div class="warn">Has cambiado inicio, final o checkpoints: se guardará como versión ${S.editing.version + 1}` +
      `${S.editing.record ? " y el PR actual dejará de contar" : ""}.</div>`;
  }
  $("forceRow").hidden = !(seg && seg.length_m < 300);
  if (!seg) { el.innerHTML = ""; return; }
  const st = seg.stats;
  el.innerHTML = [
    [fmtKm(seg.length_m), "distancia"], [`+${Math.round(seg.elev_gain_m)} m`, "desnivel"],
    [`${st.avg_grade.toFixed(1)} %`, "pendiente media"], [`${st.max_grade.toFixed(1)} %`, "máx. (100 m)"],
    [String(seg.checkpoints.length), "checkpoints"], [seg.cell, "celda"],
  ].map(([v, l]) => `<div class="stat"><b>${esc(v)}</b><span>${l}</span></div>`).join("");
}

function updateSaveBtn() {
  const ok = S.preview && $("segName").value.trim() && (S.preview.length_m >= 300 || $("force").checked);
  $("saveBtn").disabled = !ok;
}
$("segName").addEventListener("input", updateSaveBtn);
$("force").addEventListener("change", updateSaveBtn);
$("cpEvery").addEventListener("change", schedulePreview);
for (const id of ["startKm", "endKm"]) {
  $(id).addEventListener("change", () => {
    if (!S.track) return;
    const L0 = S.track.length_m;
    let a = Number($("startKm").value) * 1000, b = $("endKm").value === "" ? null : Number($("endKm").value) * 1000;
    a = Math.max(0, Math.min(a, L0)); if (b != null) b = Math.max(0, Math.min(b, L0));
    if (b != null && b <= a) { toast("El final debe estar después del inicio", true); return setRange(S.start, S.end); }
    setRange(a, b);
  });
}

$("saveBtn").addEventListener("click", async () => {
  $("saveBtn").disabled = true;
  try {
    const r = await api("POST", "/api/segments", segBody());
    const noPass = (r.warnings || []).find((w) => w.startsWith("No se detectó"));
    toast(r.seeded
      ? `Guardado «${r.segment.name}» · pasada de referencia ${fmtTime(r.segment.record.time_s)}`
      : noPass ? `Guardado «${r.segment.name}». ${noPass}` : `Guardado «${r.segment.name}»`, !!noPass);
    await loadSegments();
    startEdit(r.segment, false);
  } catch (e) { toast(e.message, true); updateSaveBtn(); }
});
$("resetBtn").addEventListener("click", () => resetSelection());

function resetSelection() {
  S.editing = null; S.editOrig = null; S.preview = null;
  selLayer.clearLayers(); previewLayer.clearLayers(); startMarker = endMarker = null;
  $("segName").value = ""; $("force").checked = false; $("cpEvery").value = "auto";
  for (const opt of $("cpEvery").options) { opt.disabled = false; if (opt.value === "auto") opt.textContent = "Automático"; }
  $("cpHint").textContent = "Automático: 100 m si < 1,4 km · 200 m hasta 3 km · 300 m si > 3 km (también mínimo)";
  $("segTitle").textContent = "Nuevo segmento"; $("saveBtn").textContent = "Guardar segmento";
  setRange(null, null);
  renderSegList();
}

// ---------- carga de rutas ------------------------------------------------------------------
async function uploadTrack(file) {
  const fd = new FormData(); fd.append("file", file);
  $("trackInfo").textContent = `Leyendo ${file.name}…`;
  try { showTrack(await api("POST", "/api/tracks", fd)); resetSelection(); }
  catch (e) { $("trackInfo").textContent = ""; toast(e.message, true); }
}
function showTrack(t) {
  S.track = t;
  $("segSection").classList.remove("disabled");
  $("trackInfo").innerHTML = `<b>${esc(t.name)}</b> · ${fmtKm(t.length_m)} · ${t.points.length} puntos` +
    (t.has_ele ? "" : " · <span class='ab'>sin elevación</span>") +
    (t.has_time ? " · con tiempos" : " · ruta planificada");
  $("profileEmpty").hidden = true;
  drawTrack(); drawProfile();
}
$("trackFile").addEventListener("change", (e) => e.target.files[0] && uploadTrack(e.target.files[0]));
const drop = $("drop");
for (const ev of ["dragover", "dragenter"]) document.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); });
for (const ev of ["dragleave", "drop"]) document.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); });
document.addEventListener("drop", (e) => { const f = e.dataTransfer.files[0]; if (f) uploadTrack(f); });

// ---------- perfil de elevación -------------------------------------------------------------
const cv = $("profile"), ctx = cv.getContext("2d");
const PAD = { l: 44, r: 12, t: 12, b: 22 };
let prof = null; // escala actual

function drawProfile() {
  const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
  cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  if (!S.track) { prof = null; return; }
  const P = S.track.points, L0 = S.track.length_m || 1;
  const eles = P.map((p) => p[2]).filter((e) => e != null);
  let lo = eles.length ? Math.min(...eles) : 0, hi = eles.length ? Math.max(...eles) : 1;
  const span = Math.max(hi - lo, 20); lo -= span * 0.08; hi = lo + span * 1.2;
  const x = (m) => PAD.l + (m / L0) * (W - PAD.l - PAD.r);
  const y = (e) => H - PAD.b - ((e - lo) / (hi - lo)) * (H - PAD.t - PAD.b);
  prof = { x, L0, W };
  const css = getComputedStyle(document.documentElement);
  const muted = css.getPropertyValue("--muted").trim(), border = css.getPropertyValue("--border").trim();

  ctx.font = "11px system-ui"; ctx.fillStyle = muted; ctx.strokeStyle = border; ctx.lineWidth = 1;
  const stepE = niceStep((hi - lo) / 4);
  for (let e = Math.ceil(lo / stepE) * stepE; e <= hi; e += stepE) {
    ctx.beginPath(); ctx.moveTo(PAD.l, y(e)); ctx.lineTo(W - PAD.r, y(e)); ctx.stroke();
    ctx.fillText(`${Math.round(e)} m`, 4, y(e) + 4);
  }
  const stepD = niceStep(L0 / 8);
  for (let d = 0; d <= L0; d += stepD) ctx.fillText(`${(d / 1000).toFixed(stepD < 1000 ? 1 : 0)} km`, x(d) - 10, H - 6);

  const step = Math.max(1, Math.floor(P.length / (W * 2)));
  const ele = (p) => (p[2] == null ? lo : p[2]);
  ctx.beginPath(); ctx.moveTo(x(0), y(lo));
  for (let i = 0; i < P.length; i += step) ctx.lineTo(x(P[i][3]), y(ele(P[i])));
  ctx.lineTo(x(L0), y(ele(P[P.length - 1]))); ctx.lineTo(x(L0), y(lo)); ctx.closePath();
  ctx.fillStyle = "rgba(120,130,150,.25)"; ctx.fill();
  ctx.strokeStyle = "rgba(120,130,150,.9)"; ctx.stroke();

  // Selección: coloreada por pendiente si ya hay vista previa.
  if (S.start != null && S.end != null) {
    if (S.preview) {
      const { step_m, elev } = S.preview.profile, k = (S.end - S.start) / S.preview.length_m;
      for (let i = 0; i < elev.length - 1; i++) {
        const a = Math.max(0, i - 1), b = Math.min(elev.length - 1, i + 2);
        const g = ((elev[b] - elev[a]) / ((b - a) * step_m)) * 100;
        const m0 = S.start + i * step_m * k, m1 = S.start + Math.min((i + 1) * step_m, S.preview.length_m) * k;
        ctx.beginPath();
        ctx.moveTo(x(m0), y(lo)); ctx.lineTo(x(m0), y(ele(pointAt(m0)))); ctx.lineTo(x(m1), y(ele(pointAt(m1)))); ctx.lineTo(x(m1), y(lo));
        ctx.closePath(); ctx.fillStyle = ctx.strokeStyle = gradeColor(g); ctx.lineWidth = 1; ctx.fill(); ctx.stroke();
      }
    } else {
      ctx.fillStyle = "rgba(232,84,47,.18)"; ctx.fillRect(x(S.start), PAD.t, x(S.end) - x(S.start), H - PAD.t - PAD.b);
    }
  }
  for (const [m, c] of [[S.start, "#1f8a3e"], [S.end, "#111"]]) {
    if (m == null) continue;
    ctx.strokeStyle = c; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(x(m), PAD.t); ctx.lineTo(x(m), H - PAD.b); ctx.stroke();
  }
  if (drag && drag.moved) {
    ctx.fillStyle = "rgba(232,84,47,.2)";
    ctx.fillRect(x(Math.min(drag.a, drag.b)), PAD.t, Math.abs(x(drag.b) - x(drag.a)), H - PAD.t - PAD.b);
  }
  if (S.hover != null) {
    ctx.strokeStyle = muted; ctx.lineWidth = 1; ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(x(S.hover), PAD.t); ctx.lineTo(x(S.hover), H - PAD.b); ctx.stroke(); ctx.setLineDash([]);
  }
}
function niceStep(raw) {
  const p = 10 ** Math.floor(Math.log10(raw || 1)), n = raw / p;
  return (n < 1.5 ? 1 : n < 3.5 ? 2 : n < 7.5 ? 5 : 10) * p;
}
const mAtX = (px) => Math.max(0, Math.min(prof.L0, ((px - PAD.l) / (prof.W - PAD.l - PAD.r)) * prof.L0));

function setHover(m) {
  S.hover = m;
  const tip = $("profileTip");
  if (m == null || !S.track) { hoverMarker.remove(); tip.hidden = true; drawProfile(); return; }
  const p = pointAt(m);
  hoverMarker.setLatLng([p[0], p[1]]).addTo(map);
  tip.hidden = false;
  tip.textContent = `${fmtKm(m)}${p[2] != null ? " · " + Math.round(p[2]) + " m" : ""}`;
  tip.style.left = `${Math.min(prof.x(m) + 8, prof.W - 120)}px`;
  drawProfile();
}

let drag = null;
cv.addEventListener("mousedown", (e) => { if (prof) { const m = mAtX(e.offsetX); drag = { a: m, b: m, x0: e.offsetX, moved: false }; } });
cv.addEventListener("mousemove", (e) => {
  if (!prof) return;
  const m = mAtX(e.offsetX);
  if (drag) { drag.b = m; drag.moved = drag.moved || Math.abs(e.offsetX - drag.x0) > 4; }
  setHover(m);
});
cv.addEventListener("mouseleave", () => setHover(null));
window.addEventListener("mouseup", () => {
  if (!drag) return;
  const d = drag; drag = null;
  if (d.moved) setRange(Math.min(d.a, d.b), Math.max(d.a, d.b)); else pickAt(d.a);
});
window.addEventListener("resize", drawProfile);

// ---------- lista de segmentos ----------------------------------------------------------------
async function loadSegments() {
  S.segments = await api("GET", "/api/segments");
  renderSegList();
}
function renderSaved() {
  savedLayers.clearLayers();
  for (const s of S.segments) {
    if (S.editing && S.editing.id === s.id) continue; // el que se edita ya se ve coloreado
    L.polyline(s.polyline, { color: "#7b3fe4", weight: 4, opacity: 0.75 })
      .bindTooltip(`${esc(s.name)} · ${fmtKm(s.length_m)}`, { sticky: true })
      .on("click", (e) => { L.DomEvent.stop(e); editSegment(s.id); })
      .addTo(savedLayers);
    L.circleMarker([s.start.lat, s.start.lon], { radius: 5, color: "#fff", weight: 2, fillColor: "#7b3fe4", fillOpacity: 1 })
      .addTo(savedLayers);
  }
}
function renderSegList() {
  renderSaved();
  $("segCount").textContent = S.segments.length || "";
  const el = $("segList");
  if (!S.segments.length) { el.innerHTML = `<div class="muted small">Todavía no hay segmentos.</div>`; return; }
  el.innerHTML = S.segments.map((s) => `
    <div class="item ${S.editing && S.editing.id === s.id ? "active" : ""}" data-id="${s.id}">
      <div class="top"><span class="name">${esc(s.name)}</span>
        <span class="pr">${s.record ? "PR " + fmtTime(s.record.time_s) : '<span class="muted">sin PR</span>'}</span></div>
      <div class="meta"><span></span><span class="avg">${s.average
        ? `Media 6: <b>${fmtTime(s.average.time_s)}</b> <span class="muted">(${s.average.count} ${s.average.count === 1 ? "pasada" : "pasadas"})</span>`
        : '<span class="muted">Media 6: sin pasadas</span>'}</span></div>
      <div class="meta"><span>${fmtKm(s.length_m)} · +${Math.round(s.elev_gain_m)} m · ${s.stats.avg_grade.toFixed(1)} % · v${s.version}</span>
        <span class="actions"><button class="icon" data-act="zoom" title="Ver en el mapa">Ver</button>
        <button class="icon" data-act="del" title="Eliminar">Borrar</button></span></div>
    </div>`).join("");
}
$("segList").addEventListener("click", async (e) => {
  const item = e.target.closest(".item"); if (!item) return;
  const s = S.segments.find((x) => x.id === item.dataset.id);
  const act = e.target.dataset.act;
  if (act === "zoom") return map.fitBounds([[s.bbox[0], s.bbox[1]], [s.bbox[2], s.bbox[3]]], { padding: [40, 40] });
  if (act === "del") {
    if (!confirm(`¿Eliminar «${s.name}» y su PR? No se puede deshacer.`)) return;
    try { await api("DELETE", `/api/segments/${s.id}`); if (S.editing && S.editing.id === s.id) resetSelection(); await loadSegments(); toast("Segmento eliminado"); }
    catch (err) { toast(err.message, true); }
    return;
  }
  editSegment(s.id);
});

async function editSegment(id) {
  try {
    const src = await api("GET", `/api/segments/${id}/source`);
    const seg = S.segments.find((x) => x.id === id);
    if (!S.track || S.track.track_id !== src.track.track_id) showTrack(src.track);
    startEdit(seg, true, src);
  } catch (e) { toast(e.message, true); }
}
function geometryChanged() {
  const o = S.editOrig;
  return !!o && (o.track_id !== S.track.track_id || Math.abs(o.start - S.start) >= 0.5 ||
    Math.abs(o.end - S.end) >= 0.5 || o.cp !== $("cpEvery").value);
}
function startEdit(seg, fit, src) {
  S.editing = seg;
  selLayer.clearLayers(); startMarker = endMarker = null;
  $("segTitle").textContent = `Editar «${seg.name}»`;
  $("saveBtn").textContent = "Guardar cambios";
  $("segName").value = seg.name;
  if (src) $("cpEvery").value = src.checkpoint_every_m == null ? "auto" : String(src.checkpoint_every_m);
  const start = src ? src.start_m : S.start, end = src ? src.end_m : S.end;
  S.editOrig = { track_id: S.track.track_id, start, end, cp: $("cpEvery").value };
  setRange(start, end);
  if (fit) map.fitBounds([[seg.bbox[0], seg.bbox[1]], [seg.bbox[2], seg.bbox[3]]], { padding: [60, 60] });
  renderSegList();
}

// ---------- buscar tiempos ------------------------------------------------------------------
const EXT = /\.(gpx|tcx|fit)(\.gz)?$/i;
async function scanUpload(fileList) {
  const files = [...fileList].filter((f) => EXT.test(f.name));
  if (!files.length) return toast("No hay ficheros GPX, TCX o FIT (ni .gz)", true);
  const fd = new FormData(); files.forEach((f) => fd.append("files", f));
  await runScan(() => api("POST", "/api/history/scan-files", fd), files.length);
}
async function runScan(fn, n) {
  $("scanResult").innerHTML = `<span class="muted">Analizando ${n ?? ""} ficheros…</span>`;
  try { renderScan(await fn()); await loadSegments(); }
  catch (e) { $("scanResult").innerHTML = ""; toast(e.message, true); }
}
function renderScan(r) {
  const rows = r.efforts.map((e) => `<tr>
      <td>${e.started_at.slice(0, 10)}</td><td>${esc(e.segment)}<br><span class="muted">${esc(e.file)}</span></td>
      <td class="t">${e.status === "completed" ? fmtTime(e.elapsed_s) + (e.new_record ? '<span class="prtag">PR</span>' : "")
        : `<span class="ab">${ABORT[e.abort_reason] || e.abort_reason}</span>`}</td></tr>`).join("");
  $("scanResult").innerHTML = `
    <p><b>${r.files}</b> ficheros · <b>${r.completed}</b> tiempos · ${r.aborted} anulados
      · ${r.added} ${r.added === 1 ? "pasada nueva" : "pasadas nuevas"} para Media 6
      ${r.skipped_no_time.length ? `· ${r.skipped_no_time.length} sin tiempos` : ""}
      ${r.errors.length ? `· <span class="ab">${r.errors.length} con error</span>` : ""}</p>
    ${rows ? `<table><tr><th>Fecha</th><th>Segmento</th><th>Tiempo</th></tr>${rows}</table>`
      : `<p class="muted">Ninguna actividad pasa por tus segmentos.</p>`}
    ${r.errors.map((x) => `<div class="warn">${esc(x.file)}: ${esc(x.error)}</div>`).join("")}`;
}
$("scanDir").addEventListener("change", (e) => { scanUpload(e.target.files); e.target.value = ""; });
$("scanFiles").addEventListener("change", (e) => { scanUpload(e.target.files); e.target.value = ""; });
$("scanPathBtn").addEventListener("click", () => {
  const path = $("scanPath").value.trim();
  if (path) runScan(() => api("POST", "/api/history/scan-path", { path }));
});

// ---------- exportar ------------------------------------------------------------------------
$("pkgBtn").addEventListener("click", async () => {
  try {
    const r = await api("POST", "/api/package");
    $("pkgResult").innerHTML = `${r.segment_count} segmentos en ${r.cells} celdas<br>${esc(r.path)}`;
    toast("Paquete generado");
  } catch (e) { toast(e.message, true); }
});

// ---------- arranque ------------------------------------------------------------------------
(async () => {
  try {
    const info = await api("GET", "/api/info");
    $("libinfo").textContent = `v${info.version} · ${info.library}`;
    await loadSegments();
    if (S.segments.length) savedLayers.getLayers().length && map.fitBounds(L.featureGroup(savedLayers.getLayers()).getBounds(), { padding: [40, 40] });
  } catch (e) { toast("No se pudo conectar con el servidor: " + e.message, true); }
})();
