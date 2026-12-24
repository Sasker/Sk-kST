"use strict";
// Comparar una salida (A) con otra por la misma ruta o muy parecida (B). Solo cuentan los tramos en común.

const CP = { a: null, b: null, similar: null, data: null, sort: "share" };
const cmpMap = makeMap("cmpMap");
const cmpLayer = L.layerGroup().addTo(cmpMap);
const cmpHover = L.circleMarker([0, 0], { radius: 6, color: "#fff", weight: 2, fillColor: "#e8542f", fillOpacity: 1, interactive: false });
const cmpChart = new ElevationChart($("cmpProfile"), $("cmpProfileTip"), (m) => {
  if (m == null || !CP.data) return cmpHover.remove();
  cmpHover.setLatLng(pointAtDist(CP.data.track.points, m)).addTo(cmpMap);
});
const FASTER = "#1f8a3e", SLOWER = "#c0392b", EVEN = "#8a8f99";
const speedOf = (a) => a.distance_m / (a.moving_s || a.elapsed_s || 1); // por velocidad: por tiempo ganarían las más cortas
const rideName = (a) => esc(a.title || a.name);

async function openCompare(arg) {
  const [a, b] = arg.split(":");
  $("compareTabLink").hidden = false;
  if (CP.a !== a) {
    Object.assign(CP, { a, b: null, similar: null, data: null });
    cmpLayer.clearLayers(); cmpChart.set(null); $("cmpZoomOut").hidden = true;
    $("cmpSide").innerHTML = `<div class="empty muted">${t("Buscando salidas parecidas…", "Looking for similar rides…")}</div>`;
    let s;
    try { s = await api("GET", `/api/activities/${a}/similar`); }
    catch (e) { $("cmpSide").innerHTML = `<div class="empty ab">${esc(e.message)}</div>`; return; }
    if (CP.a !== a) return;
    CP.similar = s;
  }
  // Sin elegir otra: la anterior más reciente casi igual, que es la comparación más natural.
  const list = CP.similar.similar, same = list.filter((x) => x.share >= CP.similar.almost_same);
  const before = same.filter((x) => x.started_at < CP.similar.activity.started_at).sort((x, y) => (x.started_at < y.started_at ? 1 : -1));
  const pick = b || (before[0] || same[0] || list[0] || {}).id;
  if (pick && !b) return history.replaceState(null, "", `#comparar/${a}:${pick}`), openCompare(`${a}:${pick}`);
  CP.b = pick || null; CP.data = null;
  renderCompare();
  if (!pick) return;
  let d;
  try { d = await api("GET", `/api/activities/${a}/compare/${pick}`); }
  catch (e) { return toast(e.message, true); }
  if (CP.a !== a || CP.b !== pick) return; // se eligió otra mientras calculaba
  CP.data = d;
  renderCompare(); drawCompare();
}

function renderCompare() {
  const { activity: a, similar: list, almost_same: same } = CP.similar;
  const keep = $("cmpList") ? $("cmpList").scrollTop : 0;
  const rows = [...list].sort((x, y) => (CP.sort === "date" ? (x.started_at < y.started_at ? 1 : -1)
    : CP.sort === "time" ? speedOf(y) - speedOf(x) : y.share - x.share || (x.started_at < y.started_at ? 1 : -1)));
  $("cmpSide").innerHTML = `
    <section>
      <h2 class="title">${rideName(a)}</h2>
      <p class="muted small">${fmtDateTime(a.started_at)} · ${fmtKm(a.distance_m)} · <a href="#ruta/${a.id}">${t("Ver ruta", "View route")}</a></p>
      ${list.length ? "" : `<p class="muted">${t("No has hecho otra ruta parecida.", "You have not ridden a similar route.")}</p>`}
    </section>
    ${CP.b ? resultHTML() : ""}
    ${list.length ? `<section class="cmpPick">
      <h2>${t("Salidas parecidas", "Similar rides")} <span class="badge">${list.length}</span>
        <select id="cmpSort" class="filterSel push">
          <option value="share">${t("Más parecidas", "Most similar")}</option><option value="date">${t("Más recientes", "Most recent")}</option>
          <option value="time">${t("Más rápidas", "Fastest")}</option></select></h2>
      <div id="cmpList" class="list">${rows.map((x) => `
        <div class="item ${x.id === CP.b ? "active" : ""}" data-cmp="${x.id}">
          <div class="top"><span class="name">${rideName(x)}</span><span class="small ${x.share >= same ? "better" : "muted"}">${Math.round(x.share * 100)} %</span></div>
          <div class="meta"><span>${fmtDate(x.started_at)} · ${fmtKm(x.distance_m)}</span>
            <span>${fmtTime(x.moving_s || x.elapsed_s)}${x.avg_hr ? ` · ${x.avg_hr} ${t("ppm", "bpm")}` : ""}</span></div>
        </div>`).join("")}</div>
      <p class="hint">${t("El porcentaje es la parte de la ruta que comparten.", "The percentage is the part of the route they share.")}</p>
    </section>` : ""}`;
  if ($("cmpSort")) $("cmpSort").value = CP.sort;
  if ($("cmpList")) $("cmpList").scrollTop = keep;
}

