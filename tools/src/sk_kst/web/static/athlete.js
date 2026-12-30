"use strict";
// Perfil deportivo (dentro de Seguimiento, plegado): peso por periodos y pulso por años.

const AT = { data: null, weights: [] };
const HR_FIELDS = [["max", t("Máximo", "Maximum")], ["threshold", t("Umbral", "Threshold")], ["rest", t("Reposo", "Resting")]];

async function loadAthlete() {
  try { AT.data = await api("GET", "/api/athlete"); } catch (e) { return toast(e.message, true); }
  AT.weights = AT.data.weights.map((w) => ({ ...w }));
  $("zoneMethod").value = AT.data.zones;
  renderWeights(); renderHr();
}

const monthText = (m) => new Date(`${m}-15T12:00:00`).toLocaleDateString(LOCALE, { month: "short", year: "numeric" });

function renderWeights() {
  // «Hasta» sale solo: el mes en que empieza el peso siguiente.
  const months = AT.weights.map((w) => w.from).filter(Boolean).sort();
  $("weightTable").innerHTML = AT.weights.length ? `<tr><th>${t("Desde", "From")}</th><th>${t("Hasta", "Until")}</th><th>kg</th><th></th></tr>` +
    AT.weights.map((w, i) => {
      const next = months.find((m) => m > w.from);
      return `<tr data-i="${i}"><td><input type="month" value="${esc(w.from || "")}" aria-label="${t("Desde", "From")}"></td>
        <td class="muted">${!w.from ? "" : next ? monthText(next) : t("hoy", "today")}</td>
        <td><input type="number" min="20" max="250" step="0.1" value="${w.kg ?? ""}" aria-label="kg"></td>
        <td class="r"><button class="icon" data-del title="${t("Quitar", "Remove")}">✕</button></td></tr>`;
    }).join("") : `<tr><td class="muted">${t("Sin pesos todavía.", "No weights yet.")}</td></tr>`;
}

function renderHr() {
  const d = AT.data, years = Object.keys(d.used).sort().reverse();
  $("hrTable").innerHTML = `<tr><th>${t("Año", "Year")}</th>${HR_FIELDS.map(([, l]) => `<th>${l}</th>`).join("")}<th class="n">${t("Salidas", "Rides")}</th></tr>` +
    years.map((y) => `<tr data-year="${y}"><td>${y}</td>${HR_FIELDS.map(([k, l]) =>
      `<td><input type="number" min="30" max="230" data-k="${k}" aria-label="${l} ${y}" value="${(d.hr[y] || {})[k] ?? ""}"
        placeholder="${d.used[y] ? d.used[y][k] : "--"}"></td>`).join("")}
      <td class="n muted">${(d.estimated[y] || {}).rides || "--"}</td></tr>`).join("");
  renderLimits();
}

// Las zonas del último año con datos, para ver de un vistazo qué sale con lo guardado.
function renderLimits() {
  const y = Object.keys(AT.data.limits).sort().pop(), box = $("zoneLimits");
  if (!y) { box.textContent = ""; return; }
  const l = AT.data.limits[y], max = AT.data.used[y].max;
  box.textContent = `${y}: ` + l.map((a, i) => `Z${i + 1} ${i === 0 && !a ? `< ${l[1]}` : `${a}–${i < 4 ? l[i + 1] - 1 : max}`}`).join(" · ");
}

$("weightTable").addEventListener("change", (e) => {
  const tr = e.target.closest("tr"); if (!tr) return;
  const w = AT.weights[Number(tr.dataset.i)];
  if (e.target.type === "month") { w.from = e.target.value; renderWeights(); }
  else w.kg = e.target.value === "" ? null : Number(e.target.value);
});
$("weightTable").addEventListener("click", (e) => {
  if (!e.target.closest("[data-del]")) return;
  AT.weights.splice(Number(e.target.closest("tr").dataset.i), 1); renderWeights();
});
$("weightAdd").addEventListener("click", () => {
  const now = new Date();
  AT.weights.push({ from: AT.weights.length ? `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}` : "", kg: null });
  renderWeights();
});
$("athleteSave").addEventListener("click", async () => {
  const hr = {};
  for (const inp of $("hrTable").querySelectorAll("input")) {
    if (inp.value === "") continue;
    const y = inp.closest("tr").dataset.year;
    (hr[y] = hr[y] || {})[inp.dataset.k] = Number(inp.value);
  }
  try {
    AT.data = await api("PUT", "/api/athlete", { weights: AT.weights, hr, zones: $("zoneMethod").value });
    AT.weights = AT.data.weights.map((w) => ({ ...w }));
    renderWeights(); renderHr();
    toast(t("Perfil guardado", "Profile saved"));
    loadFitness(); // zonas, carga y rendimiento dependen de él
  } catch (e) { toast(e.message, true); }
});
function openAthlete(open) {
  $("athleteBox").hidden = !open;
  $("athleteOpen").setAttribute("aria-expanded", String(open));
  if (open) loadAthlete();
}
$("athleteOpen").addEventListener("click", () => openAthlete($("athleteBox").hidden));
