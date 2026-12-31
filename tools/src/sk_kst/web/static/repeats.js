"use strict";
// Repeticiones: varias pasadas por el mismo segmento en una salida (en Ruta) y los días que las hiciste (en el segmento).

const REP_COLORS = ["#2563c9", "#1f8a3e", "#e8542f", "#a21caf", "#b45309", "#0e7490", "#be123c", "#4d7c0f"];
const repColor = (i) => REP_COLORS[i % REP_COLORS.length];

// Qué dice la tendencia. Hasta un 3 % es lo mismo; hasta un 8 %, el cansancio normal de una serie bien hecha.
function repeatsVerdict(r) {
  const clean = r.reps.filter((x) => !x.stop_s), R = clean.length >= 2 ? clean : r.reps;
  if (R === r.reps && clean.length < r.reps.length) return t("Con paradas no se pueden comparar.", "With stops they cannot be compared.");
  const n = R.length, p = r.trend_pct, first = R[0], last = R[n - 1], d = Math.abs(Math.round(last.time_s) - Math.round(first.time_s));
  if (n === 2 && r.reps.length === 2) return d < first.time_s * 0.02 ? t("Las dos, casi clavadas.", "Both almost identical.") : p > 0 ? t(`La segunda, ${fmtTime(d)} más lenta.`, `The second, ${fmtTime(d)} slower.`) : t(`La segunda, ${fmtTime(d)} más rápida.`, `The second, ${fmtTime(d)} faster.`);
  if (Math.abs(p) <= 3) return t("<b>Muy regulares:</b> ritmo bien elegido.", "<b>Very even:</b> well-chosen pace.");
  if (p < 0) return t("<b>De menos a más:</b> te quedaba margen; puedes empezar algo más fuerte.", "<b>Building up:</b> you had some left; you can start a bit harder.");
  if (p <= 8) return t("<b>Caída normal:</b> el cansancio de unas series bien hechas.", "<b>Normal fade:</b> the fatigue of well-done intervals.");
  return t("<b>Te fuiste apagando:</b> prueba a empezar algo más suave, o a recuperar más.", "<b>You faded:</b> try starting a bit easier, or recovering longer.");
}

function repeatsHTML(list) {
  if (!list || !list.length) return "";
  return list.map((r, k) => {
    const best = Math.min(...r.reps.map((x) => x.time_s)), mean = r.mean_hr;
    const rows = r.reps.map((x, i) => `<tr><td><i class="repDot" style="background:${repColor(i)}"></i>${i + 1}</td><td class="n"><b>${fmtTime(x.time_s)}</b>${x.stop_s ? `<br>${stopTag(x.stop_s)}` : ""}</td>
      <td class="n">${x.time_s === best ? `<span class="better">${t("mejor", "best")}</span>` : `<span class="muted">+${fmtTime(x.time_s - best)}</span>`}</td>
      <td class="n">${x.avg_hr ? `${x.avg_hr} <span class="muted">/ ${x.max_hr}</span>` : NONE}</td>
      <td class="n">${x.rest_s === null ? "" : `${fmtTime(x.rest_s)}${x.rest_hr ? ` <span class="muted">→ ${x.rest_hr}</span>` : ""}`}</td></tr>`).join("");
    const others = r.others.slice(0, 5).map((o) => {
      const d = Math.round(r.mean_s) - Math.round(o.mean_s);
      return `<li><a href="#ruta/${o.activity_id}">${fmtDate(o.achieved_at)}</a> · ${o.times_s.length} × ${fmtTime(o.mean_s)}${o.avg_hr ? ` ${t("a", "at")} ${o.avg_hr} ${t("ppm", "bpm")}` : ""}
        ${d ? `<span class="${d < 0 ? "better" : "ab"}">${d < 0 ? t(`ahora ${fmtTime(-d)} más rápido`, `now ${fmtTime(-d)} faster`) : t(`ahora ${fmtTime(d)} más lento`, `now ${fmtTime(d)} slower`)}</span>` : ""}</li>`;
    }).join("");
    return `<section class="repeats"><h2>${r.reps.length} × <a href="#segmentos/${r.segment_id}">${esc(r.name)}</a></h2>
      <p class="small">${t("Media", "Average")} <b>${fmtTime(r.mean_s)}</b>${mean ? ` ${t("a", "at")} <b>${mean}</b> ${t("ppm", "bpm")}` : ""}. ${repeatsVerdict(r)}</p>
      <table class="reps"><thead><tr><th></th><th class="n">${t("Tiempo", "Time")}</th><th class="n"></th><th class="n" title="${t("Medio / máximo", "Average / maximum")}">${t("Pulso", "HR")}</th>
        <th class="n" title="${t("Lo que tardaste en empezar la siguiente y hasta dónde bajó el pulso", "Time until the next one and how low your heart rate went")}">${t("Descanso antes", "Rest before")}</th></tr></thead><tbody>${rows}</tbody></table>
      ${r.reps.some((x) => x.gap) ? `<p class="hint">${t("Dónde se te va el tiempo frente a la mejor, a lo largo del segmento:", "Where you lose time against the best one, along the segment:")}</p><div class="fitChart" id="repChart${k}"></div>` : ""}
      ${others ? `<h3>${t("Otros días aquí", "Other days here")}</h3><ul class="repDays">${others}</ul>` : ""}</section>`;
  }).join("");
}

