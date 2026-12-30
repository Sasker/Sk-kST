"use strict";
// Tabla de Seguimiento: años → meses → salidas, con lo que hiciste, cómo y cómo te fue.

const MONTHS = [...Array(12).keys()].map((m) => {
  const s = new Date(2000, m, 1).toLocaleString(LOCALE, { month: "long" });
  return s.charAt(0).toUpperCase() + s.slice(1);
});
const VIEWS = [["total", t("Totales", "Totals")], ["ride", t("Media por salida", "Average per ride")], ["diff", t("Frente al año anterior", "Versus last year")]];
const TR = { acts: [], rows: new Map(), intervals: new Map(), open: null, view: "total" };
try {
  TR.open = JSON.parse(localStorage.getItem("skkst-track-open") || "null");
  const v = localStorage.getItem("skkst-track-view"); if (VIEWS.some(([k]) => k === v)) TR.view = v;
} catch { /* sin almacenamiento */ }
TR.open = TR.open && new Set(TR.open);
const NEED = { year: 5, month: 3 }; // pasadas con pulso para dar un rendimiento
const NONE = '<span class="muted">–</span>';

const localDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; // como en el Karoo o Strava
const num = (v, d = 0) => v.toLocaleString(LOCALE, { maximumFractionDigits: d, minimumFractionDigits: d, useGrouping: "always" });
const hhmm = (s) => { const m = Math.round(s / 60); return `${num(Math.floor(m / 60))} h ${String(m % 60).padStart(2, "0")}`; };
const mid = (v) => { const s = [...v].sort((a, b) => a - b), k = s.length >> 1; return s.length % 2 ? s[k] : (s[k - 1] + s[k]) / 2; };
const moving = (a) => a.moving_s || a.elapsed_s || 0;

// Prepara los datos (también para Inicio).
function loadTrackData(acts) {
  $("actCountTab").textContent = acts.length || "";
  TR.acts = acts.map((a) => ({ ...a, day: localDay(new Date(a.started_at)) }));
  TR.intervals.clear(); // dependen del perfil y puede haber salidas nuevas
  TR.rows = new Map(FT.data.activities.map((r) => [r.id, r]));
}

function renderTrack(acts) {
  loadTrackData(acts);
  $("sumEmpty").hidden = acts.length > 0;
  $("trackBox").hidden = !acts.length;
  fillSportFilter($("sumSport"), acts, "skkst-sum-sport");
  if (!TR.open) TR.open = new Set(acts.length ? [TR.acts.map((a) => a.day).sort().pop().slice(0, 4)] : []); // la primera vez, el último año
  drawTrack();
}

// Todo lo de un periodo, del día `from` al `to` (textos aaaa-mm-dd, los dos incluidos).
function period(acts, from, to, need) {
  const inside = (d) => d >= from && d <= to, list = acts.filter((a) => inside(a.day)), sum = (f) => list.reduce((s, a) => s + (f(a) || 0), 0);
  const hr = list.filter((a) => a.avg_hr), hrTime = hr.reduce((s, a) => s + moving(a), 0);
  const zones = [0, 0, 0];
  for (const a of list) { const z = (TR.rows.get(a.id) || {}).zones_s; if (z) z.forEach((s, i) => { zones[i] += s; }); }
  const days = FT.data.days.filter((d) => inside(d[0])), eff = FT.data.efforts.filter((e) => inside(e[0]));
  return {
    list, n: list.length, dist: sum((a) => a.distance_m), time: sum(moving), total: sum((a) => a.elapsed_s), gain: sum((a) => a.elev_gain_m),
    maxD: Math.max(0, ...list.map((a) => a.distance_m)),
    hr: hrTime ? Math.round(hr.reduce((s, a) => s + a.avg_hr * moving(a), 0) / hrTime) : null,
    maxHr: Math.max(0, ...list.map((a) => a.max_hr || 0)) || null,
    zones: zones.some(Boolean) ? zones : null,
    load: FT.data.today ? sum((a) => (TR.rows.get(a.id) || {}).load) : null,
    fit: days.length ? Math.round(days.reduce((s, d) => s + d[2], 0) / days.length) : null,
    maxFit: days.length ? Math.round(Math.max(...days.map((d) => d[2]))) : null,
    efforts: eff.length, need, perf: eff.length >= need ? Math.round(mid(eff.map((e) => e[1]))) : null,
  };
}

