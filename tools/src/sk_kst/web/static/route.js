"use strict";
// Pestaña 4: la ruta completa de una actividad, con su perfil y los segmentos por los que pasa.

const RT = { id: null, data: null };
const routeMap = makeMap("routeMap");
const routeLayer = L.layerGroup().addTo(routeMap);
const routeHover = L.circleMarker([0, 0], { radius: 6, color: "#fff", weight: 2, fillColor: "#e8542f", fillOpacity: 1, interactive: false });
const SEG_COLORS = ["#e8542f", "#7b3fe4", "#1f8a3e", "#d4a017", "#c0392b", "#0f8fa8"];

const routeChart = new ElevationChart($("routeProfile"), $("routeProfileTip"), (m) => {
  if (m == null || !RT.data || !RT.data.track) return routeHover.remove();
  routeHover.setLatLng(pointAtDist(RT.data.track.points, m)).addTo(routeMap);
});

async function openRoute(id) {
  $("routeTabLink").hidden = false;
  if (RT.id === id && RT.data) { routeMap.invalidateSize(); routeChart.draw(); return; }
  $("routeSide").innerHTML = `<div class="empty muted">${t("Cargando la ruta…", "Loading the route…")}</div>`;
  let d;
  try { d = await api("GET", `/api/activities/${id}`); }
  catch (e) { $("routeSide").innerHTML = `<div class="empty"><span class="ab">${esc(e.message)}</span></div>`; return; }
  RT.id = id; RT.data = d;
  drawRoute(d); renderRouteSide(d);
}

function drawRoute(d) {
  $("routeZoomOut").hidden = true;
  $("routeMain").hidden = !d.track; $("routeNoGps").hidden = !!d.track;
  if (!d.track) return;
  routeLayer.clearLayers(); routeHover.remove();
  const P = d.track.points, ll = P.map((p) => [p[0], p[1]]);
  L.polyline(ll, { color: "#fff", weight: 7, opacity: 0.8, interactive: false }).addTo(routeLayer);
  const line = L.polyline(ll, { color: cssVar("--track") || "#2f6fdb", weight: 4 }).addTo(routeLayer);
  line.on("mousemove", (e) => {
    const m = nearestDist(P, e.latlng).m;
    routeChart.setHover(m);
    routeHover.setLatLng(pointAtDist(P, m)).addTo(routeMap);
  });
  line.on("mouseout", () => { routeChart.setHover(null); routeHover.remove(); });
  d.efforts.forEach((e, i) => {
    const pts = P.filter((p) => p[3] >= e.start_m && p[3] <= e.end_m).map((p) => [p[0], p[1]]);
    pts.unshift(pointAtDist(P, e.start_m)); pts.push(pointAtDist(P, e.end_m));
    L.polyline(pts, { color: SEG_COLORS[i % SEG_COLORS.length], weight: 7, opacity: 0.95 })
      .bindTooltip(`${esc(e.name)} · ${fmtTime(e.time_s)}`, { sticky: true }).addTo(routeLayer);
  });
  L.marker(ll[0], { icon: pinIcon("start"), interactive: false }).addTo(routeLayer);
  L.marker(ll[ll.length - 1], { icon: pinIcon("end"), interactive: false }).addTo(routeLayer);
  routeMap.invalidateSize();
  routeMap.fitBounds(line.getBounds(), { padding: [30, 30] });
  // Perfil coloreado por pendiente (turbo) y los segmentos como una barra fina debajo.
  const bars = d.efforts.map((e, i) => ({ a: e.start_m, b: e.end_m, color: SEG_COLORS[i % SEG_COLORS.length] }));
  const prof = resampleProfile(P.map((p) => [p[3], p[2]]));
  if (prof) {
    routeChart.set(prof.pts, { grade: prof, bars });
    $("routeLegend").innerHTML = gradeLegendHTML(); $("routeLegend").hidden = false;
  } else { // sin altitud: perfil plano gris
    routeChart.set(P.map((p) => [p[3], p[2]]), { bars });
    $("routeLegend").hidden = true;
  }
}

