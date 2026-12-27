"use strict";
// Pestaña 3: carpeta de actividades. Añadir (sin duplicados), actualizar y buscar pasadas.

const AC = { list: [], folders: [], busy: false };
const EXT = /\.(gpx|tcx|fit)(\.gz)?$/i;

async function loadActivities() {
  try {
    const r = await api("GET", "/api/activities");
    AC.list = r.activities; AC.folders = r.folders;
    $("actFolder").innerHTML = `${t("Copias en", "Copies in")} <code>${esc(r.folder)}</code>`;
    $("actCountTab").textContent = AC.list.length || "";
    renderFolders();
    renderActivities();
  } catch (e) { toast(e.message, true); }
}

function renderFolders() {
  $("folderList").innerHTML = AC.folders.map((f) => `
    <div class="item folder"><span class="name" title="${esc(f)}">📁 ${esc(f)}</span>
      <button class="icon" data-forget="${esc(f)}" title="${t("Dejar de recordar esta carpeta (no borra nada)", "Stop remembering this folder (deletes nothing)")}">${t("Quitar", "Remove")}</button></div>`).join("");
  $("refreshBtn").hidden = !AC.folders.length;
}
$("folderList").addEventListener("click", async (e) => {
  const f = e.target.dataset.forget; if (!f) return;
  try { AC.folders = (await api("POST", "/api/activities/folders/forget", { path: f })).folders; renderFolders(); }
  catch (err) { toast(err.message, true); }
});

// Velocidad media en movimiento si se conoce (actividades importadas desde ahora o ya abiertas).
function speedText(a) {
  const s = a.moving_s || a.elapsed_s;
  return s && a.gps ? dec((a.distance_m / s) * 3.6, 1) : "--";
}

// Orden de la lista: clic en una cabecera; otra vez, al revés. Lo que no tiene dato va siempre al final.
const ACT_SORT = {
  date: (a) => a.started_at, name: (a) => (a.title || a.name).toLowerCase(), dist: (a) => (a.gps ? a.distance_m : null), time: (a) => a.elapsed_s,
  speed: (a) => (a.gps ? a.distance_m / (a.moving_s || a.elapsed_s || 1) : null), hr: (a) => a.avg_hr, gain: (a) => (a.gps ? a.elev_gain_m : null),
  diff: (a) => a.difficulty, passes: (a) => a.passes,
};
AC.sort = { key: "date", desc: true };
function sortActivities(rows) {
  const f = ACT_SORT[AC.sort.key], dir = AC.sort.desc ? -1 : 1;
  return rows.sort((a, b) => {
    const x = f(a), y = f(b);
    if (x == null || y == null) return (x == null) - (y == null);
    return x < y ? -dir : x > y ? dir : a.started_at < b.started_at ? 1 : -1;
  });
}
$("actHead").addEventListener("click", (e) => {
  const key = e.target.dataset.sort; if (!key) return;
  AC.sort = { key, desc: AC.sort.key === key ? !AC.sort.desc : key !== "name" };
  renderActivities();
});

