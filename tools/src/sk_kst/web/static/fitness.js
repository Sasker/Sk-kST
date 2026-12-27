"use strict";
// Pestaña Forma: rendimiento en los segmentos (lo rápido que vas) y entrenamiento, fatiga y frescura (cuánto entrenas).

const FT = { data: null, months: 12, hover: null };
try { const m = localStorage.getItem("skkst-fit-range"); if (m != null) FT.months = Number(m); } catch { /* sin almacenamiento */ }
const RANGES = [[3, t("3 meses", "3 months")], [6, t("6 meses", "6 months")], [12, t("1 año", "1 year")], [36, t("3 años", "3 years")], [0, t("Todo", "All")]];
const FIT_COLOR = "#257de0", FATIGUE_COLOR = "#f47230";
// Suave (hasta Z2), media (Z3) y fuerte (Z4 y Z5): los colores de esas zonas.
const EFFORTS = [["#5CC066", t("Suave (hasta Z2)", "Easy (up to Z2)")], ["#F5E313", t("Media (Z3)", "Medium (Z3)")], ["#ED6707", t("Fuerte (Z4 y Z5)", "Hard (Z4 and Z5)")]];
const STATE_TEXT = {
  overloaded: [t("Muy cargado", "Very loaded"), t("bastante por encima de lo habitual: toca aflojar", "well above your usual: time to ease off")],
  loaded: [t("Cargado", "Loaded"), t("estás entrenando más de lo habitual: así se mejora", "you are training more than usual: this is how you improve")],
  balanced: [t("Equilibrado", "Balanced"), t("mantienes lo que tienes", "you are holding what you have")],
  fresh: [t("Fresco", "Fresh"), t("descansado: buen momento para ir a por un récord", "rested: a good time to go for a record")],
  idle: [t("Mucho descanso", "Long rest"), t("llevas días parado: empieza a notarse en el entrenamiento", "several days off: your training level starts to drop")],
};
const dayMs = (d) => Date.parse(`${d}T12:00:00Z`);
const quarterText = (q) => { // «oct–dic 2026»
  const m = (Number(q.slice(6)) - 1) * 3, f = (k) => new Date(Date.UTC(2000, k, 15)).toLocaleDateString(LOCALE, { month: "short", timeZone: "UTC" });
  return `${f(m)}–${f(m + 2)} ${q.slice(0, 4)}`;
};
const signed = (v) => (v > 0 ? "+" : "") + v;

async function loadFitness() {
  if (!FT.data) $("fitBody").innerHTML = `<p class="muted">${t("Calculando…", "Calculating…")}</p>`;
  try { FT.data = await api("GET", "/api/fitness"); }
  catch (e) { $("fitBody").innerHTML = `<p class="ab">${esc(e.message)}</p>`; return; }
  renderFitness();
}

