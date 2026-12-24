"use strict";
// Pestaña Resumen: totales y medias de las actividades por años (plegados) y meses.

const MONTHS = [...Array(12).keys()].map((m) => {
  const s = new Date(2000, m, 1).toLocaleString(LOCALE, { month: "long" });
  return s.charAt(0).toUpperCase() + s.slice(1);
});
const SM = { open: new Set() };
try { SM.open = new Set(JSON.parse(localStorage.getItem("skkst-summary-open") || "[]")); } catch { /* sin almacenamiento */ }

function summarize(acts) {
  const n = acts.length;
  const dist = acts.reduce((s, a) => s + a.distance_m, 0);
  const time = acts.reduce((s, a) => s + a.elapsed_s, 0);
  const gain = acts.reduce((s, a) => s + (a.elev_gain_m || 0), 0);
  const maxD = acts.reduce((m, a) => Math.max(m, a.distance_m), 0);
  // Pulso: media de las medias ponderada por el tiempo en movimiento (solo las que tienen pulso) y el máximo.
  const withHr = acts.filter((a) => a.avg_hr);
  const hrTime = withHr.reduce((s, a) => s + (a.moving_s || a.elapsed_s || 0), 0);
  const avgHr = hrTime ? withHr.reduce((s, a) => s + a.avg_hr * (a.moving_s || a.elapsed_s || 0), 0) / hrTime : null;
  const maxHr = acts.reduce((m, a) => Math.max(m, a.max_hr || 0), 0) || null;
  return { n, dist, time, gain, maxD, avgD: n ? dist / n : 0, avgT: n ? time / n : 0, avgG: n ? gain / n : 0, avgHr, maxHr };
}

const kmShort = (m) => (m / 1000).toLocaleString(LOCALE, { maximumFractionDigits: 1, minimumFractionDigits: 1 });
const hours = (s) => {
  const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
  return `${h.toLocaleString(LOCALE)} h ${String(m).padStart(2, "0")} min`;
};

function summaryRow(label, s, cls, attrs = "") {
  return `<tr class="${cls}" ${attrs}>
    <td>${label}</td><td class="n">${s.n}</td>
    <td class="n">${kmShort(s.dist)}</td><td class="n">${hours(s.time)}</td>
    <td class="n">${Math.round(s.gain).toLocaleString(LOCALE)} m</td>
    <td class="n">${kmShort(s.avgD)}</td><td class="n">${fmtTime(s.avgT)}</td>
    <td class="n">${Math.round(s.avgG).toLocaleString(LOCALE)} m</td><td class="n">${kmShort(s.maxD)}</td>
    <td class="n">${s.avgHr ? Math.round(s.avgHr) : '<span class="muted">--</span>'}</td>
    <td class="n">${s.maxHr ? s.maxHr : '<span class="muted">--</span>'}</td></tr>`;
}

async function renderSummary() {
  let acts;
  try { acts = (await api("GET", "/api/activities")).activities; }
  catch (e) { toast(e.message, true); return; }
  $("sumEmpty").hidden = acts.length > 0;
  fillSportFilter($("sumSport"), acts, "skkst-sum-sport");
  const sport = $("sumSport").value;
  if (sport) acts = acts.filter((a) => a.sport === sport);
  // Por año y mes con la hora local (como en el Karoo o Strava).
  const years = new Map();
  for (const a of acts) {
    const d = new Date(a.started_at), y = d.getFullYear(), m = d.getMonth();
    if (!years.has(y)) years.set(y, new Map());
    const months = years.get(y);
    if (!months.has(m)) months.set(m, []);
    months.get(m).push(a);
  }
  const rows = [];
  for (const y of [...years.keys()].sort((a, b) => a - b)) {
    const months = years.get(y), all = [...months.values()].flat(), open = SM.open.has(y);
    rows.push(summaryRow(`<span class="caret">${open ? "▾" : "▸"}</span> <b>${y}</b>`, summarize(all), "year", `data-year="${y}"`));
    if (!open) continue;
    for (const m of [...months.keys()].sort((a, b) => a - b)) {
      rows.push(summaryRow(MONTHS[m], summarize(months.get(m)), "month"));
    }
  }
  if (acts.length) rows.push(summaryRow("<b>Total</b>", summarize(acts), "total"));
  $("sumRows").innerHTML = rows.join("");
}

$("sumSport").addEventListener("change", () => { rememberFilter($("sumSport"), "skkst-sum-sport"); renderSummary(); });
$("sumRows").addEventListener("click", (e) => {
  const tr = e.target.closest("tr.year"); if (!tr) return;
  const y = Number(tr.dataset.year);
  if (SM.open.has(y)) SM.open.delete(y); else SM.open.add(y);
  try { localStorage.setItem("skkst-summary-open", JSON.stringify([...SM.open])); } catch { /* sin almacenamiento */ }
  renderSummary();
});
$("sumExpand").addEventListener("click", () => {
  const ys = [...document.querySelectorAll("#sumRows tr.year")].map((tr) => Number(tr.dataset.year));
  const allOpen = ys.every((y) => SM.open.has(y));
  SM.open = allOpen ? new Set() : new Set(ys);
  try { localStorage.setItem("skkst-summary-open", JSON.stringify([...SM.open])); } catch { /* sin almacenamiento */ }
  renderSummary();
});

// #resumen/todo abre todos los años (útil para enlazar o para capturas).
App.tabs.resumen = {
  async show(arg) {
    await renderSummary();
    if (arg === "todo") {
      SM.open = new Set([...document.querySelectorAll("#sumRows tr.year")].map((tr) => Number(tr.dataset.year)));
      renderSummary();
    }
  },
};
