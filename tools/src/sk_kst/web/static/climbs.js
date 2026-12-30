"use strict";
// En Crear segmentos: las subidas que repites y aún no son segmento. Un clic abre una salida en la que la hiciste,
// con el inicio y el final ya puestos.

const CL = { data: null, page: 0, layer: L.layerGroup().addTo(map), busy: false };
const CLIMBS_PAGE = 10;
const climbPage = () => (CL.data.climbs || []).slice(CL.page * CLIMBS_PAGE, (CL.page + 1) * CLIMBS_PAGE);

async function loadClimbs() {
  try { CL.data = await api("GET", "/api/climbs"); renderClimbs(); } catch (e) { toast(e.message, true); }
}

function climbProfile(elev) {
  const top = Math.max(...elev, 1);
  return `<svg class="climbShape" viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true"><polygon points="0,30 ${
    elev.map((v, i) => `${((i / (elev.length - 1)) * 100).toFixed(1)},${(29 - (Math.max(0, v) / top) * 27).toFixed(1)}`).join(" ")} 100,30"/></svg>`;
}

function renderClimbs() {
  const { climbs, pending, hidden } = CL.data, b = $("climbSearch");
  b.disabled = CL.busy;
  b.textContent = climbs === null ? t("Buscar subidas", "Find climbs") : pending ? t(`Buscar otra vez (${plural(pending, "salida nueva", "salidas nuevas", "", "")})`,
    `Search again (${plural(pending, "", "", "new ride", "new rides")})`) : t("Buscar otra vez", "Search again");
  const list = climbs || [], pages = Math.max(1, Math.ceil(list.length / CLIMBS_PAGE));
  CL.page = Math.min(CL.page, pages - 1); // al guardar o descartar, la última página puede quedarse sin ninguna
  const from = CL.page * CLIMBS_PAGE, shown = climbPage();
  $("climbList").innerHTML = climbs === null ? `<p class="muted small">${t("La primera vez lee todas tus salidas: unos minutos si tienes cientos. Después solo mira las nuevas.",
      "The first time it reads all your rides: a few minutes if you have hundreds. After that it only looks at the new ones.")}</p>`
    : !list.length ? `<p class="muted small">${t("Ninguna subida repetida que no sea ya un segmento. Hacen falta al menos 3 salidas por el mismo sitio.",
      "No repeated climb that is not a segment already. At least 3 rides over the same place are needed.")}</p>`
    : shown.map((c, i) => {
      const years = Object.keys(c.years), near = c.near && (c.near.how === "rest" ? t(`Lo que queda tras «${esc(c.near.name)}»`, `What is left after “${esc(c.near.name)}”`) : c.near.how === "contains" ? t(`Contiene «${esc(c.near.name)}»`, `Contains “${esc(c.near.name)}”`)
        : t(`Va por dentro de «${esc(c.near.name)}»`, `Lies inside “${esc(c.near.name)}”`));
      return `<div class="item climb" data-i="${from + i}" title="${Object.entries(c.years).map(([y, n]) => `${y}: ${n}`).join(" · ")}">
        <div class="top"><span class="name">${from + i + 1}. ${fmtKm(c.length_m)} · +${c.gain_m} m · ${dec(c.grade, 1)} %</span>
          <button class="icon" data-hide title="${t("No me interesa", "Not interested")}" aria-label="${t("No me interesa", "Not interested")}">✕</button></div>
        ${climbProfile(c.elev)}
        <div class="meta"><span><b>${plural(c.rides, "salida", "salidas", "ride", "rides")}</b> ${t("en", "in")} ${plural(years.length, "año", "años", "year", "years")}</span>
          <span>${t("última", "last")}: ${fmtDate(c.last + "T12:00:00")}</span></div>${near ? `<div class="meta"><span>${near}</span></div>` : ""}</div>`;
    }).join("") + (pages > 1 ? `<div class="pager"><button data-page="-1" ${CL.page ? "" : "disabled"} aria-label="${t("Anteriores", "Previous")}">‹ ${t("Anteriores", "Previous")}</button>
      <span class="small muted">${from + 1}–${from + shown.length} ${t("de", "of")} ${list.length}</span>
      <button data-page="1" ${CL.page < pages - 1 ? "" : "disabled"} aria-label="${t("Siguientes", "Next")}">${t("Siguientes", "Next")} ›</button></div>` : "");
  $("climbFit").hidden = !list.length;
  $("climbHidden").hidden = !hidden;
  $("climbHidden").innerHTML = `${plural(hidden, "descartada", "descartadas", "dismissed", "dismissed")} · <button class="link small" data-unhide>${t("Volver a proponerlas", "Suggest them again")}</button>`;
  drawClimbs();
}

