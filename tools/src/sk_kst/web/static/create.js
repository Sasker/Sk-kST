"use strict";
// Pestaña 1: abrir una ruta y crear o editar segmentos sobre ella.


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
const map = makeMap("map");
const savedLayers = L.layerGroup().addTo(map);
map._layersControl.addOverlay(savedLayers, t("Mis segmentos", "My segments"));

const trackLayer = L.layerGroup().addTo(map);
const selLayer = L.layerGroup().addTo(map);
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
    let f = len2 ? -(ax * dx + ay * dy) / len2 : 0;
    f = Math.max(0, Math.min(1, f));
    const m = P[i][3] + f * (P[i + 1][3] - P[i][3]);
    if (m < lo || m > hi) continue;
    const d = Math.hypot(ax + f * dx, ay + f * dy);
    if (d < best.d) best = { d, m };
  }
  return best;
}

function drawTrack() {
  trackLayer.clearLayers();
  if (!S.track) return;
  const ll = S.track.points.map((p) => [p[0], p[1]]);
  L.polyline(ll, { color: "#fff", weight: 7, opacity: 0.8, interactive: false }).addTo(trackLayer);
  const line = L.polyline(ll, { color: cssVar("--track") || "#2f6fdb", weight: 4 }).addTo(trackLayer);
  line.on("click", (e) => { L.DomEvent.stop(e); onPickPoint(e.latlng); });
  line.on("mousemove", (e) => setHover(nearestAlong(e.latlng).m));
  line.on("mouseout", () => setHover(null));
  map.fitBounds(line.getBounds(), { padding: [30, 30] });
}

map.on("click", (e) => {
  if (!S.track) return;
  const near = nearestAlong(e.latlng);
  const px = map.latLngToContainerPoint(e.latlng).distanceTo(map.latLngToContainerPoint(L.latLng(pointAt(near.m))));
  if (px > 25) { toast(t("Haz clic sobre la ruta", "Click on the route")); return; }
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
  } else if (startMarker) { selLayer.removeLayer(startMarker); startMarker = null; }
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
    S.preview = r.segment; S.contained = r.contained_in || [];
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
    if (opt.value === "auto") opt.textContent = t(`Automático (${cp.default_m} m)`, `Automatic (${cp.default_m} m)`);
    else opt.disabled = Number(opt.value) < cp.min_m;
  }
  // Si el valor manual elegido ya no está permitido, el servidor ha usado el automático.
  if (cp.mode === "auto" && sel.value !== "auto") sel.value = "auto";
  $("cpHint").textContent = t(`Con ${fmtKm(S.preview.length_m)}: mínimo ${cp.min_m} m, automático ${cp.default_m} m`,
    `With ${fmtKm(S.preview.length_m)}: minimum ${cp.min_m} m, automatic ${cp.default_m} m`);
}

function drawPreview(seg) {
  previewLayer.clearLayers();
  drawGradeLine(previewLayer, seg.polyline, seg.profile);
  for (const c of seg.checkpoints) {
    L.circleMarker([c.lat, c.lon], { radius: 4, color: "#111", weight: 2, fillColor: "#fff", fillOpacity: 1 })
      .bindTooltip(`Checkpoint · ${fmtKm(c.dist_m)}`).addTo(previewLayer);
  }
}

