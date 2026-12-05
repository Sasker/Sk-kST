"use strict";
// Pestaña 2: todos los segmentos en el mapa, y el detalle de uno: perfil, PR, Media 6 y pasadas.

const SG = { selected: null, detail: null, first: true };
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
    el.innerHTML = `<div class="muted small">${t('Todavía no hay segmentos. Créalos en <a href="#crear">Crear segmentos</a>.',
      'No segments yet. Create them in <a href="#crear">Create segments</a>.')}</div>`;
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
  SG.selected = null; SG.detail = null; segCum = null;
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
  L.marker([s.start.lat, s.start.lon], { icon: pinIcon("start"), interactive: false }).addTo(focusLayer);
  L.marker([s.end.lat, s.end.lon], { icon: pinIcon("end"), interactive: false }).addTo(focusLayer);
  const all = [...s.polyline, ...d.context.before, ...d.context.after];
  segMap.fitBounds(L.latLngBounds(all), { padding: [50, 50] });

  const elev = s.profile.elev, step = s.profile.step_m;
  segChart.set(elev.map((e, i) => [Math.min(i * step, s.length_m), e]), { grade: s.profile });
  $("segProfileEmpty").hidden = true;
  $("segLegend").innerHTML = gradeLegendHTML(); $("segLegend").hidden = false;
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
        <br>${deltaTag(p.is_pr ? null : p.delta_pr_s, "PR")}${avg ? deltaTag(p.time_s - avg.time_s, "AVG") : ""}</td>
      <td>${p.in_average ? '<span class="avgtag" title="${t("Cuenta para la Media 6", "Counts towards AVG 6")}">AVG</span>' : ""}</td>
      <td class="r">${p.activity_id
        ? `<button class="icon" data-route="${p.activity_id}" title="${t("Ver la ruta completa de ese día", "See that day's full route")}">${t("Ver ruta", "View route")}</button>`
        : `<span class="muted small" title="${esc(p.source === "karoo"
          ? t("Pasada registrada en el Karoo: no hay actividad guardada", "Effort recorded on the Karoo: no saved activity")
          : t("La actividad no está en tu carpeta de actividades", "The activity is not in your activities folder"))}">${p.source === "karoo" ? "Karoo" : t("sin ruta", "no route")}</span>`}</td>
    </tr>`).join("");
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
    <section>
      <h2>${t("Pasadas", "Efforts")} <span class="badge">${passes.length}</span></h2>
      ${passes.length ? `<p class="hint">${t('Las más recientes arriba. <span class="avgtag">AVG</span> marca las 6 últimas, las que forman la Media 6.',
          'Most recent on top. <span class="avgtag">AVG</span> marks the last 6, the ones that make up AVG 6.')}</p>
        <table class="passes"><thead><tr><th></th><th>${t("Fecha", "Date")}</th><th>${t("Tiempo", "Time")}</th><th></th><th></th></tr></thead><tbody>${rows}</tbody></table>`
        : `<p class="muted small">${t('Ninguna todavía. Añade actividades en <a href="#actividades">Actividades</a> o pulsa «Buscar pasadas».',
          'None yet. Add activities in <a href="#actividades">Activities</a> or press “Find efforts”.')}</p>`}
    </section>`;
}

$("segDetail").addEventListener("click", async (e) => {
  const b = e.target.closest("button"); if (!b || !SG.detail) return;
  const s = SG.detail.segment;
  if (b.dataset.route) return go(`ruta/${b.dataset.route}`);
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