// Las de la página, en el mapa mientras la lista está abierta: también con una ruta puesta, para poder ir a por otra.
function drawClimbs(focus = null) {
  CL.layer.clearLayers();
  if (!$("climbBox").open || !CL.data || !CL.data.climbs) return;
  climbPage().forEach((c, k) => {
    const i = CL.page * CLIMBS_PAGE + k, open = (e) => { L.DomEvent.stop(e); openClimb(c); };
    const tip = `${i + 1}. ${fmtKm(c.length_m)} · +${c.gain_m} m · ${dec(c.grade, 1)} %`;
    const line = L.polyline(c.path, { color: "#e8542f", weight: focus === i ? 8 : 5, opacity: focus === null ? 0.8 : focus === i ? 1 : 0.35 })
      .bindTooltip(tip, { sticky: true }).on("click", open).addTo(CL.layer);
    if (focus !== i) line.bringToBack(); // por debajo de la ruta y del segmento que estés marcando
    L.marker(c.path[0], { icon: L.divIcon({ className: "", html: `<div class="climbPin">${i + 1}</div>`, iconSize: [22, 22] }), zIndexOffset: focus === i ? 900 : 0 })
      .bindTooltip(tip).on("click", open).addTo(CL.layer);
  });
}
function fitClimbs() {
  const lines = CL.layer.getLayers().filter((l) => l.getBounds);
  if (lines.length) map.fitBounds(L.featureGroup(lines).getBounds(), { padding: [40, 40] });
}

async function openClimb(c) {
  if (!(await openActivity(c.activity_id, false))) return;
  setRange(c.start_m, Math.min(c.end_m, S.track.length_m));
  drawClimbs();
  map.fitBounds(L.latLngBounds(c.path), { padding: [60, 60] });
  $("segName").focus();
  $("segSection").scrollIntoView({ block: "start" });
  toast(t("Ajusta el inicio y el final si hace falta, ponle nombre y guarda", "Adjust the start and finish if needed, name it and save"));
}

$("climbSearch").addEventListener("click", async () => {
  const box = $("climbProgress"), bar = box.querySelector(".syncBar"), text = box.querySelector(".syncText");
  CL.busy = true; $("climbSearch").disabled = true; box.hidden = false;
  bar.classList.add("indeterminate"); text.textContent = t("Empezando…", "Starting…");
  try {
    const { job } = await api("POST", "/api/climbs/search");
    await pollJob(job, (st) => {
      bar.classList.toggle("indeterminate", !st.files);
      bar.style.width = st.files ? `${Math.round((st.done / st.files) * 100)}%` : "";
      text.textContent = st.files ? `${st.done} ${t("de", "of")} ${st.files} · ${st.current}` : st.current;
    });
    box.hidden = true;
  } catch (e) { bar.classList.remove("indeterminate"); bar.style.width = "0%"; text.innerHTML = `<span class="ab">${esc(e.message)}</span>`; }
  CL.busy = false; CL.page = 0;
  await loadClimbs();
  fitClimbs();
});
$("climbList").addEventListener("click", async (e) => {
  const turn = e.target.closest("[data-page]");
  if (turn) { CL.page += Number(turn.dataset.page); renderClimbs(); $("climbBox").scrollIntoView({ block: "start" }); return fitClimbs(); }
  const item = e.target.closest(".climb"); if (!item) return;
  const c = CL.data.climbs[Number(item.dataset.i)];
  if (!e.target.closest("[data-hide]")) return openClimb(c);
  try { CL.data = await api("POST", "/api/climbs/hide", { ends: [c.path[0], c.path[c.path.length - 1]] }); renderClimbs(); }
  catch (err) { toast(err.message, true); }
});
$("climbFit").addEventListener("click", fitClimbs);
$("climbList").addEventListener("mouseover", (e) => { const i = e.target.closest(".climb"); if (i) drawClimbs(Number(i.dataset.i)); });
$("climbList").addEventListener("mouseleave", () => drawClimbs());
$("climbHidden").addEventListener("click", async (e) => {
  if (!e.target.closest("[data-unhide]")) return;
  try { CL.data = await api("POST", "/api/climbs/hide", { ends: null }); renderClimbs(); } catch (err) { toast(err.message, true); }
});
$("climbBox").addEventListener("toggle", async () => {
  if (!$("climbBox").open) return drawClimbs();
  await loadClimbs();
  fitClimbs();
});
App.onSegments(() => { if ($("climbBox").open && !CL.busy) loadClimbs(); }); // la que acabas de guardar deja de salir
