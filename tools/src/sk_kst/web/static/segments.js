"use strict";
// Pestaña 2: todos los segmentos en el mapa, y el detalle de uno: perfil, PR, Media 6 y pasadas.

const SG = { selected: null, detail: null, first: true, editSplits: null, openSplits: new Set() };
const segMap = makeMap("segMap");
const allLayer = L.layerGroup().addTo(segMap);     // todos los segmentos (vista general)
const focusLayer = L.layerGroup().addTo(segMap);   // el elegido, con contexto y colores
const segHover = L.circleMarker([0, 0], { radius: 6, color: "#fff", weight: 2, fillColor: "#e8542f", fillOpacity: 1, interactive: false });
let segCum = null; // distancias acumuladas de la polilínea del elegido

const segChart = new ElevationChart($("segProfile"), $("segProfileTip"), (m) => {
  if (m == null || !SG.detail) return segHover.remove();
  const poly = SG.detail.segment.polyline;
  segHover.setLatLng(pointAtDist(poly.map((p, i) => [p[0], p[1], null, segCum[i]]), m)).addTo(segMap);
});

App.onSegments((segs) => {
  $("segCount2").textContent = segs.length || "";
  renderBrowse(segs);
  drawAll(segs);
  if (SG.selected && !segs.some((s) => s.id === SG.selected)) clearDetail();
});

function drawAll(segs) {
  allLayer.clearLayers();
  for (const s of segs) {
    const sel = s.id === SG.selected;
    if (sel) continue; // el elegido va en focusLayer
    L.polyline(s.polyline, { color: "#7b3fe4", weight: 5, opacity: SG.selected ? 0.45 : 0.85 })
      .bindTooltip(`${esc(s.name)} · ${fmtKm(s.length_m)}${s.record ? " · PR " + fmtTime(s.record.time_s) : ""}`, { sticky: true })
      .on("click", (e) => { L.DomEvent.stop(e); go(`segmentos/${s.id}`); })
      .addTo(allLayer);
    L.circleMarker([s.start.lat, s.start.lon], { radius: 5, color: "#fff", weight: 2, fillColor: "#1f8a3e", fillOpacity: 1 })
      .on("click", () => go(`segmentos/${s.id}`)).addTo(allLayer);
  }
}

function renderBrowse(segs) {
  const el = $("segBrowse");
  if (!segs.length) {
    el.innerHTML = `<div class="muted small">${t('Todavía no hay segmentos. Créalos en <a href="#crear">Crear segmentos</a>, o empieza por las <a href="#crear/subidas">subidas que repites</a>.',
      'No segments yet. Create them in <a href="#crear">Create segments</a>, or start with the <a href="#crear/subidas">climbs you repeat</a>.')}</div>`;
    return;
  }
  el.innerHTML = segs.map((s) => `
    <div class="item ${s.id === SG.selected ? "active" : ""}" data-id="${s.id}">
      <div class="top"><span class="name">${esc(s.name)}</span>
        <span class="pr">${s.record ? "PR " + fmtTime(s.record.time_s) : `<span class="muted">${t("sin PR", "no PR")}</span>`}</span></div>
      <div class="meta"><span>${fmtKm(s.length_m)} · +${Math.round(s.elev_gain_m)} m · ${dec(s.stats.avg_grade, 1)} %</span>
        <span class="avg">${s.average ? `AVG <b>${fmtTime(s.average.time_s)}</b>` : ""}</span></div>
    </div>`).join("");
}
$("segBrowse").addEventListener("click", (e) => {
  const item = e.target.closest(".item");
  if (item) go(`segmentos/${item.dataset.id}`);
});

function clearDetail() {
  SG.selected = null; SG.detail = null; segCum = null; SG.editSplits = null;
  focusLayer.clearLayers(); segHover.remove();
  segChart.set(null);
  $("segLegend").hidden = true;
  $("segProfileEmpty").hidden = false;
  $("segDetail").innerHTML = `<div class="empty muted">${t("Elige un segmento de la lista o del mapa.", "Pick a segment from the list or the map.")}</div>`;
  renderBrowse(App.segments); drawAll(App.segments);
}

async function selectSegment(id) {
  let d;
  try { d = await api("GET", `/api/segments/${id}/detail`); }
  catch (e) { toast(e.message, true); return clearDetail(); }
  if (id !== SG.selected) SG.editSplits = null;
  SG.selected = id; SG.detail = d;
  renderBrowse(App.segments); drawAll(App.segments);
  drawFocus(d);
  renderDetail(d);
}