// Diferencia de A respecto a B: negativa y verde si A fue más rápida.
const cmpDelta = (s) => `<span class="${Math.round(s) < 0 ? "better" : Math.round(s) > 0 ? "ab" : "muted"}">${fmtDelta(s)}</span>`;

function resultHTML() {
  if (!CP.data) return `<section><p class="muted small">${t("Comparando…", "Comparing…")}</p></section>`;
  const { a, b, result: r, climbs } = CP.data;
  if (!r) return `<section><p class="muted">${t("No comparten ningún tramo de más de 500 m en el mismo sentido.", "They share no stretch over 500 m in the same direction.")}</p></section>`;
  const d = r.a_s - r.b_s, kmh = (s) => `${dec((r.common_m / s) * 3.6, 1)} km/h`, bpm = (h) => (h ? `${h} ${t("ppm", "bpm")}` : "--");
  const pct = dec((Math.abs(d) / r.b_s) * 100, 1);
  const head = Math.abs(d) < 1 ? t("Mismo tiempo", "Same time") : d < 0 ? t(`${fmtTime(-d)} más rápida`, `${fmtTime(-d)} faster`) : t(`${fmtTime(d)} más lenta`, `${fmtTime(d)} slower`);
  const up = r.climbs.filter((c) => climbs[c.climb].gain_m > 0 && !climbs[c.climb].inside.length);
  return `<section>
    <p class="evHead"><span class="evBig ${d < 0 ? "better" : d > 0 ? "ab" : ""}">${head}</span> <span class="small">(${pct} %)</span><br>
      <span class="small">${t(`que «${rideName(b)}», ${fmtDate(b.started_at)}`, `than “${rideName(b)}”, ${fmtDate(b.started_at)}`)}</span></p>
    <p class="small muted">${t(`En ${fmtKm(r.common_m)} en común (${Math.round(r.share_a * 100)} % de esta salida), sin contar paradas.`,
      `Over ${fmtKm(r.common_m)} in common (${Math.round(r.share_a * 100)}% of this ride), without stops.`)}</p>
    ${verdictHTML(r, d)}
    <table class="passes evTable"><thead><tr><th></th><th>${fmtDate(a.started_at)}</th><th>${fmtDate(b.started_at)}</th></tr></thead><tbody>
      <tr><td>${t("Tiempo", "Time")}</td><td class="t"><b>${fmtTime(r.a_s)}</b></td><td class="t">${fmtTime(r.b_s)}</td></tr>
      <tr><td>${t("Velocidad", "Speed")}</td><td class="t">${kmh(r.a_s)}</td><td class="t">${kmh(r.b_s)}</td></tr>
      <tr><td>${t("Pulso medio", "Average HR")}</td><td class="t">${bpm(r.a_hr)}</td><td class="t">${bpm(r.b_hr)}</td></tr></tbody></table>
    ${up.length ? `<h3>${t("Subidas y segmentos", "Climbs and segments")}</h3>
      <table class="passes evTable cmpClimbs"><tbody>${up.map((c) => {
        const x = climbs[c.climb], hr = c.a_hr && c.b_hr ? `<br><span class="muted small">${c.a_hr} · ${c.b_hr} ${t("ppm", "bpm")}</span>` : "";
        return `<tr data-climb="${c.climb}"><td>${x.name ? esc(x.name) : `km ${dec(x.start_m / 1000, 1)}`}<br><span class="muted small">${fmtKm(x.end_m - x.start_m)} · ${dec(x.grade, 1)} %</span></td>
          <td class="t">${fmtTime(c.a_s)} · ${fmtTime(c.b_s)}${hr}</td><td class="t">${cmpDelta(c.a_s - c.b_s)}</td></tr>`;
      }).join("")}</tbody></table>` : ""}
  </section>`;
}

// Lo que dice el pulso junto al tiempo: ir más rápido con menos pulso es mejor forma; con más, más esfuerzo.
function verdictHTML(r, d) {
  if (!r.a_hr || !r.b_hr) return "";
  const h = r.a_hr - r.b_hr, faster = d < -0.01 * r.b_s, slower = d > 0.01 * r.b_s, n = Math.abs(h);
  let s = "";
  if (faster && h <= 1) s = h < -1 ? t(`Más rápida y con ${n} pulsaciones menos: buena señal de forma.`, `Faster with ${n} fewer beats: a good sign of fitness.`)
    : t("Más rápida con el mismo pulso: buena señal de forma.", "Faster at the same heart rate: a good sign of fitness.");
  else if (faster) s = t(`Más rápida, pero con ${n} pulsaciones más: apretaste más.`, `Faster, but with ${n} more beats: you pushed harder.`);
  else if (slower && h < -1) s = t(`Más lenta, pero con ${n} pulsaciones menos: fuiste más tranquilo.`, `Slower, but with ${n} fewer beats: you took it easier.`);
  else if (slower) s = t("Más lenta sin bajar el pulso: peor día, o terreno, viento o calor.", "Slower without a lower heart rate: a worse day, or terrain, wind or heat.");
  return s ? `<p class="small">${s}</p>` : "";
}