function renderRouteSide(d) {
  const a = d.activity;
  // Velocidad media en movimiento (sin contar las paradas) si se conoce; si no, sobre el tiempo total.
  const moving = a.moving_s || a.elapsed_s;
  const speed = moving ? (a.distance_m / moving) * 3.6 : 0;
  const effs = d.efforts.map((e, i) => `
    <div class="item" data-i="${i}">
      <div class="top"><span class="name"><span class="dot" style="background:${SEG_COLORS[i % SEG_COLORS.length]}"></span>${esc(e.name)}</span>
        <span class="pr">${fmtTime(e.time_s)}${e.is_pr ? '<span class="prtag">PR</span>' : ""}</span></div>
      <div class="meta"><span>km ${dec(e.start_m / 1000, 1)} – ${dec(e.end_m / 1000, 1)}</span>
        <span class="${e.delta_pr_s > 0 ? "ab" : "muted"}">${e.is_pr || e.delta_pr_s == null ? "" : fmtDelta(e.delta_pr_s) + " PR"}</span></div>
    </div>`).join("");
  $("routeSide").innerHTML = `
    <section>
      <h2 class="title" id="routeTitle">${esc(a.title || a.name)}</h2>
      <p class="muted small">${fmtDateTime(a.started_at)} · ${a.title ? esc(a.name) + " · " : ""}${esc(a.original_name)}</p>
      <div class="titleEdit">
        <input id="actTitle" type="text" maxlength="120" value="${esc(a.title || "")}"
          placeholder="${t("Nombre o descripción (p. ej. Vuelta al pantano con Luis)", "Name or description (e.g. Reservoir loop with Luis)")}">
        <button id="actTitleBtn">${t("Guardar", "Save")}</button>
      </div>
      <label class="sportRow"><span>${t("Tipo", "Type")}</span>${sportSelectHTML(a)}</label>
      <div class="buttons" ${d.track ? "" : "hidden"}><button class="primary" data-act="create" title="${t("Abre esta salida en «Crear segmentos» para marcar un segmento en ella",
        "Opens this ride in “Create segments” to mark a segment on it")}">${t("✂ Crear un segmento en esta ruta", "✂ Create a segment on this route")}</button>
        <button data-act="compare" title="${t("Compara esta salida con otras por la misma ruta o muy parecida", "Compares this ride with others on the same or a very similar route")}">${t("Comparar", "Compare")}</button></div>
      <div class="stats">
        ${[[a.gps ? fmtKm(a.distance_m) : "--", t("distancia", "distance")], [fmtTime(a.elapsed_s), t("duración total", "total time")],
           [a.moving_s ? fmtTime(a.moving_s) : "--", t("en movimiento", "moving")], [a.gps ? `+${Math.round(a.elev_gain_m)} m` : "--", t("desnivel", "elevation")],
           [a.gps ? `${dec(speed, 1)} km/h` : "--", t("velocidad media", "average speed")],
           [a.avg_hr ? `${a.avg_hr} ${t("ppm", "bpm")}` : "--",
            a.max_hr ? t(`pulso medio · máx. ${a.max_hr}`, `average HR · max ${a.max_hr}`) : t("pulso medio", "average HR")],
           [String(d.efforts.length), t("segmentos", "segments")]]
          .map(([v, l]) => `<div class="stat"><b>${esc(v)}</b><span>${l}</span></div>`).join("")}
      </div>
    </section>
    <section>
      <h2>${t("Segmentos en esta salida", "Segments on this ride")}</h2>
      ${effs ? `<p class="hint">${t("Clic en uno para verlo en el mapa. Doble clic para abrir su ficha.",
          "Click one to see it on the map. Double-click to open its page.")}</p><div class="list">${effs}</div>`
        : `<p class="muted small">${t("No pasa por ninguno de tus segmentos.", "It does not go through any of your segments.")}</p>`}
    </section>
    <section>
      <details id="anBox" ${AN.open ? "open" : ""}><summary>${t("Análisis", "Analysis")}</summary><div id="anBody"></div></details>
    </section>`;
  $("anBox").addEventListener("toggle", () => {
    AN.open = $("anBox").open;
    try { localStorage.setItem("skkst-analysis-open", AN.open ? "1" : ""); } catch { /* sin almacenamiento */ }
    if (AN.open) loadAnalysis(); else { routeChart.hr = null; clearClimb(); }
  });
  if (AN.open) loadAnalysis();
}