function drawFocus(d) {
  focusLayer.clearLayers(); segHover.remove();
  const s = d.segment;
  // Contexto: hasta 250 m antes y después, en gris discontinuo, con flecha del sentido.
  for (const piece of [d.context.before, d.context.after]) {
    if (piece.length < 2) continue;
    L.polyline(piece, { color: "#fff", weight: 8, opacity: 0.9, interactive: false }).addTo(focusLayer);
    L.polyline(piece, { color: "#2f3542", weight: 4, opacity: 0.9, dashArray: "8 7", interactive: false }).addTo(focusLayer);
  }
  segCum = drawGradeLine(focusLayer, s.polyline, s.profile, 7);
  for (const c of s.checkpoints) {
    L.circleMarker([c.lat, c.lon], { radius: 4, color: "#111", weight: 2, fillColor: "#fff", fillOpacity: 1 })
      .bindTooltip(`Checkpoint · ${fmtKm(c.dist_m)}`).addTo(focusLayer);
  }
  arrows(s.polyline, segCum).forEach((a) => a.addTo(focusLayer));
  splitLayer.addTo(focusLayer);
  L.marker([s.start.lat, s.start.lon], { icon: pinIcon("start"), interactive: false }).addTo(focusLayer);
  L.marker([s.end.lat, s.end.lon], { icon: pinIcon("end"), interactive: false }).addTo(focusLayer);
  const all = [...s.polyline, ...d.context.before, ...d.context.after];
  segMap.fitBounds(L.latLngBounds(all), { padding: [50, 50] });

  const elev = s.profile.elev, step = s.profile.step_m;
  segChart.set(elev.map((e, i) => [Math.min(i * step, s.length_m), e]), { grade: s.profile });
  $("segProfileEmpty").hidden = true;
  $("segLegend").innerHTML = gradeLegendHTML(); $("segLegend").hidden = false;
  drawSplits();
}

// ---------- parciales ----------------------------------------------------------------------------
const splitLayer = L.layerGroup();
const SPL = t("P", "S"); // P1, P2… en español; S1, S2… (split) en inglés, como en el Karoo
const splitLabel = (i, sp) => `${SPL}${i + 1}${sp && sp.name ? " · " + esc(sp.name) : ""}`;
const currentSplits = () => SG.editSplits || (SG.detail && SG.detail.segment.splits) || [];

// Marcas en el perfil y en el mapa (las que se están editando, si se edita).
function drawSplits() {
  splitLayer.clearLayers();
  if (!SG.detail || !segCum) return;
  const poly = SG.detail.segment.polyline, P = poly.map((p, i) => [p[0], p[1], null, segCum[i]]);
  const sp = currentSplits().filter((x) => Number.isFinite(x.dist_m));
  segChart.markers = sp.map((x, i) => ({ m: x.dist_m, color: "#111", label: `${SPL}${i + 1}` }));
  segChart.draw();
  sp.forEach((x, i) => L.marker(pointAtDist(P, x.dist_m), { interactive: false, icon: L.divIcon({ className: "",
    iconSize: [28, 18], iconAnchor: [14, 9], html: `<div class="splitPin">${SPL}${i + 1}</div>` }) }).addTo(splitLayer));
}

// Clic en el perfil mientras se editan: un parcial nuevo ahí (redondeado a 10 m).
$("segProfile").addEventListener("click", (e) => {
  if (!SG.editSplits || !segChart.scale) return;
  const m = Math.round(segChart.mAt(e.offsetX) / 10) * 10;
  SG.editSplits.push({ dist_m: m, name: "" });
  SG.editSplits.sort((a, b) => a.dist_m - b.dist_m);
  renderDetail(SG.detail); drawSplits();
});

function sectorsOf(cum) { return cum.map((v, i) => v - (i ? cum[i - 1] : 0)); }
function cumOf(secs) { let a = 0; return secs.map((v) => (a += v)); }

// Detalle plegable de una pasada: acumulado y tramo en cada parcial, y la diferencia con el PR y la AVG
// en ese punto (en verde el tramo que es tu mejor).
function passSplitsHTML(d, p) {
  const sec = d.sectors, cum = p.splits_s, n = cum.length;
  const prCum = sec && sec.pr ? cumOf(sec.pr) : null, avgCum = sec && sec.average ? cumOf(sec.average) : null;
  // Cabecera corta (P1…P5, Meta): el nombre del parcial, solo al pasar el ratón.
  const sp = d.segment.splits || [];
  const head = cum.map((_, k) => (k < n - 1
    ? `<span${sp[k] && sp[k].name ? ` title="${esc(sp[k].name)}"` : ""}>${SPL}${k + 1}</span>` : t("Meta", "Finish")));
  const row = (label, cells) => `<tr><th>${label}</th>${cells.map((c) => `<td>${c}</td>`).join("")}</tr>`;
  const deltas = (ref) => cum.map((v, k) => {
    const dl = v - ref[k], cls = Math.round(dl) > 0 ? "ab" : Math.round(dl) < 0 ? "better" : "muted";
    return `<span class="${cls}">${fmtDelta(dl)}</span>`;
  });
  const secs = sectorsOf(cum).map((v, k) => {
    const b = sec && sec.best[k];
    return `<span class="${b && b.achieved_at === p.achieved_at ? "better" : ""}">${fmtTime(v)}</span>`;
  });
  return `<table class="passSplits"><thead><tr><th></th>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>
    ${row(t("Acumulado", "Cumulative"), cum.map(fmtTime))}
    ${row(t("Tramo", "Sector"), secs)}
    ${prCum && !p.is_pr ? row("Δ PR", deltas(prCum)) : ""}
    ${avgCum ? row("Δ AVG", deltas(avgCum)) : ""}
  </tbody></table>`;
}

