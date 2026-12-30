"use strict";
// Pestaña 5: generar el paquete para el Karoo, descargarlo o enviarlo por cable.

function renderPkgSummary() {
  const segs = App.segments, withPr = segs.filter((s) => s.record).length;
  $("pkgSummary").innerHTML = [
    [String(segs.length), t("segmentos", "segments")], [String(withPr), t("con PR", "with PR")],
    [String(segs.filter((s) => s.average).length), t("con Media 6", "with AVG 6")],
  ].map(([v, l]) => `<div class="stat"><b>${v}</b><span>${l}</span></div>`).join("");
}
App.onSegments(renderPkgSummary);

$("pkgBtn").addEventListener("click", async () => {
  try {
    const r = await api("POST", "/api/package");
    $("pkgResult").innerHTML = `<p>${t(`Paquete generado: ${r.segment_count} segmentos en ${r.cells} celdas.`,
      `Package built: ${r.segment_count} segments in ${r.cells} cells.`)}<br>
      <code>${esc(r.path)}</code></p>`;
    toast(t("Paquete generado", "Package built"));
  } catch (e) { toast(e.message, true); }
});

$("pushBtn").addEventListener("click", async () => {
  const b = $("pushBtn");
  b.disabled = true; b.textContent = t("Enviando…", "Sending…");
  try {
    const r = await api("POST", "/api/karoo/push");
    $("pkgResult").innerHTML = `<p class="ok">${t(`Enviado al Karoo ${esc(r.serial)}: ${r.segment_count} segmentos en ${r.cells} celdas.`,
      `Sent to Karoo ${esc(r.serial)}: ${r.segment_count} segments in ${r.cells} cells.`)}</p>`;
    toast(t("Paquete enviado al Karoo", "Package sent to the Karoo"));
  } catch (e) {
    $("pkgResult").innerHTML = `<div class="warn">${esc(e.message)}</div>`;
    toast(e.message, true);
  } finally { b.disabled = false; b.textContent = t("Enviar al Karoo sin bajar actividades", "Send to the Karoo without downloading activities"); }
});

// ---------- sincronizar ----------------------------------------------------------------------------
// La misma en Inicio y en Exportar: `b` es el botón y box, bar y text, donde se cuenta cómo va. Devuelve si ha ido bien.
async function syncKaroo(b, box, bar, text) {
  b.disabled = true;
  box.hidden = false;
  bar.classList.add("indeterminate"); bar.style.width = "";
  text.textContent = t("Conectando con el Karoo…", "Connecting to the Karoo…");
  try {
    const { job } = await api("POST", "/api/karoo/sync");
    await pollJob(job, (st) => {
      const importing = st.files && st.done;
      bar.classList.toggle("indeterminate", !importing);
      if (importing) bar.style.width = `${Math.round((st.done / st.files) * 100)}%`;
      text.innerHTML = esc(st.current || (importing ? t(`Analizando ${st.done} de ${st.files}`, `Analysing ${st.done} of ${st.files}`) : t("Trabajando…", "Working…")));
    });
    const r = await api("GET", `/api/karoo/sync/${job}`);
    bar.classList.remove("indeterminate"); bar.style.width = "100%";
    const sims = r.simulated.map((s) => `<li>${esc(s.file)}: ${esc(s.why)}</li>`).join("");
    const diffs = r.differ.map((c) => `<li class="ab">${esc(c.segment)} ${fmtDateTime(c.started_at)}: Karoo ${fmtTime(c.karoo_s)} · PC ${fmtTime(c.pc_s)}</li>`).join("");
    const only = r.only_karoo.map((c) => `<li>${esc(c.segment)} ${fmtDateTime(c.started_at)}: ${fmtTime(c.karoo_s)} (${t("solo en el Karoo, añadida", "only on the Karoo, added")})</li>`).join("");
    const gone = r.discarded.map((c) => `<li>${esc(c.segment)} ${fmtDateTime(c.started_at)}: ${fmtTime(c.karoo_s)}</li>`).join("");
    const ok = r.checked - r.differ.length - r.only_karoo.length - r.discarded.length;
    text.innerHTML = `<b>${t("✔ Sincronizado", "✔ Synced")}</b>${ridesHTML(r.rides)}
      <details ${r.rides.length && !(sims || gone || diffs || only) ? "" : "open"}><summary>${t("Detalles de la sincronización", "Sync details")}</summary>
      ${t(`${r.fits_on_device} actividades en el Karoo · ${r.downloaded} nuevas bajadas · ${r.added} guardadas · `,
        `${r.fits_on_device} activities on the Karoo · ${r.downloaded} new downloaded · ${r.added} saved · `)}
      ${plural(r.passes_added, "pasada nueva", "pasadas nuevas", "new effort", "new efforts")}<br>
      ${r.checked ? t(`Pasadas medidas por el Karoo: ${r.checked} · <b>${ok}</b> cuadran con el PC<br>`,
        `Efforts measured by the Karoo: ${r.checked} · <b>${ok}</b> match the PC<br>`) : ""}
      ${r.pushed ? t(`Paquete forzado enviado (${r.segment_count} segmentos): el Karoo lo cargará al empezar la próxima actividad.`,
        `Forced package sent (${r.segment_count} segments): the Karoo will load it when the next ride starts.`) : ""}
      ${sims ? `<details open><summary>${t("Salidas simuladas descartadas", "Simulated rides discarded")}</summary><ul>${sims}</ul></details>` : ""}
      ${gone ? `<details open><summary>${t("Pasadas de salidas simuladas, descartadas", "Efforts from simulated rides, discarded")}</summary><ul>${gone}</ul></details>` : ""}
      ${diffs ? `<details open><summary>${t("No cuadran", "Do not match")}</summary><ul>${diffs}</ul></details>` : ""}
      ${only ? `<details open><summary>${t("Solo las tenía el Karoo", "Only the Karoo had them")}</summary><ul>${only}</ul></details>` : ""}</details>`;
    await App.loadSegments();
    refreshKarooLink();
    toast(t("Sincronizado con el Karoo", "Synced with the Karoo"));
  } catch (e) {
    bar.classList.remove("indeterminate"); bar.style.width = "0%";
    text.innerHTML = `<span class="ab">${esc(e.message)}</span>`;
    toast(e.message, true);
    return false;
  } finally { b.disabled = false; }
  return true;
}
$("syncBtn").addEventListener("click", () => syncKaroo($("syncBtn"), $("syncBox"), $("syncBar"), $("syncText")));