function renderFitness() {
  $("fitRange").innerHTML = RANGES.map(([m, l]) => `<button data-months="${m}" aria-pressed="${m === FT.months}">${l}</button>`).join("");
  const n = FT.data.today;
  if (!n) {
    $("fitBody").innerHTML = `<p class="muted empty">${t('Hacen falta actividades con pulso. Añádelas en <a href="#actividades">Actividades</a>.',
      'Activities with heart rate are needed. Add them in <a href="#actividades">Activities</a>.')}</p>`;
    return;
  }
  const [name, why] = STATE_TEXT[n.state], perf = n.performance;
  const card = (label, value, text, cls = "") => `<div class="fitCard"><span>${label}</span><b class="${cls}">${value}</b><small>${text}</small></div>`;
  $("fitBody").innerHTML = `
    <div class="fitCards">
      ${perf ? card(t("Rendimiento", "Performance"), perf.index, `${perf.pct >= 100 ? t("<b>tu mejor momento</b>", "<b>your best moment</b>")
        : t(`<b>${perf.pct} %</b> de tu mejor trimestre (${quarterText(perf.best_quarter)}: ${perf.best})`, `<b>${perf.pct}%</b> of your best quarter (${quarterText(perf.best_quarter)}: ${perf.best})`)}.<br>${t("Lo rápido que vas con el mismo pulso; 100 es tu media", "How fast you go at the same heart rate; 100 is your average")}`)
        : card(t("Rendimiento", "Performance"), "--", t("faltan pasadas con pulso por tus segmentos en los últimos 3 meses", "not enough efforts with heart rate on your segments in the last 3 months"))}
      ${card(t("Entrenamiento", "Training"), n.fitness, `${t(`<b>${n.peak_pct} %</b> de tu máximo (${fmtDate(n.peak_day)}: ${n.peak})`, `<b>${n.peak_pct}%</b> of your top (${fmtDate(n.peak_day)}: ${n.peak})`)}.<br>${t(`Cuánto entrenas; ${signed(n.fitness_4w)} en 4 semanas`, `How much you train; ${signed(n.fitness_4w)} in 4 weeks`)}`)}
      ${card(t("Fatiga", "Fatigue"), n.fatigue, t("carga de la última semana", "load of the last week"))}
      ${card(t("Frescura", "Freshness"), signed(n.form), `<b>${name}</b>: ${why}`)}
    </div>
    ${FT.data.quarters.length > 1 ? `<section class="fitPanel">
      <h3>${t("Rendimiento en tus segmentos", "Performance on your segments")}</h3>
      <p class="hint">${t("Por trimestres: lo rápido que vas con el mismo pulso, juntando todos tus segmentos. 100 es tu media de siempre; 110, un 10 % más rápido. No depende de cuánto entrenas: es el resultado.",
        "By quarter: how fast you go at the same heart rate, all your segments together. 100 is your all-time average; 110, 10% faster. It does not depend on how much you train: it is the result.")}</p>
      <div class="fitChart" id="fitPerf"></div></section>` : ""}
    <section class="fitPanel">
      <h3>${t("Entrenamiento y fatiga", "Training and fatigue")}</h3>
      <div class="fitLegend"><span><i style="background:${FIT_COLOR}"></i>${t("Entrenamiento (6 semanas)", "Training (6 weeks)")}</span>
        <span><i style="background:${FATIGUE_COLOR}"></i>${t("Fatiga (última semana, discontinua)", "Fatigue (last week, dashed)")}</span></div>
      <div class="fitChart" id="fitMain"></div>
    </section>
    <section class="fitPanel">
      <h3 id="fitLoadTitle"></h3>
      <div class="fitLegend">${EFFORTS.map(([c, l]) => `<span><i style="background:${c}"></i>${l}</span>`).join("")}<span><i style="background:#b8bcc4"></i>${t("Sin pulso", "No heart rate")}</span></div>
      <div class="fitChart" id="fitLoad"></div>
    </section>
    <section class="fitPanel">
      <h3>${t("Año a año", "Year by year")}</h3>
      ${yearsTable(n)}
      <p class="hint">${t("El entrenamiento mide cuánto entrenas, no lo rápido que vas: una pausa lo baja aunque sigas rindiendo. Lo rápido que vas es el rendimiento. 100 puntos de carga son una hora a tu umbral. Las actividades sin pulso cuentan con lo normal de su tipo. Es una orientación, no un consejo médico.",
        "Training measures how much you train, not how fast you are: a break lowers it even if you still perform. How fast you are is the performance. 100 load points are one hour at your threshold. Activities without heart rate count as usual for their type. It is a guide, not medical advice.")}</p>
    </section>`;
  drawFitness();
}

function yearsTable(n) {
  const best = Math.max(...n.years.map((y) => y.avg_fitness)), top = Math.max(...n.years.map((y) => (y.performance ? y.performance.index : 0)));
  const mark = (v, m) => (v === m ? `<b class="better">${v}</b>` : v);
  return `<table class="acts summary fitYears"><thead><tr><th>${t("Año", "Year")}</th><th class="n">${t("Actividades", "Activities")}</th><th class="n">${t("Horas", "Hours")}</th>
      <th class="n">${t("Carga", "Load")}</th><th class="n">${t("Entrenamiento medio", "Average training")}</th><th class="n">${t("Entrenamiento máx.", "Top training")}</th><th class="n">${t("Rendimiento", "Performance")}</th></tr></thead><tbody>` +
    [...n.years].reverse().map((y) => `<tr><td><b>${y.year}</b></td><td class="n">${y.activities}</td><td class="n">${Math.round(y.hours)}</td>
      <td class="n">${y.load.toLocaleString(LOCALE)}</td><td class="n">${mark(y.avg_fitness, best)}</td>
      <td class="n">${y.max_fitness} <span class="muted small">${new Date(dayMs(y.max_day)).toLocaleDateString(LOCALE, { month: "short" })}</span></td>
      <td class="n">${y.performance ? mark(y.performance.index, top) : '<span class="muted">--</span>'}</td></tr>`).join("") + "</tbody></table>";
}