const pairHTML = (a, b) => (a === null ? NONE : `${a} <span class="muted">/ ${b === null ? "–" : b}</span>`);
function effortBar(z) {
  if (!z) return NONE;
  const tot = z.reduce((a, b) => a + b, 0), text = EFFORTS.map(([, l], i) => `${l}: ${Math.round((z[i] / tot) * 100)} %`).join(" · ");
  return `<span class="effBar" role="img" aria-label="${text}" title="${text}">${z.map((s, i) => `<i style="flex:${s};background:${EFFORTS[i][0]}"></i>`).join("")}</span>`;
}
function perfHTML(p) {
  if (p.perf === null) {
    const why = p.efforts ? t(`Solo ${plural(p.efforts, "pasada", "pasadas", "", "")} con pulso por tus segmentos: hacen falta ${p.need}`, `Only ${plural(p.efforts, "", "", "effort", "efforts")} with heart rate on your segments: ${p.need} are needed`)
      : t("Ninguna pasada con pulso por tus segmentos en este periodo", "No efforts with heart rate on your segments in this period");
    return `<span class="muted" title="${why}">–</span>`;
  }
  const w = Math.min(50, Math.abs(p.perf - 100) * 2.5);
  return `<span class="perfBar" aria-hidden="true"><i class="${p.perf < 100 ? "low" : ""}" style="${p.perf < 100 ? "right" : "left"}:50%;width:${w}%"></i></span><span title="${plural(p.efforts, "pasada", "pasadas", "effort", "efforts")}">${p.perf}</span>`;
}
// Diferencia con color solo si más es mejor (el pulso no lo es).
function diffHTML(a, b, show = num, color = true) {
  if (a === null || b === null) return NONE;
  const d = a - b, text = show(Math.abs(d));
  if (text === show(0)) return `<span class="muted">=</span>`;
  return `<span class="${color ? (d > 0 ? "better" : "ab") : "muted"}">${d > 0 ? "+" : "−"}${text}</span>`;
}

function cells(p, prev) {
  const metres = (v) => `${num(v)} m`, slash = ' <span class="muted">/</span> ';
  if (TR.view === "diff") {
    if (!prev) return Array(9).fill(NONE);
    return [diffHTML(p.n, prev.n), diffHTML(p.dist / 1000, prev.dist / 1000), diffHTML(p.time, prev.time, hhmm), diffHTML(p.gain, prev.gain, metres),
      diffHTML(p.hr, prev.hr, num, false) + slash + diffHTML(p.maxHr, prev.maxHr, num, false), effortBar(p.zones), diffHTML(p.load, prev.load),
      diffHTML(p.fit, prev.fit) + slash + diffHTML(p.maxFit, prev.maxFit), diffHTML(p.perf, prev.perf)];
  }
  const k = TR.view === "ride" ? Math.max(1, p.n) : 1;
  return [p.n, `<span title="${t("La más larga", "The longest")}: ${num(p.maxD / 1000, 1)} km">${num(p.dist / 1000 / k, k > 1 ? 1 : 0)}</span>`,
    `<span title="${t("Con paradas", "With stops")}: ${hhmm(p.total / k)}">${hhmm(p.time / k)}</span>`, metres(p.gain / k),
    pairHTML(p.hr, p.maxHr), effortBar(p.zones), p.load === null ? NONE : num(p.load / k), pairHTML(p.fit, p.maxFit), perfHTML(p)];
}
const rowHTML = (cls, label, c, attrs = "") => `<tr class="${cls}" ${attrs}><td>${label}</td>${c.map((v, i) => `<td class="n${i === 4 || i === 7 ? " gl" : ""}">${v}</td>`).join("")}</tr>`;
const caret = (open) => `<span class="caret">${open ? "▾" : "▸"}</span> `;

function rideRow(a) {
  const r = TR.rows.get(a.id) || {}, iv = (TR.intervals.get(a.day.slice(0, 7)) || {})[a.id];
  return rowHTML("ride", `${Number(a.day.slice(8))} · ${esc(a.title || a.name)}`, ["", num(a.distance_m / 1000, 1), hhmm(moving(a)), `${num(a.elev_gain_m || 0)} m`,
    pairHTML(a.avg_hr || null, a.max_hr || null), effortBar(r.zones_s && r.zones_s.some(Boolean) ? r.zones_s : null),
    r.load === undefined || r.load === null ? NONE : `${num(r.load)}${r.estimated ? `<span class="muted" title="${t("Sin pulso: lo normal en este tipo de actividad", "No heart rate: the usual for this type of activity")}">*</span>` : ""}`,
    "", iv ? `<span title="${intervalsText(iv)}">${STYLES.intervals[0]}</span>` : r.style ? STYLES[r.style][0] : ""], `data-ride="${a.id}"`);
}

