"use strict";
// Pestaña 5: generar el paquete para el Karoo, descargarlo o enviarlo por cable.

function renderPkgSummary() {
  const segs = App.segments, withPr = segs.filter((s) => s.record).length;
  $("pkgSummary").innerHTML = [
    [String(segs.length), "segmentos"], [String(withPr), "con PR"],
    [String(segs.filter((s) => s.average).length), "con Media 6"],
  ].map(([v, l]) => `<div class="stat"><b>${v}</b><span>${l}</span></div>`).join("");
}
App.onSegments(renderPkgSummary);

$("pkgBtn").addEventListener("click", async () => {
  try {
    const r = await api("POST", "/api/package");
    $("pkgResult").innerHTML = `<p>Paquete generado: ${r.segment_count} segmentos en ${r.cells} celdas.<br>
      <code>${esc(r.path)}</code></p>`;
    toast("Paquete generado");
  } catch (e) { toast(e.message, true); }
});

$("pushBtn").addEventListener("click", async () => {
  const b = $("pushBtn");
  b.disabled = true; b.textContent = "Enviando…";
  try {
    const r = await api("POST", "/api/karoo/push");
    $("pkgResult").innerHTML = `<p class="ok">Enviado al Karoo ${esc(r.serial)}: ${r.segment_count} segmentos en ${r.cells} celdas.</p>`;
    toast("Paquete enviado al Karoo");
  } catch (e) {
    $("pkgResult").innerHTML = `<div class="warn">${esc(e.message)}</div>`;
    toast(e.message, true);
  } finally { b.disabled = false; b.textContent = "Enviar al Karoo sin bajar actividades"; }
});

// ---------- sincronizar ----------------------------------------------------------------------------
$("syncBtn").addEventListener("click", async () => {
  const b = $("syncBtn");
  b.disabled = true;
  $("syncBox").hidden = false;
  $("syncBar").classList.add("indeterminate"); $("syncBar").style.width = "";
  $("syncText").textContent = "Conectando con el Karoo…";
  try {
    const { job } = await api("POST", "/api/karoo/sync");
    await pollJob(job, (st) => {
      const importing = st.files && st.done;
      $("syncBar").classList.toggle("indeterminate", !importing);
      if (importing) $("syncBar").style.width = `${Math.round((st.done / st.files) * 100)}%`;
      $("syncText").innerHTML = esc(st.current || (importing ? `Analizando ${st.done} de ${st.files}` : "Trabajando…"));
    });
    const r = await api("GET", `/api/karoo/sync/${job}`);
    $("syncBar").classList.remove("indeterminate"); $("syncBar").style.width = "100%";
    const sims = r.simulated.map((s) => `<li>${esc(s.file)}: ${esc(s.why)}</li>`).join("");
    const diffs = r.differ.map((c) => `<li class="ab">${esc(c.segment)} ${fmtDateTime(c.started_at)}: Karoo ${fmtTime(c.karoo_s)} · PC ${fmtTime(c.pc_s)}</li>`).join("");
    const only = r.only_karoo.map((c) => `<li>${esc(c.segment)} ${fmtDateTime(c.started_at)}: ${fmtTime(c.karoo_s)} (solo en el Karoo, añadida)</li>`).join("");
    const ok = r.checked - r.differ.length - r.only_karoo.length;
    $("syncText").innerHTML = `<b>✔ Sincronizado</b><br>
      ${r.fits_on_device} actividades en el Karoo · ${r.downloaded} nuevas bajadas · ${r.added} guardadas ·
      ${r.passes_added} ${r.passes_added === 1 ? "pasada nueva" : "pasadas nuevas"}<br>
      ${r.checked ? `Pasadas medidas por el Karoo: ${r.checked} · <b>${ok}</b> cuadran con el PC<br>` : ""}
      ${r.pushed ? `Paquete forzado enviado (${r.segment_count} segmentos): el Karoo lo cargará al empezar la próxima actividad.` : ""}
      ${sims ? `<details open><summary>Salidas simuladas descartadas</summary><ul>${sims}</ul></details>` : ""}
      ${diffs ? `<details open><summary>No cuadran</summary><ul>${diffs}</ul></details>` : ""}
      ${only ? `<details open><summary>Solo las tenía el Karoo</summary><ul>${only}</ul></details>` : ""}`;
    await App.loadSegments();
    refreshKarooLink();
    toast("Sincronizado con el Karoo");
  } catch (e) {
    $("syncBar").classList.remove("indeterminate"); $("syncBar").style.width = "0%";
    $("syncText").innerHTML = `<span class="ab">${esc(e.message)}</span>`;
    toast(e.message, true);
  } finally { b.disabled = false; }
});

// ---------- cómo se llega al Karoo (cable / WiFi) y emparejar ----------------------------------------
async function refreshKarooLink() {
  const el = $("karooLink");
  el.textContent = "Buscando el Karoo…";
  try {
    const s = await api("GET", "/api/karoo/status");
    const parts = [];
    if (s.cable) parts.push(`🔌 por cable (${esc(s.cable)})`);
    if (s.wifi && s.wifi.ok) parts.push(`📶 por WiFi (${esc(s.wifi.name || "Karoo")}, ${esc(s.wifi.host)})`);
    else if (s.wifi && !s.wifi.ok) parts.push(`<span class="ab">el Karoo de ${esc(s.wifi.host)} no reconoce este PC: vuelve a emparejar</span>`);
    else if (s.paired) parts.push(`WiFi: emparejado con ${esc(s.paired.name || "Karoo")}, pero ahora no responde (¿apagado, otra red o actividad en curso?)`);
    else parts.push("WiFi: sin emparejar");
    el.innerHTML = `Karoo: ${parts.join(" · ")}` + (s.cable || (s.wifi && s.wifi.ok) ? "" : ' · <span class="ab">no disponible</span>');
  } catch (e) { el.textContent = "No se pudo comprobar el Karoo: " + e.message; }
}

$("pairBtn").addEventListener("click", async () => {
  const code = $("pairCode").value.replace(/\s/g, "");
  if (!/^\d{6}$/.test(code)) return toast("El código tiene 6 dígitos", true);
  const b = $("pairBtn");
  b.disabled = true; b.textContent = "Emparejando…";
  try {
    const r = await api("POST", "/api/karoo/pair", { code, host: $("pairHost").value.trim() });
    $("pairResult").innerHTML = `<span class="ok">✔ Emparejado con ${esc(r.name)} (${esc(r.host)}:${r.port}).</span> Ya puedes sincronizar por WiFi.`;
    $("pairCode").value = "";
    toast("Karoo emparejado");
    refreshKarooLink();
  } catch (e) {
    $("pairResult").innerHTML = `<span class="ab">${esc(e.message)}</span>`;
  } finally { b.disabled = false; b.textContent = "Emparejar"; }
});

App.tabs.exportar = { show() { renderPkgSummary(); refreshKarooLink(); } };
