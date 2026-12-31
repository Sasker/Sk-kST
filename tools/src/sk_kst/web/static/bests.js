"use strict";
// Récords (en Seguimiento): lo mejor de siempre y de los últimos 12 meses. Clic en una fila: los cinco mejores.

const wkg = (v) => `${dec(v, 2)} W/kg`, bpm = (v) => `${v} ${t("ppm", "bpm")}`, kms = (v) => `${num(v, 1)} km`, metres0 = (v) => `${num(v)} m`;
const BEST = { // nombre en la tabla, cómo se enseña y cómo se dice en Inicio
  km: [t("Más larga", "Longest"), kms, t("la más larga", "the longest")],
  gain: [t("Más desnivel", "Most elevation"), metres0, t("la de más desnivel", "the one with most elevation")],
  moving_s: [t("Más tiempo en movimiento", "Longest moving time"), hhmm, t("la de más tiempo", "the longest in time")],
  speed: [t("Más rápida (de 20 km o más)", "Fastest (20 km or more)"), (v) => `${dec(v, 1)} km/h`, t("la más rápida", "the fastest")],
  difficulty: [t("Más difícil", "Most difficult"), num, t("la más difícil", "the most difficult")],
  load: [t("Más carga", "Highest load"), num, t("la de más carga", "the one with the highest load")],
  week_km: [t("Semana con más km", "Week with most km"), kms], week_gain: [t("Semana con más desnivel", "Week with most elevation"), metres0],
  month_km: [t("Mes con más km", "Month with most km"), kms], month_gain: [t("Mes con más desnivel", "Month with most elevation"), metres0],
  ...Object.fromEntries([5, 10, 20, 30, 60].map((m) => [`hr${m}`, [t(`${m} minutos`, `${m} minutes`), bpm, t(`tu mejor pulso en ${m} minutos`, `your best ${m}-minute heart rate`)]])),
  climb3: [t("De 3 a 8 minutos", "3 to 8 minutes"), wkg, t("tu mejor subida de 3 a 8 minutos", "your best 3 to 8 minute climb")],
  climb8: [t("De 8 a 20 minutos", "8 to 20 minutes"), wkg, t("tu mejor subida de 8 a 20 minutos", "your best 8 to 20 minute climb")],
  climb20: [t("De más de 20 minutos", "Over 20 minutes"), wkg, t("tu mejor subida de más de 20 minutos", "your best climb over 20 minutes")],
};
const BEST_GROUPS = {
  ride: [t("En una salida", "In one ride")], period: [t("Por semanas y meses", "By weeks and months")],
  hr: [t("Pulso medio más alto", "Highest average heart rate"), t("Lo más alto que has aguantado de media durante ese rato seguido. El de 20 y 60 minutos dan una idea de tu umbral.", "The highest average you have held for that long in a row. The 20 and 60 minute ones give an idea of your threshold.")],
  climb: [t("Subidas (vatios estimados)", "Climbs (estimated watts)"), t("Solo subidas del 4 % o más y sin toboganes. Sirve para compararte contigo, no con un potenciómetro.", "Only climbs of 4% or more without dips. Useful to compare with yourself, not with a power meter.")],
};
const BS = { data: null, open: new Set() };

const shortDay = (day) => new Date(`${day}T12:00:00`).toLocaleDateString(LOCALE, { day: "numeric", month: "short", year: "numeric" });
function bestWhen(key, e) {
  if (e.id) return `<a href="#ruta/${e.id}" title="${esc(e.name)}">${shortDay(e.day)}</a>`;
  if (key.startsWith("month")) return `<span class="muted">${monthYear(`${e.start}T12:00:00`)}</span>`;
  return `<span class="muted">${t("desde el", "from")} ${shortDay(e.start)}</span>`;
}
function bestCell(key, e, isTop) {
  if (!e) return `<td class="n">${NONE}</td>`;
  return `<td class="n"><b>${BEST[key][1](e.value)}</b>${isTop ? ` <span class="prtag" title="${t("Tu récord es de los últimos 12 meses", "Your record is from the last 12 months")}">★</span>` : ""}<br><span class="small">${bestWhen(key, e)}</span></td>`;
}

