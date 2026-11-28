"use strict";
// Pestaña 3: carpeta de actividades. Añadir (sin duplicados), actualizar y buscar pasadas.

const AC = { list: [], folders: [], busy: false };
const EXT = /\.(gpx|tcx|fit)(\.gz)?$/i;

async function loadActivities() {
  try {
    const r = await api("GET", "/api/activities");
    AC.list = r.activities; AC.folders = r.folders;
    $("actFolder").innerHTML = `Copias en <code>${esc(r.folder)}</code>`;
    $("actCountTab").textContent = AC.list.length || "";
    renderFolders();
    renderActivities();
  } catch (e) { toast(e.message, true); }
}

function renderFolders() {
  $("folderList").innerHTML = AC.folders.map((f) => `
    <div class="item folder"><span class="name" title="${esc(f)}">📁 ${esc(f)}</span>
      <button class="icon" data-forget="${esc(f)}" title="Dejar de recordar esta carpeta (no borra nada)">Quitar</button></div>`).join("");
  $("refreshBtn").hidden = !AC.folders.length;
}
$("folderList").addEventListener("click", async (e) => {
  const f = e.target.dataset.forget; if (!f) return;
  try { AC.folders = (await api("POST", "/api/activities/folders/forget", { path: f })).folders; renderFolders(); }
  catch (err) { toast(err.message, true); }
});

// Velocidad media en movimiento si se conoce (actividades importadas desde ahora o ya abiertas).
function speedText(a) {
  const t = a.moving_s || a.elapsed_s;
  return t ? `${((a.distance_m / t) * 3.6).toFixed(1).replace(".", ",")}` : "--";
}

function renderActivities() {
  const q = $("actFilter").value.trim().toLowerCase(), only = $("actOnlyPasses").checked;
  const rows = AC.list.filter((a) => (!only || a.passes) &&
    (!q || a.name.toLowerCase().includes(q) || a.started_at.startsWith(q) || fmtDate(a.started_at).includes(q)));
  $("actCount").textContent = AC.list.length ? (rows.length === AC.list.length ? AC.list.length : `${rows.length} de ${AC.list.length}`) : "";
  $("actEmpty").hidden = AC.list.length > 0;
  $("actRows").innerHTML = rows.map((a) => `
    <tr data-id="${a.id}">
      <td class="t">${fmtDateTime(a.started_at)}</td>
      <td><b>${esc(a.name)}</b><br><span class="muted small">${esc(a.original_name)}</span></td>
      <td class="n">${fmtKm(a.distance_m)}</td>
      <td class="n">${fmtTime(a.elapsed_s)}</td>
      <td class="n">${speedText(a)}</td>
      <td class="n">${a.avg_hr ? `${a.avg_hr}` : '<span class="muted">--</span>'}</td>
      <td class="n">+${Math.round(a.elev_gain_m)} m</td>
      <td class="n">${a.passes ? `<b>${a.passes}</b>` : '<span class="muted">0</span>'}</td>
      <td class="r"><button class="icon">Ver ruta</button></td>
    </tr>`).join("");
}
$("actRows").addEventListener("click", (e) => { const tr = e.target.closest("tr"); if (tr) go(`ruta/${tr.dataset.id}`); });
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
    xhr.upload.onprogress = (e) => e.lengthComputable &&
      showProgress(e.loaded / e.total, `Subiendo ${total} ficheros… ${Math.round((e.loaded / e.total) * 100)} %`);
    xhr.upload.onload = () => showProgress(null, "Preparando la importación…");
    xhr.onload = () => {
      let data = {}; try { data = JSON.parse(xhr.responseText); } catch { /* respuesta vacía */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(new Error(typeof data.detail === "string" ? data.detail : `Error ${xhr.status}`));
    };
    xhr.onerror = () => reject(new Error("Se perdió la conexión con el servidor durante la subida"));
    xhr.send(fd);
  });
}

