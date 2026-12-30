"use strict";
// Progresión del año (en Seguimiento): lo acumulado día a día, cada año una línea, y tu objetivo como recta.
// También los últimos 30 días, para ver si subes o bajas el volumen sin el corte de cada enero.

const YM = { // cómo se saca y se enseña cada medida; el objetivo se guarda en estas mismas unidades
  km: { name: "Km", of: (a) => a.distance_m / 1000, show: (v) => `${num(v)} km` },
  gain: { name: t("Desnivel", "Elevation"), of: (a) => a.elev_gain_m || 0, show: (v) => `${num(v)} m` },
  hours: { name: t("Tiempo", "Time"), of: (a) => moving(a) / 3600, show: (v) => `${num(v, v < 10 ? 1 : 0)} h` },
  rides: { name: t("Salidas", "Rides"), of: () => 1, show: (v) => plural(Math.round(v), "salida", "salidas", "ride", "rides") },
};
const YUNIT = { km: "km", gain: "m", hours: "h", rides: t("salidas", "rides") };
const YR = { metric: "km", mode: "year" };
const ROLL_DAYS = 30, YEARS_SHOWN = { year: 8, roll: 3 }; // los 30 días suben y bajan mucho: con más líneas no se lee
try {
  const [m, k] = (localStorage.getItem("skkst-year") || "").split(",");
  if (YM[m]) YR.metric = m; if (k === "roll") YR.mode = k;
} catch { /* sin almacenamiento */ }

const dayOf = (y, i) => new Date(Date.UTC(2024, 0, 1 + i)).toISOString().slice(5, 10).replace(/^/, `${y}-`); // 2024 es bisiesto: el eje tiene 366 días
const indexOf = (day) => Math.round((Date.parse(`2024-${day.slice(5)}T00:00:00Z`) - Date.UTC(2024, 0, 1)) / 864e5);
const goalsOf = (y, sport) => ((FT.data.goals || {})[y] || {})[sport || "all"] || {};

// Un valor por día del año (366), acumulado desde enero o de los últimos 30 días. Hasta hoy, si es el año en curso.
function yearSeries(acts, metric, mode) {
  const daily = new Map(), today = localDay(new Date());
  for (const a of acts) daily.set(a.day, (daily.get(a.day) || 0) + YM[metric].of(a));
  const years = [...new Set(acts.map((a) => a.day.slice(0, 4)))].sort(), out = new Map();
  if (!years.includes(today.slice(0, 4))) years.push(today.slice(0, 4));
  for (const y of years.slice(-YEARS_SHOWN[mode])) {
    const v = []; let sum = 0;
    for (let i = 0; i < 366; i++) {
      const day = dayOf(y, i);
      if (day > today) break;
      if (mode === "year") sum += daily.get(day) || 0;
      else {
        sum = 0;
        const at = Date.UTC(Number(y), Number(day.slice(5, 7)) - 1, Number(day.slice(8))); // el 29 de febrero de un año normal es el 1 de marzo
        for (let k = 0; k < ROLL_DAYS; k++) sum += daily.get(new Date(at - k * 864e5).toISOString().slice(0, 10)) || 0;
      }
      v.push(sum);
    }
    out.set(y, v);
  }
  return out;
}

// Cómo vas con un objetivo: lo que llevas, lo que tocaría hoy a ritmo constante y lo que falta por semana.
function goalState(acts, metric, goal, today = localDay(new Date())) {
  const y = today.slice(0, 4), done = acts.filter((a) => a.day.slice(0, 4) === y && a.day <= today).reduce((s, a) => s + YM[metric].of(a), 0);
  const i = indexOf(today) + 1, left = 366 - i, since = new Date(Date.parse(`${today}T00:00:00Z`) - 89 * 864e5).toISOString().slice(0, 10);
  const recent = acts.filter((a) => a.day >= since && a.day <= today).reduce((s, a) => s + YM[metric].of(a), 0) / 90;
  return { done, goal, pct: goal ? (done / goal) * 100 : 0, pace: goal ? (goal * i) / 366 : 0, left, weekly: left >= 7 ? Math.max(0, goal - done) / (left / 7) : null, end: done + recent * left };
}