function drawBests() {
  const d = BS.data;
  $("bestBox").hidden = !d || !d.groups.length;
  if ($("bestBox").hidden) return;
  $("bestBody").innerHTML = d.groups.map((g) => `<div><h4>${BEST_GROUPS[g.key][0]}</h4><table class="bests">
    <thead><tr><th></th><th class="n">${t("Siempre", "All time")}</th><th class="n">${t("Últimos 12 meses", "Last 12 months")}</th></tr></thead><tbody>${g.items.map((i) => {
      const [first] = i.top, same = i.recent && i.recent.day === first.day && i.recent.value === first.value, open = BS.open.has(i.key);
      return `<tr class="bestRow" data-best="${i.key}" aria-expanded="${open}"><td>${caret(open)}${BEST[i.key][0]}</td>${bestCell(i.key, first)}${bestCell(i.key, i.recent, same)}</tr>` +
        (open ? `<tr class="bestTop"><td colspan="3"><ol>${i.top.map((e) => `<li><b>${BEST[i.key][1](e.value)}</b> · ${bestWhen(i.key, e)}${e.name ? ` <span class="muted">${esc(e.name)}</span>` : ` <span class="muted">${plural(e.rides, "salida", "salidas", "ride", "rides")}</span>`}</li>`).join("")}</ol></td></tr>` : "");
    }).join("")}</tbody></table>${BEST_GROUPS[g.key][1] ? `<p class="hint">${BEST_GROUPS[g.key][1]}</p>` : ""}</div>`).join("");
  const s = d.streak;
  $("bestStreak").innerHTML = s && s.weeks > 1 ? t(`Racha más larga: <b>${s.weeks} semanas seguidas</b> saliendo (${shortDay(s.start)} – ${shortDay(s.end)}).`, `Longest streak: <b>${s.weeks} weeks in a row</b> with a ride (${shortDay(s.start)} – ${shortDay(s.end)}).`) +
    (s.current > 1 ? t(` Ahora llevas <b>${s.current}</b>.`, ` You are on <b>${s.current}</b> now.`) : "") : "";
}

async function loadBests() {
  const sport = $("sumSport").value;
  try {
    const d = await api("GET", `/api/bests${sport ? `?sport=${sport}` : ""}`);
    if ($("sumSport").value !== sport) return; // se cambió el tipo mientras cargaba
    BS.data = d; drawBests();
  } catch (e) { toast(e.message, true); }
}
$("sumSport").addEventListener("change", loadBests);
$("bestBody").addEventListener("click", (e) => {
  const row = e.target.closest("[data-best]"); if (!row || e.target.closest("a")) return;
  const k = row.dataset.best;
  if (!BS.open.delete(k)) BS.open.add(k);
  drawBests();
});

// En Inicio: lo que la última salida tiene de récord, entre las de su tipo.
function rideBests(d, id) {
  const all = [], year = [];
  for (const g of d.groups) for (const i of g.items) {
    if (!BEST[i.key][2] || i.top.length < 2) continue;
    if (i.top[0].id === id) all.push(i); else if (i.recent && i.recent.id === id) year.push(i);
  }
  const say = (list) => list.map((i) => `${BEST[i.key][2]} (${BEST[i.key][1]((list === all ? i.top[0] : i.recent).value)})`).join(", ");
  return (all.length ? `<p class="small bestLine">★ <b>${t("Récord", "Record")}:</b> ${say(all)}.</p>` : "") +
    (year.length ? `<p class="small bestLine">☆ <b>${t("En los últimos 12 meses", "In the last 12 months")}:</b> ${say(year)}.</p>` : "");
}
