"use strict";
// Pestaña Inicio: la última salida y lo que cambió, cómo estás, la semana y cómo va el año.

// ---------- lo que cambió una salida en tus segmentos (también al sincronizar) ----------------------
const monthYear = (iso) => new Date(iso).toLocaleDateString(LOCALE, { month: "long", year: "numeric" });

function recapText(s) {
  const bits = [], ago = s.better_at && (Date.now() - Date.parse(s.better_at)) / 864e5;
  if (s.first) bits.push(t("Tu primera pasada", "Your first effort"));
  else if (s.is_pr) bits.push(t(`Mejoras tu PR en <b class="better">${fmtTime(s.pr_before_s - s.best_s)}</b>`, `You beat your PR by <b class="better">${fmtTime(s.pr_before_s - s.best_s)}</b>`));
  else {
    bits.push(t(`${s.rank}.ª mejor de ${s.total}, a ${fmtTime(s.best_s - s.pr_before_s)} de tu PR`, `No. ${s.rank} of ${s.total}, ${fmtTime(s.best_s - s.pr_before_s)} off your PR`));
    if (ago > 60) bits.push(t(`tu mejor tiempo desde ${monthYear(s.better_at)}`, `your best time since ${monthYear(s.better_at)}`));
  }
  if (s.best_stop_s) bits.unshift(stopText(s.best_s, s.best_stop_s));
  if (s.stops_s.some(Boolean) && !s.in_average) bits.push(t("con parada: no cuenta para la Media 6", "with a stop: not counted in AVG 6"));
  else if (s.average_before_s !== null) {
    const d = Math.round(s.average_s) - Math.round(s.average_before_s);
    bits.push(d ? t(`Media 6: ${fmtTime(s.average_s)} (<span class="${d < 0 ? "better" : "ab"}">${d < 0 ? "baja" : "sube"} ${fmtTime(Math.abs(d))}</span>)`,
      `AVG 6: ${fmtTime(s.average_s)} (<span class="${d < 0 ? "better" : "ab"}">${d < 0 ? "down" : "up"} ${fmtTime(Math.abs(d))}</span>)`)
      : t(`Media 6: ${fmtTime(s.average_s)}, igual`, `AVG 6: ${fmtTime(s.average_s)}, the same`));
  }
  return bits.join(" · ");
}
function recapHTML(segs, ride) {
  if (!segs.length) return `<p class="muted small">${t("No pasa por ninguno de tus segmentos.", "It does not go through any of your segments.")}</p>`;
  return [...segs].sort((a, b) => b.is_pr - a.is_pr || b.times_s.length - a.times_s.length).map((s) => `<div class="recap" data-go="segmentos/${s.id}">
    <div class="top"><b>${esc(s.name)}</b><b>${fmtTime(s.best_s)}${s.is_pr ? '<span class="prtag">PR</span>' : ""}</b></div>
    ${s.times_s.length > 1 ? `<p>${t(`${s.times_s.length} pasadas`, `${s.times_s.length} efforts`)}: ${s.times_s.map((x, i) => fmtTime(x) + (s.stops_s[i] ? ` ${stopTag(s.stops_s[i])}` : "")).join(" · ")} · <a href="#ruta/${ride}">${t("Compararlas", "Compare them")}</a></p>` : ""}
    <p>${recapText(s)}</p></div>`).join("");
}
// Las salidas nuevas al sincronizar, cada una con lo que cambió.
function ridesHTML(rides) {
  return rides.map(({ activity: a, segments }) => `<div class="newRide"><p><b><a href="#ruta/${a.id}">${esc(a.title || a.name)}</a></b>
    <span class="muted">${fmtDate(a.started_at)} · ${fmtKm(a.distance_m)}</span></p>${recapHTML(segments, a.id)}</div>`).join("");
}