function goalText(g, metric) {
  const s = YM[metric].show, gap = g.done - g.pace;
  if (g.done >= g.goal) return t(`<b class="better">¡Objetivo conseguido!</b> Llevas <b>${s(g.done)}</b> de ${s(g.goal)}.`, `<b class="better">Goal reached!</b> You have <b>${s(g.done)}</b> of ${s(g.goal)}.`);
  const where = Math.abs(gap) < g.goal * 0.01 ? t("vas justo a ritmo", "you are right on pace")
    : gap > 0 ? t(`vas <b class="better">${s(gap)} por delante</b> del ritmo`, `you are <b class="better">${s(gap)} ahead</b> of pace`)
    : t(`vas <b class="ab">${s(-gap)} por detrás</b> del ritmo`, `you are <b class="ab">${s(-gap)} behind</b> pace`);
  return t(`Llevas <b>${s(g.done)}</b> de ${s(g.goal)} (${num(g.pct)} %): ${where}.`, `You have <b>${s(g.done)}</b> of ${s(g.goal)} (${num(g.pct)}%): ${where}.`) +
    (g.weekly !== null ? ` ${t(`Para llegar te faltan ${s(g.weekly)} por semana.`, `To get there you need ${s(g.weekly)} a week.`)}` : "") +
    (g.left >= 14 ? ` ${t(`Con lo que haces en los últimos 3 meses acabarías en unos ${s(g.end)}.`, `At your pace of the last 3 months you would end at about ${s(g.end)}.`)}` : "");
}

function yearActs() { const s = $("sumSport").value; return s ? TR.acts.filter((a) => a.sport === s) : TR.acts; }

function renderYear() {
  $("yearBox").hidden = !TR.acts.length;
  if (!TR.acts.length) return;
  const seg = (list, on) => list.map(([k, l]) => `<button data-k="${k}" aria-pressed="${k === on}">${l}</button>`).join("");
  $("yearMetric").innerHTML = seg(Object.entries(YM).map(([k, m]) => [k, m.name]), YR.metric);
  $("yearMode").innerHTML = seg([["year", t("Acumulado", "Cumulative")], ["roll", t("Últimos 30 días", "Last 30 days")]], YR.mode);
  const y = localDay(new Date()).slice(0, 4), sel = $("goalYear") ? $("goalYear").value : y;
  $("yearGoal").innerHTML = `<span>${t("Objetivo de", "Goal for")}</span><select id="goalYear" class="filterSel">${[y, String(Number(y) + 1)].map((v) => `<option ${v === sel ? "selected" : ""}>${v}</option>`).join("")}</select>
    <input id="goalValue" type="number" min="0" step="any" placeholder="${t("sin objetivo", "no goal")}" aria-label="${t("Objetivo", "Goal")}" value="${goalsOf(sel, $("sumSport").value)[YR.metric] || ""}"><span>${YUNIT[YR.metric]}</span>`;
  drawYear();
}