// ---------- gráficas ---------------------------------------------------------------------------
const FM = { l: 40, r: 12, t: 10, b: 22 };
function rangeStart() {
  const last = FT.data.days[FT.data.days.length - 1][0];
  if (!FT.months) return FT.data.days[0][0];
  const d = new Date(dayMs(last)); d.setUTCMonth(d.getUTCMonth() - FT.months);
  const s = d.toISOString().slice(0, 10);
  return s < FT.data.days[0][0] ? FT.data.days[0][0] : s;
}
function drawFitness() {
  if (!FT.data || !FT.data.today || !$("fitMain") || !$("fitMain").clientWidth) return;
  drawMain(); drawLoad(); if ($("fitPerf")) drawPerf();
}
function timeTicks(a, b, x, H) {
  // Meses o años según lo que quepa.
  const months = (b - a) / 2.63e9, every = [1, 2, 3, 6, 12, 24].find((k) => months / k <= 13) || 24;
  let s = "";
  const d = new Date(a); d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() + 1);
  for (; d.getTime() <= b; d.setUTCMonth(d.getUTCMonth() + 1)) {
    const m = d.getUTCFullYear() * 12 + d.getUTCMonth();
    if (m % every) continue;
    const label = every >= 12 || d.getUTCMonth() === 0 ? d.getUTCFullYear() : d.toLocaleDateString(LOCALE, { month: "short", timeZone: "UTC" });
    s += `<line class="evGrid" x1="${x(d.getTime())}" x2="${x(d.getTime())}" y1="${H - FM.b}" y2="${H - FM.b + 4}"/><text x="${x(d.getTime())}" y="${H - 5}" text-anchor="middle">${label}</text>`;
  }
  return s;
}
function gridY(lo, hi, y, W) {
  const step = niceStep((hi - lo) / 4); let s = "";
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) s += `<line class="evGrid" x1="${FM.l}" x2="${W - FM.r}" y1="${y(v)}" y2="${y(v)}"/><text x="${FM.l - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  return s;
}
// Monta la gráfica con un cursor vertical y su etiqueta. tip(ms) → {x, html} o null; click(ms).
function mount(id, H, svg, label, tip, click) {
  const el = $(id), W = el.clientWidth;
  el.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${label}">${svg}<line class="fitCursor" y1="${FM.t}" y2="${H - FM.b}" hidden/></svg><div class="profileTip" hidden></div>`;
  const cur = el.querySelector(".fitCursor"), box = el.querySelector(".profileTip");
  el.onmousemove = (e) => {
    const r = tip(e.clientX - el.getBoundingClientRect().left);
    cur.toggleAttribute("hidden", !r); box.hidden = !r;
    if (!r) return;
    cur.setAttribute("x1", r.x); cur.setAttribute("x2", r.x);
    box.innerHTML = r.html; box.style.left = "0";
    const w = box.offsetWidth;
    box.style.left = `${r.x + 8 + w <= W ? r.x + 8 : Math.max(0, r.x - 8 - w)}px`;
  };
  el.onmouseleave = () => { cur.setAttribute("hidden", ""); box.hidden = true; };
  el.onclick = click ? (e) => click(e.clientX - el.getBoundingClientRect().left) : null;
  el.style.cursor = click ? "pointer" : "";
}