function drawCompare() {
  const { track, other, result: r } = CP.data, P = track.points;
  cmpLayer.clearLayers(); cmpHover.remove();
  L.polyline(other, { color: "#2f3542", weight: 3, opacity: 0.55, dashArray: "4 6", interactive: false }).addTo(cmpLayer);
  const base = L.polyline(P.map((p) => [p[0], p[1]]), { color: "#fff", weight: 7, opacity: 0.85, interactive: false }).addTo(cmpLayer);
  L.polyline(P.map((p) => [p[0], p[1]]), { color: EVEN, weight: 4, opacity: 0.7, interactive: false }).addTo(cmpLayer);
  if (r) for (const g of gainPieces(r)) {
    const pts = [pointAtDist(P, g.a), ...P.filter((p) => p[3] > g.a && p[3] < g.b).map((p) => [p[0], p[1]]), pointAtDist(P, g.b)];
    L.polyline(pts, { color: g.color, weight: 5, opacity: 0.95 }).bindTooltip(`${fmtDelta(g.d)} ${t("en", "in")} ${fmtKm(g.b - g.a)}`, { sticky: true }).addTo(cmpLayer);
  }
  L.marker([P[0][0], P[0][1]], { icon: pinIcon("start"), interactive: false }).addTo(cmpLayer);
  L.marker([P[P.length - 1][0], P[P.length - 1][1]], { icon: pinIcon("end"), interactive: false }).addTo(cmpLayer);
  cmpMap.invalidateSize(); cmpMap.fitBounds(base.getBounds(), { padding: [30, 30] });
  const prof = resampleProfile(P.map((p) => [p[3], p[2]]));
  // El perfil en gris: aquí el color dice dónde ganas (verde) o pierdes (rojo).
  cmpChart.set(prof ? prof.pts : P.map((p) => [p[3], p[2]]), { bars: r ? gainPieces(r).map((g) => ({ a: g.a, b: g.b, color: g.color })) : [] });
  if (r) {
    const lead = r.delta.map(([m, s]) => [m, -s]);
    cmpChart.gap = { pts: lead, text: (m) => {
      const p = lead.reduce((x, q) => (Math.abs(q[0] - m) < Math.abs(x[0] - m) ? q : x));
      if (Math.abs(p[0] - m) > 200) return t(" · sin tramo en común", " · no common stretch");
      return p[1] >= 0 ? t(` · ${fmtTime(p[1])} por delante`, ` · ${fmtTime(p[1])} ahead`) : t(` · ${fmtTime(-p[1])} por detrás`, ` · ${fmtTime(-p[1])} behind`);
    } };
  }
  cmpChart.draw();
}

// Trozos de unos 500 m de lo común: verde si en ese trozo A fue más rápida, rojo si más lenta.
function gainPieces(r) {
  const out = [];
  for (const [a, b] of r.sections) {
    const D = r.delta.filter((p) => p[0] >= a && p[0] <= b);
    let i = 0;
    while (i < D.length - 1) {
      let j = i + 1;
      while (j < D.length - 1 && D[j][0] - D[i][0] < 500) j++;
      const d = D[j][1] - D[i][1], len = D[j][0] - D[i][0];
      const same = Math.abs(d) < Math.max(3, len * 0.006); // menos de unos 3 s en 500 m es ruido
      out.push({ a: D[i][0], b: D[j][0], d, color: same ? EVEN : d < 0 ? FASTER : SLOWER });
      i = j;
    }
  }
  return out;
}

function cmpZoom(c) {
  const P = CP.data.track.points, pts = c ? P.filter((p) => p[3] >= c.start_m && p[3] <= c.end_m) : P;
  cmpChart.zoom(c ? { a: c.start_m, b: c.end_m } : null);
  if (pts.length) cmpMap.fitBounds(L.latLngBounds(pts.map((p) => [p[0], p[1]])), { padding: [40, 40] });
}
cmpChart.onZoom = (range) => {
  $("cmpZoomOut").hidden = !range;
  if (!range) for (const x of document.querySelectorAll(".cmpClimbs tr.isPr")) x.classList.remove("isPr");
};
$("cmpZoomOut").addEventListener("click", () => cmpZoom(null));
$("cmpSide").addEventListener("click", (e) => {
  const item = e.target.closest("[data-cmp]");
  if (item) return go(`comparar/${CP.a}:${item.dataset.cmp}`);
  const row = e.target.closest("[data-climb]");
  if (!row) return;
  const on = row.classList.contains("isPr");
  for (const x of row.parentElement.children) x.classList.toggle("isPr", x === row && !on);
  cmpZoom(on ? null : CP.data.climbs[Number(row.dataset.climb)]);
});
$("cmpSide").addEventListener("change", (e) => { if (e.target.id === "cmpSort") { CP.sort = e.target.value; renderCompare(); } });

App.tabs.comparar = {
  show(arg) {
    cmpMap.invalidateSize(); cmpChart.draw();
    if (arg) openCompare(arg);
    else if (CP.a) history.replaceState(null, "", `#comparar/${CP.a}${CP.b ? ":" + CP.b : ""}`);
  },
};