function splitsHTML(d) {
  const s = d.segment, sp = s.splits || [];
  if (SG.editSplits) {
    const rows = SG.editSplits.map((x, i) => `<tr>
        <td class="n">${SPL}${i + 1}</td>
        <td><input type="number" step="0.01" min="0" data-split-km="${i}" value="${(x.dist_m / 1000).toFixed(2)}"> km</td>
        <td><input type="text" maxlength="40" data-split-name="${i}" value="${esc(x.name || "")}" placeholder="${t("nombre (opcional)", "name (optional)")}"></td>
        <td class="r"><button class="icon" data-split-del="${i}" title="${t("Quitar", "Remove")}">✕</button></td></tr>`).join("");
    return `<section>
      <h2>${t("Parciales", "Splits")}</h2>
      <p class="hint">${t("Haz clic en el perfil para añadir un parcial (hasta 5, a más de 100 m de la salida y la meta y con 200 m entre ellos). " +
        "No cambia la versión: el PR y las pasadas se conservan.",
        "Click on the profile to add a split (up to 5, more than 100 m from the start and the finish and 200 m apart). " +
        "The version does not change: the PR and efforts are kept.")}</p>
      ${rows ? `<table class="passes splitEdit"><tbody>${rows}</tbody></table>` : `<p class="muted small">${t("Ninguno todavía.", "None yet.")}</p>`}
      <div class="buttons"><button class="primary" data-act="splits-save">${t("Guardar parciales", "Save splits")}</button>
        <button data-act="splits-cancel">${t("Cancelar", "Cancel")}</button></div>
    </section>`;
  }
  if (!sp.length) {
    return `<section>
      <h2>${t("Parciales", "Splits")}</h2>
      <p class="muted small">${t("Marca puntos intermedios para ver tus tiempos de paso y tus mejores tramos.",
        "Mark intermediate points to see your split times and your best sectors.")}</p>
      <div class="buttons"><button data-act="splits-edit">${t("Añadir parciales", "Add splits")}</button></div>
    </section>`;
  }
  const sec = d.sectors, bounds = [0, ...sp.map((x) => x.dist_m), s.length_m];
  const names = [t("Salida", "Start"), ...sp.map((x, i) => splitLabel(i, x)), t("Meta", "Finish")];
  const cell = (v) => (v == null ? '<span class="muted">--</span>' : fmtTime(v));
  // Debajo del tramo, el acumulado desde la salida (el tiempo de paso en ese punto).
  const prCum = sec.pr ? cumOf(sec.pr) : null, avgCum = sec.average ? cumOf(sec.average) : null;
  const withCum = (v, c, i) => cell(v) + (v != null && c && i > 0
    ? `<br><span class="muted small" title="${t("Acumulado desde la salida", "Cumulative from the start")}">Σ ${fmtTime(c[i])}</span>` : "");
  const rows = bounds.slice(1).map((b, i) => {
    const best = sec.best[i];
    return `<tr><td>${names[i]} → ${names[i + 1]}<br><span class="muted small">${fmtKm(b - bounds[i])} · ${fmtKm(b)}</span></td>
      <td class="t">${withCum(sec.pr && sec.pr[i], prCum, i)}</td>
      <td class="t">${best ? `<b class="better">${fmtTime(best.time_s)}</b><br><span class="muted small">${fmtDate(best.achieved_at)}</span>` : cell(null)}</td>
      <td class="t">${withCum(sec.average && sec.average[i], avgCum, i)}</td></tr>`;
  }).join("");
  const rec = s.record, ideal = sec.ideal_s;
  const missing = sec.fillable;
  return `<section>
    <h2>${t("Parciales", "Splits")} <span class="badge">${sp.length}</span></h2>
    <table class="passes sectors"><thead><tr><th>${t("Tramo", "Sector")}</th><th>PR</th><th>${t("Mejor", "Best")}</th><th>AVG</th></tr></thead>
      <tbody>${rows}</tbody>
      ${ideal != null ? `<tfoot><tr><td title="${t("Suma de tus mejores tramos", "Sum of your best sectors")}"><b>${t("Ideal", "Ideal")}</b></td>
        <td></td><td class="t"><b>${fmtTime(ideal)}</b>${rec ? `<br>${deltaTag(ideal - rec.time_s, "PR")}` : ""}</td><td></td></tr></tfoot>` : ""}
    </table>
    ${missing > 0 ? `<p class="hint">${t(`${plural(missing, "pasada antigua no tiene", "pasadas antiguas no tienen")} tiempos de paso: pulsa «Buscar pasadas» para completarlas.`,
      `${plural(missing, "", "", "old effort has", "old efforts have")} no split times: press “Find efforts” to fill them in.`)}</p>` : ""}
    <div class="buttons"><button data-act="splits-edit">${t("Editar parciales", "Edit splits")}</button></div>
  </section>`;
}

