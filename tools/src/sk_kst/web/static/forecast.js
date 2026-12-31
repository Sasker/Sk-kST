"use strict";
// Previsión de frescura (en Seguimiento y, resumida, en Inicio): cómo estarás cada uno de los próximos días si
// descansas o según las salidas que pienses hacer. El mismo cálculo que series() y state() de fitness.py.

const FORECAST_DAYS = 14, PLAN_KEY = "skkst-forecast-plan"; // {"aaaa-mm-dd": 1 suave, 2 normal, 3 fuerte}
const PLANNED = ["—", t("Suave", "Easy"), t("Normal", "Usual"), t("Fuerte", "Hard")];
let ridePlan = {};
try { ridePlan = JSON.parse(localStorage.getItem(PLAN_KEY)) || {}; } catch { /* sin almacenamiento */ }

const addDays = (day, n) => new Date(dayMs(day) + n * 864e5).toISOString().slice(0, 10);
const weekdayDate = (day) => new Date(dayMs(day)).toLocaleDateString(LOCALE, { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });

function stateOf(f, form, fitness) {
  const pct = (form / Math.max(10, fitness)) * 100;
  return (f.states.find(([limit]) => pct < limit) || [0, "idle"])[1];
}
// Un punto por día desde hoy: la frescura con la que sales, antes de lo que hagas ese día.
function forecastDays(f, plan, count) {
  const [kf, kt] = f.tau.map((d) => 1 - Math.exp(-1 / d)), load = (day) => (plan[day] ? f.loads[plan[day] - 1] : 0);
  // El día de hoy ya está contado sin salida: si se planea una, solo falta sumarla.
  const today = f.today_free ? load(f.day) : 0;
  let fitness = f.fitness + today * kf, fatigue = f.fatigue + today * kt;
  const out = [{ day: f.day, form: f.fitness - f.fatigue, state: stateOf(f, f.fitness - f.fatigue, f.fitness) }];
  for (let i = 1; i < count; i++) {
    const day = addDays(f.day, i), form = fitness - fatigue;
    out.push({ day, form, state: stateOf(f, form, fitness) });
    fitness += (load(day) - fitness) * kf;
    fatigue += (load(day) - fatigue) * kt;
  }
  return out;
}

// «Si no sales, estarás fresco del sábado 2 al jueves 7.»
function restText() {
  const f = FT.data.forecast;
  if (!f) return "";
  const D = forecastDays(f, {}, 60), a = D.findIndex((d) => d.state === "fresh"), day = (i) => `<b>${weekdayDate(D[i].day)}</b>`;
  if (D[0].state === "idle" || a < 0) return "";
  let b = a; while (b + 1 < D.length && D[b + 1].state === "fresh") b++;
  if (!a) return t(`Si no sales, lo seguirás estando hasta el ${day(b)}.`, `If you do not ride, you will stay so until ${day(b)}.`);
  return t(`Si no sales, estarás fresco desde el ${day(a)}.`, `If you do not ride, you will be fresh from ${day(a)}.`);
}

function drawForecast() {
  const box = $("forecastBox"), f = FT.data && FT.data.forecast;
  if (!box) return;
  box.hidden = !f;
  if (!f) return;
  const D = forecastDays(f, ridePlan, FORECAST_DAYS + 1).slice(f.today_free ? 0 : 1).slice(0, FORECAST_DAYS);
  const planned = D.filter((d) => ridePlan[d.day]);
  const short = (day) => new Date(dayMs(day)).toLocaleDateString(LOCALE, { weekday: "short", day: "numeric", timeZone: "UTC" });
  const arrive = planned.map((d) => t(`El <b>${weekdayDate(d.day)}</b> llegas <b>${STATE_TEXT[d.state][0].toLowerCase()}</b> (${signed(Math.round(d.form))}).`,
    `You reach <b>${weekdayDate(d.day)}</b> <b>${STATE_TEXT[d.state][0].toLowerCase()}</b> (${signed(Math.round(d.form))}).`)).join(" ");
  const own = f.own ? t("como tus salidas en bici del último año", "like your own rides of the last year") : t("valores orientativos: aún tienes pocas salidas con pulso", "rough values: you still have few rides with heart rate");
  box.innerHTML = `<h3>${t("Previsión de frescura", "Freshness forecast")}</h3>
    <p class="small">${planned.length ? arrive : restText()}</p>
    <div class="forecast">${D.map((d) => `<div class="fDay ${d.state}"><span>${d.day === f.day ? t("hoy", "today") : short(d.day)}</span><b>${signed(Math.round(d.form))}</b><small>${STATE_TEXT[d.state][0]}</small>
      <select data-ride="${d.day}" aria-label="${t("Salida del", "Ride on")} ${weekdayDate(d.day)}">${PLANNED.map((l, i) => `<option value="${i}" ${i === (ridePlan[d.day] || 0) ? "selected" : ""}>${l}</option>`).join("")}</select></div>`).join("")}</div>
    <p class="hint">${t(`Elige qué días piensas salir y verás cómo llegas a cada uno, antes de esa salida. Suave es una hora y cuarto tranquila (unos ${f.loads[0]} puntos de carga); normal son ${f.loads[1]} y fuerte, ${f.loads[2]} (${own}). Solo cuenta la carga: no sabe cómo duermes ni cómo te encuentras.`,
      `Pick the days you plan to ride and see how you reach each one, before that ride. Easy is a relaxed hour and a quarter (about ${f.loads[0]} load points); usual is ${f.loads[1]} and hard, ${f.loads[2]} (${own}). It only counts load: it does not know how you sleep or feel.`)}
      ${planned.length ? `<button class="link small" data-clear-plan>${t("Quitar las salidas", "Clear the rides")}</button>` : ""}</p>`;
}
function saveRidePlan() {
  const today = FT.data.forecast.day;
  ridePlan = Object.fromEntries(Object.entries(ridePlan).filter(([d, v]) => v && d >= today)); // las pasadas sobran
  try { localStorage.setItem(PLAN_KEY, JSON.stringify(ridePlan)); } catch { /* sin almacenamiento */ }
  drawForecast();
}
$("fitBody").addEventListener("change", (e) => {
  const day = e.target.dataset.ride; if (!day) return;
  ridePlan[day] = Number(e.target.value);
  saveRidePlan();
  const s = document.querySelector(`[data-ride="${day}"]`); if (s) s.focus();
});
$("fitBody").addEventListener("click", (e) => { if (e.target.dataset.clearPlan !== undefined) { ridePlan = {}; saveRidePlan(); } });