function drawMain() {
  const from = rangeStart(), D = FT.data.days.filter((d) => d[0] >= from), W = $("fitMain").clientWidth, H = 240;
  const a = dayMs(D[0][0]), b = Math.max(dayMs(D[D.length - 1][0]), a + 864e5);
  const x = (ms) => FM.l + ((ms - a) / (b - a)) * (W - FM.l - FM.r);
  const hi = Math.max(10, ...D.map((d) => Math.max(d[2], d[3]))) * 1.05, y = (v) => FM.t + (1 - v / hi) * (H - FM.t - FM.b);
  // Con muchos años basta un punto por píxel: la fatiga se resume con su máximo.
  const k = Math.max(1, Math.floor(D.length / (W - 52))), P = [];
  for (let i = 0; i < D.length; i += k) { const g = D.slice(i, i + k); P.push([dayMs(g[g.length - 1][0]), g[g.length - 1][2], Math.max(...g.map((d) => d[3]))]); }
  const line = (j) => P.map((p) => `${x(p[0]).toFixed(1)},${y(p[j]).toFixed(1)}`).join(" ");
  const svg = `${gridY(0, hi, y, W)}${timeTicks(a, b, x, H)}
    <polygon points="${x(P[0][0])},${y(0)} ${line(1)} ${x(P[P.length - 1][0])},${y(0)}" fill="${FIT_COLOR}" opacity=".12"/>
    <polyline points="${line(2)}" fill="none" stroke="${FATIGUE_COLOR}" stroke-width="1.3" stroke-dasharray="4 3" opacity=".85"/>
    <polyline points="${line(1)}" fill="none" stroke="${FIT_COLOR}" stroke-width="2.4" stroke-linejoin="round"/>`;
  const at = (px) => D[Math.max(0, Math.min(D.length - 1, Math.round(((px - FM.l) / (W - FM.l - FM.r)) * (D.length - 1))))];
  const acts = (day) => FT.data.activities.filter((r) => r.day === day);
  mount("fitMain", H, svg, t("Entrenamiento y fatiga día a día", "Training and fatigue day by day"), (px) => {
    if (px < FM.l || px > W - FM.r) return null;
    const d = at(px), list = acts(d[0]);
    return { x: x(dayMs(d[0])), html: `<b>${fmtDate(d[0])}</b> · ${t("entrenamiento", "training")} ${Math.round(d[2])} · ${t("fatiga", "fatigue")} ${Math.round(d[3])} · ${t("frescura", "freshness")} ${signed(Math.round(d[2] - d[3]))}` +
      list.map((r) => `<br>${esc(r.name)}: ${Math.round(r.load)} ${t("puntos", "points")}${r.estimated ? t(" (estimados)", " (estimated)") : ""}`).join("") };
  }, (px) => { const l = acts(at(px)[0]); if (l.length) go(`ruta/${l[0].id}`); });
}

function drawLoad() {
  const from = rangeStart(), monthly = !FT.months || FT.months > 12, W = $("fitLoad").clientWidth, H = 180;
  $("fitLoadTitle").textContent = monthly ? t("Horas por mes, según el esfuerzo", "Hours per month, by effort") : t("Horas por semana, según el esfuerzo", "Hours per week, by effort");
  const key = (day) => {
    if (monthly) return `${day.slice(0, 7)}-01`;
    const d = new Date(dayMs(day)); d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7)); return d.toISOString().slice(0, 10); // lunes
  };
  const bins = new Map(), last = FT.data.days[FT.data.days.length - 1][0];
  for (const d = new Date(dayMs(key(from))); d.getTime() <= dayMs(last);) { // también las semanas en blanco
    bins.set(d.toISOString().slice(0, 10), { h: [0, 0, 0, 0], load: 0, n: 0 });
    if (monthly) d.setUTCMonth(d.getUTCMonth() + 1); else d.setUTCDate(d.getUTCDate() + 7);
  }
  for (const r of FT.data.activities) {
    const g = bins.get(key(r.day)); if (!g) continue;
    g.n++; g.load += r.load;
    const tot = r.zones_s ? r.zones_s.reduce((p, q) => p + q, 0) : 0;
    if (tot) r.zones_s.forEach((z, i) => { g.h[i] += (z / tot) * r.hours; }); else g.h[3] += r.hours;
  }
  const B = [...bins], bw = (W - FM.l - FM.r) / B.length, hi = Math.max(1, ...B.map(([, g]) => g.h.reduce((p, q) => p + q, 0))) * 1.05;
  const y = (v) => FM.t + (1 - v / hi) * (H - FM.t - FM.b), colors = [...EFFORTS.map((e) => e[0]), "#b8bcc4"];
  const a = dayMs(B[0][0]), b = dayMs(B[B.length - 1][0]) + (monthly ? 30 : 7) * 864e5, x = (ms) => FM.l + ((ms - a) / (b - a)) * (W - FM.l - FM.r);
  let svg = gridY(0, hi, y, W) + timeTicks(a, b, x, H);
  B.forEach(([, g], i) => {
    let acc = 0;
    g.h.forEach((v, j) => {
      if (v <= 0) return;
      const w = Math.max(1, Math.min(24, bw - (bw > 4 ? 2 : 0.5)));
      svg += `<rect x="${(FM.l + i * bw + (bw - w) / 2).toFixed(1)}" y="${y(acc + v).toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(0.5, y(acc) - y(acc + v)).toFixed(1)}" fill="${colors[j]}"/>`;
      acc += v;
    });
  });
  mount("fitLoad", H, svg, $("fitLoadTitle").textContent, (px) => {
    const i = Math.floor((px - FM.l) / bw); if (i < 0 || i >= B.length) return null;
    const [day, g] = B[i], h = g.h.reduce((p, q) => p + q, 0), hard = h ? Math.round((g.h[2] / h) * 100) : 0;
    const when = monthly ? new Date(dayMs(day)).toLocaleDateString(LOCALE, { month: "long", year: "numeric" }) : t(`Semana del ${fmtDate(day)}`, `Week of ${fmtDate(day)}`);
    return { x: FM.l + (i + 0.5) * bw, html: `<b>${when}</b> · ${plural(g.n, "actividad", "actividades", "activity", "activities")} · ${dec(h, 1)} h · ${Math.round(g.load)} ${t("puntos", "points")}${g.n ? ` · ${hard} % ${t("fuerte", "hard")}` : ""}` };
  });
}