// Flechas pequeñas a lo largo del segmento para ver el sentido.
function arrows(poly, cum) {
  const L0 = cum[cum.length - 1], out = [], n = Math.max(1, Math.min(6, Math.round(L0 / 400)));
  for (let k = 1; k <= n; k++) {
    const s = (k / (n + 1)) * L0;
    let i = 1; while (i < poly.length - 1 && cum[i] < s) i++;
    const a = poly[i - 1], b = poly[i];
    const ang = Math.atan2((b[1] - a[1]) * Math.cos(a[0] * DEG), b[0] - a[0]) / DEG; // rumbo
    const f = (s - cum[i - 1]) / ((cum[i] - cum[i - 1]) || 1);
    const p = [a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])];
    out.push(L.marker(p, { interactive: false, icon: L.divIcon({ className: "", iconSize: [14, 14], iconAnchor: [7, 7],
      html: `<div class="arrow" style="transform: rotate(${ang}deg)">▲</div>` }) }));
  }
  return out;
}

// Tendencia: media de las 6 últimas frente a la de las 10 últimas (negativo = vas más rápido).
function trendHTML(tr) {
  if (!tr) return `<div class="trend muted" title="${t("Hacen falta al menos 7 pasadas", "At least 7 efforts are needed")}">` +
    `${t("tendencia: faltan pasadas", "trend: not enough efforts")}</div>`;
  const pct = dec(Math.abs(tr.pct), 1);
  const title = t(`Media de las 6 últimas ${fmtTime(tr.avg6_s)} · de las ${tr.n10} últimas ${fmtTime(tr.avg10_s)}`,
    `Average of the last 6 ${fmtTime(tr.avg6_s)} · of the last ${tr.n10} ${fmtTime(tr.avg10_s)}`);
  if (Math.abs(tr.delta_s) < 1) return `<div class="trend muted" title="${title}">${t("→ estable", "→ steady")}</div>`;
  return tr.delta_s < 0
    ? `<div class="trend better" title="${title}">${t(`↓ mejorando ${fmtTime(-tr.delta_s)} (${pct} %) frente a las ${tr.n10} últimas`,
      `↓ improving ${fmtTime(-tr.delta_s)} (${pct} %) against the last ${tr.n10}`)}</div>`
    : `<div class="trend worse" title="${title}">${t(`↑ empeorando ${fmtTime(tr.delta_s)} (${pct} %) frente a las ${tr.n10} últimas`,
      `↑ getting slower ${fmtTime(tr.delta_s)} (${pct} %) against the last ${tr.n10}`)}</div>`;
}

// Diferencia de una pasada con una referencia (PR o la AVG actual): rojo si más lenta, verde si más rápida.
function deltaTag(delta, label) {
  if (delta == null) return "";
  const cls = Math.round(delta) > 0 ? "ab" : Math.round(delta) < 0 ? "better" : "muted";
  return `<span class="delta small ${cls}">${fmtDelta(delta)} ${label}</span>`;
}