function renderStats(seg, warnings = []) {
  const el = $("stats"), w = $("warnings");
  w.innerHTML = warnings.map((x) => `<div class="warn">${esc(x)}</div>`).join("");
  if (S.editing && seg && geometryChanged()) {
    w.innerHTML += `<div class="warn">` + t(`Has cambiado inicio, final o checkpoints: se guardará como versión ${S.editing.version + 1}` +
      `${S.editing.record ? " y el PR actual dejará de contar" : ""}.`,
      `You changed the start, finish or checkpoints: it will be saved as version ${S.editing.version + 1}` +
      `${S.editing.record ? " and the current PR will no longer count" : ""}.`) + `</div>`;
  }
  for (const c of (seg && S.contained) || []) {
    w.innerHTML += `<div class="suggest">${t(`Este tramo va por dentro de «${esc(c.name)}». Quizá te sirva más como <b>parciales</b> de ese segmento: ` +
      `verás tus tiempos de paso sin tener dos segmentos solapados.`,
      `This stretch lies inside “${esc(c.name)}”. It may work better as <b>splits</b> of that segment: ` +
      `you get split times without two overlapping segments.`)}
      <button data-split-into="${c.id}" data-a="${c.start_m}" data-b="${c.end_m}">${t(`Añadir como parciales de «${esc(c.name)}»`, `Add as splits of “${esc(c.name)}”`)}</button></div>`;
  }
  $("forceRow").hidden = !(seg && seg.length_m < 300);
  if (!seg) { el.innerHTML = ""; return; }
  const st = seg.stats;
  el.innerHTML = [
    [fmtKm(seg.length_m), t("distancia", "distance")], [`+${Math.round(seg.elev_gain_m)} m`, t("desnivel", "elevation")],
    [`${dec(st.avg_grade, 1)} %`, t("pendiente media", "average grade")], [`${dec(st.max_grade, 1)} %`, t("máx. (100 m)", "max (100 m)")],
    [String(seg.checkpoints.length), "checkpoints"], [seg.cell, t("celda", "cell")],
  ].map(([v, l]) => `<div class="stat"><b>${esc(v)}</b><span>${l}</span></div>`).join("");
}

// Convierte el tramo elegido en parciales (inicio y final) del segmento que lo contiene.
$("warnings").addEventListener("click", async (e) => {
  const b = e.target.closest("button[data-split-into]"); if (!b) return;
  const host = App.segments.find((x) => x.id === b.dataset.splitInto); if (!host) return;
  const name = $("segName").value.trim();
  const cur = (host.splits || []).map((x) => ({ dist_m: x.dist_m, name: x.name || "" }));
  const want = [[Number(b.dataset.a), name], [Number(b.dataset.b), name ? t(`fin ${name}`, `end ${name}`) : ""]];
  // Solo los que caben: lejos de la salida y la meta (100 m) y de los parciales que ya tenga (200 m).
  const add = want.filter(([m]) => m >= 100 && m <= host.length_m - 100 && cur.every((x) => Math.abs(x.dist_m - m) >= 200))
    .map(([m, n]) => ({ dist_m: Math.round(m / 10) * 10, name: n }));
  if (!add.length) return toast(t("No cabe ningún parcial nuevo ahí (demasiado cerca de la salida, la meta u otro parcial)",
    "No new split fits there (too close to the start, the finish or another split)"), true);
  b.disabled = true;
  try {
    await api("PUT", `/api/segments/${host.id}/splits`, { splits: [...cur, ...add].sort((x, y) => x.dist_m - y.dist_m) });
    await App.loadSegments();
    toast(t(`${plural(add.length, "parcial añadido", "parciales añadidos")} a «${host.name}»`,
      `${plural(add.length, "", "", "split added", "splits added")} to “${host.name}”`));
    go(`segmentos/${host.id}`);
  } catch (err) { toast(err.message, true); b.disabled = false; }
});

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
    if (b != null && b <= a) { toast(t("El final debe estar después del inicio", "The finish must be after the start"), true); return setRange(S.start, S.end); }
    setRange(a, b);
  });
}