// ---------- análisis: estilo, zonas, carga y subidas -------------------------------------------
const AN = { open: false, id: null, data: null, hrLine: false };
try { AN.open = localStorage.getItem("skkst-analysis-open") === "1"; AN.hrLine = localStorage.getItem("skkst-hr-line") === "1"; } catch { /* sin almacenamiento */ }
// Colores de las zonas: los de Barberfish para 5 zonas, como el campo Pulso del Karoo.
const ZONE_COLORS = ["#b8bcc4", "#5CC066", "#B2D40F", "#F5E313", "#FCA40E", "#D7040A"];
const STYLES = {
  recovery: [t("Recuperación", "Recovery"), t("muy suave: descansa más que entrena", "very easy: more rest than training")],
  easy: [t("Suave", "Easy"), t("corta y cómoda", "short and comfortable")],
  endurance: [t("Fondo", "Endurance"), t("larga y a ritmo cómodo", "long, at a comfortable pace")],
  tempo: [t("Ritmo", "Tempo"), t("exigente pero sostenida", "demanding but steady")],
  hard: [t("Intensa", "Hard"), t("mucho rato cerca del umbral o por encima", "long spells near threshold or above")],
};
const hm = (s) => { const m = Math.round(s / 60); return m >= 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}` : `${m} min`; };

async function loadAnalysis() {
  const id = RT.id;
  $("anBody").innerHTML = `<p class="muted small">${t("Calculando…", "Calculating…")}</p>`;
  let d;
  try { d = await api("GET", `/api/activities/${id}/analysis`); }
  catch (e) { if ($("anBody")) $("anBody").innerHTML = `<p class="ab small">${esc(e.message)}</p>`; return; }
  if (RT.id !== id || !$("anBody")) return; // se abrió otra mientras calculaba
  AN.data = d;
  $("anBody").innerHTML = effortHTML(d) + climbsHTML(d);
  applyHrLine();
}

function effortHTML(d) {
  const e = d.effort;
  if (!e) return `<p class="muted small">${t("Sin pulso: no se pueden calcular las zonas ni la carga.", "No heart rate: zones and load cannot be calculated.")}</p>`;
  const [name, why] = STYLES[e.style], total = e.zones_s.reduce((a, b) => a + b, 0) || 1;
  const range = (i) => (i === 0 ? `&lt; ${e.limits[0]}` : i === 5 ? `≥ ${e.limits[4]}` : i === 1 && !e.limits[0] ? `&lt; ${e.limits[1]}` : `${e.limits[i - 1]}–${e.limits[i] - 1}`);
  const rows = e.zones_s.map((s, i) => ({ s, i })).filter((z) => z.i || z.s);
  return `
    ${["strength", "workout"].includes(RT.data.activity.sport) ? "" : // en pesas el pulso no dice cómo de duro fue
      `<div class="anStyle"><b>${name}</b> <span class="muted">${why}</span></div>`}
    <div class="stats">
      <div class="stat" title="${t("100 puntos = una hora a tu umbral", "100 points = one hour at your threshold")}"><b>${e.load}</b><span>${t("carga (puntos)", "load (points)")}</span></div>
      <div class="stat"><b>${e.load_per_hour}</b><span>${t("puntos por hora", "points per hour")}</span></div>
    </div>
    <div class="zoneBar" role="img" aria-label="${rows.map((z) => `Z${z.i} ${Math.round((z.s / total) * 100)} %`).join(", ")}">${rows.filter((z) => z.s)
      .map((z) => `<span style="flex:${z.s};background:${ZONE_COLORS[z.i]}"></span>`).join("")}</div>
    <table class="zones">${rows.map((z) => `<tr><td><span class="gchip" style="background:${ZONE_COLORS[z.i]}"></span> ${z.i ? `Z${z.i}` : t("Menos", "Below")}</td>
      <td class="muted">${range(z.i)} ${t("ppm", "bpm")}</td><td class="n">${hm(z.s)}</td><td class="n">${Math.round((z.s / total) * 100)} %</td></tr>`).join("")}</table>
    ${d.hr_profile.length > 1 ? `<label class="check"><input id="hrLine" type="checkbox" ${AN.hrLine ? "checked" : ""}> ${t("Dibujar el pulso sobre el perfil", "Draw heart rate over the profile")}</label>` : ""}`;
}

// Tus segmentos y las demás subidas, juntos y en orden. Un segmento lleva su color, su PR y su tiempo.
function climbsHTML(d) {
  if (!RT.data.track) return "";
  const title = `<h3>${RT.data.efforts.length ? t("Subidas y segmentos", "Climbs and segments") : t("Subidas", "Climbs")}</h3>`;
  if (!d.climbs.length) return `${title}<p class="muted small">${t("Ninguna de más de 30 m y un 3 %.", "None over 30 m and 3%.")}</p>`;
  const names = (list) => list.map((n) => esc(RT.data.efforts[n].name)).join(", ");
  return title + '<div class="list">' + d.climbs.map((c, i) => {
    const e = c.segment == null ? null : RT.data.efforts[c.segment];
    const where = `km ${dec(c.start_m / 1000, 1)} · ${fmtKm(c.end_m - c.start_m)} · ${dec(c.grade, 1)} %`;
    const head = e ? `<span class="dot" style="background:${SEG_COLORS[c.segment % SEG_COLORS.length]}"></span>${esc(e.name)}` : where;
    const delta = !e ? "" : e.is_pr ? '<span class="prtag">PR</span>' : e.delta_pr_s == null ? "" : ` <span class="small ${e.delta_pr_s > 0 ? "ab" : "muted"}">${fmtDelta(e.delta_pr_s)}</span>`;
    const rel = c.contains.length ? t(`Incluye ${names(c.contains)}`, `Includes ${names(c.contains)}`) : c.inside.length ? t(`Dentro de ${names(c.inside)}`, `Inside ${names(c.inside)}`) : "";
    return `<div class="item climb" data-climb="${i}">
      <div class="top"><span class="name">${head}</span><span class="pr">${fmtTime(c.time_s)}${delta}</span></div>
      ${e ? `<div class="meta"><span>${where}</span></div>` : ""}
      <div class="meta"><span>${c.gain_m >= 0 ? "+" : ""}${c.gain_m} m${c.vam ? ` · ${c.vam} m/h` : ""}${c.avg_hr ? ` · ${c.avg_hr} ${t("ppm", "bpm")}` : ""}</span>
        <span>${c.w_kg ? `≈ ${dec(c.w_kg, 1)} W/kg${c.watts ? ` · ${c.watts} W` : ""}` : ""}</span></div>
      ${rel ? `<div class="meta"><span>${rel}</span></div>` : ""}
    </div>`;
  }).join("") + `</div><p class="hint">${t("En las subidas, tiempo sin contar paradas; en los segmentos, el oficial. m/h: metros que subes por hora.",
      "On climbs, time without stops; on segments, the official one. m/h: metres climbed per hour.")}${d.climbs.some((c) => c.w_kg) ? t(" Los vatios son una estimación por lo que subes: sirven para compararte contigo; en tierra o con viento, los reales son mayores.",
      " Watts are estimated from your climbing speed: use them to compare with yourself; off-road or with wind, the real ones are higher.") : ""}</p>`;
}

function applyHrLine() {
  const d = AN.data;
  routeChart.hr = d && d.hr_profile.length > 1
    ? { pts: d.hr_profile, line: AN.hrLine, limits: d.effort && d.effort.limits, colors: ZONE_COLORS } : null;
  routeChart.draw();
}
// Elegir una subida la amplía en el mapa y en el perfil; otra vez (o «Ver toda la ruta»), se ve todo.
function focusClimb(el) {
  const c = AN.data.climbs[Number(el.dataset.climb)];
  if (el.classList.contains("active")) return clearClimb(true);
  for (const x of $("anBody").querySelectorAll(".climb")) x.classList.toggle("active", x === el);
  routeChart.zoom({ a: c.start_m, b: c.end_m });
  fitRoute(RT.data.track.points.filter((p) => p[3] >= c.start_m && p[3] <= c.end_m));
}
function fitRoute(P) { if (P.length) routeMap.fitBounds(L.latLngBounds(P.map((p) => [p[0], p[1]])), { padding: [40, 40] }); }
function clearClimb(fit = false) {
  for (const x of document.querySelectorAll("#anBody .climb.active")) x.classList.remove("active");
  routeChart.zoom(null);
  if (fit && RT.data && RT.data.track) fitRoute(RT.data.track.points);
}
routeChart.onZoom = (range) => {
  $("routeZoomOut").hidden = !range;
  if (!range) for (const x of document.querySelectorAll("#anBody .climb.active")) x.classList.remove("active");
};
$("routeZoomOut").addEventListener("click", () => clearClimb(true));
async function saveTitle() {
  if (!RT.data) return;
  try {
    const r = await api("POST", `/api/activities/${RT.id}/title`, { title: $("actTitle").value });
    RT.data.activity.title = r.title;
    renderRouteSide(RT.data);
    toast(r.title ? t("Nombre guardado", "Name saved") : t("Nombre quitado", "Name removed"));
  } catch (err) { toast(err.message, true); }
}
$("routeSide").addEventListener("change", async (e) => {
  if (e.target.id === "hrLine") {
    AN.hrLine = e.target.checked;
    try { localStorage.setItem("skkst-hr-line", AN.hrLine ? "1" : ""); } catch { /* sin almacenamiento */ }
    return applyHrLine();
  }
  if (!e.target.dataset.sport) return;
  try { await saveSport(e.target); const id = RT.id; RT.id = null; openRoute(id); } // sus pasadas pueden cambiar
  catch (err) { toast(err.message, true); }
});
$("routeSide").addEventListener("keydown", (e) => { if (e.target.id === "actTitle" && e.key === "Enter") saveTitle(); });
$("routeSide").addEventListener("click", (e) => {
  if (e.target.id === "actTitleBtn") return saveTitle();
  if (e.target.closest("[data-act=compare]") && RT.id) return go(`comparar/${RT.id}`);
  if (e.target.closest("[data-act=create]") && RT.id) return go(`crear/act:${RT.id}`);
  const climb = e.target.closest("[data-climb]"); if (climb) return focusClimb(climb);
  const item = e.target.closest(".item"); if (!item || !RT.data) return;
  const ef = RT.data.efforts[Number(item.dataset.i)], P = RT.data.track.points;
  const pts = P.filter((p) => p[3] >= ef.start_m && p[3] <= ef.end_m).map((p) => [p[0], p[1]]);
  if (pts.length) routeMap.fitBounds(L.latLngBounds(pts), { padding: [60, 60] });
});
$("routeSide").addEventListener("dblclick", (e) => {
  const item = e.target.closest(".item:not(.climb)"); if (!item || !RT.data) return;
  go(`segmentos/${RT.data.efforts[Number(item.dataset.i)].segment_id}`);
});

App.tabs.ruta = {
  show(id) {
    routeMap.invalidateSize(); routeChart.draw();
    if (id) openRoute(id);
    else if (RT.id) history.replaceState(null, "", `#ruta/${RT.id}`);
  },
};