// ---------- la página ---------------------------------------------------------------------------
async function renderHome() {
  const box = $("homeBody");
  if (!box.innerHTML) box.innerHTML = `<p class="muted">${t("Calculando…", "Calculating…")}</p>`;
  let acts;
  try {
    [FT.data, { activities: acts }] = await Promise.all([api("GET", "/api/fitness"), api("GET", "/api/activities")]);
    loadTrackData(acts);
    if (!acts.length) {
      box.innerHTML = `<p class="muted empty">${t('Aquí verás tu última salida y cómo vas. Empieza añadiendo tus <a href="#actividades">actividades</a>.', 'Your last ride and how you are doing will show here. Start by adding your <a href="#actividades">activities</a>.')}</p>`;
      return;
    }
    const last = TR.acts.reduce((p, a) => (a.started_at > p.started_at ? a : p));
    const { segments } = await api("GET", `/api/activities/${last.id}/recap`);
    box.innerHTML = `<div id="homeLast">${lastRideHTML(last, segments)}</div><div class="side">${stateHTML()}${weekHTML()}${compareHTML()}</div>`;
    // Saber si fueron series obliga a leer el pulso de la salida: se añade después, sin hacer esperar.
    const [ivs, bests] = await Promise.all([api("GET", `/api/intervals/${last.day.slice(0, 7)}?ride=${last.id}`), api("GET", `/api/bests?sport=${last.sport}`)]);
    if ($("homeLast")) $("homeLast").innerHTML = lastRideHTML(last, segments, ivs[last.id], rideBests(bests, last.id));
  } catch (e) { box.innerHTML = `<p class="ab">${esc(e.message)}</p>`; }
}

function lastRideHTML(a, segments, iv, records = "") {
  const r = TR.rows.get(a.id) || {}, style = iv ? "intervals" : r.style;
  const day = new Date(a.started_at).toLocaleDateString(LOCALE, { weekday: "long", day: "numeric", month: "long" });
  const stats = [...(a.gps ? [[fmtKm(a.distance_m), t("distancia", "distance")], [`+${Math.round(a.elev_gain_m)} m`, t("desnivel", "elevation")]] : []),
    [hhmm(moving(a)), t("en movimiento", "moving")], ...(a.avg_hr ? [[`${a.avg_hr} / ${a.max_hr}`, t("pulso med. / máx.", "HR avg / max")]] : []),
    ...(r.load ? [[num(r.load), t("carga", "load")]] : []), ...(a.difficulty ? [[a.difficulty, `${t("dificultad", "difficulty")} · ${difficultyName(a.difficulty)}`]] : [])];
  return `<section class="fitPanel"><h3>${t("Tu última salida", "Your last ride")} <span class="muted">· ${day}</span></h3>
    <p class="homeTitle"><a href="#ruta/${a.id}">${esc(a.title || a.name)}</a></p>
    ${style ? `<p class="small"><b>${STYLES[style][0]}</b> <span class="muted">${iv ? intervalsText(iv) : STYLES[style][1]}</span></p>` : ""}
    <div class="stats">${stats.map(([v, l]) => `<div class="stat"><b>${v}</b><span>${l}</span></div>`).join("")}</div>
    ${r.zones_s && r.zones_s.some(Boolean) ? `<p class="small muted">${t("Esfuerzo", "Effort")} ${effortBar(r.zones_s)}</p>` : ""}
    ${records}
    ${a.gps ? `<h3>${t("En tus segmentos", "On your segments")}</h3>${recapHTML(segments, a.id)}` : ""}</section>`;
}

function stateHTML() {
  const n = FT.data.today;
  if (!n) return "";
  const cell = (v, l) => `<div class="stat"><b>${v}</b><span>${l}</span></div>`, [name, why] = STATE_TEXT[n.state];
  return `<section class="fitPanel"><h3>${t("Cómo estás", "How you are")}</h3><div class="stats">
    ${cell(n.performance ? n.performance.index : "--", t("rendimiento", "performance"))}${cell(n.fitness, t("entrenamiento", "training"))}${cell(signed(n.form), t("frescura", "freshness"))}</div>
    <p class="small"><b>${name}</b>: ${why}. ${restText()} <a href="#seguimiento">${t("Ver seguimiento", "See tracking")}</a></p></section>`;
}