function drawTrack() {
  $("trackView").innerHTML = VIEWS.map(([k, l]) => `<button data-view="${k}" aria-pressed="${k === TR.view}">${l}</button>`).join("");
  const pair = `<small>${t("med. / máx.", "avg / max")}</small>`;
  $("trackTop").innerHTML = `<tr class="groups"><th></th><th colspan="4">${t("Lo que hiciste", "What you did")}</th><th colspan="3" class="gl">${t("Cómo lo hiciste", "How you did it")}</th><th colspan="2" class="gl">${t("Cómo te fue", "How it went")}</th></tr>
    <tr><th></th>${[t("Salidas", "Rides"), "Km", t("Tiempo", "Time"), t("Desnivel", "Elevation"), `${t("Pulso", "Heart rate")} ${pair}`, t("Esfuerzo", "Effort"), t("Carga", "Load"),
    `${t("Entrenamiento", "Training")} ${pair}`, t("Rendimiento", "Performance")].map((h, i) => `<th class="n${i === 4 || i === 7 ? " gl" : ""}">${h}</th>`).join("")}</tr>`;

  const sport = $("sumSport").value, acts = sport ? TR.acts.filter((a) => a.sport === sport) : TR.acts;
  const today = localDay(new Date()), first = TR.acts.reduce((m, a) => (a.day < m ? a.day : m), today);
  // El año o mes en curso se compara con el anterior hasta esta misma fecha.
  const make = (key, need) => {
    const range = (k, end) => [k.length === 4 ? `${k}-01-01` : `${k}-01`, end], last = (k) => (k.length === 4 ? `${k}-12-31` : `${k}-31`);
    const cur = period(acts, ...range(key, last(key)), need), before = `${Number(key.slice(0, 4)) - 1}${key.slice(4)}`;
    const end = today.startsWith(key) ? `${Number(today.slice(0, 4)) - 1}${today.slice(4)}` : last(before);
    return [cur, TR.view === "diff" && end >= first ? period(acts, ...range(before, end), need) : null];
  };
  const keys = (n) => [...new Set(acts.map((a) => a.day.slice(0, n)))].sort().reverse(), months = keys(7);
  const html = [];
  for (const y of keys(4)) {
    const open = TR.open.has(y);
    html.push(rowHTML("year", `${caret(open)}<b>${y}</b>`, cells(...make(y, NEED.year)), `data-key="${y}"`));
    if (!open) continue;
    for (const m of months.filter((k) => k.startsWith(y))) {
      const mo = TR.open.has(m), [cur, prev] = make(m, NEED.month);
      html.push(rowHTML("month", caret(mo) + MONTHS[Number(m.slice(5)) - 1], cells(cur, prev), `data-key="${m}"`));
      if (mo) html.push(...cur.list.sort((a, b) => (a.started_at < b.started_at ? 1 : -1)).map(rideRow));
    }
  }
  if (TR.view !== "diff" && acts.length) html.push(rowHTML("total", "<b>Total</b>", cells(period(acts, "0000", "9999", NEED.year))));
  $("trackRows").innerHTML = html.join("");
  for (const m of months) if (TR.open.has(m) && TR.open.has(m.slice(0, 4))) loadIntervals(m);
  $("trackNote").innerHTML = `<span class="fitLegend">${EFFORTS.map(([c, l]) => `<span><i style="background:${c}"></i>${l}</span>`).join("")}</span>` +
    t("Rendimiento: lo rápido que vas en tus segmentos con el mismo pulso; 100 es tu media de siempre.", "Performance: how fast you go on your segments at the same heart rate; 100 is your all-time average.") +
    ` ${t('¿Muchos guiones? Crea segmentos en las <a href="#crear/subidas">subidas que repites</a>.', 'Many dashes? Create segments on the <a href="#crear/subidas">climbs you repeat</a>.')}` +
    (TR.view === "diff" ? ` ${t("El año y el mes en curso se comparan hasta la misma fecha.", "The current year and month are compared up to the same date.")}` : "") +
    (sport ? ` ${t("El entrenamiento y el rendimiento no cambian con el filtro: cuentan todas tus actividades y tus segmentos.", "Training and performance do not change with the filter: they count all your activities and your segments.")}` : "");
}

// Las series se detectan al desplegar el mes: hay que leer el pulso de cada salida.
async function loadIntervals(month) {
  if (TR.intervals.has(month)) return;
  TR.intervals.set(month, {});
  try { TR.intervals.set(month, await api("GET", `/api/intervals/${month}`)); } catch { return; } // sin ellas, el estilo de siempre
  if (TR.open.has(month)) drawTrack();
}

const saveTrack = () => { try { localStorage.setItem("skkst-track-open", JSON.stringify([...TR.open])); localStorage.setItem("skkst-track-view", TR.view); } catch { /* sin almacenamiento */ } };
$("trackRows").addEventListener("click", (e) => {
  const tr = e.target.closest("tr"); if (!tr) return;
  if (tr.dataset.ride) return go(`ruta/${tr.dataset.ride}`);
  const k = tr.dataset.key; if (!k) return;
  if (TR.open.has(k)) TR.open.delete(k); else TR.open.add(k);
  saveTrack(); drawTrack();
});
$("trackView").addEventListener("click", (e) => {
  const b = e.target.closest("[data-view]"); if (!b) return;
  TR.view = b.dataset.view; saveTrack(); drawTrack();
});
$("sumSport").addEventListener("change", () => { rememberFilter($("sumSport"), "skkst-sum-sport"); drawTrack(); });
$("sumExpand").addEventListener("click", () => {
  const ys = [...document.querySelectorAll("#trackRows tr.year")].map((tr) => tr.dataset.key), all = ys.every((y) => TR.open.has(y));
  TR.open = new Set(all ? [] : [...TR.open, ...ys]);
  saveTrack(); drawTrack();
});