function drawRepeats(list) {
  (list || []).forEach((r, k) => {
    const el = $(`repChart${k}`), W = el && el.clientWidth, H = 130, G = r.reps.map((x) => x.gap);
    if (!W) return;
    const all = G.flatMap((g) => g || [0]), lo = Math.min(0, ...all), hi = Math.max(2, ...all), n = Math.max(...G.map((g) => (g ? g.length : 0)));
    const L0 = 34, x = (i) => L0 + (Math.min(r.length_m, i * 25) / r.length_m) * (W - L0 - 8), y = (v) => 8 + ((hi - v) / (hi - lo)) * (H - 28); // arriba, más lento
    const step = niceStep((hi - lo) / 3); let svg = "";
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) svg += `<line class="evGrid" x1="${L0}" x2="${W - 8}" y1="${y(v)}" y2="${y(v)}"/><text x="${L0 - 5}" y="${y(v) + 4}" text-anchor="end">${v > 0 ? "+" : ""}${num(v || 0)} s</text>`;
    svg += `<text x="${L0}" y="${H - 5}">0</text><text x="${W - 8}" y="${H - 5}" text-anchor="end">${fmtKm(r.length_m)}</text>`;
    G.forEach((g, i) => { if (g) svg += `<polyline points="${g.map((v, j) => `${x(j).toFixed(1)},${y(v).toFixed(1)}`).join(" ")}" fill="none" stroke="${repColor(i)}" stroke-width="2.2" stroke-linejoin="round"/>`; });
    mount(`repChart${k}`, H, svg, t("Tiempo perdido frente a la mejor repetición", "Time lost against the best repeat"), (px) => {
      const j = Math.round(((px - L0) / (W - L0 - 8)) * (r.length_m / 25));
      if (j < 0 || j >= n) return null;
      return { x: x(j), html: `<b>${fmtKm(Math.min(r.length_m, j * 25))}</b>${G.map((g, i) => (g && g[j] !== undefined ? `<br><b style="color:${repColor(i)}">${i + 1}</b> ${g[j] >= 0 ? "+" : "−"}${dec(Math.abs(g[j]), 1)} s` : "")).join("")}` };
    });
  });
}
window.addEventListener("resize", () => { if (App.current === "ruta" && RT.data) drawRepeats(RT.data.repeats); });

// En la ficha del segmento: los días que lo hiciste dos veces o más.
function repeatDaysHTML(passes) {
  const days = new Map();
  for (const p of passes) if (p.activity_id) days.set(p.activity_id, [...(days.get(p.activity_id) || []), p]);
  const rows = [...days].filter(([, ps]) => ps.length > 1).map(([id, ps]) => ({ id, ps: [...ps].sort((a, b) => (a.achieved_at < b.achieved_at ? -1 : 1)) }))
    .sort((a, b) => (a.ps[0].achieved_at < b.ps[0].achieved_at ? 1 : -1));
  if (!rows.length) return "";
  return `<section><h2>${t("Días con repeticiones", "Days with repeats")} <span class="badge">${rows.length}</span></h2><ul class="repDays">${rows.map(({ id, ps }) =>
    `<li><a href="#ruta/${id}">${fmtDate(ps[0].achieved_at)}</a> · <b>${ps.length} × ${fmtTime(ps.reduce((s, p) => s + p.time_s, 0) / ps.length)}</b> <span class="muted">${ps.map((p) => fmtTime(p.time_s)).join(" · ")}</span></li>`).join("")}</ul></section>`;
}