function weekHTML() {
  const a = FT.data.advice;
  if (!a || !a.settings.improve) return "";
  return `<section class="fitPanel"><h3>${t("Esta semana", "This week")}${a.complete ? ` <span class="muted">· ${t("hecha ✔", "done ✔")}</span>` : ""}</h3>
    <ul class="homeWeek">${a.sessions.map((s) => { const [title] = sessionText(s, a.settings.place);
      return `<li><span class="tick">${s.done ? "✔" : "○"}</span>${s.done ? `<b>${title.split(",")[0]}</b> · <a href="#ruta/${s.done.id}">${esc(s.done.name)}</a>` : `<b>${title}</b>`}</li>`; }).join("")}</ul>
    <p class="small"><a href="#seguimiento">${t("Cómo hacerla, en los consejos", "How to do it, in the tips")}</a></p></section>`;
}

// El mes y el año en curso, frente a los del año pasado a esta misma fecha.
function compareHTML() {
  const today = localDay(new Date()), y = Number(today.slice(0, 4)), first = TR.acts.reduce((m, a) => (a.day < m ? a.day : m), today);
  const col = (from) => { const a = period(TR.acts, `${y}${from}`, today, 1), end = `${y - 1}${today.slice(4)}`; return [a, end >= first ? period(TR.acts, `${y - 1}${from}`, end, 1) : null]; };
  const cols = [col(today.slice(4, 7)), col("")];
  const cell = ([a, b], f, show) => `<td class="n">${show(f(a))}${b ? `<br><small>${diffHTML(f(a), f(b), show)}</small>` : ""}</td>`;
  const row = (label, f, show) => `<tr><td>${label}</td>${cols.map((c) => cell(c, f, show)).join("")}</tr>`;
  return `<section class="fitPanel"><h3>${t("Este año", "This year")}</h3><table class="homeCmp">
    <tr><th></th><th class="n">${MONTHS[Number(today.slice(5, 7)) - 1]}</th><th class="n">${y}</th></tr>
    ${row(t("Salidas", "Rides"), (p) => p.n, num)}${row("Km", (p) => p.dist / 1000, num)}${row(t("Desnivel", "Elevation"), (p) => p.gain, (v) => `${num(v)} m`)}${row(t("Tiempo", "Time"), (p) => p.time, hhmm)}</table>
    <p class="hint">${t(`Debajo, la diferencia con ${y - 1} hasta esta misma fecha.`, `Below, the difference with ${y - 1} up to this same date.`)}</p>${goalsHTML(String(y))}</section>`;
}

// Los objetivos del año, cada uno con su barra y una marca donde tocaría ir hoy.
function goalsHTML(y) {
  const rows = Object.entries((FT.data.goals || {})[y] || {}).flatMap(([sport, goals]) => Object.keys(YM).filter((m) => goals[m]).map((m) => {
    const g = goalState(sport === "all" ? TR.acts : TR.acts.filter((a) => a.sport === sport), m, goals[m]);
    return `<div class="goal"><div class="top"><span>${YM[m].name}${sport === "all" ? "" : ` · ${SPORTS[sport]}`}</span><span><b>${YM[m].show(g.done)}</b> <span class="muted">${t("de", "of")} ${YM[m].show(g.goal)}</span></span></div>
      <div class="goalBar" role="img" aria-label="${num(g.pct)} %" title="${t("La marca es donde tocaría ir hoy", "The mark is where you should be today")}"><i style="width:${Math.min(100, g.pct)}%"></i><u style="left:${Math.min(100, (g.pace / g.goal) * 100)}%"></u></div></div>`;
  }));
  return `<h3 class="goalsTitle">${t("Objetivos", "Goals")}</h3>${rows.join("") || `<p class="small"><a href="#seguimiento">${t("Ponte un objetivo para el año", "Set yourself a goal for the year")}</a></p>`}`;
}

for (const id of ["homeBody", "homeSyncBox", "syncBox"]) $(id).addEventListener("click", (e) => {
  const r = e.target.closest(".recap"); if (r && !e.target.closest("a")) go(r.dataset.go);
});
$("homeSync").addEventListener("click", async () => {
  const box = $("homeSyncBox");
  if (await syncKaroo($("homeSync"), box, box.querySelector(".syncBar"), box.querySelector(".syncText"))) renderHome();
});
App.tabs.inicio = { show() { renderHome(); } };