async function followJob(start) {
  if (AC.busy) return toast("Ya hay una importación en marcha", true);
  setBusy(true);
  $("scanResult").innerHTML = "";
  try {
    const { job, missing } = await start();
    if (missing && missing.length) toast(`No se encuentra: ${missing.join(", ")}`, true);
    for (;;) {
      const st = await api("GET", `/api/jobs/${job}`);
      if (st.state === "error") throw new Error(st.error || "La importación falló");
      const left = st.files - st.done, secs = st.elapsed_s;
      const eta = st.done > 5 && left > 0 ? ` · quedan unos ${fmtTime((secs / st.done) * left)}` : "";
      showProgress(st.files ? st.done / st.files : 1,
        st.state === "done" ? `<b>Terminado</b>: ${st.files} ficheros en ${fmtTime(secs)}`
          : `Fichero <b>${st.done}</b> de <b>${st.files}</b>${eta}<br><span class="muted">${esc(st.current || "")}</span>`,
        `${st.added} nuevas · ${st.known} ya guardadas · ${st.duplicates} repetidas · ${st.no_time} sin tiempos` +
          (st.errors ? ` · <span class="ab">${st.errors} con error</span>` : ""));
      if (st.state === "done") { renderImport(st.result); break; }
      await new Promise((r) => setTimeout(r, 500));
    }
    await Promise.all([App.loadSegments(), loadActivities()]);
  } catch (e) {
    showProgress(0, `<span class="ab">${esc(e.message)}</span>`);
    toast(e.message, true);
  } finally { setBusy(false); }
}

function renderImport(r) {
  const n = (x, one, many) => `${x} ${x === 1 ? one : many}`;
  const rows = r.efforts.map((e) => `<tr>
      <td>${fmtDate(e.started_at)}</td><td>${esc(e.segment)}</td>
      <td class="t">${fmtTime(e.elapsed_s)}${e.new_record ? '<span class="prtag">PR</span>' : ""}</td></tr>`).join("");
  const dups = r.duplicates.map((d) => `<li>${esc(d.file)} <span class="muted">= ${esc(d.same_as)} (${fmtDate(d.started_at)})</span></li>`).join("");
  $("scanResult").innerHTML = `
    <div class="stats">
      <div class="stat"><b>${r.added.length}</b><span>nuevas</span></div>
      <div class="stat"><b>${r.known + r.duplicates.length}</b><span>ya estaban</span></div>
      <div class="stat"><b>${r.passes_added}</b><span>pasadas nuevas</span></div>
    </div>
    <p>${r.replaced.length ? `${n(r.replaced.length, "sustituida por el FIT", "sustituidas por el FIT")} · ` : ""}
      ${r.no_time.length ? `${r.no_time.length} sin tiempos (rutas planificadas, se ignoran) · ` : ""}
      ${r.errors.length ? `<span class="ab">${r.errors.length} con error</span>` : ""}</p>
    ${rows ? `<table><tr><th>Fecha</th><th>Segmento</th><th>Tiempo</th></tr>${rows}</table>`
      : r.added.length ? `<p class="muted">Ninguna de las nuevas pasa por tus segmentos.</p>` : ""}
    ${dups ? `<details><summary>Repetidas con otro nombre (no se copian)</summary><ul class="small">${dups}</ul></details>` : ""}
    ${r.errors.length ? `<details open><summary>Ficheros con error</summary>${r.errors.map((x) => `<div class="warn">${esc(x.file)}: ${esc(x.error)}</div>`).join("")}</details>` : ""}`;
}

function importUpload(fileList) {
  const files = [...fileList].filter((f) => EXT.test(f.name));
  if (!files.length) return toast("No hay ficheros GPX, TCX o FIT (ni .gz)", true);
  const fd = new FormData(); files.forEach((f) => fd.append("files", f));
  followJob(() => uploadWithProgress(fd, files.length));
}
$("scanDir").addEventListener("change", (e) => { importUpload(e.target.files); e.target.value = ""; });
$("scanFiles").addEventListener("change", (e) => { importUpload(e.target.files); e.target.value = ""; });
$("scanPathBtn").addEventListener("click", () => {
  const path = $("scanPath").value.trim();
  if (!path) return toast("Escribe la ruta de la carpeta", true);
  showProgress(null, "Buscando ficheros en la carpeta…");
  followJob(async () => { const r = await api("POST", "/api/activities/import-path", { path }); $("scanPath").value = ""; return r; });
});
$("scanPath").addEventListener("keydown", (e) => { if (e.key === "Enter") $("scanPathBtn").click(); });
$("refreshBtn").addEventListener("click", () => {
  showProgress(null, "Buscando ficheros nuevos en tus carpetas…");
  followJob(() => api("POST", "/api/activities/refresh"));
});

App.tabs.actividades = { show() { if (!AC.busy) loadActivities(); } };
window.addEventListener("load", async () => {
  await loadActivities();
  // Si se recargó la página con una importación en marcha, seguir mostrando su progreso.
  try {
    const { job, kind } = await api("GET", "/api/jobs/current");
    if (job && kind === "import") { showProgress(null, "Importación en marcha…"); followJob(async () => ({ job })); }
  } catch { /* sin importación en marcha */ }
});