function drawYear() {
  const el = $("yearChart"), W = el.clientWidth, H = 260;
  if (!W || !FT.data) return;
  const acts = yearActs(), show = YM[YR.metric].show, S = yearSeries(acts, YR.metric, YR.mode), today = localDay(new Date()), y0 = today.slice(0, 4), prev = String(Number(y0) - 1);
  const goal = YR.mode === "year" ? goalsOf(y0, $("sumSport").value)[YR.metric] || null : null, i0 = indexOf(today);
  // Texto: el objetivo si lo hay; si no, cómo vas frente al año pasado.
  const now = S.get(y0)[i0], was = S.get(prev) && S.get(prev)[i0];
  $("yearText").innerHTML = goal ? goalText(goalState(acts, YR.metric, goal), YR.metric)
    : `${YR.mode === "year" ? t(`Llevas <b>${show(now)}</b>`, `You have <b>${show(now)}</b>`) : t(`<b>${show(now)}</b> en los últimos 30 días`, `<b>${show(now)}</b> in the last 30 days`)}` +
      (was === undefined ? "." : `; ${t(`en ${prev}, a estas alturas, ${show(was)}`, `in ${prev}, by this date, ${show(was)}`)}.`);

  const R0 = 46, top = Math.max(1, goal || 0, ...[...S.values()].map((v) => Math.max(...v))) * 1.04;
  const x = (i) => FM.l + 14 + (i / 365) * (W - FM.l - 14 - R0), yy = (v) => FM.t + (1 - v / top) * (H - FM.t - FM.b);
  const step = niceStep(top / 5); let svg = "";
  for (let v = 0; v <= top; v += step) svg += `<line class="evGrid" x1="${x(0)}" x2="${x(365)}" y1="${yy(v)}" y2="${yy(v)}"/><text x="${x(0) - 6}" y="${yy(v) + 4}" text-anchor="end">${num(v)}</text>`;
  for (let m = 0; m < 12; m++) svg += `<text x="${x(indexOf(`2024-${String(m + 1).padStart(2, "0")}-15`))}" y="${H - 5}" text-anchor="middle">${new Date(2024, m, 15).toLocaleDateString(LOCALE, { month: "short" })}</text>`;
  if (goal) svg += `<line class="goalLine" x1="${x(0)}" y1="${yy(0)}" x2="${x(365)}" y2="${yy(goal)}"/>`;
  const color = (k) => (k === y0 ? "var(--accent)" : k === prev ? FIT_COLOR : "var(--muted)"), strong = (k) => k === y0 || k === prev;
  const order = [...S.keys()].sort((a, b) => strong(a) - strong(b) || (a < b ? -1 : 1)); // el año en curso, encima
  for (const k of order) {
    svg += `<polyline points="${S.get(k).map((v, i) => `${x(i).toFixed(1)},${yy(v).toFixed(1)}`).join(" ")}" fill="none" stroke="${color(k)}" stroke-width="${strong(k) ? 2.6 : 1.2}" stroke-linejoin="round" ${strong(k) ? "" : 'opacity=".5"'}/>`;
  }
  if (i0 < 365) svg += `<circle cx="${x(i0)}" cy="${yy(now)}" r="4" fill="var(--accent)"/>`;
  // Etiquetas a la derecha, sin pisarse: primero las que importan.
  const used = [], tag = (v, text, c, bold) => {
    const at = yy(v) + 4;
    if (used.some((u) => Math.abs(u - at) < 12)) return "";
    used.push(at);
    return `<text x="${x(365) + 5}" y="${at}" style="fill:${c}${bold ? ";font-weight:700" : ""}">${text}</text>`;
  };
  const end = (k) => S.get(k)[S.get(k).length - 1];
  if (i0 < 330) svg += `<text x="${x(i0) + 7}" y="${yy(now) - 6}" style="fill:var(--accent);font-weight:700">${y0}</text>`; else svg += tag(end(y0), y0, "var(--accent)", true);
  if (goal) svg += tag(goal, t("objetivo", "goal"), "var(--text)", false);
  for (const k of [...order].reverse()) if (k !== y0) svg += tag(end(k), k, color(k), k === prev);

  mount("yearChart", H, svg, t("Progresión de cada año", "Progress of each year"), (px) => {
    const i = Math.round(((px - x(0)) / (x(365) - x(0))) * 365);
    if (i < 0 || i > 365) return null;
    const date = new Date(2024, 0, 1 + i).toLocaleDateString(LOCALE, { day: "numeric", month: "long" });
    const rows = [...S.keys()].reverse().filter((k) => S.get(k)[i] !== undefined).map((k) => `<br><b style="color:${strong(k) ? color(k) : "inherit"}">${k}</b> ${show(S.get(k)[i])}`);
    return { x: x(i), html: `<b>${date}</b>${goal ? `<br>${t("Ritmo del objetivo", "Goal pace")}: ${show((goal * (i + 1)) / 366)}` : ""}${rows.join("")}` };
  });
  const sport = $("sumSport").value, names = SPORTS[sport];
  $("yearNote").textContent = (names ? t(`Solo ${names}, por el filtro de la tabla: cada tipo tiene su propio objetivo. `, `Only ${names}, because of the table's filter: each type has its own goal. `) : "") +
    (YR.mode === "roll" ? t("Cada punto es la suma de los 30 días anteriores.", "Each point is the sum of the previous 30 days.") : t("La recta discontinua es el objetivo repartido por igual todo el año.", "The dashed line is the goal spread evenly over the year."));
}

const saveYear = () => { try { localStorage.setItem("skkst-year", `${YR.metric},${YR.mode}`); } catch { /* sin almacenamiento */ } };
$("yearMetric").addEventListener("click", (e) => { const b = e.target.closest("[data-k]"); if (b) { YR.metric = b.dataset.k; saveYear(); renderYear(); } });
$("yearMode").addEventListener("click", (e) => { const b = e.target.closest("[data-k]"); if (b) { YR.mode = b.dataset.k; saveYear(); renderYear(); } });
$("yearGoal").addEventListener("change", async (e) => {
  if (e.target.id === "goalYear") return renderYear();
  const year = $("goalYear").value, value = Number($("goalValue").value) || null;
  try {
    FT.data.goals = await api("PUT", "/api/goals", { year, sport: $("sumSport").value || "all", metric: YR.metric, value });
    renderYear();
    toast(value ? (year === localDay(new Date()).slice(0, 4) ? t("Objetivo guardado", "Goal saved")
      : t(`Objetivo de ${year} guardado: lo verás en la gráfica desde el 1 de enero`, `Goal for ${year} saved: you will see it on the chart from 1 January`)) : t("Objetivo quitado", "Goal removed"));
  } catch (err) { toast(err.message, true); }
});
$("sumSport").addEventListener("change", renderYear);
window.addEventListener("resize", () => { if (App.current === "seguimiento") drawYear(); });