function renderDetail(d) {
  const s = d.segment, st = s.stats, passes = d.passes;
  const rec = s.record, avg = s.average;
  // Las más recientes arriba; el número sigue siendo el orden cronológico (1 = la primera).
  const rows = passes.map((p, i) => [p, i]).reverse().map(([p, i]) => `
    <tr class="${p.is_pr ? "isPr" : ""}">
      <td class="n muted">${i + 1}</td>
      <td>${fmtDate(p.achieved_at)}<br><span class="muted small">${new Date(p.achieved_at).toLocaleTimeString(LOCALE, { hour: "2-digit", minute: "2-digit" })}</span></td>
      <td class="t"><b>${fmtTime(p.time_s)}</b>${p.is_pr ? '<span class="prtag">PR</span>' : ""}
        <br>${deltaTag(p.is_pr ? null : p.delta_pr_s, "PR")}${avg ? deltaTag(p.time_s - avg.time_s, "AVG") : ""}
        ${p.stop_s ? `<br><span class="muted small" title="${t("Con parada: no cuenta para la tendencia ni la Evolución, ni para la Media 6 si hay bastantes sin ella", "With a stop: not counted in the trend or Progress, nor in AVG 6 if there are enough without one")}">${stopText(p.time_s, p.stop_s)}</span>` : ""}
        ${p.splits_s ? `<br><button class="link small splitToggle" data-split-toggle="${p.achieved_at}" aria-expanded="${SG.openSplits.has(p.achieved_at)}">` +
          `<span class="tri">▸</span> ${t("parciales", "splits")}</button>` : ""}</td>
      <td>${p.in_average ? `<span class="avgtag" title="${t("Cuenta para la Media 6", "Counts towards AVG 6")}">AVG</span>` : ""}</td>
      <td class="r">${p.activity_id
        ? `<button class="icon" data-route="${p.activity_id}" title="${t("Ver la ruta completa de ese día", "See that day's full route")}">${t("Ver ruta", "View route")}</button>`
        : `<span class="muted small" title="${esc(p.source === "karoo"
          ? t("Pasada registrada en el Karoo: no hay actividad guardada", "Effort recorded on the Karoo: no saved activity")
          : t("La actividad no está en tu carpeta de actividades", "The activity is not in your activities folder"))}">${p.source === "karoo" ? "Karoo" : t("sin ruta", "no route")}</span>`}</td>
    </tr>${p.splits_s ? `<tr class="splitRow"${SG.openSplits.has(p.achieved_at) ? "" : " hidden"}><td colspan="5">${passSplitsHTML(d, p)}</td></tr>` : ""}`).join("");
  $("segDetail").innerHTML = `
    <section>
      <h2 class="title">${esc(s.name)}</h2>
      <div class="stats">
        ${[[fmtKm(s.length_m), t("distancia", "distance")], [`+${Math.round(s.elev_gain_m)} m`, t("desnivel", "elevation")],
           [`${dec(st.avg_grade, 1)} %`, t("pendiente media", "average grade")], [`${dec(st.max_grade, 1)} %`, t("máx. (100 m)", "max (100 m)")],
           [String(s.checkpoints.length), "checkpoints"], [`v${s.version}`, t("versión", "version")]]
          .map(([v, l]) => `<div class="stat"><b>${esc(v)}</b><span>${l}</span></div>`).join("")}
      </div>
      <div class="refs">
        <div class="ref"><span>PR</span><b>${rec ? fmtTime(rec.time_s) : "--"}</b>
          <small class="muted">${rec ? fmtDate(rec.achieved_at) : t("sin pasadas", "no efforts")}</small></div>
        <div class="ref"><span>${t("AVG · Media 6", "AVG · last 6")}</span><b>${avg ? fmtTime(avg.time_s) : "--"}</b>
          <small class="muted">${avg ? plural(avg.count, "pasada", "últimas pasadas", "effort", "latest efforts") : t("sin pasadas", "no efforts")}</small>
          ${trendHTML(d.trend)}</div>
      </div>
      <div class="buttons">
        <button data-act="edit">${t("Editar", "Edit")}</button>
        <button data-act="rescan" title="${t("Busca este segmento en todas tus actividades guardadas", "Looks for this segment in all your saved activities")}">${t("Buscar pasadas", "Find efforts")}</button>
        <button data-act="del">${t("Borrar", "Delete")}</button>
      </div>
    </section>
    ${splitsHTML(d)}
    ${repeatDaysHTML(passes)}
    ${passes.length > 1 ? `<section><details id="evBox" ${EV.open ? "open" : ""}><summary>${t("Evolución", "Progress")}</summary>
      <div id="evBody"></div></details></section>` : ""}
    <section>
      <h2>${t("Pasadas", "Efforts")} <span class="badge">${passes.length}</span></h2>
      ${passes.length ? `<p class="hint">${t('Las más recientes arriba. <span class="avgtag">AVG</span> marca las que forman la Media 6: las 6 últimas sin paradas.',
          'Most recent on top. <span class="avgtag">AVG</span> marks the ones that make up AVG 6: the last 6 without stops.')}</p>
        <table class="passes"><thead><tr><th></th><th>${t("Fecha", "Date")}</th><th>${t("Tiempo", "Time")}</th><th></th><th></th></tr></thead><tbody>${rows}</tbody></table>`
        : `<p class="muted small">${t('Ninguna todavía. Añade actividades en <a href="#actividades">Actividades</a> o pulsa «Buscar pasadas».',
          'None yet. Add activities in <a href="#actividades">Activities</a> or press “Find efforts”.')}</p>`}
    </section>`;
  const box = $("evBox");
  if (box) {
    box.addEventListener("toggle", () => {
      EV.open = box.open;
      try { localStorage.setItem("skkst-evolution-open", EV.open ? "1" : ""); } catch { /* sin almacenamiento */ }
      if (EV.open) loadEvolution(s.id);
    });
    if (EV.open) loadEvolution(s.id);
  }
}

// ---------- evolución: el tiempo al mismo pulso, año a año -------------------------------------
const EV = { open: false };
try { EV.open = localStorage.getItem("skkst-evolution-open") === "1"; } catch { /* sin almacenamiento */ }

async function loadEvolution(id) {
  $("evBody").innerHTML = `<p class="muted small">${t("Calculando…", "Calculating…")}</p>`;
  let e;
  try { e = (await api("GET", `/api/segments/${id}/evolution`)).evolution; }
  catch (err) { if ($("evBody")) $("evBody").innerHTML = `<p class="ab small">${esc(err.message)}</p>`; return; }
  if (SG.selected !== id || !$("evBody")) return; // se eligió otro mientras calculaba
  if (!e) {
    $("evBody").innerHTML = `<p class="muted small">${t("Ninguna pasada tiene pulso: no se puede comparar tu forma.", "No effort has heart rate: your fitness cannot be compared.")}</p>`;
    return;
  }
  const stops = e.points.filter((p) => p.stop_s).length, missing = e.points.filter((p) => !p.same_hr_s && !p.stop_s).length, at = t(`a ${e.ref_hr} ppm`, `at ${e.ref_hr} bpm`);
  $("evBody").innerHTML = `${evHeadline(e, at)}
    <div class="evChart"><svg viewBox="0 0 368 170" role="img" aria-label="${t("Tiempo al mismo pulso en cada pasada y mediana de cada año", "Time at the same heart rate for each effort and median of each year")}">${evChart(e)}</svg></div>
    <p class="hint">${t(`Cada punto es una pasada, pasada a tiempo ${at}; la línea, la mediana de cada año. Más arriba es mejor: más rápido con el mismo pulso. Clic en un punto para ver esa salida.`,
      `Each dot is an effort, converted to time ${at}; the line is each year's median. Higher is better: faster at the same heart rate. Click a dot to see that ride.`)}</p>
    ${evTable(e, at)}
    ${missing ? `<p class="hint">${t(`${plural(missing, "pasada", "pasadas", "", "")} sin pulso o muy suaves: no cuentan ${at}.`, `${plural(missing, "", "", "effort", "efforts")} without heart rate or very easy: not counted ${at}.`)}</p>` : ""}
    ${stops ? `<p class="hint">${t(`${plural(stops, "pasada", "pasadas", "", "")} con una parada de 20 segundos o más: no cuentan aquí.`, `${plural(stops, "", "", "effort", "efforts")} with a stop of 20 seconds or more: not counted here.`)}</p>` : ""}`;
}

function evHeadline(e, at) {
  const c = e.change;
  if (!c) return `<p class="muted small">${t("Faltan pasadas con pulso en los últimos 12 meses para comparar.", "Not enough efforts with heart rate in the last 12 months to compare.")}</p>`;
  const pct = c.pct == null ? "" : dec(Math.abs(c.pct), Math.abs(c.pct) < 10 ? 1 : 0);
  const verdict = c.trend === "better" ? `<b class="better">${t(`${pct} % más rápido`, `${pct}% faster`)}</b>`
    : c.trend === "worse" ? `<b class="ab">${t(`${pct} % más lento`, `${pct}% slower`)}</b>` : `<b>${t("casi igual", "about the same")}</b>`;
  const versus = c.trend ? `${verdict} ${t(`que los 12 meses anteriores (${fmtTime(c.before_s)})`, `than the 12 months before (${fmtTime(c.before_s)})`)}`
    : t("faltan pasadas para compararlo con el año anterior", "not enough efforts to compare with the year before");
  const best = c.best_year ? t(` Tu mejor año: ${c.best_year} (${fmtTime(c.best_s)}).`, ` Your best year: ${c.best_year} (${fmtTime(c.best_s)}).`) : "";
  return `<p class="evHead"><span class="evBig">${fmtTime(c.now_s)}</span> ${at}<br>
    <span class="small">${t("Últimos 12 meses", "Last 12 months")}: ${versus}.${best}</span></p>`;
}

function evChart(e) {
  const P = e.points.filter((p) => p.same_hr_s), W = 368, H = 170, M = { l: 40, r: 8, t: 8, b: 20 };
  const v = P.map((p) => p.same_hr_s).sort((a, b) => a - b), q = (f) => v[Math.min(v.length - 1, Math.floor(v.length * f))];
  // Las pasadas rarísimas (paradas largas) se quedan en el borde, sin aplastar a las demás.
  const pad = Math.max(5, (q(0.95) - v[0]) * 0.08), lo = v[0] - pad, hi = q(0.95) + pad;
  const y0 = Number(P[0].achieved_at.slice(0, 4)), y1 = Number(P[P.length - 1].achieved_at.slice(0, 4)) + 1;
  const x = (yr) => M.l + ((yr - y0) / (y1 - y0)) * (W - M.l - M.r);
  const y = (s) => M.t + ((Math.min(hi, s) - lo) / (hi - lo)) * (H - M.t - M.b); // rápido arriba
  const yearOf = (iso) => { const d = new Date(iso), a = Date.UTC(d.getUTCFullYear(), 0), b = Date.UTC(d.getUTCFullYear() + 1, 0); return d.getUTCFullYear() + (d - a) / (b - a); };
  const step = [5, 10, 15, 30, 60, 120, 300, 600].find((s) => (hi - lo) / s <= 5) || 900;
  let s = "";
  for (let k = Math.ceil(lo / step) * step; k <= hi; k += step) {
    s += `<line x1="${M.l}" x2="${W - M.r}" y1="${y(k)}" y2="${y(k)}" class="evGrid"/><text x="${M.l - 5}" y="${y(k) + 4}" text-anchor="end">${fmtTime(k)}</text>`;
  }
  const every = Math.ceil((y1 - y0) / 6);
  for (let k = y0; k < y1; k += every) s += `<text x="${x(k + 0.5)}" y="${H - 4}" text-anchor="middle">${k}</text>`;
  s += P.map((p) => `<circle cx="${x(yearOf(p.achieved_at)).toFixed(1)}" cy="${y(p.same_hr_s).toFixed(1)}" r="3.2" class="evDot${p.activity_id ? " link" : ""}" data-act-id="${p.activity_id || ""}">
    <title>${fmtDate(p.achieved_at)}: ${fmtTime(p.time_s)} ${t("a", "at")} ${Math.round(p.avg_hr)} ${t("ppm", "bpm")} → ${fmtTime(p.same_hr_s)} ${t("a", "at")} ${e.ref_hr}</title></circle>`).join("");
  const med = e.years.filter((k) => k.same_hr_s).map((k) => [x(Number(k.year) + 0.5).toFixed(1), y(k.same_hr_s).toFixed(1), k]);
  s += `<polyline class="evLine" points="${med.map((m) => `${m[0]},${m[1]}`).join(" ")}"/>`;
  s += med.map((m) => `<circle cx="${m[0]}" cy="${m[1]}" r="4.5" class="evMed"><title>${m[2].year}: ${fmtTime(m[2].same_hr_s)} (${plural(m[2].with_hr, "pasada", "pasadas", "effort", "efforts")})</title></circle>`).join("");
  return s;
}

function evTable(e, at) {
  const watts = e.years.some((k) => k.w_kg);
  const best = e.change && e.change.best_year;
  return `<table class="passes evTable"><thead><tr><th>${t("Año", "Year")}</th><th>${t("Mejor", "Best")}</th><th title="${t("Tiempo y pulso medianos del año", "Median time and heart rate of the year")}">${t("Normal", "Typical")}</th>
      <th>${at}</th>${watts ? `<th title="${t("Estimados por lo que subes y tu peso de entonces", "Estimated from your climbing speed and your weight then")}">≈ W/kg</th>` : ""}</tr></thead><tbody>` +
    [...e.years].reverse().map((k) => `<tr class="${k.year === best ? "isPr" : ""}"><td>${k.year}<br><span class="muted small">${plural(k.passes, "pasada", "pasadas", "effort", "efforts")}</span></td>
      <td class="t">${fmtTime(k.best_s)}</td>
      <td class="t">${fmtTime(k.median_s)}${k.avg_hr ? `<br><span class="muted small">${k.avg_hr} ${t("ppm", "bpm")}</span>` : ""}</td>
      <td class="t">${k.same_hr_s ? `<b>${fmtTime(k.same_hr_s)}</b>` : '<span class="muted">--</span>'}</td>
      ${watts ? `<td class="t">${k.w_kg ? dec(k.w_kg, 1) : "--"}${k.watts ? `<br><span class="muted small">${k.watts} W</span>` : ""}</td>` : ""}</tr>`).join("") + "</tbody></table>";
}
$("segDetail").addEventListener("click", (e) => { if (e.target.dataset.actId) go(`ruta/${e.target.dataset.actId}`); });

$("segDetail").addEventListener("click", async (e) => {
  const b = e.target.closest("button"); if (!b || !SG.detail) return;
  const s = SG.detail.segment;
  if (b.dataset.route) return go(`ruta/${b.dataset.route}`);
  if (b.dataset.splitToggle) {
    const k = b.dataset.splitToggle, open = !SG.openSplits.has(k);
    if (open) SG.openSplits.add(k); else SG.openSplits.delete(k);
    b.setAttribute("aria-expanded", String(open));
    b.closest("tr").nextElementSibling.hidden = !open;
    return;
  }
  if (b.dataset.splitDel != null) {
    SG.editSplits.splice(Number(b.dataset.splitDel), 1);
    renderDetail(SG.detail); drawSplits(); return;
  }
  if (b.dataset.act === "splits-edit") {
    SG.editSplits = (s.splits || []).map((x) => ({ dist_m: x.dist_m, name: x.name || "" }));
    renderDetail(SG.detail); drawSplits(); return;
  }
  if (b.dataset.act === "splits-cancel") { SG.editSplits = null; renderDetail(SG.detail); drawSplits(); return; }
  if (b.dataset.act === "splits-save") {
    b.disabled = true;
    try {
      const d = await api("PUT", `/api/segments/${s.id}/splits`, { splits: SG.editSplits });
      SG.editSplits = null; SG.detail = d;
      renderDetail(d); drawSplits();
      await App.loadSegments();
      toast(t("Parciales guardados: irán al Karoo en la próxima sincronización", "Splits saved: they will go to the Karoo on the next sync"));
    } catch (err) { toast(err.message, true); b.disabled = false; }
    return;
  }
  if (b.dataset.act === "edit") return go(`crear/${s.id}`);
  if (b.dataset.act === "del") { if (await deleteSegment(s)) go("segmentos"); return; }
  if (b.dataset.act === "rescan") {
    b.disabled = true; b.textContent = t("Buscando…", "Searching…");
    try {
      const { job } = await api("POST", `/api/segments/${s.id}/rescan`);
      const st = await pollJob(job, (st) => { b.textContent = t(`Buscando… ${st.done} de ${st.files}`, `Searching… ${st.done} of ${st.files}`); });
      const added = st.result.passes_added;
      toast(added ? t(`${plural(added, "pasada nueva", "pasadas nuevas")} en ${st.files} actividades cercanas`,
          `${plural(added, "", "", "new effort", "new efforts")} in ${st.files} nearby activities`)
        : t(`Nada nuevo (${st.files} actividades pasan cerca)`, `Nothing new (${st.files} activities pass nearby)`));
      await App.loadSegments(); await selectSegment(s.id);
    } catch (err) { toast(err.message, true); b.disabled = false; b.textContent = t("Buscar pasadas", "Find efforts"); }
  }
});

// Edición de los parciales: distancia (km) y nombre.
$("segDetail").addEventListener("change", (e) => {
  if (!SG.editSplits) return;
  const el = e.target;
  if (el.dataset.splitKm != null) {
    SG.editSplits[Number(el.dataset.splitKm)].dist_m = Math.round(Number(el.value) * 1000);
    SG.editSplits.sort((a, b) => a.dist_m - b.dist_m);
    renderDetail(SG.detail); drawSplits();
  }
});
$("segDetail").addEventListener("input", (e) => {
  if (SG.editSplits && e.target.dataset.splitName != null) SG.editSplits[Number(e.target.dataset.splitName)].name = e.target.value;
});

// ---------- buscar pasadas de todos los segmentos ------------------------------------------------
async function rescanAll() {
  const b = $("rescanAllBtn");
  b.disabled = true;
  $("rescanAll").hidden = false; $("rescanBar").style.width = "0%";
  $("rescanText").textContent = t("Empezando…", "Starting…");
  try {
    const { job } = await api("POST", "/api/segments/rescan-all");
    for (;;) {
      const st = await api("GET", `/api/jobs/${job}`);
      if (st.state === "error") throw new Error(st.error || t("La búsqueda falló", "The search failed"));
      $("rescanBar").style.width = `${st.files ? Math.round((st.done / st.files) * 100) : 100}%`;
      if (st.state === "done") {
        const r = st.result;
        $("rescanText").innerHTML = t(`<b>Terminado</b>: ${st.files} actividades pasan cerca de tus segmentos · `,
            `<b>Done</b>: ${st.files} activities pass near your segments · `) +
          (r.passes_added ? `<b>${r.passes_added}</b> ${r.passes_added === 1 ? t("pasada nueva", "new effort") : t("pasadas nuevas", "new efforts")}`
            : t("nada nuevo", "nothing new")) +
          (st.errors ? ` · <span class="ab">${st.errors} ${t("con error", "with errors")}</span>` : "");
        break;
      }
      $("rescanText").innerHTML = t(`Actividad <b>${st.done}</b> de <b>${st.files}</b>`, `Activity <b>${st.done}</b> of <b>${st.files}</b>`) + `<br><span class="muted">${esc(st.current || "")}</span>`;
      await new Promise((r) => setTimeout(r, 500));
    }
    await App.loadSegments();
    if (SG.selected) await selectSegment(SG.selected);
  } catch (e) {
    $("rescanText").innerHTML = `<span class="ab">${esc(e.message)}</span>`;
    toast(e.message, true);
  } finally { b.disabled = false; }
}
$("rescanAllBtn").addEventListener("click", rescanAll);

App.tabs.segmentos = {
  show(id) {
    segMap.invalidateSize(); segChart.draw();
    if (id) { if (id !== SG.selected || !SG.detail) selectSegment(id); else segMap.invalidateSize(); }
    else {
      if (SG.selected) clearDetail();
      if (allLayer.getLayers().length) segMap.fitBounds(L.featureGroup(allLayer.getLayers()).getBounds(), { padding: [40, 40] });
    }
  },
};