function drawPerf() {
  const Q = FT.data.quarters, W = $("fitPerf").clientWidth, H = 170; // siempre todo el historial: es lento por naturaleza
  const pos = (q) => Number(q.quarter.slice(0, 4)) + (Number(q.quarter.slice(6)) - 0.5) / 4;
  const a = Math.floor(pos(Q[0])), b = Math.ceil(pos(Q[Q.length - 1])), x = (p) => FM.l + ((p - a) / (b - a)) * (W - FM.l - FM.r);
  const v = Q.map((q) => q.index), lo = Math.min(95, ...v) - 2, hi = Math.max(105, ...v) + 2, y = (i) => FM.t + (1 - (i - lo) / (hi - lo)) * (H - FM.t - FM.b);
  let svg = gridY(lo, hi, y, W) + `<line x1="${FM.l}" x2="${W - FM.r}" y1="${y(100)}" y2="${y(100)}" class="fitRef"/>`;
  for (let k = a; k < b; k++) svg += `<text x="${x(k + 0.5)}" y="${H - 5}" text-anchor="middle">${k}</text>`;
  svg += `<polyline class="evLine" points="${Q.map((q) => `${x(pos(q)).toFixed(1)},${y(q.index).toFixed(1)}`).join(" ")}"/>` +
    Q.map((q) => `<circle class="evMed" cx="${x(pos(q)).toFixed(1)}" cy="${y(q.index).toFixed(1)}" r="4"/>`).join("");
  mount("fitPerf", H, svg, t("Rendimiento en tus segmentos por trimestres", "Performance on your segments by quarter"), (px) => {
    const q = Q.reduce((p, c) => (Math.abs(x(pos(c)) - px) < Math.abs(x(pos(p)) - px) ? c : p));
    return { x: x(pos(q)), html: `<b>${quarterText(q.quarter)}</b> · ${dec(q.index, 0)} · ${plural(q.passes, "pasada", "pasadas", "effort", "efforts")}` };
  });
}

$("fitRange").addEventListener("click", (e) => {
  const b = e.target.closest("[data-months]"); if (!b) return;
  FT.months = Number(b.dataset.months);
  try { localStorage.setItem("skkst-fit-range", FT.months); } catch { /* sin almacenamiento */ }
  for (const x of $("fitRange").children) x.setAttribute("aria-pressed", String(x === b));
  drawFitness();
});
window.addEventListener("resize", () => { if (App.current === "forma") drawFitness(); });
App.tabs.forma = { show() { loadFitness(); }, refresh() { loadFitness(); } };