$("saveBtn").addEventListener("click", async () => {
  const btn = $("saveBtn"), label = btn.textContent;
  btn.disabled = true; btn.textContent = t("Guardando…", "Saving…");
  saveStep(null, t("Guardando el segmento…", "Saving the segment…"));
  try {
    const r = await api("POST", "/api/segments", segBody());
    const name = r.segment.name;
    const noPass = r.no_pass, other = r.busy; // avisos ya traducidos por el servidor
    await App.loadSegments();
    startEdit(S.segments.find((x) => x.id === r.segment.id) || r.segment, false);
    btn.disabled = true; btn.textContent = t("Buscando pasadas…", "Finding efforts…");
    let added = 0, files = 0;
    if (r.job) {
      // 2.º paso: buscar sus pasadas en todas tus actividades guardadas (en segundo plano).
      const st = await pollJob(r.job, (st) => saveStep(st.files ? st.done / st.files : null,
        t(`Guardado. Buscando pasadas en tus actividades: <b>${st.done}</b> de <b>${st.files}</b>`,
          `Saved. Finding efforts in your activities: <b>${st.done}</b> of <b>${st.files}</b>`) +
        `<br><span class="muted">${esc(st.current || "")}</span>`));
      added = st.result.passes_added; files = st.files;
      await App.loadSegments();
      startEdit(S.segments.find((x) => x.id === r.segment.id) || r.segment, false);
    }
    const seg = S.segments.find((x) => x.id === r.segment.id) || r.segment;
    const parts = [t(`<b>✔ «${esc(name)}» guardado</b>`, `<b>✔ “${esc(name)}” saved</b>`)];
    if (r.seeded) parts.push(t(`pasada de referencia ${fmtTime(seg.record.time_s)}`, `reference effort ${fmtTime(seg.record.time_s)}`));
    if (r.job) parts.push(added
      ? t(`${plural(added, "pasada nueva", "pasadas nuevas")} en ${files} actividades cercanas`,
        `${plural(added, "", "", "new effort", "new efforts")} in ${files} nearby activities`)
      : t(`ninguna pasada más en tus actividades (${files} pasan cerca)`, `no more efforts in your activities (${files} pass nearby)`));
    if (seg.record) parts.push(`PR ${fmtTime(seg.record.time_s)}${seg.average ? ` · AVG ${fmtTime(seg.average.time_s)}` : ""}`);
    saveStep(1, parts.join(" · ") + (noPass ? `<br><span class="ab">${esc(noPass)}</span>` : "") +
      (other ? `<br><span class="ab">${esc(other)}</span>` : "") +
      `<br><a href="#segmentos/${seg.id}">${t("Ver sus pasadas en Mis segmentos →", "See its efforts in My segments →")}</a>`);
    toast(t(`«${name}» guardado`, `“${name}” saved`), !!noPass);
  } catch (e) {
    saveStep(0, `<span class="ab">${esc(e.message)}</span>`);
    toast(e.message, true);
  } finally { btn.textContent = S.editing ? t("Guardar cambios", "Save changes") : label; updateSaveBtn(); }
});

// Progreso del guardado (frac null = sin porcentaje todavía).
function saveStep(frac, html) {
  $("saveProgress").hidden = false;
  $("saveBar").classList.toggle("indeterminate", frac == null);
  $("saveBar").style.width = frac == null ? "" : `${Math.round(frac * 100)}%`;
  $("saveText").innerHTML = html;
  $("saveProgress").scrollIntoView({ block: "nearest" }); // que se vea aunque la ventana sea baja
}
$("resetBtn").addEventListener("click", () => resetSelection());
$("newSegBtn").addEventListener("click", () => {
  resetSelection();
  toast(t("Marca el inicio y el final del nuevo segmento en la ruta", "Mark the start and finish of the new segment on the route"));
});

function resetSelection() {
  $("saveProgress").hidden = true;
  S.editing = null; S.editOrig = null; S.preview = null;
  selLayer.clearLayers(); previewLayer.clearLayers(); startMarker = endMarker = null;
  $("segName").value = ""; $("force").checked = false; $("cpEvery").value = "auto";
  for (const opt of $("cpEvery").options) { opt.disabled = false; if (opt.value === "auto") opt.textContent = t("Automático", "Automatic"); }
  $("cpHint").textContent = t("Automático: 100 m si < 1,4 km · 200 m hasta 3 km · 300 m si > 3 km (también mínimo)", "Automatic: 100 m if < 1.4 km · 200 m up to 3 km · 300 m if > 3 km (also the minimum)");
  $("segTitle").textContent = t("Nuevo segmento", "New segment"); $("saveBtn").textContent = t("Guardar segmento", "Save segment");
  $("newSegBtn").hidden = true;
  if (S.track) setRange(null, null);
  renderSegList();
  if (location.hash.startsWith("#crear/")) history.replaceState(null, "", "#crear");
}