function renderActivities() {
  for (const th of $("actHead").querySelectorAll("[data-sort]")) {
    if (th.dataset.sort === AC.sort.key) th.setAttribute("aria-sort", AC.sort.desc ? "descending" : "ascending"); else th.removeAttribute("aria-sort");
  }
  fillSportFilter($("actSport"), AC.list, "skkst-act-sport");
  const q = $("actFilter").value.trim().toLowerCase(), only = $("actOnlyPasses").checked, sport = $("actSport").value;
  const rows = AC.list.filter((a) => (!only || a.passes) && (!sport || a.sport === sport) &&
    (!q || a.name.toLowerCase().includes(q) || (a.title || "").toLowerCase().includes(q) ||
      a.started_at.startsWith(q) || fmtDate(a.started_at).includes(q)));
  sortActivities(rows);
  $("actCount").textContent = AC.list.length ? (rows.length === AC.list.length ? AC.list.length : t(`${rows.length} de ${AC.list.length}`, `${rows.length} of ${AC.list.length}`)) : "";
  $("actEmpty").hidden = AC.list.length > 0;
  $("actRows").innerHTML = rows.map((a) => `
    <tr data-id="${a.id}" class="${a.id === AC.selected ? "selected" : ""}">
      <td class="t">${fmtDateTime(a.started_at)}</td>
      <td><b>${esc(a.title || a.name)}</b>${a.sport === "bike" ? "" : ` <span class="sportTag">${SPORTS[a.sport]}</span>`}<br><span class="muted small">${a.title ? esc(a.name) + " · " : ""}${esc(a.original_name)}</span></td>
      <td class="n">${a.gps ? fmtKm(a.distance_m) : "--"}</td>
      <td class="n">${fmtTime(a.elapsed_s)}</td>
      <td class="n">${speedText(a)}</td>
      <td class="n">${a.avg_hr ? `${a.avg_hr}` : '<span class="muted">--</span>'}</td>
      <td class="n">${a.gps ? `+${Math.round(a.elev_gain_m)} m` : "--"}</td>
      <td class="n" title="${a.difficulty ? difficultyName(a.difficulty) : ""}">${a.difficulty || '<span class="muted">--</span>'}</td>
      <td class="n">${a.passes ? `<b>${a.passes}</b>` : '<span class="muted">0</span>'}</td>
      <td class="r"><button class="icon" data-route>${t("Ver ruta", "View route")}</button></td>
    </tr>`).join("");
}
// Un clic: la ruta en el mapa de abajo (para reconocerla). Doble clic o «Ver ruta»: la pestaña Ruta.
$("actRows").addEventListener("click", (e) => {
  const tr = e.target.closest("tr"); if (!tr) return;
  if (e.target.closest("[data-route]")) return go(`ruta/${tr.dataset.id}`);
  previewActivity(tr.dataset.id);
});
$("actRows").addEventListener("dblclick", (e) => { const tr = e.target.closest("tr"); if (tr) go(`ruta/${tr.dataset.id}`); });

let actMap = null, actLayer = null;
async function previewActivity(id) {
  AC.selected = id;
  for (const tr of $("actRows").querySelectorAll("tr")) tr.classList.toggle("selected", tr.dataset.id === id);
  const a = AC.list.find((x) => x.id === id);
  $("actPreview").hidden = false;
  if (!actMap) { actMap = makeMap("actMap"); actLayer = L.layerGroup().addTo(actMap); }
  $("actPreview").classList.toggle("noGps", !a.gps);
  actMap.invalidateSize();
  $("actPreviewInfo").innerHTML = `<b>${esc(a.title || a.name)}</b><span class="muted">${fmtDateTime(a.started_at)} · ${a.gps ? fmtKm(a.distance_m) : fmtTime(a.elapsed_s)}</span>` +
    sportSelectHTML(a) +
    `<button class="icon" data-open>${t("Ver ruta →", "View route →")}</button>`;
  actLayer.clearLayers();
  if (!a.gps) return;
  let pts;
  try { pts = (await api("GET", `/api/activities/${id}/track`)).points; }
  catch (e) { return toast(e.message, true); }
  if (AC.selected !== id) return; // se eligió otra mientras cargaba
  actLayer.clearLayers();
  L.polyline(pts, { color: "#fff", weight: 7, opacity: 0.8, interactive: false }).addTo(actLayer);
  const line = L.polyline(pts, { color: cssVar("--track") || "#2f6fdb", weight: 4 }).addTo(actLayer);
  L.marker(pts[0], { icon: pinIcon("start"), interactive: false }).addTo(actLayer);
  L.marker(pts[pts.length - 1], { icon: pinIcon("end"), interactive: false }).addTo(actLayer);
  actMap.fitBounds(line.getBounds(), { padding: [30, 30] });
}
$("actPreviewInfo").addEventListener("click", (e) => { if (e.target.closest("[data-open]") && AC.selected) go(`ruta/${AC.selected}`); });
$("actPreviewInfo").addEventListener("change", async (e) => {
  if (!e.target.dataset.sport) return;
  try {
    const a = await saveSport(e.target);
    AC.list = AC.list.map((x) => (x.id === a.id ? a : x));
    renderActivities();
  } catch (err) { toast(err.message, true); }
});
$("actSport").addEventListener("change", () => { rememberFilter($("actSport"), "skkst-act-sport"); renderActivities(); });
$("actFilter").addEventListener("input", renderActivities);
$("actOnlyPasses").addEventListener("change", renderActivities);