// ---------- cómo se llega al Karoo (cable / WiFi) y emparejar ----------------------------------------
async function refreshKarooLink() {
  const el = $("karooLink");
  el.textContent = t("Buscando el Karoo…", "Looking for the Karoo…");
  try {
    const s = await api("GET", "/api/karoo/status");
    const parts = [];
    if (s.cable) parts.push(t(`🔌 por cable (${esc(s.cable)})`, `🔌 over USB (${esc(s.cable)})`));
    if (s.wifi && s.wifi.ok) parts.push(t(`📶 por WiFi (${esc(s.wifi.name || "Karoo")}, ${esc(s.wifi.host)})`, `📶 over WiFi (${esc(s.wifi.name || "Karoo")}, ${esc(s.wifi.host)})`));
    else if (s.wifi && !s.wifi.ok) parts.push(`<span class="ab">${t(`el Karoo de ${esc(s.wifi.host)} no reconoce este PC: vuelve a emparejar`,
      `the Karoo at ${esc(s.wifi.host)} does not recognise this PC: pair again`)}</span>`);
    else if (s.paired) parts.push(t(`WiFi: emparejado con ${esc(s.paired.name || "Karoo")}, pero ahora no responde (¿apagado, otra red o actividad en curso?)`,
      `WiFi: paired with ${esc(s.paired.name || "Karoo")}, but not answering now (off, another network or a ride in progress?)`));
    else parts.push(t("WiFi: sin emparejar", "WiFi: not paired"));
    el.innerHTML = `Karoo: ${parts.join(" · ")}` + (s.cable || (s.wifi && s.wifi.ok) ? "" : ` · <span class="ab">${t("no disponible", "not available")}</span>`);
  } catch (e) { el.textContent = t("No se pudo comprobar el Karoo: ", "Could not check the Karoo: ") + e.message; }
}

$("pairBtn").addEventListener("click", async () => {
  const code = $("pairCode").value.replace(/\s/g, "");
  if (!/^\d{6}$/.test(code)) return toast(t("El código tiene 6 dígitos", "The code has 6 digits"), true);
  const b = $("pairBtn");
  b.disabled = true; b.textContent = t("Emparejando…", "Pairing…");
  try {
    const r = await api("POST", "/api/karoo/pair", { code, host: $("pairHost").value.trim() });
    $("pairResult").innerHTML = t(`<span class="ok">✔ Emparejado con ${esc(r.name)} (${esc(r.host)}:${r.port}).</span> Ya puedes sincronizar por WiFi.`,
      `<span class="ok">✔ Paired with ${esc(r.name)} (${esc(r.host)}:${r.port}).</span> You can now sync over WiFi.`);
    $("pairCode").value = "";
    toast(t("Karoo emparejado", "Karoo paired"));
    refreshKarooLink(); refreshSetup();
  } catch (e) {
    $("pairResult").innerHTML = `<span class="ab">${esc(e.message)}</span>`;
  } finally { b.disabled = false; b.textContent = t("Emparejar", "Pair"); }
});

App.tabs.exportar = { show() { renderPkgSummary(); refreshKarooLink(); } };