// ---------- carga de rutas ------------------------------------------------------------------
async function uploadTrack(file) {
  const fd = new FormData(); fd.append("file", file);
  $("trackInfo").textContent = t(`Leyendo ${file.name}…`, `Reading ${file.name}…`);
  try { showTrack(await api("POST", "/api/tracks", fd)); resetSelection(); }
  catch (e) { $("trackInfo").textContent = ""; toast(e.message, true); }
}
function showTrack(tr) {
  S.track = tr;
  $("segSection").classList.remove("disabled");
  $("trackInfo").innerHTML = `<b>${esc(tr.name)}</b> · ${fmtKm(tr.length_m)} · ${tr.points.length} ${t("puntos", "points")}` +
    (tr.has_ele ? "" : ` · <span class='ab'>${t("sin elevación", "no elevation")}</span>`) +
    (tr.has_time ? t(" · con tiempos", " · with times") : t(" · ruta planificada", " · planned route"));
  $("profileEmpty").hidden = true;
  drawTrack(); drawProfile();
}
$("trackFile").addEventListener("change", (e) => { if (e.target.files[0]) uploadTrack(e.target.files[0]); e.target.value = ""; });
const drop = $("drop");
for (const ev of ["dragover", "dragenter"]) document.addEventListener(ev, (e) => { e.preventDefault(); if (App.current === "crear") drop.classList.add("over"); });
for (const ev of ["dragleave", "drop"]) document.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); });
document.addEventListener("drop", (e) => {
  const f = e.dataTransfer.files[0];
  if (f && App.current === "crear") uploadTrack(f);
});

// ---------- perfil de elevación (interactivo) -------------------------------------------------
const cv = $("profile"), ctx = cv.getContext("2d");
const PAD = { l: 44, r: 12, t: 12, b: 22 };
let prof = null; // escala actual