// ---------- progreso -----------------------------------------------------------------------------
function setBusy(b) {
  AC.busy = b;
  for (const id of ["scanPathBtn", "refreshBtn"]) $(id).disabled = b;
  for (const id of ["scanFiles", "scanDir"]) { $(id).disabled = b; $(id).parentElement.classList.toggle("disabled", b); }
  if (b) $("importBox").scrollIntoView({ block: "nearest" });
}
function showProgress(frac, text, counts = "") {
  $("importBox").hidden = false;
  $("progBar").style.width = `${Math.round(Math.max(0, Math.min(1, frac)) * 100)}%`;
  $("progBar").classList.toggle("indeterminate", frac == null);
  $("progText").innerHTML = text;
  $("progCounts").innerHTML = counts;
}

// Sube los ficheros elegidos en el navegador, con su barra (fetch no da progreso de subida).
function uploadWithProgress(fd, total) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/activities/import-files");
    xhr.setRequestHeader("X-Lang", LANG);
    xhr.upload.onprogress = (e) => e.lengthComputable &&
      showProgress(e.loaded / e.total, t(`Subiendo ${total} ficheros…`, `Uploading ${total} files…`) + ` ${Math.round((e.loaded / e.total) * 100)} %`);
    xhr.upload.onload = () => showProgress(null, t("Preparando la importación…", "Preparing the import…"));
    xhr.onload = () => {
      let data = {}; try { data = JSON.parse(xhr.responseText); } catch { /* respuesta vacía */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(new Error(typeof data.detail === "string" ? data.detail : `Error ${xhr.status}`));
    };
    xhr.onerror = () => reject(new Error(t("Se perdió la conexión con el servidor durante la subida", "The connection to the server was lost during the upload")));
    xhr.send(fd);
  });
}

async function followJob(start) {
  if (AC.busy) return toast(t("Ya hay una importación en marcha", "An import is already running"), true);
  setBusy(true);
  $("scanResult").innerHTML = "";
  try {
    const { job, missing } = await start();
    if (missing && missing.length) toast(t("No se encuentra: ", "Not found: ") + missing.join(", "), true);
    for (;;) {
      const st = await api("GET", `/api/jobs/${job}`);
      if (st.state === "error") throw new Error(st.error || t("La importación falló", "The import failed"));
      const left = st.files - st.done, secs = st.elapsed_s;
      const eta = st.done > 5 && left > 0 ? t(" · quedan unos ", " · about ") + fmtTime((secs / st.done) * left) + t("", " left") : "";
      showProgress(st.files ? st.done / st.files : 1,
        st.state === "done" ? t(`<b>Terminado</b>: ${st.files} ficheros en ${fmtTime(secs)}`, `<b>Done</b>: ${st.files} files in ${fmtTime(secs)}`)
          : t(`Fichero <b>${st.done}</b> de <b>${st.files}</b>`, `File <b>${st.done}</b> of <b>${st.files}</b>`) +
            `${eta}<br><span class="muted">${esc(st.current || "")}</span>`,
        t(`${st.added} nuevas · ${st.known} ya guardadas · ${st.duplicates} repetidas · ${st.no_time} sin tiempos`,
          `${st.added} new · ${st.known} already saved · ${st.duplicates} repeated · ${st.no_time} without times`) +
          (st.errors ? ` · <span class="ab">${st.errors} ${t("con error", "with errors")}</span>` : ""));
      if (st.state === "done") { renderImport(st.result); break; }
      await new Promise((r) => setTimeout(r, 500));
    }
    await Promise.all([App.loadSegments(), loadActivities()]);
    refreshSetup();
  } catch (e) {
    showProgress(0, `<span class="ab">${esc(e.message)}</span>`);
    toast(e.message, true);
  } finally { setBusy(false); }
}

