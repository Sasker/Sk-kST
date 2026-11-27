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
  } finally { b.disabled = false; b.textContent = "Enviar al Karoo por cable"; }
});

App.tabs.exportar = { show() { renderPkgSummary(); } };