function drawProfile() {
  const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
  if (!W || !H) return;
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
  const muted = cssVar("--muted"), border = cssVar("--border");

  ctx.font = "11px system-ui"; ctx.fillStyle = muted; ctx.strokeStyle = border; ctx.lineWidth = 1;
  const stepE = niceStep((hi - lo) / 4);
  for (let e = Math.ceil(lo / stepE) * stepE; e <= hi; e += stepE) {
    ctx.beginPath(); ctx.moveTo(PAD.l, y(e)); ctx.lineTo(W - PAD.r, y(e)); ctx.stroke();
    ctx.fillText(`${Math.round(e)} m`, 4, y(e) + 4);
  }
  const stepD = niceStep(L0 / Math.max(2, Math.floor((W - 56) / 60)));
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
        const g = smoothGrade(elev, i, step_m);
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

// ---------- lista de segmentos (para editar) ---------------------------------------------------
App.onSegments((segs) => { S.segments = segs; renderSegList(); });

function renderSaved() {
  savedLayers.clearLayers();
  for (const s of S.segments) {
    if (S.editing && S.editing.id === s.id) continue; // el que se edita ya se ve coloreado
    L.polyline(s.polyline, { color: "#7b3fe4", weight: 4, opacity: 0.75 })
      .bindTooltip(`${esc(s.name)} · ${fmtKm(s.length_m)} · ${t("clic para editar", "click to edit")}`, { sticky: true })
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
  if (!S.segments.length) { el.innerHTML = `<div class="muted small">${t("Todavía no hay segmentos.", "No segments yet.")}</div>`; return; }
  el.innerHTML = S.segments.map((s) => `
    <div class="item ${S.editing && S.editing.id === s.id ? "active" : ""}" data-id="${s.id}">
      <div class="top"><span class="name">${esc(s.name)}</span>
        <span class="pr">${s.record ? "PR " + fmtTime(s.record.time_s) : `<span class="muted">${t("sin PR", "no PR")}</span>`}</span></div>
      <div class="meta"><span>${fmtKm(s.length_m)} · +${Math.round(s.elev_gain_m)} m · ${dec(s.stats.avg_grade, 1)} % · v${s.version}</span>
        <span class="actions"><button class="icon" data-act="info" title="${t("PR, Media 6 y todas las pasadas", "PR, AVG 6 and every effort")}">${t("Pasadas", "Efforts")}</button>
        <button class="icon" data-act="del" title="${t("Eliminar", "Delete")}">${t("Borrar", "Delete")}</button></span></div>
    </div>`).join("");
}
$("segList").addEventListener("click", async (e) => {
  const item = e.target.closest(".item"); if (!item) return;
  const s = S.segments.find((x) => x.id === item.dataset.id);
  const act = e.target.dataset.act;
  if (act === "info") return go(`segmentos/${s.id}`);
  if (act === "del") return deleteSegment(s);
  editSegment(s.id);
});

async function deleteSegment(s) {
  if (!confirm(t(`¿Eliminar «${s.name}», su PR y todas sus pasadas? No se puede deshacer.`,
    `Delete “${s.name}”, its PR and all its efforts? This cannot be undone.`))) return false;
  try {
    await api("DELETE", `/api/segments/${s.id}`);
    if (S.editing && S.editing.id === s.id) resetSelection();
    await App.loadSegments(); toast(t("Segmento eliminado", "Segment deleted"));
    return true;
  } catch (err) { toast(err.message, true); return false; }
}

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
  $("segTitle").textContent = t(`Editar «${seg.name}»`, `Edit “${seg.name}”`);
  $("newSegBtn").hidden = false;
  $("saveBtn").textContent = t("Guardar cambios", "Save changes");
  $("segName").value = seg.name;
  if (src) $("cpEvery").value = src.checkpoint_every_m == null ? "auto" : String(src.checkpoint_every_m);
  const start = src ? src.start_m : S.start, end = src ? src.end_m : S.end;
  S.editOrig = { track_id: S.track.track_id, start, end, cp: $("cpEvery").value };
  setRange(start, end);
  if (fit) map.fitBounds(bboxBounds(seg.bbox), { padding: [60, 60] });
  renderSegList();
}

// Una actividad guardada (desde la pestaña Ruta), abierta como ruta para marcar un segmento.
async function openActivity(actId, hint = true) {
  $("trackInfo").textContent = t("Abriendo la actividad…", "Opening the activity…");
  try {
    showTrack(await api("POST", `/api/activities/${actId}/open`));
    resetSelection(); // deja el hash en #crear
    if (hint) toast(t("Marca el inicio y el final del segmento en la ruta", "Mark the start and finish of the segment on the route"));
    return true;
  } catch (e) { $("trackInfo").textContent = ""; toast(e.message, true); return false; }
}

// ---------- pestaña ----------------------------------------------------------------------------
$("cpHint").textContent = t("Automático: 100 m si < 1,4 km · 200 m hasta 3 km · 300 m si > 3 km (también mínimo)", "Automatic: 100 m if < 1.4 km · 200 m up to 3 km · 300 m if > 3 km (also the minimum)");
let createFirstShow = true;
App.tabs.crear = {
  show(segId) {
    map.invalidateSize(); drawProfile();
    if (segId === "subidas") $("climbBox").open = true; // #crear/subidas
    else if (segId && segId.startsWith("act:")) openActivity(segId.slice(4));
    else if (segId && !(S.editing && S.editing.id === segId)) editSegment(segId);
    else if (!segId && createFirstShow && !S.track && savedLayers.getLayers().length) {
      map.fitBounds(L.featureGroup(savedLayers.getLayers()).getBounds(), { padding: [40, 40] });
    }
    createFirstShow = false;
  },
};