function renderImport(r) {
  const rows = r.efforts.map((e) => `<tr>
      <td>${fmtDate(e.started_at)}</td><td>${esc(e.segment)}</td>
      <td class="t">${fmtTime(e.elapsed_s)}${e.new_record ? '<span class="prtag">PR</span>' : ""}</td></tr>`).join("");
  const dups = r.duplicates.map((d) => `<li>${esc(d.file)} <span class="muted">= ${esc(d.same_as)} (${fmtDate(d.started_at)})</span></li>`).join("");
  $("scanResult").innerHTML = `
    <div class="stats">
      <div class="stat"><b>${r.added.length}</b><span>${t("nuevas", "new")}</span></div>
      <div class="stat"><b>${r.known + r.duplicates.length}</b><span>${t("ya estaban", "already there")}</span></div>
      <div class="stat"><b>${r.passes_added}</b><span>${t("pasadas nuevas", "new efforts")}</span></div>
    </div>
    <p>${r.replaced.length ? `${plural(r.replaced.length, "sustituida por el FIT", "sustituidas por el FIT", "replaced by the FIT", "replaced by the FIT")} · ` : ""}
      ${r.no_time.length ? `${r.no_time.length} ${t("sin tiempos o sin datos (rutas planificadas, se ignoran)", "without times or data (planned routes, ignored)")} · ` : ""}
      ${r.errors.length ? `<span class="ab">${r.errors.length} ${t("con error", "with errors")}</span>` : ""}</p>
    ${rows ? `<table><tr><th>${t("Fecha", "Date")}</th><th>${t("Segmento", "Segment")}</th><th>${t("Tiempo", "Time")}</th></tr>${rows}</table>`
      : r.added.length ? `<p class="muted">${t("Ninguna de las nuevas pasa por tus segmentos.", "None of the new ones go through your segments.")}</p>` : ""}
    ${dups ? `<details><summary>${t("Repetidas con otro nombre (no se copian)", "Repeats under another name (not copied)")}</summary><ul class="small">${dups}</ul></details>` : ""}
    ${r.errors.length ? `<details open><summary>${t("Ficheros con error", "Files with errors")}</summary>${r.errors.map((x) => `<div class="warn">${esc(x.file)}: ${esc(x.error)}</div>`).join("")}</details>` : ""}`;
}

function importUpload(fileList) {
  const files = [...fileList].filter((f) => EXT.test(f.name));
  if (!files.length) return toast(t("No hay ficheros GPX, TCX o FIT (ni .gz)", "No GPX, TCX or FIT files (nor .gz)"), true);
  const fd = new FormData(); files.forEach((f) => fd.append("files", f));
  followJob(() => uploadWithProgress(fd, files.length));
}
$("scanDir").addEventListener("change", (e) => { importUpload(e.target.files); e.target.value = ""; });
$("scanFiles").addEventListener("change", (e) => { importUpload(e.target.files); e.target.value = ""; });
$("scanPathBtn").addEventListener("click", () => {
  const path = $("scanPath").value.trim();
  if (!path) return toast(t("Escribe la ruta de la carpeta", "Type the folder path"), true);
  showProgress(null, t("Buscando ficheros en la carpeta…", "Looking for files in the folder…"));
  followJob(async () => { const r = await api("POST", "/api/activities/import-path", { path }); $("scanPath").value = ""; return r; });
});
$("scanPath").addEventListener("keydown", (e) => { if (e.key === "Enter") $("scanPathBtn").click(); });
$("refreshBtn").addEventListener("click", () => {
  showProgress(null, t("Buscando ficheros nuevos en tus carpetas…", "Looking for new files in your folders…"));
  followJob(() => api("POST", "/api/activities/refresh"));
});

// Al abrir una versión nueva, lo guardado se recalcula una vez en segundo plano: se ve aquí cómo va.
async function followStats(job) {
  setBusy(true);
  toast(t("Recalculando tus actividades con la versión nueva…", "Recalculating your activities with the new version…"));
  try {
    for (;;) {
      const st = await api("GET", `/api/jobs/${job}`);
      showProgress(st.files ? st.done / st.files : 1,
        st.state === "running" ? t(`Recalculando: <b>${st.done}</b> de <b>${st.files}</b>`, `Recalculating: <b>${st.done}</b> of <b>${st.files}</b>`) +
          `<br><span class="muted">${esc(st.current || "")}</span>` : t("<b>Actividades recalculadas</b>", "<b>Activities recalculated</b>"));
      if (st.state !== "running") break;
      await new Promise((r) => setTimeout(r, 1000));
    }
    await loadActivities();
    if (App.current && App.tabs[App.current].refresh) App.tabs[App.current].refresh();
  } catch (e) { toast(e.message, true); } finally { setBusy(false); }
}

App.tabs.actividades = { show() { if (!AC.busy) loadActivities(); if (actMap) actMap.invalidateSize(); } };
window.addEventListener("load", async () => {
  await loadActivities();
  // Si se recargó la página con una importación en marcha, seguir mostrando su progreso.
  try {
    const { job, kind } = await api("GET", "/api/jobs/current");
    if (job && kind === "stats") followStats(job);
    if (job && kind === "import") { showProgress(null, t("Importación en marcha…", "Import in progress…")); followJob(async () => ({ job })); }
  } catch { /* sin importación en marcha */ }
});
