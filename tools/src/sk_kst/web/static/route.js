"use strict";
// Pestaña 4: la ruta completa de una actividad, con su perfil y los segmentos por los que pasa.

const RT = { id: null, data: null };
const routeMap = makeMap("routeMap");
const routeLayer = L.layerGroup().addTo(routeMap);
const routeHover = L.circleMarker([0, 0], { radius: 6, color: "#fff", weight: 2, fillColor: "#e8542f", fillOpacity: 1, interactive: false });
const SEG_COLORS = ["#e8542f", "#7b3fe4", "#1f8a3e", "#d4a017", "#c0392b", "#0f8fa8"];

const routeChart = new ElevationChart($("routeProfile"), $("routeProfileTip"), (m) => {
  if (m == null || !RT.data) return routeHover.remove();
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
      <div class="buttons"><button class="primary" data-act="create" title="${t("Abre esta salida en «Crear segmentos» para marcar un segmento en ella",
        "Opens this ride in “Create segments” to mark a segment on it")}">${t("✂ Crear un segmento en esta ruta", "✂ Create a segment on this route")}</button></div>
      <div class="stats">
        ${[[fmtKm(a.distance_m), t("distancia", "distance")], [fmtTime(a.elapsed_s), t("duración total", "total time")],
           [a.moving_s ? fmtTime(a.moving_s) : "--", t("en movimiento", "moving")], [`+${Math.round(a.elev_gain_m)} m`, t("desnivel", "elevation")],
           [`${dec(speed, 1)} km/h`, t("velocidad media", "average speed")],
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
    </section>`;
}
async function saveTitle() {
  if (!RT.data) return;
  try {
    const r = await api("POST", `/api/activities/${RT.id}/title`, { title: $("actTitle").value });
    RT.data.activity.title = r.title;
    renderRouteSide(RT.data);
    toast(r.title ? t("Nombre guardado", "Name saved") : t("Nombre quitado", "Name removed"));
  } catch (err) { toast(err.message, true); }
}
$("routeSide").addEventListener("keydown", (e) => { if (e.target.id === "actTitle" && e.key === "Enter") saveTitle(); });
$("routeSide").addEventListener("click", (e) => {
  if (e.target.id === "actTitleBtn") return saveTitle();
  if (e.target.closest("[data-act=create]") && RT.id) return go(`crear/act:${RT.id}`);
  const item = e.target.closest(".item"); if (!item || !RT.data) return;
  const ef = RT.data.efforts[Number(item.dataset.i)], P = RT.data.track.points;
  const pts = P.filter((p) => p[3] >= ef.start_m && p[3] <= ef.end_m).map((p) => [p[0], p[1]]);
  if (pts.length) routeMap.fitBounds(L.latLngBounds(pts), { padding: [60, 60] });
});
$("routeSide").addEventListener("dblclick", (e) => {
  const item = e.target.closest(".item"); if (!item || !RT.data) return;
  go(`segmentos/${RT.data.efforts[Number(item.dataset.i)].segment_id}`);
});

App.tabs.ruta = {
  show(id) {
    routeMap.invalidateSize(); routeChart.draw();
    if (id) openRoute(id);
    else if (RT.id) history.replaceState(null, "", `#ruta/${RT.id}`);
  },
};
